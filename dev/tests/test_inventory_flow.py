"""Inventory flow columns + flow filter — offline contract tests (no DB).

    python -m unittest discover -s tests -v

Pins the instructor requirements landed 2026-11-14 (Return rules reworked
2026-12-08):
  * the Inventory Ledger shows Delivered / Withdrawn / Returned per product,
    read from the SIGNED stock_movements ledger (never a stored column), in
    ONE grouped query that stays opt-in so the dashboard snapshots are
    unchanged;
  * all three numbers filter the product list on both roles (`flow=`), with
    the legacy `returned=1` spelling still honoured;
  * Returned counts APPROVED return DOCUMENTS, and an Unserviceable
    (broken) equipment return WRITES OFF stock when the Admin approves.

The live chain is proved by maintenance/VERIFY_Inventory_Movements.py and the
browser walk; these tests pin the contract in source.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

CRUD_INVENTORY = ROOT / "CRUD_Operations" / "User_Authentication_and_Management" / "crud_inventory.py"
CRUD_RETURNS = ROOT / "CRUD_Operations" / "User_Authentication_and_Management" / "crud_returns.py"
APP = ROOT / "App.py"
ADMIN_SHEET = ROOT / "Templates" / "Admin Dashboards" / "admin_inventory_dashboard.html"
STAFF_SHEET = ROOT / "Templates" / "Staff Dashboards" / "staff_inventory_dashboard.html"
PRINT_SHEET = ROOT / "Templates" / "inventory_print.html"
ADMIN_CSS = ROOT / "static" / "css" / "admin_inventory.css"
STAFF_CSS = ROOT / "static" / "css" / "staff_inventory.css"
SHEETS = (ADMIN_SHEET, STAFF_SHEET)


def read(path):
    return path.read_text(encoding="utf-8-sig")


def raw(path):
    return path.read_bytes()


def section(text, start, end):
    """Slice one function/block out of a source file (anchor -> next anchor)."""
    begin = text.index(start)
    return text[begin:text.index(end, begin + 1)]


class InventoryFlowQueryTests(unittest.TestCase):
    """The three columns are aggregates over the ledger, not product columns."""

    def setUp(self):
        self.text = read(CRUD_INVENTORY)

    def test_delivered_counts_positive_iar_rows_only(self):
        self.assertIn("sm.reference_type = 'IAR' AND sm.quantity_change > 0", self.text)

    def test_withdrawn_counts_negative_withdrawal_rows_and_flips_the_sign(self):
        self.assertIn("sm.reference_type = 'Withdrawal' AND sm.quantity_change < 0", self.text)
        self.assertIn("-sm.quantity_change ELSE 0 END) AS withdrawn", self.text)

    def test_returned_counts_approved_documents_and_exposes_the_broken_slice(self):
        # Document-based since 2026-12-08: a broken-equipment return writes
        # stock off with a negative movement, so a ledger sum would net the
        # column toward zero.
        self.assertIn("SUM(ri.returned_quantity) AS returned", self.text)
        self.assertIn("ri.condition_status = 'Unserviceable'", self.text)
        self.assertIn("WHERE r.status = 'Approved'", self.text)
        self.assertIn("AS returned_unserv", self.text)

    def test_one_grouped_read_not_one_query_per_product(self):
        body = section(self.text, "def get_inventory_items(", "def get_inventory_categories(")
        self.assertEqual(body.count("FROM stock_movements sm"), 1)
        self.assertIn("GROUP BY sm.product_id", body)

    def test_flow_reads_are_opt_in_and_the_legacy_flag_still_works(self):
        self.assertIn('flow_filter = (flow_filter or "all").strip().lower()', self.text)
        self.assertIn('if returned_only and flow_filter == "all":', self.text)
        self.assertIn('include_flow = bool(include_flow or flow_filter != "all" or received_only)',
                      self.text)
        self.assertIn("include_flow=False", self.text)
        self.assertIn("returned_only=False", self.text)
        self.assertIn('flow_filter="all"', self.text)
        self.assertIn("received_only=False", self.text)

    def test_unknown_flow_words_degrade_to_every_row(self):
        self.assertIn('if flow_filter not in ("delivered", "withdrawn", "returned"):', self.text)
        self.assertIn('flow_filter = "all"', self.text)

    def test_the_four_aggregates_land_on_every_row(self):
        for key in ("total_delivered", "total_withdrawn",
                    "total_returned", "returned_unserviceable"):
            self.assertIn(f"r['{key}']", self.text)

    def test_the_active_flow_drops_rows_without_that_history(self):
        body = section(self.text,
                       "if flow_filter != \"all\" and r['total_%s' % flow_filter] <= 0:",
                       "merged.append(r)")
        self.assertIn("continue", body)

    def test_the_flow_filter_runs_after_the_aggregates_exist(self):
        self.assertLess(self.text.index("r['total_delivered'] = int("),
                        self.text.index("r['total_%s' % flow_filter] <= 0"))


class InventoryRouteTests(unittest.TestCase):
    """Both inventory routes parse `flow`; the print route honours it too."""

    def setUp(self):
        self.text = read(APP)

    def test_context_always_includes_the_flow_and_forwards_the_filter(self):
        body = section(self.text, "def _inventory_context(", "@app.route(\"/admin/inventory\")")
        self.assertIn("include_flow=True", body)
        self.assertIn('flow_filter=flow_filter or "all"', body)

    def test_both_list_routes_share_the_flow_resolver(self):
        self.assertEqual(
            self.text.count('_inventory_flow(request.args.get("flow"), request.args.get("returned", ""))'),
            3)  # admin list, staff list, print

    def test_the_resolver_is_an_allowlist_with_a_legacy_spelling(self):
        body = section(self.text, "def _inventory_flow(", "def _inventory_context(")
        self.assertIn("_INVENTORY_FLOWS", body)
        self.assertIn('in ("1", "true", "yes")', body)
        self.assertIn('return "returned"', body)
        self.assertIn('return ""', body)

    def test_the_flow_labels_name_what_each_filter_keeps(self):
        for key, label in (("delivered", "Delivered items only"),
                           ("withdrawn", "Withdrawn items only"),
                           ("returned", "Returned items only")):
            self.assertIn(f'"{key}": "{label}"', self.text)

    def test_the_chip_count_includes_the_flow_scope_on_both_roles(self):
        self.assertEqual(
            self.text.count('+ (1 if flow_filter else 0)'),
            2)

    def test_print_route_feeds_the_filter_and_names_it_on_the_sheet(self):
        body = section(self.text, "def inventory_print_view(", "@app.route(\"/inventory/stock-movements\")")
        self.assertIn('flow_filter = _inventory_flow(', body)
        self.assertIn('flow_filter=flow_filter or "all"', body)
        self.assertIn("bits.append(_INVENTORY_FLOWS[flow_filter])", body)


class InventorySheetTests(unittest.TestCase):
    """Both role sheets carry the same three columns and the same filter."""

    def test_every_sheet_has_the_three_flow_headers(self):
        for path in SHEETS:
            text = read(path)
            self.assertEqual(text.count('<th class="flow-col"'), 3, path.name)
            for label in ("Delivered", "Withdrawn", "Returned"):
                self.assertIn(f">{label}</th>", text, path.name)

    def test_every_sheet_turns_all_three_numbers_into_flow_filters(self):
        for path in SHEETS:
            text = read(path)
            self.assertEqual(text.count('class="flow-link"'), 3, path.name)
            for flow in ("delivered", "withdrawn", "returned"):
                self.assertIn("flow='%s'" % flow, text, path.name)
            self.assertNotIn('class="returned-link"', text, path.name)

    def test_the_product_code_is_the_history_trigger(self):
        for path in SHEETS:
            text = read(path)
            self.assertEqual(text.count('class="prd-link"'), 1, path.name)
            for token in ('data-product-id="{{ it.product_id }}"',
                          'data-product-code="PRD-',
                          'data-history-url="{{ url_for(\'inventory_product_history\', product_id=it.product_id) }}"',
                          'title="Open this product\'s history"'):
                self.assertIn(token, text, path.name)

    def test_every_sheet_loads_the_history_window_assets(self):
        for path in SHEETS:
            text = read(path)
            self.assertIn("css/inventory_history.css", text, path.name)
            self.assertIn("js/inventory_history.js", text, path.name)
            self.assertLess(text.index("js/inventory_history.js"),
                            text.index("js/table_sticky_scroll.js"), path.name)

    def test_every_sheet_shows_the_unserviceable_slice(self):
        for path in SHEETS:
            text = read(path)
            self.assertIn('class="unserv-note"', text, path.name)
            self.assertIn("unserviceable)", text, path.name)

    def test_zero_flow_renders_muted_instead_of_a_link(self):
        for path in SHEETS:
            text = read(path)
            self.assertEqual(text.count('<span class="flow-num is-zero">0</span>'), 3, path.name)

    def test_every_sheet_has_the_flow_select_and_the_active_chip(self):
        for path in SHEETS:
            text = read(path)
            self.assertIn('name="flow"', text, path.name)
            self.assertEqual(text.count('name="flow"'), 1, path.name)
            self.assertNotIn('name="returned"', text, path.name)
            for option in ('value="" ', 'value="delivered"', 'value="withdrawn"', 'value="returned"'):
                self.assertIn(option, text, path.name)
            self.assertIn('class="active-filter-chip"', text, path.name)
            self.assertIn('class="chip-clear"', text, path.name)
            self.assertIn("Clear the stock movement filter", text, path.name)
            self.assertIn("{% if flow_filter %}", text, path.name)
            self.assertIn("{{ flow_label }}", text, path.name)

    def test_the_filtered_empty_state_explains_itself(self):
        for path in SHEETS:
            text = read(path)
            self.assertIn('colspan="10"', text, path.name)
            self.assertIn("No items have delivery history yet.", text, path.name)
            self.assertIn("No items have withdrawal history yet.", text, path.name)
            self.assertIn("No items have return history yet.", text, path.name)

    def test_the_print_link_carries_the_filter(self):
        for path in SHEETS:
            self.assertIn("flow=flow_filter or None", read(path), path.name)

    def test_the_stylesheets_are_cache_busted(self):
        for path in SHEETS:
            self.assertIn("_inventory.css') }}?v=3", read(path), path.name)

    def test_the_sheets_stay_crlf(self):
        for path in SHEETS:
            buf = raw(path)
            self.assertEqual(buf.count(b"\r\n"), buf.count(b"\n"), path.name)


class InventoryPrintSheetTests(unittest.TestCase):
    """The paper sheet carries the same three columns as the screen."""

    def setUp(self):
        self.text = read(PRINT_SHEET)

    def test_colgroup_has_ten_columns_with_two_flow_and_one_returned(self):
        self.assertIn('<col class="c-no"><col class="c-item"><col class="c-specs">'
                      '<col class="c-unit"><col class="c-cat"><col class="c-flow">'
                      '<col class="c-flow"><col class="c-returned"><col class="c-stock">'
                      '<col class="c-status">', self.text)

    def test_headers_name_all_three_flows(self):
        for label in ("Delivered", "Withdrawn", "Returned"):
            self.assertIn(f'<th class="ctr">{label}</th>', self.text)

    def test_returned_cell_prints_the_unserviceable_slice(self):
        self.assertIn("{{ it.total_returned or 0 }}", self.text)
        self.assertIn("({{ it.returned_unserviceable }} unserv.)", self.text)


class InventoryStylesheetTests(unittest.TestCase):
    """Both sheets own the same flow/filter rules; colours are dark-safe."""

    def test_both_stylesheets_carry_the_block(self):
        for path in (ADMIN_CSS, STAFF_CSS):
            text = read(path)
            self.assertIn("FLOW COLUMNS + RETURNED FILTER (2026-11-14)", text, path.name)
            for selector in (".active-filter-chip", ".chip-clear", "th.flow-col, td.flow-col",
                             ".flow-num", ".flow-num.is-zero", ".flow-link", ".prd-link",
                             ".unserv-note"):
                self.assertIn(selector, text, f"{path.name}: {selector}")
            self.assertNotIn(".returned-link", text, path.name)

    def test_colours_resolve_through_dark_tokens_with_a_light_fallback(self):
        text = read(ADMIN_CSS)
        self.assertIn("var(--dk-text, #0d47a1)", text)
        self.assertIn("var(--dk-muted, #9aa7b2)", text)
        self.assertIn("var(--dk-amber, #bf360c)", text)
        self.assertIn("var(--dk-sky, #53c5f1)", text)


class BrokenEquipmentWriteOffTests(unittest.TestCase):
    """A direct broken-equipment return leaves the inventory on approval.

    Return rules reworked 2026-12-08 at the instructor's direction: Equipment
    comes straight back to the supply office, every slip starts Pending, and
    an Unserviceable (broken) line deducts stock when the Admin approves.
    """

    def setUp(self):
        self.text = read(CRUD_RETURNS)

    def test_approval_deducts_broken_lines_with_a_negative_movement(self):
        body = section(self.text, "def approve_return(", "def ")
        deduct = body.index("UPDATE products SET {STOCK_COL} = {STOCK_COL} - %s")
        insert = body.index("VALUES (%s,'Return-WriteOff',%s,%s,%s,%s)")
        self.assertLess(deduct, insert)
        self.assertIn("(pid, return_id, -qty, bal, admin_user_id)", body)

    def test_approval_checks_stock_under_a_lock_before_it_deducts(self):
        body = section(self.text, "def approve_return(", "def ")
        check = body.index("if qty > on_hand:")
        deduct = body.index("UPDATE products SET {STOCK_COL} = {STOCK_COL} - %s")
        self.assertLess(body.index("FOR UPDATE"), check)
        self.assertLess(check, deduct)
        self.assertIn("Reject or edit the slip first.", body)

    def test_a_serviceable_only_slip_changes_no_stock(self):
        body = section(self.text, "def approve_return(", "def ")
        self.assertIn("if broken:", body)
        self.assertIn("Serviceable items recorded; inventory unchanged.", body)

    def test_the_legacy_ris_path_keeps_the_old_restock_rule(self):
        body = section(self.text, "if header.get('withdraw_id'):", "# DIRECT slip")
        self.assertIn("UPDATE products SET {STOCK_COL} = {STOCK_COL} + %s", body)
        self.assertIn("ref_type = 'Return' if cond == 'Serviceable' else 'Return-Unserviceable'", body)

    def test_every_new_slip_is_saved_pending(self):
        body = section(self.text, "def create_return(user_id", "def get_all_returns(")
        self.assertIn("VALUES (%s,%s,%s,%s,%s,'Pending',%s)", body)
        self.assertNotIn("UPDATE `return` SET status='Approved'", body)
        self.assertNotIn("all_unserv", self.text)


if __name__ == "__main__":
    unittest.main()
