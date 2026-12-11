"""scripts/restore_backup.py — put a dump from backups/db back into MySQL.

This is the rehearsal script: run it once on a copy before handing the system
over, so nobody has to learn it during an emergency.

    python scripts\\restore_backup.py              # pick from a list
    python scripts\\restore_backup.py --latest     # newest dump, still asks to confirm
    python scripts\\restore_backup.py --latest --yes

Rules it enforces:
  * the app server must be STOPPED (the launcher's port, default 5027, free) —
    restoring under a live server would let clients write into a half-restored
    database,
  * a safety dump of the CURRENT data is taken before anything is overwritten
    (skipped only if the database is unreachable, which is the usual reason to
    restore at all),
  * typing RESTORE is required unless --yes is passed,
  * the dump is validated (contains CREATE TABLE) before it is used.

The dump was written with --databases, so it recreates and selects
production_inventory_db itself; the restore runs against the server, not a
single schema. mysql.exe is fed the file on stdin, so no shell redirection is
needed.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from core.db import get_db_settings  # noqa: E402

if getattr(sys, "frozen", False):
    STATE_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    STATE_DIR = PROJECT_ROOT

MYSQL_BIN_DIR = r"C:\xampp\mysql\bin"
BACKUP_DIR = os.path.join(STATE_DIR, "backups", "db")
CONFIG_PATH = os.path.join(STATE_DIR, "instance", "launcher_config.json")
DEFAULT_PORT = 5027
STAMP_RE = re.compile(r"_(\d{8}_\d{6})\.sql$")
KEY_TABLES = ("users", "products", "purchase_requests", "delivery", "iar",
              "withdraw", "return", "stock_movements")


def say(message):
    print(message, flush=True)


def configured_port():
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        port = int(data.get("port") or DEFAULT_PORT)
        if 1 <= port <= 65535:
            return port
    except (OSError, ValueError, TypeError):
        pass
    return DEFAULT_PORT


def port_answers(host="127.0.0.1", port=None, timeout=0.5):
    import socket
    if port is None:
        port = configured_port()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(timeout)
        return probe.connect_ex((host, port)) == 0


def mysql_tool(name):
    candidate = os.path.join(MYSQL_BIN_DIR, name)
    if os.path.isfile(candidate):
        return candidate
    import shutil
    return shutil.which(name)


def child_env(settings):
    env = os.environ.copy()
    if settings["password"]:
        env["MYSQL_PWD"] = settings["password"]
    else:
        env.pop("MYSQL_PWD", None)
    return env


def list_dumps():
    folder = Path(BACKUP_DIR)
    if not folder.is_dir():
        return []
    found = []
    for path in folder.glob("*.sql"):
        match = STAMP_RE.search(path.name)
        if not match:
            continue
        try:
            when = datetime.strptime(match.group(1), "%Y%m%d_%H%M%S")
        except ValueError:
            continue
        found.append((path, when))
    found.sort(key=lambda item: item[1], reverse=True)
    return found


def validate(path):
    try:
        if os.path.getsize(path) < 4096:
            return False, "file is too small to be a real dump"
        with open(path, "rb") as handle:
            head = handle.read(4 * 1024 * 1024)
    except OSError as err:
        return False, f"cannot read the file: {err}"
    if b"CREATE TABLE" not in head:
        return False, "no CREATE TABLE statement in the first 4 MB"
    return True, "ok"


def database_answers(settings):
    try:
        import mysql.connector
        conn = mysql.connector.connect(connect_timeout=4, **settings)
        conn.close()
        return True
    except Exception:  # noqa: BLE001
        return False


def take_safety_dump():
    import backup_db
    ok, message = backup_db.backup(quiet=False)
    if ok:
        say(f"[restore] safety dump written: {message}")
    else:
        say(f"[restore] WARNING - could not write a safety dump ({message}).")
        say("[restore] Continuing; the file you are restoring is the only copy in play.")
    return ok


def run_restore(settings, dump_path):
    tool = mysql_tool("mysql.exe") or mysql_tool("mysql")
    if not tool:
        return False, "mysql.exe not found (looked in C:\\xampp\\mysql\\bin and PATH)."
    args = [tool, "--host=" + settings["host"], "--port=" + str(settings["port"]),
            "--user=" + settings["user"], "--default-character-set=utf8mb4"]
    say(f"[restore] feeding {os.path.basename(dump_path)} into MySQL ...")
    try:
        with open(dump_path, "rb") as handle:
            result = subprocess.run(args, stdin=handle, stderr=subprocess.PIPE,
                                    env=child_env(settings), timeout=1800)
    except subprocess.TimeoutExpired:
        return False, "the restore did not finish within 30 minutes."
    except OSError as err:
        return False, f"could not run mysql.exe: {err}"
    if result.returncode != 0:
        message = (result.stderr or b"").decode("utf-8", "replace").strip()
        return False, f"mysql.exe refused: {message or 'exit ' + str(result.returncode)}"
    return True, "restored"


def report_counts(settings):
    try:
        import mysql.connector
        conn = mysql.connector.connect(**settings)
        cur = conn.cursor()
        parts = []
        for table in KEY_TABLES:
            try:
                cur.execute(f"SELECT COUNT(*) FROM `{table}`")
                parts.append(f"{table} {cur.fetchone()[0]}")
            except Exception:  # noqa: BLE001 - a table may legitimately be new
                parts.append(f"{table} ?")
        cur.close()
        conn.close()
        say("[restore] row counts now: " + " | ".join(parts))
    except Exception as err:  # noqa: BLE001
        say(f"[restore] could not read row counts back: {err}")


def choose(dumps, args):
    if args.latest:
        return dumps[0][0]
    say("")
    say("Available backups (newest first):")
    for index, (path, when) in enumerate(dumps, start=1):
        size_kb = path.stat().st_size / 1024
        say(f"  {index:>2}. {when:%Y-%m-%d %H:%M:%S}   {size_kb:>9.0f} KB   {path.name}")
    say("")
    try:
        raw = input(f"Restore which number (1-{len(dumps)}), or Enter to cancel: ").strip()
    except EOFError:
        return None
    if not raw:
        return None
    if not raw.isdigit() or not 1 <= int(raw) <= len(dumps):
        say("[restore] not a listed number - cancelled.")
        return None
    return dumps[int(raw) - 1][0]


def main():
    parser = argparse.ArgumentParser(description="Restore production_inventory_db from a backup.")
    parser.add_argument("--latest", action="store_true", help="use the newest dump")
    parser.add_argument("--file", help="restore this exact .sql file")
    parser.add_argument("--yes", action="store_true", help="skip the RESTORE confirmation")
    args = parser.parse_args()

    active_port = configured_port()
    if port_answers(port=active_port):
        say(f"[restore] REFUSED - the app is still running on port {active_port}.")
        say("[restore] Close the CPSC Inventory window (Ctrl+C), then run this again.")
        return 1

    settings = get_db_settings()
    if args.file:
        dump_path = os.path.abspath(args.file)
    else:
        dumps = list_dumps()
        if not dumps:
            say(f"[restore] no backups found in {BACKUP_DIR}.")
            return 1
        dump_path = choose(dumps, args)
    if not dump_path:
        say("[restore] cancelled.")
        return 0
    if not os.path.isfile(dump_path):
        say(f"[restore] file not found: {dump_path}")
        return 1

    ok, message = validate(dump_path)
    if not ok:
        say(f"[restore] REFUSED - {os.path.basename(dump_path)}: {message}")
        return 1

    say("")
    say(f"About to restore : {os.path.basename(dump_path)}")
    say(f"Into database    : {settings['database']} on {settings['host']}")
    say("Everything currently in that database will be REPLACED.")
    if not args.yes:
        try:
            answer = input('Type RESTORE to continue (anything else cancels): ').strip()
        except EOFError:
            answer = ""
        if answer != "RESTORE":
            say("[restore] cancelled - nothing was changed.")
            return 0

    if database_answers(settings):
        take_safety_dump()
    else:
        say("[restore] the database does not answer right now; "
            "the dump will recreate it if it is missing.")

    started = time.monotonic()
    ok, message = run_restore(settings, dump_path)
    if not ok:
        say(f"[restore] FAILED - {message}")
        return 1
    say(f"[restore] PASS in {time.monotonic() - started:.1f}s.")
    report_counts(settings)
    say("[restore] Start the system again with 'CPSC Inventory.bat'.")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    sys.exit(main())
