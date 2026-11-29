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

ROOT = Path(__file__).resolve().parents[2]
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
        ddl = read(ROOT / "dev" / "maintenance" / "ADD_DELIVERY_TABLES.py")
        self.assertRegex(ddl, r"delivery_number\s+VARCHAR\(\d+\)\s+NOT NULL\s+UNIQUE")


class DeliverySchemaTests(unittest.TestCase):
    def setUp(self):
        self.ddl = read(ROOT / "dev" / "maintenance" / "ADD_DELIVERY_TABLES.py")

    def test_status_column_matches_the_guard(self):
        self.assertIn("ENUM('Pending', 'Received', 'Cancelled') NOT NULL DEFAULT 'Pending'", self.ddl)

    def test_items_cascade_with_their_header(self):
        self.assertIn("ON DELETE CASCADE", self.ddl)

    def test_migration_is_idempotent(self):
        self.assertEqual(self.ddl.count("CREATE TABLE IF NOT EXISTS delivery ("), 1)
        self.assertEqual(self.ddl.count("CREATE TABLE IF NOT EXISTS delivery_items ("), 1)

    def test_fresh_install_creates_the_same_tables(self):
        """Database_Tables.py calls the same DDL, so a new install cannot drift."""
        text = read(ROOT / "dev" / "maintenance" / "Database_Tables.py")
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

    def test_a_pr_with_quantity_left_stays_deliverable_after_an_iar(self):
        """A PR that already carries an IAR is not excluded outright — Option B
        gates it on room instead (ordered > accepted + awaiting)."""
        text = read(CRUD)
        block = text[text.index("def get_deliverable_prs_for_dr"):]
        block = block[:block.index("def ", block.index("return [r for r in rows"))]
        self.assertNotIn("i.iar_id IS NULL", block)
        self.assertIn("AS received_qty", block)
        self.assertIn("AS awaiting_qty", block)
        self.assertIn("int(r['ordered_qty'] or 0) > (int(r['received_qty'] or 0)", block)

    def test_a_pr_with_an_iar_is_no_longer_refused_outright(self):
        text = read(CRUD)
        self.assertNotIn("Record the delivery before the IAR is created", text)

    def test_delivery_cannot_re_cover_what_an_iar_already_accepted(self):
        """The room guard subtracts BOTH what IARs accepted and what other
        live DRs already carry uninspected, so nothing is delivered twice."""
        text = read(CRUD)
        self.assertIn("FROM iar_items WHERE pr_id = %s GROUP BY product_id", text)
        self.assertIn("AND NOT EXISTS (SELECT 1 FROM iar i", text)
        # Create and edit share one wording.
        self.assertEqual(text.count("awaiting acceptance {aw}"), 2)

    def test_cumulative_delivery_cannot_exceed_the_room(self):
        text = read(CRUD)
        self.assertIn("room = max(0, ordered - acc - aw)", text)
        self.assertIn("(ordered {ordered}, accepted {acc}, ", text)
        self.assertIn("awaiting acceptance {aw}", text)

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
                self.assertIn("js/delivery_logic.js') }}?v=11", text)
                self.assertIn("js/delivery_receipt_logic.js') }}?v=5", text)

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

    def test_audit_trigger_sits_before_the_filter_funnel(self):
        """The single audit node lives in the DR tab's filter row, immediately
        before the filter funnel (uniform with every module page), and the
        script moves it into whichever tab is visible (owner request
        2026-11-29)."""
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                text = read(sheet)
                self.assertNotIn('data-audit-open="iar"',
                                 text.split('class="iar-toolbar"', 1)[1].split('</div>', 1)[0])
                self.assertIn('class="btn-action btn-audit" id="iar-audit-btn" data-audit-open="iar"', text)
                self.assertIn('id="iar-audit-btn" data-audit-open="iar"', text.split('class="filter-controls"', 1)[1])
                self.assertLess(text.index('id="iar-audit-btn"'), text.index('class="filter-wrap"'))
        js = read(ROOT / "static" / "js" / "delivery_receipt_logic.js")
        self.assertIn("function placeIarAuditButton(which)", js)
        self.assertIn("placeIarAuditButton(showDR ? 'dr' : 'iar');", js)
        self.assertIn("placeIarAuditButton(iar && !iar.classList.contains('hidden')", js)


