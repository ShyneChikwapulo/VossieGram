# VossieGram

[![CI](https://github.com/ShyneChikwapulo/VossieGram/actions/workflows/ci.yml/badge.svg)](https://github.com/ShyneChikwapulo/VossieGram/actions/workflows/ci.yml)

A campus social network built with Django and Django Channels. Share photos, follow classmates, chat in real time, and browse free textbooks and books from several open sources.

## Features

- **Campus** (`/campus/`): the photo feed with *For you* and *Following* views, posts with captions, likes and people suggestions.
- **Profiles** you can follow, message and edit. Profile and post photos are validated as real images of at most 5 MB.
- **Real-time messaging** between two people over websockets. Conversations are ordered by latest activity, and each message is checked against the conversation's participants on the server.
- **Library** that searches four open book sources at once (see below), with *All books*, *Textbooks* and *Free to read* sections, book pages with licence, read and download links, and a JSON API.
- **Invite-only accounts**: sign-up needs a single-use invite code, with validated details (unique usernames and emails ignoring case, Django's password rules) and throttled sign-in and code guessing. See *Invite-only sign-up* below.
- **Points and levels**: posting a photo, receiving likes and voting on articles earn XP, levels are derived from it, profiles and the sidebar show them, and a leaderboard ranks this week and all time. See *Points, levels and the leaderboard* below.
- **Home news feed**: a responsive grid of software-engineering articles from DEV, freeCodeCamp, Lobsters and Hacker News, filed under seven topics with a topic filter, Hot and New ranking, votes, saved articles, comments and pages of 20, always linking back to the original. One command collects them. See *Developer news* below.
- **Moderation**: people report comments and articles; moderators hide, dismiss or restore them, and every action is logged. See *Moderation* below.
- **Demo data** with a single command so a fresh clone is not empty.

## Tech stack

Python 3.11+ and Django 5.2 LTS, Django Channels with Daphne for websockets, SQLite for local development, PostgreSQL and Redis in containers, Tailwind CSS 4 (built with its CLI), and a little vanilla JavaScript. There is no frontend framework: pages are server-rendered Django templates.

## Getting started

You need Python 3.11 or newer and Node.js 20 or newer (Node is only used to build the stylesheet). On an Intel Mac you also need the [Rust compiler](https://rustup.rs), because one dependency has no ready-made build for it.

```bash
git clone https://github.com/ShyneChikwapulo/VossieGram.git
cd VossieGram
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
npm install
npm run build:css
cp .env.example .env
```

Generate a secret key and put it in `.env` as `DJANGO_SECRET_KEY`:

```bash
python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"
```

Then create the database, load the demo data and start the server:

```bash
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Open <http://127.0.0.1:8000> and sign in as `ada` with the password `vossiegram-demo` (also `kofi`, `thandi` and `miguel`). The demo data is synthetic: four users with generated photos, follows, likes, XP (so the leaderboard has levels to show), 24 synthetic news articles with a few votes, saves and comment threads (so Home, Hot and the discussions are populated offline), one conversation, a moderation queue (with `ada` as moderator) and two open invite codes (printed by the command, for trying sign-up). `seed_demo` only runs when `DJANGO_DEBUG=True`; use `--reset` to recreate it.

While working on styles, run `npm run watch:css` in a second terminal.

## Running with Docker

One command starts the app with PostgreSQL, Redis and an hourly news fetch:

```bash
docker compose up --build -d
docker compose exec -e DJANGO_DEBUG=True web python manage.py seed_demo
```

Open <http://localhost:8000> and sign in as above. `docker compose down` stops it and keeps the data; add `-v` to delete the data too. The Compose file is for local use only: its passwords are placeholders and it serves plain HTTP on your own machine.

The image builds the stylesheet with Node, then runs Daphne as an unprivileged user with hashed static files and JSON logs. Two addresses report its state:

- `/healthz` says the process is up. It answers under any host name and touches nothing else, for load balancers.
- `/readyz` checks the database and cache and answers `503` if either is unreachable.

## Configuration

Settings are read from environment variables, or from `.env` in the project root. Only the first one is required.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | none (required) | Django's secret key. |
| `DJANGO_DEBUG` | `False` | Set to `True` for development. |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated hosts; also used to validate websocket origins. |
| `DATABASE_URL` | empty (SQLite) | A `postgres://` address to use PostgreSQL. Without it the app uses `db.sqlite3`. |
| `REDIS_URL` | empty (in memory) | A `redis://` or `rediss://` address for the cache and chat. Needed to run more than one process. |
| `LOG_FORMAT` / `LOG_LEVEL` | `text` / `INFO` | Logs go to stdout. `json` writes one object per line. |
| `TRUSTED_PROXY_COUNT` | `0` | Proxies in front of the app that add to `X-Forwarded-For`, so throttles see the visitor. Callers must not be able to bypass those proxies. |
| `SECURE_PROXY_HEADER` | empty | Header a proxy sets to `https`, for example `X-Forwarded-Proto`. |
| `CSRF_TRUSTED_ORIGINS` | empty | Comma-separated `https://` origins the site is served from. |
| `DJANGO_SECURE_COOKIES` | `False` | `True` sends session and CSRF cookies over HTTPS only. |
| `DJANGO_STATIC_MANIFEST` | `False` | `True` serves hashed, compressed static files. Run `collectstatic` first. |
| `DJANGO_SERVE_MEDIA` | `False` | `True` lets the app serve uploads with `DJANGO_DEBUG` off. Meant for local containers. |
| `BOOKS_CONTACT_EMAIL` | empty | Contact address sent in the `User-Agent` header. Open Library asks API clients to identify themselves and allows identified clients a higher request rate. |
| `BOOKS_HTTP_TIMEOUT` | `8` | Seconds before a single request to a book source is abandoned. |
| `BOOKS_SEARCH_DEADLINE` | `6` | Most seconds a search waits for all sources together. |
| `BOOKS_SEARCH_GRACE` | `2` | Once one source has answered, how many more seconds the others get. |
| `BOOKS_SOURCE_COOLDOWN` | `60` | Seconds a source that failed or timed out is skipped. |
| `BOOKS_API_RATE_LIMIT` / `BOOKS_API_RATE_WINDOW` | `60` / `60` | Requests per user per window (seconds) to the books API. |
| `LOGIN_ATTEMPT_LIMIT` / `LOGIN_IP_LIMIT` / `LOGIN_ATTEMPT_WINDOW` | `5` / `20` / `900` | Failed sign-ins allowed per username and per address within the window (seconds). |
| `INVITE_ATTEMPT_LIMIT` / `INVITE_ATTEMPT_WINDOW` | `10` / `900` | Wrong invite codes allowed per client address within the window (seconds). |
| `NEWS_CONTACT_EMAIL` | falls back to `BOOKS_CONTACT_EMAIL` | Contact address sent in the `User-Agent` header to the news sources. |
| `NEWS_HTTP_TIMEOUT` | `8` | Seconds before a single request to a news source is abandoned. |
| `NEWS_SOURCES` | `devto,freecodecamp,lobsters,hackernews` | Comma-separated news sources that `fetch_news` uses; empty turns them all off. |
| `NEWS_PLACEHOLDER_COVERS` | follows `DJANGO_DEBUG` | `True` shows a coloured stand-in cover on news cards that have no image (handy in development and demos); a production site shows none unless you turn it on. |
| `COMMENT_RATE_LIMIT` / `COMMENT_RATE_WINDOW` | `5` / `60` | Comments one person may post within the window (seconds) before being asked to slow down. |
| `VOTE_RATE_LIMIT` / `VOTE_RATE_WINDOW` | `30` / `60` | Votes one person may cast within the window (seconds). |
| `SAVE_RATE_LIMIT` / `SAVE_RATE_WINDOW` | `30` / `60` | Saves and unsaves within the window (seconds). |
| `REPORT_RATE_LIMIT` / `REPORT_RATE_WINDOW` | `10` / `3600` | Reports (comments and articles together) within the window (seconds). |

## Invite-only sign-up

VossieGram is meant for Eduvos IT students, so nobody can create an account without a single-use invite code. Signing in is unchanged; only sign-up asks for a code.

Create codes from the terminal:

```bash
python manage.py create_invites --count 5 --note "Cohort 2027" --expires-days 30
```

This prints one code per line (for example `K7MQ-3WXD`), up to 500 per run, and `--note` and `--expires-days` are optional. Codes can also be created and checked in the admin under *Invite codes*, which shows which are used, by whom and when. A code is 8 characters without look-alikes (no `I`, `O`, `0` or `1`), and it can be typed in any case, with or without the dash.

How it behaves:

- A code works once. It is redeemed in the same transaction that creates the account, using one conditional update, so two people cannot use the same code at the same moment. A sign-up that fails for another reason (for example, mismatched passwords) does not use the code up.
- Unknown, used and expired codes all get the same error, so a wrong guess reveals nothing.
- Wrong codes are counted per client address (10 per 15 minutes by default, see the settings table). Past the limit, sign-up answers `429` with a `Retry-After` header until the window ends, even for a valid code. Other sign-up mistakes and signing in are not affected.
- Accounts that already exist are unaffected. After pulling this feature, run `python manage.py migrate`.

## Points, levels and the leaderboard

Activity earns XP, and a user's level and leaderboard position are derived from it. Nothing about levels is stored, so the curve can be tuned later.

| Action | XP | Daily cap |
| --- | --- | --- |
| Share a photo | 10 | 5 posts |
| Receive a like from someone else | 2 | 20 likes |
| Vote on a news article | 1 | 10 votes |
| Comment on a news article | 2 | 10 comments |

How it behaves:

- XP lives in an append-only ledger (`points.XPAward`). Awards are made only by server code after the action has succeeded, and the amount comes from the rules table in `points/rules.py`, so a client can never ask for XP or choose an amount.
- Every award can carry a key (`post:<id>`, `like:<post>:<liker>`), and a user is awarded once per key. Unliking and liking again, or a repeated request, earns nothing extra, and liking your own post earns nothing. XP is never taken back when a like is removed.
- Voting on an article earns once per article (key `vote:<article>`), so clearing a vote and voting again, or switching between up and down, earns nothing extra, and clearing a vote earns nothing.
- Commenting earns once per comment (key `comment:<id>`). Replying to your own comment earns nothing, so a thread cannot be padded by talking to yourself, and deleting a comment does not give the XP back.
- Caps count per user and reason over a UTC calendar day. Under simultaneous requests a cap can be overshot by one; the once-per-key guarantee is exact.
- Level *n* starts at 100 × (*n* − 1)² XP: level 2 at 100, level 3 at 400, level 4 at 900, level 5 at 1,600.
- Deleting an account deletes its awards.

The leaderboard at `/leaderboard/` shows the top 25 for *This week* (from Monday 00:00 UTC) or *All time*. The XP shown is for the period, but a level always comes from all-time XP. Equal totals go to whoever reached them first, and inactive accounts are left out. Profiles show a level and progress bar, and the sidebar shows your own level and XP.

To add a way to earn XP, add a constant and a `Rule` in `points/rules.py`, then call `award(user, reason, key=...)` once the action has succeeded. After pulling this feature, run `python manage.py migrate`.

## Developer news

A server-side ingest pulls software-engineering articles from four public sources into the database. Each article is stored as metadata only (title, a short summary, image URL, author, date and a link) and always links back to its source; article text is never copied.

| Source | How | Notes |
| --- | --- | --- |
| [DEV](https://dev.to) | Public Forem API: the most popular articles of the past week | No key. Weekly "watercooler" and "retro" threads are skipped. A cross-post keeps its dev.to page and remembers its original address. |
| [freeCodeCamp](https://www.freecodecamp.org/news/) | RSS feed | The feed also carries article bodies; they are ignored. |
| [Lobsters](https://lobste.rs) | Public JSON for the hottest stories | Release announcements and text-only posts are skipped. The submitter is shown as the author only when Lobsters says they wrote the piece. |
| [Hacker News](https://news.ycombinator.com) | Official Firebase API: the top 30 stories | Ask HN and job posts are skipped. Stories have no tags or summaries, so only those whose title matches a topic are kept. |

Run it with `python manage.py fetch_news` (add `--source devto` to limit it; the option can be repeated). It is meant to be run on a schedule. Each source reports `fetched`, `created`, `updated`, `duplicates` and `skipped`, which always add up. One failing source is reported and the others carry on; the command exits with an error only if every source failed. `python manage.py news_smoke` fetches once from every source without storing anything, to check the live sources.

How it behaves:

- The same link from two sources is one article, kept by the higher-priority source (DEV, freeCodeCamp, Lobsters, Hacker News, in that order). Links are compared after removing tracking parameters, fragments, `www.` and trailing slashes.
- Re-running updates titles, summaries, images and topics, but never un-hides an article or changes which article a link belongs to. Articles can be hidden in the admin.
- Articles are filed under seven topics (web, python, devops, databases, security, ai, career) from the source's tags and whole words in the title. Matching favours precision: an article that fits no topic stays under *All* rather than getting a wrong one. The word lists are in `news/classify.py`, and each addition is backed by a real title in the tests.
- Sources are fetched in parallel with a timeout and a response size limit, and `NEWS_SOURCES` switches any of them off.
- Titles, summaries and images belong to their authors and sources. Before a public launch, check each source's terms for displaying its data.

After pulling the ingestion feature, and again after the votes and saved articles and after the comments, run `python manage.py migrate`.

### The Home feed

`/` shows the visible articles, Hot or New (see below), in a responsive grid (one, two or three columns) of cards, 20 to a page (`?page=N`; numbers out of range are clamped). Each card names its source and how long ago the article was published, links to the original in a new tab (`rel="noopener noreferrer"`, one link per card), and shows an optional summary, author, topic chips and cover image. Topics are a column on the right on wide screens, with a count for each, and a scrolling row on small ones; `?topic=python` filters, and an unknown topic shows everything. Images load lazily and send no referrer.

An article with no image gets a coloured stand-in cover with its source's initial only when `NEWS_PLACEHOLDER_COVERS` is on. By default that follows `DJANGO_DEBUG`, so a production site shows no stand-ins and such a card simply ends after its topics. `seed_demo` adds 24 synthetic articles (source *Demo*, linking to `example.com`) so a fresh clone has a full Home feed; `--reset` recreates only those and never touches real articles.

### Votes, saved articles and ranking

Each card has an action row: upvote (with its count), downvote and a save toggle. A vote works as a toggle: the first one is recorded, the same again clears it and the opposite switches it, and the database enforces one vote per person per article. The counters kept on each article are updated inside the database, and every way a vote can disappear (clearing it, deleting an account) is uncounted by a single receiver, so they stay exact; a counter can never go below zero. The buttons are plain forms with CSRF protection that return to the same card on the same page, and the endpoints answer `404` for unknown or hidden articles.

*Saved* (`/saved/`, in the personal part of the sidebar) lists what you saved, most recently saved first, with the same card and paging.

Home has two sorts. *Hot* (the default) orders the newest 300 articles of the chosen topic by `(votes + 1) / (age in hours + 2) ^ 1.5`, where votes is upvotes minus downvotes: with no votes it is exactly newest first, votes lift an article, and a net-downvoted article drops below everything unvoted. *New* is strictly newest first. The sort and topic are kept in every link (`?topic=python&sort=new&page=2`), the default sort is left out of addresses, and unknown values fall back to Hot. Voting also earns a little XP (see above), and `seed_demo` casts a few demo votes through the same service, earning no XP, so Hot differs from New on a fresh clone.

### Comments

Each card's comment icon (with the number of visible comments) opens the article's discussion at `/news/<id>/`: the card and its comments as threads, oldest first. A comment is plain text of at most 1,000 characters, always escaped, with line breaks kept. Replies go one level deep: a reply is only accepted for a visible top-level comment on the same article.

How it behaves:

- Posting is `POST`-only with CSRF protection, and the rules live in one service. At most 5 comments a minute per person (`COMMENT_RATE_LIMIT` and `COMMENT_RATE_WINDOW`; refused attempts do not use the allowance up), trimmed non-empty text, and the same words by the same person on the same article within five minutes are refused, deleted comments included. A problem comes back with the reason and what you wrote kept (`400`, or `429` with `Retry-After`), and success returns you to your comment.
- You can delete your own comment, with a confirmation that needs no JavaScript. Deletion is soft: replies stay under a `[deleted]` placeholder, a comment a moderator hid stays hidden, and anyone else's comment looks as if it does not exist. A removed comment without replies leaves no trace, and the text of a removed comment is never shown.
- The comment count on a card is worked out for the whole page in one query, so it cannot drift and the cost does not grow with the number of cards.
- Commenting earns a little XP (see above), and `seed_demo` adds a few conversations (a live exchange, a deleted comment with a reply, a hidden one) that earn none.
- Anyone signed in can report a comment or an article; see *Moderation* below.

## Moderation

Readers report a comment or an article with a reason (spam, abuse, off topic or other) and an optional note. A person can report an item once, cannot report their own comment, and can make 10 reports an hour.

Moderators work from `/moderation/`:

- The queue groups open reports by item, most reported first, then longest waiting.
- *Hide* takes the item out of view and closes its reports. *Dismiss* closes the reports and leaves the item alone.
- `/moderation/log/` lists every action, newest first, and can restore anything still hidden. A comment its author deleted is never restored.
- Nothing is hidden automatically however many reports it gets, so a group cannot silence someone by piling on. A person decides.

To make someone a moderator, open them in the admin, tick *Staff status* and add the permission *Can review reports and hide or restore comments and articles*. Superusers can already moderate. Everyone else gets a `404` from the moderation addresses.

Known limits: a moderator can rule on reports about their own content (the action is still logged), and changes made directly in the admin are not written to the moderation log.

## The library and its API

The library does not call third-party services from the browser. A server-side service queries the sources, normalises their different responses into one `Book` shape, and the pages and the API are both built on it.

| Source | What it provides | Notes |
| --- | --- | --- |
| [OpenStax](https://openstax.org) | Free, openly licensed college textbooks | The whole catalogue is fetched once and cached for a day. |
| [Open Library](https://openlibrary.org) | General books, with a textbook subject filter | Free to read only when the source marks a scan as public; borrowable books are labelled as such. |
| [Internet Archive](https://archive.org) | Open textbooks and openly licensed or public-domain books | Only the open-textbook and Gutenberg collections or items with a Creative Commons or public-domain licence are offered. Restricted (lending-only) items are always excluded. |
| [Project Gutenberg](https://www.gutenberg.org) via [Gutendex](https://gutendex.com) | Public-domain books with EPUB, HTML, PDF and text downloads | A volunteer-run service that is sometimes slow or unavailable. |

How a search behaves:

- Sources are queried in parallel. Once one has answered, the others get a short grace period, so a slow source costs a couple of seconds at most.
- A source that fails or is too slow is named on the page ("results may be incomplete") and skipped for a minute, so later searches do not wait for it.
- Results are interleaved across sources, the same book from two sources is shown once (keeping the copy you can read), and complete results are cached for an hour. Results that are missing a source are never cached.

### API

Both endpoints need a signed-in session (a JSON `401` otherwise) and are rate limited per user.

```text
GET /api/books/search?q=algebra&kind=textbooks&page=1
```

`kind` is `all` (default), `textbooks` or `free`; `page` is 1 to 50; `q` is at most 200 characters.

```json
{
  "query": "algebra",
  "kind": "textbooks",
  "page": 1,
  "total": 1140,
  "has_more": true,
  "unavailable": ["Project Gutenberg"],
  "results": [
    {
      "id": "openstax:algebra-1",
      "provider": "openstax",
      "external_id": "algebra-1",
      "title": "Algebra 1",
      "authors": ["OpenStax"],
      "is_textbook": true,
      "is_free": true,
      "access": "open",
      "cover_url": "https://assets.openstax.org/...",
      "read_url": "https://openstax.org/books/...",
      "downloads": [{"label": "PDF", "url": "https://assets.openstax.org/..."}]
    }
  ]
}
```

```text
GET /api/books/<source>/<id>        e.g. /api/books/openstax/algebra-1
```

Returns `{"book": {...}}` with the full record (description, licence, ISBNs, subjects). Errors are `{"error": "...", "message": "..."}` with status `400` (bad parameter), `401`, `404` (unknown book), `429` (`Retry-After` is set) or `502` (the source could not be reached).

Book information, covers and files belong to their owners and sources. Each book page names its source and shows the licence where the source provides one.

## Project layout

```text
config/     Django settings, URLs, ASGI application; database, Redis, logging, proxy and health modules
access/     invite codes: model, admin, sign-up throttle; create_invites command
points/     XP ledger and rules, levels, leaderboard page
news/       developer news: article model, source adapters (providers/), topic rules, ingest service, the Home feed with votes, saved articles, ranking and comments, reports and moderation; fetch_news and news_smoke commands
main/       accounts, profiles, the Campus photo feed, posts, likes, follows, search, settings; seed_demo command
chat/       conversations, messages page, websocket consumer
library/    book sources (providers/), the search service, API and pages; books_smoke command
templates/  shared layout (base.html), components, campus, profile, search, settings, sign-in
static/     favicon, small scripts, and the built stylesheet in static/dist
assets/     app.css, the stylesheet source
scripts/    capture_book_fixtures.py and capture_news_fixtures.py record real API responses for the tests
```

## Development

```bash
python manage.py test          # the full suite; it takes under a minute
python manage.py books_smoke   # one real search and detail call per book source (needs network)
python manage.py news_smoke    # one real fetch per news source, storing nothing (needs network)
python manage.py fetch_news    # fetch and store the latest articles (needs network)
```

- The tests never touch the network. The book-source adapters are tested against trimmed real responses recorded in `library/tests/fixtures` (re-record them with `scripts/capture_book_fixtures.py`). The news adapters work the same way, with fixtures in `news/tests/fixtures` recorded by `scripts/capture_news_fixtures.py`.
- A fast password hasher is used only when running `manage.py test`.
- GitHub Actions runs the suite on PostgreSQL and Redis and builds the image on every push. To do the same locally, set `DATABASE_URL` and `REDIS_URL` to throwaway services, because the tests empty the Redis database.
- Commits follow [Conventional Commits](https://www.conventionalcommits.org), and every behaviour change ships with a test.

## Security notes

- CSRF protection on every form; state-changing actions (like, follow, vote, save, comment, log out) accept `POST` only.
- Uploads are validated as images and capped at 5 MB.
- Third-party text is always escaped, and third-party URLs are only rendered when they are absolute `http(s)` URLs.
- Sign-in failures are throttled per username and per address; usernames and emails are unique ignoring case.
- Sign-up needs a single-use invite code, redeemed atomically with account creation; wrong codes are throttled per address and never say whether a code exists.
- XP is only awarded by server code, from a fixed rules table, once per action and capped per day; the ledger cannot be edited, so a client cannot give itself XP.
- Votes and saves are `POST`-only with CSRF protection, only visible articles can be voted on or saved, and the address to return to is only followed if it points at this site.
- Comments are `POST`-only with CSRF protection, plain text that is always escaped, rate limited per person, and only visible articles take them. Only a comment's author can delete it, and anyone else's looks as if it does not exist.
- Moderation needs a staff account with an explicit permission, is `POST`-only with CSRF protection for every action, and looks like a missing page to everyone else.
- Websocket messages take their sender from the authenticated session, never from the client, and are only accepted for conversations the user belongs to.
- News sources are fetched with a timeout and a response size limit, RSS is parsed with defusedxml (entity-expansion and external-entity attacks are refused), source errors never include request URLs, and only http(s) links and images are stored.
- Secrets live in the environment, not in the repository.

## Roadmap

Planned, not built yet: a game centre, a deployment, password reset by email, and a study assistant that answers questions using the library's book data.
