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
    _action_label()       -> "admin_approve_user_action" -> "Approved a user account"
    _entity_label()       -> "pr_id" -> "Purchase request"
    _status_label()       -> 302 -> "Done" (403 "Blocked", 500 "Failed")
    _status_tone()        -> 302 -> "approved" (badge colour for the word)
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
    * The label maps carry NO endpoint names, HTTP verbs or status codes —
      that wording is for office staff. The raw action/path/method/IP/code
      still travel beside the label for the "Technical details" panel.
    * `_audit_where()` searches the plain labels too: a term that matches a
      label adds an `action = <key>` arm, so typing "approved a purchase
      request" finds rows the raw action key would never match.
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

# CHANGE HERE: the plain wording shown in the viewer's "What happened" column.
# These are read by office staff, not developers, so keep endpoints, method
# names, CSV and status codes out of the sentence — the raw values still
# travel beside the label for the Technical details panel. Anything not listed
# is auto-prettified from the action name, so a NEW route is readable without
# touching this table (just less polished).
_AUDIT_ACTION_LABELS = {
    # Sign-in and account self-service
    "auth.login.success": "Signed in",
    "auth.login.failed": "Sign-in failed",
    "auth.login.throttled": "Too many sign-in attempts",
    "auth.logout": "Signed out",
    "login": "Signed in",
    "logout": "Signed out",
    "forgot_password": "Requested a password reset",
    "register": "Submitted a sign-up request",
    "settings_change_password": "Changed their password",
    # Own profile / system settings
    "admin_settings": "Changed the system settings",
    "admin_settings_profile": "Updated their own profile",
    "admin_settings_profile_photo": "Changed their profile photo",
    # Purchase requests
    "add_pr_action": "Created a purchase request",
    "update_pr_action": "Edited a purchase request",
    "approve_pr_action": "Approved a purchase request",
    "reject_pr_action": "Rejected a purchase request",
    "po_approve_pr_action": "Approved a purchase request (procurement step)",
    "po_reject_pr_action": "Rejected a purchase request (procurement step)",
    "delete_pr_action": "Deleted a purchase request",
    "pr_import_upload": "Checked a purchase request import file",
    "pr_import_confirm": "Imported purchase requests",
    # Delivery receipts and IARs
    "create_delivery_receipt_action": "Recorded a delivery receipt",
    "update_delivery_receipt_action": "Edited a delivery receipt",
    "delete_delivery_receipt_action": "Deleted a delivery receipt",
    "create_delivery_action": "Recorded an inspection and acceptance report (IAR)",
    "approve_delivery_action": "Approved an IAR and added the stock",
    "complete_delivery_action": "Completed an IAR and added the remaining stock",
    "delete_delivery_action": "Deleted an IAR",
    # Withdrawals (RIS)
    "create_withdrawal_action": "Created a requisition and issue slip (RIS)",
    "update_withdraw_action": "Edited a requisition and issue slip (RIS)",
    "approve_withdrawal_action": "Approved a withdrawal and released the stock",
    "reject_withdrawal_action": "Rejected a withdrawal",
    "delete_withdrawal_action": "Deleted a withdrawal",
    # Returns
    "create_return_action": "Recorded a return",
    "update_return_action": "Edited a return",
    "approve_return_action": "Approved a return and restored the stock",
    "reject_return_action": "Rejected a return",
    "delete_return_action": "Deleted a return",
    # Products
    "admin_add_product": "Added a product",
    "admin_update_product": "Edited a product",
    "admin_delete_product": "Deleted a product",
    # User accounts
    "admin_approve_user_action": "Approved a user account",
    "admin_reject_user_action": "Rejected a user account",
    "admin_deactivate_user_action": "Deactivated a user account",
    "admin_update_user_action": "Edited a user account",
    "admin_delete_user_action": "Deleted a user account",
    # Reports
    "reports.export.csv": "Downloaded a report as a spreadsheet",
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
    "report": "Report",
}

# `delivery_id` renders as two different words depending on the action, so the
# search feed names both — typing "delivery" or "receipt" finds the same rows.
_AUDIT_ENTITY_SEARCH_LABELS = dict(_AUDIT_ENTITY_LABELS,
                                   delivery_id="IAR delivery receipt")


def _action_label(action):
    """Human caption for an audit action, e.g. `admin_approve_user_action`.

    Plain English for office staff: no endpoint names, no HTTP method names.
    Anything missing from the table still degrades to a readable phrase.
    """
    raw = (action or "").strip()
    if not raw:
        return "—"
    if raw in _AUDIT_ACTION_LABELS:
        return _AUDIT_ACTION_LABELS[raw]
    text = raw[:-7] if raw.endswith("_action") else raw
    return text.replace("_", " ").replace(".", " ").strip().capitalize() or raw


def _entity_label(entity, action=""):
    """Plain caption for the record an event touched.

    `delivery_id` names two different documents (the delivery receipt and the
    IAR), so the action decides which one the reader is looking at.
    """
    raw = (entity or "").strip()
    if raw == "delivery_id":
        action = (action or "").strip()
        return "Delivery receipt" if "delivery_receipt" in action else "IAR"
    return _AUDIT_ENTITY_LABELS.get(raw, raw.replace("_", " ").capitalize() or "—")


