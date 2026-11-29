"""VERIFY_Delivery_Receipt.py — live probe for crud_delivery_receipt.py.

WHAT IT PROVES
    The Delivery Receipt (DR) data layer behaves on a REAL database: eligible
    PR filtering, the Option B room maths (ordered - accepted - awaiting
    acceptance) across multiple DRs, one Pending delivery at a time, every
    refusal path (non-approved PR, a delivery still waiting for acceptance,
    missing supplier, future date, over-delivery, duplicate number, second IAR
    on one DR), the read-time PER-RECEIPT delivered/accepted/refused numbers
    (None until an IAR inspects that receipt), the guarded status moves, the
    pending-only delete, and that creating a DR or an IAR changes NO stock and
    NO product price.

HOW IT STAYS SAFE
    Everything is marked: PR-VERIFY-DR-001/002, DR-VERIFY-01/02/04 and
    IAR-VERIFY-DR-001. It creates throwaway PRs that reuse an EXISTING
    product (no new products row), then deletes every marked row. At the end it
    re-counts the eight tables it touched, compares the chosen product's stock
    and price with the snapshot, and fails if anything moved. A previous
    aborted run is cleaned at start (only marked rows).

Run:  python dev/maintenance/VERIFY_Delivery_Receipt.py   (MySQL running)
"""

import os
import sys
from datetime import datetime, timedelta

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)
CRUD_DIR = os.path.join(BASE_DIR, "CRUD_Operations", "User_Authentication_and_Management")
if CRUD_DIR not in sys.path:
    sys.path.insert(0, CRUD_DIR)

from core.db import get_db_connection  # noqa: E402
import crud_delivery_receipt as dr  # noqa: E402
import crud_delivery as delivery  # noqa: E402  (IAR creation for the acceptance checks)


