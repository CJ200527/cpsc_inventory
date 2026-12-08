"""crud_returns.py — Return Slip data layer.

WHAT THIS FILE DOES
    Everything behind the Return screen. A return slip records EQUIPMENT
    coming back to the supply office. Equipment is never withdrawn — after a
    delivery is accepted on an IAR the unit is used directly, and when it
    breaks it is returned here. A return therefore points at the INVENTORY
    (a catalog product), not at a RIS. The condition of each line decides
    what happens to stock on Admin approval.

WHO CALLS IT
    App.py: /returns, /admin/returns and /staff/returns (list), /returns/create,
    /returns/update/<id>, /returns/approve/<id>, /returns/reject/<id>,
    /returns/delete/<id>, plus crud_reports.py.

FUNCTION MAP
    1. generate_return_number ....... next RET-YYYY-MM-DD-NNN (daily sequence)
    2. get_return_products .......... Equipment picker for a return
    3. create_return ................ record a return (always Pending)
    4. get_all_returns .............. list screen
    5. get_return_details ........... one slip header + lines (view modal/print)
    6. approve_return ............... Serviceable: no change. Broken: deduct.
    7. reject_return ................ Pending -> Rejected
    8. update_return ................ edit a Pending slip (qty/condition only)
    9. delete_return ................ delete a Pending slip only

THE CONDITION RULE (the one thing to understand here)
    Every slip starts Pending — nothing is auto-approved any more.
    On Admin approval:
      Serviceable   -> NO stock change. The unit is repaired / kept in the
                       supply office, so inventory is untouched.
      Unserviceable -> the broken unit leaves the inventory:
                       current_stock -= qty, stock_movements row with
                       reference_type='Return-WriteOff' and
                       quantity_change = -qty (negative).
    Approval re-checks stock under a row lock and refuses the whole approval
    when a product no longer has enough on hand.
    LEGACY: a slip linked to a RIS (withdraw_id IS NOT NULL) is historical
    data from the old Tools flow. It keeps the old restock rule (+qty on
    approval) so those records stay honest. Only the direct path (no
    withdraw_id) follows the Equipment write-off rule above.

CHANGE HERE (values you are most likely to want to change)
    * STOCK_COL ...................... the products column that holds stock.
    * Return number shape ............ generate_return_number(), "RET-%Y-%m-%d".
    * The returnable category ........ 'Equipment' in get_return_products()
                                        and in create_return().
    * The condition labels ........... ('Serviceable','Unserviceable') in
                                        create_return / update_return.

WATCH OUT
    * Only Pending slips can be edited, rejected or deleted. An approved slip
      has already moved stock, so it is immutable history.
    * A direct return can never exceed current stock MINUS what other Pending
      direct slips already claim (own lines excluded when editing), so two
      waiting slips cannot promise the same unit.
    * quantity_change is NEGATIVE (-qty) for 'Return-WriteOff'. The stock
      flow chart and the ledger read the sign. The Inventory "Returned"
      numbers count approved return DOCUMENTS, not movement sums, so a
      write-off can never appear as a restock.
    * No DDL here: tables are `return` and `return_items`.
"""

from core.db import get_db_connection
from datetime import datetime

# CHANGE HERE: the products column that stores stock for this module.
STOCK_COL = "current_stock"


def _return_items_has_details(cur):
    """True when `return_items.details` exists (legacy DBs may lack it —
    run the ALTER in that case; callers degrade gracefully meanwhile)."""
    try:
        cur.execute("SELECT COUNT(*) AS c FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'return_items' AND COLUMN_NAME = 'details'")
        row = cur.fetchone()
        return bool((row.get('c') if isinstance(row, dict) else row[0]) if row else False)
    except Exception:
        return False


def generate_return_number():
    """Generates the next daily return number like RET-2026-09-08-001
    (display hint; DB enforces uniqueness). Sequence resets each day."""
    conn = None
    cur = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        # CHANGE HERE: the return number shape. Sequence restarts each day.
        prefix = datetime.now().strftime("RET-%Y-%m-%d")
        cur.execute("SELECT COUNT(*) FROM `return` WHERE return_number LIKE %s;", (prefix + "-%",))
        count = cur.fetchone()[0] + 1
        return f"{prefix}-{count:03d}"
    except Exception as err:
        print(f"[generate_return_number] DB error: {err}")
        return f"{datetime.now().strftime('RET-%Y-%m-%d')}-001"
    finally:
        if cur:
            try: cur.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