class IarHeaderLockTests(unittest.TestCase):
    """Supplier / PO reference / PO date COPY the Delivery Receipt, so the IAR
    shows them locked. readonly (never disabled) keeps them in the POST, and
    the server re-reads them from the DR / original IAR regardless."""

    APP = ROOT / "App.py"
    LOGIC = ROOT / "static" / "js" / "delivery_logic.js"
    CSS = (ROOT / "static" / "css" / "admin_delivery.css",
           ROOT / "static" / "css" / "staff_delivery.css")

    def test_both_sheets_carry_the_lock_notes(self):
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                text = read(sheet)
                self.assertIn('id="receive-header-lock-note"', text)
                self.assertIn('class="iar-lock-note hidden"', text)

    def test_the_no_dr_complete_modal_is_gone(self):
        """2026-11-26 (Option B): every IAR accepts a Delivery Receipt, so the
        "Complete remaining" path and its modal no longer exist."""
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                text = read(sheet)
                self.assertNotIn('id="complete-form"', text)
                self.assertNotIn('id="complete-modal"', text)
                self.assertNotIn('id="complete-header-lock-note"', text)
                self.assertNotIn("openCompleteModal", text)
                self.assertNotIn("show_complete", text)

    def test_logic_locks_on_a_delivery_and_unlocks_otherwise(self):
        text = read(self.LOGIC)
        self.assertIn("function iarHeaderLockState(", text)
        self.assertIn("el.readOnly=locked", text)
        self.assertIn("iarHeaderLockState('#receive-form', true, 'receive-header-lock-note'", text)
        # Fresh open, PR-direct load and both fetch failures leave/return the
        # header typeable.
        self.assertGreaterEqual(
            text.count("iarHeaderLockState('#receive-form', false, 'receive-header-lock-note'"), 3)

    def test_receive_route_copies_the_dr_header(self):
        text = read(self.APP)
        self.assertIn("dr = get_delivery_receipt_details(delivery_id_val)", text)
        self.assertIn('supplier_name = (dr_header.get("supplier_name") or "").strip()', text)
        self.assertIn('po_reference_number = (dr_header.get("po_number") or "").strip()', text)

    def test_the_no_dr_complete_path_is_gone_everywhere(self):
        """The route, its data-layer helper and its JS were deleted, not
        hidden — a crafted POST has nothing to reach."""
        app = read(self.APP)
        self.assertNotIn("def complete_delivery_action", app)
        self.assertNotIn("create_completion_delivery", app)
        self.assertNotIn("get_pr_remaining", app)
        crud = read(ROOT / "CRUD_Operations" / "User_Authentication_and_Management" / "crud_delivery.py")
        self.assertNotIn("def create_completion_delivery", crud)
        self.assertNotIn("def create_completion_iar", crud)
        self.assertNotIn("def get_pr_remaining", crud)
        logic = read(self.LOGIC)
        self.assertNotIn("function openCompleteModal", logic)
        self.assertNotIn("currentCompleteDeliveryId", logic)

    def test_css_defines_the_lock_skin_in_both_sheets(self):
        for path in self.CSS:
            with self.subTest(path=path.name):
                text = path.read_text(encoding="utf-8-sig")
                self.assertIn(".iar-lock-note", text)
                self.assertIn("input.is-locked", text)
                self.assertIn("var(--dk-lock-bg, #e9ecef)", text)


