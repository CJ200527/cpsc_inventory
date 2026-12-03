"""Shared suggestion memory — offline contract tests (no DB).

    python -m unittest discover -s tests -v

Owner requirement (2026-11-15): every free-typed header box must remember
what was typed and offer it back as a suggestion. The Delivery Receipt and
the IAR ask for the same things (supplier, P.O. reference, the person who
handles the goods), so they must share ONE saved vocabulary. Repeats are
ignored when they differ only in capitalisation — "Gaisano" and "gaisano"
are one choice — while genuinely different text stays separate.

Pinned here:
  * `_clean_values()` / `_union_values()` behaviour (trim, blanks, case
    collapse, first spelling wins, alpha order, limit);
  * the allowlist that guards `get_distinct_values()` (the DR table is in it);
  * every shared feed: DR + IAR suppliers, DR + IAR P.O. references, DR
    receiving staff + IAR inspector, Withdraw purposes + Return reasons,
    Withdraw + Return departments, product/PR units and sizes;
  * the wiring on both roles: DR header inputs, Return reason, Withdraw
    purpose, product unit/size, PR unit/fund/size rows, and the client-side
    remember helper that appends typed values without a case duplicate.

Live behaviour was probed against MySQL; these tests pin the contract in
source so a refactor cannot quietly split the vocabularies again.
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
CRUD_DIR = ROOT / "CRUD_Operations" / "User_Authentication_and_Management"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(CRUD_DIR))

import crud_products as cp

CRUD_PRODUCTS = CRUD_DIR / "crud_products.py"
APP = ROOT / "App.py"
UI_HELPERS = ROOT / "static" / "js" / "ui_helpers.js"
PR_JS = ROOT / "static" / "js" / "pr_logic.js"

ADMIN_DELIVERY = ROOT / "Templates" / "Admin Dashboards" / "admin_delivery_dashboard.html"
STAFF_DELIVERY = ROOT / "Templates" / "Staff Dashboards" / "staff_delivery_dashboard.html"
ADMIN_RETURN = ROOT / "Templates" / "Admin Dashboards" / "admin_return_dashboard.html"
STAFF_RETURN = ROOT / "Templates" / "Staff Dashboards" / "staff_return_dashboard.html"
ADMIN_WITHDRAW = ROOT / "Templates" / "Admin Dashboards" / "admin_withdraw_dashboard.html"
STAFF_WITHDRAW = ROOT / "Templates" / "Staff Dashboards" / "staff_withdraw_dashboard.html"
ADMIN_PRODUCTS = ROOT / "Templates" / "Admin Dashboards" / "product_management.html"
STAFF_PRODUCTS = ROOT / "Templates" / "Staff Dashboards" / "staff_product_management.html"
ADMIN_PR = ROOT / "Templates" / "Admin Dashboards" / "admin_pr_management.html"
STAFF_PR = ROOT / "Templates" / "Staff Dashboards" / "staff_pr_management.html"

DELIVERY_SHEETS = (ADMIN_DELIVERY, STAFF_DELIVERY)
RETURN_SHEETS = (ADMIN_RETURN, STAFF_RETURN)
WITHDRAW_SHEETS = (ADMIN_WITHDRAW, STAFF_WITHDRAW)


def read(path):
    return path.read_text(encoding="utf-8-sig")


def raw(path):
    return path.read_bytes()


def section(text, start, end):
    begin = text.index(start)
    return text[begin:text.index(end, begin + 1)]


class CleanValuesTests(unittest.TestCase):
    """The de-duplication rule the owner asked for, as real behaviour."""

    def test_case_variants_collapse_to_one_choice(self):
        self.assertEqual(cp._clean_values(["Gaisano", "gaisano", "GAISANO"]),
                         ["Gaisano"])

    def test_the_first_spelling_wins(self):
        self.assertEqual(cp._clean_values(["gaisano", "Gaisano"]), ["gaisano"])

    def test_different_text_stays_separate(self):
        self.assertEqual(
            cp._clean_values(["Gaisano", "Gaisano Main", "gaisano grand"]),
            ["Gaisano", "gaisano grand", "Gaisano Main"])

    def test_blanks_and_whitespace_are_dropped(self):
        self.assertEqual(cp._clean_values(["  ", "", None, " A4 ", "a4"]), ["A4"])

    def test_the_result_is_alpha_sorted_case_insensitively(self):
        self.assertEqual(cp._clean_values(["box", "A4", "pcs"]), ["A4", "box", "pcs"])

    def test_the_cap_keeps_the_list_short(self):
        values = [f"v{i:03d}" for i in range(150)]
        self.assertEqual(len(cp._clean_values(values)), cp.SUGGESTION_LIMIT)


class UnionValuesTests(unittest.TestCase):
    def test_two_lists_become_one_vocabulary(self):
        self.assertEqual(cp._union_values(["Gaisano"], ["gaisano", "Bonita"]),
                         ["Bonita", "Gaisano"])

    def test_the_earlier_list_keeps_its_spelling(self):
        self.assertEqual(cp._union_values(["PO-001"], ["po-001"]), ["PO-001"])

    def test_missing_lists_are_harmless(self):
        self.assertEqual(cp._union_values(None, [], ["pcs"]), ["pcs"])


class AllowlistTests(unittest.TestCase):
    def test_the_delivery_table_is_remembered(self):
        text = read(CRUD_PRODUCTS)
        body = section(text, "allow = {", "}")
        self.assertIn('"delivery": ("supplier_name", "po_number", "received_by")',
                      body)

    def test_an_unknown_column_still_returns_nothing(self):
        with mock.patch.object(cp, "get_db_connection", side_effect=AssertionError):
            self.assertEqual(cp.get_distinct_values("delivery", "password"), [])

    def test_an_unknown_table_still_returns_nothing(self):
        with mock.patch.object(cp, "get_db_connection", side_effect=AssertionError):
            self.assertEqual(cp.get_distinct_values("users", "username"), [])


class SharedFeedTests(unittest.TestCase):
    """Each feed must read BOTH sources, not one."""

    def _reads(self, table, column):
        return (f"{table}.{column}")

    def test_suppliers_read_delivery_and_iar(self):
        with mock.patch.object(cp, "get_distinct_values",
                               side_effect=lambda t, c: [f"{t}.{c}"]
                               if (t, c) in (("delivery", "supplier_name"),
                                             ("iar", "supplier_name")) else []) as spy:
            self.assertEqual(cp.get_distinct_suppliers(),
                             ["delivery.supplier_name", "iar.supplier_name"])
        self.assertEqual(spy.call_count, 2)

    def test_po_references_read_delivery_and_iar(self):
        with mock.patch.object(cp, "get_distinct_values",
                               side_effect=lambda t, c: [f"{t}.{c}"]
                               if (t, c) in (("delivery", "po_number"),
                                             ("iar", "po_reference_number")) else []):
            self.assertEqual(cp.get_distinct_po_refs(),
                             ["delivery.po_number", "iar.po_reference_number"])

    def test_the_name_box_reads_dr_receivers_and_iar_inspectors(self):
        with mock.patch.object(cp, "get_distinct_values",
                               side_effect=lambda t, c: [f"{t}.{c}"]
                               if (t, c) in (("delivery", "received_by"),
                                             ("iar", "inspected_by")) else []):
            self.assertEqual(cp.get_distinct_inspected_by(),
                             ["delivery.received_by", "iar.inspected_by"])

    def test_departments_read_withdraw_and_return(self):
        with mock.patch.object(cp, "get_distinct_values",
                               side_effect=lambda t, c: [f"{t}.{c}"]
                               if (t, c) in (("withdraw", "department"),
                                             ("return", "department")) else []):
            self.assertEqual(cp.get_distinct_departments(),
                             ["return.department", "withdraw.department"])

    def test_purposes_carry_the_return_reasons(self):
        with mock.patch.object(cp, "_withdraw_item_purposes", return_value=["Repair"]), \
                mock.patch.object(cp, "get_distinct_values",
                                  return_value=["repair", "For office use"]):
            self.assertEqual(cp.get_distinct_purposes(),
                             ["For office use", "Repair"])

    def test_reasons_carry_the_withdraw_purposes(self):
        with mock.patch.object(cp, "_withdraw_item_purposes", return_value=["Repair"]), \
                mock.patch.object(cp, "get_distinct_values",
                                  return_value=["Defective"]):
            self.assertEqual(cp.get_distinct_reasons(), ["Defective", "Repair"])


class DeliveryHeaderWiringTests(unittest.TestCase):
    """The DR form itself must offer the shared lists, on both roles."""

    def test_the_dr_inputs_carry_the_shared_datalists(self):
        for path in DELIVERY_SHEETS:
            text = read(path)
            dr = section(text, 'id="dr-form"', "</form>")
            for hook in ('list="supplier-options" data-remember="supplier-options"',
                         'list="poref-options" data-remember="poref-options"',
                         'list="inspected-options" data-remember="inspected-options"'):
                self.assertIn(hook, dr, f"{path.name} missing {hook}")

    def test_the_datalists_are_declared_once_per_sheet(self):
        for path in DELIVERY_SHEETS:
            text = read(path)
            for dl in ("supplier-options", "poref-options", "inspected-options",
                       "officer-options"):
                self.assertEqual(text.count(f'<datalist id="{dl}">'), 1,
                                 f"{path.name}: {dl}")

    def test_the_iar_box_keeps_its_own_remember_wiring(self):
        for path in DELIVERY_SHEETS:
            text = read(path)
            form = section(text, 'id="receive-form"', "</form>")
            self.assertIn('list="supplier-options"', form)
            self.assertIn('list="inspected-options"', form)

    def test_the_route_passes_the_shared_feeds(self):
        text = read(APP)
        self.assertIn("existing_suppliers = get_distinct_suppliers()", text)
        self.assertIn("existing_porefs = get_distinct_po_refs()", text)
        self.assertIn("existing_inspected = get_distinct_inspected_by()", text)


class ReturnAndWithdrawWiringTests(unittest.TestCase):
    def test_the_return_reason_box_remembers(self):
        for path in RETURN_SHEETS:
            text = read(path)
            self.assertIn('list="reason-options" data-remember="reason-options"', text)
            self.assertIn("{% for r in existing_reasons %}", text)

    def test_the_withdraw_purpose_box_remembers(self):
        for path in WITHDRAW_SHEETS:
            text = read(path)
            self.assertIn('<datalist id="purpose-options">', text)
            self.assertIn("{% for p in existing_purposes %}", text)
        # The purpose input is built per line by the module scripts.
        for script in (ROOT / "static" / "js" / "admin_withdraw_logic.js",
                       ROOT / "static" / "js" / "staff_withdraw_logic.js"):
            self.assertIn(
                'list="purpose-options" data-remember="purpose-options"',
                read(script), script.name)

    def test_both_routes_feed_the_shared_reason_list(self):
        text = read(APP)
        self.assertGreaterEqual(text.count("get_distinct_reasons()"), 2)
        self.assertGreaterEqual(text.count("get_distinct_purposes()"), 2)


class ProductAndPrWiringTests(unittest.TestCase):
    def test_the_product_boxes_use_the_saved_vocabulary(self):
        for path in (ADMIN_PRODUCTS, STAFF_PRODUCTS):
            text = read(path)
            self.assertIn("{% for u in existing_units %}", text)
            self.assertIn("{% for s in existing_sizes %}", text)
            self.assertIn('list="unitList" data-remember="unitList"', text)
            self.assertIn('list="sizeList" data-remember="sizeList"', text)
            self.assertNotIn('<option value="ream"><option value="kg">', text)

    def test_the_pr_rows_remember_unit_fund_and_size(self):
        text = read(PR_JS)
        for dl in ("fund-source-options", "unit-options", "size-options"):
            self.assertIn(f'list="{dl}" data-remember="{dl}"', text)

    def test_both_pr_sheets_declare_the_size_list(self):
        for path in (ADMIN_PR, STAFF_PR):
            text = read(path)
            self.assertIn('<datalist id="size-options">', text)
            self.assertIn("{% for s in existing_sizes %}", text)

    def test_the_pr_route_passes_sizes(self):
        text = read(APP)
        self.assertIn("existing_sizes = get_distinct_sizes()", text)
        self.assertIn("existing_sizes=existing_sizes,", text)


class ClientRememberTests(unittest.TestCase):
    """The live half: a typed value joins the list unless letters repeat."""

    def setUp(self):
        self.text = read(UI_HELPERS)

    def test_it_appends_the_typed_value(self):
        self.assertIn("dl.appendChild(opt)", self.text)

    def test_it_compares_letters_only(self):
        body = section(self.text, "document.addEventListener('change'", "function updateClock")
        self.assertIn("toLowerCase()", body)
        self.assertIn("=== key", body)

    def test_it_never_writes_or_validates_the_input(self):
        body = section(self.text, "document.addEventListener('change'", "function updateClock")
        self.assertNotIn("inp.value =", body)
        self.assertNotIn("setCustomValidity", body)

    def test_it_ignores_a_blank_value(self):
        body = section(self.text, "document.addEventListener('change'", "function updateClock")
        self.assertIn("if (!v) return;", body)


class TemplateHygieneTests(unittest.TestCase):
    def test_the_touched_templates_stay_crlf(self):
        for path in (DELIVERY_SHEETS + RETURN_SHEETS + WITHDRAW_SHEETS
                     + (ADMIN_PRODUCTS, STAFF_PRODUCTS, ADMIN_PR, STAFF_PR)):
            data = raw(path)
            self.assertEqual(data.count(b"\r\n"), data.count(b"\n"),
                             f"{path.name} has a mixed line ending")

    def test_the_crud_module_compiles(self):
        compile(read(CRUD_PRODUCTS), str(CRUD_PRODUCTS), "exec")

    def test_the_pr_script_is_cache_busted(self):
        for path in (ADMIN_PR, STAFF_PR):
            self.assertIn("pr_logic.js') }}?v=9", read(path))


if __name__ == "__main__":
    unittest.main()
