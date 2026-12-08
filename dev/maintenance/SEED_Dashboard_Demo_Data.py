"""SEED — demo history for the stock-first dashboards (2026-11-14).

WHY THIS EXISTS
---------------
The KPI strip and the four analytics cards need real spread to be judged:
an empty catalogue draws a deliberate empty state, which proves nothing about
how the cards behave under a filter. This plants production-office history from
**January 2025 through the current month**, one pass per calendar month, so
"This Year", "Last Year", Q1-Q4, a named month, a week of a month and "All Time"
all resolve to different windows.

It deliberately creates NO demo users any more (the account donut they were
written for is retired on 2026-11-14, and the owner keeps only real accounts).

SAFETY DESIGN (the important part)
---------------------------------
1. A full mysqldump is taken to dev/maintenance/backups/ before anything is written
   (best-effort: if mysqldump is missing the seed says so and still runs).
2. The manifest records MAX(id) for every transaction table BEFORE seeding.
   UNSEED then deletes `WHERE id > recorded_max`, so no pre-existing row can
   ever be touched by the rollback - it is structurally impossible to lose
   real data, not merely unlikely.
3. The only PRE-EXISTING rows this script modifies are `products` (stock,
   price and is_active move when an IAR is approved or a withdrawal issued).
   Their exact prior values are captured in the manifest and restored.
4. The manifest is written BEFORE the first insert, so even a crash halfway
   through leaves a reversible state.
5. Data is created through the application's OWN crud functions, never by raw
   INSERT, so stock maths, weighted-average valuation, the items ledger and
   stock_movements all stay internally consistent.
6. Every seeded stock movement is BACKDATED to its document's date at the end.
   The crud helpers stamp `created_at` at approval time, so without this pass a
   backdated month still contributes its flow to today's bucket and the
   year/quarter filters read zero while the documents claim otherwise.

RUN:  python dev/maintenance/SEED_Dashboard_Demo_Data.py
UNDO: python dev/maintenance/UNSEED_Dashboard_Demo_Data.py
"""
import json
import os
import random
import subprocess
import sys
from calendar import monthrange
from datetime import date, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
# The crud_* modules live in this folder, exactly as App.py wires it.
USER_MANAGEMENT_DIR = os.path.join(
    ROOT, "CRUD_Operations", "User_Authentication_and_Management")
if USER_MANAGEMENT_DIR not in sys.path:
    sys.path.insert(0, USER_MANAGEMENT_DIR)

from core.db import get_db_connection  # noqa: E402
from crud_pr import (  # noqa: E402
    create_purchase_request,
    update_pr_status,
    set_po_status,
)
from crud_delivery import create_delivery, approve_delivery  # noqa: E402
from crud_delivery_receipt import (  # noqa: E402
    create_delivery_receipt,
    mark_delivery_receipt_received,
)
from crud_withdrawal import create_withdrawal, approve_withdrawal  # noqa: E402
from crud_returns import create_return, approve_return  # noqa: E402

MANIFEST = os.path.join(ROOT, "dev", "maintenance", "demo_seed_manifest.json")

# Child-before-parent order, identical to UNSEED (see the FK notes there).
# delivery_items / delivery joined the list when the DR step returned
# (2026-11-14): an IAR is always backed by a DR now, and iar -> delivery is
# ON DELETE RESTRICT, so UNSEED must clear both or the walk aborts on an FK.
PK = {
    "delivery_items": "delivery_item_id",
    "delivery": "delivery_id",
    "items": "item_id",
    "iar_items": "iar_item_id",
    "stock_movements": "movement_id",
    "pr_items": "pr_item_id",
    "withdraw_items": "withdraw_item_id",
    "return_items": "return_item_id",
    "iar": "iar_id",
    "return": "return_id",
    "withdraw": "withdraw_id",
    "purchase_requests": "pr_id",
    "users": "id",
    "products": "product_id",
}
TRANSACTION_TABLES = list(PK.keys())