def get_return_products():
    """Equipment for the return picker: in inventory, still in stock.

    CHANGE HERE: the category rule. Equipment is the only returnable
    category — it is not withdrawable, so a broken unit comes straight back
    to the supply office. Consumables are used up and Tools are gone.
    Mirrors the inventory gate: a product must have been RECEIVED through an
    IAR (a positive 'IAR' movement) before it can be returned, and it must
    have stock left after every OTHER Pending direct return's claim.

    Each row exposes `pending_qty` (already claimed by Pending slips) and
    `max_returnable` (current stock minus those claims), which the form uses
    as the row's quantity cap.
    """
    conn=None; cur=None
    try:
        conn=get_db_connection()
        cur=conn.cursor(dictionary=True)
        cur.execute("""
            SELECT p.product_id, p.product_name, p.category, p.details, p.unit, p.size, p.price,
                   COALESCE(p.current_stock, p.quantity,0) AS current_stock,
                   COALESCE((
                       SELECT SUM(ri.returned_quantity)
                       FROM return_items ri
                       JOIN `return` r ON r.return_id = ri.return_id
                       WHERE r.withdraw_id IS NULL AND r.status = 'Pending'
                         AND ri.product_id = p.product_id
                   ), 0) AS pending_qty
            FROM products p
            WHERE p.is_active = 1
              AND p.category = 'Equipment'
              AND EXISTS (
                  SELECT 1 FROM stock_movements sm
                  WHERE sm.product_id = p.product_id
                    AND sm.reference_type = 'IAR' AND sm.quantity_change > 0
              )
            ORDER BY p.product_name ASC
        """)
        rows = cur.fetchall() or []
        out = []
        for r in rows:
            stock = int(r.get('current_stock') or 0)
            pend = int(r.get('pending_qty') or 0)
            available = stock - pend
            if available <= 0:
                continue
            r['pending_qty'] = pend
            r['max_returnable'] = available
            out.append(r)
        return out
    except Exception as e:
        print(f"[get_return_products] {e}")
        return []
    finally:
        if cur:
            try: cur.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


