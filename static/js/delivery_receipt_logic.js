/* delivery_receipt_logic.js — the Deliveries (DR) tab of the Receive module.
   Loaded AFTER delivery_logic.js on both IAR sheets, so it reuses that file's
   helpers (fmtPeso / escHtml / shortDelNum / notifyErr / todayLocal) instead
   of keeping a second copy.

   WHAT THIS FILE DOES
     * switchIarTab ....... flips Deliveries <-> Acceptance without a reload
     * openDRModal ......... "Record Delivery" (dual-approved PR -> DR, no stock)
     * loadDRRemaining ..... fills the DR item table from /delivery-receipt/remaining
     * validateDRForm ...... every rule that can block Record Delivery
     * openDRViewModal ..... read-only DR modal
     * acceptDelivery ...... jumps to the IAR form pre-filled from that DR
     * DR delete (Admin) ... confirm + admin-password, mirroring the IAR flow

   CHANGE HERE
     * the DR blocking rules -> validateDRForm
     * the tab switching / URL sync -> switchIarTab

   WATCH OUT
     * A DR moves NO stock. Only IAR approval credits inventory.
     * The `name=` attributes on the DR form are the POST payload frozen in
       App.create_delivery_receipt_action. Do not rename them.
     * Delivered quantity is capped by what the PR still has outstanding
       (ordered - already delivered), never by the IAR.
*/

/* ---- tab switcher ------------------------------------------------------
   The inactive panel is display:none at load, so staggerUnveil() never armed
   it (it skips hidden elements). Showing it must therefore plant the final
   opacity/transform by hand, or it stays invisible forever. */
function switchIarTab(which){
    var dr = document.getElementById('iar-tab-dr');
    var iar = document.getElementById('iar-tab-iar');
    var drBtn = document.getElementById('iar-tab-btn-dr');
    var iarBtn = document.getElementById('iar-tab-btn-iar');
    if(!dr || !iar) return;
    var showDR = which !== 'iar';
    [dr, iar].forEach(function(p){
        if(!p) return;
        p.classList.add('hidden');
        p.style.opacity = '';
        p.style.transform = '';
        p.style.animation = '';
    });
    var panel = showDR ? dr : iar;
    panel.classList.remove('hidden');
    panel.style.opacity = '1';
    panel.style.transform = 'none';
    [drBtn, iarBtn].forEach(function(b){
        if(!b) return;
        b.classList.remove('btn-add-primary', 'icon-btn');
        b.classList.add('icon-btn');
        b.setAttribute('aria-selected', 'false');
    });
    var btn = showDR ? drBtn : iarBtn;
    if(btn){
        btn.classList.remove('icon-btn');
        btn.classList.add('btn-add-primary');
        btn.setAttribute('aria-selected', 'true');
    }
    try{
        var url = new URL(window.location.href);
        url.searchParams.set('tab', showDR ? 'dr' : 'iar');
        history.replaceState(null, '', url.toString());
    }catch(e){}
    /* The sticky-table script measured both hosts while one was hidden, so a
       resize pass is what re-attaches the mirror to the panel just shown. */
    try{ window.dispatchEvent(new Event('resize')); }catch(e){}
    placeIarAuditButton(showDR ? 'dr' : 'iar');
}

/* The module audit entry is ONE node for the whole page; it follows the
   visible tab so it can sit immediately before the filter funnel, exactly
   like every other module page's toolbar. */
function placeIarAuditButton(which){
    var btn = document.getElementById('iar-audit-btn');
    var panel = document.getElementById(which === 'iar' ? 'iar-tab-iar' : 'iar-tab-dr');
    if(!btn || !panel) return;
    var host = panel.querySelector('.filter-controls');
    if(!host) return;
    var wrap = host.querySelector('.filter-wrap');
    if(wrap){ host.insertBefore(btn, wrap); }
    else if(host.firstChild){ host.insertBefore(btn, host.firstChild); }
    else { host.appendChild(btn); }
}

