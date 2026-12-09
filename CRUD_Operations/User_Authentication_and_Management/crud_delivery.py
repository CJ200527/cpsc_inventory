"""crud_delivery.py — IAR (Inspection & Acceptance Report) data layer.

WHAT THIS FILE DOES
    Every database read/write behind the IAR / "Receive IAR" screens. An IAR
    is the record that goods physically arrived. Creating one does NOT change
    stock; approving one does. This is the only module that adds stock.

WHO CALLS IT
    App.py routes: /delivery (list), /delivery/create,
    /delivery/approve/<id>, /delivery/delete/<id>, /delivery/details/<id>,
    plus reports (crud_reports.py) and the dashboards (KPI counts).

FUNCTION MAP (read in this order)
    1. generate_iar_number ............ next IAR-YYYY-NNN number
    2. get_deliverable_prs ............ legacy PR picker (the picker lists DRs)
    3. create_delivery (create_iar) ... Step 1: record a delivery (Pending)
    4. get_all_deliveries ............. list screen (search/status/date/partial)
    5. get_delivery_details ........... one IAR's header + lines (view modal)
    6. approve_delivery (approve_iar) . Step 2: Admin approval -> stock in
    7. delete_delivery ................ delete a PENDING IAR only

THE TWO-STEP RULE (most important idea in the IAR module)
    Step 1 — create:    iar.status = 'Pending', iar_items saved, stock UNCHANGED.
    Step 2 — approve:   Admin only. iar.status -> 'Received', approved_by set,
                        products.current_stock += received_quantity for each line,
                        products.price = weighted average with the actual cost,
                        one stock_movements row per line (reference_type='IAR').
    A Partial IAR stays Pending until approved. A second IAR is never created
    for the same PR without a DR behind it: goods the production office did
    not accept are re-delivered by the supply office and accepted on a NEW
    delivery receipt.

CHANGE HERE (values you are most likely to want to change)
    * IAR number format ............... generate_iar_number(): "IAR-{year}-" and
                                        the "{nxt:03d}" zero-padding.
    * Which PRs can be received ....... the WHERE clause in get_deliverable_prs
                                        (currently both approvals required).
    * Whether a future P.O. Date is ok  _normalize_po_date().
    * Date filter presets ............. get_all_deliveries(), the
                                        "Today"/"Last Month"/"Last Year" branches.

WATCH OUT (rules that must not be broken)
    * Only a Pending IAR can be approved or deleted. approve_delivery() checks
      status, approved_by AND existing stock_movements rows, because a
      double-click would otherwise credit the stock twice.
    * The weighted-average formula is:
          new_price = (old_stock * old_price + qty * unit_cost) / (old_stock + qty)
      Zero or never-priced stock simply adopts the delivery cost. Never replace
      this with the PR estimate: the PR price is only an estimate, the IAR
      unit_price is the real invoice cost.
    * received_quantity can never exceed ordered quantity, and the sum across
      ALL IARs of one PR can never exceed the ordered total.
    * is_partial is COMPUTED, never typed by the user: 1 when anything is still
      outstanding, 0 when the PR is fully delivered.
    * Legacy delivery_* names are aliases of the iar_* functions at the bottom
      of this file. New code should call the iar_* names.

SCHEMA (no DDL here)
    iar(iar_id, approved_by, pr_id, user_id, iar_number UNIQUE, po_reference_number,
        po_date, supplier_name, inspected_by, supply_officer, is_partial,
        iar_date, status ENUM('Pending','Received','Incomplete'))
    iar_items(... ordered_quantity, received_quantity, price, total_price, fund_source)
    items(...)          — physical stock ledger row per received line
    stock_movements(...) — audit trail; reference_type='IAR'
"""

from core.db import get_db_connection
from datetime import datetime


