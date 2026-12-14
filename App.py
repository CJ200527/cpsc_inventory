"""App.py — the whole web application: every URL, every page.

WHAT THIS FILE DOES
    This is the Flask application. Every URL the browser can open is declared
    here with @app.route("/..."). A route does three things:
        1. guard   — is the session logged in, and is the role allowed?
        2. work    — call a `crud_*` function from
                     CRUD_Operations/User_Authentication_and_Management/
        3. answer  — render a Jinja template from Templates/, redirect, or
                     return JSON for the JavaScript modals.

HOW ONE CLICK TRAVELS
    browser -> @app.route -> session/role guard -> crud_* (MySQL)
            -> render_template(Templates/...) -> HTML back to the browser

FIND A SECTION (Ctrl+F the banner text in quotes)
    "Standard Library Imports"        imports, sys.path, crud_* imports
    "Session signing key"             secret key file + cookie settings
    "Same-origin helpers"             open-redirect + CSRF origin guard
    "Security headers"                CSP and the other M10 headers
    "Audit trail"                     after_request audit hook
    "Failed-auth throttle"            login / reset lockout counters
    "ROUTE 1: Home Redirect"          / and /login onward
    "Admin Dashboard advanced reporting periods"
    "ROUTE 5: Admin Dashboard"        admin dashboard + its charts
    "Recent Activity filter"          the activity card's period/type filter
    "ROUTE 6: Staff Dashboard"        staff dashboard
    "REPORTS MODULE"                  hub, six registers, dossier, export
    "Comparative Report"              PR-vs-IAR comparative + compare modal
    "Admin User Management"           users page and its actions
    "PRODUCT MANAGEMENT"              product catalog
    "Purchase Request Management"     PR list/create/edit/view/print
    "DELIVERY & IAR MODULE"           IAR list/create/approve/print
    "INVENTORY MODULE"                inventory ledger + print
    "WITHDRAWAL & REQUISITION MODULE" RIS list/create/approve/print
    "RETURN MODULE"                   return list/create/approve/print
    "SETTINGS ROUTES"                 system settings + user profile
    "IMPORT"                          Excel PR import helpers

CHANGE HERE
    * the server port                  -> the last `app.run(... port=5000)` line
    * how long a login stays valid     -> `PERMANENT_SESSION_LIFETIME`
    * login lockout numbers            -> `_THROTTLE_RULES`
    * avatar size limits               -> `AVATAR_MAX_BYTES` / `AVATAR_MAX_PIXELS`
    * list page sizes (25/50/100/All)  -> core/pagination.py
    * which PR statuses exist          -> crud_pr.py (`update_pr_status`)

WATCH OUT
    * The bindings are frozen: an `input name=`, a `form action=`, an element
      `id=` and every `url_for(...)` endpoint name are read by the JavaScript
      or the tests. Change the HTML around them, never the names.
    * PR approval has TWO stages: `status` (director) then `po_status`
      (procurement). Only both-approved PRs can be received as an IAR.
    * The audit recorder (`crud_audit.record_event`) is a hidden service: it
      keeps the Users profile History column working. Do not remove it.
    * `inventory_stock_movements` is a small JSON endpoint for the ledger
      modal. Keep it separate from the Reports register (a test pins that).
    * Never leave the Werkzeug debugger on during a demo; it only turns on
      when FLASK_DEBUG=1.
"""

# --- Standard Library Imports (PEP8: stdlib first) ---
import hmac
import io
import os
import re
import secrets
import socket
import sys
import threading
import time
import uuid
from datetime import datetime, date, timedelta
from urllib.parse import urlsplit

# --- Third-Party Imports ---
# The bundled installer runs on SQLite and does not ship mysql-connector.
# The name is still needed for `except mysql.connector.Error` blocks, so a
# stand-in exception class keeps those clauses valid on that build.
try:
    import mysql.connector
except ImportError:
    import types as _types

    class _MissingMySQLDriver(Exception):
        pass

    mysql = _types.SimpleNamespace(
        connector=_types.SimpleNamespace(Error=_MissingMySQLDriver))
from flask import Flask, render_template, request, redirect, url_for, session, flash, send_file, jsonify, abort, Response, make_response  # Flask = micro-framework, Jinja2 templating, session
from jinja2 import TemplateNotFound

# --- Local Application Imports (after sys.path setup) ---
# Frozen-aware roots. A PyInstaller bundle unpacks code under sys._MEIPASS,
# but instance/ (session key, launcher identity) and logs/ must live BESIDE
# the .exe: _MEIPASS is read-only-or-ephemeral, so state written there would
# vanish and every restart would silently log everyone out.
if getattr(sys, "frozen", False):
    BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    STATE_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    STATE_DIR = BASE_DIR
USER_MANAGEMENT_DIR = os.path.join(BASE_DIR, "CRUD_Operations", "User_Authentication_and_Management")
if USER_MANAGEMENT_DIR not in sys.path:
    sys.path.insert(0, USER_MANAGEMENT_DIR)  # Allows `from crud_* import` from subfolder

from core.logging_setup import configure_logging  # M5: rotating file log, one config for the process

configure_logging()

from core.db import (get_db_connection, check_connection,  # Central MySQL connector
                     describe_connection_error)
from crud_audit import (ensure_audit_table, record_event,
                        get_audit_rows)  # M5: hidden recorder; feeds Users profile History
from crud_notifications import clear_notification_cache  # M4: bell TTL cache invalidation

from crud_users import (
    register_user,
    login_user,
    get_all_users_filtered,
    approve_user,
    reject_user,
    deactivate_user,
    get_user_status,
    delete_user,
    update_user_info,
    reset_password_verified,
    verify_user_password,
    ensure_user_profile_columns,
    ensure_user_email_column,
    ensure_user_reset_columns,
    ensure_password_column_capacity,
    migrate_plaintext_passwords,
    get_user_profile,
    update_own_profile,
    set_profile_picture,
    get_admin_user_profile,
)
from crud_products import (
    get_all_products,
    get_products_for_pr_picker,
    get_distinct_units,
    get_distinct_sizes,
    get_distinct_funds,
    get_distinct_suppliers,
    get_distinct_inspected_by,
    get_distinct_supply_officers,
    get_distinct_po_refs,
    get_distinct_departments,
    get_distinct_purposes,
    get_distinct_received_by,
    get_distinct_reasons,
    get_distinct_categories,
    add_product,
    update_product,
    delete_product,
)
from crud_pr import (
    create_purchase_request,
    update_purchase_request,
    get_all_purchase_requests,
    get_pr_details,
    update_pr_status,
    set_po_status,
    generate_pr_number,
    find_duplicate_pr_item,
    delete_purchase_request,
)

# --- PO MODULE RETIRED (PR-to-IAR workflow) ---
# purchase_orders / po_items tables have been removed. IARs link directly
# to purchase_requests via pr_id. The /po routes are gone; the procurement
# gate now lives on purchase_requests.po_status (set_po_status).

# --- IMPORTS FOR IAR MODULE (PR-direct 2-step; canonical iar_* aliases) ---
from crud_delivery import (
    create_delivery,
    get_all_deliveries,
    get_iar_status_counts,
    get_delivery_details,
    approve_delivery,
    delete_delivery,
    search_deliverable_prs,
    generate_iar_number,
    ensure_iar_refusal_column,
)

# --- IMPORTS FOR DELIVERY RECEIPT (DR) MODULE ---
# The DR is the supply office's hand-over between a dual-approved PR and its
# IAR. Kept in its own data layer: crud_delivery.py above implements the IAR.
from crud_delivery_receipt import (
    generate_delivery_number,
    get_deliverable_prs_for_dr,
    get_dr_remaining,
    create_delivery_receipt,
    update_delivery_receipt,
    get_all_delivery_receipts,
    get_dr_status_counts,
    get_delivery_receipt_details,
    get_awaiting_iar_deliveries,
    mark_delivery_receipt_received,
    delete_delivery_receipt,
)

# --- IMPORTS FOR COMPARATIVE REPORT (per-PR fulfillment ledger, read-only) ---
from crud_reports import (
    get_comparative_rows,
    get_merged_comparison,
    get_pr_fulfillment,
    get_stock_movement_rows,
    resolve_record,
    get_related_records,
)

# --- REPORTS REGISTRY (one definition per register; screen + print + tests) ---
from core import report_specs, report_csv

# --- SCREEN PAGINATION (queries stay filter-complete; only the page is sliced) ---
from core.pagination import paginate

# --- IMPORTS FOR INVENTORY MODULE (Live ledger) ---
from crud_inventory import get_inventory_summary, get_inventory_items, get_inventory_categories, get_product_history

# --- IMPORTS FOR WITHDRAWAL MODULE (RIS) ---
from crud_withdrawal import (
    get_available_products as get_withdraw_products,
    create_withdrawal,
    update_withdrawal,
    delete_withdrawal,
    get_all_withdrawals,
    get_withdrawal_details,
    approve_withdrawal,
    reject_withdrawal,
    generate_withdraw_number,
)

# --- IMPORTS FOR RETURN MODULE (Return Slip) ---
from crud_returns import (
    get_return_products,
    create_return,
    update_return,
    delete_return,
    get_all_returns,
    get_return_details,
    approve_return,
    reject_return,
    generate_return_number,
    ensure_return_item_reason_column,
)
from crud_settings import get_all_settings, save_settings, ensure_settings_table, init_default_settings

# --- IMPORTS FOR PR EXCEL IMPORT (paper-mirror template, validate-first) ---
from crud_pr_import import parse_pr_workbook, build_pr_template_bytes

# Initialize Flask Application
# root_path is explicit so a frozen bundle still resolves Templates/ and
# static/ from the code dir (BASE_DIR) while state lives beside the .exe.
app = Flask(__name__, root_path=BASE_DIR)

# --- Session signing key (C1) ---
# A shared/hardcoded key let anyone forge a session cookie and become Admin.
# Order: FLASK_SECRET_KEY env var, then a per-install key file that is created
# once and gitignored. The key file survives restarts (sessions stay valid) and
# is never committed. A failed write still yields a random key for this process.
INSTANCE_DIR = os.path.join(STATE_DIR, "instance")
SECRET_KEY_FILE = os.path.join(INSTANCE_DIR, "secret_key")


def _load_secret_key():
    """Return the session signing key: env var, then instance/secret_key, else a new one."""
    env_key = (os.environ.get("FLASK_SECRET_KEY") or "").strip()
    if env_key:
        return env_key
    try:
        with open(SECRET_KEY_FILE, "r", encoding="utf-8") as fh:
            stored = fh.read().strip()
        if len(stored) >= 32:
            return stored
    except OSError:
        pass
    generated = secrets.token_urlsafe(48)
    try:
        os.makedirs(INSTANCE_DIR, exist_ok=True)
        with open(SECRET_KEY_FILE, "w", encoding="utf-8") as fh:
            fh.write(generated)
        try:
            os.chmod(SECRET_KEY_FILE, 0o600)
        except OSError:
            pass
    except OSError as err:
        print(f"[security] could not persist session key, using ephemeral key: {err}")
    return generated


app.secret_key = _load_secret_key()

# Session cookie hardening. SameSite=Lax stops a cross-site form POST from
# carrying the session; Secure is opt-in because the demo runs on plain HTTP.
_TRUE_VALUES = {"1", "true", "yes", "on"}
app.config.update(
    # A named cookie, not the default "session": classmates' Flask apps share
    # the same 127.0.0.1 host, and a generic name collides with another
    # inventory system running side by side (each app then clobbers the
    # other's login). This name is unique to this project.
    SESSION_COOKIE_NAME="cj_production_inventory_system",
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=(os.environ.get("SESSION_COOKIE_SECURE", "").strip().lower() in _TRUE_VALUES),
    # CHANGE HERE: how long one login stays valid before the user must sign in
    # again. 12 hours covers a school day; raise it for a long demo.
    PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
)

# Initialize settings table + defaults once at startup
with app.app_context():
    ensure_settings_table()
    init_default_settings()
    ensure_user_profile_columns()
    ensure_user_email_column()
    ensure_user_reset_columns()
    ensure_return_item_reason_column()
    ensure_iar_refusal_column()
    ensure_audit_table()
    # Hash migration is gated on the column really being wide enough: writing a
    # 162-char hash into VARCHAR(50) would truncate it and lock everyone out.
    if ensure_password_column_capacity():
        migrate_plaintext_passwords()

# Avatar uploads: hard ceiling on the whole request body. Generous enough for
# the PR Excel import (.xlsx) and for a 10 MB avatar plus multipart overhead,
# while the avatar route enforces its own 10 MB cap.
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024
# CHANGE HERE: the largest avatar image accepted (10 MB). Three other places
# carry the same number and must move together: the two profile hints in
# Templates/admin_settings.html and Templates/staff_settings.html, and the
# 413 "file too large" message further down this file.
AVATAR_MAX_BYTES = 10 * 1024 * 1024
# The image is fully decoded (crop + LANCZOS resize) before re-encoding, so a
# small file can still describe an enormous canvas. 50 MP is ~10x anything a
# 256x256 avatar needs and keeps a decompression bomb from exhausting memory.
AVATAR_MAX_PIXELS = 50_000_000
AVATAR_SUBDIR = os.path.join("uploads", "avatars")
AVATAR_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
AVATAR_SIZE = 256


# Helper function to render template regardless of whether it's in a subfolder or root templates directory
def safe_render_template(subfolder_template, **kwargs):
    """Render a subfolder template, falling back to its bare file name.

    Only `TemplateNotFound` triggers the fallback. It used to catch every
    Exception, so a broken template or a bad context variable retried the same
    render and hid the real traceback (M6). Anything else now propagates to
    the 500 handler, which logs it.
    """
    try:
        return render_template(subfolder_template, **kwargs)
    except TemplateNotFound:
        direct_template = subfolder_template.split("/")[-1]
        app.logger.info("template %s not found; falling back to %s",
                        subfolder_template, direct_template)
        return render_template(direct_template, **kwargs)


# --- Same-origin helpers (C3) ---
def _same_origin_url(url):
    """Return `url` when it stays on this host, else None.

    Accepts paths and http/https URLs whose netloc matches the Host header.
    Rejects protocol-relative `//host`, `javascript:` and any other host.
    """
    if not url:
        return None
    try:
        target = urlsplit(url)
    except ValueError:
        return None
    if target.scheme and target.scheme not in ("http", "https"):
        return None
    if target.netloc:
        if target.netloc.lower() != (request.host or "").lower():
            return None
        return url
    if not url.startswith("/") or url.startswith("//"):
        return None
    return url


def _back(fallback_url):
    """Redirect to the same-origin Referer, else to `fallback_url`.

    `request.referrer` is attacker-controlled; using it raw was an open
    redirect. Never call redirect(request.referrer) directly again.
    """
    return redirect(_same_origin_url(request.referrer) or fallback_url)


@app.before_request
def _csrf_origin_guard():
    """Reject cross-site state-changing requests.

    Browsers attach Origin (or at least Referer) to cross-site form posts, and
    when present it must name this host. A request carrying neither header is
    a non-browser client (curl, verifier scripts), which cannot be CSRF'd, so
    it is allowed. SameSite=Lax on the session cookie is the second layer.
    """
    if request.method not in ("POST", "PUT", "PATCH", "DELETE"):
        return None
    source = request.headers.get("Origin") or request.headers.get("Referer")
    if not source:
        return None
    if _same_origin_url(source) is None:
        abort(403, description="Cross-site request blocked: origin did not match this site.")
    return None


# --- Security headers (M10) ---
# The CSP keeps scripts, stylesheets and connections on this origin. Inline
# style attributes and the app's small inline scripts are allowed because the
# templates are built around them; the value here is blocking REMOTE script
# injection, framing and MIME sniffing, not auditing the inline markup.
# `img-src https:` keeps the login page's decorative Unsplash fallback and the
# logo's Wikimedia fallback working; local assets are the primary source.
_SECURITY_CSP = (
    "default-src 'self'; "
    "img-src 'self' data: https:; "
    "style-src 'self' 'unsafe-inline'; "
    "script-src 'self' 'unsafe-inline'; "
    "font-src 'self' data:; "
    "connect-src 'self'; "
    "form-action 'self'; "
    "base-uri 'self'; "
    "frame-ancestors 'self'"
)


@app.after_request
def _security_headers(response):
    """Attach the M10 security headers to every response (CSP, nosniff, frame, referrer)."""
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
    response.headers.setdefault("Content-Security-Policy", _SECURITY_CSP)
    return response


# --- Audit trail + bell cache invalidation (M4/M5) ---
# Every state-changing request is recorded with the endpoint name, its first
# path argument, the acting user and the response status. Authentication is
# excluded because "302" cannot distinguish a good login from a bad one; the
# login/logout routes write their own explicit events.
_AUDIT_EXEMPT_ENDPOINTS = {"login", "logout", "static"}


def _audit_target():
    """(entity, entity_id) from the matched route arguments, e.g. ('pr_id', 12)."""
    for key, value in (request.view_args or {}).items():
        if isinstance(value, (int, float, str)):
            return key, value
    return None, None


@app.after_request
def _audit_state_change(response):
    """after_request hook: record one audit row for every state-changing request."""
    if request.method not in ("POST", "PUT", "PATCH", "DELETE"):
        return response
    clear_notification_cache()
    endpoint = request.endpoint or "unknown"
    if endpoint in _AUDIT_EXEMPT_ENDPOINTS:
        return response
    entity, entity_id = _audit_target()
    try:
        record_event(
            action=endpoint,
            entity=entity,
            entity_id=entity_id,
            user_id=session.get("user_id"),
            username=session.get("username"),
            role=session.get("role"),
            ip=request.remote_addr,
            method=request.method,
            path=request.full_path if request.query_string else request.path,
            status=response.status_code,
        )
    except Exception:
        app.logger.exception("audit hook failed for %s", endpoint)
    return response


# --- Failed-auth throttle (H2) ---
# In-process and thread-safe: enough for a single-server deployment, and it
# resets on restart by design (a restart is an admin action, not an attack).
# A learner typing a wrong password five times waits five minutes; an attacker
# guessing online hits the same wall. Counters are keyed per username AND per
# client address, so one account cannot be hammered from one place and one
# address cannot spray many accounts.
_THROTTLE_RULES = {
    # CHANGE HERE: (allowed failures, counting window in seconds, lockout in
    # seconds). "login" counts per username, "login-ip" per client address.
    "login": (5, 300, 300),
    "login-ip": (25, 300, 300),
    "reset": (5, 900, 900),
    "reset-ip": (15, 900, 900),
}
_THROTTLE_LOCK = threading.Lock()
_THROTTLE_STATE = {}


def _throttle_keys(scope, identifier):
    """Counter keys for one login/reset attempt: per account and per client address."""
    return [f"{scope}:{(identifier or '').strip().lower()}", f"{scope}-ip:{request.remote_addr or ''}"]


def _throttle_wait(keys):
    """Seconds the caller must wait, or 0 when not locked out."""
    now = time.monotonic()
    longest = 0.0
    with _THROTTLE_LOCK:
        for key in keys:
            entry = _THROTTLE_STATE.get(key)
            if entry and entry["locked_until"] > now:
                longest = max(longest, entry["locked_until"] - now)
    return int(longest) + 1 if longest > 0 else 0


def _throttle_note_failure(keys):
    """Count one failure and start a lockout when the limit is reached."""
    now = time.monotonic()
    with _THROTTLE_LOCK:
        for key in keys:
            scope = key.split(":", 1)[0]
            limit, window, lockout = _THROTTLE_RULES.get(scope, (5, 300, 300))
            entry = _THROTTLE_STATE.get(key)
            if not entry or now - entry["first"] > window:
                entry = {"count": 0, "first": now, "locked_until": 0.0}
            entry["count"] += 1
            if entry["count"] >= limit:
                entry["locked_until"] = now + lockout
                entry["count"] = 0
                entry["first"] = now
            _THROTTLE_STATE[key] = entry
        if len(_THROTTLE_STATE) > 2000:
            stale = [k for k, v in _THROTTLE_STATE.items() if v["locked_until"] <= now]
            for key in stale:
                _THROTTLE_STATE.pop(key, None)


def _throttle_clear(keys):
    """Forget the counters after a successful login or reset."""
    with _THROTTLE_LOCK:
        for key in keys:
            _THROTTLE_STATE.pop(key, None)


def _throttle_message(seconds):
    """Friendly 'wait N minutes' sentence for a locked-out user."""
    minutes = (int(seconds) + 59) // 60
    if minutes <= 1:
        return "Too many failed attempts. Please wait about a minute and try again."
    return f"Too many failed attempts. Please wait about {minutes} minutes and try again."


@app.template_filter("ph_datetime")
def ph_datetime(value):
    """Human-readable timestamp: September 1, 2026 | 1:00 PM.

    Accepts datetimes or 'YYYY-MM-DD[ HH:MM:SS]' strings; Windows-safe
    (no %-d). Unparseable input passes through unchanged, never crashes.
    """
    if not value:
        return "—"
    try:
        dt = value if hasattr(value, "strftime") else datetime.strptime(str(value).strip()[:19], "%Y-%m-%d %H:%M:%S")
    except Exception:
        try:
            dt = datetime.strptime(str(value).strip()[:10], "%Y-%m-%d")
        except Exception:
            return str(value)
    try:
        hour = dt.strftime("%I").lstrip("0") or "0"
        return f"{dt.strftime('%B')} {dt.day}, {dt.year} | {hour}:{dt.strftime('%M')} {dt.strftime('%p')}"
    except Exception:
        return str(value)


@app.template_filter("short_pr")
def short_pr(value):
    """Condensed record number for display only: PR-2026-09-10-001 → PR-001.

    Keeps the prefix and trailing sequence; stored values (links, filters,
    JS data attributes) are never altered — apply in display cells only.
    """
    s = str(value or "")
    if "-" not in s:
        return s
    head, _, tail = s.rpartition("-")
    tail = tail.strip()
    prefix = head.split("-")[0].strip() if head else ""
    if not tail or not prefix:
        return s
    return f"{prefix}-{tail}"


@app.template_filter("initial")
def initial(value):
    """First uppercase letter for the avatar circle (never crashes)."""
    try:
        s = str(value or "").strip()
        return s[0].upper() if s else "?"
    except Exception:
        return "?"


def _notif_context():
    """Header bell data for the current session role (safe defaults)."""
    try:
        from crud_notifications import get_notification_counts
        return get_notification_counts(session.get("role"))
    except Exception as err:
        print(f"[notifications] {err}")
        return [], 0


@app.context_processor
def _inject_notif():
    """Bell + profile vars on every render (zero / zeros when logged out).

    Injected globally so all 18 sheets — and any future page — get the header
    data with no per-route wiring. Six indexed COUNT(*) queries only run for
    authenticated renders.

    `avatar_url` is derived from the SESSION (never a query): login and every
    avatar save write the stored file name into `session["avatar"]`, so the
    header can show the photo on every page without an extra round trip.
    """
    if "user_id" not in session:
        return {"notif_items": [], "notif_total": 0, "avatar_url": None}
    items, total = _notif_context()
    name = session.get("avatar") or ""
    avatar_url = url_for("static", filename=AVATAR_SUBDIR.replace(os.sep, "/") + "/" + name) if name else None
    return {"notif_items": items, "notif_total": total, "avatar_url": avatar_url}


# --- ROUTE 1: Home Redirect ---
@app.route("/")
def index():
    """Always start at the login page."""
    return redirect(url_for("login"))


# --- ROUTE 2: Login Page (Handles display and authentication) ---
@app.route("/login", methods=["GET", "POST"])
def login():
    """Show the sign-in page (GET) and verify the credentials (POST)."""
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        if not username or not password:
            flash("Username and password are required. Please fill in all fields.", "error")
            return safe_render_template("LogIn and Registration/Loginpage.html")
        throttle_keys = _throttle_keys("login", username)
        wait = _throttle_wait(throttle_keys)
        if wait:
            record_event("auth.login.throttled", username=username,
                         ip=request.remote_addr, method="POST", path="/login",
                         detail=f"locked out for {int(wait)}s")
            flash(_throttle_message(wait), "error")
            return safe_render_template("LogIn and Registration/Loginpage.html")
        try:
            user = login_user(username, password)
        except Exception as err:
            app.logger.exception("login database error")
            if getattr(err, "errno", None) in (1044, 1045):
                flash("Database access was denied. The app database account "
                      "needs to be restored (run tools/xampp/REPAIR_DB_ACCESS.py; "
                      "if the database itself is fine, run "
                      "tools/db/SETUP_APP_DB_USER.py instead), then restart "
                      "the app.", "error")
            elif getattr(err, "errno", None):
                flash(describe_connection_error(err), "error")
            else:
                flash("Database connection failed. Is MySQL/XAMPP running?", "error")
            return safe_render_template("LogIn and Registration/Loginpage.html")

        if user:
            _throttle_clear(throttle_keys)
            # Drop any pre-login session state first (session-fixation guard),
            # then start a fresh permanent session so the 12h lifetime applies.
            session.clear()
            session.permanent = True
            # Save user identity into browser session
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["full_name"] = f"{user['Firstname']} {user['Lastname']}"
            session["role"] = user["Role"]
            session["avatar"] = (user.get("profile_picture") or "").strip() or None

            record_event("auth.login.success", user_id=user["id"], username=user["username"],
                         role=user["Role"], ip=request.remote_addr, method="POST",
                         path="/login", status=302)
            flash(f"Log In Successfully! Welcome {user['username']}", "success")
            
            # Redirect based on user role (welcome=1 plays the one-time login
            # skeleton, server-rendered so there is no first-paint flash)
            if user["Role"] == "Admin":
                return redirect(url_for("admin_dashboard", welcome=1))
            elif user["Role"] == "Staff":
                return redirect(url_for("staff_dashboard", welcome=1))
            else:
                flash("User role not recognized. Please contact Admin.", "error")
                session.clear()
                return redirect(url_for("login"))
        else:
            _throttle_note_failure(throttle_keys)
            record_event("auth.login.failed", username=username,
                         ip=request.remote_addr, method="POST", path="/login",
                         detail="invalid credentials or unapproved account")
            flash("Invalid credentials OR account is pending Admin approval.", "error")

    return safe_render_template("LogIn and Registration/Loginpage.html")

def _password_problem(password):
    """Return the list of unmet password rules (empty list = acceptable).

    One policy for every place a password is SET (sign-up and reset); the
    sign-up page mirrors it live with the checklist in static/js/auth.js.
    """
    problems = []
    if len(password) < 12:
        problems.append("at least 12 characters")
    if not re.search(r"[A-Z]", password):
        problems.append("an uppercase letter (A-Z)")
    if not re.search(r"[a-z]", password):
        problems.append("a lowercase letter (a-z)")
    if not re.search(r"\d", password):
        problems.append("a number (0-9)")
    if not re.search(r"[^A-Za-z0-9]", password):
        problems.append("a special character (e.g. ! @ # $)")
    return problems


def _valid_email(value):
    """True when value looks like name@example.com (no spaces)."""
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}", value or ""))


# --- ROUTE: Forgot Password Reset ---
@app.route("/forgot_password", methods=["GET", "POST"])
def forgot_password():
    """Show the reset form (GET) and set a new password (POST).

    The person proves they own the account with THREE facts (username,
    registered contact number, registered email). A successful reset also
    DEACTIVATES the account (Approved_By = 3) and stores the reason they
    typed, so an Admin reviews and re-activates it.
    """
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        contact_number = request.form.get("contact_number", "").strip()
        email = request.form.get("email", "").strip()
        new_password = request.form.get("new_password") or ""
        reason = request.form.get("reason", "").strip()
        if not all([username, contact_number, email, new_password, reason]):
            flash("All fields are required to reset password.", "error")
            return safe_render_template("LogIn and Registration/forgot_password.html")
        missing = _password_problem(new_password)
        if missing:
            flash("New password needs " + ", ".join(missing) + ".", "error")
            return safe_render_template("LogIn and Registration/forgot_password.html")
        if not re.fullmatch(r"09\d{9}", contact_number):
            flash("Contact number must be 11 digits starting with 09.", "error")
            return safe_render_template("LogIn and Registration/forgot_password.html")
        if not _valid_email(email):
            flash("Invalid email address! Use a valid format like "
                  "name@example.com (no spaces).", "error")
            return safe_render_template("LogIn and Registration/forgot_password.html")
        if len(reason) > 255:
            flash("Reason must be 255 characters or fewer.", "error")
            return safe_render_template("LogIn and Registration/forgot_password.html")
        throttle_keys = _throttle_keys("reset", username)
        wait = _throttle_wait(throttle_keys)
        if wait:
            flash(_throttle_message(wait), "error")
            return safe_render_template("LogIn and Registration/forgot_password.html")
        try:
            success, message = reset_password_verified(
                username, contact_number, email, new_password, reason)
        except Exception as err:
            print(f"[forgot_password] DB error: {err}")
            flash("Database error. Is MySQL running?", "error")
            return safe_render_template("LogIn and Registration/forgot_password.html")
        if success:
            _throttle_clear(throttle_keys)
            flash("Password updated. Please wait for admin approval before "
                  "logging in.", "success")
            return redirect(url_for("login"))
        _throttle_note_failure(throttle_keys)
        flash(message, "error")
    return safe_render_template("LogIn and Registration/forgot_password.html")


# --- ROUTE 3: Registration Action ---
@app.route("/register", methods=["POST"])
def register():
    """Create a new Staff account; it waits for Admin approval."""
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "").strip()
    first_name = request.form.get("first_name", "").strip()
    middle_initial = request.form.get("middle_initial", "").strip()
    last_name = request.form.get("last_name", "").strip()
    contact_number = request.form.get("contact_number", "").strip()
    email = request.form.get("email", "").strip()
    role = request.form.get("role", "Staff").strip()

    if not all([username, password, first_name, middle_initial, last_name, contact_number, email]):
        flash("All fields are required. Please fill in all textboxes before signing up.", "error")
        return redirect(url_for("login"))

    missing = _password_problem(password)
    if missing:
        flash("Password needs " + ", ".join(missing) + ".", "error")
        return redirect(url_for("login"))

    if not re.fullmatch(r"09\d{9}", contact_number):
        flash("Invalid contact number! Must be 11 digits starting with '09' (e.g., 09123456789).", "error")
        return redirect(url_for("login"))

    if not _valid_email(email):
        flash("Invalid email address! Use a valid format like name@example.com (no spaces).", "error")
        return redirect(url_for("login"))

    # Case-Sensitive Username & Unique Contact Number Validation (Database Guard)
    try:
        conn_check = get_db_connection()
        cur_check = conn_check.cursor()
        cur_check.execute("SELECT id FROM users WHERE BINARY username = %s", (username,))
        if cur_check.fetchone():
            flash("Username already exists (case-sensitive). Please choose another username.", "error")
            cur_check.close()
            conn_check.close()
            return redirect(url_for("login"))
        cur_check.execute("SELECT id FROM users WHERE Contact_Number = %s", (contact_number,))
        if cur_check.fetchone():
            flash("Contact number already registered. Please use another number.", "error")
            cur_check.close()
            conn_check.close()
            return redirect(url_for("login"))
        cur_check.close()
        conn_check.close()
    except Exception as err:
        print(f"[register] check DB error: {err}")
        # Continue to attempt registration; crud will also guard

    try:
        success = register_user(
            first_name=first_name, middle_initial=middle_initial, last_name=last_name,
            username=username, password=password, role=role, contact_number=contact_number,
            email=email
        )
    except Exception as err:
        print(f"[register] DB error: {err}")
        if getattr(err, "errno", None):
            flash(describe_connection_error(err), "error")
        else:
            flash("Database error. Is MySQL/XAMPP running?", "error")
        return redirect(url_for("login"))

    if success:
        flash("Sign Up Successful! Please wait for Admin approval", "success")
        return redirect(url_for("login"))
    else:
        flash("Registration failed. Username or Contact Number may already be taken.", "error")
        return redirect(url_for("login"))


