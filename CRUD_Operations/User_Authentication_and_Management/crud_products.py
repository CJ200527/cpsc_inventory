"""crud_products.py — Product Catalog data layer.

WHAT THIS FILE DOES
    The products table: the master list of items the office keeps. It powers
    the Product page, every item-name datalist on the PR / IAR / Withdraw /
    Return forms, and the product pickers inside those modals.

WHO CALLS IT
    App.py: /admin/products and /staff/products (list), add/update/delete,
    /pr (item-name suggestions), /delivery (the picker), /withdraw and
    /returns (available-product pickers), crud_pr.py (draft product lookup).

FUNCTION MAP
    1. get_all_products_filtered ... the catalog table (search/date/category/stock)
    2. get_distinct_units ......... unit suggestions ("ream", "box", ...)
    3. get_distinct_funds ......... fund suggestions (per-row PR funds)
    4. get_distinct_values ........ GENERIC suggestion feed (allowlisted only)
    5. get_distinct_* ............ thin wrappers: supplier, inspector, officer,
                                    PO ref, department, purpose, received_by,
                                    reason, categories
    6. get_products_for_pr_picker . item datalist + "is this product established?"
    7. add_product ................ Admin-created catalog row (active at once)
    8. update_product ............. edit a catalog row
    9. delete_product ............. delete, unless a PR/history references it

DRAFT vs ESTABLISHED PRODUCTS (the key idea)
    A product can exist because Admin created it here (is_active = 1), or
    because a PR line proposed it (is_active = 0 - a DRAFT). A draft becomes
    active when an IAR approval receives stock for it.
    "Established" means it already has history: it appears in iar_items or in
    the lines of an Approved/Completed PR. Established rows are immutable -
    PR saves never rewrite their specs or price.

SUGGESTION DATALISTS
    get_distinct_values() runs raw column names inside an f-string, so it must
    stay behind the `allow` dictionary. Never pass an unvalidated table/column
    into it - that would be SQL injection.

CHANGE HERE
    * What the catalog lists ......... WHERE 1=1 in get_all_products_filtered;
                                      note it lists drafts too (no is_active gate).
    * Stocked / Unstocked meaning .... the stock_filter branches.
    * Picker rows ................... get_products_for_pr_picker(available_only=…).
    * Suggestion sources ............ the `allow` dict in get_distinct_values.

WATCH OUT
    * add_product() always inserts is_active = 1 and zero stock. Admin-created
      products appear in Inventory immediately as "Out of Stock".
    * delete_product() refuses when the product is in a Pending PR or has ANY
      history. Three other deletes in the app share this (ok, code, info) shape.
    * No DDL here; the products schema is final.
"""

from core.db import get_db_connection


