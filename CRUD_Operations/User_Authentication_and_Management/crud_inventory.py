"""crud_inventory.py — Inventory Ledger reads (stock on hand and its value).

WHAT THIS FILE DOES
    Everything the Inventory page displays. It only READS: stock changes happen
    in crud_delivery.approve_delivery (adding), crud_withdrawal (taking out) and
    crud_returns (putting back). Here we only count and value what is there.

WHO CALLS IT
    App.py: /inventory and /admin/inventory (Admin and Staff), /inventory/print,
    the dashboards' Inventory Snapshot card, and the Reports inventory register.

FUNCTION MAP
    1. _stock_expr() .............. the ONE definition of "current stock"
    2. get_inventory_summary() .... the four KPI cards (unique, asset value,
                                    low, out of stock)
    3. get_inventory_items() ...... the table rows (search/category/status),
                                    plus the opt-in Delivered / Withdrawn /
                                    Returned ledger aggregates and the
                                    flow filter (delivered/withdrawn/returned)
    4. get_inventory_categories() . category dropdown options
    5. get_product_history() ...... the documents behind one product's three
                                    flow totals (the Product History window)

WHY "CURRENT STOCK" COMES FROM A FUNCTION
    products has two quantity columns: `quantity` (legacy, set when a product
    was first encoded) and `current_stock` (the real ledger maintained by every
    stock movement). `_stock_expr()` returns "COALESCE(current_stock, quantity, 0)",
    i.e. prefer the ledger, fall back to the old column, never NULL.
    Change it in ONE place and every screen follows.

REORDER = "WHEN DO I BUY MORE?"
    The threshold is NOT read from products.reorder_level alone. It comes from
    Settings (Global, or a category override) through
    crud_settings.effective_reorder_for(). products.reorder_level is only the
    last-resort fallback. That is why changing a threshold on the Settings page
    instantly changes Low Stock here and in the bell — nothing is written to
    the products table.

CHANGE HERE
    * Fallback reorder number ....... the `or 10` / `COALESCE(p.reorder_level, 10)`
                                      below (used only when Settings cannot be read).
    * What counts as Low Stock ...... `0 < stock <= reorder` in
                                      get_inventory_items()/get_inventory_summary().
    * What "Needs Attention" means .. its branch in the stock_status filter.
    * List order .................... "ORDER BY p.product_id DESC".

WATCH OUT
    * Only `is_active = 1` products are listed. A PR-proposed draft
      (is_active = 0) stays hidden until an IAR approval wakes it.
    * The Inventory page and its print sheet pass received_only=True, so a
      product typed on the Products page stays OUT of the ledger until an
      approved IAR has moved stock for it. The dashboards, the PR picker and
      the withdraw/return pickers do NOT pass it — they need the whole
      catalog.
    * Asset value is stock x unit price, computed per row. It is a snapshot,
      not history.
    * The Delivered/Withdrawn/Returned columns are NOT stored on products:
      they are summed from the signed `stock_movements` ledger and only read
      when include_flow/flow_filter is passed. The dashboards' snapshot
      calls pass neither, so their query cost is unchanged.
    * The flow filter and the Product History window both read that SAME
      ledger, so a tab's rows always add up to the number that opened it.
    * Functions never raise: a database problem returns zeros / an empty list
      so the page still renders.
"""

from core.db import get_db_connection

def _stock_expr():
    """The single definition of "stock on hand" used by every query here."""
    # CHANGE HERE: fallback order for the stock number. current_stock is the
    # real ledger; quantity is the legacy column; 0 means "never counted".
    return "COALESCE(p.current_stock, p.quantity, 0)"

