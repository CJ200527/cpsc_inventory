"""crud_delivery_receipt.py — Delivery Receipt (DR) data layer.

WHAT THIS FILE DOES
    Every database read/write behind the Delivery screen — the supply office's
    record of goods handed over. A DR sits BETWEEN an approved PR and its IAR:
        PR (dual-approved) -> DR (supply office hands over) -> IAR (production
        office inspects and accepts).
    A DR never touches stock. Stock is still credited only by IAR approval
    (crud_delivery.approve_delivery).

WHY A SEPARATE FILE FROM crud_delivery.py
    crud_delivery.py implements the IAR. It kept the old "delivery" name from
    before the flow was renamed, so putting DR code there would make the two
    documents share one vocabulary. This file owns `delivery` /
    `delivery_items` and nothing else.

WHO CALLS IT
    App.py routes: /delivery-receipt (list), /delivery-receipt/create, and the
    IAR create form (get_awaiting_iar_deliveries + mark_delivery_receipt_received).

FUNCTION MAP (read in this order)
    1. generate_delivery_number ...... next DR-YYYY-NNN number
    2. get_deliverable_prs_for_dr .... dual-approved PRs still short of DR qty
    3. get_dr_remaining ............... ordered minus everything already delivered
    4. create_delivery_receipt ........ record a hand-over (status Pending)
    4b. update_delivery_receipt ....... correct a Pending DR (PR + number locked)
    5. get_all_delivery_receipts ...... list screen (search/status/date)
    6. get_delivery_receipt_details ... one DR's header + lines (view modal)
    7. get_awaiting_iar_deliveries .... Pending DRs the IAR form can accept
    8. set_delivery_receipt_status .... guarded Pending -> Received / Cancelled
    9. mark_delivery_receipt_received . what the IAR create route calls
   10. delete_delivery_receipt ........ Pending/Cancelled DR with no IAR only

THE CHAIN RULES (most important ideas here)
    * A PR can only be delivered against once it is dual-approved
      (status='Approved' AND po_status='Approved').
    * EVERY IAR is backed by a DR. The production office may accept only part
      of a delivery; the rest is REFUSED and goes back to the delivery queue,
      where the supply office re-delivers it on a NEW DR. There is no
      "accept the remainder without a delivery" path any more.
    * The delivery room of a product is
          room = ordered - accepted - awaiting
      where accepted = what IARs received and awaiting = what sits on live DRs
      that carry no IAR yet. Delivering more than room is refused, and so is
      re-delivering a quantity that is already accepted.
    * Creating a DR changes no stock and no product price. The real invoice
      cost is entered on the IAR; a DR line only snapshots the PR estimate
      (or the supplier's quoted unit price when the form sends one).
    * Status is one-way: Pending -> Received (an IAR accepted it) or
      Pending -> Cancelled. A Received DR is immutable history.

SCHEMA (created by maintenance/ADD_DELIVERY_TABLES.py)
    delivery(delivery_id, pr_id, user_id, delivery_number UNIQUE, supplier_name,
             po_number, po_date, delivery_date, received_by, remarks,
             status ENUM('Pending','Received','Cancelled'), created_at)
    delivery_items(... delivery_id CASCADE, pr_id, pr_item_id, user_id,
             product_id, item_name, category, details, unit, size, price,
             quantity, total_price, fund_source)
    iar.delivery_id -> delivery.delivery_id (nullable; added by
             maintenance/ADD_IAR_DELIVERY_LINK.py)
"""

from datetime import datetime

from core.db import get_db_connection


# Statuses a DR can move to, and the only state each may move FROM.
# Pending carries current-state in the WHERE, so a replayed request that finds
# a Received row changes nothing (rowcount == 0 means "refused").
ALLOWED_TRANSITIONS = {
    "Received": ("Pending",),
    "Cancelled": ("Pending",),
}


# ============================================================
# 1. Numbering — DR-YYYY-NNN, yearly, same shape as IAR-YYYY-NNN
# ============================================================
def generate_delivery_number():
    """Next yearly Delivery Receipt number, e.g. DR-2026-001.

    The sequence restarts each year (MAX suffix within the year + 1); the DB
    has a UNIQUE index on delivery_number as the final guard.
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        prefix = f"DR-{datetime.now().strftime('%Y')}-"
        cursor.execute(
            "SELECT MAX(CAST(SUBSTRING_INDEX(delivery_number, '-', -1) AS UNSIGNED)) "
            "FROM delivery WHERE delivery_number LIKE %s;", (prefix + "%",))
        row = cursor.fetchone()
        try:
            nxt = int((row[0] if row else 0) or 0) + 1
        except Exception:
            nxt = 1
        return f"{prefix}{max(nxt, 1):03d}"
    except Exception as err:
        print(f"[generate_delivery_number] DB error: {err}")
        return f"DR-{datetime.now().strftime('%Y')}-001"
    finally:
        if cursor:
            try: cursor.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


def _normalize_date(value, label, required=False):
    """Validate a staff-typed date (YYYY-MM-DD). Returns (ok, value_or_error).

    Empty is allowed unless `required`. Future dates are rejected: both the
    delivery date and the P.O. date are historical facts.
    """
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            return False, f"{label} is required."
        return True, None
    text = str(value).strip()[:10]
    try:
        datetime.strptime(text, "%Y-%m-%d")
    except Exception:
        return False, f"{label} must be a valid date (YYYY-MM-DD)."
    if text > datetime.now().strftime("%Y-%m-%d"):
        return False, f"{label} cannot be in the future."
    return True, text


def _resolve_line_price(raw, pr_line):
    """Unit price for a DR line: quoted override wins, else the PR estimate."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return round(float(pr_line['price'] or 0), 2)
    price = float(raw)
    if price < 0:
        raise ValueError(f"Unit price cannot be negative for '{pr_line['item_name']}'.")
    return round(price, 2)


