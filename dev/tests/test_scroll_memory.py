"""Scroll-position memory after refresh / filter (owner request 2026-12-08).

The app scrolls .main-wrapper (overflow-y: auto), never window, so the old
cpscScrollY + window.scrollTo pair restored nothing (window.scrollY is always
0 here). ui_helpers.js now remembers the scrollTop per path in sessionStorage
and restores it when a page arrives from a browser reload, a filter/search GET
submit or the Refresh button. Sidebar navigation still opens at the top.
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HELPERS = ROOT / "static" / "js" / "ui_helpers.js"
TEMPLATES = ROOT / "Templates"


class HelperTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = HELPERS.read_text(encoding="utf-8")

    def test_the_scroll_host_is_main_wrapper(self):
        src = self.js
        self.assertIn("function cpscScrollHost()", src)
        self.assertIn("querySelector('.main-wrapper')", src)
        self.assertIn("document.scrollingElement", src)

    def test_the_position_is_remembered_per_path(self):
        src = self.js
        self.assertIn("'cpsc.pageScroll:' + location.pathname", src)
        self.assertIn("function cpscSaveScroll()", src)
        self.assertIn("sessionStorage.setItem(cpscScrollKey()", src)
        self.assertIn("addEventListener('pagehide', cpscSaveScroll)", src)
        self.assertIn("addEventListener('beforeunload', cpscSaveScroll)", src)

    def test_filter_submit_and_refresh_plant_the_restore_flag(self):
        src = self.js
        self.assertIn("function cpscMarkScrollRestore()", src)
        self.assertIn("'cpscScrollRestore'", src)
        block = src[src.index("document.addEventListener('submit'"):]
        block = block[:block.index("/* ---- header suggestion memory")]
        self.assertEqual(block.count("cpscMarkScrollRestore();"), 2)

    def test_every_refresh_spelling_is_intercepted(self):
        # Module pages use title="Refresh"; the Audit Log uses
        # title="Refresh List". A prefix match covers the whole family.
        self.assertIn('a[title^="Refresh"]', self.js)
        self.assertNotIn('a[title="Refresh"]', self.js)
        audit = (TEMPLATES / "Admin Dashboards" / "admin_audit_log.html").read_text(encoding="utf-8")
        self.assertIn('title="Refresh List"', audit)

    def test_a_browser_reload_restores_too(self):
        src = self.js
        self.assertIn("getEntriesByType('navigation')", src)
        self.assertIn("=== 'reload'", src)

    def test_restore_is_instant_and_never_fights_the_reader(self):
        src = self.js
        self.assertIn("cpscScrollHost().scrollTop = wantY", src)
        self.assertNotIn("scrollTo({ top:", src)
        self.assertNotIn("var cpscScrollY", src)
        self.assertNotIn("window.scrollTo(", src)
        self.assertIn("addEventListener('wheel'", src)
        self.assertIn("addEventListener('touchmove'", src)
        self.assertIn("addEventListener('keydown'", src)

    def test_the_search_box_still_refocuses_without_scrolling(self):
        src = self.js
        self.assertIn('.search-input-box input[type="text"]', src)
        self.assertIn("preventScroll: true", src)


class WiringTests(unittest.TestCase):
    def test_every_sheet_loads_v6_and_none_loads_v5(self):
        found = 0
        for path in TEMPLATES.rglob("*.html"):
            doc = path.read_text(encoding="utf-8")
            if "ui_helpers.js" not in doc:
                continue
            with self.subTest(template=path.name):
                self.assertIn("js/ui_helpers.js') }}?v=6", doc)
                self.assertNotIn("js/ui_helpers.js') }}?v=5", doc)
            found += 1
        self.assertEqual(found, 28)


if __name__ == "__main__":
    unittest.main()