class DeliveryRemainingActionTests(unittest.TestCase):
    """2026-11-26: a partial DR offers the IAR-style "+" action, which opens the
    create pop-up pre-filled from that DR instead of re-picking the PR."""

    RECEIPT_LOGIC = ROOT / "static" / "js" / "delivery_receipt_logic.js"

    def test_data_layer_flags_when_more_can_be_delivered(self):
        text = read(CRUD)
        self.assertIn("can_add_remaining", text)
        self.assertIn("pr_ordered", text)
        self.assertIn("pr_delivered", text)
        self.assertIn("pr_received", text)
        self.assertIn("pr_awaiting", text)
        self.assertIn("pr_newest_dr_id", text)
        # "Record the rest" belongs to ONE row: the newest live DR, only once
        # that DR was ACCEPTED, and only while the PR still has room
        # (ordered - accepted - awaiting). A Pending DR never offers it.
        self.assertIn("r.get('status') == 'Received'", text)
        self.assertIn("r.get('pr_newest_dr_id') == r.get('delivery_id')", text)
        self.assertIn("and r['dr_room'] > 0", text)

    def test_both_sheets_render_the_plus_action(self):
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                text = read(sheet)
                self.assertIn("{% if d.can_add_remaining %}", text)
                self.assertIn("addDeliveryRemaining({{ d.delivery_id }})", text)
                self.assertIn('href="#i-plus"', text)

    def test_the_plus_prefills_from_the_previous_delivery(self):
        text = read(self.RECEIPT_LOGIC)
        self.assertIn("function addDeliveryRemaining(", text)
        self.assertIn("openDRModal();", text)
        for field in ("dr-supplier", "dr-po-number", "dr-po-date", "dr-received-by", "dr-remarks"):
            with self.subTest(field=field):
                self.assertIn("setVal('" + field + "'", text)
        self.assertIn("loadDRRemaining(h.pr_id)", text)


class IarPicksADeliveryTests(unittest.TestCase):
    """The IAR is no longer created from the PR list: its picker lists Pending
    DRs, the label reads "Delivery", and the toolbar "+" is gone."""

    def test_both_sheets_label_the_picker_delivery(self):
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                text = read(sheet)
                self.assertIn('<label for="pr-smart-search">Delivery:</label>', text)
                self.assertNotIn('<label for="pr-smart-search">Purchase Request:</label>', text)

    def test_the_orphan_receive_iar_toolbar_button_is_gone(self):
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                text = read(sheet)
                self.assertNotIn('onclick="openReceiveModal()"', text)
                self.assertIn('onclick="acceptDelivery({{ d.delivery_id }})"', text)

    def test_the_empty_states_point_at_the_deliveries_tab(self):
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                text = read(sheet)
                self.assertIn("Record a delivery on the Deliveries tab", text)


class SecondIarTests(unittest.TestCase):
    """P.O. Date is a DR fact, but a DR may legitimately carry none. The IAR
    keeps that one box typeable so a second acceptance can still be saved."""

    LOGIC = ROOT / "static" / "js" / "delivery_logic.js"
    APP = ROOT / "App.py"

    def test_the_date_box_is_not_statically_required(self):
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                text = read(sheet)
                self.assertRegex(text, r'id="receive-po-date"[^>]*max="\{\{ current_date \}\}"(?![^>]*\brequired\b)')

    def test_logic_unlocks_only_the_date_when_the_dr_has_none(self):
        text = read(self.LOGIC)
        self.assertIn("function iarHeaderLockState(formSel, locked, noteId, noteText, poDateEditable)", text)
        self.assertIn("hasPoDate", text)
        self.assertIn("!hasPoDate", text)

    def test_route_requires_a_po_date_on_every_iar(self):
        text = read(self.APP)
        self.assertIn(
            "required_header = [pr_id, iar_number, po_date, supplier_name, inspected_by, supply_officer, iar_date]",
            text)


