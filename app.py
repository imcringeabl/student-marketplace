
import hmac
import os
import re
import secrets
import sqlite3
from functools import wraps

from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from markupsafe import Markup
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "marketplace.db")

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    CSRF_ENABLED=True,
)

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


def get_lang():
    code = request.cookies.get("lang")
    if code in LANGUAGES:
        return code
    return request.accept_languages.best_match(list(LANGUAGES)) or DEFAULT_LANG


def t(key, **kwargs):
    text = TRANSLATIONS.get(get_lang(), {}).get(key) or TRANSLATIONS[DEFAULT_LANG].get(key, key)
    return text.format(**kwargs) if kwargs else text


app.jinja_env.globals.update(t=t, current_lang=get_lang, LANGUAGES=LANGUAGES)


# ---------- message filter ----------
MAX_MESSAGE_LEN = 1000
MAX_MESSAGES_PER_MINUTE = 5

BANNED_STEMS = [
    "fuck", "shit", "bitch", "asshole", "cunt",
    "хуй", "хуе", "пизд", "блят", "бляд", "сука", "ебан", "ебат", "мудак", "залуп",
    "сиктир", "амыңды", "жалбақ",
]
URL_RE = re.compile(r"(https?://|www\.|t\.me/|\b[a-z0-9-]+\.(com|ru|kz|me|io|ly|net|org|xyz)\b)", re.I)


def normalize(text):
    text = text.lower().replace("ё", "е")
    return re.sub(r"[^\w\s]|_", "", text)


def check_message(db, uid, text):
    """Return None if the message is fine, otherwise the translation key of the error."""
    if not text:
        return "msg_empty"
    if len(text) > MAX_MESSAGE_LEN:
        return "msg_too_long"
    if URL_RE.search(text):
        return "msg_links"
    clean = normalize(text)
    if any(stem in clean for stem in BANNED_STEMS):
        return "msg_profanity"
    # assumes messages.sent_at defaults to CURRENT_TIMESTAMP (UTC)
    recent = db.execute(
        "SELECT COUNT(*) FROM messages WHERE sender_id = ? AND sent_at >= datetime('now', '-1 minute')",
        (uid,)).fetchone()[0]
    if recent >= MAX_MESSAGES_PER_MINUTE:
        return "msg_too_fast"
    return None


# ---------- security: CSRF + headers ----------
def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


def csrf_field():
    return Markup('<input type="hidden" name="csrf_token" value="%s">') % csrf_token()


app.jinja_env.globals.update(csrf_token=csrf_token, csrf_field=csrf_field)


@app.before_request
def check_csrf():
    if request.method == "POST" and app.config["CSRF_ENABLED"]:
        sent = request.form.get("csrf_token", "")
        expected = session.get("csrf_token", "")
        if not expected or not hmac.compare_digest(sent, expected):
            abort(400, "CSRF token missing or invalid.")


@app.after_request
def security_headers(resp):
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "same-origin"
    return resp


# ---------- database ----------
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
    db = sqlite3.connect(DB_PATH)
    db.execute("PRAGMA foreign_keys = ON")
    with open(os.path.join(BASE_DIR, "schema.sql"), encoding="utf-8") as f:
        db.executescript(f.read())
    with open(os.path.join(BASE_DIR, "seed.sql"), encoding="utf-8") as f:
        db.executescript(f.read())
    db.execute("UPDATE users SET password_hash = ?", (generate_password_hash("password123"),))
    db.commit()
    db.close()


def current_user():
    if "user_id" not in session:
        return None
    return get_db().execute("SELECT * FROM users WHERE user_id = ?", (session["user_id"],)).fetchone()


@app.context_processor
def inject_user():
    me = current_user()
    fav_ids = set()
    if me:
        fav_ids = {r[0] for r in get_db().execute(
            "SELECT listing_id FROM favourites WHERE user_id = ?", (me["user_id"],))}
    return {"me": me, "fav_ids": fav_ids}


def safe_next(url):
    """Allow redirects to local paths only."""
    if url and url.startswith("/") and not url.startswith(("//", "/\\")) and "\\" not in url:
        return url
    return url_for("index")


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash(t("flash_login_first"))
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


# ---------- routes ----------
@app.route("/lang/<code>")
def set_language(code):
    resp = redirect(safe_next(request.args.get("next")))
    if code in LANGUAGES:
        resp.set_cookie("lang", code, max_age=60 * 60 * 24 * 365, samesite="Lax", httponly=True)
    return resp