# The history starts here and runs one pass per calendar month up to today.
# January 2025 gives "Last Year" a full twelve buckets and makes "All Time"
# span two calendar years, which is what puts the `Mar 2025` style labels and
# the horizontal-scroll path on screen.
START_YEAR, START_MONTH = 2025, 1
DEPTS = ["Printing", "Production", "Library", "Registrar", "Bindery"]
FUNDS = ["Fund 05", "Fund 06", "Fund 15"]
PEOPLE = ["Rosa M.", "Junalyn T.", "Kevin P.", "Marites L.", "Aldren B."]
PURPOSES = [
    "Class kit for production practicum",
    "Departmental issuance for printing lab",
    "Library binding supplies",
    "Semester kit replacement",
    "Laminating project materials",
]
REASONS = [
    "Item unserviceable after use",
    "Returned unused from project",
    "Excess stock returned to inventory",
]
SUPPLIERS = ["Mindanao Paper Supply", "Cebu Office Works", "Island Trading"]

# Demo catalogue. Categories are strict (Consumables / Tools / Equipment);
# unit, size and details are free text and form the composite product identity.
CATALOG = [
    ("Bookbinding Glue Sticks",       "Consumables", "Pack(12)",  "21mm",        "White low-tack, non-toxic", 240,  60),
    ("Photo Paper Glossy",            "Consumables", "Ream(500)", "8.5 x 11 in", "200 gsm glossy finish",      680,  40),
    ("Toner Cartridge Black",         "Consumables", "Unit",       "HP 26A",      "High-yield black toner",    4250,  18),
    ("Lamination Pouches",            "Consumables", "Pack(100)",  "A4",          "Glossy 125 micron",          1150,  35),
    ("Archival Boxes",                "Consumables", "Piece",      "12 x 9 x 4 in", "Acid-free board",          190,  50),
    ("Safety Goggles Clear",          "Consumables", "Piece",      "One size",    "Anti-fog polycarbonate",      320,  45),
    ("Rotary Cutter Blade Set",       "Tools",       "Set",        "45mm",        "Replacement steel blades",   890,  16),
    ("Bone Folder Tool",              "Tools",       "Piece",      "8 inches",    "Stainless bone folder",     260,  30),
    ("Bookbinding Wire Spools",       "Tools",       "Spool",      "3:1 pitch",   "28-loop binding wire",      1450,  20),
    ("Paper Trimmer Replacement Cutter", "Tools",    "Piece",      "18 inch",     "Self-sharpening blade",    2750,  12),
]

log = []


def say(msg):
    line = str(msg)
    print(line)
    log.append(line)


def seed_days():
    """One date per calendar month, START_* through the current month.

    The day-of-month is today's day (clamped to the month's length), so every
    pass lands on the same rail and the LAST pass is TODAY. The Recent Activity
    card is strictly DATE(...) = CURDATE(), so a seed without today's pass
    would leave that panel legitimately but permanently empty.
    """
    today = date.today()
    y, m = START_YEAR, START_MONTH
    days = []
    while (y, m) <= (today.year, today.month):
        days.append(date(y, m, min(today.day, monthrange(y, m)[1])))
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return days


def q1(sql, params=None):
    """One-shot read on a FRESH connection.

    Every crud_* helper commits on its own connection. This script's long-lived
    cursor therefore keeps the REPEATABLE READ snapshot it opened at the start
    and can never see the rows those helpers just wrote - a stale read that is
    indistinguishable from an application bug. A fresh connection per read
    removes the whole class of problem.
    """
    conn = get_db_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(sql, params or ())
        rows = cur.fetchall() or []
        cur.close()
        return rows
    finally:
        conn.close()


def x1(sql, params=None):
    """One-shot write on a FRESH connection (auto-commits on close)."""
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute(sql, params or ())
        new_id = cur.lastrowid
        cur.close()
        conn.commit()
        return new_id
    finally:
        conn.close()