/* ---- DR smart PR dropdown --------------------------------------------- */
function drPRDropdownData(){
    var sel = document.getElementById('dr-pr-select');
    if(!sel) return [];
    return Array.prototype.slice.call(sel.options).filter(function(o){
        return o.value;
    }).map(function(o){
        return {
            id: o.value,
            pr: o.dataset.pr || o.text,
            req: o.dataset.req || '',
            status: o.dataset.status || '',
            total: parseFloat(o.dataset.total || 0)
        };
    });
}
function renderDRPRDropdown(hits){
    var list = document.getElementById('dr-pr-dropdown-list');
    if(!list) return;
    var noRes = document.getElementById('dr-pr-no-results');
    if(!hits.length){
        list.innerHTML = '<div class="custom-dropdown-empty">No matching PRs.</div>';
        if(noRes) noRes.classList.remove('hidden');
    } else {
        if(noRes) noRes.classList.add('hidden');
        list.innerHTML = hits.map(function(p){
            var sub = [p.status, p.req].filter(Boolean).map(escHtml).join(' | ');
            return '<div class="custom-dropdown-item" data-pid="' + p.id + '" data-pr="' + escHtml(p.pr) + '" onmousedown="selectDRPRItem(this)">'
                + '<span class="cd-text"><span class="cd-name">' + escHtml(shortDelNum(p.pr)) + '</span>'
                + '<span class="cd-specs">' + (sub || '&nbsp;') + '</span></span>'
                + '<span class="cd-price">₱ ' + Number(p.total || 0).toLocaleString('en-US', {minimumFractionDigits:2, maximumFractionDigits:2}) + '</span></div>';
        }).join('');
    }
    list.classList.remove('hidden');
}
function filterDRPRDropdown(input){
    var q = (input.value || '').trim().toLowerCase();
    renderDRPRDropdown(drPRDropdownData().filter(function(p){
        return !q || (p.pr + ' ' + p.req + ' ' + p.status).toLowerCase().indexOf(q) !== -1;
    }).slice(0, 50));
}
function showDRPRDropdown(input){
    if(input && input.readOnly) return;
    renderDRPRDropdown(drPRDropdownData().slice(0, 50));
}
function hideDRPRDropdown(input){
    var list = document.getElementById('dr-pr-dropdown-list');
    if(list) setTimeout(function(){ list.classList.add('hidden'); }, 150);
}
function selectDRPRItem(el){
    var list = document.getElementById('dr-pr-dropdown-list');
    if(list) list.classList.add('hidden');
    var input = document.getElementById('dr-pr-smart-search');
    var hidden = document.getElementById('dr-pr-id-hidden');
    if(input){
        input.value = el.dataset.pr || '';
        input.classList.toggle('has-content', (input.value || '').trim() !== '');
    }
    if(hidden) hidden.value = el.dataset.pid || '';
    var noRes = document.getElementById('dr-pr-no-results');
    if(noRes) noRes.classList.add('hidden');
    if(el.dataset.pid) loadDRRemaining(el.dataset.pid);
}

/* ---- create / edit modal ----------------------------------------------
   One modal serves both jobs. openDRModal() always resets it to CREATE mode
   first, so an edit can never leak into the next Record Delivery; then
   editDelivery() re-arms it with the saved DR. */
var drNextNumberDefault = '';

function setDRPRLocked(locked){
    var sIn = document.getElementById('dr-pr-smart-search');
    if(!sIn) return;
    sIn.readOnly = !!locked;
    sIn.classList.toggle('is-locked', !!locked);
    sIn.style.backgroundColor = locked ? 'var(--dk-lock-bg, #e9ecef)' : '#f8fcff';
    var wrap = sIn.parentNode;
    var caret = wrap ? wrap.querySelector('.dd-caret') : null;
    if(caret) caret.style.display = locked ? 'none' : '';
}