# ============================================================
# 2. PRs eligible for a DR — dual-approved, with delivery room left
# ============================================================
def get_deliverable_prs_for_dr(search_query=""):
    """Dual-approved PRs that still have room to deliver.

    Room is per product: `ordered - accepted - awaiting`. Accepted is what
    IARs already received; awaiting is what sits on live DRs that carry no
    IAR yet. So a fully delivered-and-pending PR drops out (nothing may be
    delivered twice), while a PR whose IAR REFUSED part of a delivery comes
    back here — that refused share is re-delivered on a NEW DR.

    A PR with a delivery STILL WAITING FOR ACCEPTANCE is not offered either:
    one delivery is inspected before the next is recorded, otherwise several
    pending receipts stack up and the row numbers stop making sense. Accept
    (even partially) or cancel the pending one — the refused share then comes
    back as room.
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        sql = """
            SELECT pr.pr_id, pr.pr_number, pr.date_requested, pr.total_price,
                   pr.fund_source, u.Firstname, u.Lastname, u.username,
                   COALESCE((SELECT SUM(ii.received_quantity) FROM iar_items ii
                             WHERE ii.pr_id = pr.pr_id), 0) AS received_qty,
                   COALESCE((SELECT SUM(di.quantity) FROM delivery_items di
                             JOIN delivery d2 ON d2.delivery_id = di.delivery_id
                                             AND d2.status <> 'Cancelled'
                                             AND NOT EXISTS (SELECT 1 FROM iar i2
                                                             WHERE i2.delivery_id = d2.delivery_id)
                             WHERE di.pr_id = pr.pr_id), 0) AS awaiting_qty,
                   COALESCE((SELECT SUM(pi.quantity) FROM pr_items pi
                             WHERE pi.pr_id = pr.pr_id), 0) AS ordered_qty
            FROM purchase_requests pr
            JOIN users u ON pr.user_id = u.id
            WHERE pr.status = 'Approved'
              AND pr.po_status = 'Approved'
              AND NOT EXISTS (SELECT 1 FROM delivery dp
                              WHERE dp.pr_id = pr.pr_id AND dp.status = 'Pending')
        """
        params = []
        if search_query:
            pat = f"%{search_query}%"
            sql += """ AND (pr.pr_number LIKE %s OR u.Firstname LIKE %s
                        OR u.Lastname LIKE %s OR u.username LIKE %s)"""
            params.extend([pat] * 4)
        sql += " ORDER BY pr.pr_id DESC"
        cursor.execute(sql, tuple(params))
        rows = cursor.fetchall()
        # Keep only PRs whose ordered quantity still exceeds what is accepted
        # plus what is waiting to be inspected.
        return [r for r in rows
                if int(r['ordered_qty'] or 0) > (int(r['received_qty'] or 0)
                                                 + int(r['awaiting_qty'] or 0))]
    except Exception as err:
        print(f"[get_deliverable_prs_for_dr] DB error: {err}")
        return []
    finally:
        if cursor:
            try: cursor.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


def get_dr_remaining(pr_id, exclude_delivery_id=None):
    """Per-product room left to deliver for one PR.

        room = ordered - accepted - awaiting

    `accepted` is what IARs already received; `awaiting` is what sits on live
    DRs that carry no IAR yet (a Pending DR has not been inspected, so it can
    neither be delivered again nor counted as refused). A refused quantity is
    NOT in `awaiting` — its DR already has an IAR — so it comes back here as
    room and is re-delivered on a new DR.

    `exclude_delivery_id` drops one DR from `awaiting`, which is what the EDIT
    form needs (a Pending row's own quantity comes back as head-room).
    Returns [] on error or when the PR has no lines.
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM pr_items WHERE pr_id = %s", (pr_id,))
        pr_items = cursor.fetchall()
        if not pr_items:
            return []

        cursor.execute("""
            SELECT product_id, COALESCE(SUM(received_quantity), 0) AS received
            FROM iar_items WHERE pr_id = %s GROUP BY product_id
        """, (pr_id,))
        accepted_map = {int(r['product_id']): int(r['received'])
                        for r in cursor.fetchall()}

        awaiting_sql = """
            SELECT di.product_id, COALESCE(SUM(di.quantity), 0) AS awaiting
            FROM delivery_items di
            JOIN delivery d ON d.delivery_id = di.delivery_id
            WHERE di.pr_id = %s AND d.status <> 'Cancelled'
              AND NOT EXISTS (SELECT 1 FROM iar i
                              WHERE i.delivery_id = d.delivery_id)
        """
        params = [pr_id]
        if exclude_delivery_id:
            awaiting_sql += " AND di.delivery_id <> %s"
            params.append(exclude_delivery_id)
        awaiting_sql += " GROUP BY di.product_id"
        cursor.execute(awaiting_sql, tuple(params))
        awaiting_map = {int(r['product_id']): int(r['awaiting'])
                        for r in cursor.fetchall()}

        result = []
        for line in pr_items:
            pid = int(line['product_id'])
            ordered = int(line['quantity'])
            accepted = accepted_map.get(pid, 0)
            awaiting = awaiting_map.get(pid, 0)
            result.append({
                'pr_item_id': line.get('pr_item_id'),
                'product_id': pid,
                'item_name': line['item_name'],
                'category': line.get('category'),
                'unit': line.get('unit'),
                'size': line.get('size'),
                'details': line.get('details'),
                'fund_source': line.get('fund_source') or '',
                'price': float(line['price'] or 0),
                'ordered_quantity': ordered,
                'accepted_quantity': accepted,
                'awaiting_quantity': awaiting,
                'delivered_quantity': accepted + awaiting,
                'remaining_quantity': max(0, ordered - accepted - awaiting),
            })
        return result
    except Exception as err:
        print(f"[get_dr_remaining] DB error: {err}")
        return []
    finally:
        if cursor:
            try: cursor.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


# ============================================================
# 3. CREATE — header + lines, status Pending, no stock change
# ============================================================
def create_delivery_receipt(pr_id, user_id, delivery_number, delivery_date, items,
                            supplier_name=None, po_number=None, po_date=None,
                            received_by=None, remarks=None):
    """Record a supply-office hand-over for one PR.

    items: [{'product_id': int, 'quantity': int, 'unit_price': optional}]
        Quantities are merged per product before validation, so two rows for
        the same product cannot slip past the remaining-quantity check.
        unit_price (optional) is the supplier's quoted cost; blank falls back
        to the PR estimate. It is a snapshot for the paper trail only — the
        real cost is entered on the IAR.

    Refuses: unknown/non-dual-approved PR, a PR that already carries a Pending
    delivery (one receipt waits for inspection at a time), duplicate delivery
    number, future date, unknown product, quantity <= 0, and any line that
    would leave the delivery room (ordered - accepted - awaiting acceptance)
    exceeded.

    Returns (True, delivery_id) or (False, error_message).
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        try:
            pr_id = int(pr_id)
        except Exception:
            return False, "Invalid Purchase Request selected."

        # Serialise concurrent DR creation on this PR.
        cursor.execute("SELECT * FROM purchase_requests WHERE pr_id = %s FOR UPDATE", (pr_id,))
        pr = cursor.fetchone()
        if not pr:
            return False, "Purchase Request not found."
        if pr.get('status') != 'Approved' or pr.get('po_status') != 'Approved':
            return False, (f"PR not eligible (Director: {pr.get('status')}, "
                           f"Procurement: {pr.get('po_status')}). "
                           "Only dual-approved PRs can be delivered.")

        number = str(delivery_number or "").strip()
        if not number:
            return False, "Delivery Number is required."
        cursor.execute("SELECT delivery_id FROM delivery WHERE delivery_number = %s", (number,))
        if cursor.fetchone():
            return False, f"Delivery Number '{number}' already exists."

        # One delivery waits for inspection at a time. A second Pending DR
        # would stack unverified receipts on the same PR and make each row's
        # numbers impossible to read; acceptance (even partial) or cancellation
        # of the open one is the way forward.
        cursor.execute("""
            SELECT delivery_number FROM delivery
            WHERE pr_id = %s AND status = 'Pending'
            ORDER BY delivery_id LIMIT 1
        """, (pr_id,))
        open_dr = cursor.fetchone()
        if open_dr:
            return False, (f"Delivery {open_dr['delivery_number']} has not been "
                           "accepted yet. Accept or cancel it before recording "
                           "another delivery.")

        ok, delivery_date_val = _normalize_date(delivery_date, "Delivery Date", required=True)
        if not ok:
            return False, delivery_date_val
        ok, po_date_val = _normalize_date(po_date, "P.O. Date")
        if not ok:
            return False, po_date_val

        supplier = str(supplier_name or "").strip()
        if not supplier:
            return False, "Supplier Name is required (text input)."
        po_number = str(po_number or "").strip() or None
        received_by = str(received_by or "").strip() or None
        remarks = str(remarks or "").strip() or None

        if not items:
            return False, "Add at least one item line."

        cursor.execute("SELECT * FROM pr_items WHERE pr_id = %s", (pr_id,))
        pr_map = {int(r['product_id']): r for r in cursor.fetchall()}
        if not pr_map:
            return False, "No items found for this Purchase Request."

        # Merge duplicate product rows first, then validate the totals.
        merged = {}
        overrides = {}
        for it in items:
            try:
                pid = int(it.get('product_id'))
                qty = int(it.get('quantity', 0))
            except Exception:
                return False, "Invalid item data."
            if qty <= 0:
                return False, "Quantity must be greater than 0."
            if pid not in pr_map:
                return False, f"Product ID {pid} is not part of PR {pr.get('pr_number')}."
            merged[pid] = merged.get(pid, 0) + qty
            raw_price = it.get('unit_price')
            if raw_price is not None and not (isinstance(raw_price, str) and not raw_price.strip()):
                overrides[pid] = raw_price

        # A Cancelled DR was withdrawn, so it holds no quantity any more.
        # Only DRs still waiting for an IAR are AWAITING: a receipt whose IAR
        # accepted part of it has already been inspected, and its refused share
        # must stay re-deliverable.
        cursor.execute("""
            SELECT di.product_id, COALESCE(SUM(di.quantity), 0) AS awaiting
            FROM delivery_items di
            JOIN delivery d ON d.delivery_id = di.delivery_id
            WHERE di.pr_id = %s AND d.status <> 'Cancelled'
              AND NOT EXISTS (SELECT 1 FROM iar i
                              WHERE i.delivery_id = d.delivery_id)
            GROUP BY di.product_id
        """, (pr_id,))
        awaiting = {int(r['product_id']): int(r['awaiting']) for r in cursor.fetchall()}

        # What IARs already ACCEPTED. It is subtracted from the ordered
        # quantity, so a refused share can be delivered again while an
        # accepted one can never be covered twice.
        cursor.execute("""
            SELECT product_id, COALESCE(SUM(received_quantity), 0) AS received
            FROM iar_items WHERE pr_id = %s GROUP BY product_id
        """, (pr_id,))
        accepted = {int(r['product_id']): int(r['received']) for r in cursor.fetchall()}

        for pid, qty in merged.items():
            line = pr_map[pid]
            ordered = int(line['quantity'])
            acc = accepted.get(pid, 0)
            aw = awaiting.get(pid, 0)
            room = max(0, ordered - acc - aw)
            if qty > room:
                return False, (f"Only {room} of '{line['item_name']}' can still be "
                               f"delivered (ordered {ordered}, accepted {acc}, "
                               f"awaiting acceptance {aw}).")
            try:
                _resolve_line_price(overrides.get(pid), line)
            except ValueError as verr:
                return False, str(verr)
            except Exception:
                return False, f"Invalid unit price for '{line['item_name']}'."

        cursor.execute("""
            INSERT INTO delivery
                (pr_id, user_id, delivery_number, supplier_name, po_number,
                 po_date, delivery_date, received_by, remarks, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'Pending')
        """, (pr_id, user_id, number, supplier, po_number, po_date_val,
              delivery_date_val, received_by, remarks))
        delivery_id = cursor.lastrowid

        sql_line = """
            INSERT INTO delivery_items
                (delivery_id, pr_id, pr_item_id, user_id, product_id, item_name,
                 category, details, unit, size, price, quantity, total_price, fund_source)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """
        for pid, qty in merged.items():
            line = pr_map[pid]
            price = _resolve_line_price(overrides.get(pid), line)
            cursor.execute(sql_line, (
                delivery_id, pr_id, line.get('pr_item_id'), user_id, pid,
                line['item_name'], line.get('category'), line.get('details'),
                line.get('unit'), line.get('size'), price, qty,
                round(qty * price, 2), (line.get('fund_source') or '').strip(),
            ))

        conn.commit()
        return True, delivery_id
    except Exception as err:
        if conn:
            try: conn.rollback()
            except Exception: pass
        print(f"[create_delivery_receipt] DB error: {err}")
        return False, str(err)
    finally:
        if cursor:
            try: cursor.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


# ============================================================
# 3b. UPDATE — correct a Pending DR (no password, PR locked)
# ============================================================
def update_delivery_receipt(delivery_id, delivery_date, items,
                            supplier_name=None, po_number=None, po_date=None,
                            received_by=None, remarks=None):
    """Correct a PENDING delivery's header fields and line quantities.

    No admin password: editing a Pending DR is a correction, not a
    destructive act (deleting one is what needs the gate).

    Locked facts — never taken from the form: the PR link, the Delivery
    Number and the owning user. The candidate set sent by the browser is
    re-read here from `pr_items`, so a crafted POST cannot smuggle a product
    that the PR never asked for.

    The over-delivery guard counts every OTHER live DR of the PR (this DR's
    own lines are excluded), so re-saving the same numbers is always legal.
    Refuses a Received/Cancelled DR and any DR an IAR already accepts.

    Returns (True, delivery_number) or (False, error_message).
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT * FROM delivery WHERE delivery_id = %s FOR UPDATE",
                       (delivery_id,))
        dr = cursor.fetchone()
        if not dr:
            return False, "Delivery not found."
        if dr.get('status') != 'Pending':
            return False, (f"Only a Pending delivery can be edited "
                           f"(this one is {dr.get('status')}).")
        cursor.execute("SELECT iar_id, iar_number FROM iar WHERE delivery_id = %s LIMIT 1",
                       (delivery_id,))
        link = cursor.fetchone()
        if link:
            return False, (f"Delivery is referenced by IAR {link.get('iar_number')} "
                           "and can no longer be edited.")

        # Serialise against a concurrent DR write on the same PR.
        cursor.execute("SELECT * FROM purchase_requests WHERE pr_id = %s FOR UPDATE",
                       (dr['pr_id'],))
        pr = cursor.fetchone()
        if not pr:
            return False, "Purchase Request not found."

        ok, delivery_date_val = _normalize_date(delivery_date, "Delivery Date", required=True)
        if not ok:
            return False, delivery_date_val
        ok, po_date_val = _normalize_date(po_date, "P.O. Date")
        if not ok:
            return False, po_date_val

        supplier = str(supplier_name or "").strip()
        if not supplier:
            return False, "Supplier Name is required (text input)."
        po_number = str(po_number or "").strip() or None
        received_by = str(received_by or "").strip() or None
        remarks = str(remarks or "").strip() or None

        if not items:
            return False, "Add at least one item line."

        cursor.execute("SELECT * FROM pr_items WHERE pr_id = %s", (dr['pr_id'],))
        pr_map = {int(r['product_id']): r for r in cursor.fetchall()}
        if not pr_map:
            return False, "No items found for this Purchase Request."

        merged = {}
        overrides = {}
        for it in items:
            try:
                pid = int(it.get('product_id'))
                qty = int(it.get('quantity', 0))
            except Exception:
                return False, "Invalid item data."
            if qty <= 0:
                return False, "Quantity must be greater than 0."
            if pid not in pr_map:
                return False, f"Product ID {pid} is not part of PR {pr.get('pr_number')}."
            merged[pid] = merged.get(pid, 0) + qty
            raw_price = it.get('unit_price')
            if raw_price is not None and not (isinstance(raw_price, str) and not raw_price.strip()):
                overrides[pid] = raw_price

        # Only the OTHER DRs still waiting for an IAR are awaiting; this row's
        # own quantities come back as head-room so a re-save is always legal.
        cursor.execute("""
            SELECT di.product_id, COALESCE(SUM(di.quantity), 0) AS awaiting
            FROM delivery_items di
            JOIN delivery d ON d.delivery_id = di.delivery_id
            WHERE di.pr_id = %s AND di.delivery_id <> %s
              AND d.status <> 'Cancelled'
              AND NOT EXISTS (SELECT 1 FROM iar i
                              WHERE i.delivery_id = d.delivery_id)
            GROUP BY di.product_id
        """, (dr['pr_id'], delivery_id))
        awaiting = {int(r['product_id']): int(r['awaiting']) for r in cursor.fetchall()}

        cursor.execute("""
            SELECT product_id, COALESCE(SUM(received_quantity), 0) AS received
            FROM iar_items WHERE pr_id = %s GROUP BY product_id
        """, (dr['pr_id'],))
        accepted = {int(r['product_id']): int(r['received']) for r in cursor.fetchall()}

        for pid, qty in merged.items():
            line = pr_map[pid]
            ordered = int(line['quantity'])
            acc = accepted.get(pid, 0)
            aw = awaiting.get(pid, 0)
            room = max(0, ordered - acc - aw)
            if qty > room:
                return False, (f"Only {room} of '{line['item_name']}' can still be "
                               f"delivered (ordered {ordered}, accepted {acc}, "
                               f"awaiting acceptance {aw}).")
            try:
                _resolve_line_price(overrides.get(pid), line)
            except ValueError as verr:
                return False, str(verr)
            except Exception:
                return False, f"Invalid unit price for '{line['item_name']}'."

        # The row was locked and verified Pending above, so this UPDATE cannot
        # be overtaken. Do NOT gate on cursor.rowcount here: MySQL counts only
        # CHANGED rows, and the normal edit (line quantities only, header left
        # as-is) changes no header column — rowcount would be 0 and the save
        # would be wrongly refused with a misleading "no longer Pending".
        cursor.execute("""
            UPDATE delivery
               SET supplier_name = %s, po_number = %s, po_date = %s,
                   delivery_date = %s, received_by = %s, remarks = %s
             WHERE delivery_id = %s AND status = 'Pending'
        """, (supplier, po_number, po_date_val, delivery_date_val,
              received_by, remarks, delivery_id))
        if cursor.rowcount == 0:
            cursor.execute("SELECT COUNT(*) AS n FROM delivery "
                           "WHERE delivery_id = %s AND status = 'Pending'",
                           (delivery_id,))
            still_pending = int((cursor.fetchone() or {}).get('n') or 0)
            if not still_pending:
                conn.rollback()
                return False, "Delivery is no longer Pending - nothing changed."

        cursor.execute("DELETE FROM delivery_items WHERE delivery_id = %s", (delivery_id,))
        sql_line = """
            INSERT INTO delivery_items
                (delivery_id, pr_id, pr_item_id, user_id, product_id, item_name,
                 category, details, unit, size, price, quantity, total_price, fund_source)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """
        for pid, qty in merged.items():
            line = pr_map[pid]
            price = _resolve_line_price(overrides.get(pid), line)
            cursor.execute(sql_line, (
                delivery_id, dr['pr_id'], line.get('pr_item_id'), dr.get('user_id'),
                pid, line['item_name'], line.get('category'), line.get('details'),
                line.get('unit'), line.get('size'), price, qty,
                round(qty * price, 2), (line.get('fund_source') or '').strip(),
            ))

        conn.commit()
        return True, dr.get('delivery_number')
    except Exception as err:
        if conn:
            try: conn.rollback()
            except Exception: pass
        print(f"[update_delivery_receipt] DB error: {err}")
        return False, str(err)
    finally:
        if cursor:
            try: cursor.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


