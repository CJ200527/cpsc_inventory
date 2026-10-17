# AGENTS.md — Session-Proof Operating Guide (CPSC Inventory, Prototype 2)

> Read this file first in every fresh session. It encodes every rule, default,
> and hard-won lesson so context is never lost. Plan mode = read-only
> (no edits, no shell writes); build mode = edits allowed with verification.

## 1. Environment
- **Working dir:** `C:\Users\user\OneDrive\Desktop\BSIT 3A 1ST SEM\IM 103 - ADVANCE DATABASE SYSTEM 2\CPSC INVENTORY FRESH`
- **Python:** 3.14 via `python` (never `python3` — that alias is 3.12).
- **Run:** `python App.py` → `http://127.0.0.1:5000` → `/login`.
- **MySQL:** start via **XAMPP Control Panel**. Background/shell server launches
  get reaped (once mid-`CREATE`, leaving an orphan frm — dropped and recovered).
  Credentials: root / no password / `production_inventory_db` (env-overridable).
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
- **Header filter cluster (both dashboards):** active-label + white refresh
  + funnel beside the bell (not in the toolbelt); shared `filter-panel.js`
  binds it with zero per-page code; label + pills render black.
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