# CHANGE HERE: the words shown in the Result column. The numeric code is never
# printed in the table — it follows the event into the detail modal so the
# trail stays complete for whoever needs it.
def _status_label(status):
    """Plain word for a response status: Done / Blocked / Failed."""
    try:
        code = int(status)
    except (TypeError, ValueError):
        return "—"
    if code >= 500:
        return "Failed"
    if code >= 400:
        return "Blocked"
    return "Done"


def _status_tone(status):
    """Badge tone for `_status_label` (badge-approved/-pending/-rejected)."""
    try:
        code = int(status)
    except (TypeError, ValueError):
        return ""
    if code >= 500:
        return "rejected"
    if code >= 400:
        return "pending"
    return "approved"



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
# The single-event shortcut the "Failed Sign-ins" KPI card applies. `failed`
# means the SIGN-IN failure family only; the word never reaches SQL.
EVENTS = ("all", "failed")

# One entry per working module. `paths` are matched as `path = X OR path LIKE
# 'X/%'`; a bare prefix LIKE would make `/pr` capture `/products`.
# `actions` exists for Stock Inventory, whose stock truth
# is written by the IAR / withdrawal / return approvals rather than by a route
# under `/inventory` (the inventory screens themselves only read).
# CHANGE HERE: to give a NEW page its own Activity button, add an entry here
# (a short key, a display label, and the URL prefixes it should collect), then
# wire the button in that template and pass the same key through `audit_area`.
# `users` is deliberately missing — see WATCH OUT in the file header.
AUDIT_AREAS = {
    "pr": {"label": "Purchase Requests",
           "paths": ("/pr", "/admin/pr", "/reports/pr")},
    "iar": {"label": "Delivery & IAR",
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


def _audit_where(search="", period="all", category="all", area="",
                 hide_auth=False, event="all", actor_id=None):
    """Build the shared WHERE clause; unknown values degrade to All.

    Filter validation lives here so every reader — the admin page, the module
    modal and its count — narrows by exactly the same rule. `hide_auth` is the
    staff rule: the same rows as an admin minus the sign-in/sign-out family.
    """
    period = period if period in PERIODS else "all"
    category = category if category in CATEGORIES else "all"
    event = event if event in EVENTS else "all"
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
    if event == "failed":
        where.append("action = %s")
        params.append("auth.login.failed")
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
    # Per-account history (the Users page profile pop-up): one actor only.
    if actor_id is not None:
        where.append("user_id = %s")
        params.append(int(actor_id))
    term = (search or "").strip()
    if term:
        like = f"%{term}%"
        needle = term.lower()
        pieces = ["username LIKE %s", "action LIKE %s", "path LIKE %s",
                  "detail LIKE %s", "entity_id LIKE %s", "ip LIKE %s"]
        params.extend([like] * 6)
        # The screen shows plain labels, so a search for the words a reader can
        # actually SEE must also reach the stored action / entity key. Both
        # maps are module constants, so nothing from the request reaches SQL
        # except as a parameter.
        for key, label in _AUDIT_ACTION_LABELS.items():
            if needle in label.lower():
                pieces.append("action = %s")
                params.append(key)
        for key, label in _AUDIT_ENTITY_SEARCH_LABELS.items():
            if needle in label.lower():
                pieces.append("entity = %s")
                params.append(key)
        where.append("(" + " OR ".join(pieces) + ")")
    return ((" WHERE " + " AND ".join(where)) if where else ""), params


def get_audit_rows(search="", period="all", category="all", area="",
                   hide_auth=False, limit=None, event="all", actor_id=None):
    """Read the audit trail, newest first. Never raises; returns [] on failure.

    Filters are validated in `_audit_where` (unknown values fall back to
    `all`), so a hand-written URL can only ever narrow the result set to a
    real slice. Without `limit` the FULL filtered set is returned — screen
    paging happens in the route via `pagination.paginate`, exactly like the
    other list pages. The module modal passes a limit because it shows the
    newest slice only.
    """
    clause, params = _audit_where(search, period, category, area, hide_auth,
                                  event, actor_id)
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
            r["entity_label"] = _entity_label(r.get("entity"), r.get("action"))
            r["status_label"] = _status_label(r.get("status"))
            r["status_tone"] = _status_tone(r.get("status"))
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
                    hide_auth=False, event="all", actor_id=None):
    """Total rows matching one filter, so a capped modal can say N of M.

    Uses the same `_audit_where` as `get_audit_rows`; safe zero on failure.
    """
    clause, params = _audit_where(search, period, category, area, hide_auth,
                                  event, actor_id)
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
    """KPI counters for the viewer: total, today, week, changes, failed.

    One aggregate query over the whole table (the KPI strip is unfiltered, the
    same way the module KPI rows are). `changes` counts the data events — the
    complement of the sign-in family — so the fifth card has a real number to
    click. Safe zeros on any failure.
    """
    empty = {"total": 0, "today": 0, "week": 0, "changes": 0, "failed": 0}
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """SELECT COUNT(*) AS total,
                      COALESCE(SUM(created_at >= CURDATE()), 0) AS today,
                      COALESCE(SUM(created_at >= DATE_SUB(CURDATE(), INTERVAL 6 DAY)), 0) AS week,
                      COALESCE(SUM(action NOT LIKE 'auth.%'), 0) AS changes,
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
