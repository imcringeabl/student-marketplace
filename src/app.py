import hmac
import os
import re
import secrets
import sqlite3
import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import timedelta
from functools import wraps

from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from markupsafe import Markup
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))        # src/
ROOT_DIR = os.path.dirname(BASE_DIR)                          # project root
DB_PATH = os.path.join(BASE_DIR, "marketplace.db")
SEED_PATH = os.path.join(ROOT_DIR, "seed", "seed.sql")       # demo data lives in seed/


def load_env_file(path):
    """Read KEY=value lines from a .env file into os.environ (real environment variables win).
    The real .env is in .gitignore; .env.example shows which keys exist."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env_file(os.path.join(ROOT_DIR, ".env"))

app = Flask(__name__)


# ---------- secret key ----------
# The secret key signs the session cookie: whoever knows it can forge a login as any user.
# So it is never written in the code. Order: 1) SECRET_KEY env variable, 2) a random key
# generated once and kept in instance/secret_key (this file is in .gitignore, never committed).
SECRET_KEY_FILE = os.path.join(BASE_DIR, "instance", "secret_key")
MIN_SECRET_LEN = 32


def load_secret_key():
    key = os.environ.get("SECRET_KEY", "").strip()
    if key:
        if len(key) < MIN_SECRET_LEN:
            raise RuntimeError(f"SECRET_KEY is too short: use at least {MIN_SECRET_LEN} characters "
                               "(python -c \"import secrets; print(secrets.token_hex(32))\").")
        return key
    if os.path.exists(SECRET_KEY_FILE):
        with open(SECRET_KEY_FILE, encoding="utf-8") as f:
            key = f.read().strip()
        if len(key) >= MIN_SECRET_LEN:
            return key
    key = secrets.token_hex(32)                       # 256 random bits
    os.makedirs(os.path.dirname(SECRET_KEY_FILE), exist_ok=True)
    fd = os.open(SECRET_KEY_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)   # only the owner can read it
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(key)
    return key


app.secret_key = load_secret_key()

# ---------- photo upload settings ----------
UPLOAD_DIR = os.path.join(BASE_DIR, "static", "uploads")   # photos are saved here, the DB keeps only the path
MAX_PHOTO_MB = 5
app.config["MAX_CONTENT_LENGTH"] = MAX_PHOTO_MB * 1024 * 1024

# ---------- security settings ----------
ALLOWED_EMAIL_DOMAIN = "kbtu.kz"                      # only university accounts
STUDENT_ID_RE = re.compile(r"^\d{2}[A-Z]\d{6}$")      # e.g. 24B031936
PASSWORD_MIN_LEN = 8
MAX_LOGIN_FAILS = 5            # failed logins per email from one IP ...
MAX_LOGIN_FAILS_ANY_IP = 20    # ... and per email from all IPs together ...
LOGIN_WINDOW_MIN = 15          # ... within this many minutes, then login is locked for that time
CATEGORY_NAME_MIN, CATEGORY_NAME_MAX = 2, 40
MAX_MESSAGES = 5               # messages a user may send ...
MESSAGE_WINDOW_SEC = 60        # ... within this many seconds
MAX_MESSAGE_LEN = 1000
MAX_REVIEW_LEN = 500          # feedback text under a rating
MAX_COURSE_LEN = 12
MAX_PICKUP_LEN = 40
PICKUP_SUGGESTIONS = ["Library", "Main hall", "Canteen", "Dorm 1", "Dorm 2", "Sports hall"]
MAX_TITLE_LEN = 100           # BUG-03: very long titles broke the listing page on phones
app.config["CSRF_ENABLED"] = True   # tests switch it off; test_tc39 checks it

# i18n by bekbossynminsiz (commit 2180f5e), merged into the full app
# ---------- i18n ----------
LANGUAGES = {"en": "English", "ru": "Русский", "kk": "Қазақша"}
DEFAULT_LANG = "en"

TRANSLATIONS = {
    "en": {
        "site_name": "Student Marketplace", "home": "Home", "login": "Log in", "logout": "Log out",
        "register": "Register", "my_listings": "My listings", "favourites": "Favourites",
        "new_listing": "New listing", "search": "Search", "category": "Category",
        "max_price": "Max price", "all_categories": "All categories", "title": "Title",
        "description": "Description", "price": "Price (KZT)", "condition": "Condition",
        "send": "Send", "message": "Message", "write_message": "Write a message...",
        "mark_sold": "Mark as sold", "email": "Email", "password": "Password",
        "full_name": "Full name", "student_id": "Student ID", "language": "Language",
        "all_buyers": "All buyers", "filter": "Filter", "no_messages": "No messages yet.",
        "reply_to": "Reply to",
        "flash_login_first": "Please log in first.",
        "flash_fill_all": "Fill in all fields. Password must be at least 6 characters.",
        "flash_already_registered": "This student ID or email is already registered.",
        "flash_welcome": "Welcome! Your account was created.",
        "flash_wrong_login": "Wrong email or password.",
        "flash_bad_listing": "Title is required and price must be a whole number of tenge, 0 or more.",
        "flash_bad_category": "Invalid category or condition.",
        "flash_published": "Listing published.",
        "flash_sold": "Marked as sold. It no longer appears in search.",
        "flash_login_to_save": "Please log in to save listings.",
        "msg_empty": "Message cannot be empty.",
        "msg_too_long": "Message is too long (max {n} characters).",
        "msg_links": "Links are not allowed in messages.",
        "msg_profanity": "Your message contains inappropriate language.",
        "msg_too_fast": "You are sending messages too fast. Please wait a minute.",
    },
    "ru": {
        "site_name": "Студенческий маркетплейс", "home": "Главная", "login": "Войти", "logout": "Выйти",
        "register": "Регистрация", "my_listings": "Мои объявления", "favourites": "Избранное",
        "new_listing": "Новое объявление", "search": "Поиск", "category": "Категория",
        "max_price": "Макс. цена", "all_categories": "Все категории", "title": "Название",
        "description": "Описание", "price": "Цена (тенге)", "condition": "Состояние",
        "send": "Отправить", "message": "Сообщение", "write_message": "Напишите сообщение...",
        "mark_sold": "Отметить как проданное", "email": "Эл. почта", "password": "Пароль",
        "full_name": "ФИО", "student_id": "Студенческий ID", "language": "Язык",
        "all_buyers": "Все покупатели", "filter": "Фильтр", "no_messages": "Сообщений пока нет.",
        "reply_to": "Ответить",
        "flash_login_first": "Сначала войдите в аккаунт.",
        "flash_fill_all": "Заполните все поля. Пароль — не менее 6 символов.",
        "flash_already_registered": "Этот студенческий ID или email уже зарегистрирован.",
        "flash_welcome": "Добро пожаловать! Аккаунт создан.",
        "flash_wrong_login": "Неверный email или пароль.",
        "flash_bad_listing": "Нужно название, а цена — целое число тенге (0 или больше).",
        "flash_bad_category": "Неверная категория или состояние.",
        "flash_published": "Объявление опубликовано.",
        "flash_sold": "Отмечено как проданное. Больше не отображается в поиске.",
        "flash_login_to_save": "Войдите, чтобы сохранять объявления.",
        "msg_empty": "Сообщение не может быть пустым.",
        "msg_too_long": "Сообщение слишком длинное (максимум {n} символов).",
        "msg_links": "Ссылки в сообщениях запрещены.",
        "msg_profanity": "Сообщение содержит недопустимые выражения.",
        "msg_too_fast": "Вы отправляете сообщения слишком часто. Подождите минуту.",
    },
    "kk": {
        "site_name": "Студенттік маркетплейс", "home": "Басты бет", "login": "Кіру", "logout": "Шығу",
        "register": "Тіркелу", "my_listings": "Менің хабарландыруларым", "favourites": "Таңдаулылар",
        "new_listing": "Жаңа хабарландыру", "search": "Іздеу", "category": "Санат",
        "max_price": "Макс. баға", "all_categories": "Барлық санаттар", "title": "Атауы",
        "description": "Сипаттамасы", "price": "Бағасы (теңге)", "condition": "Жағдайы",
        "send": "Жіберу", "message": "Хабарлама", "write_message": "Хабарлама жазыңыз...",
        "mark_sold": "Сатылды деп белгілеу", "email": "Эл. пошта", "password": "Құпиясөз",
        "full_name": "Аты-жөні", "student_id": "Студенттік ID", "language": "Тіл",
        "all_buyers": "Барлық сатып алушылар", "filter": "Сүзгі", "no_messages": "Хабарламалар жоқ.",
        "reply_to": "Жауап беру",
        "flash_login_first": "Алдымен аккаунтқа кіріңіз.",
        "flash_fill_all": "Барлық өрістерді толтырыңыз. Құпиясөз кемінде 6 таңба болуы керек.",
        "flash_already_registered": "Бұл студенттік ID немесе email тіркелген.",
        "flash_welcome": "Қош келдіңіз! Аккаунт құрылды.",
        "flash_wrong_login": "Email немесе құпиясөз қате.",
        "flash_bad_listing": "Атауы міндетті, баға — теңгемен бүтін сан (0 немесе одан көп).",
        "flash_bad_category": "Санат немесе жағдайы қате.",
        "flash_published": "Хабарландыру жарияланды.",
        "flash_sold": "Сатылды деп белгіленді. Іздеуде көрінбейді.",
        "flash_login_to_save": "Хабарландыруларды сақтау үшін кіріңіз.",
        "msg_empty": "Хабарлама бос болмауы керек.",
        "msg_too_long": "Хабарлама тым ұзын (ең көбі {n} таңба).",
        "msg_links": "Хабарламаларда сілтемелерге тыйым салынған.",
        "msg_profanity": "Хабарламада орынсыз сөздер бар.",
        "msg_too_fast": "Хабарламаларды тым жиі жібересіз. Бір минут күтіңіз.",
    },
}

# extra labels for the pages (nav, search, forms)
TRANSLATIONS["en"].update({
    "sell": "Sell", "stats": "Stats", "admin": "Admin",
    "hero": "What do you need today?", "keyword_ph": "Keyword, e.g. textbook", "max_price_ph": "Max price, ₸",
    "any_condition": "Any condition", "cond_new": "New", "cond_used": "Used",
    "sort_cheap": "Cheapest first", "sort_expensive": "Most expensive first", "sort_newest": "Newest first",
    "sort_rating": "Best-rated sellers", "any_course": "Any course", "all": "All",
    "create_account": "Create an account", "kbtu_email": "University email (@kbtu.kz)", "password_rules": "Password (min 8 characters, letters and digits)",
    "test_account": "Test account", "write_to_seller": "Write to the seller", "new_messages": "You have {n} new message(s)",
})
TRANSLATIONS["ru"].update({
    "sell": "Продать", "stats": "Статистика", "admin": "Админ",
    "hero": "Что вам нужно сегодня?", "keyword_ph": "Ключевое слово, напр. учебник", "max_price_ph": "Макс. цена, ₸",
    "any_condition": "Любое состояние", "cond_new": "Новое", "cond_used": "Б/у",
    "sort_cheap": "Сначала дешёвые", "sort_expensive": "Сначала дорогие", "sort_newest": "Сначала новые",
    "sort_rating": "Лучшие продавцы", "any_course": "Любой курс", "all": "Все",
    "create_account": "Создать аккаунт", "kbtu_email": "Университетская почта (@kbtu.kz)", "password_rules": "Пароль (мин. 8 символов, буквы и цифры)",
    "test_account": "Тестовый аккаунт", "write_to_seller": "Написать продавцу", "new_messages": "Новых сообщений: {n}",
})
TRANSLATIONS["kk"].update({
    "sell": "Сату", "stats": "Статистика", "admin": "Әкімші",
    "hero": "Бүгін сізге не керек?", "keyword_ph": "Кілт сөз, мыс. оқулық", "max_price_ph": "Макс. баға, ₸",
    "any_condition": "Кез келген жағдай", "cond_new": "Жаңа", "cond_used": "Қолданылған",
    "sort_cheap": "Алдымен арзандары", "sort_expensive": "Алдымен қымбаттары", "sort_newest": "Алдымен жаңалары",
    "sort_rating": "Үздік сатушылар", "any_course": "Кез келген курс", "all": "Барлығы",
    "create_account": "Аккаунт құру", "kbtu_email": "Университет поштасы (@kbtu.kz)", "password_rules": "Құпиясөз (кемінде 8 таңба, әріптер мен сандар)",
    "test_account": "Тест аккаунты", "write_to_seller": "Сатушыға жазу", "new_messages": "Жаңа хабарламалар: {n}",
})

# security messages and admin panel
SECURITY_ADMIN_TEXTS = {
    "err_fill_all": ("Fill in all fields.", "Заполните все поля.", "Барлық өрістерді толтырыңыз."),
    "err_student_id": ("Student ID must look like 24B031936.", "Студенческий ID должен быть в формате 24B031936.",
                       "Студенттік ID 24B031936 түрінде болуы керек."),
    "err_kbtu_email": ("Only university emails (@{domain}) can register.",
                       "Зарегистрироваться можно только с университетской почтой (@{domain}).",
                       "Тек университет поштасымен (@{domain}) тіркелуге болады."),
    "err_pw_short": ("Password must be at least {n} characters.", "Пароль должен быть не короче {n} символов.",
                     "Құпиясөз кемінде {n} таңба болуы керек."),
    "err_pw_weak": ("Password must contain at least one letter and one digit.",
                    "Пароль должен содержать хотя бы одну букву и одну цифру.",
                    "Құпиясөзде кемінде бір әріп және бір сан болуы керек."),
    "login_locked": ("Too many failed attempts. Try again in {n} minutes.",
                     "Слишком много неудачных попыток. Попробуйте через {n} мин.",
                     "Сәтсіз әрекеттер тым көп. {n} минуттан кейін қайталаңыз."),
    "account_blocked": ("This account is blocked. Contact the administrator.",
                        "Этот аккаунт заблокирован. Обратитесь к администратору.",
                        "Бұл аккаунт бұғатталған. Әкімшіге хабарласыңыз."),
    "wrong_login_left": ("Wrong email or password. Attempts left: {n}.",
                         "Неверный email или пароль. Осталось попыток: {n}.",
                         "Email немесе құпиясөз қате. Қалған әрекеттер: {n}."),
    "wrong_login_locked": ("Wrong email or password. Login locked for {n} minutes.",
                           "Неверный email или пароль. Вход заблокирован на {n} мин.",
                           "Email немесе құпиясөз қате. Кіру {n} минутқа бұғатталды."),
    "too_many_requests": ("Too many requests. Try again in {n} seconds.",
                          "Слишком много запросов. Попробуйте через {n} сек.",
                          "Сұраныстар тым көп. {n} секундтан кейін қайталаңыз."),
    "hidden_by_admin": ("This listing is hidden by the administrator. Other students cannot see it.",
                        "Объявление скрыто администратором. Другие студенты его не видят.",
                        "Хабарландыруды әкімші жасырды. Басқа студенттер оны көрмейді."),
    "seller_is_blocked": ("The seller is blocked. Other students cannot see this listing.",
                          "Продавец заблокирован. Другие студенты не видят это объявление.",
                          "Сатушы бұғатталған. Басқа студенттер бұл хабарландыруды көрмейді."),
    "cannot_sell_hidden": ("A hidden listing cannot be marked as sold.",
                           "Скрытое объявление нельзя отметить как проданное.",
                           "Жасырын хабарландыруды сатылды деп белгілеуге болмайды."),
    "adm_title": ("Admin panel", "Панель администратора", "Әкімші панелі"),
    "adm_students": ("Students", "Студенты", "Студенттер"),
    "adm_blocked": ("Blocked", "Заблокированы", "Бұғатталғандар"),
    "adm_listings": ("Listings", "Объявления", "Хабарландырулар"),
    "adm_messages": ("Messages", "Сообщения", "Хабарламалар"),
    "adm_search_ph": ("Search by name, email, student ID or listing title",
                      "Поиск по имени, email, студенческому ID или названию",
                      "Аты, email, студенттік ID немесе атауы бойынша іздеу"),
    "adm_users": ("Users", "Пользователи", "Пайдаланушылар"),
    "col_name": ("Name", "Имя", "Аты"),
    "col_status": ("Status", "Статус", "Мәртебесі"),
    "col_role": ("Role", "Роль", "Рөлі"),
    "col_seller": ("Seller", "Продавец", "Сатушы"),
    "col_price": ("Price, ₸", "Цена, ₸", "Бағасы, ₸"),
    "role_admin": ("admin", "админ", "әкімші"),
    "role_student": ("student", "студент", "студент"),
    "st_active": ("active", "активен", "белсенді"),
    "st_blocked": ("blocked", "заблокирован", "бұғатталған"),
    "status_active": ("active", "активно", "белсенді"),
    "status_sold": ("sold", "продано", "сатылды"),
    "status_hidden": ("hidden", "скрыто", "жасырын"),
    "you": ("you", "вы", "сіз"),
    "btn_block": ("Block", "Заблокировать", "Бұғаттау"),
    "btn_unblock": ("Unblock", "Разблокировать", "Бұғаттан шығару"),
    "btn_make_admin": ("Make admin", "Сделать админом", "Әкімші ету"),
    "btn_remove_admin": ("Remove admin", "Снять админа", "Әкімшіліктен алу"),
    "btn_hide": ("Hide", "Скрыть", "Жасыру"),
    "btn_show": ("Show", "Показать", "Көрсету"),
    "btn_delete": ("Delete", "Удалить", "Жою"),
    "btn_add": ("Add", "Добавить", "Қосу"),
    "btn_save": ("Save", "Сохранить", "Сақтау"),
    "confirm_delete_listing": ("Delete this listing permanently?", "Удалить объявление навсегда?",
                               "Хабарландыруды біржола жою керек пе?"),
    "confirm_delete_category": ("Delete this category?", "Удалить категорию?", "Санатты жою керек пе?"),
    "no_users": ("No users found.", "Пользователи не найдены.", "Пайдаланушылар табылмады."),
    "no_listings": ("No listings found.", "Объявления не найдены.", "Хабарландырулар табылмады."),
    "adm_categories": ("Categories", "Категории", "Санаттар"),
    "cat_name_ph": ("New category name", "Название новой категории", "Жаңа санат атауы"),
    "cat_only_empty": ("Only empty categories can be deleted.", "Удалить можно только пустую категорию.",
                       "Тек бос санатты жоюға болады."),
    "adm_log": ("Recent admin actions", "Последние действия администраторов", "Әкімшілердің соңғы әрекеттері"),
    "col_when": ("When (UTC)", "Когда (UTC)", "Уақыты (UTC)"),
    "col_admin": ("Admin", "Администратор", "Әкімші"),
    "col_action": ("Action", "Действие", "Әрекет"),
    "col_target": ("Target", "Объект", "Нысан"),
    "no_actions": ("No actions yet.", "Действий пока нет.", "Әзірге әрекеттер жоқ."),
    "adm_cannot_block_admin": ("Administrators cannot be blocked.", "Администратора нельзя заблокировать.",
                               "Әкімшіні бұғаттауға болмайды."),
    "adm_user_blocked": ("{name} is blocked.", "{name}: аккаунт заблокирован.", "{name}: аккаунт бұғатталды."),
    "adm_user_unblocked": ("{name} is unblocked.", "{name}: аккаунт разблокирован.", "{name}: аккаунт бұғаттан шығарылды."),
    "adm_role_self": ("You cannot change your own role.", "Нельзя изменить собственную роль.",
                      "Өз рөліңізді өзгерте алмайсыз."),
    "adm_role_blocked": ("Unblock the user before making them an admin.",
                         "Сначала разблокируйте пользователя, потом назначайте админом.",
                         "Әкімші етпес бұрын пайдаланушыны бұғаттан шығарыңыз."),
    "adm_now_admin": ("{name} is now an administrator.", "{name} теперь администратор.", "{name} енді әкімші."),
    "adm_not_admin": ("{name} is no longer an administrator.", "{name} больше не администратор.",
                      "{name} енді әкімші емес."),
    "adm_sold_locked": ("Sold listings cannot be hidden or shown.", "Проданные объявления нельзя скрыть или показать.",
                        "Сатылған хабарландыруларды жасыруға не көрсетуге болмайды."),
    "adm_listing_hidden": ("Listing hidden.", "Объявление скрыто.", "Хабарландыру жасырылды."),
    "adm_listing_shown": ("Listing shown.", "Объявление снова видно.", "Хабарландыру қайта көрсетілді."),
    "adm_listing_deleted": ("Listing deleted.", "Объявление удалено.", "Хабарландыру жойылды."),
    "cat_added": ("Category added.", "Категория добавлена.", "Санат қосылды."),
    "cat_renamed": ("Category renamed.", "Категория переименована.", "Санат атауы өзгертілді."),
    "cat_deleted": ("Category deleted.", "Категория удалена.", "Санат жойылды."),
    "cat_bad_name": ("Category name must be {min}–{max} characters.",
                     "Название категории: от {min} до {max} символов.",
                     "Санат атауы {min}–{max} таңба болуы керек."),
    "cat_exists": ("This category already exists.", "Такая категория уже есть.", "Мұндай санат бар."),
    "cat_not_empty": ("Only empty categories can be deleted. This one has {n} listing(s).",
                      "Удалить можно только пустую категорию. В этой объявлений: {n}.",
                      "Тек бос санатты жоюға болады. Бұл санатта хабарландырулар бар: {n}."),
}
for _key, (_en, _ru, _kk) in SECURITY_ADMIN_TEXTS.items():
    TRANSLATIONS["en"][_key], TRANSLATIONS["ru"][_key], TRANSLATIONS["kk"][_key] = _en, _ru, _kk

SEARCH_TEXTS = {
    "res_listings": ("Listings", "Объявления", "Хабарландырулар"),
    "res_sellers": ("Sellers", "Продавцы", "Сатушылар"),
    "res_categories": ("Categories", "Категории", "Санаттар"),
    "res_no_listings": ("No listings found. Try another filter.", "Объявления не найдены. Попробуйте другой фильтр.",
                        "Хабарландырулар табылмады. Басқа сүзгіні қолданып көріңіз."),
    "res_no_sellers": ("No sellers with this name.", "Нет продавцов с таким именем.", "Мұндай атаумен сатушылар жоқ."),
    "res_no_categories": ("No categories with this name.", "Нет категорий с таким названием.", "Мұндай атаумен санаттар жоқ."),
    "res_n_listings": ("{n} listing(s)", "объявлений: {n}", "хабарландыру: {n}"),
}
for _key, (_en, _ru, _kk) in SEARCH_TEXTS.items():
    TRANSLATIONS["en"][_key], TRANSLATIONS["ru"][_key], TRANSLATIONS["kk"][_key] = _en, _ru, _kk


# page texts: everything that the pages above did not cover (listing, forms, inbox, seller, stats, errors)
PAGE_TEXTS = {
    # --- shared / base ---
    "messages_title": ("Messages", "Сообщения", "Хабарламалар"),
    "my_messages": ("My messages", "Мои сообщения", "Менің хабарламаларым"),
    "unread_n": ("{n} unread", "непрочитанных: {n}", "оқылмаған: {n}"),
    "dismiss": ("Dismiss", "Закрыть", "Жабу"),
    "aria_course": ("Course", "Курс", "Курс"),
    "browse_listings": ("Browse listings", "Смотреть объявления", "Хабарландыруларды қарау"),
    "back_home": ("Back to home", "На главную", "Басты бетке"),
    "edit": ("Edit", "Редактировать", "Өңдеу"),
    "cancel": ("Cancel", "Отмена", "Болдырмау"),
    "tag_new": ("New", "Новое", "Жаңа"),
    # --- home ---
    "nothing_listed": ("Nothing listed yet.", "Пока нет объявлений.", "Әзірге хабарландырулар жоқ."),
    "nothing_found": ("Nothing found. Try another filter.", "Ничего не найдено. Попробуйте другой фильтр.",
                      "Ештеңе табылмады. Басқа сүзгіні қолданып көріңіз."),
    "n_active_listings": ("{n} active listing(s)", "Активных объявлений: {n}", "Белсенді хабарландырулар: {n}"),
    # --- listing page ---
    "saved_by": ("Saved by {n}", "Сохранили: {n}", "Сақтағандар: {n}"),
    "all_reviews": ("all reviews", "все отзывы", "барлық пікірлер"),
    "more_for_course": ("More items for this course", "Другие товары по этому курсу",
                        "Осы курс бойынша басқа тауарлар"),
    "pickup": ("Pickup", "Самовывоз", "Алып кету орны"),
    "save_fav": ("Save to favourites", "В избранное", "Таңдаулыларға қосу"),
    "saved": ("Saved", "В избранном", "Сақталды"),
    "remove_fav": ("Remove from favourites", "Убрать из избранного", "Таңдаулылардан алып тастау"),
    "reviews_of_deal": ("Reviews of this deal", "Отзывы об этой сделке", "Осы мәміле туралы пікірлер"),
    "no_reviews": ("No reviews yet", "Отзывов пока нет", "Пікірлер әзірге жоқ"),
    "rate_seller": ("Rate the seller", "Оцените продавца", "Сатушыны бағалаңыз"),
    "aria_rating": ("Rating", "Оценка", "Баға"),
    "n_stars": ("{n} star(s)", "Звёзд: {n}", "Жұлдыз: {n}"),
    "out_of_5": ("{avg} out of 5", "{avg} из 5", "5-тен {avg}"),
    "feedback_opt": ("Feedback (optional)", "Отзыв (необязательно)", "Пікір (міндетті емес)"),
    "feedback_ph": ("Was the item as described? Was the seller on time?",
                    "Товар соответствовал описанию? Продавец пришёл вовремя?",
                    "Тауар сипаттамаға сәйкес болды ма? Сатушы уақытында келді ме?"),
    "send_review": ("Send review", "Отправить отзыв", "Пікірді жіберу"),
    "login_to_message": ("Log in to message the seller.", "Войдите, чтобы написать продавцу.",
                         "Сатушыға жазу үшін кіріңіз."),
    # --- sell / edit form ---
    "sell_item": ("Sell an item", "Продать вещь", "Тауарды сату"),
    "edit_listing": ("Edit listing", "Редактировать объявление", "Хабарландыруды өңдеу"),
    "course_opt": ("Course (optional)", "Курс (необязательно)", "Курс (міндетті емес)"),
    "course_ph": ("e.g. MATH101", "напр. MATH101", "мыс. MATH101"),
    "course_hint": ("Students can filter by course, so the right book finds the right person.",
                    "Студенты могут фильтровать по курсу, так нужная книга находит нужного человека.",
                    "Студенттер курс бойынша сүзе алады, сондықтан керек кітап өз иесін табады."),
    "pickup_opt": ("Pickup place on campus (optional)", "Место встречи на кампусе (необязательно)",
                   "Кампустағы алып кету орны (міндетті емес)"),
    "pickup_ph": ("e.g. Library", "напр. Библиотека", "мыс. Кітапхана"),
    "photo_opt": ("Photo (optional)", "Фото (необязательно)", "Фото (міндетті емес)"),
    "photo_current": ("Current photo", "Текущее фото", "Ағымдағы фото"),
    "photo_remove": ("Remove current photo", "Удалить текущее фото", "Ағымдағы фотоны жою"),
    "photo_hint": ("JPG, PNG, WEBP or GIF, up to {mb} MB.", "JPG, PNG, WEBP или GIF, до {mb} МБ.",
                   "JPG, PNG, WEBP немесе GIF, {mb} МБ-қа дейін."),
    "photo_replace_hint": ("Choosing a new file replaces the current photo.", "Новый файл заменит текущее фото.",
                           "Жаңа файл ағымдағы фотоны ауыстырады."),
    "publish": ("Publish", "Опубликовать", "Жариялау"),
    "save_changes": ("Save changes", "Сохранить изменения", "Өзгерістерді сақтау"),
    "pickup_library": ("Library", "Библиотека", "Кітапхана"),
    "pickup_main-hall": ("Main hall", "Главный холл", "Негізгі холл"),
    "pickup_canteen": ("Canteen", "Столовая", "Асхана"),
    "pickup_dorm-1": ("Dorm 1", "Общежитие 1", "Жатақхана 1"),
    "pickup_dorm-2": ("Dorm 2", "Общежитие 2", "Жатақхана 2"),
    "pickup_sports-hall": ("Sports hall", "Спортзал", "Спортзал"),
    # --- my listings / favourites / inbox ---
    "no_listings_yet": ("You have no listings yet.", "У вас пока нет объявлений.", "Сізде әзірге хабарландырулар жоқ."),
    "sell_something": ("Sell something", "Продайте что-нибудь", "Бірдеңе сатыңыз"),
    "fav_empty": ("No saved listings yet. Tap the heart on any listing to keep it here.",
                  "Сохранённых объявлений пока нет. Нажмите на сердечко у любого объявления, чтобы оно появилось здесь.",
                  "Сақталған хабарландырулар әзірге жоқ. Кез келген хабарландырудағы жүрекшені басыңыз."),
    "inbox_empty": ("No messages yet. Open a listing and write to the seller, or wait for a buyer to write to you.",
                    "Сообщений пока нет. Откройте объявление и напишите продавцу или дождитесь сообщения от покупателя.",
                    "Хабарламалар әзірге жоқ. Хабарландыруды ашып, сатушыға жазыңыз немесе сатып алушының жазуын күтіңіз."),
    "with_person": ("with {name}", "Собеседник: {name}", "Сұхбаттас: {name}"),
    "you_prefix": ("You: ", "Вы: ", "Сіз: "),
    "n_new": ("{n} new", "новых: {n}", "жаңа: {n}"),
    # --- seller profile ---
    "seller_meta": ("Verified KBTU student · member since {date} · {n} item(s) sold",
                    "Проверенный студент KBTU · на сайте с {date} · продано: {n}",
                    "Расталған KBTU студенті · {date} бастап · сатылды: {n}"),
    "feedback_from_buyers": ("Feedback from buyers", "Отзывы покупателей", "Сатып алушылардың пікірлері"),
    "active_listings": ("Active listings", "Активные объявления", "Белсенді хабарландырулар"),
    # --- statistics ---
    "stats_title": ("Statistics", "Статистика", "Статистика"),
    "stats_heading": ("Marketplace statistics", "Статистика маркетплейса", "Маркетплейс статистикасы"),
    "stat_active": ("Active", "Активные", "Белсенді"),
    "stat_sold": ("Sold", "Проданные", "Сатылған"),
    "stat_hidden": ("Hidden", "Скрытые", "Жасырын"),
    "stats_by_category": ("Active listings by category", "Активные объявления по категориям",
                          "Санаттар бойынша белсенді хабарландырулар"),
    "col_avg": ("Average, ₸", "Среднее, ₸", "Орташа, ₸"),
    "col_min": ("Lowest, ₸", "Минимум, ₸", "Ең төменгі, ₸"),
    "col_max": ("Highest, ₸", "Максимум, ₸", "Ең жоғарғы, ₸"),
    "stats_top_fav": ("Most saved to favourites", "Чаще всего в избранном", "Таңдаулыларда жиі сақталған"),
    "col_listing": ("Listing", "Объявление", "Хабарландыру"),
    "col_saved": ("Saved, times", "Сохранено, раз", "Сақталды, рет"),
    "no_fav_yet": ("No favourites yet", "Пока ничего не сохранено", "Әзірге сақталғандар жоқ"),
    # --- categories (stored in English in the database, shown in the language of the page) ---
    "catname_books": ("Books", "Книги", "Кітаптар"),
    "catname_electronics": ("Electronics", "Электроника", "Электроника"),
    "catname_clothes": ("Clothes", "Одежда", "Киім"),
    "catname_dorm-items": ("Dorm items", "Вещи для общежития", "Жатақхана заттары"),
    "catname_services": ("Services", "Услуги", "Қызметтер"),
    # --- messages after actions and validation errors ---
    "err_title_len": ("Title must be at most {n} characters.", "Название — не более {n} символов.",
                      "Атау {n} таңбадан аспауы керек."),
    "err_course": ("Course code: letters and digits only, e.g. MATH101.",
                   "Код курса: только буквы и цифры, например MATH101.",
                   "Курс коды: тек әріптер мен сандар, мысалы MATH101."),
    "err_pickup_len": ("Pickup place must be at most {n} characters.", "Место встречи — не более {n} символов.",
                       "Алып кету орны {n} таңбадан аспауы керек."),
    "err_photo_type": ("Photo must be a JPG, PNG, WEBP or GIF image.",
                       "Фото должно быть изображением JPG, PNG, WEBP или GIF.",
                       "Фото JPG, PNG, WEBP немесе GIF форматында болуы керек."),
    "err_file_big": ("File is too large. Maximum size is {mb} MB.", "Файл слишком большой. Максимальный размер — {mb} МБ.",
                     "Файл тым үлкен. Ең үлкен өлшемі — {mb} МБ."),
    "flash_updated": ("Listing updated.", "Объявление обновлено.", "Хабарландыру жаңартылды."),
    "flash_deleted": ("Listing deleted.", "Объявление удалено.", "Хабарландыру жойылды."),
    "rev_only_buyers": ("Only buyers can review.", "Оставлять отзывы могут только покупатели.",
                        "Пікірді тек сатып алушылар қалдыра алады."),
    "rev_after_sold": ("You can review the seller after the item is sold.",
                       "Оценить продавца можно после продажи товара.",
                       "Сатушыны тауар сатылғаннан кейін бағалауға болады."),
    "rev_must_talk": ("Only students who messaged the seller about this item can review.",
                      "Отзыв могут оставить только студенты, писавшие продавцу об этом товаре.",
                      "Пікірді осы тауар туралы сатушыға жазған студенттер ғана қалдыра алады."),
    "rev_already": ("You already reviewed this deal.", "Вы уже оставили отзыв об этой сделке.",
                    "Сіз бұл мәміле туралы пікір қалдырдыңыз."),
    "rev_pick_rating": ("Choose a rating from 1 to 5 stars.", "Выберите оценку от 1 до 5 звёзд.",
                        "1-ден 5-ке дейін жұлдыз таңдаңыз."),
    "rev_too_long": ("Feedback is too long (max {n} characters).", "Отзыв слишком длинный (максимум {n} символов).",
                     "Пікір тым ұзын (ең көбі {n} таңба)."),
    "rev_saved": ("Thank you! Your review was saved.", "Спасибо! Ваш отзыв сохранён.", "Рахмет! Пікіріңіз сақталды."),
    "err_csrf": ("CSRF token missing or invalid.", "CSRF-токен отсутствует или недействителен.",
                 "CSRF токені жоқ немесе жарамсыз."),
    # --- error pages ---
    "err400_title": ("Bad request", "Некорректный запрос", "Қате сұраныс"),
    "err400_text": ("The request could not be processed. Go back and try again.",
                    "Запрос не удалось обработать. Вернитесь назад и попробуйте снова.",
                    "Сұранысты өңдеу мүмкін болмады. Артқа қайтып, қайталап көріңіз."),
    "err403_title": ("Access denied", "Доступ запрещён", "Қолжетімсіз"),
    "err403_text": ("You do not have permission to open this page.", "У вас нет прав для просмотра этой страницы.",
                    "Бұл бетті ашуға рұқсатыңыз жоқ."),
    "err404_title": ("Page not found", "Страница не найдена", "Бет табылмады"),
    "err404_text": ("This page or listing does not exist or is not available.",
                    "Такой страницы или объявления нет, либо оно недоступно.",
                    "Мұндай бет немесе хабарландыру жоқ не қолжетімсіз."),
    # --- admin log: action codes and targets are stored as codes, shown translated ---
    "act_block_user": ("Blocked a user", "Заблокировал пользователя", "Пайдаланушыны бұғаттады"),
    "act_unblock_user": ("Unblocked a user", "Разблокировал пользователя", "Пайдаланушыны бұғаттан шығарды"),
    "act_make_admin": ("Made an admin", "Назначил админа", "Әкімші етіп тағайындады"),
    "act_remove_admin": ("Removed admin rights", "Снял права админа", "Әкімші құқығын алды"),
    "act_hide_listing": ("Hid a listing", "Скрыл объявление", "Хабарландыруды жасырды"),
    "act_show_listing": ("Showed a listing", "Вернул объявление", "Хабарландыруды қайта көрсетті"),
    "act_delete_listing": ("Deleted a listing", "Удалил объявление", "Хабарландыруды жойды"),
    "act_add_category": ("Added a category", "Добавил категорию", "Санат қосты"),
    "act_rename_category": ("Renamed a category", "Переименовал категорию", "Санат атауын өзгертті"),
    "act_delete_category": ("Deleted a category", "Удалил категорию", "Санатты жойды"),
    "tgt_user": ("User #{id}", "Пользователь №{id}", "Пайдаланушы №{id}"),
    "tgt_listing": ("Listing #{id}", "Объявление №{id}", "Хабарландыру №{id}"),
    "tgt_category": ("Category #{id}", "Категория №{id}", "Санат №{id}"),
}
for _key, (_en, _ru, _kk) in PAGE_TEXTS.items():
    TRANSLATIONS["en"][_key], TRANSLATIONS["ru"][_key], TRANSLATIONS["kk"][_key] = _en, _ru, _kk


def get_lang():
    code = request.cookies.get("lang")
    if code in LANGUAGES:
        return code
    return request.accept_languages.best_match(list(LANGUAGES)) or DEFAULT_LANG


def t(key, **kwargs):
    text = TRANSLATIONS.get(get_lang(), {}).get(key) or TRANSLATIONS[DEFAULT_LANG].get(key, key)
    return text.format(**kwargs) if kwargs else text


app.jinja_env.globals.update(t=t, current_lang=get_lang, LANGUAGES=LANGUAGES)


# ---- labels for values that the database stores in English (category, condition, status, admin log) ----
def cat_label(name):
    """'Books' -> 'Книги' in Russian. A category that the admin created or renamed is shown as it was typed."""
    key = "catname_" + str(name).lower().replace(" ", "-")
    return t(key) if key in TRANSLATIONS[DEFAULT_LANG] else name


def cond_label(value):
    return t({"new": "cond_new", "used": "cond_used"}.get(value, "")) if value in ("new", "used") else value


def status_label(value):
    return t("status_" + value) if ("status_" + value) in TRANSLATIONS[DEFAULT_LANG] else value


def log_action_label(action):
    key = "act_" + action
    return t(key) if key in TRANSLATIONS[DEFAULT_LANG] else action


def log_target_label(target):
    """'user:5' -> 'Пользователь №5'"""
    kind, _, ident = (target or "").partition(":")
    key = "tgt_" + kind
    return t(key, id=ident) if key in TRANSLATIONS[DEFAULT_LANG] else target


def pickup_suggestions():
    return [t("pickup_" + p.lower().replace(" ", "-")) for p in PICKUP_SUGGESTIONS]


app.jinja_env.globals.update(cat_label=cat_label, cond_label=cond_label, status_label=status_label,
                             log_action_label=log_action_label, log_target_label=log_target_label,
                             MAX_PHOTO_MB=MAX_PHOTO_MB)



# ---------- message filter (no links, no profanity) ----------
BANNED_STEMS = [
    "fuck", "shit", "bitch", "asshole", "cunt",
    "хуй", "хуе", "пизд", "блят", "бляд", "сука", "ебан", "ебат", "мудак", "залуп",
    "сиктир", "амыңды", "жалбақ",
]
URL_RE = re.compile(r"(https?://|www\.|t\.me/|\b[a-z0-9-]+\.(com|ru|kz|me|io|ly|net|org|xyz)\b)", re.I)


def normalize(text):
    text = text.lower().replace("ё", "е")
    return re.sub(r"[^\w\s]|_", "", text)




def message_problem(text):
    """Return the translation key of the problem, or None if the message is fine."""
    if URL_RE.search(text):
        return "msg_links"
    clean = text.lower().replace("ё", "е")
    clean = re.sub(r"[^\w\s]|_", "", clean)
    if any(stem in clean for stem in BANNED_STEMS):
        return "msg_profanity"
    return None


# ---------- cookie / session protection ----------
app.config.update(
    SESSION_COOKIE_NAME="sm_session",
    SESSION_COOKIE_HTTPONLY=True, 
    SESSION_COOKIE_SAMESITE="Lax", 
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
    SESSION_REFRESH_EACH_REQUEST=True,
    PERMANENT_SESSION_LIFETIME=timedelta(hours=2), 
)


@app.before_request
def make_session_expire():
    session.permanent = True      


@app.after_request
def security_headers(resp):
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    resp.headers.setdefault("Content-Security-Policy",
                            "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
                            "script-src 'self'; form-action 'self'; base-uri 'self'; frame-ancestors 'none'")
    if request.path.startswith(("/login", "/register", "/inbox", "/my", "/favourites", "/admin")):
        resp.headers["Cache-Control"] = "no-store"
    if app.config["SESSION_COOKIE_SECURE"]:
        resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return resp


# ---------- rate limiter (per IP address) ----------
# Sliding window: remember the times of the last requests of every IP and refuse with HTTP 429
# when there are too many in the window. Protects against brute force from one IP over many emails,
# mass registration of fake accounts, listing spam and simple DoS / scraping.
# (method, path or None = any path) -> (max requests, window in seconds). The first matching rule wins.
RATE_LIMITS = [
    ("POST", "/login",       10, 60),       # 10 login attempts per minute
    ("POST", "/register",     5, 600),      # 5 new accounts per 10 minutes
    ("POST", "/listing/new", 10, 600),      # 10 new listings per 10 minutes
    ("POST", None,           30, 60),       # any other form: 30 per minute
    (None,   None,          120, 60),       # any page: 120 per minute
]
app.config["RATELIMIT_ENABLED"] = True      # tests switch it off; TC-80 ... TC-82 check it
_hits = defaultdict(deque)                  # (ip, rule index) -> times of recent requests
_hits_lock = threading.Lock()


def rate_limit_rule(method, path):
    for i, (m, p, limit, window) in enumerate(RATE_LIMITS):
        if (m is None or m == method) and (p is None or p == path):
            return i, limit, window
    return None


def rate_limit_hit(ip, method, path, now=None):
    """Register one request. Returns 0 if allowed, otherwise the seconds to wait."""
    rule = rate_limit_rule(method, path)
    if rule is None:
        return 0
    i, limit, window = rule
    now = time.monotonic() if now is None else now
    with _hits_lock:
        q = _hits[(ip, i)]
        while q and q[0] <= now - window:   # forget requests older than the window
            q.popleft()
        if len(q) >= limit:
            return int(q[0] + window - now) + 1
        q.append(now)
        if len(_hits) > 10000:              # memory guard: drop IPs with no recent requests
            for k in [k for k, v in _hits.items() if not v]:
                del _hits[k]
    return 0


def reset_rate_limits():
    with _hits_lock:
        _hits.clear()


@app.before_request
def check_rate_limit():
    if not app.config["RATELIMIT_ENABLED"] or request.path.startswith("/static/"):
        return None
    # remote_addr is the real client when the app runs directly. Behind a proxy (nginx)
    # use werkzeug's ProxyFix, never trust X-Forwarded-For from the client yourself.
    wait = rate_limit_hit(request.remote_addr or "unknown", request.method, request.path)
    if wait:
        return (t("too_many_requests", n=wait), 429,
                {"Retry-After": str(wait), "Content-Type": "text/plain; charset=utf-8"})
    return None


# ---------- CSRF protection ----------

def csrf_token():
    """One random token per session; every POST form must send it back."""
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(32)
    return session["csrf_token"]


def csrf_field():
    return Markup(f'<input type="hidden" name="csrf_token" value="{csrf_token()}">')


app.jinja_env.globals.update(csrf_token=csrf_token, csrf_field=csrf_field)

 
@app.before_request
def check_csrf():
    if request.method == "POST" and app.config["CSRF_ENABLED"]:
        sent = request.form.get("csrf_token", "")
        if not sent or not hmac.compare_digest(sent, session.get("csrf_token", "")):
            abort(400, t("err_csrf"))


# ---------- database helpers ----------

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Create tables and test data. Seed users get the password 'password123'."""
    db = sqlite3.connect(DB_PATH)
    db.execute("PRAGMA foreign_keys = ON")
    with open(os.path.join(BASE_DIR, "schema.sql"), encoding="utf-8") as f:
        db.executescript(f.read())
    with open(SEED_PATH, encoding="utf-8") as f:
        db.executescript(f.read())
    db.execute("UPDATE users SET password_hash = ?", (generate_password_hash("password123"),))
    db.commit()
    db.close()


