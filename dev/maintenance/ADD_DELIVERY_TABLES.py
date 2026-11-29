"""ADD_DELIVERY_TABLES.py — the Delivery (DR) header + lines, step 1 of 2.

The office flow grew a paper step between an approved PR and its IAR: the
supply office issues a **Delivery Receipt** for the goods a supplier actually
delivered, and the production office then inspects and accepts them on the
IAR. Until those two tables exist, the app can only record the IAR, so the
delivery itself is invisible (and "delivered" can never be compared with
"requested").

This script creates ONLY the two tables and their relationships. No route,
template or data-layer module reads them yet — the real field list is still
pending the supply office's form, so every column below is a documented
assumption and safe to ALTER later.

Naming note: `crud_delivery.py` already exists and implements the IAR (the
old delivery-number naming was kept when the flow was renamed). The module
that reads these tables must be a separate file — do not extend
`crud_delivery.py`, or IAR and DR logic will share one name.

Relationships (all InnoDB, RESTRICT unless the child must die with its header):
    delivery.user_id         -> users(id)
    delivery.pr_id           -> purchase_requests(pr_id)
    delivery_items.delivery_id -> delivery(delivery_id)  ON DELETE CASCADE
    delivery_items.pr_id     -> purchase_requests(pr_id)
    delivery_items.pr_item_id -> pr_items(pr_item_id)    (nullable)
    delivery_items.user_id   -> users(id)
    delivery_items.product_id -> products(product_id)

Why `delivery_items` repeats `pr_id` although `pr_item_id` already points at a
PR line: `pr_item_id` is NULLABLE (a line may not trace back to one request
line), so the item row must still name its request. `iar_items` carries the
same pair for the same reason.

Idempotent: `CREATE TABLE IF NOT EXISTS`, so re-running changes nothing.
The DDL below is also called by Database_Tables.py, so a fresh install cannot
drift from this migration.

Run:  python dev/maintenance/ADD_DELIVERY_TABLES.py
"""

import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)


# Tables the new ones point at. Refuse to create half a relationship graph on a
# database that has not been initialised yet.
PREREQUISITES = ("users", "products", "purchase_requests", "pr_items")

DELIVERY_DDL = [
    (
        "delivery",
        """
        CREATE TABLE IF NOT EXISTS delivery (
            delivery_id INT AUTO_INCREMENT PRIMARY KEY,
            pr_id INT NOT NULL,
            user_id INT NOT NULL,
            delivery_number VARCHAR(50) NOT NULL UNIQUE,
            supplier_name VARCHAR(100) NOT NULL,
            po_number VARCHAR(50) DEFAULT NULL,
            po_date DATE DEFAULT NULL,
            delivery_date DATE NOT NULL,
            received_by VARCHAR(100) DEFAULT NULL,
            remarks TEXT DEFAULT NULL,
            status ENUM('Pending', 'Received', 'Cancelled') NOT NULL DEFAULT 'Pending',
            created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            KEY idx_delivery_status (status),
            KEY idx_delivery_date (delivery_date),
            KEY idx_delivery_pr (pr_id),
            CONSTRAINT fk_delivery_pr FOREIGN KEY (pr_id)
                REFERENCES purchase_requests (pr_id),
            CONSTRAINT fk_delivery_user FOREIGN KEY (user_id)
                REFERENCES users (id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """,
    ),
    (
        "delivery_items",
        """
        CREATE TABLE IF NOT EXISTS delivery_items (
            delivery_item_id INT AUTO_INCREMENT PRIMARY KEY,
            delivery_id INT NOT NULL,
            pr_id INT NOT NULL,
            pr_item_id INT DEFAULT NULL,
            user_id INT NOT NULL,
            product_id INT NOT NULL,
            item_name VARCHAR(100) NOT NULL,
            category VARCHAR(50),
            details TEXT,
            unit VARCHAR(20),
            size VARCHAR(20),
            price DECIMAL(10, 2) NOT NULL,
            quantity INT NOT NULL,
            total_price DECIMAL(12, 2) NOT NULL,
            fund_source VARCHAR(50) NOT NULL,
            CONSTRAINT fk_delivery_items_header FOREIGN KEY (delivery_id)
                REFERENCES delivery (delivery_id) ON DELETE CASCADE,
            CONSTRAINT fk_delivery_items_pr FOREIGN KEY (pr_id)
                REFERENCES purchase_requests (pr_id),
            CONSTRAINT fk_delivery_items_pr_item FOREIGN KEY (pr_item_id)
                REFERENCES pr_items (pr_item_id),
            CONSTRAINT fk_delivery_items_user FOREIGN KEY (user_id)
                REFERENCES users (id),
            CONSTRAINT fk_delivery_items_product FOREIGN KEY (product_id)
                REFERENCES products (product_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """,
    ),
]


