"""ADD_USER_EMAIL.py — add users.Email for the required sign-up email field.

The sign-up form now asks for an email address (required, valid format). This
adds the column idempotently; existing accounts keep an empty string. The app
also calls crud_users.ensure_user_email_column() at startup, so a normal
restart applies it; this script is the explicit, re-runnable installer.

Run:  python dev/maintenance/ADD_USER_EMAIL.py
"""

import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

COLUMN = "Email"


def _has_column(cursor, table, column):
    cursor.execute(
        "SELECT COUNT(*) FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s AND COLUMN_NAME = %s",
        (table, column),
    )
    row = cursor.fetchone()
    return bool(row[0])


def ensure_user_email(cursor):
    if _has_column(cursor, "users", COLUMN):
        return "already present"
    cursor.execute(
        f"ALTER TABLE users ADD COLUMN {COLUMN} VARCHAR(120) NOT NULL DEFAULT ''"
    )
    return "created"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)

    from core.db import get_db_connection

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT DATABASE()")
        print(f"[user-email] database: {cursor.fetchone()[0]}")

        state = ensure_user_email(cursor)
        conn.commit()
        print(f"[user-email] users.{COLUMN}: {state}")
        print("[user-email] done.")
        return 0
    except Exception as err:
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
        print(f"[user-email] ERROR: {err}")
        return 2
    finally:
        if cursor:
            try:
                cursor.close()
            except Exception:
                pass
        if conn:
            try:
                conn.close()
            except Exception:
                pass


if __name__ == "__main__":
    sys.exit(main())
