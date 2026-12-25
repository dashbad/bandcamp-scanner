"""Buying history for the release cards.

RB Flow (its own service) keeps the list of Bandcamp purchases and counts of what's in the music library. This
compares them with the releases that have been screened: what was bought, how often you buy from the page that
sent it, and which senders keep sending releases that never get bought."""
import math
import re
import time
import unicodedata
from collections import defaultdict
from datetime import datetime
from urllib.parse import urlsplit

DAY = 86400
WINDOW_DAYS = 365        # how far back screened releases count
QUIET_DAYS = 180         # a purchase from the sender within this long means they're not flagged
FLAG_SCREENED = 5        # this many screened, none bought: flag the sender
VARIOUS = {"various", "variousartists", "va"}


def fold(s):
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s.casefold() if c.isalnum())


def host(url):
    return urlsplit(url or "").netloc.lower()


def stamp(iso):
    try:
        return datetime.fromisoformat(iso).timestamp()
    except (TypeError, ValueError):
        return 0


def sources(release):
    """{folded name: name} of who sent it. Bandcamp writes some as "Artist (Label)": those are the label's."""
    out = {}
    for s in (release.get("sender") or "").split(" + "):
        m = re.search(r"\(([^()]+)\)\s*$", s)
        if m and fold(m.group(1)) == fold(release.get("label")):
            s = m.group(1)
        if fold(s):
            out[fold(s)] = s.strip()
    return out


class Purchases:
    def __init__(self, payload):
        self.items = payload.get("purchases") or []
        self.by_id, self.by_album, self.by_title = defaultdict(set), defaultdict(set), defaultdict(set)
        self.by_name, self.by_host = defaultdict(set), defaultdict(set)
        for i, p in enumerate(self.items):
            kind = "track" if p.get("type") == "t" else "album"
            if p.get("id"):
                self.by_id[kind, p["id"]].add(i)
            if kind == "track" and p.get("album_id"):
                self.by_album[p["album_id"]].add(i)
            title, artist = fold(p.get("title")), fold(p.get("artist"))
            if title and artist:
                self.by_title[title, artist].add(i)
            for name in {artist, fold(p.get("label"))} - {""} - VARIOUS:
                self.by_name[name].add(i)
            if host(p.get("url")):
                self.by_host[host(p["url"])].add(i)
        library = payload.get("library") or {}
        self.labels, self.artists = defaultdict(int), defaultdict(int)
        for counts, into in ((library.get("labels"), self.labels), (library.get("artists"), self.artists)):
            for name, n in (counts or {}).items():
                if fold(name) not in VARIOUS:
                    into[fold(name)] += n

    def at(self, i):
        return self.items[i].get("at") or 0

    def of(self, r):
        """(whole release, single tracks from it) bought, as sets of purchase numbers."""
        whole = set(self.by_id.get((r["item_type"], r["item_id"]), ())) if r.get("item_id") else set()
        # The same release is often sold on both the artist's and the label's page, under different ids.
        for name in (r.get("artist"), r.get("label")):
            whole |= self.by_title.get((fold(r.get("title")), fold(name)), set())
        tracks = set(self.by_album.get(r["item_id"], ())) if r.get("item_type") == "album" and r.get("item_id") else set()
        return whole, tracks - whole


def annotate(releases, payload, now=None):
    """Add "history" to each release, in place. Without a purchase list yet, it's None."""
    if not payload:
        for r in releases:
            r["history"] = None
        return
    now = now or time.time()
    bought = Purchases(payload)
    own = {r["id"]: bought.of(r) for r in releases}

    names, hosts, by_source = {}, defaultdict(set), defaultdict(lambda: defaultdict(list))
    for r in releases:
        for key, name in sources(r).items():
            names.setdefault(key, name)
            by_source[key][r["url"]].append(r)
            if fold(r.get("label")) == key:       # the sender's own page, not one of its artists'
                hosts[key].add(host(r["url"]))

    stats = {}
    for key, urls in by_source.items():
        purchases = set(bought.by_name.get(key, ()))
        for h in hosts[key]:
            purchases |= bought.by_host.get(h, set())
        screened = hits = 0
        for cards in urls.values():
            got = set().union(*(own[r["id"]][0] | own[r["id"]][1] for r in cards))
            purchases |= got
            if all(r["status"] == "dismissed" for r in cards) and \
                    max(stamp(r["email_received"]) for r in cards) > now - WINDOW_DAYS * DAY:
                screened += 1
                hits += bool(got)
        last = max((bought.at(i) for i in purchases), default=0)
        stats[key] = {"name": names[key], "purchases": len(purchases), "last": last or None,
                      "screened": screened, "bought": hits,
                      "quiet": bool(bought.items) and screened >= FLAG_SCREENED and not hits
                      and last < now - QUIET_DAYS * DAY,
                      "_at": [bought.at(i) for i in purchases]}

    def warmth(times):
        # Each purchase counts, recent ones most: half as much for every year that passes.
        return math.log2(1 + sum(0.5 ** ((now - t) / (365 * DAY)) for t in times if t))

    for r in releases:
        whole, tracks = own[r["id"]]
        mine = [stats[k] for k in sources(r)]
        artist = fold(r.get("artist"))
        by_artist = [bought.at(i) for i in bought.by_name.get(artist, ())]
        lib_artist = bought.artists.get(artist, 0)
        lib_label = max((bought.labels.get(k, 0) for k in {fold(r.get("label")), *sources(r)}), default=0)
        got = whole or tracks
        quiet = bool(mine) and all(s["quiet"] for s in mine)
        score = 3 * max([warmth(s["_at"]) for s in mine], default=0) + 2 * warmth(by_artist) \
            + math.log2(1 + lib_artist) + 0.5 * math.log2(1 + lib_label)
        r["history"] = {
            "bought": {"whole": bool(whole), "tracks": [bought.items[i].get("title") for i in sorted(tracks)],
                       "at": max((bought.at(i) for i in got), default=0) or None} if got else None,
            "senders": [{k: v for k, v in s.items() if k != "_at"} for s in mine],
            "artist": {"purchases": len(by_artist), "library": lib_artist},
            "label_library": lib_label,
            "quiet": quiet,
            "score": round(score - (100 if quiet else 0), 3),
        }
