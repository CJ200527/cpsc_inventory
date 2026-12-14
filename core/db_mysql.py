"""core/db_mysql.py — Central MySQL connector (the office/XAMPP engine)
Provides get_db_connection(): connects to Production_Inventory_db via mysql-connector-python.
Auto-creates DB if missing (1049). Used by all crud_* modules.

Reached through core.db's DB_ENGINE dispatcher; this file is only imported
when DB_ENGINE is mysql (the default). The bundled Windows installer selects
core/db_sqlite.py instead and never imports mysql-connector at all.

Credentials resolve in this order (first hit wins):
  1. environment variables  DB_HOST / DB_PORT / DB_USER / DB_PASSWORD / DB_NAME
  2. instance/db_config.json (written by tools/db/SETUP_APP_DB_USER.py, gitignored)
  3. XAMPP defaults         localhost:3306 / root / no password

DB_PORT exists so a PRIVATE portable MariaDB (its own datadir, port 3307)
can run beside an existing XAMPP without touching it - the shared lab case
where another student's MySQL already owns 3306.

This system runs offline on an office LAN, so it deliberately uses XAMPP's
default root account (step 3) with NO db_config.json on disk. A lost grant
row is then a one-command repair; there is no extra account to provision on
a new PC. The dedicated `cpsc_app` path (step 2) is kept for anyone who wants
a limited-privilege account - run tools/db/SETUP_APP_DB_USER.py to create it.
Either way, an unclean shutdown is what damages the Aria grant tables; keep
MySQL stopped cleanly (tools/xampp/stop_mysql.py) and take regular backups.

Connections come from a lazily-built pool (M4) so every page render no longer
pays a TCP + auth handshake per query. `conn.close()` still works exactly as
before: a pooled connection returns to the pool instead of disconnecting.
`DB_POOL_SIZE` (default 10) and `DB_POOL_DISABLED=1` are the escape hatches;
an exhausted pool falls back to a direct connection rather than erroring.
"""

import json
import os
import threading

import mysql.connector
from mysql.connector import pooling

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(PROJECT_ROOT, "instance", "db_config.json")

# CHANGE HERE: the credentials used when neither environment variables nor
# instance/db_config.json provide values. The office deployment runs on these
# XAMPP defaults (root, no password) on purpose - see the module docstring.
# To switch to the limited-privilege app account instead, run
# `python tools/db/SETUP_APP_DB_USER.py` (it writes instance/db_config.json).
DEFAULT_DB = {
    "host": "localhost",
    "port": 3306,
    "user": "root",
    "password": "",
    "database": "production_inventory_db",
}
# CHANGE HERE: how many connections the pool keeps warm. Override without
# editing code with the DB_POOL_SIZE environment variable. Raising it allows
# more simultaneous requests but uses more MySQL connections; lowering it can
# make Waitress threads wait for a free connection.
DEFAULT_POOL_SIZE = 10


def _load_file_config():
    """instance/db_config.json if present. Never fatal: a broken file falls back."""
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as err:
        print(f"[db] ignoring unreadable {CONFIG_PATH}: {err}")
        return {}


_FILE_CONFIG = _load_file_config()


def _text_setting(env_name, key, default):
    value = (os.environ.get(env_name) or "").strip()
    if value:
        return value
    value = str(_FILE_CONFIG.get(key) or "").strip()
    return value or default


def _password_setting():
    # Presence of DB_PASSWORD is authoritative so `DB_PASSWORD=` can clear a
    # password stored in the config file.
    if "DB_PASSWORD" in os.environ:
        return os.environ["DB_PASSWORD"]
    if _FILE_CONFIG.get("password") is not None:
        return str(_FILE_CONFIG["password"])
    return DEFAULT_DB["password"]


