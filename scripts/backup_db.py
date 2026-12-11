"""scripts/backup_db.py — dump production_inventory_db into backups/db/.

Why this exists: an unclean shutdown damaged XAMPP's Aria grant tables twice
on this laptop. Credentials can be repaired; data cannot be re-created. A
dump is the only copy of the office's records that survives the database
being unreadable, so this script runs once when the launcher starts and
again when it closes (scripts/launcher.py calls backup() in-process, which
is also why it must stay importable: a frozen .exe cannot re-run itself
as a script).

    python scripts\\backup_db.py                    # dump + prune + mirror
    python scripts\\backup_db.py --no-mirror        # stay on this drive
    python scripts\\backup_db.py --keep-hours 72 --keep-days 21

What it does:
  1. runs XAMPP's mysqldump.exe (single transaction, routines, events,
     utf8mb4) against the credentials core.db resolved,
  2. writes to a .part file first, then verifies the file really contains
     CREATE TABLE statements before renaming it into place — a half-written
     file is never left looking like a backup,
  3. keeps every dump from the last 48 hours plus the newest dump of each of
     the last 14 days,
  4. copies new dumps to <other drive>:\\CPSC-Backups\\db when a second fixed
     drive with at least 1 GB free exists (keeps a disk failure from taking
     the database and its backups together).

Exit 0 only when a verified dump exists on disk. Nothing here touches the
live database beyond reading it.
"""
import argparse
import glob
import os
import re
import shutil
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

MYSQL_BIN_DIR = r"C:\xampp\mysql\bin"
BACKUP_DIR = os.path.join(PROJECT_ROOT, "backups", "db")
MIRROR_FOLDER = "CPSC-Backups"
MIRROR_MIN_FREE = 1024 ** 3
STAMP_FORMAT = "%Y%m%d_%H%M%S"
STAMP_RE = re.compile(r"_(\d{8}_\d{6})\.sql$")


def dump_name(database, when=None):
    return f"{database}_{(when or datetime.now()).strftime(STAMP_FORMAT)}.sql"


def mysqldump_path():
    candidate = os.path.join(MYSQL_BIN_DIR, "mysqldump.exe")
    if os.path.isfile(candidate):
        return candidate
    return shutil.which("mysqldump")


def child_env(settings):
    env = os.environ.copy()
    # MYSQL_PWD keeps the password off the command line (visible in Task Manager).
    if settings["password"]:
        env["MYSQL_PWD"] = settings["password"]
    else:
        env.pop("MYSQL_PWD", None)
    return env


def write_dump(settings, target, quiet=False):
    """Run mysqldump into target. Returns (ok, message)."""
    tool = mysqldump_path()
    if not tool:
        return False, "mysqldump.exe not found (looked in C:\\xampp\\mysql\\bin and PATH)."
    partial = target + ".part"
    args = [
        tool,
        "--host=" + settings["host"],
        "--port=" + str(settings["port"]),
        "--user=" + settings["user"],
        "--single-transaction",
        "--quick",
        "--routines",
        "--events",
        "--default-character-set=utf8mb4",
        "--databases",
        settings["database"],
    ]
    if not quiet:
        print(f"[backup] dumping {settings['database']} ...", flush=True)
    try:
        with open(partial, "wb") as handle:
            result = subprocess.run(args, stdout=handle, stderr=subprocess.PIPE,
                                    env=child_env(settings), timeout=600)
    except subprocess.TimeoutExpired:
        _unlink(partial)
        return False, "mysqldump did not finish within 10 minutes."
    except OSError as err:
        _unlink(partial)
        return False, f"could not run mysqldump: {err}"

    if result.returncode != 0:
        message = (result.stderr or b"").decode("utf-8", "replace").strip()
        _unlink(partial)
        return False, f"mysqldump refused: {message or 'exit ' + str(result.returncode)}"

    ok, message = verify_dump(partial)
    if not ok:
        _unlink(partial)
        return False, message
    os.replace(partial, target)
    size = os.path.getsize(target)
    return True, f"{os.path.basename(target)} ({size / 1024:.0f} KB)"


def verify_dump(path):
    """A real dump is big enough and names at least one table."""
    try:
        size = os.path.getsize(path)
        if size < 4096:
            return False, f"dump is only {size} bytes — the database may be empty or refusing."
        with open(path, "rb") as handle:
            head = handle.read(4 * 1024 * 1024)
    except OSError as err:
        return False, f"could not read the dump back: {err}"
    if b"CREATE TABLE" not in head:
        return False, "dump contains no CREATE TABLE statement — not a usable backup."
    return True, "ok"


def _unlink(path):
    try:
        if os.path.exists(path):
            os.remove(path)
    except OSError:
        pass