@app.route("/")
def index():
    db = get_db()
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "")
    max_price = request.args.get("max_price", "").strip()

    sql = """SELECT l.*, c.name AS category, u.full_name AS seller
             FROM listings l
             JOIN categories c ON c.category_id = l.category_id
             JOIN users u ON u.user_id = l.seller_id
             WHERE l.status = 'active'"""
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
    sql += " ORDER BY l.price"
    listings = db.execute(sql, params).fetchall()

    categories = db.execute(
        """SELECT c.*, COUNT(l.listing_id) AS n FROM categories c
           LEFT JOIN listings l ON l.category_id = c.category_id AND l.status = 'active'
           GROUP BY c.category_id ORDER BY c.name""").fetchall()
    grouped = not (q or category or max_price)
    return render_template("index.html", listings=listings, categories=categories,
                           q=q, category=category, max_price=max_price, grouped=grouped)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        f = request.form
        student_id, name = f["student_id"].strip(), f["full_name"].strip()
        email, password = f["email"].strip().lower(), f["password"]
        if not (student_id and name and email and len(password) >= 6):
            flash(t("flash_fill_all"))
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
        flash(t("flash_welcome"))
        return redirect(url_for("index"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        user = get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], request.form["password"]):
            session.clear()
            session["user_id"] = user["user_id"]
            return redirect(safe_next(request.args.get("next")))
        flash(t("flash_wrong_login"))
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("index"))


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
            return render_template("new_listing.html", categories=categories)
        try:
            cur = db.execute(
                """INSERT INTO listings (seller_id, category_id, title, description, price, condition)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (session["user_id"], f["category_id"], title, f["description"].strip(),
                 int(price), f["condition"]))
            db.commit()
        except sqlite3.IntegrityError:
            flash(t("flash_bad_category"))
            return render_template("new_listing.html", categories=categories)
        flash(t("flash_published"))
        return redirect(url_for("listing", listing_id=cur.lastrowid))
    return render_template("new_listing.html", categories=categories)


def get_listing(listing_id):
    row = get_db().execute(
        """SELECT l.*, c.name AS category, u.full_name AS seller, u.email AS seller_email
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
    uid = session.get("user_id")

    if request.method == "POST":
        if not uid:
            return redirect(url_for("login", next=request.path))
        text = request.form.get("text", "").strip()
        if uid != item["seller_id"]:
            receiver = item["seller_id"]
        else:
            # seller may reply only to a buyer who already wrote about this listing
            rid = request.form.get("receiver_id", "")
            receiver = int(rid) if rid.isdigit() else 0
            if not db.execute("SELECT 1 FROM messages WHERE listing_id = ? AND sender_id = ?",
                              (listing_id, receiver)).fetchone():
                receiver = 0
        if receiver and receiver != uid:
            error = check_message(db, uid, text)
            if error:
                flash(t(error, n=MAX_MESSAGE_LEN))
            else:
                db.execute("INSERT INTO messages (listing_id, sender_id, receiver_id, text) VALUES (?, ?, ?, ?)",
                           (listing_id, uid, receiver, text))
                db.commit()
        return redirect(url_for("listing", listing_id=listing_id))

    messages, buyers = [], []
    buyer_filter = request.args.get("buyer", "")
    if uid:
        sql = """SELECT m.*, s.full_name AS sender FROM messages m JOIN users s ON s.user_id = m.sender_id
                 WHERE m.listing_id = ? AND (m.sender_id = ? OR m.receiver_id = ?)"""
        params = [listing_id, uid, uid]
        if uid == item["seller_id"] and buyer_filter.isdigit():
            sql += " AND (m.sender_id = ? OR m.receiver_id = ?)"
            params += [int(buyer_filter), int(buyer_filter)]
        sql += " ORDER BY m.sent_at, m.message_id"
        messages = db.execute(sql, params).fetchall()
        if uid == item["seller_id"]:
            buyers = db.execute(
                """SELECT DISTINCT u.user_id, u.full_name FROM messages m JOIN users u ON u.user_id = m.sender_id
                   WHERE m.listing_id = ? AND m.sender_id <> ?""", (listing_id, uid)).fetchall()
    return render_template("listing.html", item=item, messages=messages, buyers=buyers,
                           buyer_filter=buyer_filter)


@app.route("/listing/<int:listing_id>/sold", methods=["POST"])
@login_required
def mark_sold(listing_id):
    item = get_listing(listing_id)
    if item["seller_id"] != session["user_id"]:
        abort(403)
    db = get_db()
    db.execute("UPDATE listings SET status = 'sold' WHERE listing_id = ?", (listing_id,))
    db.commit()
    flash(t("flash_sold"))
    return redirect(url_for("listing", listing_id=listing_id))


@app.route("/my")
@login_required
def my_listings():
    rows = get_db().execute(
        """SELECT l.*, c.name AS category FROM listings l JOIN categories c ON c.category_id = l.category_id
           WHERE l.seller_id = ? ORDER BY l.created_at DESC""", (session["user_id"],)).fetchall()
    return render_template("my_listings.html", listings=rows)


@app.route("/listing/<int:listing_id>/favourite", methods=["POST"])
def toggle_favourite(listing_id):
    back = safe_next(request.form.get("next"))
    if "user_id" not in session:
        flash(t("flash_login_to_save"))
        return redirect(url_for("login", next=back))
    get_listing(listing_id)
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
        """SELECT l.*, c.name AS category, u.full_name AS seller
           FROM favourites f JOIN listings l ON l.listing_id = f.listing_id
           JOIN categories c ON c.category_id = l.category_id
           JOIN users u ON u.user_id = l.seller_id
           WHERE f.user_id = ? AND l.status <> 'hidden'
           ORDER BY f.favourite_id DESC""", (session["user_id"],)).fetchall()
    return render_template("favourites.html", listings=rows)


if __name__ == "__main__":
    if not os.path.exists(DB_PATH):
        init_db()
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