def migrate_db():
    """Upgrade an old marketplace.db: add listings.image_path and messages.is_read if they are missing."""
    db = sqlite3.connect(DB_PATH)
    try:
        listing_cols = {r[1] for r in db.execute("PRAGMA table_info(listings)")}
        message_cols = {r[1] for r in db.execute("PRAGMA table_info(messages)")}
        user_cols = {r[1] for r in db.execute("PRAGMA table_info(users)")}
        for col in ("is_admin", "is_blocked"):
            if user_cols and col not in user_cols:
                db.execute(f"ALTER TABLE users ADD COLUMN {col} INTEGER NOT NULL DEFAULT 0 CHECK ({col} IN (0, 1))")
        if listing_cols and "image_path" not in listing_cols:
            db.execute("ALTER TABLE listings ADD COLUMN image_path TEXT")
        if message_cols and "is_read" not in message_cols:
            db.execute("ALTER TABLE messages ADD COLUMN is_read INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (0, 1))")
            db.execute("UPDATE messages SET is_read = 1")      # messages that already exist count as read
        for col in ("course", "pickup_place"):
            if listing_cols and col not in listing_cols:
                db.execute(f"ALTER TABLE listings ADD COLUMN {col} TEXT")
        if message_cols:
            db.execute("CREATE INDEX IF NOT EXISTS idx_messages_unread ON messages(receiver_id, is_read)")
        db.commit()
    finally:
        db.close()


