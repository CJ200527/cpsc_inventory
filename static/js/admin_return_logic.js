/* admin_return_logic.js — Admin return modal logic. Loaded after ui_helpers.js.

   WHAT THIS FILE DOES
     The Admin side of the Return Slip pop-ups: choose the withdrawal being
     returned, then list how much of each issued item comes back and whether
     it is Serviceable or Unserviceable. Also views, approves, rejects and
     deletes a return.

   PAIR FILE
     staff_return_logic.js is the Staff twin. Staff can file and view a
     return; approving / rejecting / deleting is Admin only.

   CHANGE HERE
     * which categories may be returned -> returnToolsEq()
     * the quantity rules               -> validateReturnQty()

   WATCH OUT
     * Both conditions restock (2026-11-14). Serviceable waits for approval;
       an all-Unserviceable slip auto-approves and credits stock on save.
     * Only Tools and Equipment can be returned; Consumables are consumed.
     * `product_id[]` / `returned_quantity[]` / `condition_status[]` are the
       POST payload names. Frozen.
*/

        
        
        let availableProducts = [];
        let returnCatalogReady = loadReturnCatalog();
        async function loadReturnCatalog(){
            try {
                const res = await fetch('/products/api/list');
                const data = await res.json();
                availableProducts = (data.products || []).map(p => ({
                    id: p.product_id, name: p.product_name,
                    category: p.category || '', unit: p.unit || 'pcs',
                    details: p.details || '', size: p.size || '',
                    price: Number(p.price || 0),
                    stock: (p.stock === undefined || p.stock === null)
                        ? 0 : parseInt(p.stock),
                    reorder: (p.reorder === undefined || p.reorder === null)
                        ? 10 : parseInt(p.reorder)
                }));
                availableProducts.sort((a,b)=>String(a.name||'').localeCompare(String(b.name||''),undefined,{sensitivity:'base'}));
            } catch (e) { availableProducts = []; }
        }

        function todayLocal(){ const n=new Date(); const p=x=>String(x).padStart(2,'0'); return `${n.getFullYear()}-${p(n.getMonth()+1)}-${p(n.getDate())}`; }
        /* Return Slip Number: daily server sequence (offline fallback keeps the
           RET-YYYY-MM-DD shape with a random suffix; DB enforces uniqueness). */
        function fetchReturnNumber(numEl){
            if(!numEl) return;
            numEl.value=''; numEl.classList.remove('has-content'); numEl.placeholder='Loading...';
            fetch('/returns/get_next_number').then(r=>r.json()).then(dt=>{
                if(dt.return_number){ numEl.value=dt.return_number; numEl.classList.add('has-content'); }
                else numEl.placeholder='Auto-generated';
            }).catch(()=>{ numEl.value=`RET-${todayLocal()}-${Math.floor(1000+Math.random()*9000)}`; numEl.classList.add('has-content'); });
        }
        async function openReturnModal(){
            try { await returnCatalogReady; } catch (e) {}
            document.getElementById('return-items-body').innerHTML='';
            addReturnRow();
            document.getElementById('return-modal').classList.remove('hidden');
            const numEl=document.getElementById('return-number-auto'); if(numEl && !numEl.value) fetchReturnNumber(numEl);
            /* Default to the LOCAL today, never valueAsDate (UTC) — before 08:00
               PH time UTC is still yesterday, so the box would pre-fill the
               wrong day. */
            const d=document.querySelector('#return-modal input[name="date_returned"]'); if(d){ if(!d.value) d.value=todayLocal(); d.max=todayLocal(); d.classList.toggle('has-content',!!d.value); }
            const sInput=document.getElementById('withdraw-smart-search'); if(sInput){ sInput.value=''; sInput.classList.remove('has-content'); }
            const sHidden=document.getElementById('withdraw-id-hidden'); if(sHidden) sHidden.value='';
            const sList=document.getElementById('withdraw-dropdown-list'); if(sList){ sList.innerHTML=''; sList.classList.add('hidden'); }
            returnSourceItems=[];
        }
        function closeReturnModal(){ document.getElementById('return-modal').classList.add('hidden'); }
        /* Withdraw Number smart search (delivery-picker pattern): click shows
           the list, typing filters it; only an explicit pick links a record. */
        function escHtml(s){ return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
        function withdrawDropdownData(){
            const sel=document.getElementById('withdraw-select');
            if(!sel) return [];
            return [...sel.options].filter(o=>o.value).map(o=>({
                id:o.value, ris:o.dataset.ris||o.text, dept:o.dataset.dept||''
            }));
        }
        function renderWithdrawDropdown(input, hits){
            const list=document.getElementById('withdraw-dropdown-list');
            if(!list) return;
            if(hits.length===0){
                list.innerHTML=`<div class="custom-dropdown-empty">No matching withdrawals.</div>`;
            } else {
                list.innerHTML=hits.map(w=>`<div class="custom-dropdown-item" data-wid="${w.id}" data-ris="${escHtml(w.ris)}" onmousedown="selectWDItem(this)">`
                    +`<span class="cd-text"><span class="cd-name">${escHtml(w.ris)}</span>`
                    +`<span class="cd-specs">${escHtml(w.dept) || '&nbsp;'}</span></span></div>`).join('');
            }
            list.classList.remove('hidden');
        }
        function filterWithdrawDropdown(input){
            const hidden=document.getElementById('withdraw-id-hidden');
            if(hidden) hidden.value='';
            const q=input.value.trim().toLowerCase();
            renderWithdrawDropdown(input, withdrawDropdownData().filter(w=>!q||(w.ris+' '+w.dept).toLowerCase().includes(q)).slice(0,50));
        }
        function showWithdrawDropdown(input){
            renderWithdrawDropdown(input, withdrawDropdownData().slice(0,50));
        }
        function hideWithdrawDropdown(input){
            const list=document.getElementById('withdraw-dropdown-list');
            if(list) setTimeout(()=>list.classList.add('hidden'),150);
        }
        function selectWDItem(el){
            const list=document.getElementById('withdraw-dropdown-list');
            if(list) list.classList.add('hidden');
            const input=document.getElementById('withdraw-smart-search');
            const hidden=document.getElementById('withdraw-id-hidden');
            if(input){ input.value=el.dataset.ris||''; input.classList.toggle('has-content',(input.value||'').trim()!==''); }
            if(hidden) hidden.value=el.dataset.wid||'';
            if(el.dataset.wid) onWithdrawalSelect(el.dataset.wid);
        }

        function onWithdrawalSelect(withdrawalId){
            const tbody=document.getElementById('return-items-body');
            tbody.innerHTML='';
            if(!withdrawalId){
                returnSourceItems=[];
                addReturnRow();
                return;
            }
            fetch('/returns/returnable-items/'+withdrawalId).then(r=>r.json()).then(data=>{
                if(data.error){ returnSourceItems=[]; addReturnRow(); return; }
                const deptInput=document.querySelector('#return-modal input[name="department"]');
                if(deptInput){
                    fetch('/withdraw/details/'+withdrawalId).then(r=>r.json()).then(wd=>{
                        if(wd.header && wd.header.department){ deptInput.value=wd.header.department; deptInput.classList.add('has-content'); }
                    });
                }
                returnSourceItems=(data.items||[]).map(it=>({id:it.product_id,name:it.name,unit:it.unit||'pcs',category:it.category||'',specs:it.specs||'',maxQty:parseInt(it.maxQty||0)}));
                returnSourceItems.forEach(it=>{
                    addReturnRowWithProduct(it.id, it.name, it.unit, it.maxQty, it.specs, it.category);
                });
                if(tbody.children.length===0) addReturnRow();
            });
        }
        let returnSourceItems=[]; // chosen withdrawal's Tools/Equipment lines; empty until a Withdraw Number is picked
        /* CHANGE HERE: the returnable-category rule. Consumables are consumed,
           so only Tools and Equipment come back with a condition. */
        function returnToolsEq(p){ return p && (p.category==='Tools'||p.category==='Equipment'); }
        function returnSourceList(){
            return returnSourceItems;
        }
        function returnItemSpecs(it){ return it.specs||[it.details,it.size].filter(Boolean).join(' '); }
        function filterReturnItemHits(q){
            q=(q||'').trim().toLowerCase();
            const usedIds=new Set();
            document.querySelectorAll('#return-items-body input[name="product_id[]"]').forEach(inp=>{
                if(inp.value) usedIds.add(parseInt(inp.value));
            });
            const out=[];
            returnSourceList().forEach((it,idx)=>{
                if(usedIds.has(it.id)) return;
                const hay=`${it.name||''} ${returnItemSpecs(it)} ${it.category||''}`.toLowerCase();
                if(!q || hay.includes(q)) out.push({it, idx});
            });
            return out.slice(0,50);
        }
        function renderReturnItemDropdown(input, hits){
            const tr=input.closest('tr');
            const list=tr ? tr.querySelector('.custom-dropdown-list') : null;
            if(!list) return;
            if(hits.length===0){ list.innerHTML=`<div class="custom-dropdown-empty">No matching products.</div>`; }
            else {
                list.innerHTML=hits.map(h=>{
                    const p=h.it;
                    const specLine=[returnItemSpecs(p), p.category].filter(Boolean).join(' | ');
                    return `<div class="custom-dropdown-item" data-idx="${h.idx}" onmousedown="selectReturnItem(this)">`
                        +`<span class="cd-text"><span class="cd-name">${escHtml(p.name)}</span>`
                        +`<span class="cd-specs">${escHtml(specLine) || '&nbsp;'}</span></span>`
                        +`<span class="cd-price">${escHtml(p.unit||'pcs')}</span></div>`;
                }).join('');
            }
            list.classList.remove('hidden');
        }
        function onReturnSearchInput(input){ renderReturnItemDropdown(input, filterReturnItemHits(input.value)); }
        function showReturnDropdown(input){ renderReturnItemDropdown(input, filterReturnItemHits('')); }
        function hideReturnDropdown(input){
            const tr=input.closest('tr');
            const list=tr ? tr.querySelector('.custom-dropdown-list') : null;
            if(list) setTimeout(()=>list.classList.add('hidden'),150);
        }
        function selectReturnItem(el){
            const tr=el.closest('tr'); if(!tr) return;
            const list=tr.querySelector('.custom-dropdown-list'); if(list) list.classList.add('hidden');
            const src=returnSourceList()[parseInt(el.dataset.idx||'-1',10)];
            if(!src) return;
            const input=tr.querySelector('.return-item-search'); if(input) input.value=src.name||'';
            const hidden=tr.querySelector('input[name="product_id[]"]'); if(hidden) hidden.value=src.id||'';
            const spec=tr.querySelector('.r-spec'); if(spec) spec.innerText=returnItemSpecs(src)||'—';
            const unit=tr.querySelector('.r-unit'); if(unit) unit.innerText=src.unit||'pcs';
            const cat=tr.querySelector('.r-cat'); if(cat) cat.innerText=src.category||'—';
            const issued=tr.querySelector('.r-issued'); if(issued) issued.innerText=src.maxQty;
            const qty=tr.querySelector('input[name="returned_quantity[]"]'); if(qty){ qty.max=src.maxQty; qty.value=''; }
        }
        function addReturnRow(){
            const tbody=document.getElementById('return-items-body');
            const rowId=tbody.rows.length;
            const tr=document.createElement('tr');
            tr.innerHTML=`
                <td><div class="custom-dropdown-wrap fx21-field"><input type="text" class="effect-21 return-item-search" placeholder="Select Product" autocomplete="off" required oninput="onReturnSearchInput(this)" onfocus="showReturnDropdown(this)" onblur="hideReturnDropdown(this)" style="width:100%;padding:6px;font-size:12px;border:1px solid #ccc;border-radius:4px;padding-right:26px;"><span class="focus-border"><i></i></span><span class="dd-caret">▾</span><input type="hidden" name="product_id[]" id="r-prod-${rowId}"><div class="custom-dropdown-list hidden"></div></div></td>
                <td><span class="readonly-cell r-spec">—</span></td>
                <td><span class="r-unit">—</span></td>
                <td><span class="r-cat">—</span></td>
                <td><div class="fx21-field"><select name="condition_status[]" id="r-cond-${rowId}" class="effect-21" required style="width:100%;padding:6px;font-size:12px;border:1px solid #ccc;border-radius:4px;background:#ffffff;"><option value="Serviceable">Serviceable / Unused</option><option value="Unserviceable">Unserviceable / Defective</option></select><span class="focus-border"><i></i></span></div></td>
                <td><span class="stock-info r-issued">—</span></td>
                <td><div class="fx21-field" style="display:inline-block;"><input type="number" name="returned_quantity[]" id="r-qty-${rowId}" class="effect-21" min="1" placeholder="0" style="width:90px; padding:6px; border:1.5px solid #d0dbe5; border-radius:6px;" oninput="validateReturnQty(${rowId})" required><span class="focus-border"><i></i></span></div></td>
                <td><button type="button" class="btn-action btn-delete" title="Remove row" onclick="this.closest('tr').remove()"><svg class="act-icon" aria-hidden="true"><use href="#i-x"/></svg></button></td>
            `;
            tbody.appendChild(tr);
        }
        function addReturnRowWithProduct(productId, itemName, unit, issuedQty, specs, category){
            const tbody=document.getElementById('return-items-body');
            const rowId=tbody.rows.length;
            const tr=document.createElement('tr');
            tr.innerHTML=`
                <td><span style="font-weight:600;">${itemName}</span><input type="hidden" name="product_id[]" value="${productId}"></td>
                <td><span class="readonly-cell">${specs || '—'}</span></td>
                <td>${unit}</td>
                <td>${category || '—'}</td>
                <td><div class="fx21-field"><select name="condition_status[]" class="effect-21" required style="width:100%;padding:6px;font-size:12px;border:1px solid #ccc;border-radius:4px;background:#ffffff;"><option value="Serviceable">Serviceable</option><option value="Unserviceable">Unserviceable</option></select><span class="focus-border"><i></i></span></div></td>
                <td><span class="stock-info">${issuedQty}</span><input type="hidden" id="r-issued-val-${rowId}" value="${issuedQty}"></td>
                <td><div class="fx21-field" style="display:inline-block;"><input type="number" name="returned_quantity[]" id="r-qty-${rowId}" class="effect-21" min="1" max="${issuedQty}" placeholder="max ${issuedQty}" style="width:90px; padding:6px; border:1.5px solid #d0dbe5; border-radius:6px;" oninput="validateReturnQty(${rowId})" required><span class="focus-border"><i></i></span></div></td>
                <td><button type="button" class="btn-action btn-delete" title="Remove row" onclick="this.closest('tr').remove()"><svg class="act-icon" aria-hidden="true"><use href="#i-x"/></svg></button></td>
            `;
            tbody.appendChild(tr);
        }
        function validateReturnQty(rowId){
            const qtyInput=document.getElementById(`r-qty-${rowId}`);
            if(!qtyInput) return;
            const max=parseInt(qtyInput.max);
            const val=parseInt(qtyInput.value||0);
            if(max && val > max){
                qtyInput.setCustomValidity(`Exceeds issued ${max}`);
                qtyInput.reportValidity();
            } else qtyInput.setCustomValidity('');
        }
        function validateReturnForm(){
            const widHidden=document.getElementById('withdraw-id-hidden');
            if(!widHidden || !widHidden.value){ alert('Select a Withdraw Number from the list.'); return false; }
            const rows=document.querySelectorAll('#return-items-body tr');
            if(rows.length===0){ alert('Add at least one item.'); return false; }
            let ok=true, msg='';
            rows.forEach(tr=>{
                const qtyInput=tr.querySelector('input[name="returned_quantity[]"]');
                const prodInput=tr.querySelector('input[name="product_id[]"]');
                if(!prodInput || !prodInput.value){ ok=false; msg='Select product for each row.'; }
                const qty=parseInt(qtyInput.value||0);
                const max=parseInt(qtyInput.max);
                if(max && qty > max){ ok=false; msg=`Returned ${qty} exceeds issued ${max}.`; }
                if(qty<=0){ ok=false; msg='Quantity must be >0.'; }
            });
            if(!ok){ alert(msg); return false; }
            return true;
        }

        function shortRetNum(s){ s=String(s||''); if(s.indexOf('-')===-1) return s; const parts=s.split('-'); const tail=(parts.pop()||'').trim(); const head=(parts[0]||'').trim(); if(!tail||!head) return s; return head+'-'+tail; }
        function openViewModal(id){
            const c=document.getElementById('view-modal-content');
            c.innerHTML='Loading...';
            document.getElementById('view-modal').classList.remove('hidden');
            var printBtn = document.getElementById('view-print-btn');
            if (printBtn) printBtn.href = '/returns/print/' + id;
            fetch('/returns/details/'+id).then(r=>r.json()).then(data=>{
                if(data.error){ c.textContent=data.error; return; }
                document.getElementById('view-return-number').innerText=shortRetNum(data.header.return_number) + ' Details';
                let html=`<div style="display:grid; grid-template-columns:1fr 1fr; gap:8px; background:#f8fcff; border:1px solid #e2f0fb; border-radius:8px; padding:12px; margin-bottom:12px;">`;
                html+=`<div><strong>Return Number:</strong> <span title="${data.header.return_number||''}">${shortRetNum(data.header.return_number)}</span></div><div><strong>Ref Withdrawal:</strong> <span title="${data.header.ris_number||''}">${shortRetNum(data.header.ris_number) || '— Direct'}</span></div>`;
                html+=`<div><strong>Department:</strong> ${data.header.department}</div><div><strong>Returned By:</strong> ${data.header.Firstname} ${data.header.Lastname}</div>`;
                html+=`<div><strong>Reason:</strong> ${data.header.reason}</div><div><strong>Date:</strong> ${data.header.date_returned}</div>`;
                html+=`<div><strong>Status:</strong> <span class="badge badge-${(data.header.status||'').toLowerCase()}">${data.header.status}</span></div>`;
                if(data.header.approver_first) html+=`<div><strong>Approved By:</strong> ${data.header.approver_first} ${data.header.approver_last}</div>`;
                html+=`</div>`;
                html+=`<table class="item-table"><thead><tr><th>Item Name</th><th>Specification</th><th>Unit</th><th>Size</th><th>Category</th><th>Condition</th></tr></thead><tbody>`;
                data.items.forEach(i=>{
                    const condColor = i.condition_status==='Serviceable' ? '#2e7d32' : '#c62828';
                    html+=`<tr><td>${i.item_name}</td><td>${i.details || i.return_details || '—'}</td><td>${i.unit || '—'}</td><td>${i.size || '—'}</td><td>${i.category || '—'}</td><td style="font-weight:700; color:${condColor}">${i.condition_status}</td></tr>`;
                });
                html+=`</tbody></table>`;
                if(data.header.status==='Pending'){
                    html+=`<div style="margin-top:10px; padding:8px; background:#fff3cd; border:1px solid #ffe082; border-radius:6px; font-size:11px; color:#856404;">Pending — every line restocks on approve.</div>`;
                    document.getElementById('view-approve-area').innerHTML=`<button type="button" class="btn-modal-save" style="background:#2e7d32;display:inline-flex;align-items:center;justify-content:center;gap:6px;" onclick="openApproveModal(${data.header.return_id}, '${data.header.return_number}')"><svg class="act-icon" aria-hidden="true"><use href="#i-check"/></svg> Approve & Process</button><button type="button" class="btn-modal-cancel" style="display:inline-flex;align-items:center;justify-content:center;gap:6px;" onclick="rejectFromView(${data.header.return_id})"><svg class="act-icon" aria-hidden="true"><use href="#i-disapprove"/></svg> Reject</button>`;
                    document.getElementById('view-approve-area').classList.remove('hidden');
                } else {
                    document.getElementById('view-approve-area').classList.add('hidden');
                }
                c.innerHTML=html;
            });
        }
        function closeViewModal(){ document.getElementById('view-modal').classList.add('hidden'); document.getElementById('view-approve-area').classList.add('hidden'); }
        function rejectFromView(id){ openRejectModal(id, ''); }
        /* ===== PENDING-EDIT (v1): header fields + per-line qty/condition, native POST ===== */
        function escEditHtml(s){ return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
        function openEditReturnModal(id){
            const tbody=document.getElementById('return-edit-items-body');
            tbody.innerHTML='<tr><td colspan="5" style="text-align:center;padding:12px;color:#888;">Loading...</td></tr>';
            document.getElementById('edit-return-modal').classList.remove('hidden');
            document.getElementById('return-edit-form').action='/returns/update/'+id;
            fetch('/returns/details/'+id).then(r=>r.json()).then(data=>{
                if(data.error){ tbody.innerHTML='<tr><td colspan="5" style="text-align:center;color:#c62828;">'+escHtml(data.error)+'</td></tr>'; return; }
                if(data.header.status!=='Pending'){
                    alert('Return is '+data.header.status+' and locked as an immutable record. Only Pending returns can be edited.');
                    closeEditReturnModal();
                    return;
                }
                const h=data.header;
                const setVal=(id2,v)=>{ const el=document.getElementById(id2); if(el){ el.value=v||''; el.classList.toggle('has-content',!!(v||'')); } };
                setVal('edit-return-number', h.return_number);
                setVal('edit-return-withdraw', h.ris_number || 'Direct');
                setVal('edit-return-department', h.department);
                setVal('edit-return-reason', h.reason);
                setVal('edit-return-date', String(h.date_returned||'').slice(0,10));
                tbody.innerHTML='';
                (data.items||[]).forEach(i=>{
                    const tr=document.createElement('tr');
                    const cond=i.condition_status||'Serviceable';
                    tr.innerHTML=`<td><strong>${escEditHtml(i.item_name)}</strong><input type="hidden" name="product_id[]" value="${i.product_id}"></td>`
                        +`<td>${escEditHtml(i.return_details||i.details||'—')}</td>`
                        +`<td>${escEditHtml(i.unit||'pcs')}</td>`
                        +`<td><div class="fx21-field"><select name="condition_status[]" class="effect-21" required style="width:100%;padding:6px;font-size:12px;border:1px solid #ccc;border-radius:4px;background:#ffffff;"><option value="Serviceable"${cond==='Serviceable'?' selected':''}>Serviceable</option><option value="Unserviceable"${cond==='Unserviceable'?' selected':''}>Unserviceable</option></select><span class="focus-border"><i></i></span></div></td>`
                        +`<td><div class="fx21-field" style="display:inline-block;"><input type="number" name="returned_quantity[]" class="effect-21" min="1" value="${i.returned_quantity}" style="width:90px; padding:6px; border:1.5px solid #d0dbe5; border-radius:6px;" required><span class="focus-border"><i></i></span></div></td>`;
                    tbody.appendChild(tr);
                });
            }).catch(()=>{ tbody.innerHTML='<tr><td colspan="5" style="text-align:center;color:#c62828;">Failed to load return.</td></tr>'; });
        }
        function closeEditReturnModal(){ document.getElementById('edit-return-modal').classList.add('hidden'); }
        function validateEditReturnForm(){
            const rows=document.querySelectorAll('#return-edit-items-body tr');
            if(rows.length===0){ alert('Keep at least one item.'); return false; }
            for(const tr of rows){
                const qtyInput=tr.querySelector('input[name="returned_quantity[]"]');
                const condSel=tr.querySelector('select[name="condition_status[]"]');
                if(!qtyInput) continue;
                const qty=parseInt(qtyInput.value||0);
                if(!(qty>0)){ alert('Quantity must be >0.'); return false; }
                if(condSel && condSel.value!=='Serviceable' && condSel.value!=='Unserviceable'){ alert('Invalid condition.'); return false; }
            }
            return true;
        }
        let pendingApproveId=null;
        function openApproveModal(id, num){ pendingApproveId=id; document.getElementById('approve-return-number').innerText=num; document.getElementById('approve-modal').classList.remove('hidden'); }
        function closeApproveModal(){ document.getElementById('approve-modal').classList.add('hidden'); pendingApproveId=null; }
        function confirmApprove(){ if(!pendingApproveId) return; const f=document.getElementById('approve-hidden-form'); f.action='/returns/approve/'+pendingApproveId; f.submit(); }
        let pendingRejectId=null;
        function openRejectModal(id, num){ pendingRejectId=id; document.getElementById('reject-return-number').innerText=num||('RET-'+id); var btn=document.querySelector('#reject-modal .btn-modal-save'); if(btn){ btn.disabled=false; btn.style.opacity=''; btn.style.pointerEvents=''; } document.getElementById('reject-modal').classList.remove('hidden'); }
        function closeRejectModal(){ document.getElementById('reject-modal').classList.add('hidden'); pendingRejectId=null; }
        function confirmReject(){ if(!pendingRejectId) return; const f=document.getElementById('reject-hidden-form'); f.action='/returns/reject/'+pendingRejectId; f.submit(); }
        /* Return delete two-step (Admin page only): confirm modal, then
           admin-password gate posting the hidden delete form. */
        let deleteReturnId=null;
        function openDeleteReturnModal(id, num){
            deleteReturnId=id;
            const label=document.getElementById('delete-return-number-text');
            if(label) label.textContent=num||('RET-'+id);
            const m=document.getElementById('delete-return-modal');
            if(m) m.classList.remove('hidden');
        }
        function closeDeleteReturnModal(){
            deleteReturnId=null;
            const m=document.getElementById('delete-return-modal');
            if(m) m.classList.add('hidden');
        }
        function confirmDeleteReturn(){
            if(!deleteReturnId) return;
            const src=document.getElementById('delete-return-number-text');
            const dst=document.getElementById('delete-return-password-number-text');
            if(dst) dst.textContent=src?src.textContent:('RET-'+deleteReturnId);
            const pw=document.getElementById('delete-return-password');
            if(pw) pw.value='';
            const f=document.getElementById('delete-return-form');
            if(f) f.action='/returns/delete/'+deleteReturnId;
            const m1=document.getElementById('delete-return-modal');
            if(m1) m1.classList.add('hidden');
            const m2=document.getElementById('delete-return-password-modal');
            if(m2){ m2.classList.remove('hidden'); setTimeout(function(){ if(pw) pw.focus(); },60); }
        }
        function backToDeleteReturnModal(){
            const m2=document.getElementById('delete-return-password-modal');
            if(m2) m2.classList.add('hidden');
            if(deleteReturnId){
                const m1=document.getElementById('delete-return-modal');
                if(m1) m1.classList.remove('hidden');
            }
        }
    