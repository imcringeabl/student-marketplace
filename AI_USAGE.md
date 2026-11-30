# AI usage — Student Marketplace (Team 11)

Rule we followed: AI can suggest code or text, but a team member must understand it, check it and be able to explain it.
Nothing is committed only because "AI said so".

## Tools
| Tool | Who used it |
|---|---|
| Claude (Anthropic) | 24B031831 (Architecture & Security) |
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

## 24B031676 — Testing, Analytics & Integration
_To be filled by the member._

## What we never gave to AI
Real passwords, real student data or API keys. Demo accounts in `seed/seed.sql` use the demo password `password123` only.
