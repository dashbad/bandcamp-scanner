"""python3 -m unittest"""
import unittest
from datetime import datetime, timezone

import history

NOW = datetime(2026, 12, 25, tzinfo=timezone.utc).timestamp()
_n = 0


def release(label="Kompakt", **kw):
    global _n
    _n += 1
    slug = kw.pop("slug", _n)
    return {"id": _n, "url": f"https://{history.fold(label)}.bandcamp.com/album/{slug}", "item_type": "album",
            "item_id": 1000 + _n, "title": f"Release {_n}", "artist": "Someone", "label": label, "sender": label,
            "status": "dismissed", "email_received": "2026-12-01T00:00:00+00:00", **kw}


def purchase(**kw):
    return {"type": "a", "id": 1, "album_id": None, "title": "T", "artist": "Z", "label": "",
            "url": "https://z.bandcamp.com/album/t", "at": NOW - 10 * history.DAY, **kw}


def annotate(releases, *purchases, **library):
    history.annotate(releases, {"purchases": list(purchases), "library": library}, now=NOW)
    return [r["history"] for r in releases]


class HistoryTest(unittest.TestCase):
    def test_bought_by_id_track_or_other_page(self):
        a, b, c, d = release(), release(), release(title="Same", artist="X"), release()
        h = annotate([a, b, c, d], purchase(id=a["item_id"]),
                     purchase(type="t", id=5, album_id=b["item_id"], title="One"),
                     purchase(id=77, title="same", artist="X"),
                     purchase(type="t", id=d["item_id"]))   # a track's id is not an album's
        self.assertTrue(h[0]["bought"]["whole"])
        self.assertEqual((h[1]["bought"]["whole"], h[1]["bought"]["tracks"]), (False, ["One"]))
        self.assertTrue(h[2]["bought"]["whole"])
        self.assertIsNone(h[3]["bought"])

    def test_quiet_sender(self):
        five = [release() for _ in range(5)]
        old = purchase(url="https://kompakt.bandcamp.com/album/x", at=NOW - 400 * history.DAY)
        self.assertTrue(all(h["quiet"] for h in annotate(five, old)))
        self.assertFalse(any(h["quiet"] for h in annotate(five, {**old, "at": NOW - 9 * history.DAY})))
        self.assertFalse(any(h["quiet"] for h in annotate(five[:4], old)))
        self.assertFalse(any(h["quiet"] for h in annotate(five)))   # an empty purchase list proves nothing

    def test_only_finished_screening_counts(self):
        rs = [release() for _ in range(4)] + [release(status="saved"), release(status="new")]
        repeat = {**rs[0], "id": 9999}
        self.assertEqual(annotate(rs + [repeat], purchase())[0]["senders"][0]["screened"], 4)

    def test_artist_in_brackets_is_the_labels(self):
        r = release(label="Iboga Records", sender="IKON (Iboga Records) + Somebody (Live)")
        self.assertEqual(list(history.sources(r).values()), ["Iboga Records", "Somebody (Live)"])

    def test_likely_buys_score_higher(self):
        plain, known, lib = release("A"), release("B"), release("C")
        h = annotate([plain, known, lib], purchase(artist="B"), labels={"C": 40}, artists={})
        self.assertGreater(h[1]["score"], h[2]["score"])
        self.assertGreater(h[2]["score"], h[0]["score"])

    def test_no_purchase_list(self):
        r = release()
        history.annotate([r], None)
        self.assertIsNone(r["history"])


if __name__ == "__main__":
    unittest.main()
