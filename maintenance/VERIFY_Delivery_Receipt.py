"""VERIFY_Delivery_Receipt.py — live probe for crud_delivery_receipt.py.

WHAT IT PROVES
    The Delivery Receipt (DR) data layer behaves on a REAL database: eligible
    PR filtering, remaining-quantity maths across multiple DRs, every refusal
    path (non-approved PR, missing supplier, future date, over-delivery,
    duplicate number, PR that already has an IAR), the guarded status moves,
    the pending-only delete, and that creating a DR changes NO stock and NO
    product price.

HOW IT STAYS SAFE
    Everything is marked: PR-VERIFY-DR-001, DR-VERIFY-01/02 and
    IAR-VERIFY-DR-001. It creates one throwaway PR that reuses an EXISTING
    product (no new products row), then deletes every marked row. At the end it
    re-counts the eight tables it touched, compares the chosen product's stock
    and price with the snapshot, and fails if anything moved. A previous
    aborted run is cleaned at start (only marked rows).

Run:  python maintenance/VERIFY_Delivery_Receipt.py   (MySQL running)
"""

import os
import sys
from datetime import datetime, timedelta

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)
CRUD_DIR = os.path.join(BASE_DIR, "CRUD_Operations", "User_Authentication_and_Management")
if CRUD_DIR not in sys.path:
    sys.path.insert(0, CRUD_DIR)

from core.db import get_db_connection  # noqa: E402
import crud_delivery_receipt as dr  # noqa: E402


PR_MARK = "PR-VERIFY-DR-001"
DR_MARK_1 = "DR-VERIFY-01"
DR_MARK_2 = "DR-VERIFY-02"
IAR_MARK = "IAR-VERIFY-DR-001"
TABLES = ("purchase_requests", "pr_items", "delivery", "delivery_items",
          "iar", "iar_items", "stock_movements", "products")

failures = []
checks = 0


def check(label, condition, detail=""):
    global checks
    checks += 1
    if condition:
        print(f"  PASS  {label}")
    else:
        failures.append(label)
        suffix = f"  -> {detail}" if detail else ""
        print(f"  FAIL  {label}{suffix}")


def q(conn, sql, params=()):
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute(sql, params)
        return cur.fetchall()
    finally:
        cur.close()


def one(conn, sql, params=()):
    rows = q(conn, sql, params)
    return rows[0] if rows else None


def counts(conn):
    out = {}
    for table in TABLES:
        out[table] = one(conn, f"SELECT COUNT(*) AS n FROM {table}")["n"]
    return out


def cleanup_marked(conn):
    """Remove rows created by this probe (aborted run included)."""
    cur = conn.cursor()
    try:
        cur.execute("DELETE FROM iar WHERE iar_number = %s", (IAR_MARK,))
        # delivery holds an FK to purchase_requests, so it goes first.
        cur.execute("DELETE FROM delivery WHERE delivery_number IN (%s, %s)",
                    (DR_MARK_1, DR_MARK_2))
        cur.execute("SELECT pr_id FROM purchase_requests WHERE pr_number = %s", (PR_MARK,))
        row = cur.fetchone()
        if row:
            cur.execute("DELETE FROM purchase_requests WHERE pr_id = %s", (row[0],))
        conn.commit()
    finally:
        cur.close()


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)

    conn = None
    pr_id = None
    try:
        conn = get_db_connection()
        cleanup_marked(conn)

        baseline = counts(conn)
        user = one(conn, "SELECT id FROM users WHERE `Role` = 'Admin' ORDER BY id LIMIT 1")
        product = one(conn, """
            SELECT product_id, product_name, category, unit, size, details,
                   price, current_stock
            FROM products WHERE is_active = 1 ORDER BY product_id LIMIT 1
        """)
        other = one(conn, """
            SELECT product_id FROM products
            WHERE is_active = 1 AND product_id <> %s ORDER BY product_id LIMIT 1
        """, (product["product_id"],)) if product else None
        pending_pr = one(conn, "SELECT pr_id FROM purchase_requests WHERE status <> 'Approved' LIMIT 1")
        if not (user and product and other and pending_pr):
            print("[verify-dr] cannot run: need an Admin, two active products and a non-approved PR.")
            print("[verify-dr] the clean slate deactivates products and empties transactions; "
                  "activate two products and leave one PR pending, then re-run.")
            return 2

        print(f"[verify-dr] product under watch: {product['product_id']} '{product['product_name']}'"
              f" stock={product['current_stock']} price={product['price']}")

        # ---- fixture: one dual-approved PR with 10 units of the product ----
        cur = conn.cursor()
        try:
            cur.execute("""
                INSERT INTO purchase_requests
                    (user_id, pr_number, fund_source, status, total_price, po_status, source)
                VALUES (%s, %s, 'Fund 05', 'Approved', %s, 'Approved', 'Encoded')
            """, (user["id"], PR_MARK, float(product["price"]) * 10))
            pr_id = cur.lastrowid
            cur.execute("""
                INSERT INTO pr_items
                    (pr_id, user_id, product_id, item_name, category, unit, details,
                     size, price, quantity, total_price, fund_source)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 10, %s, 'Fund 05')
            """, (pr_id, user["id"], product["product_id"], product["product_name"],
                  product["category"], product["unit"], product["details"],
                  product["size"], float(product["price"]),
                  float(product["price"]) * 10))
            conn.commit()
        finally:
            cur.close()

        item = {"product_id": product["product_id"], "quantity": 6}
        today = datetime.now().strftime("%Y-%m-%d")
        future = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")

        print("\n-- eligibility -------------------------------------------------")
        eligible = dr.get_deliverable_prs_for_dr("VERIFY")
        check("dual-approved PR with no IAR is offered", any(r["pr_id"] == pr_id for r in eligible),
              [r["pr_id"] for r in eligible])
        remaining = dr.get_dr_remaining(pr_id)
        check("remaining starts at the ordered quantity",
              remaining and remaining[0]["remaining_quantity"] == 10,
              remaining[:1])
        check("number format is DR-YYYY-NNN",
              dr.generate_delivery_number().startswith(f"DR-{datetime.now().year}-"))

        print("\n-- refusals ---------------------------------------------------")
        ok, msg = dr.create_delivery_receipt(999999, user["id"], "DR-X", today,
                                             [item], supplier_name="ACME")
        check("unknown PR refused", not ok and "not found" in msg.lower(), msg)

        ok, msg = dr.create_delivery_receipt(pending_pr["pr_id"], user["id"], "DR-X", today,
                                             [item], supplier_name="ACME")
        check("non-dual-approved PR refused", not ok and "not eligible" in msg.lower(), msg)

        ok, msg = dr.create_delivery_receipt(pr_id, user["id"], "DR-X", today,
                                             [item], supplier_name="   ")
        check("blank supplier refused", not ok and "supplier" in msg.lower(), msg)

        ok, msg = dr.create_delivery_receipt(pr_id, user["id"], "DR-X", future,
                                             [item], supplier_name="ACME")
        check("future delivery date refused", not ok and "future" in msg.lower(), msg)

        ok, msg = dr.create_delivery_receipt(pr_id, user["id"], "DR-X", today,
                                             [{"product_id": product["product_id"], "quantity": 0}],
                                             supplier_name="ACME")
        check("zero quantity refused", not ok and "greater than 0" in msg.lower(), msg)

        ok, msg = dr.create_delivery_receipt(pr_id, user["id"], "DR-X", today,
                                             [{"product_id": other["product_id"], "quantity": 1}],
                                             supplier_name="ACME")
        check("product outside the PR refused", not ok and "not part of" in msg.lower(), msg)

        ok, msg = dr.create_delivery_receipt(pr_id, user["id"], "DR-X", today,
                                             [{"product_id": product["product_id"], "quantity": 11}],
                                             supplier_name="ACME")
        check("over-delivery refused", not ok and "exceed" in msg.lower(), msg)

        print("\n-- create + read ----------------------------------------------")
        ok, dr1 = dr.create_delivery_receipt(pr_id, user["id"], DR_MARK_1, today,
                                             [item], supplier_name="ACME Corp",
                                             po_number="PO-VERIFY-1", po_date=today,
                                             received_by="Supply Officer", remarks="Verification")
        check("valid DR created", ok is True, dr1)
        if not ok:
            raise RuntimeError("cannot continue without a created DR: " + str(dr1))

        ok, msg = dr.create_delivery_receipt(pr_id, user["id"], DR_MARK_1, today,
                                             [item], supplier_name="ACME Corp")
        check("duplicate delivery number refused", not ok and "already exists" in msg.lower(), msg)

        remaining = dr.get_dr_remaining(pr_id)
        check("remaining drops from 10 to 4",
              remaining and remaining[0]["delivered_quantity"] == 6
              and remaining[0]["remaining_quantity"] == 4, remaining[:1])

        rows = dr.get_all_delivery_receipts(search_query=DR_MARK_1)
        check("list finds the DR with totals",
              len(rows) == 1 and int(rows[0]["total_qty"]) == 6
              and float(rows[0]["total_amount"]) == round(6 * float(product["price"]), 2),
              rows[:1])

        details = dr.get_delivery_receipt_details(dr1)
        check("details return header + one line",
              details and details["header"]["status"] == "Pending"
              and len(details["items"]) == 1 and details["items"][0]["quantity"] == 6)

        awaiting = dr.get_awaiting_iar_deliveries(DR_MARK_1)
        check("pending DR is offered to the IAR form", len(awaiting) == 1)
        status_counts = dr.get_dr_status_counts()
        check("status counts include the pending DR", status_counts["Pending"] >= 1, status_counts)

        print("\n-- partial delivery + status ---------------------------------")
        ok, dr2 = dr.create_delivery_receipt(pr_id, user["id"], DR_MARK_2, today,
                                             [{"product_id": product["product_id"], "quantity": 4}],
                                             supplier_name="ACME Corp")
        check("second partial DR for the remainder created", ok is True, dr2)

        ok, msg = dr.create_delivery_receipt(pr_id, user["id"], "DR-VERIFY-03", today,
                                             [{"product_id": product["product_id"], "quantity": 1}],
                                             supplier_name="ACME Corp")
        check("fully delivered PR refuses another DR",
              not ok and ("exceed" in msg.lower() or "remaining" in msg.lower()), msg)
        check("fully delivered PR leaves the eligible list",
              not any(r["pr_id"] == pr_id for r in dr.get_deliverable_prs_for_dr("VERIFY")))

        ok, msg = dr.set_delivery_receipt_status(dr1, "Bogus")
        check("unknown status refused", not ok and "unknown" in msg.lower(), msg)

        print("\n-- IAR reference guards ---------------------------------------")
        cur = conn.cursor()
        try:
            cur.execute("""
                INSERT INTO iar (pr_id, delivery_id, user_id, iar_number, supplier_name, status)
                VALUES (%s, %s, %s, %s, 'ACME Corp', 'Pending')
            """, (pr_id, dr1, user["id"], IAR_MARK))
            conn.commit()
        finally:
            cur.close()
        ok, msg = dr.delete_delivery_receipt(dr1)
        check("DR referenced by an IAR cannot be deleted", not ok and "referenced" in msg.lower(), msg)
        ok, msg = dr.set_delivery_receipt_status(dr1, "Cancelled")
        check("DR referenced by an IAR cannot be cancelled",
              not ok and "referenced" in msg.lower(), msg)

        print("\n-- status transitions ----------------------------------------")
        ok, _ = dr.set_delivery_receipt_status(dr1, "Received")
        check("Pending -> Received accepted", ok is True)
        ok, _ = dr.set_delivery_receipt_status(dr1, "Received")
        check("replayed Received refused", ok is False)
        ok, msg = dr.delete_delivery_receipt(dr1)
        check("Received DR cannot be deleted", not ok and "cannot be deleted" in msg.lower(), msg)

        ok, _ = dr.set_delivery_receipt_status(dr2, "Cancelled")
        check("Pending -> Cancelled accepted", ok is True)
        ok, msg = dr.delete_delivery_receipt(dr2)
        check("Cancelled DR can be deleted", ok is True, msg)
        check("cancelled DR no longer listed",
              not dr.get_all_delivery_receipts(search_query=DR_MARK_2))

        ok, msg = dr.create_delivery_receipt(pr_id, user["id"], "DR-VERIFY-03", today,
                                             [{"product_id": product["product_id"], "quantity": 1}],
                                             supplier_name="ACME Corp")
        check("PR that already has an IAR refuses a DR",
              not ok and "already has an iar" in msg.lower(), msg)

        print("\n-- no side effects on stock ----------------------------------")
        after_product = one(conn, "SELECT current_stock, price FROM products WHERE product_id = %s",
                            (product["product_id"],))
        check("product stock unchanged",
              int(after_product["current_stock"]) == int(product["current_stock"]),
              after_product)
        check("product price unchanged",
              float(after_product["price"]) == float(product["price"]), after_product)

        print("\n-- cleanup ----------------------------------------------------")
        cleanup_marked(conn)
        restored = counts(conn)
        for table in TABLES:
            check(f"{table} count restored ({baseline[table]})",
                  restored[table] == baseline[table], f"now {restored[table]}")

        print(f"\n[verify-dr] {checks - len(failures)}/{checks} checks passed")
        if failures:
            print("[verify-dr] FAILED: " + "; ".join(failures))
            return 1
        print("[verify-dr] OK - DR data layer verified, database restored")
        return 0
    except Exception as err:
        print(f"[verify-dr] ERROR: {err}")
        if conn and pr_id:
            try:
                cleanup_marked(conn)
                print("[verify-dr] marked rows cleaned after the error")
            except Exception as clean_err:
                print(f"[verify-dr] cleanup failed, inspect {PR_MARK}: {clean_err}")
        return 2
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass


if __name__ == "__main__":
    sys.exit(main())
