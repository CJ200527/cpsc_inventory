"""make_seed_db.py — build the clean cpsc.db that the installer ships.

Exactly two accounts, identical to the clean MySQL dump
(backups/db/CPSC_DEPLOY_CLEAN_2026-12-10.sql):
    Admin / Admin@123456   (id 1001, Role Admin)
    Staff / Staff@123456   (id 1002, Role Staff)

The scrypt hashes are copied verbatim from that dump so both deployed
versions carry the same credentials. Every hash is re-verified with
werkzeug before the script reports success.

usage:  python tools/sqlite/make_seed_db.py [output_path]
        (default: tools/sqlite/cpsc.db)
"""

import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA = os.path.join(HERE, "schema_sqlite.sql")
DEFAULT_OUT = os.path.join(HERE, "cpsc.db")

HASH_ADMIN = ("scrypt:32768:8:1$zmuuRB0qOVnioxzh$"
              "e21fd93c0554de2efbb19af26dc1ef13cbb414d8dfaf8b91232980fbbd467652bbd242"
              "24acf56fab308af8f35a6fb4e78a615e5368e1118a2514c0ebf9929e96")
HASH_STAFF = ("scrypt:32768:8:1$byEzmT95mi0XFoTx$"
              "9a0acc17a9c53021948fa9a12b9afd9fc4d5d3c0eaaf0a98c1ff0ca3cf16cf2638a22"
              "cfcfae9540e42bed11e019024715fb3cf253ad122b869d15103ef5fa761")

LOGINS = {HASH_ADMIN: "Admin@123456", HASH_STAFF: "Staff@123456"}

SEED_USERS = [
    (1001, "Admin", HASH_ADMIN, "Admin", "Account", "", "Admin Account", "Admin",
     "09170000001", 1, "2026-12-09 16:03:46", "", "admin@cpsc.edu.ph", "", None),
    (1002, "Staff", HASH_STAFF, "Staff", "Account", "", "Staff Account", "Staff",
     "09170000002", 1, "2026-12-09 16:03:46", "", "staff@cpsc.edu.ph", "", None),
]

INSERT_USER = """
INSERT INTO users (id, username, password, Firstname, Lastname, MI, fullname,
                   Role, Contact_Number, Approved_By, created_at,
                   profile_picture, Email, Reset_Reason, Reset_At)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""


def main():
    out = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUT
    if os.path.exists(out):
        os.remove(out)
        for suffix in ("-wal", "-shm"):
            if os.path.exists(out + suffix):
                os.remove(out + suffix)
    os.makedirs(os.path.dirname(out), exist_ok=True)

    conn = sqlite3.connect(out)
    try:
        with open(SCHEMA, "r", encoding="utf-8") as fh:
            conn.executescript(fh.read())
        conn.executemany(INSERT_USER, SEED_USERS)
        conn.commit()

        from werkzeug.security import check_password_hash

        rows = conn.execute(
            "SELECT username, password, Role, fullname FROM users ORDER BY id").fetchall()
        ok = True
        for username, password_hash, role, fullname in rows:
            expected = LOGINS.get(password_hash)
            verified = bool(expected) and check_password_hash(password_hash, expected)
            ok = ok and verified
            print(f"  {username:<6} {role:<6} hash verifies: {verified}")

        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        seq = conn.execute(
            "SELECT seq FROM sqlite_sequence WHERE name='users'").fetchone()
        print(f"  tables: {len(tables)} ({', '.join(tables)})")
        print(f"  users next id: {(seq[0] + 1) if seq else 1001}")
        if not ok:
            raise SystemExit("seed verification FAILED")
    finally:
        conn.close()
    size = os.path.getsize(out)
    print(f"seed database written: {out} ({size:,} B)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
