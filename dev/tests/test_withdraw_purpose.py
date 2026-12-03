"""Per-line RIS purpose — offline contract tests (no DB).

    python -m unittest discover -s tests -v

Owner requirement (2026-11-14): one Requisition and Issue Slip may take
different items for different reasons, so the purpose belongs on the ITEM,
not once on the slip header. The header input is gone from both Withdraw
sheets; every line carries its own required purpose.

Pinned here:
  * `_resolve_line_purposes()` (pure function): per-line wins, header is only
    a legacy fallback, the header is rewritten as the distinct join, blank
    lines are refused by name;
  * the data layer writes the line purpose and falls back cleanly on a
    database that has not run the migration yet;
  * both routes read `purpose[]` and refuse a blank line;
  * both sheets, both JS files, the print slip, the suggestion feed and the
    idempotent migration.

The live chain is proved over HTTP; these tests pin the contract in source.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CRUD_DIR = ROOT / "CRUD_Operations" / "User_Authentication_and_Management"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(CRUD_DIR))

from crud_withdrawal import _resolve_line_purposes

CRUD_WITHDRAWAL = CRUD_DIR / "crud_withdrawal.py"
CRUD_PRODUCTS = CRUD_DIR / "crud_products.py"
APP = ROOT / "App.py"
ADMIN_SHEET = ROOT / "Templates" / "Admin Dashboards" / "admin_withdraw_dashboard.html"
STAFF_SHEET = ROOT / "Templates" / "Staff Dashboards" / "staff_withdraw_dashboard.html"
PRINT_SHEET = ROOT / "Templates" / "withdraw_print.html"
ADMIN_JS = ROOT / "static" / "js" / "admin_withdraw_logic.js"
STAFF_JS = ROOT / "static" / "js" / "staff_withdraw_logic.js"
ADMIN_CSS = ROOT / "static" / "css" / "admin_withdraw.css"
STAFF_CSS = ROOT / "static" / "css" / "staff_withdraw.css"
MIGRATION = ROOT / "dev" / "maintenance" / "ADD_WITHDRAW_ITEM_PURPOSE.py"
DB_TABLES = ROOT / "dev" / "maintenance" / "Database_Tables.py"
SHEETS = (ADMIN_SHEET, STAFF_SHEET)
SCRIPTS = (ADMIN_JS, STAFF_JS)


def read(path):
    return path.read_text(encoding="utf-8-sig")


def raw(path):
    return path.read_bytes()


def section(text, start, end):
    begin = text.index(start)
    return text[begin:text.index(end, begin + 1)]


class ResolveLinePurposeTests(unittest.TestCase):
    """The resolver is pure, so these are real behaviour tests."""

    def test_a_line_keeps_its_own_purpose(self):
        resolved, header, error = _resolve_line_purposes(
            [{"product_id": 1, "product_name": "Bolt", "purpose": "Repair"}], "")
        self.assertIsNone(error)
        self.assertEqual(resolved[0][1], "Repair")
        self.assertEqual(header, "Repair")

    def test_legacy_header_is_applied_to_every_line(self):
        resolved, header, error = _resolve_line_purposes(
            [{"product_id": 1, "product_name": "Bolt"},
             {"product_id": 2, "product_name": "Nut"}], "Office use")
        self.assertIsNone(error)
        self.assertEqual([p for _, p in resolved], ["Office use", "Office use"])
        self.assertEqual(header, "Office use")

    def test_mixed_purposes_are_joined_into_the_header_once_each(self):
        resolved, header, error = _resolve_line_purposes(
            [{"product_id": 1, "purpose": "Repair"},
             {"product_id": 2, "purpose": "Repair"},
             {"product_id": 3, "purpose": "Replacement"}], "")
        self.assertIsNone(error)
        self.assertEqual(header, "Repair | Replacement")

    def test_a_blank_line_is_refused_by_name(self):
        resolved, header, error = _resolve_line_purposes(
            [{"product_id": 7, "product_name": "Bolt"}], "")
        self.assertEqual(resolved, [])
        self.assertEqual(header, "")
        self.assertIn("Purpose is required for every item line", error)
        self.assertIn("'Bolt'", error)


class WithdrawDataLayerTests(unittest.TestCase):
    def setUp(self):
        self.text = read(CRUD_WITHDRAWAL)

    def test_purpose_column_is_probed_before_it_is_written(self):
        self.assertIn("def _withdraw_items_has_purpose(cur):", self.text)
        self.assertIn("COLUMN_NAME = 'purpose'", self.text)
        self.assertIn("use_purpose = _withdraw_items_has_purpose(cur)", self.text)

    def test_create_resolves_the_lines_and_writes_the_join_to_the_header(self):
        body = section(self.text, "def create_withdrawal(", "def get_all_withdrawals(")
        self.assertIn("resolved, header_purpose, purpose_err = _resolve_line_purposes(items_list, purpose)", body)
        self.assertIn("INSERT INTO `withdraw` (ris_number, user_id, department, purpose, status, received_by, date_requested)", body)
        self.assertIn("(ris_number, user_id, department, header_purpose, received_by or \"\", date_requested)", body)

    def test_create_has_all_four_insert_shapes(self):
        body = section(self.text, "def create_withdrawal(", "def get_all_withdrawals(")
        self.assertIn("if use_details and use_purpose:", body)
        self.assertIn("elif use_details:", body)
        self.assertIn("elif use_purpose:", body)
        self.assertIn("line_purpose))", body)

    def test_update_re_resolves_from_the_header_as_a_fallback(self):
        body = section(self.text, "def update_withdrawal(", "def ")
        self.assertIn("items_list, purpose or header.get('purpose') or \"\"", body)
        self.assertIn("UPDATE `withdraw` SET department=%s, purpose=%s, received_by=%s, date_requested=%s", body)
        self.assertIn("DELETE FROM `withdraw_items` WHERE withdraw_id=%s", body)

    def test_details_returns_every_line_column_including_purpose(self):
        body = section(self.text, "def get_withdrawal_details(", "def ")
        self.assertIn("SELECT wi.*", body)


class WithdrawRouteTests(unittest.TestCase):
    def setUp(self):
        self.text = read(APP)

    def test_create_reads_one_purpose_per_row(self):
        body = section(self.text, "def create_withdrawal_action(", "def update_withdraw_action(")
        self.assertIn('purposes=request.form.getlist("purpose[]")', body)
        self.assertIn('{"product_id":pid,"quantity":qty,"purpose":line_purpose}', body)
        self.assertIn('flash(f"Purpose required for item row {i+1}.", "error")', body)

    def test_update_reads_one_purpose_per_row(self):
        body = section(self.text, "def update_withdraw_action(", "def ")
        self.assertIn('purposes = request.form.getlist("purpose[]")', body)
        self.assertIn('{"product_id": int(pid), "quantity": int(qty), "purpose": line_purpose}', body)
        self.assertIn('flash(f"Purpose required for item row {i+1}.", "error")', body)

    def test_the_header_field_is_only_a_legacy_fallback(self):
        self.assertIn('header_purpose=request.form.get("purpose","").strip()', self.text)


class WithdrawSheetTests(unittest.TestCase):
    def test_the_header_purpose_input_is_gone_from_both_sheets(self):
        for path in SHEETS:
            text = read(path)
            self.assertNotIn('name="purpose"', text, path.name)
            self.assertNotIn("withdraw-purpose", text, path.name)

    def test_both_sheets_point_at_the_per_line_column(self):
        for path in SHEETS:
            text = read(path)
            self.assertEqual(
                text.count("Purpose of request is typed on each item line in Section 2."),
                2, path.name)

    def test_create_theads_are_eight_columns_with_a_purpose_column(self):
        for path in SHEETS:
            text = read(path)
            self.assertIn("<th>Item Name *</th><th>Specification</th><th>Unit</th>"
                          "<th>Category</th><th>Available</th><th>Requested Qty *</th>"
                          "<th>Purpose *</th><th>Action</th>", text, path.name)

    def test_edit_theads_are_six_columns_with_a_purpose_column(self):
        for path in SHEETS:
            text = read(path)
            self.assertIn("<th>Item Name</th><th>Specification</th><th>Unit</th>"
                          "<th>Available</th><th>Requested Qty *</th>"
                          "<th>Purpose *</th>", text, path.name)

    def test_the_sheets_are_cache_busted(self):
        for path in SHEETS:
            self.assertIn("_withdraw.css') }}?v=2", read(path), path.name)
            self.assertIn("withdraw_logic.js') }}?v=3", read(path), path.name)

    def test_the_sheets_stay_crlf(self):
        for path in SHEETS:
            buf = raw(path)
            self.assertEqual(buf.count(b"\r\n"), buf.count(b"\n"), path.name)

    def test_the_hint_is_styled_for_both_themes(self):
        for path in (ADMIN_CSS, STAFF_CSS):
            text = read(path)
            self.assertIn(".purpose-hint {", text, path.name)
            self.assertIn("var(--dk-muted, #667788)", text, path.name)


class WithdrawScriptTests(unittest.TestCase):
    def test_a_new_row_carries_its_own_required_purpose_input(self):
        for path in SCRIPTS:
            text = read(path)
            self.assertIn('name="purpose[]"', text, path.name)
            self.assertIn('list="purpose-options"', text, path.name)
            self.assertIn("required", text, path.name)

    def test_the_edit_form_prefills_each_line(self):
        for path in SCRIPTS:
            text = read(path)
            self.assertIn('value="${escHtml(i.purpose||\'\')}"', text, path.name)

    def test_both_form_validators_refuse_a_blank_line(self):
        for path in SCRIPTS:
            text = read(path)
            self.assertIn("Purpose is required for every item line.", text, path.name)
            self.assertIn('input[name="purpose[]"]', text, path.name)

    def test_the_view_modal_shows_the_purpose_per_line(self):
        for path in SCRIPTS:
            text = read(path)
            self.assertIn("<th>Purpose</th>", text, path.name)
            self.assertIn("${i.purpose||'—'}", text, path.name)

    def test_the_dead_header_control_is_not_looked_up(self):
        for path in SCRIPTS:
            text = read(path)
            self.assertNotIn("edit-withdraw-purpose", text, path.name)
            self.assertNotIn("setVal('withdraw-purpose'", text, path.name)

    def test_the_edit_rows_span_six_columns(self):
        for path in SCRIPTS:
            text = read(path)
            self.assertNotIn('colspan="5"', text, path.name)
            self.assertIn('colspan="6"', text, path.name)


class WithdrawPrintTests(unittest.TestCase):
    def test_the_route_forwards_the_line_purpose(self):
        self.assertIn('"purpose": it.get("purpose") or "",', read(APP))

    def test_the_slip_prints_a_purpose_sub_line(self):
        text = read(PRINT_SHEET)
        self.assertIn(".line-purpose { font-style: italic;", text)
        self.assertIn('{% if it.purpose %}<div class="line-purpose">Purpose: {{ it.purpose }}</div>{% endif %}', text)

    def test_the_official_column_grid_is_unchanged(self):
        """Purpose is a sub-line, never a seventh column on CPSC-SUP-F015."""
        text = read(PRINT_SHEET)
        body = section(text, "<thead>", "</thead>")
        first_row = body[body.index("<tr>"):body.index("</tr>")]
        self.assertEqual(first_row.count("<th"), 6, first_row)
        self.assertIn('colspan="6"', body)
        self.assertNotIn("<th>Purpose</th>", body)


class PurposeSuggestionTests(unittest.TestCase):
    def test_the_datalist_feed_reads_the_per_line_vocabulary(self):
        text = read(CRUD_PRODUCTS)
        body = section(text, "def _withdraw_item_purposes(", "def ")
        self.assertIn("FROM `withdraw_items`", body)
        self.assertIn('return get_distinct_values("withdraw", "purpose")', body)

    def test_the_reason_box_and_the_purpose_box_share_one_list(self):
        text = read(CRUD_PRODUCTS)
        purposes = section(text, "def get_distinct_purposes(", "def ")
        reasons = section(text, "def get_distinct_reasons(", "def ")
        self.assertIn("_withdraw_item_purposes()", purposes)
        self.assertIn('get_distinct_values("return", "reason")', purposes)
        self.assertIn("_withdraw_item_purposes()", reasons)
        self.assertIn('get_distinct_values("return", "reason")', reasons)


class PurposeMigrationTests(unittest.TestCase):
    def setUp(self):
        self.text = read(MIGRATION)

    def test_the_column_is_nullable_for_existing_history(self):
        self.assertIn("ADD COLUMN {COLUMN} VARCHAR(255) DEFAULT NULL AFTER total_price", self.text)

    def test_it_backfills_from_the_slip_header(self):
        self.assertIn("UPDATE withdraw_items wi", self.text)
        self.assertIn("JOIN `withdraw` w ON w.withdraw_id = wi.withdraw_id", self.text)
        self.assertIn("SET wi.purpose = w.purpose", self.text)
        self.assertIn("WHERE (wi.purpose IS NULL OR wi.purpose = '')", self.text)

    def test_it_only_alters_when_the_column_is_missing(self):
        self.assertIn("if not _has_column(cursor, \"withdraw_items\", COLUMN):", self.text)
        self.assertIn("state = \"already present\"", self.text)

    def test_a_fresh_install_gets_the_same_shape(self):
        ddl = read(DB_TABLES)
        self.assertIn("from ADD_WITHDRAW_ITEM_PURPOSE import ensure_withdraw_item_purpose", ddl)
        self.assertIn("purpose VARCHAR(255) DEFAULT NULL,", ddl)
        self.assertIn("ensure_withdraw_item_purpose(cursor)", ddl)


if __name__ == "__main__":
    unittest.main()
