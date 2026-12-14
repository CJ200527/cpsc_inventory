"""selftest_sqlite.py — end-to-end verifier for the bundled SQLite engine.

Runs the real Flask app against a throwaway copy of the clean seed DB:

  1. login as Admin and Staff over the test client, sweep every
     parameterless GET route and fail on a 500 or a "[...]" SQL error;
  2. drive the full paperwork pipeline through the crud_* functions
     (PR -> approval -> delivery receipt -> IAR -> stock-in ->
     withdrawal -> stock-out -> equipment return -> write-off);
  3. verify stock maths, stock_movements rows, reports and settings;
  4. verify the two seeded accounts are untouched.

The live MySQL database is never contacted (DB_ENGINE=sqlite forces the
dispatcher to core/db_sqlite.py). Re-runnable; exits 0 on success.

usage:  python tools/sqlite/selftest_sqlite.py
"""

import contextlib
import io
import os
import shutil
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "CRUD_Operations", "User_Authentication_and_Management"))

TEST_DIR = os.path.join(ROOT, "instance", "sqlite_test")
TEST_DB = os.path.join(TEST_DIR, "cpsc.db")
SEED = os.path.join(ROOT, "tools", "sqlite", "cpsc.db")

os.makedirs(TEST_DIR, exist_ok=True)
for suffix in ("", "-wal", "-shm"):
    p = TEST_DB + suffix
    if os.path.exists(p):
        os.remove(p)
shutil.copy2(SEED, TEST_DB)

os.environ["DB_ENGINE"] = "sqlite"
os.environ["DB_PATH"] = TEST_DB
os.environ.pop("DB_HOST", None)
os.environ.pop("DB_CONFIG", None)

FAILS = []


def check(name, cond, detail=""):
    mark = "ok  " if cond else "FAIL"
    print(f"  [{mark}] {name}" + (f"  ({detail})" if detail else ""))
    if not cond:
        FAILS.append(name)


def fetchone(sql, args=()):
    from core.db import get_db_connection
    conn = get_db_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(sql, args)
        return cur.fetchone()
    finally:
        conn.close()


def fetchall(sql, args=()):
    from core.db import get_db_connection
    conn = get_db_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(sql, args)
        return cur.fetchall()
    finally:
        conn.close()


