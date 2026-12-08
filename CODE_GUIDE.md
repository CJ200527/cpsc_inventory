# CODE_GUIDE — How This System Is Wired

> For the system-checking demo. Read this once top-to-bottom, then use the
> tables as a lookup while you practise. You do **not** need to memorise line
> numbers: line numbers move whenever a comment is added. Every anchor below is
> a **file name + function/route/id**, which you can find with VS Code's search
> (`Ctrl+Shift+F`).

---

## 0. Run It (30 seconds)

```bash
# 1. Start MySQL — XAMPP Control Panel, or:
python tools\xampp\start_mysql.py
# 2. In the project folder (stops any old copy first):
python scripts\start_local.py
# 3. Open:
http://127.0.0.1:5000/login
```

Demo accounts (all password `123`): `admin`, `Staff`, `Cj`.

- **After editing a Python file** → `python scripts\stop_local.py` then
  `python scripts\start_local.py` (or Ctrl+C and re-run).
- **After editing a template (HTML)** → also restart, because Jinja caches
  templates when debug is off.
- **After editing CSS/JS** → just hard-refresh the browser (`Ctrl+Shift+R`).
- **Before shutting the laptop down** → `python tools\xampp\stop_mysql.py`.

Production-style run (optional): `python scripts\run_production.py`.

---

## 1. The 60-Second Mental Model

This is a classic server-rendered Flask app. There is **no React/Vue** and no
front-end build step. Every page is a Jinja template rendered on the server,
then a small vanilla-JS file adds interactivity.

```text
 BROWSER
   │  GET /pr                          ┌──────────────────────────────┐
   ├──────────────────────────────────►│ App.py                       │
   │                                   │ @app.route("/pr")            │
   │                                   │ def pr_management():         │
   │                                   │   read filters (request.args)│
   │                                   │   call crud_pr.get_all_...() │
   │                                   │   render_template(...)       │
   │                                   └───────────┬──────────────────┘
   │                                               │ SQL
   │                                               ▼
   │                                   ┌──────────────────────────────┐
   │                                   │ MySQL (XAMPP)                │
   │                                   │ production_inventory_db      │
   │                                   └──────────────────────────────┘
   │  HTML (Jinja already filled in)               │
   │◄──────────────────────────────────────────────┘
   │
   │  <script src="pr_logic.js"> runs in the browser
   │  → opens modals, validates rows, fetches /pr/details/<id>
   ▼
 BROWSER shows the finished screen
```

Three layers you will keep meeting:

| Layer | Lives in | Job |
|---|---|---|
| **Routes / controllers** | `App.py` | Receive the request, check the session/role, call the data layer, choose the template, then redirect or render. |
| **Data layer** | `CRUD_Operations/User_Authentication_and_Management/crud_*.py` | All SQL. One module per feature. Routes never write SQL directly (mostly). |
| **Presentation** | `Templates/`, `static/css/`, `static/js/` | HTML structure, styling and browser behaviour. |

Support code: `core/` (connection pool, logging, pagination, report registry,
CSV). App launchers: `scripts/`. MySQL rescue kit: `tools/xampp/`. Database
provisioning: `tools/db/`.

---

## 2. Folder Map

