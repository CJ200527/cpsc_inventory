/* kpi-icons.js — THE single home of every dashboard KPI icon.
   --------------------------------------------------------------------------
   Same architecture as action-icons.js / nav-icons.js: inline-SVG sprite
   injected once per page; every KPI card references a symbol with
   <svg class="kpi-icon"><use href="#k-..."/></svg>. Outline, minimalist,
   hand-drawn, arcs-free (lines, polylines, rects only) to match both icon
   families. Strokes use currentColor, so icons inherit their card's color
   with zero extra code. Geometry echoes nav-icons.js where concepts
   overlap (document, tray + arrows) so the dashboard speaks the same
   visual language as the sidebar.
    Set: k-alert (warning triangle) · k-pr (document) · k-iar (tray + down) ·
         k-withdraw (tray + up) · k-return (arrow into tray) ·
         k-asset (coin + peso bars) · k-products (2x2 grid) ·
         k-check (single approval check) · k-checks (dual approval checks) ·
         k-reject (ringed cross) · k-pending (hourglass, awaiting action) ·
         k-consumable (layered stack) · k-tools (mallet) · k-equipment (crate) ·
         k-users (paired busts) · k-movement (opposed in/out arrows).
   Loaded right after nav-icons.js on dashboard pages.
   -------------------------------------------------------------------------- */

(function () {
    if (document.getElementById('kpi-icon-sprite')) return;
    var NS = 'http://www.w3.org/2000/svg';
    var svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('id', 'kpi-icon-sprite');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('focusable', 'false');
    svg.setAttribute('width', '0');
    svg.setAttribute('height', '0');
    svg.style.position = 'absolute';
    // [symbol id, [[element, {attrs}, [children]], ...], stroke-width override].
    var defs = [
        ['k-alert', [
            ['path', { d: 'M12 3L22 20H2z' }],
            ['path', { d: 'M12 9v5' }],
            ['path', { d: 'M12 17v.5' }]
        ]],
        ['k-pr', [
            ['path', { d: 'M14 2H6v20h12V8z' }],
            ['path', { d: 'M14 2v6h6' }],
            ['path', { d: 'M9 13h6M9 17h6' }]
        ]],
        ['k-iar', [
            ['path', { d: 'M4 13v8h16v-8' }],
            ['path', { d: 'M12 4v8M8 8l4 4 4-4' }]
        ]],
        ['k-withdraw', [
            ['path', { d: 'M4 15v5h16v-5' }],
            ['path', { d: 'M12 16V6M8 10l4-4 4 4' }]
        ]],
        ['k-return', [
            ['path', { d: 'M5 11h9v9H5z' }],
            ['path', { d: 'M11 5l-6 6 6 6' }]
        ]],
        ['k-asset', [
            ['circle', { cx: '12', cy: '12', r: '8.5' }],
            ['path', { d: 'M12 7v10M9.5 9.5h4.5M9.5 12h5' }]
        ]],
        ['k-products', [
            ['rect', { x: '4', y: '4', width: '7', height: '7' }],
            ['rect', { x: '13', y: '4', width: '7', height: '7' }],
            ['rect', { x: '4', y: '13', width: '7', height: '7' }],
            ['rect', { x: '13', y: '13', width: '7', height: '7' }]
        ]],
        ['k-check', [
            ['path', { d: 'M5 12.5l4.5 4.5L19 7' }]
        ]],
        ['k-checks', [
            ['path', { d: 'M3 12.5l4 4L14 9' }],
            ['path', { d: 'M12 15l2.5 2.5L21 10.5' }]
        ]],
        ['k-reject', [
            ['circle', { cx: '12', cy: '12', r: '8.5' }],
            ['path', { d: 'M9 9l6 6M15 9l-6 6' }]
        ]],
        ['k-pending', [
            ['path', { d: 'M6 4h12' }],
            ['path', { d: 'M6 20h12' }],
            ['path', { d: 'M8 4l4 8-4 8' }],
            ['path', { d: 'M16 4l-4 8 4 8' }]
        ]],
        ['k-consumable', [
            ['path', { d: 'M6 6h12' }],
            ['path', { d: 'M4 12h16' }],
            ['path', { d: 'M6 18h12' }]
        ]],
        ['k-tools', [
            ['rect', { x: '11', y: '3', width: '9', height: '6' }],
            ['path', { d: 'M8 20L14 11' }]
        ]],
        ['k-equipment', [
            ['rect', { x: '4', y: '4', width: '16', height: '16' }],
            ['path', { d: 'M4 4l16 16M20 4L4 20' }]
        ]],
        ['k-users', [
            ['circle', { cx: '16', cy: '8', r: '2.6' }],
            ['path', { d: 'M12.5 19v-3l3.5-2 3.5 2v3' }],
            ['circle', { cx: '8.5', cy: '9', r: '3.2' }],
            ['path', { d: 'M3 20v-3.5L8.5 14l5.5 2.5V20' }]
        ]],
        /* k-movement (2026-11-02): the Stock Movement Ledger card. Two opposed
           arrows read as stock going out and coming in, which the single check
           (k-check) it borrowed before never said. */
        ['k-movement', [
            ['path', { d: 'M4 9h13M13 5l4 4-4 4' }],
            ['path', { d: 'M20 15H7M11 11l-4 4 4 4' }]
        ]]
    ];
    defs.forEach(function (d) {
        var sym = document.createElementNS(NS, 'symbol');
        sym.setAttribute('id', d[0]);
        sym.setAttribute('viewBox', '0 0 24 24');
        sym.setAttribute('fill', 'none');
        sym.setAttribute('stroke', 'currentColor');
        sym.setAttribute('stroke-width', d[2] || '2');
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
       head (where it now lives) and every <use href="#k-..."> in the markup is
       already resolvable at parse time — no paint can ever show an empty icon
       slot, and a view-transition snapshot can never bake one in.
       <body> stays as the fallback for any future end-of-body load. */
    var host = document.head || document.body;
    if (host) host.insertBefore(svg, host.firstChild);
})();