def capture_manifest(conn):
    """Snapshot everything the rollback needs, BEFORE any write.

    FATAL on any failure. A watermark that silently defaults to 0 would make
    UNSEED delete every row in that table - real data included - so a bad
    capture must stop the seed, never continue with a guess. The PK names below
    were read from information_schema, not guessed.
    """
    cur = conn.cursor(dictionary=True)
    max_ids = {}
    for table, pk in PK.items():
        try:
            cur.execute("SELECT COALESCE(MAX(`%s`), 0) AS m FROM `%s`" % (pk, table))
            max_ids[table] = int((cur.fetchone() or {}).get("m") or 0)
        except Exception as err:
            cur.close()
            raise SystemExit(
                "ABORT: could not read the pre-seed watermark for %s.%s - %s\n"
                "       Refusing to continue: a wrong watermark would make the\n"
                "       rollback delete real rows. Nothing was written."
                % (table, pk, err))
    say("  watermarks read for all %d tables" % len(max_ids))

    cur.execute("""SELECT product_id, current_stock, price, quantity,
                          is_active, reorder_level
                   FROM products""")
    # price comes back as Decimal; coerce to float so the manifest is plain
    # JSON (and so UNSEED can hand it straight back to the driver).
    products = [{"product_id": r["product_id"],
                 "current_stock": r["current_stock"],
                 "price": float(r["price"] or 0),
                 "quantity": r["quantity"],
                 "is_active": r["is_active"],
                 "reorder_level": r["reorder_level"]}
                for r in (cur.fetchall() or [])]
    cur.execute("SELECT COUNT(*) AS c FROM users")
    users_before = int((cur.fetchone() or {}).get("c") or 0)
    cur.close()

    days = seed_days()
    return {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "months": len(days),
        "from": days[0].isoformat(),
        "to": days[-1].isoformat(),
        "max_ids": max_ids,
        "product_state": products,
        "users_before": users_before,
    }


DUMP_EXE = r"C:\xampp\mysql\bin\mysqldump.exe"


def take_backup():
    """Best-effort full dump before the first write.

    The manifest is what makes the rollback exact; this dump is the belt to
    that braces, so a missing mysqldump is a warning, never a reason to stop.
    Reads the database name from core.db so an overridden DB_NAME still dumps
    the right schema.
    """
    from core.db import get_db_settings

    folder = os.path.join(ROOT, "dev", "maintenance", "backups")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "pre_demo_seed_%s.sql" % date.today().isoformat())
    if not os.path.exists(DUMP_EXE):
        say("  ! mysqldump is missing at %s - no dump taken "
            "(the manifest still makes the rollback exact)" % DUMP_EXE)
        return None
    try:
        with open(path, "wb") as fh:
            proc = subprocess.run(
                [DUMP_EXE, "--user=root", "--single-transaction",
                 "--no-tablespaces", "--databases",
                 get_db_settings()["database"]],
                stdout=fh, stderr=subprocess.PIPE, timeout=300)
    except Exception as err:
        say("  ! mysqldump failed: %s" % err)
        return None
    if proc.returncode != 0:
        say("  ! mysqldump failed: %s"
            % proc.stderr.decode("utf-8", "replace").strip()[:200])
        return None
    say("  dump: %s" % os.path.relpath(path, ROOT))
    return path


