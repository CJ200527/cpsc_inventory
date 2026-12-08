# CPSC Inventory — Start Here

A web system for the CPSC supply office. It follows one item from **"we need
this"** to **"it is in the stockroom"** and then **"someone took it out"**:

> Purchase Request → Delivery Receipt → IAR (acceptance) → Stock → Withdraw (issue) · Return (equipment)

Everything is recorded in a MySQL database, and every page is generated on the
server by Flask and rendered as plain HTML. There is no separate front-end
build step — you edit a file, restart, and the page changes.

If you only read one section, read **§1 Quick start** and **§3 The request
journey**.

---

## 1. Quick start

### First time only

1. Open **XAMPP Control Panel** and press **Start** next to **MySQL**.
   Wait until it says `Running` (green).
2. Open a terminal in this project folder and install the libraries
   (Python 3.14; the app is offline by design):

   ```bat
   python -m pip install flask mysql-connector-python openpyxl Pillow waitress
   ```

3. Create the database tables (safe to run again at any time):

   ```bat
   python dev\maintenance\Database_Tables.py
   ```

### Every time you want to use the system

```bat
python scripts\start_local.py
```

That one command stops any old copy of the server and starts a fresh one.
Then open:

**http://127.0.0.1:5000/login**

### Demo logins (password for all three: `123`)

| Username | Role |
|---|---|
| `admin` | Admin — approves accounts, PRs, withdrawals, returns; sees the audit log |
| `Staff` | Staff — raises records; shared workspace with other staff |
| `Cj` | Admin account on this machine |

### To stop

```bat
python scripts\stop_local.py
```

> Tip: closing the browser does **not** stop the server. Run the stop command
> when you are done, and always stop MySQL from the XAMPP Control Panel before
> shutting the laptop down (see §6).

---

## 2. Who sees what

| | Admin | Staff |
|---|---|---|
| Dashboard | Stock health + whole-system activity | Same stock health + *my* recent activity |
| Purchase Request | Create, approve (director + procurement stage), reject | Create and track |
| Delivery & IAR | Record a delivery, accept it, approve stock-in | Same (shared workspace) |
| Withdraw (RIS) | Approve / reject | Raise a request |
| Return | Approve / reject | File a return |
| Stock Inventory | Full ledger, product history, stock movements | Same |
| Products | Add / edit / delete the catalog | View and add |
| Users | Approve, reject, deactivate accounts | — |
| Audit Log | Full log of every action | — (only the per-module activity button) |
| Settings | Profile + system thresholds | Profile only |

---

## 3. The request journey (the heart of the system)

### Step 1 — Purchase Request (PR)

A staff member lists what is needed, item by item, each line with its own
**fund source**, unit, size and quantity. Numbers look like `PR-001`
(the suffix keeps counting up globally and is never reused).

The PR needs **two separate approvals** before goods can be expected:

```
PR created (Pending)
   └─ Director approves  →  status = Approved
        └─ Procurement approves →  po_status = Approved   ← now "fully approved"
```

A PR is only offered for delivery after **both** approvals.

### Step 2 — Delivery Receipt (DR)

When the supplier delivers, the supply office records a DR (`DR-YYYY-NNN`)
against a fully approved PR: supplier, P.O. reference, date, who received the
goods, and the delivered quantity per line. A PR can be delivered in parts;
the total across all DRs can never exceed what was requested.

To hand over the rest of a part-delivered PR, press the amber **`+`** on that
DR's row: Record Delivery opens already filled in from the previous receipt
(same PR, supplier and P.O. details), so only the new quantities are typed.
Lines that are already fully delivered are switched off and left out.

The dropdown offers a PR while it still has **room**: what was requested,
minus what the IAR already accepted, minus what is sitting on a delivery that
has not been inspected yet. Once every unit is either accepted or already on a
DR, the PR leaves the list and its `+` disappears — the same quantity can never
be delivered twice.

**One delivery waits for inspection at a time.** While a DR is still Pending,
the PR is not offered for another delivery ("Delivery DR-… has not been
accepted yet. Accept or cancel it before recording another delivery."). The
amber `+` likewise appears only on the newest DR after it was **accepted**, so
two unaccepted receipts can never stack on one PR.

Each row shows **this receipt's own numbers** — **Requested** (the PR's
ordered quantity), **Delivered** (what this DR carried), **Accepted** and
**Refused** (filled in only once an IAR inspected *this* receipt; until then
they print **—**, because nothing has been decided yet). **Delivery Status**
is judged on ACCEPTANCE — Partial or Complete — and Complete appears on the
receipt that finally brings the PR's accepted total up to the request. The
money (amount per line and totals) lives in the View record, not in the list.
**Acceptance Status** is the DR's own state (Pending / Received / Cancelled).

