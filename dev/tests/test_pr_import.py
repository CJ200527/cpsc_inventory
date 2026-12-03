"""PR Excel import — offline contract tests (no DB, no server).

    python -m unittest discover -s dev/tests -v

Owner decision (2026-12-03): the Import keeps the manual form's shape — the
WHOLE file becomes ONE purchase request (each line keeps its own Source/Fund).
The parser's per-fund groups exist for the preview display only; the confirm
route flattens them into a single create_purchase_request(..., source="Imported")
call.

Pinned here:
  * the downloadable template (headers, five samples, whole-unit Qty format);
  * the parser: header detection, blank-row skip, per-row messages, quantity
    must be at least 1, Php/comma money cleaning, the price ceiling, the four
    schema-length guards, the 1,000-row cap, the per-fund duplicate scan and
    the "errors mean zero groups" zero-writes rule;
  * the routes: 400 on validation errors, 413 on the 5 MB cap, stamped
    previews with a 15-minute prune, and ONE create_purchase_request call;
  * both sheets' copy ("All rows become one Purchase Request"), the preview
    subtitle ("1 Purchase Request"), and pr_logic.js ?v=9 on both sheets.
"""

import io
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CRUD_DIR = ROOT / "CRUD_Operations" / "User_Authentication_and_Management"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(CRUD_DIR))

from openpyxl import Workbook, load_workbook

import crud_pr_import as imp

APP = ROOT / "App.py"
PR_JS = ROOT / "static" / "js" / "pr_logic.js"
ADMIN_PR = ROOT / "Templates" / "Admin Dashboards" / "admin_pr_management.html"
STAFF_PR = ROOT / "Templates" / "Staff Dashboards" / "staff_pr_management.html"


def read(path):
    return path.read_text(encoding="utf-8-sig")


def workbook_bytes(rows, header=None):
    """Build an in-memory .xlsx from a header + data rows."""
    wb = Workbook()
    ws = wb.active
    ws.append(list(header if header is not None else imp.TEMPLATE_HEADERS))
    for row in rows:
        ws.append(list(row))
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def parse(rows, header=None):
    return imp.parse_pr_workbook(workbook_bytes(rows, header))


GOOD = [
    ["Fund 05", "Book Paper (Long)", 19, "ream", 245.00, "Consumables", "N/A", "80gsm"],
    ["Fund 05", "EPSON ink - 003 (Black)", 5, "bot.", 650.00, "Consumables", "N/A", "Genuine"],
    ["Fund 05 ID", "SD Card 256 Gb", 1, "pcs", 1800.00, "Equipment", "N/A", "For camera"],
    ["Fund 06", "Sublimation Ink Cuyi (CMYK)", 5, "set", 1500.00, "Consumables", "N/A", "Lanyard printing"],
    ["Fund 06", "Teflon sheets for heat press 25x100cm", 2, "pcs", 400.00, "Tools", "25x100cm", "Heat press"],
]


class TemplateTests(unittest.TestCase):
    def test_the_downloaded_template_carries_the_parser_headers(self):
        wb = load_workbook(imp.build_pr_template_bytes(), read_only=True)
        ws = wb.active
        header = [c for c in next(ws.iter_rows(values_only=True))]
        self.assertEqual(header, imp.TEMPLATE_HEADERS)
        self.assertEqual(imp.TEMPLATE_HEADERS[0], "Source")
        self.assertEqual(imp.TEMPLATE_HEADERS[7], "Details")

    def test_the_template_samples_are_five_rows_and_parse_cleanly(self):
        groups, errors = imp.parse_pr_workbook(imp.build_pr_template_bytes())
        self.assertEqual(errors, [])
        self.assertEqual(sum(len(g["items"]) for g in groups), len(imp.TEMPLATE_SAMPLES))
        self.assertEqual(len(groups), 3)  # Fund 05, Fund 05 ID, Fund 06

    def test_the_template_qty_column_is_whole_units_and_price_is_money(self):
        wb = load_workbook(imp.build_pr_template_bytes())
        ws = wb.active
        self.assertEqual(ws.cell(row=2, column=3).number_format, "0")
        self.assertEqual(ws.cell(row=2, column=5).number_format, "#,##0.00")