def update_schema():
    """Add missing tables and indexes WITHOUT deleting any users or listings.
    Takes schema.sql, removes the DROP TABLE lines and makes every CREATE safe (IF NOT EXISTS)."""
    with open(os.path.join(BASE_DIR, "schema.sql"), encoding="utf-8") as f:
        lines = [ln for ln in f.read().splitlines() if not ln.strip().upper().startswith("DROP TABLE")]
    sql = "\n".join(lines)
    for word in ("CREATE TABLE ", "CREATE UNIQUE INDEX ", "CREATE INDEX "):
        sql = sql.replace(word, word + "IF NOT EXISTS ")
    db = sqlite3.connect(DB_PATH)
    try:
        db.executescript(sql)
        db.commit()
    finally:
        db.close()


if os.path.exists(DB_PATH):
    migrate_db()        # add missing columns to old tables
    update_schema()     # add missing tables / indexes, keep all data


# ---------- photo helpers ----------

def detect_image_ext(head):
    """Look at the first bytes of the file (not at its name) to see what kind of image it really is."""
    if head.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


def save_photo(file):
    """Save an uploaded photo. Returns (path, None) on success, (None, error) if invalid, (None, None) if no file."""
    if file is None or not file.filename:
        return None, None
    ext = detect_image_ext(file.stream.read(12))
    file.stream.seek(0)
    if ext is None:
        return None, t("err_photo_type")
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    name = f"{uuid.uuid4().hex}.{ext}"                      # random name: no clashes, no unsafe user file names
    file.save(os.path.join(UPLOAD_DIR, name))
    return f"uploads/{name}", None


