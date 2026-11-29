"""Inventory Ledger stock-movement modal (stdlib unittest, no database).

    python -m unittest discover -s tests -v

The modal is deliberately a SEPARATE surface from `/reports/stock-movement`:
the ledger shows its unfiltered history in place, the report applies a period
and prints. These tests lock the separation (own endpoint, own partial) and
the chrome contract (body-level overlay, pinned table header).
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


class InventoryMovementRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import App  # noqa: WPS433 (imports the Flask app, no DB access)
        cls.App = App
        cls.bind = App.app.url_map.bind("localhost")

    def test_endpoint_is_its_own_rule(self):
        self.assertEqual(self.bind.match("/inventory/stock-movements"),
                         ("inventory_stock_movements", {}))

    def test_anonymous_gets_a_json_401_not_a_redirect(self):
        """A fetch cannot surface an HTML redirect, so the session guard answers
        401 in JSON — otherwise the modal would silently show "Loading…"."""
        res = self.App.app.test_client().get("/inventory/stock-movements")
        self.assertEqual(res.status_code, 401)
        self.assertTrue(res.is_json)
        payload = res.get_json()
        self.assertFalse(payload["ok"])
        self.assertTrue(payload["error"])

    def test_handler_reads_the_ledger_and_not_the_report_context(self):
        import inspect
        src = inspect.getsource(self.App.inventory_stock_movements)
        self.assertIn("get_stock_movement_rows", src)
        self.assertIn("_inventory_stock_movements_body.html", src)
        self.assertNotIn("_report_context", src)
        self.assertNotIn("reports_register", src)


class InventoryMovementTemplateTests(unittest.TestCase):
    PAGES = ("Templates/Admin Dashboards/admin_inventory_dashboard.html",
             "Templates/Staff Dashboards/staff_inventory_dashboard.html")

    def test_toolbar_carries_the_history_button(self):
        for rel in self.PAGES:
            with self.subTest(template=rel):
                text = (ROOT / rel).read_text(encoding="utf-8")
                self.assertGreater(text.index("data-stock-movements-open"),
                                   text.index('class="filter-controls"'))
                self.assertIn('class="btn-action btn-history"', text)
                self.assertIn("#i-ledger", text)
                self.assertIn("stock_movements_modal.css", text)
                self.assertIn("stock_movements_modal.js", text)

    def test_modal_is_body_level_and_points_at_its_own_fragment(self):
        for rel in self.PAGES:
            with self.subTest(template=rel):
                text = (ROOT / rel).read_text(encoding="utf-8")
                self.assertGreater(text.index('id="stock-movements-modal"'),
                                   text.index('class="main-wrapper"'))
                self.assertIn('data-fragment-url="{{ url_for(\'inventory_stock_movements\') }}"',
                              text)
                self.assertIn('id="stock-movements-body"', text)
                self.assertIn('id="sm-modal-count"', text)
                self.assertIn("data-sm-close", text)

    def test_ledger_does_not_link_to_the_reports_register(self):
        """Same data, different surface: the ledger's button must never become
        a link to `/reports/stock-movement`."""
        for rel in self.PAGES:
            with self.subTest(template=rel):
                text = (ROOT / rel).read_text(encoding="utf-8")
                self.assertNotIn("/reports/stock-movement", text)
                self.assertNotIn("reports_register", text)


class InventoryMovementAssetTests(unittest.TestCase):
    def test_partial_is_crlf_and_lists_the_ledger_columns(self):
        data = (ROOT / "Templates/_inventory_stock_movements_body.html").read_bytes()
        self.assertEqual(data.count(b"\r\n"), data.count(b"\n"))
        text = data.decode("utf-8")
        for label in ("Date &amp; Time", "Source", "Document No.", "Reference",
                      "Item", ">In<", ">Out<", "Balance", "Recorded By"):
            with self.subTest(column=label):
                self.assertIn(label, text)
        self.assertIn("<tfoot", text)
        self.assertIn("No stock movements yet", text)

    def test_glyph_and_chrome_exist(self):
        sprite = (ROOT / "static/js/action-icons.js").read_text(encoding="utf-8")
        self.assertIn("'i-ledger'", sprite)

        css = (ROOT / "static/css/stock_movements_modal.css").read_text(encoding="utf-8")
        self.assertIn("z-index: 9999", css)
        self.assertIn(".sm-table thead th", css)
        self.assertIn("position: sticky", css)
        self.assertIn("overflow: auto", css)

    def test_script_refetches_and_handles_every_close(self):
        js = (ROOT / "static/js/stock_movements_modal.js").read_text(encoding="utf-8")
        self.assertIn("data-fragment-url", js)
        self.assertIn("Escape", js)
        self.assertIn("e.target === modal", js)
        self.assertIn("data-sm-close", js)
        self.assertIn("401", js)


if __name__ == "__main__":
    unittest.main()
