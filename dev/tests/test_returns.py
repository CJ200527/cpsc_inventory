"""Return module rework — offline contract tests (no DB).

    python -m unittest discover -s dev/tests -v

Owner/instructor rule landed 2026-12-08: Return connects DIRECTLY to
inventory. Equipment is the only returnable category (it is never
withdrawn), the picker lists only Equipment that arrived through an IAR and
still has stock, and every slip is saved Pending:

  * Serviceable line      -> no stock change (the unit was never withdrawn);
  * Unserviceable (broken) -> stock is WRITTEN OFF on Admin approval
                              (-qty, reference_type='Return-WriteOff');
  * legacy RIS-linked slips (withdraw_id set) keep the old +qty restock.

The live chain is proved by the throwaway HTTP/DB probe and the browser
walk; these tests pin the contract in source.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

CRUD_RETURNS = ROOT / "CRUD_Operations" / "User_Authentication_and_Management" / "crud_returns.py"
APP = ROOT / "App.py"
ADMIN_SHEET = ROOT / "Templates" / "Admin Dashboards" / "admin_return_dashboard.html"
STAFF_SHEET = ROOT / "Templates" / "Staff Dashboards" / "staff_return_dashboard.html"
PRINT_SHEET = ROOT / "Templates" / "return_print.html"
ADMIN_JS = ROOT / "static" / "js" / "admin_return_logic.js"
STAFF_JS = ROOT / "static" / "js" / "staff_return_logic.js"
SHEETS = (ADMIN_SHEET, STAFF_SHEET)
SCRIPTS = (ADMIN_JS, STAFF_JS)


def read(path):
    return path.read_text(encoding="utf-8-sig")


def raw(path):
    return path.read_bytes()


def section(text, start, end):
    """Slice one function/block out of a source file (anchor -> next anchor)."""
    begin = text.index(start)
    return text[begin:text.index(end, begin + 1)]


class ReturnPickerTests(unittest.TestCase):
    """get_return_products() is the Equipment whitelist behind the dropdown."""

    def setUp(self):
        self.text = read(CRUD_RETURNS)
        self.body = section(self.text, "def get_return_products(", "def create_return(")

    def test_only_equipment_is_offered(self):
        self.assertIn("AND p.category = 'Equipment'", self.body)
        self.assertIn("WHERE p.is_active = 1", self.body)

    def test_only_iar_received_products_are_offered(self):
        self.assertIn("FROM stock_movements sm", self.body)
        self.assertIn("sm.reference_type = 'IAR' AND sm.quantity_change > 0", self.body)

    def test_pending_direct_slips_already_claim_their_units(self):
        self.assertIn("WHERE r.withdraw_id IS NULL AND r.status = 'Pending'", self.body)
        self.assertIn("AS pending_qty", self.body)

    def test_the_cap_is_stock_minus_pending_claims(self):
        self.assertIn("available = stock - pend", self.body)
        self.assertIn("r['max_returnable'] = available", self.body)

    def test_fully_claimed_products_are_dropped(self):
        self.assertIn("if available <= 0:", self.body)
        self.assertIn("continue", self.body)

    def test_a_read_failure_returns_an_empty_list(self):
        self.assertIn("except Exception as e:", self.body)
        self.assertIn("return []", self.body)


class CreateReturnTests(unittest.TestCase):
    """Every new slip is DIRECT (no withdraw link) and saved Pending."""

    def setUp(self):
        self.text = read(CRUD_RETURNS)
        self.body = section(self.text, "def create_return(", "def get_all_returns(")

    def test_a_non_equipment_product_is_refused(self):
        self.assertIn("Only Equipment can be returned (", self.body)
        self.assertIn("is not Equipment", self.body)

    def test_a_direct_quantity_is_capped_by_available_stock(self):
        self.assertIn("available = cur_stock - pending", self.body)
        self.assertIn("available in inventory.", self.body)

    def test_the_cap_counts_only_other_pending_direct_slips(self):
        self.assertIn("WHERE r.withdraw_id IS NULL AND r.status='Pending'", self.body)

    def test_a_legacy_ris_link_must_reference_an_approved_withdrawal(self):
        self.assertIn("SELECT withdraw_id FROM `withdraw` WHERE withdraw_id=%s AND status='Approved'", self.body)
        self.assertIn("Referenced RIS must be Approved.", self.body)
        self.assertIn("issued - already", self.body)

    def test_every_new_slip_is_inserted_pending(self):
        self.assertIn("VALUES (%s,%s,%s,%s,%s,'Pending',%s)", self.body)

    def test_only_approval_writes_an_approved_status(self):
        self.assertEqual(self.text.count("SET status='Approved'"), 2)  # legacy + direct
        self.assertNotIn("all_unserv", self.text)


class UpdateReturnTests(unittest.TestCase):
    """Edit stays Pending-only and never re-promises a unit twice."""

    def setUp(self):
        self.text = read(CRUD_RETURNS)
        self.body = section(self.text, "def update_return(", "def delete_return(")

    def test_editing_is_pending_only(self):
        self.assertIn("if header['status'] != 'Pending':", self.body)
        self.assertIn("Only Pending returns can be edited.", self.body)

    def test_the_direct_cap_excludes_this_records_own_claim(self):
        self.assertIn("WHERE r.withdraw_id IS NULL AND r.status='Pending'", self.body)
        self.assertIn("AND ri.product_id = %s AND r.return_id != %s", self.body)

    def test_the_line_set_is_frozen(self):
        self.assertIn("Adding or removing items is not supported in edit.", self.body)
        self.assertIn("if seen != existing:", self.body)

    def test_the_legacy_cap_also_excludes_the_edited_record(self):
        self.assertIn("AND r.return_id != %s", self.body)
        self.assertIn("issued - already", self.body)


class ApproveReturnTests(unittest.TestCase):
    """Approval is the only stock step: broken lines leave, serviceable ones don't."""

    def setUp(self):
        self.text = read(CRUD_RETURNS)
        self.body = section(self.text, "def approve_return(", "def reject_return(")

    def test_stock_is_locked_checked_then_deducted(self):
        lock = self.body.index("FROM products WHERE product_id=%s FOR UPDATE")
        check = self.body.index("if qty > on_hand:")
        deduct = self.body.index("UPDATE products SET {STOCK_COL} = {STOCK_COL} - %s")
        writeoff = self.body.index("VALUES (%s,'Return-WriteOff'")
        self.assertLess(lock, check)
        self.assertLess(check, deduct)
        self.assertLess(deduct, writeoff)

    def test_a_broken_line_writes_a_negative_movement(self):
        self.assertIn("VALUES (%s,'Return-WriteOff',%s,%s,%s,%s)", self.body)
        self.assertIn("(pid, return_id, -qty, bal, admin_user_id)", self.body)

    def test_insufficient_stock_refuses_the_whole_approval(self):
        self.assertIn("Reject or edit the slip first.", self.body)
        self.assertIn("the slip writes off", self.body)

    def test_a_serviceable_only_slip_changes_no_stock(self):
        self.assertIn("Serviceable items recorded; inventory unchanged.", self.body)
        self.assertIn("if broken:", self.body)

    def test_a_replayed_approval_is_refused(self):
        self.assertIn("WHERE return_id=%s AND status='Pending'", self.body)
        self.assertIn("if cur.rowcount == 0:", self.body)
        self.assertIn("This return was already processed.", self.body)

    def test_the_legacy_ris_path_keeps_the_old_restock(self):
        legacy = section(self.body, "if header.get('withdraw_id'):", "# DIRECT slip")
        self.assertIn("SET {STOCK_COL} = {STOCK_COL} + %s", legacy)
        self.assertIn("ref_type = 'Return' if cond == 'Serviceable' else 'Return-Unserviceable'", legacy)

    def test_the_header_row_is_locked_before_anything_moves(self):
        self.assertIn("FROM `return` WHERE return_id=%s FOR UPDATE", self.body)
        self.assertLess(self.body.index("FOR UPDATE", self.body.index("SELECT * FROM `return`")),
                        self.body.index("SET {STOCK_COL} = {STOCK_COL} - %s"))


