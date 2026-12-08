"""Ledger visibility — a product is inventory only after an accepted IAR.

    python -m unittest discover -s tests -v

The owner's rule (2026-11-26, before the 1pm check): "the Product only shows
if it came from IAR and it is accepted", extended the same night to both
dashboards. A row typed on the Products page is a CATALOG entry; it must stay
out of every STOCK surface (ledger, KPI strips, watchlist, ring, category
breakdown, print sheet, Reports inventory register, bell queue) until an
approved IAR has moved real stock for it.

The gate is the Delivered aggregate the ledger already shows (positive 'IAR'
rows in the signed stock_movements ledger), so table, KPIs, charts and the
Stock Movement modal can never disagree.

The gate stays OPT-IN in the data layer: the catalog surfaces (Products page,
PR picker, withdraw/return pickers) still read the whole active catalog.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

CRUD_INVENTORY = ROOT / "CRUD_Operations" / "User_Authentication_and_Management" / "crud_inventory.py"
CRUD_NOTIFICATIONS = ROOT / "CRUD_Operations" / "User_Authentication_and_Management" / "crud_notifications.py"
APP = ROOT / "App.py"
ADMIN_SHEET = ROOT / "Templates" / "Admin Dashboards" / "admin_inventory_dashboard.html"
STAFF_SHEET = ROOT / "Templates" / "Staff Dashboards" / "staff_inventory_dashboard.html"


def read(path):
    return path.read_text(encoding="utf-8-sig")


def section(text, start, end):
    """Slice one function out of a source file (anchor -> next anchor)."""
    begin = text.index(start)
    return text[begin:text.index(end, begin + 1)]


class LedgerVisibilityQueryTests(unittest.TestCase):
    """The data layer keeps the gate opt-in and defined once."""

    def setUp(self):
        self.text = read(CRUD_INVENTORY)
        self.items = section(self.text, "def get_inventory_items(", "\ndef get_inventory_categories(")
        self.summary = section(self.text, "def get_inventory_summary(", "def get_inventory_items(")

    def test_items_accepts_received_only_off_by_default(self):
        self.assertIn("received_only=False", self.items.split(")", 1)[0])

    def test_received_only_implies_the_flow_read(self):
        self.assertIn("include_flow = bool(include_flow or flow_filter != \"all\" or received_only)",
                      self.items)

    def test_rows_without_a_delivery_are_dropped(self):
        self.assertIn("if received_only and r['total_delivered'] <= 0:", self.items)
        self.assertIn("continue", self.items.split("if received_only and r['total_delivered'] <= 0:", 1)[1])

    def test_the_gate_is_the_same_iar_movement_the_delivered_column_counts(self):
        # Delivered column and the gate must read the same signed ledger rows.
        self.assertIn("sm.reference_type = 'IAR' AND sm.quantity_change > 0", self.items)
        self.assertEqual(self.items.count("total_delivered'] <= 0"), 1)

    def test_summary_accepts_the_same_flag(self):
        self.assertIn("def get_inventory_summary(received_only=False):", self.summary)

    def test_summary_counts_and_rows_share_one_gate(self):
        self.assertIn("received_gate", self.summary)
        self.assertIn("+ received_gate", self.summary)          # the COUNT query
        self.assertIn("WHERE p.is_active = 1{received_gate}", self.summary)  # the rows query
        self.assertIn("sm.reference_type = 'IAR'", self.summary)
        self.assertIn("sm.quantity_change > 0", self.summary)

    def test_docstring_tells_the_next_editor_the_catalog_is_not_the_ledger(self):
        self.assertIn("received_only=True", self.text)
        self.assertIn("invisible here", self.text)
        self.assertIn("until its first IAR approval", self.text)


class LedgerVisibilityRouteTests(unittest.TestCase):
    """Every stock surface is gated; catalog surfaces are not."""

    def setUp(self):
        self.text = read(APP)
        self.context = section(self.text, "def _inventory_context(", "\n@app.route(\"/admin/inventory\")")
        self.print_view = section(self.text, "def inventory_print_view(", "\n@app.route(\"/inventory/product-history/")
        self.admin_dash = section(self.text, "def admin_dashboard(", "\n@app.route(")
        self.staff_dash = section(self.text, "def staff_dashboard(", "\n@app.route(")
        self.reports = section(self.text, "def _report_context(", "\ndef ")

    def test_shared_context_gates_both_the_table_and_the_kpis(self):
        self.assertIn("get_inventory_summary(received_only=True)", self.context)
        self.assertIn("received_only=True", self.context.split("get_inventory_items(", 1)[1])

    def test_both_roles_use_the_shared_context(self):
        self.assertIn("_inventory_context(search, category_filter, stock_filter, flow_filter)",
                      self.text)
        self.assertEqual(self.text.count("_inventory_context(search, category_filter, stock_filter, flow_filter)"), 2)

    def test_print_sheet_is_gated_like_the_screen(self):
        self.assertIn("received_only=True", self.print_view)

    def test_both_dashboards_report_the_ledger_not_the_catalog(self):
        for body, role in ((self.admin_dash, "admin"), (self.staff_dash, "staff")):
            self.assertIn("get_inventory_summary(received_only=True)", body, role)
            self.assertIn("get_inventory_items(received_only=True)", body, role)

    def test_the_reports_inventory_register_gates_like_the_ledger(self):
        self.assertIn('elif kind == "inventory":', self.reports)
        register = self.reports.split('elif kind == "inventory":', 1)[1]
        self.assertIn("received_only=True", register.split("else:", 1)[0])

    def test_every_stock_surface_opts_in_and_that_is_all_of_them(self):
        # ledger context (2) + print (1) + admin dash (2) + staff dash (2)
        # + the Reports inventory register (1) + the dashboard KPI peek (1)
        # = 9. The peek counts from the same cards, so its pop-up list must
        # gate on received stock too or it would show catalog ghosts.
        self.assertEqual(self.text.count("received_only=True"), 9)

    def test_catalog_readers_are_untouched(self):
        # No bare snapshot call may remain, and the pickers still read the
        # whole catalog (they must offer a product before its first IAR).
        self.assertEqual(self.text.count("get_inventory_items() or []"), 0)
        self.assertIn("get_all_products(", self.text)
        self.assertNotIn("get_inventory_summary()", self.text)


class LedgerVisibilityChromeTests(unittest.TestCase):
    """The empty state already promises this rule; do not lose it."""

    def test_empty_state_explains_that_deliveries_feed_the_ledger(self):
        for sheet in (ADMIN_SHEET, STAFF_SHEET):
            text = read(sheet)
            self.assertIn("No inventory items. Approve deliveries to ingest stock.", text)

    def test_bell_low_stock_queue_links_to_the_same_rows(self):
        # The queue's link opens the ledger's "Needs Attention" filter, so it
        # must count received products only or it lands on an empty table.
        text = read(CRUD_NOTIFICATIONS)
        self.assertIn('stock_status=Needs+Attention', text)
        self.assertEqual(text.count("sm.reference_type = 'IAR'"), 2)  # main query + fallback

    def test_captions_no_longer_claim_the_catalog(self):
        # A caption is a claim: with the gate on, the numbers are received
        # stock, so the old "catalog" wording would be the next lie. The
        # dashboard's Tracked Items card (its caption named the IAR) was
        # retired 2026-12-08; the trio now describes the three stock states.
        app = read(APP)
        self.assertIn('"sub": "Above the reorder level"', app)
        self.assertNotIn("Active catalog entries", app)
        for sheet in (ADMIN_SHEET, STAFF_SHEET):
            text = read(sheet)
            self.assertIn("Items received on an IAR", text, sheet.name)
            self.assertNotIn("Distinct items in catalog", text, sheet.name)


if __name__ == "__main__":
    unittest.main()