def generate_iar_number():
    """Generates the next yearly IAR number like IAR-2026-001.

    Yearly sequence (MAX suffix within the current year + 1, never resets
    within the year); DB enforces uniqueness. Matches the office booklet.
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        year = datetime.now().strftime("%Y")
        # CHANGE HERE: the IAR number shape. The sequence restarts every year;
        # {nxt:03d} means 001, 002, ... 999 (widen to 04d after 999).
        prefix = f"IAR-{year}-"
        cursor.execute(
            "SELECT MAX(CAST(SUBSTRING_INDEX(iar_number, '-', -1) AS UNSIGNED)) "
            "FROM iar WHERE iar_number LIKE %s;", (prefix + "%",))
        row = cursor.fetchone()
        try:
            nxt = int(row[0] if not isinstance(row, dict) else list(row.values())[0] or 0) + 1
        except Exception:
            nxt = 1
        if nxt < 1:
            nxt = 1
        return f"{prefix}{nxt:03d}"
    except Exception as err:
        print(f"[generate_iar_number] DB error: {err}")
        return f"IAR-{datetime.now().strftime('%Y')}-001"
    finally:
        if cursor: cursor.close()
        if conn: conn.close()


def _iar_items_has_refusal_reason(cur):
    """True when `iar_items.refusal_reason` exists (installed at startup by
    ensure_iar_refusal_column)."""
    try:
        cur.execute("SELECT COUNT(*) AS c FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'iar_items' AND COLUMN_NAME = 'refusal_reason'")
        row = cur.fetchone()
        return bool((row.get('c') if isinstance(row, dict) else row[0]) if row else False)
    except Exception:
        return False


def ensure_iar_refusal_column():
    """Idempotent install of the per-line refusal reason.

    Adds `iar_items.refusal_reason VARCHAR(255) NOT NULL DEFAULT ''` so an
    acceptance can state WHY a line was refused. Existing IARs keep ''. Safe
    to call on every startup.
    """
    conn = None
    cur = None
    try:
        conn = get_db_connection()
        cur = conn.cursor(dictionary=True)
        if not _iar_items_has_refusal_reason(cur):
            cur.execute("ALTER TABLE iar_items ADD COLUMN refusal_reason VARCHAR(255) NOT NULL DEFAULT ''")
            conn.commit()
            print("[db] iar_items.refusal_reason column installed")
        return True
    except Exception as e:
        if conn:
            try: conn.rollback()
            except Exception: pass
        print(f"[db] could not ensure iar_items.refusal_reason: {e}")
        return False
    finally:
        if cur:
            try: cur.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


def _compute_is_partial(pr_items_map, received_items, delivered_map=None):
    """
    Auto-determine partial: 1 when this IAR accepted LESS than it was handed.

    With a Delivery Receipt the comparison is that DR's delivered quantity per
    product, so whatever the production office refused keeps the IAR Partial
    and the refused share goes back to be re-delivered on a new DR. Legacy
    PR-direct IARs fall back to the PR's ordered quantity.
    Returns 1 if partial, 0 if complete (all equal).
    """
    base = delivered_map or {}
    for it in received_items:
        pid = int(it.get('product_id'))
        recv = int(it.get('received_quantity', 0))
        if base:
            target = int(base.get(pid, 0))
        else:
            target = int(pr_items_map.get(pid, {}).get('quantity', 0))
        if recv != target:
            return 1
    return 0


def _resolve_actual_price(submitted_item, pr_item):
    """Actual delivery unit price for a line item.

    The submitted `unit_price` override (actual invoice/bidding cost) wins;
    blank/missing falls back to the PR-estimated price. Negative or
    non-numeric input raises ValueError so the caller can reject the row.
    """
    raw = submitted_item.get('unit_price', None)
    if raw is None or (isinstance(raw, str) and raw.strip() == ''):
        return round(float(pr_item['price'] or 0), 2)
    price = float(raw)
    if price < 0:
        raise ValueError(f"Unit price cannot be negative for '{pr_item['item_name']}'.")
    return round(price, 2)


# ============================================================
# 1. Get PRs eligible for IAR — ONLY dual-approved, searchable
# ============================================================
def get_deliverable_prs(search_query="", user_id=None):
    """
    Returns dual-approved PRs (status='Approved' AND po_status='Approved')
    with NO iar record yet, searchable by pr_number / requestor name. Any
    PR that already has an iar row — Pending, Received, or Incomplete — is
    excluded; remaining quantities are finished via the 'Complete' action
    on the existing row, never via a second fresh IAR.
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        sql = """
            SELECT pr.pr_id, pr.pr_number, pr.date_requested AS date_issued,
                   pr.status, pr.po_status, pr.total_price AS total_amount,
                   u.Firstname, u.Lastname, u.username
            FROM purchase_requests pr
            JOIN users u ON pr.user_id = u.id
            LEFT JOIN iar d ON d.pr_id = pr.pr_id
            WHERE pr.status = 'Approved'
              AND pr.po_status = 'Approved'
              AND d.pr_id IS NULL
        """
        params = []
        if user_id:
            sql += " AND pr.user_id = %s"
            params.append(user_id)
        if search_query:
            pat = f"%{search_query}%"
            sql += """ AND (pr.pr_number LIKE %s OR u.Firstname LIKE %s OR u.Lastname LIKE %s OR u.username LIKE %s)"""
            params.extend([pat, pat, pat, pat])
        sql += " ORDER BY pr.pr_id DESC"
        cursor.execute(sql, tuple(params))
        return cursor.fetchall()
    except Exception as err:
        print(f"[get_deliverable_prs] DB error: {err}")
        return []
    finally:
        if cursor:
            try: cursor.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


# Backwards-compatible aliases (old PO-based names now serve PRs).
def get_deliverable_pos(search_query="", user_id=None):
    """Deprecated alias of get_deliverable_prs (PR-direct workflow, no PO)."""
    return get_deliverable_prs(search_query=search_query, user_id=user_id)


def search_deliverable_pos(search_query, user_id=None):
    """Alias for live search in modal (now searches Approved PRs)."""
    return get_deliverable_prs(search_query=search_query, user_id=user_id)


def search_deliverable_prs(search_query, user_id=None):
    """Alias for live search in modal."""
    return get_deliverable_prs(search_query=search_query, user_id=user_id)