def _int_setting(env_name, key, default):
    raw = (os.environ.get(env_name) or "").strip()
    if not raw:
        raw = str(_FILE_CONFIG.get(key) or "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        print(f"[db] ignoring non-numeric {env_name}/{key}: {raw!r}")
        return default


def get_db_settings():
    """The exact connection kwargs in effect — handy for a startup banner or tests."""
    return {
        "host": _text_setting("DB_HOST", "host", DEFAULT_DB["host"]),
        "port": _int_setting("DB_PORT", "port", DEFAULT_DB["port"]),
        "user": _text_setting("DB_USER", "user", DEFAULT_DB["user"]),
        "password": _password_setting(),
        "database": _text_setting("DB_NAME", "database", DEFAULT_DB["database"]),
    }


def get_db_connection():
    """
    Returns a connection to the MySQL database, from the shared pool.
    Auto-creates the database if it doesn't exist (helps on fresh XAMPP installs).
    Re-used by all CRUD functions across the system.

    A pooled connection is closed the same way as a direct one (it returns to
    the pool). If the pool is exhausted the caller still gets a working direct
    connection, so a burst of requests degrades in latency, never in errors.
    """
    if _pool_disabled():
        return _direct_connection()
    global _POOL
    try:
        if _POOL is None:
            with _POOL_LOCK:
                if _POOL is None:
                    _POOL = _build_pool()
        return _POOL.get_connection()
    except pooling.PoolError as err:
        print(f"[db] pool unavailable ({err}); using a direct connection")
        return _direct_connection()
    except mysql.connector.Error as err:
        if err.errno == 1049:
            _create_database_if_missing(get_db_settings())
            return _direct_connection()
        if err.errno in _LOST_CONNECTION_ERRNOS:
            # MySQL was restarted under us; every pooled socket is dead.
            # Rebuild from scratch so only this one request pays the cost.
            print(f"[db] pooled connection was dead ({err}); reconnecting")
            reset_pool()
            return _direct_connection()
        raise


# 2006 "server has gone away", 2013 "lost connection", 2055 lost connection
# during a query: the server disappeared, not a credentials/permission fault.
_LOST_CONNECTION_ERRNOS = (2006, 2013, 2055)


def reset_pool():
    """Drop the shared pool so the next request reconnects from scratch.

    Called after MySQL went away (the launcher watchdog and the reconnect
    path above): parked pooled sockets point at a dead server, and each would
    otherwise cost one failed request to discover.
    """
    global _POOL
    with _POOL_LOCK:
        _POOL = None


_POOL = None
_POOL_LOCK = threading.Lock()


def _pool_disabled():
    return (os.environ.get("DB_POOL_DISABLED") or "").strip().lower() in ("1", "true", "yes", "on")


def _pool_size():
    raw = (os.environ.get("DB_POOL_SIZE") or "").strip()
    if not raw:
        return DEFAULT_POOL_SIZE
    try:
        return max(1, int(raw))
    except ValueError:
        return DEFAULT_POOL_SIZE


def _build_pool():
    settings = get_db_settings()
    try:
        return pooling.MySQLConnectionPool(
            pool_name="cpsc_pool",
            pool_size=_pool_size(),
            pool_reset_session=True,
            **settings,
        )
    except mysql.connector.Error as err:
        if err.errno == 1049:
            _create_database_if_missing(settings)
            return pooling.MySQLConnectionPool(
                pool_name="cpsc_pool",
                pool_size=_pool_size(),
                pool_reset_session=True,
                **settings,
            )
        raise


def _create_database_if_missing(settings):
    """One-time CREATE DATABASE for a fresh XAMPP install.

    Raises a clear error when the app user is not allowed to create it, which
    is the correct outcome: a deployment provisions the schema as an admin.
    """
    try:
        tmp = mysql.connector.connect(
            host=settings["host"], port=settings["port"],
            user=settings["user"], password=settings["password"],
        )
        cur = tmp.cursor()
        cur.execute(f"CREATE DATABASE IF NOT EXISTS `{settings['database']}`")
        tmp.commit()
        cur.close()
        tmp.close()
    except mysql.connector.Error as create_err:
        raise mysql.connector.Error(
            errno=create_err.errno,
            msg=(f"Database '{settings['database']}' does not exist and user "
                 f"'{settings['user']}' cannot create it ({create_err.msg}). Create "
                 f"it once as an administrator, or run tools/db/SETUP_APP_DB_USER.py."),
        ) from create_err


def _direct_connection():
    settings = get_db_settings()
    try:
        return mysql.connector.connect(**settings)
    except mysql.connector.Error as err:
        if err.errno == 1049:
            _create_database_if_missing(settings)
            return mysql.connector.connect(**settings)
        raise


def describe_connection_error(err):
    """Turn a connector error into one actionable sentence (no credentials)."""
    settings = get_db_settings()
    errno = getattr(err, "errno", None)
    if errno == 1045:
        return (f"MySQL rejected the app account '{settings['user']}' "
                "(1045 Access denied). Run `python tools/db\\SETUP_APP_DB_USER.py` "
                "to recreate it, then restart the app.")
    if errno == 1044:
        # The account still authenticates but its row in the per-database grant
        # table is gone or unreadable (an unclean stop damaged mysql.db). This
        # is NOT a wrong password and NOT a stopped server.
        return (f"MySQL let '{settings['user']}' sign in but it lost its permission "
                "on the database (1044 Access denied) - the grant table is damaged. "
                "Run `python tools\\xampp\\REPAIR_DB_ACCESS.py`, then restart the app.")
    if errno in (2002, 2003):
        return ("Cannot reach MySQL. Start MySQL in the XAMPP Control Panel, "
                "then try again.")
    if errno == 1030:
        return ("A database table is damaged on disk (1030). Restart MySQL to "
                "recover it; if it persists, run `python tools\\xampp\\CHECK_SYSTEM.py`.")
    if errno in (2006, 2013):
        return ("MySQL stopped while the app was running (the connection was lost). "
                "Start it again, then run `python tools\\xampp\\CHECK_SYSTEM.py`.")
    if errno in (2014, 3024):
        return ("MySQL accepted the connection but did not answer in time - it is "
                "probably still starting up. Wait a few seconds and try again; if "
                "it persists, restart MySQL in the XAMPP Control Panel.")
    if errno == 1049:
        return (f"Database '{settings['database']}' does not exist. Run "
                "`python tools/db\\SETUP_APP_DB_USER.py` to create it.")
    return f"Database error {errno}: {err}"


def check_connection(timeout=5):
    """Best-effort startup probe. Never raises; returns (ok, message).

    A failure here is routine when XAMPP has not started yet, so the caller
    prints it and keeps going. The message names the actual cause instead of
    blaming "MySQL not running" for a rejected login.
    """
    settings = get_db_settings()
    try:
        conn = mysql.connector.connect(connect_timeout=timeout, **settings)
        try:
            cur = conn.cursor()
            cur.execute("SELECT 1")
            cur.fetchone()
            cur.close()
        finally:
            conn.close()
    except mysql.connector.Error as err:
        return False, describe_connection_error(err)
    except Exception as err:
        return False, f"database probe failed: {err}"
    return True, f"connected as '{settings['user']}' to '{settings['database']}'"
