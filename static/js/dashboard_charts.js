/* dashboard_charts.js — shared stock-health chart layer for both dashboards.
 * --------------------------------------------------------------------------
 * ONE module, written once and reused verbatim by the Admin and the Staff
 * dashboard. Neither page carries an inline <script>: server data arrives
 * through a JSON bridge and the only per-page code is that bridge's contents.
 *
 * Reads:  <script type="application/json" id="dash-chart-data">{...}</script>
 * Draws (whichever ids exist on the page):
 *   #dashStockStatusChart  / #staffStockStatusChart  ... doughnut, stock state
 *   #dashFlowChart         / #staffFlowChart         ... bars, in vs out
 *   #dashCategoryChart     / #staffCategoryChart     ... bars, units per category
 *
 * Bridge shape (identical on both sheets):
 *   { "stockStatus": { "labels": ["In Stock","Low Stock","Out of Stock"],
 *                      "values": [in, low, out] },
 *     "flow":        { "labels": [...],
 *                      "series": [{ "name": "Stock In",  "data": [...] },
 *                                 { "name": "Stock Out", "data": [...] }] },
 *     "category":    { "labels": [...], "values": [...] } }
 *
 * Every chart is guarded: no bridge, no Chart.js (vendored, offline), an empty
 * dataset or a missing canvas all return quietly and leave the server-rendered
 * empty state on screen. A dashboard must never die on a chart.
 * --------------------------------------------------------------------------
 * Palette note: the status ring reuses the exact colours the stock badges and
 * the Inventory page already teach (green / amber / red), and the category
 * bars use the product-catalogue purple, so a chart can never contradict the
 * card beside it.
 * --------------------------------------------------------------------------
 * FILE MAP (search these names to jump):
 *   isDark() / themePalette() ... dark-mode ink colours for the canvas.
 *   readBridge() ................ read the JSON the page embedded.
 *   renderYAxisRail() ........... the HTML y-axis drawn BESIDE the scroll box.
 *   drawStockStatus() / drawFlow() / drawCategory() ... one chart each.
 *   settleCharts() .............. resize + repaint after the page settles.
 *   applyScrollWidth() .......... add the horizontal scroll when > 13 buckets.
 *
 * CHANGE HERE (the values most likely to be tuned):
 *   STOCK_IN / STOCK_LOW / STOCK_OUT ... the status ring colours.
 *   FLOW_IN / FLOW_OUT ................. the two Stock Flow bar colours.
 *   CAT_FILL / CAT_EDGE ................ the category bar colour.
 *   SCROLL_BUCKET_PX ................... how wide each period gets before the
 *                                        chart starts scrolling sideways (44 px).
 */