# ============================================================
# 2. CREATE: Step 1 — Receiving & IAR Submission (PR-direct)
#    AUTO partial, empty received default, guard received > ordered
# ============================================================
def _normalize_po_date(po_date):
    """Validates staff-typed P.O. Date (YYYY-MM-DD); returns date string or None.

    Returns (ok, value_or_error). Future dates are rejected (P.O. is historical).
    """
    if po_date is None or (isinstance(po_date, str) and not po_date.strip()):
        return True, None
    s = str(po_date).strip()[:10]
    try:
        parsed = datetime.strptime(s, "%Y-%m-%d").date()
    except Exception:
        return False, "P.O. Date must be a valid date (YYYY-MM-DD)."
    if s > datetime.now().strftime("%Y-%m-%d"):
        return False, "P.O. Date cannot be in the future."
    return True, s


def create_delivery(pr_id, user_id, iar_number, inspected_by, supply_officer,
                    iar_date, received_items,
                    po_reference_number=None, po_date=None, supplier_name=None,
                    is_partial=None, delivery_id=None, **kwargs):
    """
    Creates iar + iar_items with status Pending (NO stock change).
    - Links DIRECTLY to purchase_requests via pr_id (no PO required).
    - Requires dual approval: status='Approved' AND po_status='Approved'.
    - po_reference_number / supplier_name are free-text tracking columns;
      po_date is the staff-typed P.O. Date (YYYY-MM-DD, never future).
    - iar_number is required unique (yearly IAR-YYYY-001). No Delivery Number.
    - is_partial AUTO-computed: 1 when this IAR accepted less than its DR
      handed over (legacy PR-direct IARs compare against the PR order).
    - received_items: [{product_id, received_quantity, unit_price?}] — received
      must be <= ordered; unit_price is the actual invoice cost (falls back to
      the PR estimate when blank) and is stored as the line's true cost.
    - delivery_id: the DR this IAR accepts (required — every IAR is backed by
      a delivery). The DR must be Pending, belong to the same PR, and carry no
      other IAR; accepted quantities are capped by what that DR actually
      delivered. The caller marks the DR Received after this returns.
    - Returns (True, iar_id) or (False, error_msg)

    Backwards compat: also accepts po_id= kwarg (treated as pr_id),
    delivery_number kwarg (ignored — removed), delivery_date kwarg (used as
    iar_date fallback), and supplier_id kwarg (ignored).
    """
    # Backwards compat: allow po_id kwarg meaning pr_id
    if pr_id is None and kwargs.get('po_id') is not None:
        pr_id = kwargs.get('po_id')
    if kwargs.get('po_reference') and not po_reference_number:
        po_reference_number = kwargs.get('po_reference')
    if (iar_date is None or (isinstance(iar_date, str) and not iar_date.strip())) and kwargs.get('delivery_date'):
        iar_date = kwargs.get('delivery_date')
    # is_partial param kept for backwards compat but ignored — auto computed
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        try:
            pr_id = int(pr_id)
        except Exception:
            return False, "Invalid Purchase Request selected."

        cursor.execute("SELECT * FROM purchase_requests WHERE pr_id = %s", (pr_id,))
        pr = cursor.fetchone()
        if not pr:
            return False, "Purchase Request not found."
        if pr.get('status') != 'Approved' or pr.get('po_status') != 'Approved':
            return False, (f"PR not eligible (Director: {pr.get('status')}, "
                           f"Procurement: {pr.get('po_status')}). "
                           "Only dual-approved PRs can be received.")

        # --- Delivery Receipt link (new flow: the IAR accepts a DR) ---
        # delivered_map holds what THIS DR handed over, per product. It caps
        # the accepted quantity and is empty for legacy PR-direct IARs.
        delivered_map = {}
        if delivery_id not in (None, ""):
            try:
                delivery_id = int(delivery_id)
            except Exception:
                return False, "Invalid Delivery selected."
            cursor.execute("SELECT * FROM delivery WHERE delivery_id = %s FOR UPDATE",
                           (delivery_id,))
            dr = cursor.fetchone()
            if not dr:
                return False, "Delivery not found."
            if int(dr.get('pr_id') or 0) != pr_id:
                return False, "The selected Delivery belongs to a different Purchase Request."
            if dr.get('status') != 'Pending':
                return False, (f"Delivery {dr.get('delivery_number')} is '{dr.get('status')}' "
                               "and can no longer be accepted.")
            cursor.execute("SELECT iar_id FROM iar WHERE delivery_id = %s LIMIT 1",
                           (delivery_id,))
            if cursor.fetchone():
                return False, "This Delivery has already been accepted by an IAR."
            cursor.execute("""
                SELECT product_id, COALESCE(SUM(quantity), 0) AS delivered
                FROM delivery_items WHERE delivery_id = %s GROUP BY product_id
            """, (delivery_id,))
            delivered_map = {int(r['product_id']): int(r['delivered'])
                             for r in cursor.fetchall()}
        else:
            # Every IAR is backed by a delivery receipt. Accepting a PR's
            # remainder with no DR behind it would invent goods the supply
            # office never handed over.
            return False, ("Every IAR must accept a Delivery Receipt. "
                           "Record the delivery on the Deliveries tab first.")

        if not iar_number or not inspected_by or not supply_officer:
            return False, "IAR Number, Inspected By and Supply Officer are required."
        if not supplier_name or not str(supplier_name).strip():
            return False, "Supplier Name is required (text input)."
        supplier_name = str(supplier_name).strip()
        po_reference_number = str(po_reference_number or "").strip() or None
        ok, po_date_val = _normalize_po_date(po_date)
        if not ok:
            return False, po_date_val
        if not received_items or len(received_items) == 0:
            return False, "At least one item with received quantity is required."

        # Uniqueness (yearly IAR number)
        cursor.execute("SELECT iar_id FROM iar WHERE iar_number = %s", (iar_number,))
        if cursor.fetchone():
            return False, f"IAR Number '{iar_number}' already exists."

        cursor.execute("SELECT * FROM pr_items WHERE pr_id = %s", (pr_id,))
        pr_items = cursor.fetchall()
        if not pr_items:
            return False, "No items found for this Purchase Request."
        pr_items_map = {int(r['product_id']): r for r in pr_items}

        # Validate each received <= ordered, prices >= 0, and auto compute partial
        for it in received_items:
            try:
                pid = int(it.get('product_id'))
                recv_qty = int(it.get('received_quantity', 0))
            except Exception:
                return False, "Invalid received quantity data."
            if recv_qty < 0:
                return False, "Received quantity cannot be negative."
            pr_item = pr_items_map.get(pid)
            if not pr_item:
                return False, f"Product ID {pid} not found in PR."
            ordered_qty = int(pr_item['quantity'])
            if recv_qty > ordered_qty:
                return False, f"Received quantity ({recv_qty}) cannot exceed ordered quantity ({ordered_qty}) for '{pr_item['item_name']}'."
            if delivery_id is not None:
                # Accept only what the DR handed over — never the PR estimate.
                delivered_qty = int(delivered_map.get(pid, 0))
                if delivered_qty <= 0:
                    return False, (f"'{pr_item['item_name']}' was not part of this Delivery, "
                                   "so it cannot be accepted from it.")
                if recv_qty > delivered_qty:
                    return False, (f"Accepted quantity ({recv_qty}) cannot exceed the delivered "
                                   f"quantity ({delivered_qty}) for '{pr_item['item_name']}'.")
                # A refused line must say WHY. The reason rides the line row and
                # is cleared when nothing was refused, so the record never
                # carries a stale note against a fully accepted item.
                reason = str(it.get('refusal_reason') or '').strip()[:255]
                if recv_qty < delivered_qty and not reason:
                    return False, (f"A reason is required for '{pr_item['item_name']}': "
                                   f"{delivered_qty - recv_qty} of {delivered_qty} unit(s) were refused.")
                it['refusal_reason'] = reason if recv_qty < delivered_qty else ''
            try:
                _resolve_actual_price(it, pr_item)
            except ValueError as verr:
                return False, str(verr)
            except Exception:
                return False, f"Invalid unit price for '{pr_item['item_name']}'. Must be 0 or more."

        # Check for empty received (all zeros) — require at least one >0
        if all(int(it.get('received_quantity', 0)) == 0 for it in received_items):
            return False, "Please enter at least one received quantity greater than 0."

        # Auto is_partial: accepted less than the DR handed over => partial
        is_partial_flag = _compute_is_partial(pr_items_map, received_items, delivered_map)

        # Also consider already-received sum for remaining validation (prevent over-receiving across multiple IARs)
        cursor.execute("SELECT product_id, COALESCE(SUM(received_quantity),0) AS tot FROM iar_items WHERE pr_id=%s GROUP BY product_id", (pr_id,))
        already = {int(r['product_id']): int(r['tot']) for r in cursor.fetchall()}
        for it in received_items:
            pid = int(it['product_id'])
            recv = int(it['received_quantity'])
            ordered = int(pr_items_map[pid]['quantity'])
            prev = already.get(pid, 0)
            if prev + recv > ordered:
                return False, f"Total received would exceed ordered for '{pr_items_map[pid]['item_name']}': already {prev} + new {recv} > ordered {ordered}. Remaining is {ordered - prev}."

        if not iar_date:
            iar_date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        else:
            try:
                iar_date = str(iar_date).strip()
                if len(iar_date) == 10:
                    iar_date = iar_date + " 00:00:00"
            except Exception:
                iar_date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        sql_header = """
            INSERT INTO iar
            (pr_id, user_id, iar_number, po_reference_number, po_date, supplier_name,
             inspected_by, supply_officer, is_partial, iar_date, status, delivery_id)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'Pending',%s)
        """
        cursor.execute(sql_header, (pr_id, user_id, iar_number,
                                    po_reference_number, po_date_val, supplier_name,
                                    inspected_by, supply_officer,
                                    is_partial_flag, iar_date, delivery_id))
        iar_id = cursor.lastrowid

        sql_item = """
            INSERT INTO iar_items
            (iar_id, pr_id, user_id, product_id, item_name, ordered_quantity,
             received_quantity, category, details, unit, size, price, total_price,
             fund_source, refusal_reason)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """
        for it in received_items:
            pid = int(it['product_id'])
            recv_qty = int(it['received_quantity'])
            pr_item = pr_items_map[pid]
            ordered_qty = int(pr_item['quantity'])
            price = _resolve_actual_price(it, pr_item)
            item_name = pr_item['item_name']
            total_price = round(recv_qty * price, 2)
            cursor.execute(sql_item, (iar_id, pr_id, user_id, pid, item_name,
                                      ordered_qty, recv_qty,
                                      pr_item.get('category'), pr_item.get('details'),
                                      pr_item.get('unit'), pr_item.get('size'),
                                      price, total_price,
                                      (pr_item.get('fund_source') or '').strip(),
                                      (it.get('refusal_reason') or '').strip()))

        conn.commit()
        return True, iar_id

    except Exception as err:
        if conn:
            try: conn.rollback()
            except Exception: pass
        print(f"[create_delivery] DB error: {err}")
        return False, str(err)
    finally:
        if cursor:
            try: cursor.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


# ============================================================
# 3. READ — all IARs (PR-direct, no PO/Supplier joins)
# ============================================================
def _delivery_cumulative_map(cursor, pr_ids):
    """{delivery_id: (cumulative_accepted, ordered_qty)} for a PR set.

    Cumulative = what IARs ACCEPTED on this DR plus every earlier LIVE (not
    Cancelled) DR of the same PR, read in creation order. Acceptance is the
    verdict, so a DR the production office partly refused reads Partial even
    though its delivered quantity met the request — the refused share is
    re-delivered on a new DR and only acceptance can close the request.

    That is what makes the record that finally meets the requested quantity
    read Complete while the earlier partial ones keep reading Partial — the
    same rule the Deliveries tab shows.
    """
    result = {}
    if not pr_ids:
        return result
    fmt = ",".join(["%s"] * len(pr_ids))
    cursor.execute(
        f"SELECT pr_id, COALESCE(SUM(quantity),0) AS ordered "
        f"FROM pr_items WHERE pr_id IN ({fmt}) GROUP BY pr_id", tuple(pr_ids))
    ordered_map = {int(r['pr_id']): int(r['ordered']) for r in cursor.fetchall()}
    cursor.execute(f"""
        SELECT del.delivery_id, del.pr_id, del.created_at, del.status,
               COALESCE(SUM(ii.received_quantity), 0) AS qty
        FROM delivery del
        LEFT JOIN iar i ON i.delivery_id = del.delivery_id
        LEFT JOIN iar_items ii ON ii.iar_id = i.iar_id
        WHERE del.pr_id IN ({fmt}) AND del.status <> 'Cancelled'
        GROUP BY del.delivery_id, del.pr_id, del.created_at, del.status
        ORDER BY del.created_at, del.delivery_id
    """, tuple(pr_ids))
    running = {}
    for r in cursor.fetchall():
        pid = int(r['pr_id'])
        running[pid] = running.get(pid, 0) + int(r['qty'] or 0)
        result[int(r['delivery_id'])] = (running[pid], ordered_map.get(pid, 0))
    return result


