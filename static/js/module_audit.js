/* module_audit.js — the per-module audit trail modal.

   One modal serves every working page. Each toolbar button carries
   `data-audit-open="<area>"`; the area allowlist lives in
   crud_audit.AUDIT_AREAS, so a button can only name a real module.

   The endpoint answers JSON with 401 when the session expired, so the modal
   shows a readable error instead of swallowing an HTML redirect. Every error
   string is written with textContent (never innerHTML): it is server text and
   must not be able to become markup. The rows themselves arrive already
   escaped from Jinja, which is why only that fragment uses innerHTML. */

(function () {
    'use strict';

    var modal, body, countEl, noteEl, periodEl, titleEl, subEl, lastFocus;
    var area = '';
    var token = 0;

    function setCount(total) {
        if (!countEl) return;
        countEl.textContent = total + (total === 1 ? ' event' : ' events');
    }

    function showNote(message, isError) {
        body.innerHTML = '';
        var note = document.createElement('div');
        note.className = 'audit-note' + (isError ? ' is-error' : '');
        note.textContent = message;
        body.appendChild(note);
    }

    function load() {
        if (!area || !modal) return;
        var ticket = ++token;
        showNote('Loading audit events…', false);
        var url = modal.getAttribute('data-fragment-url') +
            '?area=' + encodeURIComponent(area) +
            '&period=' + encodeURIComponent(periodEl.value);
        fetch(url, {
            headers: { 'X-Requested-With': 'XMLHttpRequest' },
            credentials: 'same-origin'
        })
            .then(function (res) {
                return res.json().catch(function () {
                    return { ok: false, error: 'The server returned an unexpected response.' };
                });
            })
            .then(function (data) {
                if (ticket !== token) return;   // a newer request already won
                if (!data.ok) {
                    setCount(0);
                    if (noteEl) noteEl.textContent = '';
                    showNote(data.error || 'Could not load audit events.', true);
                    return;
                }
                body.innerHTML = data.html;
                body.scrollTop = 0;
                setCount(data.count || 0);
                if (subEl) {
                    subEl.textContent = (data.label || 'This module') + ' · ' +
                        (data.count === 1 ? '1 event' : (data.count || 0) + ' events');
                }
                if (titleEl) titleEl.textContent = data.label ? '· ' + data.label : '';
                if (noteEl) {
                    noteEl.textContent = data.count > data.shown
                        ? 'Showing the latest ' + data.shown + ' of ' + data.count + '.'
                        : '';
                }
            })
            .catch(function () {
                if (ticket !== token) return;
                setCount(0);
                if (noteEl) noteEl.textContent = '';
                showNote('Could not load audit events. Check the connection and try again.', true);
            });
    }

    function open(btn) {
        area = (btn.getAttribute('data-audit-open') || '').trim();
        if (!area) return;
        lastFocus = document.activeElement;
        if (periodEl) periodEl.value = 'all';
        if (titleEl) titleEl.textContent = '';
        if (subEl) subEl.textContent = 'Events recorded for this module';
        if (noteEl) noteEl.textContent = '';
        modal.classList.add('open');
        modal.setAttribute('aria-hidden', 'false');
        load();
        var close = modal.querySelector('[data-audit-close]');
        if (close) close.focus();
    }

    function close() {
        if (!modal) return;
        modal.classList.remove('open');
        modal.setAttribute('aria-hidden', 'true');
        area = '';
        token++;                            // drop any in-flight response
        if (lastFocus && lastFocus.focus) lastFocus.focus();
    }

    function init() {
        modal = document.getElementById('module-audit-modal');
        if (!modal) return;
        body = document.getElementById('module-audit-body');
        countEl = document.getElementById('module-audit-count');
        noteEl = document.getElementById('module-audit-note');
        periodEl = document.getElementById('module-audit-period');
        titleEl = document.getElementById('module-audit-area');
        subEl = document.getElementById('module-audit-sub');

        document.querySelectorAll('[data-audit-open]').forEach(function (btn) {
            btn.addEventListener('click', function () { open(btn); });
        });
        modal.querySelectorAll('[data-audit-close]').forEach(function (btn) {
            btn.addEventListener('click', close);
        });
        modal.addEventListener('click', function (e) {
            if (e.target === modal) close();
        });
        if (periodEl) {
            periodEl.addEventListener('change', load);
        }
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