class FullyDeliveredRowTests(unittest.TestCase):
    """Bug 2026-11-26: a row with nothing left was disabled for quantity/price
    but its hidden product_id still posted, shifting every later row onto the
    wrong product ("Book Paper 19 + 2 > ordered 19")."""

    RECEIPT_LOGIC = ROOT / "static" / "js" / "delivery_receipt_logic.js"
    APP = ROOT / "App.py"

    def test_the_hidden_product_id_leaves_the_post_with_its_inputs(self):
        text = read(self.RECEIPT_LOGIC)
        self.assertIn("pidInp.disabled = true", text)
        self.assertIn("qInp.disabled = true", text)

    def test_the_route_refuses_mismatched_parallel_arrays(self):
        text = read(self.APP)
        self.assertIn("if len(quantities) != len(product_ids) or len(unit_prices) != len(product_ids)", text)
        self.assertIn("The item rows could not be read.", text)


class OptionBAcceptanceGuardTests(unittest.TestCase):
    """2026-11-26 (Option B): every IAR accepts a real Delivery Receipt.

    A refused share is derived at read time (never stored), returns to the
    delivery queue, and is re-delivered on a NEW DR — a missing DR is never
    backfilled with invented goods ("lie data")."""

    APP = ROOT / "App.py"
    IAR_CRUD = ROOT / "CRUD_Operations" / "User_Authentication_and_Management" / "crud_delivery.py"

    def test_the_iar_route_refuses_a_delivery_that_already_has_an_iar(self):
        app = read(self.APP)
        self.assertIn('if dr_header.get("iar_id"):', app)
        self.assertIn('flash("That delivery has already been accepted on an IAR.", "error")', app)

    def test_the_pr_is_taken_from_the_delivery_not_the_post(self):
        app = read(self.APP)
        self.assertIn('pr_id = str(dr_header.get("pr_id"))', app)

    def test_zero_acceptance_is_refused(self):
        app = read(self.APP)
        self.assertIn("if sum(int(it.get(\"received_quantity\") or 0) for it in received_items) <= 0:", app)
        self.assertIn("Accept at least one unit.", app)

    def test_a_pr_direct_iar_is_refused_in_the_data_layer(self):
        crud = read(self.IAR_CRUD)
        self.assertIn("Every IAR must accept a Delivery Receipt.", crud)
        self.assertIn("Record the delivery on the Deliveries tab first.", crud)

    def test_a_line_outside_the_delivery_cannot_be_accepted(self):
        crud = read(self.IAR_CRUD)
        self.assertIn("was not part of this Delivery", crud)
        self.assertIn("if recv_qty > delivered_qty:", crud)

    def test_the_cumulative_map_counts_accepted_quantity(self):
        crud = read(self.IAR_CRUD)
        block = crud[crud.index("def _delivery_cumulative_map"):]
        block = block[:block.index("def ", block.index("return result"))]
        self.assertIn("LEFT JOIN iar i ON i.delivery_id = del.delivery_id", block)
        self.assertIn("COALESCE(SUM(ii.received_quantity), 0)", block)
        self.assertNotIn("SUM(di.quantity)", block)

    def test_partial_is_judged_against_what_the_dr_handed_over(self):
        crud = read(self.IAR_CRUD)
        block = crud[crud.index("def _compute_is_partial"):]
        block = block[:block.index("def ", block.index("return 0"))]
        self.assertIn("base = delivered_map or {}", block)
        # The caller passes the DR's delivered map, not None.
        self.assertIn("_compute_is_partial(pr_items_map, received_items, delivered_map)", crud)


class DeliveryCleanSlateTests(unittest.TestCase):
    def test_clean_script_clears_the_delivery_tables(self):
        text = read(ROOT / "dev" / "maintenance" / "PR_Delivery_Inventory_Withdraw_Return_Record_Clean.py")
        self.assertIn('"delivery_items"', text)
        self.assertIn('"delivery"', text)


