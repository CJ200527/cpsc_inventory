# AGENTS.md — Session-Proof Operating Guide (CPSC Inventory, Prototype 2)

> Read this file first in every fresh session. It encodes every rule, default,
> and hard-won lesson so context is never lost. Plan mode = read-only
> (no edits, no shell writes); build mode = edits allowed with verification.

> **START HERE (2026-11-13 — user-status flow + confirmation dialogs).** Owner
> request: approving or rejecting a sign-up now confirms first in a dialog, and
> the status model lost its double duty.
> - **The bell is UNCHANGED and deliberate.** It is a **pending-work total**,
>   not an unread counter (`crud_notifications._compute_counts()` sums the admin
>   approvals + PR director/procurement + IAR + withdraw + return + low-stock
>   queues). With seeded history it is effectively never zero — that is the
>   point, and the owner confirmed keeping it. Do not turn it into an
>   acknowledgeable badge without a new decision.
> - **`Approved_By` gained `3 = Deactivated`** (tinyint(1), no DDL). One action
>   per intent: Pending → Approve or Reject · Active → Deactivate · Rejected →
>   Approve · Deactivated → Activate. **Only Approve/Activate asks for the
>   admin password**; Reject and Deactivate are confirmation-only. The full
>   contract is in §3 "User account status = one action per intent".
> - **New:** `/admin/users/deactivate/<id>`, the 5th KPI card (Deactivated,
>   slate), the `Deactivated` filter bucket, the Status column, and two
>   body-level dialogs in `user_management.html` (`#user-status-modal` +
>   `#user-status-password-modal`) driven by `user_logic.js` (`?v=2`; the page
>   sheet is also `?v=2`). Data layer: `approve_user` / `reject_user` /
>   `deactivate_user` / `get_user_status` on one guarded helper.
> - **`dark-theme.css` moved to `?v=14`** (two new slate overrides:
>   `badge-deactivated`, `metric-badge.badge-slate`), and the new
>   `tests/test_user_status.py` (33) pins the codes, the transitions, the
>   routes, the page chrome and the two dark rules.
> - **Verified 2026-11-13:** `python -m unittest discover -s tests` → **295
>   tests OK**; a live walk through the Flask test client against MySQL ran
>   **44 checks, 0 failed** on two throwaway accounts (approve with no / wrong /
>   correct password, login blocked while pending and deactivated, deactivate →
>   activate, reject from pending, reject refused from Active/Deactivated with
>   the "use Deactivate / Activate instead" hint, replayed approve is a no-op,
>   self-deactivate refused, a Staff POST changes nothing, rows and KPI read
>   out correctly), both accounts deleted afterwards (9 users before and
>   after). Headless Edge at 1440px: 5 KPI columns, no page overflow, the
>   confirm box 520px dead-centre, `position: fixed` at z 9999, the password
>   step opening from the confirm with focus in the password field and Cancel
>   returning to it, and both themes measured (`badge-slate` light
>   `rgb(238,242,245)` → dark `rgb(26,42,55)`). Screenshots were unavailable in
>   the in-app browser; the probe used computed styles and rects.
> - **The live Waitress instance must be restarted** to serve the new templates
>   (Jinja caches them); static assets already pick up `?v=2` / `?v=14`.

> **START HERE (2026-11-06 — dark mode SHIPPED, all app sheets + auth pages).**
> Owner decisions: the toggle lives on the Settings page (Admin and Staff), the
> backdrop is the same CPSC photo under a dark veil, sky blue `#53c5f1` stays
> the accent. Scope is **26 app sheets (14 Admin + 12 Staff) + the
> login/sign-up page + forgot-password**; the Staff rollout shipped on the
> same day, so both roles and the auth pages share one per-browser
> preference. Only the print sheets and the error pages stay light.
> - **One switch per settings sheet:** `/admin/settings` and
>   `/staff/settings` → Appearance → Dark Mode, a real `role="switch"` button.
>   On the Admin sheet it sits **outside both settings `<form>`s**; on the
>   Staff sheet it sits **outside `profile-form` and `profile-photo-form`** —
>   so flipping it never arms a dirty save bar on either page. There is no
>   server-side setting — dark mode is per browser.
> - **Preference = `localStorage["cpsc.theme"]` (`"dark"` | `"light"`).** A tiny
>   inline bootstrap **in `<head>` (before first paint)** on every app and auth
>   template sets `data-theme="dark"` on `<html>` only when the stored value is
>   dark, so a fresh browser paints light with the attribute absent and no
>   flash. `theme.js` writes a literal `"light"` when the switch is turned off;
>   that value is inert because every dark rule is scoped to
>   `html[data-theme="dark"]`. Never add a second reader of the key — the
>   bootstrap and `theme.js` are the pair, and `theme.js` is the only writer.
> - **`static/css/dark-theme.css` is the whole layer, linked LAST in `<head>` of
>   all 26 app sheets AND the two auth pages** (`Loginpage.html`,
>   `forgot_password.html`), every one at `?v=14`. Every top-level selector is
>   scoped to `html[data-theme="dark"]`, so the file is inert when the attribute
>   is absent. It redefines the glass tokens (`--glass-*`,
>   `--glass-bg-mid: #0b1a27`, `--glass-header`) and introduces a `--dk-*`
>   vocabulary (`--dk-text`, `--dk-strong`, `--dk-muted`, `--dk-faint`,
>   `--dk-surface`, `--dk-surface-2`, `--dk-border`, `--dk-border-soft`,
>   `--dk-hover`, `--dk-sky` `#53c5f1`, `--dk-sky-text`, `--dk-green`,
>   `--dk-amber`, `--dk-red`, plus the JS-state tokens `--dk-lock-bg`,
>   `--dk-chip-ok-*`, `--dk-chip-partial-*`, `--dk-icon-ok-*`,
>   `--dk-icon-bad-*`). The six print sheets and the error pages **never link
>   it** — print stays ink on white and the error pages stay light, so do not
>   add the link there.
> - **Freeze-safety is unchanged:** `body::before` stays a plain always-painted
>   image (no filter, no opacity gate, no `bg-ready` class); only the `body::after`
>   veil darkens. `--glass-bg-mid` must equal the **actually rendered** backdrop
>   because the browser paints it behind the view-transition snapshots.
> - **`static/js/theme.js` is the only controller** (all 26 app sheets + the two
>   auth pages, where it loads after `auth.js`). It owns apply/persist, both
>   toggles' `aria-checked` and label, cross-tab sync via the `storage` event,
>   and the `cpsc:themechange` CustomEvent. On module sheets it is loaded
>   **immediately before `table_sticky_scroll.js`**, so the sticky table script
>   stays literally last before `</body>`. Never add a second place that writes
>   `localStorage["cpsc.theme"]`.
> - **Auth pages are themed by a scoped `.auth-page` section.** `body` carries
>   `class="auth-page"`; the rules darken `body`, `.container`/`.card`,
>   `.input-wrapper`/`.input-box`/`.fx21-field > input`, labels, hints,
>   `.forgot-pass`, `.back-link`, `.pw-meter` and the two alert bars (including
>   a `-webkit-autofill` inset so autofilled fields do not flash yellow). The
>   focused label uses `--dk-sky-text`, mirroring the page sheet's navy
>   `:focus-within`. `.info-section` and `.btn-primary` are deliberately NOT
>   themed — the sky banner/button is the approved accent. The page's own
>   `login.css`/`forgot_password.css` are untouched, so light mode is
>   byte-identical.
> - **The login skeleton has a dark variant.** `#skeleton-overlay`
>   (`--glass-bg-mid`), `.skeleton-sidebar`, `.skeleton-header` and the
>   `.skeleton-block` shimmer gradient are themed; the markup's inline
>   `background: #cbd5e1` blocks are already remapped to `#24384a` by the
>   attribute rule. The skeleton is server-armed by `?welcome=1` and removed
>   after 1200 ms — measure it with a cloned overlay or a network-throttled load,
>   not by hoping to catch it.
> - **Creation dialogs hover with the dashboard tint.** The page sheets carry a
>   bare `tr:hover td { background:#f8fcff }` that painted a white slab over the
>   row (hiding dark text) inside every add-record modal. The dark layer pins
>   `--dk-hover` on `html[data-theme="dark"] .modal-box tbody tr:hover td`,
>   `.compare-modal-body tbody tr:hover td` and `.item-table tbody tr:hover td`
>   (plus `.candidate-row:hover`). It outranks the bare rule by specificity
>   (0,4,2 vs 0,1,2); do not "simplify" it to a class-only selector.
> - **JS-assigned state colours must use `var(--dk-…, <light hex>)`.** A JS
>   `style.backgroundColor = '#e9ecef'` serialises to `rgb(233, 236, 239)`, so
>   the `[style*="background:#e9ecef"]` remaps can never match it. `pr_logic.js`
>   (`?v=6`: locked quantity/category fields, approve/reject confirm icon) and
>   `delivery_logic.js` (`?v=5`: partial/complete chip) now consume the tokens
>   with the original hex as fallback — dark updates live and light mode stays
>   pixel-identical. The same pattern applies to any future JS colour.
> - **Staff-only chips are pinned by name.** The Staff dashboard renders
>   `.card-subtitle`, `.status-available`, `.status-out`, `.status-delivered`,
>   `.status-returned` and `.type-pill`, which the Admin sheets never emit. All
>   six have explicit dark overrides in the layer (the neutral pills reuse the
>   dark chip tint, the status chips reuse the green/sky/red groups). A probe
>   across both dashboards found these were the last light slabs — a new
>   Staff-only chip class must be added to the sheet or it ships light.
> - **Charts follow the theme.** `dashboard_charts.js` (`?v=6` on BOTH
>   dashboards) exposes `isDark()` / `themePalette()` and destroys + rebuilds
>   every Chart.js instance on `cpsc:themechange`, so ticks, gridlines, the
>   donut centre and its ring edge re-colour instead of staying dark-on-dark.
> - **Print is always ink on white.** `dark-theme.css` ends with an `@media
>   print` block forcing white paper, `#111` text and `color-scheme: light`, so
>   a dark session never yields a grey printout or black PDF.
> - **Specificity traps, all fixed — re-read before touching the layer.**
>   (1) A base rule scoped by an **ID** beats any `html[data-theme="dark"]`
>   class rule: `#view-modal-content .fulfill-pct` is (1,1,0), so the dark
>   override must repeat the ID. (2) The page sheets carry a bare
>   `td { color:#333 }` (`admin_pr.css:205`), which beats a dark rule that does
>   not set `color` — `.item-table td` and `.audit-table td` must set `color`
>   explicitly, not just borders. (3) `.filter-group` inside the already-dark
>   filter panel paints its own `#fbfdfe` slab, so it needs its own override.
>   **Modal interiors are invisible to a page-level contrast sweep** — the
>   `.form-section-card` variants, `.custom-dropdown-list`/`-item`,
>   `.footer-total-display`, `.delivery-row-total`, `.stock-*`, `.audit-*`
>   and `.sm-*` interiors are pinned by name in the sheet and in tests.
> - **Inline notifications/warnings are remapped literal-by-literal.** The
>   detail dialogs and module JS emit light notice bars with inline colours.
>   The remap block covers info (`#f8fcff`, `#e8f4fd`), warning (`#fff8e1`,
>   `#fff3cd`, `#fffaf0`, `#fffaf2`, `#fff4e5`), success (`#e8f5e9`,
>   `#d4edda`) and danger (`#fdecea`, `#fdf2f2`, `#fdf6f6`, `#f8d7da`), and
>   each group sets background + border + `color !important`. White inline
>   surfaces (the Serviceable/Unserviceable selects) and `#ccc` input borders
>   are remapped too. **`#fdf6f6` (rejected PR) and `#fffaf0` (no IAR yet)
>   were the 2026-11-06 misses** — a new inline notice colour must be added
>   here or it ships as a light slab. The test
>   `test_every_literal_found_in_templates_and_js_is_remapped` pins the
>   literals currently in use.
> - **Guard:** `tests/test_dark_mode.py` (44 tests) asserts the wiring on all 26
>   app sheets (stylesheet last, bootstrap in `<head>`, controller placement,
>   controller before `table_sticky_scroll.js`, CRLF), the exclusions (print
>   sheets and error pages never reference it; auth pages DO), the toggle
>   markup on both Settings sheets and its position outside every form, that
>   every top-level selector is scoped, the freeze-safety rules, the chart
>   palette on both dashboards, the auth surfaces, the skeleton variant, the
>   dialog-hover rules, the Staff-only chips, the JS `var()` tokens + script
>   cache-busts, the modal-interior overrides and a single `?v=14` across all
>   28 templates that load the layer.
> - **Verified 2026-11-06:** `python -m unittest discover -s tests` → **260
>   tests OK**; `VERIFY_Reports` 164/164, `VERIFY_Inventory_Movements` 57/57,
>   `VERIFY_Settings_Profile` 52/52 (DB row + avatar bytes restored). Live:
>   dark persists across reload (`data-theme="dark"`, `aria-checked=true`),
>   toggling back sets `localStorage="light"` and the layer goes inert, and
>   neither settings save bar moves. Both roles share one preference: a dark
>   Staff session opens `/login`, `/forgot_password` and the Admin sheets dark,
>   and vice versa. The full Staff surface was probed for light slabs —
>   dashboard, PR/IAR/Withdraw/Return lists plus their creation and detail
>   modals, inventory plus the stock-movements modal, products, Staff settings,
>   the reports hub/registers/filter panel/audit modal/dossier/comparative and
>   the login skeleton — and returned 0 unintended light surfaces; the login
>   and forgot-password pages resolved dark (card `#12222f`, inputs `#0f2030`,
>   muted labels `#9fb4c4`, focus label `#7fd3f5`, sky banner/button still
>   `#53c5f1`) with `dark-theme.css?v=12` last; the skeleton probe resolved
>   overlay `#0b1a27`, dark glass sidebar/header and the dark shimmer gradient;
>   the creation modals contained no non-accent light surfaces, and the CSSOM
>   confirmed the dark dialog hover rule wins.

> **START HERE (2026-11-03 feature pass — fulfilment, audit viewer, CSV,
> activity filter).** Everything the owner approved on 2026-11-02 is shipped.
> - **Per-PR fulfilment is always on for fully approved PRs.** The View modal
>   renders the Requested/Delivered/Outstanding/% table whenever
>   `status = Approved` AND `po_status = Approved`, even at zero delivered
>   (amber "No IAR received yet" note + every line outstanding), so a stalled
>   PR is visible. Rejected PRs get a closed-history note; anything not fully
>   approved keeps the quiet "will appear once fully approved" note. Logic is
>   in `openViewModal` in `static/js/pr_logic.js` (`?v=5`); no backend change.
> - **Audit Log viewer is live at `/admin/audit`** (`admin_audit_log`), and is
>   now a dedicated **Audit Log** entry in the Admin sidebar on all 14 Admin
>   sheets (active only on the audit page itself). It is also the target of the
>   per-module modal footer's "Open full audit log" link (Admin only). The
>   Users-page toolbar trigger was **removed on 2026-11-03** at the owner's
>   request — `/admin/users` has no audit modal any more. Read-only: it filters
>   and pages the append-only `audit_log`, never writes. Filters are an
>   allowlist —
>   `period` ∈ `all·today·7d·30d`, `category` ∈ `all·auth·data`; unknown values
>   degrade to `all`. `crud_audit.get_audit_rows()` / `get_audit_summary()` add
>   friendly `action_label`/`entity_label` values and never raise. The page
>   uses the standard KPI strip, sticky table and a body-level detail modal
>   (`audit_logic.js`). Tests: `tests/test_audit_viewer.py` (15).
> - **CSV export on all six registers** — `GET /reports/<kind>/export`
>   (`reports_register_export`), built from the SAME `_report_context(kind,
>   paginate_rows=False)` as the screen and print sheet, so exports are the
>   full filtered set, never the visible page. `core/report_csv.py` writes UTF-8
>   BOM + CRLF, formats money/int/qty/date/status, and guards formula
>   injection in TEXT cells only (`= + - @ TAB CR` → leading apostrophe;
>   numbers stay numeric). The button (`#i-download`) sits before Print on
>   both register templates. Each download records
>   `reports.export.csv` explicitly because exports are GETs. Tests:
>   `tests/test_report_csv.py` (18).
> - **Recent Activity on the admin dashboard has its own filter** —
>   `act_period` (`today` default · `7d` · `30d` · `all`) and `act_type`
>   (`all` · `pr` · `iar` · `withdraw` · `return`). The route builds the UNION
>   from an allowlisted branch table (`_ADMIN_ACT_BRANCHES`) with a static
>   date predicate per period, so no request value reaches SQL. The card pill
>   names the active window/type and the empty state explains a filtered miss.
>   Its funnel is a THIRD script-placed panel (`activity_filter_panel`), and
>   all three panels carry each other's values as hidden fields. Jinja permits
>   only ONE `**` expansion per call, so the route passes pre-merged
>   `pr_clear_params` / `wd_clear_params` / `act_clear_params` for the Clear
>   links — never reintroduce two `**`s in one `url_for`.
> - **Product save flashes use the system wording:** `Product '…' saved.` /
>   `Product PRD-… saved.` (`App.py`, add and edit routes). No exclamation
>   marks, matching `User USR-… saved.`
> - **Verified 2026-11-03:** `python -m unittest discover -s tests` → **205
>   tests OK** (182 + 23 module-audit); `VERIFY_Reports` 164/164,
>   `VERIFY_Inventory_Movements` 57/57, `VERIFY_Settings_Profile` 52/52
>   against the running app. Live-checked:
>   `/admin/audit` (85 events, KPI strip, detail modal), all six CSV downloads
>   (BOM, filename, rows) for Admin and Staff, every activity-filter state
>   (default today, 7d, 30d, all, per type, bogus → defaults, filtered empty
>   state), and the per-module audit modal on both roles (see the block below).
> - **Dark mode was the last item and shipped on 2026-11-06** (all 26 app
>   sheets + login/sign-up/forgot-password; the Staff rollout followed the
>   Admin pass the same day; see the top START HERE block).