class ReturnRouteTests(unittest.TestCase):
    """Both list routes feed the Equipment picker; stock moves on approve only."""

    def setUp(self):
        self.text = read(APP)

    def test_both_dashboards_load_the_equipment_picker(self):
        self.assertEqual(self.text.count("products = get_return_products()"), 2)
        self.assertEqual(self.text.count("available_products=products,"), 2)

    def test_the_lists_keep_the_shared_workspace(self):
        self.assertIn('returns = get_all_returns(search_query=search, status_filter=status_filter, user_id=None)',
                      self.text)

    def test_approval_and_rejection_are_admin_only(self):
        approve = section(self.text, "def approve_return_action(", "def reject_return_action(")
        self.assertIn('if session.get("role") != "Admin":', approve)
        self.assertIn("approve_return(return_id, admin_id)", approve)
        reject = section(self.text, "def reject_return_action(", "def delete_return_action(")
        self.assertIn("reject_return(return_id, admin_id)", reject)

    def test_the_create_route_never_auto_approves(self):
        create = section(self.text, "def create_return_action(", "def update_return_action(")
        self.assertIn("Waiting for admin approval.", create)
        self.assertNotIn("approve_return(", create)

    def test_the_edit_route_calls_update_not_create(self):
        edit = section(self.text, "def update_return_action(", "def get_next_return_number_api(")
        self.assertIn("update_return(return_id, department, reason, date_returned or None, items,",
                      edit)
        self.assertIn("Waiting for admin approval.", edit)


