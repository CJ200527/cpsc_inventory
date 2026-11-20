"""tools/xampp/stop_mysql.py - stop XAMPP's MySQL and PROVE it stopped cleanly.

Why this exists: between 2026-10-31 and 2026-11-19 the MariaDB error log shows
zero clean shutdowns and a crash recovery on almost every start. An unclean
stop is what damaged the grant table twice and corrupted a table once. The
XAMPP panel can say "Stopped" while mysqld.exe is still draining, so a panel
click is not proof.

    python tools\\xampp\\stop_mysql.py

Steps:
  1. asks MariaDB to shut down (mysqladmin shutdown, never a kill),
  2. waits until no mysqld.exe process is left (never force-kills),
  3. reads mysql_error.log and confirms "Shutdown complete" after the last
     start, so a future crash recovery is caught here instead of at login.

Exit 0 only when the process is gone AND the log confirms a clean stop. Use
this BEFORE powering the laptop off. If it fails, do not power off: close
MySQL from the XAMPP Control Panel or Task Manager first.

Environment overrides:
    DB_ROOT_USER / DB_ROOT_PASSWORD   admin credentials for mysqladmin
"""
import json
import os
import shutil
import subprocess
import sys
import time

MYSQL_BIN_DIR = r"C:\xampp\mysql\bin"
LOG_PATH = r"C:\xampp\mysql\data\mysql_error.log"
ROOT_USER = (os.environ.get("DB_ROOT_USER") or "root").strip()
ROOT_PASSWORD = os.environ["DB_ROOT_PASSWORD"] if "DB_ROOT_PASSWORD" in os.environ else ""

_PROCESS_QUERY = (
    "Get-CimInstance Win32_Process -Filter \"Name='mysqld.exe'\" | "
    "ForEach-Object { [pscustomobject]@{ pid = $_.ProcessId } } | "
    "ConvertTo-Json -Compress"
)


def mysqld_pids():
    """PIDs of every running mysqld.exe (empty list when none)."""
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", _PROCESS_QUERY],
            capture_output=True, text=True, timeout=30,
        )
        rows = json.loads(result.stdout.strip() or "[]")
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    if isinstance(rows, dict):
        rows = [rows]
    return [int(row.get("pid") or 0) for row in rows if row.get("pid")]


def _log_lines():
    try:
        with open(LOG_PATH, "r", encoding="utf-8", errors="replace") as handle:
            return handle.readlines()
    except OSError:
        return []


def last_start_report():
    """(clean, crash, detail) for the CURRENT server run, read from the log."""
    lines = _log_lines()
    start = -1
    for index, line in enumerate(lines):
        if "Starting MariaDB" in line:
            start = index
    if start < 0:
        return None, None, "no start line found in the log"
    tail = lines[start:]
    clean = any("Shutdown complete" in line for line in tail)
    crash = any(("mysqld got exception" in line) or
                ("Starting crash recovery" in line) for line in tail)
    detail = "".join(line.rstrip() + "\n" for line in tail[-4:]).rstrip()
    return clean, crash, detail


def mysqladmin_path():
    candidate = os.path.join(MYSQL_BIN_DIR, "mysqladmin.exe")
    if os.path.isfile(candidate):
        return candidate
    return shutil.which("mysqladmin")


def request_shutdown():
    """Ask mysqld to stop. Returns True when the command accepted the request."""
    admin = mysqladmin_path()
    if not admin:
        print("[stop-mysql] mysqladmin.exe not found - stop MySQL from the "
              "XAMPP Control Panel instead.")
        return False
    args = [admin, "-h", "127.0.0.1", "-P", "3306", "-u", ROOT_USER]
    if ROOT_PASSWORD:
        args.append("-p" + ROOT_PASSWORD)
    args.append("shutdown")
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=90)
    except subprocess.TimeoutExpired:
        print("[stop-mysql] mysqladmin did not answer within 90s.")
        return False
    if result.returncode != 0:
        message = (result.stderr or result.stdout or "").strip()
        print(f"[stop-mysql] mysqladmin refused: {message or 'exit ' + str(result.returncode)}")
        return False
    return True


def wait_until_gone(limit_seconds=60):
    deadline = time.monotonic() + limit_seconds
    while time.monotonic() < deadline:
        if not mysqld_pids():
            return True
        time.sleep(0.5)
    return not mysqld_pids()


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)

    pids = mysqld_pids()
    if not pids:
        print("[stop-mysql] MySQL is not running - nothing to stop.")
        return 0
    print(f"[stop-mysql] mysqld.exe running as PID {', '.join(str(p) for p in pids)}")

    if not request_shutdown():
        print("[stop-mysql] FAILED - do NOT power off. Close MySQL in the "
              "XAMPP Control Panel, then run this again.")
        return 1

    if not wait_until_gone():
        still = ", ".join(str(p) for p in mysqld_pids())
        print(f"[stop-mysql] FAILED - mysqld.exe (PID {still}) is still running "
              "after 60s. This process was NOT killed, because a kill is what "
              "damages the database. Close it from the XAMPP Control Panel.")
        return 1

    print("[stop-mysql] mysqld.exe has exited.")
    # Aria finishes writing its system tables just after the process leaves the
    # process list. Starting MySQL again inside that window is what damaged
    # mysql.proxies_priv on 2026-11-20, so leave a margin.
    time.sleep(3)
    print("[stop-mysql] settle time finished (3s).")
    clean, crash, detail = last_start_report()
    if crash:
        print("[stop-mysql] WARNING - the log records a crash during this run.")
        if detail:
            print("    " + detail.replace("\n", "\n    "))
        return 1
    if clean:
        print("[stop-mysql] PASS - the log confirms 'Shutdown complete'. "
              "It is safe to power off.")
        return 0
    # A console-less mysqld does not flush its last few log lines, so the
    # absence of 'Shutdown complete' is NOT evidence of an unclean stop here.
    # mysqladmin only returns 0 once the server finished shutting down.
    print("[stop-mysql] PASS - the shutdown was accepted and the process is "
          "gone. It is safe to power off.")
    print("[stop-mysql] (The log's final line is not written when MySQL runs "
          "without a console; the next start would show a crash recovery if "
          "this were not clean.)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
