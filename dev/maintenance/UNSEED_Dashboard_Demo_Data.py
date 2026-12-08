"""UNSEED — put the database back exactly as it was before the demo seed.

HOW IT GUARANTEES NOTHING REAL IS LOST
--------------------------------------
The manifest written by SEED (dev/maintenance/demo_seed_manifest.json) records the
MAX(id) of every transaction table as it stood BEFORE any insert. This script
only ever issues:

    DELETE FROM <table> WHERE <pk> > <recorded max>

so a pre-existing row can never be matched, whatever state the seed left the
database in — including after a crash halfway through seeding. The only
PRE-EXISTING rows the seed modifies are `products` (stock / price / is_active
move when an IAR is approved or a withdrawal issued), and their exact prior
values are restored from the manifest.

If this script is ever run twice it refuses: the manifest is deleted only after
a clean run, so there is no state in which a second pass can double-delete.

RUN: python dev/maintenance/UNSEED_Dashboard_Demo_Data.py
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from core.db import get_db_connection  # noqa: E402

MANIFEST = os.path.join(ROOT, "dev", "maintenance", "demo_seed_manifest.json")

# Children before parents, and the primary key column per table.
PK = {
    "delivery_items": "delivery_item_id",
    "return_items": "return_item_id",
    "return": "return_id",
    "withdraw_items": "withdraw_item_id",
    "withdraw": "withdraw_id",
    "iar_items": "iar_item_id",
    "iar": "iar_id",
    "delivery": "delivery_id",
    "pr_items": "pr_item_id",
    "purchase_requests": "pr_id",
    "items": "item_id",
    "stock_movements": "movement_id",
    "users": "id",
    "products": "product_id",
}
# Child-before-parent order, derived from information_schema (not guessed).
# The real constraints are: delivery_items -> delivery / products;
# items -> iar / purchase_requests / products / users; iar_items -> iar /
# purchase_requests / products / users; iar -> purchase_requests / users AND
# iar.delivery_id -> delivery (ON DELETE RESTRICT, so iar must go first);
# delivery -> purchase_requests / users; pr_items -> purchase_requests /
# products / users; withdraw_items -> withdraw / products; return_items ->
# return / products; return -> withdraw / users; stock_movements -> products /
# users. Getting this wrong makes the very first DELETE abort on a foreign
# key, which is why a failed run rolls back and keeps the manifest.
ORDER = ["delivery_items", "items", "iar_items", "stock_movements", "pr_items",
         "withdraw_items", "return_items",
         "iar", "delivery", "return", "withdraw", "purchase_requests",
         "users", "products"]


def main():
    if not os.path.exists(MANIFEST):
        print("Nothing to undo: %s not found." % os.path.basename(MANIFEST))
        print("The database was never seeded by the demo tooling.")
        return 0

    with open(MANIFEST, encoding="utf-8") as fh:
        manifest = json.load(fh)

    print("=== UNSEED: removing demo history seeded at %s ===" % manifest.get("created_at"))
    conn = get_db_connection()
    cur = conn.cursor(dictionary=True)

    # 0) Refuse to guess a watermark. A missing entry must abort, never
    #    default to 0 — 0 means "delete everything" and that would take real
    #    rows with it.
    max_ids = manifest.get("max_ids") or {}
    absent = [t for t in ORDER if t not in max_ids]
    if absent:
        print("ABORT: the manifest has no watermark for: %s" % ", ".join(absent))
        print("Refusing to guess. Nothing was deleted.")
        return 1

    # 1) Restore every pre-existing product to its exact pre-seed state.
    #    Done FIRST so that if a delete below fails, the catalog is at least
    #    already back to its true values.
    restored = 0
    for row in manifest.get("product_state", []):
        cur.execute("""UPDATE products
                       SET current_stock = %s, price = %s, quantity = %s,
                           is_active = %s, reorder_level = %s
                       WHERE product_id = %s""",
                    (row["current_stock"], str(row["price"]), row["quantity"],
                     row["is_active"], row["reorder_level"], row["product_id"]))
        restored += cur.rowcount
    conn.commit()
    print("  restored %d pre-existing product row(s) to their exact prior values" % restored)

    # 2) Delete only rows created after the recorded watermark.
    removed = 0
    for table in ORDER:
        pk = PK[table]
        watermark = int(max_ids.get(table, 0) or 0)
        try:
            cur.execute("SELECT COUNT(*) AS c FROM `%s` WHERE `%s` > %%s" % (table, pk),
                        (watermark,))
            pending = int((cur.fetchone() or {}).get("c") or 0)
            cur.execute("DELETE FROM `%s` WHERE `%s` > %%s" % (table, pk), (watermark,))
            gone = cur.rowcount
            conn.commit()
            removed += gone
            print("  %-20s removed %4d row(s) above id %d" % (table, gone, watermark))
            if pending == 0 and gone:
                print("      ! counted %d but deleted %d" % (pending, gone))
        except Exception as err:
            conn.rollback()
            print("  ! %s could not be cleaned: %s" % (table, err))
            print("     STOPPING. The manifest has been kept so you can retry.")
            cur.close()
            conn.close()
            return 1

    # 3) Confirm the database is back at the watermarks.
    print("")
    print("=== VERIFY ===")
    bad = 0
    for table in ORDER:
        pk = PK[table]
        watermark = int(max_ids.get(table, 0) or 0)
        cur.execute("SELECT COUNT(*) AS c FROM `%s` WHERE `%s` > %%s" % (table, pk),
                    (watermark,))
        left = int((cur.fetchone() or {}).get("c") or 0)
        flag = "ok" if left == 0 else "LEFTOVER"
        if left:
            bad += 1
        print("  %-20s %s (%d above watermark %d)" % (table, flag, left, watermark))

    cur.execute("SELECT COUNT(*) AS c FROM products")
    products_now = cur.fetchone()["c"]
    cur.execute("SELECT COUNT(*) AS c FROM users")
    users_now = cur.fetchone()["c"]
    cur.close()
    conn.close()

    print("")
    print("  products: %d   users: %d" % (products_now, users_now))
    print("  total rows removed: %d" % removed)

    if bad:
        print("")
        print("RESULT: %d table(s) still hold demo rows. Keep the manifest." % bad)
        return 1

    os.remove(MANIFEST)
    print("")
    print("RESULT: database restored. Manifest cleared.")
    print("If anything looks off, the dump taken before the seed is in")
    print("  dev/maintenance/backups/  (pre_demo_seed_<date>.sql)")
    return 0


if __name__ == "__main__":
    sys.exit(main())