(function () {
    'use strict';

    var BRIDGE_ID = 'dash-chart-data';
    var FONT = '11.5px system-ui, -apple-system, Segoe UI, sans-serif';

    /* CHANGE HERE: the stock-status ring. These match `.status-in-stock` /
       `.status-low-stock` / `.status-out-of-stock` on the Inventory page, so
       the chart and the badges beside it speak one language. STOCK_GHOST is
       the faint track painted behind a ring that is 100% one state. */
    var STOCK_IN = '#66BB6A';
    var STOCK_LOW = '#FFB300';
    var STOCK_OUT = '#E53935';
    var STOCK_GHOST = 'rgba(176, 190, 197, 0.30)';

    /* CHANGE HERE: Stock In vs Out. Green reads as stock arriving, sky as stock
       leaving - deliberately NOT red, because a withdrawal is normal operation,
       not an error. */
    var FLOW_IN = { fill: 'rgba(46, 125, 50, 0.78)', edge: '#1B5E20' };
    var FLOW_OUT = { fill: 'rgba(83, 197, 241, 0.80)', edge: '#0277BD' };

    /* CHANGE HERE: Category Breakdown bars - the product-catalogue purple. */
    var CAT_FILL = 'rgba(106, 27, 154, 0.72)';
    var CAT_EDGE = '#6A1B9A';

    /* --- theme-aware ink --------------------------------------------------
       A canvas cannot inherit CSS variables, so dark mode has to be answered
       here. `themePalette()` is read at draw time, and the `cpsc:themechange`
       listener at the bottom rebuilds every chart when the switch flips.
       The light values are the exact ones this module shipped with. */
    function isDark() {
        return document.documentElement.getAttribute('data-theme') === 'dark';
    }

    function themePalette() {
        var dark = isDark();
        return {
            ink: dark ? '#F2F7FB' : '#0D233A',
            tick: dark ? '#A9C0D1' : '#5A6B7B',
            grid: dark ? 'rgba(126, 190, 230, 0.14)' : 'rgba(13, 71, 161, 0.07)',
            ringEdge: dark ? '#12222F' : '#FFFFFF'
        };
    }

    function readBridge() {
        var el = document.getElementById(BRIDGE_ID);
        if (!el) return null;
        try {
            return JSON.parse(el.textContent || el.innerText || '{}');
        } catch (err) {
            console.warn('[dash] chart bridge is not valid JSON:', err);
            return null;
        }
    }

    /* ---- registry + settle pass ----
       Every chart is registered here so one helper can re-fit all of them.
       `responsive: true` sizes from a ResizeObserver, but the canvas CSS forces
       `width/height: 100% !important`, so a resize that lands mid-entrance can
       leave Chart.js holding a stale internal size. `settleCharts()` re-fits
       after the cascade settle (0.9s, per modals.css) and whenever the tab
       becomes visible again. `update('none')` skips animation, so the re-fit
       cannot itself start a new sweep. */
    var liveCharts = [];

    function register(chart) {
        if (chart) liveCharts.push(chart);
        return chart;
    }

    function settleCharts() {
        liveCharts.forEach(function (chart) {
            try {
                chart.resize();
                chart.update('none');
                /* The pinned rail is painted from a plugin hook, and a draw
                   that lands before the card has a box can skip it. Re-derive
                   it here, once layout is definitely final, so a chart can
                   never be left sitting beside an empty scale. The helper
                   no-ops when the chart has no rail. */
                renderYAxisRail(chart, chart.canvas && chart.canvas.id);
            } catch (err) {
                /* A chart that is already gone must never break the pass. */
            }
        });
    }

    function canvasOf(id) {
        var el = document.getElementById(id);
        if (!el || !el.getContext) return null;
        return el;
    }

    function reducedMotion() {
        try {
            return !!(window.matchMedia &&
                window.matchMedia('(prefers-reduced-motion: reduce)').matches);
        } catch (e) {
            return false;
        }
    }

    /* Gridlines fade to almost nothing so the data reads first - this is what
       keeps a chart from looking like a spreadsheet. Nothing in this module is
       stacked: every series here is drawn beside its neighbour. */
    function quietScales(showX, pinY) {
        var pal = themePalette();
        return {
            x: {
                grid: { display: false },
                border: { display: false },
                ticks: { font: FONT, color: pal.tick, display: showX !== false }
            },
            y: {
                beginAtZero: true,
                grid: { color: pal.grid, drawTicks: false },
                border: { display: false },
                /* Pinned charts draw their y ticks into the non-scrolling rail
                   instead (owner call 2026-10-17). `scale.width = 0` is the
                   load-bearing part: the rail lives OUTSIDE the scroll host, so
                   any gutter reserved here would be inside the scroller and
                   would slide under the rail once you scroll right. */
                afterFit: function (scale) {
                    if (pinY) scale.width = 0;
                },
                ticks: {
                    font: FONT,
                    color: pal.tick,
                    precision: 0,
                    display: pinY ? false : true
                }
            }
        };
    }

    /* ---- pinned y-axis rail (owner call 2026-10-17) ----
       A canvas is one bitmap, so part of it cannot be made sticky: the only
       way to keep the scale readable while the plot scrolls sideways is to draw
       it as HTML in a sibling that never scrolls. We read the REAL tick values
       and pixel positions back off the live scale, so the rail can never drift
       out of step with the axis it replaces - and because it is driven from
       `afterDraw`, a resize or a new filter re-renders it for free. */
    function renderYAxisRail(chart, canvasId) {
        var rail = document.querySelector('[data-yaxis-for="' + canvasId + '"]');
        if (!rail) return;
        var y = chart.scales && chart.scales.y;
        /* A draw can land before layout has given the plot a box - the cascade
           pre-hide, or a chart created while its card is still collapsed. There
           is no truthful scale to draw at that point (chartArea is absent, or
           has zero height and would stack every tick at 0), but WIPING the rail
           is what left the card looking like the axis had disappeared. Keep the
           last good rail instead and let the settle pass re-render it once the
           box has size. */
        if (!y || !chart.chartArea || !(chart.chartArea.height > 0)) return;
        var ticks = (y.ticks || []).filter(function (t) {
            return t && t.value !== null && t.value !== undefined
                && !isNaN(t.value);
        });
        var frag = document.createDocumentFragment();
        for (var i = 0; i < ticks.length; i++) {
            var v = ticks[i].value;
            /* `getPixelForValue`, NOT `getPixelForTick`: the latter takes a tick
               INDEX in Chart.js v4 and returns null once the value is past the
               last index, which threw on `toFixed` and left the rail empty as
               soon as a chart had more than a handful of ticks. The typeof gate
               matters too - `isFinite(null)` is true, so a null would slip past
               a bare isFinite check. */
            var px = y.getPixelForValue(v);
            if (typeof px !== 'number' || !isFinite(px)) continue;
            var text = y.getLabelForValue ? y.getLabelForValue(v) : String(v);
            var el = document.createElement('span');
            el.className = 'y-axis-tick';
            el.style.top = px.toFixed(1) + 'px';
            el.textContent = text;   /* textContent, never innerHTML */
            frag.appendChild(el);
        }
        rail.innerHTML = '';
        rail.appendChild(frag);
    }

    function pinnedYAxisPlugin(canvasId) {
        return {
            id: 'cpscPinnedYAxis',
            afterDraw: function (chart) { renderYAxisRail(chart, canvasId); }
        };
    }

    /* ---- horizontal scroll for long ranges (owner call 2026-10-17) ----
       This Year is 12 buckets, but a month view or a By Date range can produce
       40+. Squeezing those into a 70% column turns the axis into overlapping
       labels, so once a chart crosses the threshold we give the canvas a
       min-width and let `.chart-scroll-host` scroll it sideways instead.
       Only charts marked `data-chart-scroll` opt in - the donut and the
       Category Breakdown are never wrapped, so they keep resizing normally.
       Below the threshold nothing is touched, so the common case is
       byte-identical to before. */
    /* CHANGE HERE: when the chart starts scrolling sideways.
       > SCROLL_MIN_BUCKETS (13) buckets -> scroll. Each bucket gets
       SCROLL_BUCKET_PX (44) px of width; the +64 is padding for the axis.
       Raising the threshold keeps short ranges squashed instead of scrolling. */
    var SCROLL_MIN_BUCKETS = 13;
    var SCROLL_BUCKET_PX = 44;

    function applyScrollWidth(canvasId, bucketCount) {
        var canvas = document.getElementById(canvasId);
        if (!canvas) return;
        var wrap = canvas.closest('[data-chart-scroll]');
        if (!wrap) return;
        if (bucketCount > SCROLL_MIN_BUCKETS) {
            wrap.style.minWidth = (bucketCount * SCROLL_BUCKET_PX + 64) + 'px';
            wrap.setAttribute('data-scrollable', '1');
        } else {
            wrap.style.minWidth = '';
            wrap.removeAttribute('data-scrollable');
        }
    }

    /* ---- HTML legend, rendered AFTER the scroll host (owner call 2026-10-17)

       A Chart.js legend is painted INSIDE the canvas. On a scrollable chart
       that put the legend inside the scroll area, so it drifted sideways with
       the plot and the scrollbar could only ever render beneath it. Moving it
       out as HTML gives the order the owner asked for:

           [ plot area .......... ]  <- scrolls horizontally
           [ ---- scrollbar ----  ]  <- bottom edge of the scroll host
           [   Stock In  ...     ]  <- legend: fixed, centred, never scrolls

       Bound by `data-legend-for="<canvasId>"`, so adding it to a card is one
       attribute and no extra wiring. The donut keeps its canvas legend - it is
       an interactive control surface, not a static key. */
    function renderHtmlLegend(canvasId, items) {
        var host = document.querySelector('[data-legend-for="' + canvasId + '"]');
        if (!host) return;
        if (!items || !items.length) { host.innerHTML = ''; return; }
        var frag = document.createDocumentFragment();
        items.forEach(function (it) {
            var wrap = document.createElement('span');
            wrap.className = 'chart-legend-item';
            var sw = document.createElement('span');
            sw.className = 'chart-legend-swatch';
            sw.style.background = it.fill;
            if (it.edge) sw.style.boxShadow = 'inset 0 0 0 1px ' + it.edge;
            var tx = document.createElement('span');
            tx.textContent = it.label;
            wrap.appendChild(sw);
            wrap.appendChild(tx);
            frag.appendChild(wrap);
        });
        host.innerHTML = '';
        host.appendChild(frag);
    }

    /* Centre label for the donut: the selected state's count over its caption.
       Drawn by a tiny local plugin so the number never has to live in HTML.
       `value` / `label` / `tint` are rewritten by the legend onClick handler
       below, which is what makes the middle respond to the legend. */
    var donutCentre = {
        id: 'dashDonutCentre',
        afterDraw: function (chart) {
            var cfg = chart.options.plugins.dashDonutCentre;
            if (!cfg) return;
            var meta = chart.getDatasetMeta(0);
            if (!meta || !meta.data || !meta.data.length) return;
            var arc = meta.data[0];
            var ctx = chart.ctx;
            var x = (arc.x);
            var y = (arc.y);

            ctx.save();
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.fillStyle = themePalette().ink;
            ctx.font = '700 26px system-ui, -apple-system, Segoe UI, sans-serif';
            ctx.fillText(String(cfg.value), x, y - 6);
            ctx.fillStyle = cfg.tint || '#6B7C8D';
            ctx.font = '600 10.5px system-ui, -apple-system, Segoe UI, sans-serif';
            ctx.fillText(String(cfg.label).toUpperCase(), x, y + 14);
            ctx.restore();
        }
    };

    /* ---- Stock Status: doughnut, In Stock / Low Stock / Out of Stock ----
       Three real states instead of a single "healthy" number, so the queue is
       legible at a glance and this card can never disagree with the Low Stock
       Watchlist beside it.

       The legend is the control surface: clicking a state moves the centre
       number to that state. The ring always draws the REAL counts; the ghost
       track exists only so a ring that is 100% one state still reads as a
       proportion instead of a solid disc. */
    function drawStockStatus(canvasId, cfg) {
        var el = canvasOf(canvasId);
        if (!el || !cfg) return;
        var pal = themePalette();
        var labels = cfg.labels || [];
        var values = cfg.values || [];
        var states = [
            { label: 'In Stock', color: STOCK_IN },
            { label: 'Low Stock', color: STOCK_LOW },
            { label: 'Out of Stock', color: STOCK_OUT }
        ];
        states.forEach(function (s, i) {
            s.label = labels[i] || s.label;
            s.count = Number(values[i]) || 0;
        });

        var real = states.map(function (s) { return s.count; });
        var total = real.reduce(function (a, b) { return a + b; }, 0);
        var shown = real.slice();
        var ghosted = {};
        if (total === 0) {
            /* Nothing tracked yet: a faint full ring, never a blank card. */
            states.forEach(function (s, i) { shown[i] = 1; ghosted[i] = true; });
        } else if (real[0] === total) {
            /* Everything in stock: pad the ring so it still reads as a ratio. */
            shown[0] = total + Math.max(1, Math.round(total * 0.06));
            ghosted[0] = true;
        }

        var chart = register(new Chart(el, {
            type: 'doughnut',
            data: {
                labels: states.map(function (s) { return s.label; }),
                datasets: [{
                    data: shown,
                    backgroundColor: states.map(function (s, i) {
                        return ghosted[i] ? STOCK_GHOST : s.color;
                    }),
                    borderColor: pal.ringEdge,
                    borderWidth: 2,
                    hoverOffset: 6
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: '68%',
                /* NO ENTRANCE SWEEP (owner call 2026-10-17).
                   A doughnut animates its `circumference`, and that animation is
                   driven by requestAnimationFrame. The dashboard arms a 0.9s
                   cascade settle and a view-transition morph on load; a
                   doughnut that starts sweeping while the page is mid-transition
                   can have its rAF loop starved, leaving a HALF-DRAWN ring that
                   never completes. The owner confirmed it persisted well past a
                   second, so it was a stalled animation, not a transient frame.
                   The ring is a KPI-style readout, not a flourish, so the
                   sweep is simply off - which removes the whole failure class.
                   The bar charts keep their animation: they grow along an axis
                   and read fine from a partial state. */
                animation: false,
                plugins: {
                    legend: {
                        display: true,
                        position: 'bottom',
                        onClick: function (e, item) {
                            var centre = chart.options.plugins.dashDonutCentre;
                            if (!centre) return;
                            centre.value = real[item.index];
                            centre.label = states[item.index].label;
                            centre.tint = states[item.index].color;
                            chart.update();
                        },
                        onHover: function (e, item) {
                            e.native.target.style.cursor = 'pointer';
                        },
                        labels: {
                            usePointStyle: true,
                            pointStyle: 'circle',
                            boxWidth: 9,
                            boxHeight: 9,
                            padding: 14,
                            font: FONT,
                            color: pal.ink
                        }
                    },
                    dashDonutCentre: {
                        value: real[0],
                        /* With nothing tracked the centre must not claim
                           "In Stock 0" - it names the whole catalog instead. */
                        label: total === 0 ? 'Tracked' : states[0].label,
                        tint: states[0].color
                    },
                    tooltip: {
                        backgroundColor: 'rgba(13,35,58,0.94)',
                        titleFont: { family: FONT },
                        bodyFont: { family: FONT },
                        padding: 10,
                        cornerRadius: 8,
                        callbacks: {
                            /* The ring may be showing a padded ghost slice, so
                               read the real count rather than ctx.parsed. */
                            label: function (ctx) {
                                return ctx.label + ': ' + real[ctx.dataIndex];
                            }
                        }
                    }
                }
            },
            plugins: [donutCentre]
        }));
    }

    /* ---- Stock In vs Out: two grouped bars per bucket ----
       Grouped, never stacked: the two series move stock in opposite directions,
       so a stacked total would be a number nobody can act on. The y ticks live
       in the pinned rail (the plot can scroll sideways) and the key is HTML,
       below the scroll host. */
    function drawFlow(canvasId, cfg) {
        var el = canvasOf(canvasId);
        if (!el || !cfg || !cfg.labels || !cfg.labels.length) return;
        var series = (cfg.series || []).filter(function (s) { return s && s.data; });
        if (!series.length) return;
        applyScrollWidth(canvasId, cfg.labels.length);

        function toneFor(name) {
            return /out/i.test(String(name)) ? FLOW_OUT : FLOW_IN;
        }

        /* The legend is HTML, not canvas - see `renderHtmlLegend`. */
        renderHtmlLegend(canvasId, series.map(function (s) {
            var tone = toneFor(s.name);
            return { label: s.name, fill: tone.fill, edge: tone.edge };
        }));

        register(new Chart(el, {
            type: 'bar',
            data: {
                labels: cfg.labels,
                datasets: series.map(function (s) {
                    var tone = toneFor(s.name);
                    return {
                        label: s.name,
                        data: s.data,
                        backgroundColor: tone.fill,
                        borderColor: tone.edge,
                        borderWidth: 1,
                        borderRadius: 4,
                        borderSkipped: false,
                        maxBarThickness: 32
                    };
                })
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                animation: reducedMotion() ? false : { duration: 550 },
                interaction: { mode: 'index', intersect: false },
                plugins: {
                    /* Rendered as HTML below the scroll host instead - a canvas
                       legend sits INSIDE the scroll area, so it scrolled
                       sideways with the plot and pushed the scrollbar
                       underneath it (owner call 2026-10-17). */
                    legend: { display: false },
                    tooltip: {
                        backgroundColor: 'rgba(13,35,58,0.94)',
                        titleFont: { family: FONT },
                        bodyFont: { family: FONT },
                        padding: 10,
                        cornerRadius: 8,
                        boxPadding: 4
                    }
                },
                scales: quietScales(true, true)
            },
            /* TOP-LEVEL plugin registration - a sibling of `data` and `options`,
               never inside `options`. `options.plugins` is the plugin OPTIONS
               map. An earlier pass put this array in `options`, which created a
               DUPLICATE key in the same object literal: last-one-wins silently
               erased the `legend`/`tooltip` block above, so the canvas legend
               came back at its default `position: 'top'` (a second legend), and
               the rail plugin was never registered (no y-axis numbers). Both
               symptoms disappeared together, which is what made it hard to
               read. Do not merge these two back into one key. */
            plugins: [pinnedYAxisPlugin(canvasId)]
        }));
    }

    /* ---- Category Breakdown: horizontal bars, units on hand per category ----
       Horizontal because the categories are words: a vertical axis would have
       to rotate or truncate them. No pinned rail and no scroll host - the
       category list is short and the value axis sits at the bottom where it
       cannot scroll away. */
    function drawCategory(canvasId, cfg) {
        var el = canvasOf(canvasId);
        if (!el || !cfg || !cfg.labels || !cfg.labels.length) return;
        var values = cfg.values || [];
        if (!values.length) return;
        var pal = themePalette();

        register(new Chart(el, {
            type: 'bar',
            data: {
                labels: cfg.labels,
                datasets: [{
                    label: 'Units',
                    data: values,
                    backgroundColor: CAT_FILL,
                    borderColor: CAT_EDGE,
                    borderWidth: 1,
                    borderRadius: 4,
                    borderSkipped: false,
                    maxBarThickness: 26
                }]
            },
            options: {
                indexAxis: 'y',
                responsive: true,
                maintainAspectRatio: false,
                animation: reducedMotion() ? false : { duration: 550 },
                interaction: { mode: 'nearest', axis: 'y', intersect: false },
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        backgroundColor: 'rgba(13,35,58,0.94)',
                        titleFont: { family: FONT },
                        bodyFont: { family: FONT },
                        padding: 10,
                        cornerRadius: 8,
                        displayColors: false,
                        callbacks: {
                            label: function (ctx) {
                                var n = Number(ctx.parsed.x) || 0;
                                return n + (n === 1 ? ' unit' : ' units');
                            }
                        }
                    }
                },
                /* `indexAxis: 'y'` swaps the roles: x is the value axis and y
                   the category axis, so the hairlines belong on x and the
                   category labels must never be auto-skipped. */
                scales: {
                    x: {
                        beginAtZero: true,
                        grid: { color: pal.grid, drawTicks: false },
                        border: { display: false },
                        ticks: { font: FONT, color: pal.tick, precision: 0 }
                    },
                    y: {
                        grid: { display: false },
                        border: { display: false },
                        ticks: { font: FONT, color: pal.tick, autoSkip: false }
                    }
                }
            }
        }));
    }

    /* One module, two sheets: each page renders only its own canvases (and only
       when it has data), so every lookup is by id and a missing one no-ops. */
    function firstCanvas(ids) {
        for (var i = 0; i < ids.length; i++) {
            if (document.getElementById(ids[i])) return ids[i];
        }
        return null;
    }

    function boot() {
        if (typeof Chart === 'undefined') {
            console.warn('[dash] Chart.js unavailable - server empty states stay visible.');
            return;
        }
        var cfg = readBridge();
        if (!cfg) return;
        var statusId = firstCanvas(['dashStockStatusChart', 'staffStockStatusChart']);
        var flowId = firstCanvas(['dashFlowChart', 'staffFlowChart']);
        var catId = firstCanvas(['dashCategoryChart', 'staffCategoryChart']);
        if (statusId) drawStockStatus(statusId, cfg.stockStatus);
        if (flowId) drawFlow(flowId, cfg.flow);
        if (catId) drawCategory(catId, cfg.category);
        armSettle();
    }

    /* One deferred re-fit for the whole set: on window load, once the 0.9s
       cascade settle is over, and whenever the tab comes back to the front.
       All three are cheap (`update('none')` skips animation), and together they
       cover the transition, the cold load and a backgrounded tab. */
    function armSettle() {
        if (window.__cpscDashSettled) return;
        window.__cpscDashSettled = true;
        var once = function () { settleCharts(); };
        if (document.readyState === 'complete') {
            setTimeout(once, 1000);
        } else {
            window.addEventListener('load', function () { setTimeout(once, 1000); });
        }
        document.addEventListener('visibilitychange', function () {
            if (!document.hidden) once();
        });
    }

    /* ---- theme switching (Admin dark mode, 2026-11-05) ----
       Canvas colours cannot inherit CSS variables, so flipping the toggle has
       to rebuild the charts from the bridge with the new palette. Destroying
       first keeps the registry clean - Chart.js would otherwise hold stale
       instances bound to the same canvas. */
    function rebuildForTheme() {
        liveCharts.forEach(function (chart) {
            try { chart.destroy(); } catch (err) { /* already gone */ }
        });
        liveCharts = [];
        boot();
        setTimeout(settleCharts, 60);
    }

    document.addEventListener('cpsc:themechange', rebuildForTheme);

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', boot);
    } else {
        boot();
    }
})();
