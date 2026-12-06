"""Automated tests for the main user process.  Run:  python -m pytest -v
Each test = one test case (TC) from the Status Check Pack. TC-01 ... TC-113."""
import io
import os
import re
import sqlite3
import tempfile

import pytest

import app as marketplace

 
@pytest.fixture
def client():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    marketplace.DB_PATH = path
    marketplace.UPLOAD_DIR = tempfile.mkdtemp()      # test photos never touch static/uploads
    marketplace.init_db()
    marketplace.app.config["TESTING"] = True
    marketplace.app.config["CSRF_ENABLED"] = False   # the CSRF test turns it on itself
    marketplace.app.config["RATELIMIT_ENABLED"] = False   # the rate-limit tests turn it on themselves
    marketplace.reset_rate_limits()
    with marketplace.app.test_client() as c:
        yield c
    os.remove(path)


def register(c, sid="24B999001", email="new@kbtu.kz", password="secret123"):
    return c.post("/register", data={"student_id": sid, "full_name": "New Student",
                                     "email": email, "password": password}, follow_redirects=True)


def login(c, email="aruzhan@kbtu.kz", password="password123"):
    return c.post("/login", data={"email": email, "password": password}, follow_redirects=True)


def test_tc01_register_success(client):
    r = register(client)
    assert b"Your account was created" in r.data


def test_tc02_register_duplicate_student_id(client):
    r = register(client, sid="24B000101", email="other@kbtu.kz")  # 24B000101 already exists
    assert b"already registered" in r.data


def test_tc03_password_is_hashed(client):
    register(client, password="secret123")
    import sqlite3
    db = sqlite3.connect(marketplace.DB_PATH)
    stored = db.execute("SELECT password_hash FROM users WHERE email='new@kbtu.kz'").fetchone()[0]
    db.close()
    assert stored != "secret123" and stored.startswith(("scrypt:", "pbkdf2:"))


def test_tc04_login_wrong_password(client):
    r = login(client, password="wrong")
    assert b"Wrong email or password" in r.data


def test_tc05_post_listing(client):
    login(client)
    r = client.post("/listing/new", data={"title": "Algorithms book", "category_id": "1", "price": "3000",
                                          "condition": "used", "description": "CLRS"}, follow_redirects=True)
    assert b"Listing published" in r.data and b"Algorithms book" in r.data


def test_tc06_negative_price_rejected(client):
    login(client)
    r = client.post("/listing/new", data={"title": "Bad", "category_id": "1", "price": "-5",
                                          "condition": "used", "description": ""}, follow_redirects=True)
    assert b"price must be" in r.data


def test_tc07_search_category_and_price(client):
    r = client.get("/?category=1&max_price=4000")  # Books up to 4000
    assert b"Discrete Math lecture notes" in r.data    # 2000
    assert b"Calculus textbook" not in r.data           # 4500, too expensive
    assert b"Mechanical keyboard" not in r.data         # other category


def test_tc08_send_message(client):
    login(client, email="madina@kbtu.kz")
    client.post("/listing/1", data={"text": "Can I see it today?"})
    r = client.get("/listing/1")
    assert b"Can I see it today?" in r.data


def test_tc09_mark_sold_hides_from_search(client):
    login(client)  # aruzhan owns listing 1
    client.post("/listing/1/sold")
    r = client.get("/?q=Calculus")
    assert b"Calculus textbook" not in r.data


def test_tc10_cannot_mark_others_listing(client):
    login(client, email="dias@kbtu.kz")  # listing 1 belongs to aruzhan
    r = client.post("/listing/1/sold")
    assert r.status_code == 403


def test_tc11_post_requires_login(client):
    r = client.get("/listing/new")
    assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_tc12_favourite_toggle(client):
    login(client)  # aruzhan has listings 3 and 5 saved in seed data
    client.post("/listing/8/favourite", data={"next": "/"})
    r = client.get("/favourites")
    assert b"Mechanical keyboard" in r.data and b"Logitech wireless mouse" in r.data
    client.post("/listing/8/favourite", data={"next": "/"})        # second click removes it
    assert b"Mechanical keyboard" not in client.get("/favourites").data


def test_tc13_favourite_requires_login(client):
    r = client.post("/listing/8/favourite", data={"next": "/"})
    assert r.status_code == 302 and "/login" in r.headers["Location"]
    assert client.get("/favourites").status_code == 302


def test_tc14_home_grouped_by_category(client):
    r = client.get("/")
    assert b"cat-head" in r.data and b"Dorm items" in r.data and b"Services" in r.data


def test_tc15_favourite_redirect_is_local_only(client):
    login(client)
    r = client.post("/listing/8/favourite", data={"next": "//evil.example.com"})
    assert r.status_code == 302 and "evil.example.com" not in r.headers["Location"]


def test_tc16_favourites_are_private_per_user(client):
    login(client, email="dias@kbtu.kz")  # seed: dias saved only listing 3 (mouse); aruzhan also saved 5 (hoodie)
    r = client.get("/favourites")
    assert b"Logitech wireless mouse" in r.data and b"University hoodie" not in r.data


# ---------- security improvements ----------

def test_tc17_only_kbtu_email_can_register(client):
    r = register(client, email="someone@gmail.com")
    assert b"Only university emails" in r.data
    r = register(client, email="fake@kbtu.kz.evil.com")
    assert b"Only university emails" in r.data


def test_tc18_weak_password_rejected(client):
    assert b"at least 8 characters" in register(client, password="abc12").data
    assert b"one letter and one digit" in register(client, password="onlyletters").data


def test_tc19_bad_student_id_rejected(client):
    assert b"Student ID must look like" in register(client, sid="hello").data


def test_tc20_login_locked_after_5_fails(client):
    for _ in range(5):
        login(client, password="wrong")
    r = client.post("/login", data={"email": "aruzhan@kbtu.kz", "password": "password123"})
    assert r.status_code == 429 and b"Too many failed attempts" in r.data   # even the right password is blocked


def test_tc21_message_rate_limit(client):
    import sqlite3
    db = sqlite3.connect(marketplace.DB_PATH)   # make seed messages "old" so they don't count
    db.execute("UPDATE messages SET sent_at = datetime('now', '-1 day')")
    db.commit()
    db.close()
    login(client, email="madina@kbtu.kz")
    for i in range(6):
        client.post("/listing/1", data={"text": f"msg {i}"})
    r = client.get("/listing/1")
    assert b"msg 4" in r.data and b"msg 5" not in r.data and b"too fast" in r.data


def test_tc22_message_too_long_and_seller_reply_restricted(client):
    login(client, email="madina@kbtu.kz")
    client.post("/listing/1", data={"text": "x" * 1001})
    assert b"too long" in client.get("/listing/1").data
    client.post("/logout")
    login(client)  # aruzhan, seller of listing 1; dias never wrote about it
    r = client.post("/listing/1", data={"text": "spam", "receiver_id": "2"})
    assert r.status_code == 403


def test_tc23_sold_listing_not_in_favourites(client):
    login(client)  # aruzhan saved listings 3 (mouse) and 5 (hoodie)
    import sqlite3
    db = sqlite3.connect(marketplace.DB_PATH)
    db.execute("UPDATE listings SET status = 'sold' WHERE listing_id = 3")
    db.commit(); db.close()
    r = client.get("/favourites")
    assert b"Logitech wireless mouse" not in r.data and b"University hoodie" in r.data


def test_tc24_saved_by_counter(client):
    r = client.get("/listing/3")  # saved by aruzhan and dias in seed data
    assert b"Saved by 2" in r.data


# ---------- Week 14: TC-25 ... TC-38 (Altyngul: testing, analytics, integration) ----------

def count_rows(sql, params=()):
    """Read one number from the test database and close the connection (BUG-02)."""
    db = sqlite3.connect(marketplace.DB_PATH)
    try:
        return db.execute(sql, params).fetchone()[0]
    finally:
        db.close()


def stats_now():
    """Run the analytics function on the test database."""
    db = sqlite3.connect(marketplace.DB_PATH)
    db.row_factory = sqlite3.Row
    try:
        return marketplace.get_stats(db)
    finally:
        db.close()


def listing_form(**changes):
    data = {"title": "Algorithms book", "category_id": "1", "price": "3000", "condition": "used", "description": ""}
    data.update(changes)
    return data


