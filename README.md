# Web-Based CPSC Production & Inventory Management System (Prototype 2)

## Project Overview
**Prototype 2 — Secure Web Migration from Legacy MS Access**

The **Web-Based CPSC Production & Inventory Management System (Prototype 2)** is a capstone rebuild for the Camiguin Polytechnic State College (CPSC) Production Office, fully migrated from a legacy **MS Access** desktop file to a modern, secure, and auditable **Python/Flask + MySQL** web architecture.

**Why migrate?** Prototype 1 (MS Access) was single-user and manually tracked. **Prototype 2** adds multi-user security, a direct PR-to-IAR procurement flow (no purchase-order step), exact-quantity live inventory with double-approval guards, and a just-in-time Master Catalog with product variants.

> **Study Tip for Panel:** Follow the live flow: `Staff creates PR (typed or catalog items, one fund source per line, duplicates blocked) → Admin approves PR (status only, catalog untouched) → Staff/Admin receives an IAR directly from a dual-approved PR (Pending, no stock, actual invoice prices editable) → Admin approves & injects (Received, exact received qty + weighted-average costing) → Live Inventory → Withdrawal (RIS) out → Return handling (Unserviceable auto-approves; Serviceable requires admin approval → restock)`.

---

## Tech Stack

| Layer | Technology | Role in System |
| :--- | :--- | :--- |
| **Backend** | **Python 3.x**, **Flask Framework** | Micro-framework, Jinja2 templating, `session` auth, `safe_render_template` for Admin/Staff subfolders; secrets via environment variables (`FLASK_SECRET_KEY`, `DB_HOST`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`) |
| **Database** | **MySQL (XAMPP / phpMyAdmin)**, `mysql-connector-python` | `production_inventory_db`, parameterized SQL (injection-safe), `FOR UPDATE` locks for idempotency |
| **Frontend** | **HTML5**, **CSS3** (system sans-serif, gradients, flex/grid), **Bootstrap 5** (`data-bs-backdrop="static"` modals) | Responsive 260px sidebar, control bars, data tables, 3-section Flexbox modals |
| **Scripting** | **Vanilla JavaScript (ES6, modular `static/js/`)** | Rich filterable dropdowns, Master-Detail row builders, live totals, fetch submits, toasts, `cascade-unveil` |
| **Charts** | **Chart.js 4.4.1** (vendored at `static/js/chart.umd.min.js`, MIT) | Dashboard analytics only; no CDN, so the app needs no network |
| **Imports** | **openpyxl** | PR Excel template + validate-first import (`/pr/import`) |
| **Tooling** | XAMPP, VS Code, Git | Local Apache/MySQL, DB admin, version control |

Runtime dependencies live in `requirements.txt`; tests use the standard library only.

---

## Repository Layout

Only `App.py`, the Markdown docs, `requirements.txt` and `.gitignore` sit at the
project root. Everything else lives in a named folder:

```text
CPSC INVENTORY FRESH/
├─ App.py                    # Flask application: routes, startup, diagnostics
├─ core/                     # shared support modules (Python package)
│  ├─ db.py                  # MySQL connection + pool + startup probe
│  ├─ logging_setup.py       # rotating logs/app.log + console
│  ├─ pagination.py          # screen-only pagination for list pages/registers
│  ├─ report_specs.py        # one registry for the six report registers
│  └─ report_csv.py          # CSV export writer for the registers
├─ scripts/
│  └─ run_production.py      # Waitress entry point (run from project root)
├─ assets/
│  └─ PR_Import_Template.xlsx # reference copy; the app builds it in memory
├─ CRUD_Operations/          # crud_*.py data layer
├─ maintenance/                   # DB setup, indexes, seed/unseed, cleanup, verifiers
├─ Templates/                # Jinja pages (Admin / Staff / reports / prints)
├─ static/                   # CSS, JS, icons, images, uploaded avatars
├─ tests/                    # stdlib unittest suite (no database needed)
├─ instance/                 # gitignored: secret_key + db_config.json
├─ logs/                     # gitignored: rotating app.log
├─ requirements.txt
└─ *.md
```

Run every command from the project root (`python App.py`,
`python scripts\run_production.py`, `python maintenance\...`) so the `core` package
and the CRUD modules resolve without extra path setup.

---

## Core Modules & Architecture

### 1. Role-Based Access Control (Admin vs Staff)
- **Admin:** Dashboard metrics, user approval (`Approved_By`), full Product Add/Delete (no edit UI — catalog edits flow through Pending PRs), Approve/Reject PRs at both gates, approve IARs/Withdrawals/Returns, full inventory oversight.
- **Staff:** Create PRs, edit Pending PRs, receive IARs, view inventory, request withdrawals/returns, add products. **Delete strictly Admin-only**; modifying an Approved record is blocked everywhere (Approved PRs/IARs are immutable history).
- **Session Management:** `session['user_id','username','full_name','role']` set on `login_user()` (BINARY case-sensitive + `Approved_By` check), validated on every protected route. Registration requires Admin approval; password reset verifies username + contact number (`09\d{9}`).
- **Audit visibility follows the role, in the data layer:** both roles can open the audit trail of every module they can see, but Staff rows never carry an IP address and never include `auth.*` events (sign-in, sign-out, failed and throttled sign-ins). Admin also sees the IP column and the link to the full paged log at `/admin/audit`. The fragment endpoint enforces this server-side, so a crafted `area=` cannot widen it.

### 2. Procurement Flow (PR → IAR, direct — no PO step)
- **Purchase Request (PR) — Master-Detail form:** Header (`pr_number` auto `PR-YYYY-MM-DD-XXX` daily, `date_requested`, auto Grand Total) + dynamic typed line items (`item_name`, strict `category` ∈ Consumables/Tools/Equipment, `unit`, `size`, `details`, `price`, `quantity`, **`fund_source` per line** — required, free-typed with a memory datalist). The same item may appear on two different funds; fund joins the duplicate key but never product identity. Submitted via native POST to `/pr/add`.
- **Just-in-Time Catalog + Composite Variants:** Typed rows resolve by 5-field composite key (`item_name, category, unit, size, details`; price ignored) — exact match links the product, any spec difference creates a **new variant**. `GET /products/api/list` feeds the picker with an `is_established` flag (TRUE = in a delivery or an Approved PR).
- **Smart Locking:** Established specs open `readonly` (category pinned); draft/new specs stay editable; price is **always editable** (market fluctuations).
- **Pending PR Editing:** `POST /pr/update/<id>` rewrites the line snapshot and normalizes matched draft products; non-Pending PRs are rejected server-side.
- **Duplicate Protection (dual-layer):** `find_duplicate_pr_item()` blocks repeat products on `/pr/add`, `/pr/update`, and inside `create/update_purchase_request()` (composite-key `set` scan, safe flash error, zero writes); frontend `prRowKey()` guard aborts catalog picks and blocks submit, surfacing the droplet-animated Duplicate-Item modal (green-hover Understood button) instead of `alert()`.
- **IAR-Driven Actual Costs (no PO step):** Estimates live on `pr_items` only — `update_pr_status()` is status-only and never touches `products.price`. True unit cost is captured per IAR line (editable invoice price, PR estimate as fallback) and blended into the catalog by weighted average at approval, so bidding/partial-delivery variations are valued accurately.

### 3. IAR (Inspection and Acceptance Report) — Strict 2-Step, PR-direct
- **Step 1 (Admin or Staff):** `create_delivery()` (kept name; `create_iar` aliases) links `pr_id` directly — no `purchase_orders`/`po_items` tables exist. Inserts `iar`/`iar_items` with `status='Pending'`, `is_partial` auto-computed, and the staff-typed `po_date` / `iar_date`. Guards: received ≤ ordered, no over-delivery across partials, blank/0 quantities allowed per row (≥1 row must be >0), no future dates. Only dual-approved PRs (director `status` + procurement `po_status`) with nothing outstanding are offered; completions go through the Complete action on the existing IAR.
- **Step 2 (Admin only):** `approve_delivery()` → `SELECT ... FOR UPDATE` lock + guards (`status != 'Pending'`, `approved_by` set, `stock_movements` exists → double-click blocked), then credits **exact received qty** to `products.current_stock`, blends the line's **actual** unit cost into `products.price` via weighted average, syncs `quantity`, writes the `items` physical ledger + `stock_movements (+qty)`, sets `status='Received'`.
- **IAR UI parity (Admin + Staff):** Receive/Complete modals share the fx21 design language — pinned 3-column Section 1 (floating labels, focus-only border draw), label-free animated item rows, yellow remaining-summary banner pinned in Complete. Tables show short numbers (`IAR-2026-001`, full value on hover via `short_pr`) and human dates (`ph_datetime`); fund source is per row, not per header.

### 4. Inventory Workspace & Stock Management (Real-time)
- **Workspace Layout (Admin + Staff):** KPI cards removed to prevent dashboard fatigue — a single toolbelt card (search + guaranteed Consumables/Tools/Equipment + status filters + Refresh) above an expanded 7-column ledger (Code, Name, Category, Specs, Unit, Stock, Status). Financial/threshold columns stripped to keep the page focused on stock logistics.
- **Live Ledger:** `products.current_stock` is the source of truth, plus the `items` ledger per IAR batch. `crud_inventory.py` provides `get_inventory_summary()` (unique count, asset value `sum(current_stock*price)`, low/out counts via `reorder_level`) and `get_inventory_items()` with category/stock filters. A second opt-in pass (`include_flow=True` / `flow_filter=`) adds **Delivered / Withdrawn / Returned** per product from the signed `stock_movements` ledger in one grouped query, and narrows the list when a flow is requested — the dashboard snapshot and pickers never pay for it. Each number filters the table (`?flow=delivered|withdrawn|returned`), and the **PRD code** opens a floating per-product **Product History** pop-up: three tabs (Delivered / Withdrawn / Returned) whose rows open the matching **Reports dossier in a new tab**, a minimize button that docks it as a bottom-right pill, and `sessionStorage` memory so windows, their tab and their position survive a reload. `crud_inventory.get_product_history()` reads the same ledger rows as the columns, so a tab total always equals the number that opened it.
- **Movement Tracking:** Every stock change logs to `stock_movements` (`IAR`/`Withdrawal`/`Return`, `quantity_change`, `balance_after`, `user_id`) for audit. Both inventory sheets carry a **Stock Movement History** button in the search/action toolbar; it opens a body-level modal with the complete ledger — date, source chip, document, item, in/out, balance and who recorded it — plus a movement count and totals. The table header stays pinned while the modal body scrolls. This is deliberately a separate surface from the Reports Stock Movement register: the ledger shows its unfiltered history in place, while the report applies a period and prints.
- **Strict Data Integrity Rules:** live inventory deductions on withdrawal approval (exact qty, re-validated), return handling with stock restoration rules per condition (Unserviceable auto-approve with zero stock change; Serviceable restocks on admin approval), and IAR-driven actual costs (weighted-average valuation; PR estimates and edits can never overwrite catalog prices).

### 5. Outbound Operations (Withdrawals / Returns)
- **Withdrawal (RIS):** Created `Pending` after validating `requested <= current_stock` (no deduction yet). Admin `approve_withdrawal()` re-validates, deducts exact qty, logs `-qty`, sets approver + issue date. Guard: only `Pending` can be approved/rejected.
- **Return Slip:** Created `Pending` from a linked Approved `withdraw` (`withdraw_id`) for traceability — picker lists only withdrawals containing Tools/Equipment, and item lines are restricted to that withdrawal's Tools/Equipment items (broken-tools-for-repair flow). Returnable items endpoint (`/returns/returnable-items/<withdraw_id>`) filters already-returned quantities. **Return restock policy (implemented):** Unserviceable returns auto-approve on save (record only, zero stock change). Serviceable returns save as `Pending` requiring admin approval → restock (`current_stock += qty`) on approve. Mixed returns (both conditions) stay Pending. Uses singular backticked ``return``/`return_items` tables.

### 6. Master Catalog Rules
- Supplier-free catalog (no `supplier_id`; supplier is free text on IARs). No Edit UI — corrections flow through Pending-PR edits with draft sync. **Delete is blocked with a flash warning** whenever the product appears in `pr_items`, `iar_items`, `items`, `withdraw_items`, or `return_items`.

### 7. Modular UI/UX Architecture (`static/css/` + `static/js/`, all lowercase for Linux-safe deploys)
- **CSS:** per-page stylesheets + shared `modals.css` (effect-21 animated fields — frozen `Label: [box]` caption rows, transparent chips, focus-only `#53c5f1` border draw, zero glow shadows; rich `.custom-dropdown-list`, `dropletBounce` entrance on every `.modal-box`, scoped `.pr-modal`/`.delivery-modal` gradient buttons), `input_box_enlargement.css` (textarea expansion). `main_theme.css` and `Templates/base.html` were removed 2026-09-14 as dead code (no route rendered `base.html`).
- **JS:** `ui_helpers.js` (clock/toasts/cascade/skeleton), `pr_logic.js` (Master-Detail builder, rich dropdown, smart lock, fetch submits), `delivery_logic.js` (receive/complete/view flows, auto numbers, date guards), `action-icons.js` (single inline-SVG action-icon sprite — hand-drawn, `currentColor`, no emoji/masks), plus per-module files (`product_logic.js`, `user_logic.js`, `auth.js`, admin/staff withdraw + return logic). Zero inline `<style>`/`<script>` tags project-wide; server data reaches scripts via JSON APIs and `data-*` bridges.
- **Modals:** strict 3-section Flexbox layout (sticky header, scrollable body, sticky footer), card-box sections with titles, auto-generated readonly numbers (daily `PR-`/`DEL-`/`IAR-`/`WD-`/`RET-YYYY-MM-DD-XXX` sequences via `/pr/get_next_number`, `/delivery/get_next_number`, `/delivery/get_next_iar`, `/withdraw/get_next_number`, `/returns/get_next_number`), no `X` buttons (explicit Cancel workflow only), droplet-animated Duplicate-Item warning modal, shared `.btn-modal-save` hover system (green `#2e7d32` hover scoped to its Understood button).

### 8. System and Profile Settings
- **Two sheets, one write path.** Admin gets `/admin/settings` (h1 **System and Profile Settings**) — two cards side by side, each owning its own `<form>` and its own hide-until-dirty save bar. Staff gets `/staff/settings` — the **same User Profile card** on the Staff shell, profile only (System Settings are admin-only). Both sheets post to the same endpoints, so a staff save cannot take a different code path than an admin one, and `_settings_home()` returns a user to the sheet they saved from.
  - **User Profile (left)** — avatar (88px) with Change Photo / Remove, name + role read-out, editable first name / middle initial / last name / username / contact number, a **read-only** User Type box, and a Change Password button. Role can never be edited by the user.
  - **System Settings (right)** — Global Default + per-category Consumables/Tools/Equipment reorder thresholds, stored in the key-value `admin_settings` table. Thresholds are **read-time only**: `get_reorder_thresholds()` / `effective_reorder_for()` (category overrides global, unknown falls back to global) drive Inventory statuses, dashboard Low KPIs, bell counts, and picker snapshots — `products.reorder_level` is never rewritten.
- **Three separate endpoints, on purpose.** `/admin/settings` writes settings only, `/admin/settings/profile` writes the text fields, `/admin/settings/profile/photo` handles the image. Saving the text form can never re-upload a file the user did not touch, and the photo form can never rewrite a profile field.
- **Settings writes are allowlisted** (`_SETTINGS_WRITABLE_KEYS`: the four thresholds + `auto_approve_unserviceable`). The handler used to persist *every* posted key, which would have turned any stray input on the page into a permanent setting.
- **Role freeze is structural, not cosmetic.** `update_own_profile()`'s `UPDATE` has no `Role` column and the route never reads `role` from the request, so a crafted `role=Staff` (or `role=Admin` from a staff account) changes nothing.
- **Avatars** are stored as a *filename* in `users.profile_picture` (added by the idempotent `ensure_user_profile_columns()`), with the file itself in `static/uploads/avatars/` (gitignored). Every upload is re-encoded by Pillow to a 256×256 centre-cropped JPEG with a UUID name, so a renamed script or an oversized image can never land on disk; **10 MB** per image, 16 MB per request (`MAX_CONTENT_LENGTH` + a friendly 413 handler), plus a 50 MP dimension guard so a small file describing a huge canvas cannot exhaust memory during decode. Replacing or removing a photo deletes the previous file.
- **The header photo is session-driven.** Login and every avatar save write the stored name into `session["avatar"]`; the `_inject_notif` context processor turns it into `avatar_url` on every render, so all 25 app sheets (including both settings sheets) show the photo with no per-route wiring and no extra query. An empty value falls back to the initials circle.
- **Change Password is a warning, not a form.** It opens a body-level modal explaining that the session ends; Okay posts to `/settings/change-password`, which clears the session and lands on `/forgot_password`, where username + contact are verified before the reset. Both settings sheets load `admin_settings.css`, which owns `.hidden`, `.modal-overlay` and `.modal-box` — the Staff shell's stylesheet defines none of them, so that file is what keeps the modal hidden until opened and centred when it is.
- **Backend:** `crud_settings.py` — `ensure_settings_table()`, `init_default_settings()` (runs at startup), `get_all_settings()`, `get_setting(key)`, `save_settings(settings_dict)`, `get_reorder_thresholds()`, `effective_reorder_for(category)`. `crud_users.py` — `ensure_user_profile_columns()`, `get_user_profile()`, `update_own_profile()`, `set_profile_picture()`.
- **Accessible from every sidebar** via a Settings entry under OTHERS (admin: Product · Report · Users · Audit Log · Settings; staff: Product · Report · Settings). `_settings_home()` makes every settings redirect role-aware — Admin → `/admin/settings`, Staff → `/staff/settings` — and `/staff/settings` renders the profile card only, reusing the admin write endpoints.
- **Live check:** `python maintenance/VERIFY_Settings_Profile.py` (52 assertions — render, saves, role freeze, duplicate username, contact validation, upload accept/reject at the 10 MB cap, file replacement cleanup, header propagation, settings allowlist, password flow). It snapshots and restores every row it touches **and the original avatar file's bytes**. For the Staff sheet also confirm four things by hand: anonymous → `/login`, Admin → `/admin/settings`, Staff → 200 with the Settings pill active, and a save that lands back on `/staff/settings`.

### 9. Reports

- **`/reports` is a real hub** (it used to be a redirect to the comparative page): grouped cards — **Transaction Registers** (PR, IAR, Withdrawal, Return), **Stock Reports** (Inventory Snapshot, Stock Movement Ledger) and **Performance** (the PR Fulfilment Comparative Report) — plus a **Record Lookup** box. Admin and Staff read the same team-wide data and only the shell differs. Every card draws an inline-SVG sprite glyph (`k-pr`, `k-iar`, `k-withdraw`, `k-return`, `n-inventory` and the opposed-arrows `k-movement`); both hub pages load the KPI sprite in `<head>`, because a `<use>` whose glyph is not defined paints as an empty slot.
- **The Reports nav remembers where you were.** Opening any register, dossier or comparative page stores it (filters included) in the session, so clicking **Reports** in the sidebar returns you to that exact screen instead of resetting to the menu. Every report page carries a **Back to Reports Menu** button directly after Refresh; that button is what clears the memory and shows the hub again.
- **Register layout matches the system default:** Header → **KPI cards** → search/action toolbar → records table, and the KPI cards are the same metric-card design the dashboards use (44px tinted icon badge, 24px sprite glyph, large value, caption line), so reports and dashboards read as one system.
- **Long tables keep their header AND their scrollbar in reach.** The `<thead>` is sticky, so the column labels follow the page as you scroll through a long register, dossier or comparative ledger. The only horizontal scrollbar is the mirror strip pinned under the header — the native bar at the bottom of the table is gone. Mechanically the table wrapper clips (`overflow-x: clip`, which is not a scrolling ancestor) and sideways panning is a `translateX` on the table, which is what lets the header stick to the page rather than to the wrapper. A `@supports not (overflow: clip)` fallback keeps the older two-bar behaviour on browsers without clip.
- **One registry, six registers.** `core/report_specs.py` declares each report's columns, totals, KPI cards (label, icon, tone, caption), filters and empty state, and is consumed by the screen, the shared print sheet and the unit tests, so a column cannot exist on paper but be missing on screen.
- **Dates are the filter, not a hidden LIMIT.** Every dated register opens on **This Year** and offers This Month · Last Month · This Year · Custom range · All time. Named periods span their full calendar extent (an in-progress month still covers every day), and an impossible custom range says why, falls back safely and flashes the reason — server and browser agree. Inventory is a snapshot: no range controls at all.
- **The stock movement ledger reads `stock_movements` directly** (`IAR` +, `Withdrawal` −, `Return` +, `Return-Unserviceable` 0) and shows in / out / signed change / balance after. It never sums `balance_after` — a running balance is not additive.
- **Record dossier:** `/reports/record?q=PR-049` resolves exact numbers first, then short/bare sequences, and lists **every** candidate when a short form legitimately matches several documents. The dossier shows the header, line items, the status chain, related documents (PR ⇄ IAR, RIS ⇄ Return) and PR fulfilment per line, with two actions: the official print sheet and the module list at `?open=<id>`.
- **Compare Selected opens a modal, not a new page.** Selecting two or more PRs and clicking **Compare Selected** pops up the merged Requested-vs-Received table in a body-level modal — Close button, Esc or backdrop closes it, and it carries **Print Comparison**. The page never reloads and the ledger below is never pushed down; the table is fetched from `/reports/comparative/compare?ids=…`, which also refuses fewer than two ids and non-dual-approved PRs. A bookmarked `?ids=` URL still renders the same table inline, from one shared partial.
- **Print = one shared A4 sheet** for all six registers: college header, report/period/record-count/generated-on/generated-by/filters block, repeating `thead`, `tfoot` totals, system footer. Print preview and Save-as-PDF are available, and every register also has **Export CSV** (the download button beside Print). The CSV is built from the same report context as the screen and print sheet, so it always contains the **full filtered set**, not just the visible page: UTF-8 with a BOM (Excel opens it cleanly), CRLF line endings, quoted cells, totals as a final `TOTAL` row, and a formula-injection guard on text cells (`=`, `+`, `-`, `@`, tab and CR are prefixed with an apostrophe; numbers stay numeric). Each export is recorded in the audit trail.
- **Live check:** `python maintenance/VERIFY_Reports.py` (164 read-only GET assertions, no writes): both roles on hub, all six registers and their print sheets, KPI cards and back button in the right order, nav resume plus `?menu=1`, unknown kind → 404, anonymous → `/login`, the legacy comparative routes still resolve, print sheets carry the period label and generated-by line, a real PR/IAR/RIS/Return number resolves to the right dossier, the compare modal fragment returns the merged table (and refuses fewer than two ids), and an empty custom range renders the empty state. The Inventory Ledger's separate history modal has its own read-only sheet: `python maintenance/VERIFY_Inventory_Movements.py` (57 checks — route guards, both inventory sheets, the fragment's count matched against the `stock_movements` table, hub sprite glyphs, and the clip-pan scroll contract). The flow filter and the Product History pop-ups have `python maintenance/VERIFY_Product_History.py` (83 checks — the three flows compared against SQL, the legacy `returned=1` spelling, the tab totals and dossier URLs, the 401/403/404 guards, and the window's fixed/no-backdrop/z-index-1200 contract).

### 10. Audit Trail (per-module modal + full log)

- **Every working module page and every register has its own audit button** — except `/admin/users`. The clock button in the toolbar opens a body-level pop-up with that module's events — no navigation, no page refresh, so an open filter or a half-filled search survives. The modal is wired on **PR, IAR, Withdraw, Return, Inventory and Products** for both roles, plus all six report registers (the Stock Movement register reads the Inventory trail).
- **The full log has its own Admin sidebar entry.** Every Admin sheet carries **OTHERS → Audit Log** (clock icon, directly after Users); it points at `/admin/audit` and is highlighted only while that page is open. The entry does not exist on any Staff sidebar and the route is Admin-only. The Users page deliberately has **no** audit button — its trail is read on the full log, and the modal footer's "Open full audit log" link goes to the same place.
- **One endpoint, one query builder.** The modal fetches `GET /audit/events?area=<module>&period=<window>` and gets JSON `{ok, html, count, shown, label, period, limit}`. The rows and the total come from the same `_audit_where()` clause, so the count can never disagree with the table. Areas are path prefixes matched exactly or as a child (`path = '/pr' OR path LIKE '/pr/%'`) — a bare prefix would let `/pr` swallow `/products`. The Inventory area also matches the four stock-moving approval actions, because no write route lives under `/inventory`.
- **Newest 50 of the true total.** The modal shows the latest 50 events and says "Showing the latest 50 of N"; the period selector (All · Today · Last 7 days · Last 30 days) re-queries. Unknown period values degrade to "all".
- **Who sees what is decided on the server.** Anonymous → `401` JSON (a fetch cannot surface an HTML redirect); an unknown area → `400`; Staff rows are fetched with `action NOT LIKE 'auth.%'` and the IP is never selected or rendered; Admin gets the IP column and an **Open full audit log** link to `/admin/audit`. The `users` area is **retired** (2026-11-03): `/audit/events?area=users` answers `400`, so a crafted Staff URL cannot read admin user-management events.
- **Chrome is self-contained** (`static/css/module_audit.css` `?v=4`, `static/js/module_audit.js`) because `.modal-overlay`/`.modal-box` are defined per page sheet in this project. The overlay is fixed at `z-index: 9999`, the table header pins inside the scrolling body, all server error text is written with `textContent`, and Escape / backdrop / Close all dismiss it and restore focus. **The table is fixed-layout with an explicit `<colgroup>`** (17/11/14/15/11/7 %) and every body cell is `white-space: normal; overflow-wrap: anywhere` — the page sheets carry a bare `td { white-space: nowrap }`, which used to let a long Detail value paint across the IP and Status columns.
- **Live check:** open any module or register as Admin and as Staff — same button, same rows, but no IP column and no sign-in events for Staff; switch the period and watch the count; press Escape and click the backdrop; and confirm the page underneath did not reload. Then sign in as Admin, use **OTHERS → Audit Log**, and confirm the Users page has no clock button and that a Staff sidebar has no Audit Log entry. `tests/test_module_audit.py` (28 tests) locks the area map (including the retired `users` area), the role rules, the fragment guards, the sidebar entry, the fixed-layout contract and the wiring on 14 templates.

---

### 11. Dark Mode (all app sheets + auth pages)

- **The switch lives on both Settings pages:** `/admin/settings` → **Appearance → Dark Mode** and `/staff/settings` → **Appearance → Dark Mode**. Each is a real `role="switch"` button with a moon/sun knob, so it is keyboard- and screen-reader-operable. Both write the same per-browser preference, so flipping it on one role themes the other role's sheets **and** the login / sign-up / forgot-password pages. Print sheets and error pages stay light on purpose.
- **The preference is per browser, never a server setting.** It lives in `localStorage["cpsc.theme"]` (`"dark"` | `"light"`). A tiny inline bootstrap in each of the 26 app templates' `<head>` **and** both auth templates applies the stored value **before first paint**, so a stored dark preference never flashes the light UI on load. Clearing site data returns to light. Because it is per browser, two browsers on the same account can disagree.
- **One additive stylesheet does all the work.** `static/css/dark-theme.css` is linked **last** in every app and auth `<head>` and every rule is scoped to `html[data-theme="dark"]`, so the file is completely inert when the attribute is absent — that is what lets print sheets and the error pages share the same styles with no changes. It redefines the glass tokens (`--glass-*`) and adds a dark surface vocabulary (`--dk-*`), keeping sky blue `#53c5f1` as the accent and every table header. The auth section only darkens the card, inputs, labels and links; `.info-section` and `.btn-primary` keep their approved sky fill.
- **The backdrop is the same CPSC photo under a dark veil.** `body::before` keeps the plain image (never a filter, never an opacity gate — a filter on that full-screen fixed layer is what breaks the view-transition snapshot), and only the veil in `body::after` darkens. `--glass-bg-mid` matches the rendered backdrop exactly, because the browser paints it behind the morph snapshots.
- **`static/js/theme.js` is the only controller** (26 app sheets + the two auth pages). It applies the attribute, persists the choice, syncs the toggle's `aria-checked`/label, follows another tab via the `storage` event, and fires `cpsc:themechange`. It is loaded **before** `table_sticky_scroll.js` on the sheets that use it, so that script stays the last one on the page.
- **The login skeleton has a dark variant.** `#skeleton-overlay`, `.skeleton-sidebar`, `.skeleton-header` and the shimmering `.skeleton-block` gradient all have dark rules, and the markup's inline `#cbd5e1` blocks are remapped by the existing attribute rule — so the post-login loading frame no longer flashes a light shell.
- **Creation dialogs hover like the dashboard tables.** The dark layer pins `--dk-hover` on `tbody tr:hover td` inside `.modal-box`, `.compare-modal-body` and `.item-table` (plus `.candidate-row:hover`), because the page sheets otherwise paint their own pale `tr:hover td` slab inside a dialog and hide the dark text.
- **Inline notifications and warnings are remapped by literal.** The detail dialogs and module JS emit light notice bars with inline colours. The dark layer remaps each literal actually present — info (`#f8fcff`, `#e8f4fd`), warning (`#fff8e1`, `#fff3cd`, `#fffaf0`, `#fffaf2`, `#fff4e5`), success (`#e8f5e9`, `#d4edda`) and danger (`#fdecea`, `#fdf2f2`, `#fdf6f6`, `#f8d7da`) — plus white inline surfaces and the grey `#ccc`/`#e2f0fb`/`#d0dbe5` input borders. This is what themes the rejected-PR note ("kept as closed history"), the no-IAR-yet warning, the pending-approval notes and the Serviceable/Unserviceable selects. A new inline notice colour must be added to this remap list, or it ships as a light slab.
- **JS-assigned state colours use tokens, not literals.** `pr_logic.js` (locked quantity/category fields, approve/reject confirm icons) and `delivery_logic.js` (partial/complete chip) assign `var(--dk-…, <original hex>)` instead of a bare hex. A JS colour assignment serialises to `rgb(...)`, so the `[style*="background:#e9ecef"]` remaps can never catch it; the fallback keeps light mode pixel-identical.
- **Staff-only chips are pinned by name.** The Staff dashboard's activity table renders the `.type-pill` request-type labels. (`.card-subtitle`, `.status-available`/`.status-out` and `.status-delivered`/`.status-returned` are no longer emitted — the Staff sheet adopted the Admin markup on 2026-11-14 — but their dark overrides stay in the layer as harmless dead rules.) An Admin-only pass cannot see any of them, so the dark layer themes each one explicitly.
- **Charts re-colour themselves.** `dashboard_charts.js` reads the attribute (`isDark()` / `themePalette()`) and rebuilds every Chart.js instance on `cpsc:themechange`, so axis ticks, grid lines, the donut centre and the ring edge all follow the theme instead of staying dark-on-dark. Both dashboards load the same `?v=7` build (Stock Status ring · Stock In vs Out bars · Category Breakdown bars).
- **Flip it without arming a save bar.** The Appearance block sits outside every settings `<form>` (Admin: two cards; Staff: the profile card's two forms), so toggling dark mode never makes a card look dirty.
- **Print is always ink on white.** The stylesheet's `@media print` block forces white paper, `#111` text and `color-scheme: light`, so a dark session never produces a grey printout or a black PDF.
- **Guard:** `tests/test_dark_mode.py` (44 tests) asserts the wiring (stylesheet last, bootstrap before `<body>`, controller placement, CRLF, controller-before-sticky-table), the exclusions (print sheets and error pages never reference the layer), the toggle markup and its position outside both settings forms, that every top-level selector is scoped, the freeze-safety rules, the chart palette on both dashboards, the skeleton/auth/dialog-hover/Staff-chip rules, the inline-notification literals actually used by templates and JS, the JS `var()` tokens and cache-bust versions, and the specific modal-interior overrides — dialogs are invisible to a page-level contrast pass, so they are pinned by name.

---

## Local Setup & Reset Guide

### Prerequisites
- **XAMPP** (Apache + MySQL), **Python 3.10+**, `pip`, Git (optional)

### A. Start Flask Server (`python App.py`)

1.  **Open Project**
    ```bash
    cd "C:\Users\user\OneDrive\Desktop\BSIT 3A 1ST SEM\IM 103 - ADVANCE DATABASE SYSTEM 2\CPSC INVENTORY FRESH"
    ```

2.  **Start MySQL (XAMPP)**
    - XAMPP Control Panel → Start **Apache** + **MySQL** (`root` no password, port 3306). Verify at `http://localhost/phpmyadmin`.

3.  **Create Python Env & Install Deps**
    ```bash
    python -m venv venv
    venv\Scripts\activate  # Windows
    pip install -r requirements.txt
    ```

4.  **Configure Database**
    - App auto-creates `production_inventory_db` on first run via `core/db.py:get_db_connection()` (catches `1049` → `CREATE DATABASE`).
    - Manual alternative: `python maintenance/Database_Tables.py`
    - **Recommended (stops the app running as `root`):**
      ```bash
      python maintenance/SETUP_APP_DB_USER.py
      ```
      Creates the `cpsc_app` MySQL user with a random password, grants it only
      what this database needs (`SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER,
      INDEX, REFERENCES` — no `DROP`, no `GRANT`, no global rights) and writes
      `instance/db_config.json`, which `core/db.py` reads automatically. `--revert`
      removes the file and drops the user. Restart the app after either.
    - Resolution order: `DB_HOST` / `DB_USER` / `DB_PASSWORD` / `DB_NAME` env
      vars → `instance/db_config.json` → XAMPP defaults (`root`, no password).
      Deleting the JSON file is the one-step rollback to the old behaviour.
    - **Add the performance indexes (once per database):**
      ```bash
      python maintenance/ADD_PERFORMANCE_INDEXES.py
      ```
      Adds 8 indexes (including the `users.username` UNIQUE key) and is safe to
      re-run — anything already present is skipped. It **refuses the unique key
      and changes nothing** if duplicate usernames exist, printing them first.

5.  **Run Flask**
    ```bash
    python scripts/start_local.py   # stops any stale server first, then runs App.py
    # → * Running on http://127.0.0.1:5000  (debug off, use_reloader=False)
    ```
    Browser → `http://127.0.0.1:5000` → `/login` → Register (Staff) → Admin approves at `/admin/users`.
    Set `FLASK_DEBUG=1` only when you want tracebacks; the interactive debugger is off by default.
    `python App.py` still works alone, but it now refuses to start while port 5000
    already answers — Windows would otherwise let a second server share the port and
    keep serving pages from the old one.

6.  **Stop**
    - `CTRL+C` in the terminal that started it, or `python scripts/stop_local.py`
      (stops every `App.py` server still holding port 5000). Then stop MySQL/Apache in XAMPP.

### B. Clean-Slate Reset (Fresh Demo Data)

**When to use:** Before a full end-to-end run or final defense, to start from zero transactions while keeping logins.

**Always use the script files — never hand-written SQL.** The one-off hand-SQL pass skipped the stock zeroing and left phantom quantities behind:

```bash
# Keep the catalog (users + products kept, stock zeroed, retained products deactivated)
python maintenance/PR_Delivery_Inventory_Withdraw_Return_Record_Clean.py

# Full reset (also clears products)
python maintenance/Database_Cleanup.py
```

**Demo data:** `python maintenance/SEED_Dashboard_Demo_Data.py` plants one month of history per calendar month from January 2025 to the current month for the analytics rows (it creates no demo users and dumps the database to `maintenance/backups/` first); `python maintenance/UNSEED_Dashboard_Demo_Data.py` puts the database back. **Always UNSEED before the real demo or the defense** — the rollback only ever deletes rows created after the recorded watermark. Never replay an old manifest: one dated before the last clean wipe would restore stock values that no longer apply.

### C. Production Run (`scripts/run_production.py`)

`python App.py` is the local demo (Werkzeug's dev server). To serve real users,
run the same app behind **Waitress** from the project root:

```bash
python scripts\run_production.py                       # http://127.0.0.1:5000
HOST=0.0.0.0 PORT=8080 python scripts\run_production.py
python scripts\run_production.py --host 0.0.0.0 --port 8080 --threads 8
```

- Binds `127.0.0.1` by default — set `HOST=0.0.0.0` (or a LAN IP) to accept
  connections from other machines.
- `SESSION_COOKIE_SECURE=1` only when the site is served over HTTPS; on plain
  HTTP it makes the login cookie unusable.
- The Werkzeug debugger is never enabled by this runner.
- **Do not run two servers on the same port**, and stop the old one before
  checking a change: a stale `python App.py` keeps answering on `:5000` while
  the file on disk already differs.

### D. Tests

```bash
python -m unittest discover -s tests -v
```

Standard library only (no pytest needed). **491 tests**, no database required. The suite covers the 2026-11-14 stock-inventory pass (the Delivered / Withdrawn / Returned aggregates over the signed movement ledger and their opt-in defaults, the `flow` filter that all three numbers apply — with its links, chip, print label, per-flow empty states and the legacy `returned=1` spelling still honoured — the floating per-product Product History windows fed by `/inventory/product-history/<id>` (three tabs, new-tab dossier links, dock pills, drag, Escape and sessionStorage restore, plus the no-backdrop/z-index-1200 CSS contract), both unserviceable restock paths, and the per-line RIS Purpose chain from `withdraw_items.purpose` through both withdraw sheets, both JS files, the view modal and the movement print sheet), the stock-first dashboards (both KPI strips sharing one list, the Low Stock Watchlist ordering and cap, the category math, the four Stock Flow granularities over the signed movement ledger, all four empty states, and — since 2026-11-14 — the Staff sheet emitting the same card markup as Admin with its retired classes absent), the dashboard's per-card filter resolver, its labels and the untouched-default badge (the 2026-10-30 "Last Year / All Time resolve to this year" regression in particular), the Recent Activity filter resolver and card chrome (period/type allowlists, unknown values degrading to the defaults, the third body-level filter panel and its pre-merged Clear links), plus the Reports period resolver, its spec integrity (every column format implemented, every summary card providing an icon, tone and caption, every hub card pointing at a real report, and every hub card's glyph existing in a loaded sprite), the resume guard (`_safe_report_resume` accepts registers/dossiers and refuses the hub, print sheets, compare fragments and absolute or traversing URLs), the route map (`/reports/comparative` and `/reports/record` must keep outranking `/reports/<kind>`), the template order (KPI strip above the toolbar, back button after Refresh), the sticky-header/clip-pan contract (mirror + clip wrapper + transform script on every table page and the shared compare body), CRLF hygiene on the report templates, the CSV export (money/int/qty/date/status formatting, the formula guard, all six specs, the route contract and the export button), the audit viewer (Admin-only route, read-only handler, filter allowlist including the `event` shortcut, the plain-language action map that covers every live write endpoint, the Done/Blocked/Failed words beside the never-printed status code, action-aware record names, plain-label search, the five KPI cards as filter links that deliberately carry no selected-state highlight, and the hidden `event` field, and the body-level detail modal with its collapsed Technical details block), the per-module audit modal (the area map that keeps `/pr` from capturing `/products`, the retired `users` area answering 400, the one WHERE builder behind rows and count, Admin/Staff visibility enforced in the data layer, the 401/400 fragment guards, the Admin-only sidebar entry on every Admin sheet, the fixed-layout audit table, and the wiring on all 14 module and register templates), the Inventory Ledger's own history modal (separate endpoint, JSON 401 for an anonymous fetch, body-level overlay wiring, pinned table CSS, no link to the Reports register), the system-wide sticky-table contract (all 13 module templates carrying one clip wrapper + mirror + shared CSS/JS, the bound-flag ordering, CRLF, and the Staff dashboard snapshot rule), the pagination contract (page clamping, accepted sizes, All mode, filter-preserving links and the full-set badge total), the custom-range toggle (the filter script must clear the `.filter-field` class that owns `pointer-events: none`, or the date inputs stay unclickable), the shared header chrome (every sheet that renders a notification bell loads `filter-panel.js`, and the header avatar is exactly one link to the role's Settings page on all 25 sheets), the connection diagnostics (a 1045 rejection names `SETUP_APP_DB_USER.py`, an unreachable server names XAMPP, the startup probe never raises, and the login page flashes the access-denied remedy), and the medium-hardening pass (PR status transitions refuse a replayed decision, the index migration is idempotent and refuses a non-unique username set, the bell cache is per-role with failure-never-cached and clear-on-write, the pool config resolves and falls back, the 403/404/500 pages render, every response carries the security headers, the audit recorder never raises, and no JS writes `data.error` through raw `innerHTML`).

### E. If login says "Database connection failed"

The app now probes the database on startup and prints one of these lines in the
console **before** the server URL:

```
[db] OK - connected as 'cpsc_app' to 'production_inventory_db'
[db] ATTENTION - MySQL rejected the app account 'cpsc_app' (1045 Access denied). ...
```

- **`ATTENTION ... 1045 Access denied` means MySQL is running fine** — the
  limitation is the app account, not the service. MariaDB keeps its grant
  tables in Aria tables, and an **unclean shutdown** can roll `global_priv`
  back to an older state, removing accounts created since the last checkpoint.
  XAMPP then still shows "Running", yet `cpsc_app` no longer exists.
- **Fix (one command):** `python maintenance\SETUP_APP_DB_USER.py`, then restart the
  app (`python App.py`). The script recreates or rotates `cpsc_app`, repairs the
  orphan `mysql.db` row that causes error 1396, rewrites
  `instance/db_config.json`, and verifies the new login before reporting success.
- **Prevent it:** always stop MySQL with the **XAMPP Control Panel** (or
  `mysqladmin shutdown`), never by killing `mysqld.exe`. After any MySQL repair,
  reinstall or data-directory restore, re-run the setup script once and confirm
  the startup line says `[db] OK`.
- Do not "fix" this by deleting `instance/db_config.json` (that reverts the app
  to `root` and undoes the least-privilege hardening), and do not commit the
  file.

---

**Capstone Team — BSIT 3A, CPSC | Prototype 2 (2026) | Tip: Demo the variant flow (same name, changed size → new product), the PR duplicate block (droplet modal), an invoice-price override flowing into weighted-average valuation, and the double-click approval guard live.**

> **Status 2026-11-03 — fulfilment, per-module audit, CSV export, activity filter.**
> The feature set approved on 2026-11-02 is shipped; the last item on that
> list was **dark mode**, which shipped on 2026-11-06 for all 26 app sheets
> plus the auth pages (per-browser). (1) **PR fulfilment is
> always visible for fully approved PRs** — the View modal now renders the
> Requested/Delivered/Outstanding/% table even when nothing has been delivered,
> with an amber "No IAR received yet" note, so a stalled PR is obvious at a
> glance. Rejected PRs show a closed-history note; PRs still awaiting a decision
> keep the quiet pre-approval note. (2) **Every working module page and every
> register can open its own audit trail in a pop-up** — a clock button in the
> toolbar opens a body-level modal that fetches `GET /audit/events?area=…` and
> shows the newest 50 events for that module with the true total ("Showing the
> latest 50 of 214"), a period selector (All · Today · Last 7 days · Last 30
> days), and Close / Esc / backdrop dismissal. There is no navigation and no
> page refresh, so the ledger underneath is never lost. The same modal is wired
> on PR, IAR, Withdraw, Return, Inventory, Products and all six registers
> for **both roles**: Admin sees the IP column and an "Open full audit log" link;
> Staff sees the same rows minus the IP column and minus sign-in/password
> events. Those two rules are enforced in the data layer, not the view. The
> paged read-only **Audit Log viewer at `/admin/audit`** is now a dedicated
> **Audit Log** entry in the Admin sidebar (OTHERS, directly after Users) on
> every Admin sheet, active only on that page — Staff sidebars never show it.
> The Users page has **no** audit button (its `users` area is retired and the
> fragment answers `400`), and the modal's Detail column uses a fixed
> `<colgroup>` layout so long text wraps inside its own column instead of
> painting over IP/Status. The record dossier header icon was also restored
> (its sheets now load `kpi-icons.js`). Unknown filter values degrade to
> "all". (3) **CSV export on all six registers** — full filtered set, UTF-8 BOM,
> CRLF, totals row, formula-injection guard; each download is recorded in the
> audit trail. The **Export CSV** button sits in the register toolbar directly
> before **Print** (it is not on the working `/pr` page). (4) **Recent Activity
> now filters itself** — period (Today · Last 7 Days · Last 30 Days · All Time)
> and type (All · PRs · IARs · Withdrawals · Returns), with the card pill naming
> the active window and a filtered empty state that says why it is empty.
> Product add/edit confirmations now read `Product '…' saved.` like the rest of
> the system. **Verified:** 216 unit tests OK; `VERIFY_Reports` 164/164,
> `VERIFY_Inventory_Movements` 57/57, `VERIFY_Settings_Profile` 52/52; all six
> downloads, the audit page, every activity-filter state and the per-module
> modal (Admin and Staff, module pages and registers) checked against the
> running app.

> **Status 2026-11-05 — login outage fixed (app database account).** Login
> showed "Database connection failed. Is MySQL/XAMPP running?" while XAMPP was
> healthy. The app account `cpsc_app` had vanished from MariaDB's authoritative
> `mysql.global_priv` table (Aria grant tables rolled back after an unclean
> shutdown) while its orphan `mysql.db` grant row survived, so MySQL answered
> **1045 Access denied** rather than "down". The orphan row also made
> `CREATE USER IF NOT EXISTS` a silent no-op and `ALTER USER` fail with
> **1396**. Recovery: removed the orphan row + `FLUSH PRIVILEGES`, re-ran
> `python maintenance\SETUP_APP_DB_USER.py` (rotates the password, rewrites
> `instance/db_config.json`, verifies the new login), restarted the app.
> **Prevention shipped:** startup DB probe prints `[db] OK …` or
> `[db] ATTENTION …` with the real cause before the URL (both `App.py` and
> `scripts/run_production.py`); the login page now flashes an access-denied remedy
> instead of blaming XAMPP; and the setup script self-heals the 1396/orphan-row
> state, so recovery stays a single command. New tests cover the diagnostics.
> **Verified:** 216 unit tests OK; login + dashboard/users/audit/reports 200 as
> Admin, Staff login OK, `VERIFY_Settings_Profile` 52/52 (write path under the
> restored account) and `VERIFY_Reports` 164/164.

> **Status 2026-11-02 — medium hardening pass (M1–M8, M10).** Status writers are
> guarded in the data layer (`set_pr_status` accepts only Approved/Rejected and
> its UPDATE requires `status='Pending'`, so a replayed decision changes
> nothing); `maintenance/ADD_PERFORMANCE_INDEXES.py` adds 8 indexes including a
> UNIQUE `users.username` and refuses rather than half-migrating if duplicates
> exist; the app now uses a MySQL connection pool (`DB_POOL_SIZE`, direct-connect
> fallback) and the bell badge reads a 10-second per-role cache that is cleared
> on every write and never caches a failure; logging is rotating
> (`logs/app.log`) and every state-changing request is recorded in a new
> append-only `audit_log` table by a best-effort writer that can never fail the
> request; 403/404/500 render a branded error page and `safe_render_template`
> only forgives a missing template; server error text is escaped before it
> reaches the DOM in all six module scripts; and one `after_request` sets CSP,
> `X-Frame-Options`, `nosniff`, `Referrer-Policy` and `Permissions-Policy`
> while the server version is hidden. **M9 (password policy / OTP reset) was
> deliberately not implemented — owner decision.** `Contact_Number` stays
> non-unique on purpose (households share numbers). Verified: 132 unit tests,
> `VERIFY_Reports` 164/164, `VERIFY_Inventory_Movements` 57/57,
> `VERIFY_Settings_Profile` 52/52, and `python scripts\run_production.py` answering
> with `Server: CPSC Inventory` plus all five headers. **Operator note:**
> XAMPP's `my.ini` still uses a 16 MB InnoDB buffer pool; raising it needs a
> MariaDB restart and is intentionally not automated.

> **Status 2026-11-02 — deployability hardening (C1–C3, H2–H5).** The session
> secret moved out of `App.py` into the gitignored `instance/secret_key` and
> cookies are `HttpOnly` + `SameSite=Lax`; passwords are now Werkzeug scrypt
> hashes (legacy plaintext rows are upgraded automatically, the column is
> `VARCHAR(255)`, and the demo logins still use `123`); a same-origin
> Origin/Referer guard blocks cross-site form posts, and every referrer
> redirect is same-origin only; login and password reset are rate-limited
> (in-process, per IP); every list page and report register is paginated
> 25/50/100/All on the screen only, so KPI counts, totals and printed sheets
> still reflect the full filtered set; `scripts/run_production.py` serves the app
> through Waitress; and `maintenance/SETUP_APP_DB_USER.py` provisions a
> least-privilege `cpsc_app` MySQL user written to `instance/db_config.json`,
> so the application no longer connects as `root`. Self-service Admin
> registration was intentionally left as-is (admin approval remains the gate).
> Verified: 87 unit tests, `VERIFY_Reports` 164/164,
> `VERIFY_Inventory_Movements` 57/57, `VERIFY_Settings_Profile` 52/52, with the
> app connecting as `cpsc_app` throughout.

> **Status 2026-11-02 — sticky tables now cover the whole system.** The Reports table contract (header pins while the page scrolls, one horizontal bar mirrored above the table) was generalised into `static/css/table_sticky.css` + `static/js/table_sticky_scroll.js` and applied to all 13 module lists on both shells: PR, IAR, Withdraw, Return, Inventory Ledger, Products and Users for Admin; PR, IAR, Inventory, Withdraw, Return and Products for Staff. Each table card is `overflow: visible` and its rows sit in an `overflow-x: clip` wrapper, so the `<thead>` sticks to the page scroller and the mirror bar pans the table with `translateX` — the native bottom bar is gone. The add-record modal line tables (PR create/edit, IAR, Withdraw, Return) needed no wrapper because their modal bodies already scroll, so their headers pin with CSS alone, and the Staff dashboard's internally scrolling snapshot panel gained the matching rule. Measured in headless Edge: header → mirror → thead pin at 80 / 84 / 108px after a 900px page scroll, `translateX(-260px)` from the mirror, 19-row PR and 17-row Withdraw modal headers pinned at 0, and zero page overflow on a staff page. Verified with `python -m unittest discover -s tests` (87 tests) plus `python maintenance/VERIFY_Reports.py` (164 checks) and `python maintenance/VERIFY_Inventory_Movements.py` (57 checks), all passing.

> **Status 2026-11-02 — the Reports module is complete.** `/reports` is now a grouped hub (transaction registers, stock reports, the comparative report and a record lookup) instead of a redirect. Six registers — PR, IAR, Withdrawal, Return, Inventory Snapshot and Stock Movement Ledger — are driven by one spec registry (`core/report_specs.py`) and share one A4 print sheet; each opens on This Year and honours month/last-month/year/custom/all-time ranges with explicit validation. A single record can be looked up by number and opened as a dossier that reuses the four official print sheets. The comparative report's **Compare Selected** now opens a no-refresh modal (Close button, Esc, backdrop, Print Comparison) fed by `/reports/comparative/compare`, and a bookmarked `?ids=` URL still renders the same table inline. Every report page now carries a **Back to Reports Menu** button after Refresh, and the Reports nav resumes that page with its filters instead of resetting; registers follow the system page order (Header → KPI cards → toolbar → table) using the dashboard's own metric-card design, and a sticky mirrored horizontal scrollbar sits under the header so long tables can be panned without scrolling to the bottom first. The follow-up pass removed the native bottom scrollbar (the header mirror is now the only horizontal control), made every report table header stick to the page while scrolling, gave the five hub cards their missing sprite glyphs, and added the Inventory Ledger's own **Stock Movement History** modal as a separate surface from the Reports register. Verified with `python maintenance/VERIFY_Reports.py` (164 read-only checks, 0 failed), `python maintenance/VERIFY_Inventory_Movements.py` (57 checks, 0 failed) plus `python -m unittest discover -s tests` (69 tests).

> **Status 2026-11-01 — self-service Settings complete for both roles.** Admin keeps the two-card System and Profile sheet at `/admin/settings`; Staff now has `/staff/settings` with the same User Profile card on their own shell, reachable from a new Settings entry in every staff sidebar (staff OTHERS is now Product · Report · Settings). The sheet is presentation-only: it posts to the same three endpoints, so there is no second write path and the structural role freeze still holds. Settings redirects are role-aware, so a save returns the user to the sheet they came from. Both sheets share `admin_settings.css` (including the `.hidden` rule the Change Password modal needs); the staff variant caps its single card at 760px and centres it.

> **Status 2026-10-30 — analytics filter corrected.** The per-card Year box no longer defaults to the current year, so "Last Year" resolves to last year (it used to draw this year's data), "All Time" is no longer narrowed to one calendar year, and an untouched card reports no active filter. Multi-year windows label their buckets with the year (`Oct 2025`, never `Oct '25`), so a long All Time axis cannot repeat Jan–Dec. Also: the `/admin/users` script no longer dies on a removed element, the y-axis rail can no longer be wiped by a pre-layout draw, the Werkzeug debugger is opt-in (`FLASK_DEBUG=1`), and `python -m unittest discover -s tests -v` covers the resolver.

> **Status 2026-10-17 — three hardening passes, all confirmed.** (1) Sidebar stability: icon sprites resolve at parse time, only the incoming snapshot is painted, sidebar blur dropped. (2) Background flash: diagnosed by measuring a screen recording (not guessing) — the transition backdrop was 36 luma brighter than the real one, plus a photo fade-gate and a live blur on the full-screen fixed layer; all removed. (3) Nav consistency: the `OTHERS` heading sat one row too low, so Product rendered under INVENTORY on 16 of 18 sheets — the pilot arrangement is now canonical on all 18 including Staff, and the `@import` waterfall in `modals.css` is replaced by a direct `<link>`. Glass + regrouped nav remain live on all 16 sheets. Next: Task A follow-ups → reports hub → dark mode. How to run: XAMPP MySQL → `python App.py` → `:5000` → `/login` (admin / Staff / Cj, password `123`). 5-minute demo: Create mixed-fund PR → director approve → procurement approve → Receive IAR → approve & credit stock → Inventory → Withdraw.

> **Status 2026-11-14 - IAR nav renamed and both dashboards are stock-first.** The sidebar entry (and the page `<h1>`) now reads **Delivery & IAR** - the route, template and JS hooks are unchanged. Both dashboards were rebuilt around inventory health instead of PR activity: five Stock Health KPI cards (Tracked Items, In Stock, Low Stock, Out of Stock, Asset Value), a Low Stock Watchlist beside a Stock Status ring, a Stock In vs Out chart beside the Top 10 Items Used ranking, and a Category Breakdown beside activity. The Stock Flow filter drives the chart and the ranking; the PR-stage chart, the Withdrawn-only cards and the account-state donut left the dashboard (their data still lives on the PR, Withdraw, Reports and Users pages). One `dashboard_charts.js?v=8` draws both sheets from the same JSON bridge. The demo history is seeded again (one month per month, Jan 2025 to the current month, no demo users) so every filter window can be judged; `maintenance/UNSEED_Dashboard_Demo_Data.py` removes it. The pinned y-axis rail reads tick pixels with `getPixelForValue` - `getPixelForTick` takes an index in Chart.js v4 and left the rail empty once a chart had real ticks. Verified with `python -m unittest discover -s tests` (380 tests, 45 of them in `tests/test_stock_dashboard.py`), plus a live pass on both roles in both themes.
> **Status 2026-11-14 — Stock Inventory gained Delivered / Withdrawn / Returned and the RIS purpose moved per line.** The Inventory Ledger (Admin `/admin/inventory`, Staff `/inventory`, and the printed Inventory List) now shows how much of each product has been **Delivered**, **Withdrawn** and **Returned**, all read from the signed stock-movement ledger in one grouped query — no schema change, and the dashboard snapshot / picker queries stay untouched because the three columns are opt-in. The **Returned** number is clickable and the Product filter panel carries a matching *Returned only* option, so `?returned=1` narrows the list (21 products → 3 in the seeded database) with an active-filter chip and a Clear link; the print sheet prints the same label. Unserviceable returns now **restock exactly like Serviceable ones** (auto-approved on save, movement row `Return-Unserviceable`), so the Returned cell can print `(N unserv.)` beside the total. On the Requisition and Issue Slip the **Purpose is now required on every item line** instead of once in the header: the create and edit dialogs gained a Purpose column (a blank line blocks the save and names the row), `withdraw_items.purpose` is added and backfilled by `maintenance/ADD_WITHDRAW_ITEM_PURPOSE.py`, the official print sheet shows it under each item description, and the header column is kept for history/reports (rewritten as the distinct line purposes joined with ` | `). Verified with `python -m unittest discover -s tests` (442 tests, 28 in `tests/test_inventory_flow.py` and 33 in `tests/test_withdraw_purpose.py`), a rolled-back live CRUD probe and HTTP checks on both roles.

> **Status 2026-11-14 (later) — the Inventory Ledger has Product History pop-ups and three clickable flow numbers.** Every **Delivered**, **Withdrawn** and **Returned** number is now a filter link: `?flow=delivered|withdrawn|returned` narrows the list on both roles, the Product filter panel offers the same four scopes, the active-filter chip and the printed Inventory List name the scope, and the old `?returned=1` spelling keeps working (unknown words fall back to All). Clicking the **PRD code** opens a floating **Product History** window for that product — not a modal: no backdrop, no focus trap, the page behind stays clickable, and it can be dragged by its header. The window has **Delivered / Withdrawn / Returned** tabs with live counts; each record opens its **Reports dossier in a new browser tab** so the ledger and the window stay put. The `&#8211;` button minimizes it to a **dock pill at the bottom-right**, and the pill restores the window with its tab intact; a second product opens a **second window**, and `sessionStorage` remembers each window's position, tab and minimized state across reloads. The feed (`GET /inventory/product-history/<id>`) reads the same signed `stock_movements` rows as the three columns, so a tab total always equals the number that opened it; anonymous requests get JSON 401, a non-Staff role 403 and an unknown product 404. Verified with `python -m unittest discover -s tests` (479 tests, 31 in `tests/test_inventory_history.py` and 34 in `tests/test_inventory_flow.py`), `python maintenance/VERIFY_Product_History.py` (83 read-only checks: the filter against SQL for all three flows, tab totals, dossier URLs, the window's CSS/JS contract), and the existing Reports (164) and Inventory Movement (57) verifiers; a live pass confirmed two windows, tab switching, dock/restore, reload restore and both themes.

> **Status 2026-11-14 (last) — the Audit Log KPI cards are five, and each one filters the table.** The strip used to leave an empty slot in its five-column grid; it now carries a fifth card, **Data Changes** (the count of record events, i.e. everything that is not a sign-in), and every card is a click shortcut: **Total Events** clears the filters, **Today** applies `?period=today`, **Last 7 Days** applies `?period=7d`, **Data Changes** applies `?category=data`, and **Failed Sign-ins** applies the new allowlisted `?event=failed`. The cards stay visually identical to every other dashboard's KPI cards — no selected-state border or glow (an owner decision: a highlighted card looked out of place) — the funnel badge is what reports an applied filter, the filter panel keeps the card's choice (a hidden `event` field) when a period or category is applied on top, and paging preserves it. Unknown values still fall back to All, so a hand-written URL can only ever narrow to a real slice. Verified with `python -m unittest discover -s tests` (491 tests, 26 in `tests/test_audit_viewer.py`), a Flask test-client probe that matched the rendered rows to the data layer for all five cards (745 / 163 / 426 / 380 / 4) with no highlight class anywhere, and headless Edge at 1440px in both themes (five equal 200px cards, zero leftover space, all five borders and shadows identical).

> **Status 2026-11-14 (earlier) — the Audit Log reads in plain English.** The audit page and the per-module Activity modal no longer greet an admin with endpoint names and status codes: every recorded action is a sentence ("Approved a purchase request", "Recorded an inspection and acceptance report (IAR)", "Downloaded a report as a spreadsheet"), the Result column reads **Done / Blocked / Failed** instead of 200/302/403/500, the record column names the document ("Purchase request #7"), the IP address left the table, and the detail window shows the plain fields first with the endpoint, method, page address, IP and numeric code tucked into a collapsed **Technical details (for IT support)** block — hidden, never deleted. Searching now understands the words on screen ("purchase request", "delivery receipt", "signed in"). The wording lives in `crud_audit.py` so both audit surfaces share it, and Staff still never see IP addresses or sign-in events. Verified with `python -m unittest discover -s tests` (487 tests at that pass, 22 in `tests/test_audit_viewer.py`) plus a live MySQL probe of every recorded action and both themes in headless Edge.