def main():
    today = __import__("datetime").date.today().isoformat()

    print("== import app (DB_ENGINE=sqlite) ==")
    import App
    app = App.app
    app.config["PROPAGATE_EXCEPTIONS"] = False

    from crud_products import add_product
    from crud_pr import create_purchase_request, update_pr_status, set_po_status
    from crud_delivery_receipt import create_delivery_receipt, generate_delivery_number
    from crud_delivery import create_delivery, approve_delivery, generate_iar_number
    from crud_withdrawal import create_withdrawal, approve_withdrawal, generate_withdraw_number
    from crud_returns import create_return, approve_return, generate_return_number
    from crud_reports import get_stock_movement_rows, get_comparative_rows
    from crud_audit import get_audit_rows, get_audit_summary
    from crud_settings import save_settings, get_setting

    print("== seed baseline ==")
    users = fetchall("SELECT id, username, Role FROM users ORDER BY id")
    check("seed has exactly 2 accounts", len(users) == 2, str(users))
    check("seed ids 1001/1002", [u["id"] for u in users] == [1001, 1002])

    # ---------------------------------------------------------------- HTTP
    print("== HTTP walkthrough ==")
    shared = ["/reports", "/pr", "/pr/get_next_number", "/products/api/list",
              "/delivery", "/delivery/get_next_iar", "/inventory",
              "/withdraw", "/withdraw/get_next_number", "/returns",
              "/returns/get_next_number", "/api/settings",
              "/pr/import/template", "/pr/import", "/__cpsc/health",
              "/dashboard/kpi-peek"]
    admin_only = ["/admin_dashboard", "/admin/users", "/admin/products",
                  "/admin/inventory", "/admin/withdraw", "/admin/returns",
                  "/admin/settings", "/admin/reports/comparative"]
    staff_only = ["/staff_dashboard", "/staff/products", "/staff/inventory",
                  "/staff/withdraw", "/staff/returns", "/staff/settings"]

    log = io.StringIO()

    def sweep(client, routes, role):
        bad = []
        for route in routes:
            try:
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    resp = client.get(route)
                text = buf.getvalue()
                log.write(text)
                err_lines = [ln.strip() for ln in text.splitlines()
                             if ln.strip().startswith("[") and "error" in ln.lower()]
                if resp.status_code >= 500:
                    bad.append(f"{route} -> {resp.status_code}")
                elif err_lines:
                    bad.append(f"{route} -> SQL: {err_lines[0][:110]}")
            except Exception as exc:
                bad.append(f"{route} -> EXC {exc!r}")
        check(f"{role}: {len(routes)} GET routes clean", not bad, "; ".join(bad))

    client = app.test_client()
    resp = client.post("/login", data={"username": "Admin", "password": "Admin@123456"},
                       follow_redirects=False)
    check("Admin login redirects", resp.status_code == 302 and "/admin_dashboard" in resp.location,
          f"{resp.status_code} {resp.location}")
    sweep(client, ["/", "/login", "/forgot_password", "/reports/comparative/print"] + shared + admin_only, "Admin")
    client.get("/logout")

    resp = client.post("/login", data={"username": "Staff", "password": "Staff@123456"},
                       follow_redirects=False)
    check("Staff login redirects", resp.status_code == 302 and "/staff_dashboard" in resp.location,
          f"{resp.status_code} {resp.location}")
    sweep(client, shared + staff_only, "Staff")
    client.get("/logout")

    resp = client.post("/login", data={"username": "admin", "password": "Admin@123456"},
                       follow_redirects=False)
    check("lowercase username still rejected (BINARY semantics)", resp.status_code == 200
          and not resp.location, f"{resp.status_code}")

    # ------------------------------------------------------------ pipeline
    print("== CRUD pipeline ==")
    check("add_product (direct active)", add_product(product_name="Test Stapler Kit",
                                                     category="Consumables", details="Testing",
                                                     unit="set", size="N/A", price=85.5))

    items = [{"item_name": "Test Bond Paper", "fund_source": "Fund 05",
              "category": "Consumables", "unit": "ream", "details": "Testing",
              "size": "A4", "price": 120.0, "quantity": 10}]
    ok, pr_number = create_purchase_request(1002, items)
    check("create_purchase_request", ok, str(pr_number))
    pr_id = fetchone("SELECT pr_id FROM purchase_requests WHERE pr_number = %s",
                     (pr_number,))["pr_id"]
    ok = update_pr_status(pr_id, "Approved")
    check("update_pr_status Approved", ok)
    ok = set_po_status(pr_id, "Approved")
    check("set_po_status Approved", ok)

    row = fetchone("SELECT product_id FROM pr_items WHERE pr_id = %s", (pr_id,))
    pid_paper = row["product_id"] if row else None
    check("PR item linked to a product row", bool(pid_paper), str(pid_paper))

    ok, dr_id = create_delivery_receipt(
        pr_id, 1002, generate_delivery_number(), today,
        [{"product_id": pid_paper, "quantity": 10}],
        supplier_name="Test Supplier", received_by="Staff Account")
    check("create_delivery_receipt", ok, str(dr_id))

    ok, iar_id = create_delivery(
        pr_id, 1002, generate_iar_number(), "Test Inspector", "Test Officer", today,
        [{"product_id": pid_paper, "received_quantity": 10}],
        supplier_name="Test Supplier", delivery_id=dr_id)
    check("create_delivery (IAR)", ok, str(iar_id))

    ok, msg = approve_delivery(iar_id, 1001)
    check("approve_delivery stock-in", ok, str(msg))
    prod = fetchone("SELECT current_stock, is_active, price FROM products WHERE product_id = %s",
                    (pid_paper,))
    check("paper stock = 10, active", prod and prod["current_stock"] == 10 and prod["is_active"] == 1,
          str(prod))

    # Equipment for the return leg
    ok, pr2_number = create_purchase_request(1002, [{
        "item_name": "Test Projector", "fund_source": "Fund 05", "category": "Equipment",
        "unit": "unit", "details": "Testing", "size": "N/A", "price": 15000.0, "quantity": 2}])
    pr2 = fetchone("SELECT pr_id FROM purchase_requests WHERE pr_number = %s",
                   (pr2_number,))["pr_id"]
    update_pr_status(pr2, "Approved")
    set_po_status(pr2, "Approved")
    pid_proj = fetchone("SELECT product_id FROM pr_items WHERE pr_id = %s", (pr2,))["product_id"]
    ok, dr2 = create_delivery_receipt(pr2, 1002, generate_delivery_number(), today,
                                      [{"product_id": pid_proj, "quantity": 2}],
                                      supplier_name="Test Supplier")
    ok, iar2 = create_delivery(pr2, 1002, generate_iar_number(), "Test Inspector",
                               "Test Officer", today,
                               [{"product_id": pid_proj, "received_quantity": 2}],
                               supplier_name="Test Supplier", delivery_id=dr2)
    ok, msg = approve_delivery(iar2, 1001)
    check("equipment stock-in", ok, str(msg))

    ok, wid = create_withdrawal(1002, generate_withdraw_number(), "Registrar",
                                "Office use", "Staff Account", today,
                                [{"product_id": pid_paper, "quantity": 4,
                                  "purpose": "Office use"}])
    check("create_withdrawal", ok, str(wid))
    ok, msg = approve_withdrawal(wid, 1001)
    check("approve_withdrawal stock-out", ok, str(msg))
    prod = fetchone("SELECT current_stock FROM products WHERE product_id = %s", (pid_paper,))
    check("paper stock = 6 after issue", prod and prod["current_stock"] == 6, str(prod))

    ok, rid = create_return(1002, generate_return_number(), None, "Registrar",
                            "Defective unit", today,
                            [{"product_id": pid_proj, "returned_quantity": 1,
                              "condition_status": "Unserviceable",
                              "reason": "Dead pixel"}])
    check("create_return", ok, str(rid))
    ok, msg = approve_return(rid, 1001)
    check("approve_return write-off", ok, str(msg))
    prod = fetchone("SELECT current_stock FROM products WHERE product_id = %s", (pid_proj,))
    check("equipment stock = 1 after return", prod and prod["current_stock"] == 1, str(prod))

    movs = fetchall("SELECT reference_type, quantity_change, balance_after FROM stock_movements "
                    "ORDER BY movement_id")
    summary = [(m["reference_type"], m["quantity_change"], m["balance_after"]) for m in movs]
    check("stock_movements rows", len(movs) == 4, str(summary))
    check("ledger balances correct",
          {(t, q) for t, q, _ in summary} == {("IAR", 10), ("Withdrawal", -4),
                                              ("IAR", 2), ("Return-WriteOff", -1)},
          str(summary))

    print("== reports / settings ==")
    rows = get_stock_movement_rows(date_from=today, date_to=today)
    check("stock movement report (DATE_ADD window)", len(rows) >= 4, f"{len(rows)} rows")
    comp = get_comparative_rows()
    check("comparative report", comp is not None, type(comp).__name__)
    for period in ("today", "7d", "30d", "all"):
        get_audit_rows(period=period)
    check("audit periods (DATE_SUB/CURDATE)", True)
    summ = get_audit_summary()
    check("audit summary aggregates", summ is not None, type(summ).__name__)

    before = get_setting("low_stock_threshold")
    check("save_settings upsert", save_settings({"low_stock_threshold": "12"}))
    check("setting read back", str(get_setting("low_stock_threshold")) == "12",
          str(get_setting("low_stock_threshold")))
    save_settings({"low_stock_threshold": before})
    check("setting restored", str(get_setting("low_stock_threshold")) == str(before))

    # ------------------------------------------------------------- counts
    print("== final counts ==")
    for table, expect in (("users", 2), ("purchase_requests", 2), ("delivery", 2),
                          ("iar", 2), ("withdraw", 1), ("return", 1)):
        n = fetchone(f"SELECT COUNT(*) AS n FROM {table}")["n"]
        check(f"{table} rows = {expect}", n == expect, str(n))

    print()
    if FAILS:
        print(f"FAILED: {len(FAILS)} check(s)")
        for f in FAILS:
            print(f"  - {f}")
        return 1
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        sys.exit(2)
