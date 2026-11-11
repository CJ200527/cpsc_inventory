"""crud_audit.py — append-only audit trail (M5).

WHAT THIS FILE DOES
    Writes one row per security-relevant event into the `audit_log` table, and
    reads that table back for the two audit screens (the Admin `/admin/audit`
    page and the per-module "Activity" modal that every working page can open).

WHO CALLS IT
    * App.py's `after_request` hook  -> generic rows for every POST/PUT/PATCH/DELETE
    * App.py's login / logout routes -> `auth.login.success`, `auth.login.failed`,
                                        `auth.login.throttled`, `auth.logout`
    * the `/admin/audit` route       -> `get_audit_rows` / `get_audit_count` /
                                        `get_audit_summary`
    * the `/audit/events` JSON route -> the same readers, filtered by `area`

FUNCTION MAP (top to bottom)
    ensure_audit_table()  -> creates `audit_log` once at startup (safe to re-run)
    record_event()        -> appends ONE row; never raises
    _action_label()       -> "admin_approve_user_action" -> "Admin approve user"
    _entity_label()       -> "pr_id" -> "Purchase request"
    _clip()               -> trims a value to the column width before INSERT
    _audit_where()        -> builds the shared WHERE clause for every read
    get_audit_rows()      -> newest-first rows (with friendly labels added)
    get_audit_count()     -> COUNT(*) for the same filter
    get_audit_summary()   -> the four KPI numbers on /admin/audit

CHANGE HERE
    * the column widths / indexes of the table  -> `AUDIT_DDL` below
    * the wording on the viewer                 -> `_AUDIT_ACTION_LABELS` and
                                                   `_AUDIT_ENTITY_LABELS`
    * how long a "recent" period is             -> `_audit_where()`
    * which paths belong to which module's modal -> `AUDIT_AREAS`
    * how many rows a module modal shows        -> `_MODULE_AUDIT_LIMIT` in App.py

WATCH OUT
    * `record_event()` MUST never raise. A failed log write must never turn a
      successful approval into a 500 error — every path in it catches and prints.
    * The audit trail is append-only: nothing in this file issues UPDATE or
      DELETE. Keep it that way, the history is evidence.
    * `AUDIT_AREAS` deliberately has NO `users` entry. The Users page has no
      audit button, and the `/audit/events` endpoint answers 400 for an unknown
      area, so Staff cannot read admin user-management events by editing the URL.
    * `get_audit_rows()` must keep its `" LIMIT %s"` + `int(limit)` shape: a
      test pins it, and the module modal relies on a capped newest-first slice.
"""

from core.db import get_db_connection

