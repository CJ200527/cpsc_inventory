# AGENTS.md — Session-Proof Operating Guide (CPSC Inventory, Prototype 2)

> Read this file first in every fresh session. It encodes every rule, default,
> and hard-won lesson so context is never lost. Plan mode = read-only
> (no edits, no shell writes); build mode = edits allowed with verification.

> **START HERE (2026-10-18 handover, owner end of day).**
> - **OPEN BUG, uncommitted, not yet fixed:** with a By Year range applied
>   (e.g. `Years 2017 -> 2025`) the **PR chart shows no y-axis values** and the
>   **Withdrawn chart renders completely blank**. Both are fine on the default
>   `This Year` view. Leading suspect is the `flex: 1` + `min-height: 0` collapse
>   documented in §4, or stale browser JS despite `?v=2`. Read the
>   "HANDOVER" entry at the end of `SESSION_2026-09-26.md` FIRST - it has the
>   exact repro, the screenshots' symptoms, and a one-shot browser script to
>   separate the causes. The owner is also unhappy with the filter panel's shape
>   generally; ask what they want before extending it.
> - **Nothing is committed** (31 modified + 3 untracked files on top of
>   `091900c`).
> - **The database holds demo seed data.** Run
>   `python Tables\UNSEED_Dashboard_Demo_Data.py` before the real demo/defence.

## 1. Environment
- **Working dir:** `C:\Users\user\OneDrive\Desktop\BSIT 3A 1ST SEM\IM 103 - ADVANCE DATABASE SYSTEM 2\CPSC INVENTORY FRESH`
- **Python:** 3.14 via `python` (never `python3` — that alias is 3.12).
- **Run:** `python App.py` → `http://127.0.0.1:5000` → `/login`.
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
  The tail of `C:\xampp\mysql\data\CETWEN.err` always names the real reason.
  **Do not `Stop-Process` mysqld while the suites need it** — each kill leaves
  an unclean shutdown, and InnoDB then has to do crash recovery on the next
  start, which looks exactly like a hang.
- **Logins:** admin / Staff / Cj — all password `123`.
- **Passwords are plaintext.** Werkzeug hashing was fully removed on purpose.
  Never re-add it. `__pycache__` staleness once re-hashed passwords — always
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
- **Settings thresholds = read-time only.** `get_reorder_thresholds()` /
  `effective_reorder_for()` (category overrides Global, unknown → Global).
  Consumers: inventory summary/items, bell, picker snapshot. Never UPDATE
  `products.reorder_level`; safe defaults keep dashboards alive.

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
  `admin_settings.css`); its bar is left-aligned + hidden until dirty.
  Popup header glyphs: 22px solid green/red (never white-on-pale).
- **Modals:** 520px decision shells, droplet entrance, no X buttons (explicit
  Cancel/Close footers), hidden-POST-form + JS opener pattern (never native
  `confirm()`).
