"""Delivery Receipt (DR) step — offline contract tests (stdlib unittest, no DB).

    python -m unittest discover -s tests -v

Chain: dual-approved PR -> DR (supply-office hand-over, moves NO stock)
-> IAR (production-office acceptance, the only step that credits stock).
These tests pin the data-layer guards and the UI wiring; the live chain is
proved by maintenance/VERIFY_Delivery_Receipt.py against a running server.
"""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

CRUD = ROOT / "CRUD_Operations" / "User_Authentication_and_Management" / "crud_delivery_receipt.py"
ADMIN_SHEET = ROOT / "Templates" / "Admin Dashboards" / "admin_delivery_dashboard.html"
STAFF_SHEET = ROOT / "Templates" / "Staff Dashboards" / "staff_delivery_dashboard.html"
SHEETS = (ADMIN_SHEET, STAFF_SHEET)


def read(path):
    return path.read_text(encoding="utf-8-sig")


class DeliveryNumberingTests(unittest.TestCase):
    def test_number_is_yearly_dr_yyyy_nnn(self):
        text = read(CRUD)
        self.assertIn('prefix = f"DR-{datetime.now().strftime(\'%Y\')}-"', text)
        self.assertIn('return f"DR-{datetime.now().strftime(\'%Y\')}-001"', text)
        # Zero-padded to three digits, yearly reset: MAX suffix within the year + 1.
        self.assertIn(":03d", text)
        self.assertIn("delivery_number LIKE %s", text)

    def test_number_is_unique_in_the_schema(self):
        ddl = read(ROOT / "maintenance" / "ADD_DELIVERY_TABLES.py")
        self.assertRegex(ddl, r"delivery_number\s+VARCHAR\(\d+\)\s+NOT NULL\s+UNIQUE")


class DeliverySchemaTests(unittest.TestCase):
    def setUp(self):
        self.ddl = read(ROOT / "maintenance" / "ADD_DELIVERY_TABLES.py")

    def test_status_column_matches_the_guard(self):
        self.assertIn("ENUM('Pending', 'Received', 'Cancelled') NOT NULL DEFAULT 'Pending'", self.ddl)

    def test_items_cascade_with_their_header(self):
        self.assertIn("ON DELETE CASCADE", self.ddl)

    def test_migration_is_idempotent(self):
        self.assertEqual(self.ddl.count("CREATE TABLE IF NOT EXISTS delivery ("), 1)
        self.assertEqual(self.ddl.count("CREATE TABLE IF NOT EXISTS delivery_items ("), 1)

    def test_fresh_install_creates_the_same_tables(self):
        """Database_Tables.py calls the same DDL, so a new install cannot drift."""
        text = read(ROOT / "maintenance" / "Database_Tables.py")
        self.assertIn("from ADD_DELIVERY_TABLES import create_delivery_tables", text)
        self.assertIn("create_delivery_tables(cursor)", text)


class DeliveryStatusGuardTests(unittest.TestCase):
    """M1 shape: validate the target, put the current state in the WHERE,
    and treat rowcount == 0 as a refusal."""

    def test_statuses_are_the_three_documented_ones(self):
        text = read(CRUD)
        self.assertIn('"Pending", "Received", "Cancelled"', text)

    def test_transition_requires_the_current_state_in_the_where(self):
        text = read(CRUD)
        self.assertIn("AND status IN ({placeholders})", text)
        self.assertIn("cursor.rowcount == 0", text)

    def test_received_delivery_is_immutable(self):
        text = read(CRUD)
        self.assertIn("row.get('status') == 'Received'", text)


class DeliveryCreateGuardTests(unittest.TestCase):
    def test_only_dual_approved_prs_are_deliverable(self):
        text = read(CRUD)
        self.assertIn("pr.get('status') != 'Approved'", text)
        self.assertIn("pr.get('po_status') != 'Approved'", text)

    def test_a_pr_that_already_has_an_iar_cannot_get_a_second_dr(self):
        text = read(CRUD)
        self.assertIn("Record the delivery", text)
        # get_deliverable_prs_for_dr excludes any PR that owns an IAR row.
        self.assertIn("LEFT JOIN iar", text)
        self.assertIn("i.iar_id IS NULL", text)

    def test_cumulative_delivery_cannot_exceed_the_ordered_quantity(self):
        text = read(CRUD)
        self.assertIn("would exceed the request", text)

    def test_create_moves_no_stock(self):
        """A DR is a hand-over note. Only IAR approval writes stock."""
        text = read(CRUD)
        for banned in ("current_stock =", "INSERT INTO stock_movements", "approve_delivery("):
            self.assertNotIn(banned, text)

    def test_remaining_is_ordered_minus_delivered(self):
        text = read(CRUD)
        self.assertIn("remaining_quantity", text)
        self.assertIn("delivered_quantity", text)


class DeliveryRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import App  # noqa: WPS433 (imports the Flask app, no DB access)
        cls.App = App
        cls.bind = App.app.url_map.bind("localhost")

    def test_routes_resolve_to_their_own_endpoints(self):
        cases = {
            "/delivery-receipt/create": ("create_delivery_receipt_action", {"POST"}),
            "/delivery-receipt/details/7": ("get_delivery_receipt_details_api", {"GET"}),
            "/delivery-receipt/remaining/7": ("get_delivery_receipt_remaining_api", {"GET"}),
            "/delivery-receipt/delete/7": ("delete_delivery_receipt_action", {"POST"}),
        }
        rules = {rule.endpoint: rule for rule in self.App.app.url_map.iter_rules()}
        for url, (endpoint, methods) in cases.items():
            with self.subTest(url=url):
                name, _args = self.bind.match(url, method=sorted(methods)[0])
                self.assertEqual(name, endpoint)
                self.assertTrue(methods.issubset(rules[endpoint].methods))

    def test_json_endpoints_answer_401_to_an_expired_session(self):
        client = self.App.app.test_client()
        for url in ("/delivery-receipt/details/1", "/delivery-receipt/remaining/1"):
            with self.subTest(url=url):
                res = client.get(url)
                self.assertEqual(res.status_code, 401)
                self.assertTrue(res.is_json)

    def test_delete_requires_the_admin_password(self):
        import inspect
        src = inspect.getsource(self.App.delete_delivery_receipt_action)
        self.assertIn("verify_user_password", src)

    def test_iar_creation_marks_the_delivery_received(self):
        import inspect
        src = inspect.getsource(self.App.create_delivery_action)
        self.assertIn("mark_delivery_receipt_received", src)


class DeliverySheetTests(unittest.TestCase):
    def test_both_sheets_render_the_two_tabs(self):
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                text = read(sheet)
                self.assertIn('id="iar-tab-btn-dr"', text)
                self.assertIn('id="iar-tab-btn-iar"', text)
                self.assertIn('id="iar-tab-dr"', text)
                self.assertIn('id="iar-tab-iar"', text)

    def test_pr_options_carry_the_delivery_id(self):
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                text = read(sheet)
                self.assertIn('data-did="{{ dr.delivery_id }}"', text)

    def test_dr_form_posts_to_the_dr_route_and_is_native(self):
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                text = read(sheet)
                self.assertIn('action="{{ url_for(\'create_delivery_receipt_action\') }}"', text)
                self.assertIn("onsubmit=\"return validateDRForm()\"", text)
                self.assertNotIn("dr-form\").addEventListener('submit'", text)

    def test_iar_form_is_a_native_post(self):
        """A fetch-POST would consume the flash + redirect (killed PR saves twice)."""
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                text = read(sheet)
                self.assertIn('action="{{ url_for(\'create_delivery_action\') }}"', text)
                self.assertIn("onsubmit=\"return validateReceiveForm()\"", text)

    def test_scripts_are_cache_busted(self):
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                text = read(sheet)
                self.assertIn("js/delivery_logic.js') }}?v=7", text)
                self.assertIn("js/delivery_receipt_logic.js') }}?v=1", text)

    def test_templates_are_crlf(self):
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                raw = sheet.read_bytes()
                self.assertEqual(raw.count(b"\r\n"), raw.count(b"\n"))

    def test_one_module_audit_trigger_per_page(self):
        """Both tabs live in one document, so a second trigger would double it."""
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                text = read(sheet)
                self.assertEqual(len(re.findall(r"data-audit-open", text)), 1)


class DeliveryCleanSlateTests(unittest.TestCase):
    def test_clean_script_clears_the_delivery_tables(self):
        text = read(ROOT / "maintenance" / "PR_Delivery_Inventory_Withdraw_Return_Record_Clean.py")
        self.assertIn('"delivery_items"', text)
        self.assertIn('"delivery"', text)


if __name__ == "__main__":
    unittest.main()
