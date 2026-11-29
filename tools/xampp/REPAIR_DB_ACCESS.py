"""REPAIR_DB_ACCESS.py - repair the damage an unclean MySQL stop leaves behind.

    python tools\\xampp\\REPAIR_DB_ACCESS.py            # dry run: report only
    python tools\\xampp\\REPAIR_DB_ACCESS.py --commit   # back up, repair, verify

Why: on 2026-11-13 and 2026-11-20 the app answered "1044 Access denied" at
login even though MySQL was healthy and the password was right. An unclean
stop damages MariaDB's Aria grant tables (notably mysql.db, which holds the
per-database grants), and a damaged grant row is what produces 1044.

What --commit does:
  1. backs up every mysql.* grant-table file to maintenance/backups/ first,
  2. runs REPAIR TABLE on each damaged grant table and FLUSH PRIVILEGES,
  3. re-checks them,
  4. re-provisions cpsc_app (maintenance\\SETUP_APP_DB_USER.py) when its grant
     is missing or the app login still fails,
  5. proves the app account can log in before it reports success.

It never repairs mysql.proxies_priv: repairing that table crashes mysqld on
this MariaDB build (2026-11-20). It is backed up, not touched.

MySQL must already be running (start it in the XAMPP Control Panel). After a
repair, restart the app so it reads the new credentials:
    python scripts\\start_local.py

Environment overrides:
    DB_ROOT_USER / DB_ROOT_PASSWORD   administrator credentials
"""
import argparse
import os
import shutil
import subprocess
import sys
import time

import mysql.connector

# tools/xampp/ -> the project root is three folders up.
BASE_DIR = os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, BASE_DIR)

from core.db import get_db_settings, describe_connection_error  # noqa: E402

ROOT_USER = (os.environ.get("DB_ROOT_USER") or "root").strip()
ROOT_PASSWORD = os.environ["DB_ROOT_PASSWORD"] if "DB_ROOT_PASSWORD" in os.environ else ""

GRANT_TABLES = ("db", "user", "global_priv", "roles_mapping",
                "tables_priv", "columns_priv", "procs_priv")
# Backed up, never repaired - see the docstring.
UNTOUCHED_TABLES = ("proxies_priv",)
FILE_EXTS = (".frm", ".MAD", ".MAI", ".MYD", ".MYI", ".ibd")


def admin_connection(database=None):
    settings = get_db_settings()
    return mysql.connector.connect(host=settings["host"], user=ROOT_USER,
                                   password=ROOT_PASSWORD,
                                   database=database, connection_timeout=8)


def table_is_damaged(cursor, table):
    """(damaged, detail) for one grant table."""
    cursor.execute(f"CHECK TABLE mysql.`{table}`")
    rows = cursor.fetchall()
    detail = []
    damaged = False
    for row in rows:
        msg_type = str(row[2] or "").lower()
        msg_text = str(row[3] or "")
        detail.append(msg_text)
        # 'status: Size of datafile is ... Expected ...' just means free space
        # in the Aria file; only an 'error' row (text "Corrupt") is damage.
        if msg_type == "error" or "CORRUPT" in msg_text.upper():
            damaged = True
    return damaged, "; ".join(detail) or "(no output)"


def app_login_works():
    settings = get_db_settings()
    try:
        conn = mysql.connector.connect(connect_timeout=8, **settings)
        conn.close()
        return True, "connected"
    except mysql.connector.Error as err:
        return False, describe_connection_error(err)


def backup_files(data_dir, stamp):
    target = os.path.join(BASE_DIR, "dev", "maintenance", "backups", f"sys_repair_{stamp}")
    os.makedirs(target, exist_ok=True)
    copied = 0
    for table in GRANT_TABLES + UNTOUCHED_TABLES:
        for ext in FILE_EXTS:
            source = os.path.join(data_dir, table + ext)
            if os.path.isfile(source):
                shutil.copy2(source, os.path.join(target, table + ext))
                copied += 1
    return target, copied