# ============================================================
# 4. LIST — search / status / date filter
# ============================================================
_STATUSES = ("Pending", "Received", "Cancelled")


def get_all_delivery_receipts(search_query="", status_filter="All",
                              date_from="", date_to=""):
    """Delivery Receipts newest-first with computed totals and linked IAR.

    Each row describes ITS OWN receipt — never a running total — so two rows
    can never tell the same story twice:
      dr_requested  .. what the PR ordered (sum of its lines)
      dr_delivered  .. what THIS receipt handed over
      dr_accepted   .. what the IAR for THIS receipt accepted, or None while
                       the receipt is still waiting for inspection
      dr_refused    .. THIS receipt's delivered minus accepted, or None while
                       it is still waiting for inspection
      dr_room       .. what the PR can still deliver at all:
                       ordered - accepted - awaiting acceptance. It stays
                       internal: it decides whether the row offers the '+'
                       action, it is not a table column.
      delivery_status .. 'Complete' once the PR's ACCEPTED quantity reaches
                       the request, 'Partial' before that, '' for a Cancelled
                       DR. Acceptance (not delivery) is the verdict, so
                       re-delivering a refused share can never push the picture
                       past the ordered quantity.
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        sql = """
            SELECT d.delivery_id, d.delivery_number, d.delivery_date,
                   d.supplier_name, d.po_number, d.po_date, d.received_by,
                   d.remarks, d.status, d.created_at,
                   pr.pr_id, pr.pr_number, pr.total_price AS pr_total,
                   u.Firstname, u.Lastname, u.username,
                   i.iar_id, i.iar_number,
                   (SELECT COALESCE(SUM(di.quantity), 0) FROM delivery_items di
                     WHERE di.delivery_id = d.delivery_id) AS total_qty,
                   (SELECT COALESCE(SUM(di.total_price), 0) FROM delivery_items di
                     WHERE di.delivery_id = d.delivery_id) AS total_amount,
                   (SELECT COALESCE(SUM(pi.quantity), 0) FROM pr_items pi
                     WHERE pi.pr_id = d.pr_id) AS pr_ordered,
                   (SELECT COALESCE(SUM(di2.quantity), 0) FROM delivery_items di2
                     JOIN delivery d2 ON d2.delivery_id = di2.delivery_id
                                     AND d2.status <> 'Cancelled'
                     WHERE di2.pr_id = d.pr_id) AS pr_delivered,
                   (SELECT COALESCE(SUM(ii.received_quantity), 0) FROM iar_items ii
                     WHERE ii.pr_id = d.pr_id) AS pr_received,
                   (SELECT COALESCE(SUM(ii3.received_quantity), 0)
                      FROM iar_items ii3
                      JOIN iar i3 ON i3.iar_id = ii3.iar_id
                     WHERE i3.delivery_id = d.delivery_id) AS dr_this_accepted,
                   (SELECT COALESCE(SUM(di5.quantity), 0)
                      FROM delivery_items di5
                      JOIN delivery d5 ON d5.delivery_id = di5.delivery_id
                     WHERE d5.pr_id = d.pr_id AND d5.status <> 'Cancelled'
                       AND NOT EXISTS (SELECT 1 FROM iar i5
                                       WHERE i5.delivery_id = d5.delivery_id)
                   ) AS pr_awaiting,
                   (SELECT d6.delivery_id FROM delivery d6
                     WHERE d6.pr_id = d.pr_id AND d6.status <> 'Cancelled'
                     ORDER BY d6.created_at DESC, d6.delivery_id DESC
                     LIMIT 1) AS pr_newest_dr_id
            FROM delivery d
            JOIN purchase_requests pr ON pr.pr_id = d.pr_id
            JOIN users u ON u.id = d.user_id
            LEFT JOIN iar i ON i.delivery_id = d.delivery_id
            WHERE 1 = 1
        """
        params = []
        if status_filter in _STATUSES:
            sql += " AND d.status = %s"
            params.append(status_filter)
        if search_query:
            pat = f"%{search_query}%"
            sql += """ AND (d.delivery_number LIKE %s OR d.supplier_name LIKE %s
                        OR d.po_number LIKE %s OR pr.pr_number LIKE %s
                        OR u.Firstname LIKE %s OR u.Lastname LIKE %s)"""
            params.extend([pat] * 6)
        if date_from and date_to:
            sql += " AND DATE(d.delivery_date) BETWEEN %s AND %s"
            params.extend([date_from, date_to])
        sql += " ORDER BY d.delivery_id DESC"
        cursor.execute(sql, tuple(params))
        rows = cursor.fetchall()
        for r in rows:
            ordered = int(r.get('pr_ordered') or 0)
            this_qty = int(r.get('total_qty') or 0)
            this_accepted = int(r.get('dr_this_accepted') or 0)
            pr_accepted = int(r.get('pr_received') or 0)
            awaiting = int(r.get('pr_awaiting') or 0)
            inspected = bool(r.get('iar_id'))
            r['dr_requested'] = ordered
            r['dr_delivered'] = this_qty
            # A receipt states a verdict only once an IAR inspected IT: while
            # it waits, its accepted/refused cells are None (the sheet prints
            # an em dash), never a borrowed number from another receipt.
            r['dr_accepted'] = this_accepted if inspected else None
            r['dr_refused'] = (max(0, this_qty - this_accepted)
                               if inspected else None)
            r['dr_room'] = max(0, ordered - pr_accepted - awaiting)
            if r.get('status') == 'Cancelled':
                # A voided receipt delivered nothing: it shows no verdict.
                r['delivery_status'] = ''
            elif ordered > 0 and pr_accepted >= ordered:
                r['delivery_status'] = 'Complete'
            else:
                r['delivery_status'] = 'Partial'
            # "Record the rest" belongs to ONE row: the newest live DR of the
            # PR, only once that DR was accepted, and only while something can
            # still be delivered. A Pending DR blocks another delivery, so it
            # can never offer the '+'.
            r['can_add_remaining'] = bool(
                r.get('status') == 'Received'
                and r.get('pr_newest_dr_id') == r.get('delivery_id')
                and r['dr_room'] > 0
            )
        return rows
    except Exception as err:
        print(f"[get_all_delivery_receipts] DB error: {err}")
        return []
    finally:
        if cursor:
            try: cursor.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


def get_dr_status_counts():
    """{'Total', 'Pending', 'Received', 'Cancelled'} for the KPI cards."""
    counts = {'Total': 0, 'Pending': 0, 'Received': 0, 'Cancelled': 0}
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT status, COUNT(*) FROM delivery GROUP BY status")
        for status, total in cursor.fetchall():
            if status in counts:
                counts[status] = int(total)
            counts['Total'] += int(total)
        return counts
    except Exception as err:
        print(f"[get_dr_status_counts] DB error: {err}")
        return counts
    finally:
        if cursor:
            try: cursor.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


# ============================================================
# 5. DETAILS — one DR for the view modal
# ============================================================
def get_delivery_receipt_details(delivery_id):
    """Returns {'header': {...}, 'items': [...]} or None when not found."""
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT d.*, pr.pr_number, pr.total_price AS pr_total,
                   u.Firstname, u.Lastname, u.username,
                   i.iar_id, i.iar_number, i.status AS iar_status
            FROM delivery d
            JOIN purchase_requests pr ON pr.pr_id = d.pr_id
            JOIN users u ON u.id = d.user_id
            LEFT JOIN iar i ON i.delivery_id = d.delivery_id
            WHERE d.delivery_id = %s
        """, (delivery_id,))
        header = cursor.fetchone()
        if not header:
            return None
        cursor.execute("""
            SELECT * FROM delivery_items
            WHERE delivery_id = %s ORDER BY delivery_item_id
        """, (delivery_id,))
        return {'header': header, 'items': cursor.fetchall()}
    except Exception as err:
        print(f"[get_delivery_receipt_details] DB error: {err}")
        return None
    finally:
        if cursor:
            try: cursor.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