```text
CPSC INVENTORY FRESH/
├── App.py                     ← ALL web routes + app setup (the main door)
├── PR_Import_Template.xlsx    ← reference copy of the Excel import template
├── CODE_GUIDE.md              ← you are here (how the code is wired)
├── README.md                  ← how to run and use the system (start here)
├── AGENTS.md                  ← engineering rules + decision history
├── CHANGELOG.md               ← dated list of changes
│
├── core/                      ← shared infrastructure
│   ├── db.py                  ← MySQL connection pool + config resolution
│   ├── logging_setup.py       ← console + rotating logs/app.log
│   ├── pagination.py          ← screen-only page slicing (25/50/100/All)
│   ├── report_specs.py        ← the ONE description of each report
│   └── report_csv.py          ← CSV writer (BOM, CRLF, formula guard)
│
├── CRUD_Operations/User_Authentication_and_Management/
│   ├── crud_users.py          ← users, login, profiles, password hashing
│   ├── crud_pr.py             ← purchase requests + two-stage approval
│   ├── crud_delivery_receipt.py ← Delivery Receipts (DR) — room/refused maths, no stock change
│   ├── crud_delivery.py       ← IAR (acceptance, DR-only) — the ONLY stock-in step
│   ├── crud_inventory.py      ← stock ledger reads + summary
│   ├── crud_withdrawal.py     ← RIS / withdraw
│   ├── crud_returns.py        ← return slip
│   ├── crud_products.py       ← product catalog
│   ├── crud_settings.py       ← thresholds / system settings
│   ├── crud_notifications.py  ← bell counts (TTL cache)
│   ├── crud_reports.py        ← report queries, dossier, comparison
│   ├── crud_audit.py          ← HIDDEN recorder: audit_log writes + the Users profile History reads
│   └── crud_pr_import.py      ← Excel import (validate-first)
│
├── Templates/
│   ├── LogIn and Registration/    ← Loginpage.html, forgot_password.html
│   ├── Admin Dashboards/          ← the 13 Admin sheets
│   ├── Staff Dashboards/          ← the 12 Staff sheets
│   ├── _*.html                    ← shared partials (pager, compare body, stock-movement body)
│   ├── *_print.html               ← standalone paper sheets (no sprite JS)
│   └── errors/error_page.html     ← 403 / 404 / 500
│
├── static/
│   ├── css/                   ← one sheet per page + shared layers
│   ├── js/                    ← one logic file per page + shared helpers
│   ├── images/                ← logo, background photo
│   └── uploads/avatars/       ← user photos (gitignored)
│
├── scripts/                   ← app launchers
│   ├── start_local.py         ← stop any old copy, start fresh
│   ├── stop_local.py          ← stop whatever holds port 5000
│   └── run_production.py      ← Waitress production entry point
├── tools/xampp/               ← MySQL rescue kit (see its README)
│   ├── start_mysql.py         ← start MySQL safely (clears debris, stale pid)
│   ├── stop_mysql.py          ← stop cleanly and PROVE it
│   ├── CHECK_SYSTEM.py        ← read-only 6-section health report
│   └── REPAIR_DB_ACCESS.py    ← repair the 1044 grant damage
├── tools/db/                  ← database provisioning (see its README)
│   ├── SETUP_APP_DB_USER.py   ← create/rotate the cpsc_app account
│   └── backups/               ← grant-table backups + dumps (gitignored)
├── instance/                  ← secret_key + db_config.json (gitignored)
└── logs/                      ← rotating app.log (gitignored)
```

---

## 3. Follow One Request End-to-End: "Approve a PR"

This is the best way to learn the whole stack. Open these files side by side.

1. **Button in the browser** — `Templates/Admin Dashboards/admin_pr_management.html`
   renders a form whose `action` points at the approve route and whose hidden
   input carries the PR id.
2. **Route** — `App.py` → `approve_pr_action(pr_id)`.
   It checks the session/role, then calls the data layer.
3. **Data layer** — `crud_pr.update_pr_status(...)`.
   - Validates the target (`Approved` / `Rejected`).
   - Runs `UPDATE ... WHERE id = %s AND status = 'Pending'` so a replayed
     request changes nothing.
   - Writes a `stock_movements` row when stock actually moves.
   - Records an audit event through `crud_audit.record_event(...)`.
4. **Back to the route** — flashes a success/error message and redirects
   (`302`) to `/pr`.
5. **Browser reloads `/pr`** — `pr_management()` re-queries and re-renders the
   table; the flash message is shown once by `modals.css` + the toast markup.
6. **Page JS** — `static/js/pr_logic.js` binds the approve/reject buttons,
   opens confirmation modals, and fetches `/pr/details/<id>` for the View modal.

Same shape for every module:

```text
template form → App.py route → crud_*.py → MySQL
                                   │
                              flash + redirect
                                   ▼
                        template re-renders with new data
```

---

## 4. Feature → File Map

Use this when the checker points at a screen and asks "where is this?".

### 4.1 Authentication

| What you see | Route | Function | Template | JS | CSS |
|---|---|---|---|---|---|
| Login / sign-up | `/login` (GET+POST) | `login`, `register` | `Loginpage.html` | `auth.js` | `login.css` |
| Forgot password | `/forgot_password` | `forgot_password` | `forgot_password.html` | `auth.js` | `forgot_password.css` |
| Logout | `/logout` | `logout` | — | — | — |