# --- ROUTE 4: Logout Action ---
@app.route("/logout")
def logout():
    """Record the sign-out, clear the session and return to /login."""
    username = session.get("username", "")
    if session.get("user_id"):
        record_event("auth.logout", user_id=session.get("user_id"), username=username,
                     role=session.get("role"), ip=request.remote_addr, method="GET",
                     path="/logout", status=302)
    session.clear()
    if username:
        flash(f"Successfully logged out {username}", "info")
    else:
        flash("Successfully logged out", "info")
    return redirect(url_for("login"))

# --- Helpers: Admin Dashboard advanced reporting periods ---
_ADMIN_MONTHS = ("January", "February", "March", "April", "May", "June",
                 "July", "August", "September", "October", "November", "December")

# The dashboard opens on the current year, not "All Time" (owner call
# 2026-10-17). Named here so the route default and the card's pill can never
# disagree about what "no dates chosen" means.
# CHANGE HERE: the window the Stock Flow card shows when no dates are chosen.
DEFAULT_ADMIN_PERIOD = "This Year"


def _earliest_activity_date():
    """Earliest transaction date across the four modules, for a truthful
    "All Time".

    The UNION keeps this NULL-safe: MySQL's LEAST() returns NULL if ANY
    argument is NULL, so an empty table would poison the whole expression. The
    fallback keeps a dashboard renderable if the query ever fails.
    """
    try:
        conn = get_db_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("""
            SELECT MIN(d) AS d FROM (
                SELECT MIN(date_requested) AS d FROM purchase_requests
                UNION ALL SELECT MIN(date_requested) FROM `withdraw`
                UNION ALL SELECT MIN(date_returned)  FROM `return`
                UNION ALL SELECT MIN(iar_date)       FROM iar
            ) x WHERE d IS NOT NULL
        """)
        found = (cur.fetchone() or {}).get("d")
        cur.close()
        conn.close()
        return found.date() if found else datetime.now().date().replace(month=1, day=1)
    except Exception as err:
        print(f"[_earliest_activity_date] {err}")
        return datetime.now().date().replace(month=1, day=1)


def _admin_scope_period(chart_filter, filter_year, filter_week, today):
    """Resolve ONE analytics scope's period to (start_date, end_date, granularity).

    This is the whole filter for the admin dashboard now (owner call
    2026-10-18): a named period, an optional year for a month view, and an
    optional week of that month. The By Date and By Year custom ranges were
    DELETED, not fixed - they were the source of every "impossible filter"
    complaint (a future start year, an end year before the start year, a
    silently discarded pair).

    Every named period spans its WHOLE calendar extent and is never truncated
    at today, so an in-progress period still shows the months that have not
    happened yet: "This Year" is always 12 buckets and "Q4" is always
    Oct/Nov/Dec. A reader can then see that a month simply has no records
    instead of wondering whether the chart is broken.

    THE YEAR NARROWS EVERY PERIOD (owner call 2026-10-21). The Year box is
    not a month-view-only helper: it is the year the whole scope sits in, so
    "All Time + 2025" is the calendar year 2025 and "Q1 + 2025" is Jan-Mar
    2025. Before this, the year was read ONLY inside the month branch, so
    every other period silently discarded it - the card kept its old label
    and its old data while the badge counted the year as if it had been
    applied. That is the "I picked 2025 and nothing happened" bug.
    """
    from calendar import monthrange
    first_of = lambda y, m: date(y, m, 1)
    last_of = lambda y, m: date(y, m, monthrange(y, m)[1])

    # The year a period is anchored to. A year typed into the panel overrides
    # the period's own year: "This Year" means the current year, but
    # "This Year + 2025" means 2025.
    anchor_year = filter_year or today.year

    def week_window(y, m):
        """1-7, 8-14, 15-21, and 22-to-the-end of the month."""
        if filter_week >= 4:
            return date(y, m, 22), last_of(y, m), "day"
        d0 = (filter_week - 1) * 7 + 1
        return date(y, m, d0), date(y, m, d0 + 6), "day"

    if chart_filter == "This Month":
        m = today.month
        if filter_week:
            return week_window(anchor_year, m)
        return first_of(anchor_year, m), last_of(anchor_year, m), "day"
    if chart_filter == "This Year":
        return first_of(anchor_year, 1), last_of(anchor_year, 12), "month"
    if chart_filter == "Last Year":
        y = filter_year or (today.year - 1)
        return first_of(y, 1), last_of(y, 12), "month"
    if chart_filter in ("Q1", "Q2", "Q3", "Q4"):
        sm = (int(chart_filter[1]) - 1) * 3 + 1
        return first_of(anchor_year, sm), last_of(anchor_year, sm + 2), "month"
    if chart_filter in _ADMIN_MONTHS:
        m = _ADMIN_MONTHS.index(chart_filter) + 1
        if filter_week:
            return week_window(anchor_year, m)
        return first_of(anchor_year, m), last_of(anchor_year, m), "day"
    # All Time - every month from the first record to the end of the current
    # month. This used to mean "the last 6 months", which is not what the label
    # says. A year narrows it to that one calendar year.
    if filter_year:
        return first_of(filter_year, 1), last_of(filter_year, 12), "month"
    earliest = _earliest_activity_date()
    return (first_of(earliest.year, earliest.month),
            last_of(today.year, today.month), "month")


def _sf_date_range(args, scope, today, default_period=DEFAULT_ADMIN_PERIOD):
    """Resolve the Stock Flow card's window from its Start / End date boxes.

    Owner call 2026-12-08: the funnel pop-out is gone; the reader types a
    start and an end date directly under the card header. The two boxes belong
    together - one alone is refused - and the window may not reach into the
    future or run backwards. An invalid pair falls back to `default_period`
    (Admin: This Year, Staff: All Time) and carries an `error` the route
    flashes, so a hand-typed URL can never render a window it refused.

    The bucket grain follows the span (day up to a month, month up to two
    years, year beyond) so the chart stays readable whatever window is picked.
    """
    def raw(name):
        return (args.get(scope + "_" + name, "") or "").strip()

    start_raw, end_raw = raw("start"), raw("end")
    start = report_specs._parse(start_raw)
    end = report_specs._parse(end_raw)

    error = None
    if start_raw or end_raw:
        if start is None or end is None:
            error = ("Choose both a start and an end date. "
                     "Showing the default range instead.")
        elif start > today or end > today:
            error = ("A stock flow range cannot include future dates. "
                     "Showing the default range instead.")
        elif start > end:
            error = ("The start date must be on or before the end date. "
                     "Showing the default range instead.")

    if error or start is None or end is None:
        start, end, granularity = _admin_scope_period(
            default_period, None, 0, today)
        return {
            "scope": scope,
            "start": start, "end": end, "granularity": granularity,
            "label": default_period, "count": 0,
            "params": {}, "start_raw": "", "end_raw": "",
            "max_date": today.isoformat(), "is_custom": False,
            "error": error,
        }

    days = (end - start).days + 1
    if days <= 31:
        granularity = "day"
    elif days <= 731:
        granularity = "month"
    else:
        granularity = "year"
    return {
        "scope": scope,
        "start": start, "end": end, "granularity": granularity,
        "label": report_specs._span(start, end), "count": 1,
        "params": {scope + "_start": start.isoformat(),
                   scope + "_end": end.isoformat()},
        "start_raw": start.isoformat(), "end_raw": end.isoformat(),
        "max_date": today.isoformat(), "is_custom": True,
        "error": None,
    }


def _admin_bucket_labels(start, end, granularity):
    """The display labels for one analytics window, in bucket order.

    Shared by every series that draws against the same axis. A month bucket
    carries the year ONLY when the window spans more than one calendar year -
    "Jan ... Dec" would otherwise repeat once per year and the axis becomes a
    loop nobody can read. Never the "Oct '25" apostrophe form: that reads like
    a day of the month (owner call 2026-10-21).
    """
    if granularity == "year":
        return [str(y) for y in range(start.year, end.year + 1)]
    labels = []
    if granularity == "day":
        d = start
        while d <= end:
            labels.append(f"{d.strftime('%b')} {d.day}")
            d += timedelta(days=1)
        return labels
    multi_year = start.year != end.year
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        month_name = datetime(y, m, 1).strftime("%b")
        labels.append(f"{month_name} {y}" if multi_year else month_name)
        m += 1
        if m == 13:
            m, y = 1, y + 1
    return labels


def _admin_period_counts(cur, table, date_col, start, end, granularity):
    """Zero-filled (labels, values) for a period at day / month / year grain."""
    keys = _admin_bucket_keys(start, end, granularity)
    labels = _admin_bucket_labels(start, end, granularity)
    lo = start.strftime("%Y-%m-%d 00:00:00")
    hi = end.strftime("%Y-%m-%d 23:59:59")
    got = {}
    if granularity == "year":
        cur.execute(
            f"SELECT YEAR({date_col}) AS k, COUNT(*) AS c FROM {table} "
            f"WHERE {date_col} BETWEEN %s AND %s "
            f"GROUP BY YEAR({date_col}) ORDER BY k ASC",
            (lo, hi),
        )
        for r in cur.fetchall() or []:
            try:
                got[("Y", int(r["k"]))] = int(r["c"])
            except (TypeError, ValueError, KeyError):
                continue
    elif granularity == "day":
        cur.execute(
            f"SELECT DAY({date_col}) AS k, MONTH({date_col}) AS mo, "
            f"YEAR({date_col}) AS yr, COUNT(*) AS c FROM {table} "
            f"WHERE {date_col} BETWEEN %s AND %s "
            f"GROUP BY YEAR({date_col}), MONTH({date_col}), DAY({date_col})",
            (lo, hi),
        )
        for r in cur.fetchall() or []:
            try:
                got[("D", int(r["yr"]), int(r["mo"]), int(r["k"]))] = int(r["c"])
            except (TypeError, ValueError, KeyError):
                continue
    else:
        cur.execute(
            f"SELECT DATE_FORMAT({date_col}, '%Y-%m') AS k, COUNT(*) AS c "
            f"FROM {table} WHERE {date_col} BETWEEN %s AND %s "
            f"GROUP BY DATE_FORMAT({date_col}, '%Y-%m') ORDER BY k ASC",
            (lo, hi),
        )
        for r in cur.fetchall() or []:
            try:
                y, m = str(r["k"]).split("-")
                got[("M", int(y), int(m))] = int(r["c"])
            except (TypeError, ValueError, KeyError):
                continue
    return labels, [got.get(k, 0) for k in keys]


def _admin_bucket_keys(start, end, granularity):
    """The bucket keys _admin_period_series aligns against, in display order.

    Keys are uniform tuples - ('D', y, m, d) by day, ('M', y, m) by month - so
    the series helper never has to care which granularity is in play.
    """
    keys = []
    if granularity == "day":
        d = start
        while d <= end:
            keys.append(("D", d.year, d.month, d.day))
            d += timedelta(days=1)
    elif granularity == "year":
        for y in range(start.year, end.year + 1):
            keys.append(("Y", y))
    else:
        y, m = start.year, start.month
        while (y, m) <= (end.year, end.month):
            keys.append(("M", y, m))
            m += 1
            if m == 13:
                m, y = 1, y + 1
    return keys


def _stock_flow_series(cur, start, end, granularity):
    """Units in vs out per bucket, read from the SIGNED stock_movements ledger.

    quantity_change is positive when stock arrives (IAR approval, legacy
    RIS-linked returns) and negative when it leaves (withdrawal approval, and
    the broken-Equipment write-off a direct return produces at approval). One
    grouped query therefore supplies both directions.
    Buckets reuse _admin_bucket_keys, so the series lands on exactly the axis
    its labels describe.
    """
    keys = _admin_bucket_keys(start, end, granularity)
    index = {k: i for i, k in enumerate(keys)}
    ins, outs = [0] * len(keys), [0] * len(keys)
    cur.execute(
        "SELECT YEAR(created_at) AS yr, MONTH(created_at) AS mo, "
        "DAY(created_at) AS dy, "
        "SUM(CASE WHEN quantity_change > 0 THEN quantity_change ELSE 0 END) AS qin, "
        "SUM(CASE WHEN quantity_change < 0 THEN -quantity_change ELSE 0 END) AS qout "
        "FROM stock_movements WHERE created_at BETWEEN %s AND %s "
        "GROUP BY yr, mo, dy",
        (start.strftime("%Y-%m-%d 00:00:00"), end.strftime("%Y-%m-%d 23:59:59")),
    )
    for r in cur.fetchall() or []:
        try:
            y, mo, dy = int(r["yr"]), int(r["mo"]), int(r["dy"])
        except (TypeError, ValueError, KeyError):
            continue
        if granularity == "day":
            bucket = ("D", y, mo, dy)
        elif granularity == "year":
            bucket = ("Y", y)
        else:
            bucket = ("M", y, mo)
        slot = index.get(bucket)
        if slot is None:
            continue
        ins[slot] += int(r.get("qin") or 0)
        outs[slot] += int(r.get("qout") or 0)
    return _admin_bucket_labels(start, end, granularity), ins, outs


def _product_code(product_id):
    """PRD-0004 style display code, matching the rest of the app."""
    try:
        return f"PRD-{int(product_id):04d}"
    except (TypeError, ValueError):
        return str(product_id or "—")


def _stock_watchlist(items, limit=8):
    """(rows, total) for products at or below their reorder point.

    Out-of-stock first, then the biggest shortfall, so the list answers "what
    do I buy next" without the reader doing the arithmetic. `total` is the
    FULL count, so the card can say "8 of 14" when the list is capped.
    """
    rows = []
    for item in items:
        try:
            stock = int(item.get("current_stock", 0) or 0)
            reorder = int(item.get("reorder_level", 0) or 0)
        except (TypeError, ValueError):
            continue
        if stock > reorder:
            continue
        rows.append({
            "product_code": _product_code(item.get("product_id")),
            "item_name": item.get("product_name") or "—",
            "category": item.get("category") or "General",
            "unit": item.get("unit") or "",
            "stock": stock,
            "reorder": reorder,
            "shortfall": max(reorder - stock, 0),
            "status": "Out of Stock" if stock <= 0 else "Low Stock",
        })
    rows.sort(key=lambda w: (0 if w["status"] == "Out of Stock" else 1,
                             -w["shortfall"], w["item_name"].lower()))
    return rows[:limit], len(rows)


def _stock_kpi_cards(summary, units_on_hand=0):
    """The five Stock KPI cards, in display order.

    Presentation (label, value, icon, tone, caption) lives here so the Admin
    and Staff sheets render the SAME strip from one definition; only each
    card's link differs per role. `stock_status` is the Inventory filter
    bucket the card drills into.

    The Asset Value card was REMOVED on 2026-12-08 at the owner's request and
    must NOT return (the Inventory ledger keeps its own Asset Value KPI —
    a different page). The band is five tiles again since 2026-12-10 so it
    balances the five Pending Work tiles beside it: In + Low + Out partition
    the tracked set (see get_inventory_summary), and Tracked Items plus Units
    On Hand restate that set's size and depth in one glance. Units On Hand is
    the SUM of `current_stock` over the SAME received-items list both
    dashboard routes already fetch for the watchlist — computed by the
    caller, so this builder adds no query.

    `bucket` names the pop-up slice (GET /dashboard/kpi-peek). In/Low/Out are
    their own keys; Tracked and Units share the `tracked` slice (the full
    received-items list), because both describe that same set.
    """
    def count(key):
        try:
            return int(summary.get(key, 0) or 0)
        except (TypeError, ValueError):
            return 0
    try:
        units = int(units_on_hand or 0)
    except (TypeError, ValueError):
        units = 0
    return [
        {"key": "in_stock", "bucket": "in_stock", "label": "In Stock",
         "value": f"{count('in_stock_count'):,}",
         "icon": "k-check", "tone": "green",
         "sub": "Above the reorder level", "stock_status": "In Stock"},
        {"key": "low", "bucket": "low", "label": "Low Stock",
         "value": f"{count('low_stock_count'):,}",
         "icon": "k-alert", "tone": "amber",
         "sub": "At or below reorder level", "stock_status": "Low Stock"},
        {"key": "out", "bucket": "out", "label": "Out of Stock",
         "value": f"{count('out_of_stock_count'):,}",
         "icon": "k-reject", "tone": "red",
         "sub": "Nothing on hand", "stock_status": "Out of Stock"},
        {"key": "tracked", "bucket": "tracked", "label": "Tracked Items",
         "value": f"{count('total_unique'):,}",
         "icon": "k-products", "tone": "purple",
         "sub": "Items received on an IAR"},
        {"key": "units", "bucket": "tracked", "label": "Units On Hand",
         "value": f"{units:,}",
         "icon": "n-inventory", "tone": "blue",
         "sub": "Total units in stock"},
    ]


# --- Dashboard KPI sections (2026-12-08) -----------------------------------
# Every module's KPI row now also lives on BOTH dashboards, sectioned in
# workflow order (Inventory first, then PR -> DR -> IAR -> Withdraw -> Return)
# with the analytics cards below. Each card is a BUTTON: it opens a pop-up of
# that bucket's records (`GET /dashboard/kpi-peek`) with a footer link into
# the module already filtered the same way. Counts come from the SAME read
# each module page uses, so a dashboard card can never disagree with the page
# it opens. CHANGE HERE: a card's label/icon/tone/caption. Its `bucket` must
# stay inside `_KPI_PEEK_KINDS[kind]` or the pop-up answers 400.

def _fmt_count(value):
    """Comma-formatted whole number; a bad value reads 0, never crashes."""
    try:
        return f"{int(value or 0):,}"
    except (TypeError, ValueError):
        return "0"


def _pr_dashboard_kpis():
    """The three PR cards (same SQL the PR page's KPI row runs).

    "Awaiting Procurement" (added 2026-12-08) counts director-approved PRs
    whose po_status is still Pending — the queue procurement actually has to
    work. The retired "Director Approved" card wore that caption while
    counting EVERY director approval, including the ones procurement had
    already cleared, so its number never matched the work it described.
    """
    kpi = {"total": 0, "pending": 0, "awaiting": 0, "dual": 0, "rejected": 0}
    try:
        conn = get_db_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("""
            SELECT COUNT(*) AS total,
                   SUM(status = 'Pending') AS pending,
                   SUM(status = 'Approved' AND COALESCE(po_status, 'Pending') = 'Pending') AS awaiting_procurement,
                   SUM(status = 'Approved' AND COALESCE(po_status, 'Pending') = 'Approved') AS dual_approved,
                   SUM(status = 'Rejected' OR COALESCE(po_status, 'Pending') = 'Rejected') AS rejected
            FROM purchase_requests
        """)
        row = cur.fetchone() or {}
        kpi["total"] = int(row.get("total") or 0)
        kpi["pending"] = int(row.get("pending") or 0)
        kpi["awaiting"] = int(row.get("awaiting_procurement") or 0)
        kpi["dual"] = int(row.get("dual_approved") or 0)
        kpi["rejected"] = int(row.get("rejected") or 0)
        cur.close()
        conn.close()
    except Exception as err:
        print(f"[dashboard_kpis] PR error: {err}")
    return [
        # Pending leads the row (owner call 2026-12-08): the queue that needs
        # a decision is the first card a reader should meet.
        {"bucket": "pending", "label": "Pending PR", "value": _fmt_count(kpi["pending"]),
         "icon": "k-alert", "tone": "amber", "sub": "Awaiting director decision"},
        {"bucket": "awaiting", "label": "Awaiting Procurement", "value": _fmt_count(kpi["awaiting"]),
         "icon": "k-check", "tone": "blue", "sub": "Director approved — procurement has not cleared it"},
        {"bucket": "dual", "label": "Fully Approved", "value": _fmt_count(kpi["dual"]),
         "icon": "k-checks", "tone": "green", "sub": "Director + procurement cleared — ready for IAR"},
    ]


def _dr_dashboard_kpis():
    """The three Delivery Receipt cards (get_dr_status_counts)."""
    try:
        dr_kpi = get_dr_status_counts()
    except Exception as err:
        print(f"[dashboard_kpis] DR error: {err}")
        dr_kpi = {"Total": 0, "Pending": 0, "Received": 0, "Cancelled": 0}
    return [
        {"bucket": "pending", "label": "Pending Delivery", "value": _fmt_count(dr_kpi.get("Pending")),
         "icon": "k-pending", "tone": "amber", "sub": "Handed over — awaiting an IAR"},
        {"bucket": "received", "label": "Received Delivery", "value": _fmt_count(dr_kpi.get("Received")),
         "icon": "k-checks", "tone": "green", "sub": "Accepted by an IAR — immutable"},
        {"bucket": "cancelled", "label": "Cancelled Delivery", "value": _fmt_count(dr_kpi.get("Cancelled")),
         "icon": "i-x", "tone": "red", "sub": "Voided before acceptance"},
    ]


def _iar_dashboard_kpis():
    """The three IAR cards (inline status counts + get_iar_status_counts)."""
    kpi = {"total": 0, "complete": 0, "partial": 0, "pending": 0, "injected": 0}
    try:
        conn = get_db_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("""
            SELECT COUNT(*) AS total,
                   SUM(status = 'Pending') AS pending,
                   SUM(status = 'Received') AS injected
            FROM iar
        """)
        row = cur.fetchone() or {}
        kpi["total"] = int(row.get("total") or 0)
        kpi["pending"] = int(row.get("pending") or 0)
        kpi["injected"] = int(row.get("injected") or 0)
        cur.close()
        conn.close()
    except Exception as err:
        print(f"[dashboard_kpis] IAR error: {err}")
    try:
        status_counts = get_iar_status_counts()
        kpi["complete"] = int(status_counts.get("complete") or 0)
        kpi["partial"] = int(status_counts.get("partial") or 0)
    except Exception as err:
        print(f"[dashboard_kpis] IAR status error: {err}")
    return [
        {"bucket": "pending", "label": "Pending IAR", "value": _fmt_count(kpi["pending"]),
         "icon": "k-pending", "tone": "amber", "sub": "Not injected yet — awaiting approval"},
        {"bucket": "complete", "label": "Complete IAR", "value": _fmt_count(kpi["complete"]),
         "icon": "k-checks", "tone": "green", "sub": "Fully received lines"},
        {"bucket": "partial", "label": "Partial IAR", "value": _fmt_count(kpi["partial"]),
         "icon": "k-alert", "tone": "orange", "sub": "Not complete — remainder outstanding"},
    ]


def _withdraw_dashboard_kpis():
    """The three Withdrawal (RIS) cards (same _withdraw_kpi the page reads)."""
    try:
        kpi = _withdraw_kpi()
    except Exception as err:
        print(f"[dashboard_kpis] Withdraw error: {err}")
        kpi = {"total": 0, "pending": 0, "approved": 0, "rejected": 0}
    return [
        {"bucket": "pending", "label": "Pending Withdrawal", "value": _fmt_count(kpi.get("pending")),
         "icon": "k-pending", "tone": "amber", "sub": "Awaiting issuance decision"},
        {"bucket": "approved", "label": "Approved Withdrawal", "value": _fmt_count(kpi.get("approved")),
         "icon": "k-checks", "tone": "green", "sub": "Issued — stock deducted"},
        {"bucket": "rejected", "label": "Rejected Withdrawal", "value": _fmt_count(kpi.get("rejected")),
         "icon": "k-reject", "tone": "red", "sub": "Disapproved requests"},
    ]


def _return_dashboard_kpis():
    """The three Return cards (same _return_kpi the page reads)."""
    try:
        kpi = _return_kpi()
    except Exception as err:
        print(f"[dashboard_kpis] Return error: {err}")
        kpi = {"total": 0, "pending": 0, "approved": 0, "rejected": 0}
    return [
        {"bucket": "pending", "label": "Pending Return", "value": _fmt_count(kpi.get("pending")),
         "icon": "k-pending", "tone": "amber", "sub": "Awaiting processing decision"},
        {"bucket": "approved", "label": "Approved Return", "value": _fmt_count(kpi.get("approved")),
         "icon": "k-checks", "tone": "green", "sub": "Processed & actioned"},
        {"bucket": "rejected", "label": "Rejected Return", "value": _fmt_count(kpi.get("rejected")),
         "icon": "k-reject", "tone": "red", "sub": "Rejected slips"},
    ]


# The two labelled bands both dashboards render INSIDE one holder card
# (owner layout 2026-12-10):
#   Inventory     In Stock · Low Stock · Out of Stock · Tracked Items · Units On Hand
#   Pending Work  Pending PR · Pending Delivery · Pending IAR · Pending Withdrawal ·
#                 Pending Return
# Five tiles per band keeps the two rows equal, so the holder reads as one
# compact block instead of the retired 18-card grid.
_DASH_KPI_GROUPS = (
    ("inventory", "Inventory"),
    ("pending", "Pending Work"),
)

# Every module builder returns its Pending card FIRST (owner call 2026-12-08),
# so the Pending Work band takes index 0 instead of re-deriving five counts.
# Labels here are the zero fallback only — a healthy builder supplies its own.
_PENDING_KPI_SOURCES = (
    ("pr", "Pending PR", _pr_dashboard_kpis),
    ("dr", "Pending Delivery", _dr_dashboard_kpis),
    ("iar", "Pending IAR", _iar_dashboard_kpis),
    ("withdraw", "Pending Withdrawal", _withdraw_dashboard_kpis),
    ("return", "Pending Return", _return_dashboard_kpis),
)


def _pending_kpi_tile(kind, label, builder):
    """The builder's Pending card, stamped with its module kind.

    A builder swallows its own read failure and returns an empty list, so fall
    back to a zero card rather than raising IndexError — a dashboard must never
    crash over a KPI. The `kind` stamp is what lets one band mix modules: every
    tile's pop-up and module link resolve through its OWN module kind.
    """
    cards = builder() or []
    if cards:
        return dict(cards[0], kind=kind)
    return {"kind": kind, "key": "pending", "bucket": "pending",
            "label": label, "value": "0", "icon": "k-pending",
            "tone": "amber", "sub": "Records awaiting action"}


def _dashboard_kpi_groups(stock_kpis):
    """Two labelled bands of five tiles, in display order.

    Returns [{key,title,cards}, {key,title,cards}] — both templates render one
    `.kpi-band` per entry and a `.kpi-band-grid` of cards inside it, so the two
    roles cannot drift. Every card carries a `kind`; the templates fall back to
    the band key only for cards that never got one.
    """
    return [
        {"key": "inventory", "title": "Inventory",
         "cards": [dict(c, kind="inventory") for c in stock_kpis]},
        {"key": "pending", "title": "Pending Work",
         "cards": [_pending_kpi_tile(kind, label, builder)
                   for kind, label, builder in _PENDING_KPI_SOURCES]},
    ]


def _admin_top_items(cur, items_table, parent_table, parent_pk, fk_col, qty_col,
                     parent_date_col, start, end, bounded, limit=5,
                     parent_status_col=None, parent_status_value=None):
    """Top items by quantity, optionally restricted to a period.

    A parent record that is still Pending has moved no stock, so it must not
    be ranked (a Pending withdrawal once put "Ballpen" on the Top 10 while
    its slip was unapproved). The status column and value are constants the
    caller passes; only the VALUE is bound, never interpolated.
    """
    status_sql = ""
    status_args = ()
    if parent_status_col and parent_status_value is not None:
        status_sql = f" AND p.{parent_status_col} = %s"
        status_args = (parent_status_value,)
    if bounded:
        cur.execute(
            f"SELECT i.item_name AS name, SUM(i.{qty_col}) AS qty "
            f"FROM {items_table} i JOIN {parent_table} p ON p.{parent_pk} = i.{fk_col} "
            f"WHERE p.{parent_date_col} BETWEEN %s AND %s{status_sql} "
            f"GROUP BY i.item_name ORDER BY qty DESC LIMIT {int(limit)}",
            (start.strftime("%Y-%m-%d 00:00:00"), end.strftime("%Y-%m-%d 23:59:59")) + status_args,
        )
    elif status_sql:
        cur.execute(
            f"SELECT i.item_name AS name, SUM(i.{qty_col}) AS qty "
            f"FROM {items_table} i JOIN {parent_table} p ON p.{parent_pk} = i.{fk_col} "
            f"WHERE 1=1{status_sql} "
            f"GROUP BY i.item_name ORDER BY qty DESC LIMIT {int(limit)}",
            status_args,
        )
    else:
        cur.execute(
            f"SELECT i.item_name AS name, SUM(i.{qty_col}) AS qty "
            f"FROM {items_table} i GROUP BY i.item_name "
            f"ORDER BY qty DESC LIMIT {int(limit)}"
        )
    return [{"name": r.get("name") or "—", "qty": int(r.get("qty") or 0)}
            for r in (cur.fetchall() or [])]


# --- ROUTE 5: Admin Dashboard (5-tier control center: withdrawals + returns) ---
def _admin_activity_url(action, record_id):
    """Deep link for one activity row, straight to that record's View modal.

    Each module page reads ?open=<id> and calls the openViewModal(id) it already
    has. Any missing id or unknown action falls back to the plain module list so
    a row is never a dead link.
    """
    try:
        rid = int(record_id)
    except (TypeError, ValueError):
        rid = 0
    routes = {
        "Created PR": ("pr_management", "/pr"),
        "Received IAR": ("delivery_dashboard", "/delivery"),
        "Withdrew Item": ("admin_withdraw_dashboard", "/admin/withdraw"),
        "Returned Item": ("admin_return_dashboard", "/admin/returns"),
    }
    entry = routes.get(str(action or ""))
    if not entry:
        return "#"
    endpoint, fallback = entry
    if rid <= 0:
        return fallback
    try:
        return url_for(endpoint, open=rid)
    except Exception:
        return fallback


# --- Recent Activity filter (owner call 2026-11-03) -------------------------
# The card used to be hardcoded to today, which made it read as broken every
# morning. These four windows and five type choices are the whole filter; the
# SQL predicates are static strings, never user input.
# CHANGE HERE: how far back each Recent Activity window reaches. The SQL uses
# INTERVAL 6 / 29 DAY because "today" counts as one of the days.
_ADMIN_ACT_PERIODS = {
    "today": ("Today", "DATE({col}) = CURDATE()"),
    "7d": ("Last 7 Days", "DATE({col}) >= DATE_SUB(CURDATE(), INTERVAL 6 DAY)"),
    "30d": ("Last 30 Days", "DATE({col}) >= DATE_SUB(CURDATE(), INTERVAL 29 DAY)"),
    "all": ("All Time", "1 = 1"),
}
_ADMIN_ACT_TYPE_LABELS = {
    "all": "All Activity",
    "pr": "Purchase Requests",
    "iar": "IARs",
    "withdraw": "Withdrawals",
    "return": "Returns",
}
# CHANGE HERE: the four sources the Recent Activity card can show.
# Each tuple is (filter key, caption, FROM clause, date column, number column,
# status column, id column). Add a new module here AND add its key to
# `_ADMIN_ACT_TYPE_LABELS`, or the dropdown will not offer it.
_ADMIN_ACT_BRANCHES = (
    ("pr", "Created PR", "purchase_requests pr JOIN users u ON pr.user_id = u.id",
     "pr.date_requested", "pr.pr_number", "pr.status", "pr.pr_id"),
    ("withdraw", "Withdrew Item", "`withdraw` w JOIN users u ON w.user_id = u.id",
     "w.date_requested", "w.ris_number", "w.status", "w.withdraw_id"),
    ("return", "Returned Item", "`return` rt JOIN users u ON rt.user_id = u.id",
     "rt.date_returned", "rt.return_number", "rt.status", "rt.return_id"),
    ("iar", "Received IAR", "iar dl JOIN users u ON dl.user_id = u.id",
     "dl.iar_date", "dl.iar_number", "dl.status", "dl.iar_id"),
)


def _admin_activity_filter(args):
    """Parse the Recent Activity filter out of the request.

    Unknown values degrade to the defaults (today / all activity) rather than
    erroring, so a hand-written or stale URL always renders a card.
    """
    period = (args.get("act_period", "") or "").strip() or "today"
    if period not in _ADMIN_ACT_PERIODS:
        period = "today"
    kind = (args.get("act_type", "") or "").strip() or "all"
    if kind not in _ADMIN_ACT_TYPE_LABELS:
        kind = "all"

    params = {}
    if period != "today":
        params["act_period"] = period
    if kind != "all":
        params["act_type"] = kind

    return {
        "period": period,
        "type": kind,
        "label": _ADMIN_ACT_PERIODS[period][0],
        "type_label": _ADMIN_ACT_TYPE_LABELS[kind],
        "count": len(params),
        "params": params,
    }


