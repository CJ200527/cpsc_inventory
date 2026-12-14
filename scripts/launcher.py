#!/usr/bin/env python3
"""One-click launcher for the CPSC Production Office Inventory.

Runs the Flask app in-process under Waitress and shows a small window with
"Open Inventory" and "Stop & Exit". Closing the window stops the server the
safe way: the HTTP listeners close first, in-flight requests finish, a final
database dump is written, and only a MySQL that THIS launcher started is
stopped. It never kills by process name, never touches another program's
listener, and never stops a MySQL it did not start.

Modes:
    python scripts\\launcher.py             window + server on 0.0.0.0:5027
    python scripts\\launcher.py --host 127.0.0.1
                                           this computer only, no LAN
    python scripts\\launcher.py --headless  no window (console / service-style)
    python scripts\\launcher.py --stop      ask the running instance to stop

The LAN default matches the office setup: the admin PC serves the staff PCs.
The stop/health handshake is loopback-only, so a staff PC can never stop it.
"""

import argparse
import json
import logging
import os
import queue
import socket
import subprocess
import sys
import threading
import time
import uuid
from urllib import error as urlerror
from urllib import request as urlrequest

MIN_PYTHON = (3, 8)

DEFAULT_PORT = 5027
DEFAULT_HOST = "0.0.0.0"
DEFAULT_THREADS = 4
WINDOW_TITLE = "CPSC Production Office Inventory"
HEALTH_MAGIC = "cpsc-production-inventory"
SERVER_IDENT = "CPSC Inventory"

# Database watchdog: how often the running system checks MySQL, and how long
# to wait between restart attempts when it has stopped answering.
DB_WATCH_INTERVAL = 10
DB_RESTART_RETRY = 30

DEFAULT_CONFIG = {
    "port": DEFAULT_PORT,
    "host": DEFAULT_HOST,
    "threads": DEFAULT_THREADS,
    "open_browser": True,
    "manage_mysql": "auto",
    "stop_mysql_on_exit": True,
}


def _project_roots():
    """Return (frozen, code dir, state dir).

    Frozen (PyInstaller): code lives in _MEIPASS, writable state beside the
    .exe.  Source tree: this file sits in scripts/, so the project root is
    one level above it.
    """
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.executable)))
        state = os.path.dirname(os.path.abspath(sys.executable))
    else:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        state = base
    return bool(getattr(sys, "frozen", False)), os.path.abspath(base), os.path.abspath(state)


FROZEN, BASE_DIR, STATE_DIR = _project_roots()
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))

INSTANCE_DIR = os.path.join(STATE_DIR, "instance")
LOGS_DIR = os.path.join(STATE_DIR, "logs")
BACKUP_ROOT = os.path.join(STATE_DIR, "backups", "db")
CONFIG_PATH = os.path.join(INSTANCE_DIR, "launcher_config.json")
TOKEN_PATH = os.path.join(INSTANCE_DIR, "launcher.token")
PID_PATH = os.path.join(INSTANCE_DIR, "launcher.pid")
MYSQL_MARKER = os.path.join(INSTANCE_DIR, "mysql_started_by_cpsc")


# --------------------------------------------------------------------------
# Installed-bundle detection (CPSC Inventory Setup.exe)
# --------------------------------------------------------------------------
# The installer drops deploy.ini next to App.py:
#     [deploy]
#     engine = sqlite
#     db_path = C:\ProgramData\CPSC Inventory\data\cpsc.db
# The engine switch must reach the environment before core.db (and App.py)
# is first imported, which is why this runs at module import, not in main().
DEPLOY_INI = os.path.join(BASE_DIR, "deploy.ini")


def _apply_deploy_file():
    try:
        if not os.path.exists(DEPLOY_INI):
            return
        import configparser
        # Bytes, not text: the installer (and Notepad) can leave this file in
        # the ANSI code page, which a strict UTF-8 read would reject - and a
        # rejected deploy.ini silently falls back to MySQL mode.
        with open(DEPLOY_INI, "rb") as fh:
            raw = fh.read()
        if raw.startswith(b"\xef\xbb\xbf"):
            raw = raw[3:]
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("latin-1")
        parser = configparser.ConfigParser()
        parser.read_string(text)
        engine = (parser.get("deploy", "engine", fallback="") or "").strip().lower()
        db_path = (parser.get("deploy", "db_path", fallback="") or "").strip()
        if engine:
            os.environ.setdefault("DB_ENGINE", engine)
        if db_path:
            os.environ.setdefault("DB_PATH", db_path)
    except Exception:
        pass


_apply_deploy_file()


def _sqlite_mode():
    return (os.environ.get("DB_ENGINE") or "").strip().lower() in ("sqlite", "sqlite3")


for _path in (BASE_DIR, SCRIPTS_DIR):
    if _path not in sys.path:
        sys.path.insert(0, _path)

log = logging.getLogger("cpsc.launcher")


# --------------------------------------------------------------------------
# Small file / probe helpers
# --------------------------------------------------------------------------

def _ensure_dirs():
    for folder in (INSTANCE_DIR, LOGS_DIR):
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError:
            pass