Data: `crud_users.py` (`login_user`, `register_user`, `reset_password_verified`).
Security around it: `_load_secret_key`, `_password_matches`,
`_throttle_*`, `_csrf_origin_guard`, `_security_headers` in `App.py`.

### 4.2 Dashboards

| Screen | Route | Function | Template | JS | CSS |
|---|---|---|---|---|---|
| Admin dashboard | `/admin_dashboard` | `admin_dashboard` | `admin_dashboard.html` | `dashboard_charts.js`, `filter-panel.js` | `admin_dashboard.css` |
| Staff dashboard | `/staff_dashboard` | `staff_dashboard` | `staff_dashboard.html` | `dashboard_charts.js`, `filter-panel.js` | `staff_dashboard.css` |

Charts are drawn by Chart.js (vendored at `static/js/chart.umd.min.js`) from the
JSON block `#dash-chart-data`. Period maths lives in `_admin_scope_period`,
`_admin_bucket_keys` / `_admin_bucket_labels`, `_admin_scope_filter` and
`_stock_flow_series`; the card helpers are `_stock_kpi_cards`,
`_stock_watchlist` and `_product_category_breakdown`.

### 4.3 Core Transaction Flow

| Screen | Route | Function | Templates | JS | CSS | Data |
|---|---|---|---|---|---|---|
| Purchase Requests | `/pr` | `pr_management` | `admin_pr_management.html` / `staff_pr_management.html` | `pr_logic.js` | `admin_pr.css` / `staff_pr.css` | `crud_pr.py` |
| Create PR | `POST /pr/add` | `add_pr_action` | (same page modal) | `pr_logic.js` | `admin_pr.css` | `crud_pr.py` |
| Edit PR | `POST /pr/update/<id>` | `update_pr_action` | (same page modal) | `pr_logic.js` | `admin_pr.css` | `crud_pr.py` |
| Approve / reject PR | `POST /admin/pr/approve|reject/<id>` | `approve_pr_action`, `reject_pr_action` | (row buttons) | `pr_logic.js` | `admin_pr.css` | `crud_pr.py` |
| PO status (procurement) | `POST /admin/pr/po_approve|po_reject/<id>` | `po_approve_pr_action`, `po_reject_pr_action` | (row buttons) | `pr_logic.js` | `admin_pr.css` | `crud_pr.py` |
| Delivery Receipts (DR tab) | `/delivery?tab=dr` | `receive_iar` | `admin_delivery_dashboard.html` / `staff_delivery_dashboard.html` | `delivery_receipt_logic.js` | `admin_delivery.css` / `staff_delivery.css` | `crud_delivery_receipt.py` |
| Create DR | `POST /delivery-receipt/create` | `create_delivery_receipt_action` | (modal) | `delivery_receipt_logic.js` | `admin_delivery.css` | `crud_delivery_receipt.py` |
| Edit DR (Pending only) | `POST /delivery-receipt/update` | `update_delivery_receipt_action` | (same modal) | `delivery_receipt_logic.js` | `admin_delivery.css` | `crud_delivery_receipt.py` |
| IAR / Acceptance (tab) | `/delivery?tab=iar` | `receive_iar` | (same sheets) | `delivery_logic.js` | `admin_delivery.css` | `crud_delivery.py` |
| Create IAR | `POST /delivery/create` | `create_delivery_action` | (modal) | `delivery_logic.js` | `admin_delivery.css` | `crud_delivery.py` |
| Approve IAR (stock in) | `POST /delivery/approve/<id>` | `approve_delivery_action` | (row button) | `delivery_logic.js` | `admin_delivery.css` | `crud_delivery.py` |
| Inventory Ledger | `/inventory` (+ `/admin/inventory`) | `staff_inventory_dashboard`, `admin_inventory_dashboard` | `staff_inventory_dashboard.html` / `admin_inventory_dashboard.html` | `stock_movements_modal.js` + `inventory_history.js` | `staff_inventory.css` / `admin_inventory.css` | `crud_inventory.py` |
| Stock movements modal | `GET /inventory/stock-movements` | `inventory_stock_movements` | `_inventory_stock_movements_body.html` | `stock_movements_modal.js` | `stock_movements_modal.css` | `crud_reports.py` (`get_stock_movement_rows`) |
| Product history window | `GET /inventory/product-history/<id>` | `inventory_product_history` | (JSON → floating window) | `inventory_history.js` | `inventory_history.css` | `crud_inventory.py` (`get_product_history`) |
| Withdraw / RIS | `/withdraw` (+ `/admin/withdraw`, `/staff/withdraw`) | `admin_withdraw_dashboard`, `staff_withdraw_dashboard` | `admin_withdraw_dashboard.html` / `staff_withdraw_dashboard.html` | `admin_withdraw_logic.js` / `staff_withdraw_logic.js` | `admin_withdraw.css` / `staff_withdraw.css` | `crud_withdrawal.py` |
| Return Slip | `/returns` (+ `/admin/returns`, `/staff/returns`) | `admin_return_dashboard`, `staff_return_dashboard` | `admin_return_dashboard.html` / `staff_return_dashboard.html` | `admin_return_logic.js` / `staff_return_logic.js` | `admin_return.css` / `staff_return.css` | `crud_returns.py` |

