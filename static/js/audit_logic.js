/* audit_logic.js — read-only Audit Log viewer.
   The table rows carry their full event as data-* attributes, so opening the
   detail modal needs no fetch and the page stays stateless. */
(function () {
    'use strict';

    function setText(id, value) {
        var el = document.getElementById(id);
        if (el) el.textContent = value || '—';
    }

    window.openAuditModal = function (btn) {
        var d = btn.dataset || {};
        setText('ad-id', d.logId ? '#' + d.logId : '');
        setText('ad-time', d.time);
        setText('ad-user', d.user);
        setText('ad-role', d.role);
        setText('ad-action', d.action);
        setText('ad-action-raw', d.actionRaw);
        setText('ad-entity', d.entity);
        setText('ad-detail', d.detail);
        setText('ad-result', d.result);
        setText('ad-ip', d.ip);
        setText('ad-method', d.method);
        setText('ad-path', d.path);
        setText('ad-status', d.status);
        var tech = document.getElementById('ad-tech');
        if (tech) tech.open = false;
        var modal = document.getElementById('audit-detail-modal');
        if (modal) modal.classList.remove('hidden');
    };

    window.closeAuditModal = function () {
        var modal = document.getElementById('audit-detail-modal');
        if (modal) modal.classList.add('hidden');
    };

    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') window.closeAuditModal();
    });

    document.addEventListener('click', function (e) {
        var modal = document.getElementById('audit-detail-modal');
        if (modal && e.target === modal) window.closeAuditModal();
    });
})();
