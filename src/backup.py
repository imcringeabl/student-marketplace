"""Automatic backup of marketplace.db.

Usage (run in a SECOND terminal while the site is running):
    python backup.py                 one backup right now
    python backup.py --every 5       a backup every 5 minutes (stop with Ctrl+C)
    python backup.py --every 5 --keep 10    keep only the 10 newest backups
    python backup.py --list          show all backups
    python backup.py --restore backups/backup_2026-11-30_14-05-00.db
"""
import argparse
import glob
import os
import sqlite3
import time
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "marketplace.db")
BACKUP_DIR = os.path.join(BASE_DIR, "backups")


def _copy(src, dst):
    """Copy a SQLite database safely, even while the site is using it."""
    source = sqlite3.connect(src)
    target = sqlite3.connect(dst)
    try:
        source.backup(target)      # SQLite's own backup: always a consistent copy
    finally:
        target.close()
        source.close()


def make_backup(db_path=DB_PATH, folder=BACKUP_DIR):
    """Save a copy of the database with the date and time in its name."""
    os.makedirs(folder, exist_ok=True)
    name = "backup_" + datetime.now().strftime("%Y-%m-%d_%H-%M-%S") + ".db"
    path = os.path.join(folder, name)
    n = 1
    while os.path.exists(path):    # two backups in the same second
        path = os.path.join(folder, name[:-3] + f"_{n}.db")
        n += 1
    _copy(db_path, path)
    return path


def list_backups(folder=BACKUP_DIR):
    return sorted(glob.glob(os.path.join(folder, "backup_*.db")))


def prune_backups(keep, folder=BACKUP_DIR):
    """Delete the oldest backups, keep only the newest `keep` ones."""
    old = list_backups(folder)[:-keep] if keep > 0 else []
    for path in old:
        os.remove(path)
    return old


def restore_backup(backup_path, db_path=DB_PATH, folder=BACKUP_DIR):
    """Put a backup back as the working database.
    The current database is saved first, so nothing is lost by mistake."""
    if not os.path.exists(backup_path):
        raise FileNotFoundError(backup_path)
    safety = None
    if os.path.exists(db_path):
        safety = make_backup(db_path, folder)
    _copy(backup_path, db_path)
    return safety


def main():
    p = argparse.ArgumentParser(description="Backup of marketplace.db")
    p.add_argument("--every", type=float, metavar="MINUTES", help="repeat every N minutes")
    p.add_argument("--keep", type=int, default=20, help="how many backups to keep (default 20)")
    p.add_argument("--list", action="store_true", help="show backups")
    p.add_argument("--restore", metavar="FILE", help="restore the database from this backup")
    a = p.parse_args()

    if a.list:
        for f in list_backups():
            print(os.path.basename(f))
        return
    if a.restore:
        safety = restore_backup(a.restore)
        print("Restored from", a.restore)
        if safety:
            print("Previous database saved as", os.path.basename(safety))
        return

    while True:
        path = make_backup()
        removed = prune_backups(a.keep)
        print(datetime.now().strftime("%H:%M:%S"), "backup saved:", os.path.basename(path),
              f"(deleted {len(removed)} old)" if removed else "")
        if not a.every:
            break
        time.sleep(a.every * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
