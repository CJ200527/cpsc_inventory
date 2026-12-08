"""Dark mode contract: all 26 app sheets + auth pages, per browser, inert
when off.

The theme is a CSS layer scoped to `html[data-theme="dark"]`, so a missing
piece never breaks a page — it just leaves one district light. These tests
exist to stop that silent half-state:
  * every Admin sheet, every Staff sheet and both auth pages load the layer
    LAST and apply the stored value before first paint (no flash of light UI);
  * print sheets, error pages and shared partials never load it, even if the
    browser stored "dark" (paper and error pages stay light on purpose);
  * the switch exists once on each Settings sheet (Admin and Staff) and sits
    OUTSIDE the settings forms so flipping it cannot arm a dirty Save bar;
  * the charts repaint on `cpsc:themechange` instead of keeping light ink;
  * the skeleton frame, the auth surfaces, the Staff-only chips and every
    dialog row hover are themed, because none of them is reachable from a
    page-level sweep.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ROOT / "Templates"
ADMIN_DIR = TEMPLATES / "Admin Dashboards"
STAFF_DIR = TEMPLATES / "Staff Dashboards"
AUTH_PAGES = [
    TEMPLATES / "LogIn and Registration" / "Loginpage.html",
    TEMPLATES / "LogIn and Registration" / "forgot_password.html",
]
CSS = ROOT / "static" / "css" / "dark-theme.css"
THEME_JS = ROOT / "static" / "js" / "theme.js"
SPRITE = ROOT / "static" / "js" / "action-icons.js"
CHARTS = ROOT / "static" / "js" / "dashboard_charts.js"

BOOTSTRAP_MARKER = "localStorage.getItem('cpsc.theme')"


def admin_sheets():
    sheets = sorted(ADMIN_DIR.glob("*.html"))
    assert len(sheets) == 14, "expected 14 Admin sheets, found %d" % len(sheets)
    return sheets


def staff_sheets():
    sheets = sorted(STAFF_DIR.glob("*.html"))
    assert len(sheets) == 12, "expected 12 Staff sheets, found %d" % len(sheets)
    return sheets


def app_sheets():
    return admin_sheets() + staff_sheets()


def read(path):
    return path.read_text(encoding="utf-8")


class AppSheetWiringTests(unittest.TestCase):
    def test_every_app_sheet_loads_the_dark_layer_once(self):
        for path in app_sheets():
            with self.subTest(template=path.name):
                text = read(path)
                self.assertEqual(text.count("css/dark-theme.css"), 1)

    def test_dark_layer_is_the_last_stylesheet(self):
        """Equal-specificity base rules must not win by loading afterwards."""
        for path in app_sheets():
            with self.subTest(template=path.name):
                text = read(path)
                css = re.findall(r"filename='(css/[a-z0-9_-]+\.css)'", text)
                self.assertTrue(css)
                self.assertEqual(css[-1], "css/dark-theme.css")

    def test_dark_layer_sits_in_the_head(self):
        for path in app_sheets():
            with self.subTest(template=path.name):
                text = read(path)
                self.assertLess(text.index("css/dark-theme.css"), text.index("</head>"))

    def test_prepaint_bootstrap_runs_before_body(self):
        """Without it a stored preference flashes the light UI on every load."""
        for path in app_sheets():
            with self.subTest(template=path.name):
                text = read(path)
                self.assertEqual(text.count(BOOTSTRAP_MARKER), 1)
                self.assertLess(text.index(BOOTSTRAP_MARKER), text.index("</head>"))
                self.assertLess(text.index(BOOTSTRAP_MARKER), text.index("<body"))

    def test_theme_controller_loads_once_per_sheet(self):
        for path in app_sheets():
            with self.subTest(template=path.name):
                text = read(path)
                self.assertEqual(text.count("js/theme.js"), 1)
                self.assertGreater(text.index("js/theme.js"), text.index("</head>"))
                self.assertLess(text.index("js/theme.js"), text.index("</body>"))

    def test_controller_stays_before_the_sticky_table_script(self):
        """`table_sticky_scroll.js` is contractually the last script."""
        for path in app_sheets():
            text = read(path)
            if "js/table_sticky_scroll.js" not in text:
                continue
            with self.subTest(template=path.name):
                self.assertLess(text.index("js/theme.js"),
                                text.index("js/table_sticky_scroll.js"))

    def test_templates_stay_crlf(self):
        for path in app_sheets():
            with self.subTest(template=path.name):
                raw = path.read_bytes()
                self.assertEqual(raw.count(b"\r\n"), raw.count(b"\n"),
                                 "mixed line endings")


class ExclusionTests(unittest.TestCase):
    def test_print_sheets_never_load_the_dark_layer(self):
        for path in sorted(TEMPLATES.rglob("*print*.html")):
            with self.subTest(template=path.name):
                text = read(path)
                self.assertNotIn("dark-theme.css", text)
                self.assertNotIn("js/theme.js", text)

    def test_only_app_sheets_and_auth_pages_reference_the_dark_layer(self):
        """Print sheets, error pages and shared partials stay light."""
        allowed = {p.resolve() for p in app_sheets()}
        allowed |= {p.resolve() for p in AUTH_PAGES}
        for path in sorted(TEMPLATES.rglob("*.html")):
            if path.resolve() in allowed:
                continue
            with self.subTest(template=str(path.relative_to(ROOT))):
                text = read(path)
                self.assertNotIn("dark-theme.css", text)
                self.assertNotIn("js/theme.js", text)

    def test_error_pages_stay_light(self):
        for path in sorted((TEMPLATES / "errors").glob("*.html")):
            with self.subTest(template=path.name):
                self.assertNotIn("dark-theme.css", read(path))


class AuthPageTests(unittest.TestCase):
    """The login card, its sign-up form and the reset page follow the same
    per-browser preference as the Admin sheets, so signing out does not drop
    the user into a light screen."""

    def test_auth_pages_load_the_dark_layer_last(self):
        for path in AUTH_PAGES:
            with self.subTest(template=path.name):
                text = read(path)
                self.assertEqual(text.count("css/dark-theme.css"), 1)
                css = re.findall(r"filename='(css/[a-z0-9_-]+\.css)'", text)
                self.assertEqual(css[-1], "css/dark-theme.css")

    def test_auth_pages_apply_the_stored_theme_before_paint(self):
        for path in AUTH_PAGES:
            with self.subTest(template=path.name):
                text = read(path)
                self.assertEqual(text.count(BOOTSTRAP_MARKER), 1)
                self.assertLess(text.index(BOOTSTRAP_MARKER), text.index("</head>"))
                self.assertLess(text.index(BOOTSTRAP_MARKER), text.index("<body"))

    def test_auth_pages_carry_the_auth_scope_and_controller(self):
        for path in AUTH_PAGES:
            with self.subTest(template=path.name):
                text = read(path)
                self.assertIn('<body class="auth-page">', text)
                self.assertEqual(text.count("js/theme.js"), 1)
                self.assertGreater(text.index("js/theme.js"), text.index("</head>"))

    def test_auth_pages_stay_crlf(self):
        for path in AUTH_PAGES:
            with self.subTest(template=path.name):
                raw = path.read_bytes()
                self.assertEqual(raw.count(b"\r\n"), raw.count(b"\n"))


class ToggleTests(unittest.TestCase):
    def test_toggle_exists_once_on_each_settings_sheet(self):
        """Both roles need a switch, and nowhere else may grow a second one —
        two controllers writing the same key would fight across tabs."""
        hits = []
        for path in sorted(TEMPLATES.rglob("*.html")):
            if 'id="theme-toggle"' in read(path):
                hits.append(path.name)
        self.assertEqual(sorted(hits), ["admin_settings.html", "staff_settings.html"])

    def test_toggle_is_one_switch_with_both_glyphs(self):
        for path in (ADMIN_DIR / "admin_settings.html",
                     STAFF_DIR / "staff_settings.html"):
            with self.subTest(template=path.name):
                text = read(path)
                self.assertEqual(text.count('class="theme-toggle"'), 1)
                self.assertIn('role="switch"', text)
                self.assertIn('aria-checked="false"', text)
                self.assertIn("#i-moon", text)
                self.assertIn("#i-sun", text)

    def test_toggle_sits_outside_the_settings_forms(self):
        """A localStorage-only preference must not arm a dirty Save bar."""
        admin = read(ADMIN_DIR / "admin_settings.html")
        toggle = admin.index('id="theme-toggle"')
        form = admin.index('id="settings-form"')
        close = admin.index("</form>", form)
        self.assertGreater(close, form)
        self.assertGreater(toggle, close)

        staff = read(STAFF_DIR / "staff_settings.html")
        toggle = staff.index('id="theme-toggle"')
        form = staff.index('id="profile-form"')
        close = staff.index("</form>", form)
        self.assertGreater(close, form)
        self.assertGreater(toggle, close)
        # The photo form is a second form on that sheet; the switch is after
        # both of them, in its own Appearance group.
        photo_close = staff.index("</form>", staff.index('id="profile-photo-form"'))
        self.assertGreater(toggle, photo_close)

    def test_sprite_defines_both_theme_glyphs(self):
        text = read(SPRITE)
        self.assertIn("['i-moon'", text)
        self.assertIn("['i-sun'", text)

    def test_settings_sheet_cache_busts_its_own_assets(self):
        text = read(ADMIN_DIR / "admin_settings.html")
        self.assertIn("css/admin_settings.css') }}?v=3", text)
        self.assertIn("js/action-icons.js') }}?v=7", text)


class ThemeControllerTests(unittest.TestCase):
    def setUp(self):
        self.text = read(THEME_JS)

    def test_storage_key_is_shared_with_the_bootstrap(self):
        self.assertIn("var KEY = 'cpsc.theme';", self.text)
        self.assertIn("window.CPSCTheme", self.text)

    def test_apply_sets_the_root_attribute(self):
        self.assertIn("root.setAttribute('data-theme', next)", self.text)

    def test_toggle_dispatches_the_theme_change_event(self):
        self.assertIn("CustomEvent('cpsc:themechange'", self.text)

    def test_cross_tab_sync_does_not_write_storage_back(self):
        self.assertIn("window.addEventListener('storage'", self.text)
        self.assertIn("apply(event.newValue === DARK ? DARK : LIGHT, false)", self.text)

    def test_toggle_bookkeeping_avoids_double_binding(self):
        self.assertIn("button.dataset.themeBound", self.text)


class DarkStylesheetTests(unittest.TestCase):
    def setUp(self):
        self.text = read(CSS)

    def test_every_rule_is_scoped_to_the_attribute(self):
        """Unscoped rules would leak into Staff/login/print pages."""
        stripped = re.sub(r"/\*.*?\*/", "", self.text, flags=re.S)
        selectors = []
        depth = 0
        buf = ""
        for ch in stripped:
            if ch == "{":
                if depth == 0:
                    selectors.append(buf.strip())
                depth += 1
                buf = ""
            elif ch == "}":
                depth = max(0, depth - 1)
                buf = ""
            elif depth == 0:
                buf += ch
        self.assertGreater(len(selectors), 100)
        for selector in selectors:
            if selector.startswith(("@media", "@keyframes", "@supports")):
                continue
            with self.subTest(selector=selector[:80]):
                self.assertTrue(selector.startswith('html[data-theme="dark"]'))

    def test_tokens_are_redefined_for_the_morph_backdrop(self):
        """::view-transition paints var(--glass-bg-mid) from the root."""
        self.assertIn("--glass-bg-mid: #0b1a27", self.text)
        self.assertIn("--glass-panel:", self.text)
        self.assertIn("--glass-sidebar:", self.text)

    def test_sky_accent_is_preserved(self):
        self.assertIn("--dk-sky: #53c5f1", self.text)
        self.assertIn("#53c5f1", self.text)

    def test_backdrop_layer_stays_freeze_safe(self):
        """A filter/gate on body::before breaks every view-transition."""
        declarations = re.sub(r"/\*.*?\*/", "", self.text, flags=re.S)
        self.assertNotIn("backdrop-filter:", declarations)
        self.assertNotIn("filter:", declarations)
        self.assertNotIn("bg-ready", declarations)

    def test_print_media_resets_to_light_paper(self):
        self.assertIn("@media print", self.text)
        self.assertIn("color-scheme: light", self.text)

    def test_inline_light_colours_are_remapped(self):
        self.assertIn('html[data-theme="dark"] [style*="background:#f8fcff"]',
                      self.text)
        self.assertIn('html[data-theme="dark"] [style*="color:#0d233a"]',
                      self.text)

    def test_every_literal_found_in_templates_and_js_is_remapped(self):
        """A new inline note colour must not ship as a light slab. This pins
        the literals actually present in the markup/JS today, including the
        rejected-PR note (#fdf6f6) and the no-IAR note (#fffaf0)."""
        for literal in ("background:#fdf6f6", "background:#fffaf0",
                        "background:#ffffff", "border:1px solid #ccc"):
            with self.subTest(literal=literal):
                self.assertIn('html[data-theme="dark"] [style*="%s"]' % literal,
                              self.text)

    def test_modal_interiors_are_themed(self):
        """Dialogs are invisible to a page-level contrast pass, so the parts
        that paint their own light surface need an explicit override."""
        for selector in (
            '.form-section-card',
            '.custom-dropdown-list',
            '.custom-dropdown-item .cd-name',
            '.footer-total-display',
            '.delivery-row-total',
            '.stock-info',
            '.stock-out',
            '.cd-stock',
            '.audit-modal-tools',
            '.audit-full-link',
            '.audit-table .audit-role',
        ):
            with self.subTest(selector=selector):
                self.assertIn('html[data-theme="dark"] %s' % selector, self.text)

    def test_report_tables_and_the_import_preview_are_themed(self):
        """These surfaces render a BARE <table> (no `data-table` class), so the
        page sheets' `td { color:#333333 }` painted every value near-black on
        the dark surface — the 2026-11-29 "cannot read the reports in dark
        mode" report."""
        for selector in ('.rpt-table-card thead th', '.compare-card thead th',
                         '.compare-modal-body thead th',
                         '.rpt-table-card tbody td', '.compare-card tbody td',
                         '.compare-modal-body tbody td'):
            with self.subTest(selector=selector):
                self.assertIn('html[data-theme="dark"] %s' % selector, self.text)
        self.assertIn('html[data-theme="dark"] .import-preview-group', self.text)
        self.assertIn('html[data-theme="dark"] .import-preview-total', self.text)

    def test_all_sheets_share_one_cache_version(self):
        """A stale ?v= serves the old sheet after an edit; keep them in step."""
        versions = set()
        for path in app_sheets() + AUTH_PAGES:
            for value in re.findall(
                    r"css/dark-theme\.css'\) \}\}\?v=(\d+)", read(path)):
                versions.add(value)
        self.assertEqual(versions, {"15"})

    def test_staff_only_chips_are_themed(self):
        """These surfaces exist only on a Staff sheet (the Admin dashboard
        renders the same rows as plain text), so a page-level Admin pass
        cannot catch them."""
        for selector in ('.card-subtitle', '.status-available',
                         '.status-out', '.status-delivered',
                         '.status-returned', '.type-pill'):
            with self.subTest(selector=selector):
                self.assertIn('html[data-theme="dark"] %s' % selector, self.text)

    def test_skeleton_frame_has_a_dark_variant(self):
        """The loading frame is on screen before any page CSS can be judged."""
        for selector in ('#skeleton-overlay', '.skeleton-sidebar',
                         '.skeleton-header', '.skeleton-block'):
            with self.subTest(selector=selector):
                self.assertIn('html[data-theme="dark"] %s' % selector, self.text)

    def test_auth_surfaces_are_themed(self):
        self.assertIn('html[data-theme="dark"] body.auth-page', self.text)
        for selector in ('.auth-page .container', '.auth-page .card',
                         '.auth-page .input-wrapper', '.auth-page .input-box',
                         '.auth-page .fx21-field > input',
                         '.auth-page .forgot-pass', '.auth-page .back-link'):
            with self.subTest(selector=selector):
                self.assertIn('html[data-theme="dark"] %s' % selector, self.text)

    def test_dialog_rows_hover_with_the_dashboard_tint(self):
        """A bare `tr:hover td` from the page sheets painted a white slab."""
        for selector in ('.modal-box tbody tr:hover td',
                         '.compare-modal-body tbody tr:hover td',
                         '.item-table tbody tr:hover td',
                         '.candidate-row:hover'):
            with self.subTest(selector=selector):
                self.assertIn('html[data-theme="dark"] %s' % selector, self.text)

    def test_dark_cancel_base_does_not_outrank_the_hover_gradient(self):
        """`:not(:hover)` on a dark base scores (0,3,1) and beats every page's
        `X:hover` (0,2,0), so the red fill never painted and only its shadow
        showed. The cancel base must skip hover and active entirely."""
        self.assertIn(
            'html[data-theme="dark"] .btn-modal-cancel:not(:hover):not(:active)',
            self.text)
        self.assertNotIn('html[data-theme="dark"] .btn-modal-cancel,', self.text)
        self.assertNotIn('html[data-theme="dark"] .btn-modal-cancel {', self.text)

    def test_dark_delete_base_keeps_covering_hover(self):
        """Nothing paints `.btn-modal-delete:hover`, so excluding hover would
        expose the browser's grey button face under `color-scheme: dark`."""
        self.assertIn('html[data-theme="dark"] .btn-modal-delete {', self.text)
        self.assertNotIn('html[data-theme="dark"] .btn-modal-delete:not(:hover)',
                         self.text)


class JsStateColourTests(unittest.TestCase):
    """Inline JS colours outrank every sheet rule and serialize as rgb(), so
    the attribute remaps cannot catch them. They must consume the dark tokens
    with the light value as a fallback."""

    def test_pr_logic_uses_theme_tokens_with_light_fallbacks(self):
        text = read(ROOT / "static" / "js" / "pr_logic.js")
        self.assertNotIn("'#e9ecef'", text)
        self.assertIn("var(--dk-lock-bg, #e9ecef)", text)
        self.assertIn("var(--dk-icon-ok-bg, #e8f5e9)", text)
        self.assertIn("var(--dk-icon-bad-bg, #fdecea)", text)

    def test_delivery_logic_chip_uses_theme_tokens(self):
        text = read(ROOT / "static" / "js" / "delivery_logic.js")
        self.assertNotIn("'#d4edda'", text)
        self.assertIn("var(--dk-chip-ok-bg, #d4edda)", text)
        self.assertIn("var(--dk-chip-partial-bg, #e2e3ff)", text)

    def test_theme_aware_scripts_are_cache_busted(self):
        self.assertIn("js/pr_logic.js') }}?v=9",
                      read(ADMIN_DIR / "admin_pr_management.html"))
        self.assertIn("js/delivery_logic.js') }}?v=12",
                      read(ADMIN_DIR / "admin_delivery_dashboard.html"))


class ChartThemeTests(unittest.TestCase):
    def setUp(self):
        self.text = read(CHARTS)

    def test_palette_branches_on_the_root_attribute(self):
        self.assertIn("function isDark()", self.text)
        self.assertIn("getAttribute('data-theme') === 'dark'", self.text)
        self.assertIn("function themePalette()", self.text)

    def test_charts_rebuild_on_theme_change(self):
        self.assertIn("function rebuildForTheme()", self.text)
        self.assertIn("document.addEventListener('cpsc:themechange'", self.text)

    def test_both_dashboards_serve_the_theme_aware_build(self):
        for path in (ADMIN_DIR / "admin_dashboard.html",
                     STAFF_DIR / "staff_dashboard.html"):
            with self.subTest(template=path.name):
                self.assertIn("js/dashboard_charts.js') }}?v=10", read(path))

    def test_no_static_light_ink_survives_in_the_draw_paths(self):
        self.assertNotIn("color: INK", self.text)
        self.assertNotIn("color: GRID", self.text)

    def test_ring_legend_text_takes_the_theme_ink(self):
        # Chart.js draws legend text with the ITEM's fontColor; a custom
        # generateLabels that omits it falls back to the canvas default
        # (black), which vanished on the dark card (owner screenshot
        # 2026-12-08: the Stock Status key was unreadable in dark mode).
        block = self.text[self.text.index("function drawStockStatus"):]
        block = block[:block.index("function drawFlow")]
        self.assertIn("generateLabels", block)
        self.assertIn("fontColor: pal.ink", block)


if __name__ == "__main__":
    unittest.main()
