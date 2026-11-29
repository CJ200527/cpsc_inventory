"""crud_notifications.py — header bell counts (single shared source).

WHAT THIS FILE DOES
    Produces the rows inside the notification bell in the page header: one row
    per pending queue ("Purchase Requests pending director action", "Items
    needing attention", …) with a count and a link to that filtered list.
    Rows with a count of 0 are skipped, so an empty bell really means "nothing
    to do".

WHO CALLS IT
    * App.py `_inject_notif()` — a context processor, so it runs on EVERY
      authenticated page render and the bell is available everywhere.
    * App.py's `after_request` — calls `clear_notification_cache()` so a saved
      record shows up in the bell on the very next page, without waiting.

FUNCTION MAP
    get_notification_counts()  -> the public entry point: (items, total)
    clear_notification_cache() -> empties the per-role cache after any write
    _cache_ttl()               -> reads NOTIF_CACHE_SECONDS, default 10 seconds
    _compute_counts()          -> the actual SELECT COUNT(*) work

CHANGE HERE
    * which queues appear / their wording / their destination
      -> the `items.append({...})` calls inside `_compute_counts`
    * how long a count may be stale -> `DEFAULT_CACHE_SECONDS`, or the
      `NOTIF_CACHE_SECONDS` environment variable (0 turns the cache off)
    * the admin-only row -> the `if role == "Admin":` block

WATCH OUT
    * Only Admin sees the user-approval row. Every other row is team-wide, so
      both roles see the same numbers (shared workspace doctrine).
    * A database failure returns None and is NEVER cached — a one-off blip must
      not stick to the bell for the rest of the TTL.
    * Callers receive COPIES of the cached rows. Do not hand out the cached
      dicts themselves; a template could mutate them and poison the cache.
    * The low-stock count uses the read-time Settings thresholds
      (`effective_reorder_for`). It never writes `products.reorder_level`.
"""

import os
import threading
import time

from core.db import get_db_connection

_CACHE = {}
_CACHE_LOCK = threading.Lock()
# CHANGE HERE: how many seconds a bell count may be reused before re-querying.
# Raise it if the bell feels slow; lower it if counts feel stale. 0 = no cache.
DEFAULT_CACHE_SECONDS = 10.0


def _cache_ttl():
    raw = (os.environ.get("NOTIF_CACHE_SECONDS") or "").strip()
    if not raw:
        return DEFAULT_CACHE_SECONDS
    try:
        return max(0.0, float(raw))
    except ValueError:
        return DEFAULT_CACHE_SECONDS


def clear_notification_cache():
    """Drop every cached role. Called after any POST/PUT/PATCH/DELETE."""
    with _CACHE_LOCK:
        _CACHE.clear()


def get_notification_counts(role="Staff"):
    """Returns (items, total). Item: {label, count, url}. Cache-aware."""
    key = str(role or "Staff")
    ttl = _cache_ttl()
    now = time.monotonic()
    if ttl > 0:
        with _CACHE_LOCK:
            hit = _CACHE.get(key)
        if hit and hit[0] > now:
            # Copies only: the template must never be able to mutate the cache.
            return [dict(item) for item in hit[1]], hit[2]
    result = _compute_counts(key)
    if result is None:
        return [], 0
    items, total = result
    if ttl > 0:
        with _CACHE_LOCK:
            _CACHE[key] = (now + ttl, [dict(item) for item in items], total)
    return items, total


def _compute_counts(role="Staff"):
    """Live counts, or None when the database call failed (never cached)."""
    items = []
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        def one(sql, args=()):
            cursor.execute(sql, args)
            row = cursor.fetchone()
            try:
                return int(row[0] if not isinstance(row, dict) else list(row.values())[0] or 0)
            except Exception:
                return 0

        if role == "Admin":
            # CHANGE HERE: admin-only bell row. Staff must never be told about
            # accounts waiting for approval — they cannot act on them anyway.
            n = one("SELECT COUNT(*) FROM users WHERE Approved_By = 0 OR Approved_By IS NULL")
            if n > 0:
                items.append({"label": "User accounts pending approval", "count": n,
                              "url": "/admin/users"})

        n = one("SELECT COUNT(*) FROM purchase_requests WHERE status = 'Pending'")
        if n > 0:
            items.append({"label": "Purchase Requests pending director action", "count": n,
                          "url": "/pr?status_filter=Pending"})
        n = one("SELECT COUNT(*) FROM purchase_requests WHERE status = 'Approved' "
                "AND COALESCE(po_status, 'Pending') = 'Pending'")
        if n > 0:
            items.append({"label": "Purchase Requests pending procurement decision", "count": n,
                          "url": "/pr?status_filter=Approved&po_status_filter=Pending"})
        n = one("SELECT COUNT(*) FROM iar WHERE status = 'Pending'")
        if n > 0:
            items.append({"label": "IARs awaiting receiving", "count": n,
                          "url": "/delivery?status_filter=Pending"})
        n = one("SELECT COUNT(*) FROM `withdraw` WHERE status = 'Pending'")
        if n > 0:
            items.append({"label": "Requisitions pending issuance", "count": n,
                          "url": "/withdraw?status_filter=Pending"})
        n = one("SELECT COUNT(*) FROM `return` WHERE status = 'Pending'")
        if n > 0:
            items.append({"label": "Return slips pending processing", "count": n,
                          "url": "/returns?status_filter=Pending"})
        try:
            from crud_settings import get_reorder_thresholds, effective_reorder_for
            thresholds = get_reorder_thresholds()
            # The queue links to the Inventory ledger's "Needs Attention"
            # filter, so it counts the SAME rows: items that actually entered
            # through an accepted IAR (a catalog entry never received is not
            # stock, and the filtered link would land on an empty table).
            cursor.execute("SELECT category, COALESCE(current_stock, quantity, 0) AS stock "
                           "FROM products p WHERE p.is_active = 1 "
                           "AND EXISTS (SELECT 1 FROM stock_movements sm "
                           "            WHERE sm.product_id = p.product_id "
                           "              AND sm.reference_type = 'IAR' "
                           "              AND sm.quantity_change > 0)")
            n = 0
            for prow in (cursor.fetchall() or []):
                try:
                    cat = prow[0] if not isinstance(prow, dict) else prow.get("category")
                    stock = prow[1] if not isinstance(prow, dict) else prow.get("stock", 0)
                    if int(stock or 0) <= int(effective_reorder_for(cat, thresholds)):
                        n += 1
                except Exception:
                    continue
        except Exception:
            n = one("SELECT COUNT(*) FROM products p WHERE p.is_active = 1 "
                    "AND COALESCE(current_stock, quantity, 0) <= COALESCE(reorder_level, 10) "
                    "AND EXISTS (SELECT 1 FROM stock_movements sm "
                    "            WHERE sm.product_id = p.product_id "
                    "              AND sm.reference_type = 'IAR' "
                    "              AND sm.quantity_change > 0)")
        if n > 0:
            inv_url = ("/admin/inventory?stock_status=Needs+Attention"
                       if role == "Admin" else "/inventory?stock_status=Needs+Attention")
            items.append({"label": "Items needing attention (low & out of stock)", "count": n,
                          "url": inv_url})

        total = sum(i["count"] for i in items)
        return items, total
    except Exception as err:
        print(f"[get_notification_counts] DB error: {err}")
        return None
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