Made a mistake? Press **Edit** on a Pending DR (no admin password needed) and
correct the header or quantities in the same form — the PR and the Delivery
Number stay locked. A DR that an IAR already accepted can no longer be edited,
and deleting still asks for the admin password.

**A DR changes no stock.** It is the paper trail before acceptance.

### Step 3 — IAR (Inspection and Acceptance Report)

The production office checks the goods and records an **IAR**. This is the only
step that moves stock:

- `current_stock` goes **up** by the accepted quantity;
- the product's price becomes a **moving weighted average**
  (old stock × old price + new qty × new cost, divided by the new total);
- one row is written to the stock-movement ledger.

IAR numbers look like `IAR-YYYY-001`. On the **Acceptance** tab you pick a
**Pending delivery** (not a PR) from the dropdown, or press **Accept** on the
DR's row. A delivery can be accepted in full or in part — every IAR is built
from a real Delivery Receipt, and there is no way to accept goods that were
never delivered. Supplier, P.O. reference and P.O. date are copied from the DR
and shown locked; if the DR carries no P.O. date, that one box is left open for
you to type it.

**When some of the goods are refused:** accept only what passed inspection.
The refused share is shown as **Refused** on that DR and immediately returns
to the delivery queue, so the outstanding quantity can be delivered again on a
**new DR** (press `+`). Accepting **nothing** is not allowed — if the whole
delivery is rejected, cancel the delivery receipt instead, so the paper trail
says so.

Accepted quantities can never exceed what that DR delivered, a delivery can be
accepted once, and a delivered line that was not on the DR cannot be accepted.

### Step 4 — Withdraw (RIS)

When someone takes items out, a **Requisition and Issue Slip** is raised. Each
item line carries its own **purpose**. An Admin approves it, and stock goes
**down**. The price at the moment of issue is snapshotted, so later price
changes never rewrite history.

### Step 5 — Return (equipment back to the supply office)

Only **Equipment** can come back, and it connects straight to the **Inventory
ledger** — the item was used directly after acceptance, not withdrawn. Every
slip is filed as Pending and waits for Admin approval; nothing auto-approves.

| Condition | What happens on approval |
|---|---|
| Serviceable / Unused | Stock does **not** change — the unit was never taken out |
| Unserviceable / Broken | The returned quantity is **deducted** from inventory (written off in the ledger) |

The Return picker offers only Equipment that arrived through an IAR and still
has stock; other Pending slips count against the same stock, so the same unit
cannot be promised twice. Older slips that are linked to a Withdraw (RIS) stay
in history unchanged and keep their original "back to stock" behaviour.

### Throughout — Reports and Audit

- **Reports** (`/reports`) has six read-only registers (PR, IAR, Withdraw,
  Return, Inventory, Stock Movements) with period filters, print sheets, CSV
  export and a record lookup ("dossier") by number.
- **Audit Log** (`/admin/audit`) is append-only: every save, approval, delete
  and sign-in is written there with a plain-English label.
- **Dashboard** answers "what do I need to buy, and what is moving?" — stock
  health, low-stock watchlist, stock in/out chart, top items used.

---

## 4. Module tour (what each page does)

| Page | URL | Plain description |
|---|---|---|
| Dashboard | `/admin_dashboard` · `/staff_dashboard` | Stock health KPIs, watchlist, charts, recent activity |
| Purchase Request | `/pr` · `/admin/pr` | Create, edit (Pending only), approve in two stages, print, Excel import |
| Delivery & IAR | `/delivery` | Two tabs: **Deliveries** (record a DR) and **Acceptance** (IAR); accepting moves stock |
| Withdraw | `/withdraw` · `/admin/withdraw` | RIS creation and approval |
| Return | `/returns` · `/admin/returns` | Return slips with per-item condition |
| Stock Inventory | `/inventory` · `/admin/inventory` | Live stock, delivered/withdrawn/returned counts, clickable PRD codes open a product-history window. **Only products that arrived on an accepted IAR are listed** — a catalog entry stays invisible here until its first delivery is approved |
| Products | `/staff/products` · `/admin/products` | The master catalog (unit, size, price, reorder level) |
| Reports | `/reports` | Six registers, print, CSV, record lookup, comparison |
| Users | `/admin/users` | Five account states: Pending, Active, Rejected, Deactivated |
| Audit Log | `/admin/audit` | The full, filterable, read-only log |
| Settings | `/staff/settings` · `/admin/settings` | Profile, avatar, password, dark mode (Admin also: stock thresholds) |

Every list page shares the same habits: KPI cards that filter the table, a
filter panel, search, pagination and a sticky header. Three tables also keep
their identity columns in view while the rows are panned sideways: the two
inventory ledgers (product code + item name) and the two Delivery & IAR sheets
(DR number + PR number; IAR number + delivery number).