def create_return(user_id, return_number, withdraw_id, department, reason, date_returned, items_list):
    """
    items_list: [{'product_id':1,'returned_quantity':2,'condition_status':'Serviceable'}, ...]
    withdraw_id: legacy reference to an Approved `withdraw` row. New slips
    are DIRECT (None) and only Equipment can be returned; a direct quantity
    is capped by current stock minus what other Pending direct slips claim.
    Every slip is saved Pending — an Admin approval is what moves stock.
    """
    conn=None; cur=None
    try:
        conn=get_db_connection()
        cur=conn.cursor(dictionary=True)
        if not return_number or not department or not reason:
            return False, "Return Slip Number, Department and Reason are required."
        if not items_list:
            return False, "Add at least one item."
        cur.execute("SELECT return_id FROM `return` WHERE return_number=%s", (return_number,))
        if cur.fetchone():
            return False, f"Return Number '{return_number}' already exists."
        # Legacy RIS link (historical data only) — must reference an Approved
        # withdraw, and keeps the old issued-minus-returned cap.
        wid = None
        if withdraw_id:
            try:
                wid=int(withdraw_id)
                cur.execute("SELECT withdraw_id FROM `withdraw` WHERE withdraw_id=%s AND status='Approved'", (wid,))
                if not cur.fetchone():
                    return False, "Referenced RIS must be Approved."
            except Exception:
                return False, "Invalid RIS reference."
        else:
            wid=None
        for it in items_list:
            try:
                pid=int(it['product_id']); qty=int(it['returned_quantity']); cond=it.get('condition_status','Serviceable')
            except Exception:
                return False, "Invalid item data."
            if qty<=0:
                return False, "Returned quantity must be >0."
            if cond not in ('Serviceable','Unserviceable'):
                return False, "Invalid condition."
            cur.execute("SELECT product_name, category, COALESCE(current_stock, quantity, 0) AS cur_stock FROM products WHERE product_id=%s", (pid,))
            prod = cur.fetchone()
            if not prod:
                return False, f"Product {pid} not found."
            cur_stock = int(prod['cur_stock'] or 0)
            if wid:
                cur.execute("SELECT quantity AS issued_quantity FROM withdraw_items WHERE withdraw_id=%s AND product_id=%s LIMIT 1", (wid, pid))
                wi = cur.fetchone()
                issued = int(wi['issued_quantity'] or 0) if wi else 0
                cur.execute("""
                    SELECT COALESCE(SUM(ri.returned_quantity),0) AS already_ret
                    FROM return_items ri
                    JOIN `return` r ON r.return_id = ri.return_id
                    WHERE r.withdraw_id = %s AND ri.product_id = %s AND r.status IN ('Pending','Approved')
                """, (wid, pid))
                already = int(cur.fetchone()['already_ret'] or 0)
                max_ret = issued - already
                if qty > max_ret:
                    return False, f"Insufficient returnable qty for '{prod['product_name']}': issued {issued}, already returned {already}, trying to return {qty}."
            else:
                if (prod.get('category') or '') != 'Equipment':
                    return False, f"Only Equipment can be returned ('{prod['product_name']}' is not Equipment)."
                # Two Pending slips must never promise the same unit, so the
                # cap is stock minus every other Pending direct slip's claim.
                cur.execute("""
                    SELECT COALESCE(SUM(ri.returned_quantity),0) AS pending_ret
                    FROM return_items ri
                    JOIN `return` r ON r.return_id = ri.return_id
                    WHERE r.withdraw_id IS NULL AND r.status='Pending'
                      AND ri.product_id = %s
                """, (pid,))
                pending = int(cur.fetchone()['pending_ret'] or 0)
                available = cur_stock - pending
                if qty > available:
                    return False, f"Insufficient stock for '{prod['product_name']}': trying to return {qty} but only {available} available in inventory."
        if not date_returned:
            date_returned=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        elif len(date_returned)==10:
            date_returned+=" 00:00:00"
        cur.execute("""
            INSERT INTO `return` (return_number, withdraw_id, user_id, department, reason, status, date_returned)
            VALUES (%s,%s,%s,%s,%s,'Pending',%s)
        """, (return_number, wid, user_id, department, reason, date_returned))
        rid=cur.lastrowid
        # Insert items into return_items (spec snapshot into details:
        # linked withdraw row first, else live catalog)
        use_details = _return_items_has_details(cur)
        for it in items_list:
            pid=int(it['product_id']); qty=int(it['returned_quantity']); cond=it.get('condition_status','Serviceable')
            cur.execute("SELECT product_name, unit, price, details FROM products WHERE product_id=%s", (pid,))
            prod=cur.fetchone()
            iname=prod['product_name']; unit=prod['unit'] or 'pcs'; price=float(prod['price'] or 0)
            total=qty*price
            specs = ''
            if use_details:
                if wid:
                    try:
                        cur.execute("SELECT details FROM withdraw_items WHERE withdraw_id=%s AND product_id=%s LIMIT 1", (wid, pid))
                        wrow = cur.fetchone()
                        specs = (wrow.get('details') or '') if wrow else ''
                    except Exception:
                        specs = ''
                if not specs:
                    specs = (prod.get('details') or '')
            if use_details:
                cur.execute("""
                    INSERT INTO return_items (return_id, product_id, item_name, returned_quantity, condition_status, unit, unit_price, total_price, details)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """, (rid, pid, iname, qty, cond, unit, price, total, specs or None))
            else:
                cur.execute("""
                    INSERT INTO return_items (return_id, product_id, item_name, returned_quantity, condition_status, unit, unit_price, total_price)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                """, (rid, pid, iname, qty, cond, unit, price, total))
        conn.commit()
        return True, rid
    except Exception as e:
        if conn:
            try: conn.rollback()
            except Exception: pass
        print(f"[create_return] {e}")
        return False, str(e)
    finally:
        if cur:
            try: cur.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


