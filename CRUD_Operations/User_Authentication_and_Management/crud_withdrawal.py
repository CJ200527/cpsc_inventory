"""crud_withdrawal.py — Withdrawal / RIS (Requisition and Issue Slip) data layer.

WHAT THIS FILE DOES
    Everything behind the Withdraw screen. A withdrawal is the request to TAKE
    items out of stock. Creating one asks; approving one removes the stock.

WHO CALLS IT
    App.py: /withdraw, /admin/withdraw and /staff/withdraw (list),
    /withdraw/create, /withdraw/update/<id>, /withdraw/approve/<id>,
    /withdraw/reject/<id>, /withdraw/delete/<id>, plus crud_returns.py
    (it checks what was issued) and crud_reports.py.

FUNCTION MAP
    1. generate_withdraw_number ....... next WD-YYYY-MM-DD-NNN (daily sequence)
    2. get_available_products ........ products with stock > 0 (modal picker)
    3. create_withdrawal ............. Step 1: record a Pending RIS, NO deduction
    4. get_all_withdrawals ........... list screen
    5. get_withdrawal_details ........ one RIS header + lines (view modal/print)
    6. approve_withdrawal ............ Step 2: deduct stock, log movement
    7. reject_withdrawal ............. Pending -> Rejected (no stock change)
    8. update_withdrawal ............. edit a Pending RIS (quantities only)
    9. delete_withdrawal ............. delete a Pending RIS only

THE FLOW (mirror of the IAR flow, but the other direction)
    Staff creates  -> withdraw.status = 'Pending'   (stock NOT touched)
    Admin approves -> status = 'Approved', issued_by = admin,
                      date_issued = now,
                      products.current_stock -= quantity,
                      stock_movements row with quantity_change = -qty
    Admin rejects  -> status = 'Rejected'           (stock NOT touched)
    Only a Pending RIS may be approved, rejected, edited or deleted.

CHANGE HERE (values you are most likely to want to change)
    * STOCK_COL ........................ the product column that holds stock.
                                          Changing it changes every read/write
                                          in this module (keep it "current_stock").
    * Withdraw number shape ............ generate_withdraw_number(), the
                                          "WD-%Y-%m-%d" template and "{count:03d}".
    * What can be withdrawn ............ get_available_products() (currently
                                          is_active = 1 AND stock > 0).
    * Minimum quantity ................. the `qty <= 0` checks below.

WATCH OUT
    * Stock is only re-checked at approval time (another approval may have
      consumed it while this one sat Pending), so the deduction is always
      guarded by "requested <= current stock".
    * quantity_change in stock_movements is NEGATIVE for withdrawals
      (-qty). The report's In/Out totals depend on that sign.
    * PURPOSE IS PER LINE (2026-11-14). One RIS can take different items for
      different reasons, so `withdraw_items.purpose` is the real field and
      every line must carry one. `withdraw.purpose` is kept as a legacy header
      column and is filled with the DISTINCT line purposes joined by " | ", so
      the list column, reports and CSV still read something true. A legacy
      caller that only knows the header value is accepted: its lines inherit
      that text (that is how the demo seed still works).
    * Edit v1 changes header fields and the quantity of EXISTING lines only.
      It cannot add or remove lines, and a line can never drop below what has
      already been returned.
    * No DDL here: tables are `withdraw` and `withdraw_items` (plus product /
      ledger reads). `withdraw_items.purpose` is added by
      maintenance/ADD_WITHDRAW_ITEM_PURPOSE.py.
"""

from core.db import get_db_connection
from datetime import datetime

# CHANGE HERE: the products column that stores stock for this module.
# Keep it "current_stock"; the legacy `quantity` column is only a mirror.
STOCK_COL = "current_stock"

def _withdraw_items_has_details(cur):
    """True when `withdraw_items.details` exists (legacy DBs may lack it —
    run the ALTER in that case; callers degrade gracefully meanwhile)."""
    try:
        cur.execute("SELECT COUNT(*) AS c FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'withdraw_items' AND COLUMN_NAME = 'details'")
        row = cur.fetchone()
        return bool((row.get('c') if isinstance(row, dict) else row[0]) if row else False)
    except Exception:
        return False

def _withdraw_items_has_purpose(cur):
    """True when `withdraw_items.purpose` exists (added 2026-11-14).

    Degrades to the header-only behaviour on a database that has not run
    maintenance/ADD_WITHDRAW_ITEM_PURPOSE.py yet.
    """
    try:
        cur.execute("SELECT COUNT(*) AS c FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'withdraw_items' AND COLUMN_NAME = 'purpose'")
        row = cur.fetchone()
        return bool((row.get('c') if isinstance(row, dict) else row[0]) if row else False)
    except Exception:
        return False