def get_all_products_filtered(search_query="", date_filter="All", custom_date="", date_from="", date_to="",
                              category_filter="All", stock_filter="All"):
    """Catalog table rows for the Product page (drafts included).

    CHANGE HERE: the stock buckets. "Stocked" = current_stock > 0,
    "Unstocked" = everything else. This is deliberately NOT the reorder-based
    In Stock / Low Stock used by Inventory.
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        sql = """
            SELECT p.product_id,
                   p.product_name, p.category, p.details, p.unit, p.size, p.price,
                   p.quantity, p.current_stock, p.created_at
            FROM products p
            WHERE 1=1
        """
        params = []
        if search_query:
            pat = f"%{search_query}%"
            sql += """ AND (
                p.product_id LIKE %s OR p.product_name LIKE %s OR p.category LIKE %s
                OR p.details LIKE %s OR p.unit LIKE %s OR p.size LIKE %s
            )"""
            params.extend([pat] * 6)
        if date_from and date_to:
            sql += " AND DATE(p.created_at) BETWEEN %s AND %s"
            params.extend([date_from, date_to])
        if category_filter and category_filter != "All":
            sql += " AND p.category = %s"
            params.append(category_filter)
        if stock_filter == "Stocked":
            sql += " AND COALESCE(p.current_stock, p.quantity, 0) > 0"
        elif stock_filter == "Unstocked":
            sql += " AND COALESCE(p.current_stock, p.quantity, 0) <= 0"
        if date_filter == "Today":
            sql += " AND DATE(p.created_at) = CURDATE()"
        elif date_filter == "Last Month":
            sql += " AND p.created_at >= DATE_SUB(CURDATE(), INTERVAL 1 MONTH)"
        elif date_filter == "Last Year":
            sql += " AND p.created_at >= DATE_SUB(CURDATE(), INTERVAL 1 YEAR)"
        elif date_filter == "Custom" and custom_date:
            sql += " AND DATE(p.created_at) = %s"
            params.append(custom_date)
        sql += " ORDER BY p.product_id DESC;"
        cursor.execute(sql, tuple(params))
        return cursor.fetchall()
    except Exception as err:
        print(f"[get_all_products] DB error: {err}")
        try:
            if cursor: cursor.close()
            if conn: conn.close()
        except Exception: pass
        return []
    finally:
        if cursor is not None:
            try: cursor.close()
            except Exception: pass
        if conn is not None:
            try: conn.close()
            except Exception: pass

get_all_products = get_all_products_filtered


SUGGESTION_LIMIT = 100

# Starter hints shown before anything has been typed. The saved values join
# them, and the case-insensitive merge keeps "PCS" from appearing beside "pcs".
DEFAULT_UNITS = ("pcs", "box", "ream", "kg", "liter", "pack", "unit", "set")
DEFAULT_SIZES = ("Small", "Medium", "Large", "Extra Large", "Standard",
                 "A4", "A3", "Letter", "Legal", "500ml", "1L")


def _clean_values(rows, limit=SUGGESTION_LIMIT):
    """Trim, drop blanks, collapse case duplicates, alpha-sort.

    One saved option per spelling that differs in letters only: "Gaisano" and
    "gaisano" are the SAME suggestion (the first spelling seen is kept), while
    "Gaisano Main" and "Gaisano Grand" stay separate. Suggestion-only memory —
    never auto-fill, never validation.
    """
    seen = {}
    for row in rows or ():
        value = row.strip() if isinstance(row, str) else ""
        if not value:
            continue
        key = value.casefold()
        if key not in seen:
            seen[key] = value
    return sorted(seen.values(), key=lambda s: s.casefold())[:limit]


def _union_values(*lists, limit=SUGGESTION_LIMIT):
    """Merge several suggestion lists into ONE case-insensitive vocabulary.

    That merge is what lets Delivery and IAR share supplier / PO / name
    options, and what lets a Return reason show the Withdraw purposes that
    repeat it. Order matters: the earlier list keeps its spelling.
    """
    merged = []
    for values in lists:
        merged.extend(values or ())
    return _clean_values(merged, limit)


def get_distinct_units():
    """Units typed into the product catalog or a PR line (PR unit datalist)."""
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        units = list(DEFAULT_UNITS)
        for sql in ("SELECT unit FROM products WHERE unit IS NOT NULL AND unit != ''",
                    "SELECT unit FROM pr_items WHERE unit IS NOT NULL AND unit != ''"):
            try:
                cursor.execute(sql)
                units.extend(row[0] for row in cursor.fetchall())
            except Exception:
                pass
        return _clean_values(units)
    except Exception as err:
        print(f"[get_distinct_units] DB error: {err}")
        return list(DEFAULT_UNITS)
    finally:
        if cursor is not None:
            try: cursor.close()
            except Exception: pass
        if conn is not None:
            try: conn.close()
            except Exception: pass


def get_distinct_funds():
    """Unique non-empty fund sources for the PR per-row fund datalist.

    Reads pr_items.fund_source first, unions the legacy
    purchase_requests.fund_source header so old values survive until the
    header column is retired. Type-new + pick-existing.
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        funds = set()
        try:
            cursor.execute("SELECT DISTINCT fund_source FROM pr_items "
                           "WHERE fund_source IS NOT NULL AND fund_source != ''")
            for row in cursor.fetchall():
                funds.add(row[0])
        except Exception:
            pass
        try:
            cursor.execute("SELECT DISTINCT fund_source FROM purchase_requests "
                           "WHERE fund_source IS NOT NULL AND fund_source != ''")
            for row in cursor.fetchall():
                funds.add(row[0])
        except Exception:
            pass
        return _clean_values(funds)
    except Exception as err:
        print(f"[get_distinct_funds] DB error: {err}")
        return []
    finally:
        if cursor is not None:
            try: cursor.close()
            except Exception: pass
        if conn is not None:
            try: conn.close()
            except Exception: pass


def get_distinct_values(table, column, limit=100):
    """Generic suggestion feed: unique non-empty values of one column.

    Suggestion-only memory for free-typed header boxes (never auto-fill,
    never validation). table/column must be in the allowlist below, so
    callers can never inject SQL. Returns an alpha-sorted list (cap 100).
    """
    # CHANGE HERE: the allowlist is the SQL-injection guard AND the list of
    # boxes that get "remember what I typed" suggestions. Add a new table /
    # column pair here (and nowhere else) to give a field a datalist.
    allow = {
        "iar": ("supplier_name", "inspected_by", "supply_officer",
                "po_reference_number"),
        "delivery": ("supplier_name", "po_number", "received_by"),
        "withdraw": ("department", "purpose", "received_by"),
        "return": ("department", "reason"),
    }
    cols = allow.get(table)
    if not cols or column not in cols:
        return []
    try:
        limit = max(1, min(int(limit), 500))
    except (TypeError, ValueError):
        limit = 100
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            f"SELECT DISTINCT `{column}` FROM `{table}` "
            f"WHERE `{column}` IS NOT NULL AND `{column}` != '' "
            f"ORDER BY `{column}` ASC LIMIT {limit}")
        return _clean_values([row[0] for row in cursor.fetchall()], limit)
    except Exception as err:
        print(f"[get_distinct_values:{table}.{column}] DB error: {err}")
        return []
    finally:
        if cursor is not None:
            try: cursor.close()
            except Exception: pass
        if conn is not None:
            try: conn.close()
            except Exception: pass


def get_distinct_suppliers():
    """Supplier names from BOTH documents (DR + IAR share one vocabulary).

    The Delivery Receipt and the IAR ask for the same suppliers, so a name
    typed on either form must appear on both. One case-insensitive merge,
    never two separate lists — that is what stops "Gaisano" and "gaisano"
    from showing up as two choices.
    """
    return _union_values(get_distinct_values("delivery", "supplier_name"),
                         get_distinct_values("iar", "supplier_name"))


def get_distinct_inspected_by():
    """People who handle the goods: IAR inspector + DR receiving staff.

    Both boxes share the `inspected-options` datalist, so their names are one
    vocabulary for the same reason as the suppliers above.
    """
    return _union_values(get_distinct_values("delivery", "received_by"),
                         get_distinct_values("iar", "inspected_by"))


def get_distinct_supply_officers():
    """Previously typed supply-officer names (suggestion feed)."""
    return get_distinct_values("iar", "supply_officer")


def get_distinct_po_refs():
    """P.O. reference numbers from BOTH documents (DR + IAR share one list)."""
    return _union_values(get_distinct_values("delivery", "po_number"),
                         get_distinct_values("iar", "po_reference_number"))


def get_distinct_departments():
    """Previously typed departments across Withdraw + Return (one vocabulary)."""
    return _union_values(get_distinct_values("withdraw", "department"),
                         get_distinct_values("return", "department"))


def _withdraw_item_purposes():
    """Line-level withdraw purposes, falling back to the legacy slip header."""
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT purpose FROM `withdraw_items` "
            "WHERE purpose IS NOT NULL AND purpose != ''")
        return [row[0] for row in cursor.fetchall()]
    except Exception:
        return get_distinct_values("withdraw", "purpose")
    finally:
        if cursor is not None:
            try: cursor.close()
            except Exception: pass
        if conn is not None:
            try: conn.close()
            except Exception: pass


def get_distinct_purposes():
    """Withdraw purposes + Return reasons, as ONE vocabulary.

    Purpose is per line since 2026-11-14, so `withdraw_items.purpose` is the
    real source. Return reasons join it because the same wording ("Repair",
    "For office use") is typed on both forms — the owner asked for one list
    rather than two that slowly drift apart.
    """
    return _union_values(_withdraw_item_purposes(),
                         get_distinct_values("return", "reason"))


def get_distinct_received_by():
    """Previously typed received-by names (suggestion feed)."""
    return get_distinct_values("withdraw", "received_by")