- **View modals (all 4 modules, both roles):** 1320px boxes (`94vw` cap);
  header grids inherit modal size (never force 12px); button rows
  right-aligned with centered Print icon+word; money totals live once in the
  footer-left (IAR) and are never faked where no money exists (withdraw/return
  show none). Detail-heavy columns stay in See Details, not list tables.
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
  on all 18 app sheets + login/forgot. They are `<use>` references, so if the
  sprite lands after first paint the icons render as empty slots — and since
  `.sidebar` is frozen into a bitmap by the view-transition morph, a snapshot
  taken in that gap bakes the blanks in and the icons visibly pop back at the
  end of the navigation. Never move a sprite script back to the end of body,
  and never reintroduce `document.body.insertBefore` as the only host.
  **Icon sizing is owned by `action-icons.css` (2026-10-17):** that 2.1 KB file
  is the single home of `.act-icon` / `.nav-icon` / `.kpi-icon` sizing — every
  action button, sidebar icon and KPI glyph is sized by it. It is linked as its
  OWN `<link>` immediately before `modals.css` on all 20 templates. It was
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
  Stock Inventory / Others: Product · Report · Users · Settings (staff
  Others = Product · Report); Log Out pinned bottom. Uniform black icons +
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
  Users · Settings` (staff drops Users + Settings). 16 of 18 sheets had Product
  stranded under the INVENTORY heading and only the two pilot pages were right,
  which is exactly what read as "the nav panel is different on some pages".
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
  Users row = 4, Admin page only (Total blue `k-users`, Active green
  `k-check`, Pending amber `k-pending`, Rejected red `k-reject`);
  `Approved_By`: 1 active, 0/NULL pending, 2 rejected (no DDL);
  login admits `== 1` only; reject sets 2, re-approve restores.
  Badge = 44px box, 8px radius, 1px bordered,
  section tint; 24px glyph; centered icon + label-over-count + sub.
  Five-in-one-line grid (inventory: four); linked to filtered queues.
- **Demo-seed tooling (2026-10-17):** `Tables/SEED_Dashboard_Demo_Data.py` plants 13
  months of history so the analytics rows can be judged with real spread;
  `Tables/UNSEED_Dashboard_Demo_Data.py` puts the database back. Run SEED →
  review → UNSEED, and **always UNSEED before the real demo or the defense.**
  Rules that must not be broken:
  - SEED records `MAX(pk)` per table BEFORE inserting and writes
    `Tables/demo_seed_manifest.json` before the first write. UNSEED only ever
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
  - `Tables/backups/`, `*.sql` and the manifest are gitignored. Never commit a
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
    **⚠ OPEN — this rail and the blank Withdrawn card below are the owner's
    live complaint (2026-10-18) and are NOT yet fixed. See SESSION.**
  - **`flex: 1` inside an AUTO-HEIGHT column collapses to 0 (suspected cause of
    the blank analytics card).** `.chart-plot` is `flex: 1; min-height: 0`
    inside `.chart-box`, which is a *content-sized* flex column. Basis `0` plus
    `min-height: 0` can resolve the box to **zero height**; the
    `.chart-canvas-wrap` `min-height: 300px` then overflows and is clipped by
    `.chart-scroll-host { overflow-y: hidden }` — producing a card that renders
    nothing at all. Give the plot an explicit `min-height` (or `flex-basis:
    auto`) so it cannot collapse, and re-measure `getBoundingClientRect()` for
    `.chart-plot` / `.chart-scroll-host` / `.chart-canvas-wrap` / `.y-axis-rail`
    before guessing at any other cause.
  - **NEVER declare the same key twice in one object literal (owner call
    2026-10-17).** `drawPr`'s `options` carried `plugins` twice; JS resolves
    duplicates silently (last wins), which erased `legend:{display:false}` and
    the whole `tooltip` block. One invisible cause, two unrelated-looking
    symptoms: the canvas legend reappeared at its default `position:'top'`
    (a second legend) and the pinned-axis plugin was never registered (no scale
    numbers). **`node --check` cannot catch this** — it only parses. The
    `verify_no_dup_keys.py` guard exists for exactly this and is deliberately
    scoped to the chart/filter modules; it embeds a self-test that re-injects
    the original defect and asserts it is still detected.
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
    up instead of crashing the page. `verify_offline.py` enforces all of this,
    including that the file is served byte-for-byte.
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
    `dashboard_charts.js`. `verify_filter_bindings.py` asserts the order on the
    **rendered** page.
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
    rendered `/admin_dashboard`. `verify_filter_bindings.py` is the guard: it
    checks that every `.filter-btn` in every template is reachable through one
    of the two paths, and that the JS binds both.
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
- **Bell:** `crud_notifications` single source; rows link filtered; own-voice labels; no Welcome (username + role pill + avatar).
- **Print family:** standalone sheet, `@page` portrait, screen toolbar hidden
  on paper, repeating `thead`, same-tab + `history.back()` Close (no
  `target="_blank"` anywhere). PR (meta-free official doc, fixed VIOS
  signatory), merged multi-fund (per-row fund, screen-only trace strip),
  IAR (photo-mirror + signatory baselines), 20-row Withdrawal Slip
  (`CPSC-SUP-F015`), filter-aware Inventory List, Return Slip (IAR skeleton,
  no doc-code strip).

## 5. Verification Protocol (every build)
- `python -m py_compile <touched .py>` · `node --check <touched .js>` ·
  div open/close balance on every touched template · live render via
  `test_client` (login admin/123) for new routes · `Ctrl+Shift+R` after CSS.
- Behavioral rules: never crash a dashboard (safe defaults), flash + redirect
  on invalid input, crafted-URL guards on all merge/print endpoints.
- Never commit/push unless explicitly asked. Never delete records to "fix"
  display issues. Wipe policy: transactions only, keep `users` + `products`.

## 6. Key References
- Routes: `/pr`, `/pr/print/<id>`, `/pr/print_merged`, `/pr/import` (modal +
  validate-first POST + split-preview + confirm; template download),
  `/delivery/*` (IAR),
  `/withdraw`, `/withdraw/print/<id>`, `/returns`, `/returns/print/<id>`,
  `/inventory`, `/inventory/print`, `/admin/*`, `/api/settings`,
  `/reports` (role redirect), `/admin/reports/comparative`,
  `/reports/comparative` (Admin + Staff).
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
  keep-variant `python Tables/PR_Delivery_Inventory_Withdraw_Return_Record_Clean.py`
  (transactions wiped, `users` + `products` kept, product stock zeroed so no
  ghost quantities survive, retained products deactivated `is_active=0` so the
  ledger renders empty and re-wakes on the next IAR approval, counters reset) or
  full-reset `python Tables/Database_Cleanup.py` (also clears `products`).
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
  reports hub → visual overhaul → dark mode
  (persist via `theme_mode`).