def _resolve_line_purposes(items_list, header_purpose):
    """Give every line its purpose; return ([(item, purpose)], header_text, error).

    Per-line is the rule. `header_purpose` is only a fallback for legacy
    callers (the demo seed) and for an edit that somehow arrives without it.
    """
    fallback = (header_purpose or "").strip()
    resolved = []
    for it in items_list:
        text = str(it.get("purpose") or "").strip() or fallback
        if not text:
            name = it.get("product_name") or f"product {it.get('product_id')}"
            return [], "", f"Purpose is required for every item line ('{name}')."
        resolved.append((it, text))
    seen = []
    for _, text in resolved:
        if text not in seen:
            seen.append(text)
    return resolved, " | ".join(seen), None

def generate_withdraw_number():
    """Generates the next daily withdraw number like WD-2026-09-08-001
    (display hint; DB enforces uniqueness). Sequence resets each day."""
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        # CHANGE HERE: the RIS number shape. The sequence is a per-day COUNT,
        # so it restarts at 001 every day (unlike PR's global sequence).
        prefix = datetime.now().strftime("WD-%Y-%m-%d")
        cursor.execute("SELECT COUNT(*) FROM `withdraw` WHERE ris_number LIKE %s;", (prefix + "-%",))
        count = cursor.fetchone()[0] + 1
        return f"{prefix}-{count:03d}"
    except Exception as err:
        print(f"[generate_withdraw_number] DB error: {err}")
        return f"{datetime.now().strftime('WD-%Y-%m-%d')}-001"
    finally:
        if cursor:
            try: cursor.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass

def get_available_products():
    """Products with stock > 0 for the withdraw modal.

    Equipment is excluded (owner rule 2026-12-08): an accepted printer is USED
    directly and only goes back to the supply office as a broken-item Return,
    so Equipment can never be withdrawn.
    """
    conn=None; cur=None
    try:
        conn=get_db_connection()
        cur=conn.cursor(dictionary=True)
        cur.execute("""
            SELECT p.product_id, p.product_name, p.category, p.details, p.unit, p.size, p.price,
                   COALESCE(p.current_stock, p.quantity, 0) AS current_stock,
                   COALESCE(p.reorder_level, 10) AS reorder_level
            FROM products p
            WHERE p.is_active = 1
              AND p.category <> 'Equipment'
              AND COALESCE(p.current_stock, p.quantity, 0) > 0
            ORDER BY p.product_name ASC
        """)
        return cur.fetchall()
    except Exception as e:
        print(f"[get_available_products] {e}")
        return []
    finally:
        if cur:
            try: cur.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass

def create_withdrawal(user_id, ris_number, department, purpose, received_by, date_requested, items_list):
    """
    items_list: [{'product_id':1,'quantity':5,'purpose':'Office use'}, ...]
    Validates requested <= current_stock, inserts Pending into `withdraw` + `withdraw_items`, no deduction.
    Returns (True, withdrawal_id) or (False, msg)

    `purpose` is the LEGACY header value: each line carries its own purpose
    (2026-11-14) and the header is rewritten to their distinct join. A caller
    that supplies only the header value has it applied to every line.
    """
    conn=None; cur=None
    try:
        conn=get_db_connection()
        cur=conn.cursor(dictionary=True)
        if not ris_number or not department:
            return False, "RIS Number and Department are required."
        if not items_list:
            return False, "Add at least one item."
        resolved, header_purpose, purpose_err = _resolve_line_purposes(items_list, purpose)
        if purpose_err:
            return False, purpose_err
        # Unique RIS
        cur.execute("SELECT withdraw_id FROM `withdraw` WHERE ris_number=%s", (ris_number,))
        if cur.fetchone():
            return False, f"RIS Number '{ris_number}' already exists."
        # Validate stock for each item
        for it, _line_purpose in resolved:
            try:
                pid=int(it['product_id']); qty=int(it['quantity'])
            except Exception:
                return False, "Invalid item data."
            if qty <=0:
                return False, "Quantity must be >0."
            cur.execute(f"SELECT product_name, category, {STOCK_COL} AS cur_stock, price, unit FROM products WHERE product_id=%s", (pid,))
            prod=cur.fetchone()
            if not prod:
                return False, f"Product ID {pid} not found."
            if (prod.get('category') or '') == 'Equipment':
                return False, f"Equipment cannot be withdrawn ('{prod['product_name']}'). Equipment is used directly from the inventory; if it breaks, file a Return instead."
            cur_stock=int(prod['cur_stock'] or 0)
            if qty > cur_stock:
                return False, f"Insufficient stock for '{prod['product_name']}': requested {qty} > available {cur_stock}."
        # Normalize date
        if not date_requested:
            date_requested = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        elif len(date_requested)==10:
            date_requested += " 00:00:00"
        # Insert header into `withdraw`
        cur.execute("""
            INSERT INTO `withdraw` (ris_number, user_id, department, purpose, status, received_by, date_requested)
            VALUES (%s,%s,%s,%s,'Pending',%s,%s)
        """, (ris_number, user_id, department, header_purpose, received_by or "", date_requested))
        wid=cur.lastrowid
        # Insert items into `withdraw_items` (spec snapshot into details)
        use_details = _withdraw_items_has_details(cur)
        use_purpose = _withdraw_items_has_purpose(cur)
        for it, line_purpose in resolved:
            pid=int(it['product_id']); qty=int(it['quantity'])
            cur.execute("SELECT product_name, unit, price, details FROM products WHERE product_id=%s", (pid,))
            prod=cur.fetchone()
            iname=prod['product_name']
            unit=prod['unit'] or 'pcs'
            specs=(prod.get('details') or '')
            price=float(prod['price'] or 0)
            total=qty*price
            if use_details and use_purpose:
                cur.execute("""
                    INSERT INTO `withdraw_items` (withdraw_id, product_id, item_name, quantity, unit, unit_price, total_price, details, purpose)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """, (wid, pid, iname, qty, unit, price, total, specs or None, line_purpose))
            elif use_details:
                cur.execute("""
                    INSERT INTO `withdraw_items` (withdraw_id, product_id, item_name, quantity, unit, unit_price, total_price, details)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                """, (wid, pid, iname, qty, unit, price, total, specs or None))
            elif use_purpose:
                cur.execute("""
                    INSERT INTO `withdraw_items` (withdraw_id, product_id, item_name, quantity, unit, unit_price, total_price, purpose)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                """, (wid, pid, iname, qty, unit, price, total, line_purpose))
            else:
                cur.execute("""
                    INSERT INTO `withdraw_items` (withdraw_id, product_id, item_name, quantity, unit, unit_price, total_price)
                    VALUES (%s,%s,%s,%s,%s,%s,%s)
                """, (wid, pid, iname, qty, unit, price, total))
        conn.commit()
        return True, wid
    except Exception as e:
        if conn:
            try: conn.rollback()
            except Exception: pass
        print(f"[create_withdrawal] {e}")
        return False, str(e)
    finally:
        if cur:
            try: cur.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass

def get_all_withdrawals(search_query="", status_filter="All", user_id=None,
                        date_from="", date_to=""):
    """Fetch from `withdraw` + `withdraw_items`.

    date_from/date_to (YYYY-MM-DD) narrow on DATE(date_requested); both bounds
    are required for a range and are supplied by the Reports registers. Existing
    call sites pass no dates and are unaffected.
    """
    conn=None; cur=None
    try:
        conn=get_db_connection()
        cur=conn.cursor(dictionary=True)
        sql="""
            SELECT w.withdraw_id, w.ris_number, w.department, w.purpose, w.status, w.issued_by, w.received_by, w.date_requested, w.date_issued,
                   u.Firstname, u.Lastname, u.username,
                   iu.Firstname AS issuer_first, iu.Lastname AS issuer_last,
                   (SELECT COALESCE(SUM(wi.quantity),0) FROM `withdraw_items` wi WHERE wi.withdraw_id=w.withdraw_id) AS total_qty,
                   (SELECT COALESCE(SUM(wi.total_price),0) FROM `withdraw_items` wi WHERE wi.withdraw_id=w.withdraw_id) AS total_amount
            FROM `withdraw` w
            JOIN users u ON w.user_id = u.id
            LEFT JOIN users iu ON w.issued_by = iu.id
            WHERE 1=1
        """
        params=[]
        if user_id:
            sql+=" AND w.user_id=%s"
            params.append(user_id)
        if status_filter!="All":
            sql+=" AND w.status=%s"
            params.append(status_filter)
        if search_query:
            pat=f"%{search_query}%"
            sql+=""" AND (
                w.ris_number LIKE %s OR w.department LIKE %s OR w.purpose LIKE %s
                OR u.Firstname LIKE %s OR u.Lastname LIKE %s
            )"""
            params.extend([pat]*5)
        if date_from and date_to:
            sql+=" AND DATE(w.date_requested) BETWEEN %s AND %s"
            params.extend([date_from, date_to])
        sql+=" ORDER BY w.withdraw_id DESC"
        cur.execute(sql, tuple(params))
        return cur.fetchall()
    except Exception as e:
        print(f"[get_all_withdrawals] {e}")
        return []
    finally:
        if cur:
            try: cur.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass

def get_withdrawal_details(withdraw_id):
    """Fetch header + items from `withdraw` / `withdraw_items`."""
    conn=None; cur=None
    try:
        conn=get_db_connection()
        cur=conn.cursor(dictionary=True)
        cur.execute("""
            SELECT w.*, u.Firstname, u.Lastname, u.username,
                   iu.Firstname AS issuer_first, iu.Lastname AS issuer_last
            FROM `withdraw` w
            JOIN users u ON w.user_id = u.id
            LEFT JOIN users iu ON w.issued_by = iu.id
            WHERE w.withdraw_id=%s
        """, (withdraw_id,))
        header=cur.fetchone()
        if not header:
            return None, []
        det_select = "wi.details AS withdraw_details, " if _withdraw_items_has_details(cur) else "NULL AS withdraw_details, "
        cur.execute(f"""
            SELECT wi.*, {det_select} p.product_name, p.category, p.details, p.unit AS p_unit, p.price AS p_price,
                   COALESCE(p.current_stock, p.quantity,0) AS cur_stock,
                   COALESCE(p.reorder_level,10) AS reorder_lvl
            FROM `withdraw_items` wi
            LEFT JOIN products p ON wi.product_id = p.product_id
            WHERE wi.withdraw_id=%s
        """, (withdraw_id,))
        items=cur.fetchall()
        return header, items
    except Exception as e:
        print(f"[get_withdrawal_details] {e}")
        return None, []
    finally:
        if cur:
            try: cur.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass

def approve_withdrawal(withdraw_id, admin_user_id):
    """Approve Pending → deduct exact quantity from current_stock, log movement. Guard: only Pending.

    Each line writes one stock_movements row with quantity_change = -qty and
    balance_after = the new stock, inside the same transaction as the deduction.
    """
    conn=None; cur=None
    try:
        conn=get_db_connection()
        cur=conn.cursor(dictionary=True)
        cur.execute("SELECT * FROM `withdraw` WHERE withdraw_id=%s", (withdraw_id,))
        header=cur.fetchone()
        if not header:
            return False, "Withdrawal not found."
        if header['status'] != 'Pending':
            return False, f"Only Pending can be approved. Current: {header['status']}"
        cur.execute("SELECT * FROM `withdraw_items` WHERE withdraw_id=%s", (withdraw_id,))
        items=cur.fetchall()
        if not items:
            return False, "No items."
        # Re-validate stock before deduction (exact qty guard)
        for it in items:
            pid=int(it['product_id']); qty=int(it['quantity'])
            cur.execute(f"SELECT COALESCE({STOCK_COL},0) AS cur_stock, COALESCE(reorder_level,10) AS reorder_lvl, product_name FROM products WHERE product_id=%s", (pid,))
            prod=cur.fetchone()
            cur_stock=int(prod['cur_stock'] or 0)
            if qty > cur_stock:
                return False, f"Insufficient stock for '{prod['product_name']}': need {qty}, have {cur_stock}."
        # Deduct exact quantity
        for it in items:
            pid=int(it['product_id']); qty=int(it['quantity'])
            cur.execute(f"UPDATE products SET {STOCK_COL} = {STOCK_COL} - %s WHERE product_id=%s", (qty, pid))
            try:
                cur.execute("UPDATE products SET quantity = current_stock WHERE product_id=%s", (pid,))
            except Exception: pass
            cur.execute(f"SELECT COALESCE({STOCK_COL},0) AS bal FROM products WHERE product_id=%s", (pid,))
            bal=int(cur.fetchone()['bal'] or 0)
            cur.execute("""
                INSERT INTO stock_movements (product_id, reference_type, reference_id, quantity_change, balance_after, user_id)
                VALUES (%s,'Withdrawal',%s,%s,%s,%s)
            """, (pid, withdraw_id, -qty, bal, admin_user_id))
        cur.execute("UPDATE `withdraw` SET status='Approved', issued_by=%s, date_issued=NOW() WHERE withdraw_id=%s", (admin_user_id, withdraw_id))
        conn.commit()
        return True, f"Withdrawal {header['ris_number']} approved. Stock deducted and logged."
    except Exception as e:
        if conn:
            try: conn.rollback()
            except Exception: pass
        print(f"[approve_withdrawal] {e}")
        return False, str(e)
    finally:
        if cur:
            try: cur.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass

def reject_withdrawal(withdraw_id, admin_user_id):
    """Reject Pending withdrawal."""
    conn=None; cur=None
    try:
        conn=get_db_connection()
        cur=conn.cursor()
        cur.execute("SELECT status FROM `withdraw` WHERE withdraw_id=%s", (withdraw_id,))
        row=cur.fetchone()
        if not row:
            return False, "Not found."
        status=row[0] if isinstance(row, tuple) else row['status']
        if status != 'Pending':
            return False, f"Only Pending can be rejected. Current: {status}"
        cur.execute("UPDATE `withdraw` SET status='Rejected', issued_by=%s, date_issued=NOW() WHERE withdraw_id=%s", (admin_user_id, withdraw_id))
        conn.commit()
        return True, "Rejected."
    except Exception as e:
        if conn:
            try: conn.rollback()
            except Exception: pass
        return False, str(e)
    finally:
        if cur:
            try: cur.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass

def update_withdrawal(withdraw_id, department, purpose, received_by, date_requested, items_list):
    """Edit a Pending withdrawal (v1: header fields + per-line quantities only).

    items_list: [{'product_id':1,'quantity':5,'purpose':'Office use'}, ...] —
    must cover exactly the existing lines (no add/remove in v1). `purpose` is
    the legacy header fallback; each line's own purpose is stored, and the
    header is rewritten to their distinct join. Revalidates qty <= live stock
    and qty >= already-returned via linked returns. Returns (True, withdraw_id)
    or (False, msg). No stock movement — Pending deducts nothing.
    """
    conn=None; cur=None
    try:
        conn=get_db_connection()
        cur=conn.cursor(dictionary=True)
        try:
            cur.execute("SELECT * FROM `withdraw` WHERE withdraw_id=%s FOR UPDATE", (withdraw_id,))
        except Exception:
            cur.execute("SELECT * FROM `withdraw` WHERE withdraw_id=%s", (withdraw_id,))
        header=cur.fetchone()
        if not header:
            return False, "Withdrawal not found."
        if header['status'] != 'Pending':
            return False, f"Only Pending withdrawals can be edited. Current: {header['status']}"
        if not department:
            return False, "Department is required."
        if not items_list:
            return False, "Keep at least one item."
        resolved, header_purpose, purpose_err = _resolve_line_purposes(
            items_list, purpose or header.get('purpose') or "")
        if purpose_err:
            return False, purpose_err
        cur.execute("SELECT product_id FROM `withdraw_items` WHERE withdraw_id=%s", (withdraw_id,))
        existing={int(r['product_id']) for r in (cur.fetchall() or [])}
        if not existing:
            return False, "No items to edit."
        seen=set()
        for it, _line_purpose in resolved:
            try:
                pid=int(it['product_id']); qty=int(it['quantity'])
            except Exception:
                return False, "Invalid item data."
            if pid in seen:
                return False, "Duplicate item in edit."
            seen.add(pid)
            if pid not in existing:
                return False, "Adding or removing items is not supported in edit."
            if qty <= 0:
                return False, "Quantity must be >0."
            cur.execute(f"SELECT product_name, category, {STOCK_COL} AS cur_stock, price, unit, details FROM products WHERE product_id=%s", (pid,))
            prod=cur.fetchone()
            if not prod:
                return False, f"Product ID {pid} not found."
            if (prod.get('category') or '') == 'Equipment':
                return False, f"Equipment cannot be withdrawn ('{prod['product_name']}'). Equipment is used directly from the inventory; if it breaks, file a Return instead."
            if qty > int(prod['cur_stock'] or 0):
                return False, f"Insufficient stock for '{prod['product_name']}': requested {qty} > available {int(prod['cur_stock'] or 0)}."
            cur.execute("""
                SELECT COALESCE(SUM(ri.returned_quantity),0) AS already_ret
                FROM return_items ri
                JOIN `return` r ON r.return_id = ri.return_id
                WHERE r.withdraw_id = %s AND ri.product_id = %s AND r.status IN ('Pending','Approved')
            """, (withdraw_id, pid))
            already=int((cur.fetchone() or {}).get('already_ret') or 0)
            if qty < already:
                return False, f"Cannot lower '{prod['product_name']}' below already-returned {already}."
        if seen != existing:
            return False, "Adding or removing items is not supported in edit."
        if not date_requested:
            date_requested = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        elif len(str(date_requested))==10:
            date_requested = str(date_requested) + " 00:00:00"
        cur.execute("""
            UPDATE `withdraw` SET department=%s, purpose=%s, received_by=%s, date_requested=%s
            WHERE withdraw_id=%s
        """, (department, header_purpose, received_by or "", date_requested, withdraw_id))
        cur.execute("DELETE FROM `withdraw_items` WHERE withdraw_id=%s", (withdraw_id,))
        use_details = _withdraw_items_has_details(cur)
        use_purpose = _withdraw_items_has_purpose(cur)
        for it, line_purpose in resolved:
            pid=int(it['product_id']); qty=int(it['quantity'])
            cur.execute("SELECT product_name, unit, price, details FROM products WHERE product_id=%s", (pid,))
            prod=cur.fetchone()
            iname=prod['product_name']
            unit=prod['unit'] or 'pcs'
            specs=(prod.get('details') or '')
            price=float(prod['price'] or 0)
            total=qty*price
            if use_details and use_purpose:
                cur.execute("""
                    INSERT INTO `withdraw_items` (withdraw_id, product_id, item_name, quantity, unit, unit_price, total_price, details, purpose)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """, (withdraw_id, pid, iname, qty, unit, price, total, specs or None, line_purpose))
            elif use_details:
                cur.execute("""
                    INSERT INTO `withdraw_items` (withdraw_id, product_id, item_name, quantity, unit, unit_price, total_price, details)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                """, (withdraw_id, pid, iname, qty, unit, price, total, specs or None))
            elif use_purpose:
                cur.execute("""
                    INSERT INTO `withdraw_items` (withdraw_id, product_id, item_name, quantity, unit, unit_price, total_price, purpose)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                """, (withdraw_id, pid, iname, qty, unit, price, total, line_purpose))
            else:
                cur.execute("""
                    INSERT INTO `withdraw_items` (withdraw_id, product_id, item_name, quantity, unit, unit_price, total_price)
                    VALUES (%s,%s,%s,%s,%s,%s,%s)
                """, (withdraw_id, pid, iname, qty, unit, price, total))
        conn.commit()
        return True, withdraw_id
    except Exception as e:
        if conn:
            try: conn.rollback()
            except Exception: pass
        print(f"[update_withdrawal] {e}")
        return False, str(e)
    finally:
        if cur:
            try: cur.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