> **START HERE (2026-11-03, per-module audit modal).** The audit trail is now
> readable **inside every working module**, for BOTH roles, without leaving
> the page. Owner decisions: "all the working module pages" (dashboards/chart
> pages excluded), and Staff see "the same rows as admin without the IP and
> sign-in/password events". The earlier idea of persisting an open modal across
> navigation was **retracted** and must not be built — the modal is opened and
> closed in place.
> - **One engine, one endpoint.** `crud_audit.AUDIT_AREAS` maps each module to
>   its audit rows by `path` (`path = X OR path LIKE 'X/%'` — a bare prefix
>   LIKE would let `/pr` capture `/products`). `GET /audit/events?area=&period=`
>   (`audit_events_fragment`) returns JSON `{ok, html, count, shown, label,
>   period, limit}`; anonymous → **401 JSON**, unknown area → **400**, unknown
>   period → `all`. The body HTML comes from `_module_audit_rows.html`; the
>   modal shell is `_module_audit_modal.html`.
> - **Areas:** `pr` (`/pr`, `/admin/pr`, `/po`, `/admin/po`, `/reports/pr`) ·
>   `iar` (`/delivery`, `/reports/iar`) · `withdraw` · `return` · `inventory`
>   (`/inventory`, `/reports/inventory`, `/reports/stock-movement`, PLUS the
>   four stock-moving approvals `approve_delivery_action` /
>   `complete_delivery_action` / `approve_withdrawal_action` /
>   `approve_return_action`, because no write route lives under `/inventory`) ·
>   `product`. **`users` is deliberately not an area (2026-11-03):** the Users
>   page has no audit trigger, its trail is read on the full log, and the
>   fragment answers `area=users` with **400** so Staff cannot read
>   admin user-management events by crafting the URL. The two register
>   templates pass `audit_area` from
>   `_report_context`, so a register reads the same trail as the working page
>   it summarises; `stock-movement` belongs to Inventory.
> - **Role rules are enforced in the data layer.** `get_audit_rows(...,
>   hide_auth=True)` adds `action NOT LIKE 'auth.%'`, and the endpoint never
>   selects/renders `ip` for a non-Admin. Both roles see the same module rows.
>   The staff sheet has no "Open full audit log" link; Admin does (footer).
> - **The modal shows the newest 50** (`_MODULE_AUDIT_LIMIT`) and reports the
>   true total via `get_audit_count()`, with "Showing the latest 50 of N.".
>   Period is re-selectable (All time default · Today · Last 7/30 days) and
>   refetches. It refetches on every open; nothing is cached or persisted.
> - **Chrome is self-contained** (`static/css/module_audit.css`,
>   `static/js/module_audit.js`, CSS `?v=4`): body-level fixed overlay at
>   z-index 9999 shown by `.open`, `.audit-modal-body` is the scrollport and
>   `.audit-table thead th` is `position: sticky; top: 0` inside it. Close =
>   footer button, Escape or backdrop. Server error text is written with
>   `textContent`; only the pre-escaped Jinja fragment uses `innerHTML`.
> - **The table is fixed-layout with a colgroup.** The module page sheets carry
>   a bare `td { white-space: nowrap }` rule, so `_module_audit_rows.html` sets
>   `white-space: normal` + `overflow-wrap: anywhere` on `.audit-table td` and
>   gives each column a percentage `<col>`. Without that reset the long Detail
>   string painted straight across the IP column (the 2026-11-03 "cramped"
>   report). Keep the fixed layout; an auto-layout table lets content re-widen
>   the columns and the overlap returns.
> - **Wiring (14 templates):** the 12 module pages (Admin `/pr`, `/delivery`,
>   `/admin/withdraw`, `/admin/returns`, `/admin/inventory`, `/admin/products`;
>   Staff PR, IAR, Withdraw, Return, Inventory, Products) and both report
>   registers. The button is `.btn-action.btn-audit` (`#i-clock`) at the start
>   of `.filter-controls`. The include + `module_audit.js` sit **before**
>   `table_sticky_scroll.js`, which the sticky-table contract keeps last.
>   `/admin/users` is the deliberate exception — no trigger, no include.
>   Tests: `tests/test_module_audit.py` (23).

> **START HERE (2026-11-02 security & deployment hardening).** C1–C3 + H2–H5
> from the deployability review are shipped. H1 (self-service Admin
> registration) is deliberately NOT changed — the owner wants it, and the
> admin-approval gate is the control.
> - **Session secret lives in `instance/secret_key`, not in `App.py`.**
>   `_load_secret_key()` prefers `FLASK_SECRET_KEY`, else reads/creates the
>   file (48-byte `token_urlsafe`, `0600`), else falls back to an ephemeral key
>   with a console warning. `instance/` is gitignored. **Deleting the file
>   logs everyone out** — that is the rotation procedure, and it is safe
>   because sessions are the only thing it protects. Cookies are now
>   `HttpOnly`, `SameSite=Lax`, 12-hour lifetime; `SESSION_COOKIE_SECURE=1` is
>   opt-in and MUST only be set behind HTTPS (otherwise login appears to work
>   but the cookie is dropped).
> - **Passwords are hashed (scrypt via `generate_password_hash`).** The column
>   was widened to `VARCHAR(255)` by `ensure_password_column_capacity()` and
>   every legacy plaintext row is upgraded by `migrate_plaintext_passwords()`
>   on startup (idempotent). `_password_matches()` still accepts a plaintext
>   row and re-hashes it on the next successful login, but **never re-introduce
>   plaintext for new writes**. Demo logins are unchanged: admin / Staff / Cj,
>   password `123`. `login_user()` now selects by `BINARY username` and checks
>   the password **before** the approval flag, so the two failure modes are
>   distinguishable in code (and the message shown is still generic).
> - **CSRF is enforced by a same-origin Origin/Referer guard**
>   (`before_request`, POST/PUT/PATCH/DELETE). Requests carrying NEITHER header
>   are allowed on purpose: that is what the stdlib verifiers and curl send, and
>   blocking them would break the whole test suite without adding browser
>   protection. Every `redirect(request.referrer or …)` is now `_back(...)`,
>   which only follows a same-origin URL (open-redirect fix).
> - **Rate limiting is in-process** (`_THROTTLE_RULES`): login 5 failures per
>   5 minutes → 5-minute lockout; password reset 5 failures per 15 minutes.
>   Keys are `scope + client IP`, state is a thread-safe dict with
>   `time.monotonic()`. A successful login resets the counter. **Restarting the
>   process clears state**, and multiple *processes* would not share it
>   (Waitress threads do). `X-Forwarded-For` is deliberately not trusted.
> - **List pages and registers are paginated on the SCREEN only**
>   (`core/pagination.py`, `Templates/_pager.html`, 25/50/100/All, default 50).
>   Queries still return the full filtered set, so KPI cards, totals, badge
>   counts and every print sheet stay exact — **never push `LIMIT` into the
>   query or the dashboard numbers and paper will disagree**. `per_page=0`
>   means All. Pager links rebuild `request.path` + all current args, so
>   filters survive paging. Any new list route must unpack `(rows, pager)` and
>   pass `pager=pager`; the badge pattern is
>   `{% if pager and pager.total %}{{ pager.total }}{% endif %}`. Registers use
>   `total_rows` for the "N records" pill because `rows` is the page.
> - **Production run = `python scripts\run_production.py`** (Waitress, `HOST`/`PORT`/
>   `WAITRESS_THREADS`, default `127.0.0.1:5000`, `Server: CPSC Inventory`).
>   `python App.py` stays for the local demo and never enables the debugger
>   unless `FLASK_DEBUG=1`. Waitress is in `requirements.txt` (along with
>   Pillow, which the avatar pipeline always needed).
> - **The app now connects as `cpsc_app`, not root.** `core/db.py` resolves
>   `DB_*` env vars → `instance/db_config.json` → XAMPP defaults. The file is
>   written by `python maintenance/SETUP_APP_DB_USER.py` (random password, grants
>   `SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES` on the
>   one database, no DROP/GRANT/FILE/SUPER). `--revert` removes the file and
>   drops the user. Maintenance scripts (`Database_Cleanup.py`,
>   `Database_Tables.py`, the clean/seed scripts) still connect as root — that
>   is intentional. **`core/db.py` reads the file at import, so restart after
>   provisioning or reverting.**
> - **`mysql.db` (the grant table) was found crashed on 2026-11-02** —
>   MariaDB renamed the bad data file to `db.MAD-261102225106.BAK` and rebuilt
>   the table during the failed `GRANT`; `CHECK TABLE` then reported OK and
>   the three existing db-level rows survived. Backups of the old and new
>   files sit in `%TEMP%\opencode\mysql_db_backup_20261102\`. If a GRANT ever
>   fails with errno 1034 again, check that table first and back it up before
>   repairing — do not hand-edit `mysql.*`.
> - **Header chrome is shared by contract, not by copy (2026-11-02).** Two
>   pieces broke on the Settings sheets because those two files were written
>   last and missed wiring the other 23 already had:
>   (1) the bell — `/admin/settings` and `/staff/settings` rendered the
>   `.notif-bell`/`.notif-panel` markup but never loaded `filter-panel.js`, so
>   the panel could not open. **Every sheet that renders a bell must load
>   `js/filter-panel.js`** (it owns `toggleNotif` / `bindNotifs`); there are no
>   exceptions and `tests/test_header_nav.py` now fails if one appears.
>   (2) the avatar — the header `.user-avatar` is now wrapped in
>   `<a class="user-avatar-link">` on **all 25 app sheets** (Admin → 
>   `admin_settings`, Staff → `staff_settings`), with the link carrying
>   `display:inline-flex`, `border-radius:50%` and `flex:0 0 auto` inline so
>   the 40px circle and the header geometry are unchanged. The inner `<div>`
>   is untouched, so `object-fit: cover` and the initials fallback still work.
>   Keep exactly ONE link per sheet — the test asserts the count, because a
>   second one would nest the avatar.
> - **Verified 2026-11-02:** unit suite 104 tests OK (87 + 11 pagination
>   contract + 2 custom-range toggle + 4 header-chrome tests);
>   `VERIFY_Reports` 164/164, `VERIFY_Inventory_Movements` 57/57,
>   `VERIFY_Settings_Profile` 52/52 — the
>   last two run against the app while it connected as `cpsc_app`, so the
>   limited grants cover every write path. Waitress re-checked with an admin
>   and a staff login (`Server: CPSC Inventory`). Bell + avatar were measured
>   in headless Edge on both settings sheets (panel opens with 7 admin / 6
>   staff rows, `aria-expanded=true`, closes on outside click; link and avatar
>   both 40×40 with `cursor:pointer`).

> **START HERE (2026-11-02 medium hardening pass).** **M1–M8 + M10 shipped;
> M9 is deliberately NOT implemented** (owner decision: the 6-character minimum
> and reset-without-OTP stay as they are). H1 is still deliberately untouched.
> - **M1 — status transitions are guarded in the data layer, not the view.**
>   `set_pr_status()` only accepts `Approved`/`Rejected` and its UPDATE carries
>   `AND status = 'Pending'`, so a replayed `POST /admin/pr/reject/<id>` on an
>   already-approved PR returns 302 but changes nothing and rolls back.
>   `set_po_status()` is intentionally still reversible between Approved and
>   Rejected (Admin correction), and it too requires `status='Approved'`.
>   **Any new status writer must follow this shape** — validate the target,
>   put the current state in the WHERE, treat `rowcount == 0` as a refusal.
> - **M2/M3 — indexes live in `maintenance/ADD_PERFORMANCE_INDEXES.py`, not in a
>   hand-written ALTER.** It connects as the app user, reads
>   `information_schema.STATISTICS`, skips anything already covered (by name
>   or by a matching leading column), and adds **8 indexes** including
>   `uq_users_username` (UNIQUE). It **refuses the unique index and changes
>   nothing** if duplicate usernames exist — print-and-stop, never a partial
>   migration. `Contact_Number` is left NON-unique on purpose (households share
>   numbers). Re-running is a no-op, so it is safe in setup docs.
> - **M4 — one connection pool + a bell-count cache.**
>   `db.get_db_connection()` returns a pooled connection
>   (`MySQLConnectionPool`, `pool_reset_session=True`, `DB_POOL_SIZE` default
>   10) and falls back to a plain connection on `PoolError`; `conn.close()`
>   still means "return to pool", so **no caller changed**. `DB_POOL_DISABLED=1`
>   forces the old direct path. `get_notification_counts(role)` is a TTL cache
>   (`NOTIF_CACHE_SECONDS`, default 10, `0` disables) over `_compute_counts`;
>   DB failures return `None` and are **never cached** (a blip cannot stick),
>   and callers get deep copies so they cannot mutate the cache. Every
>   state-changing request clears it in the audit hook below.
> - **M5 — rotating logs + an append-only audit trail.**
>   `logging_setup.configure_logging()` is idempotent and puts **two** handlers
>   on the ROOT logger: a `StreamHandler` to stderr and the rotating
>   `logs/app.log` (2 MB × 5, `LOG_LEVEL`). Flask sees the level handler on root
>   and skips its own duplicate stderr handler; records print once and land in
>   the file once. **The console handler is load-bearing:** Werkzeug's `_log()`
>   adds its own stderr handler only when no ancestor has a level handler, so a
>   file-only root setup silenced the `* Running on http://127.0.0.1:5000`
>   banner (fixed 2026-11-02 — that was the "no localhost anymore" report).
>   `mysql.connector` is pinned to WARNING because it logs every auth plugin on
>   each pooled connect. `logs/` is gitignored.
>   `crud_audit.record_event()` writes to `audit_log` (created by
>   `ensure_audit_table()` at startup) and is **best-effort — it never raises**;
>   a failed audit write must not fail the user's request. A generic
>   `after_request` records every POST/PUT/PATCH/DELETE except
>   `login`/`logout`/`static`, and the auth flow records its own
>   `auth.login.success` / `auth.login.failed` / `auth.login.throttled` /
>   `auth.logout` (logout records BEFORE `session.clear()`). **Never make the
>   audit hook raise** and never put credentials in `detail`.
> - **M6 — real error pages, and `safe_render_template` only forgives a
>   missing template.** 403/404/500 render `Templates/errors/error_page.html`
>   (self-contained, no sprites); 500 logs with `exc_info=True`.
>   `safe_render_template` now catches **only** `TemplateNotFound` (INFO) and
>   falls back to the basename — a Jinja error inside the template must surface
>   as a 500, not be swallowed into a blank page.
> - **M7 was already in place** and is unchanged: HttpOnly / SameSite=Lax /
>   12-hour lifetime, `session.clear()` before login, `session.permanent=True`.
> - **M8 — server messages are escaped before they touch markup.**
>   `data.error` is written with `textContent` or through `escHtml()` in the six
>   module scripts (PR, IAR, Withdraw, Return × both roles). Grep for
>   `innerHTML.*data.error` must stay empty; a new detail endpoint that returns
>   user-influenced text follows the same rule.
> - **M10 — one `after_request` owns the security headers:** CSP
>   (`'self'` + `'unsafe-inline'`, fonts/img data:, `frame-ancestors 'self'`),
>   `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`,
>   `Referrer-Policy: strict-origin-when-cross-origin`,
>   `Permissions-Policy`. Waitress/dev both hide the server version
>   (`WSGIRequestHandler.version_string`). Headers use `setdefault`, so a
>   route can tighten but never silently drop one.
> - **Verified 2026-11-02:** `python -m unittest discover -s tests` — **132
>   tests OK** (`tests/test_medium_hardening.py` adds 28: PR status guard,
>   index-migration safety, bell cache hit/role/TTL/clear/no-cache-on-failure,
>   pool config, error pages, headers, audit trail, JS escaping);
>   `VERIFY_Reports` 164/164, `VERIFY_Inventory_Movements` 57/57,
>   `VERIFY_Settings_Profile` 52/52. Live: M1 replay on an approved PR left it
>   Approved and audited; the 8 indexes exist and re-running reports all
>   present; a pooled query works; audit rows for login success/failure and a PR
>   action; branded 500/404/403; `python scripts\run_production.py` answers
>   `Server: CPSC Inventory` with all five headers.
> - **Operator step NOT automated:** XAMPP's `my.ini` still sets
>   `innodb_buffer_pool_size = 16M`. Raising it needs a MariaDB restart and is
>   left to the operator — nothing in the app or the migration touches `my.ini`.

> **START HERE (2026-11-02 handover, sticky record tables everywhere).**
> - **The Reports table contract is now system-wide.** `static/css/table_sticky.css`
>   + `static/js/table_sticky_scroll.js` (both `?v=1`) give every module list
>   the same two behaviours the reports registers had: the `<thead>` pins
>   while the page scrolls, and a sticky mirror bar ABOVE the table is the
>   only horizontal control for long rows.
> - **Applied to all 13 module templates** — admin `/pr`, `/delivery`,
>   `/withdraw`, `/returns`, `/inventory`, `/admin/products`, `/admin/users`
>   and staff `/pr`, `/delivery`, `/staff/inventory`, `/staff/withdraw`,
>   `/staff/returns`, `/staff/products`. Each table is wrapped in
>   `<div class="table-scroll-host" data-table-scroll>` with a
>   `.table-scroll-mirror` directly above it, and its card carries
>   `table-scroll-card`.
> - **Why the wrapper:** `.table-card` used to own `overflow-x: auto`, which
>   made it the sticky ancestor and buried the header. The card is now
>   `overflow: visible`; the wrapper is `overflow-x: clip; overflow-y: visible`
>   (a clip box is not a scrollport), so `thead th` sticks to `.main-wrapper`
>   and the table is panned with `translateX` from the mirror. `@supports not
>   (overflow: clip)` keeps a `scrollLeft` fallback.
> - **Add-record modals need no wrapper.** `.pr-modal-body`,
>   `.delivery-modal-body` and `.pr-modal-large .modal-body` are already
>   scrollports, so CSS alone pins the item-table header (`top: 0`). Covers
>   PR create/edit, IAR, Withdraw and Return line tables.
> - **The Staff dashboard snapshot panel** scrolls internally and had no
>   sticky header; `staff_dashboard.css` now pins `.table-scroll .data-table
>   thead th` to `top: 0` (the admin dashboard's `.scroll-panel` rule already
>   did this, unchanged).
> - **Measured live (headless Edge, 1100×800):** `/admin/inventory` computed
>   `card overflowX: visible`, `host overflowX: clip`, mirror `is-active` at
>   16px, `--table-sticky-top: 114px`; after `main.scrollTop = 900` the header
>   pinned at 80px, mirror at 84px, thead at 108px (header → bar → header, no
>   overlap); the mirror applied `translateX(-260px)`. PR modal: 19 rows,
>   thead pinned at 0 after 500px of body scroll. Withdraw modal: 17 rows,
   same. Staff page: zero page overflow. Covered by
>   `tests/test_table_sticky.py` (18 tests); suite is now **87 tests**.
> - **The mirror fires on real scroll events.** Under headless virtual time a
>   programmatic `mirror.scrollLeft` did not dispatch `scroll`, so the probe
>   dispatches one explicitly — a real drag/wheel always fires it. Do not
>   "fix" this by driving the transform from a timer.