@app.route("/admin_dashboard")
def admin_dashboard():
    """Render the Admin dashboard: stock health KPIs, watchlist, flow, activity."""
    if "user_id" not in session:
        flash("Please log in to access the dashboard.", "error")
        return redirect(url_for("login"))
    if session.get("role") != "Admin":
        flash("You do not have permission to access the admin dashboard.", "error")
        return redirect(url_for("login"))

    # --- Per-card filters -------------------------------------------------
    # The dashboard is stock-first (owner call 2026-11-14): the Stock Flow card
    # - and the Top 10 Items Used ranking that rides on it - is the only
    # period-bound card, and it reads the "sf" scope. Recent Activity keeps its
    # own filter, and the two never disturb each other.
    today = datetime.now().date()
    sf_scope = _sf_date_range(request.args, "sf", today,
                              default_period=DEFAULT_ADMIN_PERIOD)
    if sf_scope["error"]:
        flash(sf_scope["error"], "error")
    act_scope = _admin_activity_filter(request.args)

    # --- Safe defaults: a DB hiccup must never blank the page ---------------
    summary = {"total_unique": 0, "total_asset_value": 0, "low_stock_count": 0,
               "out_of_stock_count": 0, "in_stock_count": 0}
    stock_kpis = _stock_kpi_cards(summary)
    watchlist, watchlist_total = [], 0
    items = []
    flow_labels, flow_in, flow_out = [], [], []
    top_items = []
    system_activity = []

    try:
        # --- Global inventory health (existing helper, core/db.py-backed) ---
        # received_only: the dashboard reports the LEDGER, so a catalog entry
        # that no accepted IAR has delivered yet is not "tracked stock" here.
        try:
            summary = get_inventory_summary(received_only=True) or summary
        except Exception as err:
            print(f"[admin_dashboard] summary error: {err}")

        conn = get_db_connection()
        cur = conn.cursor(dictionary=True)

        # --- Stock in vs out, from the SIGNED stock_movements ledger ---------
        try:
            flow_labels, flow_in, flow_out = _stock_flow_series(
                cur, sf_scope["start"], sf_scope["end"], sf_scope["granularity"])
        except Exception as err:
            print(f"[admin_dashboard] stock flow error: {err}")
            flow_labels, flow_in, flow_out = [], [], []

        # --- Top 10 items used (by withdrawn quantity) -----------------------
        # TOP 10 RIDES ON THE STOCK FLOW FILTER: it has no funnel of its own, so
        # the reader sees that filter's label on its card and the ranking must
        # obey exactly that window - otherwise the label would be lying.
        try:
            top_items = _admin_top_items(
                cur, "withdraw_items", "`withdraw`", "withdraw_id", "withdraw_id",
                "quantity", "date_requested",
                sf_scope["start"], sf_scope["end"], True, limit=10,
                parent_status_col="status", parent_status_value="Approved")
        except Exception as err:
            print(f"[admin_dashboard] top items error: {err}")
            top_items = []

        # --- Watchlist -------------------------------------------------------
        # get_inventory_items already applies effective_reorder_for(), so these
        # statuses agree with the Inventory page and the bell by construction.
        try:
            items = get_inventory_items(received_only=True) or []
        except Exception as err:
            print(f"[admin_dashboard] inventory items error: {err}")
            items = []
        watchlist, watchlist_total = _stock_watchlist(items)

        # --- Recent activity ledger (Admin + Staff), newest 25, each row links
        #     straight to its record's View modal via ?open=<id>.
        #     The card's own filter (period + activity type) decides the date
        #     predicate and which branches exist in the UNION. Every value here
        #     comes from the static tables above, never from the request. ---
        try:
            predicate = _ADMIN_ACT_PERIODS[act_scope["period"]][1]
            branches = [
                f"(SELECT {date_col} AS d, u.username AS u, '{action}' AS a, "
                f"{ref_col} AS r, {status_col} AS s, {id_col} AS id "
                f"FROM {source} WHERE {predicate.format(col=date_col)})"
                for key, action, source, date_col, ref_col, status_col, id_col
                in _ADMIN_ACT_BRANCHES
                if act_scope["type"] in ("all", key)
            ]
            cur.execute(" UNION ALL ".join(branches)
                        + " ORDER BY d DESC LIMIT 25")
            rows = cur.fetchall() or []
            system_activity = [{
                "date": str(r.get("d") or "—")[:10],
                "user": r.get("u") or "—",
                "action": r.get("a") or "—",
                "ref": r.get("r") or "—",
                "status": str(r.get("s") or "Pending"),
                # Deep link straight to that record's View modal. The module
                # pages read ?open= and call their existing openViewModal(id),
                # so no new modal code exists anywhere.
                "url": _admin_activity_url(r.get("a"), r.get("id")),
            } for r in rows]
        except Exception as err:
            print(f"[admin_dashboard] system activity error: {err}")
            system_activity = []

        try:
            cur.close()
            conn.close()
        except Exception:
            pass
    except Exception as err:
        # Never crash the dashboard — cleared defaults above still render.
        print(f"[admin_dashboard] backend error: {err}")

    # The held KPI bands: In Stock / Low Stock / Out of Stock / Tracked /
    # Units On Hand, then one Pending tile per module. Units On Hand sums the
    # SAME received-items list the watchlist just used, so it adds no query.
    # This runs AFTER the try: `items` is a safe [] on any failure, and the
    # module builders swallow their own DB errors and return zero cards.
    units_on_hand = 0
    for it in items:
        try:
            units_on_hand += int(it.get("current_stock") or 0)
        except (TypeError, ValueError):
            continue
    stock_kpis = _stock_kpi_cards(summary, units_on_hand)
    kpi_groups = _dashboard_kpi_groups(stock_kpis)

    # Each GET form keeps the OTHER scopes' custom params as hidden fields, and
    # every Clear link keeps them too. Jinja allows only ONE ** expansion per
    # url_for call, so the merges happen here (keys are scope-prefixed, so they
    # can never collide).
    sf_keep_params = dict(act_scope["params"])
    panel_extra_params = dict(sf_scope["params"])

    return safe_render_template(
        "Admin Dashboards/admin_dashboard.html",
        username=session.get("username"),
        role=session.get("role"),
        full_name=session.get("full_name"),
        show_skeleton=(request.args.get("welcome", "") == "1"),
        summary=summary,
        kpi_groups=kpi_groups,
        watchlist=watchlist, watchlist_total=watchlist_total,
        flow_labels=flow_labels, flow_in=flow_in, flow_out=flow_out,
        top_items=top_items,
        system_activity=system_activity,
        act_scope=act_scope,
        # The Stock Flow card's own window: the two date boxes, the pill's
        # label and the resolved start/end the chart reads.
        sf_scope=sf_scope,
        sf_keep_params=sf_keep_params,
        panel_extra_params=panel_extra_params,
    )

# --- ROUTE 6: Staff Dashboard (stock-first analytics, no Quick Actions) ---
@app.route("/staff_dashboard")
def staff_dashboard():
    """Render the Staff dashboard: the same stock-health picture as Admin,
    plus the reader's own recent activity."""
    if "user_id" not in session:
        flash("Please log in to access the staff dashboard.", "error")
        return redirect(url_for("login"))
    if session.get("role") != "Staff":
        flash("You do not have permission to access this page.", "error")
        return redirect(url_for("login"))

    user_id = session.get("user_id")

    # --- The one period-bound card ----------------------------------------
    # Staff keep their All Time default (owner call 2026-10-18): the Stock Flow
    # chart and the Top 10 Items Used ranking beside it read the "sf" scope,
    # and that is the only scope on this page.
    today = datetime.now().date()
    sf_scope = _sf_date_range(request.args, "sf", today, default_period="All Time")
    if sf_scope["error"]:
        flash(sf_scope["error"], "error")

    # --- Safe defaults: a DB hiccup must never blank the page ---------------
    summary = {"total_unique": 0, "total_asset_value": 0, "low_stock_count": 0,
               "out_of_stock_count": 0, "in_stock_count": 0}
    watchlist, watchlist_total = [], 0
    items = []
    flow_labels, flow_in, flow_out = [], [], []
    top_items = []
    recent_activity = []

    try:
        # --- Global inventory health (shared workspace: same helper as Admin) ---
        # received_only keeps the dashboard on the LEDGER, never the catalog.
        try:
            summary = get_inventory_summary(received_only=True) or summary
        except Exception as err:
            print(f"[staff_dashboard] summary error: {err}")

        conn = get_db_connection()
        cur = conn.cursor(dictionary=True)

        # --- Stock in vs out, from the SIGNED stock_movements ledger ---------
        try:
            flow_labels, flow_in, flow_out = _stock_flow_series(
                cur, sf_scope["start"], sf_scope["end"], sf_scope["granularity"])
        except Exception as err:
            print(f"[staff_dashboard] stock flow error: {err}")
            flow_labels, flow_in, flow_out = [], [], []

        # --- Top 10 items used: rides on the Stock Flow filter ---------------
        try:
            top_items = _admin_top_items(
                cur, "withdraw_items", "`withdraw`", "withdraw_id", "withdraw_id",
                "quantity", "date_requested",
                sf_scope["start"], sf_scope["end"], True, limit=10,
                parent_status_col="status", parent_status_value="Approved")
        except Exception as err:
            print(f"[staff_dashboard] top items error: {err}")
            top_items = []

        # --- Watchlist -------------------------------------------------------
        try:
            items = get_inventory_items(received_only=True) or []
        except Exception as err:
            print(f"[staff_dashboard] inventory items error: {err}")
            items = []
        watchlist, watchlist_total = _stock_watchlist(items)

        try:
            cur.close()
            conn.close()
        except Exception:
            pass

        # --- My Recent Activity (merge PRs + Withdrawals + Returns, newest 5) ---
        # Personal scoping lives ONLY here; every KPI and chart above is the
        # shared workspace, exactly like the Admin sheet.
        try:
            my_prs = get_all_purchase_requests(user_id=user_id) or []
        except Exception as err:
            print(f"[staff_dashboard] PR fetch error: {err}")
            my_prs = []
        try:
            my_withdrawals = get_all_withdrawals(user_id=user_id) or []
        except Exception as err:
            print(f"[staff_dashboard] withdrawal fetch error: {err}")
            my_withdrawals = []
        try:
            my_returns = get_all_returns(user_id=user_id) or []
        except Exception as err:
            print(f"[staff_dashboard] return fetch error: {err}")
            my_returns = []

        merged = []
        for r in my_prs:
            merged.append({
                "sort_key": str(r.get("date_requested", "")),
                # Dates are timestamps; the card shows a day, like the Admin
                # sheet does, so a seeded row cannot print "… 00:00:00".
                "date": str(r.get("date_requested", "—"))[:10],
                "type": "PR",
                "reference_no": r.get("pr_number", "—"),
                "status": str(r.get("status", "Pending")),
            })
        for w in my_withdrawals:
            merged.append({
                "sort_key": str(w.get("date_requested", "")),
                "date": str(w.get("date_requested", "—"))[:10],
                "type": "Withdrawal",
                "reference_no": w.get("ris_number", "—"),
                "status": str(w.get("status", "Pending")),
            })
        for rt in my_returns:
            merged.append({
                "sort_key": str(rt.get("date_returned", "")),
                "date": str(rt.get("date_returned", "—"))[:10],
                "type": "Return",
                "reference_no": rt.get("return_number", "—"),
                "status": str(rt.get("status", "Pending")),
            })
        merged.sort(key=lambda x: x["sort_key"], reverse=True)
        recent_activity = [
            {"date": m["date"], "type": m["type"], "reference_no": m["reference_no"], "status": m["status"]}
            for m in merged[:5]
        ]
    except Exception as err:
        # Never crash the dashboard — the cleared defaults above still render.
        print(f"[staff_dashboard] backend error: {err}")

    # The held KPI bands, identical to Admin: In Stock / Low Stock / Out of
    # Stock / Tracked / Units On Hand, then one Pending tile per module. Every
    # read is shared-workspace (user_id=None) except My Recent Activity above,
    # which is deliberately personal. This runs AFTER the try: `items` is a
    # safe [] on any failure and the module builders swallow their own errors.
    units_on_hand = 0
    for it in items:
        try:
            units_on_hand += int(it.get("current_stock") or 0)
        except (TypeError, ValueError):
            continue
    stock_kpis = _stock_kpi_cards(summary, units_on_hand)
    kpi_groups = _dashboard_kpi_groups(stock_kpis)

    # This page has ONE chart scope, so the Stock Flow Clear link simply
    # returns to the defaults.
    sf_keep_params = {}

    return safe_render_template(
        "Staff Dashboards/staff_dashboard.html",
        username=session.get("username"), role=session.get("role"), full_name=session.get("full_name"),
        show_skeleton=(request.args.get("welcome", "") == "1"),
        summary=summary,
        kpi_groups=kpi_groups,
        watchlist=watchlist, watchlist_total=watchlist_total,
        flow_labels=flow_labels, flow_in=flow_in, flow_out=flow_out,
        top_items=top_items,
        recent_activity=recent_activity,
        sf_scope=sf_scope,
        sf_keep_params=sf_keep_params,
    )


# --- Dashboard KPI pop-up feed (2026-12-08) --------------------------------
# A dashboard KPI card opens the records behind its number WITHOUT leaving the
# sheet, then offers "Go to <module>" already filtered to the same bucket. The
# list comes from the SAME read the module page makes, so a card, its pop-up
# and the page it links to can never tell three different stories.
# `bucket` names below are the ones _dashboard_kpi_groups emits (one Pending
# tile per module plus the two inventory summary tiles); anything else answers
# 400, so a hand-written URL can only reach a real slice. A retired bucket is
# not kept "just in case", because an unreachable slice is dead weight.
_KPI_PEEK_LIMIT = 50
_KPI_PEEK_KINDS = {
    "inventory": {"label": "Stock Inventory",
                  "buckets": ("in_stock", "low", "out", "tracked")},
    "pr": {"label": "Purchase Requests",
           "buckets": ("pending", "awaiting", "dual")},
    "dr": {"label": "Deliveries (DR)",
           "buckets": ("pending", "received", "cancelled")},
    "iar": {"label": "Acceptance (IAR)",
            "buckets": ("pending", "complete", "partial")},
    "withdraw": {"label": "Withdrawals (RIS)",
                 "buckets": ("pending", "approved", "rejected")},
    "return": {"label": "Returns",
               "buckets": ("pending", "approved", "rejected")},
}


def _peek_cell(value):
    """One table cell as text; a missing value reads an em dash, never blank."""
    text = "" if value is None else str(value).strip()
    return text if text else "—"


def _peek_party(row):
    """'Firstname Lastname', falling back to the username."""
    name = f"{row.get('Firstname') or ''} {row.get('Lastname') or ''}".strip()
    return name or _peek_cell(row.get("username"))


def _kpi_peek_rows(kind, bucket, role):
    """(columns, rows, module_url) for one KPI bucket, shared workspace."""
    if kind == "inventory":
        endpoint = "admin_inventory_dashboard" if role == "Admin" else "staff_inventory_dashboard"
        # "tracked" is the whole received ledger behind Tracked Items and
        # Units On Hand, so it takes no stock_status narrowing.
        status_map = {"in_stock": "In Stock", "low": "Low Stock", "out": "Out of Stock"}
        stock_status = status_map.get(bucket)
        if stock_status:
            items = get_inventory_items(stock_status=stock_status, received_only=True) or []
        else:
            items = get_inventory_items(received_only=True) or []
        columns = ["Code", "Item Name", "Category", "On Hand", "Reorder", "Status"]
        rows = []
        for it in items:
            stock = int(it.get("current_stock") or 0)
            reorder = int(it.get("reorder_level") or 0)
            state = "Out of Stock" if stock <= 0 else ("Low Stock" if stock <= reorder else "In Stock")
            rows.append([_product_code(it.get("product_id")),
                         _peek_cell(it.get("product_name")),
                         _peek_cell(it.get("category")),
                         str(stock), str(reorder), state])
        if stock_status:
            return columns, rows, url_for(endpoint, stock_status=stock_status)
        return columns, rows, url_for(endpoint)

    if kind == "pr":
        filters = {"pending": {"status_filter": "Pending"},
                   "awaiting": {"status_filter": "Approved", "po_status_filter": "Pending"},
                   "dual": {"status_filter": "Approved", "po_status_filter": "Approved"}}[bucket]
        prs = get_all_purchase_requests(user_id=None, **filters) or []
        columns = ["PR No.", "Date", "Requested By", "Status", "Procurement"]
        rows = [[_peek_cell(r.get("pr_number")),
                 _peek_cell(str(r.get("date_requested") or "")[:10]),
                 _peek_party(r),
                 _peek_cell(r.get("status")),
                 _peek_cell(r.get("po_status") or "Pending")] for r in prs]
        return columns, rows, url_for("pr_management", **filters)

    if kind == "dr":
        status_map = {"pending": "Pending",
                      "received": "Received", "cancelled": "Cancelled"}
        status_filter = status_map[bucket]
        receipts = get_all_delivery_receipts(status_filter=status_filter) or []
        columns = ["DR No.", "Date", "Supplier", "PR No.", "Status"]
        rows = [[_peek_cell(r.get("delivery_number")),
                 _peek_cell(str(r.get("delivery_date") or "")[:10]),
                 _peek_cell(r.get("supplier_name")),
                 _peek_cell(r.get("pr_number")),
                 _peek_cell(r.get("status"))] for r in receipts]
        return columns, rows, url_for("delivery_dashboard",
                                      tab="dr", dr_status=status_filter)

    if kind == "iar":
        filters = {"tab": "iar"}
        status_filter = "All"
        partial_filter = "All"
        if bucket == "pending":
            status_filter = "Pending"
            filters["status_filter"] = status_filter
        elif bucket in ("complete", "partial"):
            partial_filter = "Complete" if bucket == "complete" else "Partial"
            filters["partial_filter"] = partial_filter
        iars = get_all_deliveries(status_filter=status_filter,
                                  partial_filter=partial_filter) or []
        columns = ["IAR No.", "Date", "Supplier", "DR No.", "Status"]
        rows = [[_peek_cell(r.get("iar_number")),
                 _peek_cell(str(r.get("iar_date") or "")[:10]),
                 _peek_cell(r.get("supplier_name")),
                 _peek_cell(r.get("dr_number")),
                 _peek_cell(r.get("status"))] for r in iars]
        return columns, rows, url_for("delivery_dashboard", **filters)

    # withdraw / return share one shape: numbered slip, date, department,
    # requester, status. The table name is the only difference, and both were
    # validated above, so this branch cannot be reached with another value.
    status_map = {"pending": "Pending",
                  "approved": "Approved", "rejected": "Rejected"}
    status_filter = status_map[bucket]
    if kind == "withdraw":
        slips = get_all_withdrawals(status_filter=status_filter, user_id=None) or []
        columns = ["RIS No.", "Date", "Department", "Requested By", "Status"]
        rows = [[_peek_cell(s.get("ris_number")),
                 _peek_cell(str(s.get("date_requested") or "")[:10]),
                 _peek_cell(s.get("department")),
                 _peek_party(s),
                 _peek_cell(s.get("status"))] for s in slips]
        endpoint = "admin_withdraw_dashboard" if role == "Admin" else "staff_withdraw_dashboard"
        return columns, rows, url_for(endpoint, status_filter=status_filter)

    slips = get_all_returns(status_filter=status_filter, user_id=None) or []
    columns = ["Return No.", "Date", "Department", "Returned By", "Status"]
    rows = [[_peek_cell(s.get("return_number")),
             _peek_cell(str(s.get("date_returned") or "")[:10]),
             _peek_cell(s.get("department")),
             _peek_party(s),
             _peek_cell(s.get("status"))] for s in slips]
    endpoint = "admin_return_dashboard" if role == "Admin" else "staff_return_dashboard"
    return columns, rows, url_for(endpoint, status_filter=status_filter)


@app.route("/dashboard/kpi-peek")
def dashboard_kpi_peek():
    """JSON body for the dashboard KPI pop-up (cap 50, notes the true total)."""
    if "user_id" not in session:
        return jsonify({"ok": False, "error": "Session expired. Please sign in again."}), 401
    role = session.get("role")
    if role not in ("Admin", "Staff"):
        return jsonify({"ok": False, "error": "Access denied."}), 403
    kind = (request.args.get("kind") or "").strip()
    bucket = (request.args.get("bucket") or "").strip()
    spec = _KPI_PEEK_KINDS.get(kind)
    if not spec or bucket not in spec["buckets"]:
        return jsonify({"ok": False, "error": "Unknown dashboard section."}), 400
    title = (request.args.get("title") or "").strip()[:80]
    try:
        columns, rows, module_url = _kpi_peek_rows(kind, bucket, role)
    except Exception as err:
        print(f"[dashboard_kpi_peek] {err}")
        return jsonify({"ok": False, "error": "Could not load these records."}), 500
    total = len(rows)
    shown = rows[:_KPI_PEEK_LIMIT]
    return jsonify({
        "ok": True, "kind": kind, "bucket": bucket,
        "title": title or spec["label"],
        "module_label": spec["label"],
        "module_url": module_url,
        "columns": columns, "rows": shown,
        "total": total, "shown": len(shown),
        "truncated": total > len(shown),
        "limit": _KPI_PEEK_LIMIT,
    })


# ============================================================
# REPORTS MODULE — hub, six registers, record dossier, print
# ============================================================
# Every register is declared in report_specs.REPORT_SPECS, so the screen, the
# shared print sheet and the tests read one definition of what a report is.
# Admin and Staff read the same team-wide data (shared-workspace doctrine);
# only the template shell differs.

# Line-table headers per document kind, used by the record dossier.
_LINE_HEADERS = {
    "pr": [("Item", "left"), ("Details", "left"), ("Size", "left"), ("Unit", "center"),
           ("Qty", "right"), ("Fund", "left"), ("Unit Price", "right"), ("Total", "right")],
    "iar": [("Item", "left"), ("Details", "left"), ("Size", "left"), ("Unit", "center"),
            ("Ordered", "right"), ("Received", "right"), ("Fund", "left"),
            ("Unit Price", "right"), ("Total", "right")],
    "withdraw": [("Item", "left"), ("Details", "left"), ("Unit", "center"), ("Qty", "right"),
                 ("Unit Price", "right"), ("Total", "right")],
    "return": [("Item", "left"), ("Details", "left"), ("Unit", "center"), ("Qty", "right"),
               ("Condition", "left"), ("Unit Price", "right"), ("Total", "right")],
}


def _reports_guard():
    """None when an Admin/Staff session may read Reports, else a redirect."""
    if "user_id" not in session:
        flash("Please log in to access Reports.", "error")
        return redirect(url_for("login"))
    if session.get("role") not in ("Admin", "Staff"):
        flash("Staff access required.", "error")
        return redirect(url_for("login"))
    return None


_REPORTS_RETURN_KEY = "reports_last_url"
_REPORTS_PATH_PREFIXES = ("/reports/", "/admin/reports/")


def _remember_report_page():
    """Remember the report screen so the Reports nav can resume it."""
    target = request.full_path.rstrip("?")
    if target.startswith(_REPORTS_PATH_PREFIXES):
        session[_REPORTS_RETURN_KEY] = target


def _safe_report_resume(target):
    """A stored report URL worth resuming, or None.

    Screen pages only: the hub itself would loop, and print sheets and the
    compare fragment are not places a nav click should land.
    """
    if not isinstance(target, str) or not target.startswith(_REPORTS_PATH_PREFIXES):
        return None
    path = target.split("?", 1)[0]
    if path in _REPORTS_PATH_PREFIXES or ".." in path or "\\" in path:
        return None
    if path.endswith("/print") or path.endswith("/compare"):
        return None
    return target


def _reports_sheet(page):
    """Role-specific template for a reports page (hub / register / record)."""
    if session.get("role") == "Admin":
        return f"Admin Dashboards/admin_reports_{page}.html"
    return f"Staff Dashboards/staff_reports_{page}.html"


@app.template_filter("ph_date")
def ph_date(value):
    """Calendar date only: 17 October 2026 (Windows-safe, never crashes)."""
    if not value:
        return "—"
    try:
        d = value if hasattr(value, "strftime") else datetime.strptime(str(value).strip()[:10], "%Y-%m-%d")
    except Exception:
        return str(value)
    try:
        return f"{d.day} {d.strftime('%B')} {d.year}"
    except Exception:
        return str(value)


@app.template_filter("peso")
def peso(value):
    """The reports' single money format: P1,234.00 (never crashes)."""
    try:
        return f"\u20b1{float(value or 0):,.2f}"
    except (TypeError, ValueError):
        return "\u20b10.00"


@app.route("/reports")
def reports_hub():
    """Reports landing page — or the report the user was last reading.

    The sidebar links here, so a plain visit resumes the last report screen
    (filters and period intact). The dedicated "Back to Reports" button on
    every report page links to ?menu=1, which clears the memory and always
    renders this menu.
    """
    guard = _reports_guard()
    if guard is not None:
        return guard
    if request.args.get("menu"):
        session.pop(_REPORTS_RETURN_KEY, None)
    else:
        resume = _safe_report_resume(session.get(_REPORTS_RETURN_KEY))
        if resume:
            return redirect(resume)
    comparative_url = (url_for("admin_comparative_report")
                       if session.get("role") == "Admin" else url_for("staff_comparative_report"))
    return safe_render_template(
        _reports_sheet("hub"),
        user=session,
        groups=report_specs.HUB_GROUPS,
        comparative_url=comparative_url,
    )


def _report_context(kind, paginate_rows=True):
    """Rows, period, filters, totals and summary for one register.

    Shared verbatim by the screen route and the print route, so paper can
    never disagree with what the user is looking at. Every filter is
    validated against the spec before it reaches a query.
    """
    spec = report_specs.REPORT_SPECS[kind]
    args = request.args
    search = (args.get("search", "") or "").strip()

    period = {"key": "snapshot", "start": None, "end": None,
              "label": "Current stock on hand", "error": None}
    date_from, date_to = "", ""
    if spec["date_field"]:
        period = report_specs.resolve_range(
            args.get("range", report_specs.DEFAULT_RANGE),
            args.get("date_from", ""),
            args.get("date_to", ""),
        )
        if period.get("error"):
            flash(period["error"], "error")
        date_from, date_to = report_specs.range_params(period)

    values = {}
    for f in spec["filters"]:
        value = (args.get(f["name"], "All") or "All").strip()
        values[f["name"]] = value if value in f["choices"] else "All"
    category = (args.get("category", "All") or "All").strip()

    try:
        if kind == "pr":
            rows = get_all_purchase_requests(
                search_query=search,
                status_filter=values["status_filter"],
                po_status_filter=values["po_status_filter"],
                date_from=date_from, date_to=date_to, user_id=None)
        elif kind == "delivery":
            # Every number belongs to the DR's own receipt; accepted/refused
            # stay None (printed as —) until an IAR inspects that receipt.
            rows = get_all_delivery_receipts(
                search_query=search, status_filter=values["status_filter"],
                date_from=date_from, date_to=date_to)
        elif kind == "iar":
            rows = get_all_deliveries(
                search_query=search,
                status_filter=values["status_filter"],
                partial_filter=values["partial_filter"],
                date_from=date_from, date_to=date_to, user_id=None)
        elif kind == "withdraw":
            rows = get_all_withdrawals(
                search_query=search, status_filter=values["status_filter"],
                date_from=date_from, date_to=date_to, user_id=None)
        elif kind == "return":
            rows = get_all_returns(
                search_query=search, status_filter=values["status_filter"],
                date_from=date_from, date_to=date_to, user_id=None)
        elif kind == "inventory":
            # The Inventory register reports the LEDGER, so it gates on a
            # received IAR exactly like the ledger page it summarises.
            rows = get_inventory_items(search_query=search,
                                       category_filter=category,
                                       stock_status=values["stock_status"],
                                       received_only=True)
        else:
            rows = get_stock_movement_rows(
                search_query=search, reference_type=values["reference_type"],
                date_from=date_from, date_to=date_to)
    except Exception as err:
        print(f"[reports:{kind}] DB error: {err}")
        flash("Database error loading this report.", "error")
        rows = []

    link = spec.get("row_link")
    for row in rows:
        if not row.get("requester"):
            person = f"{row.get('Firstname') or ''} {row.get('Lastname') or ''}".strip()
            row["requester"] = person or (row.get("username") or "—")
        if link:
            row["_record_url"] = url_for("reports_record", q=row.get(link["number_key"]) or "")
            row["_print_url"] = url_for(link["print_endpoint"],
                                        **{link["print_arg"]: row.get(link["id_key"])})
        if not (row.get("fund_source") or "").strip():
            row["fund_source"] = ""
        if kind == "inventory":
            # Name each item the way the ledger does, so a printed snapshot
            # and the Stock Inventory page agree on product identity.
            row["product_code"] = _product_code(row.get("product_id"))

    totals = report_specs.build_totals(rows, spec)
    if kind == "inventory":
        # Rows are filtered, so the strip counts what the table shows.
        summary = [
            {"label": "Items", "value": len(rows), "fmt": "int",
             "icon": "k-products", "tone": "blue",
             "sub": "Items matching this view"},
            {"label": "Total Value",
             "value": sum(float(r.get("total_value") or 0) for r in rows), "fmt": "money",
             "icon": "k-asset", "tone": "purple",
             "sub": "Stock × unit price"},
            {"label": "Low Stock",
             "value": sum(1 for r in rows if r.get("stock_status") == "Low Stock"), "fmt": "int",
             "icon": "k-alert", "tone": "orange",
             "sub": "At or below reorder level"},
            {"label": "Out of Stock",
             "value": sum(1 for r in rows if r.get("stock_status") == "Out of Stock"), "fmt": "int",
             "icon": "n-inventory", "tone": "red",
             "sub": "Zero stock on hand"},
        ]
    else:
        summary = report_specs.build_summary(rows, spec)

    active = 0
    if spec["date_field"] and period["key"] != report_specs.DEFAULT_RANGE:
        active += 1
    if search:
        active += 1
    active += sum(1 for value in values.values() if value != "All")
    if kind == "inventory" and category != "All":
        active += 1

    applied = [f'{f["label"]}: {values[f["name"]]}' for f in spec["filters"]
               if values[f["name"]] != "All"]
    if kind == "inventory" and category != "All":
        applied.insert(0, f"Category: {category}")
    if search:
        applied.append(f'Search: "{search}"')

    print_args = request.args.to_dict()
    print_args.pop("page", None)      # paging is a screen concern; paper prints all
    print_args.pop("per_page", None)
    print_args["kind"] = kind

    total_rows = len(rows)
    if paginate_rows:
        rows, pager = paginate(rows)
    else:
        pager = None

    return {
        "user": session,
        "kind": kind,
        "spec": spec,
        "rows": rows,
        "pager": pager,
        "total_rows": total_rows,
        "search": search,
        "period": period,
        "range_key": period.get("key"),
        "range_choices": report_specs.RANGE_CHOICES,
        "date_from": period["start"].isoformat() if period.get("start") else "",
        "date_to": period["end"].isoformat() if period.get("end") else "",
        "filters": values,
        "category": category,
        "categories": get_inventory_categories() if kind == "inventory" else [],
        "totals": totals,
        "totals_map": {t["key"]: t for t in totals},
        "summary": summary,
        "active_filter_count": active,
        "filters_applied": applied,
        "generated_on": datetime.now(),
        "generated_by": f"{session.get('full_name') or session.get('username') or '—'} ({session.get('role') or '—'})",
        "back_url": url_for("reports_register", kind=kind),
        "print_url": url_for("reports_register_print", **print_args),
        "export_url": url_for("reports_register_export", **print_args),
        "current_date": datetime.now().strftime("%Y-%m-%d"),
    }


@app.route("/reports/<kind>")
def reports_register(kind):
    """One register screen; the spec registry decides its columns and totals."""
    guard = _reports_guard()
    if guard is not None:
        return guard
    if kind not in report_specs.REPORT_SPECS:
        abort(404)
    _remember_report_page()
    return safe_render_template(_reports_sheet("register"), **_report_context(kind))


@app.route("/reports/<kind>/print")
def reports_register_print(kind):
    """Shared A4 print sheet — same context as the screen, one template."""
    guard = _reports_guard()
    if guard is not None:
        return guard
    if kind not in report_specs.REPORT_SPECS:
        abort(404)
    # Paper never paginates: the sheet carries every row in the period.
    context = _report_context(kind, paginate_rows=False)
    if context["period"].get("error"):
        return redirect(context["back_url"])
    return safe_render_template("reports_register_print.html", **context)


def _report_csv_filename(kind, context):
    """Download name: cpsc_<kind>_register_<period>.csv (ASCII only)."""
    key = context["period"].get("key")
    if key == "snapshot":
        suffix = datetime.now().strftime("%Y-%m-%d")
    elif key == "all" or not context.get("date_from"):
        suffix = "all-time"
    else:
        suffix = f'{context["date_from"]}_to_{context["date_to"]}'
    return f"cpsc_{kind.replace('-', '_')}_register_{suffix}.csv"


@app.route("/reports/<kind>/export")
def reports_register_export(kind):
    """CSV download of one register — same context as the screen and print.

    Rows are the FULL filtered set (never the screen page), the file carries a
    UTF-8 BOM for Excel, and the download itself is written to the audit trail
    because exporting records is a security-relevant read.
    """
    guard = _reports_guard()
    if guard is not None:
        return guard
    if kind not in report_specs.REPORT_SPECS:
        abort(404)
    context = _report_context(kind, paginate_rows=False)
    if context["period"].get("error"):
        return redirect(context["back_url"])
    body = "\ufeff" + report_csv.build_csv(
        context["spec"], context["rows"], context["totals"])
    response = Response(body, mimetype="text/csv")
    response.headers["Content-Disposition"] = (
        'attachment; filename="%s"' % _report_csv_filename(kind, context))
    try:
        record_event(
            "reports.export.csv",
            user_id=session.get("user_id"),
            username=session.get("username"),
            role=session.get("role"),
            entity="report",
            entity_id=kind,
            detail="%s exported (%s, %d rows)" % (
                context["spec"]["title"], context["period"]["label"],
                len(context["rows"])),
            ip=request.remote_addr,
            method=request.method,
            path=request.full_path if request.query_string else request.path,
            status=200,
        )
    except Exception:
        app.logger.exception("audit hook failed for CSV export")
    return response


def _meta(pairs):
    """Turn (label, value) pairs into the report header grid, showing a dash when empty."""
    return [{"label": label, "value": value if value not in (None, "") else "—"}
            for label, value in pairs]


def _dossier_lines(kind, items):
    """One display row per line item, in the order _LINE_HEADERS declares."""
    rows = []
    for it in items or []:
        details = (it.get("details") or "").strip()
        unit = it.get("unit") or it.get("p_unit") or ""
        if kind == "pr":
            rows.append([it.get("item_name") or it.get("catalog_name") or "—", details,
                         it.get("size") or "", unit, str(int(it.get("quantity") or 0)),
                         (it.get("fund_source") or "").strip() or "—",
                         peso(it.get("price")), peso(it.get("total_price"))])
        elif kind == "iar":
            rows.append([it.get("item_name") or it.get("product_name") or "—", details,
                         it.get("size") or "", unit,
                         str(int(it.get("ordered_quantity") or 0)),
                         str(int(it.get("received_quantity") or 0)),
                         (it.get("fund_source") or "").strip() or "—",
                         peso(it.get("price")), peso(it.get("total_price"))])
        elif kind == "withdraw":
            rows.append([it.get("item_name") or it.get("product_name") or "—",
                         details or (it.get("withdraw_details") or ""), unit,
                         str(int(it.get("quantity") or 0)),
                         peso(it.get("unit_price")), peso(it.get("total_price"))])
        else:
            rows.append([it.get("item_name") or it.get("product_name") or "—",
                         details or (it.get("return_details") or ""), unit,
                         str(int(it.get("returned_quantity") or 0)),
                         it.get("condition_status") or "—",
                         peso(it.get("unit_price")), peso(it.get("total_price"))])
    return rows


def _related_rows(related):
    """Format linked documents for the dossier's Related Records table."""
    rows = []
    for r in related or []:
        spec = report_specs.REPORT_SPECS.get(r.get("kind"))
        rows.append({
            "kind_label": spec["title"] if spec else (r.get("kind") or "").title(),
            "number": r.get("number") or "—",
            "date": ph_date(r.get("date")),
            "status": r.get("status") or "Pending",
            "relation": r.get("relation") or "",
            "url": url_for("reports_record", kind=r.get("kind"), id=r.get("id")),
        })
    return rows


def _build_dossier(kind, record_id):
    """Normalise one record into the single shape the dossier template renders."""
    try:
        rid = int(record_id)
    except (TypeError, ValueError):
        return None
    related = get_related_records(kind, rid)

    if kind == "pr":
        header, items = get_pr_details(rid)
        if not header:
            return None
        funds = sorted({(it.get("fund_source") or "").strip()
                        for it in items if (it.get("fund_source") or "").strip()})
        return {
            "kind": kind, "kind_label": "Purchase Request", "icon": "k-pr",
            "number": header.get("pr_number"),
            "date_display": ph_datetime(header.get("date_requested")),
            "status_chain": [
                {"label": "Director", "value": header.get("status") or "Pending"},
                {"label": "Procurement", "value": header.get("po_status") or "Pending"},
            ],
            "meta": _meta([
                ("Requested By", f"{header.get('Firstname') or ''} {header.get('Lastname') or ''}".strip()),
                ("Contact", header.get("Contact_Number")),
                ("Fund Source", ", ".join(funds) or header.get("fund_source")),
                ("Source", header.get("source") or "Encoded"),
                ("Total Amount", peso(header.get("total_price"))),
            ]),
            "line_headers": _LINE_HEADERS["pr"],
            "lines": _dossier_lines("pr", items),
            "line_total": ("Total Amount", peso(header.get("total_price"))),
            "fulfillment": get_pr_fulfillment(rid),
            "related": _related_rows(related),
            "print_url": url_for("pr_print_view", pr_id=rid),
            "open_url": url_for("pr_management", open=rid),
        }

    if kind == "iar":
        header, items = get_delivery_details(rid)
        if not header:
            return None
        amount = sum(float(it.get("total_price") or 0) for it in items)
        received = sum(int(it.get("received_quantity") or 0) for it in items)
        return {
            "kind": kind, "kind_label": "Inspection and Acceptance Report", "icon": "k-iar",
            "number": header.get("iar_number"),
            "date_display": ph_datetime(header.get("iar_date")),
            "status_chain": [
                {"label": "Status", "value": header.get("status") or "Pending"},
                {"label": "Delivery", "value": "Partial" if int(header.get("is_partial") or 0) else "Complete"},
            ],
            "meta": _meta([
                ("Purchase Request", header.get("pr_number")),
                ("Supplier", header.get("supplier_name")),
                ("PO Date", ph_date(header.get("po_date"))),
                ("PO Reference", header.get("po_reference_number")),
                ("Recorded By", f"{header.get('Firstname') or ''} {header.get('Lastname') or ''}".strip()),
                ("Received Qty", received),
                ("Total Amount", peso(amount)),
            ]),
            "line_headers": _LINE_HEADERS["iar"],
            "lines": _dossier_lines("iar", items),
            "line_total": ("Total Amount", peso(amount)),
            "fulfillment": None,
            "related": _related_rows(related),
            "print_url": url_for("delivery_print_view", delivery_id=rid),
            "open_url": url_for("delivery_dashboard", open=rid),
        }

    if kind == "withdraw":
        header, items = get_withdrawal_details(rid)
        if not header:
            return None
        qty = sum(int(it.get("quantity") or 0) for it in items)
        amount = sum(float(it.get("total_price") or 0) for it in items)
        return {
            "kind": kind, "kind_label": "Requisition and Issue Slip", "icon": "k-withdraw",
            "number": header.get("ris_number"),
            "date_display": ph_datetime(header.get("date_requested")),
            "status_chain": [
                {"label": "Status", "value": header.get("status") or "Pending"},
                {"label": "Date Issued", "value": ph_datetime(header.get("date_issued"))},
            ],
            "meta": _meta([
                ("Department", header.get("department")),
                ("Purpose", header.get("purpose")),
                ("Requested By", f"{header.get('Firstname') or ''} {header.get('Lastname') or ''}".strip()),
                ("Issued By", f"{header.get('issuer_first') or ''} {header.get('issuer_last') or ''}".strip()),
                ("Total Qty", qty),
                ("Total Amount", peso(amount)),
            ]),
            "line_headers": _LINE_HEADERS["withdraw"],
            "lines": _dossier_lines("withdraw", items),
            "line_total": ("Total Amount", peso(amount)),
            "fulfillment": None,
            "related": _related_rows(related),
            "print_url": url_for("withdraw_print_view", withdraw_id=rid),
            "open_url": (url_for("admin_withdraw_dashboard", open=rid)
                         if session.get("role") == "Admin" else url_for("staff_withdraw_dashboard", open=rid)),
        }

    if kind == "return":
        header, items = get_return_details(rid)
        if not header:
            return None
        qty = sum(int(it.get("returned_quantity") or 0) for it in items)
        amount = sum(float(it.get("total_price") or 0) for it in items)
        conditions = sorted({it.get("condition_status") for it in items if it.get("condition_status")})
        return {
            "kind": kind, "kind_label": "Return Slip", "icon": "k-return",
            "number": header.get("return_number"),
            "date_display": ph_datetime(header.get("date_returned")),
            "status_chain": [
                {"label": "Status", "value": header.get("status") or "Pending"},
                {"label": "Condition", "value": " / ".join(conditions) or "—"},
            ],
            "meta": _meta([
                ("Department", header.get("department")),
                ("Reason", header.get("reason")),
                ("Ref RIS", header.get("ris_number")),
                ("Returned By", f"{header.get('Firstname') or ''} {header.get('Lastname') or ''}".strip()),
                ("Approved By", f"{header.get('approver_first') or ''} {header.get('approver_last') or ''}".strip()),
                ("Total Qty", qty),
                ("Total Amount", peso(amount)),
            ]),
            "line_headers": _LINE_HEADERS["return"],
            "lines": _dossier_lines("return", items),
            "line_total": ("Total Amount", peso(amount)),
            "fulfillment": None,
            "related": _related_rows(related),
            "print_url": url_for("return_print_view", return_id=rid),
            "open_url": (url_for("admin_return_dashboard", open=rid)
                         if session.get("role") == "Admin" else url_for("staff_return_dashboard", open=rid)),
        }

    return None


def _dossier_candidates(found):
    """Resolver output -> display rows (deduped; every candidate is shown)."""
    seen, rows = set(), []
    for c in found or []:
        key = (c.get("kind"), c.get("id"))
        if key in seen:
            continue
        seen.add(key)
        spec = report_specs.REPORT_SPECS.get(c.get("kind"))
        rows.append({
            "kind": c.get("kind"),
            "id": c.get("id"),
            "kind_label": spec["title"] if spec else (c.get("kind") or "").title(),
            "number": c.get("number") or "—",
            "date": ph_date(c.get("date")),
            "status": c.get("status") or "Pending",
            "url": url_for("reports_record", kind=c.get("kind"), id=c.get("id")),
        })
    return rows


@app.route("/reports/record")
def reports_record():
    """Single-record lookup and dossier (?q=PR-049 or ?kind=pr&id=171)."""
    guard = _reports_guard()
    if guard is not None:
        return guard

    raw = (request.args.get("q", "") or "").strip()
    kind = (request.args.get("kind", "") or "").strip()
    record_id = (request.args.get("id", "") or "").strip()
    _remember_report_page()

    dossier, candidates = None, []
    if kind in report_specs.REPORT_SPECS and record_id.isdigit():
        dossier = _build_dossier(kind, record_id)
    elif raw:
        candidates = _dossier_candidates(resolve_record(raw))
        if len(candidates) == 1:
            dossier = _build_dossier(candidates[0]["kind"], candidates[0]["id"])
            candidates = []

    return safe_render_template(
        _reports_sheet("record"),
        user=session,
        query=raw,
        dossier=dossier,
        candidates=candidates,
        no_match=bool(raw) and dossier is None and not candidates,
    )


def _comparative_context():
    """Shared filter parsing for both Comparative Report pages.

    Dual-approved ledger: search + validated date range only (never future,
    from <= to); invalid input falls back safely. Returns (rows, context).
    """
    search = request.args.get("search", "").strip()
    date_from = (request.args.get("date_from", "") or "").strip()[:10]
    date_to = (request.args.get("date_to", "") or "").strip()[:10]
    try:
        today_s = datetime.now().strftime("%Y-%m-%d")
        for _d in (date_from, date_to):
            if _d:
                datetime.strptime(_d, "%Y-%m-%d")
        if (date_from and date_from > today_s) or (date_to and date_to > today_s):
            raise ValueError("future")
        if date_from and date_to and date_from > date_to:
            raise ValueError("order")
    except Exception:
        date_from = date_to = ""
    if bool(date_from) != bool(date_to):
        date_from = date_to = ""
    try:
        rows = get_comparative_rows(
            search_query=search,
            date_from=date_from,
            date_to=date_to,
        )
    except Exception as err:
        print(f"[comparative_report] DB error: {err}")
        flash("Database error loading the Comparative Report.", "error")
        rows = []
    # --- Virtual merged compare (?ids=1,2,3): item-grouped requested vs
    # received across the chosen PRs. Presentation only — nothing is written.
    compared_items, compared_totals, compared_numbers = [], {}, []
    raw_ids = (request.args.get("ids", "") or "").strip()
    if raw_ids:
        try:
            compared_items, compared_totals, compared_numbers, skipped = get_merged_comparison(
                [p for p in (part.strip() for part in raw_ids.split(",")) if p]
            )
            if skipped:
                flash(f"Skipped: {', '.join(skipped)}.", "error")
            if not compared_items and not skipped:
                flash("Select at least 2 Purchase Requests to compare.", "error")
        except Exception as err:
            print(f"[comparative_compare] DB error: {err}")
            flash("Database error loading the merged comparison.", "error")
            compared_items, compared_totals, compared_numbers = [], {}, []
    return rows, {
        "search": search,
        "date_from": date_from,
        "date_to": date_to,
        "active_filter_count": (2 if date_from and date_to else 0),
        "current_date": datetime.now().strftime("%Y-%m-%d"),
        "compared_items": compared_items,
        "compared_totals": compared_totals,
        "compared_numbers": compared_numbers,
    }


# --- ROUTE: Comparative Report (Admin — per-PR fulfillment ledger) ---
@app.route("/admin/reports/comparative")
def admin_comparative_report():
    """Admin screen for the PR-versus-IAR comparative report."""
    if "user_id" not in session:
        flash("Please log in to access Reports.", "error")
        return redirect(url_for("login"))
    if session.get("role") != "Admin":
        flash("Admin access required.", "error")
        return redirect(url_for("login"))
    _remember_report_page()
    rows, ctx = _comparative_context()
    return safe_render_template(
        "Admin Dashboards/admin_reports_comparative.html",
        user=session,
        rows=rows,
        **ctx,
    )


# --- ROUTE: Comparative Report (Staff — same team-wide ledger) ---
@app.route("/reports/comparative")
def staff_comparative_report():
    """Staff screen for the same comparative report."""
    if "user_id" not in session:
        flash("Please log in to access Reports.", "error")
        return redirect(url_for("login"))
    if session.get("role") not in ("Admin", "Staff"):
        flash("Staff access required.", "error")
        return redirect(url_for("login"))
    _remember_report_page()
    rows, ctx = _comparative_context()
    return safe_render_template(
        "Staff Dashboards/staff_reports_comparative.html",
        user=session,
        rows=rows,
        **ctx,
    )


# --- FRAGMENT ROUTE: merged comparison for the Compare Selected modal ---
@app.route("/reports/comparative/compare")
def comparative_compare_fragment():
    """JSON fragment for the Compare Selected modal (Admin + Staff).

    Serves the same virtual merge as the inline ?ids= section, but as HTML in
    JSON so the modal can open without a page reload. Read-only.
    """
    if "user_id" not in session:
        return jsonify({"ok": False, "error": "Session expired — log in again."}), 401
    if session.get("role") not in ("Admin", "Staff"):
        return jsonify({"ok": False, "error": "Staff access required."}), 403
    raw_ids = (request.args.get("ids", "") or "").strip()
    seen, pr_ids = set(), []
    for part in raw_ids.split(","):
        part = part.strip()
        if part.isdigit():
            pid = int(part)
            if pid not in seen:
                seen.add(pid)
                pr_ids.append(pid)
    if len(pr_ids) < 2:
        return jsonify({"ok": False,
                        "error": "Select at least 2 Purchase Requests to compare."})
    try:
        compared_items, compared_totals, compared_numbers, skipped = \
            get_merged_comparison(pr_ids)
    except Exception as err:
        print(f"[comparative_compare_fragment] DB error: {err}")
        return jsonify({"ok": False,
                        "error": "Database error loading the merged comparison."})
    if not compared_items:
        return jsonify({"ok": False, "error": "No dual-approved PRs to compare.",
                        "skipped": skipped})
    html = render_template(
        "_reports_compare_body.html",
        compared_items=compared_items,
        compared_totals=compared_totals,
        compared_numbers=compared_numbers,
    )
    return jsonify({"ok": True, "html": html, "numbers": compared_numbers,
                    "count": len(compared_items), "skipped": skipped})


# --- PRINT ROUTE: Merged Comparative sheet (?ids= — virtual merge print) ---
@app.route("/reports/comparative/print")
def comparative_print_view():
    """Standalone A4 sheet for the current compare selection (Admin + Staff).

    Left column = requested per item (with fund tags), right column =
    received per item; grand totals + CSS donut + footer legend. Same
    virtual merge as the screen section — nothing is written.
    """
    if "user_id" not in session:
        flash("Please log in to access Reports.", "error")
        return redirect(url_for("login"))
    if session.get("role") not in ("Admin", "Staff"):
        flash("Staff access required.", "error")
        return redirect(url_for("login"))
    raw_ids = (request.args.get("ids", "") or "").strip()
    seen, pr_ids = set(), []
    for part in raw_ids.split(","):
        part = part.strip()
        if part.isdigit():
            pid = int(part)
            if pid not in seen:
                seen.add(pid)
                pr_ids.append(pid)
    if len(pr_ids) < 2:
        flash("Select at least 2 Purchase Requests to print the comparison.", "error")
        back = "admin_comparative_report" if session.get("role") == "Admin" else "staff_comparative_report"
        return redirect(url_for(back))
    compared_items, compared_totals, compared_numbers, skipped = get_merged_comparison(pr_ids)
    if skipped:
        flash(f"Skipped: {', '.join(skipped)}.", "error")
    if not compared_items:
        flash("No dual-approved PRs to compare.", "error")
        back = "admin_comparative_report" if session.get("role") == "Admin" else "staff_comparative_report"
        return redirect(url_for(back))
    back = "admin_comparative_report" if session.get("role") == "Admin" else "staff_comparative_report"
    return render_template("reports_compare_print.html",
                           items=compared_items, totals=compared_totals,
                           merged_numbers=compared_numbers, back_endpoint=back)

# ============================================================
# USERS MODULE (Admin only) — list, approve, reject, edit, delete
# ============================================================
# Approval state is stored in users.Approved_By: 1 = active (can log in),
# 0/NULL = waiting, 2 = rejected sign-up, 3 = deactivated account. The audit
# recorder keeps the profile pop-up's History column fed; it has no page.

# --- ROUTE: Admin User Management View & Filters ---
def _user_kpi():
    """Information totals for the Users KPI row (Admin only page)."""
    kpi = {"total": 0, "active": 0, "pending": 0, "rejected": 0,
           "deactivated": 0}
    try:
        _kconn = get_db_connection()
        _kcur = _kconn.cursor(dictionary=True)
        _kcur.execute("""
            SELECT COUNT(*) AS total,
                   SUM(Approved_By = 1) AS active,
                   SUM(Approved_By = 0 OR Approved_By IS NULL) AS pending,
                   SUM(Approved_By = 2) AS rejected,
                   SUM(Approved_By = 3) AS deactivated
            FROM users
        """)
        _krow = _kcur.fetchone() or {}
        for _k in kpi:
            try:
                kpi[_k] = int(_krow.get(_k) or 0)
            except (TypeError, ValueError):
                kpi[_k] = 0
        _kcur.close()
        _kconn.close()
    except Exception as err:
        print(f"[admin_users] KPI error: {err}")
    return kpi


@app.route("/admin/users")
def admin_users():
    """Render the Users page with its KPI row, filters and rows."""
    if "user_id" not in session or session.get("role") != "Admin":
        flash("Admin access required.", "error")
        return redirect(url_for("login"))
    search = request.args.get("search", "").strip()
    date_filter = request.args.get("date_filter", "All")
    custom_date = request.args.get("custom_date", "")
    # Explicit range (filter panel); validated, never future, from <= to.
    date_from = (request.args.get("date_from", "") or "").strip()[:10]
    date_to = (request.args.get("date_to", "") or "").strip()[:10]
    try:
        today_s = datetime.now().strftime("%Y-%m-%d")
        for _d in (date_from, date_to):
            if _d:
                datetime.strptime(_d, "%Y-%m-%d")
        if (date_from and date_from > today_s) or (date_to and date_to > today_s):
            raise ValueError("future")
        if date_from and date_to and date_from > date_to:
            raise ValueError("order")
    except Exception:
        date_from = date_to = ""
    if bool(date_from) != bool(date_to):
        date_from = date_to = ""
    approval_filter = request.args.get("approval_filter", "All")
    if approval_filter not in ("All", "Approved", "Pending", "Rejected",
                               "Deactivated"):
        approval_filter = "All"
    role_filter = request.args.get("role_filter", "All")
    if role_filter not in ("All", "Admin", "Staff"):
        role_filter = "All"
    try:
        users = get_all_users_filtered(search_query=search, date_filter=date_filter, custom_date=custom_date,
                                       date_from=date_from, date_to=date_to,
                                       approval_filter=approval_filter, role_filter=role_filter)
    except Exception as err:
        print(f"[admin_users] DB error: {err}")
        flash("Database error while loading users.", "error")
        users = []
    users, pager = paginate(users)
    return safe_render_template("Admin Dashboards/user_management.html", user=session, users=users, search=search, date_filter=date_filter, custom_date=custom_date,
                                date_from=date_from, date_to=date_to,
                                approval_filter=approval_filter, role_filter=role_filter,
                                usr_kpi=_user_kpi(),
                                pager=pager,
                                active_filter_count=(2 if date_from and date_to else 0) + (1 if approval_filter != "All" else 0) + (1 if role_filter != "All" else 0),
                                current_date=datetime.now().strftime("%Y-%m-%d"))


# --- ACTION ROUTES: Approve/Activate, Reject, Deactivate, Delete ---
# The page offers one action per intent: Approve (Pending/Rejected) and
# Activate (Deactivated) both restore access; Reject refuses a sign-up;
# Deactivate switches an active account off. Every write is re-guarded in the
# data layer, so a crafted POST cannot move an account the page would never
# offer. Only the access-GRANTING direction needs the admin password.
_USER_LIST_FILTERS = ("search", "date_filter", "custom_date", "date_from",
                      "date_to", "approval_filter", "role_filter")


def _users_redirect():
    """Back to the list carrying the queue the action was taken from.

    Acting on a row from the Pending (or any filtered) view must not dump the
    Admin on the unfiltered list; only the allowlisted filter keys travel.
    """
    keep = {k: request.args[k] for k in _USER_LIST_FILTERS if request.args.get(k)}
    return redirect(url_for("admin_users", **keep))


@app.route("/admin/users/approve/<int:target_id>", methods=["POST"])
def admin_approve_user_action(target_id):
    """Give the account access: Pending / Rejected / Deactivated -> Active.

    Granting a login is the security-sensitive direction, so it needs the
    signed-in Admin's own password, not just a click.
    """
    if session.get("role") == "Admin":
        try:
            if not verify_user_password(session.get("user_id"),
                                        request.form.get("admin_password", "")):
                flash("Wrong admin password — the account was not approved.", "error")
            else:
                prev = get_user_status(target_id)
                if prev == 1:
                    flash(f"User account USR-{'%03d' % target_id} is already active.", "info")
                elif approve_user(target_id):
                    if prev == 3:
                        flash(f"User account USR-{'%03d' % target_id} activated — login restored.", "success")
                    elif prev == 2:
                        flash(f"User account USR-{'%03d' % target_id} re-approved — login restored.", "success")
                    else:
                        flash(f"User account USR-{'%03d' % target_id} approved!", "success")
                else:
                    flash("That account could not be approved.", "error")
        except Exception as err:
            flash(f"Approve failed: {err}", "error")
    return _users_redirect()

@app.route("/admin/users/reject/<int:target_id>", methods=["POST"])
def admin_reject_user_action(target_id):
    """Refuse a Pending sign-up (Pending -> Rejected). Confirmation only."""
    if session.get("role") == "Admin":
        try:
            prev = get_user_status(target_id)
            if reject_user(target_id):
                flash(f"User account USR-{'%03d' % target_id} rejected — login stays blocked.", "info")
            elif prev == 1:
                flash("That account is active — use Deactivate instead of Reject.", "error")
            elif prev == 3:
                flash("That account is deactivated — use Activate instead of Reject.", "error")
            else:
                flash("Only a pending sign-up can be rejected.", "error")
        except Exception as err:
            flash(f"Reject failed: {err}", "error")
    return _users_redirect()

@app.route("/admin/users/deactivate/<int:target_id>", methods=["POST"])
def admin_deactivate_user_action(target_id):
    """Switch an active account off (Active -> Deactivated). Confirmation only."""
    if session.get("role") == "Admin":
        try:
            if int(target_id) == int(session.get("user_id") or 0):
                flash("You cannot deactivate your own account.", "error")
            elif deactivate_user(target_id, requester_id=session.get("user_id")):
                flash(f"User account USR-{'%03d' % target_id} deactivated — login blocked.", "info")
            else:
                flash("Only an active account can be deactivated.", "error")
        except Exception as err:
            flash(f"Deactivate failed: {err}", "error")
    return _users_redirect()

@app.route("/admin/users/delete/<int:target_id>", methods=["POST"])
def admin_delete_user_action(target_id):
    """Delete a user after the own-password check."""
    if session.get("role") == "Admin":
        if not verify_user_password(session.get("user_id"), request.form.get("admin_password", "")):
            flash("Wrong admin password — nothing was deleted.", "error")
        else:
            try:
                ok, code, info = delete_user(target_id, requester_id=session.get("user_id"))
                if ok:
                    flash(info, "error")
                elif code == "has_history":
                    flash("Action Denied: %s still owns %s records." % (info["label"], info["scope"]), "error")
                else:
                    flash(info if isinstance(info, str) else "Delete failed.", "error")
            except Exception as err:
                flash(f"Delete failed: {err}", "error")
    return _users_redirect()

# --- ACTION ROUTE: Update User Information ---
@app.route("/admin/users/update/<int:target_id>", methods=["POST"])
def admin_update_user_action(target_id):
    """Save edited user details (Admin only)."""
    if session.get("role") == "Admin":
        first_name = request.form.get("first_name", "").strip()
        middle_initial = request.form.get("middle_initial", "").strip()
        last_name = request.form.get("last_name", "").strip()
        username = request.form.get("username", "").strip()
        role = request.form.get("role", "Staff").strip()
        contact_number = request.form.get("contact_number", "").strip()
        email = request.form.get("email", "").strip()
        if not re.fullmatch(r"09\d{9}", contact_number):
            flash("Invalid contact number! Must be 11 digits starting with '09' (e.g., 09123456789).", "error")
            return _users_redirect()
        if not _valid_email(email):
            flash("Invalid email address! Use a valid format like name@example.com (no spaces).", "error")
            return _users_redirect()

        # Backend Uniqueness Guard: pre-check before calling crud (redundant safety)
        try:
            conn_check = get_db_connection()
            cur_check = conn_check.cursor()
            cur_check.execute("SELECT id FROM users WHERE BINARY username = %s AND id != %s", (username, target_id))
            if cur_check.fetchone():
                flash(f"Failed to update user: Username '{username}' is already taken by another account.", "error")
                cur_check.close()
                conn_check.close()
                return _users_redirect()
            cur_check.execute("SELECT id FROM users WHERE Contact_Number = %s AND id != %s", (contact_number, target_id))
            if cur_check.fetchone():
                flash(f"Failed to update user: Contact number '{contact_number}' is already registered to another account.", "error")
                cur_check.close()
                conn_check.close()
                return _users_redirect()
            cur_check.close()
            conn_check.close()
        except Exception as err:
            print(f"[admin_update_user_action] duplicate check error: {err}")

        try:
            result = update_user_info(user_id=target_id, first_name=first_name, middle_initial=middle_initial, last_name=last_name, username=username, role=role, contact_number=contact_number, email=email)
            # Support both tuple (success, msg) and legacy boolean
            if isinstance(result, tuple):
                success, msg = result
            else:
                success, msg = bool(result), None

            if success:
                flash(f"User USR-{'%03d' % target_id} saved.", "success")
            else:
                if msg and ("Username" in msg or "Contact number" in msg):
                    flash(f"Failed to update user: {msg}", "error")
                elif msg:
                    flash(f"Failed to update user: {msg}", "error")
                else:
                    flash(f"Failed to update USR-{'%03d' % target_id}. Username might already exist.", "error")
        except Exception as err:
            flash(f"Update failed: {err}", "error")
    return _users_redirect()


# --- USER PROFILE POP-UP (the clickable USR-### cell) ---
# What the Admin reads in one place: who the account is, what it did (the
# audit trail narrowed to this actor), and the reset reason the account
# stored. Passwords are one-way hashes and are never shown or replaced here.
_USER_STATUS_WORDS = {0: ("Pending", "pending"), 1: ("Active", "approved"),
                      2: ("Rejected", "rejected"),
                      3: ("Deactivated", "deactivated")}
_USER_HISTORY_LIMIT = 60


def _fmt_when(value):
    """'Dec 08, 2026 03:41 PM' for a datetime; an em dash otherwise."""
    try:
        return value.strftime("%b %d, %Y %I:%M %p")
    except Exception:
        return "—"


@app.route("/admin/users/profile/<int:target_id>")
def admin_user_profile_fragment(target_id):
    """Profile + activity history for the Users page pop-up (JSON).

    Answers JSON for a fetch: 401 when the session expired, 403 for a
    non-Admin, 404 for an unknown account.
    """
    if "user_id" not in session:
        return jsonify({"ok": False,
                        "error": "Your session has expired. Sign in again."}), 401
    if session.get("role") != "Admin":
        return jsonify({"ok": False, "error": "Admin access required."}), 403
    profile = get_admin_user_profile(target_id)
    if not profile:
        return jsonify({"ok": False,
                        "error": "That account no longer exists."}), 404
    st = int(profile.get("is_approved") or 0)
    status_word, status_tone = _USER_STATUS_WORDS.get(st, ("Pending", "pending"))
    first = (profile.get("first_name") or "").strip()
    last = (profile.get("last_name") or "").strip()
    full_name = " ".join(p for p in (first, last) if p) or profile.get("username") or "—"
    initials = ((first[:1] or (profile.get("username") or "?")[:1]) + (last[:1] or "")).upper()
    avatar = ""
    pic = (profile.get("profile_picture") or "").strip()
    if pic:
        avatar = url_for("static", filename="uploads/avatars/" + pic)
    history = []
    if profile.get("reset_at"):
        history.append({
            "_ts": profile.get("reset_at"),
            "when": _fmt_when(profile.get("reset_at")),
            "what": "Requested a password reset",
            "record": "Account security",
            "result": "Done", "tone": "approved",
            "detail": profile.get("reset_reason") or "(no reason typed)",
            "is_reset": True,
            "raw_action": "forgot_password",
            "method": "POST", "path": "/forgot_password",
            "ip": "", "status": 200, "entity_id": "",
        })
    for r in get_audit_rows(actor_id=target_id, limit=_USER_HISTORY_LIMIT):
        history.append({
            "_ts": r.get("created_at"),
            "when": _fmt_when(r.get("created_at")),
            "what": r.get("action_label") or "",
            "record": r.get("entity_label") or "",
            "result": r.get("status_label") or "—",
            "tone": r.get("status_tone") or "",
            "detail": r.get("detail") or "",
            "is_reset": r.get("action") == "forgot_password",
            "raw_action": r.get("action") or "",
            "method": r.get("method") or "",
            "path": r.get("path") or "",
            "ip": r.get("ip") or "",
            "status": r.get("status") or 0,
            "entity_id": r.get("entity_id") or "",
        })
    # Newest first across BOTH sources (the reset row is synthesised, not an
    # audit row, so it cannot rely on the query's ORDER BY).
    history.sort(key=lambda h: h.get("_ts") or datetime.min, reverse=True)
    for h in history:
        h.pop("_ts", None)
    return jsonify({
        "ok": True,
        "profile": {
            "code": "USR-%03d" % target_id,
            "full_name": full_name,
            "first_name": first,
            "middle_initial": (profile.get("middle_initial") or "").strip(),
            "last_name": last,
            "username": profile.get("username") or "",
            "role": profile.get("role") or "",
            "contact": profile.get("contact_number") or "",
            "email": profile.get("email") or "",
            "status": status_word,
            "status_tone": status_tone,
            "avatar_url": avatar,
            "initials": initials,
            "created": _fmt_when(profile.get("created_at")),
            "reset_reason": profile.get("reset_reason") or "",
            "reset_at": _fmt_when(profile.get("reset_at")) if profile.get("reset_at") else "",
        },
        "history": history,
        "history_total": len(history),
        "history_limit": _USER_HISTORY_LIMIT,
    })


# ============================================================
# PRODUCT MODULE — catalog for both roles
# ============================================================
# A product with no stock history is a DRAFT (is_active = 0) and only exists
# so a PR line can point at it. It becomes established on the first IAR
# approval. Deleting is Admin-only and blocked for anything with records.

# --- PRODUCT MANAGEMENT ---
def _product_kpi():
    """Information totals for the Product KPI row (shared workspace)."""
    kpi = {"total": 0, "stocked": 0, "consumables": 0, "tools": 0, "equipment": 0}
    try:
        _kconn = get_db_connection()
        _kcur = _kconn.cursor(dictionary=True)
        _kcur.execute("""
            SELECT COUNT(*) AS total,
                   SUM(COALESCE(current_stock, quantity, 0) > 0) AS stocked,
                   SUM(category = 'Consumables') AS consumables,
                   SUM(category = 'Tools') AS tools,
                   SUM(category = 'Equipment') AS equipment
            FROM products
        """)
        _krow = _kcur.fetchone() or {}
        for _k in kpi:
            try:
                kpi[_k] = int(_krow.get(_k) or 0)
            except (TypeError, ValueError):
                kpi[_k] = 0
        _kcur.close()
        _kconn.close()
    except Exception as err:
        print(f"[products] KPI error: {err}")
    return kpi


@app.route("/admin/products")
def admin_products():
    """Render the Admin product catalog with KPIs and filters."""
    if "user_id" not in session or session.get("role") != "Admin":
        flash("Admin access required.", "error")
        return redirect(url_for("login"))
    search = request.args.get("search", "").strip()
    date_filter = request.args.get("date_filter", "All")
    custom_date = request.args.get("custom_date", "")
    # Explicit range (filter panel); validated, never future, from <= to.
    date_from = (request.args.get("date_from", "") or "").strip()[:10]
    date_to = (request.args.get("date_to", "") or "").strip()[:10]
    try:
        today_s = datetime.now().strftime("%Y-%m-%d")
        for _d in (date_from, date_to):
            if _d:
                datetime.strptime(_d, "%Y-%m-%d")
        if (date_from and date_from > today_s) or (date_to and date_to > today_s):
            raise ValueError("future")
        if date_from and date_to and date_from > date_to:
            raise ValueError("order")
    except Exception:
        date_from = date_to = ""
    if bool(date_from) != bool(date_to):
        date_from = date_to = ""
    category_filter = request.args.get("category", "All")
    try:
        categories = get_distinct_categories()
    except Exception:
        categories = []
    if category_filter != "All" and category_filter not in categories and category_filter not in ("Consumables", "Tools", "Equipment"):
        category_filter = "All"
    stock_filter = request.args.get("stock", "All")
    if stock_filter not in ("All", "Stocked", "Unstocked"):
        stock_filter = "All"
    try:
        products = get_all_products(search_query=search, date_filter=date_filter, custom_date=custom_date,
                                    date_from=date_from, date_to=date_to,
                                    category_filter=category_filter, stock_filter=stock_filter)
    except Exception as err:
        print(f"[admin_products] DB error: {err}")
        flash("Database error while loading products.", "error")
        products = []
    products, pager = paginate(products)
    # One-shot flag for the delete-blocked warning modal (set by delete route).
    blocked_product = session.pop("delete_blocked", None)
    try:
        existing_units = get_distinct_units()
        existing_sizes = get_distinct_sizes()
    except Exception as err:
        print(f"[admin_products] suggestion feed error: {err}")
        existing_units, existing_sizes = [], []
    return safe_render_template("Admin Dashboards/product_management.html", user=session, products=products, search=search, date_filter=date_filter, custom_date=custom_date, blocked_product=blocked_product,
                                date_from=date_from, date_to=date_to,
                                category_filter=category_filter, categories=categories,
                                stock_filter=stock_filter, prod_kpi=_product_kpi(),
                                existing_units=existing_units, existing_sizes=existing_sizes,
                                pager=pager,
                                active_filter_count=(2 if date_from and date_to else 0) + (1 if category_filter != "All" else 0) + (1 if stock_filter != "All" else 0),
                                current_date=datetime.now().strftime("%Y-%m-%d"))

# --- ROUTE: Staff Product Catalog View (Staff + Admin) ---
@app.route("/staff/products")
def staff_products():
    """Render the same product catalog on the Staff shell."""
    if "user_id" not in session:
        flash("Please log in to access Product Catalog.", "error")
        return redirect(url_for("login"))
    if session.get("role") not in ["Admin", "Staff"]:
        flash("Staff access required.", "error")
        return redirect(url_for("login"))
    search = request.args.get("search", "").strip()
    date_filter = request.args.get("date_filter", "All")
    custom_date = request.args.get("custom_date", "")
    # Explicit range (filter panel); validated, never future, from <= to.
    date_from = (request.args.get("date_from", "") or "").strip()[:10]
    date_to = (request.args.get("date_to", "") or "").strip()[:10]
    try:
        today_s = datetime.now().strftime("%Y-%m-%d")
        for _d in (date_from, date_to):
            if _d:
                datetime.strptime(_d, "%Y-%m-%d")
        if (date_from and date_from > today_s) or (date_to and date_to > today_s):
            raise ValueError("future")
        if date_from and date_to and date_from > date_to:
            raise ValueError("order")
    except Exception:
        date_from = date_to = ""
    if bool(date_from) != bool(date_to):
        date_from = date_to = ""
    category_filter = request.args.get("category", "All")
    try:
        categories = get_distinct_categories()
    except Exception:
        categories = []
    if category_filter != "All" and category_filter not in categories and category_filter not in ("Consumables", "Tools", "Equipment"):
        category_filter = "All"
    stock_filter = request.args.get("stock", "All")
    if stock_filter not in ("All", "Stocked", "Unstocked"):
        stock_filter = "All"
    try:
        products = get_all_products(search_query=search, date_filter=date_filter, custom_date=custom_date,
                                    date_from=date_from, date_to=date_to,
                                    category_filter=category_filter, stock_filter=stock_filter)
    except Exception as err:
        print(f"[staff_products] DB error: {err}")
        flash("Database error while loading products.", "error")
        products = []
    products, pager = paginate(products)
    try:
        existing_units = get_distinct_units()
        existing_sizes = get_distinct_sizes()
    except Exception as err:
        print(f"[staff_products] suggestion feed error: {err}")
        existing_units, existing_sizes = [], []
    return safe_render_template("Staff Dashboards/staff_product_management.html", user=session, products=products, search=search, date_filter=date_filter, custom_date=custom_date,
                                date_from=date_from, date_to=date_to,
                                category_filter=category_filter, categories=categories,
                                stock_filter=stock_filter, prod_kpi=_product_kpi(),
                                existing_units=existing_units, existing_sizes=existing_sizes,
                                pager=pager,
                                active_filter_count=(2 if date_from and date_to else 0) + (1 if category_filter != "All" else 0) + (1 if stock_filter != "All" else 0),
                                current_date=datetime.now().strftime("%Y-%m-%d"))

@app.route("/admin/products/add", methods=["POST"])
@app.route("/products/add", methods=["POST"])
def admin_add_product():
    """Create a product; a brand-new name starts as a draft."""
    if session.get("role") not in ["Admin", "Staff"]:
        flash("Admin or Staff access required.", "error")
        return redirect(url_for("login"))
    _redir = "staff_products" if session.get("role") == "Staff" else "admin_products"
    product_name = request.form.get("product_name", "").strip()
    category = request.form.get("category", "").strip()
    details = request.form.get("details", "").strip()
    unit = request.form.get("unit", "").strip()
    size = request.form.get("size", "").strip()
    price = request.form.get("price", "").strip()
    if not all([product_name, category, unit, size, details, price]):
        flash("All fields are required (including price and specification).", "error")
        return redirect(url_for(_redir, search=request.args.get("search","")))
    try:
        price = float(price)
        if price < 0: raise ValueError
    except Exception:
        flash("Price must be a valid number (0 or more).", "error")
        return redirect(url_for(_redir, search=request.args.get("search","")))
    try:
        ok = add_product(None, product_name, category, details, unit, size, price)
        flash(f"Product '{product_name}' saved." if ok else "Failed to add product.", "success" if ok else "error")
    except Exception as err:
        flash(f"Add failed: {err}", "error")
    return redirect(url_for(_redir, search=request.args.get("search","")))

@app.route("/admin/products/update/<int:target_id>", methods=["POST"])
@app.route("/products/update/<int:target_id>", methods=["POST"])
def admin_update_product(target_id):
    """Save edits to one product."""
    if session.get("role") not in ["Admin", "Staff"]:
        flash("Admin or Staff access required.", "error")
        return redirect(url_for("login"))
    _redir = "staff_products" if session.get("role") == "Staff" else "admin_products"
    product_name = request.form.get("product_name", "").strip()
    category = request.form.get("category", "").strip()
    details = request.form.get("details", "").strip()
    unit = request.form.get("unit", "").strip()
    size = request.form.get("size", "").strip()
    price = request.form.get("price", "").strip()
    if not all([product_name, category, unit, size, details, price]):
        flash("All fields are required.", "error")
        return redirect(url_for(_redir, search=request.args.get("search","")))
    try:
        price = float(price)
        if price < 0: raise ValueError
    except Exception:
        flash("Invalid price.", "error")
        return redirect(url_for(_redir, search=request.args.get("search","")))
    try:
        ok = update_product(target_id, None, product_name, category, details, unit, size, price)
        flash(f"Product PRD-{target_id:03d} saved." if ok else "Update failed.", "success" if ok else "error")
    except Exception as err:
        flash(f"Update failed: {err}", "error")
    return redirect(url_for(_redir, search=request.args.get("search","")))

@app.route("/admin/products/delete/<int:target_id>", methods=["POST"])
@app.route("/products/delete/<int:target_id>", methods=["POST"])
def admin_delete_product(target_id):
    """Delete a product after the own-password check."""
    if session.get("role") != "Admin":
        if session.get("role") == "Staff":
            flash("Delete access denied: Only Admin can delete products. Staff can only Add/Edit.", "error")
            return redirect(url_for("staff_products"))
        flash("Admin access required.", "error")
        return redirect(url_for("login"))
    if not verify_user_password(session.get("user_id"), request.form.get("admin_password", "")):
        flash("Wrong admin password — nothing was deleted.", "error")
        return redirect(url_for("admin_products", search=request.args.get("search","")))
    try:
        ok, code, info = delete_product(target_id)
        if code == "referenced":
            # No flash: the catalog re-renders with the branded warning modal.
            session["delete_blocked"] = info
        else:
            flash(info, "success" if ok else "error")
    except Exception as err:
        flash(f"Delete failed: {err}", "error")
    return redirect(url_for("admin_products", search=request.args.get("search","")))

# ============================================================
# PURCHASE REQUEST (PR) MODULE — list, create, edit, view, print, import
# ============================================================
# Two-stage approval: the director sets `status` (Pending -> Approved or
# Rejected), then procurement sets `po_status`. Only a PR approved at BOTH
# stages can be received in the IAR module. Pending is the only editable
# state; approved records are immutable history.

# --- ROUTE: Purchase Request Management (Role-Separated View) ---
@app.route("/pr")
def pr_management():
    """Render the PR list for the signed-in role, with filters."""
    if "user_id" not in session:
        flash("Please log in to access Purchase Requests.", "error")
        return redirect(url_for("login"))

    search = request.args.get("search", "").strip()
    status_filter = request.args.get("status_filter", "All")
    po_status_filter = request.args.get("po_status_filter", "All")
    if po_status_filter not in ("All", "Pending", "Approved", "Rejected"):
        po_status_filter = "All"
    date_filter = request.args.get("date_filter", "All")
    custom_date = request.args.get("custom_date", "")
    # Explicit range (filter panel); validated, never future, from <= to.
    date_from = (request.args.get("date_from", "") or "").strip()[:10]
    date_to = (request.args.get("date_to", "") or "").strip()[:10]
    try:
        today_s = datetime.now().strftime("%Y-%m-%d")
        for _d in (date_from, date_to):
            if _d:
                datetime.strptime(_d, "%Y-%m-%d")
        if (date_from and date_from > today_s) or (date_to and date_to > today_s):
            raise ValueError("future")
        if date_from and date_to and date_from > date_to:
            raise ValueError("order")
    except Exception:
        date_from = date_to = ""
    if bool(date_from) != bool(date_to):
        date_from = date_to = ""

    user_role = session.get("role")
    # Staff now sees ALL records (not just own) to avoid confusion with Admin
    user_id_scope = None

    existing_units = []
    existing_funds = []
    existing_sizes = []
    try:
        requests_list = get_all_purchase_requests(
            search_query=search,
            status_filter=status_filter,
            date_filter=date_filter,
            custom_date=custom_date,
            user_id=user_id_scope,
            date_from=date_from,
            date_to=date_to,
            po_status_filter=po_status_filter
        )
        products_list = get_all_products()
        existing_units = get_distinct_units()
        existing_funds = get_distinct_funds()
        existing_sizes = get_distinct_sizes()
    except Exception as err:
        print(f"[pr_management] DB error: {err}")
        flash("Database error loading Purchase Requests.", "error")
        requests_list = []
        products_list = []
        existing_units = []
        existing_funds = []
        existing_sizes = []

    # Screen pagination (KPIs below still read the full filtered set).
    requests_list, pager = paginate(requests_list)

    # --- PR KPI row (information totals, shared workspace, both roles) ---
    pr_kpi = {"total": 0, "pending": 0, "approved": 0, "dual": 0, "rejected": 0}
    try:
        _kconn = get_db_connection()
        _kcur = _kconn.cursor(dictionary=True)
        _kcur.execute("""
            SELECT COUNT(*) AS total,
                   SUM(status = 'Pending') AS pending,
                   SUM(status = 'Approved') AS approved,
                   SUM(status = 'Approved' AND COALESCE(po_status, 'Pending') = 'Approved') AS dual_approved,
                   SUM(status = 'Rejected' OR COALESCE(po_status, 'Pending') = 'Rejected') AS rejected
            FROM purchase_requests
        """)
        _krow = _kcur.fetchone() or {}
        try:
            pr_kpi["total"] = int(_krow.get("total") or 0)
            pr_kpi["pending"] = int(_krow.get("pending") or 0)
            pr_kpi["approved"] = int(_krow.get("approved") or 0)
            pr_kpi["dual"] = int(_krow.get("dual_approved") or 0)
            pr_kpi["rejected"] = int(_krow.get("rejected") or 0)
        except (TypeError, ValueError):
            pass
        _kcur.close()
        _kconn.close()
    except Exception as err:
        print(f"[pr_management] KPI error: {err}")

    template_file = "Admin Dashboards/admin_pr_management.html" if user_role == "Admin" else "Staff Dashboards/staff_pr_management.html"

    return safe_render_template(
        template_file,
        user=session,
        requests=requests_list,
        products=products_list,
        existing_units=existing_units,
        existing_funds=existing_funds,
        existing_sizes=existing_sizes,
        pr_kpi=pr_kpi,
        search=search,
        status_filter=status_filter,
        date_filter=date_filter,
        custom_date=custom_date,
        date_from=date_from,
        date_to=date_to,
        po_status_filter=po_status_filter,
        active_filter_count=(1 if status_filter != "All" else 0) + (2 if date_from and date_to else 0) + (1 if po_status_filter != "All" else 0),
        pager=pager,
        current_date=datetime.now().strftime("%Y-%m-%d")
    )

# --- ACTION ROUTE: Submit New PR — Master-Detail (Header + typed Line Items, JIT product creation) ---
def _parse_pr_items():
    """Parses the Master-Detail PR form into (fund_source, date_requested, items_payload).

    fund_source[] is PER ROW and REQUIRED — a named row with a blank fund is
    kept with fund_source="" so callers block the save (never silently drop
    the row, never auto-fill). product_id[] is optional (legacy); rows
    without one are JIT-matched/created by item_name in crud. Rows missing
    name/price/qty (or qty < 1) are skipped.
    """
    date_requested = request.form.get("date_requested", "").strip()
    product_ids = request.form.getlist("product_id[]")  # optional (legacy)
    item_names = request.form.getlist("item_name[]")
    fund_sources = request.form.getlist("fund_source[]")
    categories = request.form.getlist("category[]")
    units = request.form.getlist("unit[]")
    sizes = request.form.getlist("size[]")
    details_list = request.form.getlist("details[]")
    prices = request.form.getlist("price[]")
    quantities = request.form.getlist("quantity[]")

    def _safe(lst, idx, default=""):
        return lst[idx].strip() if idx < len(lst) and lst[idx] is not None else default

    items_payload = []
    for i, raw_name in enumerate(item_names):
        try:
            iname = (raw_name or "").strip()
            # Display commas (e.g. "1,000.00") never reach float(): strip them
            # here too, so crafted posts can't silently drop rows.
            price_str = _safe(prices, i).replace(",", "")
            qty_str = _safe(quantities, i)
            if not iname or not price_str or not qty_str:
                continue
            qty = int(qty_str)
            if qty < 1:
                continue
            row = {
                "item_name": iname,
                "fund_source": _safe(fund_sources, i),
                "category": _safe(categories, i),
                "unit": _safe(units, i, "pcs"),
                "size": _safe(sizes, i),
                "details": _safe(details_list, i),
                "price": float(price_str),
                "quantity": qty
            }
            if i < len(product_ids) and (product_ids[i] or "").strip():
                row["product_id"] = int(product_ids[i].strip())
            items_payload.append(row)
        except (ValueError, IndexError, AttributeError):
            continue
    # Header fund is retired (per-row fund_source[] replaced it). The legacy
    # purchase_requests.fund_source column is kept warm with the distinct
    # row funds until its readers (prints/reports) move to line funds.
    header_fund = ""
    try:
        seen = []
        for _r in items_payload:
            _f = (_r.get("fund_source") or "").strip()
            if _f and _f not in seen:
                seen.append(_f)
        header_fund = ", ".join(seen)[:50]
    except Exception:
        header_fund = ""
    return header_fund, date_requested, items_payload


@app.route("/pr/add", methods=["POST"])
def add_pr_action():
    """Create a PR from the modal (header plus line items)."""
    if "user_id" not in session:
        return redirect(url_for("login"))

    user_id = session.get("user_id")
    fund_source, date_requested, items_payload = _parse_pr_items()

    if not items_payload:
        flash("Please add at least one valid item to your purchase request.", "error")
        return redirect(url_for("pr_management"))

    missing_fund = next((idx + 1 for idx, r in enumerate(items_payload)
                         if not (r.get("fund_source") or "").strip()), None)
    if missing_fund:
        flash(f"Row {missing_fund}: Fund Source is required. Type the fund for this item.", "error")
        return redirect(url_for("pr_management"))

    dup = find_duplicate_pr_item(items_payload)
    if dup:
        flash(f"This product is already in the request ('{dup}'). Please adjust the quantity of the existing item instead.", "error")
        return redirect(url_for("pr_management"))

    success, result = create_purchase_request(user_id, items_payload,
                                              fund_source=fund_source,
                                              date_requested=date_requested or None)
    if success:
        flash(f"PR {result} saved. Waiting for approval.", "success")
    else:
        flash(f"Failed to submit PR: {result}", "error")

    return redirect(url_for("pr_management"))

# --- ACTION ROUTE: Update Pending PR — Master-Detail edit (Pending only, Approved locks) ---
@app.route("/pr/update/<int:pr_id>", methods=["POST"])
def update_pr_action(pr_id):
    """Save edits to a Pending PR only."""
    if "user_id" not in session:
        return redirect(url_for("login"))

    fund_source, date_requested, items_payload = _parse_pr_items()

    if not items_payload:
        flash("A Purchase Request must keep at least one valid item.", "error")
        return redirect(url_for("pr_management"))

    missing_fund = next((idx + 1 for idx, r in enumerate(items_payload)
                         if not (r.get("fund_source") or "").strip()), None)
    if missing_fund:
        flash(f"Row {missing_fund}: Fund Source is required. Type the fund for this item.", "error")
        return redirect(url_for("pr_management"))

    dup = find_duplicate_pr_item(items_payload)
    if dup:
        flash(f"This product is already in the request ('{dup}'). Please adjust the quantity of the existing item instead.", "error")
        return redirect(url_for("pr_management"))

    success, result = update_purchase_request(pr_id, fund_source=fund_source,
                                              date_requested=date_requested or None,
                                              items_list=items_payload)
    if success:
        flash(f"PR {result} saved. Waiting for approval.", "success")
    else:
        flash(f"Failed to update PR: {result}", "error")

    return redirect(url_for("pr_management"))

# --- ACTION ROUTE: View Single PR Details (JSON Response for Modal) ---
@app.route("/pr/details/<int:pr_id>")
def get_pr_details_api(pr_id):
    """Return one PR plus its lines as JSON for the View modal."""
    if "user_id" not in session:
        return {"error": "Unauthorized"}, 401
    header, items = get_pr_details(pr_id)
    if not header:
        return {"error": "Purchase request not found"}, 404
    try:
        raw_date = header.get("date_requested")
        if raw_date:
            header["date_requested"] = raw_date.strftime("%Y-%m-%d %H:%M:%S") if hasattr(raw_date, "strftime") else str(raw_date)
        else:
            header["date_requested"] = ""
    except Exception:
        header["date_requested"] = str(header.get("date_requested", ""))
    try:
        header["total_price"] = float(header.get("total_price") or 0)
    except Exception:
        header["total_price"] = 0.0
    for item in items:
        try:
            item["price"] = float(item.get("price") or 0)
        except Exception:
            item["price"] = 0.0
        try:
            item["total_price"] = float(item.get("total_price") or 0)
        except Exception:
            item["total_price"] = 0.0
    # Per-line fulfillment scoreboard (read-only; safe empty on error).
    try:
        fulfillment = get_pr_fulfillment(pr_id)
    except Exception:
        fulfillment = {"lines": [], "totals": {"requested_qty": 0,
                       "delivered_qty": 0, "outstanding_qty": 0,
                       "fulfillment_pct": 0.0}}
    return {"header": header, "items": items, "fulfillment": fulfillment}

# --- PRINT ROUTE: PR A4 form (single record, follows official paper layout) ---
@app.route("/pr/print/<int:pr_id>")
def pr_print_view(pr_id):
    """Server-rendered A4 print sheet for one PR (Admin + Staff, any status).

    Reuses get_pr_details(); Source column is filled from the PR header
    fund_source for every row (per-item fund is not stored). Local browser
    print (window.print) targets A4 bondpaper; Save-as-PDF comes free.
    """
    if "user_id" not in session:
        flash("Please log in to print Purchase Requests.", "error")
        return redirect(url_for("login"))
    header, items = get_pr_details(pr_id)
    if not header:
        flash("Purchase request not found.", "error")
        return redirect(url_for("pr_management"))
    try:
        raw_date = header.get("date_requested")
        header["date_str"] = raw_date.strftime("%B %d, %Y") if hasattr(raw_date, "strftime") else str(raw_date or "")
    except Exception:
        header["date_str"] = str(header.get("date_requested", ""))
    try:
        header["total_price"] = float(header.get("total_price") or 0)
    except Exception:
        header["total_price"] = 0.0
    for it in items:
        try:
            it["price"] = float(it.get("price") or 0)
        except Exception:
            it["price"] = 0.0
        try:
            it["quantity"] = int(it.get("quantity") or 0)
        except Exception:
            it["quantity"] = 0
        try:
            it["total_price"] = float(it.get("total_price") or it["price"] * it["quantity"] or 0)
        except Exception:
            it["total_price"] = 0.0
    return render_template("pr_print.html", header=header, items=items)

# --- PRINT ROUTE: Single Delivery IAR sheet (Inspection & Acceptance Report) ---
@app.route("/delivery/print/<int:delivery_id>")
def delivery_print_view(delivery_id):
    """Server-rendered IAR sheet for one IAR (Admin + Staff, any status).

    Mirrors pr_print_view. IAR No. is the yearly IAR-YYYY-001 number and
    P.O. Date is the staff-typed date. Signatories use the IAR's
    inspected_by / supply_officer with office fallbacks.
    """
    if "user_id" not in session:
        flash("Please log in to print IARs.", "error")
        return redirect(url_for("login"))
    header, items = get_delivery_details(delivery_id)
    if not header:
        flash("IAR not found.", "error")
        return redirect(url_for("delivery_dashboard"))
    bundle = _normalize_delivery_for_print(header, items)
    if not bundle:
        flash("Delivery not found.", "error")
        return redirect(url_for("delivery_dashboard"))
    return render_template("delivery_iar_print.html", deliveries=[bundle],
                           merged=False, merged_numbers=[])

# --- PRINT ROUTE: Merged Received-deliveries IAR sheets (stacked blocks) ---
@app.route("/delivery/print_merged")
def delivery_print_merged_view():
    """Stacked IAR blocks for multiple Received IARs (?ids=1,2,3).

    Only existing + Received IARs merge; others are skipped with a flash.
    Each block keeps its own supplier / numbers. Admin + Staff. No DDL —
    presentation-layer merge only.
    """
    if "user_id" not in session:
        flash("Please log in to print IARs.", "error")
        return redirect(url_for("login"))
    raw_ids = (request.args.get("ids", "") or "").strip()
    seen, delivery_ids = set(), []
    for part in raw_ids.split(","):
        part = part.strip()
        if part.isdigit():
            did = int(part)
            if did not in seen:
                seen.add(did)
                delivery_ids.append(did)
    if not delivery_ids:
        flash("Select at least one IAR to merge.", "error")
        return redirect(url_for("delivery_dashboard"))
    bundles, merged_numbers, skipped = [], [], []
    for did in delivery_ids:
        header, items = get_delivery_details(did)
        if not header:
            skipped.append(f"IAR-{did:03d} (not found)")
            continue
        if str(header.get("status", "")) != "Received":
            try:
                skipped.append(short_pr(header.get("iar_number") or f"IAR-{did:03d}"))
            except Exception:
                skipped.append(str(header.get("iar_number") or f"IAR-{did:03d}"))
            continue
        bundle = _normalize_delivery_for_print(header, items)
        if not bundle:
            skipped.append(f"IAR-{did:03d} (not found)")
            continue
        bundles.append(bundle)
        try:
            merged_numbers.append(short_pr(bundle["header"].get("iar_number") or f"IAR-{did:03d}"))
        except Exception:
            merged_numbers.append(str(bundle["header"].get("iar_number") or f"IAR-{did:03d}"))
    if skipped:
        flash(f"Only Received IARs can be merged. Skipped: {', '.join(skipped)}.", "error")
    if not bundles:
        flash("No Received IARs to merge.", "error")
        return redirect(url_for("delivery_dashboard"))
    return render_template("delivery_iar_print.html", deliveries=bundles,
                           merged=True, merged_numbers=merged_numbers)


def _normalize_delivery_for_print(header, items):
    """Normalize one delivery header + items for the IAR print sheet.

    Paper rule: lines with zero received quantity are NOT printed — an
    official IAR may only list actually inspected units (even a partial
    delivery prints its received lines; untouched lines wait for their own
    completion IAR). EXCEPTION: a line refused in full (received 0,
    refused > 0) DID get inspected, so it prints with Qty 0 and its
    refusal note. Numbering re-flows via loop.index; grand_total sums
    printed rows only. Stored data is untouched (completion math still
    needs the zero rows).
    """
    if not header:
        return None
    header = dict(header)
    try:
        raw_date = header.get("delivery_date")
        header["date_str"] = raw_date.strftime("%m/%d/%Y") if hasattr(raw_date, "strftime") else str(raw_date or "")
    except Exception:
        header["date_str"] = str(header.get("delivery_date", ""))
    norm_items = []
    grand = 0.0
    refused_total = 0
    for it in (items or []):
        try:
            row = dict(it)
        except Exception:
            continue
        try:
            row["ordered_quantity"] = int(row.get("ordered_quantity") or 0)
        except Exception:
            row["ordered_quantity"] = 0
        try:
            row["received_quantity"] = int(row.get("received_quantity") or 0)
        except Exception:
            row["received_quantity"] = 0
        try:
            row["delivered_quantity"] = int(row.get("delivered_qty") or row["received_quantity"])
        except Exception:
            row["delivered_quantity"] = row["received_quantity"]
        row["refused_quantity"] = max(row["delivered_quantity"] - row["received_quantity"], 0)
        row["refusal_reason"] = str(row.get("refusal_reason") or "").strip()
        try:
            row["price"] = float(row.get("price") or 0)
        except Exception:
            row["price"] = 0.0
        try:
            row["total_price"] = float(row.get("total_price") or row["received_quantity"] * row["price"] or 0)
        except Exception:
            row["total_price"] = 0.0
        if row["received_quantity"] <= 0 and row["refused_quantity"] <= 0:
            continue  # paper rule: untouched lines never print
        refused_total += row["refused_quantity"]
        grand += float(row["total_price"] or 0)
        norm_items.append(row)
    header["grand_total"] = round(grand, 2)
    header["refused_total"] = refused_total
    try:
        header["is_partial"] = int(header.get("is_partial") or 0)
    except Exception:
        header["is_partial"] = 0
    return {"header": header, "items": norm_items}

# --- API ROUTE: Next available PR number (for live display in Create PR modal) ---
@app.route("/pr/get_next_number")
def get_next_pr_number_api():
    """Return the next PR number for the Create modal."""
    if "user_id" not in session:
        return {"error": "Unauthorized"}, 401
    try:
        return {"pr_number": generate_pr_number()}
    except Exception as err:
        print(f"[get_next_pr_number_api] DB error: {err}")
        return {"error": str(err)}, 500

# --- API ROUTE: Master Catalog product list (for item-name datalist in Create PR modal) ---
# ?available_only=1 restricts to warehouse-real stock (Withdraw picker).
@app.route("/products/api/list")
def products_list_api():
    """Return the live product catalog for the item datalist."""
    if "user_id" not in session:
        return {"error": "Unauthorized"}, 401
    try:
        available_only = (request.args.get("available_only", "") or "").strip() == "1"
        products = get_products_for_pr_picker(available_only=available_only)
    except Exception as err:
        print(f"[products_list_api] DB error: {err}")
        return {"error": str(err)}, 500
    out = []
    for p in products or []:
        try:
            price = float(p.get("price") or 0)
        except Exception:
            price = 0.0
        out.append({
            "product_id": p.get("product_id"),
            "product_name": p.get("product_name") or "",
            "category": p.get("category") or "",
            "unit": p.get("unit") or "",
            "size": p.get("size") or "",
            "details": p.get("details") or "",
            "price": price,
            # Live stock snapshot for withdraw/return modals.
            "stock": p.get("stock", 0) or 0,
            "reorder": p.get("reorder", 10) or 10,
            "is_active": int(p.get("is_active", 0) or 0),
            # Smart-lock flag: TRUE = locked history (Approved/Completed PR or
            # delivery); FALSE = draft product editable from the PR form.
            "is_established": bool(p.get("is_established")),
        })
    return {"products": out}

# --- API ROUTE: Next available IAR number (for live display in Receive modal) ---
@app.route("/delivery/get_next_iar")
def get_next_iar_number_api():
    """Return the next IAR number for the Receive modal."""
    if "user_id" not in session:
        return {"error": "Unauthorized"}, 401
    try:
        return {"iar_number": generate_iar_number()}
    except Exception as err:
        print(f"[get_next_iar_number_api] DB error: {err}")
        return {"error": str(err)}, 500

# --- ACTION ROUTE: Approve PR (Admin Only) ---
@app.route("/admin/pr/approve/<int:pr_id>", methods=["POST"])
def approve_pr_action(pr_id):
    """Stage 1 approval: the director approves a Pending PR."""
    if session.get("role") != "Admin":
        flash("Admin permission required.", "error")
        return redirect(url_for("pr_management"))

    if update_pr_status(pr_id, "Approved"):
        flash(f"Purchase Request PR-{'%03d' % pr_id} approved!", "success")
    else:
        flash("Failed to approve Purchase Request.", "error")

    return redirect(url_for("pr_management"))

# --- ACTION ROUTE: Reject PR (Admin Only) ---
@app.route("/admin/pr/reject/<int:pr_id>", methods=["POST"])
def reject_pr_action(pr_id):
    """Stage 1 rejection: the director closes a Pending PR."""
    if session.get("role") != "Admin":
        flash("Admin permission required.", "error")
        return redirect(url_for("pr_management"))

    if update_pr_status(pr_id, "Rejected"):
        flash(f"Purchase Request PR-{'%03d' % pr_id} rejected.", "info")
    else:
        flash("Failed to update Purchase Request.", "error")

    return redirect(url_for("pr_management"))

# --- ACTION ROUTE: Delete PR (Admin Only + own-password gate, Pending only) ---
@app.route("/admin/pr/delete/<int:pr_id>", methods=["POST"])
def delete_pr_action(pr_id):
    """Delete a Pending PR after the own-password check."""
    if session.get("role") != "Admin":
        flash("Admin permission required.", "error")
        return redirect(url_for("pr_management"))
    if not verify_user_password(session.get("user_id"), request.form.get("admin_password", "")):
        flash("Wrong admin password — nothing was deleted.", "error")
        return redirect(url_for("pr_management"))
    ok, code, info = delete_purchase_request(pr_id)
    if ok:
        flash(info, "success")
    elif code == "has_children":
        flash("Action Denied: %s is already linked to %s records." % (info["label"], info["scope"]), "error")
    else:
        flash(info if isinstance(info, str) else "Delete failed.", "error")
    return redirect(url_for("pr_management"))


# --- ACTION ROUTES: Procurement-office decision (second approval stage, Admin only) ---
@app.route("/admin/pr/po_approve/<int:pr_id>", methods=["POST"])
def po_approve_pr_action(pr_id):
    """Admin records that the procurement/PO office approved a director-approved PR.

    Only status='Approved' PRs qualify (crud enforces). Dual-approved PRs
    become eligible for IAR creation; the printed transmittal stays valid.
    """
    if session.get("role") != "Admin":
        flash("Admin permission required.", "error")
        return redirect(url_for("pr_management"))
    if set_po_status(pr_id, "Approved"):
        flash(f"Purchase Request PR-{'%03d' % pr_id} cleared by Procurement — now eligible for IAR.", "success")
    else:
        flash("Procurement approval failed (PR must be director-approved first).", "error")
    return redirect(url_for("pr_management"))

@app.route("/admin/pr/po_reject/<int:pr_id>", methods=["POST"])
def po_reject_pr_action(pr_id):
    """Admin records a procurement/PO office rejection. History stays truthful:
    the PR keeps its director approval but can never enter IAR creation."""
    if session.get("role") != "Admin":
        flash("Admin permission required.", "error")
        return redirect(url_for("pr_management"))
    if set_po_status(pr_id, "Rejected"):
        flash(f"Purchase Request PR-{'%03d' % pr_id} rejected by Procurement — kept as history.", "info")
    else:
        flash("Procurement rejection failed (PR must be director-approved first).", "error")
    return redirect(url_for("pr_management"))

# ============================================================
# DELIVERY & IAR MODULE — 2-STEP WORKFLOW (Spec-Compliant)
# ============================================================

@app.route("/delivery")
def delivery_dashboard():
    """Unified IAR dashboard — renders admin vs staff template based on role."""
    if "user_id" not in session:
        flash("Please log in to access IAR.", "error")
        return redirect(url_for("login"))

    search = request.args.get("search", "").strip()
    status_filter = request.args.get("status_filter", "All")
    date_filter = request.args.get("date_filter", "All")
    custom_date = request.args.get("custom_date", "")
    # Explicit range (filter panel); validated, never future, from <= to.
    date_from = (request.args.get("date_from", "") or "").strip()[:10]
    date_to = (request.args.get("date_to", "") or "").strip()[:10]
    try:
        today_s = datetime.now().strftime("%Y-%m-%d")
        for _d in (date_from, date_to):
            if _d:
                datetime.strptime(_d, "%Y-%m-%d")
        if (date_from and date_from > today_s) or (date_to and date_to > today_s):
            raise ValueError("future")
        if date_from and date_to and date_from > date_to:
            raise ValueError("order")
    except Exception:
        date_from = date_to = ""
    if bool(date_from) != bool(date_to):
        date_from = date_to = ""
    partial_filter = request.args.get("partial_filter", "All")
    if partial_filter not in ("All", "Partial", "Complete"):
        partial_filter = "All"

    # --- Deliveries (DR) tab: its own tab, search, status and date range ---
    # Option B from the 2026-11-14 plan: the DR lives INSIDE this page as the
    # first tab, so the chain reads left-to-right (Deliveries -> Acceptance).
    active_tab = request.args.get("tab", "dr")
    if active_tab not in ("dr", "iar"):
        active_tab = "dr"
    dr_search = request.args.get("dr_search", "").strip()
    dr_status = request.args.get("dr_status", "All")
    if dr_status not in ("All", "Pending", "Received", "Cancelled"):
        dr_status = "All"
    dr_date_from = (request.args.get("dr_date_from", "") or "").strip()[:10]
    dr_date_to = (request.args.get("dr_date_to", "") or "").strip()[:10]
    try:
        today_s = datetime.now().strftime("%Y-%m-%d")
        for _d in (dr_date_from, dr_date_to):
            if _d:
                datetime.strptime(_d, "%Y-%m-%d")
        if (dr_date_from and dr_date_from > today_s) or (dr_date_to and dr_date_to > today_s):
            raise ValueError("future")
        if dr_date_from and dr_date_to and dr_date_from > dr_date_to:
            raise ValueError("order")
    except Exception:
        dr_date_from = dr_date_to = ""
    if bool(dr_date_from) != bool(dr_date_to):
        dr_date_from = dr_date_to = ""

    user_role = session.get("role")
    # Staff and Admin both see ALL IARs to keep records in sync
    user_id_scope = None

    try:
        deliveries = get_all_deliveries(
            search_query=search,
            status_filter=status_filter,
            date_filter=date_filter,
            custom_date=custom_date,
            user_id=user_id_scope,
            date_from=date_from,
            date_to=date_to,
            partial_filter=partial_filter
        )
        # IAR form options: Pending DRs with no IAR yet. The IAR now accepts a
        # delivery, never a bare PR (see crud_delivery_receipt).
        iar_delivery_options = get_awaiting_iar_deliveries()
        deliverable_pos = iar_delivery_options
        deliverable_prs = iar_delivery_options
    except Exception as err:
        print(f"[delivery_dashboard] DB error: {err}")
        flash("Database error loading IARs.", "error")
        deliveries = []
        iar_delivery_options = []
        deliverable_pos = []
        deliverable_prs = []

    # --- Deliveries (DR) data for the first tab ---
    dr_rows = []
    dr_kpi = {'Total': 0, 'Pending': 0, 'Received': 0, 'Cancelled': 0}
    dr_prs = []
    dr_next_number = ""
    try:
        dr_rows = get_all_delivery_receipts(
            search_query=dr_search, status_filter=dr_status,
            date_from=dr_date_from, date_to=dr_date_to)
        dr_kpi = get_dr_status_counts()
        dr_prs = get_deliverable_prs_for_dr()
        dr_next_number = generate_delivery_number()
    except Exception as err:
        print(f"[delivery_dashboard] DR error: {err}")
        flash("Database error loading deliveries.", "error")
    dr_rows, dr_pager = paginate(dr_rows)

    # Screen pagination (IAR KPI below still reads the full table).
    deliveries, pager = paginate(deliveries)

    # --- IAR KPI row (information totals, shared workspace, both roles) ---
    # Complete/Partial come from the cumulative Delivery Status verdict, the
    # same one the table column and the Completion filter use, so a card can
    # never disagree with the list it opens.
    iar_kpi = {"total": 0, "complete": 0, "partial": 0, "pending": 0, "injected": 0}
    try:
        _kconn = get_db_connection()
        _kcur = _kconn.cursor(dictionary=True)
        _kcur.execute("""
            SELECT COUNT(*) AS total,
                   SUM(status = 'Pending') AS pending,
                   SUM(status = 'Received') AS injected
            FROM iar
        """)
        _krow = _kcur.fetchone() or {}
        try:
            iar_kpi["total"] = int(_krow.get("total") or 0)
            iar_kpi["pending"] = int(_krow.get("pending") or 0)
            iar_kpi["injected"] = int(_krow.get("injected") or 0)
        except (TypeError, ValueError):
            pass
        _kcur.close()
        _kconn.close()
    except Exception as err:
        print(f"[delivery_dashboard] KPI error: {err}")
    try:
        _status_counts = get_iar_status_counts()
        iar_kpi["complete"] = int(_status_counts.get("complete") or 0)
        iar_kpi["partial"] = int(_status_counts.get("partial") or 0)
    except Exception as err:
        print(f"[delivery_dashboard] IAR status KPI error: {err}")

    template_file = "Admin Dashboards/admin_delivery_dashboard.html" if user_role == "Admin" else "Staff Dashboards/staff_delivery_dashboard.html"

    # Suggestion feeds for free-typed IAR header boxes (never auto-fill).
    existing_suppliers, existing_inspected, existing_officers, existing_porefs = [], [], [], []
    try:
        existing_suppliers = get_distinct_suppliers()
        existing_inspected = get_distinct_inspected_by()
        existing_officers = get_distinct_supply_officers()
        existing_porefs = get_distinct_po_refs()
    except Exception as err:
        print(f"[delivery_dashboard] suggest error: {err}")

    return safe_render_template(
        template_file,
        user=session,
        deliveries=deliveries,
        iar_kpi=iar_kpi,
        deliverable_pos=deliverable_pos,
        deliverable_prs=deliverable_pos,
        existing_suppliers=existing_suppliers,
        existing_inspected=existing_inspected,
        existing_officers=existing_officers,
        existing_porefs=existing_porefs,
        search=search,
        status_filter=status_filter,
        date_filter=date_filter,
        custom_date=custom_date,
        date_from=date_from,
        date_to=date_to,
        partial_filter=partial_filter,
        active_filter_count=(1 if status_filter != "All" else 0) + (2 if date_from and date_to else 0) + (1 if partial_filter != "All" else 0),
        pager=pager,
        # --- Deliveries (DR) tab ---
        active_tab=active_tab,
        dr_rows=dr_rows,
        dr_pager=dr_pager,
        dr_kpi=dr_kpi,
        dr_prs=dr_prs,
        dr_next_number=dr_next_number,
        dr_search=dr_search,
        dr_status=dr_status,
        dr_date_from=dr_date_from,
        dr_date_to=dr_date_to,
        dr_filter_count=(1 if dr_status != "All" else 0) + (2 if dr_date_from and dr_date_to else 0) + (1 if dr_search else 0),
        iar_delivery_options=iar_delivery_options,
        current_date=datetime.now().strftime("%Y-%m-%d")
    )


@app.route("/delivery/create", methods=["POST"])
def create_delivery_action():
    """Step 1: Receiving & IAR — PR-direct, Pending, AUTO partial, guard received > ordered."""
    if "user_id" not in session:
        flash("Please log in to submit an IAR.", "error")
        return redirect(url_for("login"))

    user_id = session.get("user_id")

    pr_id = request.form.get("pr_id", "").strip() or request.form.get("po_id", "").strip()
    iar_number = request.form.get("iar_number", "").strip()
    po_reference_number = request.form.get("po_reference_number", "").strip()
    po_date = request.form.get("po_date", "").strip()
    supplier_name = request.form.get("supplier_name", "").strip()
    inspected_by = request.form.get("inspected_by", "").strip()
    supply_officer = request.form.get("supply_officer", "").strip()
    iar_date = request.form.get("iar_date", "").strip() or request.form.get("delivery_date", "").strip()
    # The DR this IAR accepts (new flow). Blank keeps legacy PR-direct IARs
    # working for records created before the delivery step existed.
    delivery_id_raw = (request.form.get("delivery_id", "") or "").strip()
    delivery_id_val = None
    if delivery_id_raw:
        try:
            delivery_id_val = int(delivery_id_raw)
        except Exception:
            flash("Invalid Delivery selected.", "error")
            return redirect(url_for("delivery_dashboard", tab="iar"))
    # The IAR's supplier / PO reference / PO date COPY the Delivery Receipt.
    # The form locks those three fields, and this re-read means a crafted POST
    # cannot make the IAR disagree with the DR it accepts.
    dr_header = None
    if delivery_id_val is not None:
        dr = get_delivery_receipt_details(delivery_id_val)
        dr_header = (dr or {}).get("header")
        if not dr_header:
            flash("Invalid Delivery selected.", "error")
            return redirect(url_for("delivery_dashboard", tab="iar"))
        if dr_header.get("iar_id"):
            flash("That delivery has already been accepted on an IAR.", "error")
            return redirect(url_for("delivery_dashboard", tab="iar"))
        # The DR owns the PR — a crafted POST cannot accept it against another.
        pr_id = str(dr_header.get("pr_id"))
        supplier_name = (dr_header.get("supplier_name") or "").strip()
        po_reference_number = (dr_header.get("po_number") or "").strip()
        if dr_header.get("po_date"):
            po_date = str(dr_header.get("po_date"))[:10]
    # is_partial AUTO-computed inside create_delivery — checkbox removed per new spec

    # A DR is not required to carry a P.O. Date, so when the linked DR has
    # none the acceptance form takes the date from the user (the field is left
    # typeable in that case). Either way the IAR itself always carries one.
    required_header = [pr_id, iar_number, po_date, supplier_name, inspected_by, supply_officer, iar_date]
    if not all(required_header):
        flash("Purchase Request, IAR Number, P.O. Date, Supplier Name, Inspected By, Supply Officer, and IAR Date are required.", "error")
        return redirect(url_for("delivery_dashboard", tab="iar"))

    # IAR Date guard: past/present only — future dates are rejected.
    if len(iar_date) >= 10 and iar_date[:10] > datetime.now().strftime("%Y-%m-%d"):
        flash("IAR Date cannot be in the future.", "error")
        return redirect(url_for("delivery_dashboard", tab="iar"))
    # P.O. Date guard: staff-typed historical date — future dates rejected.
    if po_date and len(po_date) >= 10 and po_date[:10] > datetime.now().strftime("%Y-%m-%d"):
        flash("P.O. Date cannot be in the future.", "error")
        return redirect(url_for("delivery_dashboard", tab="iar"))

    try:
        pr_id_int = int(pr_id)
    except Exception:
        flash("Invalid Purchase Request selected.", "error")
        return redirect(url_for("delivery_dashboard", tab="iar"))

    product_ids = request.form.getlist("product_id[]")
    received_qtys = request.form.getlist("received_quantity[]")
    unit_prices = request.form.getlist("unit_price[]")
    refusal_reasons = request.form.getlist("refusal_reason[]")

    if not product_ids:
        flash("No items. Please select a Delivery and enter accepted quantities.", "error")
        return redirect(url_for("delivery_dashboard", tab="iar"))

    # The acceptance form posts its line arrays positionally; a mismatch means
    # the rows cannot be trusted to pair up, so nothing is written.
    if refusal_reasons and len(refusal_reasons) != len(product_ids):
        flash("The item rows could not be read.", "error")
        return redirect(url_for("delivery_dashboard", tab="iar"))

    received_items = []
    for i, pid_raw in enumerate(product_ids):
        try:
            pid = int(pid_raw.strip()) if pid_raw else None
            if pid is None:
                continue
            # Blank means zero accepted units for this row (partial acceptance) — NOT an error.
            qty_raw = received_qtys[i].strip() if i < len(received_qtys) and received_qtys[i] is not None else ""
            qty = int(qty_raw) if qty_raw != "" else 0
            if qty < 0:
                raise ValueError
            # Actual invoice unit price; blank keeps the PR estimate (resolved in crud).
            price_raw = unit_prices[i].strip() if i < len(unit_prices) and unit_prices[i] is not None else ""
            price_val = None
            if price_raw != "":
                price_val = float(price_raw)
                if price_val < 0:
                    raise ValueError
            reason_val = refusal_reasons[i].strip() if i < len(refusal_reasons) and refusal_reasons[i] is not None else ""
            received_items.append({"product_id": pid, "received_quantity": qty,
                                   "unit_price": price_val, "refusal_reason": reason_val})
        except (ValueError, IndexError, AttributeError):
            flash(f"Invalid accepted quantity or unit price for item row {i+1}. Qty must be integer 0..delivered; price 0 or more.", "error")
            return redirect(url_for("delivery_dashboard", tab="iar"))

    if not received_items:
        flash("No valid accepted quantities provided.", "error")
        return redirect(url_for("delivery_dashboard", tab="iar"))

    # An acceptance that accepts NOTHING is not a record — it would mark the
    # delivery as inspected while leaving every unit to be re-delivered.
    if sum(int(it.get("received_quantity") or 0) for it in received_items) <= 0:
        flash("Accept at least one unit. To reject the whole delivery, cancel the delivery receipt instead.", "error")
        return redirect(url_for("delivery_dashboard", tab="dr"))

    success, result = create_delivery(
        pr_id=pr_id_int,
        user_id=user_id,
        iar_number=iar_number,
        po_reference_number=po_reference_number or None,
        po_date=po_date or None,
        supplier_name=supplier_name,
        inspected_by=inspected_by,
        supply_officer=supply_officer,
        iar_date=iar_date,
        received_items=received_items,
        delivery_id=delivery_id_val
    )

    if success:
        # The IAR now exists for this DR — retire it from the awaiting queue.
        # A failure here is not fatal: the DR simply stays Pending, and the
        # awaiting query already excludes DRs that carry an IAR.
        if delivery_id_val:
            try:
                mark_delivery_receipt_received(delivery_id_val)
            except Exception as link_err:
                print(f"[create_delivery_action] DR link error: {link_err}")
        flash(f"IAR {iar_number} received. Waiting for admin approval for stock ingestion.", "success")
    else:
        flash(f"Failed to submit IAR: {result}", "error")

    return redirect(url_for("delivery_dashboard", tab="iar"))


@app.route("/delivery/details/<int:delivery_id>")
def get_delivery_details_api(delivery_id):
    """JSON for delivery details modal (header + items)."""
    if "user_id" not in session:
        return {"error": "Unauthorized"}, 401

    header, items = get_delivery_details(delivery_id)
    if not header:
        return {"error": "IAR not found"}, 404

    # Normalize dates and decimals for JSON
    try:
        raw = header.get("iar_date", header.get("delivery_date"))
        norm = raw.strftime("%Y-%m-%d %H:%M:%S") if hasattr(raw, "strftime") else str(raw or "")
        header["iar_date"] = norm
        header["delivery_date"] = norm
    except Exception:
        header["iar_date"] = str(header.get("iar_date", header.get("delivery_date", "")))
        header["delivery_date"] = header["iar_date"]
    try:
        header["is_partial"] = int(header.get("is_partial", 0))
    except Exception:
        header["is_partial"] = 0

    for it in items:
        try: it["price"] = float(it.get("price") or 0)
        except Exception: it["price"] = 0.0
        try: it["total_price"] = float(it.get("total_price") or 0)
        except Exception: it["total_price"] = 0.0
        try: it["ordered_quantity"] = int(it.get("ordered_quantity") or 0)
        except Exception: it["ordered_quantity"] = 0
        try: it["received_quantity"] = int(it.get("received_quantity") or 0)
        except Exception: it["received_quantity"] = 0
        try: it["delivered_qty"] = int(it.get("delivered_qty") or 0)
        except Exception: it["delivered_qty"] = it["received_quantity"]
        it["refusal_reason"] = str(it.get("refusal_reason") or "")

    return {"header": header, "items": items}


@app.route("/delivery/approve/<int:delivery_id>", methods=["POST"])
def approve_delivery_action(delivery_id):
    """
    Step 2: Admin-only verification & stock ingestion (Study Guide - FIXED).
    - Guard: Only Pending can be approved; double-click/refresh blocked via crud_delivery
      check (status != Pending, approved_by not null, stock_movements exists).
    - Exact Qty: Credits ONLY received_quantity per delivery_items to products.current_stock
      (not ordered qty). Prevents ghost stock desync.
    """
    if session.get("role") != "Admin":
        flash("Admin permission required to approve IARs.", "error")
        return redirect(url_for("delivery_dashboard", tab="iar"))

    # Idempotency guard at route level (extra safety before DB call)
    # If IAR already Received, flash and do not call crud again
    try:
        from core.db import get_db_connection as _conn_check
        _c = _conn_check()
        _cur = _c.cursor(dictionary=True)
        _cur.execute("SELECT status, approved_by FROM iar WHERE iar_id=%s", (delivery_id,))
        _row = _cur.fetchone()
        _cur.close()
        _c.close()
        if _row and _row['status'] != 'Pending':
            flash(f"Approve blocked: IAR already '{_row['status']}' — possible double-click. Stock was already injected once.", "error")
            return redirect(url_for("delivery_dashboard", tab="iar"))
        if _row and _row.get('approved_by') is not None:
            flash("Approve blocked: IAR already has approver — stock already injected.", "error")
            return redirect(url_for("delivery_dashboard", tab="iar"))
    except Exception:
        pass  # fallback to crud guard

    admin_id = session.get("user_id")
    success, msg = approve_delivery(delivery_id, admin_id)  # crud handles FOR UPDATE lock + stock_movements check
    if success:
        flash(msg, "success")
    else:
        # Show guard message clearly for double-click case
        if "already" in msg.lower() or "blocked" in msg.lower() or "Pending" in msg:
            flash(f"Approve blocked (idempotency guard): {msg}", "error")
        else:
            flash(f"Approve failed: {msg}", "error")
    return redirect(url_for("delivery_dashboard", tab="iar"))


# --- ACTION ROUTE: Delete IAR (Admin Only + own-password gate, Pending only) ---
@app.route("/delivery/delete/<int:delivery_id>", methods=["POST"])
def delete_delivery_action(delivery_id):
    """Delete a Pending IAR after the own-password check."""
    if session.get("role") != "Admin":
        flash("Admin permission required.", "error")
        return redirect(url_for("delivery_dashboard", tab="iar"))
    if not verify_user_password(session.get("user_id"), request.form.get("admin_password", "")):
        flash("Wrong admin password — nothing was deleted.", "error")
        return redirect(url_for("delivery_dashboard", tab="iar"))
    ok, code, info = delete_delivery(delivery_id)
    if ok:
        flash(info, "success")
    elif code == "has_children":
        flash("Action Denied: %s is already linked to %s records." % (info["label"], info["scope"]), "error")
    else:
        flash(info if isinstance(info, str) else "Delete failed.", "error")
    return redirect(url_for("delivery_dashboard", tab="iar"))


# ============================================================
# DELIVERY RECEIPT (DR) — supply office hand-over, first tab
# ------------------------------------------------------------
# Routes for the Deliveries tab on /delivery. The DR sits between a
# dual-approved PR and its IAR; it moves no stock. Only the IAR approval
# credits inventory. See crud_delivery_receipt.py for the rules.
# ============================================================

@app.route("/delivery-receipt/create", methods=["POST"])
def create_delivery_receipt_action():
    """Record a supply-office hand-over (status Pending, no stock change)."""
    if "user_id" not in session:
        flash("Please log in to record a delivery.", "error")
        return redirect(url_for("login"))

    pr_id = (request.form.get("pr_id", "") or "").strip()
    delivery_number = (request.form.get("delivery_number", "") or "").strip()
    delivery_date = (request.form.get("delivery_date", "") or "").strip()
    supplier_name = (request.form.get("supplier_name", "") or "").strip()
    po_number = (request.form.get("po_number", "") or "").strip()
    po_date = (request.form.get("po_date", "") or "").strip()
    received_by = (request.form.get("received_by", "") or "").strip()
    remarks = (request.form.get("remarks", "") or "").strip()

    if not all([pr_id, delivery_number, delivery_date, supplier_name]):
        flash("Purchase Request, Delivery Number, Delivery Date and Supplier Name are required.", "error")
        return redirect(url_for("delivery_dashboard", tab="dr"))
    if len(delivery_date) >= 10 and delivery_date[:10] > datetime.now().strftime("%Y-%m-%d"):
        flash("Delivery Date cannot be in the future.", "error")
        return redirect(url_for("delivery_dashboard", tab="dr"))
    if po_date and len(po_date) >= 10 and po_date[:10] > datetime.now().strftime("%Y-%m-%d"):
        flash("P.O. Date cannot be in the future.", "error")
        return redirect(url_for("delivery_dashboard", tab="dr"))
    try:
        pr_id_int = int(pr_id)
    except Exception:
        flash("Invalid Purchase Request selected.", "error")
        return redirect(url_for("delivery_dashboard", tab="dr"))

    product_ids = request.form.getlist("product_id[]")
    quantities = request.form.getlist("quantity[]")
    unit_prices = request.form.getlist("unit_price[]")
    if not product_ids:
        flash("No items. Pick a Purchase Request and enter the delivered quantities.", "error")
        return redirect(url_for("delivery_dashboard", tab="dr"))
    # The arrays are paired by POSITION. A shorter quantity list would shift
    # every row onto the wrong product (a disabled input drops out of the
    # POST), so a mismatch is refused instead of silently mis-paired.
    if len(quantities) != len(product_ids) or len(unit_prices) != len(product_ids):
        flash("The item rows could not be read. Reload the page and try again.", "error")
        return redirect(url_for("delivery_dashboard", tab="dr"))

    items = []
    for i, pid_raw in enumerate(product_ids):
        try:
            pid = int(pid_raw.strip()) if pid_raw else None
            if pid is None:
                continue
            qty_raw = quantities[i].strip() if i < len(quantities) and quantities[i] is not None else ""
            qty = int(qty_raw) if qty_raw != "" else 0
            if qty < 0:
                raise ValueError
            price_raw = unit_prices[i].strip() if i < len(unit_prices) and unit_prices[i] is not None else ""
            price_val = None
            if price_raw != "":
                price_val = float(price_raw)
                if price_val < 0:
                    raise ValueError
            if qty > 0:
                items.append({"product_id": pid, "quantity": qty, "unit_price": price_val})
        except (ValueError, IndexError, AttributeError):
            flash(f"Invalid quantity or unit price for item row {i+1}.", "error")
            return redirect(url_for("delivery_dashboard", tab="dr"))
    if not items:
        flash("Enter a delivered quantity greater than 0 for at least one item.", "error")
        return redirect(url_for("delivery_dashboard", tab="dr"))

    success, result = create_delivery_receipt(
        pr_id=pr_id_int,
        user_id=session.get("user_id"),
        delivery_number=delivery_number,
        delivery_date=delivery_date,
        items=items,
        supplier_name=supplier_name,
        po_number=po_number or None,
        po_date=po_date or None,
        received_by=received_by or None,
        remarks=remarks or None,
    )
    if success:
        flash(f"Delivery {delivery_number} recorded. Accept it on the Acceptance (IAR) tab.", "success")
        return redirect(url_for("delivery_dashboard", tab="dr"))
    flash(f"Failed to record delivery: {result}", "error")
    return redirect(url_for("delivery_dashboard", tab="dr"))


@app.route("/delivery-receipt/update", methods=["POST"])
def update_delivery_receipt_action():
    """Correct a Pending delivery — header + line quantities, no password.

    The PR link and the Delivery Number are locked by the data layer; only a
    Pending DR with no IAR behind it can be edited.
    """
    if "user_id" not in session:
        flash("Please log in to edit a delivery.", "error")
        return redirect(url_for("login"))

    try:
        delivery_id = int((request.form.get("delivery_id", "") or "").strip())
    except Exception:
        flash("Invalid delivery selected.", "error")
        return redirect(url_for("delivery_dashboard", tab="dr"))

    delivery_date = (request.form.get("delivery_date", "") or "").strip()
    supplier_name = (request.form.get("supplier_name", "") or "").strip()
    po_number = (request.form.get("po_number", "") or "").strip()
    po_date = (request.form.get("po_date", "") or "").strip()
    received_by = (request.form.get("received_by", "") or "").strip()
    remarks = (request.form.get("remarks", "") or "").strip()

    if not all([delivery_date, supplier_name]):
        flash("Delivery Date and Supplier Name are required.", "error")
        return redirect(url_for("delivery_dashboard", tab="dr"))
    if len(delivery_date) >= 10 and delivery_date[:10] > datetime.now().strftime("%Y-%m-%d"):
        flash("Delivery Date cannot be in the future.", "error")
        return redirect(url_for("delivery_dashboard", tab="dr"))
    if po_date and len(po_date) >= 10 and po_date[:10] > datetime.now().strftime("%Y-%m-%d"):
        flash("P.O. Date cannot be in the future.", "error")
        return redirect(url_for("delivery_dashboard", tab="dr"))

    product_ids = request.form.getlist("product_id[]")
    quantities = request.form.getlist("quantity[]")
    unit_prices = request.form.getlist("unit_price[]")
    if not product_ids:
        flash("No items on the delivery — nothing to save.", "error")
        return redirect(url_for("delivery_dashboard", tab="dr"))
    if len(quantities) != len(product_ids) or len(unit_prices) != len(product_ids):
        flash("The item rows could not be read. Reload the page and try again.", "error")
        return redirect(url_for("delivery_dashboard", tab="dr"))

    items = []
    for i, pid_raw in enumerate(product_ids):
        try:
            pid = int(pid_raw.strip()) if pid_raw else None
            if pid is None:
                continue
            qty_raw = quantities[i].strip() if i < len(quantities) and quantities[i] is not None else ""
            qty = int(qty_raw) if qty_raw != "" else 0
            if qty < 0:
                raise ValueError
            price_raw = unit_prices[i].strip() if i < len(unit_prices) and unit_prices[i] is not None else ""
            price_val = None
            if price_raw != "":
                price_val = float(price_raw)
                if price_val < 0:
                    raise ValueError
            if qty > 0:
                items.append({"product_id": pid, "quantity": qty, "unit_price": price_val})
        except (ValueError, IndexError, AttributeError):
            flash(f"Invalid quantity or unit price for item row {i+1}.", "error")
            return redirect(url_for("delivery_dashboard", tab="dr"))
    if not items:
        flash("Enter a delivered quantity greater than 0 for at least one item.", "error")
        return redirect(url_for("delivery_dashboard", tab="dr"))

    success, result = update_delivery_receipt(
        delivery_id=delivery_id,
        delivery_date=delivery_date,
        items=items,
        supplier_name=supplier_name,
        po_number=po_number or None,
        po_date=po_date or None,
        received_by=received_by or None,
        remarks=remarks or None,
    )
    if success:
        flash(f"Delivery {result} updated.", "success")
        return redirect(url_for("delivery_dashboard", tab="dr"))
    flash(f"Failed to update delivery: {result}", "error")
    return redirect(url_for("delivery_dashboard", tab="dr"))


@app.route("/delivery-receipt/details/<int:delivery_id>")
def get_delivery_receipt_details_api(delivery_id):
    """JSON for the DR view modal and the IAR prefill."""
    if "user_id" not in session:
        return {"error": "Unauthorized"}, 401
    data = get_delivery_receipt_details(delivery_id)
    if not data:
        return {"error": "Delivery not found"}, 404
    header, items = data.get("header") or {}, data.get("items") or []
    for key in ("delivery_date", "po_date", "created_at"):
        raw = header.get(key)
        if hasattr(raw, "strftime"):
            header[key] = raw.strftime("%Y-%m-%d")
        elif raw is not None:
            header[key] = str(raw)[:10]
    for it in items:
        try: it["price"] = float(it.get("price") or 0)
        except Exception: it["price"] = 0.0
        try: it["quantity"] = int(it.get("quantity") or 0)
        except Exception: it["quantity"] = 0
        try: it["total_price"] = float(it.get("total_price") or 0)
        except Exception: it["total_price"] = 0.0
    return {"header": header, "items": items}


@app.route("/delivery-receipt/remaining/<int:pr_id>")
def get_delivery_receipt_remaining_api(pr_id):
    """Per-line ordered / delivered / remaining for the DR form.

    `?exclude_dr=<id>` drops that delivery from the delivered sum — the EDIT
    form uses it so a row's own quantity comes back as head-room.
    """
    if "user_id" not in session:
        return {"error": "Unauthorized"}, 401
    exclude_raw = (request.args.get("exclude_dr", "") or "").strip()
    exclude_id = int(exclude_raw) if exclude_raw.isdigit() else None
    return {"items": get_dr_remaining(pr_id, exclude_delivery_id=exclude_id)}


@app.route("/delivery-receipt/delete/<int:delivery_id>", methods=["POST"])
def delete_delivery_receipt_action(delivery_id):
    """Delete a Pending/Cancelled DR after the own-password check (Admin only)."""
    if session.get("role") != "Admin":
        flash("Admin permission required.", "error")
        return redirect(url_for("delivery_dashboard", tab="dr"))
    if not verify_user_password(session.get("user_id"), request.form.get("admin_password", "")):
        flash("Wrong admin password — nothing was deleted.", "error")
        return redirect(url_for("delivery_dashboard", tab="dr"))
    ok, info = delete_delivery_receipt(delivery_id)
    if ok:
        flash(info, "success")
    else:
        flash(info if isinstance(info, str) else "Delete failed.", "error")
    return redirect(url_for("delivery_dashboard", tab="dr"))


# --- LIVE SEARCH for Approved PRs in Receive modal (PR-direct) ---
@app.route("/delivery/search_pos")
@app.route("/delivery/search_prs")
def search_pos_api():
    """Live search for dual-approved PRs in the Receive modal."""
    if "user_id" not in session:
        return {"error": "Unauthorized"}, 401
    q = request.args.get("q", "").strip()
    user_role = session.get("role")
    scope = None  # all roles see same Approved PRs
    rows = search_deliverable_prs(search_query=q, user_id=scope)
    # Minimal payload (keeps legacy po_* keys for old templates + new pr_* keys)
    out = []
    for r in rows:
        out.append({
            "pr_id": r["pr_id"],
            "po_id": r["pr_id"],
            "pr_number": r["pr_number"],
            "po_number": r["pr_number"],
            "supplier_name": "",
            "status": r["status"],
            "total_amount": float(r.get("total_amount") or 0)
        })
    return {"results": out}


# ============================================================
# INVENTORY MODULE — Live Ledger (inventory table via Products)
# Split into two separate routes as per spec
# ============================================================
# CHANGE HERE: the flow filter vocabulary shared by the two inventory routes,
# the print route and the filter panel's Flow select.
_INVENTORY_FLOWS = {
    "delivered": "Delivered items only",
    "withdrawn": "Withdrawn items only",
    "returned": "Returned items only",
}

def _inventory_flow(raw_flow, legacy_returned=""):
    """Resolve `?flow=` to an allowlisted key ("" means no flow filter).

    `returned=1` is the spelling shipped earlier on 2026-11-14 and still
    works; anything unknown degrades to no filter instead of reaching SQL.
    """
    flow = (raw_flow or "").strip().lower()
    if flow in _INVENTORY_FLOWS:
        return flow
    if (legacy_returned or "").strip() in ("1", "true", "yes"):
        return "returned"
    return ""

def _inventory_context(search, category_filter, stock_filter, flow_filter=""):
    """Shared logic for both Admin and Staff inventory dashboards.

    `summary` stays team-wide (its cards are counters, not a filtered list);
    `items` is the current page slice. The Delivered/Withdrawn/Returned
    columns come from stock_movements, so include_flow is always on here
    (the dashboards' own snapshot calls leave it off).

    received_only is what makes this a LEDGER: both the table and its KPI
    cards count only products that entered through an accepted IAR, so a
    catalog entry is invisible here until its first delivery is approved.
    """
    try:
        summary = get_inventory_summary(received_only=True)
        items = get_inventory_items(search_query=search, category_filter=category_filter,
                                    stock_status=stock_filter, include_flow=True,
                                    flow_filter=flow_filter or "all",
                                    received_only=True)
        categories = get_inventory_categories()
        items, pager = paginate(items)
        return summary, items, categories, pager
    except Exception as err:
        print(f"[inventory_dashboard] DB error: {err}")
        return {"total_unique":0,"total_asset_value":0,"low_stock_count":0,"out_of_stock_count":0}, [], [], None

@app.route("/admin/inventory")
def admin_inventory_dashboard():
    """Render the Admin inventory ledger."""
    if "user_id" not in session:
        flash("Please log in to access Inventory.", "error")
        return redirect(url_for("login"))
    if session.get("role") != "Admin":
        flash("Admin access required.", "error")
        return redirect(url_for("login"))
    search = request.args.get("search", "").strip()
    category_filter = request.args.get("category", "All")
    stock_filter = request.args.get("stock_status", "All")
    flow_filter = _inventory_flow(request.args.get("flow"), request.args.get("returned", ""))
    summary, items, categories, pager = _inventory_context(search, category_filter, stock_filter, flow_filter)
    return safe_render_template(
        "Admin Dashboards/admin_inventory_dashboard.html",
        user=session,
        summary=summary,
        items=items,
        categories=categories,
        search=search,
        category_filter=category_filter,
        stock_filter=stock_filter,
        flow_filter=flow_filter,
        flow_label=_INVENTORY_FLOWS.get(flow_filter, ""),
        pager=pager,
        active_filter_count=(1 if category_filter != "All" else 0) + (1 if stock_filter != "All" else 0) + (1 if flow_filter else 0)
    )

@app.route("/inventory")
@app.route("/staff/inventory")
def staff_inventory_dashboard():
    """Render the same ledger on the Staff shell."""
    if "user_id" not in session:
        flash("Please log in to access Inventory.", "error")
        return redirect(url_for("login"))
    if session.get("role") not in ("Staff", "Admin"):
        flash("Staff access required.", "error")
        return redirect(url_for("login"))
    search = request.args.get("search", "").strip()
    category_filter = request.args.get("category", "All")
    stock_filter = request.args.get("stock_status", "All")
    flow_filter = _inventory_flow(request.args.get("flow"), request.args.get("returned", ""))
    summary, items, categories, pager = _inventory_context(search, category_filter, stock_filter, flow_filter)
    # Staff and Admin can both view staff template via /inventory, but admin_inventory has dedicated route
    # If Admin hits /inventory, show staff view for consistency; admin should use /admin/inventory
    return safe_render_template(
        "Staff Dashboards/staff_inventory_dashboard.html",
        user=session,
        summary=summary,
        items=items,
        categories=categories,
        search=search,
        category_filter=category_filter,
        stock_filter=stock_filter,
        flow_filter=flow_filter,
        flow_label=_INVENTORY_FLOWS.get(flow_filter, ""),
        pager=pager,
        active_filter_count=(1 if category_filter != "All" else 0) + (1 if stock_filter != "All" else 0) + (1 if flow_filter else 0)
    )

# --- PRINT ROUTE: Inventory List of Items (filter-aware live ledger) ---
@app.route("/inventory/print")
def inventory_print_view():
    """Server-rendered inventory sheet (Admin + Staff).

    Respects the dashboard's live filters (search/category/stock_status/flow) —
    what you see is what prints. Uses get_inventory_items(); no new query.
    """
    if "user_id" not in session:
        flash("Please log in to print Inventory.", "error")
        return redirect(url_for("login"))
    if session.get("role") not in ("Staff", "Admin"):
        flash("Staff access required.", "error")
        return redirect(url_for("login"))
    search = (request.args.get("search", "") or "").strip()
    category_filter = (request.args.get("category", "") or "").strip() or "All"
    stock_filter = (request.args.get("stock_status", "") or "").strip() or "All"
    flow_filter = _inventory_flow(request.args.get("flow"), request.args.get("returned", ""))
    try:
        items = get_inventory_items(
            search_query=search,
            category_filter=category_filter,
            stock_status=stock_filter,
            include_flow=True,
            flow_filter=flow_filter or "all",
            received_only=True,
        ) or []
    except Exception as err:
        print(f"[inventory_print_view] DB error: {err}")
        items = []
    bits = []
    if search:
        bits.append(f"Search: {search}")
    if category_filter != "All":
        bits.append(f"Category: {category_filter}")
    if stock_filter != "All":
        bits.append(f"Status: {stock_filter}")
    if flow_filter:
        bits.append(_INVENTORY_FLOWS[flow_filter])
    return render_template(
        "inventory_print.html",
        items=items,
        as_of=datetime.now().strftime("%B %d, %Y | %I:%M %p").lstrip("0"),
        active_filters=" • ".join(bits),
    )


@app.route("/inventory/product-history/<int:product_id>")
def inventory_product_history(product_id):
    """JSON feed for the Product History windows on both inventory sheets.

    The rows are the SIGNED ledger entries behind that product's Delivered /
    Withdrawn / Returned columns, so a tab always adds up to the number that
    opened the window. Each row carries its Reports dossier URL — the window
    opens that in a NEW tab so inventory and the window stay in place.
    """
    if "user_id" not in session:
        return jsonify({"ok": False, "error": "Session expired — log in again."}), 401
    if session.get("role") not in ("Staff", "Admin"):
        return jsonify({"ok": False, "error": "Staff access required."}), 403
    history = get_product_history(product_id)
    if not history:
        return jsonify({"ok": False, "error": "Product not found."}), 404
    tabs = {}
    for key, kind in (("delivered", "iar"), ("withdrawn", "withdraw"), ("returned", "return")):
        rows = history.get(key) or []
        for row in rows:
            row["kind"] = kind
            row["url"] = url_for("reports_record", kind=kind, id=row.get("doc_id"))
        tabs[key] = {"rows": rows, "count": len(rows),
                     "total": history["totals"].get(key, 0)}
    return jsonify({"ok": True, "product": history["product"], "tabs": tabs})


@app.route("/inventory/stock-movements")
def inventory_stock_movements():
    """Fragment for the Inventory Ledger's Stock Movement modal.

    Deliberately SEPARATE from /reports/stock-movement: that register is a
    period-filtered report, while this is the ledger's own unfiltered history.
    It returns JSON with rendered HTML so the dashboard never reloads.
    """
    if "user_id" not in session:
        return jsonify({"ok": False, "error": "Session expired — log in again."}), 401
    if session.get("role") not in ("Staff", "Admin"):
        return jsonify({"ok": False, "error": "Staff access required."}), 403
    rows = get_stock_movement_rows() or []
    total_in = sum(int(r.get("qty_in") or 0) for r in rows)
    total_out = sum(int(r.get("qty_out") or 0) for r in rows)
    html = render_template(
        "_inventory_stock_movements_body.html",
        rows=rows,
        total_in=total_in,
        total_out=total_out,
    )
    return jsonify({"ok": True, "html": html, "count": len(rows)})


# Backward compatibility: old generic endpoint that staff templates previously used
@app.route("/inventory_legacy")
def inventory_dashboard():
    """Old inventory URL - redirects to the role's ledger."""
    # Redirect based on role to correct dashboard
    if session.get("role") == "Admin":
        return redirect(url_for("admin_inventory_dashboard"))
    return redirect(url_for("staff_inventory_dashboard"))

# ============================================================
# WITHDRAWAL & REQUISITION MODULE (RIS) — Separate Admin/Staff
# ============================================================
def _withdraw_kpi():
    """Information totals for the Withdraw KPI row (shared workspace)."""
    kpi = {"total": 0, "pending": 0, "approved": 0, "rejected": 0}
    try:
        _kconn = get_db_connection()
        _kcur = _kconn.cursor(dictionary=True)
        _kcur.execute("""
            SELECT COUNT(*) AS total,
                   SUM(status = 'Pending') AS pending,
                   SUM(status = 'Approved') AS approved,
                   SUM(status = 'Rejected') AS rejected
            FROM `withdraw`
        """)
        _krow = _kcur.fetchone() or {}
        try:
            kpi["total"] = int(_krow.get("total") or 0)
            kpi["pending"] = int(_krow.get("pending") or 0)
            kpi["approved"] = int(_krow.get("approved") or 0)
            kpi["rejected"] = int(_krow.get("rejected") or 0)
        except (TypeError, ValueError):
            pass
        _kcur.close()
        _kconn.close()
    except Exception as err:
        print(f"[withdraw_dashboard] KPI error: {err}")
    return kpi


@app.route("/admin/withdraw")
def admin_withdraw_dashboard():
    """Render the Admin withdrawal (RIS) list."""
    if "user_id" not in session:
        flash("Please log in to access Withdrawals.", "error")
        return redirect(url_for("login"))
    if session.get("role") != "Admin":
        flash("Admin access required.", "error")
        return redirect(url_for("login"))
    search = request.args.get("search", "").strip()
    status_filter = request.args.get("status_filter", "All")
    try:
        withdrawals = get_all_withdrawals(search_query=search, status_filter=status_filter, user_id=None)
        available = get_withdraw_products()
    except Exception as err:
        print(f"[admin_withdraw_dashboard] {err}")
        flash("Database error loading Withdrawals.", "error")
        withdrawals=[]; available=[]
    withdrawals, pager = paginate(withdrawals)
    try:
        existing_departments = get_distinct_departments()
        existing_purposes = get_distinct_purposes()
        existing_receivedby = get_distinct_received_by()
    except Exception as err:
        print(f"[admin_withdraw_dashboard] suggest error: {err}")
        existing_departments = []; existing_purposes = []; existing_receivedby = []
    return safe_render_template(
        "Admin Dashboards/admin_withdraw_dashboard.html",
        user=session,
        withdrawals=withdrawals,
        available_products=available,
        search=search,
        status_filter=status_filter,
        wd_kpi=_withdraw_kpi(),
        existing_departments=existing_departments,
        existing_purposes=existing_purposes,
        existing_receivedby=existing_receivedby,
        pager=pager,
        active_filter_count=(1 if status_filter != "All" else 0)
    )

@app.route("/withdraw")
@app.route("/staff/withdraw")
def staff_withdraw_dashboard():
    """Render the same withdrawal list on the Staff shell."""
    if "user_id" not in session:
        flash("Please log in to access Withdrawals.", "error")
        return redirect(url_for("login"))
    search = request.args.get("search", "").strip()
    status_filter = request.args.get("status_filter", "All")
    # Staff sees all withdrawals (shared ledger) — no user filter to avoid confusion
    try:
        withdrawals = get_all_withdrawals(search_query=search, status_filter=status_filter, user_id=None)
        available = get_withdraw_products()
    except Exception as err:
        print(f"[staff_withdraw_dashboard] {err}")
        flash("Database error loading Withdrawals.", "error")
        withdrawals=[]; available=[]
    withdrawals, pager = paginate(withdrawals)
    try:
        existing_departments = get_distinct_departments()
        existing_purposes = get_distinct_purposes()
        existing_receivedby = get_distinct_received_by()
    except Exception as err:
        print(f"[staff_withdraw_dashboard] suggest error: {err}")
        existing_departments = []; existing_purposes = []; existing_receivedby = []
    return safe_render_template(
        "Staff Dashboards/staff_withdraw_dashboard.html",
        user=session,
        withdrawals=withdrawals,
        available_products=available,
        search=search,
        status_filter=status_filter,
        wd_kpi=_withdraw_kpi(),
        existing_departments=existing_departments,
        existing_purposes=existing_purposes,
        existing_receivedby=existing_receivedby,
        pager=pager,
        active_filter_count=(1 if status_filter != "All" else 0)
    )

# --- API ROUTE: Next available withdraw number (for live display in Withdraw modal) ---
@app.route("/withdraw/get_next_number")
def get_next_withdraw_number_api():
    """Return the next RIS number for the modal."""
    if "user_id" not in session:
        return {"error": "Unauthorized"}, 401
    try:
        return {"withdraw_number": generate_withdraw_number()}
    except Exception as err:
        print(f"[get_next_withdraw_number_api] DB error: {err}")
        return {"error": str(err)}, 500

@app.route("/withdraw/create", methods=["POST"])
def create_withdrawal_action():
    """Issue the stock requested by a withdrawal slip."""
    if "user_id" not in session:
        flash("Please log in.", "error")
        return redirect(url_for("login"))
    user_id=session.get("user_id")
    ris_number=request.form.get("ris_number","").strip()
    department=request.form.get("department","").strip()
    # Per-line purpose (2026-11-14): the header input is gone, so `purpose` is
    # only a legacy fallback and `purpose[]` carries one value per item row.
    header_purpose=request.form.get("purpose","").strip()
    received_by=request.form.get("received_by","").strip()
    date_requested=request.form.get("date_requested","").strip()
    product_ids=request.form.getlist("product_id[]")
    quantities=request.form.getlist("quantity[]")
    purposes=request.form.getlist("purpose[]")
    if not ris_number or not department:
        flash("RIS Number and Department are required.", "error")
        return _back(url_for("staff_withdraw_dashboard" if session.get("role")=="Staff" else "admin_withdraw_dashboard"))
    if not product_ids:
        flash("Add at least one item.", "error")
        return _back(url_for("staff_withdraw_dashboard" if session.get("role")=="Staff" else "admin_withdraw_dashboard"))
    items=[]
    for i, pid_raw in enumerate(product_ids):
        try:
            pid=int(pid_raw.strip()) if pid_raw else None
            if pid is None: continue
            qty_raw=quantities[i].strip() if i < len(quantities) and quantities[i] else ""
            if qty_raw=="":
                flash(f"Quantity required for item row {i+1}.", "error")
                return _back(url_for("staff_withdraw_dashboard" if session.get("role")=="Staff" else "admin_withdraw_dashboard"))
            qty=int(qty_raw)
            if qty<=0: raise ValueError
            line_purpose=purposes[i].strip() if i < len(purposes) and purposes[i] else ""
            if not line_purpose:
                flash(f"Purpose required for item row {i+1}.", "error")
                return _back(url_for("staff_withdraw_dashboard" if session.get("role")=="Staff" else "admin_withdraw_dashboard"))
            items.append({"product_id":pid,"quantity":qty,"purpose":line_purpose})
        except (ValueError, IndexError, AttributeError):
            flash(f"Invalid quantity row {i+1}.", "error")
            return _back(url_for("staff_withdraw_dashboard" if session.get("role")=="Staff" else "admin_withdraw_dashboard"))
    success, result = create_withdrawal(user_id, ris_number, department, header_purpose, received_by, date_requested, items)
    if success:
        flash(f"Withdrawal {ris_number} saved. Waiting for admin approval.", "success")
    else:
        flash(f"Failed: {result}", "error")
    # Redirect back to appropriate dashboard
    if session.get("role")=="Admin":
        return redirect(url_for("admin_withdraw_dashboard"))
    return redirect(url_for("staff_withdraw_dashboard"))

@app.route("/withdraw/update/<int:withdraw_id>", methods=["POST"])
def update_withdraw_action(withdraw_id):
    """Edit a Pending withdrawal (v1: header fields + per-line quantities)."""
    if "user_id" not in session:
        flash("Please log in.", "error")
        return redirect(url_for("login"))
    if session.get("role") not in ("Admin", "Staff"):
        flash("Staff access required.", "error")
        return redirect(url_for("login"))
    _dash = "staff_withdraw_dashboard" if session.get("role") == "Staff" else "admin_withdraw_dashboard"
    department = request.form.get("department", "").strip()
    # Per-line purpose (2026-11-14): header text is only the legacy fallback.
    header_purpose = request.form.get("purpose", "").strip()
    received_by = request.form.get("received_by", "").strip()
    date_requested = request.form.get("date_requested", "").strip()
    product_ids = request.form.getlist("product_id[]")
    quantities = request.form.getlist("quantity[]")
    purposes = request.form.getlist("purpose[]")
    if not department:
        flash("Department is required.", "error")
        return _back(url_for(_dash))
    if not product_ids:
        flash("Keep at least one item.", "error")
        return _back(url_for(_dash))
    items = []
    for i, (pid, qty) in enumerate(zip(product_ids, quantities)):
        line_purpose = purposes[i].strip() if i < len(purposes) and purposes[i] else ""
        if not line_purpose:
            flash(f"Purpose required for item row {i+1}.", "error")
            return _back(url_for(_dash))
        try:
            items.append({"product_id": int(pid), "quantity": int(qty), "purpose": line_purpose})
        except (ValueError, TypeError):
            flash("Invalid quantity row.", "error")
            return _back(url_for(_dash))
    ok, res = update_withdrawal(withdraw_id, department, header_purpose, received_by,
                                date_requested or None, items)
    if ok:
        header, _ = get_withdrawal_details(withdraw_id)
        ris = (header or {}).get("ris_number") or f"WD-{withdraw_id:03d}"
        flash(f"Withdrawal {ris} saved. Waiting for admin approval.", "success")
    else:
        flash(f"Failed to update withdrawal: {res}", "error")
    return redirect(url_for(_dash))

@app.route("/withdraw/details/<int:withdraw_id>")
def get_withdrawal_details_api(withdraw_id):
    """Return one withdrawal plus its lines as JSON."""
    if "user_id" not in session:
        return {"error":"Unauthorized"}, 401
    header, items = get_withdrawal_details(withdraw_id)
    if not header:
        return {"error":"Withdrawal not found"}, 404
    try:
        header["date_requested"]=header["date_requested"].strftime("%Y-%m-%d %H:%M:%S") if hasattr(header["date_requested"],"strftime") else str(header["date_requested"] or "")
    except Exception: header["date_requested"]=str(header.get("date_requested",""))
    try:
        header["date_issued"]=header["date_issued"].strftime("%Y-%m-%d %H:%M:%S") if header.get("date_issued") and hasattr(header["date_issued"],"strftime") else str(header.get("date_issued") or "")
    except Exception: header["date_issued"]=str(header.get("date_issued",""))
    for it in items:
        try: it["unit_price"]=float(it.get("unit_price") or 0)
        except Exception: it["unit_price"]=0.0
        try: it["total_price"]=float(it.get("total_price") or 0)
        except Exception: it["total_price"]=0.0
        try: it["quantity"]=int(it.get("quantity") or 0)
        except Exception: it["quantity"]=0
    return {"header":header,"items":items}

# --- PRINT ROUTE: Stock Issuance / Withdrawal Slip (any status, incl. Pending) ---
@app.route("/withdraw/print/<int:withdraw_id>")
def withdraw_print_view(withdraw_id):
    """Server-rendered withdrawal slip for one record (Admin + Staff).

    Mirrors the office paper: seal-text header, meta row, 6-column grid
    padded to 20 ruled rows, TOTAL RECEIVED, footer + document-code strip.
    Unit costs print the request-time average snapshot, so outflow +
    remainder always reconcile with the ledger. No status gate — Pending
    prints as the pass-to-office slip.
    """
    if "user_id" not in session:
        flash("Please log in to print Withdrawals.", "error")
        return redirect(url_for("login"))
    header, items = get_withdrawal_details(withdraw_id)
    if not header:
        flash("Withdrawal not found.", "error")
        return redirect(url_for("staff_withdraw_dashboard"
                                if session.get("role") == "Staff"
                                else "admin_withdraw_dashboard"))
    try:
        raw = header.get("date_requested")
        header["date_str"] = raw.strftime("%m/%d/%Y") if hasattr(raw, "strftime") else str(raw or "")
    except Exception:
        header["date_str"] = str(header.get("date_requested", ""))
    try:
        header["ris_short"] = short_pr(header.get("ris_number") or f"WD-{withdraw_id:03d}")
    except Exception:
        header["ris_short"] = str(header.get("ris_number") or f"WD-{withdraw_id:03d}")
    norm_items, grand = [], 0.0
    for it in items or []:
        try:
            qty = int(it.get("quantity") or 0)
        except Exception:
            qty = 0
        try:
            price = float(it.get("unit_price") or 0)
        except Exception:
            price = 0.0
        try:
            total = float(it.get("total_price") or qty * price or 0)
        except Exception:
            total = 0.0
        grand += total
        norm_items.append({
            "item_name": it.get("item_name") or "",
            "details": it.get("withdraw_details") or it.get("details") or "",
            "size": it.get("size") or "",
            "unit": it.get("unit") or "",
            "purpose": it.get("purpose") or "",
            "quantity": qty,
            "price": price,
            "total_price": total,
        })
    pad_rows = max(0, 20 - len(norm_items))
    return render_template("withdraw_print.html", header=header,
                           items=norm_items, pad_rows=pad_rows,
                           grand_total=round(grand, 2))

@app.route("/withdraw/approve/<int:withdraw_id>", methods=["POST"])
def approve_withdrawal_action(withdraw_id):
    """Approve a Pending RIS and deduct the stock."""
    if session.get("role") != "Admin":
        flash("Admin required.", "error")
        return redirect(url_for("admin_withdraw_dashboard"))
    admin_id=session.get("user_id")
    ok,msg=approve_withdrawal(withdraw_id, admin_id)
    flash(msg, "success" if ok else "error")
    return redirect(url_for("admin_withdraw_dashboard"))

@app.route("/withdraw/reject/<int:withdraw_id>", methods=["POST"])
def reject_withdrawal_action(withdraw_id):
    """Reject a Pending RIS; stock does not move."""
    if session.get("role") != "Admin":
        flash("Admin required.", "error")
        return redirect(url_for("admin_withdraw_dashboard"))
    admin_id=session.get("user_id")
    ok,msg=reject_withdrawal(withdraw_id, admin_id)
    flash(msg, "success" if ok else "error")
    return redirect(url_for("admin_withdraw_dashboard"))


# --- ACTION ROUTE: Delete Withdrawal (Admin Only + own-password gate, Pending only) ---
@app.route("/withdraw/delete/<int:withdraw_id>", methods=["POST"])
def delete_withdrawal_action(withdraw_id):
    """Delete a Pending RIS after the own-password check."""
    if session.get("role") != "Admin":
        flash("Admin required.", "error")
        return redirect(url_for("admin_withdraw_dashboard"))
    if not verify_user_password(session.get("user_id"), request.form.get("admin_password", "")):
        flash("Wrong admin password — nothing was deleted.", "error")
        return redirect(url_for("admin_withdraw_dashboard"))
    ok, code, info = delete_withdrawal(withdraw_id)
    if ok:
        flash(info, "success")
    elif code == "has_children":
        flash("Action Denied: %s is already linked to %s records." % (info["label"], info["scope"]), "error")
    else:
        flash(info if isinstance(info, str) else "Delete failed.", "error")
    return redirect(url_for("admin_withdraw_dashboard"))

# ============================================================
# RETURN MODULE — Separate Admin/Staff
# ============================================================
def _return_kpi():
    """Information totals for the Return KPI row (shared workspace)."""
    kpi = {"total": 0, "pending": 0, "approved": 0, "rejected": 0}
    try:
        _kconn = get_db_connection()
        _kcur = _kconn.cursor(dictionary=True)
        _kcur.execute("""
            SELECT COUNT(*) AS total,
                   SUM(status = 'Pending') AS pending,
                   SUM(status = 'Approved') AS approved,
                   SUM(status = 'Rejected') AS rejected
            FROM `return`
        """)
        _krow = _kcur.fetchone() or {}
        try:
            kpi["total"] = int(_krow.get("total") or 0)
            kpi["pending"] = int(_krow.get("pending") or 0)
            kpi["approved"] = int(_krow.get("approved") or 0)
            kpi["rejected"] = int(_krow.get("rejected") or 0)
        except (TypeError, ValueError):
            pass
        _kcur.close()
        _kconn.close()
    except Exception as err:
        print(f"[return_dashboard] KPI error: {err}")
    return kpi


@app.route("/admin/returns")
def admin_return_dashboard():
    """Render the Admin return-slip list."""
    if "user_id" not in session:
        flash("Please log in to access Returns.", "error")
        return redirect(url_for("login"))
    if session.get("role") != "Admin":
        flash("Admin access required.", "error")
        return redirect(url_for("login"))
    search = request.args.get("search", "").strip()
    status_filter = request.args.get("status_filter", "All")
    try:
        returns = get_all_returns(search_query=search, status_filter=status_filter, user_id=None)
        # Return connects DIRECTLY to inventory (owner rule 2026-12-08): the
        # picker lists Equipment that arrived through an IAR and still has stock.
        products = get_return_products()
    except Exception as err:
        print(f"[admin_return] {err}")
        flash("Database error loading Returns.", "error")
        returns=[]; products=[]
    returns, pager = paginate(returns)
    try:
        existing_departments = get_distinct_departments()
        existing_reasons = get_distinct_reasons()
    except Exception as err:
        print(f"[admin_return] suggest error: {err}")
        existing_departments = []; existing_reasons = []
    return safe_render_template(
        "Admin Dashboards/admin_return_dashboard.html",
        user=session,
        returns=returns,
        available_products=products,
        search=search,
        status_filter=status_filter,
        ret_kpi=_return_kpi(),
        existing_departments=existing_departments,
        existing_reasons=existing_reasons,
        pager=pager,
        active_filter_count=(1 if status_filter != "All" else 0)
    )

@app.route("/returns")
@app.route("/staff/returns")
def staff_return_dashboard():
    """Render the same return-slip list on the Staff shell."""
    if "user_id" not in session:
        flash("Please log in to access Returns.", "error")
        return redirect(url_for("login"))
    search = request.args.get("search", "").strip()
    status_filter = request.args.get("status_filter", "All")
    try:
        returns = get_all_returns(search_query=search, status_filter=status_filter, user_id=None)
        # Return connects DIRECTLY to inventory (owner rule 2026-12-08): the
        # picker lists Equipment that arrived through an IAR and still has stock.
        products = get_return_products()
    except Exception as err:
        print(f"[staff_return] {err}")
        flash("Database error loading Returns.", "error")
        returns=[]; products=[]
    returns, pager = paginate(returns)
    try:
        existing_departments = get_distinct_departments()
        existing_reasons = get_distinct_reasons()
    except Exception as err:
        print(f"[staff_return] suggest error: {err}")
        existing_departments = []; existing_reasons = []
    return safe_render_template(
        "Staff Dashboards/staff_return_dashboard.html",
        user=session,
        returns=returns,
        available_products=products,
        search=search,
        status_filter=status_filter,
        ret_kpi=_return_kpi(),
        existing_departments=existing_departments,
        existing_reasons=existing_reasons,
        pager=pager,
        active_filter_count=(1 if status_filter != "All" else 0)
    )

@app.route("/returns/create", methods=["POST"])
def create_return_action():
    """File a return slip (Equipment-only since 2026-12-08; every slip waits for Admin approval)."""
    if "user_id" not in session:
        flash("Please log in.", "error")
        return redirect(url_for("login"))
    user_id=session.get("user_id")
    return_number=request.form.get("return_number","").strip()
    department=request.form.get("department","").strip()
    date_returned=request.form.get("date_returned","").strip()
    product_ids=request.form.getlist("product_id[]")
    quantities=request.form.getlist("returned_quantity[]")
    conditions=request.form.getlist("condition_status[]")
    reasons=request.form.getlist("reason[]")
    if not all([return_number, department]):
        flash("Return Number and Department are required.", "error")
        return _back((url_for("staff_return_dashboard") if session.get("role")=="Staff" else url_for("admin_return_dashboard")))
    # Return Date guard: past/present only — future dates are rejected.
    if date_returned and len(date_returned) >= 10 and date_returned[:10] > datetime.now().strftime("%Y-%m-%d"):
        flash("Return Date cannot be in the future.", "error")
        return _back((url_for("staff_return_dashboard") if session.get("role")=="Staff" else url_for("admin_return_dashboard")))
    if not product_ids:
        flash("Add at least one item.", "error")
        return _back((url_for("staff_return_dashboard") if session.get("role")=="Staff" else url_for("admin_return_dashboard")))
    items=[]
    for i, pid_raw in enumerate(product_ids):
        try:
            pid=int(pid_raw.strip()) if pid_raw else None
            if pid is None: continue
            qty_raw=quantities[i].strip() if i < len(quantities) and quantities[i] else ""
            if qty_raw=="":
                flash(f"Returned quantity required row {i+1}.", "error")
                return _back((url_for("staff_return_dashboard") if session.get("role")=="Staff" else url_for("admin_return_dashboard")))
            qty=int(qty_raw)
            cond=conditions[i].strip() if i < len(conditions) and conditions[i] else "Serviceable"
            if cond not in ("Serviceable","Unserviceable"):
                cond="Serviceable"
            line_reason=(reasons[i] or "").strip() if i < len(reasons) else ""
            if not line_reason:
                flash(f"A reason is required for item row {i+1}.", "error")
                return _back((url_for("staff_return_dashboard") if session.get("role")=="Staff" else url_for("admin_return_dashboard")))
            items.append({"product_id":pid,"returned_quantity":qty,"condition_status":cond,"reason":line_reason})
        except (ValueError, IndexError, AttributeError):
            flash(f"Invalid row {i+1}.", "error")
            return _back((url_for("staff_return_dashboard") if session.get("role")=="Staff" else url_for("admin_return_dashboard")))
    ret = create_return(user_id, return_number, None, department, "", date_returned, items)
    success = ret[0]; result = ret[1]
    if success:
        flash(f"Return {return_number} saved. Waiting for admin approval.", "success")
    else:
        flash(f"Failed: {result}", "error")
    if session.get("role")=="Admin":
        return redirect(url_for("admin_return_dashboard"))
    return redirect(url_for("staff_return_dashboard"))

@app.route("/returns/update/<int:return_id>", methods=["POST"])
def update_return_action(return_id):
    """Edit a Pending return (header fields + per-line qty / condition / reason)."""
    if "user_id" not in session:
        flash("Please log in.", "error")
        return redirect(url_for("login"))
    if session.get("role") not in ("Admin", "Staff"):
        flash("Staff access required.", "error")
        return redirect(url_for("login"))
    _dash = "staff_return_dashboard" if session.get("role") == "Staff" else "admin_return_dashboard"
    department = request.form.get("department", "").strip()
    date_returned = request.form.get("date_returned", "").strip()
    product_ids = request.form.getlist("product_id[]")
    quantities = request.form.getlist("returned_quantity[]")
    conditions = request.form.getlist("condition_status[]")
    reasons = request.form.getlist("reason[]")
    if not department:
        flash("Department is required.", "error")
        return _back(url_for(_dash))
    if not product_ids:
        flash("Keep at least one item.", "error")
        return _back(url_for(_dash))
    items = []
    for i, pid in enumerate(product_ids):
        try:
            qty = int(quantities[i])
        except (ValueError, TypeError, IndexError):
            flash(f"Invalid quantity row {i+1}.", "error")
            return _back(url_for(_dash))
        try:
            cond = (conditions[i] if i < len(conditions) else "Serviceable").strip() or "Serviceable"
        except (IndexError, AttributeError):
            cond = "Serviceable"
        try:
            line_reason = (reasons[i] or "").strip() if i < len(reasons) else ""
        except (IndexError, AttributeError):
            line_reason = ""
        if not line_reason:
            flash(f"A reason is required for item row {i+1}.", "error")
            return _back(url_for(_dash))
        try:
            items.append({"product_id": int(pid), "returned_quantity": qty,
                          "condition_status": cond, "reason": line_reason})
        except (ValueError, TypeError):
            flash(f"Invalid item row {i+1}.", "error")
            return _back(url_for(_dash))
    ret = update_return(return_id, department, "", date_returned or None, items,
                        user_id=session.get("user_id"))
    if ret[0]:
        header, _ = get_return_details(return_id)
        rnum = (header or {}).get("return_number") or f"RET-{return_id:03d}"
        flash(f"Return {rnum} saved. Waiting for admin approval.", "success")
    else:
        flash(f"Failed to update return: {ret[1]}", "error")
    return redirect(url_for(_dash))

# --- API ROUTE: Next available return number (for live display in Return modal) ---
@app.route("/returns/get_next_number")
def get_next_return_number_api():
    """Return the next return number for the modal."""
    if "user_id" not in session:
        return {"error": "Unauthorized"}, 401
    try:
        return {"return_number": generate_return_number()}
    except Exception as err:
        print(f"[get_next_return_number_api] DB error: {err}")
        return {"error": str(err)}, 500

@app.route("/returns/details/<int:return_id>")
def get_return_details_api(return_id):
    """Return one return slip plus its lines as JSON."""
    if "user_id" not in session:
        return {"error":"Unauthorized"}, 401
    header, items = get_return_details(return_id)
    if not header:
        return {"error":"Return not found"}, 404
    try:
        header["date_returned"]=header["date_returned"].strftime("%Y-%m-%d %H:%M:%S") if hasattr(header["date_returned"],"strftime") else str(header["date_returned"] or "")
    except Exception: header["date_returned"]=str(header.get("date_returned",""))
    for it in items:
        try: it["unit_price"]=float(it.get("unit_price") or 0)
        except Exception: it["unit_price"]=0.0
        try: it["total_price"]=float(it.get("total_price") or 0)
        except Exception: it["total_price"]=0.0
        try: it["returned_quantity"]=int(it.get("returned_quantity") or it.get("quantity") or 0)
        except Exception: it["returned_quantity"]=0
    return {"header":header,"items":items}

@app.route("/returns/approve/<int:return_id>", methods=["POST"])
def approve_return_action(return_id):
    """Approve a return: every line deducts inventory (the equipment leaves the supply office)."""
    if session.get("role") != "Admin":
        flash("Admin required.", "error")
        return redirect(url_for("admin_return_dashboard"))
    admin_id=session.get("user_id")
    ok,msg=approve_return(return_id, admin_id)
    flash(msg, "success" if ok else "error")
    return redirect(url_for("admin_return_dashboard"))

@app.route("/returns/reject/<int:return_id>", methods=["POST"])
def reject_return_action(return_id):
    """Reject a Pending return; stock does not move."""
    if session.get("role") != "Admin":
        flash("Admin required.", "error")
        return redirect(url_for("admin_return_dashboard"))
    admin_id=session.get("user_id")
    ok,msg=reject_return(return_id, admin_id)
    flash(msg, "success" if ok else "error")
    return redirect(url_for("admin_return_dashboard"))


# --- ACTION ROUTE: Delete Return (Admin Only + own-password gate, Pending only) ---
@app.route("/returns/delete/<int:return_id>", methods=["POST"])
def delete_return_action(return_id):
    """Delete a Pending return after the own-password check."""
    if session.get("role") != "Admin":
        flash("Admin required.", "error")
        return redirect(url_for("admin_return_dashboard"))
    if not verify_user_password(session.get("user_id"), request.form.get("admin_password", "")):
        flash("Wrong admin password — nothing was deleted.", "error")
        return redirect(url_for("admin_return_dashboard"))
    ok, code, info = delete_return(return_id)
    if ok:
        flash(info, "success")
    else:
        flash(info if isinstance(info, str) else "Delete failed.", "error")
    return redirect(url_for("admin_return_dashboard"))

# --- PRINT ROUTE: Return Slip (any status, incl. Pending) ---
@app.route("/returns/print/<int:return_id>")
def return_print_view(return_id):
    """Server-rendered Return Slip for one record (Admin + Staff).

    IAR-sheet skeleton with our own Return identity (no office form
    exists): college header, Return No./Date/Department, 7-column grid
    padded to 20 ruled rows, TOTAL RETURNED, and each line's reason under
    its description. Costs print the stored snapshots. No status gate.
    """
    if "user_id" not in session:
        flash("Please log in to print Returns.", "error")
        return redirect(url_for("login"))
    header, items = get_return_details(return_id)
    if not header:
        flash("Return not found.", "error")
        return redirect(url_for("staff_return_dashboard"
                                if session.get("role") == "Staff"
                                else "admin_return_dashboard"))
    try:
        raw = header.get("date_returned")
        header["date_str"] = raw.strftime("%m/%d/%Y") if hasattr(raw, "strftime") else str(raw or "")
    except Exception:
        header["date_str"] = str(header.get("date_returned", ""))
    header["requester"] = f"{header.get('Firstname') or ''} {header.get('Lastname') or ''}".strip()
    norm_items, grand = [], 0.0
    for it in items or []:
        try:
            qty = int(it.get("returned_quantity") or it.get("quantity") or 0)
        except Exception:
            qty = 0
        try:
            price = float(it.get("unit_price") or 0)
        except Exception:
            price = 0.0
        try:
            total = float(it.get("total_price") or qty * price or 0)
        except Exception:
            total = 0.0
        cond = it.get("condition_status") or ""
        grand += total
        norm_items.append({
            "item_name": it.get("item_name") or "",
            "details": it.get("return_details") or it.get("details") or "",
            "size": it.get("size") or "",
            "unit": it.get("unit") or "",
            "returned_quantity": qty,
            "condition_status": cond,
            "reason": it.get("reason") or "",
            "price": price,
            "total_price": total,
        })
    # Every approved return deducts stock (2026-12-09): the equipment leaves the
    # supply office whether it came back Serviceable or Unserviceable.
    slip_note = ("Note: approving this slip removes the returned equipment from "
                 "inventory.")
    pad_rows = max(0, 20 - len(norm_items))
    return render_template("return_print.html", header=header,
                           items=norm_items, pad_rows=pad_rows,
                           grand_total=round(grand, 2),
                           slip_note=slip_note)


# --- SETTINGS ROUTES ---
# Keys the System Settings card is allowed to write. The old handler persisted
# EVERY posted field into admin_settings, so any extra input on the page (the
# profile form included) would have silently become a setting. Allowlist only.
# CHANGE HERE: the ONLY settings the System Settings card may save. Adding a
# key here makes that field writable; removing one makes it read-only. The
# matching input must also exist in Templates/admin_settings.html.
_SETTINGS_WRITABLE_KEYS = (
    "default_reorder_level",
    "cat_reorder_consumables",
    "cat_reorder_tools",
    "cat_reorder_equipment",
    "auto_approve_unserviceable",
)


def _settings_home():
    """Where a settings action lands for THIS role.

    Each role has its own Sheets page: Admin renders the two-card System and
    Profile Settings sheet, Staff renders the profile-only equivalent. The
    write endpoints themselves stay role-agnostic because a user always owns
    their own profile.
    """
    if session.get("role") == "Admin":
        return url_for("admin_settings")
    return url_for("staff_settings")


def _avatar_dir():
    """Return the avatar folder path, creating it on first use."""
    path = os.path.join(app.static_folder, AVATAR_SUBDIR)
    os.makedirs(path, exist_ok=True)
    return path


def _delete_avatar_file(filename):
    """Remove one stored avatar. Basename-only, so a crafted name can never
    escape the avatars folder."""
    name = os.path.basename(str(filename or "").strip())
    if not name:
        return
    target = os.path.join(_avatar_dir(), name)
    try:
        if os.path.isfile(target):
            os.remove(target)
    except Exception as err:
        print(f"[_delete_avatar_file] {err}")


def _store_avatar(file_storage, user_id):
    """Validate, square-crop and store an uploaded avatar.

    Returns (filename, None) on success or (None, message) on any rejection.
    The file is re-encoded through Pillow, so a renamed script or an oversized
    image can never land on disk: only a clean 256x256 JPEG is written.
    """
    from PIL import Image

    raw_name = (file_storage.filename or "").strip()
    if not raw_name:
        return None, "Choose an image first."
    ext = os.path.splitext(raw_name)[1].lower()
    if ext not in AVATAR_EXTS:
        return None, "Unsupported file type. Use a PNG, JPG or WEBP image."

    blob = file_storage.read()
    if not blob:
        return None, "That file is empty."
    if len(blob) > AVATAR_MAX_BYTES:
        return None, "Image is too large. Please keep it under 10 MB."

    try:
        probe = Image.open(io.BytesIO(blob))
        if probe.width * probe.height > AVATAR_MAX_PIXELS:
            return None, "That image's dimensions are too large. Please use a smaller image."
        probe.verify()
        # verify() leaves the stream unusable, so reopen from the bytes.
        img = Image.open(io.BytesIO(blob))
        img = img.convert("RGB")
    except Exception:
        return None, "That file is not a readable image."

    # Cover-crop to a centred square, then resize — no distortion, no stretch.
    w, h = img.size
    side = min(w, h)
    left = (w - side) // 2
    top = (h - side) // 2
    img = img.crop((left, top, left + side, top + side))
    img = img.resize((AVATAR_SIZE, AVATAR_SIZE), Image.LANCZOS)

    filename = "u%d_%s.jpg" % (int(user_id), uuid.uuid4().hex[:12])
    try:
        img.save(os.path.join(_avatar_dir(), filename), "JPEG", quality=88, optimize=True)
    except Exception as err:
        print(f"[_store_avatar] save failed: {err}")
        return None, "Could not save the image. Please try again."
    return filename, None


_ERROR_PAGES = {
    403: ("Access denied",
          "You do not have permission to open that page. If you followed a link from inside the system, sign in with the right account and try again."),
    404: ("Page not found",
          "That address does not exist. A bookmark or an old link may still point at a page that has moved."),
    500: ("Something went wrong",
          "The request could not be completed. Nothing was saved by the failed action; try again, and check the server log if it keeps happening."),
}


@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(500)
def _http_error_page(err):
    """Branded 403/404/500 instead of Flask's bare page (M6).

    A 500 is written to logs/app.log with its traceback; before this handler
    the only trace was the console, which disappears when the window closes.
    """
    code = getattr(err, "code", 500) or 500
    heading, message = _ERROR_PAGES.get(code, _ERROR_PAGES[500])
    if code >= 500:
        app.logger.error("HTTP %s on %s %s", code, request.method, request.path,
                         exc_info=True)
    home_url = None
    if "user_id" in session:
        home_url = url_for("admin_dashboard" if session.get("role") == "Admin" else "staff_dashboard")
    return render_template("errors/error_page.html", code=code, heading=heading,
                           message=message, home_url=home_url), code


@app.errorhandler(413)
def _too_large(err):
    """Friendly landing for an over-limit upload instead of a bare 413 page."""
    flash("That upload is too large. Images must be under 10 MB.", "error")
    if "user_id" in session:
        return redirect(_settings_home())
    return redirect(url_for("login"))


# Connection-lost errnos (2002/2003 unreachable, 2006/2013/2014/3024 lost).
# Anything else (1044/1045/1030...) is a repair problem and keeps the 500.
_DB_LOST_ERRNOS = (2002, 2003, 2006, 2013, 2014, 3024)


def _restarting_response():
    """503 sheet that refreshes itself while MySQL is being restarted."""
    resp = make_response(render_template(
        "errors/error_page.html", code=503, refresh=5,
        heading="The database is restarting",
        message="MySQL was stopped and is being restarted. This page refreshes "
                "itself in a few seconds; you stay signed in.",
        home_url=None), 503)
    resp.headers["Refresh"] = "5"
    return resp


@app.errorhandler(mysql.connector.Error)
def _database_restarting_page(err):
    """MySQL stopped under a live request: wait it out instead of crashing.

    The launcher watchdog restarts MySQL within seconds, so the browser gets
    an auto-refreshing 503 sheet and lands on the page it asked for, still
    signed in. Uncaught DB errors that are NOT a stoppage keep the branded 500.
    """
    errno = getattr(err, "errno", None)
    if errno not in _DB_LOST_ERRNOS:
        return _http_error_page(err)
    app.logger.warning("database unavailable on %s %s (errno %s): %s",
                       request.method, request.path, errno, err)
    return _restarting_response()


# Routes that must keep working while the database is away: the launcher's
# own health/stop handshake and static assets.
_DB_GATE_EXEMPT = frozenset(
    ("static", "cpsc_launcher_health", "cpsc_launcher_shutdown"))


@app.before_request
def _database_offline_gate():
    """Answer every page honestly while the launcher knows MySQL is down.

    Without this, routes that swallow DB errors would render empty tables or
    a misleading "invalid credentials" during an outage. The launcher's
    watchdog sets this flag within seconds of a stop and clears it after
    its restart succeeds.
    """
    if not app.config.get("CPSC_DB_OFFLINE"):
        return None
    if request.endpoint in _DB_GATE_EXEMPT:
        return None
    return _restarting_response()


@app.route("/admin/settings", methods=["GET", "POST"])
def admin_settings():
    """Render Settings (Admin sees System Settings plus Profile)."""
    # A Staff user must land on a page they can actually use: their own
    # profile-only sheet. Sending them to admin_dashboard (an Admin-only
    # page) bounced the chain to /login and read as an unintended logout.
    # Anonymous visitors go straight to the login page.
    if session.get("role") != "Admin":
        flash("Admin required.", "error")
        return redirect(_settings_home() if "user_id" in session else url_for("login"))
    if request.method == "POST":
        data = {k: request.form[k] for k in _SETTINGS_WRITABLE_KEYS if k in request.form}
        # Unchecked checkboxes submit nothing — coerce the toggle explicitly
        # so unchecking it actually persists instead of keeping stale `true`.
        if "auto_approve_unserviceable" not in data:
            data["auto_approve_unserviceable"] = "false"
        if save_settings(data):
            flash("Settings saved.", "success")
        else:
            flash("Failed to save settings.", "error")
        return redirect(url_for("admin_settings"))
    settings = get_all_settings()
    profile = get_user_profile(session.get("user_id")) or {}
    return render_template("Admin Dashboards/admin_settings.html", settings=settings,
                           profile=profile,
                           username=session.get("username"), role=session.get("role"),
                           full_name=session.get("full_name"))


@app.route("/staff/settings")
def staff_settings():
    """Staff equivalent of the Settings sheet — profile only (Phase 2).

    System Settings are admin-only, so this page renders the SAME User Profile
    card the admin sheet carries and posts to the SAME role-agnostic endpoints.
    Presentation-only on purpose: no second write path, no second copy of the
    update logic. Admin hitting the URL is sent to their own two-card page.
    """
    if "user_id" not in session:
        flash("Please log in to access Settings.", "error")
        return redirect(url_for("login"))
    if session.get("role") != "Staff":
        return redirect(url_for("admin_settings"))

    profile = get_user_profile(session.get("user_id")) or {}
    return render_template(
        "Staff Dashboards/staff_settings.html",
        user=session,
        profile=profile,
        full_name=session.get("full_name"),
        role=session.get("role"),
    )


@app.route("/admin/settings/profile", methods=["POST"])
def admin_settings_profile():
    """Self-service profile edit (name parts, username, contact).

    ROLE IS NEVER READ FROM THE FORM. update_own_profile() has no Role column
    in its UPDATE, so a crafted `role=Staff` changes nothing — the freeze is
    enforced in SQL, not by hiding a control.
    """
    if "user_id" not in session:
        flash("Please log in again.", "error")
        return redirect(url_for("login"))

    user_id = session.get("user_id")
    first_name = request.form.get("first_name", "").strip()
    middle_initial = request.form.get("middle_initial", "").strip()[:4]
    last_name = request.form.get("last_name", "").strip()
    username = request.form.get("username", "").strip()
    contact_number = request.form.get("contact_number", "").strip()

    if not first_name or not last_name or not username:
        flash("First name, last name and username are required.", "error")
        return redirect(_settings_home())
    if not re.fullmatch(r"09\d{9}", contact_number):
        flash("Invalid contact number. Use 11 digits starting with 09 (e.g. 09123456789).", "error")
        return redirect(_settings_home())

    ok, message = update_own_profile(
        user_id, first_name, middle_initial, last_name, username, contact_number
    )
    if not ok:
        flash(message or "Could not save your profile.", "error")
        return redirect(_settings_home())

    # Keep the header truthful without forcing a re-login.
    session["full_name"] = f"{first_name} {last_name}".strip()
    session["username"] = username
    flash("Profile saved.", "success")
    return redirect(_settings_home())


@app.route("/admin/settings/profile/photo", methods=["POST"])
def admin_settings_profile_photo():
    """Upload or remove the account photo.

    Its own endpoint on purpose: saving the text form must never re-upload a
    file the user did not touch, and the photo form must never be able to
    rewrite profile fields.
    """
    if "user_id" not in session:
        flash("Please log in again.", "error")
        return redirect(url_for("login"))

    user_id = session.get("user_id")

    if request.form.get("photo_action") == "remove":
        previous = set_profile_picture(user_id, "")
        if previous is None:
            flash("Could not update your photo. Please try again.", "error")
        else:
            _delete_avatar_file(previous)
            session["avatar"] = None
            flash("Profile photo removed.", "success")
        return redirect(_settings_home())

    upload = request.files.get("photo")
    if upload is None:
        flash("Choose an image first.", "error")
        return redirect(_settings_home())

    filename, error = _store_avatar(upload, user_id)
    if error:
        flash(error, "error")
        return redirect(_settings_home())

    previous = set_profile_picture(user_id, filename)
    if previous is None:
        _delete_avatar_file(filename)
        flash("Could not update your photo. Please try again.", "error")
        return redirect(_settings_home())

    _delete_avatar_file(previous)
    session["avatar"] = filename
    flash("Profile photo updated.", "success")
    return redirect(_settings_home())


@app.route("/settings/change-password", methods=["POST"])
def settings_change_password():
    """Log out and hand the user to Forgot Password.

    There is deliberately no inline password form: resetting requires the
    username + contact verification on /forgot_password, so the warning modal
    explains that the session ends here.
    """
    session.clear()
    flash("You have been logged out. Verify your account to set a new password.", "info")
    return redirect(url_for("forgot_password"))


@app.route("/api/settings")
def api_settings():
    """Return the saved settings as JSON for the page JavaScript."""
    if "user_id" not in session:
        return {"error": "Unauthorized"}, 401
    settings = get_all_settings()
    return settings


# --- IMPORT STUBS (buttons land first; modal + openpyxl backend next session) ---
@app.route("/pr/import/template")
def pr_import_template():
    """Download the blank PR import .xlsx template."""
    if "user_id" not in session:
        flash("Please log in to access Purchase Requests.", "error")
        return redirect(url_for("login"))
    try:
        buf = build_pr_template_bytes()
    except Exception as err:
        print(f"[pr_import_template] build error: {err}")
        flash("Could not build the template — try again.", "error")
        return redirect(url_for("pr_management"))
    return send_file(buf, as_attachment=True, download_name="PR_Import_Template.xlsx")


@app.route("/pr/import", methods=["GET"])
def pr_import():
    """Old import URL - redirects back to the PR list."""
    if "user_id" not in session:
        flash("Please log in to access Purchase Requests.", "error")
        return redirect(url_for("login"))
    return redirect(url_for("pr_management"))


# One-shot split-preview store: token -> {user_id, date_requested, groups,
# created_at}. Confirm pops the token, so refresh/resubmit can never
# double-create; tokens older than the TTL are pruned so an abandoned preview
# never sits in memory for the life of the process.
_PR_IMPORT_PREVIEWS = {}
_PR_IMPORT_PREVIEW_TTL = 15 * 60  # seconds a preview may wait before Confirm


def _prune_import_previews(now=None):
    """Drop stale preview tokens (memory only; a restart clears them anyway)."""
    now = time.time() if now is None else now
    stale = [t for t, v in _PR_IMPORT_PREVIEWS.items()
             if now - float(v.get("created_at") or 0) > _PR_IMPORT_PREVIEW_TTL]
    for token in stale:
        _PR_IMPORT_PREVIEWS.pop(token, None)


def _valid_import_date(raw):
    """YYYY-MM-DD, never future. Empty -> '' (upload day)."""
    raw = (raw or "").strip()[:10]
    if not raw:
        return "", None
    try:
        parsed = datetime.strptime(raw, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None, "Date must be YYYY-MM-DD."
    if parsed > datetime.now().date():
        return None, "Date must not be in the future."
    return raw, None


@app.route("/pr/import", methods=["POST"])
def pr_import_upload():
    """Fetch-driven upload (no redirect, no flashes — JSON only).
    The dashboard stays put; pr_logic.js renders groups/errors into modals.
    Native submit lives only on the confirm step (flash-safe).
    Client-input failures answer 4xx (401 session / 413 too large / 400 the
    rest) so the audit trail reads Blocked instead of Done."""
    if "user_id" not in session:
        return jsonify({"ok": False, "errors": ["Session expired — log in again."]}), 401
    _prune_import_previews()
    if (request.content_length or 0) > 5 * 1024 * 1024:
        return jsonify({"ok": False, "errors": ["File too large (5 MB limit)."]}), 413
    upload = request.files.get("import_file")
    if upload is None or not (upload.filename or "").strip():
        return jsonify({"ok": False, "errors": ["Choose an .xlsx file first."]}), 400
    if not upload.filename.lower().endswith((".xlsx", ".xlsm")):
        return jsonify({"ok": False, "errors": ["Excel files only (.xlsx)."]}), 400
    date_requested, date_err = _valid_import_date(request.form.get("date_requested", ""))
    if date_err:
        return jsonify({"ok": False, "errors": [date_err]}), 400
    groups, errors = parse_pr_workbook(upload.stream)
    if errors:
        return jsonify({"ok": False, "errors": errors[:12]}), 400
    token = secrets.token_hex(8)
    _PR_IMPORT_PREVIEWS[token] = {
        "user_id": session.get("user_id"),
        "date_requested": date_requested,
        "groups": groups,
        "created_at": time.time(),
    }
    return jsonify({
        "ok": True,
        "token": token,
        "date_requested": date_requested,
        "groups": groups,
        "grand_total": round(sum(g["total"] for g in groups), 2),
    })


@app.route("/pr/import/confirm", methods=["POST"])
def pr_import_confirm():
    """Create the ONE purchase request from the validated import preview."""
    if "user_id" not in session:
        flash("Please log in to access Purchase Requests.", "error")
        return redirect(url_for("login"))
    _prune_import_previews()
    token = (request.form.get("preview_token") or "").strip()
    preview = _PR_IMPORT_PREVIEWS.pop(token, None)
    if not preview or preview.get("user_id") != session.get("user_id"):
        flash("Import preview expired — upload again.", "error")
        return redirect(url_for("pr_management"))
    made, failed = [], []
    # One mixed-fund PR per import (per-row fund_source rides on each line;
    # the preview groups stay per-fund for display only).
    all_items = []
    for group in preview.get("groups", []):
        all_items.extend(group.get("items", []))
    if all_items:
        _funds = []
        for _it in all_items:
            _f = ((_it.get("fund_source")) or "").strip()
            if _f and _f not in _funds:
                _funds.append(_f)
        ok, result = create_purchase_request(
            session.get("user_id"), all_items,
            fund_source=", ".join(_funds)[:50],
            date_requested=preview.get("date_requested") or None,
            source="Imported")
        if ok:
            made.append("%s (%s)" % (short_pr(result), ", ".join(_funds)))
        else:
            failed.append("%s: %s" % (", ".join(_funds), result))
    if made:
        flash("Imported %s." % ", ".join(made), "success")
    for msg in failed[:3]:
        flash("Import failed — %s." % msg, "error")
    if not made and not failed:
        flash("Nothing to import.", "error")
    return redirect(url_for("pr_management"))


# --- Launcher identity endpoints -------------------------------------------
# The desktop launcher must tell "my server is already running" apart from
# "somebody else's app owns this port". A port probe alone cannot do that on
# Windows (two listeners can share a port), and killing by process name is
# exactly what broke the lab machines. These two routes make the decision
# explicit: /health answers only from this app, /shutdown acts only with the
# per-user token the launcher wrote to instance/launcher.token.
_CPSC_HEALTH_MAGIC = "cpsc-production-inventory"


def _is_loopback_request():
    addr = (request.remote_addr or "").strip()
    return addr in ("127.0.0.1", "::1", "::ffff:127.0.0.1")


@app.route("/__cpsc/health", methods=["GET"])
def cpsc_launcher_health():
    if not _is_loopback_request():
        abort(403)
    return jsonify({
        "ok": True,
        "magic": _CPSC_HEALTH_MAGIC,
        "pid": os.getpid(),
        "port": int(request.environ.get("SERVER_PORT") or 0),
    })


@app.route("/__cpsc/shutdown", methods=["POST"])
def cpsc_launcher_shutdown():
    if not _is_loopback_request():
        abort(403)
    event = app.config.get("CPSC_SHUTDOWN_EVENT")
    if event is None:
        # Serving under scripts/run_production.py (or bare `python App.py`)
        # has no launcher to hand the event to; stopping is that console's job.
        return jsonify({"ok": False, "error": "no launcher attached"}), 409
    token_file = os.path.join(INSTANCE_DIR, "launcher.token")
    try:
        with open(token_file, "r", encoding="utf-8") as fh:
            expected = fh.read().strip()
    except OSError:
        expected = ""
    supplied = (request.headers.get("X-CPSC-Token") or "").strip()
    if not expected or not hmac.compare_digest(expected, supplied):
        abort(403)
    # The stop tool's own choice travels with the request; the launcher reads it
    # back after this returns and uses it to override its start-time setting.
    override = (request.args.get("stop_mysql") or "").strip()
    if override in ("0", "1"):
        app.config["CPSC_STOP_MYSQL"] = (override == "1")
    event.set()
    return jsonify({"ok": True})


def _port_already_answers(host="127.0.0.1", port=5000, timeout=0.4):
    """True when a TCP listener already answers on host:port.

    Windows lets a second server bind a port that is already in use, so without
    this probe a repeated `python App.py` starts without any error and the
    browser then receives pages from whichever process answers first - often an
    older one serving templates it loaded hours ago.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(timeout)
        return probe.connect_ex((host, port)) == 0


if __name__ == "__main__":
    if _port_already_answers():
        print("A CPSC Inventory server is already running on http://127.0.0.1:5000.")
        print("Stop it first:   python scripts\\stop_local.py")
        print("Or start clean:  python scripts\\start_local.py")
        raise SystemExit(1)
    # Debug is OPT-IN. `debug=True` leaves the Werkzeug interactive debugger
    # reachable over the network, and that console can execute arbitrary code
    # inside the server process - not something to leave on for a demo or a
    # defence. `python App.py` therefore runs in production mode; set
    # FLASK_DEBUG=1 (or true/yes/on) when you actually want tracebacks.
    _debug = os.environ.get("FLASK_DEBUG", "0").strip().lower() in ("1", "true", "yes", "on")
    # Do not advertise the Werkzeug/Python version (M10). Waitress already
    # sends `Server: CPSC Inventory` via scripts/run_production.py.
    from werkzeug.serving import WSGIRequestHandler
    WSGIRequestHandler.version_string = lambda self: "CPSC Inventory"
    _db_ok, _db_msg = check_connection()
    print(f"[db] {'OK' if _db_ok else 'ATTENTION'} - {_db_msg}")
    # CHANGE HERE: the local address. Leave debug off for the demo; the app
    # prints its URL above this line when it starts.
    app.run(debug=_debug, use_reloader=False, port=5000)
