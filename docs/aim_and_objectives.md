# Aim and objectives

## Problem and users
**Users:** KBTU students who want to sell or buy used textbooks, lecture notes, electronics, clothes, dorm items and small services.

**Problem:** today this happens in noisy Telegram / Instagram chats or on big sites like OLX, where sellers are strangers.
It is hard to find items for a specific course, there is no trust between buyer and seller, and scam links are common.

## Aim
To build a safe web marketplace where only verified KBTU students can post, find and buy items from each other on campus.

## Objectives (each one can be checked)
1. Only users with an `@kbtu.kz` email and a valid Student ID (format `24B031936`) can register.
2. A student can post a listing with a photo in under 1 minute and mark it as sold.
3. Search works by keyword, category, max price, condition and course code (e.g. `MATH101`).
4. Buyers and sellers can message each other, and a buyer can leave a 1–5 star review after a real deal.
5. The site works in English, Russian and Kazakh, and an administrator can block users and remove listings.

## How we check them
| Objective | Check |
|---|---|
| 1 | Register with `test@gmail.com` → refused; with `name@kbtu.kz` → account created (tests TC-01, TC-17, TC-19) |
| 2 | Post a listing with a photo → it appears on the home page; "Mark as sold" → it leaves search (TC-05, TC-09, TC-40) |
| 3 | Search "book", filter by category / price / course (TC-07, TC-49, TC-60) |
| 4 | Message the seller, mark as sold, leave a review (TC-08, TC-52 … TC-59) |
| 5 | Switch EN / RU / KK in the menu (TC-91); admin blocks a user (TC-84 … TC-89) |