def present_tables(cursor):
    """Names of the tables in whatever database this cursor is using."""
    cursor.execute(
        "SELECT TABLE_NAME FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA = DATABASE()"
    )
    return {row[0] for row in cursor.fetchall()}


def create_delivery_tables(cursor):
    """Create both tables when absent; return the names actually created."""
    present = present_tables(cursor)
    missing = [name for name in PREREQUISITES if name not in present]
    if missing:
        raise RuntimeError(
            "missing prerequisite table(s): " + ", ".join(missing)
            + " - run dev/maintenance/Database_Tables.py first"
        )
    created = []
    for name, sql in DELIVERY_DDL:
        existed = name in present
        cursor.execute(sql)
        if not existed:
            created.append(name)
    return created


def _foreign_keys(cursor):
    cursor.execute(
        """
        SELECT kcu.TABLE_NAME, kcu.CONSTRAINT_NAME, kcu.COLUMN_NAME,
               kcu.REFERENCED_TABLE_NAME, kcu.REFERENCED_COLUMN_NAME, rc.DELETE_RULE
        FROM information_schema.KEY_COLUMN_USAGE kcu
        JOIN information_schema.REFERENTIAL_CONSTRAINTS rc
          ON rc.CONSTRAINT_SCHEMA = kcu.CONSTRAINT_SCHEMA
         AND rc.CONSTRAINT_NAME = kcu.CONSTRAINT_NAME
         AND rc.TABLE_NAME = kcu.TABLE_NAME
        WHERE kcu.TABLE_SCHEMA = DATABASE()
          AND kcu.TABLE_NAME IN ('delivery', 'delivery_items')
        ORDER BY kcu.TABLE_NAME, kcu.CONSTRAINT_NAME, kcu.ORDINAL_POSITION
        """
    )
    return cursor.fetchall()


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
        db_name = cursor.fetchone()[0]
        print(f"[delivery] database: {db_name}")

        created = create_delivery_tables(cursor)
        conn.commit()

        existing = present_tables(cursor) & {"delivery", "delivery_items"}
        for name in ("delivery", "delivery_items"):
            state = "CREATED" if name in created else "already present"
            print(f"[delivery] {state}: {name}")

        rows = _foreign_keys(cursor)
        print(f"[delivery] foreign keys: {len(rows)}")
        for table, constraint, column, ref_table, ref_column, rule in rows:
            suffix = "" if rule == "RESTRICT" else f" ON DELETE {rule}"
            print(f"           {table}.{column} -> {ref_table}.{ref_column}"
                  f"{suffix}  ({constraint})")

        # A table that exists but lost its constraints (a hand-created copy)
        # must not be reported as healthy.
        if len(rows) != 7:
            print("[delivery] WARNING: expected 7 foreign keys, found "
                  f"{len(rows)} - inspect the two tables before using them.")
            return 1

        print("[delivery] done - no routes or reads use these tables yet.")
        return 0
    except Exception as err:
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
        print(f"[delivery] ERROR: {err}")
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