# ============================================================
# 6. IAR FEED — Pending DRs still waiting for acceptance
# ============================================================
def get_awaiting_iar_deliveries(search_query=""):
    """Pending DRs with no IAR yet — the IAR form's dropdown source."""
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        sql = """
            SELECT d.delivery_id, d.delivery_number, d.delivery_date,
                   d.supplier_name, d.po_number, d.po_date, d.remarks,
                   pr.pr_id, pr.pr_number, pr.total_price AS pr_total,
                   u.Firstname, u.Lastname, u.username,
                   (SELECT COALESCE(SUM(di.quantity), 0) FROM delivery_items di
                     WHERE di.delivery_id = d.delivery_id) AS total_qty,
                   (SELECT COALESCE(SUM(di.total_price), 0) FROM delivery_items di
                     WHERE di.delivery_id = d.delivery_id) AS total_amount
            FROM delivery d
            JOIN purchase_requests pr ON pr.pr_id = d.pr_id
            JOIN users u ON u.id = d.user_id
            LEFT JOIN iar i ON i.delivery_id = d.delivery_id
            WHERE d.status = 'Pending' AND i.iar_id IS NULL
        """
        params = []
        if search_query:
            pat = f"%{search_query}%"
            sql += """ AND (d.delivery_number LIKE %s OR d.supplier_name LIKE %s
                        OR pr.pr_number LIKE %s OR u.Firstname LIKE %s
                        OR u.Lastname LIKE %s)"""
            params.extend([pat] * 5)
        sql += " ORDER BY d.delivery_id DESC"
        cursor.execute(sql, tuple(params))
        return cursor.fetchall()
    except Exception as err:
        print(f"[get_awaiting_iar_deliveries] DB error: {err}")
        return []
    finally:
        if cursor:
            try: cursor.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