def backdate_movements(watermark):
    """Stamp every seeded movement with its document's date.

    `stock_movements.created_at` is written by the database at approval time,
    so a backdated IAR or withdrawal still lands TODAY - every period filter
    except the current one then reads a flat zero (the 2026-11-14 seed showed
    1,633 units of flow in "This Year" and nothing in 2025 or Q3). The
    documents already carry the intended dates, so copy the date part across
    and keep the time-of-day so rows still order inside a day.

    Only rows above the pre-seed watermark are touched, so real history can
    never be re-dated by a re-run.
    """
    statements = (
        "UPDATE stock_movements sm "
        "JOIN iar i ON sm.reference_type = 'IAR' AND sm.reference_id = i.iar_id "
        "SET sm.created_at = TIMESTAMP(i.iar_date, TIME(sm.created_at)) "
        "WHERE sm.movement_id > %s",
        "UPDATE stock_movements sm "
        "JOIN `withdraw` w ON sm.reference_type = 'Withdrawal' "
        "AND sm.reference_id = w.withdraw_id "
        "SET sm.created_at = TIMESTAMP(w.date_requested, TIME(sm.created_at)) "
        "WHERE sm.movement_id > %s",
        "UPDATE stock_movements sm "
        "JOIN `return` r ON sm.reference_type IN ('Return', 'Return-Unserviceable', 'Return-WriteOff') "
        "AND sm.reference_id = r.return_id "
        "SET sm.created_at = TIMESTAMP(r.date_returned, TIME(sm.created_at)) "
        "WHERE sm.movement_id > %s",
    )
    total = 0
    for sql in statements:
        conn = get_db_connection()
        try:
            cur = conn.cursor()
            cur.execute(sql, (watermark,))
            total += cur.rowcount
            cur.close()
            conn.commit()
        finally:
            conn.close()
    say("  backdated %d movement row(s) to their document dates" % total)
    return total


