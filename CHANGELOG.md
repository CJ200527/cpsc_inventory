# Changelog

All notable changes to the **Web-Based CPSC Production & Inventory Management System** are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/) and [Semantic Versioning](https://semver.org/).

---

## [Unreleased] — audit surface removed, clean project tree, final comment pass (2026-12-08)

> Why: the owner is turning the project over for the final defence and asked for
> the visible Audit Log to go (it is never deployed to the cloud), the `dev/`
> folder and `logs/` to be removed for a clean tree, and every stale reference
> cleaned up. The hidden activity recorder stays because the Users profile
> pop-up's History column reads it.

#### Removed
- **The Audit Log surface is gone:** `/admin/audit`, `audit_logic.js`, the 13
  Admin sidebar entries, the 14 per-module Activity buttons with their modal,
  `/audit/events`, `module_audit.js` / `module_audit.css` and the audit fragment
  templates. Both removed routes now answer 404. `crud_audit.py` and the
  `audit_log` table stay — the Users profile pop-up
  (`GET /admin/users/profile/<id>`) reads them for its History column.
- **`dev/` (tests + maintenance), `logs/` and every `__pycache__` are deleted**
  for the turnover tree; the app regenerates fresh caches on start. The seeded
  demo tooling and the 800+ test suite remain recoverable from commit `f5f39f0`
  (`git checkout f5f39f0 -- dev`).

#### Changed
- **Every surviving help string and doc points at the real tools:**
  `core/db.py`'s error messages, the login flash in `App.py`, the README, this
  guide and the MySQL rescue guides all name `tools/xampp/REPAIR_DB_ACCESS.py`,
  `tools/db/SETUP_APP_DB_USER.py` and `tools/xampp/CHECK_SYSTEM.py`.
  `SETUP_APP_DB_USER.py` was restored into `tools/db/` (three levels below the
  root, so its `instance/db_config.json` path still resolves), and
  `REPAIR_DB_ACCESS.py` now calls it there and stores grant-table backups in
  `tools/db/backups/` (gitignored).
- **README / CODE_GUIDE verification sections:** the deleted test-suite and
  verifier commands are replaced by compile, `CHECK_SYSTEM.py` and
  start-the-app-and-click checks.

---

## [Unreleased] — one dev folder, both registers readable in dark mode, a Delivery register, and two misplaced icons fixed (2026-11-29)

> Why: the owner asked for a simpler tree (one folder for the test suite and the
> maintenance scripts, no `assets/`, no `requirements.txt`), for the dark-mode
> Reports screens he could not read, for a Delivery register he could not find,
> for the IAR KPI cards to stop jumping to the wrong tab, and for two toolbar
> icons that were either duplicated or in the wrong place.

#### Changed
- **The project tree is flat at the root and dev tooling lives in `dev/`:**
  `dev/tests/` holds the whole unittest suite and `dev/maintenance/` holds table
  setup, seed/wipe, the verifiers and `backups/`. `assets/` is deleted and its
  `PR_Import_Template.xlsx` sits beside `App.py` (still a reference copy only —
  the app builds the download in memory). `requirements.txt` is deleted; the
  libraries are installed directly. Every path anchor moved with the files
  (`parents[2]` in the tests, a third `dirname` in the scripts) and the test
  command is `python -m unittest discover -s dev/tests`. Earlier entries below
  that name `tests/…` or `maintenance/…` now live under `dev/`.
- **Reports are readable in dark mode:** the page sheets' bare `td { color:#333 }`
  beat every inherited colour, so registers, the comparative card and the
  compare modal printed near-black text on the dark surface. `dark-theme.css`
  now pins their `thead th` / `tbody td` colours and the modal row hover, and
  the PR Import preview's two inline light-theme colours are overridden.
- **Reports gains a DELIVERY register** between PR and IAR: DR No. · Delivery
  Date · PR No. · Supplier · PO Number · Requested · Delivered · Accepted ·
  Refused · Delivery Status · Acceptance Status · IAR No., with each number
  belonging to that receipt's own row. Accepted/Refused print **—** until an
  IAR inspects that receipt (new `int_opt` format; the CSV leaves the cell
  blank), and the totals sum only verdict rows.
- **The IAR KPI cards filter their own tab** (`tab='iar'` on all five links and
  a hidden `tab` field in both filter forms, Refresh and Clear included), so a
  click no longer reopens the Deliveries tab.
- **The Reports Inventory Snapshot leads with a product Code** (`PRD-NNN`), so
  a printed snapshot names items the same way the ledger does.
- **The Reports period label is compact:** `JAN 1 - DEC 31 | 2026`,
  `NOV 1 - 30 | 2026`, `NOV 29 | 2026`, and
  `DEC 15, 2025 - JAN 15, 2026` across two years.
- **The period pill lost its clock glyph** — the clock beside it is the
  module-audit button, and the duplicate read as two of the same control.
- **The Delivery module-audit button moved into the filter row.** It is still
  the single audit node for the whole page, but it now sits immediately before
  the filter funnel in the visible tab's `.filter-controls` (the DR tab by
  default) and `delivery_receipt_logic.js` re-parents it when the tabs switch,
  matching every other module page.

#### Internal
- `delivery_receipt_logic.js` is `?v=5` on both delivery sheets;
  `dark-theme.css` `?v=15` on all 28 templates; `pr_logic.js` `?v=8`;
  `reports_extra.css` `?v=5`.
- New guards: `dev/tests/test_reports.DeliveryRegisterTests` (7),
  `dev/tests/test_reports.PeriodPillTests.test_period_pill_is_plain_text`,
  `dev/tests/test_delivery_receipt.IarKpiLandsOnTheIarTabTests` (3),
  `ModuleAuditPlacementTests.test_audit_trigger_sits_before_the_filter_funnel`,
  and `dev/tests/test_dark_mode.test_report_tables_and_the_import_preview_are_themed`.
  Suite **636 tests OK**.
- Live proof: signed-in HTTP renders of `/reports/delivery?range=all` (200, 12
  headers, per-receipt cells, `—` where no IAR verdict exists), the print sheet
  and CSV, the hub card, `/delivery?tab=iar` (both KPI groups carry their own
  tab), both delivery tabs' audit placement with exactly one audit node, and the
  plain period pill on `/reports/pr` and `/reports/delivery`.

---

## [Unreleased] — the Stock Inventory lists only what was actually received (2026-11-26)

> Why: a product typed on the Products page appeared in the Inventory Ledger
> immediately, listed as "Out of Stock" with no delivery behind it. The owner
> ruled it back to the supply rule: "the Product only shows if it came from IAR
> and it is accepted".

#### Changed
- **Every STOCK surface now shows a product only after an approved IAR has
  moved stock for it:** the Inventory Ledger (both roles), its four KPI cards,
  the printed Inventory List, both dashboards (Tracked Items / In Stock / Low
  Stock / Out of Stock cards, Low Stock Watchlist, Stock Status ring, Category
  Breakdown) and the Reports inventory register (screen, print and CSV). The
  test is the same signed `stock_movements` row the **Delivered** column
  counts (positive `'IAR'` movement), so no two surfaces can disagree. A
  catalog entry created on the Products page stays out of all of them until
  its first delivery is accepted; the empty states already say so.