# ============================================================
# 7. STATUS — guarded, one-way transitions
# ============================================================
def set_delivery_receipt_status(delivery_id, target):
    """Move Pending -> Received / Cancelled; anything else is refused.

    The current state sits in the WHERE, so a replayed request finds a
    non-Pending row, rowcount is 0, and nothing changes.
    """
    allowed_from = ALLOWED_TRANSITIONS.get(target)
    if not allowed_from:
        return False, f"Unknown delivery status '{target}'."
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        if target == "Cancelled":
            cursor.execute("SELECT iar_id FROM iar WHERE delivery_id = %s LIMIT 1",
                           (delivery_id,))
            if cursor.fetchone():
                return False, "Delivery is referenced by an IAR and cannot be cancelled."
        placeholders = ",".join(["%s"] * len(allowed_from))
        cursor.execute(
            f"UPDATE delivery SET status = %s "
            f"WHERE delivery_id = %s AND status IN ({placeholders})",
            (target, delivery_id) + tuple(allowed_from))
        if cursor.rowcount == 0:
            conn.rollback()
            return False, "Delivery is no longer Pending - nothing changed."
        conn.commit()
        return True, target
    except Exception as err:
        if conn:
            try: conn.rollback()
            except Exception: pass
        print(f"[set_delivery_receipt_status] DB error: {err}")
        return False, str(err)
    finally:
        if cursor:
            try: cursor.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


