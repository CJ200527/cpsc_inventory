"""scripts/start_system.py — one-click start for the office deployment.

What a staff member does: double-click "CPSC Inventory.bat" (a shortcut to this
script). What happens:

  1. MySQL is confirmed up. If it is not, the script asks the Windows service
     for it, and failing that delegates to tools/xampp/start_mysql.py (the
     script that already knows about stale pid files and replication debris).
  2. A database backup is taken (scripts/backup_db.py), then repeated every
     hour while this window stays open.
  3. If nothing answers port 5000 yet, Waitress is started via
     scripts/run_production.py on 0.0.0.0:<port> so other PCs on the LAN can
     open it; output goes to logs/. If a server is ALREADY answering (someone
     left the window open, or it was started another way) it is adopted
     instead of double-starting — Windows allows two listeners on the same
     port and the browser would silently talk to the wrong one.
  4. The browser opens on http://127.0.0.1:<port>/login and the console prints
     the LAN address to hand to the other PCs.

Closing this window (Ctrl+C) stops the app server the script started. It
NEVER stops MySQL — that is stop_system.py's job, so a crash or a closed
console can not leave the database mid-write.

    python scripts\\start_system.py
    python scripts\\start_system.py --no-browser --port 5000
"""
import argparse
import os
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from core.db import get_db_settings  # noqa: E402

MYSQL_BIN_DIR = r"C:\xampp\mysql\bin"
START_MYSQL = os.path.join(PROJECT_ROOT, "tools", "xampp", "start_mysql.py")
RUN_PRODUCTION = os.path.join(PROJECT_ROOT, "scripts", "run_production.py")
BACKUP_SCRIPT = os.path.join(PROJECT_ROOT, "scripts", "backup_db.py")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")
SERVICE_NAMES = ("mysql", "CPSCMariaDB")
BACKUP_INTERVAL = 3600


# ---------------------------------------------------------------- utilities

def say(message):
    print(message, flush=True)


def port_answers(host="127.0.0.1", port=5000, timeout=0.5):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(timeout)
        return probe.connect_ex((host, port)) == 0


def login_answers(port, timeout=2.0):
    url = f"http://127.0.0.1:{port}/login"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return 200 <= response.status < 400
    except (urllib.error.URLError, OSError):
        return False


def lan_address():
    """The address other PCs should use. Best effort, never raises."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("8.8.8.8", 80))  # UDP connect sends no packets
            candidate = probe.getsockname()[0]
        if candidate and not candidate.startswith(("127.", "169.254.")):
            return candidate
    except OSError:
        pass
    try:
        for candidate in socket.gethostbyname_ex(socket.gethostname())[2]:
            if not candidate.startswith(("127.", "169.254.")):
                return candidate
    except OSError:
        pass
    return None


# ------------------------------------------------------------------- mysql

def mysql_answers(timeout=4):
    try:
        import mysql.connector
        settings = get_db_settings()
        conn = mysql.connector.connect(connect_timeout=timeout, **settings)
        try:
            cur = conn.cursor()
            cur.execute("SELECT 1")
            cur.fetchone()
            cur.close()
        finally:
            conn.close()
        return True
    except Exception:  # noqa: BLE001 - any failure means "not ready yet"
        return False


def service_exists(name):
    try:
        result = subprocess.run(["sc", "query", name], capture_output=True,
                                text=True, timeout=15)
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def start_service():
    for name in SERVICE_NAMES:
        if not service_exists(name):
            continue
        say(f"[start] starting the Windows service '{name}' ...")
        subprocess.run(["net", "start", name], capture_output=True, text=True,
                       timeout=120)
        for _ in range(30):
            if mysql_answers():
                return True
            time.sleep(2)
    return False


def ensure_mysql():
    if mysql_answers():
        say("[start] MySQL is up.")
        return True
    say("[start] MySQL is not answering - trying to start it.")
    if start_service() and mysql_answers():
        say("[start] MySQL started (Windows service).")
        return True
    if not os.path.isfile(START_MYSQL):
        say("[start] FAILED: MySQL is down and tools\\xampp\\start_mysql.py is missing.")
        return False
    say("[start] starting MySQL from C:\\xampp (standalone) ...")
    result = subprocess.run([sys.executable, START_MYSQL], cwd=PROJECT_ROOT)
    if result.returncode == 0 and mysql_answers():
        say("[start] MySQL started.")
        return True
    say("[start] FAILED: MySQL did not start.")
    say("[start] Open the XAMPP Control Panel, press Start on MySQL, and try again.")
    return False


# ---------------------------------------------------------------- backups

def run_backup(quiet=True):
    args = [sys.executable, BACKUP_SCRIPT]
    if quiet:
        args.append("--quiet")
    try:
        subprocess.run(args, cwd=PROJECT_ROOT, timeout=900)
    except (OSError, subprocess.SubprocessError) as err:
        say(f"[backup] skipped: {err}")


class BackupThread(threading.Thread):
    """Hourly dump while the launcher window is open."""

    def __init__(self):
        super().__init__(daemon=True)
        self._stop = threading.Event()

    def run(self):
        while not self._stop.wait(BACKUP_INTERVAL):
            say(f"[backup] hourly backup at {time.strftime('%H:%M')} ...")
            run_backup(quiet=True)

    def stop(self):
        self._stop.set()


# ---------------------------------------------------------------- server

def start_waitress(port, host):
    os.makedirs(LOG_DIR, exist_ok=True)
    log_path = os.path.join(LOG_DIR, "waitress.log")
    flags = 0
    if os.name == "nt":
        flags = subprocess.CREATE_NEW_PROCESS_GROUP
    log = open(log_path, "ab")
    args = [sys.executable, RUN_PRODUCTION, "--host", host, "--port", str(port)]
    say(f"[start] launching Waitress on {host}:{port} (log: logs\\waitress.log)")
    try:
        child = subprocess.Popen(args, cwd=PROJECT_ROOT, stdout=log, stderr=log,
                                 creationflags=flags)
    finally:
        log.close()
    return child


def wait_for_login(child, port, seconds=150):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if login_answers(port):
            return True
        if child.poll() is not None:
            return False
        time.sleep(1.5)
    return False


def stop_child(child):
    if child is None or child.poll() is not None:
        return
    say("[start] stopping the app server (MySQL keeps running) ...")
    try:
        if os.name == "nt":
            child.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            child.terminate()
    except OSError:
        pass
    try:
        child.wait(timeout=10)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait(timeout=10)


# ------------------------------------------------------------------- main

def banner(port, adopted):
    local = f"http://127.0.0.1:{port}/login"
    lan_ip = lan_address()
    lan = f"http://{lan_ip}:{port}/login" if lan_ip else "(no LAN address found)"
    line = "=" * 62
    say("")
    say(line)
    say("  CPSC Inventory is running" + ("  (existing server adopted)" if adopted else ""))
    say("")
    say(f"  This PC      : {local}")
    say(f"  Other PCs    : {lan}")
    say("")
    say("  Leave this window open while the office is using the system.")
    say("  Backups run every hour into  backups\\db\\  and the second drive.")
    say("  Press Ctrl+C to stop the app.  MySQL keeps running.")
    say(line)
    say("")


def main():
    parser = argparse.ArgumentParser(description="Start CPSC Inventory for the office.")
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--host", default="0.0.0.0",
                        help="bind address (0.0.0.0 = reachable on the LAN)")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--no-backup", action="store_true")
    args = parser.parse_args()

    if not ensure_mysql():
        return 1

    if not args.no_backup:
        say("[backup] taking a backup before starting ...")
        run_backup(quiet=False)

    adopted = port_answers(port=args.port)
    child = None
    if adopted:
        say(f"[start] port {args.port} is already answering - adopting the running server.")
    else:
        child = start_waitress(args.port, args.host)
        if not wait_for_login(child, args.port):
            say("[start] FAILED: the app did not answer /login within 150 seconds.")
            say("[start] Read logs\\waitress.log; the last lines name the cause.")
            stop_child(child)
            return 1

    backups = None
    if not args.no_backup:
        backups = BackupThread()
        backups.start()

    if not args.no_browser:
        webbrowser.open(f"http://127.0.0.1:{args.port}/login")
    banner(args.port, adopted)

    try:
        while True:
            time.sleep(1.0)
            if child is not None and child.poll() is not None:
                say(f"[start] the app server exited (code {child.returncode}).")
                say("[start] Read logs\\waitress.log for the reason.")
                if backups:
                    backups.stop()
                return 1
    except KeyboardInterrupt:
        say("")
        if backups:
            backups.stop()
        stop_child(child)
        say("[start] app stopped. MySQL is still running; "
            "use 'Stop CPSC Inventory.bat' to stop everything.")
        return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    sys.exit(main())