### 4.4 Catalog & Administration

| Screen | Route | Function | Template | JS | CSS | Data |
|---|---|---|---|---|---|---|
| Products (Admin) | `/admin/products` | `admin_products` | `product_management.html` | `product_logic.js` | `product_catalog.css` | `crud_products.py` |
| Products (Staff) | `/staff/products` | `staff_products` | `staff_product_management.html` | `product_logic.js` | `product_catalog.css` | `crud_products.py` |
| Users | `/admin/users` | `admin_users` | `user_management.html` | `user_logic.js` | `user_management.css` | `crud_users.py` |
| Settings (Admin) | `/admin/settings` | `admin_settings` | `admin_settings.html` | `settings_logic.js` | `admin_settings.css` | `crud_settings.py` + `crud_users.py` |
| Settings (Staff) | `/staff/settings` | `staff_settings` | `staff_settings.html` | `settings_logic.js` | `admin_settings.css` | (same write endpoints) |
| Account history (inside the Users page) | `GET /admin/users/profile/<id>` | `admin_user_profile_fragment` | (JSON → profile pop-up) | `user_logic.js` | `user_management.css` | `crud_audit.py` (`get_audit_rows`) |

The Audit Log page and the per-module Activity modal were removed on
2026-12-08. The `audit_log` table and `crud_audit.record_event()` stay: they
are the hidden recorder that feeds the Users profile pop-up's History column.

### 4.5 Reports

| Screen | Route | Function | Template |
|---|---|---|---|
| Reports hub | `/reports` | `reports_hub` | `admin_reports_hub.html` / `staff_reports_hub.html` |
| Register (6 kinds) | `/reports/<kind>` | `reports_register` | `admin_reports_register.html` / `staff_reports_register.html` |
| Print register | `/reports/<kind>/print` | `reports_register_print` | `reports_register_print.html` |
| CSV export | `/reports/<kind>/export` | `reports_register_export` | (download, no template) |
| Record dossier | `/reports/record` | `reports_record` | `admin_reports_record.html` / `staff_reports_record.html` |
| Comparative | `/reports/comparative` | `staff_comparative_report` / `admin_comparative_report` | `*_reports_comparative.html` |
| Compare modal body | `/reports/comparative/compare` | `comparative_compare_fragment` | `_reports_compare_body.html` |

Kinds: `pr`, `iar`, `withdraw`, `return`, `inventory`, `stock-movement`.
The single source of truth for columns/totals/summary is `core/report_specs.py`.
Shared JS: `reports_filters.js`, `reports_compare.js`,
`reports_table_scroll.js`. Shared CSS: `admin_reports.css`,
`staff_reports.css`, `reports_extra.css`.

### 4.6 Cross-Cutting

| Concern | Files |
|---|---|
| Dark mode | `static/css/dark-theme.css`, `static/js/theme.js`, the pre-paint bootstrap in each template `<head>` |
| Toasts / flash messages | `modals.css` (`#toast-container`), `ui_helpers.js` (`showToast`, `notifyErr`) |
| Icons | `action-icons.js`, `nav-icons.js`, `kpi-icons.js`, sizing in `action-icons.css` |
| Glass theme / backdrop | `glass-theme.css`, `modals.css` |
| Sticky tables | `table_sticky.css`, `table_sticky_scroll.js` |
| Filter panels | `filter-panel.js` (+ panel markup in each page) |
| Pagination | `core/pagination.py`, `_pager.html` |
| Print sheets | `Templates/*_print.html` (no sprite scripts, ink on white) |
| Error pages | `Templates/errors/error_page.html`, `_http_error_page` |

