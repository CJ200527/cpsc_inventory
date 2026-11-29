"""System-wide sticky record tables (stdlib unittest, no database).

    python -m unittest discover -s tests -v

The contract is the Reports register one, generalised in
static/css/table_sticky.css + static/js/table_sticky_scroll.js:

  * the card stops being the scroll container (`overflow: visible`),
  * a clip wrapper (`overflow-x: clip`) is the only parent, so `thead th`
    resolves its sticky offset against `.main-wrapper`,
  * a sticky mirror bar above the table is the only horizontal control and
    pans the table with translateX,
  * add-record modal item tables pin their header to the modal body with CSS
    alone (the modal body is already the scrollport).

A regression here is a silent one: the header simply stops pinning. These
tests read the shipped files, so they cost nothing to run.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

MODULE_TEMPLATES = [
    "Templates/Admin Dashboards/admin_delivery_dashboard.html",
    "Templates/Admin Dashboards/admin_inventory_dashboard.html",
    "Templates/Admin Dashboards/admin_pr_management.html",
    "Templates/Admin Dashboards/admin_return_dashboard.html",
    "Templates/Admin Dashboards/admin_withdraw_dashboard.html",
    "Templates/Admin Dashboards/product_management.html",
    "Templates/Admin Dashboards/user_management.html",
    "Templates/Staff Dashboards/staff_delivery_dashboard.html",
    "Templates/Staff Dashboards/staff_inventory_dashboard.html",
    "Templates/Staff Dashboards/staff_pr_management.html",
    "Templates/Staff Dashboards/staff_product_management.html",
    "Templates/Staff Dashboards/staff_return_dashboard.html",
    "Templates/Staff Dashboards/staff_withdraw_dashboard.html",
]

MIRROR = ('<div class="table-scroll-mirror" data-table-scroll-mirror '
          'aria-hidden="true"><div class="table-scroll-spacer"></div></div>')


class StylesheetTests(unittest.TestCase):
    def setUp(self):
        self.css = (ROOT / "static/css/table_sticky.css").read_text(encoding="utf-8")

    def test_card_stops_owning_overflow(self):
        self.assertIn(".table-card.table-scroll-card { overflow: visible; }", self.css)

    def test_wrapper_clips_and_never_scrolls(self):
        self.assertIn("overflow-x: clip;", self.css)
        self.assertIn("overflow-y: visible;", self.css)
        self.assertIn("@supports not (overflow: clip)", self.css)

    def test_header_pins_with_the_measured_offset(self):
        self.assertRegex(self.css, r"\.table-scroll-card thead th \{[^}]*position: sticky;")
        self.assertIn("var(--table-sticky-top", self.css)

    def test_mirror_is_the_only_horizontal_control(self):
        self.assertRegex(self.css, r"\.table-scroll-mirror \{[^}]*position: sticky;")
        self.assertIn(".table-scroll-mirror.is-active { display: block; }", self.css)

    def test_modal_item_tables_pin_to_their_body(self):
        for selector in (".pr-modal-body .item-table thead th",
                         ".delivery-modal-body .item-table thead th",
                         ".pr-modal-large .modal-body .item-table thead th"):
            with self.subTest(selector=selector):
                block = self.css.split(selector, 1)[1].split("}", 1)[0]
                self.assertIn("position: sticky", block)
                self.assertIn("top: 0", block)


class ScriptTests(unittest.TestCase):
    def setUp(self):
        self.js = (ROOT / "static/js/table_sticky_scroll.js").read_text(encoding="utf-8")

    def test_reads_the_clip_mode_before_choosing_a_path(self):
        self.assertIn("getComputedStyle(wrap).overflowX === 'clip'", self.js)
        self.assertIn("translateX(-", self.js)
        self.assertIn("wrap.scrollLeft", self.js)

    def test_offset_math_matches_the_header(self):
        self.assertIn("getBoundingClientRect().bottom", self.js)
        self.assertIn("--table-mirror-top", self.js)
        self.assertIn("--table-sticky-top", self.js)

    def test_claims_the_bound_flag_only_after_the_targets_are_found(self):
        lookup = self.js.index("var spacer = mirror ? mirror.firstElementChild : null;")
        guard = self.js.index("if (!table || !mirror || !spacer) return;")
        claim = self.js.index("setAttribute('data-table-scroll-bound'")
        self.assertLess(lookup, guard)
        self.assertLess(guard, claim)

    def test_rebinds_on_resize_and_fonts(self):
        self.assertIn("window.addEventListener('resize', resize)", self.js)
        self.assertIn("document.fonts.ready", self.js)
        self.assertIn("ResizeObserver", self.js)


class TemplateTests(unittest.TestCase):
    def test_every_module_table_opts_in(self):
        for rel in MODULE_TEMPLATES:
            with self.subTest(template=rel):
                text = (ROOT / rel).read_text(encoding="utf-8")
                self.assertIn("table-card table-scroll-card", text)
                # One mirror + one host PER table card. The IAR sheets carry two
                # cards since 2026-11-14 (Deliveries tab + Acceptance tab), so the
                # count is the number of cards, never a hardcoded single.
                cards = text.count("table-card table-scroll-card")
                self.assertGreaterEqual(cards, 1)
                self.assertEqual(text.count("data-table-scroll-mirror"), cards)
                self.assertEqual(
                    len(re.findall(r'<div class="table-scroll-host" data-table-scroll', text)),
                    cards)
                self.assertIn(MIRROR, text)

    def test_css_and_js_are_linked_once(self):
        for rel in MODULE_TEMPLATES:
            with self.subTest(template=rel):
                text = (ROOT / rel).read_text(encoding="utf-8")
                self.assertEqual(text.count("css/table_sticky.css"), 1)
                self.assertEqual(text.count("js/table_sticky_scroll.js"), 1)
                # The cache-buster sits AFTER the closing paren and OUTSIDE
                # {{ }}; the number itself is free to bump.
                self.assertRegex(text, r"table_sticky\.css'\) \}\}\?v=\d+")
                self.assertRegex(text, r"table_sticky_scroll\.js'\) \}\}\?v=\d+")

    def test_stylesheet_loads_before_the_theme_layer(self):
        """The contract must land before glass-theme.css re-skins the table."""
        for rel in MODULE_TEMPLATES:
            with self.subTest(template=rel):
                text = (ROOT / rel).read_text(encoding="utf-8")
                self.assertLess(text.index("css/table_sticky.css"),
                                text.index("css/glass-theme.css"))

    def test_script_is_the_last_one_before_body_close(self):
        for rel in MODULE_TEMPLATES:
            with self.subTest(template=rel):
                text = (ROOT / rel).read_text(encoding="utf-8")
                script = text.index("js/table_sticky_scroll.js")
                self.assertNotIn("<script", text[script + 10:text.index("</body>")])

    def test_wrapper_closes_after_the_table(self):
        """A stray wrapper would clip whatever follows the table."""
        for rel in MODULE_TEMPLATES:
            with self.subTest(template=rel):
                text = (ROOT / rel).read_text(encoding="utf-8")
                start = re.search(r'<div class="table-scroll-host" data-table-scroll', text)
                self.assertIsNotNone(start)
                start = start.start()
                table_end = text.index("</table>", start) + len("</table>")
                close = text.index("</div>", table_end)
                self.assertEqual(text[table_end:close].strip(), "",
                                 "wrapper close is not directly after </table> in " + rel)

    def test_templates_stay_crlf(self):
        for rel in MODULE_TEMPLATES:
            with self.subTest(template=rel):
                data = (ROOT / rel).read_bytes()
                self.assertEqual(data.count(b"\r\n"), data.count(b"\n"),
                                 "mixed line endings in " + rel)

    def test_no_duplicate_scroll_hosts(self):
        for rel in MODULE_TEMPLATES:
            with self.subTest(template=rel):
                text = (ROOT / rel).read_text(encoding="utf-8")
                self.assertEqual(text.count("table-scroll-host"),
                                 text.count("table-card table-scroll-card"))


class StaffDashboardTests(unittest.TestCase):
    def test_staff_panels_share_the_admin_contract(self):
        # Staff adopted Admin's .scroll-panel, so its table headers pin inside
        # the panel and dark-theme.css themes the panel border on both pages.
        css = (ROOT / "static/css/staff_dashboard.css").read_text(encoding="utf-8")
        block = css.split(".scroll-panel .data-table thead th", 1)[1].split("}", 1)[0]
        self.assertIn("position: sticky", block)
        self.assertIn("top: 0", block)
        self.assertNotIn(".table-scroll", css)
        self.assertNotIn(".table-wrap", css)

    def test_admin_panels_keep_their_own_rule(self):
        css = (ROOT / "static/css/admin_dashboard.css").read_text(encoding="utf-8")
        self.assertIn(".scroll-panel .data-table thead th", css)


class FrozenColumnTests(unittest.TestCase):
    """Identity columns stay put while the table is panned sideways.

    `position: sticky; left` cannot work here: the table is moved by a
    transform, which paints but does not lay out, and the host is a clip box
    rather than a scrollport. The frozen cells therefore carry the same pan as
    a counter-transform fed by --table-pan, and must stay OPAQUE because the
    rest of the row keeps moving behind them.

    Two widths are supported: the bare attribute freezes two columns (the
    inventory ledgers' code + name, the DR sheet's DR + PR numbers) and
    data-table-freeze="3" freezes three (the IAR sheet's merge checkbox,
    IAR number and delivery number)."""

    FREEZE_HOSTS = {
        "Templates/Admin Dashboards/admin_inventory_dashboard.html": [
            "data-table-scroll data-table-freeze>",
        ],
        "Templates/Staff Dashboards/staff_inventory_dashboard.html": [
            "data-table-scroll data-table-freeze>",
        ],
        "Templates/Admin Dashboards/admin_delivery_dashboard.html": [
            "data-table-scroll data-table-freeze>",
            'data-table-scroll data-table-freeze="3">',
        ],
        "Templates/Staff Dashboards/staff_delivery_dashboard.html": [
            "data-table-scroll data-table-freeze>",
            'data-table-scroll data-table-freeze="3">',
        ],
    }

    def setUp(self):
        self.css = (ROOT / "static/css/table_sticky.css").read_text(encoding="utf-8")
        self.js = (ROOT / "static/js/table_sticky_scroll.js").read_text(encoding="utf-8")

    def test_the_pan_is_published_from_the_transform_branch(self):
        clip = self.js.index("if (clip) {")
        publish = self.js.index("wrap.style.setProperty('--table-pan'")
        fallback = self.js.index("} else {", clip)
        self.assertLess(clip, publish)
        self.assertLess(publish, fallback,
                        "--table-pan must only be set on the transform path")

    def test_frozen_cells_counter_translate(self):
        self.assertIn(".table-scroll-host[data-table-freeze] tbody td:nth-child(-n+2)", self.css)
        self.assertIn(".table-scroll-host[data-table-freeze] thead th:nth-child(-n+2)", self.css)
        self.assertIn("transform: translateX(var(--table-pan, 0px));", self.css)
        # The seam only exists because the cells are pinned by a transform.
        self.assertNotIn("position: sticky; left", self.css)

    def test_three_columns_freeze_and_the_seam_moves_with_them(self):
        self.assertIn(
            '.table-scroll-host[data-table-freeze="3"] tbody td:nth-child(-n+3):not([colspan])',
            self.css)
        self.assertIn(
            '.table-scroll-host[data-table-freeze="3"] thead th:nth-child(-n+3)',
            self.css)
        # The seam belongs under the LAST frozen column, so the 2-col seam is
        # cancelled and re-drawn on cell 3.
        cancel = self.css.split(
            '.table-scroll-host[data-table-freeze="3"] tbody td:nth-child(2):not([colspan])', 1
        )[1].split("}", 1)[0]
        self.assertIn("box-shadow: none;", cancel)
        seam = self.css.split(
            '.table-scroll-host[data-table-freeze="3"] tbody td:nth-child(3):not([colspan])', 1
        )[1].split("}", 1)[0]
        self.assertIn("box-shadow: 6px 0 8px -6px var(--freeze-edge);", seam)

    def test_frozen_cells_are_opaque_in_both_themes(self):
        self.assertIn("--freeze-bg:", self.css)
        self.assertIn('html[data-theme="dark"] .table-scroll-host[data-table-freeze]', self.css)
        # A translucent fill would let the sliding cells read through.
        self.assertIn("background-color: var(--freeze-bg);", self.css)
        hover = self.css.split(
            ".table-scroll-host[data-table-freeze] tbody tr:hover td:nth-child(-n+2)", 1
        )[1].split("}", 1)[0]
        self.assertIn("background-color: var(--freeze-bg-hover);", hover)

    def test_the_empty_state_row_is_not_frozen(self):
        # The colspan cell is the whole row; freezing it would shift the text.
        self.assertIn(":nth-child(-n+2):not([colspan])", self.css)

    def test_narrow_screens_drop_the_freeze(self):
        media = self.css.split("@media (max-width: 760px)", 1)[1]
        self.assertIn("transform: none;", media)
        self.assertIn("background-color: transparent;", media)
        self.assertIn(".table-scroll-host[data-table-freeze=\"3\"] tbody td:nth-child(-n+3)", media)

    def test_only_the_ledgers_and_delivery_sheets_opt_in(self):
        for rel in MODULE_TEMPLATES:
            with self.subTest(template=rel):
                text = (ROOT / rel).read_text(encoding="utf-8")
                if rel in self.FREEZE_HOSTS:
                    for marker in self.FREEZE_HOSTS[rel]:
                        self.assertIn(marker, text)
                    self.assertRegex(text, r"table_sticky\.css'\) \}\}\?v=4")
                else:
                    self.assertNotIn("data-table-freeze", text)


if __name__ == "__main__":
    unittest.main()
