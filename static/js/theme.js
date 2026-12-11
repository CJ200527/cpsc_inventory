/* theme.js — the one controller for dark mode.
 *
 * The theme is a per-browser preference, never a server setting:
 *   localStorage["cpsc.theme"] = "dark" | "light"
 *
 * A tiny inline bootstrap in each app template's <head> applies the stored
 * value before first paint (no flash of light UI). This file owns everything
 * after that: the Settings switch, cross-tab sync, and the cpsc:themechange
 * event the charts listen to.
 *
 * All 26 app sheets (14 Admin + 12 Staff), the login page and the
 * reset-password page load this. Print sheets and error pages stay light.
 *
 * WATCH OUT
 *   - This file is the ONLY writer of localStorage["cpsc.theme"]. The inline
 *     bootstrap in each <head> only READS it (before first paint), so a fresh
 *     browser paints light with no flash. Never add a second writer.
 *   - Turning the switch off stores the literal "light". That value is inert
 *     because every dark rule is scoped to html[data-theme="dark"].
 *   - Changing the theme must never mark a Settings form as dirty: the toggle
 *     sits OUTSIDE both <form>s on /admin/settings and /staff/settings.
 *   - Charts listen for the `cpsc:themechange` event this file fires, and
 *     rebuild themselves. If a chart stays dark-on-dark, check that listener.
 */
(function () {
    'use strict';

    var KEY = 'cpsc.theme';
    var DARK = 'dark';
    var LIGHT = 'light';

    function storage() {
        try {
            return window.localStorage || null;
        } catch (e) {
            return null;
        }
    }

    function read() {
        var store = storage();
        var value = null;
        try {
            value = store ? store.getItem(KEY) : null;
        } catch (e) {
            value = null;
        }
        return value === DARK ? DARK : LIGHT;
    }

    function current() {
        return document.documentElement.getAttribute('data-theme') === DARK ? DARK : LIGHT;
    }

    function syncToggle(theme) {
        var toggle = document.getElementById('theme-toggle');
        if (!toggle) return;
        var isDark = theme === DARK;
        toggle.setAttribute('aria-checked', isDark ? 'true' : 'false');
        toggle.setAttribute('title', isDark ? 'Switch to light mode' : 'Switch to dark mode');
        toggle.setAttribute('aria-label', isDark ? 'Dark mode on' : 'Dark mode off');
    }

    function apply(theme, persist) {
        var next = theme === DARK ? DARK : LIGHT;
        var root = document.documentElement;
        root.setAttribute('data-theme', next);
        if (persist !== false) {
            var store = storage();
            try {
                if (store) store.setItem(KEY, next);
            } catch (e) {
                /* Private mode / quota: the theme still applies for this page. */
            }
        }
        syncToggle(next);
        document.dispatchEvent(new CustomEvent('cpsc:themechange', {
            detail: { theme: next }
        }));
        return next;
    }

    function toggle() {
        return apply(current() === DARK ? LIGHT : DARK);
    }

    window.CPSCTheme = {
        get: current,
        set: function (theme) { return apply(theme); },
        toggle: toggle,
        KEY: KEY
    };

    function queryTheme() {
        /* The desktop launcher opens /login?theme=dark|light so the web app
           follows the launcher's toggle. Read once, then persist below. */
        try {
            var value = new URLSearchParams(window.location.search).get('theme');
            return (value === DARK || value === LIGHT) ? value : null;
        } catch (e) {
            return null;
        }
    }

    function bind() {
        var fromQuery = queryTheme();
        if (fromQuery) {
            apply(fromQuery);
        } else {
            syncToggle(current());
        }
        var button = document.getElementById('theme-toggle');
        if (button && !button.dataset.themeBound) {
            button.dataset.themeBound = '1';
            button.addEventListener('click', function (event) {
                event.preventDefault();
                toggle();
            });
        }
    }

    /* Another tab flipped the switch: follow it without writing storage back
       (the event already carries the new value). */
    window.addEventListener('storage', function (event) {
        if (event.key !== KEY) return;
        apply(event.newValue === DARK ? DARK : LIGHT, false);
    });

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', bind);
    } else {
        bind();
    }
})();