---

## 5. Suggested Reading Order (5 sessions)

1. **Session 1 — the doorway.** `App.py` lines 1–250 (imports, secret key,
   sessions, avatars), then `login()` + `crud_users.login_user`. Then
   `Loginpage.html` and `auth.js`. Goal: explain what happens between typing a
   password and landing on a dashboard.
2. **Session 2 — one full module.** `pr_management()` → `crud_pr.py` →
   `admin_pr_management.html` → `pr_logic.js`. Goal: trace one create + one
   approve.
3. **Session 3 — stock.** `delivery_dashboard()` / `approve_delivery_action` →
   `crud_delivery.py` → `crud_inventory.py`. Then withdraw and return, which
   reuse the same moving-average stock model.
4. **Session 4 — analytics.** `admin_dashboard()` → `dashboard_charts.js` →
   `filter-panel.js`. Then `core/report_specs.py` + `_report_context`.
5. **Session 5 — platform.** `core/db.py`, `pagination.py`, `crud_audit.py`,
   `theme.js` + `dark-theme.css`, and the test suite.

---

## 6. "Where Do I Change…?" Cheat Sheet

> Search the file for the quoted anchor text. Do **not** rely on line numbers.

| I want to change… | Edit this | Notes / effect |
|---|---|---|
| Brand sky-blue accent | `static/css/glass-theme.css` and `dark-theme.css` (`--dk-sky`) | Also appears in table-header rules in the page sheets. Changing one place will NOT change every screen. |
| Dark-mode colours | `static/css/dark-theme.css` (`--dk-*` tokens at the top) | Every rule is scoped to `html[data-theme="dark"]`; the file is inert otherwise. |
| Light-mode page palette | the page's own sheet (`admin_pr.css`, etc.) | These are the base rules the dark layer overrides. |
| Dark-mode default | **there is none** — it is per browser (`localStorage["cpsc.theme"]`) | Edit the switch behaviour in `theme.js`. |
| Reorder thresholds (defaults) | `crud_settings.init_default_settings()` | Read-time only; changing a row value changes every consumer (inventory, bell, picker). |
| Per-category threshold | Settings → System Settings, stored in the `admin_settings` table | Unknown category falls back to Global. |
| Page size options / default | `core/pagination.py` (`PER_PAGE_OPTIONS` = 25/50/100, `DEFAULT_PER_PAGE` = 50) | Screen-only; totals/KPIs stay full-set. |
| Session lifetime | `App.py` → `PERMANENT_SESSION_LIFETIME=timedelta(hours=12)` | Changing it changes how long a login lasts. |
| Login rate limit | `App.py` → `_THROTTLE_RULES` | Login 5 failures / 5 min; reset 5 / 15 min (in-process memory). |
| Avatar size / byte cap | `App.py` → `AVATAR_SIZE=256`, `AVATAR_MAX_BYTES=10 MB`, `AVATAR_MAX_PIXELS` | Three places must agree: constants, both `profile-hint` texts, and the 413 flash. |
| Upload ceiling | `App.py` → `MAX_CONTENT_LENGTH=16 MB` | Whole request body, includes Excel import. |
| Skeleton duration | `Loginpage.html` → the `1200` ms timer | Login-only, armed by `?welcome=1`. |
| Chart colours | `dashboard_charts.js` → `themePalette()` | Rebuilt on `cpsc:themechange`. |
| Chart shape (angular vs smooth) | `dashboard_charts.js` → `tension: 0` | Do not raise without asking; the owner chose straight segments. |
| KPI card icons/tones | `core/report_specs.py` (`build_summary`) and the route's KPI builder | Icons come from `kpi-icons.js`. |
| Nav labels/order | every app template's `.sidebar` block | All copies must stay in step — there is no Audit Log page (removed 2026-12-08). |
| Table columns | `.py` spec/query + the template `<thead>` + `<tbody>` | Reports: edit `report_specs.py` only (screen + print + tests all read it). |
| Toast wording | the route's `flash(...)` calls | Flash text is emoji-free by design. |
| Print layout | `Templates/*_print.html` + `@media print` rules | Print sheets load no sprite JS. |
| Reports date window default | `core/report_specs.py` → `DEFAULT_RANGE = "this_year"` | Named ranges span their full calendar extent. |
| Excel import template | `crud_pr_import.build_pr_template_bytes()` | Reference workbook: `PR_Import_Template.xlsx` in the project root. |

### File → responsibility (quick reference)

| File | Owns |
|---|---|
| `App.py` | All routes, session/role checks, template selection, flash messages, security hooks, dashboard aggregation. |
| `core/db.py` | One pooled MySQL connection factory; resolves `DB_*` env → `instance/db_config.json` → XAMPP defaults. |
| `core/pagination.py` | `paginate(rows, page, per_page)` → `(page_rows, pager)`. Never touches the SQL. |
| `core/report_specs.py` | Columns, totals, summary cards, filters, range resolver, hub cards. |
| `core/report_csv.py` | CSV bytes with BOM + CRLF, number/date formatting, formula-injection guard. |
| `crud_pr.py` | PR numbering, duplicates, status transitions, PO status. |
| `crud_delivery.py` | IAR creation/approval from a DR only, stock-in, moving-average valuation, acceptance-based partials. |
| `crud_delivery_receipt.py` | DR numbering, room (`ordered − accepted − awaiting`), read-time refused/accepted/status, Pending-only edit and guarded delete/cancel. |
| `crud_inventory.py` | Inventory summary + item rows + categories. |
| `crud_withdrawal.py` | RIS creation/approval, stock-out, snapshot valuation. |
| `crud_returns.py` | Return creation/approval. Direct slips are Equipment-only and always Pending: Serviceable approval leaves stock alone, Unserviceable approval deducts the quantity (`Return-WriteOff`). Legacy RIS-linked slips keep their restock. |
| `crud_products.py` | Catalog CRUD, picker lists, distinct-value suggestions, delete guards. |
| `crud_users.py` | Register/login, approvals, profiles, avatars, password hashing/migration. |
| `crud_settings.py` | Settings table + defaults + read-time threshold helpers. |
| `crud_notifications.py` | Bell counts + TTL cache. |
| `crud_reports.py` | Report rows, stock-movement ledger, dossier lookup, comparison, PR fulfilment. |
| `crud_audit.py` | Append-only `audit_log`. The write side is live (it feeds the Users profile History); the old page/modal readers are gone. |
| `crud_pr_import.py` | Excel parsing, validation, preview/confirm token. |
| `dashboard_charts.js` | Every Chart.js instance + theme repaint + pinned y-axis rail. |
| `pr_logic.js` / `delivery_logic.js` | PR and IAR modals, row validation, details fetch. |
| `ui_helpers.js` | `showToast`, `notifyErr`, datalist memory, `cpscOpenFromUrl`. |
| `filter-panel.js` | Binds both filter patterns (legacy list pages and dashboard cards) + the bell. |
| `table_sticky_scroll.js` | Sticky header + mirrored horizontal pan. |
| `theme.js` | The only writer of `localStorage["cpsc.theme"]`; fires `cpsc:themechange`. |

---

## 7. How the Comments in the Code Are Written

While studying you will see three kinds of comment:

```python
# ── SECTION BANNER ──────────────────────────────────────────────
# Groups a related block so you can jump to it with Ctrl+F.

# CHANGE HERE: explain what the value controls and what happens if you
# edit it, plus every other place that must stay in sync.
SOME_SETTING = 50
```

```javascript
// CHANGE HERE: same idea in JavaScript.
```

```jinja
{# CHANGE HERE: same idea in a template. Jinja comments never reach the browser. #}
```

Rules the comments follow:

- They explain **why**, not just what, and name the **effect** of changing a
  value.
- They never repeat the exact strings that automated tests count (for example
  the dark-mode stylesheet link, the theme controller script, or hex colours
  pinned by tests), so the full test suite stays green.
- They are insertion-only: no code, SQL, bindings, `id`, `name`, `action` or
  `url_for` endpoint was renamed or moved.

Where to look for them:

- **Every page template starts with a header block** naming the file, the
  route that renders it, what the page does, the page order (KPI row →
  toolbar → table → modals), the CSS/JS it loads, its CHANGE HERE knobs and
  its WATCH OUT traps. Read that block first; it is the fastest way in.
- **The twelve core-flow templates** (PR, IAR, Withdraw, Return, Inventory,
  both dashboards, both roles) also carry `{# ---- SECTION ---- #}` markers
  before the page header, body, toolbar, table, modals and analytics, so you
  can Ctrl+F for a section instead of scrolling.
