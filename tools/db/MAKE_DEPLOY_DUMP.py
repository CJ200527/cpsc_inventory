"""Build the clean starter database dump for the office deployment.

What it does, end to end:

  1. Reads the LIVE schema (structure only) of production_inventory_db.
  2. Imports that structure into a throwaway schema (cpsc_deploy_clean).
  3. Resets every AUTO_INCREMENT, seats exactly two accounts:
         Admin / Admin@123456   (Role Admin, Active)
         Staff / Staff@123456   (Role Staff, Active)
     and leaves every business table empty (empty product catalog included).
  4. Dumps that scratch schema and rewrites the name back to
     production_inventory_db, so the file imports with one click in
     phpMyAdmin on the office PC.
  5. Re-imports the finished file into a second throwaway schema
     (cpsc_deploy_verify) and checks row counts + password hashes there.
  6. Drops both scratch schemas and proves the live database is unchanged.

The LIVE database is only ever READ (structure dump plus counts).
Nothing is written to it, and no business row is fabricated there.

Usage:
    python tools\\db\\MAKE_DEPLOY_DUMP.py
"""

import datetime
import os
import subprocess
import sys
from pathlib import Path

import mysql.connector
from werkzeug.security import generate_password_hash

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "backups" / "db"

LIVE_DB = "production_inventory_db"
SCRATCH_DB = "cpsc_deploy_clean"
VERIFY_DB = "cpsc_deploy_verify"

DUMP_NAME = "CPSC_DEPLOY_CLEAN_{:%Y-%m-%d}.sql".format(datetime.date.today())

XAMPP_BIN = Path(r"C:\xampp\mysql\bin")
MYSQL_EXE = XAMPP_BIN / "mysql.exe"
MYSQLDUMP_EXE = XAMPP_BIN / "mysqldump.exe"

ACCOUNTS = [
    {
        "username": "Admin",
        "password": "Admin@123456",
        "Firstname": "Admin",
        "Lastname": "Account",
        "MI": "",
        "fullname": "Admin Account",
        "Role": "Admin",
        "Contact_Number": "09170000001",
        "Email": "admin@cpsc.edu.ph",
    },
    {
        "username": "Staff",
        "password": "Staff@123456",
        "Firstname": "Staff",
        "Lastname": "Account",
        "MI": "",
        "fullname": "Staff Account",
        "Role": "Staff",
        "Contact_Number": "09170000002",
        "Email": "staff@cpsc.edu.ph",
    },
]

KEY_TABLES = [
    "users",
    "products",
    "purchase_requests",
    "delivery",
    "iar",
    "withdraw",
    "return",
    "return_items",
    "stock_movements",
]

LIVE_BASELINE = {
    "users": 3,
    "products": 8,
    "purchase_requests": 7,
    "delivery": 11,
    "iar": 11,
    "withdraw": 1,
    "return": 3,
    "return_items": 3,
    "stock_movements": 18,
}


def say(msg):
    print("[deploy-dump] " + msg)


def mysql_conn(database=None):
    kwargs = dict(host="localhost", user="root", password="", charset="utf8mb4")
    if database:
        kwargs["database"] = database
    return mysql.connector.connect(**kwargs)


def run_query(sql, database=None, fetch=False):
    conn = mysql_conn(database)
    try:
        cur = conn.cursor(dictionary=True, buffered=True)
        cur.execute(sql)
        rows = cur.fetchall() if cur.with_rows else []
        cur.close()
        conn.commit()
        return rows if fetch else None
    finally:
        conn.close()


