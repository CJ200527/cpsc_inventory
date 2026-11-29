"""tools/xampp/start_mysql.py - start XAMPP's MySQL the way it survives this machine.

Why this exists: MariaDB copies its own error-log lines into `master-*.info`
files when a start has failed before. Once a few exist, every later start
aborts with "Failed to initialize multi master structures" - a silent death
right after "Server socket created" (seen twice on 2026-11-20). A stale
mysql.pid from a killed server blocks the start the same way. This script
clears both, then waits for a real MySQL handshake before saying PASS.

    python tools\\xampp\\start_mysql.py

Steps:
  1. if mysqld.exe is already running, only verify it answers,
  2. move any replication debris and a stale mysql.pid out of the data folder
     (into %TEMP%\\opencode, never deleted),
  3. start mysqld detached with XAMPP's my.ini,
  4. wait up to 90s for a real login round-trip.

Exit 0 only when the server answered a query. Starting from the XAMPP Control
Panel still works; this script is the repair-safe alternative for the day the
panel's start fails.

Environment overrides:
    DB_ROOT_USER / DB_ROOT_PASSWORD   admin credentials for the readiness probe
"""
import glob
import os
import shutil
import subprocess
import sys
import tempfile
import time

MYSQL_BIN_DIR = r"C:\xampp\mysql\bin"
DATA_DIR = r"C:\xampp\mysql\data"
INI_PATH = os.path.join(MYSQL_BIN_DIR, "my.ini")
LOG_PATH = os.path.join(DATA_DIR, "mysql_error.log")
ROOT_USER = (os.environ.get("DB_ROOT_USER") or "root").strip()
ROOT_PASSWORD = os.environ["DB_ROOT_PASSWORD"] if "DB_ROOT_PASSWORD" in os.environ else ""

# Files whose NAME is a copy of an old log line. MariaDB builds them on a
# failed start and then refuses to start while they exist.
DEBRIS_PATTERNS = ("master-*", "relay-log-*", "mysql-relay-bin-*",
                   "multi-master.info")
BACKUP_ROOT = os.path.join(tempfile.gettempdir(), "opencode")

DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200

_PROCESS_QUERY = (
    "Get-CimInstance Win32_Process -Filter \"Name='mysqld.exe'\" | "
    "ForEach-Object { [pscustomobject]@{ pid = $_.ProcessId } } | "
    "ConvertTo-Json -Compress"
)


def mysqld_pids():
    """PIDs of every running mysqld.exe (empty list when none)."""
    import json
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


def probe(timeout=5):
    """(ok, message) from one real login round-trip. Never raises."""
    try:
        import mysql.connector
    except ImportError:
        return False, "mysql-connector-python is not installed (pip install mysql-connector-python)"
    try:
        conn = mysql.connector.connect(
            host="127.0.0.1", port=3306, user=ROOT_USER, password=ROOT_PASSWORD,
            connect_timeout=timeout, read_timeout=timeout, write_timeout=timeout,
        )
        try:
            cur = conn.cursor()
            cur.execute("SELECT VERSION(), @@innodb_buffer_pool_size")
            version, pool = cur.fetchone()
            cur.close()
        finally:
            conn.close()
    except Exception as err:  # noqa: BLE001 - any failure means "not ready yet"
        return False, f"{getattr(err, 'errno', '')} {err}".strip()
    return True, f"{version}, buffer pool {int(pool) // 1048576} MB"


def clear_stale_pid():
    pid_file = os.path.join(DATA_DIR, "mysql.pid")
    if mysqld_pids():
        return False
    if os.path.exists(pid_file):
        os.remove(pid_file)
        print("[start-mysql] removed a stale mysql.pid")
        return True
    return False


def move_debris():
    """Move replication debris out of the data folder. Returns the count moved."""
    if mysqld_pids():
        return 0
    found = []
    for pattern in DEBRIS_PATTERNS:
        for path in glob.glob(os.path.join(DATA_DIR, pattern)):
            if os.path.isfile(path):
                found.append(path)
    if not found:
        return 0
    dest = os.path.join(BACKUP_ROOT, "repl_debris_" + time.strftime("%Y%m%d_%H%M%S"))
    os.makedirs(dest, exist_ok=True)
    for path in found:
        # Long names are truncated so the copy stays reachable from Explorer.
        shutil.move(path, os.path.join(dest, os.path.basename(path)[:180]))
    print(f"[start-mysql] moved {len(found)} replication file(s) to {dest}")
    return len(found)


def start_server():
    return subprocess.Popen(
        [os.path.join(MYSQL_BIN_DIR, "mysqld.exe"),
         "--defaults-file=" + INI_PATH, "--standalone"],
        cwd=MYSQL_BIN_DIR, close_fds=True,
        creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        stdin=subprocess.DEVNULL,
    )


def log_tail(lines=6):
    try:
        with open(LOG_PATH, "r", encoding="utf-8", errors="replace") as handle:
            return [row.rstrip() for row in handle.readlines()[-lines:]]
    except OSError:
        return []


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)

    pids = mysqld_pids()
    if pids:
        print(f"[start-mysql] mysqld.exe is already running as PID "
              f"{', '.join(str(p) for p in pids)} - checking it answers ...")
        ok, detail = probe()
        if ok:
            print(f"[start-mysql] PASS - MySQL answers ({detail}).")
            return 0
        print(f"[start-mysql] FAILED - the process is running but does not "
              f"answer ({detail}). End it in Task Manager, then run this again.")
        return 1

    clear_stale_pid()
    move_debris()

    print("[start-mysql] starting mysqld with XAMPP's my.ini ...")
    process = start_server()
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        time.sleep(1.5)
        if process.poll() is not None:
            print(f"[start-mysql] FAILED - mysqld exited with code "
                  f"{process.returncode} straight away.")
            for line in log_tail():
                print("    " + line)
            print("[start-mysql] Run this again; if it still fails, run "
                  "python tools\\xampp\\CHECK_SYSTEM.py and send me that output.")
            return 1
        ok, detail = probe(timeout=4)
        if ok:
            print(f"[start-mysql] PASS - MySQL is ready ({detail}).")
            return 0

    print("[start-mysql] FAILED - no answer after 90 seconds. Last log lines:")
    for line in log_tail():
        print("    " + line)
    return 1


if __name__ == "__main__":
    sys.exit(main())
