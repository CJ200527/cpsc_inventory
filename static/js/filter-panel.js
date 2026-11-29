/* filter-panel.js — the Chart Filters panel and its triggers.
   --------------------------------------------------------------------------
   FILE MAP (search these names to jump):
     triggerFor(panel) ......... find the funnel button that owns a panel.
     place(panel, trigger) ..... position the floating panel under its funnel.
     bindLegacy() .............. path 1: panel nested inside `.filter-wrap`.
     bindScripted() ............ path 2: body-level panel + data-filter-trigger.
     bindReposition() .......... re-place the panel when the page scrolls.
     syncWeek() ................ the Week row only shows for a month period.
     toggleNotif() / bindNotifs()  the header bell (same open/close rules).
     second IIFE at the bottom . "one filter family at a time" + year guard.

   TWO binding patterns live here and BOTH must keep working.

   1. LEGACY (module list pages + the Staff dashboard): each `.filter-wrap`
      holds a funnel `.filter-btn` and a `.filter-panel` absolutely positioned
      INSIDE that wrap, so the script only has to toggle the `.open` class.

   2. SCRIPT-PLACED (the Admin analytics cards): the panel is a body-level
      card and the funnels sit in the analytics cards they filter, so the
      script measures the clicked funnel and positions a `position:fixed`
      panel under it.

   A past pass replaced path 1 with path 2 and silently killed the filter
   dropdown on all 16 list pages, because only /admin_dashboard was ever
   tested. Keep both paths. There is NO automated guard for this right now
   (verify_filter_bindings.py was never committed), so after touching this
   file open one list page (e.g. /pr) AND /admin_dashboard and click
   the funnel on each.

   The same file also binds the header notification bell (toggleNotif /
   bindNotifs), because it uses the identical open / outside-click / Escape
   contract. Any template that renders `.notif-bell` must load this script.

   The panel carries its own GET form, so Apply is a native submit and Clear
   is a plain link. Buttons speak the decision-modal language
   (btn-modal-save btn-confirm-go / btn-modal-cancel).
   -------------------------------------------------------------------------- */