def delete_photo(rel_path):
    if rel_path:
        try:
            os.remove(os.path.join(UPLOAD_DIR, os.path.basename(rel_path)))
        except OSError:
            pass


@app.errorhandler(413)
def photo_too_big(_e):
    flash(t("err_file_big", mb=MAX_PHOTO_MB))
    return redirect(request.path if request.method == "POST" else url_for("index"))


def error_page(e):
    """Translated 400 / 403 / 404 page (instead of the plain English page of Flask)."""
    custom = e.description if e.description != type(e).description else None   # e.g. the CSRF message
    return render_template("error.html", code=e.code, title=t(f"err{e.code}_title"),
                           text=custom or t(f"err{e.code}_text")), e.code


for _code in (400, 403, 404):
    app.register_error_handler(_code, error_page)


def current_user():
    if "user_id" not in session:
        return None
    user = get_db().execute("SELECT * FROM users WHERE user_id = ?", (session["user_id"],)).fetchone()
    if user is None or user["is_blocked"]:
        session.clear()               # blocked (or deleted) user is logged out on the next request
        return None
    return user


@app.context_processor
def inject_user():
    me = current_user()
    fav_ids = set()
    if me:
        fav_ids = {r[0] for r in get_db().execute(
            "SELECT listing_id FROM favourites WHERE user_id = ?", (me["user_id"],))}
    unread = 0
    if me:
        unread = get_db().execute(
            f"""SELECT COUNT(*) FROM messages m JOIN listings l ON l.listing_id = m.listing_id
                JOIN users s ON s.user_id = l.seller_id
                WHERE m.receiver_id = :u AND m.is_read = 0 AND {VISIBLE_TO_USER_SQL}""",
            {"u": me["user_id"]}).fetchone()[0]
    return {"me": me, "fav_ids": fav_ids, "unread": unread}