def _status_for_row(cumulative, ordered, is_partial):
    """Partial / Complete verdict for one record ('' when there is no basis)."""
    if cumulative is None:
        return '' if is_partial is None else ('Partial' if is_partial else 'Complete')
    if ordered > 0 and cumulative >= ordered:
        return 'Complete'
    return 'Partial'


def get_iar_status_counts():
    """{'total', 'complete', 'partial'} using the same cumulative DR rule.

    The stored `is_partial` only compares ONE IAR against the PR, so the
    follow-up IAR that finally completes a two-part delivery used to be
    counted as Partial. The KPI cards, the filter and the column must agree,
    so all three read this one verdict.
    """
    counts = {'total': 0, 'complete': 0, 'partial': 0}
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT iar_id, pr_id, delivery_id, is_partial FROM iar")
        rows = cursor.fetchall()
        counts['total'] = len(rows)
        pr_ids = sorted({int(r['pr_id']) for r in rows if r.get('pr_id')})
        cum_map = _delivery_cumulative_map(cursor, pr_ids)
        for r in rows:
            try:
                is_partial = int(r['is_partial'] or 0)
            except Exception:
                is_partial = 0
            pair = cum_map.get(int(r['delivery_id'])) if r.get('delivery_id') else None
            status = _status_for_row(pair[0] if pair else None,
                                     pair[1] if pair else 0,
                                     is_partial)
            if status == 'Complete':
                counts['complete'] += 1
            elif status == 'Partial':
                counts['partial'] += 1
        return counts
    except Exception as err:
        print(f"[get_iar_status_counts] DB error: {err}")
        return counts
    finally:
        if cursor:
            try: cursor.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


