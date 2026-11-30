"""Tests for backup.py. They use their own small database, so they do not depend on the site."""
import os
import sqlite3

import backup


def make_db(path):
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE users (user_id INTEGER PRIMARY KEY, email TEXT)")
    db.execute("INSERT INTO users (email) VALUES ('aya@kbtu.kz')")
    db.commit()
    db.close()


def count_users(path):
    db = sqlite3.connect(path)
    n = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    db.close()
    return n


def test_tc65_backup_creates_copy_with_same_data(tmp_path):
    db_path = str(tmp_path / "marketplace.db")
    make_db(db_path)
    path = backup.make_backup(db_path, str(tmp_path / "backups"))
    assert os.path.basename(path).startswith("backup_") and path.endswith(".db")
    assert count_users(path) == 1                       # the copy contains the user


def test_tc66_restore_brings_back_deleted_user(tmp_path):
    db_path = str(tmp_path / "marketplace.db")
    folder = str(tmp_path / "backups")
    make_db(db_path)
    copy = backup.make_backup(db_path, folder)
    db = sqlite3.connect(db_path)
    db.execute("DELETE FROM users")                     # the user is lost
    db.commit()
    db.close()
    assert count_users(db_path) == 0
    backup.restore_backup(copy, db_path, folder)
    assert count_users(db_path) == 1                    # the user is back


def test_tc67_old_backups_are_deleted(tmp_path):
    db_path = str(tmp_path / "marketplace.db")
    folder = str(tmp_path / "backups")
    make_db(db_path)
    for _ in range(5):
        backup.make_backup(db_path, folder)
    backup.prune_backups(3, folder)
    assert len(backup.list_backups(folder)) == 3        # only the 3 newest remain