(function () {
    'use strict';

    var TRIGGER = '[data-filter-trigger]';
    /* CHANGE HERE: MARGIN = closest the pop-out may come to the screen edge.
       GAP = distance between the funnel button and the panel. Both are px.
       Raise GAP to detach the panel a little further from its funnel. */
    var MARGIN = 10;      /* keep the panel this far from the viewport edge */
    var GAP = 8;          /* gap between the funnel and the panel          */
    /* CHANGE HERE: MIN_CAP = if less room than this exists below/above the
       funnel, the panel stops hugging it and takes the full viewport height
       instead. Lower it to keep the panel attached in tighter spots. */
    var MIN_CAP = 90;     /* a panel thinner than this is useless           */

    /* The funnel that owns a given panel, whichever pattern it came from. */
    function triggerFor(panel) {
        if (!panel) return null;
        var legacyWrap = panel.closest('.filter-wrap');
        if (legacyWrap) return legacyWrap.querySelector('.filter-btn');
        if (!panel.id) return null;
        return document.querySelector('[data-filter-trigger][aria-controls="'
            + panel.id + '"]');
    }

    function closePanel(panel, restoreFocus) {
        if (!panel) return;
        panel.classList.remove('open');
        var trigger = triggerFor(panel);
        if (trigger) {
            trigger.classList.remove('open');
            trigger.setAttribute('aria-expanded', 'false');
            if (restoreFocus && document.activeElement !== trigger) {
                try { trigger.focus(); } catch (err) { /* not focusable */ }
            }
        }
        panel.style.maxHeight = '';
        panel.style.overflowY = '';
    }

    function closeAllPanels(restoreFocus) {
        document.querySelectorAll('.filter-panel.open').forEach(function (p) {
            closePanel(p, restoreFocus);
        });
    }

    /* Place the panel under its funnel: right-aligned with it (the funnel
       sits at the right of a card header, so a right-aligned panel reads as
       belonging to it), clamped inside the viewport, and ALWAYS attached to
       the funnel. If the panel is too tall to fit below, it flips above when
       there is more room there; if it fits neither way it is capped and
       scrolls internally rather than detaching and floating in the middle of
       the screen. */
    function place(panel, trigger) {
        if (!panel || !trigger) return;
        var rect = trigger.getBoundingClientRect();
        var vw = window.innerWidth || document.documentElement.clientWidth;
        var vh = window.innerHeight || document.documentElement.clientHeight;

        /* measure the natural size */
        panel.style.maxHeight = '';
        panel.style.overflowY = 'visible';
        var w = panel.offsetWidth;
        var h = panel.offsetHeight;

        var spaceBelow = Math.max(0, vh - rect.bottom - GAP - MARGIN);
        var spaceAbove = Math.max(0, rect.top - GAP - MARGIN);

        var top, cap = null;
        if (h <= spaceBelow) {
            top = rect.bottom + GAP;
        } else if (h <= spaceAbove) {
            top = rect.top - GAP - h;
        } else if (spaceAbove > spaceBelow) {
            top = rect.top - GAP - spaceAbove;
            cap = spaceAbove;
        } else {
            top = rect.bottom + GAP;
            cap = spaceBelow;
        }
        if (cap !== null && cap < MIN_CAP) {
            /* No room either side of the funnel: fall back to a full-height
               panel at the top of the viewport. Still visible, still usable. */
            top = MARGIN;
            cap = vh - 2 * MARGIN;
        }

        var left = rect.right - w;
        if (left < MARGIN) left = MARGIN;
        if (left + w > vw - MARGIN) left = Math.max(MARGIN, vw - MARGIN - w);

        panel.style.left = Math.round(left) + 'px';
        panel.style.top = Math.round(top) + 'px';
        panel.style.maxHeight = cap === null ? '' : Math.round(cap) + 'px';
        panel.style.overflowY = cap === null ? 'visible' : 'auto';
    }

    /* Show the Week row only when the period is a month: a week belongs to a
       month, so it is meaningless for All Time / This Year / a quarter. */
    function bindWeekToggle(panel) {
        if (panel.hasAttribute('data-week-bound')) {
            /* Already bound - but the panel may have been re-rendered, so
               refresh the visibility anyway. */
            var w0 = panel.querySelector('[data-filter-week]');
            var s0 = panel.querySelector('[data-filter-period]');
            if (s0 && w0) syncWeek(s0, w0, panel);
            return;
        }
        panel.setAttribute('data-week-bound', '1');
        var sel = panel.querySelector('[data-filter-period]');
        var field = panel.querySelector('[data-week-field]');
        if (!sel || !field) return;
        sel.addEventListener('change', function () { syncWeek(sel, null, panel); });
        syncWeek(sel, null, panel);
    }

    /* A week belongs to a month, so the Week row is meaningless for
       All Time / This Year / Last Year / a quarter. */
    function syncWeek(sel, _unused, panel) {
        var field = panel.querySelector('[data-week-field]');
        if (!field) return;
        var v = sel.value;
        var isMonth = (v === 'This Month')
            || !!panel.querySelector('option[value="' + v + '"][data-is-month]');
        field.hidden = !isMonth;
        if (!isMonth) {
            var w = panel.querySelector('[data-filter-week]');
            if (w) w.value = '0';
        }
    }

    /* The legacy panel hangs under its funnel by CSS alone. A four-field card
       (the Acceptance tab) is ~50px taller than the Deliveries one, so on a
       short screen it runs past the bottom edge and the reader has to scroll
       the page to reach Apply - which reads as a stray scrollbar beside the
       pop-out. Prefer the side that holds it whole; when neither side does
       (a very short window), keep it fully on screen and let it overlap its
       own toolbar. Measured AFTER `.open` is set, because a display:none
       panel has no height. Inline offsets are cleared on every open so the
       CSS anchor is the default. */
    function fitLegacyPanel(pop, btn) {
        pop.classList.remove('drop-up');
        pop.style.top = '';
        pop.style.bottom = '';
        pop.style.maxHeight = '';
        pop.style.overflowY = '';
        var panelH = pop.getBoundingClientRect().height;
        if (!panelH) return;
        var btnRect = btn.getBoundingClientRect();
        var vh = window.innerHeight || document.documentElement.clientHeight;
        var roomBelow = vh - btnRect.bottom - 10;
        var roomAbove = btnRect.top - 10;
        if (panelH <= roomBelow) return;              /* CSS default: below */
        if (panelH <= roomAbove) {                    /* whole panel above */
            pop.classList.add('drop-up');
            return;
        }
        /* Fits neither way: clamp it inside the viewport. */
        var natTop = roomAbove > roomBelow
            ? btnRect.top - 10 - panelH
            : btnRect.bottom + 10;
        var maxTop = vh - 8 - panelH;
        var top = Math.min(Math.max(8, natTop), Math.max(8, maxTop));
        if (panelH > vh - 16) {
            pop.style.maxHeight = (vh - 16) + 'px';
            pop.style.overflowY = 'auto';
            top = 8;
        }
        pop.style.top = Math.round(top - btnRect.top) + 'px';
        pop.style.bottom = 'auto';
    }

    function bindLegacy() {
        document.querySelectorAll('.filter-wrap').forEach(function (wrap) {
            var btn = wrap.querySelector('.filter-btn');
            var pop = wrap.querySelector('.filter-panel');
            /* Look the panel up FIRST. The bound flag must only be set once
               the panel is actually in hand - otherwise a wrap whose panel has
               not been parsed yet is flagged as bound and then abandoned, and
               the second pass skips it. That is what silently killed the
               funnel on the admin dashboard. */
            if (!btn || !pop) return;
            if (wrap.hasAttribute('data-panel-bound')) return;
            wrap.setAttribute('data-panel-bound', '1');
            btn.addEventListener('click', function (e) {
                e.stopPropagation();
                var willOpen = !pop.classList.contains('open');
                closeAllPanels(false);
                pop.classList.toggle('open', willOpen);
                if (willOpen) fitLegacyPanel(pop, btn);
                btn.classList.toggle('open', willOpen);
                btn.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
            });
            var cancel = wrap.querySelector('[data-filter-cancel]');
            if (cancel && !cancel.hasAttribute('data-cancel-bound')) {
                cancel.setAttribute('data-cancel-bound', '1');
                cancel.addEventListener('click', function () { closeAllPanels(false); });
            }
        });
    }

    function bindScripted() {
        document.querySelectorAll(TRIGGER).forEach(function (btn) {
            var id = btn.getAttribute('aria-controls');
            var pop = id ? document.getElementById(id) : null;
            /* Same rule as bindLegacy: find the panel FIRST, and only then
               claim the trigger. A trigger whose panel has not been parsed yet
               must stay claimable, or the later pass skips it and the funnel
               does nothing at all. */
            if (!pop) return;
            if (btn.hasAttribute('data-trigger-bound')) return;
            btn.setAttribute('data-trigger-bound', '1');
            btn.addEventListener('click', function (e) {
                e.stopPropagation();
                var willOpen = !pop.classList.contains('open');
                closeAllPanels(false);
                if (!willOpen) return;
                pop.classList.add('open');
                btn.classList.add('open');
                btn.setAttribute('aria-expanded', 'true');
                place(pop, btn);
                bindWeekToggle(pop);
            });
            var cancel = pop.querySelector('[data-filter-cancel]');
            if (cancel && !cancel.hasAttribute('data-cancel-bound')) {
                cancel.setAttribute('data-cancel-bound', '1');
                cancel.addEventListener('click', function () { closeAllPanels(false); });
            }
            /* Bind the Week row now, so its visibility is already right the
               first time the panel is opened. */
            bindWeekToggle(pop);
        });
    }

    /* A script-placed panel is position:fixed, so it does NOT travel with
       the page: when the page scrolls the funnel moves under it and the panel
       must be re-measured. Capture phase catches inner scrollers too. */
    function bindReposition() {
        if (window.__cpscFilterReposition) return;
        window.__cpscFilterReposition = true;
        var reposition = function () {
            document.querySelectorAll('.filter-panel.open').forEach(function (p) {
                var t = triggerFor(p);
                if (t && p.closest('.filter-wrap')) return;   // legacy: CSS places it
                place(p, t);
            });
        };
        window.addEventListener('scroll', reposition, true);
        window.addEventListener('resize', reposition);
    }

    function closeNotifs(except) {
        document.querySelectorAll('.notif-panel.open').forEach(function (p) {
            if (p === except) return;
            p.classList.remove('open');
            var wrap = p.closest('.notif-wrap');
            var btn = wrap ? wrap.querySelector('.notif-bell') : null;
            if (btn) { btn.classList.remove('open'); btn.setAttribute('aria-expanded', 'false'); }
        });
    }

    document.addEventListener('click', function (e) {
        var pop = e.target.closest ? e.target.closest('.filter-panel') : null;
        if (pop) return;
        closeAllPanels(false);
        var npop = e.target.closest ? e.target.closest('.notif-panel') : null;
        if (npop) return;
        closeNotifs(null);
    });
    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') { closeAllPanels(true); closeNotifs(null); }
    });
    document.addEventListener('DOMContentLoaded', function () {
        bindLegacy();
        bindScripted();
        bindReposition();
    });
    bindLegacy();
    bindScripted();
    bindReposition();

    // Notification bell toggles (same open/outside/Escape contract).
    // Bound here (not inline) with stopPropagation, so the document
    // closer below can never double-toggle the just-opened panel.
    function toggleNotif(btn) {
        var wrap = btn.closest('.notif-wrap');
        if (!wrap) return;
        var pop = wrap.querySelector('.notif-panel');
        if (!pop) return;
        var willOpen = !pop.classList.contains('open');
        closeAllPanels(false);
        closeNotifs(wrap);
        pop.classList.toggle('open', willOpen);
        btn.classList.toggle('open', willOpen);
        btn.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
    }
    function bindNotifs() {
        document.querySelectorAll('.notif-wrap').forEach(function (wrap) {
            if (wrap.hasAttribute('data-notif-bound')) return;
            wrap.setAttribute('data-notif-bound', '1');
            var btn = wrap.querySelector('.notif-bell');
            if (btn) {
                btn.addEventListener('click', function (e) {
                    e.stopPropagation();
                    toggleNotif(btn);
                });
            }
        });
    }
    document.addEventListener('DOMContentLoaded', bindNotifs);
    bindNotifs();
    window.toggleNotif = toggleNotif;
})();
/* ---- one filter family at a time (owner call 2026-10-17) ----
   The panel offers three families: the Defaults period, a Custom "By Date"
   range and a Custom "By Year" range. Left alone they fight each other - a
   period silently overrode the custom inputs and the analytics looked broken.
   So touching one family clears the others, and the server is told which one
   is in charge via the hidden `filter_mode` field, which it trusts over the
   raw inputs. The inactive families are dimmed so it is obvious before Apply
   which filter will actually run. Zero per-page code: bound by presence. */