function openDRModal(){
    var m = document.getElementById('dr-modal');
    if(!m) return;
    m.classList.remove('hidden');
    var d = document.getElementById('dr-date');
    if(d && !d.value) d.value = todayLocal();
    if(d && !d.max) d.max = todayLocal();
    var pd = document.getElementById('dr-po-date');
    if(pd && !pd.max) pd.max = todayLocal();
    var form = document.getElementById('dr-form');
    if(form) form.action = '/delivery-receipt/create';
    var title = document.getElementById('dr-modal-title');
    if(title) title.textContent = 'Record Delivery';
    var submitBtn = document.getElementById('dr-submit-btn');
    if(submitBtn) submitBtn.textContent = 'Record Delivery (Pending)';
    var editId = document.getElementById('dr-delivery-id-hidden');
    if(editId) editId.value = '';
    setDRPRLocked(false);
    var num = document.getElementById('dr-number');
    if(num && drNextNumberDefault) num.value = drNextNumberDefault;
    var sIn = document.getElementById('dr-pr-smart-search');
    if(sIn){ sIn.value = ''; sIn.classList.remove('has-content'); }
    var sHidden = document.getElementById('dr-pr-id-hidden');
    if(sHidden) sHidden.value = '';
    var list = document.getElementById('dr-pr-dropdown-list');
    if(list){ list.innerHTML = ''; list.classList.add('hidden'); }
    var noRes = document.getElementById('dr-pr-no-results');
    if(noRes) noRes.classList.add('hidden');
    var tbody = document.getElementById('dr-items-tbody');
    if(tbody) tbody.innerHTML = '';
    var ph = document.getElementById('dr-items-empty');
    if(ph) ph.style.display = '';
    var tot = document.getElementById('dr-total-price');
    if(tot) tot.innerText = '₱ 0.00';
}
function closeDRModal(){
    var m = document.getElementById('dr-modal');
    if(m) m.classList.add('hidden');
}

/* Live line totals: price x delivered, summed into the footer. */
function recalcDRTbody(){
    var tbody = document.getElementById('dr-items-tbody');
    var tot = document.getElementById('dr-total-price');
    if(!tbody) return;
    var grand = 0;
    Array.prototype.forEach.call(tbody.querySelectorAll('tr'), function(tr){
        var p = tr.querySelector('input.delivery-unit-price');
        var q = tr.querySelector('input[name="quantity[]"]');
        if(!p || !q) return;
        var raw = (p.value || '').trim();
        var price = raw === '' ? parseFloat(p.dataset.estPrice || 0) : parseFloat(raw);
        if(isNaN(price) || price < 0) price = 0;
        var qty = parseInt(q.value || 0, 10);
        if(isNaN(qty) || qty < 0) qty = 0;
        var line = price * qty;
        grand += line;
        var cell = tr.querySelector('.delivery-row-total');
        if(cell) cell.innerText = fmtPeso(line);
    });
    if(tot) tot.innerText = fmtPeso(grand);
}

