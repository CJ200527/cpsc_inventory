/* dashboard_charts.js — shared chart layer for the prototype-2 dashboards.
 * --------------------------------------------------------------------------
 * ONE module, written once and reused verbatim by every dashboard that shows
 * the analytics row (Admin today; Staff next, when it is brought to parity).
 * It exists so neither page carries an inline <script>: server data arrives
 * through a JSON bridge and the only per-page code is that bridge's contents.
 *
 * Reads:  <script type="application/json" id="dash-chart-data">{...}</script>
 * Draws:  #dashPrChart (stacked bar) · #dashUsersChart (donut) ·
 *         #dashWithdrawChart (area)
 *
 * Bridge shape:
 *   { "pr":      { "labels": [...], "series": [{name,data}, ...] },
 *     "users":   { "active": 7, "pending": 1, "rejected": 1 },
 *     "withdraw":{ "labels": [...], "values": [...] } }
 *
 * Every chart is guarded: no bridge, no Chart.js (offline CDN), an empty
 * dataset or a missing canvas all return quietly and leave the server-rendered
 * empty state on screen. A dashboard must never die on a chart.
 * --------------------------------------------------------------------------
 * Palette note: the PR stack reuses the exact status colours the PR KPI badges
 * already teach (amber / sky / green / red), so a chart can never contradict a
 * card. The users donut uses soft green + soft grey per the owner's call.
 * --------------------------------------------------------------------------
 * FILE MAP (search these names to jump):
 *   isDark() / themePalette() ... dark-mode ink colours for the canvas.
 *   readBridge() ................ read the JSON the page embedded.
 *   renderYAxisRail() ........... the HTML y-axis drawn BESIDE the scroll box.
 *   drawPr() / drawUsers() / drawWithdraw() ... one chart each.
 *   settleCharts() .............. resize + repaint after the page settles.
 *   applyScrollWidth() .......... add the horizontal scroll when > 13 buckets.
 *
 * CHANGE HERE (the values most likely to be tuned):
 *   STAGE_COLORS below ......... the four PR stage colours.
 *   USER_ACTIVE / USER_PENDING / USER_REJECTED ... donut ring colours.
 *   SCROLL_BUCKET_PX ........... how wide each month/period gets before the
 *                                chart starts scrolling sideways (44 px).
 *   `tension: 0` in drawWithdraw ... the area line is deliberately straight.
 */