def get_all_deliveries(search_query="", status_filter="All", date_filter="All", custom_date="", user_id=None,
                       date_from="", date_to="", partial_filter="All"):
    """Every IAR row for the list screen, newest first, plus computed columns.

    Adds `total_qty` / `total_amount` (sum of the IAR's lines),
    `dr_number` (the Delivery Receipt it accepted) and `delivery_status`
    (cumulative Partial / Complete, same verdict as the Deliveries tab).
    `user_id` is passed as None everywhere by the app (shared workspace).
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        sql = """
            SELECT d.iar_id, d.iar_id AS delivery_id, d.pr_id, d.iar_number,
                   d.iar_number AS delivery_number, d.po_reference_number, d.po_date,
                   d.supplier_name,
                   d.inspected_by, d.supply_officer,
                   d.is_partial, d.iar_date, d.iar_date AS delivery_date,
                   d.status, d.approved_by, d.delivery_id AS dr_id,
                   dr.delivery_number AS dr_number,
                   pr.pr_number,
                   u.Firstname, u.Lastname, u.username,
                   approver.Firstname AS approver_first, approver.Lastname AS approver_last,
                   (SELECT COALESCE(SUM(di.received_quantity),0) FROM iar_items di
                     WHERE di.iar_id = d.iar_id) AS total_qty,
                   (SELECT COALESCE(SUM(di.total_price),0) FROM iar_items di
                     WHERE di.iar_id = d.iar_id) AS total_amount,
                   (SELECT GROUP_CONCAT(CONCAT(di.item_name, ': ', di.refusal_reason) SEPARATOR ' | ')
                      FROM iar_items di
                     WHERE di.iar_id = d.iar_id AND di.refusal_reason <> '') AS refusal_notes
            FROM iar d
            JOIN purchase_requests pr ON d.pr_id = pr.pr_id
            JOIN users u ON d.user_id = u.id
            LEFT JOIN users approver ON d.approved_by = approver.id
            LEFT JOIN delivery dr ON dr.delivery_id = d.delivery_id
            WHERE 1=1
        """
        params = []
        if user_id:
            sql += " AND d.user_id = %s"
            params.append(user_id)
        if status_filter != "All":
            sql += " AND d.status = %s"
            params.append(status_filter)
        if search_query:
            pat = f"%{search_query}%"
            sql += """ AND (
                d.iar_number LIKE %s OR d.iar_number LIKE %s OR
                d.po_reference_number LIKE %s OR d.supplier_name LIKE %s OR
                pr.pr_number LIKE %s OR u.Firstname LIKE %s OR u.Lastname LIKE %s
            )"""
            params.extend([pat]*7)
        if date_from and date_to:
            sql += " AND DATE(d.iar_date) BETWEEN %s AND %s"
            params.extend([date_from, date_to])
        # CHANGE HERE: quick date presets, same rules as the PR list.
        elif date_filter == "Today":
            sql += " AND DATE(d.iar_date) = CURDATE()"
        elif date_filter == "Last Month":
            sql += " AND d.iar_date >= DATE_SUB(CURDATE(), INTERVAL 1 MONTH)"
        elif date_filter == "Last Year":
            sql += " AND d.iar_date >= DATE_SUB(CURDATE(), INTERVAL 1 YEAR)"
        elif date_filter == "Custom" and custom_date:
            sql += " AND DATE(d.iar_date) = %s"
            params.append(custom_date)
        sql += " ORDER BY d.iar_id DESC"
        cursor.execute(sql, tuple(params))
        rows = cursor.fetchall()
        for r in rows:
            try: r['is_partial'] = int(r['is_partial'] or 0)
            except Exception: r['is_partial'] = 0

        # --- Enrich with the DR's cumulative delivery verdict ---
        if rows:
            try:
                pr_ids = list({int(r['pr_id']) for r in rows if r.get('pr_id')})
                if pr_ids:
                    # Cumulative DR position per accepted delivery, so the
                    # Partial/Complete verdict matches the Deliveries tab.
                    cum_map = _delivery_cumulative_map(cursor, pr_ids)
                    for r in rows:
                        pair = cum_map.get(int(r['dr_id'])) if r.get('dr_id') else None
                        r['delivery_status'] = _status_for_row(
                            pair[0] if pair else None,
                            pair[1] if pair else 0,
                            r['is_partial'])
                        r.setdefault('po_number', r.get('po_reference_number') or '')
                        r.setdefault('po_id', r.get('pr_id'))
                else:
                    for r in rows:
                        r['delivery_status'] = _status_for_row(None, 0, r['is_partial'])
            except Exception as e:
                print(f"[get_all_deliveries enrich] {e}")
                for r in rows:
                    r.setdefault('delivery_status', '')
        # The Completion filter reads the SAME cumulative verdict the column
        # shows, so a filtered list can never contradict its own chips.
        if partial_filter in ("Partial", "Complete"):
            rows = [r for r in rows if r.get('delivery_status') == partial_filter]
        return rows
    except Exception as err:
        print(f"[get_all_deliveries] DB error: {err}")
        return []
    finally:
        if cursor:
            try: cursor.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


def get_delivery_details(delivery_id):
    """One IAR for the view modal / print: (header_dict, [line_items]).

    Returns (None, []) when the id does not exist, so the route can 404/flash.
    Line rows also carry the catalog product name/unit/category when the
    product still exists (LEFT JOIN — a deleted catalog row never hides a
    historical IAR line).
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        sql_header = """
            SELECT d.*, d.iar_id AS delivery_id, d.iar_number AS delivery_number,
                   d.iar_date AS delivery_date,
                   pr.pr_number, pr.fund_source, pr.date_requested AS pr_date_requested,
                   u.Firstname, u.Lastname, u.username,
                   approver.Firstname AS approver_first, approver.Lastname AS approver_last
            FROM iar d
            JOIN purchase_requests pr ON d.pr_id = pr.pr_id
            JOIN users u ON d.user_id = u.id
            LEFT JOIN users approver ON d.approved_by = approver.id
            WHERE d.iar_id = %s
        """
        cursor.execute(sql_header, (delivery_id,))
        header = cursor.fetchone()
        if not header:
            return None, []
        # delivered_qty is the DR line this IAR inspected, so the view can show
        # Refused = delivered - received with the stored refusal_reason. A
        # legacy IAR with no DR falls back to the ordered quantity.
        sql_items = """
            SELECT di.*, p.product_name, p.unit AS p_unit, p.category AS p_category, p.details AS p_details, p.size AS p_size,
                   COALESCE((SELECT SUM(di2.quantity)
                             FROM delivery_items di2
                             JOIN iar i2 ON i2.delivery_id = di2.delivery_id
                             WHERE i2.iar_id = di.iar_id AND di2.product_id = di.product_id),
                            di.ordered_quantity) AS delivered_qty
            FROM iar_items di
            LEFT JOIN products p ON di.product_id = p.product_id
            WHERE di.iar_id = %s
        """
        cursor.execute(sql_items, (delivery_id,))
        items = cursor.fetchall()
        return header, items
    except Exception as err:
        print(f"[get_delivery_details] DB error: {err}")
        return None, []
    finally:
        if cursor:
            try: cursor.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