def test_tc25_logout_ends_session(client):
    # US-2: after logout the user can no longer open "My listings"
    login(client)
    assert client.get("/my").status_code == 200
    client.post("/logout")
    r = client.get("/my")
    assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_tc26_listing_without_title_rejected(client):
    # US-3: an empty title is rejected and nothing is saved
    login(client)
    before = count_rows("SELECT COUNT(*) FROM listings")
    r = client.post("/listing/new", data=listing_form(title="   "), follow_redirects=True)
    assert b"Title is required" in r.data
    assert count_rows("SELECT COUNT(*) FROM listings") == before


def test_tc27_keyword_search(client):
    # US-4: keyword search finds matching titles only
    r = client.get("/?q=textbook")
    assert b"Calculus textbook" in r.data and b"Statistics textbook" in r.data
    assert b"Logitech wireless mouse" not in r.data


def test_tc28_sold_and_hidden_not_in_search(client):
    # US-4 / US-6: only active listings are shown in search
    r = client.get("/?q=e")  # matches almost every title
    assert b"USB-C charger 65W" not in r.data          # sold
    assert b"Physics 1 problem book" not in r.data     # hidden
    assert b"Mechanical keyboard" in r.data            # active


def test_tc29_seller_cannot_message_self(client):
    # US-5: a seller cannot send a message to themselves
    before = count_rows("SELECT COUNT(*) FROM messages WHERE listing_id = 1")
    login(client)  # aruzhan is the seller of listing 1
    client.post("/listing/1", data={"text": "Message to myself", "receiver_id": "1"})  # 1 = aruzhan herself
    assert count_rows("SELECT COUNT(*) FROM messages WHERE listing_id = 1") == before


def test_tc30_users_see_only_their_conversations(client):
    # Security / US-5: Dias must not see the Madina-Aruzhan conversation about listing 1
    login(client, email="madina@kbtu.kz")   # Madina is in this conversation and sees it
    assert b"Is the Calculus book still available?" in client.get("/listing/1").data
    client.post("/logout")
    login(client, email="dias@kbtu.kz")     # Dias is not in it and must not see it
    assert b"Is the Calculus book still available?" not in client.get("/listing/1").data


def test_tc31_unknown_listing_404(client):
    # Reliability: a listing that does not exist gives "404 Not Found", not a crash
    assert client.get("/listing/9999").status_code == 404


def test_tc32_stats_numbers_are_correct(client):
    # Analytics: /stats shows correct numbers from the seed data
    s = stats_now()
    assert s["by_status"] == {"active": 17, "sold": 2, "hidden": 1}
    books = next(c for c in s["by_category"] if c["name"] == "Books")
    assert books["active"] == 5 and books["avg_price"] == 4100   # (4500+2000+7000+3000+4000) / 5
    assert s["top_favourites"][0]["title"] == "Logitech wireless mouse"   # saved 2 times
    r = client.get("/stats")
    assert r.status_code == 200 and b"4,100" in r.data


def test_tc33_stats_update_after_sale(client):
    # Analytics + integration: marking a listing as sold changes the statistics
    login(client)  # aruzhan owns listing 1 (Books, 4500)
    client.post("/listing/1/sold")
    s = stats_now()
    assert s["by_status"]["sold"] == 3 and s["by_status"]["active"] == 16
    books = next(c for c in s["by_category"] if c["name"] == "Books")
    assert books["active"] == 4 and books["avg_price"] == 4000   # (2000+7000+3000+4000) / 4


def test_tc34_title_longer_than_100_rejected(client):
    # BUG-03 fix: a title longer than 100 characters is rejected, when posting and when editing
    login(client)
    before = count_rows("SELECT COUNT(*) FROM listings")
    r = client.post("/listing/new", data=listing_form(title="Test " + "h" * 200), follow_redirects=True)
    assert b"at most 100 characters" in r.data
    assert count_rows("SELECT COUNT(*) FROM listings") == before
    r = client.post("/listing/1/edit", data=listing_form(title="Test " + "h" * 200), follow_redirects=True)
    assert b"at most 100 characters" in r.data
    assert count_rows("SELECT length(title) FROM listings WHERE listing_id = 1") <= 100


def test_tc35_owner_can_edit_price(client):
    # Edit: the owner changes the price of her listing
    login(client)  # aruzhan owns listing 1 (4500)
    r = client.post("/listing/1/edit", data=listing_form(title="Calculus textbook, Stewart 8th ed", price="3999"),
                    follow_redirects=True)
    assert b"Listing updated" in r.data and b"3,999" in r.data
    assert count_rows("SELECT price FROM listings WHERE listing_id = 1") == 3999


def test_tc36_other_user_cannot_edit(client):
    # Edit security: another user gets 403 and the price does not change
    login(client, email="dias@kbtu.kz")
    r = client.post("/listing/1/edit", data=listing_form(price="1"))
    assert r.status_code == 403
    assert count_rows("SELECT price FROM listings WHERE listing_id = 1") == 4500


def test_tc37_owner_can_delete_listing_in_favourites(client):
    # Delete: dias deletes listing 3, which two users saved; its favourites are removed too (no error)
    login(client, email="dias@kbtu.kz")
    r = client.post("/listing/3/delete", follow_redirects=True)
    assert b"Listing deleted" in r.data
    assert client.get("/listing/3").status_code == 404
    assert count_rows("SELECT COUNT(*) FROM favourites WHERE listing_id = 3") == 0


def test_tc38_other_user_cannot_delete(client):
    # Delete security: another user gets 403 and the listing stays
    login(client, email="dias@kbtu.kz")   # listing 1 belongs to aruzhan
    assert client.post("/listing/1/delete").status_code == 403
    assert count_rows("SELECT COUNT(*) FROM listings WHERE listing_id = 1") == 1


def test_tc39_csrf_token_required(client):
    marketplace.app.config["CSRF_ENABLED"] = True
    try:
        r = client.post("/login", data={"email": "aruzhan@kbtu.kz", "password": "password123"})
        assert r.status_code == 400                       # no token -> rejected
        page = client.get("/login").data.decode()
        token = page.split('name="csrf_token" value="')[1].split('"')[0]
        r = client.post("/login", data={"email": "aruzhan@kbtu.kz", "password": "password123",
                                        "csrf_token": token})
        assert r.status_code == 302                       # valid token -> logged in
        r = client.post("/listing/1/delete", data={"csrf_token": "fake"})
        assert r.status_code == 400                       # forged token -> rejected
    finally:
        marketplace.app.config["CSRF_ENABLED"] = False


# ---------- photos ----------
import base64
import io

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")


def new_listing_with_photo(c, content=PNG, filename="book.png", title="Book with photo"):
    return c.post("/listing/new", data={"title": title, "category_id": "1", "price": "1000", "condition": "used",
                                        "description": "", "photo": (io.BytesIO(content), filename)},
                  content_type="multipart/form-data")


def test_tc40_upload_photo(client):
    # a real image is saved to disk, its path is stored in listings.image_path and it is shown on the page
    login(client)
    r = new_listing_with_photo(client)
    assert r.status_code == 302
    path = count_rows("SELECT 1 FROM listings WHERE title = 'Book with photo' AND image_path LIKE 'uploads/%.png'")
    assert path == 1
    db = sqlite3.connect(marketplace.DB_PATH)
    stored = db.execute("SELECT image_path FROM listings WHERE title = 'Book with photo'").fetchone()[0]
    db.close()
    assert os.path.exists(os.path.join(marketplace.UPLOAD_DIR, os.path.basename(stored)))
    assert stored.encode() in client.get(r.headers["Location"]).data     # <img src=".../uploads/xxx.png">

def test_tc41_fake_image_rejected(client):
    # a text file renamed to .png is not an image: nothing is saved, no listing is created
    login(client)
    r = new_listing_with_photo(client, content=b"this is not an image", filename="evil.png", title="Fake photo")
    assert b"JPG, PNG, WEBP or GIF" in r.data
    assert count_rows("SELECT COUNT(*) FROM listings WHERE title = 'Fake photo'") == 0
    assert os.listdir(marketplace.UPLOAD_DIR) == []


def test_tc42_listing_without_photo_still_works(client):
    login(client)
    r = client.post("/listing/new", data={"title": "No photo", "category_id": "1", "price": "1", "condition": "new",
                                          "description": ""})
    assert r.status_code == 302
    assert count_rows("SELECT COUNT(*) FROM listings WHERE title = 'No photo' AND image_path IS NULL") == 1


