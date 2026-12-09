        /* delivery_logic.js — shared IAR receive / view logic (Admin + Staff).
           Loaded after ui_helpers.js on both IAR pages.

           WHAT THIS FILE DOES
             Drives the IAR (Inspection & Acceptance Report) pop-ups: accept a
             Delivery Receipt, fill the received quantities, submit, approve
             (the moment stock becomes real), and view or delete one IAR.
             Every IAR comes from a Delivery Receipt — there is no
             "receive the rest" path any more; the supply office records a new
             delivery for whatever was refused.

           WHO CALLS IT
             Templates/Admin Dashboards/admin_delivery_dashboard.html and
             Templates/Staff Dashboards/staff_delivery_dashboard.html,
             through the buttons rendered in those pages.

           FUNCTION MAP
             openReceiveModal ......... the Accept button on a DR row
             loadDeliveryForIar ....... fill the item table from that DR
             validateReceiveForm ...... every rule that can block Receive
             openViewModal ............ read-only IAR modal
             openApproveConfirmModal .. Approve confirmation
             openDeleteIarModal ....... Delete (Admin, Pending only)

           CHANGE HERE
             * the date guards            -> validateDeliveryDate / validatePODate
             * the Receive blocking rules -> validateReceiveForm

           WATCH OUT
             * Creating an IAR is Pending and moves NO stock. Only Approve does.
             * Approve uses a native form POST (flash + redirect), never fetch,
               so the success toast can display.
             * The `name=` attributes on the quantity inputs are the POST
               payload (received_quantity[], ordered_quantity[], ...). Frozen.
        */
        /* Stale-guard cleanup: a freshly loaded page has no submission in flight
           from it. Keys left behind by a refresh/cancel during "Processing"
           would otherwise ghost-block every later Confirm click forever. */
        try {
            Object.keys(sessionStorage).forEach(k=>{ if(k.indexOf('approving_')===0) sessionStorage.removeItem(k); });
        } catch (e) {}

        function fmtPeso(n){ return '₱ ' + Number(n||0).toLocaleString('en-US',{minimumFractionDigits:2, maximumFractionDigits:2}); }
        /* Live totals: any unit-price or quantity edit recalculates its row
           total and the modal footer grand total. Blank price falls back to
           the PR-estimated price stored in data-est-price (server mirrors it). */
        function recalcDeliveryTbody(tbodyId, totalId){
            const tbody=document.getElementById(tbodyId);
            const tot=document.getElementById(totalId);
            if(!tbody) return;
            let grand=0;
            tbody.querySelectorAll('tr').forEach(tr=>{
                const p=tr.querySelector('input.delivery-unit-price');
                const q=tr.querySelector('input[name="received_quantity[]"]');
                if(!p||!q) return;
                const raw=(p.value||'').trim();
                let price=raw==='' ? parseFloat(p.dataset.estPrice||0) : parseFloat(raw);
                if(isNaN(price)||price<0) price=0;
                let qty=parseInt(q.value||0);
                if(isNaN(qty)||qty<0) qty=0;
                const lineTotal=price*qty;
                grand+=lineTotal;
                const cell=tr.querySelector('.delivery-row-total');
                if(cell) cell.innerText=fmtPeso(lineTotal);
            });
            if(tot) tot.innerText=fmtPeso(grand);
        }
        function todayLocal(){ const n=new Date(); const p=x=>String(x).padStart(2,'0'); return `${n.getFullYear()}-${p(n.getMonth()+1)}-${p(n.getDate())}`; }
        /* System toast (never native alert): client twin of server flashes.
           Falls back to alert() only if ui_helpers.js failed to load. */
        function notifyErr(msg){ if(typeof showToast==='function'){ showToast(msg,'error'); } else { alert(msg); } }
        /* IAR Date guard: past/present only — future dates blocked (backend double-checks).
           CHANGE HERE: the message and the "no future" rule both live in the
           next few lines; validatePODate holds the P.O. Date twin. */
        function validateDeliveryDate(input){
            if(!input) return true;
            if(!input.max) input.max=todayLocal();
            if(input.value && input.value > todayLocal()){ notifyErr('IAR Date cannot be in the future.'); input.focus(); return false; }
            return true;
        }
        /* P.O. Date guard: required staff-typed historical date — future dates blocked. */
        function validatePODate(input){
            if(!input || !input.value){ notifyErr('P.O. Date is required.'); if(input) input.focus(); return false; }
            if(!input.max) input.max=todayLocal();
            if(input.value > todayLocal()){ notifyErr('P.O. Date cannot be in the future.'); input.focus(); return false; }
            return true;
        }
        function iarDateInput(formSel){
            return document.querySelector(formSel+' input[name="iar_date"]') || document.querySelector(formSel+' input[name="delivery_date"]');
        }

        /* The IAR's Supplier / PO Reference / P.O. Date COPY the Delivery
           Receipt, so they become read-only once a DR is picked. readonly
           (never disabled) keeps the values in the POST, and the server
           re-reads them from the DR anyway.
           poDateEditable: a DR may legitimately carry no P.O. Date (the DR
           form does not require one), so the IAR keeps that ONE field
           typeable instead of locking an empty box the user cannot fill. */
        function iarHeaderLockState(formSel, locked, noteId, noteText, poDateEditable){
            const form=document.querySelector(formSel);
            if(form){
                const names=locked&&poDateEditable
                    ? ['supplier_name','po_reference_number']
                    : ['supplier_name','po_reference_number','po_date'];
                names.forEach(function(name){
                    const el=form.querySelector('input[name="'+name+'"]');
                    if(!el) return;
                    el.readOnly=locked;
                    el.classList.toggle('is-locked',locked);
                    if(locked){ el.setAttribute('tabindex','-1'); } else { el.removeAttribute('tabindex'); }
                });
                if(locked&&poDateEditable){
                    const pd=form.querySelector('input[name="po_date"]');
                    if(pd){ pd.readOnly=false; pd.classList.remove('is-locked'); pd.removeAttribute('tabindex'); }
                }
            }
            const note=noteId? document.getElementById(noteId) : null;
            if(!note) return;
            if(locked){ note.textContent=noteText||''; note.classList.remove('hidden'); }
            else { note.textContent=''; note.classList.add('hidden'); }
        }
        function openReceiveModal(){
            document.getElementById('receive-modal').classList.remove('hidden');
            /* Default to the LOCAL today, never valueAsDate (UTC) — before 08:00
               PH time UTC is still yesterday, so the box would pre-fill the
               wrong day. */
            const d=iarDateInput('#receive-modal'); if(d && !d.value) d.value=todayLocal(); if(d && !d.max) d.max=todayLocal();
            const pd=document.querySelector('#receive-form input[name="po_date"]'); if(pd && !pd.max) pd.max=todayLocal();
            const tot=document.getElementById('delivery-total-price'); if(tot) tot.innerText='₱ 0.00';
            // Auto-generated IAR number (readonly, yearly IAR-YYYY-001).
            const iarEl=document.querySelector('#receive-form input[name="iar_number"]');
            if(iarEl){ iarEl.value=''; iarEl.classList.remove('has-content'); iarEl.placeholder='Loading...'; }
            fetch('/delivery/get_next_iar').then(r=>r.json()).then(dt=>{
                if(iarEl){ if(dt.iar_number){ iarEl.value=dt.iar_number; iarEl.classList.add('has-content'); } else iarEl.placeholder='Auto-generated'; }
            }).catch(()=>{ if(iarEl) iarEl.placeholder='Auto-generated'; });
            // Header fields are filled from the picked delivery, so a fresh open
            // must not show the previous delivery's supplier/PO while loading.
            const clearField=(sel)=>{ const el=document.querySelector('#receive-form '+sel); if(el){ el.value=''; el.classList.remove('has-content'); } };
            clearField('input[name="supplier_name"]');
            clearField('input[name="po_reference_number"]');
            clearField('input[name="po_date"]');
            iarHeaderLockState('#receive-form', false, 'receive-header-lock-note', '');
            const sInput=document.getElementById('pr-smart-search'); if(sInput){ sInput.value=''; sInput.classList.remove('has-content'); }
            const sHidden=document.getElementById('pr-id-hidden'); if(sHidden) sHidden.value='';
            const dHidden=document.getElementById('delivery-id-hidden'); if(dHidden) dHidden.value='';
            const drBadge=document.getElementById('receive-dr-number'); if(drBadge){ drBadge.value=''; drBadge.classList.remove('has-content'); }
            const sList=document.getElementById('pr-dropdown-list'); if(sList){ sList.innerHTML=''; sList.classList.add('hidden'); }
            document.getElementById('receive-no-results').classList.add('hidden');
            const tbody=document.getElementById('delivery-items-tbody'); if(tbody) tbody.innerHTML='';
            // Section 2 stays visible: show the placeholder until a PR loads rows.
            const ph=document.getElementById('delivery-items-empty'); if(ph) ph.style.display='';
        }
        function closeReceiveModal(){ document.getElementById('receive-modal').classList.add('hidden'); }
        /* Smart PR dropdown: typable field filtering the hidden server-rendered
           options. Since 2026-11-14 the options are DELIVERIES awaiting an IAR,
           so each entry carries data-did (the DR) beside data-pid (its PR). */
        function prDropdownData(){
            const sel=document.getElementById('pr-select');
            if(!sel) return [];
            return [...sel.options].filter(o=>o.value).map(o=>({
                id:o.value, did:o.dataset.did||'', pr:o.dataset.pr||o.text, req:o.dataset.req||'',
                status:o.dataset.status||'', total:parseFloat(o.dataset.total||0)
            }));
        }
        function escHtml(s){ return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
        /* Short display number (PR-2026-09-10-008 → PR-008): prefix + tail only. */
        function shortDelNum(s){
            s=String(s||'');
            if(s.indexOf('-')===-1) return s;
            const parts=s.split('-');
            const tail=(parts.pop()||'').trim();
            const head=(parts[0]||'').trim();
            if(!tail||!head) return s;
            return head+'-'+tail;
        }
        function lastNameOf(s){
            const t=String(s||'').trim().split(/\s+/).filter(Boolean);
            return t.length? t[t.length-1] : '';
        }
        function renderPRDropdown(input, hits){
            const list=document.getElementById('pr-dropdown-list');
            if(!list) return;
            const noRes=document.getElementById('receive-no-results');
            if(hits.length===0){
                list.innerHTML=`<div class="custom-dropdown-empty">No matching PRs.</div>`;
                if(noRes) noRes.classList.remove('hidden');
            } else {
                if(noRes) noRes.classList.add('hidden');
                list.innerHTML=hits.map(p=>{
                    const sub=[p.status, lastNameOf(p.req)].filter(Boolean).map(escHtml).join(' | ');
                    return `<div class="custom-dropdown-item" data-pid="${p.id}" data-did="${escHtml(p.did)}" data-pr="${escHtml(p.pr)}" onmousedown="selectPRItem(this)">`
                    +`<span class="cd-text"><span class="cd-name">${escHtml(shortDelNum(p.pr))}</span>`
                    +`<span class="cd-specs">${sub || '&nbsp;'}</span></span>`
                    +`<span class="cd-price">₱ ${Number(p.total||0).toLocaleString('en-US',{minimumFractionDigits:2, maximumFractionDigits:2})}</span></div>`;}).join('');
            }
            list.classList.remove('hidden');
        }
        function filterPRDropdown(input){
            const q=input.value.trim().toLowerCase();
            renderPRDropdown(input, prDropdownData().filter(p=>!q||(p.pr+' '+p.req+' '+p.status).toLowerCase().includes(q)).slice(0,50));
        }
        function showPRDropdown(input){
            renderPRDropdown(input, prDropdownData().slice(0,50));
        }
        function hidePRDropdown(input){
            const list=document.getElementById('pr-dropdown-list');
            if(list) setTimeout(()=>list.classList.add('hidden'),150);
        }
        function selectPRItem(el){
            const list=document.getElementById('pr-dropdown-list');
            if(list) list.classList.add('hidden');
            const input=document.getElementById('pr-smart-search');
            const hidden=document.getElementById('pr-id-hidden');
            if(input){ input.value=el.dataset.pr||''; input.classList.toggle('has-content',(input.value||'').trim()!==''); }
            if(hidden) hidden.value=el.dataset.pid||'';
            const didEl=document.getElementById('delivery-id-hidden');
            if(didEl) didEl.value=el.dataset.did||'';
            const noRes=document.getElementById('receive-no-results');
            if(noRes) noRes.classList.add('hidden');
            // A DR is the normal path; a PR with no DR keeps the legacy PR-direct load.
            if(el.dataset.did){
                if(typeof loadDeliveryForIar==='function') loadDeliveryForIar(el.dataset.did);
            } else if(el.dataset.pid) loadPRForDelivery(el.dataset.pid);
        }
        function loadPRForDelivery(prId){
            if(!prId) return;
            /* Legacy PR-direct path: no DR behind it, so the three header
               fields stay typeable. */
            iarHeaderLockState('#receive-form', false, 'receive-header-lock-note', '');
            const drRef=document.getElementById('receive-dr-number');
            if(drRef){ drRef.value=''; drRef.classList.remove('has-content'); }
            const tbody=document.getElementById('delivery-items-tbody');
            const ph=document.getElementById('delivery-items-empty');
            tbody.innerHTML='<tr><td colspan="8" style="text-align:center;padding:12px;color:#888;">Loading PR items…</td></tr>';
            if(ph) ph.style.display='none';
            fetch('/pr/details/'+prId).then(r=>r.json()).then(data=>{
                if(data.error){ tbody.innerHTML='<tr><td colspan="8" style="text-align:center;color:#c62828;">'+escHtml(data.error)+'</td></tr>'; if(ph) ph.style.display=''; return; }
                tbody.innerHTML='';
                data.items.forEach(item=>{
                    const orderedQty = parseInt(item.quantity||0);
                    const unitPrice = Number(item.price||0);
                    const tr=document.createElement('tr');
                    tr.innerHTML=`
                        <td class="readonly-cell"><strong>${escHtml(item.item_name)}</strong><br><small>${escHtml(item.details||'')} ${item.size? '('+escHtml(item.size)+')':''}</small><input type="hidden" name="product_id[]" value="${item.product_id}"></td>
                        <td class="readonly-cell" style="text-align:center;">${escHtml(item.category||'-')}</td>
                        <td class="readonly-cell" style="text-align:center;">${escHtml(item.unit||'pcs')}</td>
                        <td style="text-align:center;"><div class="fx21-field" style="display:inline-block;"><input type="number" name="unit_price[]" class="form-control delivery-unit-price effect-21" min="0" step="0.01" value="${unitPrice.toFixed(2)}" data-est-price="${unitPrice.toFixed(2)}" title="Actual invoice unit price — pre-filled with PR estimate, override as needed" oninput="recalcDeliveryTbody('delivery-items-tbody','delivery-total-price')" style="width:95px;border:1.5px solid #d0dbe5;background:transparent;text-align:center;"><span class="focus-border"><i></i></span></div></td>
                        <td class="readonly-cell" style="font-weight:700;text-align:center;">${orderedQty}</td>
                        <td style="text-align:center;"><div class="fx21-field" style="display:inline-block;"><input type="number" name="received_quantity[]" class="effect-21" min="0" max="${orderedQty}" placeholder="0" style="width:75px;padding:6px;border:1.5px solid #d0dbe5;border-radius:6px;background:transparent;text-align:center;" oninput="if(parseInt(this.value||0)>${orderedQty}){this.setCustomValidity('Exceeds ordered '+${orderedQty}); this.reportValidity();}else{this.setCustomValidity('');}syncRefusalReason(this);recalcDeliveryTbody('delivery-items-tbody','delivery-total-price');"><span class="focus-border"><i></i></span></div></td>
                        <td style="text-align:center;"><input type="text" name="refusal_reason[]" class="refusal-reason-input" maxlength="255" placeholder="Why refused?" title="Required when fewer units are accepted than were delivered" style="width:170px;padding:6px;border:1.5px solid #d0dbe5;border-radius:6px;background:transparent;" oninput="this.setCustomValidity('');"></td>
                        <td class="readonly-cell delivery-row-total" style="font-weight:700;">₱ 0.00</td>
                    `;
                    tbody.appendChild(tr);
                });
                // Sync footer to live-computed totals (starts at ₱ 0.00 until quantities are entered).
                recalcDeliveryTbody('delivery-items-tbody','delivery-total-price');
                if(!tbody.children.length && ph) ph.style.display='';
            }).catch(()=>{ tbody.innerHTML='<tr><td colspan="8" style="text-align:center;color:#c62828;">Failed to load PR items.</td></tr>'; });
        }
        /* A line that accepts less than it was delivered must say WHY.
           readOnly (never disabled) keeps refusal_reason[] aligned with the
           other positional arrays; a fully accepted line is locked and its
           stale note cleared, so nothing wrong rides the POST. */
        function syncRefusalReason(qtyInput){
            const row=qtyInput.closest('tr');
            if(!row) return;
            const reason=row.querySelector('input[name="refusal_reason[]"]');
            if(!reason) return;
            const mx=parseInt(qtyInput.getAttribute('max')||0,10);
            let n=parseInt(qtyInput.value||0,10);
            if(isNaN(n)) n=0;
            const refused=n<mx;
            reason.readOnly=!refused;
            reason.style.opacity=refused ? '1' : '0.5';
            if(!refused){
                reason.value='';
                reason.setCustomValidity('');
            }
        }
        /* Fill the IAR form from a DELIVERY (the normal path since 2026-11-14).
           The deliverable PRs already carry the supply-office header, so the
           supplier / PO fields arrive pre-filled; the accepted quantity per row
           is capped by what THAT delivery actually handed over. */
        function loadDeliveryForIar(deliveryId){
            if(!deliveryId) return;
            const tbody=document.getElementById('delivery-items-tbody');
            const ph=document.getElementById('delivery-items-empty');
            if(!tbody) return;
            tbody.innerHTML='<tr><td colspan="8" style="text-align:center;padding:12px;color:#888;">Loading delivered items…</td></tr>';
            if(ph) ph.style.display='none';
            fetch('/delivery-receipt/details/'+deliveryId).then(r=>r.json()).then(d=>{
                if(d.error){ tbody.innerHTML='<tr><td colspan="8" style="text-align:center;color:#c62828;">'+escHtml(d.error)+'</td></tr>'; if(ph) ph.style.display=''; iarHeaderLockState('#receive-form', false, 'receive-header-lock-note', ''); return; }
                const h=d.header||{};
                const setVal=(sel,val)=>{
                    const el=document.querySelector('#receive-form '+sel);
                    if(!el) return;
                    el.value=val||'';
                    el.classList.toggle('has-content', String(el.value).trim()!=='');
                };
                setVal('input[name="supplier_name"]', h.supplier_name);
                setVal('input[name="po_reference_number"]', h.po_number);
                setVal('input[name="po_date"]', h.po_date ? String(h.po_date).slice(0,10) : '');
                // Read-only reference: which Delivery Receipt this IAR accepts.
                const drRef=document.getElementById('receive-dr-number');
                if(drRef){ drRef.value=String(h.delivery_number||''); drRef.classList.toggle('has-content',(drRef.value||'').trim()!==''); }
                /* These three are the DR's facts — lock them so the IAR cannot
                   rewrite what the supply office handed over. A DR with no
                   P.O. Date keeps that one box typeable (the IAR still needs
                   the date; the receipt itself is not changed). */
                const drNo=String(h.delivery_number||'').trim();
                const hasPoDate=!!(h.po_date && String(h.po_date).trim());
                const copiedFrom=(drNo? 'These details are copied from '+drNo : 'These details are copied from the Delivery Receipt');
                iarHeaderLockState('#receive-form', true, 'receive-header-lock-note',
                    hasPoDate
                        ? copiedFrom+' and are locked here. To change them, edit or cancel that delivery receipt.'
                        : copiedFrom+', but it carries no P.O. Date — type the P.O. Date here. The delivery receipt is not changed.',
                    !hasPoDate);
                tbody.innerHTML='';
                (d.items||[]).forEach(item=>{
                    const deliveredQty = parseInt(item.quantity||0);
                    const unitPrice = Number(item.price||0);
                    const tr=document.createElement('tr');
                    tr.innerHTML=`
                        <td class="readonly-cell"><strong>${escHtml(item.item_name)}</strong><br><small>${escHtml(item.details||'')} ${item.size? '('+escHtml(item.size)+')':''}</small><input type="hidden" name="product_id[]" value="${item.product_id}"></td>
                        <td class="readonly-cell" style="text-align:center;">${escHtml(item.category||'-')}</td>
                        <td class="readonly-cell" style="text-align:center;">${escHtml(item.unit||'pcs')}</td>
                        <td style="text-align:center;"><input type="number" name="unit_price[]" class="form-control delivery-unit-price effect-21" min="0" step="0.01" value="${unitPrice.toFixed(2)}" data-est-price="${unitPrice.toFixed(2)}" title="Actual invoice unit price — pre-filled from the delivery" oninput="recalcDeliveryTbody('delivery-items-tbody','delivery-total-price')" style="width:95px;border:1.5px solid #d0dbe5;background:transparent;text-align:center;"></td>
                        <td class="readonly-cell" style="font-weight:700;text-align:center;">${deliveredQty}</td>
                        <td style="text-align:center;"><input type="number" name="received_quantity[]" class="effect-21" min="0" max="${deliveredQty}" placeholder="0" style="width:75px;padding:6px;border:1.5px solid #d0dbe5;border-radius:6px;background:transparent;text-align:center;" oninput="if(parseInt(this.value||0)>${deliveredQty}){this.setCustomValidity('Exceeds delivered ${deliveredQty}'); this.reportValidity();}else{this.setCustomValidity('');}syncRefusalReason(this);recalcDeliveryTbody('delivery-items-tbody','delivery-total-price');"></td>
                        <td style="text-align:center;"><input type="text" name="refusal_reason[]" class="refusal-reason-input" maxlength="255" placeholder="Why refused?" title="Required when fewer units are accepted than were delivered" style="width:170px;padding:6px;border:1.5px solid #d0dbe5;border-radius:6px;background:transparent;" oninput="this.setCustomValidity('');"></td>
                        <td class="readonly-cell delivery-row-total" style="font-weight:700;">₱ 0.00</td>
                    `;
                    tbody.appendChild(tr);
                });
                recalcDeliveryTbody('delivery-items-tbody','delivery-total-price');
                if(!tbody.children.length && ph) ph.style.display='';
            }).catch(()=>{ tbody.innerHTML='<tr><td colspan="8" style="text-align:center;color:#c62828;">Failed to load the delivery.</td></tr>'; iarHeaderLockState('#receive-form', false, 'receive-header-lock-note', ''); });
        }
        /* Receive rules. CHANGE HERE: these messages are what the user sees.
           Blank or 0 units is allowed on a row (a partial shipment); at least
           one row must be above 0. The server validates the same rules again. */
        function validateReceiveForm(){
            // A delivery must be picked from the smart dropdown first.
            const prHidden=document.getElementById('pr-id-hidden');
            if(!prHidden || !prHidden.value){ notifyErr('Please select a delivery awaiting an IAR.'); return false; }
            // Blank or 0 = zero arriving units for that row (partial shipment); both are valid.
            if(!validateDeliveryDate(iarDateInput('#receive-form'))) return false;
            if(!validatePODate(document.querySelector('#receive-form input[name="po_date"]'))) return false;
            const inputs=document.querySelectorAll('#delivery-items-tbody input[name="received_quantity[]"]');
            let hasPositive=false, err='', badInput=null, badPrice=null;
            inputs.forEach(inp=>{
                inp.setCustomValidity('');
                if(inp.value.trim()==='') inp.value='0';
                const n=parseInt(inp.value||0), mx=parseInt(inp.getAttribute('max')||0);
                if(isNaN(n)||n<0){ err='Received quantity must be a whole number 0 or more.'; badInput=badInput||inp; }
                else if(n>mx){ err=`Received ${n} exceeds ordered ${mx}.`; badInput=badInput||inp; }
                if(n>0) hasPositive=true;
            });
            // A refused line (received < delivered) must say WHY — one reason per row.
            let badReason=null;
            inputs.forEach(inp=>{
                const row=inp.closest('tr');
                if(!row) return;
                const reason=row.querySelector('input[name="refusal_reason[]"]');
                if(!reason) return;
                reason.setCustomValidity('');
                const n=parseInt(inp.value||0), mx=parseInt(inp.getAttribute('max')||0);
                if(n<mx && !String(reason.value||'').trim()){
                    const nameEl=row.querySelector('td strong');
                    const nm=nameEl ? nameEl.textContent.trim() : 'this item';
                    err=`A reason is required: ${mx-n} of ${mx} unit(s) of "${nm}" were refused.`;
                    badReason=badReason||reason;
                }
            });
            // Actual invoice prices: blank falls back to the PR estimate server-side.
            document.querySelectorAll('#delivery-items-tbody input.delivery-unit-price').forEach(inp=>{
                inp.setCustomValidity('');
                const raw=(inp.value||'').trim();
                if(raw!=='' && (isNaN(parseFloat(raw))||parseFloat(raw)<0)){ err='Unit price must be 0 or more (or blank to keep the PR estimate).'; badPrice=badPrice||inp; }
            });
            // Field-anchored bubble (never trapped behind the modal, unlike toasts).
            if(err){ const target=badInput||badPrice||badReason; if(target){ target.setCustomValidity(err); target.reportValidity(); target.focus(); } else { notifyErr(err); } return false; }
            if(!hasPositive){
                const first=inputs[0];
                if(first){ first.setCustomValidity('Enter a quantity greater than 0 for at least one item.'); first.reportValidity(); first.focus(); }
                else { notifyErr('Enter a quantity greater than 0 for at least one item.'); }
                return false;
            }
            return true;
        }

        /* View-date formatter (matches ph_datetime): 2026-09-11[ 00:00:00]
           → September 11, 2026 | 12:00 AM. Date-only rows read midnight. */
        const VIEW_MONTHS=['January','February','March','April','May','June','July','August','September','October','November','December'];
        function fmtViewDate(s){
            s=String(s||'').trim();
            const ISO=s.match(/(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2})(?::(\d{2}))?)?/);
            if(ISO){
                let h=parseInt(ISO[4]||'0',10); const ap=h>=12?'PM':'AM'; h=h%12||12;
                return `${VIEW_MONTHS[parseInt(ISO[2],10)-1]} ${parseInt(ISO[3],10)}, ${ISO[1]} | ${h}:${ISO[5]||'00'} ${ap}`;
            }
            // Flask RFC form: "Fri, 16 Oct 2026 00:00:00 GMT" (DATE columns).
            const ABBR={Jan:0,Feb:1,Mar:2,Apr:3,May:4,Jun:5,Jul:6,Aug:7,Sep:8,Oct:9,Nov:10,Dec:11};
            const g=s.match(/^(?:[A-Za-z]{3},\s*)?(\d{1,2})\s([A-Za-z]{3})\s(\d{4})(?:\s(\d{2}):(\d{2})(?::(\d{2}))?)?/);
            if(g && ABBR[g[2]]!==undefined){
                let h=parseInt(g[4]||'0',10); const ap=h>=12?'PM':'AM'; h=h%12||12;
                return `${VIEW_MONTHS[ABBR[g[2]]]} ${parseInt(g[1],10)}, ${g[3]} | ${h}:${g[5]||'00'} ${ap}`;
            }
            return s||'—';
        }
        function openViewModal(deliveryId){
            const content=document.getElementById('view-modal-content');
            // Staff pages have no approve area — guard keeps shared logic safe there.
            const approveArea=document.getElementById('view-modal-approve-area');
            content.innerHTML='Loading...';
            if(approveArea){ approveArea.classList.add('hidden'); approveArea.innerHTML=''; }
            const gtot=document.getElementById('view-modal-grand-total');
            if(gtot) gtot.innerHTML='Grand Total: <span>₱ 0.00</span>';
            document.getElementById('view-modal').classList.remove('hidden');
            var printBtn = document.getElementById('view-print-btn');
            if (printBtn) printBtn.href = '/delivery/print/' + deliveryId;
            fetch('/delivery/details/'+deliveryId).then(r=>r.json()).then(data=>{
                if(data.error){ content.innerHTML='<span style="color:#c62828;">'+escHtml(data.error)+'</span>'; return; }
                document.getElementById('view-delivery-title').innerText=`${shortDelNum(data.header.iar_number||data.header.delivery_number)} Details`;
                /* Header: col 1 = Supplier / PO Ref / PO Date,
                   col 2 = IAR Number / IAR Date / Partial,
                   col 3 = Supply Officer / Inspected By / Status. */
                let html=`<div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px 14px;background:#f8fcff;border:1px solid #e2f0fb;border-radius:8px;padding:12px;margin-bottom:12px;color:#333;">`;
                html+=`<div><strong>Supplier:</strong> ${data.header.supplier_name||'N/A'}</div><div><strong>IAR No.:</strong> <span title="${data.header.iar_number||''}">${shortDelNum(data.header.iar_number||'-')}</span></div><div><strong>Supply Officer:</strong> ${data.header.supply_officer||'-'}</div>`;
                html+=`<div><strong>PO Ref No.:</strong> ${data.header.po_reference_number||'-'}</div><div><strong>IAR Date:</strong> ${fmtViewDate(data.header.iar_date||data.header.delivery_date)}</div><div><strong>Inspected By:</strong> ${data.header.inspected_by||'-'}</div>`;
                html+=`<div><strong>P.O. Date:</strong> ${fmtViewDate(data.header.po_date)}</div><div><strong>Partial:</strong> ${data.header.is_partial? 'Yes':'No'}</div><div><strong>Status:</strong> <span class="badge badge-${(data.header.status||'').toLowerCase()}">${data.header.status}</span></div>`;
                html+=`</div>`;
                // Delivered = the DR line this IAR inspected, so Refused =
                // Delivered - Received with the stored refusal reason (blank
                // on a fully accepted line).
                html+=`<table class="item-table"><thead><tr><th>Item</th><th>Ordered</th><th>Delivered</th><th>Received</th><th>Refused</th><th>Price</th><th>Total</th></tr></thead><tbody>`;
                let refusedTotal=0;
                data.items.forEach(i=>{
                    const delivered=Number(i.delivered_qty||0);
                    const received=Number(i.received_quantity||0);
                    const refused=Math.max(delivered-received,0);
                    refusedTotal+=refused;
                    const clr = refused === 0 ? '#2e7d32' : '#c62828';
                    const reason=(i.refusal_reason||'').trim();
                    const refusedCell = refused > 0
                        ? `<span style="font-weight:700;color:#c62828;">${refused}</span>` + (reason ? `<div style="font-size:10.5px;color:#8a1c1c;margin-top:2px;">&ldquo;${escHtml(reason)}&rdquo;</div>` : '')
                        : `<span style="color:#8a949c;">&mdash;</span>`;
                    html+=`<tr><td><strong>${i.item_name}</strong></td><td>${i.ordered_quantity}</td><td>${delivered}</td><td style="font-weight:700;color:${clr}">${received} / ${delivered}</td><td>${refusedCell}</td><td>₱ ${Number(i.price).toLocaleString('en-US',{minimumFractionDigits:2, maximumFractionDigits:2})}</td><td>₱ ${Number(i.total_price).toLocaleString('en-US',{minimumFractionDigits:2, maximumFractionDigits:2})}</td></tr>`;
                });
                // Footer Grand Total (left side) sums actually-delivered lines
                // (received qty x delivery price).
                const grandTotal=(data.items||[]).reduce((a,i)=>a+(Number(i.received_quantity||0)*Number(i.price||0)),0);
                html+=`</tbody>`;
                if(refusedTotal > 0){
                    html+=`<tfoot><tr><td colspan="4" style="text-align:right;font-weight:700;">Refused total</td><td style="font-weight:700;color:#c62828;">${refusedTotal} unit(s)</td><td colspan="2"></td></tr></tfoot>`;
                }
                html+=`</table>`;
                const gtot2=document.getElementById('view-modal-grand-total');
                if(gtot2) gtot2.innerHTML=`Grand Total: <span>₱ ${grandTotal.toLocaleString('en-US',{minimumFractionDigits:2, maximumFractionDigits:2})}</span>`;
                if(data.header.status==='Pending'){
                    html+=`<div style="margin-top:10px;padding:8px 10px;background:#fff3cd;border:1px solid #ffe082;border-radius:6px;font-size:11px;color:#856404;">Pending — stock not credited. Approve via professional confirmation to ingest.</div>`;
                    if(approveArea){
                    approveArea.innerHTML=`<button type="button" class="btn-modal-save" style="background:#2e7d32;" onclick="closeViewModal(); openApproveConfirmModal(${data.header.iar_id||data.header.delivery_id}, '${data.header.iar_number||''}', '${data.header.pr_number}', ${data.header.is_partial})"><svg class="act-icon" aria-hidden="true"><use href="#i-check"/></svg> Approve & Credit Stock</button>`;
                    approveArea.classList.remove('hidden');
                }
                }
                content.innerHTML=html;
            });
        }
        function closeViewModal(){ document.getElementById('view-modal').classList.add('hidden'); }

        let pendingApproveDeliveryId = null;
        function openApproveConfirmModal(deliveryId, iarNumber, prNumber, isPartial){
            pendingApproveDeliveryId = deliveryId;
            // Fresh intent: restore the Confirm button in case a previous
            // attempt left it disabled (cancelled/refreshed mid-processing).
            const cbtn = document.querySelector('#approve-confirm-modal .btn-modal-save');
            if(cbtn){ cbtn.disabled = false; cbtn.style.opacity = ''; cbtn.style.pointerEvents = ''; cbtn.classList.add('btn-confirm-go'); if(!/Confirm/.test(cbtn.innerHTML)) cbtn.innerHTML = '<svg class="act-icon" aria-hidden="true"><use href="#i-check"/></svg> Confirm'; }
            document.getElementById('approve-delivery-number').innerText = iarNumber;
            document.getElementById('approve-pr-number').innerText = prNumber;
            const statusEl = document.getElementById('approve-partial-text');
            const isPartialFlag = parseInt(isPartial) === 1;
            statusEl.innerText = isPartialFlag ? 'Partial IAR — some delivered items were refused; the supply office delivers them again' : 'Complete IAR — every delivered item was accepted';
            /* The fallbacks are the exact light tints this used to hard-code. */
            statusEl.style.background = isPartialFlag
                ? 'var(--dk-chip-partial-bg, #e2e3ff)' : 'var(--dk-chip-ok-bg, #d4edda)';
            statusEl.style.color = isPartialFlag
                ? 'var(--dk-chip-partial-fg, #383d8a)' : 'var(--dk-chip-ok-fg, #155724)';
            statusEl.style.borderColor = isPartialFlag
                ? 'var(--dk-chip-partial-bd, #c5cae9)' : 'var(--dk-chip-ok-bd, #c3e6cb)';
            document.getElementById('approve-confirm-modal').classList.remove('hidden');
        }
        function closeApproveConfirmModal(){
            document.getElementById('approve-confirm-modal').classList.add('hidden');
            pendingApproveDeliveryId = null;
        }
        function confirmApproveDelivery(){
            if(!pendingApproveDeliveryId) return;
            const key = 'approving_' + pendingApproveDeliveryId;
            // Genuine in-flight submit: stay quiet WITHOUT touching the button,
            // so a blocked retry never fakes a "Processing..." state.
            if(sessionStorage.getItem(key)) return; // already submitting
            // Frontend double-click guard: disable button, show processing, block second submit via sessionStorage
            const btn = document.querySelector('#approve-confirm-modal .btn-modal-save');
            if(btn) { btn.disabled = true; btn.innerHTML = 'Processing…'; btn.style.opacity = '0.6'; btn.style.pointerEvents = 'none'; }
            const form = document.getElementById('approve-hidden-form');
            form.action = '/delivery/approve/' + pendingApproveDeliveryId;
            sessionStorage.setItem(key, '1');
            // Also prevent refresh double-submit: clear after 5s
            setTimeout(() => sessionStorage.removeItem(key), 5000);
            form.submit();
        }

        /* IAR delete two-step (Admin page only): confirm modal, then
           admin-password gate posting the hidden delete form. */
        let deleteIarId = null;
        function openDeleteIarModal(iarId, iarNumber) {
            deleteIarId = iarId;
            const label = document.getElementById('delete-iar-number-text');
            if (label) label.textContent = iarNumber || ('IAR-' + iarId);
            const m = document.getElementById('delete-iar-modal');
            if (m) m.classList.remove('hidden');
        }
        function closeDeleteIarModal() {
            deleteIarId = null;
            const m = document.getElementById('delete-iar-modal');
            if (m) m.classList.add('hidden');
        }
        function confirmDeleteIar() {
            if (!deleteIarId) return;
            const src = document.getElementById('delete-iar-number-text');
            const dst = document.getElementById('delete-iar-password-number-text');
            if (dst) dst.textContent = src ? src.textContent : ('IAR-' + deleteIarId);
            const pw = document.getElementById('delete-iar-password');
            if (pw) pw.value = '';
            const form = document.getElementById('delete-iar-form');
            if (form) form.action = '/delivery/delete/' + deleteIarId;
            const m1 = document.getElementById('delete-iar-modal');
            if (m1) m1.classList.add('hidden');
            const m2 = document.getElementById('delete-iar-password-modal');
            if (m2) {
                m2.classList.remove('hidden');
                setTimeout(function () { if (pw) pw.focus(); }, 60);
            }
        }
        function backToDeleteIarModal() {
            const m2 = document.getElementById('delete-iar-password-modal');
            if (m2) m2.classList.add('hidden');
            if (deleteIarId) {
                const m1 = document.getElementById('delete-iar-modal');
                if (m1) m1.classList.remove('hidden');
            }
        }

        /* Merged-print selection: Received-only checkboxes + counter button (mirrors pr_logic.js). */
        function refreshMergeBtn() {
            var btn = document.getElementById('merge-print-btn');
            if (!btn) return;
            var ids = Array.prototype.map.call(
                document.querySelectorAll('.merge-check:checked'),
                function (c) { return c.value; });
            btn.innerHTML = '<svg class="act-icon" aria-hidden="true"><use href="#i-print"/></svg> Print Merged (' + ids.length + ')';
            if (ids.length >= 2) {
                btn.href = '/delivery/print_merged?ids=' + ids.join(',');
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
    