> **START HERE (2026-11-02 handover, Reports module).**
> - **`/reports` is a real hub now** (never a bare redirect — it only resumes
>   a remembered report, see the state bullet below). Grouped card grid
>   (Transaction Registers · Stock Reports · Performance) plus a Record Lookup
>   box. Routes: `/reports`, `/reports/<kind>`, `/reports/<kind>/print`,
>   `/reports/record?q=…`. `/admin/reports/comparative`,
>   `/reports/comparative` and `/reports/comparative/print` still resolve
>   unchanged, because Werkzeug ranks static rules above the `<kind>`
>   converter — a route-map test locks that in. (The comparative *pages* did
>   gain the compare modal on 2026-11-02; their routes and filters did not.)
> - **One registry owns every report.** `core/report_specs.py` declares columns,
>   totals, summary strip, filters, empty state and the **period resolver**;
>   the screen, the shared print sheet and the unit tests all read it. Six
>   kinds: `pr`, `iar`, `withdraw`, `return`, `inventory`, `stock-movement`.
>   Never hand-build a second list of columns in a template.
> - **Default window is This Year** (This Month · Last Month · This Year ·
>   Custom range · All time). Named periods span their FULL calendar extent;
>   only Custom is literal. An impossible custom range returns an `error`,
>   falls back to the default and the route flashes the reason — the print
>   route redirects instead of printing a period it refused.
> - **Inventory is a snapshot** (`date_field: None`): no range select, no From/
>   To, summary computed from the FILTERED rows, value = `current_stock × price`.
> - **The stock movement ledger never sums `balance_after`.** It is a running
>   balance, not additive; totals are In / Out / Net only.
> - **Print is one shared sheet** (`Templates/reports_register_print.html`) fed
>   by the SAME `_report_context(kind)` as the screen, so paper can never
>   disagree with the screen. Print / Save-as-PDF only — no CSV export, no new
>   record print sheets (the dossier links the four official ones).
> - **Dossier lookup returns EVERY candidate.** A short form like `PR-049` can
>   legitimately match cross-day twins, so `/reports/record` lists them instead
>   of guessing.
> - **Compare Selected opens a MODAL (2026-11-02, owner request), not a new
>   page.** The button no longer navigates: it opens the body-level
>   `#compare-modal` and fetches `/reports/comparative/compare?ids=…` (JSON
>   carrying the rendered table), so the ledger below is never pushed down and
>   the page never refreshes. Close = footer button, Esc, or backdrop; the
>   modal also carries **Print Comparison** (`?ids=` print sheet). The inline
>   section did not disappear — a bookmarked `?ids=` URL still renders it — and
>   both paths render the SAME `Templates/_reports_compare_body.html`, so they
>   cannot drift.
> - **The Reports nav RESUMES the last report screen (2026-11-02).** Every
>   register / dossier / comparative visit stores
>   `session["reports_last_url"]` (`_remember_report_page()`), and
>   `/reports` redirects there unless it is opened as `/reports?menu=1`.
>   That is why the 25 sidebar copies never needed editing: their Reports
>   link still points at `reports_hub`. The **Back to Reports Menu** button
>   (`#i-back`, placed directly AFTER Refresh) is the only way to reach the
>   hub once a report has been opened, and it clears the stored URL so the
>   next nav click stays on the menu. `_safe_report_resume()` refuses print
>   sheets, the compare fragment, bare prefixes, `..`, backslashes and
>   absolute URLs, so a stale value can never loop.
> - **Registers follow the system page order: Header → KPI cards → toolbar
>   → table.** The KPI strip is `.report-kpi-grid` and each card is the SAME
>   `.metric-card` markup the dashboards use (44px `.metric-badge`, 24px
>   `.kpi-icon` from `kpi-icons.js`, `badge-<tone>`), so reports are visually
>   uniform with the dashboards — verified by comparing computed styles on a
>   dashboard and a register (identical). `report_specs.build_summary()` now
>   emits `icon` / `tone` / `sub` per card; the inventory override in
>   `App.py` carries the same three keys.
> - **The horizontal scrollbar is mirrored ABOVE the table.** ⚠ **SUPERSEDED
>   ON THE SAME DAY (2026-11-02) — see the follow-up block below.** The wrapper
>   first scrolled (`overflow-x:auto`), which made it the sticky ancestor; the
>   settled contract is `overflow-x: clip` + `translateX` panning, with the
>   mirror as the ONLY horizontal bar. `.rpt-scroll-mirror` still measures
>   itself from the live top header (`--rpt-mirror-top`), and all rules are
>   scoped to `.rpt-table-card` / `.compare-card` / `.dossier-card`.
> - **Verified:** `python maintenance\VERIFY_Reports.py` — 164 read-only GET checks,
>   0 failed; `python -m unittest discover -s tests` — 54 tests at this pass
>   (69 after the follow-up block below). Admin and
>   Staff both browser-checked (hub, registers, filter panel, dossier, print
>   sheet, compare modal, nav resume, menu button, KPI strip, mirror
>   scrollbar). Screenshots were unavailable in the in-app browser during the
>   pass; layout was confirmed with computed styles, `getBoundingClientRect`
>   and scroll measurements instead.

> **START HERE (2026-11-02 follow-up, hub icons + sticky headers + ledger modal).**
> - **Five hub cards were blank because their sprite never loaded.** The cards
>   asked for `k-*` glyphs while both hub templates loaded only
>   `action-icons.js`/`nav-icons.js`; a `<use>` for an undefined glyph paints
>   nothing. Both hubs now load `kpi-icons.js` in `<head>`. A new `k-movement`
>   (opposed in/out arrows) replaced the semantically wrong `k-check` on the
>   Stock Movement Ledger card. Tests assert every `HUB_GROUPS` icon exists in
>   one of the three sprites and that each hub loads the KPI sprite.
> - **Report tables now have ONE horizontal bar, above the header.** The native
>   bottom bar is gone: the wrapper is `overflow-x: clip; overflow-y: visible`
>   (not a scrollport), so `thead th` sticks against `.main-wrapper` at
>   `var(--rpt-sticky-top)`, and `reports_table_scroll.js` pans the table with
>   `transform: translateX(-Npx)` driven by the mirror bar. Any `overflow-x:
>   auto/hidden` wrapper becomes the sticky ancestor and defeats the page-sticky
>   header — never "simplify" it back. `@supports not (overflow: clip)` keeps
>   the old `scrollLeft` two-bar path, where the header cannot stick.
> - **`reports_extra.css` owns that contract, and the comparative pages were
>   not loading it at all** (fixed 2026-11-02): computed `overflowX` was
>   `visible` and the mirror never bound. Every report page plus the shared
>   compare body now carries the mirror + clip wrapper; sheet at `?v=3`,
>   `reports_table_scroll.js` at `?v=2`.
> - **The Inventory Ledger has its OWN stock-movement history modal** (owner
>   call: same data, different surface). Toolbar button (`#i-ledger`) opens a
>   body-level `#stock-movements-modal` fed by `GET /inventory/stock-movements`
>   (JSON `{ok, html, count, error}`; anonymous → **401 JSON**, never an HTML
>   redirect). It refetches on every open, shows the COMPLETE ledger with no
>   period, and its `thead` is sticky inside `.sm-modal-body`. The Reports
>   register still applies a period and prints. Do not link the ledger to
>   `/reports/stock-movement` and do not merge the endpoints.
> - **Verified:** `python maintenance\VERIFY_Inventory_Movements.py` — 57 read-only
>   checks, 0 failed; `python maintenance\VERIFY_Reports.py` — 164, 0 failed;
>   `python -m unittest discover -s tests` — 69 tests. The modal was measured
>   in headless Edge with the fragment stubbed: fixed at z-index 9999, centred,
>   83 rows, count `83 records`, `thead` at the same offset before and after
>   260px of body scroll, Escape and backdrop both close. Screenshots remain
>   unavailable in the in-app browser.

> **START HERE (2026-11-01 handover, Settings / User Profile pilot).**
> - **`/admin/settings` is now "System and Profile Settings"**: two cards side
>   by side — **User Profile** (left) and **System Settings** (right). The nav
>   entry still reads `Settings`; that is intentional and approved.
> - **Three endpoints, never merged.** `/admin/settings` writes settings only,
>   `/admin/settings/profile` writes the text fields, and
>   `/admin/settings/profile/photo` owns the image. A single handler would let
>   the text form re-upload a file the user never touched (and let the photo
>   form rewrite profile fields).
> - **`admin_settings` POST is allowlisted** (`_SETTINGS_WRITABLE_KEYS`: four
>   thresholds + `auto_approve_unserviceable`). It used to persist *every*
>   posted key, so adding a profile form to that page would have silently
>   turned each profile field into a permanent setting.
> - **Role freeze is structural:** `update_own_profile()`'s UPDATE has no
>   `Role` column and the route never reads `role` from the form. A crafted
>   `role=Admin` from a staff account is verified to change nothing.
> - **Avatars:** filename in `users.profile_picture` (added by the idempotent
>   `ensure_user_profile_columns()`), file in `static/uploads/avatars/`
>   (gitignored, `.gitkeep` only), Pillow re-encode to a 256×256 centre-cropped
>   JPEG with a UUID name, **10 MB cap** + 16 MB `MAX_CONTENT_LENGTH` + friendly
>   413, and a 50 MP dimension guard (raising the byte cap raises the decode
>   risk, so the pixel ceiling moved with it). Replace/remove deletes the old
>   file.
> - **The header photo is session-driven** (`session["avatar"]` →
>   `avatar_url` in the `_inject_notif` context processor), so all **25** sheets
>   show it with zero per-route wiring. Empty → initials circle.
> - **Change Password is a warning modal**, not a form: Okay posts to
>   `/settings/change-password`, which clears the session and lands on
>   `/forgot_password`.
> - **`_settings_home()` makes every settings redirect role-aware** (Admin →
>   `admin_settings`, else `staff_settings`). It used to send Staff to
>   `staff_dashboard`, so a staff profile save bounced them off the page they
>   saved from.
> - **PHASE 2 IS SHIPPED (2026-11-01).** `/staff/settings` renders the SAME
>   User Profile card on the Staff shell — profile only, no System Settings
>   (admin-only). It posts to the SAME three endpoints
>   (`/admin/settings/profile`, `/admin/settings/profile/photo`,
>   `/settings/change-password`); there is no second write path and no second
>   copy of the update logic. Admin hitting the URL is redirected to their own
>   two-card sheet. Every staff sidebar now carries a **Settings** entry under
>   OTHERS, so Staff OTHERS = Product · Report · Settings.
> - **Verified live:** `python maintenance\VERIFY_Settings_Profile.py` — 52 checks,
>   0 failed, database AND avatar files restored afterwards. Browser-checked at 1440px (two
>   531px columns, no overflow), header photo 40×40 `object-fit: cover`, modal
>   Cancel/Okay, per-form save bars, global→category mirror. The Staff sheet was
>   browser-checked at 1440×1000: centred 760px single card, Settings pill
>   active, dirty-bar/Cancel/save/photo add+remove/password modal all working,
>   no horizontal overflow, no console errors on load.
> - **Demo seed data is still planted** — run
>   `python maintenance\UNSEED_Dashboard_Demo_Data.py` before the real demo.

> **2026-10-31 handover (Tier 1 + Tier 2 pass).**
> - **The 2026-10-18 "no y-axis / blank Withdrawn card" bug is FIXED and
>   verified.** Root cause was a *pre-settle timing artifact*, not a layout
>   collapse: `renderYAxisRail()` bailed out whenever Chart.js had no
>   `chartArea` yet, and `settleCharts()` never re-drew the rail after its
>   `update('none')`, so the rail could stay empty forever. Both are now
>   hardened (§4, "Pinned y-axis"). Measured live: 5 ticks on the PR and
>   Withdrawn rails on default, `Last Year` and `All Time` views. Do not
>   re-open this as a `flex: 1` investigation.
> - **Filter year default fixed:** an empty `filter_year` used to resolve to
>   `today.year`, which silently forced a month view. It now resolves to `None`
>   and the card keeps its period label (§4).
> - **`/admin/users` had a console `ReferenceError`** (dead
>   `#custom-date-picker` / `toggleCustomDate` block). Removed from
>   `user_logic.js` and `product_logic.js`.
> - **New since the last handover:** `requirements.txt`, `tests/` (20 stdlib
>   `unittest` tests, `python -m unittest discover -s tests`), refreshed
>   `README.md`, `FLASK_DEBUG` opt-in for `app.run`, multi-year month labels
>   (`Oct 2025` only when the window spans >1 calendar year).
> - **Nothing is committed.** Working tree carries the above on top of
>   `091900c`.
> - **The database holds demo seed data.** Run
>   `python maintenance\UNSEED_Dashboard_Demo_Data.py` before the real demo/defence.
> - **Backlog after the 2026-11-02 planning pass.** Removed from scope by the
>   owner and not to be built: scheduled reports, charts inside reports, moving
>   Import to Settings (Import already lives in the PR module). Report
>   pagination shipped with H3. Approved and in build: always-on PR
>   fulfilment for fully approved PRs, the read-only Admin Audit Log viewer,
>   CSV export on the six registers, the dashboard activity filters and the
>   product save wording; **dark mode shipped 2026-11-06** (all 26 app sheets
>   + auth pages, per-browser `localStorage`; Staff rollout completed the same
>   day). Nothing else is approved — ask before starting anything new.

## 1. Environment
- **Working dir:** `C:\Users\user\OneDrive\Desktop\BSIT 3A 1ST SEM\IM 103 - ADVANCE DATABASE SYSTEM 2\CPSC INVENTORY FRESH`
- **Layout (reorganized 2026-11-05):** only `App.py`, the Markdown docs,
  `requirements.txt` and `.gitignore` live at the root. Shared support modules
  are now a package in **`core/`** (`db.py`, `logging_setup.py`,
  `pagination.py`, `report_specs.py`, `report_csv.py`), so every importer uses
  `from core.db import …`, `from core.pagination import paginate`,
  `from core import report_specs, report_csv`. The production runner is
  **`scripts/run_production.py`** (run from the project root) and the reference
  workbook is **`assets/PR_Import_Template.xlsx`** (the app builds the download
  in memory; the file is not read at runtime). `core/db.py` and
  `core/logging_setup.py` resolve `instance/` and `logs/` from the PROJECT
  ROOT (the parent of `core/`), never from their own directory.
- **Python:** 3.14 via `python` (never `python3` — that alias is 3.12).
- **Run:** `python scripts\start_local.py` → `http://127.0.0.1:5000` → `/login`.
  It stops every stale `App.py`/`run_production.py` process first, then starts
  `App.py` in the same console. `python scripts\stop_local.py` stops whatever
  holds port 5000. `python App.py` alone still works but now **refuses to bind
  when port 5000 already answers**, instead of silently double-binding.