(function () {
    'use strict';

    var MODE_INPUT = 'filter_mode_input';
    var DEFAULT_SEL = '[data-filter-default]';
    var CUSTOM_FAMILY = 'data-filter-custom';

    function init() {
        var modeInput = document.getElementById(MODE_INPUT);
        if (!modeInput || modeInput.hasAttribute('data-mode-bound')) return;
        modeInput.setAttribute('data-mode-bound', '1');

        var groups = Array.prototype.slice.call(
            document.querySelectorAll('.filter-group'));
        if (!groups.length) return;

        var defSel = document.querySelector(DEFAULT_SEL);
        var yearBox = document.getElementById('filter_year_input');
        var defGroup = defSel ? defSel.closest('.filter-group') : null;
        var subgroups = {};
        Array.prototype.slice.call(document.querySelectorAll('.filter-subgroup'))
            .forEach(function (sub) {
                var el = sub.querySelector('[' + CUSTOM_FAMILY + ']');
                if (el) subgroups[el.getAttribute(CUSTOM_FAMILY)] = sub;
            });

        /* Collect the inputs belonging to one family. */
        function inputsOf(kind) {
            return Array.prototype.slice.call(
                document.querySelectorAll('[' + CUSTOM_FAMILY + '="' + kind + '"]'));
        }

        function clearFamily(kind) {
            inputsOf(kind).forEach(function (el) {
                if (el.tagName === 'SELECT') el.value = '';
                else el.value = '';
            });
        }

        function familyComplete(kind) {
            return inputsOf(kind).some(function (el) {
                return el.value && el.value !== '';
            });
        }

        function paint(mode) {
            modeInput.value = mode;
            if (defGroup) defGroup.classList.toggle('is-muted', mode !== 'default');
            Object.keys(subgroups).forEach(function (kind) {
                subgroups[kind].classList.toggle('is-muted', kind !== mode);
            });
        }

        /* Any edit inside a custom family takes charge and clears Defaults. */
        ['date', 'year'].forEach(function (kind) {
            inputsOf(kind).forEach(function (el) {
                var ev = (el.tagName === 'SELECT') ? 'change' : 'input';
                el.addEventListener(ev, function () {
                    if (!el.value) {
                        /* Cleared the last field of this family: fall back to
                           Defaults only if no other custom family is set. */
                        if (!familyComplete('date') && !familyComplete('year')) {
                            paint('default');
                        }
                        return;
                    }
                    if (defSel) defSel.value = '';
                    if (yearBox) yearBox.value = '';
                    // Only ONE custom family may be in charge.
                    if (kind === 'date') clearFamily('year');
                    else clearFamily('date');
                    paint(kind);
                });
            });
        });

        /* Choosing a Defaults period clears both custom families. */
        if (defSel) {
            defSel.addEventListener('change', function () {
                if (!defSel.value) {
                    paint('default');
                    return;
                }
                clearFamily('date');
                clearFamily('year');
                if (yearBox) yearBox.value = '';
                paint('default');
            });
        }
        if (yearBox) {
            yearBox.addEventListener('input', function () {
                if (!yearBox.value) return;
                if (defSel) defSel.value = '';
                clearFamily('date');
                clearFamily('year');
                paint('default');
            });
        }

        /* ---- End Year can never sit before Start Year (owner call 2026-10-17) ----
           Picking Start 2026 then End 2019 produced a URL the server had to
           refuse, and the refusal used to be silent - the charts fell back to
           the default period and it simply looked like the filter was broken.
           Now the impossible options are disabled at the source and the pair is
           checked again on submit, so it can never leave the browser. */
        var yFrom = document.getElementById('year_from_input');
        var yTo = document.getElementById('year_to_input');
        var yErr = document.getElementById('year_range_error');

        function syncYearRange() {
            if (!yFrom || !yTo) return true;
            var from = parseInt(yFrom.value, 10);
            var to = parseInt(yTo.value, 10);
            var haveBoth = !isNaN(from) && !isNaN(to);

            /* Disable End options earlier than Start (keep them visible so the
               select does not jump), and vice versa on Start. */
            Array.prototype.slice.call(yTo.options).forEach(function (o) {
                if (!o.value) return;
                var v = parseInt(o.value, 10);
                o.disabled = !isNaN(from) && v < from;
            });
            Array.prototype.slice.call(yFrom.options).forEach(function (o) {
                if (!o.value) return;
                var v = parseInt(o.value, 10);
                o.disabled = !isNaN(to) && v > to;
            });

            var bad = haveBoth && from > to;
            if (yErr) yErr.hidden = !bad;
            /* Report on both fields, not just End - the mistake is in the pair. */
            if (yFrom) yFrom.setAttribute('aria-invalid', bad ? 'true' : 'false');
            if (yTo) yTo.setAttribute('aria-invalid', bad ? 'true' : 'false');
            return !bad;
        }

        [yFrom, yTo].forEach(function (el) {
            if (!el) return;
            el.addEventListener('change', syncYearRange);
        });

        /* Last gate before the form can leave the browser. */
        var form = document.getElementById('filter_mode_input')
            ? document.getElementById('filter_mode_input').form : null;
        if (form) {
            form.addEventListener('submit', function (ev) {
                if (!syncYearRange()) {
                    ev.preventDefault();
                    if (yErr) yErr.hidden = false;
                    if (yTo && typeof yTo.focus === 'function') yTo.focus();
                }
            });
        }

        /* Initial state comes from the server, which already decided. */
        paint(modeInput.value || 'default');
        syncYearRange();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