function loadDRRemaining(prId){
    if(!prId) return;
    var tbody = document.getElementById('dr-items-tbody');
    var ph = document.getElementById('dr-items-empty');
    if(!tbody) return;
    tbody.innerHTML = '<tr><td colspan="7" style="text-align:center;padding:12px;color:#888;">Loading remaining lines…</td></tr>';
    if(ph) ph.style.display = 'none';
    fetch('/delivery-receipt/remaining/' + prId).then(function(r){ return r.json(); }).then(function(data){
        if(data.error){
            tbody.innerHTML = '<tr><td colspan="7" style="text-align:center;color:#c62828;">' + escHtml(data.error) + '</td></tr>';
            if(ph) ph.style.display = '';
            return;
        }
        var items = data.items || [];
        if(!items.length){
            tbody.innerHTML = '';
            if(ph){
                ph.innerText = 'This purchase request has no line items.';
                ph.style.display = '';
            }
            return;
        }
        tbody.innerHTML = '';
        items.forEach(function(item){
            var remaining = parseInt(item.remaining_quantity || 0, 10);
            var price = Number(item.price || 0);
            var tr = document.createElement('tr');
            tr.innerHTML = ''
                + '<td class="readonly-cell"><strong>' + escHtml(item.item_name) + '</strong><br><small>' + escHtml(item.details || '') + (item.size ? ' (' + escHtml(item.size) + ')' : '') + '</small>'
                + '<input type="hidden" name="product_id[]" value="' + item.product_id + '"></td>'
                + '<td class="readonly-cell" style="text-align:center;">' + escHtml(item.category || '-') + '</td>'
                + '<td class="readonly-cell" style="text-align:center;">' + escHtml(item.unit || 'pcs') + '</td>'
                + '<td style="text-align:center;"><input type="number" name="unit_price[]" class="form-control delivery-unit-price" min="0" step="0.01" value="' + price.toFixed(2) + '" data-est-price="' + price.toFixed(2) + '" oninput="recalcDRTbody()" style="width:95px;border:1.5px solid #d0dbe5;background:transparent;text-align:center;"' + (remaining <= 0 ? ' disabled' : '') + '></td>'
                + '<td class="readonly-cell" style="text-align:center;font-weight:700;">' + remaining + '</td>'
                + '<td style="text-align:center;"><input type="number" name="quantity[]" class="effect-21" min="0" max="' + remaining + '" placeholder="0" style="width:75px;padding:6px;border:1.5px solid #d0dbe5;border-radius:6px;background:transparent;text-align:center;" oninput="if(parseInt(this.value||0)>' + remaining + '){this.setCustomValidity(\'Exceeds remaining ' + remaining + '\'); this.reportValidity();}else{this.setCustomValidity(\'\');}recalcDRTbody();"' + (remaining <= 0 ? ' disabled' : '') + '></td>'
                + '<td class="readonly-cell delivery-row-total" style="font-weight:700;">₱ 0.00</td>';
            /* A fully delivered line must drop OUT of the POST entirely. Its
               quantity/price are disabled by the markup above, so leaving the
               hidden product_id enabled would post one id fewer than the id
               list expects and shift every later row onto the wrong product
               (the "Book Paper 19 + 2" refusal). Disable it with them. */
            if(remaining <= 0){
                var pidInp = tr.querySelector('input[name="product_id[]"]');
                var qInp = tr.querySelector('input[name="quantity[]"]');
                if(pidInp) pidInp.disabled = true;
                if(qInp){ qInp.disabled = true; qInp.value = '0'; }
                tr.title = 'Fully delivered — nothing left to hand over for this item.';
            }
            tbody.appendChild(tr);
        });
        recalcDRTbody();
    }).catch(function(){
        tbody.innerHTML = '<tr><td colspan="7" style="text-align:center;color:#c62828;">Failed to load PR lines.</td></tr>';
    });
}

/* Record Delivery rules. The server re-checks every one of them. */
function validateDRForm(){
    var prHidden = document.getElementById('dr-pr-id-hidden');
    if(!prHidden || !prHidden.value){ notifyErr('Please select a dual-approved PR.'); return false; }
    var d = document.getElementById('dr-date');
    if(!d || !d.value){ notifyErr('Delivery Date is required.'); if(d) d.focus(); return false; }
    if(d.value > todayLocal()){ notifyErr('Delivery Date cannot be in the future.'); d.focus(); return false; }
    var pd = document.getElementById('dr-po-date');
    if(pd && pd.value && pd.value > todayLocal()){ notifyErr('P.O. Date cannot be in the future.'); pd.focus(); return false; }
    var sup = document.getElementById('dr-supplier');
    if(!sup || !sup.value.trim()){ notifyErr('Supplier Name is required.'); if(sup) sup.focus(); return false; }

    var inputs = document.querySelectorAll('#dr-items-tbody input[name="quantity[]"]');
    var hasPositive = false, err = '', bad = null, badPrice = null;
    Array.prototype.forEach.call(inputs, function(inp){
        inp.setCustomValidity('');
        if(inp.value.trim() === '') inp.value = '0';
        var n = parseInt(inp.value || 0, 10);
        var mx = parseInt(inp.getAttribute('max') || 0, 10);
        if(isNaN(n) || n < 0){ err = 'Delivered quantity must be a whole number 0 or more.'; bad = bad || inp; }
        else if(n > mx){ err = 'Delivered ' + n + ' exceeds remaining ' + mx + '.'; bad = bad || inp; }
        if(n > 0) hasPositive = true;
    });
    Array.prototype.forEach.call(document.querySelectorAll('#dr-items-tbody input.delivery-unit-price'), function(inp){
        inp.setCustomValidity('');
        var raw = (inp.value || '').trim();
        if(raw !== '' && (isNaN(parseFloat(raw)) || parseFloat(raw) < 0)){
            err = 'Unit price must be 0 or more (or blank to keep the PR estimate).';
            badPrice = badPrice || inp;
        }
    });
    if(err){
        var target = bad || badPrice;
        if(target){ target.setCustomValidity(err); target.reportValidity(); target.focus(); }
        else { notifyErr(err); }
        return false;
    }
    if(!hasPositive){
        var first = inputs[0];
        var msg = 'Enter a delivered quantity greater than 0 for at least one item.';
        if(first){ first.setCustomValidity(msg); first.reportValidity(); first.focus(); }
        else { notifyErr(msg); }
        return false;
    }
    return true;
}