def get_all_returns(search_query="", status_filter="All", user_id=None,
                    date_from="", date_to=""):
    """Records from `return` + `return_items`.

    Each row carries `items_summary` (distinct item names, comma-joined) for
    the list's Item(s) column, and the search matches item names too.

    date_from/date_to (YYYY-MM-DD) narrow on DATE(date_returned); both bounds
    are required for a range and are supplied by the Reports registers.
    """
    conn=None; cur=None
    try:
        conn=get_db_connection()
        cur=conn.cursor(dictionary=True)
        sql="""
            SELECT r.return_id, r.return_number, r.withdraw_id, r.department, r.reason, r.status, r.approved_by, r.date_returned,
                   u.Firstname, u.Lastname, u.username,
                   au.Firstname AS approver_first, au.Lastname AS approver_last,
                   w.ris_number,
                   (SELECT COALESCE(SUM(ri.returned_quantity),0) FROM return_items ri WHERE ri.return_id=r.return_id) AS total_qty,
                   (SELECT COALESCE(SUM(ri.total_price),0) FROM return_items ri WHERE ri.return_id=r.return_id) AS total_amount,
                   (SELECT GROUP_CONCAT(DISTINCT ri.condition_status SEPARATOR '/') FROM return_items ri WHERE ri.return_id=r.return_id) AS conditions,
                   (SELECT GROUP_CONCAT(DISTINCT ri.item_name SEPARATOR ', ') FROM return_items ri WHERE ri.return_id=r.return_id) AS items_summary
            FROM `return` r
            JOIN users u ON r.user_id = u.id
            LEFT JOIN users au ON r.approved_by = au.id
            LEFT JOIN `withdraw` w ON r.withdraw_id = w.withdraw_id
            WHERE 1=1
        """
        params=[]
        if user_id:
            sql+=" AND r.user_id=%s"
            params.append(user_id)
        if status_filter!="All":
            sql+=" AND r.status=%s"
            params.append(status_filter)
        if search_query:
            pat=f"%{search_query}%"
            sql+=""" AND (
                r.return_number LIKE %s OR w.ris_number LIKE %s OR r.department LIKE %s OR r.reason LIKE %s
                OR u.Firstname LIKE %s OR u.Lastname LIKE %s
                OR EXISTS (SELECT 1 FROM return_items ri2 WHERE ri2.return_id=r.return_id AND ri2.item_name LIKE %s)
            )"""
            params.extend([pat]*7)
        if date_from and date_to:
            sql+=" AND DATE(r.date_returned) BETWEEN %s AND %s"
            params.extend([date_from, date_to])
        sql+=" ORDER BY r.return_id DESC"
        cur.execute(sql, tuple(params))
        return cur.fetchall()
    except Exception as e:
        print(f"[get_all_returns] {e}")
        return []
    finally:
        if cur:
            try: cur.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


def get_return_details(return_id):
    """One return slip for the view modal / print: (header, [lines]).

    Returns (None, []) when the id is unknown or the read fails.
    """
    conn=None; cur=None
    try:
        conn=get_db_connection()
        cur=conn.cursor(dictionary=True)
        cur.execute("""
            SELECT r.*, u.Firstname, u.Lastname, u.username,
                   au.Firstname AS approver_first, au.Lastname AS approver_last,
                   w.ris_number, w.department AS w_department
            FROM `return` r
            JOIN users u ON r.user_id = u.id
            LEFT JOIN users au ON r.approved_by = au.id
            LEFT JOIN `withdraw` w ON r.withdraw_id = w.withdraw_id
            WHERE r.return_id=%s
        """, (return_id,))
        header=cur.fetchone()
        if not header:
            return None, []
        det_select = "ri.details AS return_details, " if _return_items_has_details(cur) else "NULL AS return_details, "
        cur.execute(f"""
            SELECT ri.*, {det_select} p.product_name, p.category, p.details, p.size, p.unit AS p_unit, p.price AS p_price,
                   COALESCE(p.current_stock, p.quantity,0) AS cur_stock
            FROM return_items ri
            LEFT JOIN products p ON ri.product_id = p.product_id
            WHERE ri.return_id=%s
        """, (return_id,))
        items=cur.fetchall()
        return header, items
    except Exception as e:
        print(f"[get_return_details] {e}")
        return None, []
    finally:
        if cur:
            try: cur.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