class ReturnSheetTests(unittest.TestCase):
    """Both sheets carry the Item Name picker and the legacy RIS read-out."""

    def test_the_header_picker_is_the_item_name_box(self):
        for path in SHEETS:
            text = read(path)
            self.assertIn('for="return-item-search">Item Name:</label>', text, path.name)
            self.assertIn('placeholder="Select Equipment..."', text, path.name)
            self.assertNotIn('name="withdraw_id"', text, path.name)
            self.assertNotIn("Withdraw Number", text, path.name)

    def test_the_bridge_select_carries_every_row_attribute(self):
        for path in SHEETS:
            text = read(path)
            self.assertEqual(text.count('id="return-product-select"'), 1, path.name)
            for token in ('value="{{ p.product_id }}"',
                          'data-name="{{ p.product_name }}"',
                          'data-unit="{{ p.unit or \'pcs\' }}"',
                          'data-cat="{{ p.category or \'\' }}"',
                          'data-specs="{{ p.details or \'\' }}',
                          'data-stock="{{ p.max_returnable }}"'):
                self.assertIn(token, text, path.name)

    def test_the_picker_is_fed_by_available_products(self):
        for path in SHEETS:
            self.assertIn("{% for p in available_products %}", read(path), path.name)

    def test_the_edit_modal_names_the_legacy_ris_link(self):
        for path in SHEETS:
            text = read(path)
            self.assertIn('for="edit-return-withdraw">Ref RIS (legacy):</label>', text, path.name)

    def test_the_logic_scripts_are_cache_busted(self):
        for path in SHEETS:
            self.assertIn("_return_logic.js') }}?v=2", read(path), path.name)

    def test_the_sheets_stay_crlf(self):
        for path in SHEETS:
            buf = raw(path)
            self.assertEqual(buf.count(b"\r\n"), buf.count(b"\n"), path.name)


class ReturnScriptTests(unittest.TestCase):
    """The modal reads the server whitelist; no withdraw lookups remain."""

    def test_the_picker_reads_the_bridge_select(self):
        for path in SCRIPTS:
            js = read(path)
            self.assertIn("document.getElementById('return-product-select')", js, path.name)
            self.assertIn("o.getAttribute('data-stock')", js, path.name)
            self.assertIn("maxQty:", js, path.name)

    def test_the_frozen_payload_names_are_posted(self):
        for path in SCRIPTS:
            js = read(path)
            for name in ('name="product_id[]"', 'name="returned_quantity[]"',
                         'name="condition_status[]"'):
                self.assertIn(name, js, path.name)

    def test_no_withdraw_lookup_is_left(self):
        for path in SCRIPTS:
            self.assertNotIn("/withdraw", read(path), path.name)
            self.assertNotIn("withdraw_id", read(path), path.name)

    def test_the_row_cap_is_the_available_stock(self):
        for path in SCRIPTS:
            js = read(path)
            self.assertIn('qty.max=src.maxQty', js, path.name)
            self.assertIn("Exceeds available stock", js, path.name)

    def test_the_edit_modal_posts_to_the_update_route_without_a_cap(self):
        for path in SCRIPTS:
            js = read(path)
            edit = section(js, "function openEditReturnModal(", "function closeEditReturnModal(")
            self.assertIn("'/returns/update/'+id", edit, path.name)
            self.assertIn("returned_quantity", edit, path.name)
            self.assertNotIn('max="', edit, path.name)

    def test_the_next_number_still_comes_from_the_server(self):
        for path in SCRIPTS:
            self.assertIn("fetch('/returns/get_next_number')", read(path), path.name)


class ReturnPrintTests(unittest.TestCase):
    """The paper sheet explains what approval will do to stock."""

    def setUp(self):
        self.text = read(PRINT_SHEET)
        self.route = section(read(APP), "def return_print_view(", "# --- SETTINGS ROUTES ---")

    def test_the_sheet_prints_the_slip_note(self):
        self.assertIn("{% if slip_note %}", self.text)
        self.assertIn('class="cond-note"', self.text)

    def test_the_meta_line_names_a_legacy_ris(self):
        self.assertIn("Ref RIS (legacy):", self.text)
        self.assertIn("{{ header.ris_number or '— Direct' }}", self.text)

    def test_each_slip_kind_gets_its_own_note(self):
        self.assertIn("linked to a withdrawal (RIS)", self.route)
        self.assertIn("are written off", self.route)
        self.assertIn("no inventory quantity changed.", self.route)

    def test_the_print_sheet_stays_crlf(self):
        buf = raw(PRINT_SHEET)
        self.assertEqual(buf.count(b"\r\n"), buf.count(b"\n"))


if __name__ == "__main__":
    unittest.main()
