"""ADD_WITHDRAW_ITEM_PURPOSE.py — move the RIS purpose from the slip header to each line.

Owner requirement (2026-11-14): a Requisition and Issue Slip may take different
items for different reasons, so the purpose belongs on the ITEM, not once on
the header. The header input is gone from both Withdraw sheets; every line now
carries its own required purpose.

Shape:
  * `withdraw_items.purpose VARCHAR(255) NULL` — nullable on purpose. Every row
    that predates this migration holds real history and must not be rewritten,
    and the column is only read (never required) by the list / view / print
    paths.
  * `withdraw.purpose` is KEPT. It is the historical header text, and new
    writes fill it with the distinct line purposes joined (" | ") so older
    readers (list column, reports, CSV) still show something true.

Backfill: existing lines adopt their slip's header text, so no line is blank
after the migration and the per-line column is immediately meaningful.

Idempotent: checks information_schema first and only touches rows whose
purpose is NULL/empty, so re-running changes nothing.

Also called by Database_Tables.py, so a fresh install gets the same shape.

Run:  python dev/maintenance/ADD_WITHDRAW_ITEM_PURPOSE.py
"""

import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)


COLUMN = "purpose"


def _has_column(cursor, table, column):
    cursor.execute(
        "SELECT COUNT(*) FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s AND COLUMN_NAME = %s",
        (table, column),
    )
    row = cursor.fetchone()
    return bool(row[0] if not isinstance(row, dict) else list(row.values())[0])


def _has_table(cursor, table):
    cursor.execute(
        "SELECT COUNT(*) FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s",
        (table,),
    )
    row = cursor.fetchone()
    return bool(row[0] if not isinstance(row, dict) else list(row.values())[0])


def ensure_withdraw_item_purpose(cursor):
    """Add withdraw_items.purpose and backfill it; return (state, filled)."""
    for needed in ("withdraw", "withdraw_items"):
        if not _has_table(cursor, needed):
            raise RuntimeError(
                f"missing prerequisite table `{needed}` "
                "- run dev/maintenance/Database_Tables.py first"
            )

    state = "already present"
    if not _has_column(cursor, "withdraw_items", COLUMN):
        cursor.execute(
            f"ALTER TABLE withdraw_items "
            f"ADD COLUMN {COLUMN} VARCHAR(255) DEFAULT NULL AFTER total_price"
        )
        state = "created"

    cursor.execute(
        """
        UPDATE withdraw_items wi
        JOIN `withdraw` w ON w.withdraw_id = wi.withdraw_id
        SET wi.purpose = w.purpose
        WHERE (wi.purpose IS NULL OR wi.purpose = '')
          AND w.purpose IS NOT NULL AND w.purpose <> ''
        """
    )
    filled = cursor.rowcount or 0
    return state, filled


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
        print(f"[ris-purpose] database: {cursor.fetchone()[0]}")

        state, filled = ensure_withdraw_item_purpose(cursor)
        conn.commit()
        print(f"[ris-purpose] withdraw_items.purpose: {state}")
        print(f"[ris-purpose] rows backfilled from the slip header: {filled}")

        cursor.execute(
            "SELECT COUNT(*) FROM withdraw_items "
            "WHERE purpose IS NULL OR purpose = ''"
        )
        blank = cursor.fetchone()[0]
        print(f"[ris-purpose] lines still without a purpose: {blank}")

        cursor.execute(
            "SELECT COUNT(*) AS n_lines, COUNT(DISTINCT purpose) AS n_kinds "
            "FROM withdraw_items"
        )
        row = cursor.fetchone()
        print(f"[ris-purpose] {row[0]} line(s) across {row[1]} distinct purpose(s).")
        print("[ris-purpose] done.")
        return 0
    except Exception as err:
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
        print(f"[ris-purpose] ERROR: {err}")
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
