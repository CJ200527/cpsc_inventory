/* pr_logic.js — shared PR create/edit/view modal logic (Admin + Staff). Loaded after ui_helpers.js.

   WHAT THIS FILE DOES
     Everything that happens inside the Purchase Request pop-ups: build a new
     PR one item row at a time, import an Excel file, validate, submit, edit a
     Pending PR, open the read-only View modal, and confirm an
     approve / reject / delete decision.

   WHO CALLS IT
     Templates/Admin Dashboards/admin_pr_management.html and
     Templates/Staff Dashboards/staff_pr_management.html. Buttons in those
     pages call these functions by name (e.g. onclick="openAddModal()").

   FUNCTION MAP
     openAddModal ................ the Create PR button
     buildPrRow / addPrItemRow ... one item row in the create table
     prRowKey .................... the "same item" test used for duplicates
     validatePrRows .............. every rule that can block a save
     submitPrForm ................ native POST to /pr/add
     openEditPrModal ............. Pending-only edit modal
     openViewModal ............... read-only View modal + fulfilment table
     openPrConfirmModal .......... Approve / Reject confirmation

   CHANGE HERE
     * the "today" text filled into the header -> prNowStr()
     * what counts as a duplicate row          -> prRowKey()
     * the wording of the blocking messages    -> validatePrRows()
     * which buttons the View modal shows      -> openViewModal()

   WATCH OUT
     * Never replace the create/edit submit with fetch(). The server answers
       with a flash + redirect, and fetch would swallow both.
     * The `name=` attributes on the line inputs ARE the POST payload
       (item_name[], fund_source[], price[], quantity[], ...). Frozen.
     * Dark-mode colours must be var(--dk-..., fallback), never a bare JS
       colour, or the theme cannot repaint them live.
*/


        /* ===== CREATE PR — Master-Detail (Header + dynamic Line Items) ===== */
        /* CHANGE HERE: the local "now" text placed in the header when the
           Create modal opens. Format: YYYY-MM-DD HH:MM:SS. */
        function prNowStr() {
            const n = new Date();
            const p = x => String(x).padStart(2, '0');
            return `${n.getFullYear()}-${p(n.getMonth() + 1)}-${p(n.getDate())} ${p(n.getHours())}:${p(n.getMinutes())}:${p(n.getSeconds())}`;
        }
        function openAddModal() {
            document.getElementById('pr-items-body').innerHTML = '';
            // Locked header: live next PR number + exact current datetime (both readonly).
            const numEl = document.getElementById('pr-number-preview');
            numEl.value = '';
            numEl.placeholder = 'Loading...';
            fetch('/pr/get_next_number').then(r => r.json()).then(d => {
                if (d.pr_number) numEl.value = shortRefNum(d.pr_number);
                else numEl.placeholder = 'Auto-generated upon saving';
                syncFx21Labels('pr-form');
            }).catch(() => { numEl.placeholder = 'Auto-generated upon saving'; });
            const nowStr = prNowStr();
            document.getElementById('pr-date-requested').value = fmtPhDateTime(nowStr);
            document.getElementById('pr-date-requested-value').value = nowStr;
            syncFx21Labels('pr-form');
            addPrItemRow();
            updateGrandTotal();
            document.getElementById('add-modal').classList.remove('hidden');
        }
        function closeAddModal() { document.getElementById('add-modal').classList.add('hidden'); }

        /* ===== EXCEL IMPORT — paper-mirror .xlsx upload (validate-first; the whole file becomes ONE PR) ===== */
        function openImportModal() {
            var dateEl = document.getElementById('import-date');
            if (dateEl) {
                const n = new Date();
                const p = x => String(x).padStart(2, '0');
                const today = `${n.getFullYear()}-${p(n.getMonth() + 1)}-${p(n.getDate())}`;
                dateEl.max = today;
                if (!dateEl.value) dateEl.value = today;
            }
            document.getElementById('import-modal').classList.remove('hidden');
        }
        function closeImportModal() { document.getElementById('import-modal').classList.add('hidden'); }

        /* ===== EXCEL IMPORT PREVIEW — fetch upload (JSON, no redirect), native confirm =====
           Fetch here never touches flashes: the server answers JSON either way,
           and the state-changing Confirm stays a native POST (flash-safe). */
        function fmtPeso(n) {
            const v = Number(n || 0);
            return '\u20B1 ' + v.toLocaleString('en-PH', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
        }
        function showImportErrors(errors) {
            const box = document.getElementById('import-errors');
            box.innerHTML = '<strong>Import blocked — fix and re-upload:</strong><br>' +
                errors.map(e => '\u2022 ' + escHtml(e)).join('<br>');
            box.classList.remove('hidden');
        }
        function backToImportModal() {
            document.getElementById('import-preview-modal').classList.add('hidden');
            document.getElementById('import-modal').classList.remove('hidden');
        }
        async function submitImportForm(ev) {
            ev.preventDefault();
            const form = document.getElementById('import-form');
            const btn = form.querySelector('button[type="submit"]');
            const fileEl = document.getElementById('import-file');
            document.getElementById('import-errors').classList.add('hidden');
            if (!fileEl.files.length) { showImportErrors(['Choose an .xlsx file first.']); return false; }
            btn.disabled = true;
            const oldLabel = btn.innerHTML;
            btn.innerHTML = '\u23F3 Uploading...';
            try {
                const res = await fetch(form.action, { method: 'POST', body: new FormData(form) });
                const data = await res.json();
                if (!data.ok) { showImportErrors(data.errors || ['Import failed.']); return false; }
                const groups = data.groups || [];
                const totalItems = groups.reduce((n, g) => n + (g.items || []).length, 0);
                document.getElementById('import-preview-sub').textContent =
                    `1 Purchase Request \u00B7 ${groups.length} fund group${groups.length !== 1 ? 's' : ''} \u00B7 ${totalItems} item${totalItems !== 1 ? 's' : ''} \u00B7 Date: ${data.date_requested || 'today'} \u00B7 Status: Pending / Pending \u00B7 Origin: Imported`;
                document.getElementById('import-preview-body').innerHTML = groups.map(g => `
                    <div style="margin-bottom:18px;">
                        <div class="import-preview-group" style="font-size:14px;font-weight:700;color:#0d47a1;margin-bottom:8px;padding-bottom:6px;border-bottom:1px solid #e3f2fd;">${escHtml(g.fund)} \u2014 ${g.items.length} item${g.items.length !== 1 ? 's' : ''}</div>
                        <div style="overflow-x:auto;"><table class="item-table" style="min-width:720px;">
                            <thead><tr><th>#</th><th>Item</th><th>Category</th><th>Unit</th><th>Size</th><th>Specification</th><th style="text-align:right;">Price</th><th style="text-align:right;">Qty</th><th style="text-align:right;">Total</th></tr></thead>
                            <tbody>
                                ${g.items.map((it, i) => `
                                <tr>
                                    <td>${i + 1}</td>
                                    <td>${escHtml(it.item_name)}</td>
                                    <td>${escHtml(it.category)}</td>
                                    <td>${escHtml(it.unit)}</td>
                                    <td>${escHtml(it.size)}</td>
                                    <td>${escHtml(it.details || '\u2014')}</td>
                                    <td style="text-align:right;">${fmtPeso(it.price)}</td>
                                    <td style="text-align:right;">${it.quantity}</td>
                                    <td style="text-align:right;">${fmtPeso(it.price * it.quantity)}</td>
                                </tr>`).join('')}
                                <tr><td colspan="8" style="font-weight:700;">Fund subtotal</td><td style="text-align:right;font-weight:700;">${fmtPeso(g.total)}</td></tr>
                            </tbody>
                        </table></div>
                    </div>`).join('') +
                    `<div class="import-preview-total" style="text-align:right;font-size:14px;font-weight:700;color:#2e7d32;">Grand total (one PR): ${fmtPeso(data.grand_total)}</div>`;
                document.getElementById('import-preview-token').value = data.token;
                document.getElementById('import-modal').classList.add('hidden');
                document.getElementById('import-preview-modal').classList.remove('hidden');
            } catch (e) {
                showImportErrors(['Upload failed (network). Try again.']);
            } finally {
                btn.disabled = false;
                btn.innerHTML = oldLabel;
            }
            return false;
        }

        /* Rich catalog store (replaces the native datalist). */
        let catalogProducts = [];

        /* Loads the Master Catalog once per page view for the rich picker. */
        async function loadCatalogProducts() {
            try {
                const res = await fetch('/products/api/list');
                const data = await res.json();
                catalogProducts = data.products || [];
            } catch (e) { /* picker is optional — manual entry always works */ }
        }
        document.addEventListener('DOMContentLoaded', loadCatalogProducts);

        function escHtml(s){ return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }

        /* Filters the catalog by substring and renders the rich dropdown. */
        function showCatalogDropdown(input){
            const tr = input.closest('tr');
            const list = tr.querySelector('.custom-dropdown-list');
            if(!list) return;
            const q = input.value.trim().toLowerCase();
            // Alphabetical (case-insensitive) regardless of API/collation order.
            const hits = catalogProducts
                .filter(p => !q || (p.product_name || '').toLowerCase().includes(q))
                .sort((a, b) => String(a.product_name || '').localeCompare(String(b.product_name || ''), undefined, { sensitivity: 'base' }))
                .slice(0, 50);
            if(hits.length === 0){
                list.innerHTML = `<div class="custom-dropdown-empty">No match found. This will be saved as a new draft product.</div>`;
            } else {
                list.innerHTML = hits.map(p => {
                    const specs = [p.category, p.size, p.unit, p.details].filter(Boolean).join(' | ');
                    return `<div class="custom-dropdown-item" data-pi="${catalogProducts.indexOf(p)}" onmousedown="selectCatalogItem(this)">`
                        + `<span class="cd-text"><span class="cd-name">${escHtml(p.product_name)}</span>`
                        + `<span class="cd-specs">${escHtml(specs) || '&nbsp;'}</span></span>`
                        + `<span class="cd-price">₱ ${Number(p.price || 0).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2})}</span></div>`;
                }).join('');
            }
            list.classList.remove('hidden');
        }
        function hideCatalogDropdown(input){
            const tr = input.closest('tr');
            const list = tr.querySelector('.custom-dropdown-list');
            if(list) setTimeout(() => list.classList.add('hidden'), 150);
        }
        /* Duplicate guard: normalized composite key mirrors the backend
           _resolve_product_id identity (name+category+unit+size+details)
           PLUS per-row fund_source (same item on different funds is allowed).
           Blank names return null (required-field validation owns them). */
        function prRowKey(tr){
            const pick = sel => { const el = tr.querySelector(sel); return el ? (el.value || '').trim() : ''; };
            const name = pick('input[name="item_name[]"]').toLowerCase();
            if(!name) return null;
            const cat = (pick('select[name="category[]"]') || 'General').toLowerCase();
            const unit = (pick('input[name="unit[]"]') || 'pcs').toLowerCase();
            const size = (pick('input[name="size[]"]') || 'N/A').toLowerCase();
            const det = pick('input[name="details[]"]').toLowerCase();
            const fund = pick('input[name="fund_source[]"]').toLowerCase();
            return [name, cat, unit, size, det, fund].join('‖');
        }
        function findDuplicatePrRow(tbodyId, selfTr){
            const key = prRowKey(selfTr);
            if(!key) return null;
            const rows = document.querySelectorAll('#' + tbodyId + ' .pr-item-row');
            for(const tr of rows){
                if(tr === selfTr) continue;
                if(prRowKey(tr) === key) return tr;
            }
            return null;
        }
        /* Duplicate warning modal (replaces native alert()). Custom message
           supported for the submit-time gate; otherwise the default body text
           already rendered in #duplicateItemMessage is shown. */
        const DEFAULT_DUP_MSG = 'This product is already in your request. Please adjust the quantity of the existing item instead.';
        function showDuplicateItemModal(message){
            const msgEl = document.getElementById('duplicateItemMessage');
            const modal = document.getElementById('duplicateItemModal');
            if(msgEl) msgEl.textContent = message || DEFAULT_DUP_MSG;
            if(modal) modal.classList.remove('hidden');
        }
        function closeDuplicateItemModal(){
            const modal = document.getElementById('duplicateItemModal');
            if(modal) modal.classList.add('hidden');
        }
        document.addEventListener('DOMContentLoaded', function(){
            const btn = document.getElementById('duplicateItemConfirm');
            if(btn) btn.addEventListener('click', closeDuplicateItemModal);
        });
        /* Explicit rich pick: overwrite specs from catalog, then smart-lock. */
        function selectCatalogItem(el){
            const p = catalogProducts[parseInt(el.dataset.pi, 10)];
            const tr = el.closest('tr');
            const list = tr.querySelector('.custom-dropdown-list');
            if(list) list.classList.add('hidden');
            if(!p) return;
            // Abort before mutating: the picked product is already listed (same fund).
            const rowFund = (tr.querySelector('input[name="fund_source[]"]') || {}).value || '';
            const pickedKey = [p.product_name || '', p.category || 'General', p.unit || 'pcs', p.size || 'N/A', p.details || '', rowFund]
                .map(s => String(s).trim().toLowerCase()).join('‖');
            const tb = tr.closest('tbody');
            if(tb){
                for(const other of tb.querySelectorAll('.pr-item-row')){
                    if(other !== tr && prRowKey(other) === pickedKey){ showDuplicateItemModal(); return; }
                }
            }
            const input = tr.querySelector('input[name="item_name[]"]');
            input.value = p.product_name;
            tr.dataset.lastMatch = p.product_name;
            if (p.category && PR_CATEGORIES.includes(p.category)) tr.querySelector('select[name="category[]"]').value = p.category;
            tr.querySelector('input[name="unit[]"]').value = p.unit || '';
            tr.querySelector('input[name="size[]"]').value = p.size || '';
            tr.querySelector('input[name="details[]"]').value = p.details || '';
            tr.querySelector('input[name="price[]"]').value = (p.price === undefined || p.price === null) ? '' : p.price;
            calcPrRowTotal(tr.querySelector('input[name="price[]"]'));
            lockRowSpecs(tr, p);
        }

        /* Strict PR categories (also used by the future Return module). */
        const PR_CATEGORIES = ['Consumables', 'Tools', 'Equipment'];

        /* Exact catalog lookup for a typed item name (null = brand-new product).
           Case-insensitive: "bond paper" matches "Bond Paper" and locks it. */
        function matchCatalog(name) {
            if (!name) return null;
            const key = name.trim().toLowerCase();
            return catalogProducts.find(p => (p.product_name || '').toLowerCase() === key) || null;
        }

        /* Strict lock: ANY existing product picked from the dropdown (draft
           or established) instantly locks Category (HARD-disabled) plus
           Unit/Specification (readonly) — pr_items can never desync from
           products. Fields unlock only when the name is cleared for a
           brand-new typed item. PRICE and QTY ALWAYS STAY EDITABLE.
           Draft/new specs stay editable so typos can be fixed. */
        function lockRowSpecs(tr, match) {
            const catSel = tr.querySelector('select[name="category[]"]');
            const fields = ['unit[]', 'size[]', 'details[]']
                .map(n => tr.querySelector(`input[name="${n}"]`));
            const locked = !!match;
            fields.forEach(el => {
                el.readOnly = locked;
                /* Theme-aware: the fallback is the exact light grey this used
                   to hard-code, so light mode is unchanged. */
                el.style.backgroundColor = locked ? 'var(--dk-lock-bg, #e9ecef)' : '';
            });
            // Disabled selects cannot be touched at all (stronger than snap-back).
            // Values are restored to the POST payload by unlockCategoriesFor()
            // right before submit, since disabled fields are never submitted.
            catSel.disabled = locked;
            catSel.style.backgroundColor = locked ? 'var(--dk-lock-bg, #e9ecef)' : '';
            catSel.title = locked ? 'Category is locked: this is an established catalog product.' : '';
        }

        /* Failsafe: re-enable every Category select inside a form so its value
           is included when FormData is built (disabled fields are skipped). */
        function unlockCategoriesFor(formId) {
            document.querySelectorAll('#' + formId + ' select[name="category[]"]').forEach(sel => {
                sel.disabled = false;
            });
        }

        /* Item-name typing: match → backfill untouched fields + smart-lock;
           no match → clear stale catalog specs + unlock for a new product.
           The rich dropdown filters live on every keystroke. */
        function onPrItemNameInput(input) {
            const tr = input.closest('tr');
            const v = input.value.trim();
            const match = matchCatalog(v);
            const unitEl = tr.querySelector('input[name="unit[]"]');
            const sizeEl = tr.querySelector('input[name="size[]"]');
            const detEl = tr.querySelector('input[name="details[]"]');
            const priceEl = tr.querySelector('input[name="price[]"]');
            const catSel = tr.querySelector('select[name="category[]"]');
            if (!match) {
                // Only wipe specs when leaving a previously matched product;
                // otherwise preserve what the user already typed.
                if (tr.dataset.lastMatch) {
                    unitEl.value = ''; sizeEl.value = ''; detEl.value = ''; priceEl.value = '';
                    catSel.value = 'Consumables';
                    delete tr.dataset.lastMatch;
                    calcPrRowTotal(priceEl);
                }
                delete tr.dataset.dupWarned;
                lockRowSpecs(tr, null);
                hideCatalogDropdown(input);
                return;
            }
            tr.dataset.lastMatch = v;
            const untouched = [unitEl.value, sizeEl.value, detEl.value].every(s => (s || '').trim() === '')
                && (priceEl.value.trim() === '' || parseFloat(priceEl.value) === 0);
            if (untouched) {
                if (match.category && PR_CATEGORIES.includes(match.category)) catSel.value = match.category;
                unitEl.value = match.unit || '';
                sizeEl.value = match.size || '';
                detEl.value = match.details || '';
                priceEl.value = (match.price === undefined || match.price === null) ? '' : match.price;
                formatPriceInput(priceEl);
            }
            lockRowSpecs(tr, match);
            showCatalogDropdown(input);
            // Typed-name path: warn once per matched name if it duplicates a sibling row.
            const tb = tr.closest('tbody');
            if(tb && findDuplicatePrRow(tb.id, tr)){
                if(tr.dataset.dupWarned !== v.toLowerCase()){
                    tr.dataset.dupWarned = v.toLowerCase();
                    showDuplicateItemModal();
                }
            } else if(tr.dataset.dupWarned && tr.dataset.dupWarned !== v.toLowerCase()){
                delete tr.dataset.dupWarned;
            }
        }

        /* Builds one line-item row into the given tbody (optional prefill for Pending-edit). */
        function escAttr(s) { return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/"/g, '&quot;'); }
        function buildPrRow(tbodyId, item) {
            const tbody = document.getElementById(tbodyId);
            const tr = document.createElement('tr');
            tr.className = 'pr-item-row';
            const it = item || {};
            const cat = it.category || 'Consumables';
            const catOpts = PR_CATEGORIES.map(c => `<option value="${c}"${c === cat ? ' selected' : ''}>${c}</option>`).join('');
            const priceNum = (it.price === undefined || it.price === null || it.price === '') ? null : Number(String(it.price).replace(/,/g, ''));
            const priceVal = (priceNum === null || isNaN(priceNum)) ? '' : priceNum.toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});
            tr.innerHTML = `
                <td><div class="custom-dropdown-wrap fx21-field"><input type="text" name="item_name[]" class="effect-21" placeholder="Select or type new item" required autocomplete="off" value="${escAttr(it.name || '')}" oninput="onPrItemNameInput(this)" onfocus="showCatalogDropdown(this)" onblur="hideCatalogDropdown(this)"><span class="focus-border"><i></i></span><div class="custom-dropdown-list hidden"></div></div></td>
                <td><div class="fx21-field"><input type="text" name="fund_source[]" class="effect-21" placeholder="e.g. Fund 05" required autocomplete="off" list="fund-source-options" data-remember="fund-source-options" value="${escAttr(it.fund_source || it.fund || '')}" oninput="this.classList.toggle('has-content',this.value.trim()!=='')"><span class="focus-border"><i></i></span></div></td>
                <td><div class="fx21-field"><select name="category[]" class="effect-21" required>${catOpts}</select><span class="focus-border"><i></i></span></div></td>
                <td><div class="fx21-field"><input type="text" name="unit[]" class="effect-21" placeholder="pcs" autocomplete="off" list="unit-options" data-remember="unit-options" value="${escAttr(it.unit || '')}"><span class="focus-border"><i></i></span></div></td>
                <td><div class="fx21-field"><input type="text" name="size[]" class="effect-21" placeholder="Size" autocomplete="off" list="size-options" data-remember="size-options" value="${escAttr(it.size || '')}"><span class="focus-border"><i></i></span></div></td>
                <td><div class="fx21-field"><input type="text" name="details[]" class="effect-21" placeholder="Specification" autocomplete="off" value="${escAttr(it.details || '')}"><span class="focus-border"><i></i></span></div></td>
                <td><div class="fx21-field"><input type="text" name="price[]" class="effect-21" inputmode="decimal" placeholder="0.00" required value="${priceVal}" oninput="formatPriceInput(this)" onblur="finishPriceInput(this)"><span class="focus-border"><i></i></span></div></td>
                <td><div class="fx21-field"><input type="number" name="quantity[]" class="effect-21" value="${it.quantity || 1}" min="1" step="1" required oninput="calcPrRowTotal(this)"><span class="focus-border"><i></i></span></div></td>
                <td><input type="text" class="pr-row-total" value="0.00" readonly tabindex="-1"></td>
                <td><button type="button" class="btn-remove-row" onclick="removePrRow(this)"><svg class="act-icon" aria-hidden="true"><use href="#i-x"/></svg></button>
            `;
            tbody.appendChild(tr);
            calcPrRowTotal(tr.querySelector('input[name="price[]"]'));
        }
        /* Appends a blank line-item row: rich product picker + strict category select (JIT creation). */
        function addPrItemRow() { buildPrRow('pr-items-body', null); }
        /* Appends a pre-filled row inside the Pending-edit modal. */
        function addPrEditRow(item) { buildPrRow('pr-edit-items-body', item || null); }

        /* Live pesos formatting: thousand separators while typing, exactly
           2 decimals on blur. All readers strip commas before parseFloat. */
        function formatPriceInput(input){
            const raw=(input.value||'').replace(/,/g,'');
            if(raw.trim()===''){ calcPrRowTotal(input); return; }
            const parts=raw.split('.');
            if(parts.length>2){ input.value=raw.slice(0,-1); calcPrRowTotal(input); return; }
            let intPart=(parts[0]||'').replace(/[^0-9]/g,'').replace(/^0+(?=\d)/,'');
            if(intPart==='') intPart='0';
            let out=Number(intPart).toLocaleString('en-US');
            if(raw.indexOf('.')!==-1){ out+='.'+(parts[1]||'').replace(/[^0-9]/g,'').slice(0,2); }
            if(input.value!==out) input.value=out;
            calcPrRowTotal(input);
        }
        function finishPriceInput(input){
            const raw=(input.value||'').replace(/,/g,'').trim();
            if(raw==='') return;
            const n=parseFloat(raw);
            if(isNaN(n)) return;
            input.value=n.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
            calcPrRowTotal(input);
        }
        /* Auto-calculates the row total (Price x Quantity) on every keystroke. */
        function editIdsFor(input) {
            const tb = input.closest('tbody');
            return (tb && tb.id === 'pr-edit-items-body')
                ? { tbody: 'pr-edit-items-body', total: 'pr-edit-grand-total' }
                : { tbody: 'pr-items-body', total: 'pr-grand-total' };
        }
        function calcPrRowTotal(input) {
            const tr = input.closest('tr');
            const price = parseFloat((tr.querySelector('input[name="price[]"]').value || '').replace(/,/g, '')) || 0;
            const qty = parseInt(tr.querySelector('input[name="quantity[]"]').value) || 0;
            tr.querySelector('.pr-row-total').value = (price * qty).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});
            const ids = editIdsFor(input);
            updateGrandTotalFor(ids.tbody, ids.total);
        }

        /* Sums every row total and updates the footer grand-total readout in real time. */
        function updateGrandTotalFor(tbodyId, totalId) {
            let grand = 0;
            document.querySelectorAll('#' + tbodyId + ' .pr-row-total').forEach(el => {
                grand += parseFloat(el.value.replace(/,/g, '')) || 0;
            });
            const totalEl = document.getElementById(totalId);
            if (!totalEl) return;
            const txt = '₱ ' + grand.toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});
            if (totalEl.tagName === 'INPUT') totalEl.value = txt;
            else totalEl.textContent = txt;
        }
        function updateGrandTotal() { updateGrandTotalFor('pr-items-body', 'pr-grand-total'); }

        function removePrRow(btn) {
            const ids = editIdsFor(btn);
            btn.closest('tr').remove();
            updateGrandTotalFor(ids.tbody, ids.total);
        }

        /* Shared row validation for create + Pending-edit submits.
           CHANGE HERE: these four messages are the rules a user sees. The
           quantity rule (at least 1) and the price rule (0 or more) live here
           and are checked again by the server. */
        function validatePrRows(tbodyId) {
            const rows = document.querySelectorAll('#' + tbodyId + ' .pr-item-row');
            if (rows.length === 0) { alert('Please add at least one item.'); return false; }
            const seen = {};
            for (const [idx, tr] of [...rows].entries()) {
                const name = tr.querySelector('input[name="item_name[]"]').value.trim();
                const fundEl = tr.querySelector('input[name="fund_source[]"]');
                const fund = fundEl ? fundEl.value.trim() : '';
                const price = parseFloat((tr.querySelector('input[name="price[]"]').value || '').replace(/,/g, ''));
                const qty = parseInt(tr.querySelector('input[name="quantity[]"]').value);
                if (!name) { alert(`Row ${idx + 1}: Item Name is required.`); return false; }
                if (!fund) { alert(`Row ${idx + 1}: Fund Source is required. Type the fund for this item.`); if (fundEl) fundEl.focus(); return false; }
                if (isNaN(price) || price < 0) { alert(`Row ${idx + 1}: Price must be 0 or more.`); return false; }
                if (isNaN(qty) || qty < 1) { alert(`Row ${idx + 1}: Quantity must be at least 1.`); return false; }
                // Final gate: no two rows may resolve to the same product + fund.
                const key = prRowKey(tr);
                if (key) {
                    if (seen[key] !== undefined) { showDuplicateItemModal(`Rows ${seen[key] + 1} and ${idx + 1}: ${DEFAULT_DUP_MSG}`); return false; }
                    seen[key] = idx;
                }
            }
            rememberFundSources(tbodyId);
            return true;
        }

        /* Fund memory: every typed fund value is saved into the shared
           datalist so the next row / next PR offers it as a suggestion.
           Typing is still required — suggestions never auto-fill. */
        function rememberFundSources(tbodyId) {
            const dl = document.getElementById('fund-source-options');
            if (!dl) return;
            const known = new Set([...dl.querySelectorAll('option')].map(o => (o.value || '').trim().toLowerCase()));
            document.querySelectorAll('#' + tbodyId + ' input[name="fund_source[]"]').forEach(inp => {
                const v = (inp.value || '').trim();
                if (v && !known.has(v.toLowerCase())) {
                    known.add(v.toLowerCase());
                    const opt = document.createElement('option');
                    opt.value = v;
                    dl.appendChild(opt);
                }
            });
        }

        /* Collects Header + Item array and submits natively to the PR creation route
           (fetch would swallow the flash + redirect result — native submit displays it). */
        function submitPrForm(e) {
            if (!validatePrRows('pr-items-body')) { e.preventDefault(); return false; }
            unlockCategoriesFor('pr-form');
            // Strip display commas — backend float() takes clean decimals.
            document.querySelectorAll('#pr-items-body input[name="price[]"]').forEach(inp => { inp.value = (inp.value || '').replace(/,/g, ''); });
            const btn = document.getElementById('pr-submit-btn');
            btn.disabled = true;
            btn.innerHTML = '⏳ Submitting...';
            return true;
        }

        /* ===== PENDING-EDIT: prefill the edit modal (Approved PRs stay locked) ===== */
        let editingPrId = null;
        async function openEditPrModal(prId) {
            editingPrId = prId;
            const tbody = document.getElementById('pr-edit-items-body');
            tbody.innerHTML = '<tr><td colspan="10" style="text-align:center;padding:12px;color:#888;">Loading PR...</td></tr>';
            document.getElementById('edit-modal').classList.remove('hidden');
            try {
                const res = await fetch('/pr/details/' + prId);
                const data = await res.json();
                if (data.error) { tbody.innerHTML = `<tr><td colspan="10" style="text-align:center;color:#c62828;">${escHtml(data.error)}</td></tr>`; return; }
                if (data.header.status !== 'Pending') {
                    alert(`PR ${data.header.pr_number} is '${data.header.status}' and locked as an immutable record. Only Pending PRs can be edited.`);
                    closeEditPrModal();
                    return;
                }
                document.getElementById('edit-pr-number').value = shortRefNum(data.header.pr_number) || '';
                document.getElementById('edit-date-requested').value = fmtPhDateTime(data.header.date_requested);
                document.getElementById('edit-date-requested-value').value = data.header.date_requested || '';
                syncFx21Labels('pr-edit-form');
                tbody.innerHTML = '';
                (data.items || []).forEach(it => addPrEditRow({
                    name: it.item_name, fund_source: it.fund_source || it.fund || '', category: it.category, unit: it.unit,
                    size: it.size, details: it.details, price: it.price,
                    quantity: it.quantity
                }));
                if (!data.items || !data.items.length) addPrEditRow(null);
                // Same smart-lock check as typing: established specs lock, drafts stay open.
                tbody.querySelectorAll('.pr-item-row').forEach(tr => {
                    const nm = tr.querySelector('input[name="item_name[]"]').value.trim();
                    const m = matchCatalog(nm);
                    if (m) tr.dataset.lastMatch = nm;
                    lockRowSpecs(tr, m);
                });
                updateGrandTotalFor('pr-edit-items-body', 'pr-edit-grand-total');
            } catch (err) {
                tbody.innerHTML = '<tr><td colspan="10" style="text-align:center;color:#c62828;">Failed to load PR.</td></tr>';
            }
        }
        function closeEditPrModal() {
            document.getElementById('edit-modal').classList.add('hidden');
            editingPrId = null;
        }
        /* PENDING-EDIT submit: native POST so the flash + redirect result displays
           (fetch would swallow it — same bug class as create had). */
        function submitPrEditForm(e) {
            if (!editingPrId) return false;
            if (!validatePrRows('pr-edit-items-body')) { e.preventDefault(); return false; }
            unlockCategoriesFor('pr-edit-form');
            // Strip display commas — backend float() takes clean decimals.
            document.querySelectorAll('#pr-edit-items-body input[name="price[]"]').forEach(inp => { inp.value = (inp.value || '').replace(/,/g, ''); });
            const btn = document.getElementById('pr-edit-submit-btn');
            btn.disabled = true;
            btn.innerHTML = '⏳ Saving...';
            document.getElementById('pr-edit-form').action = '/pr/update/' + editingPrId;
            return true;
        }

        function fmtPeso(n){ return Number(n||0).toLocaleString('en-US', {minimumFractionDigits:2, maximumFractionDigits:2}); }
        /* Display twins of the ph_datetime / short_pr Jinja filters for modal
           chrome (numbers/dates shown short; machine values stay in hidden
           inputs so POST payloads never change shape). */
        function fmtPhDateTime(s){
            if(!s) return '—';
            const m=String(s).trim().match(/^(\d{4})-(\d{1,2})-(\d{1,2})(?:[ T](\d{1,2}):(\d{2})(?::(\d{2}))?)?/);
            if(!m) return String(s);
            const months=['January','February','March','April','May','June','July','August','September','October','November','December'];
            const mo=parseInt(m[2],10);
            if(mo<1||mo>12) return String(s);
            let h=parseInt(m[4]||'0',10);
            const ap=h>=12?'PM':'AM'; h=h%12||12;
            return `${months[mo-1]} ${parseInt(m[3],10)}, ${m[1]} | ${h}:${m[5]||'00'} ${ap}`;
        }
        /* effect-21: float the label of every filled header field. */
        function syncFx21Labels(formId){
            document.querySelectorAll('#' + formId + ' .effect-21').forEach(inp => {
                inp.classList.toggle('has-content', (inp.value || '').trim() !== '');
            });
        }
        function shortRefNum(s){
            s=String(s||'');
            if(s.indexOf('-')===-1) return s;
            const parts=s.split('-');
            const tail=(parts.pop()||'').trim();
            const head=(parts[0]||'').trim();
            if(!tail||!head) return s;
            return head+'-'+tail;
        }

        /* Read-only View modal. Fetches /pr/details/<id>, paints the header,
           the line table, and (for fully approved PRs) the fulfilment block. */
        function openViewModal(prId) {
            const content = document.getElementById('view-modal-content');
            content.innerHTML = 'Loading PR items...';
            document.getElementById('view-modal').classList.remove('hidden');
            var printBtn = document.getElementById('view-print-btn');
            if (printBtn) printBtn.href = '/pr/print/' + prId;

            fetch('/pr/details/' + prId)
                .then(res => res.json())
                .then(data => {
                    if (data.error) { content.textContent = data.error; return; }
                    document.getElementById('view-pr-number').innerText = shortRefNum(data.header.pr_number) + " Details";
                    /* Master header (read-only): col 1 = identity, col 2 =
                       Procurement / Status / Total Price (fund lives per row). */
                    let html = `<div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;background:#f8fcff;border:1px solid #e2f0fb;border-radius:8px;padding:12px;margin-bottom:12px;">`;
                    html += `<div><strong>PR Number:</strong> ${shortRefNum(data.header.pr_number)}</div>`;
                    html += `<div><strong>Procurement:</strong> <span class="badge badge-${((data.header.po_status || 'Pending') + '').toLowerCase()}">${data.header.po_status || 'Pending'}</span></div>`;
                    html += `<div><strong>Date Requested:</strong> ${fmtPhDateTime(data.header.date_requested)}</div>`;
                    html += `<div><strong>Status:</strong> <span class="badge badge-${(data.header.status || '').toLowerCase()}">${data.header.status}</span></div>`;
                    html += `<div><strong>Requested By:</strong> ${data.header.Firstname} ${data.header.Lastname} (${data.header.username})</div>`;
                    html += `<div><strong>Total Price:</strong> <span class="price-badge">₱ ${fmtPeso(data.header.total_price)}</span></div>`;
                    html += `</div>`;
                    /* Detail: full line-items table */
                    html += `<table class="item-table"><thead><tr><th>Item Name</th><th>Fund Source</th><th>Category</th><th>Unit</th><th>Specification</th><th>Size</th><th>Price (₱)</th><th>Qty</th><th>Total (₱)</th></tr></thead><tbody>`;
                    data.items.forEach(i => {
                        html += `<tr><td><strong>${i.item_name}</strong></td><td>${(i.fund_source || i.fund) || '—'}</td><td>${i.category || '-'}</td><td>${i.unit || '-'}</td><td>${i.details || '-'}</td><td>${i.size || '-'}</td><td>₱ ${fmtPeso(i.price)}</td><td>${i.quantity}</td><td>₱ ${fmtPeso(i.total_price)}</td></tr>`;
                    });
                    html += `</tbody></table>`;
                    /* Fulfillment scoreboard: per-line Asked / Arrived /
                       Missing + bar (same product on different funds stays
                       on separate lines). Fully approved PRs always show
                       the table (a zero row is a real answer: no IAR yet);
                       rejected PRs are closed history, pending PRs keep the
                       quiet pre-approval note. */
                    const ful = data.fulfillment || {};
                    const fulLines = ful.lines || [];
                    const fulTotals = ful.totals || {requested_qty: 0, delivered_qty: 0, outstanding_qty: 0, fulfillment_pct: 0};
                    const dirStatus = ((data.header.status || '') + '').trim();
                    const procStatus = (((data.header.po_status || 'Pending')) + '').trim();
                    const isRejected = dirStatus === 'Rejected' || procStatus === 'Rejected';
                    const isFullyApproved = dirStatus === 'Approved' && procStatus === 'Approved';
                    if (isRejected) {
                        html += `<div style="margin-top:12px;padding:8px 10px;background:#fdf6f6;border:1px solid #f3d7d7;border-radius:8px;font-size:12px;color:#8a4a4a;">This PR was rejected. It is kept as closed history, so no fulfilment progress is tracked.</div>`;
                    } else if (!isFullyApproved) {
                        html += `<div style="margin-top:12px;padding:8px 10px;background:#f8fcff;border:1px solid #e2f0fb;border-radius:8px;font-size:12px;color:#54677a;">No deliveries yet — fulfillment will appear here once this PR is fully approved and an IAR receives items.</div>`;
                    } else {
                        if (!(fulTotals.delivered_qty > 0)) {
                            html += `<div style="margin-top:12px;padding:8px 10px;background:#fffaf0;border:1px solid #f6e3bd;border-radius:8px;font-size:12px;color:#8a6420;">No IAR received yet — every line below is still outstanding.</div>`;
                        }
                        html += `<h4 style="margin:16px 0 8px;font-size:13px;color:#0d233a;">Fulfillment — Requested vs Delivered</h4>`;
                        html += `<table class="item-table fulfill-table"><thead><tr><th>Item Name</th><th>Fund Source</th><th>Requested</th><th>Delivered</th><th>Outstanding</th><th>Fulfillment</th></tr></thead><tbody>`;
                        if (!fulLines.length) {
                            html += `<tr><td colspan="6" style="text-align:center;color:#6b7d8f;">This PR has no line items to track.</td></tr>`;
                        }
                        fulLines.forEach(f => {
                            const rc = f.outstanding_qty > 0 ? '#c62828' : '#2e7d32';
                            html += `<tr><td><strong>${f.item_name}</strong></td><td>${f.fund_source}</td><td style="text-align:center;">${f.requested_qty}</td><td style="text-align:center;">${f.delivered_qty}</td><td style="text-align:center;font-weight:700;color:${rc};">${f.outstanding_qty}</td><td><div class="fulfill-wrap" title="${f.fulfillment_pct}% fulfilled"><div class="fulfill-bar"><div class="fulfill-fill" style="width:${Math.min(100, f.fulfillment_pct)}%;"></div></div><span class="fulfill-pct">${f.fulfillment_pct}%</span></div></td></tr>`;
                        });
                        if (fulLines.length) {
                            html += `<tr><td colspan="2" style="text-align:right;font-weight:700;">TOTAL =</td><td style="text-align:center;font-weight:700;">${fulTotals.requested_qty}</td><td style="text-align:center;font-weight:700;">${fulTotals.delivered_qty}</td><td style="text-align:center;font-weight:700;">${fulTotals.outstanding_qty}</td><td><div class="fulfill-wrap" title="${fulTotals.fulfillment_pct}% fulfilled"><div class="fulfill-bar"><div class="fulfill-fill" style="width:${Math.min(100, fulTotals.fulfillment_pct)}%;"></div></div><span class="fulfill-pct">${fulTotals.fulfillment_pct}%</span></div></td></tr>`;
                        }
                        html += `</tbody></table>`;
                    }
                    content.innerHTML = html;
                });
        }
        function closeViewModal() { document.getElementById('view-modal').classList.add('hidden'); }

        /* PR decision confirm modal (director + procurement, one reusable shell).
           Approve explains the two-stage chain; Confirm posts the hidden form. */
        var PR_CONFIRM = {
            approve: { title: 'Approve PR?', sub: 'Director decision',
                msg: 'Approving this only approves the PR so that you can merge-print it. It will require another approval once the PR is cleared in Procurement before it can proceed to IAR.',
                btn: 'Confirm', color: '', icon: 'i-check', url: function (id) { return '/admin/pr/approve/' + id; } },
            reject: { title: 'Are you sure you want to reject this PR?', sub: 'Director decision',
                msg: 'Rejecting locks this PR as rejected history. It can never be approved, printed for transmittal, or received afterwards.',
                btn: 'Confirm', color: '', icon: 'i-disapprove', url: function (id) { return '/admin/pr/reject/' + id; } },
            po_approve: { title: 'Clear PR in Procurement?', sub: 'Procurement-office decision',
                msg: 'This records that the procurement office approved the PR. It becomes eligible for IAR creation (Receive IAR).',
                btn: 'Confirm', color: '', icon: 'i-check', url: function (id) { return '/admin/pr/po_approve/' + id; } },
            po_reject: { title: 'Are you sure you want to reject this PR in Procurement?', sub: 'Procurement-office decision',
                msg: 'The PR keeps its director approval as history but is locked out of merge-print and can never enter IAR creation.',
                btn: 'Confirm', color: '', icon: 'i-disapprove', url: function (id) { return '/admin/pr/po_reject/' + id; } }
        };
        var pendingPrAction = null, pendingPrId = null;
        function openPrConfirmModal(action, prId, prNumber) {
            var cfg = PR_CONFIRM[action];
            if (!cfg) return;
            pendingPrAction = action; pendingPrId = prId;
            document.getElementById('pr-confirm-title').innerText = cfg.title;
            document.getElementById('pr-confirm-sub').innerText = cfg.sub;
            document.getElementById('pr-confirm-number').innerText = prNumber || ('PR-' + prId);
            document.getElementById('pr-confirm-message').innerText = cfg.msg;
            var icon = document.getElementById('pr-confirm-icon');
            if (icon) {
                icon.innerHTML = '<svg class="act-icon" aria-hidden="true"><use href="#' + cfg.icon + '"/></svg>';
                var isApprove = action.indexOf('reject') === -1;
                icon.style.background = isApprove
                    ? 'var(--dk-icon-ok-bg, #e8f5e9)' : 'var(--dk-icon-bad-bg, #fdecea)';
                icon.style.borderColor = isApprove
                    ? 'var(--dk-icon-ok-bd, #c8e6c9)' : 'var(--dk-icon-bad-bd, #f5c6cb)';
                icon.style.color = isApprove
                    ? 'var(--dk-icon-ok-fg, #2e7d32)' : 'var(--dk-icon-bad-fg, #c62828)';
            }
            var btn = document.getElementById('pr-confirm-btn');
            if (btn) {
                btn.innerHTML = '<svg class="act-icon" aria-hidden="true"><use href="#' + cfg.icon + '"/></svg> ' + cfg.btn;
                btn.style.background = cfg.color;
                btn.disabled = false; btn.style.opacity = ''; btn.style.pointerEvents = '';
            }
            document.getElementById('pr-confirm-modal').classList.remove('hidden');
        }
        function closePrConfirmModal() {
            document.getElementById('pr-confirm-modal').classList.add('hidden');
            pendingPrAction = null; pendingPrId = null;
        }
        function confirmPrDecision() {
            if (!pendingPrAction || !pendingPrId) return;
            var cfg = PR_CONFIRM[pendingPrAction];
            var form = document.getElementById('pr-confirm-form');
            form.action = cfg.url(pendingPrId);
            form.submit();
        }

        /* Merged-print selection: mergeable-only checkboxes + counter button. */
        function refreshMergeBtn() {
            var btn = document.getElementById('merge-print-btn');
            if (!btn) return;
            var ids = Array.prototype.map.call(
                document.querySelectorAll('.merge-check:checked'),
                function (c) { return c.value; });
            btn.innerHTML = '<svg class="act-icon" aria-hidden="true"><use href="#i-print"/></svg> Print Merged (' + ids.length + ')';
            if (ids.length >= 2) {
                btn.href = '/pr/print_merged?ids=' + ids.join(',');
                btn.classList.remove('is-disabled');
            } else {
                btn.href = '#';
                btn.classList.add('is-disabled');
            }
        }
        document.addEventListener('change', function (e) {
            if (e.target && e.target.id === 'merge-check-all') {
                document.querySelectorAll('.merge-check').forEach(function (c) { c.checked = e.target.checked; });
                refreshMergeBtn();
            } else if (e.target && e.target.classList && e.target.classList.contains('merge-check')) {
                var all = document.querySelectorAll('.merge-check');
                var checked = document.querySelectorAll('.merge-check:checked');
                var head = document.getElementById('merge-check-all');
                if (head) head.checked = all.length > 0 && checked.length === all.length;
                refreshMergeBtn();
            }
        });

        /* ===== PR DELETE — confirm modal, then admin-password gate (native POST) ===== */
        let deletePrId = null;
        function openDeletePrModal(prId, prNumber) {
            deletePrId = prId;
            document.getElementById('delete-pr-number-text').textContent = prNumber || ('PR-' + prId);
            document.getElementById('delete-pr-modal').classList.remove('hidden');
        }
        function closeDeletePrModal() {
            deletePrId = null;
            document.getElementById('delete-pr-modal').classList.add('hidden');
        }
        function confirmDeletePr() {
            if (!deletePrId) return;
            document.getElementById('delete-pr-password-number-text').textContent =
                document.getElementById('delete-pr-number-text').textContent;
            document.getElementById('delete-pr-password').value = '';
            document.getElementById('delete-pr-form').action = '/admin/pr/delete/' + deletePrId;
            document.getElementById('delete-pr-modal').classList.add('hidden');
            document.getElementById('delete-pr-password-modal').classList.remove('hidden');
            setTimeout(function () { document.getElementById('delete-pr-password').focus(); }, 60);
        }
        function backToDeletePrModal() {
            document.getElementById('delete-pr-password-modal').classList.add('hidden');
            if (deletePrId) document.getElementById('delete-pr-modal').classList.remove('hidden');
        }
    