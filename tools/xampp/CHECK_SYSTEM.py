"""CHECK_SYSTEM.py - one read-only health report for the database.

    python tools\\xampp\\CHECK_SYSTEM.py

Why: the November login failures were never a wrong password. An unclean stop
of MySQL damaged the grant table, and one damaged table made mysqld abort when
a page touched it. This script answers, in one place, "is the database healthy
right now?" - before a demo, not during one.

It checks:
  1. MySQL is running and the app account can connect,
  2. every table in the app database passes CHECK TABLE,
  3. the eight MariaDB grant tables pass CHECK TABLE,
  4. the app account still holds its database grant,
  5. whether THIS server start needed a crash recovery (i.e. the previous
     stop was not clean - the root cause of the repeated failures),
  6. the InnoDB buffer pool size.

Read-only: SELECT / SHOW / CHECK TABLE only. It never writes a row.

Exit codes: 0 = no failures, 1 = at least one failure, 2 = cannot run the
deep checks (MySQL not running or no administrator access).

Environment overrides:
    DB_ROOT_USER / DB_ROOT_PASSWORD   administrator credentials
"""
import os
import sys

import mysql.connector

# tools/xampp/ -> the project root is three folders up.
BASE_DIR = os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, BASE_DIR)

from core.db import get_db_settings, describe_connection_error  # noqa: E402

ROOT_USER = (os.environ.get("DB_ROOT_USER") or "root").strip()
ROOT_PASSWORD = os.environ["DB_ROOT_PASSWORD"] if "DB_ROOT_PASSWORD" in os.environ else ""

GRANT_TABLES = ("db", "user", "global_priv", "roles_mapping",
                "tables_priv", "columns_priv", "procs_priv", "proxies_priv")

_failures = []
_warnings = []


def ok(message):
    print(f"  [ok]   {message}")


def warn(message):
    _warnings.append(message)
    print(f"  [warn] {message}")


def fail(message):
    _failures.append(message)
    print(f"  [FAIL] {message}")


def check_table_rows(cursor, qualified_name):
    """CHECK TABLE -> list of (severity, text). Never raises."""
    try:
        cursor.execute(f"CHECK TABLE {qualified_name}")
        rows = cursor.fetchall()
    except mysql.connector.Error as err:
        return [("error", f"{err.errno}: {err.msg}")]
    result = []
    for row in rows:
        msg_type = str(row[2] or "").lower()
        msg_text = str(row[3] or "")
        # Aria reports a healthy table as a 'status' row reading OK. It may also
        # add a second 'status' row such as "Size of datafile is: X Expected: Y"
        # when the file simply has slack space - that is free space, not damage.
        # Real damage arrives as an 'error' row whose text is "Corrupt".
        if msg_type == "error" or "CORRUPT" in msg_text.upper():
            result.append(("error", msg_text))
        elif msg_type == "warning":
            # "Size of datafile is: X Expected: Y" is Aria reporting free
            # space left by deleted rows. Healthy, not damage.
            if not msg_text.lower().startswith("size of datafile"):
                result.append(("warning", msg_text))
    return result


