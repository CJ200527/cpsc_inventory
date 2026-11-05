/* stock_movements_modal.js — the Inventory Ledger's own movement history.

   Fetches /inventory/stock-movements on every open (the ledger is shared and
   can change between looks) and injects the rendered rows into the modal.
   This is NOT the Reports stock-movement register: that one applies a period
   and prints; this one is the ledger's unfiltered history.

   The endpoint answers JSON with 401 when the session expired, so the fetch
   shows a readable error instead of swallowing an HTML redirect. */

(function () {
    'use strict';

    var modal, body, countEl, lastFocus, loading = false;

    function setCount(n) {
        if (!countEl) return;
        countEl.textContent = n + ' record' + (n === 1 ? '' : 's');
    }

    function showNote(message, isError) {
        body.innerHTML = '';
        var note = document.createElement('div');
        note.className = 'sm-modal-note' + (isError ? ' is-error' : '');
        note.textContent = message;
        body.appendChild(note);
    }

    function load() {
        if (loading) return;
        loading = true;
        showNote('Loading stock movements…', false);
        fetch(modal.getAttribute('data-fragment-url'), {
            headers: { 'X-Requested-With': 'XMLHttpRequest' },
            credentials: 'same-origin'
        })
            .then(function (res) {
                return res.json().catch(function () {
                    return { ok: false, error: 'The server returned an unexpected response.' };
                });
            })
            .then(function (data) {
                if (!data.ok) {
                    setCount(0);
                    showNote(data.error || 'Could not load stock movements.', true);
                    return;
                }
                body.innerHTML = data.html;
                body.scrollTop = 0;
                setCount(data.count || 0);
            })
            .catch(function () {
                setCount(0);
                showNote('Could not load stock movements. Check the connection and try again.', true);
            })
            .then(function () {
                loading = false;
            });
    }

    function open() {
        lastFocus = document.activeElement;
        modal.classList.add('open');
        modal.setAttribute('aria-hidden', 'false');
        load();
        var close = modal.querySelector('[data-sm-close]');
        if (close) close.focus();
    }

    function close() {
        modal.classList.remove('open');
        modal.setAttribute('aria-hidden', 'true');
        if (lastFocus && lastFocus.focus) lastFocus.focus();
    }

    function init() {
        modal = document.getElementById('stock-movements-modal');
        if (!modal) return;
        body = document.getElementById('stock-movements-body');
        countEl = document.getElementById('sm-modal-count');

        document.querySelectorAll('[data-stock-movements-open]').forEach(function (btn) {
            btn.addEventListener('click', open);
        });
        modal.querySelectorAll('[data-sm-close]').forEach(function (btn) {
            btn.addEventListener('click', close);
        });
        modal.addEventListener('click', function (e) {
            if (e.target === modal) close();
        });
        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape' && modal.classList.contains('open')) close();
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