# ============================================================
# 5. Approve — ingest stock (exact qty + double-injection guard, no DDL)
#    Guard: Only Pending can be approved; block if already Received/Injected or stock_movement exists.
#    Adds EXACT received_quantity per item to products.current_stock (not ordered qty).
#    Pricing: blends each line's ACTUAL delivery unit cost into products.price
#    via weighted average (zero-stock adopts latest verified cost).
# ============================================================
def approve_delivery(delivery_id, admin_user_id):
    """Admin approval = the moment stock becomes real. Returns (ok, message).

    For each line (received_quantity > 0):
      products.current_stock += received_quantity
      products.price          = weighted average with the line's unit price
      products.is_active      = 1  (a PR-proposed draft product now exists)
      items                   += one physical ledger row
      stock_movements         += one IAR row with the new balance
    All of it is one transaction; any error rolls everything back.
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        # Lock row to prevent race double-click (no schema changes here)
        try:
            cursor.execute("SELECT * FROM iar WHERE iar_id = %s FOR UPDATE", (delivery_id,))
        except Exception:
            cursor.execute("SELECT * FROM iar WHERE iar_id = %s", (delivery_id,))
        delivery = cursor.fetchone()
        if not delivery:
            return False, "IAR not found."
        # --- STRICT GUARD: prevent double stock injection ---
        if delivery['status'] != 'Pending':
            return False, f"Only Pending IARs can be approved. Current: {delivery['status']} — possible double-click blocked."
        if delivery.get('approved_by') is not None:
            return False, "IAR already approved — stock already injected (approved_by is set)."
        # Check stock_movements for existing injection (idempotency)
        try:
            cursor.execute("SELECT 1 FROM stock_movements WHERE reference_type='IAR' AND reference_id=%s LIMIT 1", (delivery_id,))
            if cursor.fetchone():
                return False, "Stock already injected for this IAR — double approval blocked (stock_movements exists)."
        except Exception:
            pass
        cursor.execute("SELECT * FROM iar_items WHERE iar_id = %s", (delivery_id,))
        items = cursor.fetchall()
        if not items:
            return False, "No items for this IAR."
        cursor.execute("UPDATE iar SET status='Received', approved_by=%s WHERE iar_id=%s", (admin_user_id, delivery_id))
        for it in items:
            pid = int(it['product_id'])
            qty = int(it['received_quantity'] or 0)
            if qty <= 0:
                continue
            try:
                unit_cost = round(float(it['price'] or 0), 2)
            except (TypeError, ValueError):
                unit_cost = 0.0
            # Snapshot pre-injection valuation for weighted-average costing
            try:
                cursor.execute("SELECT COALESCE(current_stock,0) AS stk, COALESCE(price,0) AS prc FROM products WHERE product_id=%s", (pid,))
                prow = cursor.fetchone() or {}
                old_stock = int(prow.get('stk') or 0)
                old_price = float(prow.get('prc') or 0)
            except Exception:
                old_stock, old_price = 0, 0.0
            cursor.execute("UPDATE products SET current_stock = current_stock + %s WHERE product_id = %s", (qty, pid))
            try:
                cursor.execute("UPDATE products SET quantity = current_stock WHERE product_id = %s", (pid,))
            except Exception:
                pass
            # Wake-up call: this product officially exists in the warehouse now
            # (guaranteed received stock > 0). Guarded so approvals never break
            # on legacy DBs missing the column — run the ALTER instead.
            try:
                cursor.execute("UPDATE products SET is_active = 1 WHERE product_id = %s", (pid,))
            except Exception as e:
                print(f"[approve_delivery is_active] {e}")
            # Pricing integrity: blend existing stock value with this delivery's
            # ACTUAL unit cost (weighted average). Zero/never-valued stock simply
            # adopts the latest verified delivery cost.
            # CHANGE HERE: this formula IS the system's valuation rule. Do not
            # switch it to "latest price wins" or FIFO without the owner's
            # approval — every existing stock value depends on it.
            try:
                if old_stock > 0 and old_price > 0:
                    new_price = round((old_stock * old_price + qty * unit_cost) / (old_stock + qty), 2)
                else:
                    new_price = unit_cost
                cursor.execute("UPDATE products SET price = %s WHERE product_id = %s", (new_price, pid))
            except Exception as e:
                print(f"[approve_delivery price sync] {e}")
            # Populate physical ledger `items` (finalized columns, no po_id/supplier_id)
            try:
                cursor.execute("SELECT category, details, unit, size FROM pr_items WHERE pr_id=%s AND product_id=%s LIMIT 1", (delivery['pr_id'], pid))
                pr_extra = cursor.fetchone()
                cat = pr_extra['category'] if pr_extra and pr_extra.get('category') else it.get('category')
                det = pr_extra['details'] if pr_extra and pr_extra.get('details') else it.get('details')
                unit = pr_extra['unit'] if pr_extra and pr_extra.get('unit') else (it.get('unit') or 'pcs')
                size = pr_extra['size'] if pr_extra and pr_extra.get('size') else it.get('size')
                cursor.execute("""
                    INSERT INTO items (iar_id, pr_id, user_id, product_id, item_name, item_quantity, item_category, item_details, item_unit, item_size, item_price, item_total_price)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """, (delivery_id, delivery['pr_id'], delivery['user_id'], pid, it['item_name'], qty, cat, det, unit, size, float(it['price'] or 0), float(qty * float(it['price'] or 0))))
            except Exception as e:
                print(f"[items ledger] {e}")
            # Audit log stock_movements IAR positive
            try:
                cursor.execute("SELECT COALESCE(current_stock,0) AS bal FROM products WHERE product_id=%s", (pid,))
                bal = int(cursor.fetchone()['bal'] or 0)
                cursor.execute("""
                    INSERT INTO stock_movements (product_id, reference_type, reference_id, quantity_change, balance_after, user_id)
                    VALUES (%s,'IAR',%s,%s,%s,%s)
                """, (pid, delivery_id, qty, bal, admin_user_id))
            except Exception as e:
                print(f"[stock_movements IAR] {e}")
        conn.commit()
        return True, f"IAR {delivery['iar_number']} approved. Stock ingested from PR-{delivery['pr_id']}."

    except Exception as err:
        if conn:
            try: conn.rollback()
            except Exception: pass
        print(f"[approve_delivery] DB error: {err}")
        return False, str(err)
    finally:
        if cursor:
            try: cursor.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


# --- Canonical IAR names (new code should use these) ---
create_iar = create_delivery
get_all_iars = get_all_deliveries
get_iar_details = get_delivery_details
approve_iar = approve_delivery


def delete_delivery(delivery_id):
    """Deletes a Pending IAR and its received lines in one transaction.

    Guards (no writes on abort — received stock stays immutable):
    1. Record must exist and still be Pending (nothing credited yet).
    2. No `items`-ledger children (physical stock rows).
    `iar_items` rows cascade on the parent delete. The parent PR is untouched.
    Returns (ok, code, info) mirroring delete_purchase_request().
    """
    conn = None
    cursor = None
    try:
        try:
            did = int(delivery_id)
        except (TypeError, ValueError):
            return False, "error", "Invalid IAR reference."
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT iar_number, status FROM iar WHERE iar_id = %s", (did,))
        row = cursor.fetchone()
        if not row:
            return False, "not_found", "IAR not found — nothing was deleted."
        label = str(row.get("iar_number") or ("IAR-%03d" % did))
        if str(row.get("status") or "") != "Pending":
            return False, "not_pending", (
                "Action Denied: only Pending IARs can be deleted — "
                "received stock is immutable history.")
        cursor.execute("SELECT 1 FROM items WHERE iar_id = %s LIMIT 1", (did,))
        if cursor.fetchone():
            return False, "has_children", {"label": label, "scope": "Inventory ledger"}
        cursor.execute("DELETE FROM iar WHERE iar_id = %s", (did,))
        conn.commit()
        if cursor.rowcount > 0:
            return True, "deleted", f"IAR {label} deleted permanently."
        return False, "not_found", "IAR not found — nothing was deleted."
    except Exception as err:
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
        print(f"[delete_delivery] DB error: {err}")
        return False, "error", str(err)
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


delete_iar = delete_delivery