/* ---- view modal -------------------------------------------------------- */
function openDRViewModal(deliveryId){
    var m = document.getElementById('dr-view-modal');
    if(!m) return;
    m.classList.remove('hidden');
    var body = document.getElementById('dr-view-content');
    if(body) body.innerHTML = 'Loading...';
    fetch('/delivery-receipt/details/' + deliveryId).then(function(r){ return r.json(); }).then(function(d){
        if(d.error){
            if(body) body.textContent = d.error;
            return;
        }
        var h = d.header || {};
        var items = d.items || [];
        var rows = items.map(function(it, i){
            var qty = parseInt(it.quantity || 0, 10);
            var price = Number(it.price || 0);
            return '<tr>'
                + '<td>' + (i + 1) + '</td>'
                + '<td><strong>' + escHtml(it.item_name) + '</strong>' + (it.details ? '<br><small>' + escHtml(it.details) + '</small>' : '') + '</td>'
                + '<td>' + escHtml(it.category || '-') + '</td>'
                + '<td>' + escHtml(it.unit || 'pcs') + '</td>'
                + '<td style="text-align:right;">' + fmtPeso(price) + '</td>'
                + '<td style="text-align:center;">' + qty + '</td>'
                + '<td style="text-align:right;font-weight:700;">' + fmtPeso(price * qty) + '</td>'
                + '</tr>';
        }).join('');
        if(!rows) rows = '<tr><td colspan="7" style="text-align:center;color:#888;padding:16px;">No lines recorded.</td></tr>';
        var grand = items.reduce(function(a, it){ return a + Number(it.total_price || 0); }, 0);
        var statusBadge = h.status === 'Pending' ? 'badge-pending' : (h.status === 'Received' ? 'badge-received' : 'badge-partial');
        if(body){
            body.innerHTML = ''
                + '<div class="form-section-card" style="margin-bottom:12px;">'
                + '<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:10px 18px;font-size:12.5px;">'
                + '<div><span style="color:#666;">Delivery No.:</span> <strong>' + escHtml(h.delivery_number || '-') + '</strong></div>'
                + '<div><span style="color:#666;">PR Number:</span> <strong>' + escHtml(h.pr_number || '-') + '</strong></div>'
                + '<div><span style="color:#666;">Status:</span> <span class="badge ' + statusBadge + '">' + escHtml(h.status || '-') + '</span></div>'
                + '<div><span style="color:#666;">Delivery Date:</span> <strong>' + escHtml(h.delivery_date || '-') + '</strong></div>'
                + '<div><span style="color:#666;">Supplier:</span> <strong>' + escHtml(h.supplier_name || '-') + '</strong></div>'
                + '<div><span style="color:#666;">PO Number:</span> <strong>' + escHtml(h.po_number || '-') + '</strong></div>'
                + '<div><span style="color:#666;">PO Date:</span> <strong>' + escHtml(h.po_date || '-') + '</strong></div>'
                + '<div><span style="color:#666;">Received By:</span> <strong>' + escHtml(h.received_by || '-') + '</strong></div>'
                + '<div><span style="color:#666;">IAR:</span> <strong>' + escHtml(h.iar_number || 'Not yet accepted') + '</strong></div>'
                + '</div>'
                + (h.remarks ? '<div style="margin-top:10px;font-size:12px;color:#555;"><strong>Remarks:</strong> ' + escHtml(h.remarks) + '</div>' : '')
                + '</div>'
                + '<table class="item-table" style="width:100%;"><thead><tr><th style="width:40px;">#</th><th>Item / Specs</th><th>Category</th><th>Unit</th><th style="text-align:right;">Unit Price</th><th style="text-align:center;">Qty</th><th style="text-align:right;">Total</th></tr></thead><tbody>' + rows + '</tbody></table>';
        }
        var title = document.getElementById('dr-view-title');
        if(title) title.textContent = 'Delivery ' + (h.delivery_number || '');
        var gt = document.getElementById('dr-view-grand-total');
        if(gt) gt.innerHTML = 'Total Amount: <span>' + fmtPeso(grand) + '</span>';
    }).catch(function(){
        if(body) body.textContent = 'Could not load this delivery.';
    });
}
function closeDRViewModal(){
    var m = document.getElementById('dr-view-modal');
    if(m) m.classList.add('hidden');
}