def get_distinct_reasons():
    """Return reasons + Withdraw purposes, as ONE vocabulary.

    The mirror of `get_distinct_purposes()`: typing "Repair" on a Return Slip
    offers the purposes already used on the RIS, and vice versa.
    """
    return _union_values(get_distinct_values("return", "reason"),
                         _withdraw_item_purposes())


def get_distinct_sizes():
    """Product sizes typed into the catalog or a PR line (size datalist)."""
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        sizes = list(DEFAULT_SIZES)
        for sql in ("SELECT size FROM products WHERE size IS NOT NULL AND size != ''",
                    "SELECT size FROM pr_items WHERE size IS NOT NULL AND size != ''"):
            try:
                cursor.execute(sql)
                sizes.extend(row[0] for row in cursor.fetchall())
            except Exception:
                pass
        return _clean_values(sizes)
    except Exception as err:
        print(f"[get_distinct_sizes] DB error: {err}")
        return list(DEFAULT_SIZES)
    finally:
        if cursor is not None:
            try: cursor.close()
            except Exception: pass
        if conn is not None:
            try: conn.close()
            except Exception: pass


def get_distinct_categories():
    """Unique non-empty product categories for the catalog filter (no
    is_active gate — the catalog lists drafts too)."""
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT DISTINCT category FROM products WHERE category IS NOT NULL AND category != '' ORDER BY category ASC")
        return [row[0] for row in cursor.fetchall()]
    except Exception as err:
        print(f"[get_distinct_categories] DB error: {err}")
        return []
    finally:
        if cursor is not None:
            try: cursor.close()
            except Exception: pass
        if conn is not None:
            try: conn.close()
            except Exception: pass


def get_products_for_pr_picker(available_only=False):
    """Master Catalog list for the PR item-name datalist, with history flag.

    is_established is TRUE when the product appears in ANY iar_items
    row or in pr_items tied to an Approved/Completed PR (locked history);
    FALSE when it only exists in Pending PRs (editable draft product).
    available_only=True restricts to warehouse-real stock
    (is_active = 1 AND current_stock > 0) for the Withdraw picker —
    the PR picker itself must keep drafts, so it calls with False.
    No DDL — SELECT only.
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        where = "WHERE p.is_active = 1 AND COALESCE(p.current_stock, 0) > 0" if available_only else ""
        cursor.execute(f"""
            SELECT p.product_id, p.product_name, p.category, p.unit,
                   p.size, p.details, p.price, p.is_active,
                   COALESCE(p.current_stock, 0) AS stock,
                   COALESCE(p.reorder_level, 10) AS reorder,
                    CASE WHEN EXISTS (
                         SELECT 1 FROM iar_items di
                         WHERE di.product_id = p.product_id
                     ) OR EXISTS (
                        SELECT 1 FROM pr_items pri
                        JOIN purchase_requests pr ON pri.pr_id = pr.pr_id
                        WHERE pri.product_id = p.product_id
                          AND pr.status IN ('Approved', 'Completed')
                    ) THEN 1 ELSE 0 END AS is_established
            FROM products p
            {where}
            ORDER BY p.product_name ASC
        """)
        rows = cursor.fetchall()
        # Surface the effective Settings threshold (category > global) as the
        # picker reorder snapshot; legacy per-row value kept only as fallback.
        try:
            from crud_settings import get_reorder_thresholds, effective_reorder_for
            thresholds = get_reorder_thresholds()
            for prow in rows:
                try:
                    prow["reorder"] = int(effective_reorder_for(prow.get("category"), thresholds))
                except Exception:
                    pass
        except Exception:
            pass
        return rows
    except Exception as err:
        print(f"[get_products_for_pr_picker] DB error: {err}")
        return []
    finally:
        if cursor is not None:
            try: cursor.close()
            except Exception: pass
        if conn is not None:
            try: conn.close()
            except Exception: pass


def add_product(supplier_id=None, product_name="", category="General", details="", unit="pcs", size="N/A", price=0.00, quantity=0, **kwargs):
    """supplier_id ignored (no supplier column in finalized products table)."""
    # Backwards compat: allow add_product(product_name, ...) positional shifts
    if isinstance(supplier_id, str) and product_name == "":
        # Called as add_product(product_name, category, ...) without supplier
        product_name, category = supplier_id, product_name or "General"
    conn = None; cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        # Direct Admin insert bypasses the PR phase → immediately active.
        cursor.execute("""
            INSERT INTO products (product_name, category, details, unit, size, price, quantity, current_stock, is_active)
            VALUES (%s,%s,%s,%s,%s,%s,0,0,1)
        """, (product_name, category, details, unit, size, price))
        conn.commit()
        return True
    except Exception as err:
        print(f"[add_product] DB error: {err}")
        return False
    finally:
        if cursor is not None:
            try: cursor.close()
            except Exception: pass
        if conn is not None:
            try: conn.close()
            except Exception: pass


def update_product(product_id, supplier_id=None, product_name="", category="General", details="", unit="pcs", size="N/A", price=0.00, quantity=0, **kwargs):
    """supplier_id ignored (no supplier column in finalized products table)."""
    if isinstance(supplier_id, str) and product_name == "":
        product_name, category = supplier_id, product_name or "General"
    conn = None; cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE products SET product_name=%s, category=%s, details=%s, unit=%s, size=%s, price=%s
            WHERE product_id=%s
        """, (product_name, category, details, unit, size, price, product_id))
        conn.commit()
        return cursor.rowcount > 0
    except Exception as err:
        print(f"[update_product] DB error: {err}")
        return False
    finally:
        if cursor is not None:
            try: cursor.close()
            except Exception: pass
        if conn is not None:
            try: conn.close()
            except Exception: pass


def delete_product(product_id):
    """Deletes a catalog product unless it is protected by live references.

    Safety checks (no DDL — SELECT guards only, nothing is altered on abort):
    1. Pending-PR lock: linked to pr_items of a Pending PR → abort with a
       flash-ready denial (ghosts a live request otherwise).
    2. History lock: referenced by any pr_items, iar_items, the items
       inventory ledger, withdraw_items, or return_items → abort for the
       branded warning modal.
    Returns (ok, code, info):
      (True,  "deleted",    success message),
      (False, "pending_pr", denial message for flash),
      (False, "referenced", {"label": "PRD-001 — Name", "scope": "..."}),
      (False, "not_found",  message),
      (False, "error",      message).
    """
    conn = None; cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            pid = int(product_id)
        except (TypeError, ValueError):
            return False, "error", "Invalid product reference."
        cursor.execute("SELECT product_name FROM products WHERE product_id = %s",
                       (pid,))
        row = cursor.fetchone()
        if not row:
            return False, "not_found", "Product not found — nothing was deleted."
        label = f"PRD-{pid:03d} — {row[0]}"
        # Ghost-data guard FIRST: a draft tied to a live Pending PR must stay.
        cursor.execute("""
            SELECT 1 FROM pr_items pri
            JOIN purchase_requests pr ON pri.pr_id = pr.pr_id
            WHERE pri.product_id = %s AND pr.status = 'Pending'
            LIMIT 1
        """, (pid,))
        if cursor.fetchone():
            return False, "pending_pr", (
                "Action Denied: This product is currently active in a pending "
                "Purchase Request.")
        history_checks = [
            ("pr_items", "Purchase Request"),
            ("iar_items", "IAR"),
            ("items", "Inventory ledger"),
            ("withdraw_items", "Withdrawal"),
            ("return_items", "Return"),
        ]
        for table, scope in history_checks:
            cursor.execute(f"SELECT 1 FROM {table} WHERE product_id = %s LIMIT 1",
                           (pid,))
            if cursor.fetchone():
                return False, "referenced", {"label": label, "scope": scope}
        cursor.execute("DELETE FROM products WHERE product_id=%s", (pid,))
        conn.commit()
        if cursor.rowcount > 0:
            return True, "deleted", f"Product {label} deleted."
        return False, "not_found", "Product not found — nothing was deleted."
    except Exception as err:
        print(f"[delete_product] DB error: {err}")
        return False, "error", str(err)
    finally:
        if cursor is not None:
            try: cursor.close()
            except Exception: pass
        if conn is not None:
            try: conn.close()
            except Exception: pass