class ParserTests(unittest.TestCase):
    def test_good_rows_become_fund_groups_with_subtotals(self):
        groups, errors = parse(GOOD)
        self.assertEqual(errors, [])
        self.assertEqual([g["fund"] for g in groups], ["Fund 05", "Fund 05 ID", "Fund 06"])
        fund06 = groups[2]
        self.assertEqual(fund06["total"], 5 * 1500.00 + 2 * 400.00)
        item = fund06["items"][0]
        self.assertEqual(item["fund_source"], "Fund 06")
        self.assertNotIn("_fund", item)

    def test_blank_rows_are_skipped(self):
        groups, errors = parse([GOOD[0], [None] * 8, GOOD[1]])
        self.assertEqual(errors, [])
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(groups[0]["items"]), 2)

    def test_a_missing_required_header_is_refused(self):
        header = [h for h in imp.TEMPLATE_HEADERS if h != "Category"]
        groups, errors = parse([GOOD[0][:5] + GOOD[0][6:]], header)
        self.assertEqual(groups, [])
        self.assertIn("header row not recognized", errors[0])
        self.assertIn("category", errors[0])

    def test_an_unreadable_file_is_refused(self):
        groups, errors = imp.parse_pr_workbook(io.BytesIO(b"not an excel file"))
        self.assertEqual(groups, [])
        self.assertIn("unreadable Excel file", errors[0])

    def test_quantity_zero_is_refused(self):
        groups, errors = parse([["Fund 05", "Bond Paper", 0, "ream", 250, "Consumables", "A4", ""]])
        self.assertEqual(groups, [])
        self.assertIn("bad Quantity (whole units, 1 or more).", errors[0])

    def test_quantity_fraction_is_refused(self):
        groups, errors = parse([["Fund 05", "Bond Paper", 2.5, "ream", 250, "Consumables", "A4", ""]])
        self.assertEqual(groups, [])
        self.assertIn("bad Quantity", errors[0])

    def test_quantity_negative_is_refused(self):
        groups, errors = parse([["Fund 05", "Bond Paper", -4, "ream", 250, "Consumables", "A4", ""]])
        self.assertEqual(groups, [])
        self.assertIn("bad Quantity", errors[0])

    def test_quantity_text_with_comma_is_accepted(self):
        groups, errors = parse([["Fund 05", "Bond Paper", "1,000", "ream", 250, "Consumables", "A4", ""]])
        self.assertEqual(errors, [])
        self.assertEqual(groups[0]["items"][0]["quantity"], 1000)

    def test_price_text_with_peso_prefix_is_cleaned(self):
        groups, errors = parse([["Fund 05", "Bond Paper", 2, "ream", "Php 1,200.50", "Consumables", "A4", ""]])
        self.assertEqual(errors, [])
        self.assertEqual(groups[0]["items"][0]["price"], 1200.50)

    def test_price_above_the_ceiling_is_refused(self):
        groups, errors = parse([["Fund 05", "Bond Paper", 1, "ream", 100000000, "Consumables", "A4", ""]])
        self.assertEqual(groups, [])
        self.assertIn("Price is too large", errors[0])

    def test_unknown_category_is_refused(self):
        groups, errors = parse([["Fund 05", "Bond Paper", 1, "ream", 250, "Furniture", "A4", ""]])
        self.assertEqual(groups, [])
        self.assertIn("Category must be Consumables, Tools, or Equipment.", errors[0])

    def test_missing_item_name_names_the_row(self):
        groups, errors = parse([["Fund 05", "", 1, "ream", 250, "Consumables", "A4", ""]])
        self.assertEqual(groups, [])
        self.assertEqual(errors[0], "Row 2: missing Item name.")

    def test_missing_fund_names_the_item(self):
        groups, errors = parse([["", "Bond Paper", 1, "ream", 250, "Consumables", "A4", ""]])
        self.assertEqual(groups, [])
        self.assertIn("missing Source/Fund", errors[0])
        self.assertIn("Bond Paper", errors[0])

    def test_a_duplicate_inside_one_fund_is_refused(self):
        row = ["Fund 05", "Bond Paper", 1, "ream", 250, "Consumables", "A4", ""]
        groups, errors = parse([row, list(row)])
        self.assertEqual(groups, [])
        self.assertTrue(any("Duplicate of an earlier row" in e for e in errors))

    def test_the_same_item_on_a_different_fund_is_allowed(self):
        groups, errors = parse([
            ["Fund 05", "Bond Paper", 1, "ream", 250, "Consumables", "A4", ""],
            ["Fund 06", "Bond Paper", 1, "ream", 250, "Consumables", "A4", ""],
        ])
        self.assertEqual(errors, [])
        self.assertEqual(len(groups), 2)

    def test_item_name_over_schema_width_is_refused(self):
        name = "X" * (imp.MAX_ITEM_NAME + 1)
        groups, errors = parse([["Fund 05", name, 1, "ream", 250, "Consumables", "A4", ""]])
        self.assertEqual(groups, [])
        self.assertIn("Item name is too long (max 100 characters).", errors[0])

    def test_fund_over_schema_width_is_refused(self):
        fund = "F" * (imp.MAX_FUND + 1)
        groups, errors = parse([[fund, "Bond Paper", 1, "ream", 250, "Consumables", "A4", ""]])
        self.assertEqual(groups, [])
        self.assertIn("Source/Fund is too long", errors[0])

    def test_unit_over_schema_width_is_refused(self):
        unit = "u" * (imp.MAX_UNIT + 1)
        groups, errors = parse([["Fund 05", "Bond Paper", 1, unit, 250, "Consumables", "A4", ""]])
        self.assertEqual(groups, [])
        self.assertIn("Unit is too long", errors[0])

    def test_size_over_schema_width_is_refused(self):
        size = "s" * (imp.MAX_SIZE + 1)
        groups, errors = parse([["Fund 05", "Bond Paper", 1, "ream", 250, "Consumables", size, ""]])
        self.assertEqual(groups, [])
        self.assertIn("Size is too long", errors[0])

    def test_defaults_unit_and_size_when_blank(self):
        groups, errors = parse([["Fund 05", "Bond Paper", 1, "", 250, "Consumables", "", ""]])
        self.assertEqual(errors, [])
        self.assertEqual(groups[0]["items"][0]["unit"], "pcs")
        self.assertEqual(groups[0]["items"][0]["size"], "N/A")

    def test_more_than_the_row_cap_is_refused(self):
        rows = [["Fund 05", "Item %d" % i, 1, "pcs", 1, "Consumables", "N/A", ""]
                for i in range(imp.MAX_ROWS + 1)]
        groups, errors = parse(rows)
        self.assertEqual(groups, [])
        self.assertIn("too many rows", errors[0])
        self.assertIn(str(imp.MAX_ROWS), errors[0])

    def test_any_error_means_zero_groups(self):
        groups, errors = parse([GOOD[0], ["Fund 05", "Bad", 0, "pcs", 1, "Tools", "N/A", ""]])
        self.assertEqual(groups, [])
        self.assertTrue(errors)

    def test_the_module_docstring_describes_one_pr(self):
        text = read(CRUD_DIR / "crud_pr_import.py")
        self.assertIn("ONE purchase request", text)
        self.assertNotIn("One PR is created per fund Source", text)


