/* inventory_history.js — the Inventory Ledger's floating Product History.

   WHAT IT DOES
     Clicking a PRD-xxx code opens a POP-UP window (no backdrop, no focus
     trap — the page behind stays usable) with three tabs: Delivered,
     Withdrawn, Returned. Each row opens that document's Reports dossier in
     a NEW tab, so the ledger and the window are never lost.

   WHERE THE NUMBERS COME FROM
     GET /inventory/product-history/<id> reads the SAME signed stock_movements
     rows that feed the three table columns, so a tab's total always equals
     the number that opened the window. A Pending IAR / RIS / Return has not
     moved stock, so it does not appear.

   STATE
     One window per product (a second product opens a second window).
     Position, active tab and minimized state persist in
     sessionStorage["cpsc.invHistory"], so a reload restores them. Minimized
     windows collect in a bottom-right dock (a browser cannot use the OS
     taskbar), and a dock pill restores one.

   WATCH OUT
     - Never fetch with `innerHTML` from the response: rows are built as
       nodes and filled with textContent.
     - The window sits at z-index 1200, BELOW the 9999 modal overlays, so a
       real modal still covers it. */

(function () {
    'use strict';

    var STORE_KEY = 'cpsc.invHistory';
    var TAB_KEYS = ['delivered', 'withdrawn', 'returned'];
    var TAB_LABELS = { delivered: 'Delivered', withdrawn: 'Withdrawn', returned: 'Returned' };
    var QTY_CLASS = { delivered: 'is-in', withdrawn: 'is-out', returned: '' };
    var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

    var wins = {};
    var zTop = 1200;
    var dock = null;
    var storeOk = true;

    /* ---------------------------------------------------------------------
       Persistence
       --------------------------------------------------------------------- */
    function readStore() {
        try {
            var raw = window.sessionStorage.getItem(STORE_KEY);
            var list = raw ? JSON.parse(raw) : [];
            return Object.prototype.toString.call(list) === '[object Array]' ? list : [];
        } catch (e) {
            storeOk = false;
            return [];
        }
    }

    function writeStore() {
        if (!storeOk) return;
        var list = [];
        Object.keys(wins).forEach(function (id) {
            var w = wins[id];
            if (!w) return;
            list.push({
                id: w.id, code: w.code, url: w.url,
                left: Math.round(w.left), top: Math.round(w.top),
                tab: w.tab, minimized: !!w.minimized
            });
        });
        try {
            window.sessionStorage.setItem(STORE_KEY, JSON.stringify(list));
        } catch (e) {
            storeOk = false;
        }
    }

    /* ---------------------------------------------------------------------
       Small helpers
       --------------------------------------------------------------------- */
    function clamp(value, lo, hi) {
        return Math.max(lo, Math.min(hi, value));
    }

    function safeId(value) {
        return String(value || '').replace(/[^0-9]/g, '');
    }

    function fmtDate(value) {
        var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(value || '');
        if (!m) return value || '—';
        return MONTHS[parseInt(m[2], 10) - 1] + ' ' + parseInt(m[3], 10) + ', ' + m[1];
    }

    function defaultPos(index) {
        var width = Math.min(470, Math.max(240, window.innerWidth - 20));
        var offset = 24 + (index % 4) * 26;
        return {
            left: clamp(window.innerWidth - width - offset, 8, Math.max(8, window.innerWidth - width - 8)),
            top: 120 + (index % 4) * 26
        };
    }

    function clampToViewport(rec, apply) {
        var maxLeft = Math.max(8, window.innerWidth - 90);
        var maxTop = Math.max(8, window.innerHeight - 64);
        rec.left = clamp(rec.left, 0, maxLeft);
        rec.top = clamp(rec.top, 0, maxTop);
        if (apply && rec.el) {
            rec.el.style.left = rec.left + 'px';
            rec.el.style.top = rec.top + 'px';
        }
    }

    function raise(rec) {
        zTop += 1;
        rec.el.style.zIndex = String(zTop);
    }

    /* ---------------------------------------------------------------------
       Window chrome
       --------------------------------------------------------------------- */
    function buildWindow(rec) {
        var numericId = safeId(rec.id);
        var box = document.createElement('section');
        box.className = 'ih-win';
        box.setAttribute('role', 'dialog');
        box.setAttribute('aria-modal', 'false');
        box.setAttribute('aria-labelledby', 'ih-title-' + numericId);
        box.setAttribute('data-ih-id', rec.id);
        box.setAttribute('tabindex', '-1');
        box.style.left = rec.left + 'px';
        box.style.top = rec.top + 'px';
        box.innerHTML =
            '<header class="ih-head" data-ih-drag>' +
                '<div class="ih-head-text">' +
                    '<h3 class="ih-title" id="ih-title-' + numericId + '">Product History</h3>' +
                    '<div class="ih-sub"><span class="ih-code"></span><span class="ih-name">Loading…</span></div>' +
                '</div>' +
                '<div class="ih-head-btns">' +
                    '<button type="button" class="ih-icon-btn" data-ih-min title="Minimize to the dock" aria-label="Minimize to the dock">&#8211;</button>' +
                    '<button type="button" class="ih-icon-btn ih-close" data-ih-close title="Close this window" aria-label="Close this window">&#10005;</button>' +
                '</div>' +
            '</header>' +
            '<div class="ih-meta" data-ih-meta hidden></div>' +
            '<div class="ih-tabs" role="tablist">' +
                TAB_KEYS.map(function (key) {
                    return '<button type="button" class="ih-tab" role="tab" aria-selected="false"' +
                           ' aria-controls="ih-panel-' + numericId + '" data-ih-tab="' + key + '">' +
                           TAB_LABELS[key] + ' <span class="ih-tab-count">0</span></button>';
                }).join('') +
            '</div>' +
            '<div class="ih-body" role="tabpanel" id="ih-panel-' + numericId + '" data-ih-body>' +
                '<div class="ih-note">Loading history…</div>' +
            '</div>' +
            '<footer class="ih-foot">' +
                '<span data-ih-total></span>' +
                '<span class="ih-foot-hint">Click a record to open Reports</span>' +
            '</footer>';

        rec.el = box;
        box.querySelector('.ih-code').textContent = rec.code || '';

        box.querySelector('[data-ih-min]').addEventListener('click', function () { minimize(rec); });
        box.querySelector('[data-ih-close]').addEventListener('click', function () { close(rec); });

        Array.prototype.forEach.call(box.querySelectorAll('[data-ih-tab]'), function (btn) {
            btn.addEventListener('click', function () { setTab(rec, btn.getAttribute('data-ih-tab')); });
        });

        box.addEventListener('pointerdown', function () { raise(rec); });
        bindDrag(rec);
        setTabButtons(rec);
    }

    function bindDrag(rec) {
        var head = rec.el.querySelector('[data-ih-drag]');
        head.addEventListener('pointerdown', function (e) {
            if (e.button !== 0) return;
            if (e.target && e.target.closest && e.target.closest('button')) return;
            var startX = e.clientX;
            var startY = e.clientY;
            var startLeft = parseFloat(rec.el.style.left) || 0;
            var startTop = parseFloat(rec.el.style.top) || 0;
            raise(rec);
            try { head.setPointerCapture(e.pointerId); } catch (err) { /* older browser */ }

            function move(ev) {
                rec.left = clamp(startLeft + (ev.clientX - startX), 0, Math.max(8, window.innerWidth - 90));
                rec.top = clamp(startTop + (ev.clientY - startY), 0, Math.max(8, window.innerHeight - 64));
                rec.el.style.left = rec.left + 'px';
                rec.el.style.top = rec.top + 'px';
            }
            function end(ev) {
                head.removeEventListener('pointermove', move);
                head.removeEventListener('pointerup', end);
                head.removeEventListener('pointercancel', end);
                try { head.releasePointerCapture(ev.pointerId); } catch (err) { /* already released */ }
                writeStore();
            }
            head.addEventListener('pointermove', move);
            head.addEventListener('pointerup', end);
            head.addEventListener('pointercancel', end);
            e.preventDefault();
        });
    }

    /* ---------------------------------------------------------------------
       Tabs + rows
       --------------------------------------------------------------------- */
    function setTabButtons(rec) {
        Array.prototype.forEach.call(rec.el.querySelectorAll('[data-ih-tab]'), function (btn) {
            var on = btn.getAttribute('data-ih-tab') === rec.tab;
            btn.classList.toggle('is-active', on);
            btn.setAttribute('aria-selected', on ? 'true' : 'false');
        });
    }

    function setTab(rec, key) {
        if (TAB_KEYS.indexOf(key) < 0) return;
        rec.tab = key;
        setTabButtons(rec);
        renderTab(rec);
        writeStore();
    }

    function fillMeta(rec) {
        var product = (rec.data && rec.data.product) || {};
        var meta = rec.el.querySelector('[data-ih-meta]');
        var nameEl = rec.el.querySelector('.ih-name');
        nameEl.textContent = product.product_name || rec.code || '';

        meta.innerHTML = '';
        var facts = [
            ['On hand', product.current_stock === 0 ? '0' : String(product.current_stock == null ? '—' : product.current_stock)],
            ['Unit', product.unit || 'pcs'],
            ['Category', product.category || '—']
        ];
        facts.forEach(function (pair) {
            var item = document.createElement('span');
            item.className = 'ih-meta-item';
            item.appendChild(document.createTextNode(pair[0] + ' '));
            var strong = document.createElement('strong');
            strong.textContent = pair[1];
            item.appendChild(strong);
            meta.appendChild(item);
        });
        meta.removeAttribute('hidden');
    }

    function fillCounts(rec) {
        var tabs = (rec.data && rec.data.tabs) || {};
        Array.prototype.forEach.call(rec.el.querySelectorAll('[data-ih-tab]'), function (btn) {
            var key = btn.getAttribute('data-ih-tab');
            var count = (tabs[key] && tabs[key].count) || 0;
            var badge = btn.querySelector('.ih-tab-count');
            if (badge) badge.textContent = String(count);
        });
    }

    function buildRow(rec, row) {
        var link = document.createElement('a');
        link.className = 'ih-row';
        link.href = row.url || '#';
        link.target = '_blank';
        link.rel = 'noopener';
        link.title = 'Open ' + (row.number || 'this record') + ' in Reports (new tab)';

        var main = document.createElement('span');
        main.className = 'ih-row-main';
        var doc = document.createElement('span');
        doc.className = 'ih-row-doc';
        doc.textContent = row.number || '—';
        main.appendChild(doc);

        var partyText = row.party || '';
        if (rec.tab === 'withdrawn' && row.purpose) {
            partyText = partyText ? partyText + ' · ' + row.purpose : row.purpose;
        }
        var party = document.createElement('span');
        party.className = 'ih-row-party';
        party.textContent = partyText || '—';
        main.appendChild(party);

        var side = document.createElement('span');
        side.className = 'ih-row-side';

        if (rec.tab === 'returned' && row.condition_status) {
            var chip = document.createElement('span');
            var unserv = row.condition_status === 'Unserviceable';
            chip.className = 'ih-chip ' + (unserv ? 'ih-chip-unserv' : 'ih-chip-svc');
            chip.textContent = row.condition_status;
            side.appendChild(chip);
        }

        var qty = document.createElement('span');
        qty.className = 'ih-qty ' + (QTY_CLASS[rec.tab] || '');
        qty.textContent = (rec.tab === 'withdrawn' ? '-' : '+') + (row.qty || 0);
        side.appendChild(qty);

        var date = document.createElement('span');
        date.className = 'ih-row-date';
        date.textContent = fmtDate(row.date);
        side.appendChild(date);

        link.appendChild(main);
        link.appendChild(side);
        return link;
    }

    function renderTab(rec) {
        var body = rec.el.querySelector('[data-ih-body]');
        var totalEl = rec.el.querySelector('[data-ih-total]');
        if (!rec.loaded) return;

        var tab = (rec.data.tabs && rec.data.tabs[rec.tab]) || { rows: [], count: 0, total: 0 };
        var rows = tab.rows || [];

        body.innerHTML = '';
        if (!rows.length) {
            var note = document.createElement('div');
            note.className = 'ih-note';
            note.textContent = 'No ' + TAB_LABELS[rec.tab].toLowerCase() + ' records for this item yet.';
            body.appendChild(note);
        } else {
            rows.forEach(function (row) { body.appendChild(buildRow(rec, row)); });
        }
        body.scrollTop = 0;

        totalEl.innerHTML = '';
        totalEl.appendChild(document.createTextNode('Total ' + TAB_LABELS[rec.tab].toLowerCase() + ': '));
        var strong = document.createElement('strong');
        strong.textContent = String(tab.total || 0);
        totalEl.appendChild(strong);
    }

    function showError(rec, message) {
        var body = rec.el.querySelector('[data-ih-body]');
        body.innerHTML = '';
        var note = document.createElement('div');
        note.className = 'ih-note is-error';
        note.textContent = message;
        body.appendChild(note);
        var totalEl = rec.el.querySelector('[data-ih-total]');
        if (totalEl) totalEl.textContent = '';
    }

    /* ---------------------------------------------------------------------
       Fetch
       --------------------------------------------------------------------- */
    function load(rec) {
        if (rec.loaded || rec.loading) return;
        rec.loading = true;
        fetch(rec.url, {
            headers: { 'X-Requested-With': 'XMLHttpRequest' },
            credentials: 'same-origin'
        })
            .then(function (res) {
                return res.json().catch(function () {
                    return { ok: false, error: 'The server returned an unexpected response.' };
                });
            })
            .then(function (data) {
                if (!data || !data.ok) {
                    showError(rec, (data && data.error) || 'Could not load this product\'s history.');
                    return;
                }
                rec.data = data;
                rec.loaded = true;
                fillMeta(rec);
                fillCounts(rec);
                renderTab(rec);
            })
            .catch(function () {
                showError(rec, 'Could not load this product\'s history. Check the connection and try again.');
            })
            .then(function () {
                rec.loading = false;
            });
    }

    /* ---------------------------------------------------------------------
       Dock (minimized windows)
       --------------------------------------------------------------------- */
    function ensureDock() {
        if (dock && document.body.contains(dock)) return dock;
        dock = document.createElement('div');
        dock.className = 'ih-dock';
        dock.setAttribute('aria-label', 'Minimized product history windows');
        dock.hidden = true;
        document.body.appendChild(dock);
        return dock;
    }

    function updateDock() {
        var host = ensureDock();
        host.innerHTML = '';
        var minimized = Object.keys(wins).filter(function (id) { return wins[id] && wins[id].minimized; });
        minimized.forEach(function (id) {
            var rec = wins[id];
            var wrap = document.createElement('div');
            wrap.className = 'ih-pill-wrap';

            var pill = document.createElement('button');
            pill.type = 'button';
            pill.className = 'ih-pill';
            pill.title = 'Restore ' + (rec.code || 'product history');
            var code = document.createElement('span');
            code.className = 'ih-pill-code';
            code.textContent = rec.code || '';
            var name = document.createElement('span');
            name.className = 'ih-pill-name';
            name.textContent = (rec.data && rec.data.product && rec.data.product.product_name) || 'Product history';
            pill.appendChild(code);
            pill.appendChild(name);
            pill.addEventListener('click', function () { restore(rec); });

            var dismiss = document.createElement('button');
            dismiss.type = 'button';
            dismiss.className = 'ih-pill-x';
            dismiss.title = 'Close ' + (rec.code || 'this window');
            dismiss.setAttribute('aria-label', 'Close ' + (rec.code || 'this window'));
            dismiss.textContent = '✕';
            dismiss.addEventListener('click', function () { close(rec); });

            wrap.appendChild(pill);
            wrap.appendChild(dismiss);
            host.appendChild(wrap);
        });
        host.hidden = minimized.length === 0;
    }

    /* ---------------------------------------------------------------------
       Open / minimize / restore / close
       --------------------------------------------------------------------- */
    function minimize(rec) {
        rec.minimized = true;
        rec.el.classList.add('is-minimized');
        rec.el.setAttribute('aria-hidden', 'true');
        updateDock();
        writeStore();
    }

    function restore(rec) {
        rec.minimized = false;
        rec.el.classList.remove('is-minimized');
        rec.el.removeAttribute('aria-hidden');
        raise(rec);
        clampToViewport(rec, true);
        if (!rec.loaded) load(rec);
        focusWindow(rec);
        updateDock();
        writeStore();
    }

    function close(rec) {
        if (!rec) return;
        if (rec.el && rec.el.parentNode) rec.el.parentNode.removeChild(rec.el);
        delete wins[rec.id];
        updateDock();
        writeStore();
    }

    function focusWindow(rec) {
        if (rec.el && rec.el.focus) {
            try { rec.el.focus({ preventScroll: true }); } catch (e) { rec.el.focus(); }
        }
    }

    function openFromTrigger(btn) {
        var id = btn.getAttribute('data-product-id');
        var url = btn.getAttribute('data-history-url');
        if (!id || !url) return;
        var existing = wins[id];
        if (existing) {
            if (existing.minimized) restore(existing);
            else { raise(existing); focusWindow(existing); }
            return;
        }
        var pos = defaultPos(Object.keys(wins).length);
        var rec = {
            id: String(id),
            code: btn.getAttribute('data-product-code') || '',
            url: url,
            left: pos.left,
            top: pos.top,
            tab: 'delivered',
            minimized: false,
            el: null,
            loaded: false,
            loading: false,
            data: null
        };
        wins[rec.id] = rec;
        buildWindow(rec);
        document.body.appendChild(rec.el);
        raise(rec);
        focusWindow(rec);
        load(rec);
        writeStore();
    }

    /* ---------------------------------------------------------------------
       Boot
       --------------------------------------------------------------------- */
    function bindTriggers() {
        Array.prototype.forEach.call(document.querySelectorAll('[data-history-url]'), function (btn) {
            btn.addEventListener('click', function () { openFromTrigger(btn); });
        });
    }

    function restoreStoredWindows() {
        readStore().forEach(function (item) {
            if (!item || item.id == null || !item.url) return;
            var id = String(item.id);
            if (wins[id]) return;
            var rec = {
                id: id,
                code: item.code || '',
                url: item.url,
                left: Number(item.left) || 0,
                top: Number(item.top) || 0,
                tab: TAB_KEYS.indexOf(item.tab) >= 0 ? item.tab : 'delivered',
                minimized: !!item.minimized,
                el: null,
                loaded: false,
                loading: false,
                data: null
            };
            wins[id] = rec;
            buildWindow(rec);
            document.body.appendChild(rec.el);
            clampToViewport(rec, true);
            if (rec.minimized) rec.el.classList.add('is-minimized');
            if (!rec.minimized) load(rec);
        });
        updateDock();
    }

    function init() {
        restoreStoredWindows();
        bindTriggers();

        document.addEventListener('keydown', function (e) {
            if (e.key !== 'Escape') return;
            var active = document.activeElement;
            var host = active && active.closest ? active.closest('.ih-win') : null;
            if (host) close(wins[host.getAttribute('data-ih-id')]);
        });

        window.addEventListener('resize', function () {
            Object.keys(wins).forEach(function (id) {
                var rec = wins[id];
                if (!rec || !rec.el) return;
                clampToViewport(rec, true);
            });
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
