/* ui_helpers.js — shared page chrome: live clock, toast auto-dismiss, cascade unveil.
   ==========================================================================
   WHAT THIS FILE DOES
   Every app page loads this file first, before its own module script. It owns
   the small things that must behave the same everywhere:
     1. The blurred photo behind the glass theme (cache warm only).
     2. Toast bubbles (showToast) — the client-side twin of server flashes.
     3. The "Searching…" bubble that appears for ~0.85s before a filter or
        search actually navigates, so the user sees feedback.
     4. Suggestion memory for free-typed boxes (data-remember datalists).
     5. The live clock in the header.
     6. The staggered "cards fade in one by one" entrance.
     7. The page-to-page morph (view transitions) and the login skeleton.
     8. The show/hide password eye on every password box.
     9. Deep links: /pr?open=12 opens record 12's View modal automatically.

   WHO CALLS IT
   All 26 app sheets load it in <head>. Module scripts (pr_logic.js,
   delivery_logic.js, …) rely on showToast() and cpscOpenFromUrl() existing.

   FUNCTION MAP (search these names to jump)
     showToast(message, category) .... draw a toast bubble; category is
                                       'success' | 'error' | 'info'.
     INTERACTIVE_TOAST_DELAY .......... how long the bubble shows before the
                                       GET form/link really navigates (850 ms).
     updateClock() .................... writes the header date + time.
     staggerUnveil() .................. the 1-by-1 entrance animation.
     togglePwVisibility(btn, ev) ...... the password eye toggle.
     cpscOpenFromUrl() ................ honours ?open=<id> deep links.

   CHANGE HERE
     - Toast stays on screen 4 seconds → the two `4000` values inside
       showToast() and inside the DOMContentLoaded auto-dismiss block.
     - Delay before a filter/search navigates → INTERACTIVE_TOAST_DELAY.
     - Stagger spacing / start delay → `var STEP = 0.22` and the `0.1` inside
       staggerUnveil(). Bigger = slower, more spread out.
     - Login skeleton duration (1200 ms) → the setTimeout near the bottom.
     - Header clock format → the toLocaleDateString/toLocaleTimeString call.

   WATCH OUT
     - Never add a visibility gate to the backdrop photo (no body.bg-ready,
       no opacity fade). Measured: every navigation flashed pale for ~1s.
     - The submit/click interceptors are GET-only on purpose. A POST
       (approve, save, delete) must navigate immediately — delaying it would
       also swallow the server's flash message.
     - Toast text is written with textContent, never innerHTML: that is what
       makes user-typed values safe to echo.
   ========================================================================== */
/* ---- glass backdrop photo: warm the cache, never gate the paint ----
   glass-theme.css paints cpsc_bg.jpg onto body::before at full opacity from
   the first frame. This block only warms the image cache so that background
   resolves instantly on every later navigation instead of racing the paint —
   and it must stay that way.

   An earlier version gated the layer (opacity 0 until decoded, then a .45s
   fade). Measured on a screen recording, that made EVERY navigation show a
   pale, photo-less background for about a second — a white flash through the
   translucent panels. A cache warm has no visual effect; a visibility gate
   always does. Do not reintroduce body.bg-ready.

   The URL is derived from the glass stylesheet's own href (never hardcoded)
   so it can never drift from what the CSS actually requests. No-ops when the
   glass layer is not linked (print, login). */