class DeliveryDropdownRuleTests(unittest.TestCase):
    """2026-11-26 (Option B): the Record Delivery dropdown offers every
    dual-approved PR that still has ROOM, whether or not it already carries a
    DR. Room = ordered - accepted - awaiting, so a fully delivered PR that is
    still waiting for inspection stays out (its quantity is already in
    flight), while a PR whose IAR REFUSED a share comes back for a new DR.
    A PR carrying a PENDING delivery stays out as well: one receipt waits for
    inspection at a time."""

    def test_the_room_rule_gates_the_dropdown(self):
        text = read(CRUD)
        block = text[text.index("def get_deliverable_prs_for_dr"):]
        block = block[:block.index("def ", block.index("return [r for r in rows"))]
        self.assertIn("AS awaiting_qty", block)
        self.assertIn("AS received_qty", block)
        self.assertIn("AS ordered_qty", block)
        # Awaiting = live DR quantity that no IAR has inspected yet.
        self.assertIn("AND d2.status <> 'Cancelled'", block)
        self.assertIn("AND NOT EXISTS (SELECT 1 FROM iar i2", block)
        self.assertIn("int(r['ordered_qty'] or 0) > (int(r['received_qty'] or 0)", block)
        self.assertIn("+ int(r['awaiting_qty'] or 0))", block)
        # Two NOT EXISTS clauses now: one keeps INSPECTED deliveries out of
        # the awaiting sum, the other hides a PR whose delivery still waits
        # for acceptance.
        self.assertEqual(block.count("NOT EXISTS"), 2)
        self.assertIn("dp.status = 'Pending'", block)

    def test_the_dropdown_option_reads_the_room_aliases(self):
        # The option line runs only when an eligible PR exists, so a stale
        # alias here 500s the page exactly when the operator needs it.
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                text = read(sheet)
                self.assertIn('data-status="{{ pr.ordered_qty|int - pr.received_qty|int - '
                              'pr.awaiting_qty|int }} left"', text)
                self.assertNotIn("pr.delivered_qty", text)

    def test_the_tab_label_drops_the_count(self):
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                text = read(sheet)
                self.assertIn("onclick=\"switchIarTab('dr')\">Deliveries</button>", text)
                self.assertNotIn("Deliveries ({{", text)


class DeliveryStatusColumnTests(unittest.TestCase):
    """2026-11-26 (per-receipt pass): every DR row states ITS OWN numbers.
    Accepted/Refused print an em dash until an IAR inspects that receipt, the
    PR-cumulative columns and the Amount column are gone, and Delivery Status
    stays a read-time, acceptance-based Partial/Complete over the whole PR."""

    DR_COLUMNS = ("<th>Requested</th>", "<th>Delivered</th>",
                  "<th>Accepted</th>", "<th>Refused</th>",
                  "<th>Delivery Status</th>", "<th>Acceptance Status</th>")

    def test_both_dr_tables_carry_the_per_receipt_headers(self):
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                text = read(sheet)
                for token in self.DR_COLUMNS:
                    self.assertIn(token, text)
                # The cumulative labels and the money column are gone.
                for gone in ("<th>Total Requested</th>", "<th>Total Delivered</th>",
                             "<th>Total Accepted</th>", "<th>Total Refused</th>",
                             "<th>Total Remaining</th>", "<th>Amount</th>"):
                    self.assertNotIn(gone, text)
                self.assertNotIn("d.dr_remaining", text)
                self.assertNotIn("d.total_amount", text)

    def test_accepted_and_refused_print_a_dash_until_inspected(self):
        dash = "{{ '—' if d.dr_accepted is none else d.dr_accepted | int }}"
        dash_refused = "{{ '—' if d.dr_refused is none else d.dr_refused | int }}"
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                text = read(sheet)
                self.assertIn(dash, text)
                self.assertIn(dash_refused, text)
                self.assertIn('colspan="13"', text)

    def test_both_iar_tables_carry_the_delivery_number_and_status(self):
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                text = read(sheet)
                self.assertIn("<th>Delivery Number</th>", text)
                self.assertIn("<th>Delivery Status</th>", text)

    def test_the_status_is_judged_on_acceptance(self):
        text = read(CRUD)
        self.assertIn("AS pr_received", text)
        self.assertIn("pr_accepted >= ordered", text)
        self.assertIn("r['delivery_status'] = 'Complete'", text)
        self.assertIn("r['delivery_status'] = 'Partial'", text)
        self.assertIn("r['delivery_status'] = ''", text)

    def test_the_row_numbers_belong_to_its_own_receipt(self):
        text = read(CRUD)
        # This receipt's delivery and acceptance, never a running total.
        self.assertIn("AS dr_this_accepted", text)
        self.assertNotIn("dr_cumulative_accepted", text)
        self.assertNotIn("dr_cum_inspected_qty", text)
        self.assertIn("r['dr_delivered'] = this_qty", text)
        self.assertIn("r['dr_accepted'] = this_accepted if inspected else None", text)
        self.assertIn("r['dr_refused'] = (max(0, this_qty - this_accepted)",
                      text)
        # Room is ordered - accepted - awaiting, never ordered - delivered.
        self.assertIn("r['dr_room'] = max(0, ordered - pr_accepted - awaiting)", text)
        self.assertIn("AS pr_awaiting", text)

    def test_cancelled_receipts_stay_out_of_every_sum(self):
        text = read(CRUD)
        # Delivered, awaiting and the newest-DR pick all exclude a voided
        # receipt, in the dropdown, the room feed, the create guard and the
        # list.
        self.assertGreaterEqual(text.count("status <> 'Cancelled'"), 6)


