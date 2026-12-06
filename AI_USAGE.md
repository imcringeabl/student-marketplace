# AI usage — Student Marketplace (Team 11)

Rule we followed: AI can suggest code or text, but a team member must understand it, check it and be able to explain it.
Nothing is committed only because "AI said so".

## Tools
| Tool | Who used it |
|---|---|
| Claude (Anthropic) | 24B031831 (Architecture & Security) |
| Claude (Anthropic) | 24B031676 (Testing, Analytics & Integration) |
| Claude (Anthropic) | 24B031702 (Application & Development) |
| Claude (Anthropic) | 24B031936 (Data & Database) |
| ChatGPT (OpenAI)   | 24B031765 (System Analysis & Requirements) |

## 24B031831 — Architecture & Security (Claude)
| Task | What AI gave | What we checked or changed |
|---|---|---|
| Admin panel (`admin_required`, block / hide / delete, `admin_log`) | Help writing the routes and `admin.html` from our plan | Roles and rules were decided by us (admin cannot be blocked, a blocked user also loses the open session, every action is logged). Checked by hand as guest / student / admin and with tests TC-84 … TC-89. |
| Rate limiter per IP | Sliding-window code | We chose the limits for each page so normal use is not blocked; checked that the 11th login in a minute gets HTTP 429 (TC-80 … TC-82). Decided not to trust `X-Forwarded-For` from the client. |
| Session cookie and security headers | List of Flask cookie settings and headers | Kept `Secure` off by default so local http works (`COOKIE_SECURE=1` for HTTPS); checked flags and headers in browser DevTools and tests TC-78, TC-79. |
| Security review of login redirect | Found that `/\evil.com` passed the `safe_next()` check | Reproduced it by hand, fixed the check, added TC-90. |
| Repository repair after an overwrite | Showed that a web upload replaced `app.py` with an old version (−742 lines) and helped merge the EN/RU/KZ translations back | We decided to keep our teammate's translations; checked all tests pass and GitHub Actions is green after the push. |
| Project structure and documents | Moving code to `src/`, demo data to `seed/`, `.env.example`, drafts of `docs/` and the use-case / architecture diagrams | Checked every path still works (`python src/app.py`, all tests), and checked the diagrams against the real tables and routes. |
| Gap check before the final | Compared the repo with the final requirements: admin panel had no Create, the admin page was English only | Added categories CRUD and admin role switch; decided the rules ourselves (non-empty category is not deleted, admin cannot change his own role, blocked student cannot become admin). Tests TC-101 … TC-106, checked by hand in EN / RU / KZ. |
| Moderation audit | Showed that a hidden listing still opened by direct link and could get messages and favourites, and the owner could mark it sold | Reproduced it in the browser as guest / student / owner / admin, closed it (404 for others, owner and admin still see it with a notice), tests TC-107 … TC-109. |
| Login lock and logout | Pointed out that 5 wrong passwords from anyone locked the admin out, and that logout by GET can be triggered from another site | Changed the lock to email + IP (5) plus all IPs (20) and logout to a POST form; tests TC-110 … TC-112. |
| CSP without inline scripts | Moving the inline JS (`confirm`, message bubble, photo preview) to `static/js/app.js` | Removed `'unsafe-inline'` from `script-src`, checked in the browser console that there are no CSP errors and that delete confirmations still work. |
| RU / KZ texts for admin and security messages | Draft translations | Checked the texts on the pages myself; test TC-113 checks all languages have the same keys. |

## 24B031936 — Data & Database
| Task | What AI gave | What I checked or changed |
|---|---|---|
| Database tables and `favourites` | First version of the tables, demo data and the SQL for favourites | Opened the database in DB Browser for SQLite, fixed the key names in the query (`user_id`, `listing_id`, not `id`), tested by hand that UNIQUE and FOREIGN KEY reject wrong rows. |
| Safe database update and sorting / filter | Code for `update_schema()` and the two drop-down lists on the main page | Ran the site and checked that it works; ran all tests (51 passed at that time). |
| Test error on Windows | Explanation of `PermissionError` (database file still open) | Added `db.close()` in test_tc03 myself and ran pytest again: no error. |
| Backup script (`backup.py`) and tests | `backup.py` and `test_backup.py` | Read the code, chose a copy every 10 minutes and the 50 newest copies, ran the tests TC65–TC67, made the pull request. Noticed that my first pull request would delete 224 lines of my teammates and replaced it with one that only adds files. |
| ER diagram | Drawing of all 8 tables from `schema.sql` | Compared every table, key and link with `schema.sql`. |

## 24B031765 — System Analysis & Requirements
24B031765 — System Analysis & Requirements (ChatGPT)

Task	What AI gave	What I checked or changed
Seller Ratings	Help with implementing the 1–5 star rating system and validation rules	Checked that ratings are limited to 1–5 stars and that users cannot rate their own listings.
Written Feedback	Suggestions for adding written comments to seller reviews	Checked that feedback is connected to the correct seller and listing and is displayed correctly.
Review Uniqueness	Suggestions for preventing duplicate reviews and adding database constraints	Checked the uniqueness rule to ensure that one user cannot submit multiple reviews for the same listing.
Email Verification	Help with generating verification tokens, email confirmation and account verification	Reviewed the registration and login flow, token expiration and restrictions for unverified accounts. SMTP delivery still requires testing with configured email credentials.
Requirements and Integration	Help with organizing feature requirements and explaining how features work together	Compared the features with the project requirements and reviewed how they fit into the Student Marketplace application.

