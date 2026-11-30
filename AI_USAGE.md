# AI usage — Student Marketplace (Team 11)

Rule we followed: AI can suggest code or text, but a team member must understand it, check it and be able to explain it.
Nothing is committed only because "AI said so".

## Tools
| Tool | Who used it |
|---|---|
| Claude (Anthropic) | 24B031831 (Architecture & Security) |
| Claude (Anthropic) | 24B031676 (Testing, Analytics & Integration) |
| _add your tool here_ | other team members — see the sections below |

## 24B031831 — Architecture & Security (Claude)
| Task | What AI gave | What we checked or changed |
|---|---|---|
| Admin panel (`admin_required`, block / hide / delete, `admin_log`) | Help writing the routes and `admin.html` from our plan | Roles and rules were decided by us (admin cannot be blocked, a blocked user also loses the open session, every action is logged). Checked by hand as guest / student / admin and with tests TC-84 … TC-89. |
| Rate limiter per IP | Sliding-window code | We chose the limits for each page so normal use is not blocked; checked that the 11th login in a minute gets HTTP 429 (TC-80 … TC-82). Decided not to trust `X-Forwarded-For` from the client. |
| Session cookie and security headers | List of Flask cookie settings and headers | Kept `Secure` off by default so local http works (`COOKIE_SECURE=1` for HTTPS); checked flags and headers in browser DevTools and tests TC-78, TC-79. |
| Security review of login redirect | Found that `/\evil.com` passed the `safe_next()` check | Reproduced it by hand, fixed the check, added TC-90. |
| Repository repair after an overwrite | Showed that a web upload replaced `app.py` with an old version (−742 lines) and helped merge the EN/RU/KZ translations back | We decided to keep our teammate's translations; checked all tests pass and GitHub Actions is green after the push. |
| Project structure and documents | Moving code to `src/`, demo data to `seed/`, `.env.example`, drafts of `docs/` and the use-case / architecture diagrams | Checked every path still works (`python src/app.py`, all tests), and checked the diagrams against the real tables and routes. |

## 24B031936 — Data & Database
_To be filled by the member: tool, task, what AI gave, what you checked or changed._

## 24B031765 — System Analysis & Requirements
_To be filled by the member._

## 24B031702 — Application & Development
_To be filled by the member._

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