class PendingDeliveryGuardTests(unittest.TestCase):
    """2026-11-26: one delivery waits for inspection at a time. A second
    Pending DR on the same PR is refused by the data layer, the dropdown and
    the "+" action, so unverified receipts can never stack up."""

    def test_create_refuses_while_a_delivery_waits(self):
        text = read(CRUD)
        block = text[text.index("def create_delivery_receipt("):]
        block = block[:block.index("INSERT INTO delivery", block.index("open_dr"))]
        self.assertIn("status = 'Pending'", block)
        self.assertIn("open_dr = cursor.fetchone()", block)
        self.assertIn("has not been ", text)
        self.assertIn("accepted yet. Accept or cancel it before recording ", text)
        self.assertIn("another delivery.", text)

    def test_the_edit_path_is_not_blocked_by_the_guard(self):
        text = read(CRUD)
        update = text[text.index("def update_delivery_receipt("):]
        update = update[:update.index("def ", update.index("UPDATE delivery"))]
        self.assertNotIn("has not been accepted yet", update)

    def test_only_an_accepted_newest_delivery_offers_the_plus(self):
        text = read(CRUD)
        block = text[text.index("r['can_add_remaining'] = bool("):]
        block = block[:block.index("\n", block.index(")", block.index("dr_room")))]
        self.assertIn("r.get('status') == 'Received'", block)
        self.assertNotIn("!= 'Cancelled'", block)


