/* table_sticky_scroll.js — module dashboards' pinned tables, mirrored bar.

   Binds `[data-table-scroll]` wrappers (record tables and the dashboard
   panels that opt in). Identical mechanics to reports_table_scroll.js: the
   wrapper clips instead of scrolling, so `thead th` sticks to `.main-wrapper`
   and the table is panned with a translateX driven by the mirror bar.

   A page sheet must provide the matching `.table-scroll-*` markup and load
   table_sticky.css. The modal line-item tables do not need this script —
   their modal body is already the scrollport, so CSS alone pins the header. */

(function () {
    'use strict';

    function offsets(wrap, mirror, overflow) {
        var header = document.querySelector('.top-header');
        var main = document.querySelector('.main-wrapper');
        if (!header || !main) return;
        var base = header.getBoundingClientRect().bottom - main.getBoundingClientRect().top + 10;
        base = Math.round(base);
        mirror.style.setProperty('--table-mirror-top', base + 'px');
        /* Mirror is 16px tall with an 8px gap, so the header parks under it. */
        wrap.style.setProperty('--table-sticky-top', (base + (overflow ? 24 : 0)) + 'px');
    }

    function wire(wrap) {
        if (wrap.hasAttribute('data-table-scroll-bound')) return;
        var table = wrap.querySelector('table');
        var card = wrap.closest('.table-scroll-card') || wrap.parentElement;
        var mirror = card ? card.querySelector('[data-table-scroll-mirror]') : null;
        var spacer = mirror ? mirror.firstElementChild : null;
        if (!table || !mirror || !spacer) return;
        wrap.setAttribute('data-table-scroll-bound', '1');

        var clip = window.getComputedStyle(wrap).overflowX === 'clip';
        var lock = false;
        var current = 0;

        function maxX() {
            return Math.max(0, table.scrollWidth - wrap.clientWidth);
        }

        function setX(x) {
            current = Math.min(Math.max(0, x), maxX());
            if (clip) {
                table.style.transform = current ? 'translateX(-' + current + 'px)' : '';
                /* Frozen columns (data-table-freeze) counter-translate by the
                   same amount: transforms do not move layout, so sticky left
                   can never engage here. Published on the host so the CSS of
                   the first cells stays in lockstep with the table. */
                wrap.style.setProperty('--table-pan', current + 'px');
            } else {
                wrap.scrollLeft = current;
            }
        }

        function resize() {
            var overflow = table.scrollWidth > wrap.clientWidth + 1;
            mirror.classList.toggle('is-active', overflow);
            if (overflow) spacer.style.width = table.scrollWidth + 'px';
            offsets(wrap, mirror, overflow);
            setX(current);
        }

        mirror.addEventListener('scroll', function () {
            if (lock) return;
            lock = true;
            setX(mirror.scrollLeft);
            lock = false;
        });

        if (!clip) {
            wrap.addEventListener('scroll', function () {
                if (lock) return;
                lock = true;
                mirror.scrollLeft = wrap.scrollLeft;
                lock = false;
            });
        }

        window.addEventListener('resize', resize);
        if (document.fonts && document.fonts.ready) {
            document.fonts.ready.then(resize).catch(function () {});
        }
        if (typeof ResizeObserver !== 'undefined') {
            new ResizeObserver(resize).observe(wrap);
        }
        resize();
        window.addEventListener('load', resize);
    }

    function init() {
        document.querySelectorAll('[data-table-scroll]').forEach(wire);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
