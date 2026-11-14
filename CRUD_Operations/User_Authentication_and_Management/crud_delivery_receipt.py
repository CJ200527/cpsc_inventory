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
    5. get_all_delivery_receipts ...... list screen (search/status/date)
    6. get_delivery_receipt_details ... one DR's header + lines (view modal)
    7. get_awaiting_iar_deliveries .... Pending DRs the IAR form can accept
    8. set_delivery_receipt_status .... guarded Pending -> Received / Cancelled
    9. mark_delivery_receipt_received . what the IAR create route calls
   10. delete_delivery_receipt ........ Pending/Cancelled DR with no IAR only

THE CHAIN RULES (most important ideas here)
    * A PR can only be delivered against once it is dual-approved
      (status='Approved' AND po_status='Approved').
    * A PR that already has an IAR is NOT offered for a DR: in the new flow the
      IAR always accepts a DR, so offering it would rewrite history backwards.
      Older PRs whose IAR was recorded before this step keep working; they
      simply never appear here.
    * Delivered quantity is summed across ALL DRs of the same PR, so two
      partial deliveries can never together exceed the ordered quantity.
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
            except: pass
        if conn:
            try: conn.close()
            except: pass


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
# 2. PRs eligible for a DR — dual-approved, no IAR, quantity still short
# ============================================================
def get_deliverable_prs_for_dr(search_query=""):
    """Dual-approved PRs that still have quantity to deliver.

    Excludes any PR that already has an IAR (in the new flow the IAR accepts
    a DR, never a bare PR), and any PR whose ordered quantity is already fully
    covered by existing DR lines.
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        sql = """
            SELECT pr.pr_id, pr.pr_number, pr.date_requested, pr.total_price,
                   pr.fund_source, u.Firstname, u.Lastname, u.username,
                   COALESCE((SELECT SUM(di.quantity) FROM delivery_items di
                             WHERE di.pr_id = pr.pr_id), 0) AS delivered_qty,
                   COALESCE((SELECT SUM(pi.quantity) FROM pr_items pi
                             WHERE pi.pr_id = pr.pr_id), 0) AS ordered_qty
            FROM purchase_requests pr
            JOIN users u ON pr.user_id = u.id
            LEFT JOIN iar i ON i.pr_id = pr.pr_id
            WHERE pr.status = 'Approved'
              AND pr.po_status = 'Approved'
              AND i.pr_id IS NULL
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
        # Remaining is ordered minus every DR line; filtered here rather than
        # with HAVING so the rule reads the same as get_dr_remaining().
        return [r for r in rows
                if int(r['ordered_qty'] or 0) > int(r['delivered_qty'] or 0)]
    except Exception as err:
        print(f"[get_deliverable_prs_for_dr] DB error: {err}")
        return []
    finally:
        if cursor:
            try: cursor.close()
            except: pass
        if conn:
            try: conn.close()
            except: pass


def get_dr_remaining(pr_id):
    """Per-product ordered / delivered / remaining for one PR.

    Mirrors crud_delivery.get_pr_remaining() but counts DELIVERIES (DR) instead
    of IAR receipts, because the DR form must never offer more than remains to
    be delivered — the IAR then accepts against what was actually delivered.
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
            SELECT product_id, COALESCE(SUM(quantity), 0) AS delivered
            FROM delivery_items WHERE pr_id = %s GROUP BY product_id
        """, (pr_id,))
        delivered_map = {int(r['product_id']): int(r['delivered'])
                         for r in cursor.fetchall()}
        result = []
        for line in pr_items:
            pid = int(line['product_id'])
            ordered = int(line['quantity'])
            delivered = delivered_map.get(pid, 0)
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
                'delivered_quantity': delivered,
                'remaining_quantity': max(0, ordered - delivered),
            })
        return result
    except Exception as err:
        print(f"[get_dr_remaining] DB error: {err}")
        return []
    finally:
        if cursor:
            try: cursor.close()
            except: pass
        if conn:
            try: conn.close()
            except: pass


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

    Refuses: unknown/non-dual-approved PR, PR that already has an IAR,
    duplicate delivery number, future date, unknown product, quantity <= 0,
    and cumulative delivered > ordered.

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
        cursor.execute("SELECT iar_id, iar_number FROM iar WHERE pr_id = %s LIMIT 1", (pr_id,))
        accepted = cursor.fetchone()
        if accepted:
            return False, (f"PR {pr.get('pr_number')} already has an IAR "
                           f"({accepted.get('iar_number')}). Record the delivery "
                           "before the IAR is created.")

        number = str(delivery_number or "").strip()
        if not number:
            return False, "Delivery Number is required."
        cursor.execute("SELECT delivery_id FROM delivery WHERE delivery_number = %s", (number,))
        if cursor.fetchone():
            return False, f"Delivery Number '{number}' already exists."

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

        cursor.execute("""
            SELECT product_id, COALESCE(SUM(quantity), 0) AS delivered
            FROM delivery_items WHERE pr_id = %s GROUP BY product_id
        """, (pr_id,))
        already = {int(r['product_id']): int(r['delivered']) for r in cursor.fetchall()}

        for pid, qty in merged.items():
            line = pr_map[pid]
            ordered = int(line['quantity'])
            prev = already.get(pid, 0)
            if prev + qty > ordered:
                return False, (f"Delivered quantity would exceed the request for "
                               f"'{line['item_name']}': already {prev} + new {qty} "
                               f"> ordered {ordered}. Remaining is {ordered - prev}.")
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
            except: pass
        print(f"[create_delivery_receipt] DB error: {err}")
        return False, str(err)
    finally:
        if cursor:
            try: cursor.close()
            except: pass
        if conn:
            try: conn.close()
            except: pass


# ============================================================
# 4. LIST — search / status / date filter
# ============================================================
_STATUSES = ("Pending", "Received", "Cancelled")


def get_all_delivery_receipts(search_query="", status_filter="All",
                              date_from="", date_to=""):
    """Delivery Receipts newest-first with computed totals and linked IAR."""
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
                     WHERE di.delivery_id = d.delivery_id) AS total_amount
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
        return cursor.fetchall()
    except Exception as err:
        print(f"[get_all_delivery_receipts] DB error: {err}")
        return []
    finally:
        if cursor:
            try: cursor.close()
            except: pass
        if conn:
            try: conn.close()
            except: pass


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
            except: pass
        if conn:
            try: conn.close()
            except: pass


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
            except: pass
        if conn:
            try: conn.close()
            except: pass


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
            except: pass
        if conn:
            try: conn.close()
            except: pass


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
            except: pass
        print(f"[set_delivery_receipt_status] DB error: {err}")
        return False, str(err)
    finally:
        if cursor:
            try: cursor.close()
            except: pass
        if conn:
            try: conn.close()
            except: pass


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
            except: pass
        print(f"[delete_delivery_receipt] DB error: {err}")
        return False, str(err)
    finally:
        if cursor:
            try: cursor.close()
            except: pass
        if conn:
            try: conn.close()
            except: pass