def test_tc43_edit_replace_and_remove_photo(client):
    login(client)
    r = new_listing_with_photo(client)
    lid = int(r.headers["Location"].rsplit("/", 1)[1])
    old = os.listdir(marketplace.UPLOAD_DIR)
    assert len(old) == 1
    client.post(f"/listing/{lid}/edit", data={"title": "Book with photo", "category_id": "1", "price": "1000",
                "condition": "used", "description": "", "photo": (io.BytesIO(PNG), "new.png")},
                content_type="multipart/form-data")
    new = os.listdir(marketplace.UPLOAD_DIR)
    assert len(new) == 1 and new != old                      # replaced, the old file is deleted
    client.post(f"/listing/{lid}/edit", data={"title": "Book with photo", "category_id": "1", "price": "1000",
                "condition": "used", "description": "", "remove_photo": "1"})
    assert os.listdir(marketplace.UPLOAD_DIR) == []
    assert count_rows(f"SELECT COUNT(*) FROM listings WHERE listing_id = {lid} AND image_path IS NULL") == 1


def test_tc44_delete_listing_removes_photo_file(client):
    login(client)
    r = new_listing_with_photo(client)
    lid = int(r.headers["Location"].rsplit("/", 1)[1])
    assert len(os.listdir(marketplace.UPLOAD_DIR)) == 1
    client.post(f"/listing/{lid}/delete")
    assert os.listdir(marketplace.UPLOAD_DIR) == []


# ---------- messages: unread counter and inbox ----------

def test_tc45_new_message_is_unread_and_shown_to_receiver(client):
    # dias writes about aruzhan's listing 1 -> aruzhan sees "You have 1 new message" and the badge on the button
    login(client, email="dias@kbtu.kz")
    client.post("/listing/1", data={"text": "Is it still available?"})
    assert count_rows("SELECT COUNT(*) FROM messages WHERE text = 'Is it still available?' AND is_read = 0") == 1
    client.post("/logout")
    page = login(client, email="aruzhan@kbtu.kz").data       # seed also has 1 unread message from madina
    assert b"new message" in page and b"fab-badge" in page


def test_tc46_opening_conversation_marks_messages_read(client):
    login(client, email="aruzhan@kbtu.kz")
    before = count_rows("SELECT COUNT(*) FROM messages WHERE receiver_id = 1 AND is_read = 0")
    assert before >= 1
    page = client.get("/listing/1").data
    assert b"tag new" in page                                # shown as New on this visit
    assert count_rows("SELECT COUNT(*) FROM messages WHERE receiver_id = 1 AND listing_id = 1 AND is_read = 0") == 0


def test_tc47_inbox_lists_my_conversations_only(client):
    login(client, email="aruzhan@kbtu.kz")
    page = client.get("/inbox").data.decode()
    assert "Calculus textbook" in page                       # her conversation with madina
    assert "Logitech" not in page and "keyboard" not in page.lower()   # other people's chats are not shown


def test_tc48_inbox_requires_login(client):
    r = client.get("/inbox")
    assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_tc49_sort_most_expensive_first(client):
    db = sqlite3.connect(marketplace.DB_PATH)
    expected = [r[0] for r in db.execute(
        "SELECT title FROM listings WHERE status = 'active' ORDER BY price DESC LIMIT 3")]
    db.close()
    html = client.get("/?sort=price_desc").data.decode("utf-8")
    positions = [html.index(t) for t in expected]
    assert positions == sorted(positions)       # the most expensive listing comes first


def test_tc50_filter_used_only(client):
    db = sqlite3.connect(marketplace.DB_PATH)
    used = [r[0] for r in db.execute("SELECT title FROM listings WHERE condition='used' AND status='active'")]
    new = [r[0] for r in db.execute("SELECT title FROM listings WHERE condition='new' AND status='active'")]
    db.close()
    html = client.get("/?condition=used").data.decode("utf-8")
    assert used and all(t in html for t in used)      # every used item is shown
    assert new and all(t not in html for t in new)    # no new items


def test_tc51_update_schema_keeps_users(client):
    register(client)                                   # a new user is saved in the database
    db = sqlite3.connect(marketplace.DB_PATH)
    db.execute("DROP TABLE favourites")                # pretend an old database misses this table
    db.commit()
    marketplace.update_schema()                        # what the site does on start-up
    users = db.execute("SELECT COUNT(*) FROM users WHERE email='new@kbtu.kz'").fetchone()[0]
    tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    db.close()
    assert users == 1 and "favourites" in tables       # the user is still there, the table is back



# ---------- ratings, feedback, campus fields (TC-52 ... TC-62) ----------

def review_form(rating="5", comment="Great seller"):
    return {"rating": rating, "comment": comment}


def test_tc52_buyer_can_review_sold_listing(client):
    # listing 1 is sold; madina wrote about it, so she may review aruzhan
    login(client)
    client.post("/listing/1/sold")
    client.post("/logout")
    login(client, email="madina@kbtu.kz")
    assert b"Rate the seller" in client.get("/listing/1").data
    r = client.post("/listing/1/review", data=review_form("4", "Pickup was easy"), follow_redirects=True)
    assert b"review was saved" in r.data and b"Pickup was easy" in r.data
    assert count_rows("SELECT rating FROM reviews WHERE listing_id = 1 AND reviewer_id = 3") == 4


def test_tc53_cannot_review_unsold_listing(client):
    login(client, email="madina@kbtu.kz")            # listing 1 is still active
    r = client.post("/listing/1/review", data=review_form(), follow_redirects=True)
    assert b"after the item is sold" in r.data
    assert count_rows("SELECT COUNT(*) FROM reviews WHERE listing_id = 1") == 0


def test_tc54_seller_cannot_review_self(client):
    login(client, email="dias@kbtu.kz")              # dias sold listing 4
    r = client.post("/listing/4/review", data=review_form(), follow_redirects=True)
    assert b"Only buyers can review" in r.data
    assert count_rows("SELECT COUNT(*) FROM reviews WHERE reviewer_id = 2") == 0


def test_tc55_stranger_cannot_review(client):
    login(client, email="timur@kbtu.kz")             # never wrote about sold listing 4
    r = client.post("/listing/4/review", data=review_form(), follow_redirects=True)
    assert b"messaged the seller" in r.data


def test_tc56_one_review_per_deal(client):
    login(client)                                    # seed: aruzhan already reviewed listing 4
    db = sqlite3.connect(marketplace.DB_PATH)
    db.execute("INSERT INTO messages (listing_id, sender_id, receiver_id, text) VALUES (4, 1, 2, 'hi')")
    db.commit(); db.close()
    r = client.post("/listing/4/review", data=review_form("1"), follow_redirects=True)
    assert b"already reviewed" in r.data
    assert count_rows("SELECT COUNT(*) FROM reviews WHERE listing_id = 4 AND reviewer_id = 1") == 1


def test_tc57_rating_must_be_1_to_5(client):
    login(client)
    client.post("/listing/1/sold")
    client.post("/logout")
    login(client, email="madina@kbtu.kz")
    for bad in ("0", "6", "abc", ""):
        r = client.post("/listing/1/review", data=review_form(bad), follow_redirects=True)
        assert b"1 to 5" in r.data
    assert count_rows("SELECT COUNT(*) FROM reviews WHERE listing_id = 1") == 0


def test_tc58_review_requires_login_and_csrf(client):
    r = client.post("/listing/4/review", data=review_form())
    assert r.status_code == 302 and "/login" in r.headers["Location"]
    marketplace.app.config["CSRF_ENABLED"] = True
    try:
        login_page = client.get("/login")
        r = client.post("/listing/4/review", data=review_form())
        assert r.status_code == 400
    finally:
        marketplace.app.config["CSRF_ENABLED"] = False


def test_tc59_average_rating_shown(client):
    # seed: dias has one review (5 stars) -> shown on his seller page and on his listing card
    page = client.get("/seller/2").data
    assert b"Great" not in page and b"5.0" in page and b"Charger was exactly as described" in page
    assert b"5.0" in client.get("/?q=mouse").data
    assert client.get("/seller/9999").status_code == 404


def test_tc60_course_and_pickup_saved_and_filtered(client):
    login(client)
    client.post("/listing/new", data=listing_form(title="Linear algebra notes", course="math 201",
                                                  pickup_place="Library"))
    assert count_rows("SELECT COUNT(*) FROM listings WHERE title='Linear algebra notes' AND course='MATH201' "
                      "AND pickup_place='Library'") == 1
    r = client.get("/?course=MATH201").data
    assert b"Linear algebra notes" in r and b"Calculus textbook" not in r and b"Library" in r


def test_tc61_bad_course_rejected(client):
    login(client)
    r = client.post("/listing/new", data=listing_form(title="Bad course", course="<script>"), follow_redirects=True)
    assert b"letters and digits only" in r.data
    assert count_rows("SELECT COUNT(*) FROM listings WHERE title = 'Bad course'") == 0


def test_tc62_sort_best_rated_sellers(client):
    html = client.get("/?sort=rating").data.decode("utf-8")
    assert html.index("Python tutoring") < html.index("Calculus textbook")   # aigerim has a review, aruzhan none


# ---------- Week 13 (Altyngul): TC-63 ... TC-77 (incl. TC-73 end-to-end) ----------
# Altyngul: these tests cover the branches that were not tested yet (coverage 92% -> 95%+).

def test_tc63_old_database_is_upgraded(client):
    # Reliability: an old marketplace.db without image_path / is_read is upgraded and old messages count as read
    fd, old = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    db = sqlite3.connect(old)
    db.executescript("""CREATE TABLE listings (listing_id INTEGER PRIMARY KEY, title TEXT);
                        CREATE TABLE messages (message_id INTEGER PRIMARY KEY, receiver_id INTEGER, text TEXT);
                        INSERT INTO messages (receiver_id, text) VALUES (1, 'old message');""")
    db.commit(); db.close()
    saved = marketplace.DB_PATH
    marketplace.DB_PATH = old
    try:
        marketplace.migrate_db()
        marketplace.migrate_db()                              # running twice must not fail
        db = sqlite3.connect(old)
        listing_cols = {r[1] for r in db.execute("PRAGMA table_info(listings)")}
        message_cols = {r[1] for r in db.execute("PRAGMA table_info(messages)")}
        is_read = db.execute("SELECT is_read FROM messages").fetchone()[0]
        db.close()
    finally:
        marketplace.DB_PATH = saved
        os.remove(old)
    assert "image_path" in listing_cols and "is_read" in message_cols
    assert is_read == 1


def test_tc64_image_type_is_detected_by_first_bytes(client):
    # Security: the file type comes from the content, not from the file name
    assert marketplace.detect_image_ext(b"\xff\xd8\xff\xe0" + b"0" * 8) == "jpg"
    assert marketplace.detect_image_ext(PNG[:12]) == "png"
    assert marketplace.detect_image_ext(b"GIF89a" + b"0" * 6) == "gif"
    assert marketplace.detect_image_ext(b"RIFF1234WEBP") == "webp"
    assert marketplace.detect_image_ext(b"%PDF-1.4 text") is None
    assert marketplace.detect_image_ext(b"") is None


def test_tc65_too_big_photo_rejected(client):
    # Photos: a file above the size limit is rejected with a message, no listing and no file are created
    login(client)
    limit = marketplace.app.config["MAX_CONTENT_LENGTH"]
    marketplace.app.config["MAX_CONTENT_LENGTH"] = 200       # make the limit tiny for this test
    try:
        r = new_listing_with_photo(client, content=PNG + b"0" * 1000, title="Huge photo")
        assert r.status_code == 302
        assert b"too large" in client.get("/listing/new").data
    finally:
        marketplace.app.config["MAX_CONTENT_LENGTH"] = limit
    assert count_rows("SELECT COUNT(*) FROM listings WHERE title = 'Huge photo'") == 0
    assert os.listdir(marketplace.UPLOAD_DIR) == []


def test_tc66_register_validation_and_duplicate_email(client):
    # US-1: empty fields are rejected; the same email cannot be used twice; nothing extra is saved
    before = count_rows("SELECT COUNT(*) FROM users")
    r = client.post("/register", data={"student_id": "", "full_name": "", "email": "", "password": ""})
    assert b"Fill in all fields" in r.data
    r = register(client, sid="24B999777", email="aruzhan@kbtu.kz")     # email already taken
    assert b"already registered" in r.data
    assert count_rows("SELECT COUNT(*) FROM users") == before


def test_tc67_login_redirects_only_to_local_pages(client):
    # Security: after login the user goes to `next` only if it is a local path (no open redirect)
    r = client.post("/login?next=/inbox", data={"email": "aruzhan@kbtu.kz", "password": "password123"})
    assert r.status_code == 302 and r.headers["Location"].endswith("/inbox")
    client.post("/logout")
    r = client.post("/login?next=//evil.example.com", data={"email": "aruzhan@kbtu.kz", "password": "password123"})
    assert r.status_code == 302 and "evil.example.com" not in r.headers["Location"]
    assert marketplace.safe_next("https://evil.example.com") == "/"
    assert marketplace.safe_next(None) == "/"


def test_tc68_message_edge_cases(client):
    # US-5: anonymous user -> login; empty text is not saved; the seller can reply to a buyer who wrote
    before = count_rows("SELECT COUNT(*) FROM messages")
    r = client.post("/listing/1", data={"text": "hello"})                  # not logged in
    assert r.status_code == 302 and "/login" in r.headers["Location"]
    login(client, email="madina@kbtu.kz")
    client.post("/listing/1", data={"text": "    "})                       # only spaces
    assert count_rows("SELECT COUNT(*) FROM messages") == before
    client.post("/logout")
    login(client)                                                          # aruzhan, seller; madina wrote in seed data
    r = client.post("/listing/1", data={"text": "See you at 5pm", "receiver_id": "3"})
    assert r.status_code == 302
    assert count_rows("SELECT COUNT(*) FROM messages WHERE text = 'See you at 5pm' AND receiver_id = 3 AND is_read = 0") == 1


def test_tc69_invalid_category_rejected_and_photo_cleaned(client):
    # US-3 + photos: a wrong category gives an error, no listing is saved and the uploaded file is removed
    login(client)
    r = client.post("/listing/new", data={"title": "Wrong category", "category_id": "999", "price": "100",
                                          "condition": "used", "description": "",
                                          "photo": (io.BytesIO(PNG), "a.png")},
                    content_type="multipart/form-data")
    assert b"Invalid category or condition" in r.data
    assert count_rows("SELECT COUNT(*) FROM listings WHERE title = 'Wrong category'") == 0
    assert os.listdir(marketplace.UPLOAD_DIR) == []


def test_tc70_edit_validation_keeps_old_data(client):
    # Edit: empty title, bad photo and wrong condition are rejected; the listing stays unchanged
    login(client)  # aruzhan owns listing 1
    r = client.post("/listing/1/edit", data=listing_form(title="  "))
    assert b"Title is required" in r.data
    r = client.post("/listing/1/edit", data=listing_form(title="Changed", photo=(io.BytesIO(b"not an image"), "x.png")),
                    content_type="multipart/form-data")
    assert b"JPG, PNG, WEBP or GIF" in r.data
    r = client.post("/listing/1/edit", data=listing_form(title="Changed", condition="broken"))
    assert b"Invalid category or condition" in r.data
    assert count_rows("SELECT title FROM listings WHERE listing_id = 1") == "Calculus textbook, Stewart 8th ed"
    assert client.get("/listing/1/edit").status_code == 200


def test_tc71_unknown_listing_gives_404_everywhere(client):
    # Reliability: every action on a listing that does not exist returns 404, never a crash
    login(client)
    assert client.post("/listing/9999/sold").status_code == 404
    assert client.post("/listing/9999/delete").status_code == 404
    assert client.get("/listing/9999/edit").status_code == 404
    assert client.post("/listing/9999/favourite", data={"next": "/"}).status_code == 404
    marketplace.delete_photo("uploads/this-file-does-not-exist.png")     # deleting a missing file must not crash
    marketplace.delete_photo(None)


def test_tc72_inbox_groups_chats_and_counts_unread(client):
    # Messages: one chat = one listing + one other person; the inbox counts only unread messages sent to me
    login(client, email="madina@kbtu.kz")
    client.post("/listing/1", data={"text": "Second question"})
    client.post("/logout")
    login(client, email="aruzhan@kbtu.kz")
    assert count_rows("SELECT COUNT(*) FROM messages WHERE receiver_id = 1 AND is_read = 0") == 2
    page = client.get("/inbox").data.decode()
    assert page.count("Calculus textbook") == 1                  # 3 messages, but one conversation
    assert client.get("/listing/1").status_code == 200           # opening the listing marks them as read
    assert count_rows("SELECT COUNT(*) FROM messages WHERE receiver_id = 1 AND is_read = 0") == 0


def test_tc73_end_to_end_full_process(client):
    # End-to-end: register -> log in -> post listing -> search -> message seller -> reply -> mark as sold -> Stats
    # seller registers and posts a listing (with a photo)
    assert b"Your account was created" in register(client, sid="24B111111", email="seller@kbtu.kz").data
    r = new_listing_with_photo(client, title="E2E Laptop stand")
    assert r.status_code == 302
    lid = int(r.headers["Location"].rsplit("/", 1)[1])
    client.post("/logout")
    # buyer registers, finds the listing by search and writes to the seller
    register(client, sid="24B222222", email="buyer@kbtu.kz")
    assert b"E2E Laptop stand" in client.get("/?q=Laptop stand").data
    client.post(f"/listing/{lid}", data={"text": "Is the stand still available?"})
    assert count_rows("SELECT COUNT(*) FROM messages WHERE listing_id = ? AND is_read = 0", (lid,)) == 1
    client.post("/logout")
    # seller sees the new message, replies, then marks the item as sold
    page = login(client, email="seller@kbtu.kz", password="secret123").data
    assert b"new message" in page
    assert b"E2E Laptop stand" in client.get("/inbox").data            # the conversation is in the seller's inbox
    buyer_id = count_rows("SELECT user_id FROM users WHERE email = 'buyer@kbtu.kz'")
    client.post(f"/listing/{lid}", data={"text": "Yes, come today", "receiver_id": str(buyer_id)})
    before_sold = stats_now()["by_status"]["sold"]
    client.post(f"/listing/{lid}/sold")
    # the item disappears from search and the statistics change
    assert b"E2E Laptop stand" not in client.get("/?q=Laptop stand").data
    assert count_rows("SELECT status FROM listings WHERE listing_id = ?", (lid,)) == "sold"
    s = stats_now()
    assert s["by_status"]["sold"] == before_sold + 1
    assert s["totals"]["messages"] == 6 + 2 and s["totals"]["users"] == 11 + 2
    assert client.get("/stats").status_code == 200


def test_tc74_sort_and_filter_ignore_bad_values(client):
    # Search: an unknown sort value or condition is ignored (never put into the SQL) and the page still works
    r = client.get("/?sort=price%3B%20DROP%20TABLE%20users&condition=broken")
    assert r.status_code == 200
    assert count_rows("SELECT COUNT(*) FROM users") == 11      # 10 students + 1 admin from seed.sql
    html = client.get("/?sort=newest&condition=new").data.decode("utf-8")
    assert "Python tutoring" in html and "Calculus textbook" not in html


def test_tc75_review_text_too_long_rejected(client):
    # Reviews: feedback above 500 characters is rejected and no review is saved
    login(client)
    client.post("/listing/1/sold")
    client.post("/logout")
    login(client, email="madina@kbtu.kz")
    r = client.post("/listing/1/review", data=review_form("5", "x" * 501), follow_redirects=True)
    assert b"too long" in r.data
    assert count_rows("SELECT COUNT(*) FROM reviews WHERE listing_id = 1") == 0


def test_tc76_campus_fields_validated_on_create_and_edit(client):
    # Campus fields: a too long pickup place and a bad course code are rejected; the old data stays
    login(client)
    r = client.post("/listing/new", data=listing_form(title="Long pickup", pickup_place="P" * 41), follow_redirects=True)
    assert b"at most 40" in r.data
    assert count_rows("SELECT COUNT(*) FROM listings WHERE title = 'Long pickup'") == 0
    r = client.post("/listing/1/edit", data=listing_form(title="Calculus textbook, Stewart 8th ed", course="<b>"))
    assert b"letters and digits only" in r.data
    assert count_rows("SELECT course FROM listings WHERE listing_id = 1") == "MATH101"


def test_tc77_register_page_opens(client):
    # US-1: the registration form is available without login
    r = client.get("/register")
    assert r.status_code == 200 and b"Student ID" in r.data


# ---------- Cookie / session protection: TC-78 ... TC-79 ----------

def test_tc78_session_cookie_flags(client):
    cookie = client.get("/login").headers.get("Set-Cookie", "")
    assert "HttpOnly" in cookie
    assert "SameSite=Lax" in cookie
    assert cookie.startswith("sm_session=")


def test_tc79_security_headers(client):
    h = client.get("/").headers
    assert h["X-Content-Type-Options"] == "nosniff"
    assert h["X-Frame-Options"] == "DENY"
    assert "frame-ancestors 'none'" in h["Content-Security-Policy"]


# ---------- rate limiter ----------

def test_tc80_rate_limit_login_per_ip(client):
    """11th login POST from one IP within a minute -> 429, even with different emails."""
    marketplace.app.config["RATELIMIT_ENABLED"] = True
    try:
        for i in range(10):
            r = client.post("/login", data={"email": f"user{i}@kbtu.kz", "password": "x"})
            assert r.status_code != 429
        r = client.post("/login", data={"email": "aruzhan@kbtu.kz", "password": "password123"})
        assert r.status_code == 429
        assert int(r.headers["Retry-After"]) > 0
    finally:
        marketplace.app.config["RATELIMIT_ENABLED"] = False


def test_tc81_rate_limit_register(client):
    marketplace.app.config["RATELIMIT_ENABLED"] = True
    try:
        for i in range(5):
            register(client, sid=f"24B99910{i}", email=f"spam{i}@kbtu.kz")
            client.post("/logout")
        r = client.post("/register", data={"student_id": "24B999199", "full_name": "Bot",
                                           "email": "spam9@kbtu.kz", "password": "secret123"})
        assert r.status_code == 429
    finally:
        marketplace.app.config["RATELIMIT_ENABLED"] = False


def test_tc82_rate_limit_window_and_ips():
    """Unit test of the sliding window: other IPs are not affected, old requests expire."""
    marketplace.reset_rate_limits()
    for _ in range(10):
        assert marketplace.rate_limit_hit("1.1.1.1", "POST", "/login", now=100.0) == 0
    assert marketplace.rate_limit_hit("1.1.1.1", "POST", "/login", now=101.0) > 0   # blocked
    assert marketplace.rate_limit_hit("2.2.2.2", "POST", "/login", now=101.0) == 0  # other IP is fine
    assert marketplace.rate_limit_hit("1.1.1.1", "POST", "/login", now=161.0) == 0  # window passed
    marketplace.reset_rate_limits()


# ---------- secret key ----------

def test_tc83_secret_key_not_hardcoded(monkeypatch, tmp_path):
    monkeypatch.setattr(marketplace, "SECRET_KEY_FILE", str(tmp_path / "secret_key"))
    monkeypatch.delenv("SECRET_KEY", raising=False)
    k1 = marketplace.load_secret_key()                 # no env -> random key saved to file
    assert len(k1) >= 32 and k1 != "dev-only-change-me"
    assert marketplace.load_secret_key() == k1          # same key after restart (sessions survive)
    monkeypatch.setenv("SECRET_KEY", "short")
    with pytest.raises(RuntimeError):                   # weak key from env is refused
        marketplace.load_secret_key()
    monkeypatch.setenv("SECRET_KEY", "a" * 64)
    assert marketplace.load_secret_key() == "a" * 64    # env variable wins


# ---------- admin panel ----------

def test_tc84_admin_page_needs_login(client):
    r = client.get("/admin")
    assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_tc85_student_cannot_open_admin(client):
    login(client)                                   # aruzhan is a normal student
    assert client.get("/admin").status_code == 403
    assert client.post("/admin/user/2/block").status_code == 403
    assert client.post("/admin/listing/1/delete").status_code == 403


def test_tc86_admin_sees_panel(client):
    login(client, email="admin@kbtu.kz")
    r = client.get("/admin")
    assert r.status_code == 200 and b"Admin panel" in r.data and b"aruzhan@kbtu.kz" in r.data


def test_tc87_blocked_user_cannot_log_in_and_is_logged_out(client):
    other = marketplace.app.test_client()
    login(other)                                     # aruzhan logged in in another browser
    login(client, email="admin@kbtu.kz")
    client.post("/admin/user/1/block")
    assert other.get("/my").status_code == 302       # existing session is ended
    r = login(marketplace.app.test_client())
    assert b"account is blocked" in r.data
    db = sqlite3.connect(marketplace.DB_PATH)
    assert db.execute("SELECT COUNT(*) FROM admin_log WHERE action='block_user' AND target='user:1'").fetchone()[0] == 1
    db.close()


def test_tc88_admin_cannot_be_blocked(client):
    login(client, email="admin@kbtu.kz")
    admin_id = count_rows("SELECT user_id FROM users WHERE email='admin@kbtu.kz'")
    r = client.post(f"/admin/user/{admin_id}/block", follow_redirects=True)
    assert b"cannot be blocked" in r.data


def test_tc89_admin_hides_and_deletes_listing(client):
    db = sqlite3.connect(marketplace.DB_PATH)
    lid, title = db.execute("SELECT listing_id, title FROM listings WHERE status='active' LIMIT 1").fetchone()
    db.close()
    login(client, email="admin@kbtu.kz")
    client.post(f"/admin/listing/{lid}/hide")
    assert title.encode() not in client.get("/").data          # hidden from search
    client.post(f"/admin/listing/{lid}/delete")
    assert client.get(f"/listing/{lid}").status_code == 404


def test_tc90_next_with_backslash_is_not_an_open_redirect(client):
    # Security: browsers treat "/\evil.com" like "//evil.com", so it must not be used as `next`
    with marketplace.app.test_request_context():
        assert marketplace.safe_next("/\\evil.example.com") == "/"
        assert marketplace.safe_next("/my") == "/my"


# ---------- multi-language (en / ru / kk) and message filter ----------

def test_tc91_language_switch_ru_and_kk(client):
    r = client.get("/lang/ru?next=/")
    assert r.status_code == 302 and "lang=ru" in r.headers["Set-Cookie"]
    page = client.get("/").data.decode()
    assert "Что вам нужно сегодня?" in page and 'lang="ru"' in page
    client.get("/lang/kk")
    assert "Бүгін сізге не керек?" in client.get("/").data.decode()


def test_tc92_unknown_language_is_ignored(client):
    r = client.get("/lang/xx?next=//evil.example.com")
    assert "Set-Cookie" not in r.headers or "lang=" not in r.headers["Set-Cookie"]
    assert "evil.example.com" not in r.headers["Location"]          # next is still checked
    assert b"What do you need today?" in client.get("/").data         # default English


def test_tc93_browser_language_is_used(client):
    page = client.get("/", headers={"Accept-Language": "ru-RU,ru;q=0.9"}).data.decode()
    assert "Что вам нужно сегодня?" in page


def test_tc94_message_with_link_or_profanity_is_rejected(client):
    login(client, email="dias@kbtu.kz")
    lid = count_rows("SELECT listing_id FROM listings WHERE seller_id <> 2 AND status = 'active' LIMIT 1")
    before = count_rows("SELECT COUNT(*) FROM messages")
    r = client.post(f"/listing/{lid}", data={"text": "pay here https://evil.example.com"}, follow_redirects=True)
    assert b"Links are not allowed" in r.data
    r = client.post(f"/listing/{lid}", data={"text": "ты с*ука"}, follow_redirects=True)
    assert b"inappropriate language" in r.data
    assert count_rows("SELECT COUNT(*) FROM messages") == before
    client.post(f"/listing/{lid}", data={"text": "Is it still available?"})
    assert count_rows("SELECT COUNT(*) FROM messages") == before + 1


def test_tc95_env_file_is_loaded_but_real_env_wins(tmp_path, monkeypatch):
    # .env.example -> .env: values are read, comments are skipped, a real environment variable is not overwritten
    env = tmp_path / ".env"
    env.write_text("# comment\nSM_TEST_A='from file'\nSM_TEST_B=from file\nbroken line\n", encoding="utf-8")
    monkeypatch.delenv("SM_TEST_A", raising=False)
    monkeypatch.setenv("SM_TEST_B", "real")
    marketplace.load_env_file(str(env))
    assert os.environ["SM_TEST_A"] == "from file"
    assert os.environ["SM_TEST_B"] == "real"
    marketplace.load_env_file(str(tmp_path / "missing.env"))      # no file -> nothing happens


# ---------- Week 14: security tests TC-96 ... TC-100 (Altyngul) ----------

def test_tc96_xss_in_title_and_message_is_escaped(client):
    # XSS: HTML/JavaScript typed by a user is shown as text, never run in other users' browsers
    attack = "<script>alert('xss')</script>"
    login(client)
    r = client.post("/listing/new", data=listing_form(title="Book " + attack, description=attack))
    listing_url = r.headers["Location"]
    client.post("/logout")
    login(client, email="madina@kbtu.kz")
    client.post(listing_url, data={"text": "Hi " + attack})
    for page in (client.get(listing_url).data, client.get("/?q=Book").data):
        assert attack.encode() not in page                              # the raw script tag is never in the HTML
        assert b"&lt;script&gt;" in page                                # it is shown as harmless text


def test_tc97_sql_injection_in_search_and_login_does_nothing(client):
    # SQL injection: quotes and SQL in the search box or the login form are treated as plain text
    r = client.get("/?q=' OR '1'='1")
    assert r.status_code == 200
    assert b"Calculus textbook" not in r.data                           # no listing matches this text
    # classic attack: with SQL glued together this would find the first user and log in with the demo password
    r = client.post("/login", data={"email": "nobody@kbtu.kz' OR '1'='1", "password": "password123"},
                    follow_redirects=True)
    assert b"Wrong email or password" in r.data                         # not logged in
    assert client.get("/my").status_code == 302                          # still a guest
    assert count_rows("SELECT COUNT(*) FROM users") == 11               # tables are untouched
    assert count_rows("SELECT COUNT(*) FROM listings") == 20


def test_tc98_login_does_not_reveal_which_emails_exist(client):
    # User enumeration: a wrong password and an unknown email get exactly the same answer
    wrong_password = login(client, email="aruzhan@kbtu.kz", password="wrongpass1")
    unknown_email = login(client, email="nobody@kbtu.kz", password="wrongpass1")
    assert wrong_password.status_code == unknown_email.status_code == 200
    assert b"Wrong email or password. Attempts left: 4." in wrong_password.data
    assert b"Wrong email or password. Attempts left: 4." in unknown_email.data


def test_tc99_password_hashes_never_shown_on_pages(client):
    # Data leak: no page, even the admin panel, shows a password hash
    login(client, email="admin@kbtu.kz")
    pages = ["/", "/listing/1", "/seller/1", "/stats", "/admin", "/my", "/favourites", "/inbox"]
    for url in pages:
        r = client.get(url)
        assert r.status_code == 200, url
        assert b"scrypt:" not in r.data and b"pbkdf2:" not in r.data, url


def test_tc100_uploaded_file_name_is_not_trusted(client):
    # Path traversal: a photo named "../../evil.png" is saved under a random name inside the uploads folder only
    login(client)
    new_listing_with_photo(client, filename="../../evil.png", title="Traversal photo")
    db = sqlite3.connect(marketplace.DB_PATH)
    stored = db.execute("SELECT image_path FROM listings WHERE title = 'Traversal photo'").fetchone()[0]
    db.close()
    assert re.fullmatch(r"uploads/[0-9a-f]{32}\.png", stored)            # random name, user's name is ignored
    assert "evil" not in stored and ".." not in stored
    assert os.listdir(marketplace.UPLOAD_DIR) == [os.path.basename(stored)]
    one_up = os.path.dirname(marketplace.UPLOAD_DIR)
    two_up = os.path.dirname(one_up)
    assert not os.path.exists(os.path.join(one_up, "evil.png"))         # nothing was written outside uploads
    assert not os.path.exists(os.path.join(two_up, "evil.png"))


# ---------- admin: categories, roles; moderation; login lock; logout; CSP ----------

def admin_log_count(action):
    return count_rows(f"SELECT COUNT(*) FROM admin_log WHERE action = '{action}'")


def test_tc101_admin_creates_renames_and_deletes_category(client):
    login(client, email="admin@kbtu.kz")
    r = client.post("/admin/category/new", data={"name": "  Sports   gear "}, follow_redirects=True)
    assert b"Category added" in r.data and b"Sports gear" in r.data
    cid = count_rows("SELECT category_id FROM categories WHERE name = 'Sports gear'")
    r = client.post(f"/admin/category/{cid}/rename", data={"name": "Sport"}, follow_redirects=True)
    assert b"Category renamed" in r.data
    assert count_rows("SELECT COUNT(*) FROM categories WHERE name = 'Sport'") == 1
    r = client.post(f"/admin/category/{cid}/delete", follow_redirects=True)
    assert b"Category deleted" in r.data
    assert count_rows(f"SELECT COUNT(*) FROM categories WHERE category_id = {cid}") == 0
    assert [admin_log_count(a) for a in ("add_category", "rename_category", "delete_category")] == [1, 1, 1]


def test_tc102_category_name_rules(client):
    login(client, email="admin@kbtu.kz")
    assert b"already exists" in client.post("/admin/category/new", data={"name": "books"}, follow_redirects=True).data
    assert b"must be 2" in client.post("/admin/category/new", data={"name": "x"}, follow_redirects=True).data
    assert b"must be 2" in client.post("/admin/category/new", data={"name": "y" * 41}, follow_redirects=True).data
    r = client.post("/admin/category/2/rename", data={"name": "Books"}, follow_redirects=True)
    assert b"already exists" in r.data
    assert count_rows("SELECT COUNT(*) FROM categories") == 5


def test_tc103_category_with_listings_is_not_deleted(client):
    login(client, email="admin@kbtu.kz")
    r = client.post("/admin/category/1/delete", follow_redirects=True)
    assert b"Only empty categories can be deleted" in r.data
    assert count_rows("SELECT COUNT(*) FROM categories WHERE category_id = 1") == 1
    assert client.post("/admin/category/999/delete").status_code == 404


def test_tc104_student_cannot_manage_categories_or_roles(client):
    login(client)
    assert client.post("/admin/category/new", data={"name": "Hack"}).status_code == 403
    assert client.post("/admin/category/1/rename", data={"name": "Hack"}).status_code == 403
    assert client.post("/admin/category/5/delete").status_code == 403
    assert client.post("/admin/user/1/role").status_code == 403
    assert count_rows("SELECT COUNT(*) FROM users WHERE is_admin = 1") == 1


def test_tc105_admin_gives_and_takes_admin_role(client):
    login(client, email="admin@kbtu.kz")
    r = client.post("/admin/user/2/role", follow_redirects=True)
    assert b"is now an administrator" in r.data
    assert count_rows("SELECT is_admin FROM users WHERE user_id = 2") == 1
    r = client.post("/admin/user/2/role", follow_redirects=True)
    assert b"no longer an administrator" in r.data
    assert count_rows("SELECT is_admin FROM users WHERE user_id = 2") == 0
    assert admin_log_count("make_admin") == admin_log_count("remove_admin") == 1


def test_tc106_admin_cannot_change_own_role_or_promote_blocked_user(client):
    login(client, email="admin@kbtu.kz")
    admin_id = count_rows("SELECT user_id FROM users WHERE email='admin@kbtu.kz'")
    r = client.post(f"/admin/user/{admin_id}/role", follow_redirects=True)
    assert b"cannot change your own role" in r.data
    assert count_rows(f"SELECT is_admin FROM users WHERE user_id = {admin_id}") == 1
    client.post("/admin/user/3/block")
    r = client.post("/admin/user/3/role", follow_redirects=True)
    assert b"Unblock the user" in r.data
    assert count_rows("SELECT is_admin FROM users WHERE user_id = 3") == 0


def test_tc107_hidden_listing_is_closed_for_other_students(client):
    lid = count_rows("SELECT listing_id FROM listings WHERE status = 'hidden'")
    assert client.get(f"/listing/{lid}").status_code == 404                     # guest
    login(client)
    assert client.get(f"/listing/{lid}").status_code == 404                     # another student
    assert client.post(f"/listing/{lid}", data={"text": "Still for sale?"}).status_code == 404
    assert client.post(f"/listing/{lid}/favourite", data={"next": "/"}).status_code == 404
    assert count_rows(f"SELECT COUNT(*) FROM messages WHERE listing_id = {lid} AND text = 'Still for sale?'") == 0


def test_tc108_owner_and_admin_still_see_hidden_listing(client):
    lid = count_rows("SELECT listing_id FROM listings WHERE status = 'hidden'")
    owner = count_rows(f"SELECT u.email FROM listings l JOIN users u ON u.user_id = l.seller_id WHERE l.listing_id = {lid}")
    login(client, email=owner)
    r = client.get(f"/listing/{lid}")
    assert r.status_code == 200 and b"hidden by the administrator" in r.data
    r = client.post(f"/listing/{lid}/sold", follow_redirects=True)            # cannot escape moderation
    assert b"cannot be marked as sold" in r.data
    assert count_rows(f"SELECT status FROM listings WHERE listing_id = {lid}") == "hidden"
    client.post("/logout")
    login(client, email="admin@kbtu.kz")
    assert client.get(f"/listing/{lid}").status_code == 200


def test_tc109_blocked_seller_listing_and_profile_are_closed(client):
    login(client, email="admin@kbtu.kz")
    client.post("/admin/user/1/block")                         # aruzhan sells listing 1
    assert client.get("/listing/1").status_code == 200         # admin can still check it
    assert client.get("/seller/1").status_code == 200
    client.post("/logout")
    assert client.get("/listing/1").status_code == 404
    assert client.get("/seller/1").status_code == 404
    login(client, email="dias@kbtu.kz")
    assert client.get("/listing/1").status_code == 404


def test_tc110_stranger_cannot_lock_the_admin_out(client):
    attacker = marketplace.app.test_client()
    for _ in range(6):
        attacker.post("/login", data={"email": "admin@kbtu.kz", "password": "guess"},
                      environ_base={"REMOTE_ADDR": "10.0.0.66"})
    r = attacker.post("/login", data={"email": "admin@kbtu.kz", "password": "password123"},
                      environ_base={"REMOTE_ADDR": "10.0.0.66"})
    assert r.status_code == 429                                 # the attacker's computer is locked ...
    r = login(client, email="admin@kbtu.kz")
    assert b"Admin" in r.data and r.request.path == "/"         # ... the real admin still logs in


def test_tc111_login_lock_for_all_ips_together(client):
    for i in range(marketplace.MAX_LOGIN_FAILS_ANY_IP):
        client.post("/login", data={"email": "dias@kbtu.kz", "password": "guess"},
                    environ_base={"REMOTE_ADDR": f"10.0.1.{i}"})
    r = client.post("/login", data={"email": "dias@kbtu.kz", "password": "password123"},
                    environ_base={"REMOTE_ADDR": "10.0.2.1"})
    assert r.status_code == 429                                 # brute force spread over many IPs is stopped


def test_tc112_logout_only_by_post_and_csp_has_no_inline_scripts(client):
    login(client)
    assert client.get("/logout").status_code == 405             # a link on another site cannot log you out
    assert client.get("/my").status_code == 200
    client.post("/logout")
    assert client.get("/my").status_code == 302
    csp = client.get("/").headers["Content-Security-Policy"]
    script_src = [p for p in csp.split(";") if p.strip().startswith("script-src")][0]
    assert "unsafe-inline" not in script_src
    for name in os.listdir(os.path.join(marketplace.BASE_DIR, "templates")):
        html = open(os.path.join(marketplace.BASE_DIR, "templates", name), encoding="utf-8").read()
        assert "<script>" not in html and "onsubmit=" not in html and "onclick=" not in html, name


def test_tc113_admin_panel_and_security_messages_are_translated(client):
    client.set_cookie("lang", "ru")
    r = register(client, email="someone@gmail.com")
    assert "только с университетской почтой".encode() in r.data
    login(client, email="admin@kbtu.kz")
    page = client.get("/admin").data.decode()
    assert "Панель администратора" in page and "Категории" in page and "Admin panel" not in page
    client.set_cookie("lang", "kk")
    page = client.get("/admin").data.decode()
    assert "Әкімші панелі" in page and "Санаттар" in page
    for lang in ("ru", "kk"):
        assert set(marketplace.TRANSLATIONS[lang]) == set(marketplace.TRANSLATIONS["en"])


def test_tc114_search_finds_sellers_by_name(client):
    html = client.get("/?q=dias").data.decode("utf-8")
    assert "Listings" in html and "Sellers" in html and "Categories" in html      # three result blocks
    assert "Dias Omarov" in html and "/seller/" in html                            # the seller is a link to the profile
    assert "No categories with this name." in html                                # nothing in the third block


def test_tc115_search_finds_categories_by_name(client):
    html = client.get("/?q=books").data.decode("utf-8")
    block = html.split("Categories", 1)[1]                                         # the part after the Categories heading
    assert "Books" in block and "category=" in block
    assert "No sellers with this name." in html


def test_tc116_search_hides_blocked_sellers_and_sellers_without_listings(client):
    db = sqlite3.connect(marketplace.DB_PATH)
    db.execute("UPDATE users SET is_blocked = 1 WHERE full_name = 'Dias Omarov'")
    db.execute("DELETE FROM listings WHERE seller_id = (SELECT user_id FROM users WHERE full_name = 'Madina Kassym')")
    db.commit(); db.close()
    assert "Dias Omarov" not in client.get("/?q=dias").data.decode("utf-8")        # blocked seller is not shown
    assert "Madina Kassym" not in client.get("/?q=madina").data.decode("utf-8")    # a user with no listings is not shown