- **MySQL:** start via **XAMPP Control Panel**. Background/shell server launches
  get reaped (once mid-`CREATE`, leaving an orphan frm — dropped and recovered).
  Credentials: root / no password / `production_inventory_db` (env-overridable).
  **If it will not start, check in this order (2026-10-21):**
  1. **A stale `mysql.pid`** in `C:\xampp\mysql\data` with no `mysqld` behind
     it — the server reads it, decides another instance is running, and exits.
     Delete the file.
  2. **Junk replication debris** in the data dir — relay logs whose NAMES are
     old error messages, plus a `master.info` pointing at them. MariaDB then
     aborts with *"Failed to initialize multi master structures"*. 3,194 such
     files were moved to `%TEMP%\opencode\mysql_replication_debris`
     (reversible) and the server then started in ~4 seconds.
  3. **A garbage row in `mysql.slave_master_info`** whose "master" name is
     literally an old error message — harmless (the server serves fine) but it
     logs `Slave I/O thread exiting`. Clear it with
     `DELETE FROM mysql.slave_master_info;` and restart.
  4. **Never start `mysqld.exe` directly from the shell.** Running bare
     `mysqld.exe` uses MySQL's *built-in defaults* (128 MB buffer pool, 50 MB
     transaction log) instead of XAMPP's `bin\my.ini` (16 MB / 5 MB). On the
     next start with XAMPP's settings, MySQL rewrites its transaction log to a
     different size and aborts mid-boot ("The log sequence number … does not
     match …"). Always start via **XAMPP Control Panel**, or exactly as the
     panel does: `mysqld --defaults-file=C:\xampp\mysql\bin\my.ini --standalone`.
     If you ever mixed the two and the server crashes, delete `mysql.pid` and
     restart with XAMPP's settings file.
  5. **Corrupt grant/system tables (2026-10-31, fixed).** Symptom: the server
     dies during crash recovery with `mysqld got exception 0xc0000005` and a
     backtrace through `parse_user` / `acl_init`, and `REPAIR TABLE mysql.db`
     crashes it identically. The Aria tables in `C:\xampp\mysql\data\mysql`
     were unreadable. Fix used (do not improvise a different one):
     1. Back up **first**: copy `data\production_inventory_db` and `data\mysql`
        to `%TEMP%\opencode\mysql_backup_<date>`.
     2. Build clean system tables in a scratch dir:
        `mysql_install_db.exe --datadir=%TEMP%\opencode\mysql_init`
        (it refuses a non-empty `--datadir`, so never point it at
        `C:\xampp\mysql\data` itself).
     3. Rename `data\mysql` → `data\mysql_corrupt_<date>` (keep it), then copy
        the scratch `mysql` dir into place.
     4. **Copy back the four `innodb_table_stats` / `innodb_index_stats`
        `.frm`+`.ibd` files from the old dir** — they must match the existing
        `ibdata1` data dictionary, or InnoDB refuses them.
     5. Start normally and `CHECK TABLE` all 13 app tables. Harmless
        "log sequence number … is in the future" warnings for the stats pages
        remain and can be ignored.
     Verified after the repair: 9 users / 49 PRs / 18 IARs / 83 movements
     intact.
  The tail of `C:\xampp\mysql\data\CETWEN.err` always names the real reason.
  **Do not `Stop-Process` mysqld while the suites need it** — each kill leaves
  an unclean shutdown, and InnoDB then has to do crash recovery on the next
  start, which looks exactly like a hang.
  **A background *shell* child is killed when the harness restarts** (seen
  2026-10-31 → 11-01: `mysqld` and `python App.py` both vanished, leaving a
  stale `mysql.pid` and an unclean shutdown). To keep MySQL alive across a
  restart, launch it **detached** instead of as a shell child:
  `Start-Process -FilePath "C:\xampp\mysql\bin\mysqld.exe" -ArgumentList '--defaults-file=C:\xampp\mysql\bin\my.ini','--standalone' -WindowStyle Hidden`
  — and delete `mysql.pid` first if the last run died. Give it 10–15 s of crash
  recovery, then probe with a real `mysql.connector` connect before assuming it
  is up: `netstat` can still read 0 on `:3306` while the server is mid-recovery.
- **Logins:** admin / Staff / Cj — all password `123`.
- **The app account can disappear while MySQL still says "Running" (2026-11-05).**
  Symptom: login flashes "Database connection failed. Is MySQL/XAMPP running?"
  while XAMPP is up. Root cause: MariaDB's grant tables are Aria; an unclean
  shutdown rolled `mysql.global_priv` back, so `cpsc_app` was gone while the
  orphan `mysql.db` grant row remained. XAMPP being healthy is **not** proof the
  app credentials are. Diagnosis: `python -c` connect as root and query
  `mysql.user` / `mysql.global_priv`, or read the startup line (the app now
  probes with `db.check_connection()` and prints `[db] OK` or
  `[db] ATTENTION - …1045 Access denied…` before the URL; Waitress does the
  same). **Recovery is one command:** `python maintenance\SETUP_APP_DB_USER.py`,
  then restart the app. The script is idempotent, rotates the password,
  rewrites `instance/db_config.json`, verifies the new login, and now
  self-heals the 1396 case by deleting the orphan `mysql.db` row and
  `FLUSH PRIVILEGES` before retrying. **Prevention:** stop MySQL via the XAMPP
  Control Panel (never kill `mysqld.exe`), and re-run the setup script after
  any MySQL repair/reinstall/data-dir restore. Do **not** fall back to root or
  delete `instance/db_config.json` to make the error go away. The login page
  now flashes the access-denied remedy instead of blaming XAMPP, and
  `describe_connection_error()` / `check_connection()` are covered by 4 tests.
- **Passwords are HASHED (scrypt via `generate_password_hash`).** This reversed
  the earlier plaintext law on 2026-11-02; see the security-hardening block at
  the top. `migrate_plaintext_passwords()` upgrades legacy rows on startup, and
  `_password_matches()` re-hashes a plaintext row on first successful login —
  **never write plaintext for a new password**. Demo logins are unchanged
  (password `123`). `__pycache__` staleness once re-hashed passwords — always
  clear caches after Python edits.
- **Midterm freeze (2026-09-27) LIFTED 2026-10-12 for final-stage scope:** per-PR
  views, PR family/batch (decide-first), reports hub, visual overhaul, dark
  mode. Verification protocol unchanged. All other laws stand verbatim.

## 2. Critical Rules (never violate)
1. **Never alter backend bindings:** `input name=`, Jinja `{{ }}`, element `id=`
   (JS hooks), `form action=`, `url_for()` endpoints. Style/markup around them
   freely; bindings never.
2. **Shared workspace doctrine:** all staff share ONE workspace per module —
   every list route passes `user_id=None` (PR, IAR, withdraw, return,
   inventory). Same for admin within admin views. No "my records" filtering
   anywhere. Personal scoping lives ONLY in dashboard KPI counters
   (`my_prs`, `my_withdrawals`, `my_returns` on staff_dashboard).
3. **Approved records are immutable history.** Pending-only edits everywhere.
4. **Titles use em-dashes (`—`, U+2014), not hyphens.** Edit-tool and shell
   matching fail silently on the wrong dash — dump char codes when in doubt.
5. **CRLF line endings** in templates. PowerShell backticks mangle quoting —
   prefer script files over long `-c` one-liners for SQL.

## 3. Architecture (do not redesign without user approval)
- **Two-stage PR approval:** `status` (director) + `po_status` (procurement).
  Only dual-approved PRs enter IAR creation (`get_deliverable_prs`,
  `get_approved_prs_for_delivery`). Merge-print needs director-approval only;
  PO-Rejected is locked out (checkbox + server skip); single prints stay as
  evidence for any status.
- **PR → IAR direct** (no PO tables). Tables: `iar`/`iar_items`
  (`iar_number` yearly `IAR-YYYY-001` UNIQUE, staff-typed `po_date`,
  `iar_date`, NO delivery number), `items.iar_id`, `purchase_requests.po_status`.
  Old `/delivery/*` URLs intentionally kept; function names (`create_delivery`,
  …) kept with `iar_*` aliases.
- **Valuation = moving weighted average.** Blended at IAR approval
  (`(old_stock×old_price + qty×unit_cost)/(old_stock+qty)`), snapshotted at
  withdrawal/request time. Never overwrite, never FIFO (non-perishables).
  Per-batch actuals preserved in `items` ledger. Panel line: outflow +
  remainder always reconcile (10×50 + 10×90 = 1400; out 5×70 = 350;
  15×70 = 1050; 350 + 1050 = 1400 ✓).
- **PR numbers:** global ever-incrementing suffix (`MAX+1`, 3× retry on
  duplicate-key). Short display `PR-001` strips the date — cross-day twins
  are display collisions, not duplicates. Never "fix" by resetting.
- **Fund source lives on PR lines (2026-10-15, replaces family/batch).**
  `pr_items.fund_source` + `iar_items.fund_source` are REQUIRED per row
  (free-typed, datalist memory, blank blocks save zero-writes). Same item on
  different funds is allowed — fund joins the duplicate key
  (`_normalize_pr_dup_key`, `prRowKey`), never product identity (catalog
  variants stay fund-blind). Legacy `purchase_requests.fund_source` header
  is kept warm with the distinct row funds (joined) until all readers move;
  header inputs are gone from both PR templates. Approvals + IAR stay
  per-PR (fund is who-pays, not a workflow splitter).
- **Stock truth:** `products.current_stock` is the ledger; approval paths
  carry `FOR UPDATE` + double-injection guards (`status`, `approved_by`,
  `stock_movements`). `reference_type='IAR'` for IAR movements.
- **Return policy:** Unserviceable auto-approves (record only, no stock move);
  Serviceable needs admin approval → restock. Only Tools/Equipment returnable.
- **User account status = one action per intent (2026-11-13).** The owner
  reversed the old approve/reject pair doing double duty; the Users page now
  names what each click does.
  - **Codes:** `0` Pending (also NULL — `{% set st = u.is_approved or 0 %}`
    normalises it) · `1` Active · `2` Rejected · `3` Deactivated.
    `Approved_By` is `tinyint(1)`, which stores 3 — **no migration**.
  - **Transitions, each guarded in the data layer** (M1 shape: the CURRENT
    state is in the WHERE, `rowcount == 0` means nothing moved):
    `approve_user` → 1 from Pending / Rejected / Deactivated (and NULL);
    `reject_user` → 2 from Pending only; `deactivate_user` → 3 from Active
    only, and refuses `requester_id == user_id` so the last Admin cannot lock
    the system out.
  - **One endpoint per direction:** `/admin/users/approve/<id>` serves both
    Approve and Activate (same intent: grant access), `/reject/<id>` refuses a
    sign-up, `/deactivate/<id>` switches an active account off. Deactivate and
    Reject are confirmation-only; **only the granting direction asks for the
    Admin password** (`verify_user_password`, checked before the write). The
    page offers exactly one of Reject / Deactivate per row, so the two intents
    never blur.
  - **Chrome:** two body-level dialogs (`#user-status-modal` step 1,
    `#user-status-password-modal` step 2) built from the delete-flow pattern —
    520px box, locked backdrop, `.btn-modal-cancel` + `.btn-modal-save
    .btn-confirm-go`, no X. Wording lives in the row button's `data-*`
    (`data-action`, `data-message`, `data-needs-password`, `data-url`), so
    `user_logic.js` has no copy of the sentences. Step 2's Cancel returns to
    step 1. The confirmation form uses the normal native submit; only the
    password branch calls `preventDefault()`.
  - **Read-outs:** the Status column renders Active / Rejected / Deactivated /
    Pending, and the KPI row is five cards in one line. `badge-deactivated`
    and `metric-badge.badge-slate` are neutral (never red — a blocked account
    is not an error) and both need the dark-theme override.
- **Settings thresholds = read-time only.** `get_reorder_thresholds()` /
  `effective_reorder_for()` (category overrides Global, unknown → Global).
  Consumers: inventory summary/items, bell, picker snapshot. Never UPDATE
  `products.reorder_level`; safe defaults keep dashboards alive.
- **Self-service profile (2026-11-01).** `/admin/settings` renders TWO cards:
  **User Profile** (left) and **System Settings** (right), each with its own
  `<form>` and its own hide-until-dirty save bar. Laws that must not be broken:
  - **Three endpoints, never merged.** `/admin/settings` (settings only),
    `/admin/settings/profile` (text fields), `/admin/settings/profile/photo`
    (image). One handler would let a text save re-upload a file the user never
    touched, and let the photo form rewrite profile fields.
  - **`admin_settings` POST is ALLOWLISTED** (`_SETTINGS_WRITABLE_KEYS` = four
    thresholds + `auto_approve_unserviceable`). It used to persist every posted
    key; on a page that also carries a profile form that is a silent-write bug.
  - **Role freeze is structural.** `update_own_profile()`'s UPDATE has no
    `Role` column and the route never reads `role` from the form, so a crafted
    `role=Staff`/`role=Admin` is a no-op. Never "fix" this by trusting a hidden
    field, and never expose the role input as editable.
  - **Avatars = filename in the row, file on disk.** `users.profile_picture`
    (added by idempotent `ensure_user_profile_columns()`) holds the bare name;
    the file lives in `static/uploads/avatars/` (gitignored, `.gitkeep` only).
    Every upload is re-encoded by Pillow to a 256×256 centre-cropped JPEG with
    a UUID name — a renamed script can never land on disk. **10 MB per image**
    (`AVATAR_MAX_BYTES`), 16 MB `MAX_CONTENT_LENGTH`, friendly 413.
    **`AVATAR_MAX_PIXELS = 50_000_000` guards the decode**, which matters more
    at 10 MB: the file is fully decoded (crop + LANCZOS) before re-encoding, so
    a small file can still describe an enormous canvas and exhaust memory. The
    pixel check reads the header after `Image.open`, before `verify()`/`convert`.
    Replace/remove deletes the old file. Only `/static/uploads/...` URLs are
    built, never an absolute path. **Three places carry the number and must move
    together:** `AVATAR_MAX_BYTES`, the two `profile-hint` texts ("up to 10 MB")
    on `admin_settings.html` + `staff_settings.html`, and the 413 flash. The
    byte gate rejects *before* decoding, so a padded valid image now passes and
    an 11 MB one still fails.
  - **`avatar_url` comes from the SESSION, not a query.** Login and every
    avatar save write `session["avatar"]`; `_inject_notif` builds the URL for
    all 25 sheets. That is why the header photo appears everywhere instantly
    and why no route needs wiring. Empty → the initials circle (unchanged).
  - **`_settings_home()` makes settings redirects role-aware** (Admin →
    `admin_settings`, else `staff_settings`). Both sheets share the write
    endpoints, so the redirect only decides *where to land*. Do not hardcode
    `url_for("admin_settings")` in those endpoints again, and do not point
    Staff at `staff_dashboard`.
  - **Two sheets, one write path (Phase 2, shipped 2026-11-01).**
    `/admin/settings` is the two-card Admin sheet; `/staff/settings` is the
    profile-only Staff sheet. `/staff/settings` is **presentation-only**:
    it renders `staff_settings.html` and reuses `admin_settings_profile`,
    `admin_settings_profile_photo` and `settings_change_password` verbatim.
    Never add a `/staff/settings/profile*` route — two write paths would let
    the two sheets validate differently. The route redirects a non-Staff
    session to `admin_settings` and an anonymous one to `/login`.
  - **Change Password is a warning modal, not an inline form.** Okay posts to
    `/settings/change-password`, which clears the session and redirects to
    `/forgot_password` (username + contact are verified there). Resetting
    without that verification would be a security regression.
- **Reports module (2026-11-02).** Spec-driven and read-only, on top of
  `core/report_specs.py` + `crud_reports` reads.
  - **`core/report_specs.py` is the single description of a report** — columns,
    `fmt` vocabulary, totals, summary, filters, `date_field`, empty text, and
    `resolve_range()`. Screen, print sheet and `tests/test_reports.py` all read
    it. Adding a column means editing ONE dict; a template that hand-lists
    columns is the drift this module exists to prevent.
  - **Range semantics:** `DEFAULT_RANGE = "this_year"`; `this_month`,
    `last_month`, `this_year` span their full calendar extent, `all` is
    unbounded, `custom` is literal and validated (both dates, `%Y-%m-%d`, no
    future, from ≤ to). Failure returns the default window **plus** an `error`
    string: the register flashes it and the print route redirects back instead
    of printing a period it refused. `date_from`/`date_to` are ignored unless
    `range=custom`.
  - **`_report_context(kind)` is shared by `/reports/<kind>` and
    `/reports/<kind>/print`.** Never compute the register twice — paper and
    screen must not be able to disagree. `reports_register_print` also redirects
    when `context["period"]["error"]` is set.
  - **Filter values are validated against `spec["filters"][].choices`** before
    they reach a query; anything unknown becomes `All`. Every read passes
    `user_id=None` (shared-workspace doctrine).
  - **Row links are built in Python** (`_record_url`, `_print_url` on each
    row; `totals_map`, `print_url`, `back_url` in the context) so the
    templates stay logic-free and `url_for(**kwargs)` is never called from
    Jinja.
  - **`crud_reports.get_stock_movement_rows()`** joins the ledger back to its
    source document with a `CASE`-free set of LEFT JOINs on
    `reference_type`/`reference_id`, adds `qty_in`/`qty_out`/`net_qty` and a
    human `source_label`, and wraps `DATE(sm.created_at)` for range filters.
    Totals are In/Out/Net — **never sum `balance_after`**.
  - **`crud_reports.resolve_record()`** tries exact `BINARY` matches on
    `pr_number` / `iar_number` / `ris_number` / `return_number`, then the
    trailing 3-digit sequence, then bare integers, and returns **all**
    candidates. The dossier page lists them; it never picks one silently.
  - **`crud_reports.get_related_records()`** supplies the dossier's related
    rows (PR ⇄ IAR, Withdrawal ⇄ Return); PR additionally shows
    `get_pr_fulfillment()`.
  - **Data-layer extensions are additive:** `get_all_withdrawals` and
    `get_all_returns` gained trailing `date_from=""` / `date_to=""` kwargs, and
    `get_all_deliveries` gained `total_qty` / `total_amount` scalar subqueries
    (it had neither). `get_all_purchase_requests` now also selects
    `pr.fund_source` so the PR register can show it.
  - **Compare Selected is a fragment, not a page load (2026-11-02).**
    `/reports/comparative/compare?ids=…` returns JSON `{ok, html, numbers,
    count, skipped, error}`. It is deliberately **not** a redirect to `/login`
    on an expired session — it answers `401` with a JSON error, because a
    fetch would silently swallow an HTML redirect. It refuses fewer than two
    ids, missing/deleted PRs (`skipped`) and non-dual-approved PRs (the same
    `get_merged_comparison()` the inline section uses). The rendered body comes
    from `Templates/_reports_compare_body.html`, which the comparative pages
    also `{% include %}` — one copy of that table, so the modal and a
    bookmarked `?ids=` link cannot disagree.
  - **Report state survives the nav (2026-11-02).**
    `_remember_report_page()` stores `request.full_path` (query included) in
    `session["reports_last_url"]` for anything under `/reports/` or
    `/admin/reports/`; `reports_hub()` redirects there unless `?menu=1`, which
    clears it. `_safe_report_resume()` is the gate: it refuses a bare prefix
    (`/reports/`, `/admin/reports/`), `/print`, `/compare`, `..`, `\` and
    anything absolute — a bad stored value degrades to the menu instead of
    looping. **Never re-point the sidebar's Reports link at a report**; the
    resume lives in the hub route so all 25 sheets stay byte-identical
    within their role.
  - **Summary cards carry their presentation (2026-11-02).**
    `build_summary()` emits `{label, value, fmt, icon, tone, sub}`; the icons
    are `kpi-icons.js` sprite names (`k-pr`, `k-iar`, `k-withdraw`,
    `k-return`, `k-asset`, `k-check`, `k-checks`, `k-alert`, `k-products`,
    `n-inventory`) and the tones are `blue · purple · orange · red · amber`
    (`badge-<tone>`). The inventory override in `App.py` builds its four cards
    by hand and must keep all three presentation keys. A new summary metric
    without an icon/tone falls back to `k-checks`/blue — cover it anyway.

## 4. Frozen UI Defaults (apply to every new page/modal/print)
- **Header card (all 14 dashboard sheets):** sky `#aae0f7`, `margin:14px 28px 0`,
  radius 12px, `#94d2ee` edge, `padding:14px 24px`, sticky `top:14px` z-20;
  `main-wrapper` owns scroll + `::before` shim (16px/−2px, body bg `#eaf3f8`,
  z-30); content containers `overflow:visible`; h1 20px de-italic, user-name
  de-italic. Titles (both roles): Purchase Request · Inspection and
  Acceptance Report (IAR) · Inventory Ledger · Requisition and Issue Slip
  (RIS) / Withdraw · Return Slip.
- **Buttons:** actions = 32px monochrome icon buttons, color-on-hover
  (view sky / edit purple / approve green / reject red / print slate).
  Popups = exactly Confirm (`btn-modal-save btn-confirm-go`) + Cancel
  (`btn-modal-cancel`); green Create-PR-exact hover is the default standard.
  Settings Save carries `btn-confirm-go` too (scoped green rule in
  `admin_settings.css`); its bar is right-aligned + hidden until dirty, and
  EACH settings card owns its own bar (profile + system, never one shared bar).
  Popup header glyphs: 22px solid green/red (never white-on-pale).
- **Modals:** 520px decision shells, droplet entrance, no X buttons (explicit
  Cancel/Close footers), hidden-POST-form + JS opener pattern (never native
  `confirm()`).
- **View modals (all 4 modules, both roles):** 1320px boxes (`94vw` cap);
  header grids inherit modal size (never force 12px); button rows
  right-aligned with centered Print icon+word; money totals live once in the
  footer-left (IAR) and are never faked where no money exists (withdraw/return
  show none). Detail-heavy columns stay in See Details, not list tables.
- **Settings / profile page (2026-11-01, admin pilot + staff sheet):** both
  sheets load `admin_settings.css`, so the profile card is byte-identical
  between roles — the ONLY difference is that Staff renders one card instead
  of two. `.settings-layout` is a two-card grid (`minmax(0, 1fr)` twice — the
  `minmax(0, …)` is load-bearing, a default `min-width:auto` track lets a wide
  child blow the page out). `.settings-layout.is-single` (Staff) collapses to
  one track and caps it at `max-width: 760px`, centred — and it must keep
  `width: 100%`, because `.dashboard-container` is a flex column and
  `margin:auto` alone makes the grid shrink-to-fit to ~436px. Cards are
  `.dashboard-card-container.settings-card` so they inherit the frozen card
  chrome; the profile card carries an 88px circular avatar, the name + role
  read-out, and its own photo form. Collapse to one column at `1100px`, and
  stack the photo row at `640px`. The role box is `.profile-readonly` (grey,
  `cursor:not-allowed`) — a locked value, never a disabled-looking input. The
  Change Password button is its own `.profile-pw-btn` style (sky), NOT
  `.btn-modal-cancel` (its red hover reads as destructive). The header avatar
  is the SAME 40px circle on all 25 sheets; a photo fills it with
  `object-fit: cover` and `overflow: hidden` keeps it round, and an empty
  `avatar_url` must always fall back to the initials.
  **`.hidden`, `.modal-overlay` and `.modal-box` all live in
  `admin_settings.css` (2026-11-01).** Every page CSS carries its own copy of
  those three, and the Staff shell (`staff_dashboard.css`) defines **none of
  them**. Without `.hidden` the Change Password modal rendered **open on first
  paint**; without the overlay/box rules it rendered as an **inline 520px block
  in the content column** — no backdrop, no centring, clipped at the right edge
  (`position: static`). Verified live after the fix: 520×520 box dead-centre at
  1440 containing a full-page blurred backdrop, and Cancel closes it. Keep all
  three; `admin_dashboard.css` carries identical values for the Admin sheet, so
  the copy is inert there. The sheet's own `.modal-box` width is overridden
  inline (`style="width:520px; max-width:95%"`) by the markup — do not delete
  the inline style, the sheet rule is 860px.
- **Validation bubbles vs toasts:** row/field errors anchor with
  `setCustomValidity()` + `reportValidity()` on the offending input (native
  bubbles render above modals; typing clears them); `notifyErr()` toasts are
  for form-level errors only (no-PR, date guards + fallback).
- **Suggestion memory:** free-typed header boxes carry `list=` + `data-remember=`
  datalists (server `existing_*` baseline + live `rememberDatalistValue()` in
  `ui_helpers.js`); suggestions only, never auto-fill. Generic
  `get_distinct_values(table, column)` (allowlisted) feeds them.
- **fx21 fields:** structure `.fx21-field > input.effect-21 + span.focus-border`
  + label; box styling is inline per input; parked labels need 26px row rhythm.
  Focus draws the `#53c5f1` rounded border animation (focus-only, never glow).
- **Overlay law (hard-won):** NO popup/panel may render inside a card subtree
  (`.control-card`, `.toolbelt-container`, `.table-card`). The page-load
  `cascade-unveil` animation fill leaves permanent `transform` + `clip-path`
  on those containers, which re-anchors fixed descendants (coordinates
  misfire) and traps z-index (panels slice behind later content). Body-level
  overlays (decision modals) are always safe. Shared guard in `modals.css`
  (`body .cascade-unveil` fill release) — never remove it. Proven pattern:
  filter panel = relative wrap + absolute card + `.open` toggle + native
  mini-form, with Cancel (discard) + Apply (green) + Clear link.
- **Icons:** three inline-SVG sprites (`action-icons.js`, `nav-icons.js`,
  `kpi-icons.js`; all `currentColor`, arcs-free). Reuse across families
  (`i-view` magnifier for search boxes, `n-inventory` for stock states) —
  never draw a duplicate. New glyphs only for genuinely new actions
  (`i-print` for print, `i-eye`/`i-eye-off` for the password reveal toggle).
  Password boxes carry an always-visible `pw-toggle` (`togglePwVisibility()`,
  `mousedown`-guarded so focus never drops); Edge native reveal suppressed.
  **Sprite scripts live in `<head>` (2026-10-17):** all three inject into
  `document.head || document.body` and their `<script>` tags sit in `<head>`
  on all 25 app sheets + login/forgot. They are `<use>` references, so if the
  sprite lands after first paint the icons render as empty slots — and since
  `.sidebar` is frozen into a bitmap by the view-transition morph, a snapshot
  taken in that gap bakes the blanks in and the icons visibly pop back at the
  end of the navigation. Never move a sprite script back to the end of body,
  and never reintroduce `document.body.insertBefore` as the only host.
  **Icon sizing is owned by `action-icons.css` (2026-10-17):** that 2.1 KB file
  is the single home of `.act-icon` / `.nav-icon` / `.kpi-icon` sizing — every
  action button, sidebar icon and KPI glyph is sized by it. It is linked as its
  OWN `<link>` immediately before `modals.css` on all 21 templates. It was
  previously pulled in by `@import` inside `modals.css`, which is
  render-blocking and serialised: the browser had to finish `modals.css`
  (30.7 KB) before it even discovered the icon sheet, delaying first paint on
  every page. Never delete it, never unlink it, and never use `@import` in a
  linked stylesheet. Its per-section nav hues (`.nav-sec-*`) are intentionally
  inactive — `glass-theme.css` sets `.sidebar .nav-btn .nav-icon { color:#111 }`
  at equal specificity but loads later, which is what delivers the approved
  black icons; those hues are the flat-theme fallback if the glass link is
  ever removed.
- **Nav (2026-10-17 rework, all 16 sheets):** Dashboard (no label) /
  Operations: Submit PR · Receive IAR · Withdraw · Return / Inventory:
  Stock Inventory / Others: Product · Report · Users · **Audit Log** · Settings
  (staff Others = Product · Report · **Settings** — no Users, no Audit Log;
  Admin's Audit Log entry was added 2026-11-03 with `#i-clock` directly after
  Users, and only `/admin/audit` marks it `active`); Log Out pinned bottom.
  Uniform black icons +
  labels (logout stays red); hover + active = table-header blue `#53c5f1`
  + white, instant snap (no color transition); sky active pill kept.
  **Sidebar snapshot shows ONE image (2026-10-17):**
  `::view-transition-old(sidebar) { opacity: 0 }` /
  `::view-transition-new(sidebar) { opacity: 1 }`. Leaving both at the default
  stacks the outgoing bitmap under the incoming one — the departing pill
  ghosts through and bitmap text snaps against live text. The panel never
  moves; only the active pill swaps.
  **Grouping is canonical (2026-10-17, owner call):** the `OTHERS` heading sits
  directly ABOVE Product — `Dashboard / OPERATIONS: Submit PR · Receive IAR ·
  Withdraw · Return / INVENTORY: Stock Inventory / OTHERS: Product · Report ·
  Users · Audit Log · Settings` (staff drops Users and Audit Log; since
  2026-11-01 staff keeps Settings). 16 of 18 sheets had Product
  stranded under the INVENTORY heading and only the two pilot pages were right,
  which is exactly what read as "the nav panel is different on some pages".
  There are now **12 staff sheets / 14 admin sheets = 26 app sheets** (the
  dedicated `/admin/audit` page is an Admin sheet, and Audit Log is
  Admin-only — never add it to a staff sidebar). Add the Settings
  anchor to any new staff sheet, or that page alone will lose the entry.
  Every sidebar is now byte-identical within its role once HTML comments, the
  moving `active` class, inter-tag whitespace and the per-role endpoint prefix
  are normalised — re-run that comparison after ANY sidebar edit, since the
  sheets carry their own copy of the markup and drift silently.
- **Glass theme (2026-10-17, all sheets):** `glass-theme.css` add-on layer
  (one `<link>`, `?v=` cache-busted) — blurred `cpsc_bg.jpg` + sky veil
  backdrop, floating 18px sidebar, frosted header/KPI/table frames.
  Print/login excluded. Rollback = delete the link.
  **Layer law:** it re-skins surfaces and nothing else — it must never
  override the shared cascade settle, and it must never put a
  `backdrop-filter` on `.sidebar` (owner call 2026-10-17): a blurred element
  snapshots badly, the blur is baked into the frozen still and re-samples when
  the live panel returns, which is the visible "panel jumps on navigation".
  Translucent beige + radius + border + shadow keeps the glass look without
  it. The big table/toolbelt frames are unblurred for the same class of
  reason (repaint cost).
  **Backdrop photo (2026-10-17, two measured laws):** `body::before` must stay
  a plain, always-painted image — no `filter`, no `backdrop-filter`, no
  opacity gate, no opacity transition. A `filter` on that full-viewport fixed
  layer is the least reliable thing a browser freezes into a snapshot: the
  photo drops out of the frozen picture and the transition backdrop shows
  through as a white flash. A visibility gate is worse — an earlier
  `body.bg-ready` + `.45s` fade made *every* navigation show a pale,
  photo-less background for ~1s (measured: peak +17 luma, ~1.0s). The veil
  (`body::after`) already washes the photo out, so the runtime blur was never
  needed and dropping it also removed a permanent full-screen blur repaint.
  Cold loads are handled with `<link rel="preload" as="image">` in `<head>`
  (18 glass sheets) plus a cache-warm in `ui_helpers.js` that derives the URL
  from the stylesheet's own href — a warm has no visual effect, a gate always
  does. Never reintroduce `body.bg-ready`.
- **Motion (timing law — single source, no per-page tuning):** morph `.3s`
  out / `.5s` in (`tabOut`/`tabIn`); transition backdrop must equal the
  **actually rendered** backdrop, never browser white and never a brighter
  stand-in — flat theme `#eaf3f8`, glass theme `#BCD1DF` (measured 2026-10-17
  from a screen recording; a stand-in 36 luma too bright showed as a white
  flash through the translucent panels on every navigation); logout is NOT
  morphed (exit = plain
  swap — gating selector excludes `.logout-btn`); stagger `0.1 + i×0.22` (uniform `STEP`,
  no gates), settle `0.9s` (one `body .cascade-unveil` rule in `modals.css`
  beats all page shorthands). Sidebar snapshots frozen, main glides;
  arrivals via one-shot flags (`cpscTabAnim` sidebar clicks,
  `cpscRowsAnim` + scroll keys for filter/search/refresh); reloads/forms
  skip. Pre-hide on all 16 sheets (opacity-0 base, single JS-armed play —
  never auto-play CSS animation beside it, that double-plays). No
  click-lock anywhere (motion is compositor-only). `prefers-reduced-motion`
  respected. Prototype-2 pages only — login/forgot/print sheets have no
  cascade.
  **Freeze-safety law (2026-10-17, earned twice):** nothing that gets
  frozen into a view-transition snapshot may rely on a runtime effect —
  no `filter`, no `backdrop-filter`, no visibility gate, and only ONE of
  old/new images painted (see the nav law above). Both real defects so far
  were the browser faithfully freezing a picture that was never meant to be
  frozen.
- **Hover additions:** Cancel = red gradient (`#e57373→#ef5350`, white,
  `scale(1.05)`); header filter/refresh buttons = white bell-style
  (`#ffffff` bg, `#d0dbe5` border, blue hover kept); merge/compare counter
  buttons use the green Create-PR-exact hover, never blue.
- **KPI doctrine:** admin = 5 pending queues (Low red, PR/IAR blue,
  Withdraw/Return amber); staff = same team-wide 5 minus IAR plus Available
  Products purple (no "My" — shared workspace; personal scoping lives only
  in My Recent Activity); inventory = 4 (Asset blue, Products purple
  `#6a1b9a`, Low orange `#bf360c`, Out red). PR module row = 5 (All blue
  `k-pr`, Pending amber `k-alert`, Director blue `k-check`, Fully green
  `k-checks`, Rejected red `k-reject`); Rejected counts rejected-at-any-stage
  (director OR procurement). IAR module row = 5 (Count blue `k-iar`,
  Complete green `k-checks`, Partial orange `k-alert`, Pending amber
  `k-pending` hourglass, Injected blue `k-check`); Complete/Partial split on
  `COALESCE(is_partial,0)`; Pending = not injected, Injected = Received.
  Withdraw module row = 4 (Total blue `k-withdraw`, Pending amber `k-pending`,
  Approved green `k-checks`, Rejected red `k-reject`); full live-status
  coverage (`Issued` never set by code — no dead 5th).
  Return module row = 4 (Total blue `k-return`, Pending amber `k-pending`,
  Approved green `k-checks`, Rejected red `k-reject`).
  Product catalog row = 5 (Total purple `k-products`, Stocked green `k-check`,
  Consumables blue `k-consumable` stack, Tools amber `k-tools` mallet,
  Equipment purple `k-equipment` crate); Stocked = `current_stock > 0`
  (own `stock` filter, not the reorder-based In Stock).
  Users row = 5, Admin page only (Total blue `k-users`, Active green
  `k-check`, Pending amber `k-pending`, Rejected red `k-reject`,
  **Deactivated slate `badge-slate`/`i-lock`** — added 2026-11-13);
  `Approved_By`: 1 active, 0/NULL pending, 2 rejected, **3 deactivated**
  (tinyint(1) stores 3 — no DDL); login admits `== 1` only; one action per
  intent (see §3 "User account status").
  Badge = 44px box, 8px radius, 1px bordered,
  section tint; 24px glyph; centered icon + label-over-count + sub.
  Five-in-one-line grid (inventory: four); linked to filtered queues.
- **Demo-seed tooling (2026-10-17):** `maintenance/SEED_Dashboard_Demo_Data.py` plants 13
  months of history so the analytics rows can be judged with real spread;
  `maintenance/UNSEED_Dashboard_Demo_Data.py` puts the database back. Run SEED →
  review → UNSEED, and **always UNSEED before the real demo or the defense.**
  Rules that must not be broken:
  - SEED records `MAX(pk)` per table BEFORE inserting and writes
    `maintenance/demo_seed_manifest.json` before the first write. UNSEED only ever
    issues `DELETE ... WHERE pk > watermark`, so pre-existing rows are
    structurally unreachable. A missing watermark **aborts** — never defaults to
    0, which would mean "delete everything".
  - Primary keys are read from `information_schema`, never guessed. A wrong
    name once defaulted a watermark to 0 and would have wiped a table.
  - Deletion order is child-before-parent, rebuilt from `information_schema`
    (`items` → `iar` is a real FK). On any delete failure the loop rolls back
    and **keeps the manifest** so it can be retried.
  - The only pre-existing rows SEED mutates are `products`; their exact prior
    stock/price/is_active are captured and restored.
  - Data is created through the app's own `crud_*` helpers, never raw INSERT,
    so stock maths and weighted-average valuation stay consistent. Any read that
    follows a `crud_*` write must use a **fresh connection** (`q1()`/`x1()`) —
    a long-lived cursor keeps its REPEATABLE READ snapshot and sees stale data.
  - The loop must reach `n = 0` (today): the activity feed is strictly
    `CURDATE()`, so without a today pass the panel is empty.
  - `maintenance/backups/`, `*.sql` and the manifest are gitignored. Never commit a
    dump or the manifest.
- **Admin dashboard analytics (2026-10-17 redesign, owner-driven):** KPI row,
  then three rows — **PR by stage (70%) + Active users (30%)** ·
  **Withdrawn crypto area (70%) + Top 10 Withdrawn (30%)** · **Inventory
  Snapshot (50%) + Recent Activity (50%)**. Return analytics are GONE from admin
  (the Returned chart, Top Returned Products and their queries); the "Pending
  Returns" KPI card stays, because that is a queue counter, not analytics.
  **Return analytics are still live on the Staff dashboard** until parity.
  - **Chart logic lives in ONE module:** `static/js/dashboard_charts.js`, fed by
    a JSON bridge (`<script type="application/json" id="dash-chart-data">`).
    Both dashboards share this file when Staff reaches parity — never inline
    chart JS in a template, never a second copy of these options.
  - **The withdrawn area chart is ANGULAR, not wavy (owner call 2026-10-17).**
    `tension: 0` with `borderJoinStyle: 'miter'` / `borderCapStyle: 'butt'`.
    The original crypto-style pass used `tension: 0.35`, which drew an S-curve
    through every point; the owner wants straight segments and sharp
    peaks/valleys. Never raise tension without asking.
  - **Stacked series must share the count axis.** Use
    `_admin_period_series()` / `_admin_bucket_keys()`, never a hand-rolled
    second bucketing: they borrow `_admin_period_counts()`' labels so a stack
    cannot drift out of line with the series beside it. PR stages reuse the
    KPI badge colours and count rejection at EITHER gate, so a chart can never
    contradict a card.
  - **Grids:** `.analytics-70-30` / `.analytics-50-50` are declared beside
    `.analytics-grid`, i.e. ABOVE the shared 1100px collapse — placed after it,
    equal specificity wins everywhere and mobile stays 70/30.
  - **Donut:** `Approved_By = 1` active, everything else not; a faint grey
    track renders behind an all-green ring so 100% active still reads as a
    proportion. Centre count is drawn by a local Chart.js plugin, not HTML.
  - **Snapshot badges:** the admin sheet needs `.status-in-stock` /
    `-low-stock` / `-out-of-stock`. `.status-badge` alone paints an invisible
    border, so without them the column renders as bare text. The snapshot reads
    `get_inventory_items()` — never a new query — so its statuses inherit the
    read-time `effective_reorder_for()` thresholds and agree with the Inventory
    page and the bell for free.
  - **Activity deep links:** rows are today-only (`DATE(...) = CURDATE()`,
    limit 25) and link to `?open=<id>`. ONE shared handler,
    `cpscOpenFromUrl()` in `ui_helpers.js`, finds the page's existing top-level
    `openViewModal(id)` and calls it, then strips the param so a refresh does
    not re-open. All four modules already fetch `/<module>/details/<id>`, so a
    row opens a record the current filter is hiding. **Never add a second
    modal path.** Every morning the panel is legitimately empty — its empty
    state must read as deliberate, not broken.
  - **Every analytics `<section>` carries `transparent-section`.** That class
    is what stops `.dashboard-card-container` drawing one big white card behind
    a whole row (owner call 2026-10-17). The inventory + activity row was the
    one section that had lost it, so both panels floated inside a single
    rectangle. The per-panel `.chart-box` cards stay — only the shared wrapper
    goes. Scroll panels are capped at `max-height: 330px` with a **sticky,
    opaque** `<thead>` — never make that header translucent or rows read
    through it.
  - **One period filter, one label, three analytics (2026-10-17).** ⚠
    **SUPERSEDED (2026-10-18) — the filter is now PER CARD.** The header
    period filter drove **PR by stage**, **Withdrawn** and **Top 10 Withdrawn
    Products** off one shared period, so filtering PR also moved Withdrawn.
    The owner asked for each card to filter only itself, so there are now TWO
    independent scopes, described below. The rest of this law still holds for
    each scope on its own: the period drives the chart and its pill shows the
    same label, so a card can never disagree with its neighbour.
    They share the single `start / end / granularity` tuple resolved by
    `_admin_scope_period()`, so a card can never disagree with its neighbour.
    Top 10 is already period-aware: `_admin_top_items()` takes
    `start`/`end`/`bounded` and the dashboard passes `limit=10`. **Every
    period-bound card repeats the active label as a `.card-count` pill**, so the
    reader never has to look up to the header to learn the window. A card showing
    both the pill and a drill-down link wraps them in `.card-header-side`;
    `.card-count` is capped at `190px` with an ellipsis (a custom-range label is
    long) and every period pill carries `title` for the full text.
  - **EACH CARD CARRIES ITS OWN FILTER (owner call 2026-10-18).** The admin
    dashboard has two **scopes**: `pr` and `wd`.
    - `pr_*` → the **PR by Stage** card and its chart.
    - `wd_*` → the **Withdrawn** card, its chart, **and Top 10 Withdrawn
      Products**, which rides on it (it has no funnel of its own and its pill
      says "Filtered by the Withdrawn filter").
    The URL parameters are prefixed with the scope (`pr_chart_filter`,
    `wd_chart_filter`, …), so applying one card's filter never disturbs the
    other. `_admin_scope_filter(args, scope, today)` parses one scope and
    returns its period, its label, its count badge and its raw values; the
    route calls it twice. **The panel's form carries the other scope's values
    as hidden fields** — that is what makes them survive a submit.
    Top 10 therefore MOVES with the Withdrawn filter and does NOT move with the
    PR filter. A Top 10 total that changed when only the PR card was filtered
    would be a bug.
  - **The filter panel is cut down to DEFAULTS ONLY (owner call 2026-10-18).**
    One group, three fields: **Period**, **Year** (for a month view) and
    **Week** (of that month). The By Date and By Year custom ranges are
    **GONE**, and with them the `filter_mode` machinery, the
    "impossible filter" warnings (a future start year, an end year before the
    start year) and the `year` bucket type. Deleting them fixed the complaint
    that produced them. `_admin_scope_period(chart_filter, filter_year,
    filter_week, today)` is the whole resolver.
    - **Weeks of a month**: 1–7, 8–14, 15–21, and the 4th week runs from the
      22nd **to the end of that month** (so no day is orphaned). A week is
      bucketed BY DAY, which the chart code already supported — no new bucket
      type. A week is ignored for a non-month period.
    - The label reads `March 2025` or `2nd Week of March 2025`.
    - The Staff dashboard still has the three-family panel and its own
      single-scope plumbing; it ports later. **That is why the second IIFE in
      `filter-panel.js` (the family-exclusion machinery) still exists** — it
      no-ops on the admin dashboard, which has no `#filter_mode_input`.
  - **Every named period spans its FULL calendar extent — never truncated at
    today (owner call 2026-10-17).** `DEFAULT_ADMIN_PERIOD = "This Year"` is the
    dashboard default, so it opens on **12 buckets**. This Year/Last Year = 12
    months, Q1–Q4 = 3 months, a named month = every day of that month. An
    in-progress period therefore still shows the months that have not happened
    yet, so a reader can see "this month simply has no records" instead of
    wondering whether the chart broke. Only **Custom** is taken literally.
    "All Time" is finally truthful — it runs from `_earliest_activity_date()`
    (a NULL-safe `MIN` over all four modules) to the end of the current month,
    and is now `bounded=True` so Top 10 obeys the same window. Because the
    default is a real period, `active_filter_count` compares against
    `DEFAULT_ADMIN_PERIOD`, not the literal `"All Time"` — otherwise the funnel
    would show a filter the user never applied.
  - **Exactly ONE filter family is in charge (owner call 2026-10-17).** The
    Admin filter panel is three visibly separated groups — **Defaults** (period
    + year-for-month), **Custom Filters → By Date**, **Custom Filters → By
    Year**. Left loose they fight each other: a period silently overrode the
    custom inputs and the analytics looked broken. The server owns the decision.
    A hidden `filter_mode` field (`_FILTER_MODES = ("default","date","year")`)
    says which family is active, and the route **trusts it over the raw
    inputs**: the inactive family's values are discarded rather than merged, so
    a filter can never override another. Hand-written or stale URLs are still
    safe — a missing/unknown `filter_mode` infers from whichever custom pair is
    complete, else falls back to `DEFAULT_ADMIN_PERIOD`; an incomplete, future
    or inverted range also falls back rather than erroring. Because only one
    family counts, `active_filter_count` is `0` for an untouched default and
    `2` for either custom pair. `filter-panel.js` mirrors this (zero per-page
    code, bound by the presence of `#filter_mode_input`): touching a family
    clears the others and dims the inactive groups via `.is-muted`.
  - **Year-range granularity, over a FIXED ten-year window ending at the
    current year (owner call 2026-10-17).** Year mode resolves to
    `chart_filter="YearRange"` → `granularity="year"` → buckets labelled
    `2016`, `2017`, … handled by the `("Y", year)` tuple in
    `_admin_bucket_keys()` and by the `if key[0] == "Y"` arm in
    `_admin_period_series()`. The label reads `Year 2025` or
    `Years 2020 → 2026`. **`_YEAR_MIN = now - 10`, `_YEAR_MAX = now`**, and both
    selects list the same 11 options newest-first. This span went through three
    shapes and the reason matters: it was once derived from
    `_earliest_activity_date()` (offering only the years that hold records, and
    rejecting any future year), then widened to a fixed `1995 .. now+10` (which
    reached back far enough but let a *future start year* be chosen, making
    "end before start" a one-click mistake). The settled rule is a plain ten-year
    window ending today. **Widest span is therefore 11 buckets — below the
    13-bucket horizontal-scroll threshold, so a year range never scrolls** (By
    Date ranges and the month view still do). Both the year pair **and** the
    month-view `filter_year` validate against the same bounds, so the dropdown
    and the server can never disagree about which years exist.
    **An EMPTY `filter_year` must resolve to `None`, never `today.year`
    (fixed 2026-10-31).** It used to default to the current year, which
    silently turned every unfiltered visit into a *month* view — the card then
    showed `January … December` of one year while its pill claimed `This Year`,
    and `active_filter_count` disagreed with what the user had chosen. The
    resolver now returns `None` and the period is taken literally.
  - **Multi-year month labels carry the year; single-year ones do not (owner
    call 2026-10-21, extended 2026-10-31).** `_admin_period_counts()` computes
    `multi_year = start.year != end.year`; only then do month buckets render as
    `Mar 2025`. A window inside one calendar year keeps bare `Jan` / `Feb`.
    **Never reintroduce the `Oct '25` apostrophe form** — the owner rejected it.
    The year-range buckets (`2016`, `2017`, …) are unaffected.
  - **An impossible filter must say WHY, never fall back silently (owner call
    2026-10-17).** `?year_from=2036&year_to=2019` used to be discarded, fall back
    to `This Year`, and look like "the filter is broken". Now: the End select
    disables options earlier than Start (and vice versa), the pair is checked
    again on submit so it cannot leave the browser, an inline
    `#year_range_error` names the problem, and the server flashes the same
    reason for any crafted/stale URL that still gets through. `year_wanted`
    scopes that flash so a stale URL carrying year params while **Defaults** is
    active does not raise a warning about a filter nobody is looking at.
  - **Horizontal scroll for long ranges (owner call 2026-10-17).** A custom date
    range or a multi-year window can yield 40+ buckets, which turn the axis into
    overlapping text in a 70%-wide column. Only the **PR stack** and the
    **Withdrawn area** opt in via `data-chart-scroll` inside a
    `.chart-scroll-host`; `applyScrollWidth()` sets a `min-width` on the inner
    wrap once `> 13` buckets (`SCROLL_BUCKET_PX = 44`) and sets
  `data-scrollable`, which adds 16px so the scrollbar does not clip the last
  bucket. **The donut is never wrapped**, so it keeps resizing. Below the
  threshold nothing is written, so the common case is byte-identical.
  - **The scroll chain is load-bearing, and the legend lives OUTSIDE it (owner
    call 2026-10-17).** Two traps, both hit for real:
    (1) `.analytics-70-30` / `-50-50` / `.analytics-grid` must use
    `minmax(0, …)` tracks **and** `.chart-box` must set `min-width: 0`. A grid
    item's default `min-width: auto` resolves to its min-**content** width, so a
    1428px canvas silently blew the whole 7fr card — and the page — wider and
    `overflow-x: auto` never engaged. Symptom: the card spans the full screen
    and there is no scrollbar anywhere.
    (2) A Chart.js legend is painted **inside the canvas**, i.e. inside the
    scroll area, so it scrolled sideways with the plot and the scrollbar could
    only ever land *under* it. `drawPr` therefore sets `legend: { display:false }`
    and renders the key as HTML into `<div class="chart-legend"
    data-legend-for="dashPrChart">` **after** the host — giving plot → scrollbar
    → legend. Use `renderHtmlLegend(canvasId, items)` for any future scrollable
    chart; the donut keeps its canvas legend because it is an interactive
    control surface, not a static key.
  - **Pinned y-axis: the rail is a SIBLING of the scroll host, and the canvas
    must reserve NO gutter (owner call 2026-10-17).** A canvas is one bitmap, so
    part of it cannot be made sticky — the only way to keep the scale readable
    while the plot scrolls is to draw it as HTML *outside* the scroller. The
    load-bearing half is the matching rule: `afterFit: scale => scale.width = 0`
    plus `ticks.display: false`. Any gutter reserved inside the canvas is itself
    inside the scroll area and will slide **under** the rail, putting labels on
    top of bars. Tick values and pixel positions are read back off the live scale
    in `afterDraw`, so the rail cannot drift and a resize re-renders it free.
    **✅ RESOLVED 2026-10-31.** The "no y-axis / blank Withdrawn card" was a
    *pre-settle timing artifact*, not a layout bug: `renderYAxisRail()` used to
    bail out when `chartArea` was absent or zero-height, and `settleCharts()`
    never re-drew the rail after its `update('none')`, so the rail could stay
    empty permanently. `renderYAxisRail()` now keeps the last good rail instead
    of wiping it, and `settleCharts()` explicitly calls
    `renderYAxisRail(chart, chart.canvas.id)` after every settle. Verified: 5
    ticks on both rails on default, `Last Year` and `All Time` views. If this
    ever regresses, measure the rail's `children.length` after settle — do not
    re-open it as a layout investigation.
  - **`flex: 1` inside an AUTO-HEIGHT column can collapse to 0 — NOT the cause
    of the 2026-10-18 blank card.** Kept as a warning for future chart boxes.
    `.chart-plot` is `flex: 1; min-height: 0`
    inside `.chart-box`, which is a *content-sized* flex column. Basis `0` plus
    `min-height: 0` can resolve the box to **zero height**; the
    `.chart-canvas-wrap` `min-height: 300px` then overflows and is clipped by
    `.chart-scroll-host { overflow-y: hidden }` — producing a card that renders
    nothing at all. Give the plot an explicit `min-height` (or `flex-basis:
    auto`) so it cannot collapse, and re-measure `getBoundingClientRect()` for
    `.chart-plot` / `.chart-scroll-host` / `.chart-canvas-wrap` / `.y-axis-rail`
    before guessing at any other cause. (Measured 2026-10-31: the plot area was
    a healthy 272px, which is how the timing explanation was confirmed.)
  - **NEVER declare the same key twice in one object literal (owner call
    2026-10-17).** `drawPr`'s `options` carried `plugins` twice; JS resolves
    duplicates silently (last wins), which erased `legend:{display:false}` and
    the whole `tooltip` block. One invisible cause, two unrelated-looking
    symptoms: the canvas legend reappeared at its default `position:'top'`
    (a second legend) and the pinned-axis plugin was never registered (no scale
    numbers). **`node --check` cannot catch this** — it only parses. A
    `verify_no_dup_keys.py` guard was written for exactly this and is
    deliberately scoped to the chart/filter modules; it embeds a self-test that
    re-injects the original defect and asserts it is still detected.
    ⚠ **That script is NOT in the repository (checked 2026-11-01)** — only
    `maintenance/VERIFY_Settings_Profile.py` is committed. Re-create it before
    relying on the word "guard" anywhere below.
  - **No entrance sweep on the donut (owner call 2026-10-17).** A doughnut
    animates `circumference` off requestAnimationFrame, and the page arms a
    0.9s cascade settle plus a view-transition morph; a donut that starts
    sweeping mid-transition can have its rAF loop starved, leaving a half-drawn
    ring that never completes (the owner confirmed it persisted well past a
    second, so it was a stall, not a transient frame). It is now
    `animation: false`. Bars and the area line keep theirs — they grow along an
    axis and read fine from a partial state. All three charts are registered in
    `liveCharts` and re-fitted by `settleCharts()` (`resize()` + `update('none')`)
    on window load, after the settle, and on `visibilitychange`.
  - **NEVER bulk-edit templates with PowerShell `Get-Content`/`Set-Content`.**
    The round-trip re-encodes UTF-8 as cp1252 (Set-Content defaults to ASCII),
    destroying `₱`, `—`, `✕`, `→` and stripping the BOM — 20 templates were
    wrecked by one command before this was caught. **Use the `edit` tool, or a
    Python script opened with `encoding="utf-8"` and written as raw bytes.**
    After any bulk template edit, assert: every file decodes as UTF-8, and the
    diff contains only the intended lines.
  - **Chart.js is VENDORED LOCALLY — never point it at a CDN (owner call
    2026-10-18).** The demo machine has no reliable internet, and a missing
    library would leave the analytics blank. `static/js/chart.umd.min.js` is
    Chart.js **v4.4.1** (UMD, MIT, 205,399 bytes, SHA-256
    `D2AF8974E95271638772E9E9524DB5B9A6F58D6EC2D5D781400447B4A31C681E`),
    downloaded from jsDelivr, **committed** (not gitignored) and loaded by
    `admin_dashboard.html` and `staff_dashboard.html` as
    `{{ url_for('static', filename='js/chart.umd.min.js') }}?v=1`. There is
    **no CDN fallback** — the owner asked for a hard offline guarantee.
    `dashboard_charts.js` is the only file that calls `new Chart()`, so those
    two pages are the only ones that need it, and the library loads
    synchronously before `dashboard_charts.js` so `typeof Chart` is defined
    when `boot()` runs. The `if (typeof Chart === 'undefined')` guard stays as
    the safety net: a missing library leaves the server-rendered empty states
    up instead of crashing the page. `verify_offline.py` was written to enforce
    all of this, including that the file is served byte-for-byte — ⚠ **it is
    absent from the tree as of 2026-11-01**, so nothing currently checks it.
    The other two external references are **decorative and already have a
    local primary**: the login background uses local `cpsc_bg.jpg` (the
    Unsplash URL is the layer *under* it) and the sidebar logo uses local
    `cpsc_logo.png` (Wikimedia is only the `onerror` fallback). So the app as
    a whole needs **no network at all**.
  - **A trigger's panel must exist BEFORE the script that binds it (owner
    call 2026-10-18).** `filter-panel.js` looks the panel up by the trigger's
    `aria-controls`, so the panel has to be in the DOM when the binder runs.
    The panels were emitted AFTER the script tag, so the first pass found no
    panel — and the funnel did nothing when clicked. The panels now sit before
    `dashboard_charts.js`. A `verify_filter_bindings.py` script was written to
    assert that order on the **rendered** page — ⚠ **it is not in the tree as of
    2026-11-01**; the order is currently upheld only by reading the template.
  - **Claim a bound flag only AFTER the element is in hand.** The binder used
    to set `data-trigger-bound` / `data-panel-bound` *before* looking the
    panel up, so a trigger whose panel had not been parsed yet was flagged and
    then abandoned — and the later pass skipped it. That is the whole class
    of bug: **look the target up first, then claim it.** The same rule applies
    to every "bind once" flag in this codebase.
  - **Templates are CRLF. Keep them that way.** A macro block inserted with
    plain LF, and a surgical replace that left a lone CR, produced a MIXED
    file — which is how the panel calls ended up glued onto the `tojson` line.
    When you write a template from Python, detect the line ending
    (`"\r\n" if "\r\n" in src else "\n"`) and preserve it; when a bulk script
    touches many templates, normalise them all to CRLF and check the result
    with `CRLF == total \n`. The six print sheets are the historical
    exception (pure LF in HEAD) — leave them alone unless you are editing
    them.
  - **Cache-busting `?v=` goes AFTER the closing paren AND outside `{{ }}`.**
    The only valid form, already used by `glass-theme.css`, is
    `{{ url_for('static', filename='js/x.js') }}?v=4`. Putting it inside
    `url_for(...)` makes it a third argument; putting it inside `{{ }}` is
    invalid Jinja and **500s the page**. Both mistakes were made and both were
    caught only by a render test, never by reading the diff.
  - **A hand-written JS scanner needs regex-literal detection.** `.replace(/"/g,
    '&quot;')` contains a quote inside a *regex*; without handling it the
    scanner treats it as a string opener and silently swallows the rest of the
    file. Comments must also be checked before quotes, or an apostrophe in a
    `// ...` comment does the same.
  - **Check what a verifier actually asserts before trusting red or green.**
    `verify_plain_card.py` asserts a `.chart-box-plain` rule that exists in
    neither HEAD nor the worktree — a verifier for an abandoned design, not a
    regression. A guard that cries wolf gets ignored, which is worse than none.
  - **Emoji → sprite icons (2026-10-17).** `i-clock`, `i-empty` and `i-alert`
    were added to `action-icons.js` and the dashboard empty states, printer
    buttons and product warning now use inline SVG. **Standalone print sheets
    are excluded on purpose** (`pr_print`, `delivery_iar_print`,
    `inventory_print`, `withdraw_print`, `return_print`,
    `reports_compare_print`) because they load no sprite — adding the script to
    a paper sheet would put a `<use>` reference on the printout.
  - **Donut = Active / Pending / Rejected, never "Not active" (owner call
    2026-10-17).** Three real account states (`Approved_By` 1 / 0-NULL / 2), so
    the queue is legible at a glance; an "everything else" bucket told the
    reader nothing. Colours deliberately match the PR stages — green / amber /
    red. **The legend is the control surface:** clicking a state moves the
    centre number and its caption to that state, and the centre plugin reads
    `value`/`label`/`tint` from `options.plugins.dashDonutCentre` rather than
    hardcoding Active. A faint `USER_GHOST` track keeps a 100%-Active ring
    readable as a proportion; the tooltip always shows the real count.
  - **Header filter cluster (both dashboards):** active-label + white refresh
    + funnel beside the bell (not in the toolbelt); shared `filter-panel.js`
    binds it with zero per-page code; label + pills render black.
    **⚠ SUPERSEDED ON THE ADMIN DASHBOARD (2026-10-18).** The filter control
    no longer lives in the page header: the label, the refresh button and the
    funnel all moved DOWN into the analytics cards the filter actually drives,
    and the admin header now keeps only the bell. The Staff dashboard still
    uses the old header cluster and ports later.
  - **The filter lives on the cards it filters (owner call 2026-10-18).** The
    admin dashboard carries the funnel in the card header of **PR by Stage**
    and **Withdrawn** — immediately BEFORE the `.card-count` filter-label
    pill, so the trigger and the value it produced sit together. A funnel
    means "this card is filterable": **Active Users, Inventory Snapshot and
    Recent Activity have none**, and neither does Top 10 (see below). The
    header cluster (label + refresh + funnel) is GONE from the admin header;
    only the bell is left.
  - **ONE PANEL PER SCOPE, and the scope is named by `aria-controls`.** There
    are TWO panels now — one for `pr`, one for `wd` — each rendered by the
    same Jinja macro, so the markup is written once. A funnel points at its
    own panel with `aria-controls="chart_filter_panel_pr"` (or `_wd`), and
    `filter-panel.js` looks the panel up by that id. **The macro takes
    `year_options` as an argument**: a Jinja macro sees only its own
    parameters and the globals, never the render context, so a context
    variable used inside one must be passed in or it renders empty.
  - **Top 10 Withdrawn Products RIDES ON THE WITHDRAWN FILTER (owner call
    2026-10-18).** It has no funnel of its own; the Withdrawn card's filter
    drives it, and its pill shows the Withdrawn label with the tooltip
    "Filtered by the Withdrawn filter". The backend agrees:
    `_admin_top_items(...)` is called with `bounded=True` and the **wd**
    scope's start/end, so the ranking obeys exactly the window the label
    claims. (It was briefly an all-time, unfiltered card with a muted "All
    Time" pill — that was correct under the old shared-filter model, and was
    changed back when the scopes became independent. If you ever make Top 10
    period-bound again, the pill must follow the active label AND the query
    must be bounded — a label that disagrees with the data is a lie.)
  - **The Chart Filters panel is ONE body-level card, placed by script
    (owner call 2026-10-18).** It used to be `position:absolute` inside the
    header's `.filter-wrap`. It is now `#chart_filter_panel_<scope>` inside
    `#chart-filter-form`, a **direct child of `<body>`**, and
    `filter-panel.js` measures the clicked funnel and sets `left`/`top` on a
    `position:fixed` panel (right-aligned to the funnel, clamped to the
    viewport, and repositioned on scroll/resize). Two reasons this is body
    level and not per-card:
    (1) a panel nested in a card subtree inherits that card's stacking
    context and can slice behind later content;
    (2) duplicating the panel into each card would give it two elements with
    the same `id="filter_mode_input"`, and `filter-panel.js` reads that id with
    `getElementById` — so the second card's form would drive the first
    card's inputs. **One panel, many triggers.**
    The fixed-position override is SCOPED to `.filter-overlay-form` in
    `admin_dashboard.css` on purpose: the shared `.filter-panel` rule in
    `modals.css` still serves the Staff dashboard, which still uses the old
    `.filter-wrap` + absolute panel.
  - **`filter-panel.js` binds TWO patterns, and BOTH must keep working.**
    (1) **LEGACY** — the module list pages and the Staff dashboard: each
    `.filter-wrap` holds a funnel `.filter-btn` and a `.filter-panel`
    absolutely positioned inside that wrap, so the script only toggles `.open`.
    (2) **SCRIPT-PLACED** — the admin analytics cards, as above. A past pass
    replaced (1) with (2) and **silently killed the filter dropdown on all 16
    list pages**, including the whole Staff set, because every test only ever
    rendered `/admin_dashboard`. `verify_filter_bindings.py` was written as the
    guard: it checks that every `.filter-btn` in every template is reachable
    through one of the two paths, and that the JS binds both. ⚠ **It is absent
    from the tree as of 2026-11-01** — until it is restored, a filter change
    needs a manual check on one legacy list page AND `admin_dashboard`.
  - **The pop-out must stay ATTACHED to its funnel (owner call 2026-10-18).**
    The panel is placed below the funnel, right-aligned with it, 8px away. If
    it does not fit below it flips above — but ONLY when it fits there. If it
    fits neither way it is **capped and scrolls internally**, never detached.
    The earlier fallback pinned a too-tall panel to the bottom of the viewport,
    which left it floating in the middle of the screen and "in front" of
    everything; the owner caught it on screen.
  - **A card header holds at most two right-hand items, so group them.**
    `.card-header` is `justify-content: space-between`: with three children
    (h3, funnel, pill) the funnel would drift into the middle of the card.
    The funnel and the pill therefore live inside `.card-header-side`
    (`display:flex; gap:10px; flex:0 0 auto`), the same wrapper Top 10 uses
    for its pill and drill-down link. `.card-header h3 { min-width: 0 }` lets
    a long title wrap instead of squeezing the pill out.
