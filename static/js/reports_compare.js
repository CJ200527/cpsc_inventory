/* reports_compare.js — merged PR-vs-IAR compare selection (admin + staff).
   --------------------------------------------------------------------------
   Same merge pattern as pr_logic.js: checkboxes on the comparative ledger +
   a counter button that unlocks at 2+ selections. The button carries its
   destination in data-href-base, so one file serves both report pages with
   zero per-page code.

   Clicking Compare Selected no longer navigates: it opens the body-level
   #compare-modal and fetches the merged table from
   /reports/comparative/compare, so the ledger below is never pushed down and
   the page never reloads. The href still points at the old ?ids= URL, so
   middle-click / no-JS keeps working, and the inline section still renders
   for a bookmarked ?ids= link.
   -------------------------------------------------------------------------- */

(function () {
    var modal = null;
    var modalBody = null;
    var modalSub = null;
    var modalPrint = null;
    var closeBtn = null;
    var lastFocus = null;
    var pending = null;

    function setBtn(btn, label, base, ids) {
        if (!btn) return;
        btn.textContent = label + ' (' + ids.length + ')';
        if (ids.length >= 2) {
            btn.href = base + '?ids=' + ids.join(',');
            btn.classList.remove('is-disabled');
        } else {
            btn.href = '#';
            btn.classList.add('is-disabled');
        }
    }

    function selectedIds() {
        return Array.prototype.map.call(
            document.querySelectorAll('.merge-check:checked'),
            function (c) { return c.value; });
    }

    function refreshCompareBtn() {
        var ids = selectedIds();
        var cmp = document.getElementById('compare-btn');
        if (cmp) setBtn(cmp, 'Compare Selected', cmp.getAttribute('data-href-base') || '#', ids);
        var prt = document.getElementById('compare-print-btn');
        if (prt) setBtn(prt, '\ud83d\udda8 Print Compared', prt.getAttribute('data-href-base') || '#', ids);
    }

    function showNote(message, isError) {
        if (!modalBody) return;
        modalBody.innerHTML = '';
        var note = document.createElement('div');
        note.className = 'compare-modal-note' + (isError ? ' is-error' : '');
        note.textContent = message;
        modalBody.appendChild(note);
    }

    function openModal(ids) {
        if (!modal || !modalBody) return;
        lastFocus = document.activeElement;
        modalPrint.setAttribute('href',
            (modal.getAttribute('data-print-base') || '#') + '?ids=' + ids.join(','));
        modalPrint.classList.remove('is-disabled');
        modalSub.textContent = 'Merging ' + ids.length + ' purchase requests\u2026';
        showNote('Loading comparison\u2026', false);
        modal.classList.add('open');
        modal.setAttribute('aria-hidden', 'false');
        if (closeBtn) closeBtn.focus();

        if (pending && pending.abort) pending.abort();
        pending = (typeof AbortController === 'function') ? new AbortController() : null;

        var url = (modal.getAttribute('data-fragment-url') || '') + '?ids=' + ids.join(',');
        fetch(url, {
            credentials: 'same-origin',
            headers: { 'X-Requested-With': 'XMLHttpRequest' },
            signal: pending ? pending.signal : undefined
        }).then(function (res) {
            if (!res.ok) throw new Error('HTTP ' + res.status);
            return res.json();
        }).then(function (data) {
            if (!data.ok) {
                showNote(data.error || 'Could not load the comparison.', true);
                modalSub.textContent = 'Nothing to compare.';
                return;
            }
            modalBody.innerHTML = data.html;
            var skipped = (data.skipped && data.skipped.length)
                ? ' \u00b7 skipped: ' + data.skipped.join(', ') : '';
            modalSub.textContent = 'Merged ' + data.count + ' item' +
                (data.count === 1 ? '' : 's') + ' across ' + data.numbers.length +
                ' purchase requests' + skipped;
        }).catch(function (err) {
            if (err && err.name === 'AbortError') return;
            showNote('Could not load the comparison. Try again.', true);
            modalSub.textContent = 'Nothing to compare.';
        });
    }

    function closeModal() {
        if (!modal) return;
        modal.classList.remove('open');
        modal.setAttribute('aria-hidden', 'true');
        if (pending && pending.abort) pending.abort();
        pending = null;
        if (lastFocus && lastFocus.focus) lastFocus.focus();
    }

    function init() {
        modal = document.getElementById('compare-modal');
        if (modal) {
            modalBody = document.getElementById('compare-modal-body');
            modalSub = document.getElementById('compare-modal-sub');
            modalPrint = document.getElementById('compare-modal-print');
            closeBtn = modal.querySelector('[data-compare-close]');
        }
        refreshCompareBtn();
    }

    document.addEventListener('change', function (e) {
        if (e.target && e.target.id === 'merge-check-all') {
            document.querySelectorAll('.merge-check').forEach(function (c) { c.checked = e.target.checked; });
            refreshCompareBtn();
        } else if (e.target && e.target.classList && e.target.classList.contains('merge-check')) {
            var all = document.querySelectorAll('.merge-check');
            var checked = document.querySelectorAll('.merge-check:checked');
            var head = document.getElementById('merge-check-all');
            if (head) head.checked = all.length > 0 && checked.length === all.length;
            refreshCompareBtn();
        }
    });

    document.addEventListener('click', function (e) {
        var target = e.target;
        if (!target || !target.closest) return;
        if (target.closest('[data-compare-close]')) {
            closeModal();
            return;
        }
        if (target === modal) {          // backdrop click closes the viewer
            closeModal();
            return;
        }
        if (target.closest('#compare-btn')) {
            var ids = selectedIds();
            if (ids.length < 2) return;  // button is disabled-state
            e.preventDefault();
            openModal(ids);
        }
    });

    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' && modal && modal.classList.contains('open')) closeModal();
    });

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
