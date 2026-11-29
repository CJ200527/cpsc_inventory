"""UNSEED_Demo_Users.py — remove the demo accounts planted by the seed script.

The demo seed (dev/maintenance/SEED_Dashboard_Demo_Data.py) created four Staff
accounts so the Users page and the login gate could be judged with real rows.
They are NOT part of the system; only the accounts the owner registered
(admin, Staff, Cj, Roland, BMM) must survive a clean slate.

Safety, in this order:
  1. The username allowlist below is the ONLY set this script can delete.
     A username not in it is never touched, whatever its id.
  2. The id must sit ABOVE the `users` watermark recorded in
     dev/maintenance/demo_seed_manifest.json (a missing/non-integer watermark
     aborts — never default to 0, which would mean "everything").
  3. A candidate that still owns transaction rows is SKIPPED and reported,
     so history is never orphaned. Run the record-clean script first.

Dry-run by default; pass --commit to actually delete.

Run:  python dev/maintenance/UNSEED_Demo_Users.py            (preview)
      python dev/maintenance/UNSEED_Demo_Users.py --commit   (delete)
"""

import argparse
import json
import sys
from pathlib import Path

import mysql.connector

DB_NAME = "production_inventory_db"
MANIFEST = Path(__file__).resolve().parent / "demo_seed_manifest.json"

# Accounts created by the seed script. Nothing else may be deleted.
SEEDED_USERNAMES = ("DemoStaff1", "DemoStaff2", "DemoPending", "DemoRejected")

# Tables that would be orphaned if a user still owned rows. `users` rows are
# referenced by transactions through user_id, so each one is checked.
OWNED_TABLE_COLUMNS = (
    ("purchase_requests", "user_id"),
    ("iar", "user_id"),
    ("delivery", "user_id"),
    ("withdraw", "user_id"),
    ("return", "user_id"),
    ("items", "user_id"),
    ("stock_movements", "user_id"),
)


def _watermark():
    """users watermark from the seed manifest — never guessed, never 0."""
    if not MANIFEST.exists():
        sys.exit(f"ABORT: {MANIFEST.name} is missing, so the seed watermark is unknown.")
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    value = (data.get("max_ids") or {}).get("users")
    if not isinstance(value, int) or value <= 0:
        sys.exit(f"ABORT: max_ids.users in {MANIFEST.name} is not a positive integer ({value!r}).")
    return value


def _owned_rows(cursor, user_id):
    total = 0
    for table, column in OWNED_TABLE_COLUMNS:
        cursor.execute(f"SELECT COUNT(*) AS n FROM `{table}` WHERE `{column}` = %s", (user_id,))
        total += int((cursor.fetchone() or {"n": 0})["n"])
    return total


def run(commit=False):
    watermark = _watermark()
    print(f"users watermark from {MANIFEST.name}: id > {watermark}")

    conn = mysql.connector.connect(host="localhost", user="root", password="")
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS {DB_NAME}")
        cursor.execute(f"USE {DB_NAME}")

        placeholders = ", ".join(["%s"] * len(SEEDED_USERNAMES))
        cursor.execute(
            f"SELECT id, username, Role, created_at FROM users "
            f"WHERE BINARY username IN ({placeholders}) AND id > %s ORDER BY id",
            tuple(SEEDED_USERNAMES) + (watermark,),
        )
        candidates = cursor.fetchall()
        if not candidates:
            print("nothing to delete: no seeded account is present above the watermark.")
            return

        blocked = []
        for row in candidates:
            owned = _owned_rows(cursor, row["id"])
            if owned:
                blocked.append((row, owned))
                print(f"SKIP {row['username']} (id {row['id']}): owns {owned} transaction row(s) "
                      f"— run PR_Delivery_Inventory_Withdraw_Return_Record_Clean.py first.")
                continue
            print(f"{'DELETE' if commit else 'WOULD DELETE'} {row['username']} "
                  f"(id {row['id']}, {row['Role']}, created {row['created_at']})")

        deletable = [row for row in candidates if row not in [b[0] for b in blocked]]
        if not commit:
            print(f"dry run: {len(deletable)} account(s) would be deleted, {len(blocked)} skipped. "
                  f"Re-run with --commit to delete.")
            return
        if deletable:
            ids = tuple(row["id"] for row in deletable)
            cursor.executemany("DELETE FROM users WHERE id = %s", [(i,) for i in ids])
            conn.commit()
            print(f"deleted {len(deletable)} seeded account(s): "
                  f"{', '.join(row['username'] for row in deletable)}")

        cursor.execute("SELECT MAX(id) FROM users")
        top = cursor.fetchone()["MAX(id)"] or 0
        cursor.execute(f"ALTER TABLE users AUTO_INCREMENT = {int(top) + 1}")
        print(f"users AUTO_INCREMENT reset to {int(top) + 1}")

        cursor.execute("SELECT id, username, Role FROM users ORDER BY id")
        print("---- remaining accounts ----")
        for row in cursor.fetchall():
            print(f"{row['id']:>5}  {row['username']:<12} {row['Role']}")
    finally:
        try:
            cursor.close()
        except Exception:
            pass
        try:
            conn.close()
        except Exception:
            pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Delete the demo-seeded user accounts.")
    parser.add_argument("--commit", action="store_true", help="actually delete (default is a dry run)")
    run(commit=parser.parse_args().commit)
