/* action-icons.js — THE single home of every action icon in the system.
   --------------------------------------------------------------------------
   Inline-SVG sprite injected once per page; every button references a symbol
   with <svg class="act-icon"><use href="#i-..."/></svg>. Inline SVG was
   chosen over CSS masks so icons render identically on every browser
   version — no mask engine involved at all. Strokes use currentColor, so
   each icon still inherits its button's color (green/red/slate/white).
   Geometry is arcs-free by design (lines, polylines, one circle element).
    Set: i-check (approve, thumbs-up) · i-disapprove (thumbs-down) ·
         i-x (delete/remove) · i-view (inspect) · i-edit · i-plus ·
         i-refresh · i-print (printer, A4 reports) · i-filter (funnel) · i-bell ·
         i-trash (delete record, lidded tray) · i-eye / i-eye-off (password
         reveal toggle) · i-ledger (stock movement history) ·
         i-download (CSV export) · i-moon / i-sun (Admin dark-mode switch).
    Empty states use i-clock / i-empty / i-alert — never an emoji typed into a
    template, which renders differently per machine.
   Loaded right after ui_helpers.js on every page that shows action buttons.
   -------------------------------------------------------------------------- */

(function () {
    if (document.getElementById('act-icon-sprite')) return;
    var NS = 'http://www.w3.org/2000/svg';
    var svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('id', 'act-icon-sprite');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('focusable', 'false');
    svg.setAttribute('width', '0');
    svg.setAttribute('height', '0');
    svg.style.position = 'absolute';
    // [symbol id, [[element, {attrs}, [children]], ...], stroke-width override].
    // i-check reuses the feather thumbs-down geometry mirrored vertically, so
    // both thumbs share a pixel-identical footprint and stroke (same visual
    // size and weight at 16px by construction, not by eyeballing).
    var defs = [
        ['i-check', [
            ['g', { transform: 'translate(0,24) scale(1,-1)' }, [
                ['path', { d: 'M10 15v4a3 3 0 0 0 3 3l4-9V2H6.28a2 2 0 0 0-2 1.7l-1.38 9a2 2 0 0 0 2 2.3zm7-13h2.67A2.31 2.31 0 0 1 22 4v7a2.31 2.31 0 0 1-2.33 2H17' }]
            ]]
        ]],
        ['i-disapprove', [['path', { d: 'M10 15v4a3 3 0 0 0 3 3l4-9V2H6.28a2 2 0 0 0-2 1.7l-1.38 9a2 2 0 0 0 2 2.3zm7-13h2.67A2.31 2.31 0 0 1 22 4v7a2.31 2.31 0 0 1-2.33 2H17' }]]],
        ['i-x', [['path', { d: 'M6 6l12 12M18 6L6 18' }]]],
        ['i-view', [['circle', { cx: '11', cy: '11', r: '6.5' }], ['path', { d: 'M16 16l4.5 4.5' }]]],
        ['i-edit', [['path', { d: 'M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19l-4 1z' }]]],
        ['i-plus', [['path', { d: 'M12 5v14M5 12h14' }]]],
        ['i-refresh', [['path', { d: 'M23 4v6h-6' }], ['path', { d: 'M1 20v-6h6' }], ['path', { d: 'M3.51 9a9 9 0 0 1 14.85-3.36L23 10' }], ['path', { d: 'M1 14l4.64 4.36A9 9 0 0 0 20.49 15' }]]],
        ['i-print', [['path', { d: 'M6 9V3h12v6' }], ['path', { d: 'M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2' }], ['rect', { x: '6', y: '14', width: '12', height: '7' }]]],
        ['i-filter', [['path', { d: 'M22 3H2l8 9.5V19l4 2v-8.5z' }]]],
        ['i-trash', [['path', { d: 'M3 7h18' }], ['path', { d: 'M9 7V4h6v3' }], ['path', { d: 'M5 7l1 13h12l1-13' }], ['path', { d: 'M10 11v6M14 11v6' }]]],
        ['i-eye', [['path', { d: 'M2.5 12C4.5 7.5 8 5 12 5s7.5 2.5 9.5 7c-2 4.5-5.5 7-9.5 7s-7.5-2.5-9.5-7z' }], ['circle', { cx: '12', cy: '12', r: '2.6', fill: 'currentColor', stroke: 'none' }]]],
        ['i-eye-off', [['path', { d: 'M2.5 12C4.5 7.5 8 5 12 5s7.5 2.5 9.5 7c-2 4.5-5.5 7-9.5 7s-7.5-2.5-9.5-7z' }], ['circle', { cx: '12', cy: '12', r: '2.6', fill: 'currentColor', stroke: 'none' }], ['path', { d: 'M4 4l16 16' }]]],
        ['i-bell', [['path', { d: 'M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9' }], ['path', { d: 'M13.73 21a2 2 0 0 1-3.46 0' }]]],
        // Empty-state glyphs (2026-10-17). These replace emoji that were being
        // typed straight into templates, which rendered differently per machine.
        // i-clock is the "no activity today" state; i-empty is the generic
        // "nothing in this period" state, so the two never look identical.
        ['i-clock', [
            ['circle', { cx: '12', cy: '12', r: '8.5' }],
            ['path', { d: 'M12 7.5V12l3.5 2.5' }]
        ]],
        ['i-empty', [
            ['rect', { x: '3.5', y: '5', width: '17', height: '15', rx: '1.5' }],
            ['path', { d: 'M3.5 10h17M8.5 5v15' }]
        ]],
        ['i-alert', [
            ['path', { d: 'M12 4.5l8.5 15h-17z' }],
            ['path', { d: 'M12 10v4' }],
            ['circle', { cx: '12', cy: '16.4', r: '0.9', fill: 'currentColor', stroke: 'none' }]
        ]],
        // i-lock (2026-11-01): the Change Password action on the settings
        // profile card. A genuinely new action, so it earns a new glyph rather
        // than borrowing the eye (reveal) or the alert triangle (warning).
        ['i-lock', [
            ['rect', { x: '4.5', y: '10.5', width: '15', height: '9.5', rx: '2' }],
            ['path', { d: 'M8 10.5V7.5a4 4 0 0 1 8 0v3' }]
        ]],
        // i-back (2026-11-02): return to the Reports menu. The refresh glyph
        // was standing in for it on the dossier, which read as "reload".
        ['i-back', [
            ['path', { d: 'M19 12H5' }],
            ['path', { d: 'M11 18l-6-6 6-6' }]
        ]],
        /* i-ledger (2026-11-02): opens the Inventory Ledger's movement
           history. A ruled book — the records themselves — so it cannot be
           mistaken for i-clock (empty state) or i-empty (no records). */
        ['i-ledger', [
            ['rect', { x: '4.5', y: '3.5', width: '15', height: '17', rx: '1.5' }],
            ['path', { d: 'M9 3.5v17' }],
            ['path', { d: 'M12.5 9h4M12.5 12.5h4M12.5 16h4' }]
        ]],
        /* i-download (2026-11-03): Export CSV on the report registers. An
           arrow into a tray — distinct from i-print (paper) and i-ledger
           (opening a record history), because this one saves a file. */
        ['i-download', [
            ['path', { d: 'M12 3v12' }],
            ['path', { d: 'M7 10l5 5 5-5' }],
            ['path', { d: 'M4 20h16' }]
        ]],
        /* i-moon / i-sun (2026-11-05): the dark-mode switch on Admin Settings.
           Two states of one control, so the button shows which mode is ON
           rather than making the reader infer it from a generic toggle. */
        ['i-moon', [
            ['path', { d: 'M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z' }]
        ]],
        ['i-sun', [
            ['circle', { cx: '12', cy: '12', r: '4' }],
            ['path', { d: 'M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4' }]
        ]]
    ];
    defs.forEach(function (d) {
        var sym = document.createElementNS(NS, 'symbol');
        sym.setAttribute('id', d[0]);
        sym.setAttribute('viewBox', '0 0 24 24');
        sym.setAttribute('fill', 'none');
        sym.setAttribute('stroke', 'currentColor');
        sym.setAttribute('stroke-width', d[2] || '2.2');
        sym.setAttribute('stroke-linecap', 'round');
        sym.setAttribute('stroke-linejoin', 'round');
        d[1].forEach(function (c) {
            var el = document.createElementNS(NS, c[0]);
            Object.keys(c[1]).forEach(function (k) { el.setAttribute(k, c[1][k]); });
            (c[2] || []).forEach(function (g) {
                var ch = document.createElementNS(NS, g[0]);
                Object.keys(g[1]).forEach(function (k) { ch.setAttribute(k, g[1][k]); });
                el.appendChild(ch);
            });
            sym.appendChild(el);
        });
        svg.appendChild(sym);
    });
    /* Sprite host: <head> when present, so the file can be loaded from the
       head (where it now lives) and every <use href="#i-..."> in the markup is
       already resolvable at parse time — no paint can ever show an empty icon
       slot, and a view-transition snapshot can never bake one in.
       <body> stays as the fallback for any future end-of-body load. */
    var host = document.head || document.body;
    if (host) host.insertBefore(svg, host.firstChild);
})();
