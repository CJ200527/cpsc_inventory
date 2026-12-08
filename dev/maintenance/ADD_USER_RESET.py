"""ADD_USER_RESET.py — add the users.Reset_Reason / Reset_At reset trail.

The forgot-password form now requires Username + Contact Number + Email plus a
reason, and a completed reset deactivates the account (Approved_By = 3) so an
Admin re-approves it knowingly. These two columns record WHY and WHEN. The app
also calls crud_users.ensure_user_reset_columns() at startup, so a normal
restart applies it; this script is the explicit, re-runnable installer.

Run:  python dev/maintenance/ADD_USER_RESET.py
"""

import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

COLUMNS = (
    ("Reset_Reason", "VARCHAR(255) NOT NULL DEFAULT ''"),
    ("Reset_At", "DATETIME NULL"),
)


def _has_column(cursor, table, column):
    cursor.execute(
        "SELECT COUNT(*) FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s AND COLUMN_NAME = %s",
        (table, column),
    )
    row = cursor.fetchone()
    return bool(row[0])


def ensure_user_reset(cursor):
    added = []
    for name, ddl in COLUMNS:
        if _has_column(cursor, "users", name):
            continue
        cursor.execute(f"ALTER TABLE users ADD COLUMN {name} {ddl}")
        added.append(name)
    return added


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
        print(f"[user-reset] database: {cursor.fetchone()[0]}")

        added = ensure_user_reset(cursor)
        conn.commit()
        if added:
            print(f"[user-reset] users.{', users.'.join(added)}: created")
        else:
            print("[user-reset] users.Reset_Reason, users.Reset_At: already present")
        print("[user-reset] done.")
        return 0
    except Exception as err:
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
        print(f"[user-reset] ERROR: {err}")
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