- **Skeleton contract:** `1200ms`, login-only via server `?welcome=1`
  (`show` class first-paint, flag cleaned by `replaceState`); sidebar lives
  outside `#main-dashboard-content` so nav never fades or animates.
- **Toasts:** server flashes + client `showToast()` twin (same card markup,
  category → `i-check`/`i-x`/`i-bell` + circled tint); flash text is
  emoji-free. One `#toast-container`-scoped block in `modals.css` beats all
  per-page duplicates. Interactive layer: GET-only interceptor, ~850ms
  delayed submit/nav for filter/search/refresh (POSTs never intercepted).
- **Form submits + flashes (hard-won):** NEVER `fetch`-POST a flash +
  redirect form — fetch follows the redirect internally and consumes the
  flash queue, so the visible navigation shows no toast (killed PR saves
  twice). Use native submit; keep the disabled ⏳ button for double-guard.
- **Pending-only edits:** PR/User/Withdraw/Return all edit Pending records
  only (server re-checks status in-transaction). V1 = header + qty/condition
  on the same line set (no add/remove); identity fields frozen (numbers,
  links). Return revalidation excludes the edited record from the
  already-returned SUM; withdraw qty can't drop below already-returned.
  Unserviceable auto-approve preserved on edit. RBAC: only User edit is
  admin-only. Picker lists returnable-only (issued − already > 0).
