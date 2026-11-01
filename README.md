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

## Core Modules & Architecture

### 1. Role-Based Access Control (Admin vs Staff)
- **Admin:** Dashboard metrics, user approval (`Approved_By`), full Product Add/Delete (no edit UI — catalog edits flow through Pending PRs), Approve/Reject PRs at both gates, approve IARs/Withdrawals/Returns, full inventory oversight.
- **Staff:** Create PRs, edit Pending PRs, receive IARs, view inventory, request withdrawals/returns, add products. **Delete strictly Admin-only**; modifying an Approved record is blocked everywhere (Approved PRs/IARs are immutable history).
- **Session Management:** `session['user_id','username','full_name','role']` set on `login_user()` (BINARY case-sensitive + `Approved_By` check), validated on every protected route. Registration requires Admin approval; password reset verifies username + contact number (`09\d{9}`).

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
- **Live Ledger:** `products.current_stock` is the source of truth, plus the `items` ledger per IAR batch. `crud_inventory.py` provides `get_inventory_summary()` (unique count, asset value `sum(current_stock*price)`, low/out counts via `reorder_level`) and `get_inventory_items()` with category/stock filters.
- **Movement Tracking:** Every stock change logs to `stock_movements` (`IAR`/`Withdrawal`/`Return`, `quantity_change`, `balance_after`, `user_id`) for audit.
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
- **Admin-only page** (`/admin/settings`, h1 **System and Profile Settings**) — two cards side by side, each owning its own `<form>` and its own hide-until-dirty save bar:
  - **User Profile (left)** — avatar (88px) with Change Photo / Remove, name + role read-out, editable first name / middle initial / last name / username / contact number, a **read-only** User Type box, and a Change Password button. Role can never be edited by the user.
  - **System Settings (right)** — Global Default + per-category Consumables/Tools/Equipment reorder thresholds, stored in the key-value `admin_settings` table. Thresholds are **read-time only**: `get_reorder_thresholds()` / `effective_reorder_for()` (category overrides global, unknown falls back to global) drive Inventory statuses, dashboard Low KPIs, bell counts, and picker snapshots — `products.reorder_level` is never rewritten.
- **Three separate endpoints, on purpose.** `/admin/settings` writes settings only, `/admin/settings/profile` writes the text fields, `/admin/settings/profile/photo` handles the image. Saving the text form can never re-upload a file the user did not touch, and the photo form can never rewrite a profile field.
- **Settings writes are allowlisted** (`_SETTINGS_WRITABLE_KEYS`: the four thresholds + `auto_approve_unserviceable`). The handler used to persist *every* posted key, which would have turned any stray input on the page into a permanent setting.
- **Role freeze is structural, not cosmetic.** `update_own_profile()`'s `UPDATE` has no `Role` column and the route never reads `role` from the request, so a crafted `role=Staff` (or `role=Admin` from a staff account) changes nothing.
- **Avatars** are stored as a *filename* in `users.profile_picture` (added by the idempotent `ensure_user_profile_columns()`), with the file itself in `static/uploads/avatars/` (gitignored). Every upload is re-encoded by Pillow to a 256×256 centre-cropped JPEG with a UUID name, so a renamed script or an oversized image can never land on disk; 2 MB per image, 16 MB per request (`MAX_CONTENT_LENGTH` + a friendly 413 handler). Replacing or removing a photo deletes the previous file.
- **The header photo is session-driven.** Login and every avatar save write the stored name into `session["avatar"]`; the `_inject_notif` context processor turns it into `avatar_url` on every render, so all 18 app sheets show the photo with no per-route wiring and no extra query. An empty value falls back to the initials circle.
- **Change Password is a warning, not a form.** It opens a body-level modal explaining that the session ends; Okay posts to `/settings/change-password`, which clears the session and lands on `/forgot_password`, where username + contact are verified before the reset.
- **Backend:** `crud_settings.py` — `ensure_settings_table()`, `init_default_settings()` (runs at startup), `get_all_settings()`, `get_setting(key)`, `save_settings(settings_dict)`, `get_reorder_thresholds()`, `effective_reorder_for(category)`. `crud_users.py` — `ensure_user_profile_columns()`, `get_user_profile()`, `update_own_profile()`, `set_profile_picture()`.
- **Accessible from** all admin dashboard sidebars via a Settings button above Log Out. `_settings_home()` makes every settings redirect role-aware, so the staff equivalent (profile card only) is a presentation change rather than a backend one.
- **Live check:** `python Tables/VERIFY_Settings_Profile.py` (47 assertions — render, saves, role freeze, duplicate username, contact validation, upload accept/reject, file replacement cleanup, header propagation, settings allowlist, password flow). It snapshots and restores everything it touches.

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
    - App auto-creates `production_inventory_db` on first run via `db.py:get_db_connection()` (catches `1049` → `CREATE DATABASE`).
    - Manual alternative: `python Tables/Database_Tables.py`

5.  **Run Flask**
    ```bash
    python App.py
    # → * Running on http://127.0.0.1:5000  (debug off, use_reloader=False)
    ```
    Browser → `http://127.0.0.1:5000` → `/login` → Register (Staff) → Admin approves at `/admin/users`.
    Set `FLASK_DEBUG=1` only when you want tracebacks; the interactive debugger is off by default.

6.  **Stop**
    - `CTRL+C` in terminal, then Stop MySQL/Apache in XAMPP.

### B. Clean-Slate Reset (Fresh Demo Data)

**When to use:** Before a full end-to-end run or final defense, to start from zero transactions while keeping logins.

**Always use the script files — never hand-written SQL.** The one-off hand-SQL pass skipped the stock zeroing and left phantom quantities behind:

```bash
# Keep the catalog (users + products kept, stock zeroed, retained products deactivated)
python Tables/PR_Delivery_Inventory_Withdraw_Return_Record_Clean.py

# Full reset (also clears products)
python Tables/Database_Cleanup.py
```

**Demo data:** `python Tables/SEED_Dashboard_Demo_Data.py` plants 13 months of history for the analytics rows; `python Tables/UNSEED_Dashboard_Demo_Data.py` puts the database back. **Always UNSEED before the real demo or the defense** — the rollback only ever deletes rows created after the recorded watermark.

### C. Tests

```bash
python -m unittest discover -s tests -v
```

Standard library only (no pytest needed). The suite covers the dashboard's per-card filter resolver, its labels and the untouched-default badge — the 2026-10-30 "Last Year / All Time resolve to this year" regression in particular. It needs no database.

---

**Capstone Team — BSIT 3A, CPSC | Prototype 2 (2026) | Tip: Demo the variant flow (same name, changed size → new product), the PR duplicate block (droplet modal), an invoice-price override flowing into weighted-average valuation, and the double-click approval guard live.**

> **Status 2026-10-30 — analytics filter corrected.** The per-card Year box no longer defaults to the current year, so "Last Year" resolves to last year (it used to draw this year's data), "All Time" is no longer narrowed to one calendar year, and an untouched card reports no active filter. Multi-year windows label their buckets with the year (`Oct 2025`, never `Oct '25`), so a long All Time axis cannot repeat Jan–Dec. Also: the `/admin/users` script no longer dies on a removed element, the y-axis rail can no longer be wiped by a pre-layout draw, the Werkzeug debugger is opt-in (`FLASK_DEBUG=1`), and `python -m unittest discover -s tests -v` covers the resolver.

> **Status 2026-10-17 — three hardening passes, all confirmed.** (1) Sidebar stability: icon sprites resolve at parse time, only the incoming snapshot is painted, sidebar blur dropped. (2) Background flash: diagnosed by measuring a screen recording (not guessing) — the transition backdrop was 36 luma brighter than the real one, plus a photo fade-gate and a live blur on the full-screen fixed layer; all removed. (3) Nav consistency: the `OTHERS` heading sat one row too low, so Product rendered under INVENTORY on 16 of 18 sheets — the pilot arrangement is now canonical on all 18 including Staff, and the `@import` waterfall in `modals.css` is replaced by a direct `<link>`. Glass + regrouped nav remain live on all 16 sheets. Next: Task A follow-ups → reports hub → dark mode. How to run: XAMPP MySQL → `python App.py` → `:5000` → `/login` (admin / Staff / Cj, password `123`). 5-minute demo: Create mixed-fund PR → director approve → procurement approve → Receive IAR → approve & credit stock → Inventory → Withdraw.