def approve_return(return_id, admin_user_id):
    """Approve a Pending return. What stock does depends on the slip.

    Direct slip (withdraw_id IS NULL — every new slip):
      Serviceable   -> no stock change (the unit stays usable).
      Unserviceable -> current_stock -= qty and a NEGATIVE movement
                       ('Return-WriteOff') so the broken unit leaves the
                       inventory. Stock is re-checked under a row lock and
                       the whole approval is refused when insufficient.
    Legacy RIS-linked slip: the old restock (+qty, 'Return' /
    'Return-Unserviceable') so historical records stay honest.
    """
    conn=None; cur=None
    try:
        conn=get_db_connection()
        cur=conn.cursor(dictionary=True)
        try:
            cur.execute("SELECT * FROM `return` WHERE return_id=%s FOR UPDATE", (return_id,))
        except Exception:
            cur.execute("SELECT * FROM `return` WHERE return_id=%s", (return_id,))
        header=cur.fetchone()
        if not header:
            return False, "Return not found."
        if header['status'] != 'Pending':
            return False, f"Only Pending can be approved. Current: {header['status']}"
        cur.execute("SELECT * FROM return_items WHERE return_id=%s", (return_id,))
        items=cur.fetchall()
        if not items:
            return False, "No items."
        if header.get('withdraw_id'):
            # LEGACY restock path (pre-Equipment RIS-linked slips).
            for it in items:
                pid=int(it['product_id']); qty=int(it['returned_quantity']); cond=it['condition_status']
                cur.execute(f"UPDATE products SET {STOCK_COL} = {STOCK_COL} + %s WHERE product_id=%s", (qty, pid))
                try:
                    cur.execute("UPDATE products SET quantity = current_stock WHERE product_id=%s", (pid,))
                except Exception: pass
                cur.execute(f"SELECT COALESCE({STOCK_COL},0) AS bal FROM products WHERE product_id=%s", (pid,))
                bal=int(cur.fetchone()['bal'] or 0)
                ref_type = 'Return' if cond == 'Serviceable' else 'Return-Unserviceable'
                cur.execute("""
                    INSERT INTO stock_movements (product_id, reference_type, reference_id, quantity_change, balance_after, user_id)
                    VALUES (%s,%s,%s,%s,%s,%s)
                """, (pid, ref_type, return_id, qty, bal, admin_user_id))
            cur.execute("UPDATE `return` SET status='Approved', approved_by=%s WHERE return_id=%s AND status='Pending'", (admin_user_id, return_id))
            conn.commit()
            return True, f"Return {header['return_number']} approved. All items restocked."
        # DIRECT slip: validate EVERY broken line against locked stock first,
        # so an approval either deducts all of it or moves nothing.
        broken = {}
        for it in items:
            if it['condition_status'] == 'Unserviceable':
                pid=int(it['product_id'])
                broken[pid] = broken.get(pid, 0) + int(it['returned_quantity'])
        for pid, qty in broken.items():
            cur.execute(f"SELECT product_name, COALESCE({STOCK_COL},0) AS cur_stock FROM products WHERE product_id=%s FOR UPDATE", (pid,))
            prod = cur.fetchone()
            if not prod:
                return False, f"Product {pid} not found."
            on_hand = int(prod['cur_stock'] or 0)
            if qty > on_hand:
                return False, (f"Insufficient stock for '{prod['product_name']}': the slip writes off "
                               f"{qty} but only {on_hand} is in inventory. Reject or edit the slip first.")
        for pid, qty in broken.items():
            cur.execute(f"UPDATE products SET {STOCK_COL} = {STOCK_COL} - %s WHERE product_id=%s", (qty, pid))
            try:
                cur.execute("UPDATE products SET quantity = current_stock WHERE product_id=%s", (pid,))
            except Exception: pass
            cur.execute(f"SELECT COALESCE({STOCK_COL},0) AS bal FROM products WHERE product_id=%s", (pid,))
            bal=int(cur.fetchone()['bal'] or 0)
            cur.execute("""
                INSERT INTO stock_movements (product_id, reference_type, reference_id, quantity_change, balance_after, user_id)
                VALUES (%s,'Return-WriteOff',%s,%s,%s,%s)
            """, (pid, return_id, -qty, bal, admin_user_id))
        cur.execute("UPDATE `return` SET status='Approved', approved_by=%s WHERE return_id=%s AND status='Pending'", (admin_user_id, return_id))
        if cur.rowcount == 0:
            conn.rollback()
            return False, "This return was already processed."
        conn.commit()
        if broken:
            total = sum(broken.values())
            return True, f"Return {header['return_number']} approved. {total} broken unit(s) removed from inventory."
        return True, f"Return {header['return_number']} approved. Serviceable items recorded; inventory unchanged."
    except Exception as e:
        if conn:
            try: conn.rollback()
            except Exception: pass
        print(f"[approve_return] {e}")
        return False, str(e)
    finally:
        if cur:
            try: cur.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