- **Every stylesheet opens with a `STUDY NOTES` block**: what the sheet is
  for, which templates link it, what changes if you edit it, and the gotchas
  (for example, the wrapper that must stay `overflow-x: clip`).
- **Python and JavaScript files** start with a FILE MAP listing each function
  and what calls it, followed by CHANGE HERE markers on the values you are
  most likely to tune.

---

## 8. Glossary

| Term | Plain meaning |
|---|---|
| **Route** | A Python function attached to a URL (`@app.route("/pr")`). |
| **Endpoint** | The internal name of a route, used by `url_for("pr_management")`. |
| **Render** | Fill a Jinja template with data and return HTML. |
| **Redirect** | Send the browser to another URL (`302`), usually after a form submit. |
| **Flash** | A one-time message stored in the session, shown as a toast after the redirect. |
| **CRUD** | Create, Read, Update, Delete. |
| **Data layer** | The `crud_*.py` modules; the only place SQL should live. |
| **Migration** | A small script that adds a column/table/index to an existing database. |
| **Verifier** | A read-only check script under `tools/xampp/` that exercises the live app and prints pass/fail (for example `CHECK_SYSTEM.py`). |
| **Golden path** | The normal successful user journey (login → create → approve → receive). |
| **RBAC** | Role-Based Access Control: Admin vs Staff permissions. |
| **Dual approval** | PR needs director approval (`status`) AND procurement approval (`po_status`) before an IAR can be created. |
| **Moving weighted average** | Stock valuation: blend old stock×old price with new qty×new cost on every approved IAR. |
| **Atomic / transaction** | A group of SQL writes that either all succeed or all roll back. |

---

## 9. Find Code From the Screen (without guessing)

1. **Read the URL.** `/admin/withdraw` → search `App.py` for
   `@app.route("/admin/withdraw")` → you land on `admin_withdraw_dashboard`.
2. **Read the template name** in `render_template(...)` / `safe_render_template(...)`.
3. **Right-click → Inspect** in the browser:
   - `id="..."` and `data-*` attributes are the hooks JS uses. Search that id
     across `static/js/`.
   - A form's `action="..."` shows which route receives the submit.
4. **Find the CSS class** in the page's stylesheet. Shared classes
   (`.metric-card`, `.table-card`, `.modal-box`) live in the page sheet first,
   then `modals.css` / `glass-theme.css` / `dark-theme.css` can override them.
5. **Find the SQL** by searching the `crud_*.py` module for the table name
   (`purchase_requests`, `iar`, `items`, `stock_movements`, …).

Useful search strings:

```text
@app.route("/withdraw          → withdraw routes
def create_withdrawal_action   → withdraw write path
class="metric-card"            → KPI cards
id="theme-toggle"              → dark-mode switch
localStorage.getItem('cpsc.theme') → pre-paint theme bootstrap
data-table-scroll              → sticky table wrapper
```

---

## 10. Safety Rules Before You Edit

1. **Never rename** `name=`, `id=`, `form action=`, `url_for(...)` endpoints, or
   Jinja `{{ }}` variables to "make them prettier". JS and routes depend on them.
2. **Restart the server** after Python/HTML edits.
3. **Keep templates CRLF** if you edit them with a script; use VS Code or the
   editor tool, not PowerShell `Get-Content`/`Set-Content` (it corrupts `₱`, `—`).
4. **Do not delete records** to fix a display problem.
5. **Do not commit** unless explicitly asked.
6. After any change, run:

```bash
python -m py_compile App.py
node --check static/js/<changed>.js
```

Then restart the app and click through the screen you changed.

---

## 11. Verification Commands for the Check

```bash
# Compile what you touched
python -m py_compile App.py

# Database health (read-only; run any time)
python tools\xampp\CHECK_SYSTEM.py

# Start the app, log in, and click through every screen you changed
python scripts\start_local.py
```

When you present the system, a strong 5-minute route is:

`/login` → `/pr` (create a mixed-fund PR) → approve as director → approve as
procurement → `/delivery` (Deliveries tab: record a DR → Accept → approve the
IAR; stock rises) → `/inventory` (ledger, click a PRD code for its history) →
`/withdraw` → `/returns` → `/reports` (register + print + CSV) →
`/admin/users` (open a USR code: profile + history) → `/admin/settings`
(toggle dark mode and show that `/login` follows it).