/* ---- delete (Admin only) ---------------------------------------------- */
var currentDRDeleteId = null;
var currentDRDeleteNumber = '';

function openDRDeleteModal(deliveryId, number){
    currentDRDeleteId = deliveryId;
    currentDRDeleteNumber = number || '';
    var t = document.getElementById('dr-delete-number-text');
    if(t) t.textContent = currentDRDeleteNumber || 'this delivery';
    var m = document.getElementById('dr-delete-modal');
    if(m) m.classList.remove('hidden');
}
function closeDRDeleteModal(){
    var m = document.getElementById('dr-delete-modal');
    if(m) m.classList.add('hidden');
}
function confirmDRDelete(){
    closeDRDeleteModal();
    var t = document.getElementById('dr-delete-password-number-text');
    if(t) t.textContent = currentDRDeleteNumber || 'this delivery';
    var form = document.getElementById('dr-delete-form');
    if(form) form.action = '/delivery-receipt/delete/' + currentDRDeleteId;
    var m = document.getElementById('dr-delete-password-modal');
    if(m) m.classList.remove('hidden');
    var pw = document.getElementById('dr-delete-password');
    if(pw){ pw.value = ''; setTimeout(function(){ try{ pw.focus(); }catch(e){} }, 60); }
}
function backToDRDeleteModal(){
    var m = document.getElementById('dr-delete-password-modal');
    if(m) m.classList.add('hidden');
    var back = document.getElementById('dr-delete-modal');
    if(back) back.classList.remove('hidden');
}

/* ---- accept a DR: land on the IAR form already keyed to it --------------
   Reuses the IAR flow end to end (openReceiveModal + loadDeliveryForIar in
   delivery_logic.js), so there is exactly one place that builds IAR lines. */
function acceptDelivery(deliveryId){
    switchIarTab('iar');
    if(typeof openReceiveModal === 'function') openReceiveModal();
    var sIn = document.getElementById('pr-smart-search');
    if(sIn){ sIn.placeholder = 'Loading delivery…'; }
    fetch('/delivery-receipt/details/' + deliveryId).then(function(r){ return r.json(); }).then(function(d){
        if(d.error){ notifyErr(d.error); return; }
        var h = d.header || {};
        var hidden = document.getElementById('pr-id-hidden');
        if(hidden) hidden.value = h.pr_id || '';
        var did = document.getElementById('delivery-id-hidden');
        if(did) did.value = deliveryId;
        if(sIn){
            sIn.value = h.pr_number || '';
            sIn.classList.toggle('has-content', (sIn.value || '').trim() !== '');
            sIn.placeholder = 'Dropdown';
        }
        if(typeof loadDeliveryForIar === 'function') loadDeliveryForIar(deliveryId);
    }).catch(function(){
        notifyErr('Could not load that delivery.');
    });
}