---

## 5. Everyday commands

Run all of these from the project folder.

### The app

| What | Command |
|---|---|
| Start (stops the old copy first) | `python scripts\start_local.py` |
| Stop | `python scripts\stop_local.py` |
| Production-style run | `python scripts\run_production.py` |
| Run the test suite (offline) | `python -m unittest discover -s dev\tests` |

### The database (XAMPP / MySQL)

| What | Command |
|---|---|
| Start MySQL safely | `python tools\xampp\start_mysql.py` |
| Stop MySQL cleanly | `python tools\xampp\stop_mysql.py` |
| Health report (read-only) | `python tools\xampp\CHECK_SYSTEM.py` |
| Repair a "1044 Access denied" | `python tools\xampp\REPAIR_DB_ACCESS.py` then add `--commit` |
| Recreate the app's DB account | `python maintenance\SETUP_APP_DB_USER.py` |
| Create/upgrade tables | `python maintenance\Database_Tables.py` |

`tools\xampp\` is the folder for **XAMPP problems only**. See
`tools\xampp\README.md` for when to use each one.

### Data maintenance

| What | Command |
|---|---|
| Plain-English data check | `python tools\xampp\CHECK_SYSTEM.py` |
| Wipe records, keep users + products | `python maintenance\PR_Delivery_Inventory_Withdraw_Return_Record_Clean.py` |
| Full reset (also clears products) | `python maintenance\Database_Cleanup.py` |
| Plant demo history (Jan 2025 → today) | `python maintenance\SEED_Dashboard_Demo_Data.py` |
| Remove that demo history | `python maintenance\UNSEED_Dashboard_Demo_Data.py` |
| Remove demo accounts | `python maintenance\UNSEED_Demo_Users.py --commit` |

> **Before a demo or defense:** run `UNSEED_Dashboard_Demo_Data.py` so the
> audience sees your own records, not planted ones.

### Backups

Dumps live in `maintenance\backups\` and are **never committed** (they are
gitignored). To take one:

```bat
"C:\xampp\mysql\bin\mysqldump.exe" -u root --databases production_inventory_db --routines --single-transaction --default-character-set=utf8mb4 --result-file=maintenance\backups\cpsc_inventory_%DATE%.sql
```

To restore a dump (this overwrites the live tables):

```bat
"C:\xampp\mysql\bin\mysql.exe" -u root production_inventory_db < maintenance\backups\YOUR_FILE.sql
```

---

## 6. If something goes wrong

| What you see | What it means | What to do |
|---|---|---|
| Login page: *"Database connection failed"* | The app cannot reach MySQL, or the app account is missing | Start MySQL in XAMPP; if it is already running, run `python tools\xampp\CHECK_SYSTEM.py` |
| Login page: *"1044 Access denied … lost its permission"* | MySQL is fine, but its grant table was damaged by an unclean shutdown | `python tools\xampp\REPAIR_DB_ACCESS.py --commit`, then restart the app |
| …*"1045 Access denied"* | The app account's password no longer matches | `python maintenance\SETUP_APP_DB_USER.py`, then restart the app |
| …*"Cannot reach MySQL"* (2002/2003) | MySQL is not running | Start it (XAMPP panel or `tools\xampp\start_mysql.py`) |
| MySQL will not start from the XAMPP panel | Leftover files from a failed start block it | `python tools\xampp\start_mysql.py` (it moves them aside) |
| Port 5000 already in use | An old server is still running | `python scripts\stop_local.py`, then start again |
| A page still shows the old look after an edit | Python/Jinja cached the file | Restart the app and hard-refresh (`Ctrl+Shift+R`) |
| A logo/icon/photo does not appear | Static file changed | Hard-refresh; check the file exists in `static\` |
| Numbers look wrong after a wipe | The ledger was emptied, but cached dashboard counts remain | Wait 10 s (bell cache) and refresh |

**Two rules that prevent most of the pain**

1. Always stop MySQL with **`python tools\xampp\stop_mysql.py`** or the XAMPP
   panel — **never** kill `mysqld.exe` from Task Manager. An unclean stop is
   what damages the grant tables.
2. Never start MySQL by double-clicking `mysqld.exe`. It must load XAMPP's
   settings file (`tools\xampp\start_mysql.py` and the XAMPP panel both do).

---

## 7. Folder map

```text
CPSC INVENTORY FRESH/
├── App.py                 ← every web route + app setup (the main door)
├── PR_Import_Template.xlsx ← reference copy of the Excel import template
│
├── README.md              ← you are here (start with this)
├── CODE_GUIDE.md          ← how the code is wired; read before editing code
├── AGENTS.md              ← engineering rules and the history of decisions
├── CHANGELOG.md           ← dated list of what changed
│
├── core/                  ← shared support code
│   ├── db.py              ← MySQL connection pool + readable error messages
│   ├── logging_setup.py   ← console + rotating logs/app.log
│   ├── pagination.py      ← screen-only page slicing
│   ├── report_specs.py    ← the single definition of every report
│   └── report_csv.py      ← CSV writer (BOM, CRLF, formula-injection guard)
│
├── CRUD_Operations/User_Authentication_and_Management/
│   ├── crud_users.py            ← accounts, login, passwords, profiles
│   ├── crud_pr.py               ← purchase requests + two-stage approval
│   ├── crud_delivery_receipt.py ← Delivery Receipts (DR)
│   ├── crud_delivery.py         ← IAR (acceptance) — moves stock on approval
│   ├── crud_inventory.py        ← stock ledger reads, product history
│   ├── crud_withdrawal.py       ← RIS / withdraw
│   ├── crud_returns.py          ← return slips
│   ├── crud_products.py         ← product catalog
│   ├── crud_settings.py         ← stock thresholds
│   ├── crud_notifications.py    ← bell counts
│   ├── crud_reports.py          ← registers, dossier, comparison
│   ├── crud_audit.py            ← append-only audit log
│   └── crud_pr_import.py        ← Excel import (validates everything first)
│
├── Templates/             ← every page (Jinja, CRLF line endings)
├── static/css/            ← one stylesheet per page + shared layers
├── static/js/             ← one logic file per page + shared helpers
├── static/uploads/avatars ← user photos (gitignored)
│
├── scripts/               ← launch the app
│   ├── start_local.py     ← stop old copy, start fresh
│   ├── stop_local.py      ← stop whatever holds port 5000
│   └── run_production.py  ← Waitress server
│
├── tools/xampp/           ← XAMPP / MySQL rescue kit (see its README)
│   ├── start_mysql.py
│   ├── stop_mysql.py
│   ├── CHECK_SYSTEM.py
│   └── REPAIR_DB_ACCESS.py
│
├── dev/                   ← development-side tooling (not needed to run the app)
│   ├── maintenance/       ← table setup, seed/wipe, verifier scripts, backups/
│   └── tests/             ← stdlib unittest suite (no internet needed)
├── instance/              ← secret key + DB config (gitignored — never commit)
└── logs/                  ← rotating log (gitignored)
```

---

## 8. Rules before you change anything

These are the ones that break the system quietly if ignored. The full list is
in `AGENTS.md`; `CODE_GUIDE.md` explains where to edit.

1. **Never rename or "clean up" a binding.** Every `input name=…`, element
   `id=…`, `form action=…`, `url_for(…)` endpoint and Jinja `{{ }}` variable is
   wired to Python or JavaScript. Change the styling around them, never them.
2. **Pending records can be edited; approved records are history.** Once a PR,
   withdrawal or return is approved, its content must not change. Deletes are
   Pending-only and ask for the Admin password.
3. **One shared workspace.** All staff see the same records. There is no
   per-user filtering of lists.
4. **Stock changes in exactly three places:** IAR approval (in), withdrawal
   approval (out) and return approval (a broken-equipment slip writes off,
   a serviceable slip leaves stock alone). Nothing else may touch
   `current_stock`.
5. **Edit templates with an editor, not PowerShell.** PowerShell round-trips
   destroy the UTF-8 characters (`₱`, `—`) and the CRLF line endings.
6. **Run the tests before you commit.** `python -m unittest discover -s dev\tests`
   must end with `OK`.
7. **Never commit secrets or data:** `instance/`, `logs/`,
   `dev/maintenance/backups/`, `static/uploads/avatars/` and `*.sql` are
   gitignored on purpose.
8. **Restart after Python or template edits.** Jinja caches templates when
   debug is off, so an edit can look like it "did nothing".

---

## 9. Where to read next

| File | Use it when |
|---|---|
| `CODE_GUIDE.md` | You want to change code: it maps a screen to its route, its data-layer file and its JavaScript |
| `AGENTS.md` | You need the reason a rule exists, or you are touching shared UI, tables, modals, reports or the database |
| `CHANGELOG.md` | You want to know when and why something changed |
| `tools\xampp\README.md` | MySQL will not start, or login says 1044/1045 |

---

## 10. Technology in one glance

- **Python 3.14 + Flask** — server-rendered pages, no JavaScript framework.
- **MySQL / MariaDB via XAMPP** — one database: `production_inventory_db`,
  accessed by a limited account `cpsc_app` (not root).
- **Vanilla ES5 JavaScript** — small files, one per page, no build step.
- **Chart.js 4.4.1** — vendored locally, so the app works with no internet.
- **stdlib `unittest`** — the whole test suite runs offline.
- **Waitress** — optional production server (`scripts\run_production.py`).