def run_setup_script():
    script = os.path.join(BASE_DIR, "dev", "maintenance", "SETUP_APP_DB_USER.py")
    print("[repair] re-provisioning the app account ...")
    result = subprocess.run([sys.executable, script], cwd=BASE_DIR,
                            capture_output=True, text=True, timeout=180)
    for line in (result.stdout or "").splitlines():
        print("         " + line)
    if result.returncode != 0:
        for line in (result.stderr or "").splitlines():
            print("         " + line)
        return False
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", action="store_true",
                        help="perform the repair (default: report only)")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)

    try:
        admin = admin_connection()
    except mysql.connector.Error as err:
        print(f"[repair] FAILED - cannot connect as the administrator "
              f"({err.errno}). Start MySQL in the XAMPP Control Panel first.")
        return 2
    cursor = admin.cursor()

    cursor.execute("SELECT @@datadir")
    # The grant tables live in <datadir>\mysql, not in <datadir> itself.
    data_dir = os.path.join(cursor.fetchone()[0], "mysql")
    print(f"[repair] data directory: {data_dir}")

    damaged = []
    for table in GRANT_TABLES:
        is_damaged, detail = table_is_damaged(cursor, table)
        if is_damaged:
            damaged.append(table)
            print(f"[repair] DAMAGED mysql.{table}: {detail}")
    for table in UNTOUCHED_TABLES:
        is_damaged, detail = table_is_damaged(cursor, table)
        if is_damaged:
            print(f"[repair] DAMAGED mysql.{table}: {detail} "
                  "(never repaired automatically - see the docstring)")

    settings = get_db_settings()
    cursor.execute("SHOW GRANTS FOR %s@'localhost'", (settings["user"],))
    has_db_grant = any(f"ON `{settings['database']}`.*" in row[0]
                       for row in cursor.fetchall())
    login_ok, login_message = app_login_works()

    print("")
    print(f"[repair] app login       : {'OK' if login_ok else 'FAILED - ' + login_message}")
    print(f"[repair] database grant  : {'present' if has_db_grant else 'MISSING'}")
    print(f"[repair] damaged tables  : {', '.join(damaged) if damaged else 'none'}")

    nothing_to_do = not damaged and has_db_grant and login_ok
    if nothing_to_do:
        print("[repair] nothing to repair - the database access is healthy.")
        admin.close()
        return 0
    if not args.commit:
        print("")
        print("[repair] DRY RUN - nothing was written.")
        print("[repair] To repair, run: "
              "python tools\\xampp\\REPAIR_DB_ACCESS.py --commit")
        admin.close()
        return 1

    stamp = time.strftime("%Y%m%d_%H%M%S")
    target, copied = backup_files(data_dir, stamp)
    if copied == 0:
        print(f"[repair] FAILED - no grant-table files found in {data_dir}; "
              "nothing was changed.")
        admin.close()
        return 1
    print(f"[repair] backed up {copied} file(s) to {target}")

    for table in damaged:
        print(f"[repair] REPAIR TABLE mysql.{table} ...")
        try:
            cursor.execute(f"REPAIR TABLE mysql.`{table}`")
            for row in cursor.fetchall():
                print(f"         {row[2]}: {row[3]}")
        except mysql.connector.Error as err:
            print(f"[repair] FAILED - {err.errno}: {err.msg}")
            print("[repair] Escalation: stop MySQL, start it with "
                  "--skip-grant-tables, then REPAIR TABLE mysql.`<table>` "
                  "USE_FRM. Do not repair proxies_priv.")
            admin.close()
            return 1
    try:
        cursor.execute("FLUSH PRIVILEGES")
    except mysql.connector.Error as err:
        print(f"[repair] WARNING - FLUSH PRIVILEGES failed: {err.errno}: {err.msg}")

    still_damaged = []
    for table in GRANT_TABLES:
        is_damaged, detail = table_is_damaged(cursor, table)
        if is_damaged:
            still_damaged.append(table)
            print(f"[repair] STILL DAMAGED mysql.{table}: {detail}")
    admin.close()

    login_ok, login_message = app_login_works()
    if not login_ok or still_damaged:
        if not run_setup_script():
            print("[repair] FAILED - re-provisioning the app account did not succeed.")
            return 1
        login_ok, login_message = app_login_works()

    if login_ok and not still_damaged:
        print(f"[repair] PASS - the app account connects again. Restart the app: "
              f"python scripts\\start_local.py")
        return 0
    print(f"[repair] FAILED - {login_message}")
    return 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as err:
        print(f"[repair] FAILED - unexpected error: {err}")
        sys.exit(1)