/* ---- "+" on a partial DR: record the rest, pre-filled -------------------
   Re-delivery after a refusal: the user never re-picks the PR. The header
   copies the previous DR (supplier / P.O. / receiving staff / remarks) and
   the item table comes from the live room feed (ordered - accepted -
   awaiting acceptance), so the quantities left are already capped. Only what
   is still outstanding can be delivered — the same PR can carry several
   DRs, one per hand-over. */
function addDeliveryRemaining(deliveryId){
    if(!deliveryId) return;
    fetch('/delivery-receipt/details/' + deliveryId).then(function(r){ return r.json(); }).then(function(d){
        if(d.error){ notifyErr(d.error); return; }
        var h = d.header || {};
        openDRModal();
        var setVal = function(id, val){
            var el = document.getElementById(id);
            if(!el) return;
            el.value = (val === null || val === undefined) ? '' : String(val);
            el.classList.toggle('has-content', String(el.value).trim() !== '');
        };
        var sHidden = document.getElementById('dr-pr-id-hidden');
        if(sHidden) sHidden.value = h.pr_id || '';
        var sIn = document.getElementById('dr-pr-smart-search');
        if(sIn){
            sIn.value = h.pr_number || '';
            sIn.classList.toggle('has-content', (sIn.value || '').trim() !== '');
        }
        setVal('dr-supplier', h.supplier_name);
        setVal('dr-po-number', h.po_number);
        setVal('dr-po-date', h.po_date ? String(h.po_date).slice(0, 10) : '');
        setVal('dr-received-by', h.received_by);
        setVal('dr-remarks', h.remarks);
        if(h.pr_id) loadDRRemaining(h.pr_id);
    }).catch(function(){
        notifyErr('Could not load that delivery.');
    });
}

/* ---- edit a Pending DR: same modal, PR and number locked ---------------
   Errors are corrected instead of deleting the record. No admin password —
   deleting needs one, editing is a correction. Only the header text fields
   and the line quantities can change; the PR and the DR number are the
   record's identity. The server re-validates cumulatively against the OTHER
   deliveries of the same PR, so this DR's own numbers come back as room. */