# hidden listings and listings of blocked sellers: only the owner and admins can open them
VISIBLE_TO_USER_SQL = "((l.status <> 'hidden' AND s.is_blocked = 0) OR l.seller_id = :u)"


def is_public(item):
    return item["status"] != "hidden" and not item["seller_blocked"]


def can_see_listing(item, me):
    return is_public(item) or (me is not None and (me["is_admin"] or me["user_id"] == item["seller_id"]))


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if current_user() is None:
            flash(t("flash_login_first"))
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


# ---------- ratings ----------
# SQL fragments: average rating and number of reviews of the seller of listing `l`
SELLER_AVG_SQL = "(SELECT ROUND(AVG(r.rating), 1) FROM reviews r WHERE r.seller_id = l.seller_id) AS seller_avg"
SELLER_N_SQL = "(SELECT COUNT(*) FROM reviews r WHERE r.seller_id = l.seller_id) AS seller_n"


def clean_course(text):
    """'math 101' -> 'MATH101'. Returns (value, error)."""
    text = (text or "").strip().upper().replace(" ", "")
    if not text:
        return None, None
    if len(text) > MAX_COURSE_LEN or not re.fullmatch(r"[A-Z0-9-]+", text):
        return None, t("err_course")
    return text, None


def clean_pickup(text):
    text = (text or "").strip()
    if len(text) > MAX_PICKUP_LEN:
        return None, t("err_pickup_len", n=MAX_PICKUP_LEN)
    return (text or None), None


def can_review(db, item, uid):
    """A student may review the seller only for a SOLD listing, only if they talked to the seller about it,
    and only once per listing. Returns (True, '') or (False, reason)."""
    if not uid or uid == item["seller_id"]:
        return False, t("rev_only_buyers")
    if item["status"] != "sold":
        return False, t("rev_after_sold")
    talked = db.execute("SELECT 1 FROM messages WHERE listing_id = ? AND sender_id = ? LIMIT 1",
                        (item["listing_id"], uid)).fetchone()
    if not talked:
        return False, t("rev_must_talk")
    if db.execute("SELECT 1 FROM reviews WHERE listing_id = ? AND reviewer_id = ?",
                  (item["listing_id"], uid)).fetchone():
        return False, t("rev_already")
    return True, ""


# ---------- US-4: search ----------