def delete_withdrawal(withdraw_id):
    """Deletes a Pending withdrawal and its request lines in one transaction.

    Guards (no writes on abort — issued stock stays immutable):
    1. Record must exist and still be Pending (nothing deducted yet).
    2. No `return` slips reference it.
    `withdraw_items` rows cascade on the parent delete. Stock untouched.
    Returns (ok, code, info) mirroring delete_purchase_request().
    """
    conn = None
    cur = None
    try:
        try:
            wid = int(withdraw_id)
        except (TypeError, ValueError):
            return False, "error", "Invalid withdrawal reference."
        conn = get_db_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT ris_number, status FROM `withdraw` WHERE withdraw_id = %s", (wid,))
        row = cur.fetchone()
        if not row:
            return False, "not_found", "Withdrawal not found — nothing was deleted."
        label = str(row.get("ris_number") or ("WD-%03d" % wid))
        if str(row.get("status") or "") != "Pending":
            return False, "not_pending", (
                "Action Denied: only Pending withdrawals can be deleted — "
                "issued stock is immutable history.")
        cur.execute("SELECT 1 FROM `return` WHERE withdraw_id = %s LIMIT 1", (wid,))
        if cur.fetchone():
            return False, "has_children", {"label": label, "scope": "Return slips"}
        cur.execute("DELETE FROM `withdraw` WHERE withdraw_id = %s", (wid,))
        conn.commit()
        if cur.rowcount > 0:
            return True, "deleted", f"Withdrawal {label} deleted permanently."
        return False, "not_found", "Withdrawal not found — nothing was deleted."
    except Exception as e:
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
        print(f"[delete_withdrawal] {e}")
        return False, "error", str(e)
    finally:
        if cur:
            try:
                cur.close()
            except Exception:
                pass
        if conn:
            try:
                conn.close()
            except Exception:
                pass