def reject_return(return_id, admin_user_id):
    """Reject a Pending return: status only, stock is never touched."""
    conn=None; cur=None
    try:
        conn=get_db_connection()
        cur=conn.cursor()
        cur.execute("SELECT status FROM `return` WHERE return_id=%s", (return_id,))
        row=cur.fetchone()
        if not row:
            return False, "Not found."
        status=row[0] if isinstance(row, tuple) else row['status']
        if status != 'Pending':
            return False, f"Only Pending can be rejected. Current: {status}"
        cur.execute("UPDATE `return` SET status='Rejected', approved_by=%s WHERE return_id=%s AND status='Pending'", (admin_user_id, return_id))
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


def update_return(return_id, department, reason, date_returned, items_list, user_id=None):
    """Edit a Pending return (v1: header fields + per-line qty/condition only).

    items_list: [{'product_id':1,'returned_quantity':2,'condition_status':'Serviceable'}, ...]
    Must cover exactly the existing lines (no add/remove in v1). The linked
    withdraw_id stays frozen and the slip stays Pending — approval is what
    moves stock. Validation mirrors create_return, except a direct cap
    excludes this very record's own claim. Returns (True, return_id) or
    (False, msg).
    """
    conn=None; cur=None
    try:
        conn=get_db_connection()
        cur=conn.cursor(dictionary=True)
        try:
            cur.execute("SELECT * FROM `return` WHERE return_id=%s FOR UPDATE", (return_id,))
        except Exception:
            cur.execute("SELECT * FROM `return` WHERE return_id=%s", (return_id,))
        header=cur.fetchone()
        if not header:
            return False, "Return not found."
        if header['status'] != 'Pending':
            return False, f"Only Pending returns can be edited. Current: {header['status']}"
        if not department or not reason:
            return False, "Department and Reason are required."
        if not items_list:
            return False, "Keep at least one item."
        wid = header.get('withdraw_id')
        cur.execute("SELECT product_id FROM return_items WHERE return_id=%s", (return_id,))
        existing={int(r['product_id']) for r in (cur.fetchall() or [])}
        if not existing:
            return False, "No items to edit."
        seen=set()
        for it in items_list:
            try:
                pid=int(it['product_id']); qty=int(it['returned_quantity']); cond=it.get('condition_status','Serviceable')
            except Exception:
                return False, "Invalid item data."
            if pid in seen:
                return False, "Duplicate item in edit."
            seen.add(pid)
            if pid not in existing:
                return False, "Adding or removing items is not supported in edit."
            if qty <= 0:
                return False, "Returned quantity must be >0."
            if cond not in ('Serviceable','Unserviceable'):
                return False, "Invalid condition."
            cur.execute("SELECT product_name, COALESCE(current_stock, quantity, 0) AS cur_stock FROM products WHERE product_id=%s", (pid,))
            prod = cur.fetchone()
            if not prod:
                return False, f"Product {pid} not found."
            cur_stock = int(prod['cur_stock'] or 0)
            if wid:
                cur.execute("SELECT quantity AS issued_quantity FROM withdraw_items WHERE withdraw_id=%s AND product_id=%s LIMIT 1", (wid, pid))
                wi = cur.fetchone()
                issued = int((wi or {}).get('issued_quantity') or 0)
                cur.execute("""
                    SELECT COALESCE(SUM(ri.returned_quantity),0) AS already_ret
                    FROM return_items ri
                    JOIN `return` r ON r.return_id = ri.return_id
                    WHERE r.withdraw_id = %s AND ri.product_id = %s AND r.status IN ('Pending','Approved') AND r.return_id != %s
                """, (wid, pid, return_id))
                already = int((cur.fetchone() or {}).get('already_ret') or 0)
                max_ret = issued - already
                if qty > max_ret:
                    return False, f"Insufficient returnable qty for '{prod['product_name']}': issued {issued}, already returned {already}, trying to return {qty}."
            else:
                # Direct cap: stock minus OTHER Pending direct slips' claims
                # (this record's own lines are being replaced, so exclude it).
                cur.execute("""
                    SELECT COALESCE(SUM(ri.returned_quantity),0) AS pending_ret
                    FROM return_items ri
                    JOIN `return` r ON r.return_id = ri.return_id
                    WHERE r.withdraw_id IS NULL AND r.status='Pending'
                      AND ri.product_id = %s AND r.return_id != %s
                """, (pid, return_id))
                pending = int((cur.fetchone() or {}).get('pending_ret') or 0)
                available = cur_stock - pending
                if qty > available:
                    return False, f"Insufficient stock for '{prod['product_name']}': trying to return {qty} but only {available} available in inventory."
        if seen != existing:
            return False, "Adding or removing items is not supported in edit."
        if not date_returned:
            date_returned=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        elif len(str(date_returned))==10:
            date_returned=str(date_returned)+" 00:00:00"
        cur.execute("""
            UPDATE `return` SET department=%s, reason=%s, date_returned=%s WHERE return_id=%s
        """, (department, reason, date_returned, return_id))
        cur.execute("DELETE FROM return_items WHERE return_id=%s", (return_id,))
        use_details = _return_items_has_details(cur)
        for it in items_list:
            pid=int(it['product_id']); qty=int(it['returned_quantity']); cond=it.get('condition_status','Serviceable')
            cur.execute("SELECT product_name, unit, price, details FROM products WHERE product_id=%s", (pid,))
            prod=cur.fetchone()
            iname=prod['product_name']; unit=prod['unit'] or 'pcs'; price=float(prod['price'] or 0)
            total=qty*price
            specs = ''
            if use_details:
                if wid:
                    try:
                        cur.execute("SELECT details FROM withdraw_items WHERE withdraw_id=%s AND product_id=%s LIMIT 1", (wid, pid))
                        wrow = cur.fetchone()
                        specs = (wrow.get('details') or '') if wrow else ''
                    except Exception:
                        specs = ''
                if not specs:
                    specs = (prod.get('details') or '')
            if use_details:
                cur.execute("""
                    INSERT INTO return_items (return_id, product_id, item_name, returned_quantity, condition_status, unit, unit_price, total_price, details)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """, (return_id, pid, iname, qty, cond, unit, price, total, specs or None))
            else:
                cur.execute("""
                    INSERT INTO return_items (return_id, product_id, item_name, returned_quantity, condition_status, unit, unit_price, total_price)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                """, (return_id, pid, iname, qty, cond, unit, price, total))
        conn.commit()
        return True, return_id
    except Exception as e:
        if conn:
            try: conn.rollback()
            except Exception: pass
        print(f"[update_return] {e}")
        return False, str(e)
    finally:
        if cur:
            try: cur.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


def delete_return(return_id):
    """Deletes a Pending return slip and its lines in one transaction.

    Guards (no writes on abort — approved history stays immutable):
    1. Record must exist and still be Pending (no stock moved yet).
    Return slips have no child tables; `return_items` cascade on the parent.
    Returns (ok, code, info) mirroring delete_purchase_request().
    """
    conn = None
    cur = None
    try:
        try:
            rid = int(return_id)
        except (TypeError, ValueError):
            return False, "error", "Invalid return reference."
        conn = get_db_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT return_number, status FROM `return` WHERE return_id = %s", (rid,))
        row = cur.fetchone()
        if not row:
            return False, "not_found", "Return slip not found — nothing was deleted."
        label = str(row.get("return_number") or ("RET-%03d" % rid))
        if str(row.get("status") or "") != "Pending":
            return False, "not_pending", (
                "Action Denied: only Pending returns can be deleted — "
                "processed returns are immutable history.")
        cur.execute("DELETE FROM `return` WHERE return_id = %s", (rid,))
        conn.commit()
        if cur.rowcount > 0:
            return True, "deleted", f"Return {label} deleted permanently."
        return False, "not_found", "Return slip not found — nothing was deleted."
    except Exception as e:
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
        print(f"[delete_return] {e}")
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