@app.route("/")
def index():
    db = get_db()
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "")
    max_price = request.args.get("max_price", "").strip()
    condition = request.args.get("condition", "")
    sort = request.args.get("sort", "price_asc")

    course = request.args.get("course", "").strip().upper().replace(" ", "")
    sql = f"""SELECT l.*, c.name AS category, u.full_name AS seller, {SELLER_AVG_SQL}, {SELLER_N_SQL}
             FROM listings l
             JOIN categories c ON c.category_id = l.category_id
             JOIN users u ON u.user_id = l.seller_id
             WHERE l.status = 'active' AND u.is_blocked = 0"""
    params = []
    if q:
        sql += " AND (l.title LIKE ? OR l.description LIKE ?)"
        params += [f"%{q}%", f"%{q}%"]
    if category:
        sql += " AND l.category_id = ?"
        params.append(category)
    if max_price.isdigit():
        sql += " AND l.price <= ?"
        params.append(int(max_price))
    if condition in ("new", "used"):
        sql += " AND l.condition = ?"
        params.append(condition)
    if course:
        sql += " AND l.course = ?"
        params.append(course)
    # only these fixed values can go into ORDER BY (user text is never put into the SQL)
    order = {"price_asc": "l.price ASC", "price_desc": "l.price DESC",
             "newest": "l.created_at DESC, l.listing_id DESC",
             "rating": "seller_avg IS NULL, seller_avg DESC, l.price ASC"}
    if sort not in order:
        sort = "price_asc"
    sql += " ORDER BY " + order[sort]

    listings = db.execute(sql, params).fetchall()
    # categories with the number of active listings (shown on the filter chips)
    categories = db.execute(
        """SELECT c.*, COUNT(l.listing_id) AS n FROM categories c
           LEFT JOIN listings l ON l.category_id = c.category_id AND l.status = 'active'
           GROUP BY c.category_id ORDER BY c.name""").fetchall()
    courses = [r[0] for r in db.execute(
        "SELECT DISTINCT course FROM listings WHERE status = 'active' AND course IS NOT NULL ORDER BY course")]
    grouped = not (q or category or max_price or condition or course or sort != "price_asc")   # home page = sections by category

    # search by keyword also looks at sellers (by name) and categories (by name)
    sellers, found_categories = [], []
    if q:
        sellers = db.execute(
            """SELECT u.user_id, u.full_name, COUNT(l.listing_id) AS n
               FROM users u JOIN listings l ON l.seller_id = u.user_id AND l.status = 'active'
               WHERE u.full_name LIKE ? AND u.is_blocked = 0
               GROUP BY u.user_id ORDER BY u.full_name LIMIT 10""", (f"%{q}%",)).fetchall()
        found_categories = [c for c in categories
                            if q.lower() in c["name"].lower() or q.lower() in cat_label(c["name"]).lower()]
    return render_template("index.html", listings=listings, categories=categories,
                           q=q, category=category, max_price=max_price, grouped=grouped,
                           condition=condition, sort=sort, course=course, courses=courses,
                           sellers=sellers, found_categories=found_categories)


# ---------- validation helpers ----------

def is_kbtu_email(email):
    return re.fullmatch(r"[a-z0-9._%+-]+@" + re.escape(ALLOWED_EMAIL_DOMAIN), email) is not None


def password_problem(password):
    """Return an error text, or None if the password is strong enough."""
    if len(password) < PASSWORD_MIN_LEN:
        return t("err_pw_short", n=PASSWORD_MIN_LEN)
    if not (re.search(r"[A-Za-z]", password) and re.search(r"\d", password)):
        return t("err_pw_weak")
    return None


def recent_login_fails(email, ip=None):
    sql = "SELECT COUNT(*) FROM login_attempts WHERE email = ? AND attempted_at > datetime('now', ?)"
    params = [email, f"-{LOGIN_WINDOW_MIN} minutes"]
    if ip is not None:
        sql += " AND ip = ?"
        params.append(ip)
    return get_db().execute(sql, params).fetchone()[0]


def login_locked(email, ip):
    """Per email + IP: a stranger cannot lock someone else's account. All IPs together: stops spread brute force."""
    return (recent_login_fails(email, ip) >= MAX_LOGIN_FAILS
            or recent_login_fails(email) >= MAX_LOGIN_FAILS_ANY_IP)


# ---------- US-1, US-2: register / login / logout ----------

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        f = request.form
        student_id, name = f["student_id"].strip(), f["full_name"].strip()
        email, password = f["email"].strip().lower(), f["password"]
        student_id = student_id.upper()
        if not (student_id and name and email and password):
            flash(t("err_fill_all"))
            return render_template("register.html")
        if not STUDENT_ID_RE.match(student_id):
            flash(t("err_student_id"))
            return render_template("register.html")
        if not is_kbtu_email(email):
            flash(t("err_kbtu_email", domain=ALLOWED_EMAIL_DOMAIN))
            return render_template("register.html")
        problem = password_problem(password)
        if problem:
            flash(problem)
            return render_template("register.html")
        try:
            db = get_db()
            cur = db.execute(
                "INSERT INTO users (student_id, full_name, email, password_hash) VALUES (?, ?, ?, ?)",
                (student_id, name, email, generate_password_hash(password)))
            db.commit()
        except sqlite3.IntegrityError:
            flash(t("flash_already_registered"))
            return render_template("register.html")
        session.clear()
        session["user_id"] = cur.lastrowid
        csrf_token()
        flash(t("flash_welcome"))
        return redirect(url_for("index"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        db = get_db()
        email = request.form["email"].strip().lower()
        ip = request.remote_addr or "unknown"
        if login_locked(email, ip):
            flash(t("login_locked", n=LOGIN_WINDOW_MIN))
            return render_template("login.html"), 429
        user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], request.form["password"]):
            if user["is_blocked"]:
                flash(t("account_blocked"))
                return render_template("login.html"), 403
            db.execute("DELETE FROM login_attempts WHERE email = ?", (email,))
            db.commit()
            session.clear()
            session["user_id"] = user["user_id"]
            csrf_token()
            return redirect(safe_next(request.args.get("next")))
        db.execute("INSERT INTO login_attempts (email, ip) VALUES (?, ?)", (email, ip))
        db.commit()
        left = MAX_LOGIN_FAILS - recent_login_fails(email, ip)
        if left > 0 and not login_locked(email, ip):
            flash(t("wrong_login_left", n=left))
        else:
            flash(t("wrong_login_locked", n=LOGIN_WINDOW_MIN))
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("index"))


# ---------- US-3: post a listing ----------