- **Captions follow the truth:** the dashboard's Tracked Items caption reads
  "Received through an IAR" (was "Active catalog entries") and the ledger's
  Total Products caption reads "Items received on an IAR" (was "Distinct items
  in catalog").
- **The bell's "Items needing attention" queue counts the same rows** it links
  to (`?stock_status=Needs+Attention` on the ledger), so a never-received
  catalog entry no longer inflates it.
- **The catalog surfaces still read the whole catalog:** the Products page,
  the PR product picker and the withdraw/return pickers — a product must be
  selectable there *before* its first IAR, or the first delivery could never
  be raised.

#### Internal
- `crud_inventory.get_inventory_items(..., received_only=False)` and
  `get_inventory_summary(received_only=False)` — one opt-in gate, off by
  default (`EXISTS … 'IAR' … quantity_change > 0`), passed by
  `_inventory_context()` (Admin + Staff), `inventory_print_view()`, both
  dashboard routes (summary + items) and the `inventory` register inside
  `_report_context()` — eight call sites, no more.
  `crud_notifications` applies the same `EXISTS` to its low/out queue.
- `tests/test_inventory_visibility.py` (new, 17 tests) pins the gate, its
  opt-in default, all eight opt-in call sites, the untouched catalog readers,
  the bell's matching count, the honest captions and the empty-state wording;
  `tests/test_inventory_flow.py` updated for the new `include_flow`
  expression. Suite **623 tests OK**.
- Live proof: a reversible marked `stock_movements` row opened and closed the
  gate everywhere at once (dashboard / ledger / register showed the product,
  staff's own dashboard too, then all back to empty; baseline movement count
  restored), and a signed-in HTTP render showed both dashboards, both ledgers
  and the register empty (0 records, all KPIs 0) while the Products page still
  listed the catalog.

---

## [Unreleased] — the Deliveries table reports each receipt honestly (2026-11-26)

> Why: the DR table printed PR-wide running totals, so DR-005/006/007 all showed
> "Total Delivered 8" and every row repeated the same Accepted figure, and
> "Total Remaining" read 0 while units were still outstanding. The owner called
> it "lie data" and approved this fix: per-receipt numbers, blank until they
> mean something, plus a guard so two unaccepted deliveries cannot stack.

#### Changed
- **Every number now belongs to the row's own receipt.** Columns are
  `Requested · Delivered · Accepted · Refused`: Requested is the PR's ordered
  quantity, Delivered is what this receipt carried, and Accepted / Refused are
  filled in only after an IAR inspects THIS receipt — before that they print
  **—**, because no verdict exists yet. (`dr_delivered`/`dr_accepted`/`dr_refused`
  are read-time values; `dr_room` stays internal to drive the `+`.)
- **One unaccepted delivery per PR.** `get_deliverable_prs_for_dr()` drops a PR
  that already carries a Pending DR, `create_delivery_receipt()` refuses the
  save ("Delivery DR-… has not been accepted yet. Accept or cancel it before
  recording another delivery."), and `can_add_remaining` now requires the newest
  DR to be **Received** — the `+` appears only after acceptance. Editing the
  same Pending DR is untouched.
- **Amount removed from the list**, at the owner's request — the money stays in
  the View record; **Total Remaining removed** (the room is an internal rule).
- Delivery Status remains acceptance-based (Partial / Complete, `—` when
  Cancelled) and is now easy to read beside per-receipt verdicts.

#### Internal
- `tests/test_delivery_receipt.py` **81** (new `PendingDeliveryGuardTests`;
  `DeliveryStatusColumnTests` rewritten for the per-receipt columns and `—`
  cells). Suite **606 tests OK**.
- `maintenance/VERIFY_Delivery_Receipt.py` **58/58** on the live database,
  baseline restored afterwards.
- Clean slate for the owner's re-test: PR/DR/IAR (and the old `items` /
  `stock_movements` rows) wiped, counters reset, `users` kept, catalogue kept at
  three products at stock 0 and active. Prior state backed up to
  `maintenance/backups/pre_dr_table_reset_2026-11-26.sql`.
- Verified over HTTP on both roles: 13 headers with no Amount/Total Remaining,
  `—` cells, `colspan="13"` empty state, `delivery_logic.js?v=11` /
  `delivery_receipt_logic.js?v=4`, `/delivery` 200 on Admin and Staff.

---

## [Unreleased] — Option B: every IAR needs a real Delivery Receipt (2026-11-26)

> Why: the IAR could previously be completed with no Delivery Receipt behind it,
> which produced figures the system could not prove. The owner rejected that as
> "lie data" and chose Option B: acceptance may only happen from a delivery, and
> a share the Production Office refuses goes back to the delivery queue instead
> of being written off.

#### Changed
- **Delivery room is one rule, computed per product at read time:**
  `room = ordered − accepted − awaiting`. Accepted is what IARs already received;
  awaiting is what sits on live (non-Cancelled) DRs that no IAR has inspected.
  Both the Record Delivery dropdown and the save guards use it, so units waiting
  for inspection cannot be delivered twice.
- **Refused quantities are read-time only.** `refused = delivered − accepted`;
  nothing is stored, the untouched quantity simply returns to the room, and the
  next Delivery Receipt delivers it.
- **Deliveries table columns:** `Qty (this receipt) · Amount · Total Requested ·
  Total Delivered · Total Accepted · Total Refused · Total Remaining · Delivery
  Status · Acceptance Status · IAR · Actions` (16 columns). Delivery Status is
  judged on ACCEPTANCE — `Complete` once the request's accepted total reaches
  the ordered quantity, otherwise `Partial`. *(Superseded later the same day by
  the per-receipt table above: the running totals read as duplicates and the
  Amount and Total Remaining columns were removed.)*
- **Row actions follow the rules exactly:** Accept (IAR) on any Pending DR;
  Edit only on a Pending DR no IAR references; Delete (Admin password) on a
  Pending DR with no IAR; the amber `+` only on the PR's newest live DR while
  room remains.

#### Removed
- **The Complete (no-DR) path**, entirely: the route, the data-layer helper, the
  modal and form, the JavaScript handler and the IAR row `+`. An IAR now always
  traces back to a Delivery Receipt.
- An IAR submitted without a delivery is refused ("Every IAR must accept a
  Delivery Receipt. Record the delivery on the Deliveries tab first."), as is
  one that accepts nothing ("Accept at least one unit. To reject the whole
  delivery, cancel the delivery receipt instead.").

#### Fixed
- **The Deliveries page crashed (HTTP 500) as soon as an eligible PR existed:**
  the Record Delivery dropdown still printed a quantity alias the new room query
  no longer returns. It now reads the room directly, and a test pins the
  binding. The empty database had hidden this because the dropdown never ran.

#### Internal
- `delivery_logic.js` `?v=11`, `delivery_receipt_logic.js` `?v=4` on both
  delivery sheets.
- Suite **602 tests** (77 delivery-receipt tests; 8 new).
- Clean slate for the demo: PR, DR and IAR rows wiped, numbering reset, catalogue
  reduced to three products (Bondpaper A4, Laptop - Lenovo LOQ, Epson Ink Black).

---

## [Unreleased] — frozen identity columns, one-line row actions (2026-11-26)

> Why: two screenshots of the Deliveries and Acceptance tabs showed the DR/IAR
> number scrolled out of sight while the reader checked a long row, and the
> action buttons stacked into a tall tower that stretched every record. The
> owner asked for the identity columns to travel with the horizontal scroll and
> the buttons to stay on one line.

#### Changed
- **DR Number + PR Number stay visible while the Deliveries table is panned
  sideways** (`data-table-freeze`, the same contract the inventory ledger
  uses): the cells carry a counter-transform fed by `--table-pan`, are opaque
  in both themes, and drop back to normal under 760px.
- **IAR Number + Delivery Number do the same on the IAR table**, on a new
  three-column variant (`data-table-freeze="3"`) that also pins the merge
  checkbox, with the seam shadow moved to the last frozen cell.
- **Row actions sit on one line, aligned left.** The inline wrapping wrapper
  is replaced by `.row-actions` (`flex-wrap: nowrap`) and the Actions header
  keeps `min-width: 230px`, so the buttons ride the existing horizontal pan
  instead of stacking four or five deep and growing every row.

#### Internal
- `table_sticky.css` `?v=4` on the four freeze sheets (two inventory, two
  delivery). No backend, route, binding or Jinja change.
- Suite **593 tests** (68 delivery-receipt tests, 6 new layout tests; 25
  system-table tests, 1 new three-column test).

---

## [Unreleased] — DR status + numbers, in-place edit, one-PR-one-chain dropdown (2026-11-26)

> Why: reviewing the Deliveries tab ("Deliveries (3)") and the Record Delivery
> form (a PR that already had a DR was offered again), the owner asked for a
> cleaner tab, a dropdown restricted to PRs with no delivery record, a
> responsive Partial/Complete status on both DR and IAR, the missing
> request/delivery columns, an Edit action that needs no admin password, and a
> Delivery Number inside the IAR creation pop-up. A misbehaving IAR filter
> pop-out was fixed in the same pass.

#### Added
- **Delivery Status (Partial / Complete), computed at read time on both tabs.**
  The running delivered total is compared with the PR's requested quantity:
  the receipt that reaches it reads Complete, earlier ones keep reading
  Partial, Cancelled receipts show `—` and stay out of every sum. Nothing is
  stored, so a correction re-computes the whole chain automatically.
- **DR table columns:** Total Requested · Total Delivered · Total Remaining ·
  Delivery Status; the old Status column is now **Acceptance Status** (the
  DR's own Pending/Received/Cancelled state).
- **IAR table:** a **Delivery Number** column (and the DR's Delivery Status),
  so acceptance always names the delivery it came from.
- **Edit on a Pending DR** (`editDelivery`): the Record Delivery form reopens
  filled in, with the PR and Delivery Number locked and no password prompt.
  New `POST /delivery-receipt/update` re-reads the PR lines server-side,
  refuses a non-Pending DR and one an IAR already references, and re-runs the
  over-delivery guard with the row's own quantity excluded
  (`?exclude_dr=<id>`). Deleting still requires the admin password.
- **Delivery Number in the IAR creation pop-up**, read-only, filled when the
  DR is picked.

#### Changed
- **The Deliveries tab reads "Deliveries"** — the count is gone.
- **One PR, one live delivery chain.** The Record Delivery dropdown offers
  only PRs with no live DR; a Cancelled DR counts as none, so its PR returns.
  The rest of a part-delivered PR is handed over from that row's `+` action.
- **Audit wording:** `update_delivery_receipt_action` → "Edited a delivery
  receipt".

#### Fixed
- **A filter pop-out no longer runs past the bottom of the screen.** The
  shared `filter-panel.js` measures the legacy panel on open: below the funnel
  when it fits, completely above it (`.drop-up`) when only that fits, and
  clamped inside the viewport — scrolling internally only when it is taller
  than the screen. The IAR (and every module-page) filter benefits.

#### Internal
- `filter-panel.js` `?v=5` (all sheets), `delivery_logic.js` `?v=10`,
  `delivery_receipt_logic.js` `?v=3`; suite **586 tests** (62 delivery-receipt
  tests, 17 new).

---

## [Unreleased] — DR row `+`, Delivery picker for the IAR, two save fixes (2026-11-26)

> Why: final checking found that a second Delivery Receipt on the same PR
> could not be accepted, that a second DR on an imported PR was refused with
> "Delivered quantity would exceed the request … already 19 + new 2 > ordered
> 19", and that the IAR tab carried an orphan add-record button. The owner
> also asked the DR to work like the IAR flow.

#### Fixed
- **Second IAR of the same PR saves.** A DR with no P.O. Date left the IAR's
  date box locked *and* statically `required`, so the form could never be
  submitted. `#receive-po-date` no longer carries `required`;
  `iarHeaderLockState()` unlocks ONLY the P.O. Date when the DR has none
  (with a note), keeps supplier and P.O. Reference locked, and the route still
  requires a P.O. Date on every IAR without changing the DR.
- **Fully delivered lines no longer shift the DR's parallel arrays.** Their
  hidden `product_id[]` now leaves the POST together with `quantity[]` and
  `unit_price[]`, and the route refuses a mismatched array length with
  "The item rows could not be read." instead of pairing rows to the wrong
  products.
- **A PR with outstanding quantity stays deliverable after an IAR**, and a new
  DR may not re-cover a quantity an IAR already accepted.

#### Added
- **Row `+` on a partial DR** (`btn-action btn-complete`, `#i-plus`,
  `addDeliveryRemaining(id)`): opens Record Delivery pre-filled from that DR
  (supplier, P.O. number, P.O. date, received by, remarks, same PR) and
  re-loads the remaining lines, so the PR is never re-picked.
  `get_all_delivery_receipts()` carries `pr_ordered` / `pr_delivered` /
  `pr_received` and `can_add_remaining`.

#### Changed
- **The IAR picker is a Delivery picker:** label reads `Delivery:`, the
  orphan `+ Receive IAR` toolbar button is gone (Accept on a DR row is the
  only entry), and the empty states point at the Deliveries tab.
- `delivery_logic.js` `?v=9`, `delivery_receipt_logic.js` `?v=2`; 13 new
  tests in `tests/test_delivery_receipt.py` (now 45); suite is **569 tests**.

---

## [Unreleased] — IAR header locked to the Delivery Receipt (2026-11-20)

> Why: the IAR repeats header facts the Delivery Receipt already recorded
> (supplier, P.O. reference, P.O. date). The acceptance sheet must display
> them, never rewrite them.

#### Added
- **Locked IAR headers.** Picking a Delivery Receipt in *Receive & Submit
  IAR* fills Supplier, P.O. Reference and P.O. Date and locks them (read-only
  styling + a note naming the DR). *Complete Remaining IAR* shows the same
  three fields locked, with a note that they come from the original IAR.
- `iarHeaderLockState()` in `static/js/delivery_logic.js` (now `?v=8`);
  `.iar-lock-note` / `input.is-locked` in `admin_delivery.css` and
  `staff_delivery.css` (now `?v=2`), token-first so dark mode needs no new
  rules.

#### Changed
- **Server-side authority.** `create_delivery_action` re-reads the DR and
  overwrites the three header facts, so a crafted POST cannot disagree with
  it; a linked DR with no P.O. Date no longer blocks acceptance.
  `complete_delivery_action` ignores the posted copies and lets the data layer
  re-read the original IAR.
- `readonly` (not `disabled`) keeps every value inside the POST, so the IAR
  saves exactly as before.
- 6 new tests (`IarHeaderLockTests`); suite is **556 tests**.

---

## [Unreleased] — Stable base: repo tidy, MySQL rescue kit, clear docs (2026-11-20)

> Why: the system is about to be used as the starting base for the next build.
> Before that, the tree was reorganised, stale files were removed, the database
> was backed up, and the documentation was rewritten for someone new to the
> project. Reading tip: the newest entry sits at the top; where an older entry
> contradicts a newer one, the newer one wins.

#### Added
- **`tools/xampp/`** — one folder for every XAMPP/MySQL rescue tool:
  `start_mysql.py` (clears replication debris + stale pid, starts with XAMPP's
  `my.ini`, passes only after a real query), `stop_mysql.py` (clean stop and a
  log-verified PASS), `CHECK_SYSTEM.py` (read-only six-section health report)
  and `REPAIR_DB_ACCESS.py` (dry-run-by-default 1044 grant repair, never
  touches `mysql.proxies_priv`). Includes its own `README.md`.
- **`tests/test_db_maintenance_tools.py`** — static contracts for the four
  tools (no test ever stops MySQL, writes a row or runs a repair).
- Plain-language database error messages in `core/db.py` for 1044 / 1045 /
  2003 / 1030 / 2006-2013 / 2014-3024, each naming the exact script to run.

#### Changed
- **README.md rewritten from scratch** as a beginner guide: quick start, the
  PR → DR → IAR journey, a module tour, a command table, a troubleshooting
  table, the folder map and the edit rules.
- **CODE_GUIDE.md refreshed:** new launcher commands, the `tools/xampp/`
  folder, `crud_delivery_receipt.py`, the DR tab and product-history window in
  the feature map, and corrected dashboard helper names.
- **AGENTS.md** gained a "How to read this file" index at the top; its rules
  and history are unchanged.
- InnoDB buffer pool raised 16 MB → 128 MB in `C:\xampp\mysql\bin\my.ini`.

#### Removed
- 99 MB of outdated backups (including a 98 MB Oct-21 scratch copy of MySQL's
  system tables) and the individual `.sql` dumps they replaced.
- The stale `maintenance/demo_seed_manifest.json` (it predated the 2026-11-15
  wipe) and `SESSION_2026-09-26.md` (an old session log nothing references).
- All `__pycache__` folders and the old `logs/app.log`.

#### Data
- Fresh dump of the clean-slate database:
  `maintenance/backups/cpsc_inventory_clean_2026-11-20.sql` (gitignored).

---

## [Unreleased] — Year filter fixed and verified in a browser (2026-10-21)

> The Year box now narrows EVERY period on both dashboards. Picking "2025"
> alone reads as "2025" and draws Jan–Dec 2025; previously it was silently
> discarded unless a month was also chosen. Admin dashboard fully verified in
> a real browser (including offline). MySQL repaired; see AGENTS.md §1 step 4
> for the new bare-`mysqld.exe` law.

#### Verified in a browser
- The charts render with the network off (Chart.js is vendored locally;
  verified by blocking every external host — zero requests attempted).
- Each funnel opens its OWN panel, directly under its own button.
- Filtering PR leaves Withdrawn and Top 10 untouched, and filtering Withdrawn
  moves both while PR stays put.
- The Week row, the per-card count badge, the y-axis rail, the horizontal
  scroll and the Active Users donut.
- The Staff dashboard's filter dropdown, and the list pages' filter dropdowns.
- The two old chart bugs seen earlier under a By Year range are gone — that
  range no longer exists.
- The Year box alone now reads as the chosen year on both dashboards.

#### Fixed
- Admin + Staff: `_admin_scope_period` / `_admin_period_range` apply the Year
  to every period (was read only inside the month branch). The count badge no
  longer lies about the year; labels name the year ("2025", "Q1 2025").
- "This Month" + week now honours the week instead of silently showing the
  whole month.

#### Notes
- **The demo machine's MySQL can refuse to start** for reasons unrelated to
  the app: a stale `mysql.pid`, junk `master-*.info` / relay-bin files named
  after old error messages, and bare-`mysqld.exe` runs rewriting the
  transaction-log size. Fix: move the junk aside, delete `mysql.pid`, start
  with `mysqld --defaults-file=C:\xampp\mysql\bin\my.ini --standalone`. See
  AGENTS.md §1 step 4.
- The Staff dashboard port is **prepared, not built**: a plan for the two
  scopes (`wd` / `rt`), the shared panel macro, the shared CSS extraction and
  the same pinned y-axis rail the admin uses is on disk. It is deliberately a
  separate, step-by-step job.

---

## [Unreleased] — Handover state: the admin filter opens; the admin is not finished (2026-10-21)

> The admin dashboard's filter icon is now clickable and the panel opens, as
> confirmed on screen. Everything else in this release was verified in a real
> browser during the 2026-10-21 session — see the entry above.

---

## [Unreleased] — Offline analytics, and a filter button that finally opens (2026-10-18)

> The owner reported that clicking the funnel on the admin dashboard did
> nothing, and that the demo machine cannot be relied on to have internet.

#### Added
- **Chart.js is now vendored locally** — `static/js/chart.umd.min.js`, v4.4.1
  (UMD, MIT, 205,399 bytes, SHA-256
  `D2AF8974E95271638772E9E9524DB5B9A6F58D6EC2D5D781400447B4A31C681E`),
  downloaded from jsDelivr and **committed**. Both dashboards load it from
  `static/`, so the app needs **no network at all**. The two remaining external
  references were already decorative with local primaries: the login background
  uses local `cpsc_bg.jpg` (Unsplash is layered *under* it) and the sidebar logo
  uses local `cpsc_logo.png` (Wikimedia is only the `onerror` fallback).
- `verify_offline.py` — enforces the vendored file's size and hash, that no
  template loads Chart.js from a CDN, that both dashboards use the local copy,
  that the decorative externals keep their local primaries, and that the file
  is served byte-for-byte.

#### Fixed
- **The filter button on the admin dashboard did nothing.** Two causes:
  - the two Chart Filters panels were emitted **after** the `<script>` tag that
    binds them, so the binder's first pass found no panel;
  - the binder claimed the trigger with `data-trigger-bound` **before** looking
    the panel up, so a trigger whose panel was not yet parsed was flagged and
    then abandoned — and the later pass skipped it, leaving **no click handler
    ever attached**. The flag is now claimed only after the panel is in hand,
    and the panels are emitted before the script. `verify_filter_bindings.py`
    asserts both: the panel must precede the script tag in the **rendered**
    page, and the bound flag must not be set before the panel lookup.
- A test flake: the Top 10 comparison relied on row order, but two products can
  share a quantity and `ORDER BY qty DESC` does not fix their relative order,
  so MySQL may swap them between requests. The comparison is now order
  independent.

#### Changed
- Templates are normalised to pure CRLF. A macro block inserted with plain LF
  and a surgical replace that left a lone CR had produced a **mixed** file —
  which is how the panel calls ended up glued onto the `tojson` line. The six
  print sheets are the historical exception (pure LF in HEAD) and were left
  alone.

---

## [Unreleased] — Each analytics card filters itself, and the filter panel is cut down (2026-10-18)

> Filtering PR also moved Withdrawn and Top 10, because all three shared one
> period. The owner asked for each card to filter only itself, and for the
> panel to stop being a wall of inputs.

#### Changed
- **Each card carries its own filter.** The PR card reads a `pr` scope and
  drives the PR chart; the Withdrawn card reads a `wd` scope and drives the
  Withdrawn chart **and Top 10 Withdrawn Products**, which rides on it. The URL
  parameters are prefixed with the scope (`pr_chart_filter`, `wd_chart_filter`,
  …), and each panel's form carries the other scope's values as hidden fields
  so a submit never disturbs the card that was not touched.
- **Top 10 rides on the Withdrawn filter again**, so its pill shows the
  Withdrawn label with the tooltip "Filtered by the Withdrawn filter". It has
  no funnel of its own.
- **The filter panel is cut down to the Defaults family alone:** a named
  **Period**, an optional **Year** (for a month view) and an optional **Week**
  of that month. Weeks are 1–7, 8–14, 15–21, and the 4th runs from the 22nd to
  the end of the month, so no day is orphaned. The label reads `March 2025` or
  `2nd Week of March 2025`.
- **The pop-out now stays attached to its funnel.** It sits below it,
  right-aligned, 8px away; it flips above only when it genuinely fits there,
  and if it fits neither way it is capped and scrolls internally rather than
  detaching. The previous fallback pinned a too-tall panel to the bottom of
  the viewport, which left it floating in the middle of the screen — the owner
  caught that on screen.
- The count badge on a funnel now shows **that card's** settings, so a card you
  never touched carries no badge.
- Static assets changed this round are cache-busted at `?v=4` on all 20 app
  sheets.

#### Removed
- **The By Date and By Year custom ranges**, and with them the `filter_mode`
  machinery, the "impossible filter" warnings (a future start year, an end year
  before the start year) and the `year` bucket type. The complaint that
  produced them is deleted rather than patched.
- Old single-filter URLs are ignored: both cards open on the default period.

#### Fixed
- **The filter dropdown on all 16 list pages and the whole Staff set was dead.**
  A previous pass rewrote `filter-panel.js` to bind only the new
  `data-filter-trigger` attribute, which exists solely on the admin
  dashboard — so every other page's funnel stopped opening its panel. It was
  missed because every test only ever rendered `/admin_dashboard`.
  `filter-panel.js` now binds **both** patterns, and
  `verify_filter_bindings.py` guards it: every `.filter-btn` in every template
  must be reachable through one of them.
- Two templates were still silently damaged by an earlier PowerShell
  round-trip (`staff_product_management.html` had lost both peso signs,
  `admin_settings.html` a cross glyph). Both are repaired, and the audit that
  finds them now compares every template's non-ASCII characters against the
  committed version.

---

## [Unreleased] — The filter moved onto the analytics cards it filters (2026-10-18)

> The filter used to live in the page header, so it looked like it belonged to
> the page rather than to the charts. It now lives in the card headers of the
> analytics it actually drives.

#### Changed
- **The funnel is now in the card header of PR by Stage and Withdrawn**,
  immediately before the filter-label pill, so the trigger and the value it
  produced sit together. The page header keeps **only the bell** — the
  active-label holder, the refresh button and the header funnel are gone.
- **Top 10 Withdrawn Products is now a genuine lifetime ranking.** It has no
  funnel, and its label is a static, muted **"All Time"** so a reader is not
  misled into thinking the period filter applies to it. The backend was changed
  to match: `_admin_top_items(...)` is called with `bounded=False`, which drops
  the date predicate entirely. **The period filter now drives PR by Stage and
  Withdrawn only.**
- **The Chart Filters panel is one body-level card, placed by script.** It is
  no longer absolutely positioned inside the header's `.filter-wrap`; it is
  `#chart_filter_panel` inside `#chart-filter-form`, a direct child of
  `<body>`, and `filter-panel.js` measures the clicked funnel and positions a
  `position:fixed` panel under it — right-aligned to the funnel, clamped to
  the viewport, flipped above when there is no room below, and repositioned on
  scroll and resize.
- Active Users, Inventory Snapshot and Recent Activity are untouched: no
  funnel, no pill.

#### Why the panel is body level
A panel nested in a card subtree inherits that card's stacking context and can
slice behind later content, and a transformed ancestor re-anchors fixed
descendants so its coordinates misfire. Duplicating the panel into each card
was the other option and is worse: it would put two elements with the same
`id="filter_mode_input"` in the DOM, and `filter-panel.js` reads that id with
`getElementById` — so the second card's form would have driven the first
card's inputs. **One panel, many triggers.**

#### Fixed
- Static assets changed this round are cache-busted at `?v=3` on all 20 app
  sheets, so a stale browser copy cannot masquerade as a new defect.

---

## [Unreleased] — A duplicate object key broke the chart legend and the y-axis (2026-10-17)

> The owner reported three separate UI defects — a duplicate legend at the top of
> the PR chart, missing y-axis values, and a year filter that "didn't work".
> Two of them shared one cause, and it was invisible to every tool in the kit.

#### Fixed
- **`drawPr` declared `plugins` twice in one object literal.** JavaScript
  resolves duplicate keys silently (last one wins), so the second
  `plugins: [pinnedYAxisPlugin(...)]` erased the earlier
  `legend: {display:false}` and the entire `tooltip` block. Consequences:
  - the canvas legend came back at its default `position: 'top'`, producing a
    **second legend** above the HTML one;
  - an array in `options.plugins` is read as plugin *options*, never registered,
    so the **pinned y-axis rail never ran** and the PR chart had no scale
    numbers. (The Withdrawn chart registered its plugin at the top level, which
    is why its axis still rendered — the asymmetry is what made this hard to
    read.) The plugin is now a top-level `plugins: [...]` beside `options`.
- **Impossible year ranges are no longer silent.** Start Year 2026 with End Year
  2019 was discarded server-side, fell back to `This Year`, and looked like a
  broken filter. The End select now disables options earlier than Start (and vice
  versa), the pair is re-checked on submit so it cannot leave the browser, an
  inline message names the problem, and the server flashes the same reason for a
  crafted or stale URL. The flash is scoped to when the year family was actually
  requested, so a stale URL cannot warn about a filter nobody is looking at.
- **The Active Users donut no longer stalls half-drawn.** A doughnut animates its
  circumference from `requestAnimationFrame`; the page arms a 0.9s cascade settle
  plus a view-transition morph, and a sweep starting mid-transition can have its
  rAF loop starved. The owner confirmed the partial ring persisted past a second,
  so it was a stall rather than a transient frame. The sweep is now off, and all
  three charts are re-fitted once after load and whenever the tab becomes
  visible again. Its counts were never affected by the date filter — the query
  is `FROM users` with no date predicate.

#### Changed
- **Year inputs span a ten-year window ending at the current year** (`_YEAR_MIN
  = now - 10`, `_YEAR_MAX = now`, 11 options newest-first). Previously derived
  from the data, which offered only the two years that hold records; then widened
  to 1995..now+10, which allowed a *future start year* and made "end before
  start" a one-click mistake. A year range can no longer exceed 11 buckets, which
  is below the horizontal-scroll threshold — By Date ranges and the month view
  still scroll.
- Static assets changed this round are now cache-busted (`?v=2`) on all 20 app
  sheets, matching the existing `glass-theme.css` pattern, so a stale asset can
  no longer masquerade as a new defect.

#### Added
- `verify_no_dup_keys.py` — a regression guard for duplicate keys in JS object
  literals, which `node --check` cannot detect. It embeds a self-test that
  re-injects the original defect and asserts it is still caught.

#### Fixed (process)
- Bulk-editing templates with PowerShell `Get-Content`/`Set-Content` re-encoded
  20 templates from UTF-8 to cp1252, destroying `₱`, `—`, `✕` and `→` and
  stripping the BOM. All 20 were repaired from the committed version — cp1252
  characters positionally, the lossy ones by hand — and re-verified as valid
  UTF-8. Rule recorded in AGENTS.md: never bulk-edit templates from PowerShell.

---

## [Unreleased] — ~~Year picker reaches back to 1995~~ (SUPERSEDED same day)

> Superseded by the duplicate-key entry above. The span described here
> (`1995 .. now+10`) was tried and then narrowed to a ten-year window ending at
> the current year, because allowing a *future start year* made "end before
> start" a one-click mistake. Kept only as a record of what was tried.

> The By Year filter was capped at the two years that happen to hold records, and
> the validator rejected any future year outright — so it could not act as a
> range picker at all.

#### Fixed
- **Year selects now span a fixed `_YEAR_MIN = 1995` → `_YEAR_MAX = now + 10`**,
  newest-first, and both selects list the same options. Previously the list was
  derived from the first record on file, which with the seeded dataset meant only
  2025 and 2026.
- **Future years are no longer rejected.** The validator was
  `2000 <= year <= today.year`, so `2030` silently fell back to the default
  period. It now uses the same span as the dropdown.
- The month-view year input (`filter_year`) validates against the same bounds, so
  the control and the server can never disagree about which years exist.

#### Changed
- A year range renders one bucket per year across its **full** extent with no
  clamp to today — `1995 → 2030` is 36 buckets, the last of which are genuine
  empty buckets, exactly like the future months inside "This Year".

#### Verified
- Live `test_client` across 5 ranges (1995→2030, single far-back year, 2020→2026,
  an entirely-future window, and the full 1995→2036 span), asserting bucket count
  and that the first/last buckets equal the chosen years; plus 4 out-of-span and
  malformed inputs, which all still fall back to `This Year`.

---

## [Unreleased] — Emoji → SVG, one filter family at a time, scrollable long ranges (2026-10-17)

> The dashboard still carried emoji glyphs, and the filter panel had grown
> into one undifferentiated stack of inputs where a Defaults period silently
> overrode the custom range. Both are now explicit and mutually exclusive.

#### Added
- **Filter panel regrouped into three families:** `Defaults` (period +
  year-for-month), `Custom Filters → By Date`, `Custom Filters → By Year`.
- **Year-range filtering:** `year_from` / `year_to` resolves to
  `chart_filter="YearRange"` and a new `year` granularity, so buckets are
  labelled `2024`, `2025`, `2026` instead of months. Labels read `Year 2025`
  or `Years 2024 → 2026`.
- **Horizontal chart scrolling:** the PR stack and the Withdrawn area sit in a
  `.chart-scroll-host` and gain a `min-width` once they exceed 13 buckets, so a
  40-bucket range stays readable instead of collapsing into overlapping labels.
  The donut is deliberately never wrapped, so it keeps resizing.
- **The PR legend moved out of the canvas into HTML** below the scroll host. A
  Chart.js legend is painted inside the canvas, so it sat inside the scroll area:
  it drifted sideways with the plot and forced the scrollbar to render *beneath*
  it. It now renders as `<div class="chart-legend">` after the host, giving plot →
  scrollbar → legend.

#### Fixed
- **Long ranges no longer blow out the page.** Grid tracks were declared `7fr 3fr`
  instead of `minmax(0, 7fr) minmax(0, 3fr)`, and `.chart-box` had no
  `min-width: 0`. A grid item defaults to `min-width: auto`, which resolves to
  its min-**content** size — so the wide canvas forced the card and the whole
  page wider and `overflow-x: auto` never engaged (no scrollbar anywhere, chart
  spanning the full screen). The `minmax(0, …)` + `min-width: 0` chain across the
  tracks, `.chart-box` and `.chart-scroll-host` is load-bearing; do not remove it.
- `i-clock`, `i-empty` and `i-alert` glyphs in `action-icons.js`.

#### Changed
- **Exactly one filter family is active at any time.** A hidden `filter_mode`
  field tells the server which one, and the route trusts it over the raw inputs
  — the inactive family's values are discarded rather than merged.
- `filter-panel.js` mirrors the rule with zero per-page code: touching a family
  clears the others and dims the inactive groups.
- **Emoji replaced with inline SVG** across dashboard empty states, the printer
  buttons on all module dashboards, and the product deletion warning.
- `active_filter_count` now counts only the family in charge: `0` for an
  untouched default, `2` for either custom pair.

#### Fixed
- Hand-written or stale URLs are safe: a missing `filter_mode` infers from
  whichever custom pair is complete, and an incomplete, future or inverted
  range falls back to the default period instead of erroring.

#### Notes
- The standalone print sheets keep their 🖨 glyph on purpose: they load no SVG
  sprite, and a `<use>` reference on paper would not resolve.

---

## [Unreleased] — Demo-seed tooling: a year of history, and a guaranteed way back (2026-10-17)

> The redesigned dashboard was judged against near-empty data. Added a
> reversible seed so the analytics rows could be reviewed with a full spread of
> records, and so that spread can be removed again before the real demo.

#### Added
- **`maintenance/SEED_Dashboard_Demo_Data.py`** — plants 13 months of realistic
  production-office history: 46 purchase requests across all four workflow
  stages, 13 IARs, 26 withdrawals, 13 returns, 10 catalogue items, and 4 users
  (two approved, one pending, one rejected) so the Active Users donut shows a
  genuine grey slice. Records are created through the app's own `crud_*`
  helpers, so stock maths, the `items` ledger, `stock_movements` and
  weighted-average valuation all stay internally consistent. The loop runs to
  `n = 0` so the final pass lands on **today** — the activity feed is strictly
  `DATE(...) = CURDATE()`, so without it the panel is empty.
- **`maintenance/UNSEED_Dashboard_Demo_Data.py`** — one command puts everything
  back.

#### Safety design
- SEED records `MAX(pk)` per table **before** inserting and writes
  `maintenance/demo_seed_manifest.json` **before the first write**. UNSEED only ever
  issues `DELETE ... WHERE pk > watermark`, so a pre-existing row is
  *structurally* unreachable — not merely unlikely.
- The only pre-existing rows SEED mutates are `products` (stock, price and
  `is_active` move when an IAR is approved or a withdrawal issued); their exact
  prior values are captured and restored.
- A **missing watermark aborts** instead of defaulting to 0 — 0 would mean
  "delete everything". Primary keys are read from `information_schema`, never
  guessed; deletion order is rebuilt from the real foreign keys.
- A full `mysqldump` is taken to `maintenance/backups/` before anything is written.
- Manifest, backups and `*.sql` are now gitignored.

#### Fixed along the way (all caught by testing, all would have cost data)
- A **guessed primary-key name** (`withdraw_items` is `withdraw_item_id`, not
  `with_item_id`) made the capture default a watermark of **0** — which would
  have deleted every row in that table on undo. Capture failures are now fatal.
- **Stale REPEATABLE READ snapshot:** the script's own cursor could never see
  rows the crud helpers committed on their own connections, so PRs appeared to
  vanish and stock appeared to be zero. Post-write reads now use one-shot fresh
  connections (`q1()`/`x1()`).
- **Foreign-key delete order:** `items` references `iar`, but `iar` was deleted
  first. The run aborted, rolled back and **kept the manifest** so it could be
  retried after the order was rebuilt from `information_schema`.
- **Signature mismatches:** `create_purchase_request` returns the pr *number*,
  the IAR cost key is `unit_price`, and `create_return` returns three values.

#### Verified
- Rollback **proven, not assumed:** SEED → UNSEED compared against a pre-seed
  baseline — row counts, max ids and every product's stock/price/is_active came
  back identical, and the dormant catalogue items returned to `is_active = 0`.
  Repeated after the FK fix.
- Live `test_client`: the dashboard renders with all four PR stages populated
  across the period, a 7-active / 2-not-active donut, 8 clickable activity rows
  with correct `?open=<id>` deep links, 19 snapshot rows and 9 leader rows.
  All six filters return 200 with populated data.

#### Changed
- **Period indicator on the Top 10 Withdrawn card (owner call 2026-10-17).** The
  card now repeats the active period as a `.card-count` pill, matching the PR
  and Withdrawn charts, so the reader never has to look up to the header to
  know the window. The pill and the existing "View Full Stock" link are grouped
  in `.card-header-side`; `.card-count` gained a `190px` cap with an ellipsis
  because a custom-range label ("Custom: 2026-01-01 → 2026-01-31") would
  otherwise push the link off the card, and all three period pills carry a
  `title` for the full text on hover.
- **Withdrawn area chart is angular, not wavy (owner call 2026-10-17).** The
  first pass shipped a crypto-style S-curve (`tension: 0.35`, rounded joins).
  The owner supplied a reference of a straight-segment peak/valley area and
  asked for "pointy not wavy", so it is now `tension: 0` with miter/butt joins.
  The gradient fill, glow and hover dots are unchanged. A dead `fade` gradient
  and its unused `ctx` binding — superseded by the scriptable gradient — were
  removed.
- **Every named period now spans its FULL calendar extent (owner call
  2026-10-17).** `This Year`/`Last Year` = 12 months, Q1–Q4 = 3 months, a named
  month = every day of that month — **none truncated at today**. Previously an
  in-progress period collapsed: Q4 rendered as a single `Oct` bucket because
  `min(end, today)` clipped it, and `This Year` showed 10 months. An empty
  month now renders as zero rather than disappearing, so "this month has no
  records" reads as fact instead of looking like a broken chart.
- **"All Time" is finally truthful.** It ran from `min(end, today)` over the
  last 6 months, which is not what the label says. It now spans
  `_earliest_activity_date()` (a NULL-safe `MIN` across all four modules — a
  plain `LEAST()` would return NULL if any table were empty) to the end of the
  current month, and is `bounded=True` so the Top 10 card obeys the same window
  as the charts beside it.
- **The dashboard now opens on the current year**, via a named
  `DEFAULT_ADMIN_PERIOD` constant that the route default and the funnel's
  `active_filter_count` both read, so "no filter chosen" has one definition.
  Without that, the funnel would have shown a filter dot on every clean load.

#### Fixed
- **The bottom analytics row was wrapped in one big white rectangle.** Every
  analytics `<section>` carries `transparent-section` except the inventory +
  activity row, which kept the `.dashboard-card-container` frame — so a single
  card sat *behind both* panels. Added the missing class. Each panel keeps its
  own `.chart-box` card and its own `.scroll-panel` frame; only the shared
  wrapper goes.
- **The account donut hid the queue behind an "Inbox" bucket.** It plotted
  Active vs "Not active", which merged Pending and Rejected into one meaningless
  slice. It is now **Active / Pending / Rejected** — the three real
  `Approved_By` states — coloured green / amber / red to match the PR workflow
  stages. **The legend is now the control surface:** clicking a state moves the
  centre number and caption to that state (the centre plugin reads
  `value`/`label`/`tint` from `options.plugins.dashDonutCentre` instead of
  hardcoding Active), the cursor becomes a pointer on hover, and the tooltip
  always shows the real count so the faint `USER_GHOST` track can never be
  misread as data.

---

## [Unreleased] — Admin dashboard redesign: PR stack, users donut, crypto area, snapshot + activity (2026-10-17)

> Owner-driven redesign of the Admin dashboard. Return analytics removed; three
> new analytics rows; inventory snapshot and a clickable today's-activity feed.
> Admin only — the Staff dashboard reaches parity in the next build, reusing
> the same chart module.

#### Layout
- KPI row unchanged, then three rows: **PR by stage (70%) + Active users (30%)**
  · **Withdrawn crypto area (70%) + Top 10 Withdrawn (30%)** ·
  **Inventory Snapshot (50%) + Recent Activity (50%)**. New `.analytics-70-30`
  / `.analytics-50-50` grids declared beside `.analytics-grid` so the existing
  1100px collapse still reaches them (after that rule, equal specificity would
  have won at every width).
- Both bottom panels are fixed-height with an internal scroll and a **sticky
  header**, so a long ledger or a busy day never stretches the page.

#### Added
- **`_admin_period_series()` + `_admin_bucket_keys()`** (`App.py`) — zero-filled
  multi-series buckets that share `_admin_period_counts`' axis, so a stacked
  series can never drift out of line with the labels beside it. One grouped
  query by day + stage, summed into day or month buckets.
- **PR stacked bar** — Pending amber / Director Approved sky / Fully Approved
  green / Rejected red, reusing the exact status colours the PR KPI badges
  already teach. Rejected counts rejection at *either* gate, so the chart can
  never contradict a card.
- **Active users donut** — `users.Approved_By = 1` active (soft green
  `#66BB6A`) vs everything else (soft grey `#B0BEC5`), with the active count
  drawn in the centre by a small local Chart.js plugin. A faint grey track
  renders behind an all-green ring so 100% active still reads as a proportion.
- **Withdrawn area chart** — vertical gradient fill fading out below the line,
  glow under the stroke (restored after each draw so hover stays crisp), no
  per-point dots until hover, near-invisible gridlines. Segments are **straight
  with sharp corners** (`tension: 0`, miter/butt joins): the first pass shipped
  a crypto-style S-curve and the owner asked for the angular peak-and-valley
  read instead, so smoothing is now off and must not be reintroduced.
- **Top 10 withdrawn products** — `_admin_top_items()` gained a `limit=5`
  default parameter (backward-safe) and the dashboard passes `10`. Rows are
  rank · name · dotted leader · quantity; the filled progress bar per item is
  gone, per the owner's call.
- **Inventory snapshot** — reuses `get_inventory_items()`, so its Status badges
  inherit the read-time `effective_reorder_for()` thresholds and therefore
  agree with the Inventory page and the bell by construction. Columns exactly
  as specified: Item Name, Specification, Size, Category, Qty, Status. New
  `.status-in-stock` / `.status-low-stock` / `.status-out-of-stock` badge classes
  — the admin sheet had none, and `.status-badge` alone paints an invisible
  border, so the column would have read as bare text.
- **Clickable today's activity** — the ledger is now today-only
  (`DATE(...) = CURDATE()`), limit 25, and each row deep-links to its record via
  `?open=<id>`. One shared handler, `cpscOpenFromUrl()` in `ui_helpers.js`,
  finds the page's existing top-level `openViewModal(id)` and calls it, then
  strips the param so a refresh does not re-open the modal. No new modal code:
  all four modules already fetch `/<module>/details/<id>`, so a row opens a
  record even when the current filter is hiding it.
- **`static/js/dashboard_charts.js`** — the chart logic, extracted out of an
  inline `<script>` into one shared module fed by a JSON bridge
  (`#dash-chart-data`). This clears a long-standing inline-script violation on
  this page and is the file the Staff dashboard will reuse verbatim for parity.

#### Removed
- **Return analytics from the admin dashboard** — the Returned chart, Top
  Returned Products, their two queries, their four template variables and the
  now-unused progress-bar markup. The "Pending Returns" KPI card stays: that is
  a queue counter, not analytics.

#### Verified
- `py_compile` + `node --check` clean (6 JS files); all tag groups balanced on
  the template; **no inline `<script>` body remains** on the page.
- Live `test_client`: all 18 sheets 200 for admin and staff; the bridge parses
  and every PR series matches the label axis; snapshot rows carry all six
  columns; `?open=<id>` accepted on all four module pages.
- 12 filter cases rendered 200 including a crafted `chart_filter`, an invalid
  year, and a future custom range.
- Activity deep-link e2e with an isolated `ZZZ-ACT-CHECK` fixture: row rendered,
  href `/pr?open=9`, badge and action present, empty state restored after
  cleanup, zero fixture rows left behind. Live data unchanged (users 5, PRs 3,
  products 5 active, movements 6).
- **Staff side untouched** — `git diff` shows no change to any staff template,
  staff stylesheet or staff logic file.

---

## [Unreleased] — Sidebar consistency across all sheets + no more CSS waterfall (2026-10-17)

> The nav panel looked right on the two pilot pages (Admin Dashboard, PR) and
> wrong everywhere else. Root cause: the `OTHERS` heading sat one row too low,
> so **Product appeared under the INVENTORY heading on 16 of 18 sheets**. The
> pilot arrangement is now canonical everywhere, including Staff.

#### Fixed
- **Nav grouping (16 sheets).** Moved `<div class="nav-group-label">Others</div>`
  to sit directly above the Product link. The Product anchor was never
  touched — verified byte-identical to its previous content on all 18
  templates, so no `href`, `url_for()`, `class`, `id`, Jinja expression or icon
  reference changed. Only the heading's position moved. Canonical order is now
  `Dashboard / OPERATIONS: Submit PR · Receive IAR · Withdraw · Return /
  INVENTORY: Stock Inventory / OTHERS: Product · Report · Users · Settings`
  (staff drops Users + Settings).
- **Two silent source variants, found by comparing every sidebar instead of
  stopping at the first mismatch.** Six sheets collapsed the logo text block
  onto one line (`<div><div class="school-title">…`) where the pilot uses four;
  three sheets wrote the logout label as a bare text node instead of
  `<span>Log Out</span>`. Both render identically (whitespace between tags
  collapses; a bare text node becomes an anonymous flex item under the nav
  button's `gap`) but both are now normalised to the pilot form, so the markup
  no longer drifts silently.
- **`@import` waterfall in `modals.css` removed.** `modals.css` pulled in
  `action-icons.css` via `@import`, which is render-blocking *and* serialised —
  the browser had to download `modals.css` (30.7 KB) and only then discover and
  fetch the icon sheet (2.1 KB), delaying first paint on every page. The sheet
  is now a plain `<link>` immediately before `modals.css` on all 20 templates,
  so both download in parallel. The cascade order is provably identical: the
  `@import` sat above every real rule in `modals.css`, so the icon rules
  already came first. **Rules were not modified.**

#### Not changed (and why)
- **`action-icons.css` was NOT deleted.** It was briefly suspected of being
  orphaned; it is in fact imported by `modals.css` and owns the sizing of
  `.act-icon` / `.nav-icon` / `.kpi-icon`. Removing it would have collapsed
  every icon in the system. Its per-section nav hues are inactive under glass
  by design (equal specificity, glass loads later) and are the flat-theme
  fallback.

#### Verified
- All 18 sidebars are byte-identical to their role's reference once HTML
  comments, the moving `active` class, inter-tag whitespace and the per-role
  endpoint prefix are normalised; nav sequence asserted on every sheet.
- Product anchor + `Others` heading proven unchanged against `HEAD` (moved,
  never altered) across all 18 templates.
- All 20 templates link `action-icons.css` before `modals.css`; no live
  `@import` remains in any stylesheet; divs balanced on all 26 templates.
- Live `test_client`: 18 sheets 200 for admin and staff with nav sequence and
  icon link asserted, `/login` + `/forgot_password` 200, and
  `/static/css/action-icons.css` served with all icon sizing intact.
- Previous flicker/flash suites re-run green.

---

## [Unreleased] — Background white flash on navigation (2026-10-17)

> Second flicker pass. The sidebar is now solid, but every navigation still
> showed a white pulse behind the translucent panels. Diagnosed by measuring
> the owner's screen recording frame by frame instead of guessing: the flash
> was in the **background layer**, not the panel (background +17.1 luma,
> panel +0.7 below the icons). The panel only *showed* it through.

#### Fixed
- **Transition backdrop was far brighter than the real backdrop.** The colour
  the browser paints behind the snapshots while `.main-wrapper` glides is the
  app chrome tone `#eaf3f8` — but under the glass stack the actually rendered
  backdrop measures `#BCD1DF` (sampled from the recording). The stand-in was
  **36 luma too bright**, so every micro-gap in the handoff read as a white
  flash. `--glass-bg-mid` is now `#BCD1DF`; the flat theme keeps `#eaf3f8`,
  which is correct for it. The token feeds only this one property, so the
  motion law in `modals.css` stays intact.
- **Backdrop photo was gated behind a JS fade (my own regression).** The
  2026-10-17 pop fix hid `body::before` at `opacity: 0` until decoded, then
  faded it in over `.45s`. That meant *every* navigation showed a pale,
  photo-less background for about a second — measured peak +17 luma decaying
  over ~1.0s, precisely the reported symptom. Gate removed; the photo paints
  at final `opacity: .55` on the first frame. `ui_helpers.js` keeps only a
  cache warm (URL derived from the stylesheet's own href, never hardcoded),
  which has no visual effect. `body.bg-ready` is gone for good.
- **Live blur on a full-viewport fixed layer.** `body::before` carried
  `filter: blur(14px) saturate(1.15)`. A filtered full-screen fixed layer is
  the least reliable thing a browser freezes into a view-transition snapshot:
  the photo drops out of the frozen picture and the transition backdrop shows
  through instead. Blur removed (owner call) — the `body::after` veil already
  washes the photo out, so it never needed one. This also removed a permanent
  full-screen blur repaint on every page.
- **Cold-load pop.** `<link rel="preload" as="image">` for `cpsc_bg.jpg` in
  the `<head>` of all 18 glass sheets, resolving to the same URL the stylesheet
  requests so it is the same cache entry.

#### Verified
- `node --check` clean; divs balanced and preload asserted in `<head>` on all
  18 sheets; regression greps confirm no `bg-ready`, no `filter` /
  `backdrop-filter` / opacity transition on `body::before`, `--glass-bg-mid`
  = `#BCD1DF`.
- Live `test_client`: all 18 sheets 200 for admin and staff, `/login` +
  `/forgot_password` 200, preload served as `/static/cpsc_bg.jpg` (identical
  to the CSS request), and the previous build's checks re-run green.
- Baseline to beat, measured from the owner's recording: peak **+17.1** luma
  at click, **~1.0s** duration.

---

## [Unreleased] — Flicker hardening: sidebar stability + cascade settle (2026-10-17)

> The glass rollout made a long-standing load-order flaw visible: on every
> dashboard navigation the sidebar's icons and labels appeared to reload or
> flick. Three real causes, all fixed. The panel is now still and clear across
> navigation, and content blocks settle instead of slamming in.

#### Fixed
- **Sidebar icons resolved after first paint (root cause).** Every nav icon is
  a `<use href="#n-...">` reference, but the sprite defining those symbols was
  injected by a blocking script at the very end of `<body>`
  (`document.body.insertBefore`, all 3 sprite files). There was therefore a
  window where the sidebar existed with no icons — and because `.sidebar`
  carries `view-transition-name: sidebar`, the page morph freezes the panel
  into a bitmap, so a snapshot taken in that window baked the empty icons in.
  They popped back in the instant the morph ended: exactly the reported flick.
  The three sprite scripts now inject into `<head>` and live in `<head>` on
  all 18 app sheets + the 2 auth sheets, so every reference is resolvable at
  parse time and no snapshot can capture a gap. Markup only — no binding,
  `id=`, or Jinja expression touched.
- **Stacked sidebar snapshots.** `::view-transition-old(sidebar)` and
  `-new(sidebar)` were both merely `animation: none`, which leaves both images
  at opacity 1 for the whole morph — the departing page's blue pill ghosted
  under the arriving one and bitmap text snapped against live text. Now only
  the incoming panel is painted (old `opacity: 0`, new `opacity: 1`); the
  panel itself never moves, so the single swap of the active pill reads as
  still.
- **Frosted sidebar inside a frozen snapshot.** `backdrop-filter: blur(10px)`
  on `.sidebar` snapshots badly — the blur is baked into the still and
  re-samples when the live panel returns, which is the visible jump. Blur
  removed from the sidebar only; the translucent beige glass, rounded corners,
  border and shadow stay, so the look is unchanged and nav moves lose a large
  blur repaint.
- **Cascade settle overridden by the glass layer.** `glass-theme.css` carried
  `.cascade-unveil { animation-duration: .35s !important }`, whose
  `!important` beat the single-source `body .cascade-unveil { animation-duration:
  0.9s }` in `modals.css` on all 16 sheets. The stagger delays
  (`0.1s + i x 0.22s`, written inline by JS) were untouched, so blocks landed
  on top of each other and every arrival read as a slam. Override removed; the
  shared 0.9s rule owns the settle again.
- **Backdrop photo pop.** `cpsc_bg.jpg` is a CSS background on `body::before`,
  which paints nothing until loaded, so the photo appeared a beat after the
  page was already on screen. `ui_helpers.js` now warms the exact same URL
  (resolved from the glass stylesheet's own href, so there is no hardcoded
  path to drift), waits for decode, and only then sets `body.bg-ready` for
  glass-theme.css to fade the layer in. No-ops when the glass layer is not
  linked (print, login) and never leaves the backdrop hidden on error.

#### Changed
- **Morph backdrop unified.** `--glass-bg-mid` `#e2f1fa` → `#eaf3f8`, so the
  cross-document handoff backdrop matches the motion law's app-chrome tone
  (`modals.css`) instead of a near-miss second shade.

#### Verified
- `node --check` clean on all 4 touched JS files; divs balanced on all 20
  touched templates; every sprite script asserted inside `<head>` and ahead of
  `<body>` with nav `<use>` refs intact; CSS regression greps confirm no
  `!important`, no cascade-duration override, no sidebar blur, and no stacked
  sidebar snapshot rule.
- Live `test_client` renders: all 18 app sheets 200 for admin and staff
  (glass link + sprite order + nav refs asserted), `/login` and
  `/forgot_password` 200 with sprite in head, and all four static assets serve.
- Checkpoint commit `d1c1140` taken before the build; the whole change is
  CSS/JS/markup with no schema, route, or data impact.

---

> Two user-reported issues, both traced with live data (no code defects found):
> (1) Inventory showed 1 of 2 received items — root cause was the
> `verify_noremarks.py` cleanup grabbing live product 1 (`LIMIT 1`) and
> zeroing it; the approval itself was a correct all-or-nothing commit
> (ledger + movements intact). Repaired `products(1)` to stock 1 / active
> (price kept) to match its own ledger — no double credit. Standing rule:
> e2e fixtures must be isolated `ZZZ-` rows cleaned by ID, never shared state.
> (2) Twin PRs 004/005 (identical lines, 16s apart, `Encoded`) — double form
> submission, not import (no `Imported` badge) and not a code duplicator
> (none exists); "self-approval" is impossible in code (statuses change only
> via the 4 explicit approve/reject routes). Both twins deleted at owner
> request (no downstream children; established product kept); next PR number
> verified `...-004` via natural MAX+1 (no counter reset).

---

## [Unreleased] — Header suggestion memory, all modules (2026-10-15)

> Every free-typed header box now offers previously typed values as a
> dropdown (same recipe as fund-source): IAR supplier / inspected-by /
> supply-officer / PO-ref, Withdraw department / received-by / purpose,
> Return department / reason (both roles, create + edit + receive + complete).
> PR needs nothing (headers auto/readonly; line Unit + Fund already covered).
> Suggestions only — never auto-fill, free-typing still allowed.

#### Added
- **`get_distinct_values()` + 8 wrappers** (`crud_products.py`, allowlisted,
  capped 100); department feed unions Withdraw + Return.
- **Shared `data-remember` memory** (`ui_helpers.js`): typed values join the
  page datalist live; server feeds the baseline on every render.
- **9 datalists + `list=` wiring** across the 6 dashboard templates.

#### Verified
- `py_compile` + `node --check` clean; divs balanced; 8 page renders 200
  with populated datalists; seeded values surface in helpers + pages;
  fixtures cleaned, product state restored.

---

## [Unreleased] — Glassmorphism pilot (admin dashboard + admin PR, 2026-10-17)

> Frosted-glass pilot as a pure add-on layer (`glass-theme.css`, one `<link>`
> per page — deleting it restores the flat theme untouched). Soft sky
> gradient backdrop, beige-glass sidebar (variant A), frosted header/KPI/
> chart/table frames with solid-readable rows, morph-transition backdrop
> matched (no flat flash on crossing). Staff side untouched (control group).
> Print/login/modals excluded this round.
> Round 2 (pilot pages): blurred `cpsc_bg.jpg` photo depth behind a sky veil
> (photo → veil → dashboards), floating rounded sidebar, regrouped nav
> (Dashboard / Operations: PR·IAR·Withdraw·Return / Inventory / Others:
> Product·Report·Users·Settings), uniform black icons+labels (logout stays
> red, sky active pill kept). Positions and structure untouched.
> Round 3 (2026-10-17) — full rollout, both roles: `glass-theme.css` linked
> on all 16 app sheets (print/login excluded) + new nav order everywhere
> (staff Others = Product·Report). Nav hover/active = table-header blue
> `#53c5f1` + white (logout mechanics); button color snaps instantly
> (0.2s fade removed — mid-fade frames read as lag); entrance shortened
> 0.6s → 0.35s; big-card blur dropped (translucency kept) after hover lag.
> Next: flicker hardening (photo preload, backdrop unification, sprite timing).

---

## [Unreleased] — Per-PR fulfillment scoreboard (Task A, 2026-10-17)

> Every PR View modal (both roles) now carries a Fulfillment section below
> the items table: per-line Requested / Delivered / Outstanding + bar, plus
> PR totals. Same product on different funds stays on separate lines. PRs
> with nothing delivered yet show a quiet "No deliveries yet" note instead
> of zero rows. Items table untouched; no DDL; approvals/IAR flow untouched.

#### Added
- **`get_pr_fulfillment(pr_id)`** (`crud_reports.py`, read-only) — per-line
  match on (product + fund); delivered sums all IARs any-status (same
  convention as the comparative ledger); safe empty on miss/bad id.
- **`/pr/details` fulfillment block** + shared `openViewModal` section
  (6-col table + ported `.fulfill-*` bar language in both PR sheets).

#### Verified
- Live-data e2e (read-only): PR-001 3/3/0/100% (laminator's 1 rides the
  pending completion IAR, any-status convention), Pending PR-003 zeros →
  note path, staff endpoint identical; `py_compile` + `node --check` clean.

---

## [Unreleased] — View-modal uniformity + validation polish (2026-10-16)

> All four View modals (PR/IAR/Withdraw/Return, both roles) now share one
> language: 1320px boxes, inherited header size (forced 12px removed),
> right-aligned button rows with centered Print icon+word, totals once in the
> footer-left (IAR) and never faked (withdraw/return carry no money, so no
> totals and the dead reset code is gone). IAR tables trimmed (Inspected By +
> P.O. Date live in See Details); Return approve/reject rebuilt on the
> Withdraw button concept; stray emoji purged.

#### Added
- **PR create table rebalance** — 10 fixed columns (Spec widest 22%, Size 7%),
  X column fixed so the button never clips; `pr-modal-large` 1200 → 1320px.
- **Field-anchored bubbles** — IAR qty/price errors use `setCustomValidity` +
  `reportValidity` on the offending input (native bubbles render above
  modals); `notifyErr()` keeps toasts for form-level errors only.
- **`fmtViewDate` RFC form** — parses `Fri, 16 Oct 2026...` PO dates (backend
  serializes DATE that way); all shapes verified to `October 16, 2026 | 12:00 AM`.

#### Verified
- `node --check` clean; divs balanced; renders 200; user eyeball-verified
  each modal from screenshots.

---

## [Unreleased] — IAR print skips zero-delivered lines (2026-10-15)

> A printed IAR is an official inspection record — lines with Qty 0 claimed
> inspections that never happened. `_normalize_delivery_for_print()` now
> drops `received_quantity <= 0` rows (single + merged sheets; numbering
> re-flows, TOTAL sums printed rows). Stored zero rows kept for completion
> math; View modal / tables / stock logic untouched.

#### Verified
- Partial-IAR print e2e: 0-qty line absent, numbering contiguous, TOTAL
  correct, details still carry all stored lines; fixtures cleaned.

---

## [Unreleased] — IAR remarks removed (2026-10-15)

> Remarks had no use — status says it all. Removed from Receive + Complete
> modals (both roles), both routes, `create_delivery` /
> `create_completion_delivery` (signatures, INSERTs, details SELECT),
> legacy `crud_iar` pass-through, IAR View modal, and the `iar` table
> (`remarks` column dropped live via `Database_Tables.py` migration).

#### Verified
- `py_compile` + `node --check` clean; divs balanced; `/delivery` 200 with
  zero remarks inputs; full chain e2e (PR → dual approve → receive →
  approve → details 200, header carries no remarks); fixtures cleaned.

---

## [Unreleased] — PR delete draft cleanup + wipe hardening (2026-10-15)

> Deleting a PR no longer litters the catalog, and wiping can no longer leave
> phantom stock. Root causes: `delete_purchase_request()` never ran the orphan
> GC the edit path had (5 orphan drafts found live), and the Temp one-off wipe
> skipped the stock zeroing the keep-script already did (960 phantom units).

#### Added
- **PR delete orphan sweep** — `delete_purchase_request()` snapshots line
  `product_id`s, then `_delete_orphan_draft()` each in the same transaction
  (draft-only + 6-table zero-reference gate); flash reports the sweep count.
- **Keep-script deactivation** — `PR_Delivery_Inventory_Withdraw_Return_Record_Clean.py`
  now zeroes stock AND sets `is_active = 0`, so a wiped DB renders an empty
  ledger; products re-wake automatically on the next IAR approval. No sweep
  lives in the keep-script (it would eat the retained catalog) — litter is
  prevented at the source by the PR-delete GC.

#### Fixed
- **Phantom stock after wipe** — 960 ghost units zeroed; 5 users kept.
- **Incident: sweep-order bug ate the catalog** — the first keep-script run
  swept AFTER deactivating, deleting all 9 retained products. Fixed by
  removing the sweep from the script; the 9 catalog rows were recreated
  (names exact, prices/specs reset to defaults and self-heal on next IAR —
  zero-stock adopts the latest invoice cost). Lesson recorded in AGENTS.md.
- **AGENTS.md clean-slate law** — script files are now mandatory (hand-SQL banned).

#### Verified
- `py_compile` clean; delete e2e (draft collected, established survives);
  9 products inactive + zero stock, 10 routes render 200 both roles;
  inventory ledger empty, catalog intact; fixtures cleaned.

---

## [Unreleased] — PR fund-per-line (2026-10-15, replaces family/batch)

> One paper PR = one system PR with per-line fund sources. `fund_source`
> moved from the `purchase_requests` header to `pr_items`/`iar_items` lines
> (REQUIRED per row, free-typed with datalist memory, blank blocks the save
> with zero writes). Same item on different funds is allowed (fund joins the
> duplicate key, not product identity). Import now creates ONE mixed-fund PR
> (preview groups stay per-fund for display). Header column kept warm with
> the distinct row funds until prints/reports fully move to line funds.
> Family/batch (`batch_group`) is dropped — no longer needed.

#### Added
- **`pr_items.fund_source` + `iar_items.fund_source` (NOT NULL)** — CREATEs +
  live backfill from the header in `Database_Tables.py` (33 + 22 rows, zero blanks).
- **Per-row Fund Source column** in both PR create/edit tables (both roles) —
  `fund_source[]` input after Item Name, `required`, `list="fund-source-options"`;
  `get_distinct_funds()` feeds the datalist (lines ∪ legacy header);
  typed values are remembered into the datalist (`rememberFundSources()`).
- **Required-fund gates** — `validatePrRows()` (client) + `_parse_pr_items()` /
  `create/update_purchase_request()` (server, blank aborts zero-writes).
- **IAR carry-through** — receive/complete copy the PR line fund into `iar_items`.
- **View modal** — per-row Fund Source column + `Fund Source(s)` distinct header.

#### Changed
- **Header fund inputs removed** from both PR templates (create + edit, both roles).
- **Import confirm** creates one mixed-fund PR instead of one-PR-per-fund.
- **Merged comparison** groups requested funds from `pi.fund_source` (was `pr` header).
- **Single PR print** `Source` column reads the line fund (header fallback kept).

#### Verified
- `py_compile` + `node --check` clean; `/pr` renders 200 both roles, divs balanced;
  mixed-fund create/edit/print e2e green (staff), dup same-fund blocked,
  blank-fund blocked zero-writes on add + edit, import parser mixed/dup green;
  test PRs cleaned (fixtures: pr 26–30 removed, real PRs 24/25 intact).

---

## [Final Stage] — Approved Scope (2026-10-12, docs only — build starts fresh session)

> Midterm freeze lifted for final-stage scope. Per-PR views, PR family/batch (decide-first), reports dashboard hub, dark mode, visual overhaul. No code changed in this entry — see SESSION for the work plan and decision log.

---

## [Midterms] — Pre-Checking Freeze (2026-09-27)

> Code frozen for midterm checking. Owner-scoped exception: PR delete pilot (below) — nothing else.

#### Shipped this cycle
- **Settings thresholds that actually work** — Global + per-category reorder levels drive Inventory statuses, dashboard KPIs, bell, and picker snapshots at read-time; left-card UI with hide-until-dirty bar and Global→category cascade mirror.
- **PR delete pilot (admin password gate)** — new `i-trash` tray glyph (straight segments, same 32px box + red hover, zero new CSS); trash button on Pending rows (Admin only, staff sees none); two-step modal (red confirm → password gate with red-Cancel/green-Confirm); `POST /admin/pr/delete/<id>` re-checks role + own admin password (`BINARY`) + still-Pending + no IAR/ledger children, then deletes (`pr_items` cascade, catalog untouched); wrong-password/non-pending/crafted-URL all blocked zero-writes. E2E matrix green, fixtures cleaned.
- **PR delete pilot refinements** — shared `.auth-box` login-style input component (`modals.css`: wrapper-is-the-box, fx21 draw can never miss; markup-only adoption for later modals) now carries the password gate; `i-trash` widened to full-bleed (x3–21) for sibling visual mass, same 2.2 weight.
- **Delete rollout (all modules, admin password gate)** — login autocomplete hardening (forms `off`, passwords `new-password`); Users (trash sprite + confirm→password modals, `delete_user` now guarded: self-delete + history-owning blocked); Products (trash sprite, naked POST wrapped in confirm→password, guards unchanged); IAR / Withdraw / Return (trash on Pending rows, two modals each, new `delete_iar`/`delete_withdrawal`/`delete_return` + routes, Pending-only, child-blocks, zero stock math). Staff pages untouched. E2E per-module matrix green (wrong-pw/staff/non-Pending/children blocked, happy paths cascade, fixtures cleaned); product-template Jinja quote bug caught + fixed via data-attributes.
- **PR Excel import, end to end** — paper-mirror template, validate-first upload, in-dashboard confirm in the PR-creation shell, one `Pending/Pending` PR per fund Source with `Imported` badges, then the normal approve → IAR → stock flow.
- **Uniform motion + filters + bells + prints** across all dashboards (see entries below).
- **Ops hard-won:** MySQL `mysql.db` corruption diagnosed and repaired (`REPAIR USE_FRM`, zero data loss).
- **PR KPI row (owner-scoped):** 5 click-to-filter cards both roles (All / Pending / Director Approved / Fully Approved / Rejected-any-stage with info subs); one aggregate query; `status_filter=Rejected` now means rejected-at-any-stage (dropdown relabeled); new `k-check`/`k-checks`/`k-reject` glyphs + `badge-green`; cards CSS ported to both PR sheets. Counts reconcile with ledger rows; `DUAL`-alias SQL bug caught live.
- **IAR KPI row (owner-scoped, both roles):** 5 click-to-filter cards (Count / Complete / Partial / Pending-not-injected / Injected-Received) + one aggregate; new `k-pending` hourglass; cards CSS ported to both delivery sheets. Reconciled `[6,3,3,1,5]` both roles with all four filtered queues.
- **Withdraw KPI row (owner-scoped, both roles):** 4 cards (Total / Pending / Approved / Rejected — full status coverage, no dead 5th; `Issued` never set by code) + shared `_withdraw_kpi()` helper; zero new glyphs; cards CSS ported to both withdraw sheets. Reconciled `[5,0,4,1]` both roles with all three filtered queues.
- **Return KPI row (owner-scoped, both roles):** 4 cards (Total / Pending / Approved / Rejected) + shared `_return_kpi()` helper; zero new glyphs; cards CSS ported to both return sheets. Reconciled `[2,0,2,0]` both roles with all three filtered queues.
- **Product KPI row (owner-scoped, both roles):** 5 cards (Total / Stocked-on-hand / Consumables / Tools / Equipment) + `_product_kpi()`; new `k-consumable`/`k-tools`/`k-equipment` glyphs; new `stock` presence filter (Stocked/Unstocked, backend + panel option) so the stocked card lands on matching rows; cards CSS ported to shared `product_catalog.css`. Reconciled `[13,8,7,2,4]` both roles, categories sum to Total.
- **Users rejected state + KPI row (owner-scoped, Admin page):** real third state (`Approved_By`: 1 active, 0/NULL pending, 2 rejected — no DDL, TINYINT holds it); login now admits `== 1` only; reject route sets 2 (re-approve restores); Rejected filter option + badge + re-admit button; 4 cards (Total / Active / Pending / Rejected) + `_user_kpi()` + new `k-users` glyph. Auth matrix green (pending/rejected blocked, re-approve works); reconciled `[4,3,0,1]` with all three queues; test account cleaned.
- **Signup field helpers (owner-scoped):** in-box `e.g.` placeholders on every signup field, tooltips teaching the real rules (case-sensitive unique username, one-number-per-account contact, role meaning), plus an approval-wait hint under Role; one `.field-hint` rule in `login.css`. Rules described, none added.
- **Login field helpers (owner-scoped):** username/password placeholders + case-sensitivity tooltip + approval hint under Log In (mirrors the failure toast). Same dialect, zero CSS.
- **Password reveal toggle (owner-scoped):** custom eye (the vanishing eye was Edge's native button, not our code) — new `i-eye`/`i-eye-off` glyphs + shared `togglePwVisibility()` (`mousedown`-guarded, focus never drops) in all 9 password boxes (login, signup, forgot, 6 delete gates); native Edge reveal suppressed; always visible. Logic unit-tested, renders verified.
- **Password floor 6 + strength meter (owner-scoped):** server gates on `/register` + `/forgot_password` (existing accounts grandfathered, login untouched); live meter on signup (Too short/Fair/Good/Strong) with client-side `<6` block; placeholder teaches the floor. Scorer unit-verified, gates e2e-verified, test account cleaned.

#### Verified
- `py_compile` + `node --check` clean; template divs balanced; routes render 200 both roles; import JSON-contract e2e green with test rows cleaned; live user tests (Settings cascade, full import run, real 007/008/009 imports approved).

---

## [Unreleased] — PR Excel Import Live (2026-09-26 nightcap → 2026-09-27)

> Paper-mirror PR import end to end: modal upload → validate-first → in-dashboard confirm → Pending/Pending Imported PRs. Inventory import REMOVED by decision (imports without history are meaningless — stock enters only via PR → IAR).

#### Added
- **PR Excel import (live)** — droplet `Import` modal on both PR toolbelts (file + backdate-guarded date + template link); `POST /pr/import` answers JSON only (fetch never touches flashes; native submit lives on Confirm) → in-dashboard split-preview CONFIRM MODAL in the exact PR-creation shell (`pr-modal-large` 90vw/1200px/85vh, pinned header, scrolling fund tables, pinned footer), populated by `pr_logic.js`, errors render in-modal.
- **Parser** — new `crud_pr_import.py` (paper-mirror headers + aliases, Php/comma stripping, strict categories, whole-unit qty, per-fund duplicate scan, ≥1 row > 0 per fund; zero writes on any error).
- **Create path** — `POST /pr/import/confirm` (one-shot token, refresh-safe) creates one `Pending/Pending` PR per Source via the normal create path (numbering + variant rules intact) with `source='Imported'`; slate `Imported` badge on both PR tables (new `badge-imported`); `create_purchase_request(..., source)` param + `source` in list SELECT; `GET /pr/import/template` serves in-memory bytes (`build_pr_template_bytes()`; try/except → flash + redirect, lock-proof).
- **Import origin foundation** — `source VARCHAR(20) DEFAULT 'Encoded'` backfilled on live `purchase_requests` + `products` (all existing rows `Encoded`) and added to `Database_Tables.py` CREATEs + backfill block for fresh installs; workflow ENUMs untouched.
- **`PR_Import_Template.xlsx`** (project root, sheet `PR_Items`) — paper-mirror columns `Source | Item | Qty | Unit | Price` plus `Category | Size | Details`, styled header, frozen panes, 5 sample rows from the office paper (multi-fund: Fund 05 / Fund 05 ID / Fund 06).

#### Removed
- **Inventory Import** — button, `/inventory/import` route, pill base, icon hover, `i-upload` glyph all deleted (decision: stock without PR→IAR history breaks the audit trail; zero references repo-wide).

#### Verified
- E2E: bad JSON zero-writes, preview groups, confirm creates, token replay expired, badge + both modals render, locked-download 200; test rows cleaned. Divs balanced; `py_compile` + `node --check` clean.

---

## [Unreleased] — Settings Thresholds Wired + Settings UI Fixes (2026-09-26)

> Settings page was display-only (values saved but never read — every consumer hardcoded `10`). Thresholds now drive Inventory status, KPIs, bell, and picker snapshots at read-time; Settings UI fixed per user spec.

#### Added
- **`get_reorder_thresholds()` + `effective_reorder_for()`** (`crud_settings.py`) — category-specific overrides Global Default, unknown categories fall back to global, safe `10/10/5/5` defaults; read-time only, never writes `products`.
- **Consumers wired** — `crud_inventory` summary/items (status + surfaced `reorder_level` now effective), `crud_notifications` low-stock bell (per-category Python count), `crud_products` picker snapshot; dashboards + snapshot inherit via helpers (zero `App.py` edits).
- **Hide-until-dirty save bar + Global cascade** — `static/js/settings_logic.js` (no inline scripts); bar hidden until a box differs from `defaultValue`, Cancel discards in place, Save stays native POST (flash-safe). Typing in Global Default mirrors live into the 3 category boxes (category values win at read time, so the mirror makes Global visibly authoritative); editing one category afterwards diverges only it.
- **Settings layout (final)** — left white card only (`max-width:520px`, full-width on mobile): Global Default on top, Category Thresholds label, vertical stack Consumables → Tools → Equipment; right page side left open for a future block (Withdrawn/Returned pattern; reserved anchor div kept in HTML, hidden by CSS). Number boxes capped `min(240px,100%)`; save bar right-aligned PR-footer style; Cancel anchor underline killed.
- **Save green hover** — Save button gains `btn-confirm-go` + scoped `.settings-save-bar .btn-confirm-go:hover` Create-PR-exact gradient (`#81c784→#4caf50`, white, `scale(1.05)`).

#### Fixed
- **Settings values had no effect** — root cause: hardcoded `COALESCE(reorder_level,10)` in inventory/notifications/picker; verified `Global 50` moves all, `Tools 20` moves Tools only.

#### Status
- Complete and frozen for midterms (see top entry).

---

## [Unreleased] — Logout Flash Fix (2026-09-30)

> Intermittent white frame on logout handoffs, traced to a timing race (not a role bug).

#### Fixed
- **White flash on logout** — two changes: `::view-transition` backdrop painted app chrome (`#eaf3f8`) instead of browser white, so any handoff micro-gap never flashes white; logout link excluded from morph gating (`.nav-btn:not(.logout-btn)`) — an exit gets a plain instant swap, not a tab morph. Verified both roles (dashboards 200, correct logout toasts).

#### Pending (in order)
1. **Merged compare + print user test** → 2. **Settings polish** (incl. Import move) → 3. **Product edit flash** → 4. **Nav-toggle replacement** (user sourcing).

---

## [Unreleased] — Uniform Motion, Merged Compare + Print, Staff Restructure Tail (2026-09-29)

> One motion language everywhere (morph + stagger + pre-hide on all 16 sheets); virtual merged PR-vs-IAR compare with print sheet; staff dashboard restructured with team KPIs; icon-rail experiment fully reversed. Merged compare + print built but NOT yet user-tested.

#### Added
- **Uniform motion system** — View-Transition morph (frozen sidebar, gliding main; sidebar-link + filter/search/refresh arrivals via one-shot flags, reloads/forms skip); runtime stagger (`0.1 + i×0.22`, will-change hygiene, reduced-motion respected); 16-sheet pre-hide (opacity-0 base, single JS-armed play, no flash-then-replay); single `body .cascade-unveil` settle source (`0.9s`); toast hold stays `850ms`; skeleton stays `1200ms` login-only (`?welcome=1`, sidebar outside animated wrapper).
- **Merged PR-vs-IAR compare (virtual, no DDL)** — `get_merged_comparison()` (item-grouped requested vs received, per-fund tags, grand totals, skipped-with-flash); checkbox + `Compare Selected (N)` counter via shared `reports_compare.js` on both comparative pages; `GET /reports/comparative/print` standalone A4 sheet (college header, requested/received columns, CSS donut, footer legend, screen toolbar hidden).
- **Comparative ledger hardened** — dual-approved rows only (other statuses + crafted `?status_filter=` safely ignored); dates-only filter panel (Start/End + search); count badge = result rows.
- **Staff dashboard restructure** — Withdrawn/Returned graphs (global counts), header chart-filter cluster beside bell, snapshot + activity 3:2 duo, 5 team-wide KPI cards (Available, Low, Pending PR/Withdrawals/Returns; no "My"; cross-checked equal to admin); dead alerts/personal-counter code removed.
- **PO Date required** — `required` on all 4 Receive/Complete inputs (both roles) + `validatePODate()` empty-guard + both backend `all([...])` gates (missing/future blocked live, zero writes).

#### Fixed
- **Overlay-trap regression on rows arrivals** — retained fills held stacking contexts open and buried bell/filter panels behind cards; timed release pass pins rows/header/blocks to natural state.
- **PR edit-save toast missing** — `fetch` consumed the flash queue on redirect; native submit on create + edit (disabled ⏳ double-guard kept).
- **Staff header identity blank** — template read bare `{{ full_name }}` the route never passes; aligned to `{{ user.* }}` like admin (no backend change).
- **Staff header buttons undersized** — sheet lacked the canonical 32px `.btn-action` base; ported verbatim.
- **Return picker listed exhausted withdrawals** — `EXISTS` requires issued−already>0 per Tools/Equipment line.
- **Div-balance hunts** — duplicate closes found via stack parse (staff 107/107, reports 48/48, print 17/17, admin 129/129 + 131/131, PR 106/106 + 108/108).

#### Removed
- **Icon-rail/nav-toggle experiment** — fully reversed before rollout (hamburger buttons, rail CSS, nav JS block, `i-menu` glyph); zero references repo-wide; sidebar back to static full-width.

#### Pending (in order — merged-compare test first)
1. **Merged compare + print user test** (item grouping, fund tags, donut, legend — untested) → 2. **Settings polish** (archived, incl. Import-to-Settings move) → 3. **Product edit flash** (still old `updated!` wording) → 4. **Nav-toggle replacement** (user sourcing, old attempt deleted).

---

## [Unreleased] — Comparative Report, Staff Dashboard Restructure, PO Date Required (2026-09-28)

> Per-PR fulfillment ledger on separate admin + staff pages; staff dashboard restructured (graphs, header filter, duo tables, team KPIs); PO Date now required on IAR flows. Report built but NOT yet user-tested — visual test scheduled next session.

#### Added
- **Comparative Report (per-PR fulfillment)** — new `crud_reports.py` (`get_comparative_rows`: requested vs delivered vs outstanding + %; shared workspace, no `user_id`); `GET /admin/reports/comparative` (admin-only) + `GET /reports/comparative` (Admin/Staff); `/reports` hub now redirects by role (zero nav edits); `admin/staff_reports_comparative.html` + `admin/staff_reports.css` cloned from PR shells (toolbelt + anchored dual-status/date filters + count badge + fulfillment bar + dual badges; read-only, no actions).
- **Staff dashboard restructure** — alerts section replaced by Withdrawn/Returned graphs (global counts, same helpers/colors as admin); header chart-filter cluster beside bell; snapshot + activity side-by-side (3:2, stacked mobile); KPIs → 5 team-wide cards (Available, Low, Pending PR/Withdrawals/Returns; no "My"; counts cross-checked equal to admin); dead alerts/personal-counter code removed.
- **PO Date required** — `required` on all 4 Receive/Complete inputs (both roles) + `validatePODate()` empty-guard + both backend `all([...])` gates; native submits confirmed (no fetch issue); missing/future blocked live with zero writes.

#### Fixed
- **Staff header buttons now match admin** — `staff_dashboard.css` never had the canonical 32px `.btn-action` base; ported verbatim (white bell-style override layers identically).
- **Staff header div imbalance** — reorder had smuggled a duplicate close; caught via stack parse, 107/107.

#### Pending (in order — report test first)
1. **Comparative Report user test** (layout, columns, fulfillment bar, filters — untested) → 2. Report print sheet (deferred) → 3. **Settings polish** (archived, incl. Import move) → 4. Product edit flash family.

---

## [Unreleased] — Dashboard KPIs, Toasts, Borderless Nav, Withdraw/Return Edits (2026-09-27)

> Admin 5-queue KPI revamp + Inventory 4-card KPIs on both roles; toast system cleaned and made interactive; nav borderless everywhere; Pending-only withdraw/return edits; PR native submits; returnable-only withdraw picker.

#### Added
- **Admin KPI revamp** — 5 pending-queue cards in one line (Low Stock Alert, Pending PR/IAR/Withdraw/Returns), centered 44px badge layout, all linked to filtered queues; Total Asset Value removed (now lives on Inventory).
- **`kpi-icons.js` sprite family** — same system as action/nav sprites (`currentColor`, arcs-free): k-alert/pr/iar/withdraw/return/asset/products; nav-stock glyph reused for inventory stock states.
- **Inventory KPIs (admin + staff)** — Total Asset (blue), Total Products (purple), Low Stock (bright orange), Out of Stock (red); all 4 link (full ledger / Low / Out filters); zero backend change (`summary` was already passed).
- **Search magnifier** — 🔍 emoji → `i-view` sprite + shared `.search-ico` rule on all 13 dashboards.
- **Interactive toasts** — save wording (`PR/IAR/Withdrawal/Return … saved. Waiting for approval…`, PR/User edits included); client `showToast()` twin + GET-only ~850ms interceptor for filter/search/refresh (approvals/POSTs never delayed).
- **Withdraw/Return Pending-only edits (v1)** — header + qty/condition, same line set, native POST, revalidation (live stock, issued-minus-returned with self-exclusion, already-returned floor); edit buttons both roles, purple hover parity free; Unserviceable auto-approve preserved.
- **Returnable-only withdraw picker** — `EXISTS` requires issued−already>0 per Tools/Equipment line (both roles, no JS change).
- **PR create/edit native submits** — shared `pr_logic.js`, both roles.

#### Fixed
- **PR edit-save toast missing** — `fetch` followed the redirect internally and consumed the flash queue; native submit restores it (same latent bug on create, plus swallowed error flashes).
- **Toast emoji purge** — 6 auth flash strings de-emojied; login pages now load the sprite so their toasts render icons.
- **Inventory Low orange deepened** (`#bf360c` on `#ffe3d3`) after wash-out verdict; dead `k-out` symbol removed.

#### Pending (in order)
1. **PO Date required** on IAR Receive/Complete (planned: `required` inputs + backend gate) → 2. **Comparative Report spec** (archived, user decides shape + placement) → 3. **Settings polish** (archived, incl. Import-to-Settings move) → 4. Staff dashboard KPIs.

---

## [Unreleased] — Filters Done, Bell + Headers Finalized (2026-09-26)

> Anchored filter panels everywhere incl. dashboard chart revamp; trap defused; bell deep-links, count badges, own-voice rows; Welcome removed.

#### Added
- **Dashboard chart filter revamp** — funnel + panel (Start/End, full Period select, Year), count badge, active label; retired custom dropdown, gear, and 3 droplet modals; deleted `admin_dashboard_logic.js`.
- **Date ranges** — `date_from`/`date_to` on PR/IAR/Product/Users (validated, never future, from ≤ to, preset-compatible).
- **New filters** — PR PO-status, Product Category (guaranteed 3), IAR Completion, Users approval + role.
- **Bell** — deep-links land filtered, badge = result count (dot when empty), 7 rows in own voice, all 16 headers; Welcome removed (username + role pill + avatar stay).

#### Fixed
- **Cascade-unveil overlay trap** — shared guard; Overlay Law in `AGENTS.md`.
- Panel Apply hover unified; focus glow deleted (fx21 only).

#### Pending
1. **Comparative Report spec** → 2. **Settings polish**.

---

## [Unreleased] — Filter Refinement: Buttons, Glow, Category, IAR, Users (2026-09-25)

> Shared green Apply hover wins everywhere, focus glow deleted, guaranteed Product categories, new IAR Completion + Users approval/role filters.

#### Fixed
- **Panel Apply hover unified** — `.filter-panel .btn-confirm-go:hover` (0,3,0) beats all page blue overrides; Product was right by accident, now all 13 match.
- **Focus glow deleted** — blue `box-shadow` ring removed; fx21 border-draw is the sole focus feedback (spans verified on Product).
- **Product Category guaranteed** — Consumables/Tools/Equipment fallbacks + route validation accepts the canonical three.

#### Added
- **IAR Completion filter** — Partial/Complete second dropdown (both dashboards, counted).
- **Users filters** — Approval Status (Approved/Pending on `Approved_By`) + User Role (Admin/Staff), validated, counted.

#### Pending (step-by-step)
1. **Verify remaining 12 panels** → 2. **Paper-test prints** → 3. **Comparative Report spec** → 4. **Settings polish**.

---

## [Unreleased] — Filter Panels Everywhere + Trap Defusal (2026-09-24)

> Anchored filter cards (Start/End + status/category, fx21 focus, count badge, Cancel/Apply/Clear) on all 13 list pages; PO-status filter on PR; date ranges on IAR/Product/Users; the cascade-unveil overlay trap found and killed globally.

#### Added
- **Filter panel system** — relative wrap + absolute 300px card + `.open` toggle + native mini-form (groupmate-proven recipe, our theme/buttons); `filter-panel.js` (bind, outside-click, Escape, Cancel); count badge server-rendered; `i-filter` funnel sprite.
- **Per-page filters** — PR (dates + dual statuses), IAR (dates + status), Withdraw/Return (status), Inventory (category + stock), Product/Users (dates).
- **Date ranges** — `date_from`/`date_to` on PR/IAR/Product/Users backends (validated, never future, from ≤ to, wins over presets).

#### Fixed
- **Cascade-unveil overlay trap (root-caused)** — page-load animation fill left permanent `transform` + `clip-path` on card subtrees, re-anchoring fixed descendants and trapping z-index (five rounds of symptoms, one cause); shared `body .cascade-unveil` guard in `modals.css` releases it everywhere. Recorded as Overlay Law in `AGENTS.md`.
- **Retired** — overlay popover, accordion strip, filter dialog + their scripts (superseded by the panel).

#### Pending (in order)
1. **Paper-test prints** → 2. **Comparative Report spec** → 3. **Settings polish**.

---

## [Unreleased] — Grouped Nav + SVG Icon Sprite (2026-09-23)

> All 16 sidebars grouped by purpose with ruled section labels; emoji replaced by a hand-drawn SVG sprite with per-section theme hues; `/reports` stub live.

#### Added
- **Nav grouping** — Dashboard / Procurement / Operations / Stocks / Others (Reports · Users · Settings on admin, Reports alone on staff); `nav-group-label` shared rule in `modals.css` (black, non-bold, 10px, uppercase + full-width rule line); sidebar scroll retained.
- **Nav icon sprite** — `static/js/nav-icons.js` (11 outline symbols, 24-grid, `currentColor`, arcs-free, same injector architecture as action-icons); `.nav-icon` 18px sizing in `action-icons.css`; all 16 sidebars swapped incl. Log Out exit arrow.
- **Per-section hues** — navy Admin, sky Procurement, amber Operations, purple Stocks, slate Others, red Logout; sky-shift on hover/active (logout → white); shared rules, both roles.
- **`/reports` stub** — flashes "coming soon", redirects per role; nav entry on all sidebars, replaced for real at report spec.

#### Pending (in order)
1. **Comparative Report spec** → 2. **Settings polish**.

---

## [Unreleased] — Return Slip, Uniform Headers, AGENTS.md (2026-09-22)

> Return Slip print joins the family; every dashboard shares one sky-blue header card + spelled-out titles; `AGENTS.md` locks all rules and defaults; shared-workspace doctrine verified and recorded.

#### Added
- **Return print** — `GET /returns/print/<id>` (Admin + Staff, any status); `return_print.html` (IAR skeleton, own Return identity, 7 columns + Condition, 20 ruled rows, `TOTAL RETURNED`, record-driven serviceable note, no doc-code strip); cell icon + View-modal Print on both dashboards; slate hover in both return stylesheets; render-verified with synthetic data (exact 22 rows).
- **`AGENTS.md`** — session-proof operating guide (environment, critical rules, architecture, UI defaults, verification protocol).
- **Shared-workspace doctrine** — all staff share one workspace per module (all records, no "mine" filtering); admin same within admin views; personal scoping lives only in dashboard KPI counters. Verified: every list route passes `user_id=None`.

#### Changed
- **Uniform header cards (all 14 stylesheets)** — sky-blue `#aae0f7` rounded card (`14px 28px 0`, radius 12px, `#94d2ee` edge), sticky + mask shim, 20px de-italic titles, de-italic user names; frozen as the default for future dashboards.
- **Spelled-out titles (both roles)** — Purchase Request · Inspection and Acceptance Report (IAR) · Inventory Ledger · Requisition and Issue Slip (RIS) / Withdraw · Return Slip.

#### Pending (in order)
1. **Paper-test all new sheets** → 2. **Nav grouping** (approved: Procurement / Operations / Stock / Admin) → 3. **Nav icon sprite** → 4. **Comparative Report spec** → 5. **Settings polish**.

---

## [Unreleased] — Inventory + Withdraw Printing, Valuation Settled (2026-09-18/19)

> Filter-aware Inventory List sheet + photo-mirror 20-row Withdrawal Slip, both render-verified; unit-price truthfulness settled on moving weighted average (no architecture change); user paper-testing still pending.

#### Added
- **Inventory print** — `GET /inventory/print` (Admin + Staff) passing live `search`/`category`/`stock_status` into `get_inventory_items()`; `inventory_print.html` with centered school header + `Inventory List of Items` + as-of line + filter note; `#/Item Name/Specs/Unit/Category/Current Stock/Status` grid; printer icon after 2nd filter in both toolbelts (server-rendered href, same-tab + Close); slate hover in both inventory stylesheets.
- **Withdraw print** — `GET /withdraw/print/<id>` (Admin + Staff, any status incl. Pending); `withdraw_print.html` mirrors the office slip: seal-text header, Department/Date/blank PO Date/PO No./`Withdrawal No. W`, 6-column grid + `TOTAL RECEIVED`, 20 ruled rows (items + pads), static `[X]` inspected, blank Complete/Partial, `Received By: <record>` + blanks, blank officer block, `CPSC-SUP-F015 / Rev. 01` strip; cell icon + View-modal Print on both dashboards; slate hover in both withdraw stylesheets.
- **Valuation policy (settled)** — moving weighted average confirmed in code (blended at IAR approval, snapshotted at withdrawal; per-batch actuals preserved in `items` ledger); no FIFO work; snapshot timing = request-time.

#### Pending (tomorrow, in order)
1. **User test both new sheets on paper** (withdraw 20-row slip vs photo; inventory filtered subset) — NOT yet eyeballed.
2. **Return slip** → **IAR signature alignment** → **action-button crowding** (deferred: display-scale) → **Settings polish** → **`AGENTS.md`**.

---

## [Unreleased] — Full IAR Cutover + Two-Stage Approval + Decision Modals (2026-09-17/18)

> `deliveries`/`delivery_items` replaced by `iar`/`iar_items` (yearly numbers, staff-typed P.O. Date, no Delivery Number); PRs gain a second procurement approval so history stays truthful; PO-Rejected locked out of merge-print; branded Confirm/Cancel decision modals everywhere with a Create-PR-exact green Confirm hover default; header icons made visible.

#### Added
- **IAR schema (live)** — `iar` (`iar_id`, `iar_number UNIQUE NOT NULL`, `po_reference_number`, `po_date DATE`, `supplier_name`, `inspected_by`, `supply_officer`, `is_partial`, `iar_date`, `remarks`, `Pending/Received/Incomplete`) + `iar_items` + `items.iar_id`; legacy tables dropped (empty after wipe); `Database_Tables.py` rewritten + `po_status` backfill; cleanup scripts updated.
- **Two-stage PR approval** — `purchase_requests.po_status` (`Pending/Approved/Rejected`, default `Pending`); `set_po_status()` (director-Approved first, reversible); `/admin/pr/po_approve` + `/po_reject` (Admin only); PO badges on both PR tables + View modal; staff dashboard + IAR dropdown + picker queries require dual approval.
- **Yearly IAR numbers** — `generate_iar_number()` → `IAR-YYYY-001` (MAX-per-year + 1); `generate_delivery_number()` deleted with its route.
- **PO-Rejected merge lock** — checkboxes hidden + server-side crafted-URL skip (named flash); single-PR print kept as evidence.
- **Decision modals** — reusable 4-action PR confirm (two-stage explainer) + Withdraw/Return red reject modals replacing native `confirm()`; IAR approve-confirm verified compliant (Partial/Complete branch, irreversibility warning, triple injection guards).
- **`btn-confirm-go` default** — class-based Create-PR-exact green hover (`#81c784→#4caf50`, white, `scale(1.05)`) on all 6 Confirms; 22px solid-green/red header icons replacing invisible white-on-pale glyphs.
- **Receive IAR UI** — Delivery Number removed, IAR Number required, staff-typed P.O. Date (triple-guarded past-only), P.O. Date column + prefill, all 16 sidebars renamed (Inventory labels kept), `/delivery/*` URLs kept as-is.

#### Pending (tomorrow, in order)
1. **IAR signature alignment** — supply-officer block sits lower; flex-baseline fix, retest single + merged.
2. **Action-button crowding (PR + IAR)** — nowrap action-cells + approver tooltips (more urgent: PO badge + 5 buttons/row).
3. **Settings full polish** → **`AGENTS.md`**.

---

## [Unreleased] — PR Print Fixes Done + Delivery IAR Printing (2026-09-16/17)

> All three PR carry-overs closed (green hover match, same-tab everywhere, `Print` rename) and the Delivery IAR print shipped one-shot: single + merged Received-only stacked sheets mirroring the office paper, same checkbox/merge UX as PR, plus a Jinja dict-method crash fix.

#### Added
- **Delivery IAR print** — `GET /delivery/print/<delivery_id>` (login only, Admin + Staff, any status) + `GET /delivery/print_merged?ids=` (existing + `Received` only, others skipped with flash); new `Templates/delivery_iar_print.html` mirrors the photo: `Inspection & Acceptance Report` title, `Supplier / P.O. No. / P.O. Date: -` + `IAR No.: delivery_number (for now) / IAR Date: delivery_date`, `Requisitioning Dept: Production`, `Fund Source: parent fund_source`, `No. / Qty. / Unit / Supply and delivery of the following: / Unit Cost / Total Cost` grid + `TOTAL =` row (received qty × actual delivery price), `[X] Inspected...` + `Complete / Partial` from `is_partial`, dynamic `inspected_by / supply_officer` signatures (fallback `NATHANIEL B. STA. ELENA / MARIA EILEEN H. BAGTASOS`); stacked blocks with page-break + screen-only merged strip; `@page` A4 portrait.
- **Delivery merge UX (same as PR)** — checkbox first column + header select-all (Received rows only) + `🖨 Print Merged (N)` counter `btn-add-primary is-disabled` on both delivery dashboards; cell `Print IAR` icon (same-tab) + View-modal `🖨 Print` (same-tab via `delivery_logic.js`); `refreshMergeBtn()` classList toggle; `admin_delivery.css`/`staff_delivery.css` anchor states (green hover via `modals.css`, no blue override).
- **Backend (no DDL)** — `get_delivery_details()` now selects `pr.fund_source, pr.date_requested`; `App.py` `_normalize_delivery_for_print()` (date `MM/DD/YYYY`, received-qty totals, `is_partial` int).

#### Fixed
- **PR merge-button hover now matches + Create PR green** — removed per-page blue `a.btn-add-primary:not(.is-disabled):hover` from `admin_pr.css`/`staff_pr.css`; single source `modals.css:389-390` green `linear-gradient(135deg, #81c784, #4caf50)` + `scale(1.05)` wins for both `<button>` and `<a>` (generic blue `0,2,0` loses to `0,2,1 / 0,3,1`).
- **PR tab stacking closed** — `target="_blank"` dropped from merge button + cell icon (both PR dashboards); `pr_print.html` Close is `history.back()` fallback `/pr`.
- **PR `Print (A4)` rename done** — `Print` in toolbar, View-modals, cell titles (0 hits left).
- **Delivery merged/single 500 crash** — `delivery_iar_print.html:64-65` `bundle.items` hit the dict method in Jinja; switched to `bundle['header']` / `bundle['items']`; verified single + 2-block merged render.

#### Pending (tomorrow, in order)
1. **IAR signature alignment** — supply-officer block sits lower (unequal top content in `.foot-grid`); fix flex alignment so both `.sig` baselines match; retest single + merged.
2. **Action-button crowding (PR + Delivery)** — tall rows from wrapping View/Print/Complete/Approve + `by Admin` text; fix with nowrap action-cell + tighter gap + approver into `title` tooltip (bindings untouched).
3. **Print enhancements batch** (user list tomorrow) → **Settings full polish** → **`AGENTS.md`**.

---

## [Unreleased] — PR Printing, Merged Multi-Fund Print & Global Numbering (2026-09-15)

> Single-PR A4 official sheet + merged Approved-only multi-fund print landed; PR suffix made global so the short display can never repeat; trace strip, checkbox merge UI, and print-window flow added. Two UI carry-overs (merge hover, tab stacking) plus label rename scheduled next.

#### Added
- **Single-PR print** — `GET /pr/print/<pr_id>` (login only, Admin + Staff, any status) reusing `get_pr_details()`; `Templates/pr_print.html` mirrors the office paper: college header block, full-grid `#/Source/Item/Qty/Unit/Price/Total` table (Qty/Unit centered, Price/Total left), fixed `ROLAND L. VIOS / Director of Production` signatory, stacked inline `Received by: ____` + indented `Date: ____`, bottom-pinned footer, `@page` portrait + `@media print` hiding screen UI. Native dialog covers paper-size choice (A4/Letter/Legal) + Save-as-PDF.
- **Merged Approved-only print** — `GET /pr/print_merged?ids=` (existing + `Approved` only, others skipped with flash); each row keeps its own parent `fund_source`; checkbox first column + header select-all (Approved rows only) + `🖨 Print Merged (N)` counter button on both PR dashboards; `pr_logic.js` selection/counter logic; screen-only `Merged from: (PR-001), (PR-002)` strip via `short_pr()` (hidden on paper).
- **Print entry points** — printer cell icon (both dashboards) + `Print` button in View-modal footer + new `#i-print` sprite in `action-icons.js` with slate hover.
- **Global PR numbering** — `generate_pr_number()` switched from per-day `COUNT+1` to global `MAX(suffix)+1`; `create_purchase_request()` regenerates + retries (up to 3x) on duplicate-key instead of failing. Stored `PR-YYYY-MM-DD-XXX` shape unchanged; suffix now means Nth PR ever.

#### Fixed
- **Display-collision diagnosis** — `PR-2026-09-14-001` vs `PR-2026-09-15-001` both rendering `PR-001` proven to be daily-reset + date-stripping, not a data duplicate (`fund_source` confirmed uninvolved); backend fixed, display intentionally untouched.
- **Merge-button height parity** — `a.btn-add-primary` normalization in `admin_pr.css` + `staff_pr.css`; missing `:hover` added to `admin_pr.css`.

#### Pending (carry-over, next session in order)
1. **Merge-button hover still dead** — likely inline `pointer-events:none` while disabled + `modals.css` element-qualified `button.btn-add-primary:hover`; add explicit `a.btn-add-primary:hover` + disabled style, retest enabled after hard refresh.
2. **Tab stacking persists** — cell icon + merge button still `target="_blank"`; decide same-tab-everywhere vs new-tab-with-reliable-close, then apply.
3. **Rename `Print (A4)` labels** — drop `(A4)` from print-tab button, View-modal buttons, cell titles, merge text (paper size comes from the dialog).
4. **Settings full polish (after print fixes)** + **`AGENTS.md`**.

---

## [Unreleased] — System Settings, Return Restock Policy & Security Hardening (2026-09-14)

> The Settings module landed (5 tabs, 28 defaults, CRUD + route), the return restock policy was implemented end-to-end (Unserviceable auto-approve, Serviceable requires admin approval + restock), and security hardening was applied (env-var secrets, `.gitignore`, plaintext passwords restored after hashing revert).

#### Added
- **System Settings module** — `crud_settings.py` (key-value `admin_settings` table, `ensure_settings_table()`, `init_default_settings()`, `get_all_settings()`, `get_setting()`, `save_settings()`); `/admin/settings` GET/POST route + `/api/settings` JSON endpoint; `admin_settings.html` template with 5 tabs (Branding, Theme, Business Rules, Stock Alerts, UI Preferences), 28 default settings, fx21 fields, color picker, toggle switch, sticky save bar; Settings button added to all 8 admin dashboard sidebars.
- **Return restock policy (implemented)** — `create_return()` auto-approves Unserviceable-only returns (record only, zero stock change); Serviceable returns save as `Pending` requiring admin approval → `approve_return()` restocks (`current_stock += qty`) on approve; Mixed returns (both conditions) stay Pending; `crud_returns.py` submit gate: Unserviceable skips stock check, Serviceable linked checks issued-minus-returned, Serviceable direct checks current_stock.
- **Returnable items endpoint** — `/returns/returnable-items/<withdraw_id>` joins `withdraw_items` + `return_items`, filters Tools/Equipment, returns items where `issued - already_returned > 0` with `maxQty = remaining`; "+ Add Item" dropdown excludes items already in the table (by product_id).
- **Security hardening** — Flask secret key from env var `FLASK_SECRET_KEY`; DB credentials from env vars in `db.py` (`DB_HOST`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`); `.gitignore` created (excludes `__pycache__/`, `*.pyc`, `*.pyo`, `.env`, `*.db`).

#### Changed
- **Return view modal redesigned (staff + admin)** — Columns now: Item Name / Specification / Unit / Size / Category / Condition (money removed); title uses short numbers (`RET-001 Details`); headers show "Return Number" and "Ref Withdrawal".
- **Return table columns rebuilt (staff + admin)** — Return Number / Withdraw Number / Department / Condition / Date / Total Qty / Status / Actions with `short_pr`/`shortRetNum`/`shortWdNum`, `ph_datetime`, Condition color-coded (green Serviceable / red Unserviceable).
- **Approve modal text updated** — "Serviceable items will be restocked to inventory".
- **Return dashboard info banners removed** (staff + admin).

#### Fixed
- **Stale `cpython-314.pyc` cache** — Flask runs on Python 3.14 but `__pycache__` clearing targeted 3.12; old hashed `crud_users.cpython-314.pyc` was re-loaded on every restart, re-hashing plaintext passwords. Cleared 3.14 caches, confirmed all users plaintext `123`.
- **Settings page `BuildError`** — `admin_pr_management` endpoint corrected to `pr_management`.
- **Settings page `TemplateNotFound`** — switched from `safe_render_template` to `render_template` directly; removed `@app.before_request` hook that ran DB queries on every request.

#### Removed
- **All werkzeug password hashing** — `generate_password_hash`/`check_password_hash` removed from `crud_users.py`; all `__pycache__` directories cleared; passwords confirmed plaintext.
- **Dashboard info banners from Return pages** (staff + admin).
- **Dead files (2026-09-14 night)** — `CRUD_Operations/crud/` (orphan, only stale `cpython-311.pyc`, never imported), `Templates/base.html` (no route, no `extends`), `static/css/main_theme.css` (only used by `base.html` + settings; removed from settings `<head>`), all `__pycache__`/`*.pyc`.

#### Changed (2026-09-14 night — partial)
- **Settings structural pass** — `admin_settings.html` now uses canonical sidebar (`sidebar` + `main-wrapper`, `nav-menu`, `school-title`/`school-subtitle`, `cpsc_logo.png` + onerror, `💻` + `Submit PR`) and header (`user-profile-box`/`user-name`/`user-role`); Theme tab `select`/color wrapped in `.fx21-field` + `.focus-border` + `.fx21-label`; divs balanced 97/97; `App.py` compiles. Page still visually broken per screenshot — full polish deferred.

#### Pending
- **Reports + Print button (priority, 2026-09-15)** — build missing reports and a print-reports button; finish core system first.
- **Settings full polish (after reports)** — fx21 label overlap, spacing, save-bar, functionality check; decide which of 5 tabs / 28 keys to keep.
- **Create `AGENTS.md` (2026-09-15)** — session-proof operating guide so a fresh session never loses context.

---

## [Unreleased] — System-Wide fx21 Rollout + Return/Withdraw Details (2026-09-12)

> The Delivery caption-row trial (`Label: [box]`, frozen labels, animation-only focus) won and was rolled out to **every form surface**: Receive, Complete, PR create/edit, Withdraw, Return, Add Product, Edit User, Login/Signup/Forgot, and dashboard filter modals. Glow shadows deleted project-wide; labels parked (never rise/drop).

#### Added
- **Caption-row headers everywhere** — `fx21-inline` (`Label:` + flex box) + `fx21-box` draw stage; globalized from the Receive trial. Section titles de-AI'd (`Section 1:` / `Section 2:`) and shortened (`Delivery Items`, `PR Items`, `Withdraw Items`, `Return Items`).
- **Dropdown carets + in-box guides** — monochrome `▾` on custom pickers, `Dropdown`/`e.g. Bonita`/`e.g. PO-2026-001` placeholder guides, required `*` moved from labels into placeholders.
- **Combined `Needs Attention` stock filter** (`stock <= reorder`, low + out) in `crud_inventory.py`, exposed as `Low & Out of Stock` in both inventory toolbelts.
- **Dashboard card click-throughs** — Low Stock (low + out) → filtered inventory; Pending PRs/Withdrawals → filtered queues, staff + admin (backend; needs Flask restart to load).
- **Withdraw/Return Details overhauls** — 3-column headers, short titles (`WD-001 Details`), `ph_datetime` dates, Grand Total docked in footers, footer action buttons, universal Close hover, money stripped from Withdraw items view.
- **Return Tools/Equipment scoping** — `issued_withdrawals` limited to withdrawals containing Tools/Equipment; Return item picker offers only the chosen withdrawal's Tools/Equipment lines (empty until picked); Withdraw item picker restored to all in-stock (any category).

#### Changed
- **PR Fund Source** opens empty with an `e.g. Fund 05` hint (no autofill); Edit keeps its value.
- **Return table columns** rebuilt (Item Name · Category · Specification · Unit · Qty in view; reordered create rows with Category + Condition).
- **Login/Signup** use fixed top labels + animation-only boxes (float experiment reverted); Chrome autofill wash neutralized with load-time label sync.

#### Fixed
- **`create_return_action` NameError** — passed undefined `withdraw_id`; now `withdrawal_id or None`, so Return records save.
- **fx21 wrapper overshoot** (inline-block shrink-wrap), **peso-in-number-input revert**, **missing header close tag**, **Add Remaining white-on-hover** (amber hover keeps dark text).

#### ~~Pending~~ (implemented 2026-09-14)
- **Return restock policy (Option B):** Serviceable restocks (`+qty`) on approve; Unserviceable stays history-only. See entry above.

---

## [Unreleased] — Delivery Module UI/UX Parity (2026-09-11)

> Context: the preceding pass brought **PR + Withdraw + Return** to the shared design language (effect-21 fields, `pr-modal-large` shell, section cards, monochrome row actions, `action-icons.js` sprite). This release brings the **Delivery dashboards** (staff + admin) to the same bar. No backend bindings changed anywhere — `name=`, Jinja, element IDs, form actions, and `url_for` endpoints verified intact after every edit.

#### Added
- **fx21 Section 1 headers in Receive + Complete** — 3-column pinned grids (`Approved PR + auto numbers | PO-Ref + inspectors | supplier + date + remarks` for Receive; `auto/inherited numbers | supplier + inspectors | date + remarks` for Complete) with floating black labels and focus-only `#53c5f1` border draw, replicating the PR Section 1 pattern.
- **Pinned-Section-1 modal structure for deliveries** — title + PR banner + Section 1 live in `.delivery-modal-header` (never scrolls); `.delivery-modal-body` scrolls the Section 2 items table only (same contract as PR's `.pr-modal-header`/`.pr-modal-body`).
- **Label-free fx21 item rows** — unit-price + received/complete-qty inputs wrapped in shrink-hugged `fx21-field` (`display:inline-block`) so the animation traces the box, not the cell; no labels (column headers caption them).
- **Complete-table enrichment** — Category, Unit, and Item/Specs (name + details + size) columns rendered from the existing `/delivery/remaining` payload (no backend change; fields were already shipped, just unrendered); Remaining reordered adjacent to Complete Qty.
- **Short display numbers + readable dates on delivery tables** — `short_pr` filter on Delivery/IAR/PR cells (`DEL-2026-09-11-001` → `DEL-001`, full value on `title` hover); `ph_datetime` on Delivery Date (`September 11, 2026 | 12:00 AM` shape — time reads midnight, deliveries store date-only).

#### Changed
- **PR Fund Source no longer prefilled** — Create modal opens empty with the label inside the box (label floats on click/type, matching Delivery); Edit modal and view fallback keep their `Fund 05` default.
- **Delivery table copy** — `Delivery #/IAR #/PR #/PO Ref #` → full `Delivery Number/IAR Number/PR Number/PO Ref Number` headers; `Unit Price (editable)` → `Unit Price`; search placeholders updated to match.
- **Receive/Complete row styling** — resting borders docked to header gray `#d0dbe5`, transparent fills (section card carries the surface), centered Category/Unit/price/qty columns, docked thead widths so Item/Specs absorbs free space.

#### Fixed
- **fx21 wrapper overshoot** — block-level `.fx21-field` in table cells drew the animation at full column width; `inline-block` shrink-wrap + narrowed inputs fixed it.
- **Peso sign inside number input** — reverted; `type=number` cannot hold `₱` (it wrapped above the box and broke the frame). Currency context stays in Total/footer, as in PR.
- **Unclosed pinned header** — div-balance check caught a missing `.delivery-modal-header` close mid-edit; recounted to 75/75 (staff) and 92/92 (admin).

---

## [Unreleased] — Inventory Workspace & Delivery Pricing Integrity (2026-09-07)

#### Added
- **Inventory Workspace layouts (Admin + Staff)** — `admin_inventory_dashboard.html` / `staff_inventory_dashboard.html` rebuilt as pure data-management workspaces: KPI cards removed, single horizontal `.toolbelt-container` (search + category/status filters + Refresh), expanded ledger table with header + record count. No page header added (global layout already provides one).
- **Guaranteed category options** — Category filter always offers All Categories/Consumables/Tools/Equipment (static fallbacks render only when the DB-driven `{% for cat in categories %}` loop lacks them; never duplicated).
- **Delivery actual unit-price editing** — `delivery-unit-price` input (`type=number step=0.01`, pre-filled from the PR estimate) in both Create and Complete modals; live row-total + grand-total recalculation (`recalcDeliveryTbody()`); per-row validation; backend `_resolve_actual_price()` stores the true invoice cost in `delivery_items.price` (blank falls back to the PR estimate; negatives rejected).
- **Weighted-average inventory costing** — `approve_delivery()` blends each line's actual delivery cost into `products.price` (`(old_stock×old_price + qty×actual)/(old_stock+qty)`; zero-stock adopts the latest verified cost), so asset valuation tracks real invoices.
- **Dual-layer PR duplicate protection** — `find_duplicate_pr_item()` (composite-key `set` scan) guards `/pr/add`, `/pr/update`, `create_purchase_request()`, and `update_purchase_request()` (insertion fully blocked, safe flash error, no crash); frontend `prRowKey()` guard aborts catalog picks, warns once on typed matches, and blocks submit on row-pair duplicates.
- **Duplicate-Item droplet modal** — `duplicateItemModal` (Delete-modal language: overlay + 520px box + amber panel, single Understood button) replaces all native `alert()`s on duplicate paths, with row-aware messaging (`Rows X and Y: …`).
- **Shared modal-button hover system** — `modals.css` gains unified `.btn-modal-save` lift/shadow/darken hover (`all 0.2s ease`); `#duplicateItemConfirm` scoped to success-green hover (`#2e7d32`) for save semantics.

#### Changed
- **Inventory tables stripped to stock logistics** — Removed Unit Price, Reorder Threshold, and Total Stock Value columns (both `<th>` and `<td>`); 7 columns remain (Code, Name, Category, Specs, Unit, Stock, Status); empty-state `colspan` 10→7, table `min-width` 1250px→900px. Backend bindings (`price`, `reorder_level`, `total_value`) still passed, untouched.
- **PR approval no longer rewrites catalog prices** — `update_pr_status()` is status-only; estimates stay on `pr_items`, true cost enters exclusively via delivery approval (reverses the earlier approval-sync behavior noted below).

#### Removed
- **Inventory KPI cards + styles** — `.cards-grid`/`.metric-*` blocks deleted from both inventory pages and stylesheets; `.control-card` replaced by `.toolbelt-container` (cascade selector in `ui_helpers.js` extended).
- **Native `alert()` on PR duplicate paths** — all three call sites now open the droplet modal (other alerts — required-field, network, locked-record — intentionally retained).

---

## [Unreleased] — Major Refactoring & UI Polishing Phase (September 2026)

#### Added
- **Live Sequence APIs for Auto-Generated Numbers** — `generate_pr_number()`, `generate_delivery_number()`, `generate_iar_number()`, `generate_withdraw_number()` (daily `PREFIX-YYYY-MM-DD-XXX` sequences resetting each day) with JSON routes `/pr/get_next_number`, `/delivery/get_next_number`, `/delivery/get_next_iar`, `/withdraw/get_next_number`, `/returns/get_next_number`; readonly auto-filled number fields in PR/Delivery/Withdraw/Return modals (server still enforces uniqueness).
- **Smart Product Picker API** — `GET /products/api/list` now returns `is_established` per product (TRUE = in any `delivery_items` row or `pr_items` of an Approved/Completed PR; FALSE = Pending-only draft), plus live `stock`/`reorder` snapshots for withdraw/return modals.
- **Pending PR Editing** — `POST /pr/update/<id>` + `update_purchase_request()` rewrites the line snapshot and normalizes matched draft products; non-Pending PRs are rejected (Approved records are immutable history). Edit buttons render only on Pending rows.
- **Price Sync on PR Approval** — `update_pr_status()` writes each approved line price back to its linked `products` row; catalog prices change only on approval, never on save. *(REVERSED 2026-09-07 — approval is now status-only; true cost enters via delivery weighted-average. See entry above.)*
- **Product Delete Safety Check** — `delete_product()` returns `(ok, msg)` and blocks deletion with a flash warning naming the blocking history (`pr_items`, `delivery_items`, `items` ledger, `withdraw_items`, `return_items`).
- **Rich Custom Dropdowns** — Reusable `.custom-dropdown-list` component (bold name, gray specs, price badge, slide-down animation, 180px cap, HTML-escaped) replacing native `<datalist>`: PR item picker with smart locking, filterable Approved-PR picker in deliveries.
- **Card-Box Modal System** — Shared `.form-section-card` (Section 1 light-blue, Section 2 light-brown→blue) with titles, strict 3-section Flexbox layouts (sticky header, scrollable body, sticky footer), `dropletBounce` entrance on every `.modal-box`, scoped gradient action buttons.
- **Strict Form Guards** — Per-row zero/blank quantities allowed (≥1 row >0), no future delivery dates (frontend `max` + server reject), single-`pr_id` submission, fully-delivered PRs hidden from the dropdown.

#### Changed
- **Composite Identity Matching for Product Variants** — PR save/edit links lines by exact 5-field key (`item_name, category, unit, size, details`; price ignored); any spec difference creates a NEW zero-stock variant instead of overwriting history.
- **Direct PR-to-Delivery Workflow** — Deliveries link `pr_id` straight to Approved PRs (only zero-delivery PRs offered; completions via the Complete action); free-text `po_reference_number` + `supplier_name` replace the old order/supplier tables.
- **Category Standardization** — Strict `Consumables`/`Tools`/`Equipment` selects in PR rows and the Add-Product modal.
- **Focus Styling** — Removed `transform: scale()` input enlargement; universal blue-glow `:focus` (`#53c5f1` + ring) across all pages, search bars keep a flat inner input with bar-level glow.
- **Delivery Tables & Details** — Separate `PR #` / `PO Ref #` columns, supplier-as-text, remaining-quantity completion flow.

#### Removed
- **Purchase Order module** — `purchase_orders`/`po_items` tables, `crud_po.py`, `/po*` flows (routes kept as redirects), PO price-variance logic (superseded first by approval price sync, now by delivery actual-cost editing + weighted-average valuation).
- **Supplier module** — `Supplier` table, `crud_suppliers.py`, supplier nav/management pages, `supplier_id` linkage everywhere (supplier is now delivery free text).
- **Product Edit UI** — Edit buttons/modals/JS removed from both product pages (catalog corrections flow through Pending-PR edits); dead `issuedWithdrawals` array, legacy PO/Supplier templates.
- **Modal `X` Close Buttons** — All 26 removed project-wide; explicit Cancel/Close footer workflow enforced.

#### Fixed
- **Fully-Delivered PRs Reappearing** — Dropdown now excludes any PR with a `deliveries` row (`d.pr_id IS NULL`); over-delivery across partials still guarded server-side.
- **Zero-Quantity Rejection** — Blank inputs normalize to `0` client + server; only all-zero submissions are rejected with a clear message.
- **Stale Prefill Bugs** — Completion modal PO-ref/supplier refills overwrite per open; smart-lock `lastMatch` tracking preserves manually typed specs.
- **Static Asset Casing** — All `static/css/` + `static/js/` references lowercase (Linux-safe); verified zero `CSS/`/`Javascript/` refs remain.

---

## [v2.0.0] - Prototype 2 (Current - Current Semester) - 2026-09-03
### Milestone: Secure Web Migration & Logic Correction

#### Added
- **Full Web-Based Migration from MS Access to Python/Flask and MySQL Architecture** — Rebuilt single-user MS Access file into multi-user web system. Stack: `Flask` + `mysql-connector-python` + `Jinja2` + `MySQL (XAMPP)` with modular CRUD (`crud_users`, `crud_suppliers`, `crud_products`, `crud_pr`, `crud_po`, `crud_delivery`/`crud_iar`, `crud_inventory`, `crud_withdrawal`, `crud_returns`) and `safe_render_template()` for Admin/Staff subfolders.
- **Role-Based Access Control (RBAC) Separating Admin and Staff Capabilities** — `Admin`: full CRUD, user approval (`Approved_By`), PR/PO/Delivery/Withdraw/Return approvals, inventory. `Staff`: Add/Edit only for Supplier/Product (Delete blocked → flash `"Delete access denied..."` + redirect to `staff_*`), submit PR, track PO, receive Delivery (IAR), request Withdraw/Return. Session `session['user_id','username','full_name','role']` validated on every protected route.
- **Dynamic Address Autocomplete for Camiguin Municipalities and Barangays** — Pre-loaded PSA `CAMIGUIN_DATA` (5 towns, 57 barangays: Mambajao 15, Mahinog 13, Catarman 15, Guinsiliban 7, Sagay 9) + `COMMON_STREETS` (12). Routes `admin_suppliers`/`staff_suppliers` query `SELECT DISTINCT street/barangay/municipality/city FROM Supplier` for **dynamic learning** (`existing_*` → Jinja `tojson`). Client `mergeUnique()` + `populateDatalist()` + cascading `filterBarangays()` on Municipality `oninput` (e.g., `Mambajao` → Mambajao barangays first). HTML5 `<datalist>` retains freeform typing; addresses sanitized `strip().title()`.

#### Fixed
- **Critical Procurement Logic Gap where Purchase Request (PR) and Purchase Order (PO) Prices Could Not Differ; System Now Supports Dynamic PO Price Overrides** — Prototype 1 forced `pr_items.price == po_items.price`. **Prototype 2:** `create_po_from_pr(pr_id, user_id, adjusted_items)` uses `adjusted_items` `unit_price` (vendor actual, editable in PO modal `PR Est. Price (read-only)` vs `Actual PO Price (editable)`) and recomputes `po_total = sum(unit_price * quantity)`; falls back to PR if `None`. Shows `PRD-001` preview (`products[0].product_id+1`).
- **Inventory Calculation Desyncs and Ghost Stock Issues by Implementing Strict Delivery-to-Inventory Approval Validation and Clean-Slate Database Reset Scripts** — **Desync:** Manual `DELETE FROM purchase_requests` left `Products.current_stock` at `235` (ghost) → next `50` showed `285`. **Fix:** `approve_delivery()` now `SELECT ... FOR UPDATE` lock + guards: `if status != 'Pending'` or `approved_by IS NOT NULL` or `stock_movements` exists → block double-click (`flash "Approve blocked: already 'Received'"`), then `UPDATE Products SET current_stock = current_stock + received_quantity` (**exact accepted qty**, not ordered) + `stock_movements (+qty)` + PO `Partial/Delivered`. **Recovery:** `RESET_CLEAN_SLATE.sql` (at root) does `SET FOREIGN_KEY_CHECKS=0; DELETE FROM pr_items, po_items, purchase_orders, purchase_requests, delivery_items, deliveries, items, withdraw_items, withdraw, return_items, return, stock_movements; ALTER TABLE ... AUTO_INCREMENT=1; UPDATE products SET current_stock=0, quantity=0, starting_stock=0; SET FOREIGN_KEY_CHECKS=1;` — retains `Users, Supplier, Products` rows, zeroes stock, next flow `0→50` clean.

---

## [v1.0.0] - Prototype 1 (Previous Semester) - 2025-2026
### Milestone: Initial MS Access Build

- **Note:** Initial offline MS Access build evaluated and checked at the end of last semester. Single-user desktop file, limited concurrent access, basic Supplier/Product/User tables, manual PR/PO forms without web deployment, RBAC, or dynamic features. Served as proof-of-concept and baseline for migration requirements. No web codebase retained — all logic re-architected for Prototype 2.

---

**Legend:** `Added` = new feature, `Fixed` = bug/logic correction.