def mark_delivery_receipt_received(delivery_id):
    """Called when an IAR is created against this DR."""
    return set_delivery_receipt_status(delivery_id, "Received")


# ============================================================
# 8. DELETE — Pending/Cancelled only, never one an IAR accepted
# ============================================================
def delete_delivery_receipt(delivery_id):
    """Delete a DR and its lines (cascade).

    Refuses a Received DR (that is history) and any DR that an IAR points at,
    because deleting it would orphan the acceptance record.
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT delivery_number, status FROM delivery WHERE delivery_id = %s FOR UPDATE",
                       (delivery_id,))
        row = cursor.fetchone()
        if not row:
            return False, "Delivery not found."
        if row.get('status') == 'Received':
            return False, "This delivery was already accepted by an IAR and cannot be deleted."
        cursor.execute("SELECT iar_id, iar_number FROM iar WHERE delivery_id = %s LIMIT 1",
                       (delivery_id,))
        link = cursor.fetchone()
        if link:
            return False, (f"Delivery is referenced by IAR {link.get('iar_number')} "
                           "and cannot be deleted.")
        cursor.execute("DELETE FROM delivery WHERE delivery_id = %s", (delivery_id,))
        conn.commit()
        return True, f"Delivery {row.get('delivery_number')} deleted."
    except Exception as err:
        if conn:
            try: conn.rollback()
            except Exception: pass
        print(f"[delete_delivery_receipt] DB error: {err}")
        return False, str(err)
    finally:
        if cursor:
            try: cursor.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass
