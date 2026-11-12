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
    3. get_inventory_items() ...... the table rows (search/category/status)
    4. get_inventory_categories() . category dropdown options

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
    * Asset value is stock x unit price, computed per row. It is a snapshot,
      not history.
    * Functions never raise: a database problem returns zeros / an empty list
      so the page still renders.
"""

from core.db import get_db_connection

def _stock_expr():
    """The single definition of "stock on hand" used by every query here."""
    # CHANGE HERE: fallback order for the stock number. current_stock is the
    # real ledger; quantity is the legacy column; 0 means "never counted".
    return "COALESCE(p.current_stock, p.quantity, 0)"

def get_inventory_summary():
    """The Inventory KPI cards as a dict.

    total_unique ....... active products in the catalog
    total_asset_value .. sum of (stock x unit price)
    low_stock_count .... 0 < stock <= effective reorder threshold
    out_of_stock_count . stock == 0
    in_stock_count ..... stock > 0 (the other KPI card)
    """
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
        cur.execute("SELECT COUNT(*) AS total FROM products WHERE is_active = 1")
        total_unique = cur.fetchone()['total'] or 0
        cur.execute(f"""
            SELECT
                {stock_expr} AS cur_stock,
                p.category AS category,
                COALESCE(p.reorder_level, 10) AS reorder_lvl,
                p.price AS price
            FROM products p
            WHERE p.is_active = 1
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
            if stock > 0:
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
            except: pass
        if conn:
            try: conn.close()
            except: pass

def get_inventory_items(search_query="", category_filter="All", stock_status="All"):
    """Table rows for the Inventory page (and the print sheet).

    Every row carries: product identity, current_stock, reorder_level (already
    resolved from Settings), price, total_value and a derived stock_status
    ("In Stock" / "Low Stock" / "Out of Stock") used by the status badges
    and by the Reports inventory register.
    """
    conn=None; cur=None
    try:
        conn=get_db_connection()
        cur=conn.cursor(dictionary=True)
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
            except: r['current_stock']=0
            try: r['reorder_level']=int(effective_reorder_for(r.get('category'), thresholds))
            except:
                try: r['reorder_level']=int(r['reorder_level'] or 10)
                except: r['reorder_level']=10
            try: r['price']=float(r['price'] or 0)
            except: r['price']=0.0
            try: r['total_value']=float(r['total_value'] or 0)
            except: r['total_value']=0.0
            r['supplier_name'] = ""
            # derive status
            if r['current_stock']==0:
                r['stock_status']="Out of Stock"
            elif r['current_stock'] <= r['reorder_level']:
                r['stock_status']="Low Stock"
            else:
                r['stock_status']="In Stock"
        return rows
    except Exception as e:
        print(f"[get_inventory_items] {e}")
        return []
    finally:
        if cur:
            try: cur.close()
            except: pass
        if conn:
            try: conn.close()
            except: pass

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
            except: pass
        if conn:
            try: conn.close()
            except: pass