class DeliveryEditActionTests(unittest.TestCase):
    """Correct a Pending DR in place — no password (deleting still needs the
    gate), no re-picking the PR, and the Delivery Number is never rewritten."""

    APP = ROOT / "App.py"

    def test_route_resolves_to_its_own_endpoint(self):
        import App
        bind = App.app.url_map.bind("localhost")
        name, _args = bind.match("/delivery-receipt/update", method="POST")
        self.assertEqual(name, "update_delivery_receipt_action")

    def test_the_route_asks_for_no_password(self):
        import inspect
        import App
        src = inspect.getsource(App.update_delivery_receipt_action)
        self.assertNotIn("verify_user_password", src)
        self.assertIn("update_delivery_receipt(", src)

    def test_data_layer_refuses_anything_but_pending(self):
        text = read(CRUD)
        self.assertIn("Only a Pending delivery can be edited", text)
        self.assertIn("referenced by IAR", text)

    def test_the_pr_link_and_number_are_never_updated(self):
        text = read(CRUD)
        block = text[text.index("def update_delivery_receipt("):]
        block = block[:block.index("def ", block.index("return False, delivery_date_val"))]
        self.assertIn("UPDATE delivery", block)
        self.assertIn("WHERE delivery_id = %s AND status = 'Pending'", block)
        start = block.index("UPDATE delivery")
        set_clause = block[start:block.index("WHERE delivery_id", start)]
        for locked in ("pr_id", "delivery_number", "user_id"):
            self.assertNotIn(locked, set_clause, f"{locked} must stay locked during an edit")

    def test_both_sheets_offer_the_edit_action(self):
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                text = read(sheet)
                self.assertIn("editDelivery({{ d.delivery_id }})", text)
                self.assertIn('id="dr-modal-title"', text)
                self.assertIn('id="dr-delivery-id-hidden"', text)
                self.assertIn('id="dr-submit-btn"', text)

    def test_the_logic_switches_the_form_between_create_and_edit(self):
        text = read(ROOT / "static" / "js" / "delivery_receipt_logic.js")
        self.assertIn("function editDelivery(", text)
        self.assertIn("form.action = '/delivery-receipt/update'", text)
        self.assertIn("setDRPRLocked(true)", text)
        self.assertIn("?exclude_dr=", text)
        self.assertIn("Edit Delivery — ", text)
        self.assertIn("Save Changes (Pending)", text)
        # Leaving edit mode restores the server's next DR number.
        self.assertIn("drNextNumberDefault", text)


class IarDeliveryNumberFieldTests(unittest.TestCase):
    def test_both_sheets_show_the_number_in_the_creation_modal(self):
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                text = read(sheet)
                self.assertIn('id="receive-dr-number"', text)

    def test_the_logic_fills_and_clears_it(self):
        text = read(ROOT / "static" / "js" / "delivery_logic.js")
        self.assertGreaterEqual(text.count("receive-dr-number"), 3)


class FilterPanelFitsViewportTests(unittest.TestCase):
    """2026-11-26: a legacy filter panel taller than the space below its funnel
    flips above it — or is clamped inside the viewport — instead of running
    past the bottom edge and forcing a page scroll (the IAR pop-out)."""

    LOGIC = ROOT / "static" / "js" / "filter-panel.js"
    CSS = ROOT / "static" / "css" / "modals.css"

    def test_the_shared_placement_measures_and_fits(self):
        text = self.LOGIC.read_text(encoding="utf-8-sig")
        self.assertIn("function fitLegacyPanel(pop, btn)", text)
        self.assertIn("if (willOpen) fitLegacyPanel(pop, btn);", text)
        self.assertIn("pop.classList.add('drop-up')", text)
        self.assertIn("pop.style.maxHeight", text)

    def test_the_css_defines_the_flipped_variant(self):
        text = self.CSS.read_text(encoding="utf-8-sig")
        self.assertIn(".filter-panel.drop-up {", text)
        self.assertIn("filterPopUp", text)

    def test_both_delivery_sheets_load_the_new_script(self):
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                self.assertIn("js/filter-panel.js') }}?v=5", read(sheet))


class DeliveryTableLayoutTests(unittest.TestCase):
    """2026-11-26 (owner review): a long receipt row must keep its identity
    columns visible while it is panned sideways, and the row's action buttons
    must sit on ONE line instead of stacking into a tower that stretches every
    row. Freezing reuses the inventory ledgers' counter-transform contract;
    the DR table pins DR + PR numbers (2 cells) and the IAR table pins the
    merge checkbox + IAR + delivery numbers (data-table-freeze="3")."""

    STICKY_CSS = ROOT / "static" / "css" / "table_sticky.css"

    def test_dr_table_freezes_its_two_identity_columns(self):
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                text = read(sheet)
                self.assertRegex(
                    text,
                    r'data-table-scroll data-table-freeze>\s*<table>\s*<thead>\s*<tr>\s*'
                    r'<th>DR Number</th>')

    def test_iar_table_freezes_three_columns(self):
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                text = read(sheet)
                self.assertIn('data-table-scroll data-table-freeze="3">', text)
                host = text.split('data-table-freeze="3">', 1)[1]
                before_iar = host[:host.index("<th>IAR Number</th>")]
                self.assertIn("merge-check-all", before_iar)
                self.assertIn("<th>Delivery Number</th>", host)

    def test_row_actions_never_wrap(self):
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                text = read(sheet)
                self.assertEqual(text.count('<div class="row-actions">'), 2)
                self.assertNotIn("flex-wrap:wrap", text)
                self.assertNotIn("flex-wrap:wrap;", text)

    def test_the_sheets_carry_the_one_line_rules(self):
        for name in ("admin_delivery.css", "staff_delivery.css"):
            with self.subTest(css=name):
                text = read(ROOT / "static" / "css" / name)
                block = text.split(".row-actions {", 1)[1].split("}", 1)[0]
                self.assertIn("display: flex;", block)
                self.assertIn("flex-wrap: nowrap;", block)
                self.assertIn(".table-scroll-host thead th:last-child { min-width: 230px; }", text)

    def test_the_shared_freeze_contract_gained_the_three_column_variant(self):
        text = read(self.STICKY_CSS)
        self.assertIn('.table-scroll-host[data-table-freeze="3"] tbody td:nth-child(-n+3):not([colspan])', text)
        self.assertIn('.table-scroll-host[data-table-freeze="3"] thead th:nth-child(-n+3)', text)

    def test_both_sheets_load_the_new_stylesheet_build(self):
        for sheet in SHEETS:
            with self.subTest(sheet=sheet.name):
                self.assertIn("css/table_sticky.css') }}?v=4", read(sheet))


class IarKpiLandsOnTheIarTabTests(unittest.TestCase):
    """The five IAR KPI cards FILTER the IAR table.

    They used to link to /delivery with no `tab`, so the server default (`dr`)
    opened the Deliveries tab while the filter applied to the hidden IAR
    panel — the click looked like a redirect (owner report, 2026-11-29).
    """

    IAR_LINKS = (
        "url_for('delivery_dashboard', tab='iar')",
        "url_for('delivery_dashboard', tab='iar', partial_filter='Complete')",
        "url_for('delivery_dashboard', tab='iar', partial_filter='Partial')",
        "url_for('delivery_dashboard', tab='iar', status_filter='Pending')",
        "url_for('delivery_dashboard', tab='iar', status_filter='Received')",
    )

    def test_every_kpi_card_asks_for_the_iar_tab(self):
        for sheet in SHEETS:
            text = read(sheet)
            with self.subTest(sheet=sheet.name):
                for link in self.IAR_LINKS:
                    self.assertIn(link, text)

    def test_the_iar_forms_carry_the_tab_so_filters_stay_put(self):
        for sheet in SHEETS:
            text = read(sheet)
            with self.subTest(sheet=sheet.name):
                self.assertEqual(text.count('<input type="hidden" name="tab" value="iar">'), 2)

    def test_refresh_and_clear_return_to_the_iar_tab(self):
        for sheet in SHEETS:
            text = read(sheet)
            with self.subTest(sheet=sheet.name):
                self.assertIn('<a href="{{ url_for(\'delivery_dashboard\', tab=\'iar\') }}" '
                              'class="btn-action btn-view" title="Refresh">', text)
                self.assertIn("url_for('delivery_dashboard', tab='iar', search=search) "
                              "if search else url_for('delivery_dashboard', tab='iar')", text)


if __name__ == "__main__":
    unittest.main()