function editDelivery(deliveryId){
    if(!deliveryId) return;
    fetch('/delivery-receipt/details/' + deliveryId).then(function(r){ return r.json(); }).then(function(d){
        if(d.error){ notifyErr(d.error); return; }
        var h = d.header || {};
        if(h.status !== 'Pending'){
            notifyErr('Only a Pending delivery can be edited (' + (h.status || 'unknown') + ').');
            return;
        }
        openDRModal();                       // resets to CREATE mode first
        var form = document.getElementById('dr-form');
        if(form) form.action = '/delivery-receipt/update';
        var title = document.getElementById('dr-modal-title');
        if(title) title.textContent = 'Edit Delivery — ' + (h.delivery_number || '');
        var submitBtn = document.getElementById('dr-submit-btn');
        if(submitBtn) submitBtn.textContent = 'Save Changes (Pending)';
        var editId = document.getElementById('dr-delivery-id-hidden');
        if(editId) editId.value = deliveryId;

        var setVal = function(id, val){
            var el = document.getElementById(id);
            if(!el) return;
            el.value = (val === null || val === undefined) ? '' : String(val);
            el.classList.toggle('has-content', String(el.value).trim() !== '');
        };
        var sHidden = document.getElementById('dr-pr-id-hidden');
        if(sHidden) sHidden.value = h.pr_id || '';
        var sIn = document.getElementById('dr-pr-smart-search');
        if(sIn){
            sIn.value = h.pr_number || '';
            sIn.classList.toggle('has-content', (sIn.value || '').trim() !== '');
        }
        setDRPRLocked(true);
        setVal('dr-number', h.delivery_number);
        setVal('dr-date', h.delivery_date ? String(h.delivery_date).slice(0, 10) : '');
        setVal('dr-supplier', h.supplier_name);
        setVal('dr-po-number', h.po_number);
        setVal('dr-po-date', h.po_date ? String(h.po_date).slice(0, 10) : '');
        setVal('dr-received-by', h.received_by);
        setVal('dr-remarks', h.remarks);

        var ownLines = d.items || [];
        if(!h.pr_id){ notifyErr('This delivery has no Purchase Request behind it.'); return; }
        var tbody = document.getElementById('dr-items-tbody');
        var ph = document.getElementById('dr-items-empty');
        if(!tbody) return;
        tbody.innerHTML = '<tr><td colspan="7" style="text-align:center;padding:12px;color:#888;">Loading lines…</td></tr>';
        if(ph) ph.style.display = 'none';
        fetch('/delivery-receipt/remaining/' + h.pr_id + '?exclude_dr=' + deliveryId)
            .then(function(r){ return r.json(); })
            .then(function(rem){
                var room = {};
                (rem.items || []).forEach(function(it){ room[String(it.product_id)] = parseInt(it.remaining_quantity || 0, 10); });
                tbody.innerHTML = '';
                ownLines.forEach(function(item){
                    var pid = String(item.product_id);
                    var own = parseInt(item.quantity || 0, 10);
                    var maxQty = room.hasOwnProperty(pid) ? room[pid] : own;
                    if(maxQty < own) maxQty = own;
                    var price = Number(item.price || 0);
                    var tr = document.createElement('tr');
                    tr.innerHTML = ''
                        + '<td class="readonly-cell"><strong>' + escHtml(item.item_name) + '</strong><br><small>' + escHtml(item.details || '') + (item.size ? ' (' + escHtml(item.size) + ')' : '') + '</small>'
                        + '<input type="hidden" name="product_id[]" value="' + item.product_id + '"></td>'
                        + '<td class="readonly-cell" style="text-align:center;">' + escHtml(item.category || '-') + '</td>'
                        + '<td class="readonly-cell" style="text-align:center;">' + escHtml(item.unit || 'pcs') + '</td>'
                        + '<td style="text-align:center;"><input type="number" name="unit_price[]" class="form-control delivery-unit-price" min="0" step="0.01" value="' + price.toFixed(2) + '" data-est-price="' + price.toFixed(2) + '" oninput="recalcDRTbody()" style="width:95px;border:1.5px solid #d0dbe5;background:transparent;text-align:center;"></td>'
                        + '<td class="readonly-cell" style="text-align:center;font-weight:700;">' + maxQty + '</td>'
                        + '<td style="text-align:center;"><input type="number" name="quantity[]" class="effect-21" min="0" max="' + maxQty + '" value="' + own + '" style="width:75px;padding:6px;border:1.5px solid #d0dbe5;border-radius:6px;background:transparent;text-align:center;" oninput="if(parseInt(this.value||0)>' + maxQty + '){this.setCustomValidity(\'Exceeds remaining ' + maxQty + '\'); this.reportValidity();}else{this.setCustomValidity(\'\');}recalcDRTbody();"></td>'
                        + '<td class="readonly-cell delivery-row-total" style="font-weight:700;">₱ 0.00</td>';
                    tbody.appendChild(tr);
                });
                if(!tbody.children.length && ph){ ph.style.display = ''; }
                recalcDRTbody();
            })
            .catch(function(){
                tbody.innerHTML = '<tr><td colspan="7" style="text-align:center;color:#c62828;">Failed to load the item lines.</td></tr>';
                if(ph) ph.style.display = '';
            });
    }).catch(function(){
        notifyErr('Could not load that delivery.');
    });
}

/* Remember the server's next DR number so leaving edit mode restores it. */
(function(){
    function capture(){
        var num = document.getElementById('dr-number');
        if(num && !drNextNumberDefault) drNextNumberDefault = num.value || '';
    }
    capture();
    if(document.readyState === 'loading'){
        document.addEventListener('DOMContentLoaded', capture);
    }
})();

/* Place the audit entry in the tab the server rendered as active. */
(function(){
    function place(){
        var iar = document.getElementById('iar-tab-iar');
        placeIarAuditButton(iar && !iar.classList.contains('hidden') ? 'iar' : 'dr');
    }
    if(document.readyState === 'loading'){
        document.addEventListener('DOMContentLoaded', place);
    } else {
        place();
    }
})();
