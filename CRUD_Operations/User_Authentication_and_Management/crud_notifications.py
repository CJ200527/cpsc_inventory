"""crud_notifications.py — header bell counts (single shared source).

Returns pending-action rows for the notification bell on every dashboard:
each item carries label + count + filtered-list URL. Only rows with
count > 0 are returned. Admin alone sees the user-approval row; every
other row reflects the shared workspace (identical for both roles).
No DDL — SELECT COUNT(*) only.

The result is cached per role for `NOTIF_CACHE_SECONDS` (default 10s) because
`_inject_notif` runs on EVERY authenticated render and the low-stock row scans
the whole products table. Any state-changing request clears the cache
(App.py's after_request), so a saved record is reflected on the next page
without waiting for the TTL. Set NOTIF_CACHE_SECONDS=0 to disable.
"""

import os
import threading
import time

from core.db import get_db_connection

_CACHE = {}
_CACHE_LOCK = threading.Lock()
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
            cursor.execute("SELECT category, COALESCE(current_stock, quantity, 0) AS stock "
                           "FROM products WHERE is_active = 1")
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
            n = one("SELECT COUNT(*) FROM products WHERE is_active = 1 "
                    "AND COALESCE(current_stock, quantity, 0) <= COALESCE(reorder_level, 10)")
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