def prune(folder, keep_hours, keep_days, quiet=False):
    """Delete old dumps: keep the last N hours and the newest dump per day."""
    folder_path = Path(folder)
    if not folder_path.is_dir():
        return []
    stamped = []
    for path in folder_path.glob("*.sql"):
        match = STAMP_RE.search(path.name)
        if not match:
            continue
        try:
            when = datetime.strptime(match.group(1), STAMP_FORMAT)
        except ValueError:
            continue
        stamped.append((path, when))
    stamped.sort(key=lambda item: item[1])

    newest_by_day = {}
    for path, when in stamped:
        newest_by_day[when.date()] = (path, when)
    keep_day_set = set(sorted(newest_by_day)[-keep_days:]) if keep_days > 0 else set()

    now = datetime.now()
    removed = []
    for path, when in stamped:
        age_hours = (now - when).total_seconds() / 3600.0
        if age_hours <= keep_hours:
            continue
        if when.date() in keep_day_set and newest_by_day[when.date()][0] == path:
            continue
        try:
            path.unlink()
            removed.append(path.name)
        except OSError:
            continue
    if removed and not quiet:
        print(f"[backup] pruned {len(removed)} old dump(s) from {folder}")
    return removed


def _fixed_drives():
    try:
        import ctypes
        mask = ctypes.windll.kernel32.GetLogicalDrives()
    except Exception:  # noqa: BLE001 - non-Windows or restricted shell
        return []
    drives = []
    for index in range(26):
        if mask & (1 << index):
            root = chr(ord("A") + index) + ":\\"
            if ctypes.windll.kernel32.GetDriveTypeW(root) == 3:  # DRIVE_FIXED
                drives.append(root)
    return drives


def find_mirror_root():
    """A second fixed drive with >= 1 GB free, or None."""
    system_drive = (os.environ.get("SystemDrive") or "C:").upper() + "\\"
    for root in _fixed_drives():
        if root.upper() == system_drive:
            continue
        try:
            if shutil.disk_usage(root).free >= MIRROR_MIN_FREE:
                return root
        except OSError:
            continue
    return None


def mirror_newest(source_dir, keep_hours, keep_days, quiet=False):
    """Copy dumps missing on the mirror drive, then prune the mirror."""
    root = find_mirror_root()
    if not root:
        if not quiet:
            print("[backup] no second fixed drive with 1 GB free — mirror skipped.")
        return 0
    dest_dir = os.path.join(root, MIRROR_FOLDER, "db")
    os.makedirs(dest_dir, exist_ok=True)
    copied = 0
    for path in glob.glob(os.path.join(source_dir, "*.sql")):
        dest = os.path.join(dest_dir, os.path.basename(path))
        try:
            if os.path.exists(dest) and os.path.getsize(dest) == os.path.getsize(path):
                continue
            shutil.copy2(path, dest)
            copied += 1
        except OSError as err:
            print(f"[backup] mirror copy failed for {os.path.basename(path)}: {err}")
    prune(dest_dir, keep_hours, keep_days, quiet=True)
    if copied and not quiet:
        print(f"[backup] mirrored {copied} dump(s) to {dest_dir}")
    return copied


def backup(keep_hours=48, keep_days=14, quiet=False):
    """One dump + prune (+ mirror). Returns (ok, message)."""
    settings = get_db_settings()
    os.makedirs(BACKUP_DIR, exist_ok=True)
    target = os.path.join(BACKUP_DIR, dump_name(settings["database"]))
    ok, message = write_dump(settings, target, quiet=quiet)
    if not ok:
        return False, message
    if not quiet:
        print(f"[backup] PASS - {message}")
    prune(BACKUP_DIR, keep_hours, keep_days, quiet=quiet)
    mirror_newest(BACKUP_DIR, keep_hours, keep_days, quiet=quiet)
    return True, message


def main():
    parser = argparse.ArgumentParser(description="Back up production_inventory_db.")
    parser.add_argument("--keep-hours", type=int, default=48,
                        help="keep every dump newer than this (default 48)")
    parser.add_argument("--keep-days", type=int, default=14,
                        help="also keep the newest dump of each of the last N days")
    parser.add_argument("--no-mirror", action="store_true",
                        help="do not copy to a second drive")
    parser.add_argument("--quiet", action="store_true", help="only print failures")
    args = parser.parse_args()

    settings = get_db_settings()
    os.makedirs(BACKUP_DIR, exist_ok=True)
    target = os.path.join(BACKUP_DIR, dump_name(settings["database"]))
    ok, message = write_dump(settings, target, quiet=args.quiet)
    if not ok:
        print(f"[backup] FAILED - {message}")
        return 1
    if not args.quiet:
        print(f"[backup] PASS - {message}")
    prune(BACKUP_DIR, args.keep_hours, args.keep_days, quiet=args.quiet)
    if not args.no_mirror:
        mirror_newest(BACKUP_DIR, args.keep_hours, args.keep_days, quiet=args.quiet)
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    sys.exit(main())
