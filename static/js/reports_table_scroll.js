/* reports_table_scroll.js — one horizontal bar, under the sticky header.

   Native scrollbars live at the BOTTOM of their element, so a long register
   put the only horizontal scrollbar after the last row. The mirror bar above
   the table is now the ONLY horizontal control, and the table itself must not
   be a scroll container or the <thead> would stick to that container instead
   of the page.

   So the wrapper is `overflow-x: clip` (clips, never scrolls) and sideways
   panning is applied to the table as a translateX. A clip container is not a
   scrolling ancestor, which is what lets `position: sticky` on the <thead>
   resolve against `.main-wrapper` — the same scrollport the page header and
   the mirror use.

   `@supports not (overflow: clip)` keeps the old scrollLeft path for browsers
   without clip; there the header cannot stick to the page, but horizontal
   access still works. */

(function () {
    'use strict';

    function offsets(wrap, mirror, overflow) {
        var header = document.querySelector('.top-header');
        var main = document.querySelector('.main-wrapper');
        if (!header || !main) return;
        var base = header.getBoundingClientRect().bottom - main.getBoundingClientRect().top + 10;
        base = Math.round(base);
        mirror.style.setProperty('--rpt-mirror-top', base + 'px');
        /* Mirror is 16px tall with an 8px gap, so the header parks under it. */
        wrap.style.setProperty('--rpt-sticky-top', (base + (overflow ? 24 : 0)) + 'px');
    }

    function wire(wrap) {
        if (wrap.hasAttribute('data-rpt-scroll-bound')) return;
        var table = wrap.querySelector('table');
        var card = wrap.closest('.rpt-table-card, .compare-card, .dossier-card') || wrap.parentElement;
        var mirror = card ? card.querySelector('[data-rpt-scroll-mirror]') : null;
        var spacer = mirror ? mirror.firstElementChild : null;
        if (!table || !mirror || !spacer) return;
        wrap.setAttribute('data-rpt-scroll-bound', '1');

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
        document.querySelectorAll('[data-rpt-scroll]').forEach(wire);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
