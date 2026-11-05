/* reports_filters.js — the register filter panel's period select.
   Only From/To become usable for "Custom range": the server ignores both
   dates unless range=custom (report_specs.resolve_range reads them in that
   branch alone), so a stale value can never silently win. Toggling the
   disabled state here is purely so the panel tells the truth before Apply. */

(function () {
    'use strict';

    function sync(select) {
        var form = select.form || select.closest('form');
        if (!form) return;
        var isCustom = select.value === 'custom';
        form.querySelectorAll('[data-custom-range]').forEach(function (wrap) {
            wrap.classList.toggle('is-disabled', !isCustom);
            // The server also renders is-disabled on the .filter-field children,
            // and that class owns `pointer-events: none`. Toggling only the row
            // left the dates enabled but unclickable for a custom range.
            wrap.querySelectorAll('.filter-field').forEach(function (field) {
                field.classList.toggle('is-disabled', !isCustom);
            });
            wrap.querySelectorAll('input').forEach(function (field) {
                field.disabled = !isCustom;
            });
        });
    }

    function init() {
        var select = document.querySelector('[data-range-select]');
        if (!select || select.hasAttribute('data-range-bound')) return;
        select.setAttribute('data-range-bound', '1');
        select.addEventListener('change', function () { sync(select); });
        sync(select);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
