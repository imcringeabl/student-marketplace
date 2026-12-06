# Student Marketplace

[![Tests](https://github.com/imcringeabl/student-marketplace/actions/workflows/tests.yml/badge.svg)](https://github.com/imcringeabl/student-marketplace/actions/workflows/tests.yml)

| | |
|---|---|
| **Lecture time** | Monday 16:00–19:00 |
| **Group** | 11 — Student Marketplace |
| **Team** | Team 11 |
| **Project** | Student Marketplace — a buy and sell platform for KBTU students |

## Team and contribution

| Student ID | GitHub | My contribution |
|---|---|---|
| 24B031831 | [imcringeabl](https://github.com/imcringeabl) | Architecture & Security: base structure (Flask + SQLite, schema), CSRF, session cookie protection, security headers, rate limiter per IP, secret key outside the code, admin panel (users, roles, listings, categories CRUD) with audit log, moderation (hidden listings / blocked sellers closed), login lock per email + IP, logout by POST, CSP without inline scripts, translated security and admin texts, open-redirect fix, project structure (`src/`, `seed/`, `docs/`, `.env.example`) |
| 24B031936 | [lya33at](https://github.com/lya33at) | Data & Database: database backup and restore (`backup.py` + tests), ER diagram, README |
| 24B031765 | [Zhanaiym444](https://github.com/Zhanaiym444) | System Analysis & Requirements: problem, users and requirements, competitor analysis and SWOT (`docs/`) |
| 24B031702 | [bekbossynminsiz](https://github.com/bekbossynminsiz) | Application & Development: multi-language EN / RU / KZ, message filter (links, profanity) |
| 24B031676 | [altyn26](https://github.com/altyn26) | Testing, Analytics & Integration: automated tests (TC-01 … TC-83), security tests TC-96 … TC-100, GitHub Actions CI with coverage + README badge, validation, photos, reviews, stats page |

## What the system does
A web marketplace where only verified KBTU students (`@kbtu.kz` email + Student ID) buy and sell used textbooks, notes,
electronics, clothes, dorm items and services on campus.
Main process: **register → log in → post listing with photo → search → message the seller → mark as sold → rate the seller.**

## How to run
Needs Python 3.10+ and Git.

    git clone https://github.com/imcringeabl/student-marketplace.git
    cd student-marketplace
    pip install -r requirements.txt
    cp .env.example .env          # optional: put your own SECRET_KEY there (Windows: copy .env.example .env)
    python src/app.py

Open http://127.0.0.1:5000 . The database `src/marketplace.db` is created on first start from `src/schema.sql` + `seed/seed.sql`.
Delete the file to reset the data.

Demo accounts (demo data only, not real passwords):
- student: `aruzhan@kbtu.kz` / `password123` (also dias@, madina@ … @kbtu.kz)
- admin: `admin@kbtu.kz` / `password123`

Tests:

    python -m pytest -v      # 116 tests: TC-01 ... TC-113 + 3 backup tests

## Demo components

| Component | Status | What is done | Code |
|---|---|---|---|
| 5+ functions | ✅ Works | Register / log in (@kbtu.kz), post / edit / delete listing with photo, messages + inbox, favourites, mark as sold + seller reviews, stats page | [src/app.py](src/app.py) |
| Multi-language | ✅ Works | EN / RU / KZ switch in the top menu (saved in a cookie, browser language by default); menu, home, search, login, register and chat translated | `TRANSLATIONS`, `/lang/<code>` in [src/app.py](src/app.py) |
| Search | ✅ Works | Keyword, category, max price, condition, course code; sort by price, newest, best-rated sellers | `index()` in [src/app.py](src/app.py) |
| Admin panel | ✅ Works | `/admin`, only for admins (403 for students): full CRUD for categories, give / take admin role, block / unblock users, hide / show / delete listings, search, audit log; EN / RU / KZ | `admin_required` in [src/app.py](src/app.py), [admin.html](src/templates/admin.html) |

## Project structure

    src/            the code: app.py (Flask), backup.py, schema.sql, templates/, static/
    seed/           demo data: seed.sql (categories, 10 students + admin, listings, messages)
    tests/          automated tests (pytest)
    docs/           aim, objectives, competitor analysis, SWOT, use-case / ER / architecture diagrams
    .env.example    settings you can put in .env (the real .env is never committed)
    AI_USAGE.md     which AI tools we used and what we checked
    .github/        GitHub Actions: tests + coverage on every push

## Files
- `src/app.py` — routes (Flask), one function per user story (US-1 ... US-8), security, admin, i18n
- `src/schema.sql` — tables (users, categories, listings, messages, favourites, reviews, login_attempts, admin_log), keys, constraints
- `seed/seed.sql` — demo data
- `src/templates/` — HTML pages (`_ui.html` = inline SVG icons, listing card, category sections)
- `tests/test_app.py`, `tests/test_backup.py` — automated tests

## Favourites (US-8)
Heart button on every card and listing page; `/favourites` shows saved items grouped by category. Heart toggles add/remove (table `favourites`).

## Photos
Add a photo when selling (and replace / remove it on the Edit page). Allowed: JPG, PNG, WEBP, GIF, up to 5 MB.
The file is saved in `src/static/uploads/` under a random name; the database keeps only the path (`listings.image_path`).
The file type is checked by its first bytes, not by its name, so a renamed text file is rejected.
When a listing is deleted or its photo is replaced, the old file is deleted too.

## Messages (inbox)
- Round message button in the bottom-right corner of every page (when logged in). A red badge shows the number of unread messages.
- If someone wrote to you, a bubble appears above the button: "You have N new messages" (it can be closed; it comes back when a new message arrives).
- `/inbox` lists all conversations (listing + other person, last message, number of new messages). Click one to open the listing chat.
- `messages.is_read`: new message = 0; it becomes 1 when the receiver opens the listing page. New messages are marked "New" on that visit.
- An old `marketplace.db` is upgraded automatically at start (`migrate_db()` adds `image_path` and `is_read`); existing data is kept.

## Ratings and feedback (reviews)
- After a listing is marked **sold**, a buyer gives the seller 1-5 stars and optional written feedback (max 500 characters) on the listing page.
- Fraud protection: only a student who **messaged the seller about that item** can review, only once per listing, never the seller themselves (table `reviews`: UNIQUE (listing_id, reviewer_id), CHECK rating 1-5, CHECK seller <> reviewer).
- The average rating and number of reviews appear on every listing card and listing page; `/seller/<id>` shows the seller profile: average, star distribution, all feedback, sold count, active listings.
- Home page: sort "Best-rated sellers".

## Campus features (what makes it different from OLX / Kaspi)
- **Course tag** (`listings.course`, e.g. MATH101): "Any course" filter on the home page and clickable tag on the listing, so a student finds books and notes for exactly their course.
- **Pickup place** (`listings.pickup_place`, e.g. Library, Dorm 2): where on campus to meet.
- Only verified `@kbtu.kz` students trade; every seller has a public trust profile.
- An old `marketplace.db` is upgraded automatically (`migrate_db()` adds `course` and `pickup_place`, `update_schema()` adds `reviews`); data is kept.

## Security
- Registration only with `@kbtu.kz` email; student ID must match `24B031936` format.
- Password policy: min 8 characters, at least one letter and one digit (stored as hash).
- Login brute-force protection (table `login_attempts`, HTTP 429): 5 wrong passwords for one email from one IP, or 20 from all IPs together, lock the login for 15 minutes. A stranger cannot lock someone else's account from his own computer.
- Logout is a POST form with CSRF token, so a link on another site cannot log a user out.
- Hidden listings and listings of blocked students open only for the owner and admins (404 for everyone else); nobody can message, save or review them, and the owner cannot mark a hidden listing as sold.
- Messages: max 5 per minute per user, max 1000 characters; a seller can reply only to users who wrote about the listing.
- CSRF protection: every POST form carries a secret per-session token (`csrf_token`), requests without it get HTTP 400.
- `next` redirect after login is limited to local paths (no open redirect; `//` and `\` are refused).

## Multi-language (EN / RU / KZ)
- Switch in the top menu: EN · RU · KK (`/lang/<code>`, saved in the `lang` cookie for 1 year, HttpOnly + SameSite).
- Without a choice the browser language is used (`Accept-Language`), otherwise English.
- All texts are in `TRANSLATIONS` in `src/app.py`; templates use `{{ t('key') }}`. Missing key → English text.

## Message filter
- Messages with links (`http://`, `www.`, `t.me/`, `site.kz` ...) are rejected: protects students from phishing / scam links.
- Messages with profanity (EN / RU / KZ word stems, punctuation ignored) are rejected.
- Together with the existing limits: max 1000 characters, max 5 messages per minute.

## Admin panel
- `/admin` (link "Admin" in the menu, visible only to admins). Access: `users.is_admin = 1`; guests go to login, other students get 403.
- Users: search, block / unblock, give / take the admin role. A blocked student cannot log in, is logged out on the next request, and their listings and profile are closed. Admins cannot be blocked; an admin cannot change his own role (so at least one admin always stays); a blocked student cannot be made admin.
- Listings: hide / show (moderation) or delete (photo file is deleted too).
- Categories (CRUD): add, rename, delete. Names are 2–40 characters and unique (letter case ignored); a category with listings cannot be deleted.
- The whole panel and its messages are translated (EN / RU / KZ).
- Audit log: every admin action is saved in table `admin_log` (who, what, target, time); the last 20 are shown on the page.
- All admin actions are POST forms with CSRF token. An old `marketplace.db` gets `is_admin` / `is_blocked` columns automatically, but the admin account is in `seed.sql`, so delete the old DB once to create it.

## Analytics (Stats page)
`/stats` (link "Stats" in the menu) shows live numbers from the database: listings by status, active listings with
average / lowest / highest price per category, top 3 listings saved to favourites, totals. The SQL is in `get_stats()` in `src/app.py`.

## Testing (Altyngul)
- TC-01 ... TC-24 — main process, favourites, security (team).
- TC-25 ... TC-34 — logout, validation, search, messages privacy, 404, analytics, title length (BUG-03).
- TC-35 ... TC-38 — edit / delete listing: owner can, other users get 403.
- TC-39 — CSRF: POST without a valid token is rejected (400).
- TC-40 ... TC-44 — photos: upload, fake image rejected, no photo, replace / remove, file deleted with the listing.
- TC-45 ... TC-48 — messages: unread counter, opening marks as read, inbox shows only my chats, inbox needs login.
- TC-49 ... TC-51 — sorting, condition filter, schema update keeps users.
- TC-52 ... TC-59 — reviews: buyer can review a sold item; not before sale; seller cannot review self; stranger cannot; one per deal; rating 1-5; login + CSRF; averages on seller page and cards.
- TC-60 ... TC-62 — course / pickup place saved and filtered; invalid course rejected; sort by best-rated sellers.
- TC-63 ... TC-72 — old DB upgrade, image type by bytes, too big photo, register validation, safe `next` redirect, message edge cases, invalid category, edit validation, 404s, inbox grouping.
- TC-73 — end-to-end: register -> post listing with photo -> search -> message -> reply -> mark as sold -> Stats.
- TC-74 — sort / filter ignore bad values (SQL injection attempt does nothing).
- TC-75 ... TC-77 — review text too long, campus fields validation (create + edit), registration page.
- TC-78 ... TC-79 — session cookie flags (HttpOnly, SameSite) and security headers.
- TC-80 ... TC-82 — rate limiter: login per IP, registration, sliding window per IP.
- TC-83 — secret key: not hardcoded, persisted, weak key from env refused.
- TC-84 ... TC-89 — admin panel: needs login, students get 403, admin sees panel, blocked user cannot log in and is logged out, admin cannot be blocked, hide / delete listing.
- TC-90 — `next` with a backslash (`/\evil.com`) is not an open redirect.
- TC-91 ... TC-94 — language switch EN / RU / KZ, unknown language ignored, browser language used, messages with links or profanity rejected.
- TC-95 — `.env` file is loaded, a real environment variable wins.
- TC-101 ... TC-106 — admin: categories create / rename / delete, name rules, non-empty category kept, students get 403, give / take admin role, own role and blocked users protected.
- TC-107 ... TC-109 — moderation: hidden listing is 404 for others (no messages, no favourites), owner and admin still see it, owner cannot mark it sold; blocked seller's listing and profile are closed.
- TC-110 ... TC-111 — login lock: a stranger cannot lock the admin out; brute force over many IPs is still locked.
- TC-112 — logout only by POST; CSP has no `unsafe-inline` scripts and templates have no inline JS.
- TC-113 — admin panel and security messages in RU / KZ; all languages have the same keys.
- TC-96 ... TC-100 — security: XSS in a title / description / message is shown as text; SQL injection in search and login does nothing; login gives the same answer for a wrong password and an unknown email (no user enumeration); password hashes never appear on any page, even `/admin`; an uploaded file named `../../evil.png` is saved under a random name inside `uploads/` only (no path traversal).

## Continuous integration
GitHub Actions (`.github/workflows/tests.yml`) runs all tests on every push and pull request and fails if coverage is below 95%:
    python -m pytest -v --cov=app --cov-report=term-missing --cov-fail-under=95

## Cookie protection
- Session cookie `sm_session`: `HttpOnly` (JS cannot read it), `SameSite=Lax` (not sent on cross-site POST), `Secure` when `COOKIE_SECURE=1` (set it when running over HTTPS).
- Session lasts 2 hours of inactivity (`PERMANENT_SESSION_LIFETIME`); logout (POST) clears it.
- Headers: `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Content-Security-Policy` (`script-src 'self'`: all JS is in `static/js/app.js`, no inline scripts), `Referrer-Policy`, `Cache-Control: no-store` on private pages, HSTS when Secure is on.
- Rate limiter per IP (sliding window, `RATE_LIMITS` in `src/app.py`), answers HTTP 429 + `Retry-After`:
  login 10/min, register 5 per 10 min, new listing 10 per 10 min, any other POST 30/min, any page 120/min.
  Complements the per-email login lock: one IP can no longer try passwords on many emails.
- Secret key (signs the session cookie): never in the code. Taken from the `SECRET_KEY` env variable
  (min 32 chars, otherwise the app refuses to start); if it is not set, a random 256-bit key is generated once
  and kept in `src/instance/secret_key` (file mode 600, in `.gitignore`).
  Generate one: `python -c "import secrets; print(secrets.token_hex(32))"`.
- Debug mode only with `FLASK_DEBUG=1`.

## Backup of the database (backup.py)

All site data is in one file, `marketplace.db`. `backup.py` saves copies of it into the `src/backups/` folder.

- `python src/backup.py` - one backup now
- `python src/backup.py --every 10 --keep 50` - a backup every 10 minutes, keep the 50 newest
- `python src/backup.py --list` - show all backups
- `python src/backup.py --restore backups/<file>` - restore the database from a backup

Before restoring, the current database is saved as one more backup.
