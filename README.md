# Student Marketplace — prototype

Main process: register -> log in -> post listing -> search -> message seller -> mark as sold.

## Run
    pip install -r requirements.txt
    python app.py
Open http://127.0.0.1:5000 . The database `marketplace.db` is created on first start from
`schema.sql` + `seed.sql`. Delete the file to reset the data.

Test accounts: aruzhan@kbtu.kz, dias@kbtu.kz, madina@kbtu.kz ... password `password123`.

## Tests
    python -m pytest -v      # 79 test cases, TC-01 ... TC-79

## Files
- app.py — routes (Flask), one function per user story (US-1 ... US-7)
- schema.sql — tables (users, categories, listings, messages, favourites, reviews), keys, constraints;  seed.sql — test data
- templates/ — HTML pages (_ui.html = inline SVG icons, listing card, category sections)
- test_app.py — automated tests

## Favourites (US-8)
Heart button on every card and listing page; `/favourites` shows saved items grouped by category. Heart toggles add/remove (table `favourites`).

## Photos
Add a photo when selling (and replace / remove it on the Edit page). Allowed: JPG, PNG, WEBP, GIF, up to 5 MB.
The file is saved in `static/uploads/` under a random name; the database keeps only the path (`listings.image_path`).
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
- Login brute-force protection: 5 wrong passwords for an email → locked for 15 minutes (table `login_attempts`, HTTP 429).
- Messages: max 5 per minute per user, max 1000 characters; a seller can reply only to users who wrote about the listing.
- CSRF protection: every POST form carries a secret per-session token (`csrf_token`), requests without it get HTTP 400.
- `next` redirect after login is limited to local paths (no open redirect).

## Analytics (Stats page)
`/stats` (link "Stats" in the menu) shows live numbers from the database: listings by status, active listings with
average / lowest / highest price per category, top 3 listings saved to favourites, totals. The SQL is in `get_stats()` in `app.py`.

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

## Continuous integration
GitHub Actions (`.github/workflows/tests.yml`) runs all tests on every push and pull request and fails if coverage is below 95%:
    python -m pytest -v --cov=app --cov-report=term-missing --cov-fail-under=95
- TC-78 ... TC-79 — session cookie flags (HttpOnly, SameSite) and security headers.

## Cookie protection
- Session cookie `sm_session`: `HttpOnly` (JS cannot read it), `SameSite=Lax` (not sent on cross-site POST), `Secure` when `COOKIE_SECURE=1` (set it when running over HTTPS).
- Session lasts 2 hours of inactivity (`PERMANENT_SESSION_LIFETIME`); logout clears it.
- Headers: `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Content-Security-Policy`, `Referrer-Policy`, `Cache-Control: no-store` on private pages, HSTS when Secure is on.
- Set a real `SECRET_KEY` env variable in production; debug mode only with `FLASK_DEBUG=1`.

## Backup of the database (backup.py)

All site data is in one file, `marketplace.db`. `backup.py` saves copies of it into the `backups/` folder.

- `python backup.py` - one backup now
- `python backup.py --every 10 --keep 50` - a backup every 10 minutes, keep the 50 newest
- `python backup.py --list` - show all backups
- `python backup.py --restore backups/<file>` - restore the database from a backup

Before restoring, the current database is saved as one more backup.
