"""Save a copy of the database beside it, named with the date and time. Safe while the app is running.

Usage (from backend/):  python -m scripts.backup
To go back to a copy: close the app. Beside the database, delete the original and any file with its name plus -journal,
-wal or -shm (they belong to the original and would damage the copy). Then rename the copy to the original's name.
"""
import argparse
import sqlite3

from app.db import backup_database
from app.main import read_settings


def main():
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    url = read_settings().database_url
    try:
        copy = backup_database(url)
    except (OSError, sqlite3.Error) as e:
        raise SystemExit(f"Couldn't save a copy: {e}") from None
    if copy is None:
        raise SystemExit("There is no SQLite database file to copy.")
    print(f"A copy of your database is saved at {copy}")


if __name__ == "__main__":
    main()