- **Delete = Pending-only + own-admin-password gate:** trash (`i-trash`)
  buttons render Admin-only on Pending rows (PR/IAR/Withdraw/Return/User/
  Product); confirm modal → password modal (`auth-box`, `autocomplete=
  new-password`) → native POST; routes re-check role + `BINARY` password +
  status + children (`pr_items`/`iar_items`/`withdraw_items`/`return_items`
  cascade; catalog/history/users-with-records blocked, self-delete blocked).
  Approved records stay immutable history. Zero new hover CSS (global
  red-Cancel + `btn-confirm-go` green already win).
- **Filters:** anchored panel = relative wrap + absolute card + `.open` toggle + native mini-form; Start/End dates where applicable; Cancel + green Apply + Clear link; count badge = result rows (dot when empty); dashboard chart exception (no rows → active-count). Backend ranges validated (never future, from ≤ to).
- **Bell:** `crud_notifications` single source; rows link filtered; own-voice labels; no Welcome (username + role pill + avatar). The bell is bound by `static/js/filter-panel.js` (`toggleNotif` / `bindNotifs`, `data-notif-bound`, Escape + outside-click close) — **any sheet rendering `.notif-bell` must load that script**, which is exactly what the two Settings sheets were missing until 2026-11-02. The header `.user-avatar` is wrapped in `<a class="user-avatar-link">` on every admin and staff sheet, pointing at that role's Settings page (Admin → `admin_settings`, Staff → `staff_settings`); the link is inline-flex/40px so the header geometry does not move, and there must be exactly one per sheet.
- **Print family:** standalone sheet, `@page` portrait, screen toolbar hidden
  on paper, repeating `thead`, same-tab + `history.back()` Close (no
  `target="_blank"` anywhere). PR (meta-free official doc, fixed VIOS
  signatory), merged multi-fund (per-row fund, screen-only trace strip),
  IAR (photo-mirror + signatory baselines), 20-row Withdrawal Slip
  (`CPSC-SUP-F015`), filter-aware Inventory List, Return Slip (IAR skeleton,
  no doc-code strip).