def get_inventory_summary(received_only=False):
    """The Inventory KPI cards as a dict.

    total_unique ....... active products in the catalog
    total_asset_value .. sum of (stock x unit price)
    low_stock_count .... 0 < stock <= effective reorder threshold
    out_of_stock_count . stock == 0
    in_stock_count ..... stock > effective reorder threshold (the other KPI
                         card), so In + Low + Out partition total_unique and
                         the card agrees with the ledger's "In Stock" filter

    received_only=True counts ONLY products that entered through an approved
    IAR (a positive 'IAR' movement), because the Inventory page mirrors its
    table: nothing is "in inventory" until acceptance. The dashboards call it
    without the flag and keep reading the whole active catalog.
    """
    received_gate = ""
    if received_only:
        received_gate = ("""
            AND EXISTS (SELECT 1 FROM stock_movements sm
                        WHERE sm.product_id = p.product_id
                          AND sm.reference_type = 'IAR'
                          AND sm.quantity_change > 0)""")
    conn=None; cur=None
    try:
        conn=get_db_connection()
        cur=conn.cursor(dictionary=True)
        try:
            from crud_settings import get_reorder_thresholds, effective_reorder_for
            thresholds = get_reorder_thresholds()
        except Exception:
            thresholds = {"global": 10, "consumables": 10, "tools": 5, "equipment": 5}
            def effective_reorder_for(category, thresholds=None):
                return 10
        stock_expr = _stock_expr()
        cur.execute("SELECT COUNT(*) AS total FROM products p WHERE p.is_active = 1"
                    + received_gate)
        total_unique = cur.fetchone()['total'] or 0
        cur.execute(f"""
            SELECT
                {stock_expr} AS cur_stock,
                p.category AS category,
                COALESCE(p.reorder_level, 10) AS reorder_lvl,
                p.price AS price
            FROM products p
            WHERE p.is_active = 1{received_gate}
        """)
        rows=cur.fetchall()
        low=out=in_stock=0
        asset=0.0
        for r in rows:
            stock = int(r['cur_stock'] or 0)
            try:
                reorder = int(effective_reorder_for(r.get('category'), thresholds))
            except Exception:
                reorder = int(r['reorder_lvl'] or 10)
            price = float(r['price'] or 0)
            asset += stock * price
            # CHANGE HERE: the Low/Out boundaries used by the KPI cards.
            if stock == 0:
                out+=1
            elif 0 < stock <= reorder:
                low+=1
            else:
                in_stock+=1
        return {
            "total_unique": total_unique,
            "total_asset_value": asset,
            "low_stock_count": low,
            "out_of_stock_count": out,
            "in_stock_count": in_stock
        }
    except Exception as e:
        print(f"[get_inventory_summary] {e}")
        return {"total_unique":0,"total_asset_value":0,"low_stock_count":0,"out_of_stock_count":0,"in_stock_count":0}
    finally:
        if cur:
            try: cur.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass

def get_inventory_items(search_query="", category_filter="All", stock_status="All",
                        returned_only=False, include_flow=False, flow_filter="all",
                        received_only=False):
    """Table rows for the Inventory page (and the print sheet).

    Every row carries: product identity, current_stock, reorder_level (already
    resolved from Settings), price, total_value and a derived stock_status
    ("In Stock" / "Low Stock" / "Out of Stock") used by the status badges
    and by the Reports inventory register.

    received_only=True keeps only products that have a positive 'IAR' ledger
    movement, i.e. stock that actually arrived through an ACCEPTED delivery.
    A catalog entry created on the Products page is therefore invisible here
    until its first IAR approval — the ledger lists what was received, never
    what was merely typed. It implies include_flow (the test is the same
    Delivered aggregate the columns show).

    include_flow=True adds the ledger aggregates the Inventory table shows:
    total_delivered (approved IAR receipts), total_withdrawn (approved RIS
    issuances), total_returned (both return conditions) and
    returned_unserviceable (the broken-goods slice of that total).

    flow_filter narrows the list to products whose matching total is above
    zero: "delivered", "withdrawn" or "returned". Anything else (including the
    default "all") keeps every row. returned_only=True is the legacy spelling
    of flow_filter="returned". Any flow filter implies include_flow. All three
    extra behaviours are OPT-IN so the dashboards' snapshot queries and the
    PR/withdraw pickers stay unchanged.
    """
    conn=None; cur=None
    try:
        conn=get_db_connection()
        cur=conn.cursor(dictionary=True)
        # CHANGE HERE: the flow filter vocabulary shared by the UI and routes.
        flow_filter = (flow_filter or "all").strip().lower()
        if returned_only and flow_filter == "all":
            flow_filter = "returned"
        if flow_filter not in ("delivered", "withdrawn", "returned"):
            flow_filter = "all"
        include_flow = bool(include_flow or flow_filter != "all" or received_only)
        stock_expr = _stock_expr()
        sql = f"""
            SELECT
                p.product_id,
                p.product_name,
                p.category,
                p.details,
                p.unit,
                p.size,
                p.price,
                {stock_expr} AS current_stock,
                COALESCE(p.reorder_level, 10) AS reorder_level,
                ({stock_expr} * p.price) AS total_value
            FROM products p
            WHERE p.is_active = 1
        """
        params=[]
        if search_query:
            pat=f"%{search_query}%"
            sql += """ AND (
                p.product_name LIKE %s OR p.category LIKE %s OR p.details LIKE %s
                OR p.unit LIKE %s OR p.product_id LIKE %s
            )"""
            params.extend([pat]*5)
        if category_filter and category_filter != "All":
            sql += " AND p.category = %s"
            params.append(category_filter)
        sql += " ORDER BY p.product_id DESC"
        cur.execute(sql, tuple(params))
        rows=cur.fetchall()
        try:
            from crud_settings import get_reorder_thresholds, effective_reorder_for
            thresholds = get_reorder_thresholds()
        except Exception:
            thresholds = {"global": 10, "consumables": 10, "tools": 5, "equipment": 5}
            def effective_reorder_for(category, thresholds=None):
                return 10
        # Apply stock_status filter in Python (safer, avoids complex HAVING)
        # CHANGE HERE: the four filter buckets offered by the Inventory page.
        if stock_status != "All":
            filtered=[]
            for r in rows:
                stock=int(r['current_stock'] or 0)
                try:
                    reorder=int(effective_reorder_for(r.get('category'), thresholds))
                except Exception:
                    reorder=int(r['reorder_level'] or 10)
                if stock_status=="In Stock" and stock > reorder:
                    filtered.append(r)
                elif stock_status=="Low Stock" and 0 < stock <= reorder:
                    filtered.append(r)
                elif stock_status=="Out of Stock" and stock==0:
                    filtered.append(r)
                elif stock_status=="Needs Attention" and stock <= reorder:
                    filtered.append(r)
            rows=filtered
        # Normalize types (reorder_level surfaced = effective Settings threshold)
        for r in rows:
            try: r['current_stock']=int(r['current_stock'] or 0)
            except Exception: r['current_stock']=0
            try: r['reorder_level']=int(effective_reorder_for(r.get('category'), thresholds))
            except Exception:
                try: r['reorder_level']=int(r['reorder_level'] or 10)
                except Exception: r['reorder_level']=10
            try: r['price']=float(r['price'] or 0)
            except Exception: r['price']=0.0
            try: r['total_value']=float(r['total_value'] or 0)
            except Exception: r['total_value']=0.0
            r['supplier_name'] = ""
            # derive status
            if r['current_stock']==0:
                r['stock_status']="Out of Stock"
            elif r['current_stock'] <= r['reorder_level']:
                r['stock_status']="Low Stock"
            else:
                r['stock_status']="In Stock"
        # ---- Ledger aggregates (opt-in): Delivered / Withdrawn / Returned ----
        # Delivered and Withdrawn read the SIGNED stock ledger (IAR +,
        # Withdrawal -). Returned counts APPROVED return DOCUMENTS instead of
        # movement sums: since 2026-12-08 a direct broken-equipment return
        # WRITES OFF stock (movement 'Return-WriteOff', NEGATIVE change), so a
        # ledger sum would net the column toward zero and make the count lie.
        if include_flow:
            cur.execute("""
                SELECT sm.product_id,
                       SUM(CASE WHEN sm.reference_type = 'IAR' AND sm.quantity_change > 0
                                THEN sm.quantity_change ELSE 0 END) AS delivered,
                       SUM(CASE WHEN sm.reference_type = 'Withdrawal' AND sm.quantity_change < 0
                                THEN -sm.quantity_change ELSE 0 END) AS withdrawn
                FROM stock_movements sm
                GROUP BY sm.product_id
            """)
            flow = {int(f['product_id']): f for f in (cur.fetchall() or [])}
            cur.execute("""
                SELECT ri.product_id,
                       SUM(ri.returned_quantity) AS returned,
                       SUM(CASE WHEN ri.condition_status = 'Unserviceable'
                                THEN ri.returned_quantity ELSE 0 END) AS returned_unserv
                FROM return_items ri
                JOIN `return` r ON r.return_id = ri.return_id
                WHERE r.status = 'Approved' AND ri.product_id IS NOT NULL
                GROUP BY ri.product_id
            """)
            returned_docs = {int(f['product_id']): f for f in (cur.fetchall() or [])}
            merged=[]
            for r in rows:
                f = flow.get(int(r['product_id'])) or {}
                rd = returned_docs.get(int(r['product_id'])) or {}
                r['total_delivered'] = int(f.get('delivered') or 0)
                r['total_withdrawn'] = int(f.get('withdrawn') or 0)
                r['total_returned'] = int(rd.get('returned') or 0)
                r['returned_unserviceable'] = int(rd.get('returned_unserv') or 0)
                # CHANGE HERE: what an active flow filter keeps.
                if flow_filter != "all" and r['total_%s' % flow_filter] <= 0:
                    continue
                # The ledger lists what was RECEIVED on an accepted IAR; a
                # catalog entry with no delivery yet is not inventory.
                if received_only and r['total_delivered'] <= 0:
                    continue
                merged.append(r)
            rows = merged
        return rows
    except Exception as e:
        print(f"[get_inventory_items] {e}")
        return []
    finally:
        if cur:
            try: cur.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass

def get_inventory_categories():
    """Distinct categories of active products, for the category filter dropdown."""
    conn=None; cur=None
    try:
        conn=get_db_connection()
        cur=conn.cursor()
        cur.execute("SELECT DISTINCT category FROM products WHERE is_active = 1 AND category IS NOT NULL AND category != '' ORDER BY category ASC")
        return [row[0] for row in cur.fetchall()]
    except Exception:
        return []
    finally:
        if cur:
            try: cur.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass

def _iso_date(value):
    """Render a DATE/DATETIME as YYYY-MM-DD (the window formats it for display)."""
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d")
    return str(value or "")[:10]

def get_product_history(product_id):
    """Documents behind one product's Delivered / Withdrawn / Returned totals.

    Delivered and Withdrawn read the signed `stock_movements` rows (joined back
    to the IAR / RIS that wrote them). Returned reads APPROVED return
    DOCUMENTS, because a direct broken-equipment return writes stock off with a
    negative movement and cannot be summed like a restock. A tab's rows always
    add up to the Inventory column that opened the window, and a Pending
    document (which has moved no stock) appears in neither.

    Returns None when the product does not exist (the route answers 404) and
    an empty-history shape when it exists but has never moved.
    """
    conn=None; cur=None
    try:
        pid=int(product_id)
    except (TypeError, ValueError):
        return None
    try:
        conn=get_db_connection()
        cur=conn.cursor(dictionary=True)
        cur.execute(f"""
            SELECT p.product_id, p.product_name, p.category, p.unit,
                   {_stock_expr()} AS current_stock
            FROM products p
            WHERE p.product_id = %s
        """, (pid,))
        product = cur.fetchone()
        if not product:
            return None
        # ---- Delivered: one row per IAR receipt of this product ----
        cur.execute("""
            SELECT sm.movement_id, sm.reference_id AS doc_id,
                   i.iar_number AS number, i.iar_date AS rec_date,
                   i.supplier_name AS party, ABS(sm.quantity_change) AS qty,
                   i.status AS status
            FROM stock_movements sm
            JOIN iar i ON i.iar_id = sm.reference_id
            WHERE sm.product_id = %s AND sm.reference_type = 'IAR'
              AND sm.quantity_change > 0
            ORDER BY i.iar_date DESC, sm.movement_id DESC
        """, (pid,))
        delivered = cur.fetchall() or []
        # ---- Withdrawn: one row per RIS issuance of this product ----
        cur.execute("""
            SELECT sm.movement_id, sm.reference_id AS doc_id,
                   w.ris_number AS number, w.date_requested AS rec_date,
                   w.department AS party, ABS(sm.quantity_change) AS qty,
                   w.status AS status,
                   (SELECT GROUP_CONCAT(DISTINCT wi.purpose SEPARATOR ' | ')
                      FROM withdraw_items wi
                     WHERE wi.withdraw_id = w.withdraw_id
                       AND wi.product_id = sm.product_id) AS purpose
            FROM stock_movements sm
            JOIN `withdraw` w ON w.withdraw_id = sm.reference_id
            WHERE sm.product_id = %s AND sm.reference_type = 'Withdrawal'
              AND sm.quantity_change < 0
            ORDER BY w.date_requested DESC, sm.movement_id DESC
        """, (pid,))
        withdrawn = cur.fetchall() or []
        # ---- Returned: APPROVED return documents, one row per return line ----
        # Document-based on purpose (2026-12-08): a direct broken-equipment
        # return writes stock OFF ('Return-WriteOff', negative change), so a
        # ledger read would either miss it or net it against restocks. Every
        # tab total must equal the ledger column that opened the window.
        cur.execute("""
            SELECT r.return_id AS doc_id,
                   r.return_number AS number, r.date_returned AS rec_date,
                   r.department AS party, ri.returned_quantity AS qty,
                   r.status AS status, ri.condition_status
            FROM return_items ri
            JOIN `return` r ON r.return_id = ri.return_id
            WHERE ri.product_id = %s AND r.status = 'Approved'
            ORDER BY r.date_returned DESC, r.return_id DESC
        """, (pid,))
        returned = cur.fetchall() or []
        for rows in (delivered, withdrawn, returned):
            for row in rows:
                try: row['qty'] = int(row.get('qty') or 0)
                except (TypeError, ValueError): row['qty'] = 0
                row['date'] = _iso_date(row.get('rec_date'))
                row.pop('rec_date', None)
        try: product['current_stock'] = int(product.get('current_stock') or 0)
        except (TypeError, ValueError): product['current_stock'] = 0
        product['product_name'] = product.get('product_name') or ""
        return {
            "product": product,
            "delivered": delivered,
            "withdrawn": withdrawn,
            "returned": returned,
            "totals": {
                "delivered": sum(r['qty'] for r in delivered),
                "withdrawn": sum(r['qty'] for r in withdrawn),
                "returned": sum(r['qty'] for r in returned),
            },
        }
    except Exception as e:
        print(f"[get_product_history] {e}")
        return None
    finally:
        if cur:
            try: cur.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass

