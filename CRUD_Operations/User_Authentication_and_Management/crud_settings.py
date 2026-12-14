"""crud_settings.py — System Settings store (one row per setting).

WHAT THIS FILE DOES
    Reads and writes the `admin_settings` key/value table and turns the stock
    thresholds into the numbers the Inventory page, the bell and the pickers
    actually use.

WHO CALLS IT
    App.py: /admin/settings (the System Settings card), /api/settings, startup
    (ensure_settings_table + init_default_settings), and every module that asks
    "what counts as low stock?" through get_reorder_thresholds() /
    effective_reorder_for().

FUNCTION MAP
    1. ensure_settings_table ....... CREATE TABLE if it is missing (lazy DDL)
    2. init_default_settings ...... INSERT IGNORE every DEFAULT_SETTINGS entry
    3. get_all_settings ........... defaults + database values merged
    4. get_setting ................ one key, with its default
    5. save_settings .............. upsert a dict of key/value pairs
    6. get_reorder_thresholds ..... {global, consumables, tools, equipment}
    7. effective_reorder_for ...... the number for one product category

IMPORTANT: TWO DIFFERENT LISTS
    DEFAULT_SETTINGS (below) is the complete vocabulary - every key the app
    knows about, with its factory value. It is seeded once by
    init_default_settings().
    The Settings PAGE can only WRITE a small allowlist
    (`_SETTINGS_WRITABLE_KEYS` in App.py: the four reorder values +
    auto_approve_unserviceable). Adding a key here does NOT make it editable on
    screen; you must also add it to that allowlist and to the template.

CHANGE HERE
    * Factory values for everything .... DEFAULT_SETTINGS. These only apply when
      the row is missing or the database read fails, so editing an existing
      installation means changing the value on the Settings page (or the row).
    * Default reorder number .......... "default_reorder_level": "10".
    * Per-category reorder ............ "cat_reorder_consumables/tools/equipment".
    * Category list ................... "product_categories".
    * Returnable categories ........... "returnable_categories" (business rule;
      Equipment only since 2026-12-08, enforced in crud_returns — not read by
      any screen).
    * Currency symbol ................. "currency_symbol": "₱".
    * Light/dark default .............. "theme_mode" is LEGACY. Real dark mode
      is per-browser (localStorage), not a server setting.

WATCH OUT
    * Thresholds are READ-TIME only. products.reorder_level is never rewritten
      by Settings; effective_reorder_for() answers the question on every read,
      so a change takes effect on the next request.
    * A blank category value inherits the Global value (see `cat()`).
    * save_settings() upserts whatever dict it is given - the allowlist lives
      in the route, not here.
"""

from core.db import get_db_connection

# CHANGE HERE: factory defaults. A value here is used when the database has no
# row for that key (or cannot be read). Change the Settings page value instead
# for an installation that is already running.
DEFAULT_SETTINGS = {
    # Branding
    "institution_name": "Camiguin Polytechnic State College",
    "institution_address": "Balbagon, Mambajao, Camiguin",
    "app_title": "CPSC Production Inventory Management",
    "logo_file": "cpsc_logo.png",
    "footer_text": "@ CPSC Production Office",
    # Theme
    "theme_mode": "light",
    "primary_color": "#53c5f1",
    # Business Rules
    "product_categories": "Consumables,Tools,Equipment",
    "returnable_categories": "Equipment",
    "default_fund_source": "Fund 05",
    "currency_symbol": "₱",
    "currency_code": "PHP",
    "default_unit": "pcs",
    "default_size": "N/A",
    "phone_regex": "^09[0-9]{9}$",
    "phone_hint": "Must be 11 digits starting with 09",
    # Stock Alerts
    "default_reorder_level": "10",
    "cat_reorder_consumables": "10",
    "cat_reorder_tools": "5",
    "cat_reorder_equipment": "5",
    "auto_approve_unserviceable": "true",
    # Dashboard Limits
    "top_items_limit": "5",
    "activity_feed_limit": "8",
    "dashboard_snapshot_limit": "10",
    "all_time_lookback_months": "6",
    # UI
    "toast_duration_ms": "4000",
    "animation_lock_ms": "1800",
    "date_format": "Month Day, Year | h:mm AM/PM",
}


def _table_exists(cur, name):
    cur.execute("SELECT COUNT(*) FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s", (name,))
    return cur.fetchone()[0] > 0


def ensure_settings_table():
    """Create admin_settings on startup if it is missing (idempotent)."""
    conn = None; cur = None
    try:
        conn = get_db_connection(); cur = conn.cursor()
        if not _table_exists(cur, "admin_settings"):
            cur.execute("""
                CREATE TABLE admin_settings (
                    setting_key VARCHAR(100) PRIMARY KEY,
                    setting_value TEXT NOT NULL,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
                )
            """)
            conn.commit()
    except Exception as e:
        print(f"[ensure_settings_table] {e}")
    finally:
        if cur:
            try: cur.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


def init_default_settings():
    """Insert missing default rows; values the admin already changed are kept."""
    conn = None; cur = None
    try:
        conn = get_db_connection(); cur = conn.cursor()
        for k, v in DEFAULT_SETTINGS.items():
            cur.execute("INSERT IGNORE INTO admin_settings (setting_key, setting_value) VALUES (%s, %s)", (k, v))
        conn.commit()
    except Exception as e:
        print(f"[init_default_settings] {e}")
    finally:
        if cur:
            try: cur.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


def get_all_settings():
    """Every stored setting merged over DEFAULT_SETTINGS; never raises."""
    conn = None; cur = None
    try:
        conn = get_db_connection(); cur = conn.cursor(dictionary=True)
        cur.execute("SELECT setting_key, setting_value FROM admin_settings")
        rows = cur.fetchall()
        settings = dict(DEFAULT_SETTINGS)
        for r in rows:
            settings[r['setting_key']] = r['setting_value']
        return settings
    except Exception as e:
        print(f"[get_all_settings] {e}")
        return dict(DEFAULT_SETTINGS)
    finally:
        if cur:
            try: cur.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


def get_setting(key, default=None):
    """One setting, else its DEFAULT_SETTINGS value, else the caller's default."""
    conn = None; cur = None
    try:
        conn = get_db_connection(); cur = conn.cursor(dictionary=True)
        cur.execute("SELECT setting_value FROM admin_settings WHERE setting_key=%s", (key,))
        row = cur.fetchone()
        return row['setting_value'] if row else DEFAULT_SETTINGS.get(key, default)
    except Exception as e:
        print(f"[get_setting] {e}")
        return DEFAULT_SETTINGS.get(key, default)
    finally:
        if cur:
            try: cur.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


def save_settings(settings_dict):
    """Upsert key/value pairs; returns True on success, False on error."""
    # SQLite (bundled installer) spells the upsert ON CONFLICT and takes the
    # new value once, not twice like MySQL's ON DUPLICATE KEY UPDATE.
    import os
    sqlite_engine = (os.environ.get("DB_ENGINE") or "").strip().lower() in ("sqlite", "sqlite3")
    conn = None; cur = None
    try:
        conn = get_db_connection(); cur = conn.cursor()
        for k, v in settings_dict.items():
            if sqlite_engine:
                cur.execute("""
                    INSERT INTO admin_settings (setting_key, setting_value)
                    VALUES (%s, %s)
                    ON CONFLICT(setting_key) DO UPDATE SET setting_value=excluded.setting_value
                """, (k, str(v)))
            else:
                cur.execute("""
                    INSERT INTO admin_settings (setting_key, setting_value)
                    VALUES (%s, %s)
                    ON DUPLICATE KEY UPDATE setting_value=%s
                """, (k, str(v), str(v)))
        conn.commit()
        return True
    except Exception as e:
        print(f"[save_settings] {e}")
        try: conn.rollback()
        except Exception: pass
        return False
    finally:
        if cur:
            try: cur.close()
            except Exception: pass
        if conn:
            try: conn.close()
            except Exception: pass


def _coerce_threshold(value, fallback):
    """Safe int coercion for threshold settings (never raises, never negative)."""
    try:
        n = int(str(value).strip())
    except (TypeError, ValueError, AttributeError):
        return fallback
    return max(0, n)


def get_reorder_thresholds():
    """Effective reorder thresholds: category-specific overrides global.

    Rule (user-confirmed): Global Default applies to every category, but a
    set category value wins for its own category only. Read-time only —
    never writes to `products`. Safe defaults keep dashboards alive when
    the settings table is missing.
    Returns {global, consumables, tools, equipment} as ints.
    """
    settings = get_all_settings()
    # CHANGE HERE: "Global Default" is the fallback for every category.
    global_lvl = _coerce_threshold(settings.get("default_reorder_level", 10), 10)

    def cat(key, fallback):
        # A category key that is blank or missing inherits the Global value.
        raw = settings.get(key, None)
        if raw is None or str(raw).strip() == "":
            return global_lvl
        return _coerce_threshold(raw, fallback)

    return {
        "global": global_lvl,
        "consumables": cat("cat_reorder_consumables", global_lvl),
        "tools": cat("cat_reorder_tools", global_lvl),
        "equipment": cat("cat_reorder_equipment", global_lvl),
    }


def effective_reorder_for(category, thresholds=None):
    """Effective reorder level for one product category."""
    try:
        th = thresholds or get_reorder_thresholds()
    except Exception:
        th = {"global": 10, "consumables": 10, "tools": 5, "equipment": 5}
    key = str(category or "").strip().lower()
    return int(th.get(key, th.get("global", 10)))