- **Reports pages (2026-11-02).** Six screen templates + one print sheet, and
  they follow the frozen rules above rather than inventing a look.
  - **Hub = one grouped card grid, not a table of links:** Transaction
    Registers (PR · IAR · RIS/Withdraw · Return), Stock Reports (Inventory ·
    Stock Movement Ledger), Performance (the comparative card), then the
    Record Lookup box. Cards reuse existing sprites (`#k-pr`, `#k-iar`,
    `#k-withdraw`, `#k-return`, `#n-inventory`, `#k-check`, `#n-reports`) —
    no new glyph was drawn. `HUB_GROUPS` in `core/report_specs.py` is the source,
    so a card cannot point at a kind that does not exist (asserted in tests).
  - **A register reuses the LEGACY filter pattern,** `.filter-wrap` +
    `.filter-btn` + `.filter-panel` (the panel rule lives in
    `modals.css:744–767`), bound by `filter-panel.js` with zero per-page JS.
    Do **not** port the body-level script-placed panel here: that pattern
    exists for the dashboard's two independent scopes, and a reports page has
    one scope.
  - **The Range select is the only thing that enables From/To.** Default is
    This Year; `static/js/reports_filters.js` toggles `[data-custom-range]` on
    `[data-range-select]` change, and the **server ignores `date_from`/
    `date_to` unless `range=custom`** — a stale pair can never silently win.
    An impossible custom range falls back to the default window, flashes
    why, and refuses to print (see §3).
    **The script must clear `is-disabled` from the `.filter-field` CHILDREN,
    not only from the row (fixed 2026-11-02).** Both registers render
    `class="filter-field{% if range_key != 'custom' %} is-disabled{% endif %}"`,
    and `reports_extra.css` gives `.filter-field.is-disabled`
    `pointer-events: none`. Toggling the row alone left the date inputs enabled
    (`disabled=false`) but unclickable — the reported "can't pick or type a
    date after choosing Custom range". Verified in headless Edge: default →
    `pointer-events:none`, Custom → `auto`, back to default → `none`.
    `tests/test_reports.CustomRangeToggleTests` guards the class removal.
    `reports_filters.js` is at `?v=2` on both registers (it was `?v=1`).
  - **Every register carries a period pill and a KPI strip,** and
    `active_filter_count` is 0 at the untouched default. Without the pill a
    printed register and its screen can disagree about their own window.
  - **Register page order is system default (2026-11-02):** Header → KPI
    strip → search/action toolbar → records table. The strip is
    `.report-kpi-grid` of `.metric-card`s — the EARLIER `.summary-strip`
    markup is gone (its CSS block was deleted, not just unused). KPI cards
    must stay visually identical to the dashboards: same classes, 44px
    `.metric-badge`, 24px `.kpi-icon` from `kpi-icons.js` (added to the
    register `<head>`), `badge-<tone>`, `metric-sub` caption. Measured live,
    a dashboard card and a register card return byte-identical computed
    styles.
  - **The back button sits directly AFTER Refresh** on every report page
    (register, dossier, comparative), uses `#i-back` and
    `url_for('reports_hub', menu=1)`, and is titled "Back to Reports Menu".
    It is the ONLY way to clear the resume state; do not move it before
    Refresh and do not point it at `/reports` without `menu=1`, or the hub
    will bounce the user straight back to the report they just left.
  - **The horizontal scrollbar is mirrored above the table (2026-11-02).**
    `.rpt-table-card` sets `overflow: visible`; the inner `.rpt-table-scroll`
    keeps `overflow-x:auto`, and a sticky `.rpt-scroll-mirror` (with
    `.rpt-scroll-spacer` at `table.scrollWidth`) is bound two-way by
    `static/js/reports_table_scroll.js` — the native bottom bar still works,
    but the reader never has to scroll a long register to the last row to
    pan sideways. The script measures `--rpt-mirror-top` from the sticky
    header, activates the mirror only when the table really overflows
    (`is-active`), and re-measures on resize / `fonts.ready` /
    `ResizeObserver`. All rules are scoped to `.rpt-table-card`, so the
    comparative tables (and their compare modal body) are unaffected.
    `table { min-width: 1100px }` still means a narrow window scrolls — the
    mirror makes that reachable, it does not remove it.
  - **Missing badge classes render as bare text.** `admin_reports.css` /
    `staff_reports.css` define none of `.badge-received`,
    `.badge-incomplete`, `.badge-issued`, `.status-in-stock/-low-stock/
    -out-of-stock` or `.chip-partial/-complete` — `reports_extra.css` owns
    them, exactly like the dashboard snapshot's status badges. Adding an IAR
    or inventory column without the class is the documented snapshot trap.
  - **`reports_extra.css` is linked as its own `<link>` with `?v=2` OUTSIDE
    `{{ }}`** (`...css') }}?v=2`, bumped 2026-11-02 for the KPI + mirror
    rules). `action-icons.js` moved to `?v=5` on the report sheets for
    `i-back`; `reports_table_scroll.js` loads at `?v=1` on the registers only.
    No other template's `?v=` moved, and none was edited to make room.
  - **`table { min-width: 1100px }` in both reports stylesheets means the
    Stock Movement Ledger scrolls horizontally at 1280px by design** (its
    inner `.table-card` owns `overflow-x:auto`). Never "fix" that by
    shrinking fonts, and never narrow `min-width` for one register.
  - **One shared print sheet renders all six registers**
    (`Templates/reports_register_print.html`): `.doc-head`, `.meta-grid`
    (Report · Period · Total records · Generated on · Generated by · Filters
    applied), `<colgroup>` sized from `columns|length`, repeating `thead`,
    tfoot totals, `.screen-bar` hidden in `@media print`. Deliberately not
    invented: document codes (`CPSC-SUP-…` belongs to the accountable slips),
    signatory blocks, letterhead claims. It loads **no sprite script** (same
    rule as every other print sheet).
  - **The record dossier prints through the four official sheets — there is
    no fifth print sheet.** `_build_dossier()` sets `print_url` to the
    existing `pr_print_view` / IAR / withdraw / return endpoints and
    `open_url` to the module list `?open=<id>`; `cpscOpenFromUrl()` only
    works on those four list routes, so a dossier link that points anywhere
    else silently does nothing.
  - **Compare Selected opens a modal, and that modal owns its chrome
    (owner request 2026-11-02).** The comparative pages load only
    `admin_reports.css` / `staff_reports.css`, and in this project
    `.modal-overlay` / `.modal-box` are defined **per page sheet** (the Staff
    shell defines neither) — so those two files carry the `.compare-modal`
    block. It is a body-level sibling of `.main-wrapper` (never inside a card
    subtree), `position: fixed` at `z-index: 9999`, shown by `.open`, so it
    cannot render on first paint. Close = footer Close + Esc + backdrop;
    Print = "Print Comparison" (same tab). **Never turn the button back into
    a GET navigation** — that is what pushed the merged ledger down to the
    bottom of the page.
  - **`reports_compare.js` is cache-busted on the comparative pages only**
    (`?v=2`, 2026-11-02). No other template loads it, so no other `?v=` moved.
- **Report table scroll contract (2026-11-02, owner-driven).** The native
  bottom horizontal scrollbar is GONE; the mirror strip above the header is
  the only horizontal control, and the `<thead>` follows the page as it
  scrolls. Load-bearing pieces, all in `reports_extra.css` +
  `reports_table_scroll.js`:
  - `.rpt-table-scroll { overflow-x: clip; overflow-y: visible; }`. A clip
    container is **not** a scrollport, so `thead th { position: sticky; top:
    var(--rpt-sticky-top) }` resolves against `.main-wrapper` — the same
    scrollport the page header and mirror use. `overflow-x: auto` or `hidden`
    would make the wrapper the sticky ancestor and bury the header.
  - Panning is `table.style.transform = 'translateX(-Npx)'`, clamped to
    `scrollWidth - clientWidth`, driven by the mirrored bar's `scrollLeft`.
    **Never** set `wrap.scrollLeft` in the clip branch; there is nothing to
    scroll.
  - `reports_table_scroll.js` writes `--rpt-mirror-top` on the mirror and
    `--rpt-sticky-top` on the wrapper (`base + 24` while the mirror is
    active, `base` when it is not), where `base` is measured from
    `.top-header` and `.main-wrapper` — never hardcode a pixel offset.
  - `@supports not (overflow: clip)` keeps the legacy two-bar path
    (`wrap.scrollLeft`); there the header cannot stick to the page, but
    horizontal access still works. Do not delete the fallback.
  - The contract covers all six registers, both comparative ledgers, the
    dossier **Line Items** card (`.dossier-card.is-scroll`) and the shared
    `_reports_compare_body.html`. The compare MODAL body keeps its own
    scrollport with `thead th { top: 0 }`.
  - **The comparative pages never loaded `reports_extra.css`** until
    2026-11-02, so the wrapper computed `overflow: visible` and the mirror
    was inert. Both now link it (`?v=3`); keep that link, or the contract
    silently disables itself on that page.
- **Hub icons are sprite references (2026-11-02).** `HUB_GROUPS` cards declare
  a glyph (`k-pr`, `k-iar`, `k-withdraw`, `k-return`, `n-inventory`,
  `k-movement`) and the template renders `<use href="#…">`, so the hub sheet
  MUST load `kpi-icons.js` (plus the other two sprites). Five cards were blank
  because it did not. `k-movement` is the opposed in/out arrows added for the
  Stock Movement Ledger card — it replaced `k-check`, which read as
  "verified", not "moved".
- **Inventory stock-movement modal (2026-11-02).** The Inventory Ledger has
  its OWN history surface, deliberately separate from the Reports register
  (same `get_stock_movement_rows()` query, different presentation):
  - Toolbar button `.btn-action.btn-history` (`#i-ledger`) inside
    `.filter-controls`, beside Print and the filter funnel.
  - Body-level `#stock-movements-modal` (sibling of `.main-wrapper`, fixed,
    `z-index: 9999`, `.open` to show) — never inside a card subtree.
  - `GET /inventory/stock-movements` (`inventory_stock_movements`) returns
    JSON `{ok, html, count, error}`. It answers **401 JSON** when the session
    expired, because a fetch cannot surface an HTML redirect. It renders
    `_inventory_stock_movements_body.html` with the FULL ledger (no period,
    no filters) and totals In/Out; never sums `balance_after`.
  - `stock_movements_modal.js` refetches on every open, renders loading /
    error / empty states, and closes on footer Close, Escape and backdrop.
  - `.sm-modal-body` is the scroll container; `.sm-table thead th` is
    `position: sticky; top: 0`, so the header follows the rows inside the
    modal.
  - Do **not** link the ledger to `/reports/stock-movement`, and do not
    merge the two endpoints: the report applies a period and prints, the
    ledger shows history in place.