def run_tool(exe, args, stdin_bytes=None):
    result = subprocess.run(
        [str(exe)] + args,
        input=stdin_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if result.returncode != 0:
        raise RuntimeError(
            "{0} failed ({1}): {2}".format(
                exe.name, result.returncode, result.stderr.decode("utf-8", "replace")
            )
        )
    return result.stdout


def dump_database(name, structure_only=False):
    args = ["-u", "root", "--single-transaction", "--databases", name]
    if structure_only:
        args.insert(2, "--no-data")
    out = run_tool(MYSQLDUMP_EXE, args)
    return out.decode("utf-8")


def import_sql(sql_text):
    run_tool(MYSQL_EXE, ["-u", "root"], sql_text.encode("utf-8"))


def db_names_like(pattern):
    conn = mysql_conn()
    try:
        cur = conn.cursor()
        cur.execute("SHOW DATABASES LIKE %s", (pattern,))
        rows = [r[0] for r in cur.fetchall()]
        cur.close()
        return rows
    finally:
        conn.close()


def exact_counts(database):
    counts = {}
    for table in KEY_TABLES:
        rows = run_query(
            "SELECT COUNT(*) AS n FROM `{0}`.`{1}`".format(database, table),
            fetch=True,
        )
        counts[table] = int(rows[0]["n"])
    return counts


def table_names(database):
    rows = run_query(
        "SELECT table_name AS t FROM information_schema.tables "
        "WHERE table_schema = '{0}' AND table_type = 'BASE TABLE'".format(database),
        fetch=True,
    )
    return [r["t"] for r in rows]


def drop_schema(name):
    run_query("DROP DATABASE IF EXISTS `{0}`".format(name))


def build_scratch():
    drop_schema(SCRATCH_DB)
    say("dumping live STRUCTURE only (read-only) ...")
    schema_sql = dump_database(LIVE_DB, structure_only=True)
    say("structure dump: {0:,} bytes".format(len(schema_sql)))
    say("importing structure into {0} ...".format(SCRATCH_DB))
    import_sql(schema_sql.replace(LIVE_DB, SCRATCH_DB))

    for table in table_names(SCRATCH_DB):
        run_query("ALTER TABLE `{0}`.`{1}` AUTO_INCREMENT = 1".format(SCRATCH_DB, table))
    run_query("ALTER TABLE `{0}`.`users` AUTO_INCREMENT = 1001".format(SCRATCH_DB))

    conn = mysql_conn(SCRATCH_DB)
    try:
        cur = conn.cursor()
        for acct in ACCOUNTS:
            cur.execute(
                "INSERT INTO users (username, password, Firstname, Lastname, MI, "
                "fullname, Role, Contact_Number, Approved_By, profile_picture, "
                "Email, Reset_Reason, Reset_At) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 1, '', %s, '', NULL)",
                (
                    acct["username"],
                    generate_password_hash(acct["password"]),
                    acct["Firstname"],
                    acct["Lastname"],
                    acct["MI"],
                    acct["fullname"],
                    acct["Role"],
                    acct["Contact_Number"],
                    acct["Email"],
                ),
            )
        cur.close()
        conn.commit()
    finally:
        conn.close()

    say("importing finished starter into {0} for verification ...".format(VERIFY_DB))
    starter_sql = dump_database(SCRATCH_DB)
    import_sql(starter_sql.replace(SCRATCH_DB, VERIFY_DB))

    rows = run_query(
        "SELECT username, Role, Approved_By, password FROM `{0}`.users "
        "ORDER BY id".format(VERIFY_DB),
        fetch=True,
    )
    if len(rows) != 2:
        raise RuntimeError("verify: expected 2 users, found {0}".format(len(rows)))

    from werkzeug.security import check_password_hash

    for acct, row in zip(ACCOUNTS, rows):
        if row["username"] != acct["username"] or row["Role"] != acct["Role"]:
            raise RuntimeError("verify: unexpected row {0}".format(row))
        if row["Approved_By"] != 1:
            raise RuntimeError("verify: {0} is not Active".format(acct["username"]))
        if not check_password_hash(row["password"], acct["password"]):
            raise RuntimeError("verify: password hash does not match for " + acct["username"])

    verify_counts = exact_counts(VERIFY_DB)
    for table, n in verify_counts.items():
        expected = 2 if table == "users" else 0
        if n != expected:
            raise RuntimeError(
                "verify: {0} has {1} rows, expected {2}".format(table, n, expected)
            )

    final_sql = starter_sql.replace(SCRATCH_DB, LIVE_DB)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / DUMP_NAME
    out_path.write_text(final_sql, encoding="utf-8", newline="\n")
    say("written: {0} ({1:,} bytes)".format(out_path, out_path.stat().st_size))

    drop_schema(SCRATCH_DB)
    drop_schema(VERIFY_DB)
    leftover = db_names_like("cpsc_deploy%")
    if leftover:
        raise RuntimeError("scratch schemas survived cleanup: {0}".format(leftover))

    return out_path


def main():
    for exe in (MYSQL_EXE, MYSQLDUMP_EXE):
        if not exe.exists():
            say("MISSING: {0} (is XAMPP installed?)".format(exe))
            return 2

    try:
        run_query("SELECT 1")
    except Exception as exc:
        say("cannot reach MySQL as root: {0}".format(exc))
        return 2

    before = exact_counts(LIVE_DB)
    ret_before = run_query(
        "SELECT status FROM `{0}`.`return` WHERE return_number = 'RET-2026-12-09-003'".format(LIVE_DB),
        fetch=True,
    )
    say("live baseline: {0}".format(before))
    if before != LIVE_BASELINE:
        say("WARNING: live counts differ from the recorded baseline")

    # Hard safety gate: never build from a live database that looks wrong.
    if before["users"] < 1:
        say("ABORT: live users table is empty; is MySQL pointing at the right database?")
        return 2

    try:
        out_path = build_scratch()
    except Exception as exc:
        say("FAILED: {0}".format(exc))
        for name in (SCRATCH_DB, VERIFY_DB):
            try:
                drop_schema(name)
            except Exception:
                pass
        return 1

    after = exact_counts(LIVE_DB)
    ret_after = run_query(
        "SELECT status FROM `{0}`.`return` WHERE return_number = 'RET-2026-12-09-003'".format(LIVE_DB),
        fetch=True,
    )
    if after != before:
        say("FAILED: live counts moved! before={0} after={1}".format(before, after))
        return 1
    if ret_before != ret_after:
        say("FAILED: RET-2026-12-09-003 status changed")
        return 1

    say("live database unchanged: {0}".format(after))
    say("RET-2026-12-09-003: {0}".format(ret_after[0]["status"] if ret_after else "missing"))
    say("DONE -> {0}".format(out_path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