@app.route("/listing/new", methods=["GET", "POST"])
@login_required
def new_listing():
    db = get_db()
    categories = db.execute("SELECT * FROM categories ORDER BY name").fetchall()
    if request.method == "POST":
        f = request.form
        title, price = f["title"].strip(), f["price"].strip()
        if not title or not price.isdigit():
            flash(t("flash_bad_listing"))
            return render_template("new_listing.html", categories=categories, suggestions=pickup_suggestions())
        if len(title) > MAX_TITLE_LEN:  # BUG-03
            flash(t("err_title_len", n=MAX_TITLE_LEN))
            return render_template("new_listing.html", categories=categories, suggestions=pickup_suggestions())
        course, err = clean_course(f.get("course"))
        pickup, err2 = clean_pickup(f.get("pickup_place"))
        if err or err2:
            flash(err or err2)
            return render_template("new_listing.html", categories=categories, suggestions=pickup_suggestions())
        photo_path, photo_error = save_photo(request.files.get("photo"))
        if photo_error:
            flash(photo_error)
            return render_template("new_listing.html", categories=categories, suggestions=pickup_suggestions())
        try:
            cur = db.execute(
                """INSERT INTO listings (seller_id, category_id, title, description, price, condition, image_path,
                                         course, pickup_place)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (session["user_id"], f["category_id"], title, f["description"].strip(),
                 int(price), f["condition"], photo_path, course, pickup))
            db.commit()
        except sqlite3.IntegrityError:
            delete_photo(photo_path)
            flash(t("flash_bad_category"))
            return render_template("new_listing.html", categories=categories, suggestions=pickup_suggestions())
        flash(t("flash_published"))
        return redirect(url_for("listing", listing_id=cur.lastrowid))
    return render_template("new_listing.html", categories=categories, suggestions=pickup_suggestions())


# ---------- listing page + US-5 messages ----------

def get_listing(listing_id):
    row = get_db().execute(
        f"""SELECT l.*, c.name AS category, u.full_name AS seller, u.email AS seller_email,
                  u.is_blocked AS seller_blocked, {SELLER_AVG_SQL}, {SELLER_N_SQL}
           FROM listings l JOIN categories c ON c.category_id = l.category_id
           JOIN users u ON u.user_id = l.seller_id WHERE l.listing_id = ?""",
        (listing_id,)).fetchone()
    if row is None:
        abort(404)
    return row


@app.route("/listing/<int:listing_id>", methods=["GET", "POST"])
def listing(listing_id):
    db = get_db()
    item = get_listing(listing_id)
    me = current_user()
    if not can_see_listing(item, me):
        abort(404)
    uid = me["user_id"] if me else None

    if request.method == "POST":
        if not uid:
            return redirect(url_for("login", next=request.path))
        if not is_public(item):
            abort(403)
        text = request.form.get("text", "").strip()
        # buyer writes to the seller; seller replies to the chosen buyer
        if uid != item["seller_id"]:
            receiver = item["seller_id"]
        else:
            receiver = request.form.get("receiver_id", type=int)
            # the seller may only reply to someone who already wrote about this listing
            wrote = db.execute("SELECT 1 FROM messages WHERE listing_id = ? AND sender_id = ? LIMIT 1",
                               (listing_id, receiver)).fetchone()
            if not wrote:
                abort(403)
        if not text or receiver == uid:
            return redirect(url_for("listing", listing_id=listing_id))
        if len(text) > MAX_MESSAGE_LEN:
            flash(t("msg_too_long", n=MAX_MESSAGE_LEN))
            return redirect(url_for("listing", listing_id=listing_id))
        sent = db.execute(
            "SELECT COUNT(*) FROM messages WHERE sender_id = ? AND sent_at > datetime('now', ?)",
            (uid, f"-{MESSAGE_WINDOW_SEC} seconds")).fetchone()[0]
        if sent >= MAX_MESSAGES:
            flash(t("msg_too_fast"))
            return redirect(url_for("listing", listing_id=listing_id))
        problem = message_problem(text)
        if problem:
            flash(t(problem))
            return redirect(url_for("listing", listing_id=listing_id))
        db.execute("INSERT INTO messages (listing_id, sender_id, receiver_id, text) VALUES (?, ?, ?, ?)",
                   (listing_id, uid, receiver, text))
        db.commit()
        return redirect(url_for("listing", listing_id=listing_id))

    messages, buyers = [], []
    if uid:
        # each user sees only conversations they take part in
        messages = db.execute(
            """SELECT m.*, s.full_name AS sender FROM messages m JOIN users s ON s.user_id = m.sender_id
               WHERE m.listing_id = ? AND (m.sender_id = ? OR m.receiver_id = ?)
               ORDER BY m.sent_at, m.message_id""", (listing_id, uid, uid)).fetchall()
        if uid == item["seller_id"]:
            buyers = db.execute(
                """SELECT DISTINCT u.user_id, u.full_name FROM messages m JOIN users u ON u.user_id = m.sender_id
                   WHERE m.listing_id = ? AND m.sender_id <> ?""", (listing_id, uid)).fetchall()
        # the person opened the conversation -> messages sent to them become read
        # (`messages` above still holds the old values, so the page can mark them "New")
        db.execute("UPDATE messages SET is_read = 1 WHERE listing_id = ? AND receiver_id = ? AND is_read = 0",
                   (listing_id, uid))
        db.commit()
    # how many students saved this listing
    saved_by = db.execute("SELECT COUNT(*) FROM favourites WHERE listing_id = ?", (listing_id,)).fetchone()[0]
    may_review, review_note = can_review(db, item, uid)
    reviews = db.execute(
        """SELECT r.*, u.full_name AS reviewer FROM reviews r JOIN users u ON u.user_id = r.reviewer_id
           WHERE r.listing_id = ? ORDER BY r.review_id DESC""", (listing_id,)).fetchall()
    return render_template("listing.html", item=item, messages=messages, buyers=buyers, saved_by=saved_by,
                           public=is_public(item),
                           buyer_id=request.args.get("buyer", type=int),
                           may_review=may_review, review_note=review_note, reviews=reviews)


# ---------- inbox: all my conversations ----------

@app.route("/inbox")
@login_required
def inbox():
    uid = session["user_id"]
    rows = get_db().execute(
        """SELECT m.*, l.title, l.image_path,
                  CASE WHEN m.sender_id = :u THEN m.receiver_id ELSE m.sender_id END AS other_id,
                  o.full_name AS other_name
           FROM messages m
           JOIN listings l ON l.listing_id = m.listing_id
           JOIN users s ON s.user_id = l.seller_id
           JOIN users o ON o.user_id = CASE WHEN m.sender_id = :u THEN m.receiver_id ELSE m.sender_id END
           WHERE (m.sender_id = :u OR m.receiver_id = :u) AND """ + VISIBLE_TO_USER_SQL + """
           ORDER BY m.sent_at DESC, m.message_id DESC""", {"u": uid}).fetchall()
    chats = {}   # one conversation = one listing + one other person; newest message comes first
    for m in rows:
        key = (m["listing_id"], m["other_id"])
        if key not in chats:
            chats[key] = {"title": m["title"], "image_path": m["image_path"], "other_name": m["other_name"],
                          "last_text": m["text"], "last_at": m["sent_at"], "last_mine": m["sender_id"] == uid,
                          "unread": 0,
                          "url": url_for("listing", listing_id=m["listing_id"], buyer=m["other_id"]) + "#messages"}
        if m["receiver_id"] == uid and not m["is_read"]:
            chats[key]["unread"] += 1
    return render_template("inbox.html", chats=list(chats.values()))


# ---------- US-6: mark as sold (owner only) ----------

@app.route("/listing/<int:listing_id>/sold", methods=["POST"])
@login_required
def mark_sold(listing_id):
    item = get_listing(listing_id)
    if item["seller_id"] != session["user_id"]:
        abort(403)  # only the owner may change the listing
    if item["status"] == "hidden":
        flash(t("cannot_sell_hidden"))
        return redirect(url_for("listing", listing_id=listing_id))
    db = get_db()
    db.execute("UPDATE listings SET status = 'sold' WHERE listing_id = ?", (listing_id,))
    db.commit()
    flash(t("flash_sold"))
    return redirect(url_for("listing", listing_id=listing_id))


# ---------- edit / delete listing (owner only) ----------

@app.route("/listing/<int:listing_id>/edit", methods=["GET", "POST"])
@login_required
def edit_listing(listing_id):
    item = get_listing(listing_id)
    if item["seller_id"] != session["user_id"]:
        abort(403)
    db = get_db()
    categories = db.execute("SELECT * FROM categories ORDER BY name").fetchall()
    if request.method == "POST":
        f = request.form
        title, price = f["title"].strip(), f["price"].strip()
        if not title or not price.isdigit():
            flash(t("flash_bad_listing"))
            return render_template("new_listing.html", categories=categories, item=item, suggestions=pickup_suggestions())
        if len(title) > MAX_TITLE_LEN:  # BUG-03
            flash(t("err_title_len", n=MAX_TITLE_LEN))
            return render_template("new_listing.html", categories=categories, item=item, suggestions=pickup_suggestions())
        course, err = clean_course(f.get("course"))
        pickup, err2 = clean_pickup(f.get("pickup_place"))
        if err or err2:
            flash(err or err2)
            return render_template("new_listing.html", categories=categories, item=item, suggestions=pickup_suggestions())
        photo_path, photo_error = save_photo(request.files.get("photo"))
        if photo_error:
            flash(photo_error)
            return render_template("new_listing.html", categories=categories, item=item, suggestions=pickup_suggestions())
        new_path = item["image_path"]
        if photo_path:                       # a new photo replaces the old one
            new_path = photo_path
        elif f.get("remove_photo"):          # "Remove photo" checkbox
            new_path = None
        try:
            db.execute(
                """UPDATE listings SET category_id = ?, title = ?, description = ?, price = ?, condition = ?,
                          image_path = ?, course = ?, pickup_place = ?
                   WHERE listing_id = ?""",
                (f["category_id"], title, f["description"].strip(), int(price), f["condition"],
                 new_path, course, pickup, listing_id))
            db.commit()
        except sqlite3.IntegrityError:
            delete_photo(photo_path)
            flash(t("flash_bad_category"))
            return render_template("new_listing.html", categories=categories, item=item, suggestions=pickup_suggestions())
        if new_path != item["image_path"]:
            delete_photo(item["image_path"])   # old file is no longer used
        flash(t("flash_updated"))
        return redirect(url_for("listing", listing_id=listing_id))
    return render_template("new_listing.html", categories=categories, item=item, suggestions=pickup_suggestions())


@app.route("/listing/<int:listing_id>/delete", methods=["POST"])
@login_required
def delete_listing(listing_id):
    item = get_listing(listing_id)
    if item["seller_id"] != session["user_id"]:
        abort(403)
    db = get_db()
    db.execute("DELETE FROM listings WHERE listing_id = ?", (listing_id,))  # messages/favourites cascade
    db.commit()
    delete_photo(item["image_path"])
    flash(t("flash_deleted"))
    return redirect(url_for("my_listings"))


# ---------- US-7: my listings ----------

@app.route("/my")
@login_required
def my_listings():
    rows = get_db().execute(
        """SELECT l.*, c.name AS category FROM listings l JOIN categories c ON c.category_id = l.category_id
           WHERE l.seller_id = ? ORDER BY l.created_at DESC""", (session["user_id"],)).fetchall()
    return render_template("my_listings.html", listings=rows)


# ---------- ratings and feedback ----------

@app.route("/listing/<int:listing_id>/review", methods=["POST"])
@login_required
def add_review(listing_id):
    db = get_db()
    item = get_listing(listing_id)
    if not is_public(item):
        abort(404)
    uid = session["user_id"]
    ok, reason = can_review(db, item, uid)
    if not ok:
        flash(reason)
        return redirect(url_for("listing", listing_id=listing_id))
    rating = request.form.get("rating", type=int)
    comment = request.form.get("comment", "").strip()
    if rating is None or not 1 <= rating <= 5:
        flash(t("rev_pick_rating"))
        return redirect(url_for("listing", listing_id=listing_id) + "#reviews")
    if len(comment) > MAX_REVIEW_LEN:
        flash(t("rev_too_long", n=MAX_REVIEW_LEN))
        return redirect(url_for("listing", listing_id=listing_id) + "#reviews")
    db.execute("INSERT INTO reviews (listing_id, seller_id, reviewer_id, rating, comment) VALUES (?, ?, ?, ?, ?)",
               (listing_id, item["seller_id"], uid, rating, comment or None))
    db.commit()
    flash(t("rev_saved"))
    return redirect(url_for("listing", listing_id=listing_id) + "#reviews")


@app.route("/seller/<int:user_id>")
def seller_profile(user_id):
    db = get_db()
    seller = db.execute("SELECT user_id, full_name, created_at, is_blocked FROM users WHERE user_id = ?",
                        (user_id,)).fetchone()
    if seller is None:
        abort(404)
    me = current_user()
    if seller["is_blocked"] and not (me and me["is_admin"]):
        abort(404)
    summary = db.execute("SELECT ROUND(AVG(rating), 1) AS avg, COUNT(*) AS n FROM reviews WHERE seller_id = ?",
                         (user_id,)).fetchone()
    # how many reviews for each star count (5 -> 1)
    dist = {r["rating"]: r["n"] for r in db.execute(
        "SELECT rating, COUNT(*) AS n FROM reviews WHERE seller_id = ? GROUP BY rating", (user_id,))}
    reviews = db.execute(
        """SELECT r.*, u.full_name AS reviewer, l.title FROM reviews r
           JOIN users u ON u.user_id = r.reviewer_id JOIN listings l ON l.listing_id = r.listing_id
           WHERE r.seller_id = ? ORDER BY r.review_id DESC""", (user_id,)).fetchall()
    sold = db.execute("SELECT COUNT(*) FROM listings WHERE seller_id = ? AND status = 'sold'", (user_id,)).fetchone()[0]
    active = db.execute(
        """SELECT l.*, c.name AS category FROM listings l JOIN categories c ON c.category_id = l.category_id
           WHERE l.seller_id = ? AND l.status = 'active' ORDER BY l.created_at DESC""", (user_id,)).fetchall()
    return render_template("seller.html", seller=seller, summary=summary, dist=dist, reviews=reviews,
                           sold=sold, active=active)


# ---------- language switch ----------

@app.route("/lang/<code>")
def set_language(code):
    resp = redirect(safe_next(request.args.get("next")))
    if code in LANGUAGES:
        resp.set_cookie("lang", code, max_age=60 * 60 * 24 * 365, samesite="Lax", httponly=True)
    return resp


# ---------- favourites ----------

def safe_next(url):
    """Only allow redirects to local paths."""
    # a backslash is refused too: browsers read "/\evil.com" as "//evil.com" (another site)
    return url if url and url.startswith("/") and not url.startswith("//") and "\\" not in url else url_for("index")


@app.route("/listing/<int:listing_id>/favourite", methods=["POST"])
def toggle_favourite(listing_id):
    back = safe_next(request.form.get("next"))
    if "user_id" not in session:
        flash(t("flash_login_to_save"))
        return redirect(url_for("login", next=back))
    if not is_public(get_listing(listing_id)):
        abort(404)
    db = get_db()
    removed = db.execute("DELETE FROM favourites WHERE user_id = ? AND listing_id = ?",
                         (session["user_id"], listing_id)).rowcount
    if not removed:
        db.execute("INSERT INTO favourites (user_id, listing_id) VALUES (?, ?)",
                   (session["user_id"], listing_id))
    db.commit()
    return redirect(back)



@app.route("/favourites")
@login_required
def favourites():
    rows = get_db().execute(
        f"""SELECT l.*, c.name AS category, u.full_name AS seller, {SELLER_AVG_SQL}, {SELLER_N_SQL}
           FROM favourites f JOIN listings l ON l.listing_id = f.listing_id
           JOIN categories c ON c.category_id = l.category_id
           JOIN users u ON u.user_id = l.seller_id
           WHERE f.user_id = ? AND l.status = 'active' AND u.is_blocked = 0
           ORDER BY f.favourite_id DESC""", (session["user_id"],)).fetchall()
    return render_template("favourites.html", listings=rows)


# ---------- Analytics: marketplace statistics ----------

def get_stats(db):
    """Collect the numbers for the /stats page with SQL (COUNT, AVG, MIN, MAX, GROUP BY)."""
    # 1. how many listings have each status: active / sold / hidden
    by_status = {r["status"]: r["n"] for r in db.execute(
        "SELECT status, COUNT(*) AS n FROM listings GROUP BY status")}

    # 2. per category: number of active listings and their average, lowest and highest price
    by_category = db.execute(
        """SELECT c.name,
                  COUNT(l.listing_id)        AS active,
                  CAST(ROUND(AVG(l.price)) AS INTEGER) AS avg_price,
                  MIN(l.price)               AS min_price,
                  MAX(l.price)               AS max_price
           FROM categories c
           LEFT JOIN listings l ON l.category_id = c.category_id AND l.status = 'active'
           GROUP BY c.category_id
           ORDER BY active DESC, c.name""").fetchall()

    # 3. top 3 listings saved to favourites most often
    top_favourites = db.execute(
        """SELECT l.listing_id, l.title, COUNT(f.favourite_id) AS saves
           FROM favourites f JOIN listings l ON l.listing_id = f.listing_id
           GROUP BY l.listing_id
           ORDER BY saves DESC, l.listing_id
           LIMIT 3""").fetchall()

    # 4. overall totals
    totals = {
        "users": db.execute("SELECT COUNT(*) FROM users").fetchone()[0],
        "listings": db.execute("SELECT COUNT(*) FROM listings").fetchone()[0],
        "messages": db.execute("SELECT COUNT(*) FROM messages").fetchone()[0],
    }
    return {"by_status": by_status, "by_category": by_category,
            "top_favourites": top_favourites, "totals": totals}


@app.route("/stats")
def stats():
    return render_template("stats.html", s=get_stats(get_db()))



# ---------- admin panel ----------
# Only users with users.is_admin = 1. Guests are sent to login, other students get 403.
# Admin manages users (block, role), listings (hide, delete) and categories (CRUD). Every action goes to admin_log.

def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        me = current_user()
        if me is None:
            flash(t("flash_login_first"))
            return redirect(url_for("login", next=request.path))
        if not me["is_admin"]:
            abort(403)
        return view(*args, **kwargs)
    return wrapped


def log_admin(db, action, target):
    db.execute("INSERT INTO admin_log (admin_id, action, target) VALUES (?, ?, ?)",
               (session["user_id"], action, target))


@app.route("/admin")
@admin_required
def admin():
    db = get_db()
    q = request.args.get("q", "").strip()
    like = f"%{q}%"
    users = db.execute(
        """SELECT u.*, (SELECT COUNT(*) FROM listings l WHERE l.seller_id = u.user_id) AS n_listings
           FROM users u WHERE u.full_name LIKE ? OR u.email LIKE ? OR u.student_id LIKE ?
           ORDER BY u.is_admin DESC, u.user_id""", (like, like, like)).fetchall()
    listings = db.execute(
        """SELECT l.listing_id, l.title, l.price, l.status, u.full_name AS seller, u.is_blocked
           FROM listings l JOIN users u ON u.user_id = l.seller_id
           WHERE l.title LIKE ? OR u.full_name LIKE ?
           ORDER BY l.listing_id DESC""", (like, like)).fetchall()
    categories = db.execute(
        """SELECT c.category_id, c.name, COUNT(l.listing_id) AS n
           FROM categories c LEFT JOIN listings l ON l.category_id = c.category_id
           WHERE c.name LIKE ? GROUP BY c.category_id ORDER BY c.name""", (like,)).fetchall()
    log = db.execute(
        """SELECT a.*, u.full_name AS admin FROM admin_log a JOIN users u ON u.user_id = a.admin_id
           ORDER BY a.log_id DESC LIMIT 20""").fetchall()
    return render_template("admin.html", users=users, listings=listings, categories=categories, log=log, q=q,
                           totals=get_stats(db)["totals"])


def get_user_or_404(db, user_id):
    user = db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    if user is None:
        abort(404)
    return user


@app.route("/admin/user/<int:user_id>/block", methods=["POST"])
@admin_required
def admin_toggle_block(user_id):
    db = get_db()
    user = get_user_or_404(db, user_id)
    if user["is_admin"]:
        flash(t("adm_cannot_block_admin"))
        return redirect(url_for("admin") + "#users")
    new = 0 if user["is_blocked"] else 1
    db.execute("UPDATE users SET is_blocked = ? WHERE user_id = ?", (new, user_id))
    log_admin(db, "block_user" if new else "unblock_user", f"user:{user_id}")
    db.commit()
    flash(t("adm_user_blocked" if new else "adm_user_unblocked", name=user["full_name"]))
    return redirect(url_for("admin") + "#users")


@app.route("/admin/user/<int:user_id>/role", methods=["POST"])
@admin_required
def admin_toggle_role(user_id):
    db = get_db()
    user = get_user_or_404(db, user_id)
    if user_id == session["user_id"]:
        flash(t("adm_role_self"))      # an admin cannot remove his own rights, so one admin always stays
        return redirect(url_for("admin") + "#users")
    if user["is_blocked"] and not user["is_admin"]:
        flash(t("adm_role_blocked"))
        return redirect(url_for("admin") + "#users")
    new = 0 if user["is_admin"] else 1
    db.execute("UPDATE users SET is_admin = ? WHERE user_id = ?", (new, user_id))
    log_admin(db, "make_admin" if new else "remove_admin", f"user:{user_id}")
    db.commit()
    flash(t("adm_now_admin" if new else "adm_not_admin", name=user["full_name"]))
    return redirect(url_for("admin") + "#users")


@app.route("/admin/listing/<int:listing_id>/hide", methods=["POST"])
@admin_required
def admin_toggle_hide(listing_id):
    db = get_db()
    item = get_listing(listing_id)
    if item["status"] == "sold":
        flash(t("adm_sold_locked"))
        return redirect(url_for("admin") + "#listings")
    new = "active" if item["status"] == "hidden" else "hidden"
    db.execute("UPDATE listings SET status = ? WHERE listing_id = ?", (new, listing_id))
    log_admin(db, "show_listing" if new == "active" else "hide_listing", f"listing:{listing_id}")
    db.commit()
    flash(t("adm_listing_shown" if new == "active" else "adm_listing_hidden"))
    return redirect(url_for("admin") + "#listings")


@app.route("/admin/listing/<int:listing_id>/delete", methods=["POST"])
@admin_required
def admin_delete_listing(listing_id):
    db = get_db()
    item = get_listing(listing_id)
    db.execute("DELETE FROM listings WHERE listing_id = ?", (listing_id,))   # messages/favourites/reviews cascade
    log_admin(db, "delete_listing", f"listing:{listing_id}")
    db.commit()
    delete_photo(item["image_path"])
    flash(t("adm_listing_deleted"))
    return redirect(url_for("admin") + "#listings")


# ---------- admin: categories (create / read / update / delete) ----------

def clean_category_name(db, name, category_id=None):
    """Returns (name, None) or (None, error text). Names are unique without looking at letter case."""
    name = " ".join((name or "").split())
    if not CATEGORY_NAME_MIN <= len(name) <= CATEGORY_NAME_MAX:
        return None, t("cat_bad_name", min=CATEGORY_NAME_MIN, max=CATEGORY_NAME_MAX)
    same = db.execute("SELECT category_id FROM categories WHERE lower(name) = lower(?) AND category_id IS NOT ?",
                      (name, category_id)).fetchone()
    if same:
        return None, t("cat_exists")
    return name, None


def get_category_or_404(db, category_id):
    cat = db.execute("SELECT * FROM categories WHERE category_id = ?", (category_id,)).fetchone()
    if cat is None:
        abort(404)
    return cat


@app.route("/admin/category/new", methods=["POST"])
@admin_required
def admin_add_category():
    db = get_db()
    name, error = clean_category_name(db, request.form.get("name"))
    if error:
        flash(error)
        return redirect(url_for("admin") + "#categories")
    cur = db.execute("INSERT INTO categories (name) VALUES (?)", (name,))
    log_admin(db, "add_category", f"category:{cur.lastrowid}")
    db.commit()
    flash(t("cat_added"))
    return redirect(url_for("admin") + "#categories")


@app.route("/admin/category/<int:category_id>/rename", methods=["POST"])
@admin_required
def admin_rename_category(category_id):
    db = get_db()
    cat = get_category_or_404(db, category_id)
    name, error = clean_category_name(db, request.form.get("name"), category_id)
    if error:
        flash(error)
        return redirect(url_for("admin") + "#categories")
    if name != cat["name"]:
        db.execute("UPDATE categories SET name = ? WHERE category_id = ?", (name, category_id))
        log_admin(db, "rename_category", f"category:{category_id}")
        db.commit()
    flash(t("cat_renamed"))
    return redirect(url_for("admin") + "#categories")


@app.route("/admin/category/<int:category_id>/delete", methods=["POST"])
@admin_required
def admin_delete_category(category_id):
    db = get_db()
    get_category_or_404(db, category_id)
    n = db.execute("SELECT COUNT(*) FROM listings WHERE category_id = ?", (category_id,)).fetchone()[0]
    if n:
        flash(t("cat_not_empty", n=n))      # listings are never deleted together with their category
        return redirect(url_for("admin") + "#categories")
    db.execute("DELETE FROM categories WHERE category_id = ?", (category_id,))
    log_admin(db, "delete_category", f"category:{category_id}")
    db.commit()
    flash(t("cat_deleted"))
    return redirect(url_for("admin") + "#categories")


if __name__ == "__main__":
    if not os.path.exists(DB_PATH):
        init_db()
    app.run(debug=os.environ.get("FLASK_DEBUG", "0") == "1")
