"""SETUP_APP_DB_USER.py — create a dedicated, least-privilege MySQL user.

Why: the application used to connect as `root` with no password. Anyone who
opens the web app could, in a crash, read a connection traceback; and a bug
that runs SQL would run it with DBA rights. This script provisions an app user
that can only touch this project's database.

What it does (idempotent):
  1. connects as the MySQL administrator (root by default),
  2. creates the database if it does not exist,
  3. creates/rotates the app user with a random password,
  4. grants DML + the DDL the app's own migrations need
     (SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES),
  5. writes instance/db_config.json (gitignored) — core/db.py reads it automatically,
  6. reconnects AS the new user to prove the credentials work.

It does NOT grant DROP, GRANT OPTION, FILE, SUPER or any global privilege, and
does not modify users, products or transaction rows.

Usage:
    python maintenance\\SETUP_APP_DB_USER.py
    python maintenance\\SETUP_APP_DB_USER.py --revert    # remove config, drop the user

Environment overrides:
    DB_ROOT_USER / DB_ROOT_PASSWORD   admin credentials used to provision
    DB_NAME / DB_HOST                 database name / host for app user
    APP_DB_USER                       app user name (default cpsc_app)
    APP_DB_PASSWORD                   set a known password instead of random
"""
import argparse
import json
import os
import re
import secrets
import sys

import mysql.connector

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CONFIG_DIR = os.path.join(BASE_DIR, "instance")
CONFIG_PATH = os.path.join(CONFIG_DIR, "db_config.json")

DB_NAME = (os.environ.get("DB_NAME") or "production_inventory_db").strip()
DB_HOST = (os.environ.get("DB_HOST") or "localhost").strip()
APP_USER = (os.environ.get("APP_DB_USER") or "cpsc_app").strip()
APP_HOST = "localhost"
ROOT_USER = (os.environ.get("DB_ROOT_USER") or "root").strip()
ROOT_PASSWORD = os.environ["DB_ROOT_PASSWORD"] if "DB_ROOT_PASSWORD" in os.environ else ""

GRANTS = "SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES"


def fail(message):
    print(f"[setup] FAILED - {message}")
    return 1


def valid_identifier(value, label):
    if not re.fullmatch(r"[A-Za-z0-9_]+", value or ""):
        fail(f"{label} '{value}' may only contain letters, digits and underscores.")
        return False
    return True


def admin_connect():
    return mysql.connector.connect(host=DB_HOST, user=ROOT_USER, password=ROOT_PASSWORD)


def _create_or_rotate(cur, password):
    cur.execute(
        f"CREATE USER IF NOT EXISTS '{APP_USER}'@'{APP_HOST}' IDENTIFIED BY %s",
        (password,),
    )
    # Rotate on every run so a leaked password is replaced by the new file.
    cur.execute(
        f"ALTER USER '{APP_USER}'@'{APP_HOST}' IDENTIFIED BY %s", (password,)
    )


def show_bind_address(cur):
    try:
        cur.execute("SHOW VARIABLES LIKE 'bind_address'")
        row = cur.fetchone()
        bound = (row[1] if row else "") or "(all interfaces)"
        print(f"[setup] MySQL bind_address: {bound}")
        if bound not in ("127.0.0.1", "::1", "localhost"):
            print("[setup] NOTE: MySQL is reachable from other machines. For a"
                  " single-machine deployment set bind-address=127.0.0.1 in"
                  " C:\\xampp\\mysql\\bin\\my.ini and restart MySQL via XAMPP.")
    except mysql.connector.Error as err:
        print(f"[setup] could not read bind_address: {err}")


def revert():
    """Remove the stored credentials and drop the app user (no data is touched)."""
    if os.path.exists(CONFIG_PATH):
        os.remove(CONFIG_PATH)
        print(f"[setup] removed {CONFIG_PATH}")
    else:
        print("[setup] no stored config to remove")
    try:
        conn = admin_connect()
        cur = conn.cursor()
        cur.execute(f"DROP USER IF EXISTS '{APP_USER}'@'{APP_HOST}'")
        conn.commit()
        cur.close()
        conn.close()
        print(f"[setup] dropped MySQL user '{APP_USER}'@'{APP_HOST}'")
    except mysql.connector.Error as err:
        return fail(f"could not drop the MySQL user: {err}")
    print("[setup] reverted - core/db.py falls back to XAMPP defaults (root, no password).")
    return 0


def main():
    parser = argparse.ArgumentParser(description="Provision the least-privilege MySQL app user.")
    parser.add_argument("--revert", action="store_true",
                        help="delete instance/db_config.json and drop the app user")
    args = parser.parse_args()

    if args.revert:
        return revert()

    if not valid_identifier(DB_NAME, "DB_NAME") or not valid_identifier(APP_USER, "APP_DB_USER"):
        return 1

    password = os.environ.get("APP_DB_PASSWORD") or secrets.token_urlsafe(24)

    try:
        conn = admin_connect()
    except mysql.connector.Error as err:
        return fail(f"cannot connect as '{ROOT_USER}': {err}")

    cur = conn.cursor()
    try:
        show_bind_address(cur)
        cur.execute(f"CREATE DATABASE IF NOT EXISTS `{DB_NAME}`")
        try:
            _create_or_rotate(cur, password)
        except mysql.connector.Error as err:
            if err.errno != 1396:
                raise
            # A rolled-back grant table can leave a mysql.db row without the
            # matching mysql.global_priv account. MariaDB then believes the
            # user exists, so CREATE USER is a no-op and ALTER USER fails 1396.
            print("[setup] inconsistent grant state detected; clearing the "
                  "orphan privilege row and retrying")
            cur.execute("DELETE FROM mysql.db WHERE User=%s AND Host=%s",
                        (APP_USER, APP_HOST))
            cur.execute("FLUSH PRIVILEGES")
            _create_or_rotate(cur, password)
        cur.execute(f"GRANT {GRANTS} ON `{DB_NAME}`.* TO '{APP_USER}'@'{APP_HOST}'")
        conn.commit()
        cur.execute(f"SHOW GRANTS FOR '{APP_USER}'@'{APP_HOST}'")
        grants = [row[0] for row in cur.fetchall()]
    except mysql.connector.Error as err:
        conn.rollback()
        return fail(str(err))
    finally:
        cur.close()
        conn.close()

    os.makedirs(CONFIG_DIR, exist_ok=True)
    payload = {"host": DB_HOST, "user": APP_USER, "password": password, "database": DB_NAME}
    with open(CONFIG_PATH, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
    try:
        os.chmod(CONFIG_PATH, 0o600)
    except OSError:
        pass

    # Prove the new credentials actually work before declaring success.
    try:
        check = mysql.connector.connect(host=DB_HOST, user=APP_USER,
                                        password=password, database=DB_NAME)
        check.cursor().execute("SELECT 1")
        check.close()
    except mysql.connector.Error as err:
        return fail(f"the new user could not connect: {err}")

    print(f"[setup] app user '{APP_USER}'@'{APP_HOST}' ready on `{DB_NAME}`")
    for grant in grants:
        print(f"[setup]   {grant}")
    print(f"[setup] credentials written to {CONFIG_PATH} (password not printed)")
    print("[setup] restart the app: `python App.py` - core/db.py picks the file up at import.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
