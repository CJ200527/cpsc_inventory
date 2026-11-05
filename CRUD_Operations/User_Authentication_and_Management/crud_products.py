"""crud_products.py — Product Catalog (finalized schema)
Products table has NO supplier linkage (supplier captured as free-text
deliveries.supplier_name). No DDL in this module.
"""

from core.db import get_db_connection


def get_all_products_filtered(search_query="", date_filter="All", custom_date="", date_from="", date_to="",
                              category_filter="All", stock_filter="All"):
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
        except: pass
        return []
    finally:
        if cursor is not None:
            try: cursor.close()
            except: pass
        if conn is not None:
            try: conn.close()
            except: pass

get_all_products = get_all_products_filtered


def get_distinct_units():
    """Unique non-empty units for the PR unit datalist (type-new + pick-existing)."""
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT DISTINCT unit FROM products WHERE unit IS NOT NULL AND unit != '' ORDER BY unit ASC")
        return [row[0] for row in cursor.fetchall()]
    except Exception as err:
        print(f"[get_distinct_units] DB error: {err}")
        return []
    finally:
        if cursor is not None:
            try: cursor.close()
            except: pass
        if conn is not None:
            try: conn.close()
            except: pass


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
        return sorted(funds)
    except Exception as err:
        print(f"[get_distinct_funds] DB error: {err}")
        return []
    finally:
        if cursor is not None:
            try: cursor.close()
            except: pass
        if conn is not None:
            try: conn.close()
            except: pass


def get_distinct_values(table, column, limit=100):
    """Generic suggestion feed: unique non-empty values of one column.

    Suggestion-only memory for free-typed header boxes (never auto-fill,
    never validation). table/column must be in the allowlist below, so
    callers can never inject SQL. Returns an alpha-sorted list (cap 100).
    """
    allow = {
        "iar": ("supplier_name", "inspected_by", "supply_officer",
                "po_reference_number"),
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
        return [row[0] for row in cursor.fetchall()]
    except Exception as err:
        print(f"[get_distinct_values:{table}.{column}] DB error: {err}")
        return []
    finally:
        if cursor is not None:
            try: cursor.close()
            except: pass
        if conn is not None:
            try: conn.close()
            except: pass


def get_distinct_suppliers():
    """Previously typed IAR supplier names (suggestion feed)."""
    return get_distinct_values("iar", "supplier_name")


def get_distinct_inspected_by():
    """Previously typed inspector names (suggestion feed)."""
    return get_distinct_values("iar", "inspected_by")


def get_distinct_supply_officers():
    """Previously typed supply-officer names (suggestion feed)."""
    return get_distinct_values("iar", "supply_officer")


def get_distinct_po_refs():
    """Previously typed P.O. reference numbers (suggestion feed)."""
    return get_distinct_values("iar", "po_reference_number")


def get_distinct_departments():
    """Previously typed departments across Withdraw + Return (one vocabulary)."""
    seen = set(get_distinct_values("withdraw", "department"))
    seen.update(get_distinct_values("return", "department"))
    return sorted(seen)


def get_distinct_purposes():
    """Previously typed withdrawal purposes (suggestion feed)."""
    return get_distinct_values("withdraw", "purpose")


def get_distinct_received_by():
    """Previously typed received-by names (suggestion feed)."""
    return get_distinct_values("withdraw", "received_by")


def get_distinct_reasons():
    """Previously typed return reasons (suggestion feed)."""
    return get_distinct_values("return", "reason")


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
            except: pass
        if conn is not None:
            try: conn.close()
            except: pass


def get_suppliers_list():
    """Deprecated: supplier table removed (supplier is free-text on deliveries)."""
    return []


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
            except: pass
        if conn is not None:
            try: conn.close()
            except: pass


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
            except: pass
        if conn is not None:
            try: conn.close()
            except: pass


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
            except: pass
        if conn is not None:
            try: conn.close()
            except: pass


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
            except: pass
        if conn is not None:
            try: conn.close()
            except: pass