PR_MARK = "PR-VERIFY-DR-001"
PR_PENDING_MARK = "PR-VERIFY-DR-002"
DR_MARK_1 = "DR-VERIFY-01"
DR_MARK_2 = "DR-VERIFY-02"
DR_MARK_3 = "DR-VERIFY-03"
DR_MARK_4 = "DR-VERIFY-04"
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
        cur.execute("DELETE FROM iar WHERE iar_number IN (%s, %s)",
                    (IAR_MARK, IAR_MARK + "-C"))
        # delivery holds an FK to purchase_requests, so it goes first.
        cur.execute("DELETE FROM delivery WHERE delivery_number IN (%s, %s, %s, %s)",
                    (DR_MARK_1, DR_MARK_2, DR_MARK_3, DR_MARK_4))
        cur.execute("SELECT pr_id FROM purchase_requests WHERE pr_number IN (%s, %s)",
                    (PR_MARK, PR_PENDING_MARK))
        for row in cur.fetchall():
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
            SELECT product_id, product_name, category, unit, size, details,
                   price, current_stock
            FROM products WHERE is_active = 1 AND product_id <> %s
            ORDER BY product_id LIMIT 1
        """, (product["product_id"],)) if product else None
        if not (user and product and other):
            print("[verify-dr] cannot run: need an Admin and two active products.")
            print("[verify-dr] the clean slate deactivates products; activate two of them, "
                  "then re-run.")
            return 2

        # A non-approved PR is needed only to prove the eligibility refusal. On
        # the clean slate there is none, so create a marked one and delete it.
        pending_pr = one(conn, "SELECT pr_id FROM purchase_requests WHERE status <> 'Approved' LIMIT 1")
        if not pending_pr:
            cur = conn.cursor()
            try:
                cur.execute("""
                    INSERT INTO purchase_requests
                        (user_id, pr_number, fund_source, status, total_price, po_status, source)
                    VALUES (%s, %s, 'Fund 05', 'Pending', %s, 'Pending', 'Encoded')
                """, (user["id"], PR_PENDING_MARK, float(other["price"])))
                pending_pr = {"pr_id": cur.lastrowid}
                cur.execute("""
                    INSERT INTO pr_items
                        (pr_id, user_id, product_id, item_name, category, unit, details,
                         size, price, quantity, total_price, fund_source)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 1, %s, 'Fund 05')
                """, (pending_pr["pr_id"], user["id"], other["product_id"],
                      other["product_name"], other["category"], other["unit"],
                      other["details"], other["size"], float(other["price"]),
                      float(other["price"])))
                conn.commit()
            finally:
                cur.close()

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
        check("over-delivery refused",
              not ok and "only 10 of" in msg.lower() and "awaiting acceptance" in msg.lower(),
              msg)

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

        ok, msg = dr.create_delivery_receipt(pr_id, user["id"], DR_MARK_2, today,
                                             [{"product_id": product["product_id"], "quantity": 4}],
                                             supplier_name="ACME Corp")
        check("second delivery refused while one waits for acceptance",
              not ok and "has not been accepted yet" in msg.lower(), msg)

        remaining = dr.get_dr_remaining(pr_id)
        check("remaining drops from 10 to 4",
              remaining and remaining[0]["delivered_quantity"] == 6
              and remaining[0]["remaining_quantity"] == 4, remaining[:1])

        rows = dr.get_all_delivery_receipts(search_query=DR_MARK_1)
        check("list finds the DR with totals",
              len(rows) == 1 and int(rows[0]["total_qty"]) == 6
              and float(rows[0]["total_amount"]) == round(6 * float(product["price"]), 2),
              rows[:1])
        check("pending DR shows its delivered qty and no verdict yet",
              bool(rows) and rows[0]["dr_delivered"] == 6
              and rows[0]["dr_accepted"] is None and rows[0]["dr_refused"] is None,
              rows[:1])

        details = dr.get_delivery_receipt_details(dr1)
        check("details return header + one line",
              details and details["header"]["status"] == "Pending"
              and len(details["items"]) == 1 and details["items"][0]["quantity"] == 6)

        awaiting = dr.get_awaiting_iar_deliveries(DR_MARK_1)
        check("pending DR is offered to the IAR form", len(awaiting) == 1)
        status_counts = dr.get_dr_status_counts()
        check("status counts include the pending DR", status_counts["Pending"] >= 1, status_counts)

        print("\n-- acceptance (Option B) -------------------------------------")
        iar_items = [{"product_id": product["product_id"], "received_quantity": 3}]
        ok, iar_id = delivery.create_delivery(
            pr_id, user["id"], IAR_MARK, "Probe Inspector", "Supply Officer", today,
            iar_items, po_reference_number="PO-VERIFY-1", po_date=today,
            supplier_name="ACME Corp", delivery_id=dr1)
        check("IAR accepts 3 of the 6 delivered", ok is True, iar_id)
        if not ok:
            raise RuntimeError("cannot continue without an IAR: " + str(iar_id))

        # The route flips the DR after a successful IAR; the verifier calls the
        # data layer directly, so it mirrors that call.
        ok, _ = dr.set_delivery_receipt_status(dr1, "Received")
        check("DR flips to Received after acceptance", ok is True)

        ok, msg = delivery.create_delivery(
            pr_id, user["id"], IAR_MARK + "-B", "Probe Inspector", "Supply Officer", today,
            iar_items, po_reference_number="PO-VERIFY-1", po_date=today,
            supplier_name="ACME Corp", delivery_id=dr1)
        # The route retires the DR immediately, so the reachable refusal is
        # "no longer accepted"; the data layer's IAR-uniqueness word is the
        # other half of the same guard.
        check("second IAR on the same DR refused",
              not ok and ("already been accepted" in msg.lower()
                          or "can no longer be accepted" in msg.lower()), msg)

        rows = dr.get_all_delivery_receipts(search_query=DR_MARK_1)
        row = rows[0] if rows else {}
        check("DR row: delivered 6, accepted 3, refused 3",
              row.get("dr_delivered") == 6 and row.get("dr_accepted") == 3
              and row.get("dr_refused") == 3, rows[:1])
        check("DR row: Partial until the PR's acceptance reaches 10",
              row.get("delivery_status") == "Partial", rows[:1])
        check("DR row: room 7 left to deliver",
              row.get("dr_room") == 7, rows[:1])
        check("accepted DR offers the '+' for the remainder",
              row.get("can_add_remaining") is True, rows[:1])

        ok, msg = dr.delete_delivery_receipt(dr1)
        check("DR referenced by an IAR cannot be deleted",
              not ok and "cannot be deleted" in msg.lower(), msg)
        ok, msg = dr.set_delivery_receipt_status(dr1, "Cancelled")
        check("DR referenced by an IAR cannot be cancelled",
              not ok and "referenced" in msg.lower(), msg)

        check("PR with an accepted IAR stays offerable while room remains",
              any(r["pr_id"] == pr_id for r in dr.get_deliverable_prs_for_dr("VERIFY")))

        print("\n-- partial delivery + room -----------------------------------")
        ok, dr2 = dr.create_delivery_receipt(pr_id, user["id"], DR_MARK_2, today,
                                             [{"product_id": product["product_id"], "quantity": 4}],
                                             supplier_name="ACME Corp")
        check("second DR for the remainder created once the first was accepted",
              ok is True, dr2)
        if not ok:
            raise RuntimeError("cannot continue without the second DR: " + str(dr2))

        rows = dr.get_all_delivery_receipts(search_query=DR_MARK_2)
        row2 = rows[0] if rows else {}
        check("new Pending DR shows delivered 4 and no verdict yet",
              row2.get("dr_delivered") == 4 and row2.get("dr_accepted") is None
              and row2.get("dr_refused") is None, rows[:1])
        check("a Pending DR never offers the '+'",
              row2.get("can_add_remaining") is False, rows[:1])
        check("the previous DR no longer offers the '+'",
              not any(r["can_add_remaining"] for r in
                      dr.get_all_delivery_receipts(search_query=DR_MARK_1)))

        ok, msg = dr.create_delivery_receipt(pr_id, user["id"], DR_MARK_3, today,
                                             [{"product_id": product["product_id"], "quantity": 4}],
                                             supplier_name="ACME Corp")
        check("a Pending DR blocks a second delivery before the room maths",
              not ok and "has not been accepted yet" in msg.lower(), msg)

        ok, iar2 = delivery.create_delivery(
            pr_id, user["id"], IAR_MARK + "-C", "Probe Inspector", "Supply Officer", today,
            [{"product_id": product["product_id"], "received_quantity": 4}],
            po_reference_number="PO-VERIFY-1", po_date=today,
            supplier_name="ACME Corp", delivery_id=dr2)
        check("IAR accepts all 4 of the second delivery", ok is True, iar2)
        ok, _ = dr.set_delivery_receipt_status(dr2, "Received")
        check("second DR flips to Received", ok is True)

        ok, msg = dr.create_delivery_receipt(pr_id, user["id"], DR_MARK_3, today,
                                             [{"product_id": product["product_id"], "quantity": 4}],
                                             supplier_name="ACME Corp")
        check("over-delivery beyond the remaining room refused",
              not ok and "only 3 of" in msg.lower(), msg)

        rows = dr.get_all_delivery_receipts(search_query=DR_MARK_2)
        row2 = rows[0] if rows else {}
        check("second DR row: delivered 4, accepted 4, refused 0",
              row2.get("dr_delivered") == 4 and row2.get("dr_accepted") == 4
              and row2.get("dr_refused") == 0, rows[:1])
        check("second DR row: room 3 left (the refused share)",
              row2.get("dr_room") == 3, rows[:1])
        check("second DR offers the '+' for the refused share",
              row2.get("can_add_remaining") is True, rows[:1])

        ok, dr4 = dr.create_delivery_receipt(pr_id, user["id"], DR_MARK_4, today,
                                             [{"product_id": product["product_id"], "quantity": 3}],
                                             supplier_name="ACME Corp")
        check("the refused unit can be delivered again on a new DR", ok is True, dr4)

        check("fully covered PR leaves the eligible list",
              not any(r["pr_id"] == pr_id for r in dr.get_deliverable_prs_for_dr("VERIFY")))

        ok, msg = dr.create_delivery_receipt(pr_id, user["id"], DR_MARK_3, today,
                                             [{"product_id": product["product_id"], "quantity": 1}],
                                             supplier_name="ACME Corp")
        check("a Pending DR still blocks another delivery",
              not ok and "has not been accepted yet" in msg.lower(), msg)

        ok, msg = dr.set_delivery_receipt_status(dr1, "Bogus")
        check("unknown status refused", not ok and "unknown" in msg.lower(), msg)

        print("\n-- status transitions ----------------------------------------")
        ok, _ = dr.set_delivery_receipt_status(dr1, "Received")
        check("replayed Received refused", ok is False)

        ok, _ = dr.set_delivery_receipt_status(dr4, "Cancelled")
        check("Pending -> Cancelled accepted", ok is True)
        ok, msg = dr.delete_delivery_receipt(dr4)
        check("Cancelled DR can be deleted", ok is True, msg)
        check("cancelled DR no longer listed",
              not dr.get_all_delivery_receipts(search_query=DR_MARK_4))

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