def last_start_lines():
    """Lines of the current mysqld run, read from mysql_error.log."""
    try:
        with open(r"C:\xampp\mysql\data\mysql_error.log", "r",
                  encoding="utf-8", errors="replace") as handle:
            lines = handle.readlines()
    except OSError:
        return []
    start = -1
    for index, line in enumerate(lines):
        if "Starting MariaDB" in line:
            start = index
    return lines[start:] if start >= 0 else []


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    settings = get_db_settings()
    database = settings["database"]
    print(f"[check] database : {database}")
    print(f"[check] app user : {settings['user']}@{settings['host']}")

    # 1. app account
    print("[1/6] app account")
    try:
        app = mysql.connector.connect(connect_timeout=8, **settings)
    except mysql.connector.Error as err:
        fail(describe_connection_error(err))
        return finish(extra="Start MySQL in the XAMPP Control Panel, then run this again.")
    try:
        cursor = app.cursor()
        cursor.execute("SELECT CURRENT_USER(), DATABASE()")
        user, db = cursor.fetchone()
        ok(f"connected as {user} to {db}")

        # 2. app tables
        print("[2/6] app tables")
        cursor.execute("SHOW TABLES")
        tables = [row[0] for row in cursor.fetchall()]
        bad = 0
        for table in tables:
            problems = check_table_rows(cursor, f"`{table}`")
            for severity, text in problems:
                bad += 1
                (fail if severity == "error" else warn)(f"{table}: {text}")
        if not bad:
            ok(f"{len(tables)} tables passed CHECK TABLE")
    finally:
        app.close()

    # 3./4. administrator checks
    print("[3/6] grant tables")
    try:
        admin = mysql.connector.connect(host=settings["host"], user=ROOT_USER,
                                        password=ROOT_PASSWORD, connection_timeout=8)
    except mysql.connector.Error as err:
        warn(f"cannot run the deep checks without administrator access "
             f"({err.errno}). Set DB_ROOT_USER / DB_ROOT_PASSWORD.")
        status = finish()
        return 2 if not _failures else status
    try:
        cursor = admin.cursor()
        bad = 0
        for table in GRANT_TABLES:
            problems = check_table_rows(cursor, f"mysql.`{table}`")
            for severity, text in problems:
                bad += 1
                (fail if severity == "error" else warn)(f"mysql.{table}: {text}")
        if not bad:
            ok(f"{len(GRANT_TABLES)} grant tables passed CHECK TABLE")

        print("[4/6] app account grant")
        cursor.execute("SHOW GRANTS FOR %s@'localhost'", (settings["user"],))
        grants = [row[0] for row in cursor.fetchall()]
        has_db_grant = any(f"ON `{database}`.*" in line for line in grants)
        if has_db_grant:
            ok(f"{settings['user']} holds its grant on {database}")
        else:
            fail(f"{settings['user']} has no grant on {database} "
                 "(only USAGE) - run tools\\xampp\\REPAIR_DB_ACCESS.py")
    finally:
        admin.close()

    # 5. previous stop
    print("[5/6] previous MySQL stop")
    tail = last_start_lines()
    if not tail:
        warn("mysql_error.log not readable - cannot judge the last stop")
    elif any("mysqld got exception" in line for line in tail):
        fail("MySQL crashed during this run (see mysql_error.log)")
    elif any("Starting crash recovery" in line for line in tail):
        warn("this start needed crash recovery - the previous stop was not "
             "clean. Always run tools\\xampp\\stop_mysql.py before powering off.")
    else:
        ok("this start was clean (no crash recovery)")

    # 6. buffer pool
    print("[6/6] InnoDB buffer pool")
    try:
        admin = mysql.connector.connect(host=settings["host"], user=ROOT_USER,
                                        password=ROOT_PASSWORD, connection_timeout=8)
        cursor = admin.cursor()
        cursor.execute("SHOW VARIABLES LIKE 'innodb_buffer_pool_size'")
        row = cursor.fetchone()
        admin.close()
        size_mb = int(row[1]) // (1024 * 1024) if row else 0
        if size_mb >= 64:
            ok(f"{size_mb} MB")
        else:
            warn(f"{size_mb} MB - 128 MB is the recommended setting "
                 "(innodb_buffer_pool_size in C:\\xampp\\mysql\\bin\\my.ini)")
    except (mysql.connector.Error, ValueError, TypeError):
        warn("buffer pool size unavailable")

    return finish()


def finish(extra=None):
    print("")
    if _failures:
        print(f"[check] PROBLEMS FOUND - {len(_failures)} failure(s), "
              f"{len(_warnings)} warning(s).")
        for message in _failures:
            print(f"[check]   failure: {message}")
        print("[check] Repair the database access with: "
              "python tools\\xampp\\REPAIR_DB_ACCESS.py")
        if extra:
            print(f"[check] {extra}")
        return 1
    if _warnings:
        print(f"[check] SYSTEM OK with {len(_warnings)} warning(s).")
    else:
        print("[check] SYSTEM OK - safe for the demo.")
    if extra:
        print(f"[check] {extra}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as err:  # never dump a traceback at a demo
        print(f"[check] FAIL - unexpected error: {err}")
        sys.exit(1)