# CHANGE HERE: the shape of the audit table itself. The VARCHAR widths here are
# mirrored by the `_clip(...)` calls in `record_event` below — if you widen a
# column, widen the matching `_clip` limit too, or long text is still cut short.
# `IF NOT EXISTS` means editing this string never alters an existing table; a
# real schema change needs a separate migration script.
AUDIT_DDL = """
CREATE TABLE IF NOT EXISTS audit_log (
    log_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    user_id INT NULL,
    username VARCHAR(100) NULL,
    role VARCHAR(20) NULL,
    action VARCHAR(80) NOT NULL,
    entity VARCHAR(40) NULL,
    entity_id VARCHAR(64) NULL,
    detail VARCHAR(1000) NULL,
    ip VARCHAR(45) NULL,
    method VARCHAR(10) NULL,
    path VARCHAR(255) NULL,
    status INT NULL,
    INDEX idx_audit_created (created_at),
    INDEX idx_audit_action (action),
    INDEX idx_audit_user (user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

# CHANGE HERE: the friendly wording shown in the viewer's Action column.
# Anything not listed is auto-prettified from the action name, so this list only
# needs the events you want to phrase yourself.
_AUDIT_ACTION_LABELS = {
    "auth.login.success": "Signed in",
    "auth.login.failed": "Sign-in failed",
    "auth.login.throttled": "Sign-in throttled",
    "auth.logout": "Signed out",
}

_AUDIT_ENTITY_LABELS = {
    "pr_id": "Purchase request",
    "iar_id": "IAR",
    "delivery_id": "IAR",
    "withdraw_id": "Withdrawal",
    "return_id": "Return",
    "product_id": "Product",
    "target_id": "Record",
    "user_id": "User",
}


def _action_label(action):
    """Human caption for an audit action, e.g. `admin_approve_user_action`."""
    raw = (action or "").strip()
    if not raw:
        return "—"
    if raw in _AUDIT_ACTION_LABELS:
        return _AUDIT_ACTION_LABELS[raw]
    text = raw[:-7] if raw.endswith("_action") else raw
    return text.replace("_", " ").replace(".", " ").strip().capitalize() or raw


def _entity_label(entity):
    raw = (entity or "").strip()
    return _AUDIT_ENTITY_LABELS.get(raw, raw.replace("_", " ").capitalize() or "—")



def _clip(value, limit):
    """Trim to the column width so a long path/detail can never abort the insert."""
    if value is None:
        return None
    text = str(value)
    return text[:limit]


def ensure_audit_table():
    """Create `audit_log` if missing. Returns True on success, never raises."""
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(AUDIT_DDL)
        conn.commit()
        return True
    except Exception as err:
        print(f"[audit] could not ensure audit_log: {err}")
        return False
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


def record_event(action, user_id=None, username=None, role=None, entity=None,
                 entity_id=None, detail=None, ip=None, method=None, path=None,
                 status=None):
    """Append one audit row. Returns True when written; never raises."""
    if not action:
        return False
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO audit_log
                (user_id, username, role, action, entity, entity_id, detail,
                 ip, method, path, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                user_id,
                _clip(username, 100),
                _clip(role, 20),
                _clip(action, 80),
                _clip(entity, 40),
                _clip(entity_id, 64),
                _clip(detail, 1000),
                _clip(ip, 45),
                _clip(method, 10),
                _clip(path, 255),
                status,
            ),
        )
        conn.commit()
        return True
    except Exception as err:
        print(f"[audit] write failed for {action}: {err}")
        return False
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


# CHANGE HERE: the period buttons offered on the audit screens. Add a new
# short name here AND a matching `elif period == ...` branch in `_audit_where`
# below, otherwise the new button silently behaves like "all".
PERIODS = ("all", "today", "7d", "30d")
# CHANGE HERE: the category tabs offered on /admin/audit. Same rule — add the
# name here and a branch in `_audit_where`.
CATEGORIES = ("all", "auth", "data")

# One entry per working module. `paths` are matched as `path = X OR path LIKE
# 'X/%'`; a bare prefix LIKE would make `/pr` capture `/products` and `/po`
# capture `/products`. `actions` exists for Stock Inventory, whose stock truth
# is written by the IAR / withdrawal / return approvals rather than by a route
# under `/inventory` (the inventory screens themselves only read).
# CHANGE HERE: to give a NEW page its own Activity button, add an entry here
# (a short key, a display label, and the URL prefixes it should collect), then
# wire the button in that template and pass the same key through `audit_area`.
# `users` is deliberately missing — see WATCH OUT in the file header.
AUDIT_AREAS = {
    "pr": {"label": "Purchase Requests",
           "paths": ("/pr", "/admin/pr", "/po", "/admin/po", "/reports/pr")},
    "iar": {"label": "Inspection & Acceptance (IAR)",
            "paths": ("/delivery", "/reports/iar")},
    "withdraw": {"label": "Withdrawals (RIS)",
                 "paths": ("/withdraw", "/reports/withdraw")},
    "return": {"label": "Returns",
               "paths": ("/returns", "/reports/return")},
    "inventory": {"label": "Stock Inventory",
                  "paths": ("/inventory", "/reports/inventory",
                            "/reports/stock-movement"),
                  "actions": ("approve_delivery_action", "complete_delivery_action",
                              "approve_withdrawal_action", "approve_return_action")},
    "product": {"label": "Products",
                "paths": ("/admin/products", "/products")},
}


def get_area_label(area):
    """Display label for a known area, or '' for an unknown one."""
    return (AUDIT_AREAS.get(area) or {}).get("label", "")


def _audit_where(search="", period="all", category="all", area="", hide_auth=False):
    """Build the shared WHERE clause; unknown values degrade to All.

    Filter validation lives here so every reader — the admin page, the module
    modal and its count — narrows by exactly the same rule. `hide_auth` is the
    staff rule: the same rows as an admin minus the sign-in/sign-out family.
    """
    period = period if period in PERIODS else "all"
    category = category if category in CATEGORIES else "all"
    where = []
    params = []
    # CHANGE HERE: how far back "Last 7 days" / "Last 30 days" really reach.
    # INTERVAL 6 DAY counts today as one of the seven, so do not change it to 7.
    if period == "today":
        where.append("created_at >= CURDATE()")
    elif period == "7d":
        where.append("created_at >= DATE_SUB(CURDATE(), INTERVAL 6 DAY)")
    elif period == "30d":
        where.append("created_at >= DATE_SUB(CURDATE(), INTERVAL 29 DAY)")
    if category == "auth":
        where.append("action LIKE %s")
        params.append("auth.%")
    elif category == "data":
        where.append("action NOT LIKE %s")
        params.append("auth.%")
    spec = AUDIT_AREAS.get(area or "")
    if spec:
        terms = []
        for prefix in spec.get("paths", ()):
            terms.append("(path = %s OR path LIKE %s)")
            params.extend((prefix, prefix + "/%"))
        for action in spec.get("actions", ()):
            terms.append("action = %s")
            params.append(action)
        where.append("(" + " OR ".join(terms) + ")")
    if hide_auth:
        where.append("action NOT LIKE %s")
        params.append("auth.%")
    term = (search or "").strip()
    if term:
        like = f"%{term}%"
        where.append("(username LIKE %s OR action LIKE %s OR path LIKE %s "
                     "OR detail LIKE %s OR entity_id LIKE %s OR ip LIKE %s)")
        params.extend([like] * 6)
    return ((" WHERE " + " AND ".join(where)) if where else ""), params


def get_audit_rows(search="", period="all", category="all", area="",
                   hide_auth=False, limit=None):
    """Read the audit trail, newest first. Never raises; returns [] on failure.

    Filters are validated in `_audit_where` (unknown values fall back to
    `all`), so a hand-written URL can only ever narrow the result set to a
    real slice. Without `limit` the FULL filtered set is returned — screen
    paging happens in the route via `pagination.paginate`, exactly like the
    other list pages. The module modal passes a limit because it shows the
    newest slice only.
    """
    clause, params = _audit_where(search, period, category, area, hide_auth)
    sql = ("SELECT log_id, created_at, user_id, username, role, action, "
           "entity, entity_id, detail, ip, method, path, status "
           "FROM audit_log" + clause +
           " ORDER BY created_at DESC, log_id DESC")
    if limit:
        sql += " LIMIT %s"
        params = params + [int(limit)]
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(sql, tuple(params))
        rows = []
        for r in cursor.fetchall() or []:
            r["action_label"] = _action_label(r.get("action"))
            r["entity_label"] = _entity_label(r.get("entity"))
            rows.append(r)
        return rows
    except Exception as err:
        print(f"[audit] read failed: {err}")
        return []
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


def get_audit_count(search="", period="all", category="all", area="",
                    hide_auth=False):
    """Total rows matching one filter, so a capped modal can say N of M.

    Uses the same `_audit_where` as `get_audit_rows`; safe zero on failure.
    """
    clause, params = _audit_where(search, period, category, area, hide_auth)
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM audit_log" + clause, tuple(params))
        row = cursor.fetchone()
        return int(row[0]) if row else 0
    except Exception as err:
        print(f"[audit] count failed: {err}")
        return 0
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


def get_audit_summary():
    """KPI counters for the viewer: total, today, last 7 days, failed sign-ins.

    One aggregate query over the whole table (the KPI strip is unfiltered, the
    same way the module KPI rows are). Safe zeros on any failure.
    """
    empty = {"total": 0, "today": 0, "week": 0, "failed": 0}
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """SELECT COUNT(*) AS total,
                      COALESCE(SUM(created_at >= CURDATE()), 0) AS today,
                      COALESCE(SUM(created_at >= DATE_SUB(CURDATE(), INTERVAL 6 DAY)), 0) AS week,
                      COALESCE(SUM(action = 'auth.login.failed'), 0) AS failed
               FROM audit_log"""
        )
        row = cursor.fetchone() or {}
        return {key: int(row.get(key) or 0) for key in empty}
    except Exception as err:
        print(f"[audit] summary failed: {err}")
        return empty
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