(function () {
    'use strict';

    var BRIDGE_ID = 'dash-chart-data';
    var FONT = '11.5px system-ui, -apple-system, Segoe UI, sans-serif';

    /* PR workflow stages, in stack order, with their fixed colours.
       CHANGE HERE: `fill` is the bar colour, `edge` the border. Keep these in
       step with the PR KPI badge colours (kpi-icons / pr page) or a chart will
       disagree with the card above it. */
    var STAGE_COLORS = {
        'Pending': { fill: 'rgba(255, 179, 0, 0.80)', edge: '#F57C00' },
        'Director Approved': { fill: 'rgba(83, 197, 241, 0.78)', edge: '#0277BD' },
        'Fully Approved': { fill: 'rgba(46, 125, 50, 0.78)', edge: '#1B5E20' },
        'Rejected': { fill: 'rgba(229, 57, 53, 0.76)', edge: '#C62828' }
    };

    /* CHANGE HERE: the users-donut ring. USER_GHOST is the faint full circle
       painted behind the real ring, so 100% active still reads as a slice. */
    var USER_ACTIVE = '#66BB6A';   /* soft green   */
    var USER_PENDING = '#FFB300';  /* amber - same as the PR Pending stage */
    var USER_REJECTED = '#E53935'; /* red    - same as the PR Rejected stage */
    var USER_GHOST = 'rgba(176, 190, 197, 0.30)'; /* faint track behind a full ring */
    var AREA_FILL_TOP = 'rgba(83, 197, 241, 0.55)';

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
            ringEdge: dark ? '#12222F' : '#FFFFFF',
            areaEdge: dark ? '#53C5F1' : '#0277BD',
            hoverPoint: dark ? '#0F2030' : '#FFFFFF',
            fallbackEdge: dark ? '#53C5F1' : '#0D233A'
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

    /* Gridlines fade to almost nothing so the data reads first — this is what
       keeps the area chart from looking like a spreadsheet. */
    function quietScales(showX, pinY) {
        var pal = themePalette();
        return {
            x: {
                stacked: true,
                grid: { display: false },
                border: { display: false },
                ticks: { font: FONT, color: pal.tick, display: showX !== false }
            },
            y: {
                stacked: true,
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
            var px = y.getPixelForTick(v);
            if (!isFinite(px)) continue;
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

    /* ---- PR: stacked bar, one segment per workflow stage ---- */
    /* ---- horizontal scroll for long ranges (owner call 2026-10-17) ----
       A custom date range or a multi-year window can produce 40+ buckets.
       Squeezing those into a 70% column turns the axis into overlapping
       labels, so once a chart crosses the threshold we give the canvas a
       min-width and let `.chart-scroll-host` scroll it sideways instead.
       Only charts marked `data-chart-scroll` opt in - the donut is never
       wrapped, so it keeps resizing normally. Below the threshold nothing is
       touched, so the common case is byte-identical to before. */
    /* CHANGE HERE: when the chart starts scrolling sideways.
       > SCROLL_MIN_BUCKETS (13) buckets → scroll. Each bucket gets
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
           [   Pending  ...      ]  <- legend: fixed, centred, never scrolls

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

    function drawPr(cfg) {
        var el = canvasOf('dashPrChart');
        if (!el || !cfg || !cfg.labels || !cfg.labels.length) return;
        var series = (cfg.series || []).filter(function (s) { return s && s.data; });
        if (!series.length) return;
        applyScrollWidth('dashPrChart', cfg.labels.length);
        var pal = themePalette();

        /* The legend is HTML, not canvas - see `renderHtmlLegend`. */
        renderHtmlLegend('dashPrChart', series.map(function (s) {
            var tone = STAGE_COLORS[s.name] || { fill: 'rgba(13,71,161,0.7)', edge: pal.fallbackEdge };
            return { label: s.name, fill: tone.fill, edge: tone.edge };
        }));

        register(new Chart(el, {
            type: 'bar',
            data: {
                labels: cfg.labels,
                datasets: series.map(function (s) {
                    var tone = STAGE_COLORS[s.name] || { fill: 'rgba(13,71,161,0.7)', edge: pal.fallbackEdge };
                    return {
                        label: s.name,
                        data: s.data,
                        backgroundColor: tone.fill,
                        borderColor: tone.edge,
                        borderWidth: 1,
                        borderRadius: 4,
                        borderSkipped: false,
                        maxBarThickness: 46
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
            plugins: [pinnedYAxisPlugin('dashPrChart')]
            }));
    }

    /* Centre label for the donut: the selected state's count over its caption.
       Drawn by a tiny local plugin so the number never has to live in HTML.
       `cfg.value` / `cfg.label` are rewritten by the legend onClick handler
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

    /* ---- Account states: donut, Active / Pending / Rejected ----
       Three real states instead of "active vs everything else" (owner call
       2026-10-17): an "Inbox" bucket that swallowed pending AND rejected told
       the reader nothing about the account queue. The colours deliberately
       match the PR workflow stages - green / amber / red - so the dashboard
       speaks one language.

       The legend is the control surface: clicking a state moves the centre
       number to that state, and clicking it again returns to Active. The real
       counts are always drawn in the ring and in the tooltip; `ghost` is a
       zero-height slice that only exists so a 100%-Active ring still reads as
       a proportion instead of a solid disc. */
    function drawUsers(cfg) {
        var el = canvasOf('dashUsersChart');
        if (!el || !cfg) return;
        var pal = themePalette();
        var states = [
            { key: 'active', label: 'Active', color: USER_ACTIVE, count: Number(cfg.active) || 0 },
            { key: 'pending', label: 'Pending', color: USER_PENDING, count: Number(cfg.pending) || 0 },
            { key: 'rejected', label: 'Rejected', color: USER_REJECTED, count: Number(cfg.rejected) || 0 }
        ];

        var real = states.map(function (s) { return s.count; });
        var total = real.reduce(function (a, b) { return a + b; }, 0);
        var shown = real.slice();
        var ghosted = {};
        if (total === 0) {
            states.forEach(function (s, i) { shown[i] = 1; ghosted[i] = true; });
        } else if (states[0].count === total) {
            /* Everyone is active: pad the ring so it still reads as a ratio. */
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
                        return ghosted[i] ? USER_GHOST : s.color;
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
                   Bars and the area line keep their animation: they grow along
                   an axis and read fine from a partial state. */
                animation: false,
                plugins: {
                    legend: {
                        display: true,
                        position: 'bottom',
                        onClick: function (e, item) {
                            var centre = chart.options.plugins.dashDonutCentre;
                            if (!centre) return;
                            var idx = item.index;
                            centre.value = real[idx];
                            centre.label = states[idx].label;
                            centre.tint = states[idx].color;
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
                        value: states[0].count,
                        label: states[0].label,
                        tint: states[0].color
                    },
                    tooltip: {
                        backgroundColor: 'rgba(13,35,58,0.94)',
                        titleFont: { family: FONT },
                        bodyFont: { family: FONT },
                        padding: 10,
                        cornerRadius: 8,
                        callbacks: {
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

    /* ---- Withdrawn: area chart, straight segments ----
       The look comes from three things together: a vertical gradient that fades
       out below the line, a soft glow painted under the stroke, and hard
       corners between points.

       ANGULAR, NOT WAVY (owner call 2026-10-17): `tension: 0` disables Chart.js
       bezier smoothing so every peak and valley is a straight segment, and the
       miter/butt joins keep the corners sharp. The earlier `tension: 0.35` drew
       an S-curve through every point. Do not raise tension without asking. */
    function drawWithdraw(cfg) {
        var el = canvasOf('dashWithdrawChart');
        if (!el || !cfg || !cfg.labels || !cfg.labels.length) return;
        applyScrollWidth('dashWithdrawChart', cfg.labels.length);
        var pal = themePalette();

        /* Chart.js scriptable context: re-evaluate the gradient per draw so it
           always matches the canvas height after a resize. */
        var areaFill = function (c) {
            var g = c.chart.ctx.createLinearGradient(0, 0, 0, c.chart.height);
            g.addColorStop(0, AREA_FILL_TOP);
            g.addColorStop(0.55, 'rgba(83, 197, 241, 0.18)');
            g.addColorStop(1, 'rgba(83, 197, 241, 0)');
            return g;
        };

        var lineColour = function (c) {
            var chart = c.chart;
            chart.ctx.save();
            chart.ctx.shadowColor = 'rgba(2, 119, 189, 0.35)';
            chart.ctx.shadowBlur = 12;
            chart.ctx.shadowOffsetY = 3;
            var stroke = chart.ctx.strokeStyle = pal.areaEdge;
            return stroke;
        };

        register(new Chart(el, {
            type: 'line',
            data: {
                labels: cfg.labels,
                datasets: [{
                    label: 'Withdrawals',
                    data: cfg.values || [],
                    borderColor: lineColour,
                    backgroundColor: areaFill,
                    fill: 'origin',
                    /* Straight segments, sharp corners - see the note above. */
                    tension: 0,
                    borderWidth: 2.4,
                    borderCapStyle: 'butt',
                    borderJoinStyle: 'miter',
                    pointRadius: 0,
                    pointHoverRadius: 5,
                    pointHoverBackgroundColor: pal.hoverPoint,
                    pointHoverBorderColor: pal.areaEdge,
                    pointHoverBorderWidth: 2.5
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                animation: reducedMotion() ? false : { duration: 600 },
                interaction: { mode: 'index', intersect: false },
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        backgroundColor: 'rgba(13,35,58,0.94)',
                        titleFont: { family: FONT },
                        bodyFont: { family: FONT },
                        padding: 10,
                        cornerRadius: 8,
                        displayColors: false
                    }
                },
                scales: {
                    x: {
                        grid: { display: false },
                        border: { display: false },
                        ticks: { font: FONT, color: pal.tick }
                    },
                    y: {
                        beginAtZero: true,
                        grid: { color: pal.grid, drawTicks: false },
                        border: { display: false },
                        /* Pinned rail - see quietScales(). */
                        afterFit: function (scale) { scale.width = 0; },
                        ticks: {
                            font: FONT,
                            color: pal.tick,
                            precision: 0,
                            display: false
                        }
                    }
                }
            },
            plugins: [{
                id: 'cpscPinnedYAxis',
                afterDraw: function (chart) {
                    renderYAxisRail(chart, 'dashWithdrawChart');
                }
            }, {
                id: 'dashAreaGlow',
                afterDatasetsDraw: function (chart) {
                    /* Chart.js leaves the shadow state we set inside the
                       scriptable lineColour; drop it so later passes (hover,
                       redraw) are not drawn blurred. */
                    chart.ctx.restore();
                }
            }]
        }));
    }

    /* ---- Staff: single-series bar chart (Withdrawn / Returned) ----
       Same pinned rail + scroll host as Admin's charts, but a single series
       bar chart instead of a stacked bar or area. No HTML legend needed -
       one series is self-explanatory. */
    function drawBar(cfg) {
        if (!cfg || !cfg.id || !cfg.labels || !cfg.labels.length) return;
        var el = document.getElementById(cfg.id);
        if (!el) return;
        applyScrollWidth(cfg.id, cfg.labels.length);
        var pal = themePalette();

        register(new Chart(el, {
            type: 'bar',
            data: {
                labels: cfg.labels,
                datasets: [{
                    label: cfg.label || 'Value',
                    data: cfg.values || [],
                    backgroundColor: cfg.color || 'rgba(83, 197, 241, 0.65)',
                    borderColor: cfg.border || pal.areaEdge,
                    borderWidth: 1,
                    borderRadius: 6,
                    maxBarThickness: 46
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                animation: reducedMotion() ? false : { duration: 550 },
                interaction: { mode: 'index', intersect: false },
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        backgroundColor: 'rgba(13,35,58,0.94)',
                        titleFont: { family: FONT },
                        bodyFont: { family: FONT },
                        padding: 10,
                        cornerRadius: 8
                    }
                },
                scales: quietScales(true, true)
            },
            plugins: [pinnedYAxisPlugin(cfg.id)]
        }));
    }

    function boot() {
        if (typeof Chart === 'undefined') {
            console.warn('[dash] Chart.js unavailable - server empty states stay visible.');
            return;
        }
        var cfg = readBridge();
        if (!cfg) return;
        drawPr(cfg.pr);
        drawUsers(cfg.users);
        drawWithdraw(cfg.withdraw);
        if (cfg.charts) cfg.charts.forEach(drawBar);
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
