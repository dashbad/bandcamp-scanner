# Bandcamp Release Scanner

Screens new Bandcamp releases from your Gmail. Every "New release from …" email from
`noreply@bandcamp.com` becomes a card with the Bandcamp player, the real release date
(pre-orders and future dates called out), and any vinyl or merch highlighted.

It is the Releases page of [music.dashbad.com](https://music.dashbad.com/releases), beside RB Flow's pages, but stays its own
service: it holds the Gmail password, and keeps collecting emails whatever happens to RB Flow.

The page takes its style from RB Flow (`/static/app.css` and `/static/app.js` on the same address), so on its own it
works but looks bare.

Python standard library only: no dependencies.

## How it works

- `scanner.py` checks Gmail over IMAP every 60 seconds, searching All Mail so filtered or archived
  emails still count. Each check searches from the previous successful one, so downtime never loses
  emails. The very first run backfills `BACKFILL_DAYS` (default 2).
- Once an email has been added it is marked as read, given the Gmail label `bandcamp_parsed`, and
  archived out of the inbox.
  Emails that couldn't be parsed are left unread so you notice them.
- It fetches each linked release page and reads Bandcamp's embedded release data: album/track ID (for
  the player), release date, pre-order status, tracks, tags, and physical packages (vinyl, CD, cassette,
  or merch like T-shirts, with prices, ship dates and sold-out status).
- Emails for the same release within 48 hours are merged into one card. A later email (e.g. release
  day after a pre-order announcement) creates a new card marked "Seen before", unless you dismissed
  the pre-order with **✓ Listened · skip release**. You can switch that on or off later from Listened.
- Upcoming releases are re-checked every 12 hours in case the date or formats change.
- New releases send a notification through Gotify (or a macOS notification when run on a Mac).

## Using it

| Tab        | Meaning                                                                                  |
|------------|------------------------------------------------------------------------------------------|
| To screen  | New releases you haven't dealt with                                                      |
| Want list  | Saved releases. **Open all** opens every page in new tabs; **Remove** moves one to Listened |
| Listened   | Dismissed                                                                                |

**Open all** opens tabs from your browser, which blocks all but one pop-up per click until you allow
pop-ups for the site (icon at the right of Chrome's address bar). The page tells you when that happens.

### Buying history

With `RBFLOW_URL` set, the scanner reads your Bandcamp purchases and library counts from RB Flow every 10
minutes (`history.py`) and keeps the last copy, so it carries on if RB Flow is down. Purchases are matched by
Bandcamp's own IDs, so a single track bought from an EP counts, then by title and artist.

- **✓ Bought** marks a release you own, or own tracks from.
- Each card shows your purchases from the sender and artist, how many of the sender's screened releases you
  bought, and the artist's tracks in your library.
- **Likely buys first** (the default order) puts senders and artists you buy from, recently above all, at the
  top. The order is fixed until you reload the page, because moving a card would stop its player.
- **Shaded cards** come from senders you might unfollow: 5 or more releases screened in the past year, none
  bought, and no other purchase from them in 6 months. They go to the bottom. The limits are at the top of
  `history.py`.

Tests: `python3 -m unittest`

Keyboard: `j`/`k` move, `s` save, `d` dismiss, `D` dismiss a pre-order and skip its release, `o` open page,
`z` undo.
Filters: Vinyl, Merch, Out now, Pre-order (not released yet); sort by likely buys, email date or release date.

## Deploying with Docker

The image serves on port 8765, at `/` and at `/releases`, and keeps its SQLite database in `/data`. See
[`docker-compose.example.yml`](docker-compose.example.yml) for a Traefik service with forward auth.
Put the code in a checkout that the compose `build:` points at, then:

```bash
git -C /path/to/checkout pull --ff-only
docker compose up -d --build bandcamp-scanner
```

The page has no login of its own; put it behind an authenticating proxy if it is reachable from a network.

## Settings

Environment variables (or keys in an optional `config.json` beside `scanner.py`):

| Variable                | Default            | Meaning                                                       |
|-------------------------|--------------------|---------------------------------------------------------------|
| `GMAIL_ADDRESS`         |                    | Gmail account to watch                                         |
| `GMAIL_APP_PASSWORD`    |                    | Gmail app password (https://myaccount.google.com/apppasswords); IMAP must be enabled |
| `POLL_SECONDS`          | 60                 | How often to check Gmail                                       |
| `BACKFILL_DAYS`         | 2                  | How far back the very first run looks                          |
| `MARK_READ`             | true               | Mark added emails as read                                      |
| `GMAIL_LABEL`           | bandcamp_parsed    | Label for added emails (empty to skip)                         |
| `ARCHIVE`               | true               | Archive added emails once they've been labelled                |
| `NOTIFY`                | true               | Send notifications for new releases                            |
| `RBFLOW_URL`            |                    | RB Flow server for buying history, e.g. `http://rbflow:8765`   |
| `GOTIFY_URL`            |                    | Gotify server, e.g. `http://gotify:24045`                      |
| `GOTIFY_TOKEN`          |                    | Gotify application token                                       |
| `GOTIFY_PRIORITY`       | 5                  | Gotify message priority                                        |
| `PUBLIC_URL`            |                    | Link opened when a notification is clicked                     |
| `BCS_HOST` / `BCS_PORT` | 127.0.0.1 / 8765   | Listen address (the Docker image uses 0.0.0.0)                 |
| `BCS_DB`                | `releases.db`      | Database path (the Docker image uses `/data/releases.db`)      |

## Running on a Mac instead

`./setup.sh` installs it as a LaunchAgent, storing the app password in the macOS Keychain;
`./uninstall.sh` removes it.