(function () {
    var link = document.querySelector('link[href*="glass-theme.css"]');
    if (!link) return;
    var href = link.getAttribute('href') || '';
    var dir = href.replace(/[?#].*$/, '').replace(/[^/]*$/, '');
    var img = new Image();
    img.src = dir + '../cpsc_bg.jpg';
})();
/* ---- interactive feedback toasts (client-side twin of server flashes) ----
   showToast() builds the exact .toast-card markup the server renders, so the
   shared #toast-container CSS applies with zero new styles. The delegated
   interceptor below is GET-only (approvals/POSTs can never be delayed) and
   progressive enhancement (no-JS falls back to native submit): filter/search
   submits and Refresh links show a toast, then navigate after ~850ms so the
   feedback is actually seen. */
function showToast(message, category) {
    var host = document.getElementById('toast-container');
    if (!host) {
        host = document.createElement('div');
        host.id = 'toast-container';
        host.className = 'toast-container';
        document.body.insertBefore(host, document.body.firstChild);
    }
    var cat = category || 'info';
    var symbol = cat === 'success' ? '#i-check'
        : (cat === 'error' || cat === 'danger') ? '#i-x' : '#i-bell';
    var iconCls = cat === 'success' ? 'toast-ico-success'
        : (cat === 'error' || cat === 'danger') ? 'toast-ico-error' : 'toast-ico-info';
    var card = document.createElement('div');
    card.className = 'toast-card toast-' + cat;
    var iconWrap = document.createElement('span');
    iconWrap.className = 'toast-icon';
    var NS = 'http://www.w3.org/2000/svg';
    var svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('class', 'act-icon toast-ico ' + iconCls);
    svg.setAttribute('aria-hidden', 'true');
    var use = document.createElementNS(NS, 'use');
    use.setAttribute('href', symbol);
    svg.appendChild(use);
    iconWrap.appendChild(svg);
    var msg = document.createElement('span');
    msg.className = 'toast-message';
    msg.textContent = message; // textContent = XSS-safe, same guarantee as Jinja escaping
    var close = document.createElement('button');
    close.type = 'button';
    close.className = 'toast-close';
    close.textContent = '✕';
    close.addEventListener('click', function () { if (card.parentNode) card.remove(); });
    card.appendChild(iconWrap);
    card.appendChild(msg);
    card.appendChild(close);
    host.appendChild(card);
    setTimeout(function () {
        card.style.transition = 'opacity 0.4s ease, transform 0.4s ease';
        card.style.opacity = '0';
        card.style.transform = 'translateY(-20px) scale(0.9)';
        setTimeout(function () { if (card.parentNode) card.remove(); }, 400);
        /* CHANGE HERE: 4000 = how long the toast stays readable before it
           starts fading out. The 400 just below is the fade length, so the
           bubble is fully gone after 4000 + 400 ms. */
    }, 4000);
    return card;
}
/* CHANGE HERE: 850 ms is the pause between "Searching records." and the page
   actually changing. Raise it to let the user read the bubble longer; drop it
   to 0 to navigate instantly with no visible feedback. */
var INTERACTIVE_TOAST_DELAY = 850;
document.addEventListener('submit', function (e) {
    var form = e.target;
    if (!form || form.tagName !== 'FORM') return;
    if ((form.getAttribute('method') || 'GET').toUpperCase() !== 'GET') return;
    if (form.hasAttribute('data-toast-shown')) return;
    e.preventDefault();
    form.setAttribute('data-toast-shown', '1');
    var submitter = e.submitter;
    var copy = 'Searching records.';
    if (submitter && submitter.classList && submitter.classList.contains('btn-refresh-icon')) {
        copy = 'Refreshing data.';
    } else if (!form.querySelector('input[type="text"][name="search"]')) {
        copy = 'Filters applied. Refreshing results.';
    }
    showToast(copy, 'info');
    try { sessionStorage.setItem('cpscRowsAnim', '1'); } catch (err) {}
    cpscMarkScrollRestore();
    setTimeout(function () { form.submit(); }, INTERACTIVE_TOAST_DELAY);
}, true);
document.addEventListener('click', function (e) {
    /* Prefix match: the module pages say title="Refresh" but the Audit Log
       says title="Refresh List" - every refresh link must plant the scroll
       flag, so match the family, not one spelling. */
    var ref = e.target && e.target.closest
        ? e.target.closest('a[title^="Refresh"]') : null;
    if (!ref || ref.tagName !== 'A') return;
    e.preventDefault();
    showToast('Refreshing data.', 'info');
    var href = ref.getAttribute('href');
    try { sessionStorage.setItem('cpscRowsAnim', '1'); } catch (err) {}
    cpscMarkScrollRestore();
    setTimeout(function () { window.location.href = href; }, INTERACTIVE_TOAST_DELAY);
}, true);
/* ---- scroll memory (owner request 2026-12-08) ----
   The app scrolls .main-wrapper (overflow-y:auto), never window - that is
   why the old cpscScrollY + window.scrollTo pair restored nothing (scrollY
   is always 0 here). The position is remembered per path in sessionStorage
   and restored after a reload, a filter/search submit or the Refresh button. */
function cpscScrollHost() {
    var host = document.querySelector('.main-wrapper');
    return host || document.scrollingElement || document.documentElement;
}
function cpscScrollKey() {
    return 'cpsc.pageScroll:' + location.pathname;
}
function cpscSaveScroll() {
    try { sessionStorage.setItem(cpscScrollKey(), String(cpscScrollHost().scrollTop || 0)); } catch (e) {}
}
function cpscMarkScrollRestore() {
    try { sessionStorage.setItem('cpscScrollRestore', '1'); } catch (e) {}
}
window.addEventListener('pagehide', cpscSaveScroll);
window.addEventListener('beforeunload', cpscSaveScroll);
/* ---- header suggestion memory (datalist dataset) ----
   Any input with data-remember="<datalist-id>" saves its typed value into
   that datalist on change, so the next form offers it as a suggestion.
   Suggestion-only: never auto-fills, never validates. The server feeds the
   baseline via existing_* loops; this adds session-typed values live. */
document.addEventListener('change', function (e) {
    var inp = e.target;
    if (!inp || inp.tagName !== 'INPUT' || !inp.getAttribute) return;
    var dlId = inp.getAttribute('data-remember');
    if (!dlId) return;
    var v = (inp.value || '').trim();
    if (!v) return;
    var dl = document.getElementById(dlId);
    if (!dl) return;
    var key = v.toLowerCase();
    var opts = dl.querySelectorAll('option');
    for (var i = 0; i < opts.length; i++) {
        if ((opts[i].value || '').trim().toLowerCase() === key) return;
    }
    var opt = document.createElement('option');
    opt.value = v;
    dl.appendChild(opt);
});
function updateClock(){
    const now = new Date();
    const clockEl = document.getElementById('live-clock');
    if(!clockEl) return;
    clockEl.innerText = `${now.toLocaleDateString('en-US', {month:'long', day:'numeric', year:'numeric'})} | ${now.toLocaleTimeString('en-US', {hour:'2-digit', minute:'2-digit', second:'2-digit', hour12:true})}`;
}
setInterval(updateClock, 1000); updateClock();

/* ---- staggered unveil (1-by-1 entrance) ----
   Runtime delays replace the old fixed tiers: header first, then each
   direct content block in order (0.1s + i x 0.12s). transform/opacity only
   (compositor), will-change released on landing, reduced-motion respected.
   No click lock anywhere — input stays live throughout the motion. */
function staggerUnveil() {
    if (window.__staggerDone) return;
    window.__staggerDone = true;
    try {
        if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    } catch (e) {}
    /* Uniform stagger spacing on every page — one calm settle everywhere,
       no per-page gates, no drift.
       CHANGE HERE: STEP = seconds between two blocks starting their fade-in.
       0.22 is the approved pace; the 0.1 in arm() is the header's head start.
       A bigger STEP looks slower and more deliberate, a smaller one snappier. */
    var STEP = 0.22, i = 0;
    function skip(el) {
        if (!el || !el.tagName) return true;
        var tag = el.tagName.toLowerCase();
        if (tag === 'script' || tag === 'template' || tag === 'style' || tag === 'link' || tag === 'datalist') return true;
        try {
            if (window.getComputedStyle(el).display === 'none') return true;
        } catch (e) {}
        return false;
    }
    function arm(el) {
        el.classList.add('cascade-unveil');
        el.style.animationDelay = (0.1 + (i++) * STEP).toFixed(2) + 's';
        el.style.willChange = 'opacity, transform';
        el.addEventListener('animationend', function h() {
            el.style.willChange = 'auto';
            el.removeEventListener('animationend', h);
        });
    }
    var header = document.querySelector('.top-header');
    if (header && !skip(header)) arm(header);
    document.querySelectorAll('.dashboard-container > *').forEach(function (el) {
        if (!skip(el)) arm(el);
    });
}

/* ---- view-transition arrival gating ----
   The cross-page morph runs on sidebar tab clicks (logout excluded — an
   exit gets a plain swap) AND on filter/search/refresh arrivals
   (same-origin GETs all glide identically): either click plants a one-shot
   flag, and the pagereveal handler skips the transition for every other
   arrival (reload, forms, POST-redirects). Sidebar snapshots are frozen by
   CSS so the nav stays pixel-still. */
document.addEventListener('click', function (e) {
    var a = e.target && e.target.closest ? e.target.closest('.sidebar .nav-btn:not(.logout-btn)') : null;
    if (!a) return;
    try { sessionStorage.setItem('cpscTabAnim', '1'); } catch (err) {}
});
window.addEventListener('pagereveal', function (e) {
    var want = false;
    try { want = sessionStorage.getItem('cpscTabAnim') === '1'; } catch (err) {}
    if (!want) {
        try { want = sessionStorage.getItem('cpscRowsAnim') === '1'; } catch (err) {}
    }
    if (want) {
        try { sessionStorage.removeItem('cpscTabAnim'); } catch (err2) {}
    } else if (e.viewTransition) {
        try { e.viewTransition.skipTransition(); } catch (err3) {}
    }
});
window.addEventListener('pageshow', function () {
    try { sessionStorage.removeItem('cpscTabAnim'); } catch (e) {}
});

/* Run the stagger synchronously at parse end (before first paint in the
   common case) so content never paints un-animated and flashes. The
   DOMContentLoaded calls below stay as a safety net (guarded, no-ops). */
try {
    // Filter/search/refresh arrivals morph exactly like sidebar clicks
    // (pagereveal allows the transition while this flag is present), then
    // run the same full stagger: every same-origin GET feels identical.
    // Scroll position restores and the search box refocuses; the flag is
    // consumed so plain arrivals and reloads render exactly as before.
    var rowsArrival = false;
    try { rowsArrival = sessionStorage.getItem('cpscRowsAnim') === '1'; } catch (e) {}
    if (rowsArrival) {
        try { sessionStorage.removeItem('cpscRowsAnim'); } catch (e) {}
    }
    /* Scroll restore: the flag is planted by a filter submit / Refresh click,
       or inferred from a browser reload (F5). A plain navigation never
       restores, so every sidebar arrival still opens at the top. */
    var wantY = 0;
    try { wantY = parseInt(sessionStorage.getItem(cpscScrollKey()) || '0', 10) || 0; } catch (e) {}
    var restoreScroll = false;
    try { restoreScroll = sessionStorage.getItem('cpscScrollRestore') === '1'; } catch (e) {}
    if (!restoreScroll) {
        try {
            var navEntries = performance.getEntriesByType ? performance.getEntriesByType('navigation') : [];
            if (navEntries && navEntries[0] && navEntries[0].type === 'reload') restoreScroll = true;
        } catch (e) {}
    }
    try { sessionStorage.removeItem('cpscScrollRestore'); } catch (e) {}
    if (restoreScroll && wantY > 0) {
        var touched = false;
        function userTookOver() { touched = true; }
        window.addEventListener('wheel', userTookOver);
        window.addEventListener('touchmove', userTookOver);
        window.addEventListener('keydown', userTookOver);
        var applyScroll = function () {
            if (touched) return;
            try { cpscScrollHost().scrollTop = wantY; } catch (e) {}
        };
        /* Instant, never smooth - the reader lands where they left, and a
           scroll animation here would fight the cascade unveil. */
        applyScroll();
        if (document.readyState === 'loading') {
            document.addEventListener('DOMContentLoaded', applyScroll);
        }
        window.addEventListener('load', function () {
            /* Late layout (fonts, sticky mirrors) can clamp an early restore;
               re-apply only if the reader has not scrolled themselves. */
            if (touched) return;
            var host = cpscScrollHost();
            if ((host.scrollTop || 0) < wantY) { try { host.scrollTop = wantY; } catch (e) {} }
        });
    }
    staggerUnveil();
    if (rowsArrival) {
        (function () {
            function settle() {
                var box = document.querySelector('.search-input-box input[type="text"]');
                if (box && box.focus) { try { box.focus({ preventScroll: true }); } catch (e) { try { box.focus(); } catch (e2) {} } }
            }
            if (document.readyState === 'loading') {
                document.addEventListener('DOMContentLoaded', settle);
            } else {
                settle();
            }
        })();
    }
} catch (e) {}

        document.addEventListener('DOMContentLoaded', function() {
            const toasts = document.querySelectorAll('.toast-card');
            toasts.forEach(toast => {
                setTimeout(() => {
                    toast.style.transition = 'opacity 0.4s ease, transform 0.4s ease';
                    toast.style.opacity = '0';
                    toast.style.transform = 'translateY(-20px) scale(0.9)';
                    setTimeout(() => { if (toast.parentNode) toast.remove(); }, 400);
                }, 4000);
            });
        });
    
        document.addEventListener('DOMContentLoaded', function() {
            const isFromLogin = document.referrer.includes('/login');
            const skeleton = document.getElementById('skeleton-overlay');
            // Only show skeleton when coming from /login, otherwise bypass and do cascade
            if (!isFromLogin) {
                document.getElementById('skeleton-overlay')?.remove();
                const main = document.getElementById('main-dashboard-content');
                if (main) { main.style.opacity = '1'; main.classList.add('loaded'); }
                // Also handle dashboards that use .main-wrapper without #main-dashboard-content
                const fallbackMain = document.querySelector('.main-wrapper') || document.body;
                if (fallbackMain && !main) {
                    fallbackMain.style.opacity = '1';
                }
            }
            // Progressive 1-by-1 unveil - top to bottom, sidebar stays static.
            // (No click lock: motion is compositor-only, input stays live.)
            // Only run cascade if internal navigation (not from login) OR if no skeleton present
            if (!isFromLogin || !skeleton) {
                staggerUnveil();
            }
        });
    
        /* ---- login skeleton overlay (server-armed by ?welcome=1) ---- */
        const SKELETON_ENABLED = true;
        document.addEventListener('DOMContentLoaded', function() {
            const skeleton = document.getElementById('skeleton-overlay');
            const main = document.getElementById('main-dashboard-content');
            const isFromLogin = document.referrer.includes('/login');
            if (!isFromLogin) {
                document.getElementById('skeleton-overlay')?.remove();
                if (main) { main.style.opacity = '1'; main.classList.add('loaded'); }
            // Progressive 1-by-1 unveil - top to bottom, sidebar stays static.
                // (No click lock: motion is compositor-only, input stays live.)
                staggerUnveil();
                return;
            }
            if (!SKELETON_ENABLED || !skeleton || !main) {
                if (skeleton) skeleton.style.display = 'none';
                if (main) { main.style.opacity = '1'; main.classList.add('loaded'); }
                return;
            }
            // Overlay starts server-rendered (class="show" only on ?welcome=1
            // landings) so there is never a first-paint pop-in. Clean the
            // one-time flag so refresh never replays the shimmer.
            try {
                if (window.location.search.indexOf('welcome=1') !== -1 &&
                        window.history.replaceState) {
                    window.history.replaceState(
                        null, '',
                        window.location.pathname + window.location.hash);
                }
            } catch (e) {}
            /* CHANGE HERE: 1200 ms is how long the login skeleton (the grey
               shimmer frame) stays up after a successful login. The inner 400
               is its fade-out length. 1200 is the frozen app-wide value —
               do not tune it per page. */
            setTimeout(() => {
                skeleton.style.transition = 'opacity 0.4s ease';
                skeleton.style.opacity = '0';
                main.classList.add('loaded');
                main.style.opacity = '1';
                setTimeout(() => { skeleton.style.display = 'none'; }, 400);
            }, 1200);
        });

/* ---- password reveal toggle (shared, all password boxes) ----
   Bound on mousedown + preventDefault so the click never blurs the field
   (a plain click would drop focus and recreate the vanishing-eye bug).
   Swaps type + glyph; value, focus, and fx21/meter state are untouched. */
function togglePwVisibility(btn, ev) {
    if (ev && ev.preventDefault) ev.preventDefault();
    if (!btn) return false;
    var wrap = btn.closest('.fx21-field, .input-wrapper, .auth-box') || btn.parentElement;
    var input = wrap ? wrap.querySelector('input[type="password"], input[data-pw-on="1"]') : null;
    if (!input) return false;
    var show = input.getAttribute('type') === 'password';
    input.setAttribute('type', show ? 'text' : 'password');
    if (show) input.setAttribute('data-pw-on', '1');
    else input.removeAttribute('data-pw-on');
    var use = btn.querySelector('use');
    if (use) use.setAttribute('href', show ? '#i-eye-off' : '#i-eye');
    var label = show ? 'Hide password' : 'Show password';
    btn.setAttribute('aria-label', label);
    btn.setAttribute('title', label);
    try { input.focus({ preventScroll: true }); } catch (e) { try { input.focus(); } catch (_e) {} }
    return false;
}

/* ---- deep link: ?open=<id> opens that record's View modal ----
   The admin dashboard's activity ledger links straight here, so a click lands
   on the exact record instead of dropping the user on a list to hunt through.
   Every module page already owns a top-level openViewModal(id) that fetches
   /<module>/details/<id>, so this only has to find it and call it - no new
   modal code, and it works for records the current filter is hiding.
   Runs on DOMContentLoaded because ui_helpers.js is parsed before the page's
   own logic file. The param is then stripped, so a refresh (or a later filter
   submit) does not re-open the modal behind the user's back. */
function cpscOpenFromUrl() {
    var search = window.location.search || '';
    if (search.indexOf('open=') === -1) return false;
    var id = 0;
    try {
        id = parseInt(new URLSearchParams(search).get('open'), 10) || 0;
    } catch (e) {
        return false;
    }
    if (id < 1) return false;
    try {
        if (window.history && window.history.replaceState) {
            var clean = search.replace(/([?&])open=\d+&?/, function (m, p1) {
                return p1 === '?' ? '?' : '';
            });
            if (clean.charAt(0) === '?') clean = clean.slice(1);
            window.history.replaceState(
                null, '', window.location.pathname + (clean ? '?' + clean : '') + window.location.hash);
        }
    } catch (e) {}
    var opener = window.openViewModal;
    if (typeof opener !== 'function') {
        /* Page has no record modal (dashboard, settings, users...): the param is
           already stripped above, so this is a silent no-op, never an error. */
        return false;
    }
    try {
        opener(id);
        return true;
    } catch (e) {
        return false;
    }
}

document.addEventListener('DOMContentLoaded', cpscOpenFromUrl);
