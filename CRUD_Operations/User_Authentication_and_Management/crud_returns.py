"""crud_returns.py — Return Slip data layer.

WHAT THIS FILE DOES
    Everything behind the Return screen. A return slip records EQUIPMENT
    coming back to the supply office. Equipment is never withdrawn — after a
    delivery is accepted on an IAR the unit is used directly, and when it
    breaks it is returned here. A return therefore points at the INVENTORY
    (a catalog product), not at a RIS.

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
    6. approve_return ............... every line deducts inventory
    7. reject_return ................ Pending -> Rejected
    8. update_return ................ edit a Pending slip (qty/condition/reason)
    9. delete_return ................ delete a Pending slip only

THE STOCK RULE (the one thing to understand here)
    Every slip starts Pending — nothing is auto-approved.
    On Admin approval EVERY line deducts, whatever its condition:
      current_stock -= qty, stock_movements row with
      reference_type='Return-WriteOff' and quantity_change = -qty (negative).
    The equipment physically left the supply office, so the ledger must lose
    it. Serviceable / Unserviceable is a descriptive label only — it no
    longer changes the maths.
    Approval re-checks stock under a row lock and refuses the whole approval
    when a product no longer has enough on hand.

THE REASON RULE
    `return_items.reason` is required on every line and doubles as the note
    for that item. `return.reason` is kept warm as the DISTINCT line reasons
    joined " | " for search / Reports / CSV only; the screens show the line
    reasons.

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
    * A return can never exceed current stock MINUS what other Pending
      slips already claim for that product (own lines excluded when editing),
      so two waiting slips cannot promise the same unit.
    * quantity_change is NEGATIVE (-qty) for 'Return-WriteOff'. The stock
      flow chart and the ledger read the sign. The Inventory "Returned"
      numbers count approved return DOCUMENTS, not movement sums, so a
      write-off can never appear as a restock.
    * `return` is a reserved word — always backtick it.
    * No DDL here except ensure_return_item_reason_column(); tables are
      `return` and `return_items`.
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


def _return_items_has_reason(cur):
    """True when `return_items.reason` exists (installed at startup by
    ensure_return_item_reason_column)."""
    try:
        cur.execute("SELECT COUNT(*) AS c FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'return_items' AND COLUMN_NAME = 'reason'")
        row = cur.fetchone()
        return bool((row.get('c') if isinstance(row, dict) else row[0]) if row else False)
    except Exception:
        return False


def ensure_return_item_reason_column():
    """Idempotent install of per-line return reasons.

    Adds `return_items.reason VARCHAR(255) NOT NULL DEFAULT ''`, then backfills
    existing lines from the slip header so old slips still show a reason.
    Safe to call on every startup.
    """
    conn = None
    cur = None
    try:
        conn = get_db_connection()
        cur = conn.cursor(dictionary=True)
        if not _return_items_has_reason(cur):
            cur.execute("ALTER TABLE return_items ADD COLUMN reason VARCHAR(255) NOT NULL DEFAULT ''")
            conn.commit()
            print("[db] return_items.reason column installed")
        cur.execute("""
            UPDATE return_items ri
            JOIN `return` r ON r.return_id = ri.return_id
            SET ri.reason = r.reason
            WHERE (ri.reason IS NULL OR ri.reason = '') AND r.reason IS NOT NULL AND r.reason <> ''
        """)
        if cur.rowcount:
            conn.commit()
            print(f"[db] return_items.reason backfilled on {cur.rowcount} line(s)")
        return True
    except Exception as e:
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
        print(f"[ensure_return_item_reason_column] {e}")
        return False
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
    items_list: [{'product_id':1,'returned_quantity':2,
                  'condition_status':'Serviceable','reason':'Screen cracked'}, ...]
    A slip points at the INVENTORY directly: only Equipment can be returned,
    every line needs its own reason (it doubles as the note), and a quantity
    is capped by current stock minus what other Pending slips already claim
    for that product. `withdraw_id` is accepted for signature compatibility
    and always stored NULL. Every slip is saved Pending — an Admin approval
    is what deducts stock.
    """
    conn=None; cur=None
    try:
        conn=get_db_connection()
        cur=conn.cursor(dictionary=True)
        if not return_number or not department:
            return False, "Return Slip Number and Department are required."
        if not items_list:
            return False, "Add at least one item."
        cur.execute("SELECT return_id FROM `return` WHERE return_number=%s", (return_number,))
        if cur.fetchone():
            return False, f"Return Number '{return_number}' already exists."
        claims = {}
        line_reasons = []
        line_payload = []
        for it in items_list:
            try:
                pid=int(it['product_id']); qty=int(it['returned_quantity']); cond=it.get('condition_status','Serviceable')
            except Exception:
                return False, "Invalid item data."
            line_reason = str(it.get('reason') or '').strip()
            if not line_reason:
                return False, "A reason is required for every returned item."
            if len(line_reason) > 255:
                return False, "Each item reason must be 255 characters or fewer."
            if qty<=0:
                return False, "Returned quantity must be >0."
            if cond not in ('Serviceable','Unserviceable'):
                return False, "Invalid condition."
            cur.execute("SELECT product_name, category, COALESCE(current_stock, quantity, 0) AS cur_stock FROM products WHERE product_id=%s", (pid,))
            prod = cur.fetchone()
            if not prod:
                return False, f"Product {pid} not found."
            if (prod.get('category') or '') != 'Equipment':
                return False, f"Only Equipment can be returned ('{prod['product_name']}' is not Equipment)."
            claims[pid] = claims.get(pid, 0) + qty
            if line_reason not in line_reasons:
                line_reasons.append(line_reason)
            line_payload.append((pid, qty, cond, line_reason))
        # Two Pending slips must never promise the same unit, so the cap is
        # stock minus every other Pending slip's claim — summed over all lines
        # that name the same product.
        for pid, qty in claims.items():
            cur.execute("SELECT product_name, COALESCE(current_stock, quantity, 0) AS cur_stock FROM products WHERE product_id=%s", (pid,))
            prod = cur.fetchone()
            cur_stock = int(prod['cur_stock'] or 0)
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
        # The header keeps every distinct line reason (search / Reports / CSV);
        # the screens read the per-line reason.
        header_reason = " | ".join(line_reasons)
        cur.execute("""
            INSERT INTO `return` (return_number, withdraw_id, user_id, department, reason, status, date_returned)
            VALUES (%s,NULL,%s,%s,%s,'Pending',%s)
        """, (return_number, user_id, department, header_reason, date_returned))
        rid=cur.lastrowid
        use_details = _return_items_has_details(cur)
        use_reason = _return_items_has_reason(cur)
        for pid, qty, cond, line_reason in line_payload:
            cur.execute("SELECT product_name, unit, price, details FROM products WHERE product_id=%s", (pid,))
            prod=cur.fetchone()
            iname=prod['product_name']; unit=prod['unit'] or 'pcs'; price=float(prod['price'] or 0)
            total=qty*price
            cols = ["return_id","product_id","item_name","returned_quantity","condition_status",
                    "unit","unit_price","total_price"]
            vals = [rid, pid, iname, qty, cond, unit, price, total]
            if use_details:
                cols.append("details"); vals.append((prod.get('details') or None))
            if use_reason:
                cols.append("reason"); vals.append(line_reason)
            cur.execute(
                f"INSERT INTO return_items ({', '.join(cols)}) VALUES ({', '.join(['%s']*len(cols))})",
                tuple(vals))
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
                   (SELECT GROUP_CONCAT(DISTINCT ri.item_name SEPARATOR ', ') FROM return_items ri WHERE ri.return_id=r.return_id) AS items_summary,
                   (SELECT GROUP_CONCAT(CONCAT(ri.item_name, ': ', ri.reason) SEPARATOR ' | ')
                      FROM return_items ri
                     WHERE ri.return_id=r.return_id AND ri.reason <> '') AS reason_notes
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
                OR EXISTS (SELECT 1 FROM return_items ri3 WHERE ri3.return_id=r.return_id AND ri3.reason LIKE %s)
            )"""
            params.extend([pat]*8)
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
    """Approve a Pending return and deduct its equipment from inventory.

    EVERY line deducts, whatever its condition: `current_stock -= qty` plus
    ONE stock_movements row per product with reference_type='Return-WriteOff'
    and quantity_change = -qty (negative). Serviceable / Unserviceable is a
    descriptive label only — it no longer changes the maths. Stock is
    re-checked under a row lock and the whole approval is refused when a
    product no longer has enough on hand.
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
        # Aggregate per product so one product on two lines deducts once, in
        # one movement, and validate ALL of it before touching any stock.
        deduct = {}
        for it in items:
            pid=int(it['product_id'])
            deduct[pid] = deduct.get(pid, 0) + int(it['returned_quantity'])
        for pid, qty in deduct.items():
            cur.execute(f"SELECT product_name, COALESCE({STOCK_COL},0) AS cur_stock FROM products WHERE product_id=%s FOR UPDATE", (pid,))
            prod = cur.fetchone()
            if not prod:
                return False, f"Product {pid} not found."
            on_hand = int(prod['cur_stock'] or 0)
            if qty > on_hand:
                return False, (f"Insufficient stock for '{prod['product_name']}': this slip returns "
                               f"{qty} but only {on_hand} is in inventory. Reject or edit the slip first.")
        for pid, qty in deduct.items():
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
        total = sum(deduct.values())
        return True, f"Return {header['return_number']} approved. {total} unit(s) removed from inventory."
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
    """Edit a Pending return (header fields + per-line qty / condition / reason).

    items_list: [{'product_id':1,'returned_quantity':2,
                  'condition_status':'Serviceable','reason':'Screen cracked'}, ...]
    Must cover exactly the existing lines (no add/remove in v1). Every line
    needs its own reason (it doubles as the note) and the header `reason`
    column is rewritten as the DISTINCT line reasons joined " | ", so the
    search feed and the Reports register still match what the slip says. The
    quantity cap is current stock minus the OTHER Pending direct slips'
    claims for that product (this slip's own claim is excluded, because its
    lines are being replaced) — and every slip is Equipment only, like
    create_return. `reason` is accepted for signature compatibility and is
    never required. Returns (True, return_id) or (False, msg).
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
        if not department:
            return False, "Department is required."
        if not items_list:
            return False, "Keep at least one item."
        cur.execute("SELECT product_id FROM return_items WHERE return_id=%s", (return_id,))
        existing={int(r['product_id']) for r in (cur.fetchall() or [])}
        if not existing:
            return False, "No items to edit."
        seen=set()
        line_reasons=[]
        line_payload=[]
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
            line_reason = str(it.get('reason') or '').strip()
            if not line_reason:
                return False, "A reason is required for every returned item."
            if len(line_reason) > 255:
                return False, "Each item reason must be 255 characters or fewer."
            if qty <= 0:
                return False, "Returned quantity must be >0."
            if cond not in ('Serviceable','Unserviceable'):
                return False, "Invalid condition."
            cur.execute("SELECT product_name, category, COALESCE(current_stock, quantity, 0) AS cur_stock FROM products WHERE product_id=%s", (pid,))
            prod = cur.fetchone()
            if not prod:
                return False, f"Product {pid} not found."
            if (prod.get('category') or '') != 'Equipment':
                return False, f"Only Equipment can be returned ('{prod['product_name']}' is not Equipment)."
            cur_stock = int(prod['cur_stock'] or 0)
            # Cap: stock minus OTHER Pending direct slips' claims (this
            # record's own lines are being replaced, so exclude it).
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
            if line_reason not in line_reasons:
                line_reasons.append(line_reason)
            line_payload.append((pid, qty, cond, line_reason))
        if seen != existing:
            return False, "Adding or removing items is not supported in edit."
        if not date_returned:
            date_returned=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        elif len(str(date_returned))==10:
            date_returned=str(date_returned)+" 00:00:00"
        header_reason = " | ".join(line_reasons)
        cur.execute("""
            UPDATE `return` SET department=%s, reason=%s, date_returned=%s WHERE return_id=%s
        """, (department, header_reason, date_returned, return_id))
        cur.execute("DELETE FROM return_items WHERE return_id=%s", (return_id,))
        use_details = _return_items_has_details(cur)
        use_reason = _return_items_has_reason(cur)
        for pid, qty, cond, line_reason in line_payload:
            cur.execute("SELECT product_name, unit, price, details FROM products WHERE product_id=%s", (pid,))
            prod=cur.fetchone()
            iname=prod['product_name']; unit=prod['unit'] or 'pcs'; price=float(prod['price'] or 0)
            total=qty*price
            cols = ["return_id","product_id","item_name","returned_quantity","condition_status",
                    "unit","unit_price","total_price"]
            vals = [return_id, pid, iname, qty, cond, unit, price, total]
            if use_details:
                cols.append("details"); vals.append((prod.get('details') or None))
            if use_reason:
                cols.append("reason"); vals.append(line_reason)
            cur.execute(
                f"INSERT INTO return_items ({', '.join(cols)}) VALUES ({', '.join(['%s']*len(cols))})",
                tuple(vals))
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
