"""ADD_IAR_DELIVERY_LINK.py — connect the IAR to the Delivery Receipt it accepts.

The IAR currently links straight to the PR. With the DR step back in the flow
the chain is PR -> delivery -> IAR, so the IAR needs to name the delivery it
is inspecting: `iar.delivery_id` (nullable, because every IAR created before
today has none and the field is only filled once the DR form is wired).

Why nullable rather than NOT NULL: existing IAR rows are real history and must
not be rewritten; and a future data correction (an IAR typed before its DR) has
to remain possible. A nullable column is backwards-compatible in every query
that does not mention it.

ON DELETE RESTRICT (the project's rule for history): a delivery that has an
IAR pointing at it can never be deleted. `delete_delivery_receipt()` already
refuses while a Pending IAR exists; this constraint is the database-level
backstop.

Idempotent: checks information_schema first, so re-running changes nothing.
Also called by Database_Tables.py, so a fresh install gets the same shape.

Run:  python dev/maintenance/ADD_IAR_DELIVERY_LINK.py
"""

import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)


COLUMN = "delivery_id"
INDEX = "idx_iar_delivery"
CONSTRAINT = "fk_iar_delivery"


def _present_tables(cursor):
    cursor.execute(
        "SELECT TABLE_NAME FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA = DATABASE()"
    )
    return {row[0] for row in cursor.fetchall()}


def _has_column(cursor, table, column):
    cursor.execute(
        "SELECT COUNT(*) FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s AND COLUMN_NAME = %s",
        (table, column),
    )
    row = cursor.fetchone()
    return bool(row[0] if not isinstance(row, dict) else list(row.values())[0])


def ensure_iar_delivery_link(cursor):
    """Add iar.delivery_id + its key and FK when missing; return what happened."""
    present = _present_tables(cursor)
    missing = [name for name in ("iar", "delivery") if name not in present]
    if missing:
        raise RuntimeError(
            "missing prerequisite table(s): " + ", ".join(missing)
            + " - run dev/maintenance/Database_Tables.py first"
        )
    if _has_column(cursor, "iar", COLUMN):
        return "already present"
    # One ALTER so a failure cannot leave the column without its constraint.
    cursor.execute(
        f"ALTER TABLE iar "
        f"ADD COLUMN {COLUMN} INT DEFAULT NULL, "
        f"ADD KEY {INDEX} ({COLUMN}), "
        f"ADD CONSTRAINT {CONSTRAINT} FOREIGN KEY ({COLUMN}) "
        f"REFERENCES delivery (delivery_id)"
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
        print(f"[iar-delivery] database: {cursor.fetchone()[0]}")

        state = ensure_iar_delivery_link(cursor)
        conn.commit()
        print(f"[iar-delivery] iar.delivery_id: {state}")

        cursor.execute(
            """
            SELECT kcu.CONSTRAINT_NAME, kcu.COLUMN_NAME,
                   kcu.REFERENCED_TABLE_NAME, kcu.REFERENCED_COLUMN_NAME,
                   rc.DELETE_RULE
            FROM information_schema.KEY_COLUMN_USAGE kcu
            JOIN information_schema.REFERENTIAL_CONSTRAINTS rc
              ON rc.CONSTRAINT_SCHEMA = kcu.CONSTRAINT_SCHEMA
             AND rc.CONSTRAINT_NAME = kcu.CONSTRAINT_NAME
             AND rc.TABLE_NAME = kcu.TABLE_NAME
            WHERE kcu.TABLE_SCHEMA = DATABASE()
              AND kcu.TABLE_NAME = 'iar'
              AND kcu.COLUMN_NAME = 'delivery_id'
            """
        )
        rows = cursor.fetchall()
        if not rows:
            print("[iar-delivery] WARNING: the column exists but has no foreign key.")
            return 1
        for constraint, column, ref_table, ref_column, rule in rows:
            print(f"[iar-delivery] {column} -> {ref_table}.{ref_column}"
                  f"  ON DELETE {rule}  ({constraint})")
        print("[iar-delivery] done.")
        return 0
    except Exception as err:
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
        print(f"[iar-delivery] ERROR: {err}")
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