class RouteContractTests(unittest.TestCase):
    def setUp(self):
        self.app_src = read(APP)

    def test_validation_errors_answer_400(self):
        self.assertIn('return jsonify({"ok": False, "errors": errors[:12]}), 400', self.app_src)

    def test_oversize_upload_answers_413(self):
        self.assertIn('["File too large (5 MB limit)."]}), 413', self.app_src)

    def test_previews_are_stamped_and_pruned(self):
        self.assertIn('"created_at": time.time()', self.app_src)
        self.assertIn("_PR_IMPORT_PREVIEW_TTL = 15 * 60", self.app_src)
        self.assertEqual(self.app_src.count("_prune_import_previews()"), 2)  # upload + confirm

    def test_confirm_flattens_every_group_into_one_pr(self):
        self.assertIn('all_items.extend(group.get("items", []))', self.app_src)
        self.assertEqual(self.app_src.count('source="Imported"'), 1)
        self.assertIn('ok, result = create_purchase_request(', self.app_src)


class SheetCopyTests(unittest.TestCase):
    def test_both_sheets_say_the_file_becomes_one_purchase_request(self):
        for path in (ADMIN_PR, STAFF_PR):
            text = read(path)
            self.assertIn("All rows become one Purchase Request", text)
            self.assertNotIn("one PR per Source", text)
            self.assertNotIn("split by Source", text)

    def test_both_sheets_load_pr_logic_v9(self):
        for path in (ADMIN_PR, STAFF_PR):
            self.assertIn("pr_logic.js') }}?v=9", read(path))

    def test_both_sheets_keep_crlf(self):
        for path in (ADMIN_PR, STAFF_PR):
            data = path.read_bytes()
            self.assertEqual(data.count(b"\r\n"), data.count(b"\n"), path.name)

    def test_the_preview_speaks_of_one_request_and_fund_subtotals(self):
        text = read(PR_JS)
        self.assertIn("1 Purchase Request", text)
        self.assertIn("fund group", text)
        self.assertIn("Fund subtotal", text)
        self.assertIn("Grand total (one PR)", text)
        self.assertNotIn("will be created", text)


if __name__ == "__main__":
    unittest.main()