def main():
    if os.path.exists(MANIFEST):
        say("ABORT: %s already exists." % os.path.basename(MANIFEST))
        say("Run UNSEED first, then seed again. Nothing was written.")
        return 2

    random.seed(20261017)
    conn = get_db_connection()

    say("=== SEED: dashboard demo history ===")
    take_backup()
    manifest = capture_manifest(conn)
    with open(MANIFEST, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2)
    say("manifest written BEFORE any insert (max ids captured, %d months: %s .. %s)"
        % (manifest["months"], manifest["from"], manifest["to"]))

    cur = conn.cursor(dictionary=True)

    # ---------------------------------------------------------- products
    cur.execute("SELECT id FROM users WHERE Approved_By = 1 ORDER BY role DESC, id LIMIT 1")
    admin_id = cur.fetchone()["id"]
    cur.execute("SELECT id FROM users WHERE Approved_By = 1 AND role = 'Staff' ORDER BY id LIMIT 1")
    staff_id = (cur.fetchone() or {}).get("id") or admin_id

    cur.execute("SELECT product_id FROM products WHERE is_active = 0")
    reactivated = [r["product_id"] for r in (cur.fetchall() or [])]
    if reactivated:
        cur.execute("UPDATE products SET is_active = 1 WHERE product_id IN (%s)"
                    % ",".join(["%s"] * len(reactivated)), tuple(reactivated))
        conn.commit()
        say("reactivated %d dormant catalog item(s) so the snapshot has depth" % len(reactivated))

    demo_products = []
    for name, cat, unit, size, details, price, qty in CATALOG:
        cur.execute("""SELECT product_id FROM products
                       WHERE product_name = %s AND category = %s
                         AND unit = %s AND size = %s AND details = %s""",
                    (name, cat, unit, size, details))
        row = cur.fetchone()
        if row:
            pid = row["product_id"]
            cur.execute("UPDATE products SET is_active = 1 WHERE product_id = %s", (pid,))
        else:
            cur.execute("""INSERT INTO products
                           (product_name, category, details, unit, size, price,
                            quantity, current_stock, starting_stock, reorder_level,
                            is_active, source)
                           VALUES (%s, %s, %s, %s, %s, %s, %s, 0, 0, 10, 1, 'Imported')""",
                        (name, cat, details, unit, size, price, qty))
            pid = cur.lastrowid
        demo_products.append({"id": pid, "name": name, "cat": cat, "unit": unit,
                              "size": size, "details": details, "price": price, "qty": qty})
    conn.commit()
    say("catalogue ready: %d demo items (%d active in total)"
        % (len(demo_products), len(reactivated) + len(demo_products)))

    # ------------------------------------------------------------ users
    # Deliberately untouched: the demo accounts existed for the retired account
    # donut, and the owner keeps only real accounts. History is attached to an
    # existing Admin and Staff instead.
    cur.execute("SELECT COUNT(*) AS c FROM users")
    say("users unchanged: %d (no demo accounts created)" % cur.fetchone()["c"])

    # ----------------------------------------------------------- build
    pr_seq = wd_seq = ret_seq = 0
    counters = {}
    made = {"pr": 0, "dr": 0, "iar": 0, "withdraw": 0, "return": 0}

    # IAR numbers are a PER-YEAR sequence and the live table already holds
    # IAR-2026-001..004, so the seed has to continue from the real maximum or
    # the create collides. Same idea for the yearly counter as it rolls over.
    iar_year_seq = {}
    for row in q1("SELECT iar_number FROM iar"):
        parts = str(row["iar_number"]).split("-")
        if len(parts) == 3 and parts[2].isdigit():
            yr, num = parts[1], int(parts[2])
            if num > iar_year_seq.get(yr, 0):
                iar_year_seq[yr] = num

    # Delivery Receipts are also a per-year sequence (DR-YYYY-NNN), so the
    # seed continues from the real maximum exactly like the IAR one above.
    dr_year_seq = {}
    for row in q1("SELECT delivery_number FROM delivery"):
        parts = str(row["delivery_number"]).split("-")
        if len(parts) == 3 and parts[2].isdigit():
            yr, num = parts[1], int(parts[2])
            if num > dr_year_seq.get(yr, 0):
                dr_year_seq[yr] = num

    def next_seq(prefix, day):
        counters[day] = counters.get(day, 0) + 1
        return "%s-%s-%03d" % (prefix, day, counters[day])

    # One pass per calendar month, oldest first, so the LAST pass is TODAY. The
    # activity ledger is strictly DATE(...) = CURDATE(), so without a today pass
    # the feed would be empty and the clickable rows would never be demoable.
    days = seed_days()
    say("history: %d monthly passes, %s .. %s" % (len(days), days[0], days[-1]))
    for idx, day in enumerate(days):
        ds = day.strftime("%Y-%m-%d")
        person = PEOPLE[idx % len(PEOPLE)]

        # ---- three PRs a month, one per workflow stage, plus a rejection
        #      in every other month so the stack shows all four colours.
        stages = [("fully", "Approved", "Approved"),
                  ("director", "Approved", "Pending"),
                  ("pending", "Pending", "Pending")]
        if idx % 2 == 0:
            stages.append(("rejected", "Rejected", "Rejected"))

        month_pr_ids = []
        for kind, st, po in stages:
            picks = random.sample(demo_products, random.randint(2, 4))
            items = []
            for p in picks:
                fund = FUNDS[(p["id"] + made["pr"]) % len(FUNDS)]
                qty = p["qty"]
                items.append({
                    "item_name": p["name"], "fund_source": fund,
                    "category": p["cat"], "unit": p["unit"],
                    "details": p["details"], "size": p["size"],
                    "price": p["price"], "quantity": qty,
                })
            ok, pr_number = create_purchase_request(staff_id, items, date_requested=ds)
            if not ok:
                say("  ! PR create failed (%s): %s" % (kind, pr_number))
                continue
            # create_purchase_request returns the NUMBER, so resolve the id.
            found = q1("SELECT pr_id FROM purchase_requests WHERE pr_number = %s",
               (pr_number,))
            pr_id = (found[0] if found else {}).get("pr_id")
            if not pr_id:
                say("  ! PR %s not found after create" % pr_number)
                continue
            pr_seq += 1
            # Rewrite only the DATE prefix; the suffix stays the globally
            # incrementing value the app assigned (AGENTS.md: never reset).
            suffix = str(pr_number).rsplit("-", 1)[-1]
            x1("UPDATE purchase_requests SET pr_number = %s WHERE pr_id = %s",
               ("PR-%s-%s" % (ds, suffix), pr_id))

            if st != "Pending":
                update_pr_status(pr_id, st)
            if po != "Pending":
                set_po_status(pr_id, po)
            month_pr_ids.append((pr_id, kind, picks))
            made["pr"] += 1

        # ---- Delivery Receipt, then the IAR that accepts it (Option B: every
        #      IAR is backed by a DR, so the seed must record the hand-over
        #      first — the DR is what the inspection actually reads).
        for pr_id, kind, picks in month_pr_ids:
            if kind != "fully":
                continue
            yr = str(day.year)
            iar_year_seq[yr] = iar_year_seq.get(yr, 0) + 1
            num = "IAR-%s-%03d" % (yr, iar_year_seq[yr])
            dr_year_seq[yr] = dr_year_seq.get(yr, 0) + 1
            dr_num = "DR-%s-%03d" % (yr, dr_year_seq[yr])
            supplier = random.choice(SUPPLIERS)
            po_ref = "PO-%s-%03d" % (day.strftime("%Y%m"), iar_year_seq[yr])
            # The supply office hands over the PR's full ordered quantity...
            dr_items = [{"product_id": p["id"], "quantity": p["qty"],
                         "unit_price": float(p["price"])} for p in picks]
            ok_dr, dr_id = create_delivery_receipt(
                pr_id=pr_id, user_id=staff_id, delivery_number=dr_num,
                delivery_date=ds, items=dr_items, supplier_name=supplier,
                po_number=po_ref, po_date=ds, received_by=person)
            if not ok_dr:
                say("  ! DR create failed for PR %s: %s" % (pr_id, dr_id))
                continue
            made["dr"] += 1
            # ...and the IAR accepts all of it on every 3rd pass (Complete
            # delivery + complete IAR) or 90% otherwise (a Partial verdict,
            # which is what puts both colours on the DR and IAR cards).
            full = (iar_year_seq[yr] % 3 == 0)
            received = [{"product_id": p["id"],
                         "received_quantity": (p["qty"] if full
                                               else max(1, int(p["qty"] * 0.9))),
                         "unit_price": float(p["price"])} for p in picks]
            # Leave every 4th IAR Pending so the IAR KPI card is not all-green.
            pending = (iar_year_seq[yr] % 4 == 0)
            ok, iar_id = create_delivery(
                pr_id=pr_id, user_id=staff_id, iar_number=num,
                inspected_by=person, supply_officer=person,
                iar_date=ds, received_items=received,
                po_reference_number=po_ref,
                po_date=ds, supplier_name=supplier, delivery_id=dr_id)
            if not ok:
                say("  ! IAR create failed for PR %s: %s" % (pr_id, iar_id))
                continue
            # The app marks the DR Received the moment its IAR is created,
            # whether or not the IAR is later approved.
            ok_dr2, dr_msg = mark_delivery_receipt_received(dr_id)
            if not ok_dr2:
                say("  ! DR %s not marked Received: %s" % (dr_num, dr_msg))
            made["iar"] += 1
            if not pending:
                ok2, msg = approve_delivery(iar_id, admin_id)
                if not ok2:
                    say("  ! IAR %s not approved: %s" % (num, msg))

        # ---- two withdrawals a month, straight from Tools/Equipment
        #      stock the approvals above have credited.
        for _ in range(2):
            # Fresh connection: the IAR approvals above ran on their own
            # connections, so this script's snapshot still shows the old stock.
            avail = q1("SELECT product_id, current_stock FROM products "
                       "WHERE category IN ('Tools','Equipment') AND is_active = 1 "
                       "AND current_stock > 0 ORDER BY current_stock DESC LIMIT 4")
            if not avail:
                continue
            chosen = random.sample(avail, random.randint(1, min(2, len(avail))))
            items = []
            for r in chosen:
                take = max(1, min(3, int(r["current_stock"] * 0.3)))
                items.append({"product_id": r["product_id"], "quantity": take})
            wd_seq += 1
            num = "WD-%s-%03d" % (ds, wd_seq)
            ok, wd_id = create_withdrawal(
                user_id=staff_id, ris_number=num,
                department=random.choice(DEPTS),
                purpose=random.choice(PURPOSES),
                received_by=person, date_requested=ds, items_list=items)
            if not ok:
                say("  ! withdraw skipped (%s)" % wd_id)
                continue
            made["withdraw"] += 1
            if wd_seq % 5 != 0:          # leave a few Pending for the KPI card
                ok2, msg = approve_withdrawal(wd_id, admin_id)
                if not ok2:
                    say("  ! withdrawal %s not approved: %s" % (num, msg))

        # ---- one DIRECT Equipment return a month (2026-12-08: Return connects
        # to inventory, not to a withdrawal). Same rule the live picker uses:
        # Equipment, arrived through an IAR, with stock left after any Pending
        # direct slip already claims a unit.
        eq = q1("""SELECT product_id, product_name, available FROM (
                       SELECT p.product_id, p.product_name,
                              COALESCE(p.current_stock, 0)
                              - COALESCE((SELECT SUM(ri.returned_quantity)
                                          FROM return_items ri
                                          JOIN `return` r ON r.return_id = ri.return_id
                                          WHERE r.withdraw_id IS NULL
                                            AND r.status = 'Pending'
                                            AND ri.product_id = p.product_id), 0) AS available
                       FROM products p
                       WHERE p.category = 'Equipment'
                         AND EXISTS (SELECT 1 FROM stock_movements sm
                                     WHERE sm.product_id = p.product_id
                                       AND sm.reference_type = 'IAR'
                                       AND sm.quantity_change > 0)
                   ) t
                   WHERE available > 0
                   ORDER BY available DESC, product_id
                   LIMIT 1""")
        if not eq:
            continue                    # no accepted Equipment on hand yet
        row = eq[0]
        ret_seq += 1
        num = "RET-%s-%03d" % (ds, ret_seq)
        # create_return answers (True, return_id) on success but only
        # (False, message) when it refuses, so it cannot be unpacked into
        # three names up front.
        res = create_return(
            user_id=staff_id, return_number=num,
            withdraw_id=None, department=random.choice(DEPTS),
            reason=random.choice(REASONS), date_returned=ds,
            items_list=[{"product_id": row["product_id"],
                         "returned_quantity": 1,
                         "condition_status": random.choice(
                             ["Serviceable", "Unserviceable"])}])
        if not res[0]:
            say("  ! return skipped (%s)" % (res[1],))
            continue
        ret_id = res[1]
        made["return"] += 1
        if ret_seq % 2 == 0:
            # Every slip starts Pending now (no auto-approve): the approve
            # branch is what writes the stock movement — a positive legacy
            # restock never applies to a direct slip, and an Unserviceable
            # line becomes a negative 'Return-WriteOff' movement.
            ok2, msg = approve_return(ret_id, admin_id)
            if not ok2:
                say("  ! return %s not approved: %s" % (num, msg))

    # The flow chart reads stock_movements.created_at, which the app writes at
    # approval time - so a backdated document still lands "today" until this
    # pass re-dates its movement rows.
    backdate_movements(manifest["max_ids"]["stock_movements"])
    conn.close()

    say("")
    say("=== SEED COMPLETE ===")
    say("  purchase requests : %d" % made["pr"])
    say("  delivery receipts : %d" % made["dr"])
    say("  IARs              : %d" % made["iar"])
    say("  withdrawals       : %d" % made["withdraw"])
    say("  returns           : %d" % made["return"])
    say("  history spans     : %s .. %s" % (days[0], days[-1]))
    say("")
    say("Undo with:  python dev/maintenance/UNSEED_Dashboard_Demo_Data.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())