"""ADD_PERFORMANCE_INDEXES.py — M2 + M3 (idempotent).

Adds the indexes the deployability review found missing, plus the UNIQUE
index that makes `users.username` collision-proof at the database level
(the Python pre-check stays, but two simultaneous registrations could race
past it).

  users.uq_users_username     UNIQUE (username)   <- M2
  purchase_requests.idx_pr_status        (status)
  iar.idx_iar_status                     (status)
  withdraw.idx_withdraw_status           (status)
  return.idx_return_status               (status)
  stock_movements.idx_sm_created         (created_at)
  products.idx_products_active           (is_active)
  products.idx_products_category         (category)

Safety rules:
  * Runs as the APP user (core/db.py), never root — the grant includes INDEX/ALTER.
  * Never deletes or rewrites data. If `users` already contains a duplicate
    username under the column collation, the script REFUSES to add the unique
    index, prints the duplicates, and changes nothing: a migration must not
    pick a winner among real accounts.
  * Skips any index that already exists under any name (column match), so it
    is safe to re-run and safe on a database where an index was added by hand.

Run:  python dev/maintenance/ADD_PERFORMANCE_INDEXES.py
"""

import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, BASE_DIR)
sys.path.insert(0, os.path.join(BASE_DIR, "CRUD_Operations", "User_Authentication_and_Management"))

from core.db import get_db_connection, get_db_settings  # noqa: E402


# (table, index name, columns, unique)
WANTED_INDEXES = [
    ("users", "uq_users_username", ["username"], True),
    ("purchase_requests", "idx_pr_status", ["status"], False),
    ("iar", "idx_iar_status", ["status"], False),
    ("withdraw", "idx_withdraw_status", ["status"], False),
    ("return", "idx_return_status", ["status"], False),
    ("stock_movements", "idx_sm_created", ["created_at"], False),
    ("products", "idx_products_active", ["is_active"], False),
    ("products", "idx_products_category", ["category"], False),
]


def _existing_indexes(cursor, db_name):
    """{table: {index_name: (columns_tuple, is_unique)}} for this database."""
    cursor.execute(
        """
        SELECT TABLE_NAME, INDEX_NAME, COLUMN_NAME, SEQ_IN_INDEX, NON_UNIQUE
        FROM information_schema.STATISTICS
        WHERE TABLE_SCHEMA = %s
        ORDER BY TABLE_NAME, INDEX_NAME, SEQ_IN_INDEX
        """,
        (db_name,),
    )
    found = {}
    for table, index, column, _seq, non_unique in cursor.fetchall():
        entry = found.setdefault(table, {}).setdefault(index, {"columns": [], "unique": not non_unique})
        entry["columns"].append(column)
    return found


def _tables(cursor, db_name):
    cursor.execute(
        "SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA = %s",
        (db_name,),
    )
    return {row[0] for row in cursor.fetchall()}


def _already_covered(existing, table, columns):
    """True when some index already starts with exactly these columns."""
    for info in existing.get(table, {}).values():
        if tuple(info["columns"]) == tuple(columns):
            return True
    return False


def _duplicate_usernames(cursor):
    """Case-insensitive duplicates — the column collation decides what is a conflict."""
    cursor.execute(
        "SELECT username, COUNT(*) AS n FROM users GROUP BY username HAVING n > 1"
    )
    return cursor.fetchall() or []


def main():
    db_name = get_db_settings()["database"]
    conn = None
    cursor = None
    added, skipped, missing = [], [], []
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        existing = _existing_indexes(cursor, db_name)
        present_tables = _tables(cursor, db_name)

        for table, index_name, columns, unique in WANTED_INDEXES:
            label = f"{table}.{index_name}"
            if table not in present_tables:
                missing.append(table)
                print(f"SKIP  {label}: table '{table}' does not exist")
                continue
            if _already_covered(existing, table, columns):
                skipped.append(label)
                print(f"OK    {label}: already indexed")
                continue
            if unique and table == "users":
                dups = _duplicate_usernames(cursor)
                if dups:
                    print(f"FAIL  {label}: users contains duplicate usernames; nothing changed")
                    for row in dups:
                        print(f"        {row[0]!r} appears {row[1]} times")
                    print("      Resolve the duplicates deliberately, then re-run this script.")
                    return 1
            col_sql = ", ".join(f"`{c}`" for c in columns)
            kind = "UNIQUE KEY" if unique else "INDEX"
            cursor.execute(f"ALTER TABLE `{table}` ADD {kind} `{index_name}` ({col_sql})")
            conn.commit()
            added.append(label)
            print(f"ADDED {label} ({kind} {col_sql})")
            existing.setdefault(table, {})[index_name] = {
                "columns": list(columns), "unique": unique,
            }

        print()
        print(f"Done. added={len(added)} already-present={len(skipped)} missing-tables={len(missing)}")
        return 0
    except Exception as err:
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
        print(f"ERROR: {err}")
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