def test_tc117_search_result_blocks_are_translated(client):
    client.get("/lang/ru")
    html = client.get("/?q=dias").data.decode("utf-8")
    assert "Продавцы" in html and "Объявления" in html and "Категории" in html
    client.get("/lang/kk")
    html = client.get("/?q=dias").data.decode("utf-8")
    assert "Сатушылар" in html and "Санаттар" in html



# ---------- full multi-language support: every page and every message (TC-118 ... TC-121) ----------

import html as _html
from html.parser import HTMLParser


class _VisibleText(HTMLParser):
    """Collects the text a person can see on a page: text nodes and the text attributes."""
    def __init__(self):
        super().__init__()
        self.parts, self._skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script"):
            self._skip += 1
        for k, v in attrs:
            if k in ("placeholder", "title", "aria-label", "alt", "data-confirm", "data-too-big") and v:
                self.parts.append(v)

    def handle_endtag(self, tag):
        if tag in ("style", "script"):
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip and data.strip():
            self.parts.append(data.strip())


def _english_left_over(page_html):
    """English words that are still on the page after the data from the database (names, titles) is removed."""
    parser = _VisibleText()
    parser.feed(page_html)
    db = sqlite3.connect(marketplace.DB_PATH)
    values = {v for tbl in ("users", "listings", "categories", "reviews", "messages")
              for row in db.execute(f"SELECT * FROM {tbl}") for v in row if isinstance(v, str) and len(v) > 1}
    db.close()
    values = sorted(values | {"KBTU", "UTC", "ID", "MB", "JPG", "PNG", "WEBP", "GIF", "EN", "RU", "KK", "English",
                              "MATH101", "CSRF", "KZT", "admin"}, key=len, reverse=True)
    allowed = {"email", "kbtu", "password", "name"}          # e-mail addresses, the demo password, a word that is the same in all languages
    left = []
    for text in parser.parts:
        for v in values:
            text = text.replace(v, " ")
        left += [w for w in re.findall(r"[A-Za-z]{3,}", text) if w.lower() not in allowed]
    return left


def test_tc118_every_translation_key_used_in_code_exists(client):
    # a t('key') in a template or in app.py without an entry in the dictionary would show the raw key on the page
    root = marketplace.BASE_DIR
    sources = [open(os.path.join(root, "app.py"), encoding="utf-8").read()]
    for name in os.listdir(os.path.join(root, "templates")):
        sources.append(open(os.path.join(root, "templates", name), encoding="utf-8").read())
    used = set()
    for src in sources:
        used |= set(re.findall(r"""\bt\(\s*["']([a-z0-9_-]+)["']""", src))
    used = {k for k in used if not k.endswith("_")}               # "status_" + value is built from a prefix at run time
    missing = {k for k in used if k not in marketplace.TRANSLATIONS["en"]}
    assert not missing, missing
    for lang in ("ru", "kk"):                                   # and nothing is left in English by mistake
        same = [k for k in marketplace.TRANSLATIONS["en"]
                if marketplace.TRANSLATIONS[lang][k] == marketplace.TRANSLATIONS["en"][k] and len(marketplace.TRANSLATIONS["en"][k]) > 14]
        assert not same, (lang, same)


def test_tc119_all_pages_have_no_english_text_in_ru_and_kk(client):
    # the grader switches to RU and walks the site: new listing, my listings, favourites, inbox, seller, stats, cards, admin
    login(client)                                                # aruzhan: seller of listing 1, has messages and favourites
    pages = ["/", "/?q=dias", "/?q=books", "/?sort=newest", "/listing/1", "/listing/4", "/listing/1/edit",
             "/listing/new", "/my", "/favourites", "/inbox", "/seller/1", "/stats", "/listing/9999"]
    for lang in ("ru", "kk"):
        client.set_cookie("lang", lang)
        for page in pages:
            left = _english_left_over(client.get(page).data.decode())
            assert not left, (lang, page, left)
    client.post("/logout")
    for lang in ("ru", "kk"):
        client.set_cookie("lang", lang)
        for page in ("/login", "/register", "/listing/1", "/"):   # guest: login / register / "log in to message the seller"
            left = _english_left_over(client.get(page).data.decode())
            assert not left, (lang, page, left)
    login(client, email="admin@kbtu.kz")
    client.post("/admin/user/2/block")                           # puts rows into the admin log
    client.post("/admin/category/new", data={"name": "Hobby"})
    for lang in ("ru", "kk"):
        client.set_cookie("lang", lang)
        left = _english_left_over(client.get("/admin").data.decode())
        assert not left, (lang, "/admin", left)


def _error_flows(client):
    """Provoke the validation / error messages of the app; returns the list of flash texts in the order of the flows."""
    out = []

    def flashes(r):
        return [_html.unescape(x.strip()) for x in re.findall(r'<div class="flash[^"]*">(.*?)</div>', r.data.decode(), re.S)][-1:]

    ok = {"title": "Ok", "price": "5", "category_id": "1", "condition": "new", "description": ""}
    out += flashes(client.get("/my", follow_redirects=True))                                   # log in first
    out += flashes(client.post("/listing/1/favourite", data={"next": "/"}, follow_redirects=True))
    login(client)
    out += flashes(client.post("/listing/new", data={**ok, "title": ""}))                      # title / price
    out += flashes(client.post("/listing/new", data={**ok, "title": "a" * 101}))               # long title
    out += flashes(client.post("/listing/new", data={**ok, "course": "bad!!"}))                # course
    out += flashes(client.post("/listing/new", data={**ok, "pickup_place": "p" * 50}))         # pickup
    out += flashes(client.post("/listing/new", data={**ok, "photo": (io.BytesIO(b"not an image"), "a.png")},
                               content_type="multipart/form-data"))                            # photo type
    out += flashes(client.post("/listing/new", data={**ok, "category_id": "999"}))             # category
    out += flashes(client.post("/listing/new", data=ok, follow_redirects=True))                # published
    out += flashes(client.post("/listing/1/edit", data={**ok, "title": "a" * 101}))            # edit: long title
    out += flashes(client.post("/listing/1/edit", data=ok, follow_redirects=True))             # updated
    out += flashes(client.post("/listing/2/sold", follow_redirects=True))                      # sold
    out += flashes(client.post("/listing/2/delete", follow_redirects=True))                    # deleted
    out += flashes(client.post("/listing/1/review", data={"rating": "5"}, follow_redirects=True))     # own listing
    login(client, email="dias@kbtu.kz")
    out += flashes(client.post("/listing/1/review", data={"rating": "5"}, follow_redirects=True))     # not sold yet
    return out


def test_tc120_error_and_flash_messages_are_translated(client):
    client.set_cookie("lang", "en")
    english = _error_flows(client)
    assert len(english) == 15 and all(english)
    for lang in ("ru", "kk"):
        client.post("/logout")
        marketplace.init_db()                                   # same data as in the English run (the flows delete / edit listings)
        client.set_cookie("lang", lang)
        translated = _error_flows(client)
        assert len(translated) == len(english)
        for en, tr in zip(english, translated):
            assert tr and tr != en, (lang, en, tr)
            assert re.search(r"[А-Яа-яӘәҒғҚқҢңӨөҰұҮүҺһІі]", tr), (lang, tr)       # real Russian / Kazakh text


def test_tc121_error_pages_photo_limit_and_category_names_are_translated(client):
    client.set_cookie("lang", "ru")
    r = client.get("/listing/9999")
    assert r.status_code == 404 and "Страница не найдена".encode() in r.data
    login(client, email="dias@kbtu.kz")
    r = client.get("/admin")
    assert r.status_code == 403 and "Доступ запрещён".encode() in r.data
    page = client.get("/").data.decode()
    assert "Книги" in page and "Электроника" in page and "Books" not in page             # category names follow the language
    assert "Книги" in client.get("/?q=книги").data.decode() and "category=" in client.get("/?q=книги").data.decode()
    client.set_cookie("lang", "kk")
    assert "Кітаптар" in client.get("/").data.decode()
    client.set_cookie("lang", "en")
    assert "Books" in client.get("/").data.decode()                                     # English stays as it was
    marketplace.app.config["CSRF_ENABLED"] = True
    try:
        client.set_cookie("lang", "ru")
        r = client.post("/listing/1/favourite", data={})
        assert r.status_code == 400 and "CSRF-токен".encode() in r.data
    finally:
        marketplace.app.config["CSRF_ENABLED"] = False