def _ensure_stdio():
    """pythonw.exe has no console; keep prints and tracebacks out of limbo."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    _ensure_dirs()
    stream = None
    try:
        stream = open(os.path.join(LOGS_DIR, "launcher.log"), "a",
                      encoding="utf-8", buffering=1)
    except OSError:
        stream = None

    class _Sink(object):
        def write(self, _data):
            return 0

        def flush(self):
            pass

        def isatty(self):
            return False

        def reconfigure(self, **_kwargs):
            pass

    if stream is None:
        stream = _Sink()
    if sys.stdout is None:
        sys.stdout = stream
    if sys.stderr is None:
        sys.stderr = stream


def _write_text(path, text):
    try:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return True
    except OSError as err:
        log.warning("could not write %s: %s", path, err)
        return False


def _read_text(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def _remove_file(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _as_int(value, fallback, low, high):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return fallback
    return max(low, min(high, number))


def _as_bool(value, fallback):
    if isinstance(value, bool):
        return value
    text = str(value or "").strip().lower()
    if text in ("1", "true", "yes", "on"):
        return True
    if text in ("0", "false", "no", "off"):
        return False
    return fallback


# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------

def load_config():
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
            stored = json.load(fh)
        if isinstance(stored, dict):
            for key in DEFAULT_CONFIG:
                if key in stored:
                    cfg[key] = stored[key]
    except (OSError, ValueError):
        pass
    return cfg


def save_default_config():
    """Create the editable config file once; never overwrite user edits."""
    if os.path.exists(CONFIG_PATH):
        return
    _ensure_dirs()
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as fh:
            json.dump(DEFAULT_CONFIG, fh, indent=2)
            fh.write("\n")
    except OSError as err:
        log.warning("could not create %s: %s", CONFIG_PATH, err)


def build_config(args):
    cfg = load_config()

    env_port = os.environ.get("CPSC_PORT", "").strip()
    env_host = os.environ.get("CPSC_HOST", "").strip()
    if env_port:
        cfg["port"] = env_port
    if env_host:
        cfg["host"] = env_host

    if args.port is not None:
        cfg["port"] = args.port
    if args.host:
        cfg["host"] = args.host
    if args.lan:
        cfg["host"] = "0.0.0.0"
    if args.threads is not None:
        cfg["threads"] = args.threads
    if args.no_browser:
        cfg["open_browser"] = False
    if args.manage_mysql:
        cfg["manage_mysql"] = args.manage_mysql
    if args.no_stop_mysql:
        cfg["stop_mysql_on_exit"] = False

    host = str(cfg.get("host") or DEFAULT_HOST).strip() or DEFAULT_HOST
    if not host.startswith("[") and ":" in host:
        host = host.split(":", 1)[0]  # tolerate "host:port" pasted from a URL
    cfg["host"] = host
    cfg["port"] = _as_int(cfg.get("port"), DEFAULT_PORT, 1, 65535)
    cfg["threads"] = _as_int(cfg.get("threads"), DEFAULT_THREADS, 1, 32)
    cfg["manage_mysql"] = "auto" if str(cfg.get("manage_mysql")).lower() == "auto" else "never"
    cfg["open_browser"] = _as_bool(cfg.get("open_browser"), True)
    cfg["stop_mysql_on_exit"] = _as_bool(cfg.get("stop_mysql_on_exit"), True)
    return cfg


# --------------------------------------------------------------------------
# Network probes
# --------------------------------------------------------------------------

def health_probe(port, timeout=2.0):
    """Return the health JSON only when the magic proves it is OUR server."""
    url = "http://127.0.0.1:%d/__cpsc/health" % port
    try:
        with urlrequest.urlopen(url, timeout=timeout) as resp:
            if resp.getcode() != 200:
                return None
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None
    if isinstance(data, dict) and data.get("magic") == HEALTH_MAGIC:
        return data
    return None


def port_answers(port, host="127.0.0.1", timeout=0.8):
    """True when something accepts TCP connections, ours or not."""
    try:
        sock = socket.create_connection((host, port), timeout=timeout)
    except OSError:
        return False
    try:
        sock.close()
    except OSError:
        pass
    return True


def lan_address():
    """Best-effort LAN IPv4 for the banner; no packets are actually sent."""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
        finally:
            sock.close()
    except OSError:
        return ""


def request_stop(port, timeout=4.0, stop_mysql=None):
    """POST the token to /__cpsc/shutdown. Returns a short status word.

    `stop_mysql` carries the STOP CLI's own choice to the running launcher,
    whose start-time config would otherwise always win: False means "leave
    MySQL alone", True means "stop it if our marker is present". None keeps
    whatever the running launcher was started with.
    """
    token = _read_text(TOKEN_PATH)
    if not token:
        return "no_token"
    url = "http://127.0.0.1:%d/__cpsc/shutdown" % port
    if stop_mysql is not None:
        url += "?stop_mysql=%d" % (1 if stop_mysql else 0)
    req = urlrequest.Request(
        url,
        data=b"",
        method="POST",
        headers={"X-CPSC-Token": token},
    )
    try:
        with urlrequest.urlopen(req, timeout=timeout) as resp:
            resp.read()
            return "ok" if resp.getcode() == 200 else "http_%d" % resp.getcode()
    except urlerror.HTTPError as err:
        return "http_%d" % err.code
    except Exception:
        return "unreachable"


# --------------------------------------------------------------------------
# Database gate
# --------------------------------------------------------------------------

def _mysql_running():
    """Read-only tasklist check; never starts or stops anything."""
    try:
        result = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq mysqld.exe", "/NH"],
            capture_output=True, text=True, timeout=15,
        )
        return "mysqld.exe" in (result.stdout or "").lower()
    except Exception:
        return False


def _db_is_local():
    try:
        from core.db import get_db_settings
        host = str((get_db_settings() or {}).get("host") or "").strip().lower()
    except Exception:
        return False
    return host in ("", "localhost", "127.0.0.1", "::1")


def _run_tool(relative_path):
    """Run a maintenance script in-process when frozen, else as a child.

    Returns (exit_code, combined_output).
    """
    path = os.path.join(BASE_DIR, relative_path)
    if not os.path.exists(path):
        return 3, "missing file: %s" % relative_path
    if FROZEN:
        import runpy
        try:
            runpy.run_path(path, run_name="__main__")
        except SystemExit as err:
            code = err.code
            return (0 if code is None else int(code) if isinstance(code, int) else 1), ""
        except Exception as err:
            return 1, "%s: %s" % (type(err).__name__, err)
        return 0, ""
    try:
        result = subprocess.run(
            [sys.executable, path],
            cwd=BASE_DIR, capture_output=True, text=True, timeout=240,
        )
        return result.returncode, (result.stdout or "") + (result.stderr or "")
    except subprocess.TimeoutExpired:
        return 1, "%s timed out" % relative_path
    except Exception as err:
        return 1, "%s: %s" % (type(err).__name__, err)


def ensure_database(cfg, status):
    """Make sure the database answers before App.py's import-time setup runs.

    SQLite (installed bundle): the probe opens the database file; there is no
    server to start. MySQL (office kit): probe -> already fine? done.  Cannot
    reach MySQL AND nothing is running AND the host is local AND we are
    allowed to manage MySQL -> start it via XAMPP's own script (marker
    written first).  Anything else (bad credentials, damaged grants, a remote
    host) is reported as-is and never papered over by starting servers.
    """
    from core.db import check_connection

    ok, message = check_connection()
    if ok:
        return True, message

    log.warning("database probe failed: %s", message)

    if _sqlite_mode():
        return False, message
    if str(cfg.get("manage_mysql")).lower() != "auto" or not _db_is_local():
        return False, message
    if "Cannot reach MySQL" not in message:
        return False, message

    running = _mysql_running()
    if not running and os.path.exists(MYSQL_MARKER):
        _remove_file(MYSQL_MARKER)  # MySQL died since we started it

    if running:
        status("MySQL is running but not answering yet - waiting up to 2 minutes ...")
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            time.sleep(2.0)
            ok, message = check_connection(timeout=4)
            if ok:
                return True, message
            if not _mysql_running():
                return False, message
        return False, message

    status("Starting MySQL (XAMPP) ...")
    _write_text(MYSQL_MARKER, "started by the CPSC launcher at %s\n"
                % time.strftime("%Y-%m-%d %H:%M:%S"))
    code, output = _run_tool(os.path.join("tools", "xampp", "start_mysql.py"))
    if code != 0:
        _remove_file(MYSQL_MARKER)
        tail = "\n".join((output or "").strip().splitlines()[-8:])
        return False, "MySQL could not be started.\n\n%s" % (tail or "no output")

    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        ok, message = check_connection(timeout=4)
        if ok:
            return True, message
        time.sleep(1.5)
    return False, message


# --------------------------------------------------------------------------
# Backups
# --------------------------------------------------------------------------

def _needs_startup_dump(hours=24):
    suffix = ".db" if _sqlite_mode() else ".sql"
    newest = 0.0
    try:
        for entry in os.scandir(BACKUP_ROOT):
            if entry.is_file() and entry.name.lower().endswith(suffix):
                newest = max(newest, entry.stat().st_mtime)
    except OSError:
        return True
    return (time.time() - newest) > hours * 3600


def _backup_module():
    import backup_db
    backup_db.BACKUP_DIR = BACKUP_ROOT
    return backup_db


def _sqlite_backup(quiet=True):
    """Copy the database file into backups/db with SQLite's own backup API.

    Using the API (not a file copy) captures a consistent snapshot even while
    Waitress threads are writing; keep the newest 10 snapshots.
    """
    import sqlite3

    from core.db import get_db_settings

    source = (get_db_settings() or {}).get("db_path") or ""
    if not source or not os.path.exists(source):
        raise RuntimeError("database file not found: %s" % source)
    os.makedirs(BACKUP_ROOT, exist_ok=True)
    dest = os.path.join(BACKUP_ROOT, "cpsc-%s.db" % time.strftime("%Y%m%d-%H%M%S"))
    src = sqlite3.connect(source, timeout=30)
    try:
        dst = sqlite3.connect(dest)
        try:
            with dst:
                src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
    snapshots = sorted(
        (entry for entry in os.scandir(BACKUP_ROOT)
         if entry.is_file() and entry.name.lower().startswith("cpsc-")
         and entry.name.lower().endswith(".db")),
        key=lambda entry: entry.stat().st_mtime, reverse=True)
    for stale in snapshots[10:]:
        try:
            os.remove(stale.path)
        except OSError:
            pass
    if not quiet:
        print("[launcher] database backup written: %s" % dest)
    return dest


def run_backup(quiet=True):
    try:
        if _sqlite_mode():
            _sqlite_backup(quiet=quiet)
            return True
        module = _backup_module()
        module.backup(quiet=quiet)
        return True
    except Exception:
        log.exception("database backup failed")
        return False


# --------------------------------------------------------------------------
# Dialog helpers (blocking messages when a window cannot be used)
# --------------------------------------------------------------------------

def _dialog_error(title, message, headless=False):
    log.error("%s: %s", title, message)
    print("[launcher] %s: %s" % (title, message))
    if headless:
        return
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(title, message, parent=root)
        root.destroy()
    except Exception:
        pass


# --------------------------------------------------------------------------
# The launcher session (server + optional window)
# --------------------------------------------------------------------------

class _Session(object):
    def __init__(self, cfg, args):
        self.cfg = cfg
        self.args = args
        self.port = cfg["port"]
        self.host = cfg["host"]
        self.server = None
        self.thread = None
        self.event = threading.Event()
        self.lock = threading.Lock()
        self.gui = None
        self.flask_app = None
        # Held while the database watchdog restarts MySQL, so a Stop & Exit
        # can never race a restart that is already in flight.
        self._db_lock = threading.Lock()
        self._watchdog = None

    # ---- server ---------------------------------------------------------

    def start_server(self):
        from App import app

        self.flask_app = app
        app.config["CPSC_SHUTDOWN_EVENT"] = self.event
        app.config.pop("CPSC_STOP_MYSQL", None)

        token = uuid.uuid4().hex
        _ensure_dirs()
        if not _write_text(TOKEN_PATH, token):
            return False, "The token file could not be written (%s)." % TOKEN_PATH
        _write_text(PID_PATH, "%d\n" % os.getpid())

        from waitress import create_server
        try:
            self.server = create_server(
                app, host=self.host, port=self.port,
                threads=self.cfg["threads"], ident=SERVER_IDENT,
            )
        except OSError as err:
            _remove_file(TOKEN_PATH)
            _remove_file(PID_PATH)
            return False, (
                "Port %d could not be opened (%s). Another program may have "
                "taken it a moment ago. Close the other program, or change the "
                "port in instance\\launcher_config.json." % (self.port, err)
            )

        self.port = int(getattr(self.server, "effective_port", self.port) or self.port)
        self.thread = threading.Thread(
            target=self.server.run, name="cpsc-waitress", daemon=True)
        self.thread.start()
        return True, ""

    def wait_for_health(self, seconds=30):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if self.thread is not None and not self.thread.is_alive():
                return None
            if health_probe(self.port, timeout=1.0):
                return True
            time.sleep(0.3)
        return None

    # ---- shutdown -------------------------------------------------------

    def request_shutdown(self):
        """Called on the main thread by the window, poll, or close handler."""
        if not self.lock.acquire(False):
            return
        try:
            # The stop CLI's choice (--no-stop-mysql / --all) arrives through the
            # shutdown request; pop it before the sleep so no stale value survives.
            mysql_override = None
            if self.flask_app is not None:
                mysql_override = self.flask_app.config.pop("CPSC_STOP_MYSQL", None)
            self.event.set()
            if self.gui is not None:
                # post() is safe from any thread; poll() paints it.
                self.gui.post("Stopping safely (requests are finishing) ...")
            log.info("graceful shutdown requested")
            time.sleep(0.8)  # let an HTTP shutdown response flush first

            server = self.server
            if server is not None:
                try:
                    server.close()
                except Exception:
                    log.exception("server.close failed")
                try:
                    dispatcher = getattr(server, "task_dispatcher", None)
                    if dispatcher is not None:
                        dispatcher.shutdown(cancel_pending=False, timeout=10)
                except Exception:
                    log.exception("task dispatcher shutdown failed")
                try:
                    from waitress import wasyncore
                    wasyncore.close_all(getattr(server, "_map", None) or {})
                except Exception:
                    log.exception("socket cleanup failed")
            if self.thread is not None and self.thread.is_alive():
                self.thread.join(timeout=5)

            if not self.args.no_backup:
                run_backup(quiet=True)
            self._stop_mysql_if_ours(mysql_override)
            _remove_file(PID_PATH)
            _remove_file(TOKEN_PATH)
            log.info("launcher stopped")
        finally:
            self.lock.release()
            if self.gui is not None:
                # The window may be on the Tk thread's own call stack or on a
                # worker; let poll() destroy it on the main thread.
                self.gui.post_destroy()

    def _stop_mysql_if_ours(self, override=None):
        """Stop MariaDB only when OUR marker says we started it.

        `override` is the stop CLI's own choice: True/False win over the
        launcher's start-time setting, None falls back to it. The marker gate
        always applies - MySQL we did not start is never touched.
        """
        if override is False:
            return
        if override is None and not self.cfg.get("stop_mysql_on_exit", True):
            return
        if not os.path.exists(MYSQL_MARKER):
            return
        # A watchdog restart may be in flight; let it finish first or the
        # system could leave behind a MySQL it had just started.
        acquired = self._db_lock.acquire(timeout=60)
        try:
            if not os.path.exists(MYSQL_MARKER):
                return
            code, output = _run_tool(os.path.join("tools", "xampp", "stop_mysql.py"))
            if code == 0:
                _remove_file(MYSQL_MARKER)
            else:
                log.warning("stop_mysql exit %s: %s", code, (output or "").strip()[-400:])
        finally:
            if acquired:
                self._db_lock.release()

    # ---- database watchdog ---------------------------------------------

    def start_db_watchdog(self):
        """Keep the database alive for as long as this launcher serves.

        Someone stopping MySQL from Task Manager or the XAMPP Control Panel
        must not silently kill the inventory: the watchdog notices within
        seconds, says so in the window, and starts MySQL again (only when
        this launcher may manage a local database).
        """
        if self._watchdog is not None:
            return
        if self.flask_app is not None:
            self.flask_app.config["CPSC_DB_OFFLINE"] = False
        self._watchdog = threading.Thread(
            target=self._watch_db, name="cpsc-db-watchdog", daemon=True)
        self._watchdog.start()

    def _set_db_flag(self, down):
        if self.flask_app is not None:
            self.flask_app.config["CPSC_DB_OFFLINE"] = bool(down)

    def _post_status(self, text):
        gui = self.gui
        if gui is not None:
            gui.post(text)
        else:
            print("[launcher] " + text)

    def _watch_db(self):
        from core.db import check_connection, reset_pool

        can_manage = (str(self.cfg.get("manage_mysql")).lower() == "auto"
                      and not _sqlite_mode() and _db_is_local())
        was_up = True  # the launcher proved the database before serving
        last_attempt = 0.0
        while not self.event.wait(DB_WATCH_INTERVAL):
            ok, message = check_connection(timeout=3)
            if ok:
                if not was_up:
                    was_up = True
                    reset_pool()
                    self._set_db_flag(False)
                    log.info("database reconnected")
                    self._post_status("Running. The database reconnected.")
                continue
            reset_pool()
            if was_up:
                was_up = False
                self._set_db_flag(True)
                log.warning("database went offline: %s", message)
            if not can_manage:
                if _sqlite_mode():
                    self._post_status("Database unavailable - check the data file ...")
                else:
                    self._post_status("Database offline - waiting for MySQL ...")
                continue
            if time.monotonic() - last_attempt < DB_RESTART_RETRY:
                continue
            if self.event.is_set():
                return
            last_attempt = time.monotonic()
            if not self._db_lock.acquire(False):
                continue
            try:
                if self.event.is_set():
                    return
                log.warning("restarting MySQL (it stopped while serving)")
                self._post_status("Database offline - restarting MySQL ...")
                _write_text(MYSQL_MARKER, "restarted by the CPSC launcher at %s\n"
                            % time.strftime("%Y-%m-%d %H:%M:%S"))
                code, output = _run_tool(
                    os.path.join("tools", "xampp", "start_mysql.py"))
                if code != 0:
                    tail = "\n".join((output or "").strip().splitlines()[-6:])
                    log.warning("watchdog MySQL start failed (exit %s): %s",
                                code, tail)
                    if not _mysql_running():
                        _remove_file(MYSQL_MARKER)
                    self._post_status("Database offline - retrying shortly ...")
            finally:
                self._db_lock.release()

    def startup_backup(self):
        if self.args.no_backup or not _needs_startup_dump():
            return

        def worker():
            run_backup(quiet=True)

        threading.Thread(target=worker, name="cpsc-backup", daemon=True).start()


# --------------------------------------------------------------------------
# Window
# --------------------------------------------------------------------------

# ----------------------------------------------------------------------
# Crisp window chrome helpers
# ----------------------------------------------------------------------

def _enable_dpi_awareness():
    """Render at the display's real DPI instead of letting Windows stretch a
    96-DPI bitmap; that stretch is what makes the window look blurry on
    laptops running at 125% or 150% scaling."""
    if os.name != "nt" or getattr(_enable_dpi_awareness, "done", False):
        return
    _enable_dpi_awareness.done = True
    try:
        import ctypes
        try:
            # 1 = system DPI aware.
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
            return
        except Exception:
            pass
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def _load_pil():
    try:
        from PIL import Image, ImageDraw, ImageFont, ImageTk
        return Image, ImageDraw, ImageFont, ImageTk
    except Exception:
        return None


_WIN_FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")


def _ttf(bold=False):
    path = os.path.join(_WIN_FONTS, "segoeuib.ttf" if bold else "segoeui.ttf")
    return path if os.path.exists(path) else None


def _shade(color, factor):
    """Scale an '#rrggbb' colour by factor (1.0 = unchanged)."""
    try:
        value = color.lstrip("#")
        rgb = [int(value[i:i + 2], 16) for i in (0, 2, 4)]
        out = [max(0, min(255, int(round(c * factor)))) for c in rgb]
        return "#%02x%02x%02x" % tuple(out)
    except Exception:
        return color


def _widget_tree(widget):
    yield widget
    for child in widget.winfo_children():
        for item in _widget_tree(child):
            yield item


class _Button(object):
    """Rounded pill button drawn as a 4x supersampled image, so the corners
    and the label stay smooth at every DPI. Falls back to a canvas polygon
    when Pillow is not installed."""

    SS = 4

    def __init__(self, parent, text, command, width, height, fill, fg,
                 hover, border=None, bg="#ffffff",
                 font=("Segoe UI", 10, "bold"), dpi=96, disabled=None):
        import tkinter as tk
        self.text = text
        self.command = command
        self.width = max(1, int(width))
        self.height = max(1, int(height))
        self.bg = bg
        self.fill = fill
        self.fg = fg
        self.hover = hover
        self.border = border or fill
        self.disabled = disabled or ("#e8eef4", "#9aabba", "#d5e2ec")
        self.font = font
        self.dpi = float(dpi or 96)
        self.enabled = True
        self.hovered = False
        self.pressed = False
        self._pil = _load_pil()
        self._images = {}
        self._shape = None
        self._label = None
        self.canvas = tk.Canvas(parent, width=self.width, height=self.height,
                                bg=bg, highlightthickness=0, bd=0,
                                cursor="hand2")
        if self._pil:
            self._build_images()
            self._photo = self._images["normal"]
            self._item = self.canvas.create_image(
                self.width // 2, self.height // 2, image=self._photo)
        else:
            self._paint_polygon()
        self.canvas.bind("<Enter>", self._on_enter)
        self.canvas.bind("<Leave>", self._on_leave)
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)

    def _render(self, fill, fg, border):
        Image, ImageDraw, ImageFont, ImageTk = self._pil
        ss = self.SS
        w, h = self.width * ss, self.height * ss
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle([0, 0, w - 1, h - 1], radius=h // 2,
                               fill=fill, outline=border, width=ss)
        points = self.font[1] if len(self.font) > 1 else 10
        bold = "bold" in str(self.font[2]).lower() if len(self.font) > 2 else False
        px = max(ss, int(round(points * self.dpi / 72.0))) * ss
        font = None
        path = _ttf(bold=bold)
        if path:
            try:
                font = ImageFont.truetype(path, px)
            except Exception:
                font = None
        if font is None:
            font = ImageFont.load_default()
        draw.text((w // 2, h // 2 - ss), self.text, font=font, fill=fg,
                  anchor="mm")
        return ImageTk.PhotoImage(img.resize((self.width, self.height),
                                             Image.LANCZOS),
                                  master=self.canvas)

    def _build_images(self):
        self._images["normal"] = self._render(self.fill, self.fg, self.border)
        self._images["hover"] = self._render(self.hover, self.fg, self.border)
        self._images["pressed"] = self._render(_shade(self.hover, 0.93),
                                               self.fg, self.border)
        self._images["disabled"] = self._render(*self.disabled)

    def _paint_polygon(self):
        w, h = self.width, self.height
        r = h // 2
        pts = [r, 0, w - r, 0, w, 0, w, r, w, h - r, w, h, w - r, h,
               r, h, 0, h, 0, h - r, 0, r, 0, 0, r, 0]
        self._shape = self.canvas.create_polygon(
            pts, smooth=True, fill=self.fill, outline=self.border, width=1)
        self._label = self.canvas.create_text(
            w // 2, h // 2, text=self.text, fill=self.fg,
            font=("Segoe UI", max(8, h // 4), "bold"))

    def _paint(self):
        if self._pil:
            if not self.enabled:
                key = "disabled"
            elif self.pressed:
                key = "pressed"
            elif self.hovered:
                key = "hover"
            else:
                key = "normal"
            self._photo = self._images[key]
            self.canvas.itemconfigure(self._item, image=self._photo)
        elif self._shape is not None:
            self.canvas.itemconfigure(self._shape, fill=self._fill_now())
            self.canvas.itemconfigure(self._label, fill=self._fg_now())

    def _fill_now(self):
        if not self.enabled:
            return self.disabled[0]
        return self.hover if self.hovered else self.fill

    def _fg_now(self):
        return self.fg if self.enabled else self.disabled[1]

    def set_enabled(self, flag):
        self.enabled = bool(flag)
        self.hovered = False
        self.pressed = False
        self.canvas.configure(cursor="hand2" if flag else "arrow")
        self._paint()

    def _on_enter(self, _event=None):
        if self.enabled:
            self.hovered = True
            self._paint()

    def _on_leave(self, _event=None):
        if self.enabled:
            self.hovered = False
            self.pressed = False
            self._paint()

    def _on_press(self, _event=None):
        if self.enabled:
            self.pressed = True
            self._paint()

    def _on_release(self, _event=None):
        was = self.pressed
        self.pressed = False
        self._paint()
        if self.enabled and was and self.command is not None:
            self.command()


def _hide_console():
    """Hide the console window the Start shortcut runs under, so the startup
    commands never flash on the desktop. Headless runs keep their console."""
    if os.name != "nt":
        return
    try:
        import ctypes
        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd:
            ctypes.windll.user32.ShowWindow(hwnd, 0)
    except Exception:
        pass


def _play_splash_sound(path):
    if os.name != "nt" or not os.path.exists(path):
        return
    try:
        import winsound
        winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
    except Exception:
        pass


def _radial_glow(size, rgb, peak):
    """Soft round glow with alpha that falls to zero at the image border."""
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    steps = 56
    half = size / 2.0
    for i in range(steps):
        r = half * (steps - i) / steps
        alpha = int(peak * (i / float(steps)) ** 1.7)
        if alpha <= 0:
            continue
        draw.ellipse([half - r, half - r, half + r, half + r],
                     fill=rgb + (alpha,))
    return img


# --------------------------------------------------------------------------
# Theme (dark is the default so the window matches the splash)
# --------------------------------------------------------------------------

THEME_PATH = os.path.join(INSTANCE_DIR, "launcher_theme.txt")

_THEMES = {
    "dark": {
        "BG": "#0b1520", "CARD": "#101e2a", "BORDER": "#22384a",
        "NAVY": "#7cc4ea", "DEEP": "#eef5fb", "SKY": "#53c5f1",
        "SKY_HOVER": "#3fb4e2", "INK": "#dbe6f0", "MUTED": "#8ea6b8",
        "ACCENT_LINE": "#3f89b8", "CARD_HOVER": "#14283a",
        "GREEN": "#58c47e", "AMBER": "#dfaa5c", "RED": "#ef8a80",
        "DIVIDER": "#1b3042", "URL_HOVER": "#a9dcf7",
        "ICON_CARD": "#13293a", "ICON_CARD_HOVER": "#17374d",
        "ICON_HOVER": "#2aa8dd",
        "BADGE_BG": "#123a55", "BADGE_BG_HOVER": "#17496a",
        "BADGE_BORDER": "#1d537a",
        "BADGE_FG": "#9fd9f1", "BADGE_FG_HOVER": "#c9ecff",
        "CHIP_GREEN_BG": "#123420", "CHIP_RED_BG": "#361715",
        "CHIP_AMBER_BG": "#33260f",
        "CLOSE_HOVER": "#331715", "CLOSE_PRESS": "#3f1d1a",
        "CLOSE_BORDER": "#5a2b28", "CLOSE_BORDER_HOVER": "#7a3a36",
        "BTN_OFF_BG": "#152430", "BTN_OFF_FG": "#5f7488",
        "BTN_OFF_BORDER": "#23394b",
        "TOGGLE_TRACK": "#16303f", "TOGGLE_KNOB": "#dcebf6",
        "TOGGLE_TEXT": "#9fc0d6",
    },
    "light": {
        "BG": "#f4f9fc", "CARD": "#ffffff", "BORDER": "#dbe7ef",
        "NAVY": "#0d47a1", "DEEP": "#12314d", "SKY": "#53c5f1",
        "SKY_HOVER": "#3fb4e2", "INK": "#1d2a35", "MUTED": "#5f7488",
        "ACCENT_LINE": "#9fd9f1", "CARD_HOVER": "#eff8ff",
        "GREEN": "#1e7b3c", "AMBER": "#a8661a", "RED": "#b3261e",
        "DIVIDER": "#e2ecf3", "URL_HOVER": "#0b63b8",
        "ICON_CARD": "#eaf6fd", "ICON_CARD_HOVER": "#d3eefc",
        "ICON_HOVER": "#2aa8dd",
        "BADGE_BG": "#e1f3fe", "BADGE_BG_HOVER": "#cdebfb",
        "BADGE_BORDER": "#bfe3f7",
        "BADGE_FG": "#0d47a1", "BADGE_FG_HOVER": "#0b3f8f",
        "CHIP_GREEN_BG": "#e7f5ec", "CHIP_RED_BG": "#fbe9e7",
        "CHIP_AMBER_BG": "#fdf1de",
        "CLOSE_HOVER": "#fdeeee", "CLOSE_PRESS": "#f8dedb",
        "CLOSE_BORDER": "#e7b4b2", "CLOSE_BORDER_HOVER": "#d98f8a",
        "BTN_OFF_BG": "#e8eef4", "BTN_OFF_FG": "#9aabba",
        "BTN_OFF_BORDER": "#d5e2ec",
        "TOGGLE_TRACK": "#e2eef7", "TOGGLE_KNOB": "#ffffff",
        "TOGGLE_TEXT": "#5f7488",
    },
}

_SPLASH_THEMES = {
    "dark": {
        "bg_top": (6, 21, 38), "bg_bot": (10, 49, 84),
        "glow": (30, 120, 190), "glow_peak": 34,
        "halo": (120, 205, 255), "halo_peak": 70,
        "sky": (0x53, 0xC5, 0xF1),
        "name": (255, 255, 255), "sub": (0x9F, 0xE0, 0xFF),
        "cap": (0x4E, 0x86, 0xAD), "divider": (0x9F, 0xE0, 0xFF, 130),
        "flare": (255, 255, 255), "fade": (0, 0, 0),
    },
    "light": {
        "bg_top": (247, 251, 254), "bg_bot": (201, 229, 245),
        "glow": (150, 205, 240), "glow_peak": 40,
        "halo": (130, 200, 240), "halo_peak": 55,
        "sky": (0x1E, 0x88, 0xC7),
        "name": (0x12, 0x31, 0x4D), "sub": (0x0D, 0x47, 0xA1),
        "cap": (0x6C, 0x88, 0x9D), "divider": (0x0D, 0x47, 0xA1, 110),
        "flare": (255, 255, 255), "fade": (255, 255, 255),
    },
}


def load_launcher_theme():
    try:
        with open(THEME_PATH, "r", encoding="ascii") as fh:
            value = fh.read().strip().lower()
        if value in _THEMES:
            return value
    except OSError:
        pass
    return "dark"


def save_launcher_theme(theme):
    if theme not in _THEMES:
        return
    try:
        _ensure_dirs()
        with open(THEME_PATH, "w", encoding="ascii") as fh:
            fh.write(theme)
    except OSError:
        pass


class _Splash(object):
    """Borderless blue splash shown while the launcher starts: a rotating
    arc loader over a deep-navy gradient, a CPSC medallion reveal with a soft
    chime, then the system name. The staff launcher shows the same 3.2 s
    timeline in green."""

    W, H = 620, 400
    SS = 2
    TOTAL_MS = 3200

    def __init__(self, theme="dark"):
        import tkinter as tk
        from PIL import Image, ImageDraw, ImageFont, ImageTk
        self.tk = tk
        self.Image = Image
        self.ImageDraw = ImageDraw
        self.ImageFont = ImageFont
        self.ImageTk = ImageTk
        self.theme = theme if theme in _SPLASH_THEMES else "dark"
        pal = _SPLASH_THEMES[self.theme]
        self.pal = pal
        self.SKY = pal["sky"]

        bg_hex = "#%02x%02x%02x" % pal["bg_top"]
        _enable_dpi_awareness()
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.configure(bg=bg_hex)
        self.dpi = max(96.0, float(self.root.winfo_fpixels("1i")))
        self.scl = self.dpi / 96.0
        self.w = self._S(self.W)
        self.h = self._S(self.H)
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        self.root.geometry("%dx%d+%d+%d" % (
            self.w, self.h, (sw - self.w) // 2, (sh - self.h) // 3))
        self.canvas = tk.Canvas(self.root, width=self.w, height=self.h,
                                bg=bg_hex, highlightthickness=0, bd=0)
        self.canvas.pack()
        self._item = self.canvas.create_image(0, 0, anchor="nw")
        self.photo = None
        self._alpha_cache = {}
        self._frame_no = 0
        self._prep()
        self._start = time.time()
        self._chimed = False
        self.root.after(16, self._tick)
        self.root.mainloop()

    def _S(self, value):
        return int(round(value * self.scl))

    def _prep(self):
        Image, ImageDraw = self.Image, self.ImageDraw
        ss = self.SS
        w2, h2 = self.w * ss, self.h * ss
        self.w2, self.h2 = w2, h2

        # Vertical gradient with a soft glow behind the logo.
        pal = self.pal
        bg = Image.new("RGB", (w2, h2))
        d = ImageDraw.Draw(bg)
        top, bot = pal["bg_top"], pal["bg_bot"]
        for y in range(h2):
            t = y / (h2 - 1)
            d.line([(0, y), (w2, y)],
                   fill=tuple(int(top[i] + (bot[i] - top[i]) * t)
                              for i in range(3)))
        self.bg = bg.convert("RGBA")

        self.cx2 = w2 // 2
        self.cy2 = self._S(158) * ss

        glow_r = self._S(260) * ss
        glow = _radial_glow(glow_r * 2, pal["glow"], pal["glow_peak"])
        self.bg.alpha_composite(glow, (self.cx2 - glow_r, self.cy2 - glow_r))

        halo_r = self._S(160) * ss
        self.halo = _radial_glow(halo_r * 2, pal["halo"], pal["halo_peak"])
        self.halo_r = halo_r
        # Full-strength halo baked into a copy of the background: once the
        # reveal finishes, every frame starts from this plate instead of
        # resampling and compositing the halo again.
        halo_final = self.halo.resize((halo_r * 2, halo_r * 2), Image.BILINEAR)
        self.bg_haloed = self.bg.copy()
        self.bg_haloed.alpha_composite(
            halo_final, (self.cx2 - halo_r, self.cy2 - halo_r))
        # Reveal fades the settled halo in; pre-masked opacity steps keep the
        # reveal window as cheap as the rest of the timeline.
        self.halo_steps = []
        for i in range(8):
            q = i / 7.0
            step = halo_final.copy()
            step.putalpha(step.getchannel("A").point(
                lambda v: int(v * q)))
            self.halo_steps.append(step)

        # Medallion at its largest animated size, plus every reveal size
        # pre-resampled. Resampling per frame was the main source of the
        # splash stutter; the reveal now just picks a ready image.
        self.med_base = None
        path = os.path.join(BASE_DIR, "static", "img", "splash_logo.png")
        if os.path.exists(path):
            try:
                img = Image.open(path).convert("RGBA")
                side = int(self._S(196) * 1.08 * ss)
                self.med_base = img.resize((side, side), Image.LANCZOS)
            except Exception:
                self.med_base = None
        self.med_cache = []
        self.med_by_side = {}
        if self.med_base is not None:
            base_w = self.med_base.width
            for i in range(27):
                m_side = max(2, int(round(base_w * (0.55 + 0.02 * i))))
                if m_side in self.med_by_side:
                    continue
                med = self.med_base.resize((m_side, m_side), Image.LANCZOS)
                self.med_cache.append((m_side, med))
                self.med_by_side[m_side] = med

        self.f_name = self._font(("seguisb.ttf", "segoeuib.ttf", "segoeui.ttf"), 14.5)
        self.f_sub = self._font(("segoeuib.ttf", "segoeui.ttf"), 8.5)
        self.f_cap = self._font(("segoeuib.ttf", "segoeui.ttf"), 7.5)

        self.name_layer = self._crop_layer(self._text_layer(
            "CPSC PRODUCTION OFFICE INVENTORY", self.f_name, pal["name"],
            self._S(268) * ss, self._S(0.6) * ss))
        sub_raw = self._text_layer(
            "ADMIN LAUNCHER", self.f_sub,
            pal["sub"], self._S(299) * ss, self._S(3.4) * ss)
        cap_raw = self._text_layer(
            "STARTING THE ADMIN LAUNCHER", self.f_cap,
            pal["cap"], self._S(372) * ss, self._S(2.2) * ss, alpha=1.0)

        # Divider above the role line, baked into the sub layer.
        d = ImageDraw.Draw(sub_raw)
        cx = self.cx2
        half = self._S(26) * ss
        d.line([(cx - half, self._S(287) * ss),
                (cx + half, self._S(287) * ss)],
               fill=pal["divider"],
               width=max(1, self._S(1.3) * ss))
        self.sub_layer = self._crop_layer(sub_raw)
        self.cap_layer = self._crop_layer(cap_raw)

        # The sheen band is a white gradient clipped to the medallion circle,
        # built once here; each frame only moves the ready image across.
        self.sheen = None
        if self.med_base is not None:
            side = self.med_base.width
            band_w = max(4, int(self._S(46) * ss))
            stripe = Image.new("L", (band_w, side), 0)
            sd = ImageDraw.Draw(stripe)
            for sx in range(band_w):
                k = sx / float(max(1, band_w - 1))
                sd.line([(sx, 0), (sx, side - 1)],
                        fill=int(120 * (1.0 - abs(k * 2 - 1))))
            wide = side * 2 + band_w
            padded = Image.new("L", (wide, side), 0)
            padded.paste(stripe, (side, 0))
            mask = Image.new("L", (wide, side), 0)
            ImageDraw.Draw(mask).ellipse(
                [side, 0, side + side - 1, side - 1], fill=255)
            padded = Image.composite(padded, Image.new("L", (wide, side), 0),
                                     mask)
            band = Image.new("RGBA", (wide, side), (255, 255, 255, 0))
            band.putalpha(padded)
            self.sheen = (band, side, band_w)

    def _font(self, names, points):
        px = max(8, int(round(points * self.dpi / 72.0)) * self.SS)
        for name in names:
            path = os.path.join(_WIN_FONTS, name)
            if os.path.exists(path):
                try:
                    return self.ImageFont.truetype(path, px)
                except Exception:
                    pass
        return self.ImageFont.load_default()

    def _text_layer(self, text, font, color, y, spacing, alpha=1.0):
        Image, ImageDraw = self.Image, self.ImageDraw
        layer = Image.new("RGBA", (self.w2, self.h2), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        widths = [d.textlength(ch, font=font) for ch in text]
        total = sum(widths) + spacing * (len(text) - 1)
        x = (self.w2 - total) / 2.0
        for ch, cw in zip(text, widths):
            d.text((x, y), ch, font=font, fill=color + (int(255 * alpha),),
                   anchor="la")
            x += cw + spacing
        return layer

    def _crop_layer(self, layer):
        bbox = layer.getbbox()
        if bbox is None:
            return {"img": None, "xy": (0, 0)}
        return {"img": layer.crop(bbox), "xy": (bbox[0], bbox[1])}

    def _med_for(self, scale):
        target = self.med_base.width * scale
        best = self.med_cache[0]
        for entry in self.med_cache:
            if abs(entry[0] - target) < abs(best[0] - target):
                best = entry
        return best[1]

    def _paste_alpha(self, img, layer, opacity, dy=0):
        if opacity <= 0.004:
            return
        lyr = layer["img"]
        if lyr is None:
            return
        x0, y0 = layer["xy"]
        dest = (x0, int(y0 + dy))
        if opacity >= 0.996:
            img.alpha_composite(lyr, dest)
            return
        # Quantised alpha variants are cached; the layers never change, so
        # each frame costs one small composite instead of a full-frame
        # point() pass.
        q = int(opacity * 48) / 48.0
        if q <= 0.0:
            return
        key = (id(lyr), q)
        cached = self._alpha_cache.get(key)
        if cached is None:
            cached = lyr.copy()
            cached.putalpha(cached.getchannel("A").point(
                lambda v: int(v * q)))
            if len(self._alpha_cache) > 160:
                self._alpha_cache.clear()
            self._alpha_cache[key] = cached
        img.alpha_composite(cached, dest)

    def _frame(self, t):
        Image, ImageDraw = self.Image, self.ImageDraw
        ss = self.SS
        halo_settled = self.bg_haloed is not None and t >= 1650
        img = (self.bg_haloed if halo_settled else self.bg).copy()
        d = ImageDraw.Draw(img)
        cx, cy = self.cx2, self.cy2
        speed_scale = ss

        def seg(a, b):
            if t <= a:
                return 0.0
            if t >= b:
                return 1.0
            return (t - a) / float(b - a)

        def ease_out(x):
            inv = 1.0 - x
            return 1.0 - inv * inv * inv

        def ease_back(x):
            c1 = 1.70158
            c3 = c1 + 1.0
            p = x - 1.0
            return 1.0 + c3 * p * p * p + c1 * p * p

        intro = seg(0, 220)
        outro = seg(2900, 3200)
        load_fade = 1.0 - seg(1180, 1380)

        # Orbiting particles during the loader phase.
        import math
        for i in range(10):
            phase = i * 0.6283 + t * 0.00055 * (1 + (i % 3) * 0.4)
            rr = self._S(74 + (i % 5) * 11) * ss
            px = cx + math.cos(phase) * rr
            py = cy + math.sin(phase) * rr * 0.62
            ps = self._S(1.6 + (i % 3) * 0.5) * ss * 1.4
            d.ellipse([px - ps, py - ps, px + ps, py + ps],
                      fill=self.SKY + (int(90 * load_fade),))

        # Rotating arcs that contract into the logo.
        contract = seg(1180, 1400)
        if contract < 1.0:
            ring_r = self._S(104) * ss * (1.0 - contract)
            if ring_r > 2:
                box = [cx - ring_r, cy - ring_r, cx + ring_r, cy + ring_r]
                for speed, sweep, alpha in ((1.15, 96, 235),
                                            (-0.8, 58, 150),
                                            (0.55, 38, 85)):
                    start = (t / 1000.0) * speed * 360.0
                    d.arc(box, start, start + sweep,
                          fill=self.SKY + (alpha,),
                          width=max(ss, int(self._S(2.6) * ss)))
                pulse = (self._S(4) + self._S(1.6) * math.sin(t / 180.0)) * ss
                d.ellipse([cx - pulse, cy - pulse, cx + pulse, cy + pulse],
                          fill=self.SKY + (int(200 * load_fade),))

        # Flare ring at the reveal.
        flare = seg(1220, 1720)
        if 0.0 < flare < 1.0:
            fr = (self._S(56) + self._S(96) * ease_out(flare)) * ss
            d.ellipse([cx - fr, cy - fr, cx + fr, cy + fr],
                      outline=self.pal["flare"] + (int(90 * (1.0 - flare)),),
                      width=max(ss, int(self._S(1.3) * ss)))

        # Medallion reveal with a soft halo and a slight overshoot.
        reveal = seg(1200, 1650)
        if reveal > 0.0 and not halo_settled:
            alpha = min(1.0, reveal * 1.4)
            img.alpha_composite(
                self.halo_steps[int(round(alpha * 7))],
                (cx - self.halo_r, cy - self.halo_r))

        if reveal > 0.0:
            if self.med_base is not None:
                scale = 0.55 + 0.45 * ease_back(reveal)
                op = min(1.0, seg(1200, 1360))
                if op < 0.996:
                    med = self._med_for(scale).copy()
                    med.putalpha(med.getchannel("A").point(
                        lambda v: int(v * op)))
                    img.alpha_composite(med, (cx - med.width // 2,
                                              cy - med.height // 2))
                else:
                    med = self._med_for(scale)
                    img.alpha_composite(med, (cx - med.width // 2,
                                              cy - med.height // 2))

                # Sheen sweep across the medallion.
                sheen = seg(2250, 2750)
                if 0.0 < sheen < 1.0 and self.sheen is not None:
                    band, full_side, band_w = self.sheen
                    bx = -band_w + int((full_side + band_w * 2) * sheen)
                    img.alpha_composite(
                        band, (cx - full_side // 2 + bx - full_side,
                               cy - full_side // 2))

        # Name, role line and loader caption.
        name_in = seg(1650, 2080)
        if name_in > 0:
            self._paste_alpha(img, self.name_layer, name_in,
                              (1.0 - ease_out(name_in)) * self._S(10) * ss)
        sub_in = seg(1920, 2320)
        if sub_in > 0:
            self._paste_alpha(img, self.sub_layer, sub_in * 0.95,
                              (1.0 - ease_out(sub_in)) * self._S(8) * ss)
        cap_in = min(seg(90, 420), load_fade)
        if cap_in > 0:
            self._paste_alpha(img, self.cap_layer, cap_in)

        # Fade from the theme colour at the start and back to it at the end,
        # so the reveal and the window that follows are one continuous tone.
        black = max(1.0 - intro, outro)
        if black > 0:
            d.rectangle([0, 0, self.w2, self.h2],
                        fill=self.pal["fade"] + (int(255 * black),))
        # BOX is an exact 2:1 area average - the same anti-aliased result as
        # the supersample, at a fraction of LANCZOS's per-frame cost.
        return img.resize((self.w, self.h), Image.BOX)

    def _tick(self):
        t = int((time.time() - self._start) * 1000)
        if not self._chimed and t >= 1230:
            self._chimed = True
            _play_splash_sound(os.path.join(BASE_DIR, "static", "audio",
                                            "splash_chime.wav"))
        if t >= self.TOTAL_MS + 60:
            try:
                self.root.destroy()
            except Exception:
                pass
            return
        try:
            img = self._frame(t)
            self.photo = self.ImageTk.PhotoImage(img, master=self.root)
            self.canvas.itemconfigure(self._item, image=self.photo)
        except Exception:
            pass
        # Absolute schedule: lateness never accumulates, so the timeline runs
        # at 60 fps instead of stuttering as Tk's timer drifts.
        self._frame_no += 1
        due = self._frame_no * 16
        delay = int(due - (time.time() - self._start) * 1000)
        self.root.after(max(1, delay), self._tick)


def _run_splash(theme="dark"):
    """Show the splash; silently skip it when Pillow or Tk is unavailable."""
    if _load_pil() is None:
        return
    _Splash(theme)


class _Window(object):
    # Colours come from _THEMES; dark is the default so the window matches
    # the splash, and the toggle in the header switches both for good.
    def __init__(self, session, on_stop, theme=None):
        self.session = session
        self.on_stop = on_stop
        import tkinter as tk
        self.tk = tk
        # Status lines posted by background threads are drained on the main
        # thread in poll(); tkinter widgets are never touched off-thread.
        self._status_queue = queue.Queue()
        self.ready = False
        self.theme = theme if theme in _THEMES else load_launcher_theme()
        self._last_status = "Starting ..."
        self._ready_args = None
        self.exit_code = 0
        self.destroyed = False
        self._stop_requested = False
        self._apply_palette()
        _enable_dpi_awareness()
        # No explicit AppUserModelID: it made Windows show the python icon
        # in the taskbar instead of the CPSC icon painted on the window.
        self.root = tk.Tk()
        self.root.title(WINDOW_TITLE)
        self.root.configure(bg=self.BG)
        self.root.resizable(False, False)
        self.root.protocol("WM_DELETE_WINDOW", self._close)
        # Real DPI: pixel values below are scaled by this, while fonts are in
        # points and scale themselves, so the window is crisp and larger on
        # a high-DPI laptop instead of a stretched bitmap.
        self.dpi = max(96.0, float(self.root.winfo_fpixels("1i")))
        self.scl = self.dpi / 96.0
        self._pil = _load_pil()
        import tkinter.font as tkfont
        self._url_font = tkfont.Font(family="Consolas", size=13,
                                     weight="bold")
        self._url_hover_font = tkfont.Font(family="Consolas", size=13,
                                           weight="bold", underline=True)
        self._status_font = tkfont.Font(family="Segoe UI", size=11)
        self._icon()
        self._build()
        # Size to the content so larger DPI/font metrics can never clip the
        # footer button; 720 logical px is the minimum width.
        self.root.update_idletasks()
        width = max(self._S(720), self.root.winfo_reqwidth())
        height = self.root.winfo_reqheight()
        self._center(width, height)
        # The Start shortcut runs via "start "" pythonw ..." under a console
        # that is hidden (WindowStyle 1); force the window to the front so a
        # hidden console host can never swallow it.
        try:
            self.root.state("normal")
            self.root.deiconify()
            self.root.lift()
            self.root.focus_force()
        except Exception:
            pass
        # Paint the first frame now; the boot thread starts right after this
        # returns and must never leave a black rectangle where the window is.
        try:
            self.root.update_idletasks()
            self.root.update()
        except Exception:
            pass

    def _apply_palette(self):
        for key, value in _THEMES[self.theme].items():
            setattr(self, key, value)

    def set_theme(self, theme):
        """Switch both launcher themes; the choice is remembered and is also
        handed to the browser when a card is opened."""
        theme = theme if theme in _THEMES else "dark"
        if theme == self.theme:
            return
        self.theme = theme
        self._apply_palette()
        save_launcher_theme(theme)
        self.root.configure(bg=self.BG)
        for child in list(self.root.winfo_children()):
            child.destroy()
        self._build()
        if self._ready_args is not None:
            self.ready = True
            self._update_urls()
            self.stop_btn.set_enabled(True)
            self._apply_card_cursor(self.local_card)
            self._apply_card_cursor(self.lan_card)
        self.status(self._last_status)
        self.root.update_idletasks()

    def _icon(self):
        ico = os.path.join(BASE_DIR, "static", "img", "cpsc_app.ico")
        png = os.path.join(BASE_DIR, "static", "img", "cpsc_app_256.png")
        if os.path.exists(ico):
            try:
                self.root.iconbitmap(default=ico)
                self.root.iconbitmap(ico)
            except Exception:
                pass
        # iconphoto is what the taskbar actually shows: the .ico is PNG
        # compressed, which Tk's iconbitmap cannot always read.
        try:
            from PIL import Image, ImageTk
            if os.path.exists(png):
                self._app_icon = ImageTk.PhotoImage(
                    Image.open(png), master=self.root)
                self.root.iconphoto(True, self._app_icon)
        except Exception:
            pass

    def _build_theme_toggle(self, parent):
        tk = self.tk
        S = self._S
        self.toggle = tk.Canvas(parent, width=S(118), height=S(24), bg=self.BG,
                                highlightthickness=0, bd=0, cursor="hand2")
        self.toggle.pack(side="right")
        self._draw_theme_toggle()
        self.toggle.bind(
            "<Button-1>",
            lambda _e: self.set_theme(
                "light" if self.theme == "dark" else "dark"))

    def _draw_theme_toggle(self):
        c = self.toggle
        c.delete("all")
        S = self._S
        dark = self.theme == "dark"
        c.create_text(S(68), S(12), text="DARK" if dark else "LIGHT",
                      fill=self.TOGGLE_TEXT, font=("Segoe UI", 8, "bold"),
                      anchor="e")
        x0, y0 = S(74), S(1)
        w, h = S(44), S(22)
        r = h // 2
        c.create_oval(x0, y0, x0 + r * 2, y0 + h, fill=self.TOGGLE_TRACK,
                      outline=self.BORDER)
        c.create_oval(x0 + w - r * 2, y0, x0 + w, y0 + h,
                      fill=self.TOGGLE_TRACK, outline=self.BORDER)
        c.create_rectangle(x0 + r, y0, x0 + w - r, y0 + h,
                           fill=self.TOGGLE_TRACK, outline="")
        c.create_line(x0 + r, y0, x0 + w - r, y0, fill=self.BORDER)
        c.create_line(x0 + r, y0 + h - 1, x0 + w - r, y0 + h - 1,
                      fill=self.BORDER)
        kd = S(17)
        kx = x0 + (w - S(2) - kd if dark else S(2))
        c.create_oval(kx, y0 + S(2), kx + kd, y0 + S(2) + kd,
                      fill=self.TOGGLE_KNOB, outline=self.BORDER)

    def _S(self, value):
        """Logical pixels -> screen pixels at the current DPI."""
        return int(round(value * self.scl))

    def _center(self, width, height):
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        left = max(0, (screen_w - width) // 2)
        top = max(0, (screen_h - height) // 3)
        self.root.geometry("%dx%d+%d+%d" % (width, height, left, top))

    def _build(self):
        tk = self.tk
        S = self._S
        outer = tk.Frame(self.root, bg=self.BG, padx=S(36), pady=S(28))
        outer.pack(fill="both", expand=True)

        head = tk.Frame(outer, bg=self.BG)
        head.pack(fill="x")
        tk.Label(head, text="SYSTEM STATUS", bg=self.BG, fg=self.NAVY,
                 font=("Segoe UI", 8, "bold")).pack(side="left")
        self._build_theme_toggle(head)

        tk.Label(outer, text=WINDOW_TITLE, bg=self.BG, fg=self.DEEP,
                 font=("Georgia", 21, "bold")).pack(anchor="w",
                                                    pady=(S(3), S(12)))

        status_row = tk.Frame(outer, bg=self.BG)
        status_row.pack(fill="x", pady=(0, S(18)))
        self.status_row = status_row
        dot_size = S(12)
        self.dot = tk.Canvas(status_row, width=dot_size, height=dot_size,
                             bg=self.BG, highlightthickness=0, bd=0)
        self.dot.pack(side="left", padx=(S(1), S(9)))
        self._dot_images = self._make_dot_images(dot_size)
        self._dot_item = self.dot.create_oval(1, 1, dot_size - 1,
                                              dot_size - 1, fill=self.AMBER,
                                              outline="")
        self._dot_img_item = self.dot.create_image(
            dot_size // 2, dot_size // 2, state="hidden")
        self.chip = tk.Label(status_row, bg=self.BG, bd=0, cursor="arrow")
        # The chip is packed first on the right so a long status line can
        # never push it off the row (the old order clipped it).
        self.chip.pack(side="right", padx=(S(12), 0))
        self.status_label = tk.Label(
            status_row, text="Starting ...", bg=self.BG, fg=self.INK,
            font=("Segoe UI", 11), anchor="w")
        self.status_label.pack(side="left", fill="x", expand=True)
        self._chip_images = self._make_chip_images()
        self._chip("STARTING", self.CHIP_AMBER_BG, self.AMBER, self.AMBER)

        tk.Frame(outer, bg=self.DIVIDER, height=S(1)).pack(fill="x",
                                                           pady=(0, S(18)))

        self.local_card = self._info_card(
            outer, "THIS COMPUTER", "pc",
            "Click this card to open the inventory on this PC.",
            badge="Open Inventory")
        self.lan_card = self._info_card(
            outer, "STAFF ON THIS NETWORK", "net",
            "Staff PCs on the same network open this address.")

        tk.Frame(outer, bg=self.BG).pack(fill="both", expand=True)

        footer = tk.Frame(outer, bg=self.BG)
        footer.pack(fill="x", pady=(S(14), 0))
        self.stop_btn = _Button(
            footer, "Stop & Exit", self._close, S(180), S(46),
            fill=self.CARD, fg=self.RED, hover=self.CLOSE_HOVER,
            border=self.CLOSE_BORDER, bg=self.BG,
            font=("Segoe UI", 11, "bold"), dpi=self.dpi,
            disabled=(self.BTN_OFF_BG, self.BTN_OFF_FG,
                      self.BTN_OFF_BORDER))
        self.stop_btn.canvas.pack(anchor="center")
        self.stop_btn.set_enabled(False)

    def _info_card(self, parent, eyebrow, kind, help_text, badge=None):
        tk = self.tk
        S = self._S
        card = tk.Frame(parent, bg=self.CARD, highlightbackground=self.BORDER,
                        highlightthickness=1)
        card.pack(fill="x", pady=(0, S(12)))
        inner = tk.Frame(card, bg=self.CARD, padx=S(18), pady=S(15))
        inner.pack(fill="x")

        size = S(50)
        icon = tk.Canvas(inner, width=size, height=size, bg=self.CARD,
                         highlightthickness=0, bd=0)
        icon.pack(side="left", padx=(0, S(14)))
        normal_icon, hover_icon = self._icon_images(kind, size)
        icon_item = None
        if normal_icon is not None:
            icon_item = icon.create_image(size // 2, size // 2,
                                          image=normal_icon)
        else:
            self._draw_icon_canvas(icon, kind, size)

        info = {"frame": card, "url": None, "kind": kind,
                "icon_canvas": icon, "icon_item": icon_item,
                "icons": (normal_icon, hover_icon),
                "badge": None, "badges": None, "badge_item": None,
                "after_id": None, "open_url": None}

        if badge:
            pair = self._badge_images(badge)
            if pair is not None:
                b_canvas = tk.Canvas(inner, bg=self.CARD,
                                     highlightthickness=0, bd=0,
                                     width=pair[0].width(),
                                     height=pair[0].height())
                info["badge_item"] = b_canvas.create_image(
                    pair[0].width() // 2, pair[0].height() // 2,
                    image=pair[0])
                info["badge"] = b_canvas
                info["badges"] = pair
                b_canvas.pack(side="right", padx=(S(10), 0))

        col = tk.Frame(inner, bg=self.CARD)
        col.pack(side="left", fill="x", expand=True)
        tk.Label(col, text=eyebrow, bg=self.CARD, fg=self.MUTED,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        url = tk.Label(col, text="-", bg=self.CARD, fg=self.NAVY,
                       font=self._url_font, anchor="w")
        url.pack(anchor="w", pady=(S(2), S(2)))
        tk.Label(col, text=help_text, bg=self.CARD, fg=self.MUTED,
                 font=("Segoe UI", 9), anchor="w").pack(anchor="w")
        info["url"] = url
        self._bind_card(info)
        return info

    # ---- card hover / click ---------------------------------------------

    def _bind_card(self, card):
        def enter(_event=None):
            if card["after_id"]:
                try:
                    self.root.after_cancel(card["after_id"])
                except Exception:
                    pass
                card["after_id"] = None
            self._hover_card(card, True)

        def leave(_event=None):
            if card["after_id"]:
                return
            card["after_id"] = self.root.after(
                45, lambda: self._hover_card(card, False))

        def click(_event=None):
            target = card.get("open_url") or str(
                card["url"].cget("text") or "").strip()
            if self.ready and target.lower().startswith("http"):
                self._open_url(target)

        for widget in _widget_tree(card["frame"]):
            widget.bind("<Enter>", enter, add="+")
            widget.bind("<Leave>", leave, add="+")
            widget.bind("<Button-1>", click, add="+")

    def _hover_card(self, card, on):
        card["after_id"] = None
        target = str(card["url"].cget("text") or "")
        clickable = self.ready and target.lower().startswith("http")
        if on and not clickable:
            return
        card["frame"].configure(
            highlightbackground=self.ACCENT_LINE if on else self.BORDER)
        for widget in _widget_tree(card["frame"]):
            try:
                if widget.cget("bg") in (self.CARD, self.CARD_HOVER):
                    widget.configure(
                        bg=self.CARD_HOVER if on else self.CARD)
            except Exception:
                pass
        try:
            card["url"].configure(
                font=self._url_hover_font if on else self._url_font,
                fg=self.URL_HOVER if on else self.NAVY)
        except Exception:
            pass
        icons = card.get("icons") or (None, None)
        if icons[0] is not None:
            card["icon_canvas"].itemconfigure(
                card["icon_item"], image=icons[1] if on else icons[0])
        badges = card.get("badges")
        if badges is not None:
            card["badge"].itemconfigure(
                card["badge_item"], image=badges[1] if on else badges[0])

    def _apply_card_cursor(self, card):
        target = str(card["url"].cget("text") or "")
        clickable = self.ready and target.lower().startswith("http")
        for widget in _widget_tree(card["frame"]):
            try:
                widget.configure(cursor="hand2" if clickable else "arrow")
            except Exception:
                pass

    # ---- generated images ------------------------------------------------

    def _make_chip_images(self):
        if self._pil is None:
            return {}
        Image, ImageDraw, ImageFont, ImageTk = self._pil
        specs = {
            "ONLINE": (self.CHIP_GREEN_BG, self.GREEN),
            "OFFLINE": (self.CHIP_RED_BG, self.RED),
            "STOPPING": (self.CHIP_RED_BG, self.RED),
            "STARTING": (self.CHIP_AMBER_BG, self.AMBER),
        }
        ss = 4
        px = max(ss, int(round(8 * self.dpi / 72.0))) * ss
        path = _ttf(bold=True)
        try:
            font = ImageFont.truetype(path, px) if path else ImageFont.load_default()
        except Exception:
            font = ImageFont.load_default()
        images = {}
        for label, (bg, fg) in specs.items():
            probe = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
            box = probe.textbbox((0, 0), label, font=font)
            pad_x = int(round(10 * self.scl)) * ss
            w = (box[2] - box[0]) + pad_x * 2
            # Same capsule height as the staff launcher's status chip.
            h = int(round(23 * self.scl)) * ss
            img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            draw.rounded_rectangle([0, 0, w - 1, h - 1], radius=h // 2,
                                   fill=bg)
            draw.text((w // 2, h // 2), label, font=font, fill=fg,
                      anchor="mm")
            images[label] = ImageTk.PhotoImage(
                img.resize((w // ss, h // ss), Image.LANCZOS),
                master=self.root)
        return images

    def _make_dot_images(self, px):
        if self._pil is None or px < 2:
            return {}
        Image, ImageDraw, ImageFont, ImageTk = self._pil
        ss = 4
        n = px * ss
        images = {}
        for key, color in (("amber", self.AMBER), ("green", self.GREEN),
                           ("red", self.RED)):
            img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
            ImageDraw.Draw(img).ellipse([0, 0, n - 1, n - 1], fill=color)
            images[key] = ImageTk.PhotoImage(
                img.resize((px, px), Image.LANCZOS), master=self.root)
        return images

    def _icon_images(self, kind, px):
        if self._pil is None:
            return None, None
        Image, ImageDraw, ImageFont, ImageTk = self._pil
        ss = 4
        n = px * ss

        def build(stroke, circle):
            img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            draw.ellipse([0, 0, n - 1, n - 1], fill=circle)
            lw = max(ss, int(round(n * 0.045)))
            if kind == "net":
                cx = n // 2
                hub = (cx, int(n * 0.34))
                left = (int(n * 0.30), int(n * 0.68))
                right = (int(n * 0.70), int(n * 0.68))
                draw.line([hub, left], fill=stroke, width=lw)
                draw.line([hub, right], fill=stroke, width=lw)
                r_node = int(n * 0.09)
                for x, y in (hub, left, right):
                    draw.ellipse([x - r_node, y - r_node,
                                  x + r_node, y + r_node], fill=stroke)
            else:
                m = int(n * 0.26)
                draw.rounded_rectangle(
                    [m, int(n * 0.24), n - m, int(n * 0.60)],
                    radius=int(n * 0.05), outline=stroke, width=lw)
                draw.line([(n // 2, int(n * 0.60)), (n // 2, int(n * 0.74))],
                          fill=stroke, width=lw)
                draw.line([(int(n * 0.36), int(n * 0.76)),
                           (int(n * 0.64), int(n * 0.76))],
                          fill=stroke, width=lw)
            return ImageTk.PhotoImage(img.resize((px, px), Image.LANCZOS),
                                      master=self.root)

        return (build(self.NAVY, self.ICON_CARD),
                build(self.ICON_HOVER, self.ICON_CARD_HOVER))

    def _badge_images(self, text):
        if self._pil is None:
            return None
        Image, ImageDraw, ImageFont, ImageTk = self._pil
        ss = 4
        px = max(ss, int(round(9 * self.dpi / 72.0))) * ss
        path = _ttf(bold=True) or _ttf()
        try:
            font = ImageFont.truetype(path, px) if path else ImageFont.load_default()
        except Exception:
            font = ImageFont.load_default()
        probe = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
        box = probe.textbbox((0, 0), text, font=font)
        text_w, text_h = box[2] - box[0], box[3] - box[1]
        pad_x = int(round(13 * self.scl)) * ss
        chev = int(round(11 * self.scl)) * ss
        w = text_w + pad_x * 2 + chev
        h = max(text_h + int(round(9 * self.scl)) * ss,
                int(round(27 * self.scl)) * ss)

        def build(bg, fg, line):
            img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            draw.rounded_rectangle([0, 0, w - 1, h - 1], radius=h // 2,
                                   fill=bg, outline=line, width=ss)
            draw.text((pad_x, h // 2 - ss // 2), text, font=font, fill=fg,
                      anchor="lm")
            x = pad_x + text_w + chev // 2 + ss
            y = h // 2
            s = chev
            draw.line([(x - s // 4, y - s // 3), (x + s // 4, y),
                       (x - s // 4, y + s // 3)], fill=fg,
                      width=max(ss, ss * 2), joint="curve")
            return ImageTk.PhotoImage(
                img.resize((w // ss, h // ss), Image.LANCZOS),
                master=self.root)

        return (build(self.BADGE_BG, self.BADGE_FG, self.BADGE_BORDER),
                build(self.BADGE_BG_HOVER, self.BADGE_FG_HOVER,
                      self.ACCENT_LINE))

    def _draw_icon_canvas(self, icon, kind, size):
        # Fallback only used when Pillow is missing.
        k = size / 40.0
        icon.create_oval(0, 0, size - 1, size - 1, fill=self.ICON_CARD,
                         outline="")
        if kind == "net":
            icon.create_line(20 * k, 14 * k, 12 * k, 25 * k,
                             fill=self.NAVY, width=max(1, int(2 * k)))
            icon.create_line(20 * k, 14 * k, 28 * k, 25 * k,
                             fill=self.NAVY, width=max(1, int(2 * k)))
            icon.create_oval(16 * k, 10 * k, 24 * k, 18 * k,
                             fill=self.NAVY, outline="")
            icon.create_oval(9 * k, 22 * k, 16 * k, 29 * k,
                             fill=self.NAVY, outline="")
            icon.create_oval(24 * k, 22 * k, 31 * k, 29 * k,
                             fill=self.NAVY, outline="")
        else:
            icon.create_rectangle(10 * k, 10 * k, 30 * k, 25 * k,
                                  outline=self.NAVY, width=max(1, int(2 * k)))
            icon.create_line(20 * k, 25 * k, 20 * k, 29 * k,
                             fill=self.NAVY, width=max(1, int(2 * k)))
            icon.create_line(14 * k, 30 * k, 26 * k, 30 * k,
                             fill=self.NAVY, width=max(1, int(2 * k)))

    # ---- public helpers -------------------------------------------------

    def _shorten_status(self, text):
        """Keep the one-line status inside the space the chip leaves free."""
        if not text:
            return text
        try:
            avail = self.status_label.winfo_width() - 4
        except Exception:
            avail = 0
        if avail < 80:
            avail = self._S(540)
        try:
            if self._status_font.measure(text) <= avail:
                return text
            cut = text
            while cut and self._status_font.measure(cut + " ...") > avail:
                cut = cut[:-1].rstrip()
            return (cut + " ...") if cut else "..."
        except Exception:
            return text

    def status(self, text):
        self._last_status = text
        self.status_label.configure(text=self._shorten_status(text))
        low = (text or "").lower()
        if low.startswith("running"):
            self._chip("ONLINE", self.CHIP_GREEN_BG, self.GREEN, self.GREEN)
        elif low.startswith("database"):
            self._chip("OFFLINE", self.CHIP_RED_BG, self.RED, self.RED)
        elif low.startswith("stopping"):
            self._chip("STOPPING", self.CHIP_RED_BG, self.RED, self.RED)
        elif low.startswith("starting"):
            self._chip("STARTING", self.CHIP_AMBER_BG, self.AMBER, self.AMBER)
        # update() (not just update_idletasks) so the window is actually
        # painted while the threaded boot works - this is what kept it black
        # after the splash in the old synchronous boot.
        try:
            self.root.update_idletasks()
            self.root.update()
        except Exception:
            pass

    def _chip(self, label, bg, fg, dot):
        key = "green" if dot == self.GREEN else (
            "red" if dot == self.RED else "amber")
        dot_image = (self._dot_images or {}).get(key)
        if dot_image is not None:
            self.dot.itemconfigure(self._dot_item, state="hidden")
            self.dot.itemconfigure(self._dot_img_item, image=dot_image,
                                   state="normal")
        else:
            self.dot.itemconfigure(self._dot_img_item, state="hidden")
            self.dot.itemconfigure(self._dot_item, fill=dot, state="normal")
        image = (self._chip_images or {}).get(label)
        if image is not None:
            self.chip.configure(image=image, text="")
        else:
            self.chip.configure(image="", text=label, bg=bg, fg=fg,
                                font=("Segoe UI", 8, "bold"), padx=9, pady=2)

    def _update_urls(self):
        if self._ready_args is None:
            return
        port, host = self._ready_args
        theme_q = "?theme=" + self.theme
        local = "http://127.0.0.1:%d/login" % port
        self.local_card["url"].configure(text=local, fg=self.NAVY)
        self.local_card["open_url"] = local + theme_q
        if host == "0.0.0.0":
            lan = lan_address()
            if lan:
                lan_url = "http://%s:%d/login" % (lan, port)
                self.lan_card["url"].configure(text=lan_url, fg=self.NAVY)
                self.lan_card["open_url"] = lan_url + theme_q
            else:
                self.lan_card["url"].configure(
                    text="Network address not available", fg=self.MUTED)
                self.lan_card["open_url"] = None
        else:
            self.lan_card["url"].configure(
                text="This computer only", fg=self.MUTED)
            self.lan_card["open_url"] = None

    def set_ready(self, port, host):
        self._ready_args = (port, host)
        self.status("Running. The database is safe to use.")
        self._update_urls()
        self.ready = True
        self.stop_btn.set_enabled(True)
        self._apply_card_cursor(self.local_card)
        self._apply_card_cursor(self.lan_card)
        self.root.update_idletasks()

    def set_booting(self):
        self.status("Starting ...")
        self.root.update()

    def pump(self):
        self.root.update()

    def post(self, text):
        """Thread-safe status update for the database watchdog."""
        if not self.destroyed:
            self._status_queue.put(text)

    def post_ready(self, port, host):
        if not self.destroyed:
            self._status_queue.put(("ready", port, host))

    def post_error(self, title, message, code=1):
        if not self.destroyed:
            self._status_queue.put(("error", title, message, code))

    def post_destroy(self):
        if not self.destroyed:
            self._status_queue.put(("destroy",))

    def dialog(self, title, message):
        if self.destroyed:
            return
        from tkinter import messagebox
        messagebox.showerror(title, message, parent=self.root)

    def _open_url(self, target):
        text = str(target or "").strip()
        if not text.lower().startswith("http"):
            return
        try:
            import webbrowser
            webbrowser.open(text)
        except Exception:
            pass

    def _close(self):
        # One stray click must not take the system down for every staff PC.
        if self.ready and not self.session.event.is_set():
            from tkinter import messagebox
            if not messagebox.askyesno(
                    WINDOW_TITLE,
                    "Stop the inventory system for everyone?\n\n"
                    "Staff PCs will lose access until it is started again.\n\n"
                    + self._mysql_notice(),
                    parent=self.root, default="no", icon="warning"):
                return
        self.ready = False
        self.stop_btn.set_enabled(False)
        # Paint the stopping state now: the shutdown work blocks this thread.
        self.status("Stopping safely (requests are finishing) ...")
        self.on_stop()

    def _mysql_notice(self):
        # One honest line for the close dialog: say whether MySQL is ours to
        # stop, because other systems on this PC may share that MySQL.
        if _sqlite_mode():
            return ("This installation keeps its database in a single file "
                    "on this PC; it is kept when the system stops.")
        try:
            manage = str(
                self.session.cfg.get("manage_mysql") or "").lower() == "auto"
        except Exception:
            manage = False
        if manage and os.path.exists(MYSQL_MARKER):
            return ("MySQL was started by this launcher, so it will stop too. "
                    "Any other system using this MySQL loses its database "
                    "until MySQL is started again.")
        return ("MySQL was already running before this launcher, so it stays "
                "on and other systems keep their database.")

    def poll(self):
        if self.destroyed:
            return
        try:
            while True:
                item = self._status_queue.get_nowait()
                if isinstance(item, tuple):
                    kind = item[0]
                    if kind == "ready":
                        self.set_ready(item[1], item[2])
                    elif kind == "error":
                        self.exit_code = item[3]
                        self.dialog(item[1], item[2])
                        self.destroy()
                        return
                    elif kind == "destroy":
                        self.destroy()
                        return
                else:
                    self.status(item)
        except queue.Empty:
            pass
        except Exception:
            return
        if self.destroyed:
            return
        if self.session.event.is_set() and not self._stop_requested:
            self._stop_requested = True
            self.on_stop()
            if self.destroyed:
                return
        self.root.after(400, self.poll)

    def loop(self):
        self.root.after(400, self.poll)
        self.root.mainloop()

    def destroy(self):
        self.destroyed = True
        try:
            self.root.destroy()
        except Exception:
            pass


# --------------------------------------------------------------------------
# Modes
# --------------------------------------------------------------------------

def stop_command(cfg, headless):
    port = cfg["port"]
    info = health_probe(port)
    if info is None:
        if port_answers(port):
            _dialog_error(
                "CPSC Inventory",
                "Port %d is being used by another program, not CPSC Inventory. "
                "Nothing was stopped and nothing was changed." % port,
                headless=headless)
            return 2
        _remove_file(PID_PATH)
        _remove_file(TOKEN_PATH)
        if cfg.get("stop_mysql_on_exit", True) and os.path.exists(MYSQL_MARKER):
            # The app is already gone (crash or hard close), so nothing else
            # will stop the MariaDB we started. The marker proves it is ours.
            code, output = _run_tool(os.path.join("tools", "xampp", "stop_mysql.py"))
            if code == 0:
                _remove_file(MYSQL_MARKER)
                print("[launcher] MySQL started by this system was stopped.")
            else:
                log.warning("stop_mysql exit %s: %s", code, (output or "").strip()[-400:])
                print("[launcher] The app is not running, but MySQL started by "
                      "this system could not be stopped (exit %s)." % code)
        print("[launcher] CPSC Inventory is not running on port %d." % port)
        return 0

    if not _read_text(TOKEN_PATH):
        _dialog_error(
            "CPSC Inventory",
            "CPSC Inventory is running but its launcher token is missing, so "
            "this stop request cannot be verified. Use the Stop & Exit button "
            "in the app window instead.",
            headless=headless)
        return 1

    status = request_stop(port, stop_mysql=cfg.get("stop_mysql_on_exit", True))
    if status == "no_token":
        _dialog_error("CPSC Inventory", "The launcher token is missing; use the "
                      "Stop & Exit button in the app window.", headless=headless)
        return 1
    if status != "ok":
        _dialog_error(
            "CPSC Inventory",
            "The running app did not accept the stop request (%s). Nothing was "
            "force-closed. Use the Stop & Exit button in the app window." % status,
            headless=headless)
        return 1

    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        if health_probe(port, timeout=1.0) is None:
            break
        time.sleep(0.5)
    else:
        _dialog_error(
            "CPSC Inventory",
            "A stop request was sent but the server is still answering. It may "
            "still be writing its final backup; check the app window before "
            "trying anything else.",
            headless=headless)
        return 1

    # Health dies when the HTTP server closes, but the launcher still runs:
    # final backup, then (marker-gated) MySQL shutdown, then it removes
    # launcher.pid LAST. Only that file's disappearance means the PC is safe
    # to power off - the reason a user stops the system before shutdown.
    while time.monotonic() < deadline:
        if not os.path.exists(PID_PATH):
            print("[launcher] CPSC Inventory stopped cleanly.")
            return 0
        time.sleep(0.5)
    print("[launcher] The app server has stopped, but the launcher is still "
          "finishing its database backup/shutdown (instance/launcher.pid "
          "remains). Do not close this window or power off until it exits.")
    return 1


def _open_login(port, theme):
    url = "http://127.0.0.1:%d/login?theme=%s" % (port, theme)
    try:
        import webbrowser
        webbrowser.open(url)
    except Exception:
        pass


def run_launcher(cfg, args):
    session = _Session(cfg, args)
    theme = load_launcher_theme()

    # Already running? Open the browser and leave it alone.
    info = health_probe(session.port)
    if info:
        print("[launcher] already running (pid %s) on port %d" % (info.get("pid"), session.port))
        if cfg.get("open_browser"):
            _open_login(session.port, theme)
        return 0

    # Something that is NOT ours owns the port. Never adopt, never touch it.
    if port_answers(session.port):
        _dialog_error(
            WINDOW_TITLE,
            "Port %d is already used by another program (not CPSC Inventory).\n\n"
            "Nothing was started and nothing was changed. Close the other "
            "program, or set a different port in\n%s\n(for example 5031)."
            % (session.port, CONFIG_PATH),
            headless=args.headless)
        return 2

    headless = args.headless
    window = None
    if not headless:
        try:
            _run_splash(theme)
        except Exception as err:
            log.warning("splash skipped (%s)", err)
        try:
            window = _Window(session, session.request_shutdown, theme)
        except Exception as err:
            log.warning("window unavailable (%s); continuing without one", err)
            headless = True
    session.gui = window

    def status(text):
        if window is not None:
            window.post(text)
        else:
            print("[launcher] " + text)

    def fail(title, message, code):
        if window is not None:
            window.post_error(title, message, code)
        else:
            _dialog_error(title, message, headless=headless)
        return code

    def boot():
        # Database first: App.py runs schema checks at import time.
        ok, message = ensure_database(cfg, status)
        if not ok:
            return fail(
                WINDOW_TITLE,
                "The database is not ready, so the app was not started.\n\n%s"
                % message, 1)
        if session.event.is_set():
            return 0

        status("Starting the web server on port %d ..." % session.port)
        ok, message = session.start_server()
        if not ok:
            return fail(WINDOW_TITLE, message, 2)
        if session.event.is_set():
            return 0

        if not session.wait_for_health(30):
            return fail(
                WINDOW_TITLE,
                "The web server did not answer on port %d. Check "
                "logs\\app.log for details." % session.port, 1)

        session.startup_backup()
        session.start_db_watchdog()
        if window is not None:
            window.post_ready(session.port, session.host)
        if cfg.get("open_browser") and not headless:
            _open_login(session.port, theme)

        print("[launcher] serving on %s:%d" % (session.host, session.port))
        log.info("serving on %s:%d (pid %d)", session.host, session.port,
                 os.getpid())
        return 0

    if window is None:
        code = boot()
        if code:
            session.request_shutdown()
            return code
        try:
            while not session.event.wait(0.5):
                pass
        except KeyboardInterrupt:
            pass
        session.request_shutdown()
        return 0

    # The window is up and its event loop is running BEFORE the slow work
    # (MySQL start, schema checks, Waitress) begins, so Windows paints it and
    # the splash hands over to a finished window instead of a black rectangle.
    worker = threading.Thread(target=boot, name="cpsc-boot", daemon=True)
    worker.start()
    window.loop()
    code = window.exit_code
    if code:
        session.request_shutdown()
    return code


# --------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------

def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Run the CPSC Production Office Inventory with one click.")
    parser.add_argument("--port", type=int, default=None,
                        help="port to serve on (default 5027)")
    parser.add_argument("--host", default=None,
                        help="bind address (default 0.0.0.0 - staff PCs can "
                             "connect; use 127.0.0.1 for this computer only)")
    parser.add_argument("--lan", action="store_true",
                        help="listen on all interfaces (same as the default)")
    parser.add_argument("--threads", type=int, default=None,
                        help="Waitress worker threads (default 4)")
    parser.add_argument("--headless", action="store_true",
                        help="no window; runs until stopped from another shell")
    parser.add_argument("--no-browser", action="store_true",
                        help="do not open the browser automatically")
    parser.add_argument("--no-backup", action="store_true",
                        help="skip startup and shutdown database dumps")
    parser.add_argument("--no-stop-mysql", action="store_true",
                        help="leave MySQL running when the app stops")
    parser.add_argument("--manage-mysql", choices=("auto", "never"), default=None,
                        help="auto: start MySQL only when it is not running and "
                             "the database is local; never: only connect")
    parser.add_argument("--stop", action="store_true",
                        help="ask a running instance to stop, then exit")
    return parser.parse_args(argv)


def main(argv=None):
    if sys.version_info < MIN_PYTHON:
        sys.stderr.write("Python %d.%d or newer is required.\n" % MIN_PYTHON)
        return 1
    args = parse_args(argv)
    _ensure_stdio()
    if not args.headless:
        _hide_console()
    try:
        from core.logging_setup import configure_logging
        configure_logging()
    except Exception:
        logging.basicConfig(level=logging.INFO)

    missing = []
    required = [("flask", "flask"), ("waitress", "waitress")]
    if not _sqlite_mode():
        required.append(("mysql.connector", "mysql-connector-python"))
    for module, package in required:
        try:
            __import__(module)
        except Exception:
            missing.append(package)
    if missing:
        _dialog_error(
            WINDOW_TITLE,
            "These required packages are missing: %s\n\nRun "
            "\"Setup CPSC Inventory.bat\" once, then try again."
            % ", ".join(missing),
            headless=args.headless)
        return 1

    save_default_config()
    cfg = build_config(args)
    log.info("launcher start (frozen=%s, base=%s, state=%s, port=%s)",
             FROZEN, BASE_DIR, STATE_DIR, cfg["port"])

    if args.stop:
        return stop_command(cfg, headless=args.headless)
    return run_launcher(cfg, args)


if __name__ == "__main__":
    sys.exit(main())