- **System-wide module tables (2026-11-02).** The same contract, generalised
  under neutral names so module pages do not borrow the report scope:
  - `static/css/table_sticky.css` + `static/js/table_sticky_scroll.js`, both
    `?v=1`, linked once per module template. The stylesheet sits directly
    before `glass-theme.css`; the script sits last before `</body>`.
  - Markup per record table: card gets `table-scroll-card`; the
    `.table-scroll-mirror` (with `.table-scroll-spacer`) sits directly above
    `<div class="table-scroll-host" data-table-scroll>`, which closes
    directly after `</table>`. One host and one mirror per page.
  - `.table-card.table-scroll-card { overflow: visible }` is load-bearing —
    without it the card is the sticky ancestor and the header never pins.
    The host is `overflow-x: clip; overflow-y: visible`; do not swap either
    for `auto`/`hidden`.
  - The JS binds on `DOMContentLoaded`, claims `data-table-scroll-bound`
    only after it has found the table, mirror and spacer, and re-measures on
    resize, `fonts.ready`, `ResizeObserver` and `load`. Mirror `scroll`
    drives `translateX`; the `scrollLeft` path exists only under
    `@supports not (overflow: clip)`.
  - Modal item tables are CSS-only: `.pr-modal-body .item-table thead th`,
    `.delivery-modal-body .item-table thead th` and
    `.pr-modal-large .modal-body .item-table thead th` pin to `top: 0`,
    because those bodies already scroll. A new add-record modal must reuse
    one of those bodies (or add its own selector) — a table inside a
    non-scrolling body cannot pin.
  - The Staff dashboard's internal snapshot panel is covered by its own rule
    in `staff_dashboard.css`; the Admin dashboard keeps
    `.scroll-panel .data-table thead th`. Neither uses the wrapper.

## 5. Verification Protocol (every build)
- **Guard inventory (checked 2026-11-02):** the committed verifiers are
  `maintenance/VERIFY_Settings_Profile.py`, `maintenance/VERIFY_Reports.py` and
  `maintenance/VERIFY_Inventory_Movements.py`.
  `verify_no_dup_keys.py`, `verify_offline.py`, `verify_filter_bindings.py` and
  `verify_plain_card.py` are referenced in §4 but are **not in the
  repository** — every mention below is marked ⚠. Do not report a build as
  "guarded" on the strength of a script that is not there.
- `python -m py_compile <touched .py>` · `node --check <touched .js>` ·
  div open/close balance on every touched template · live render via
  `test_client` (login admin/123) for new routes · `Ctrl+Shift+R` after CSS.
- **Run `python -m unittest discover -s tests` after ANY change here**
  (stdlib `unittest`, no pytest — the demo machine is offline). **309 tests.**
  The major groups: 12 startup-script tests (`tests/test_startup_scripts.py`:
  the App.py/`run_production.py` command-line detection and what it must NOT
  match, the live port probe, the stop path's taskkill `/F` + wait, the
  "unmanaged listener is a failure" case, launch-after-stop order with
  `cwd=PROJECT_ROOT`, the App.py guard running before `app.run`, LF/compile
  hygiene), 33 user-status tests (`tests/test_user_status.py`: the four
  `Approved_By` codes, each transition's current-state guard, the login gate,
  the filter bucket, the three routes (POST-only, password checked before the
  write, self-deactivate refused, role-gated), the 5-card page chrome, the two
  dialogs and their `.btn-modal-cancel` / `.btn-confirm-go` parity with the
  delete flow, the JS handlers, CRLF, and the dark slate overrides), 32
  dashboard tests (`tests/test_analytics_filters.py`:
  period resolution, week bucketing, multi-year labels, the per-scope split,
  Top-10 period binding, and the Recent Activity period/type resolver + card
  chrome), 42 reports tests (range
  resolver, totals, spec integrity, summary icon/tone presentation, hub-card
  sprites, the route map, `_safe_report_resume` accept/refuse cases, template
  CRLF hygiene, the KPI-first + back-button template order, the shared compare
  body, the sticky-header/clip-pan contract, the custom-range toggle clearing
  `.filter-field.is-disabled`), 15 audit-viewer tests
  (`tests/test_audit_viewer.py`: route guard, read-only handler, filter
  allowlist, friendly labels, template chrome), 18 CSV tests
  (`tests/test_report_csv.py`: formatting, formula guard, all six specs, route
  contract, export button), 28 module-audit tests
  (`tests/test_module_audit.py`: area allowlist and path isolation, the
  retired `users` area answering 400, staff `hide_auth`, the 401/400 endpoint
  guards, both roles' IP visibility, report kind → area mapping, the modal
  wiring on 14 templates, the Admin-only sidebar entry on every Admin sheet,
  and the fixed-layout `<colgroup>` contract), 9
  inventory-movement tests
  (own endpoint, JSON 401, body-level modal wiring, pinned header CSS,
  separation from the Reports register), 18 system-table tests
  (`tests/test_table_sticky.py`: the shared CSS/JS contract, the bound-flag
  order, all 13 module templates opting in exactly once, CRLF, the wrapper
  closing directly after `</table>`, link/script placement, the Staff dashboard
  snapshot rule), 11 pagination tests (`tests/test_pagination.py`: clamping,
  accepted sizes, All mode, the zero-row case, filter-preserving links, the
  size dropdown round-trip, the page window and the full-set badge total),
  4 header-chrome tests (`tests/test_header_nav.py`: the avatar link on all 25
  sheets pointing at the role's Settings page, exactly one per sheet, CRLF,
  and that every template rendering `notif-bell` also loads
  `js/filter-panel.js`), 44 dark-mode tests (`tests/test_dark_mode.py`: layer
  wiring + version parity across all 26 app sheets and 2 auth pages, the
  print/error exclusions, the toggle on both Settings sheets and its position
  outside every form, every selector scoped, freeze-safety, the auth surfaces,
  the skeleton variant, the creation-dialog hover rules, the Staff-only chips,
  the JS `var()` state tokens and script cache-busts, the chart palette on both
  dashboards and the modal-interior overrides). The
  connection diagnostics add 4 tests (1045 names
  the setup script, 2003 names XAMPP, `check_connection()` never raises, and
  the login remedy is in `App.py`). The remainder are medium-hardening tests.
  Add a test before changing `_admin_scope_period`, `_admin_period_counts`,
  `_admin_activity_filter`, `report_specs.resolve_range`,
  `_safe_report_resume`, `pagination.paginate`, the header chrome or the
  `/reports` route table.
- **After editing a template, restart `python App.py`.** With `FLASK_DEBUG`
  off, Jinja caches templates and the change will not appear.
- **Settings / profile changes: run `python maintenance\VERIFY_Settings_Profile.py`**
  against a running server. 52 assertions cover render, both saves, `fullname`
  sync, the structural role freeze, duplicate username, contact validation,
  PNG accept / `.txt` reject / a 9 MB accept / an 11 MB reject naming the cap,
  old-file cleanup on replace and remove, header propagation to other pages,
  the settings allowlist (a stray key must not persist) and the password flow.
  It snapshots and restores every row **and the original avatar file's bytes**
  — keep both properties when extending it, and never point it at a database
  you cannot restore. (It used to restore only the DB column, so its upload
  step deleted the real photo off disk. Fixed 2026-11-01; that is why the file
  restore check exists.)
- **Reports changes: run `python maintenance\VERIFY_Reports.py`** against a running
  server (`python App.py`) and a live MySQL. 164 checks, **all read-only GETs**,
  so it needs no snapshot/restore step — but that also means it proves the
  surface, not the maths. It covers: anonymous → 302 `/login`; Admin and Staff
  hub (cards, groups, lookup form, Reports pill `active`); all six registers
  (200, exact `<h1>` title, KPI metric cards with a sprite glyph and tone,
  KPI strip ABOVE the toolbar, back button directly after Refresh, period
  pill, print button, filter panel, mirror + `reports_table_scroll.js`);
  **resume semantics** (a register/dossier/comparative visit is remembered,
  `/reports` redirects back to it, `?menu=1` renders the menu and the next
  `/reports` stays on the menu — both roles); the dossier's own
  Back-to-Reports link; all six print sheets (period label,
  `Generated by: … (role)`, `Total records:`, `.screen-bar`, `@media print`,
  `table-header-group`, system footer); unknown kind → 404;
  `/reports/comparative` and `/reports/comparative/print` still resolving to
  the old endpoints; an inverted custom range (used, past dates, so it is not
  rejected as *future*) → warning + print redirect; an empty custom range
  (1990) → empty state with `range=all` offered; real PR / IAR / RIS / Return
  numbers resolving to the right dossier, and an unmatched one to the
  no-match note; the compare modal (hook present, nothing merged on a plain
  visit, two real ids → JSON table with GRAND TOTAL, one id → refusal,
  anonymous → **401 JSON**, staff → 200, and a bookmarked `?ids=` still
  rendering inline).
- **Inventory movement modal changes: run
  `python maintenance\VERIFY_Inventory_Movements.py`** (57 read-only checks).
  It covers the two route guards (anonymous `/admin/inventory` and
  `/inventory` → 302), the fragment's **401 JSON** for an expired session,
  both inventory sheets (toolbar button inside `.filter-controls`, `#i-ledger`,
  CSS + JS links, body-level modal, `data-fragment-url`), staff → admin ledger
  still 302, the fragment's `count` matched against `SELECT COUNT(*) FROM
  stock_movements`, the totals footer, the empty state, absence of report
  chrome, staff reading the same ledger, `/reports/stock-movement` still
  rendering separately, hub sprite glyphs on both hubs, and the clip-pan CSS/JS
  contract.
- **The running server must be THE one that has your edits.** A verifier run
  once failed every KPI check because TWO `python App.py` processes were
  alive; the stale one owned port 5000 and served pre-change markup while
  the file on disk was correct. `netstat -ano | grep ":5000"` can show only
  `TIME_WAIT` rows and still miss the listener, so do not trust it alone:
  list `Win32_Process -Filter "Name='python.exe'"` command lines, kill BOTH
  stale `App.py` PIDs, then start one server and prove it by grepping the
  served page for the new marker (`report-kpi-grid`) before believing a red
  run.
  **Windows lets BOTH processes bind 127.0.0.1:5000 (SO_REUSEADDR), so the
  restart appears to work and nothing changes (2026-11-13).** Closing the
  browser and starting `python App.py` again added a second listener; the
  screenshot still showed the pre-change Users page because requests landed
  on yesterday's process. `netstat -ano` printed no `LISTENING` row at all
  (only `TIME_WAIT` client entries), so the process list is the authority:
  two `python.exe` rows, one from the previous day. Kill **both** by PID,
  start one, then log in with a cookie jar and assert the new markers over
  HTTP — a restart is not evidence on its own. The routine is now
  `python scripts\start_local.py` (stop, then start) and
  `python scripts\stop_local.py` (stop only); `App.py` itself refuses to bind
  while port 5000 answers, and `tests/test_startup_scripts.py` (12) pins the
  detection, the probe and the launch order. Two limits worth knowing: the
  detection matches the script name in `CommandLine`, so a server launched
  under a renamed copy is invisible to the stopper, and the guard cannot see a
  server bound on another port.
- **Browser pass for reports — what it can and cannot prove.** The in-app
  browser reports `visibilityState=hidden`, so `take_screenshot` fails with
  `NATIVE_BROWSER_VIEWPORT_UNAVAILABLE`; the 2026-11-02 pass therefore used
  `take_snapshot` plus `evaluate_script` (computed styles, `getBoundingClientRect`,
  `scrollWidth` vs `clientWidth`). That is enough for "the panel is absolute
  and attached", "badges are painted", "no page overflow", and the filter
  round-trip — **not** for a pixel-level look. Say so rather than claiming a
  visual sign-off. Also: submitting the login form via MCP `click`/`Enter`
  silently did nothing; `document.querySelector('form').requestSubmit()`
  through `evaluate_script` is the working path.
- **When the in-app browser cannot render, probe with headless Edge.** For the
  2026-11-02 Inventory modal the app HTML was saved after a real login, a
  `<base href="http://127.0.0.1:5000/">` was injected, `window.fetch` was
  stubbed with the live fragment JSON, and the measurement script wrote its
  result into `<title>` (`msedge --headless=new --dump-dom
  --virtual-time-budget=6000`). It proved: `.sm-modal` fixed at
  `z-index: 9999`, the box dead-centre, 83 rows, `83 records`, the `thead` at
  the same offset before and after `scrollTop = 260`, Escape and backdrop
  close. Scroll events/transforms are asynchronous — read the transform only
  in a later task, never in the same handler that set it.
- **Staff settings sheet (`/staff/settings`) — check these four every time.**
  (1) anonymous → 302 `/login`; (2) Admin → 302 `/admin/settings`; (3) Staff →
  200 and the Settings pill carries `active`; (4) a save from that page lands
  back on `/staff/settings` (not `staff_dashboard`). The write endpoints are
  the admin ones, so a save that redirects elsewhere means `_settings_home()`
  regressed. Also open Change Password and **measure** it: the overlay must
  compute `position: fixed` with `z-index: 9999` and the box must be centred
  (`(left + right) / 2 == innerWidth / 2`). An inline `position: static` means
  the modal-overlay rules are missing from the page's CSS again. Snapshot and restore the touched `users` row when testing by hand —
  the staff demo account is shared.
- Behavioral rules: never crash a dashboard (safe defaults), flash + redirect
  on invalid input, crafted-URL guards on all merge/print endpoints.
- Never commit/push unless explicitly asked. Never delete records to "fix"
  display issues. Wipe policy: transactions only, keep `users` + `products`.

## 6. Key References
- Routes: `/pr`, `/pr/print/<id>`, `/pr/print_merged`, `/pr/import` (modal +
  validate-first POST + split-preview + confirm; template download),
  `/delivery/*` (IAR),
  `/withdraw`, `/withdraw/print/<id>`, `/returns`, `/returns/print/<id>`,
  `/inventory`, `/inventory/print`, `/inventory/stock-movements` (JSON
  fragment for the ledger's own Stock Movement History modal — 401 JSON on an
  expired session; NOT the Reports register), `/admin/*`, `/api/settings`,
  `/admin/settings` (settings card only), `/staff/settings` (Staff shell,
  profile card only — presentation-only, posts to the admin endpoints),
  `/admin/settings/profile`
  (own text fields), `/admin/settings/profile/photo` (avatar upload/remove),
  `/settings/change-password` (logout → Forgot Password),
  `/reports` (hub — renders the menu, or redirects to the remembered report
  screen; `/reports?menu=1` always renders the menu and clears that memory),
  `/reports/<kind>` (register: `pr` · `iar` · `withdraw` · `return` ·
  `inventory` · `stock-movement`), `/reports/<kind>/print` (shared A4 sheet),
  `/reports/<kind>/export` (CSV of the full filtered set; same
  `_report_context`, `paginate_rows=False`),
  `/reports/record?q=…` (dossier lookup; `?kind=&id=` skips the lookup),
  `/reports/comparative/compare?ids=…` (JSON body for the Compare Selected
  modal; 401 JSON when the session expires, never an HTML redirect),
  `/admin/audit` (read-only Admin audit viewer; the paged full log),
  `/audit/events?area=&period=` (JSON modal body for every working module;
  401 JSON when the session expires, 400 for an unknown area — including the
  retired `users` area, so Staff cannot read admin user-management events;
  Staff lose the IP column and the `auth.%` family),
  `/admin/reports/comparative`, `/reports/comparative` (Admin + Staff).
  Static rules outrank the `<kind>` converter, so `comparative` and `record`
  still resolve — held by a route-map test in `tests/test_reports.py`.
- Import (live: PR only) — openpyxl `.xlsx` templates, validate-all-first zero-writes,
  `source` column backfill (`Encoded` default, `Imported` badge; workflow
  ENUMs untouched), imported PRs land `Pending/Pending` for the normal flow.
  PR import is LIVE (`crud_pr_import.py` + preview token store, one-shot).
  No inventory import (decision: imports without history are meaningless —
  stock enters only via the PR → IAR flow).
- Core CRUD: `crud_pr` (numbering, duplicates, `set_po_status`),
  `crud_delivery` (IAR-native + aliases), `crud_inventory`, `crud_withdrawal`,
  `crud_returns`, `crud_products` (delete guards), `crud_users`, `crud_settings`,
  `crud_reports` (per-PR requested/delivered/outstanding/%, read-only).
- Palette: sidebar `#f7f0e8` · active `#e1f3fe→#cbebfe` · accent `#53c5f1` ·
  header `#aae0f7` · body `#eaf3f8` · navy `#0d47a1`.
- Clean slate — USE THE SCRIPT FILES (never hand-SQL, the Temp one-off
  skipped the stock zeroing and left phantom quantities once):
  keep-variant `python maintenance/PR_Delivery_Inventory_Withdraw_Return_Record_Clean.py`
  (transactions wiped, `users` + `products` kept, product stock zeroed so no
  ghost quantities survive, retained products deactivated `is_active=0` so the
  ledger renders empty and re-wakes on the next IAR approval, counters reset) or
  full-reset `python maintenance/Database_Cleanup.py` (also clears `products`).
  No orphan sweep lives in the keep-script (post-deactivation every retained
  row looks like a draft — a sweep there would eat the catalog); litter is
  prevented at the source by the PR-delete GC below.
  Retained actives render as Out of Stock by design (ledger `is_active=1` gate).
- PR delete garbage-collects orphan drafts (2026-10-15): `delete_purchase_request`
  snapshots line `product_id`s, then `_delete_orphan_draft()` each
  (draft-only + 6-table zero-reference gate, same transaction). Established /
  history products can never match. Success flash reports the sweep count.
- Final-stage queue (see SESSION for plan + decisions): per-PR remaining
  views → fund-per-line DONE 2026-10-15 (family/batch dropped as unneeded) →
  reports hub **DONE 2026-11-02** (six registers + hub + dossier + one shared
  print sheet; see §3) → report pagination DONE (H3, screen-only
  `core/pagination.py` + `_pager.html`) → **approved 2026-11-02:** always-on PR
  fulfilment for fully approved PRs, the read-only Admin Audit Log
  (`/admin/audit`; reached from the dedicated Admin sidebar entry, and from
  the per-module modal footer's Admin-only "Open full audit log" link),
  CSV export on the six
  registers, dashboard activity filters and product-save wording. **Per-module
  audit modal DONE 2026-11-03** (see the START HERE block). **Dark mode
  DONE 2026-11-06** (all 26 app sheets + auth pages, per-browser persistence;
  the Staff rollout shipped the same day). **Removed by
  the owner — never build:** scheduled reports, charts inside reports, and
  moving Import out of the PR module.
