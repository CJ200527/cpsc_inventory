"""CSV export of the six report registers (stdlib unittest, no database).

    python -m unittest discover -s tests -v

The exporter is driven by `report_specs.REPORT_SPECS`, the same registry the
screen and print sheet use. These tests lock its formatting rules (plain
numbers, ISO dates, no display markup), the Excel BOM and the
formula-injection guard, and the button that reaches it on both shells.
"""

import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core import report_csv, report_specs


class CsvFormatTests(unittest.TestCase):
    def test_money_is_plain_and_summable(self):
        self.assertEqual(report_csv._format(Decimal("146940.00"), "money"), "146940.00")
        self.assertEqual(report_csv._format(None, "money"), "0.00")
        self.assertEqual(report_csv._format(-5, "money"), "-5.00")

    def test_int_and_signed_quantity_stay_numeric(self):
        self.assertEqual(report_csv._format(None, "int"), "0")
        self.assertEqual(report_csv._format(7, "int"), "7")
        self.assertEqual(report_csv._format(7, "qty_signed"), "7")
        self.assertEqual(report_csv._format(-7, "qty_signed"), "-7")
        self.assertEqual(report_csv._format(0, "qty_signed"), "0")

    def test_dates_are_iso(self):
        from datetime import date, datetime
        self.assertEqual(report_csv._format(date(2026, 11, 3), "date"), "2026-11-03")
        self.assertEqual(report_csv._format(datetime(2026, 11, 3, 14, 5, 9), "datetime"),
                         "2026-11-03 14:05:09")
        self.assertEqual(report_csv._format("2026-11-03", "date"), "2026-11-03")

    def test_partial_and_status_follow_the_screen(self):
        self.assertEqual(report_csv._format(1, "partial"), "Partial")
        self.assertEqual(report_csv._format(0, "partial"), "Complete")
        self.assertEqual(report_csv._format(None, "status"), "Pending")
        self.assertEqual(report_csv._format("Approved", "status"), "Approved")

    def test_formula_injection_is_neutralised_in_text(self):
        for dangerous in ("=SUM(A1:A9)", "+cmd", "-cmd", "@SUM", "\t=1"):
            with self.subTest(value=dangerous):
                self.assertEqual(report_csv._format(dangerous, "text"),
                                 "'" + dangerous)
        self.assertEqual(report_csv._format("  =1+1", "text"), "'  =1+1")
        self.assertEqual(report_csv._format("ordinary", "text"), "ordinary")

    def test_negative_numbers_are_not_treated_as_formulas(self):
        self.assertEqual(report_csv._format(-12, "int"), "-12")
        self.assertNotIn("'", report_csv._format(-12, "int"))


class CsvDocumentTests(unittest.TestCase):
    SPEC = report_specs.REPORT_SPECS["pr"]

    def test_header_follows_the_spec_column_order(self):
        text = report_csv.build_csv(self.SPEC, [])
        self.assertEqual(text, "PR No.,Date Requested,Requested By,Fund Source,"
                               "Amount,Director,Procurement\r\n")

    def test_rows_and_totals(self):
        rows = [{"pr_number": "PR-2026-01-01-001", "date_requested": None,
                 "requester": "Ana", "fund_source": "Fund 01",
                 "total_price": Decimal("150.50"), "status": "Approved",
                 "po_status": "Pending"}]
        totals = [{"key": "total_price", "label": "TOTAL AMOUNT",
                   "fmt": "money", "value": Decimal("150.50")}]
        text = report_csv.build_csv(self.SPEC, rows, totals)
        lines = text.split("\r\n")
        self.assertEqual(lines[1],
                         "PR-2026-01-01-001,,Ana,Fund 01,150.50,Approved,Pending")
        self.assertEqual(lines[2], "TOTAL,,,,150.50,,")

    def test_only_crlf_line_endings(self):
        text = report_csv.build_csv(self.SPEC, [])
        self.assertEqual(text.count("\n"), text.count("\r\n"))

    def test_every_spec_builds(self):
        for kind, spec in report_specs.REPORT_SPECS.items():
            with self.subTest(kind=kind):
                text = report_csv.build_csv(spec, [], spec.get("totals"))
                self.assertTrue(text.startswith(spec["columns"][0]["label"]))


class CsvRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import inspect
        import App
        cls.App = App
        cls.bind = App.app.url_map.bind("localhost")
        cls.src = inspect.getsource(App.reports_register_export)
        cls.context_src = inspect.getsource(App._report_context)

    def test_route_is_its_own_rule(self):
        self.assertEqual(self.bind.match("/reports/pr/export"),
                         ("reports_register_export", {"kind": "pr"}))

    def test_handler_uses_the_shared_context_without_paging(self):
        self.assertIn("_report_context(kind, paginate_rows=False)", self.src)
        self.assertIn("report_csv.build_csv", self.src)
        self.assertIn("period", self.src)

    def test_handler_marks_the_file_for_excel(self):
        self.assertIn('"\\ufeff"', self.src)
        self.assertIn("text/csv", self.src)
        self.assertIn("Content-Disposition", self.src)
        self.assertIn("attachment; filename=", self.src)

    def test_export_is_audited(self):
        self.assertIn('"reports.export.csv"', self.src)
        self.assertIn("record_event", self.src)

    def test_context_exposes_the_export_url(self):
        self.assertIn("reports_register_export", self.context_src)

    def test_refused_custom_range_redirects_instead_of_downloading(self):
        self.assertIn('context["period"].get("error")', self.src)
        self.assertIn("return redirect(context[\"back_url\"])", self.src)


class CsvTemplateTests(unittest.TestCase):
    PAGES = ("Templates/Admin Dashboards/admin_reports_register.html",
             "Templates/Staff Dashboards/staff_reports_register.html")

    def test_both_registers_carry_one_export_button(self):
        for rel in self.PAGES:
            with self.subTest(template=rel):
                text = (ROOT / rel).read_text(encoding="utf-8")
                self.assertEqual(text.count('href="{{ export_url }}"'), 1)
                self.assertIn("Export CSV", text)
                self.assertIn("#i-download", text)
                self.assertGreater(text.index("export_url"),
                                   text.index("filter-controls"))
                self.assertLess(text.index("export_url"), text.index("print_url"))

    def test_download_glyph_exists(self):
        sprite = (ROOT / "static/js/action-icons.js").read_text(encoding="utf-8")
        self.assertIn("'i-download'", sprite)


if __name__ == "__main__":
    unittest.main()