What I never gave to AI: Real passwords, private student information, API keys or personal account credentials. I reviewed the suggestions and checked that I could explain the main feature logic.
## 24B031702 — Application & Development
| Task | What AI gave | What I checked or changed |
|---|---|---|
| Multi-language EN / RU / KZ | `TRANSLATIONS` dictionary, `get_lang()`, `t()` and the `/lang/<code>` route; later all notifications (login, registration, listings, reviews, admin) moved to `t()` keys | Checked language choice with `Accept-Language` values `ru-RU`, `kk-KZ`, `en-US`, `fr-FR` (unknown language falls back to English) and that the cookie wins over the browser. Kept the English texts identical to the old ones so the existing tests do not change. Test checks that all three languages have the same keys and the same `{placeholders}`. Templates: language switcher in `base.html`; hard-coded English in `_ui.html`, `index.html`, `listing.html`, `new_listing.html`, `my_listings.html`, `favourites.html`, `inbox.html`, `seller.html`, `stats.html` and `admin.html` replaced with `t()` keys. RU and KZ texts were drafted by AI; reviewed by <who>. |
| Full translation of the remaining pages (PR #4) | Remaining English strings moved to `t()` keys: flash and validation messages, photo limits, category names, search result blocks; a new `error.html` for translated error pages; tests tc118–tc121 | Ran the whole suite (124 passed) and switched the running app to RU and KK by hand. tc118 checks that every key used in the code exists, tc119 that pages in RU/KK have no English text left. The change touches 13 files and adds `error.html`; the other files stayed as they were. |
| Git workflow for the PR | Steps to clone the repo, create the `feature/full-i18n` branch, copy my work into it and open a pull request; the PR description | `git status` showed 33 changed files. I compared with `git diff --stat --ignore-cr-at-eol` and found that 20 of them differed only in line endings (LF vs CRLF), so I restored them with `git restore` and committed only the real changes. GitHub Actions passed before review. Lesson: check what a diff really contains before committing it. |
| Message filter (links, bad words) | `message_problem()`, URL regex and a list of banned word stems | Tested with normal and bad messages and found false positives in the first version: an e-mail like `name@kbtu.kz`, "Scunthorpe", "Hi.Me", and the normal Kazakh word "жалбақтайды". Fixed them (regex ignores e-mails, Latin stems match only at the start of a word, removed one stem), one test for each case. The filter runs after the length and rate-limit checks, so the existing limit of 5 messages per minute still works. |
| Merging into the full app | A version of `app.py` built from an old GitHub file, which did not contain admin, reviews, inbox or the rate limiter | I noticed the missing features by comparing with the README and the tests, found the full version in `git log` (commit `50e9ef7`) and put the language and filter code on top of it. Lesson: look at `git diff` before replacing a file with AI output. |

## 24B031676 — Testing, Analytics & Integration (Claude)
| Task | What AI gave | What I checked or changed |
|---|---|---|
| Automated tests (pytest) | Drafts of test cases from our acceptance criteria | Ran every test on my Windows laptop. Found that TC-03 crashed on Windows (the test did not close the database connection, `PermissionError`) and fixed it with `db.close()` (BUG-02). For each new test I broke the code on purpose (removed the owner check, the title limit, the filter by user …) and checked that exactly that test turns red, then restored the code. |
| Stats page (`get_stats()`, `/stats`) | SQL with `COUNT`, `AVG`, `MIN`, `MAX`, `GROUP BY`, `LEFT JOIN` and the template | Checked the numbers by hand: Books = 4,500 + 2,000 + 7,000 + 3,000 + 4,000 + 4,000 = 24,500 / 6 = 4,083 ₸ — the same as on the page. Added the "Stats" link to the menu myself. Tests TC-32, TC-33. |
| BUG-03 (long title broke the page on phones) | The fix in three places: CSS `overflow-wrap`, `maxlength="100"`, server check | I found the bug myself on my iPhone, retested it after the update (still there), applied the fix, and checked before / after on the phone. Asked to also check titles on Edit, not only on create. Test TC-34. |
| Phone testing and bug list | Checklist of what to test on a phone | Did the whole test on my iPhone myself. Closed BUG-01 as "not a bug" after a retest showed the @ keyboard. |
| Integration | Help to merge teammates' files when an upload overwrote my Stats link and the BUG-03 fix | Decided the merge order (my changes last), checked all tests pass after each merge and that the site works in a browser with CSRF on. |
| Security tests TC-96 … TC-100 | Ideas for attacks: XSS, SQL injection, user enumeration, hash leak, path traversal | Checked each one really catches its bug: showed the title with the `safe` filter (TC-96 red), glued the search and login text into SQL (TC-97 red), gave a different error for unknown emails (TC-98 red), printed `password_hash` on `/admin` (TC-99 red), saved the photo under the user's file name (TC-100 red). After restoring the code: 103 passed, coverage 97.7 %. |

## What we never gave to AI
Real passwords, real student data or API keys. Demo accounts in `seed/seed.sql` use the demo password `password123` only.
