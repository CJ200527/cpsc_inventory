"""Product History windows on the Inventory Ledger (stdlib unittest, no DB).

    python -m unittest discover -s tests -v

Two features are pinned here:
  * the JSON feed behind the floating window (`/inventory/product-history/<id>`)
    reads the SAME sources that feed the Delivered / Withdrawn / Returned
    columns — the signed stock_movements rows for the first two, APPROVED
    return documents for Returned — so a tab's total always equals the
    number that opened it;
  * the window is a POP-UP, not a modal: fixed, no backdrop, draggable,
    minimizable to a bottom-right dock, one per product, rows opening the
    Reports dossier in a NEW tab, and position/tab/state surviving a reload
    through sessionStorage.

The live chain is proved by the HTTP probe and the browser walk; these tests
pin the contract in source.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

CRUD_INVENTORY = ROOT / "CRUD_Operations" / "User_Authentication_and_Management" / "crud_inventory.py"
ADMIN_SHEET = ROOT / "Templates" / "Admin Dashboards" / "admin_inventory_dashboard.html"
STAFF_SHEET = ROOT / "Templates" / "Staff Dashboards" / "staff_inventory_dashboard.html"
CSS = ROOT / "static" / "css" / "inventory_history.css"
JS = ROOT / "static" / "js" / "inventory_history.js"
SHEETS = (ADMIN_SHEET, STAFF_SHEET)


def read(path):
    return path.read_text(encoding="utf-8-sig")


def section(text, start, end):
    begin = text.index(start)
    return text[begin:text.index(end, begin + 1)]


class ProductHistoryRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import App  # noqa: WPS433 (imports the Flask app, no DB access)
        cls.App = App
        cls.bind = App.app.url_map.bind("localhost")

    def test_the_endpoint_is_its_own_rule(self):
        self.assertEqual(self.bind.match("/inventory/product-history/7"),
                         ("inventory_product_history", {"product_id": 7}))

    def test_anonymous_gets_a_json_401_not_a_redirect(self):
        res = self.App.app.test_client().get("/inventory/product-history/1")
        self.assertEqual(res.status_code, 401)
        self.assertTrue(res.is_json)
        self.assertFalse(res.get_json()["ok"])

    def test_the_handler_guards_the_role_and_the_session(self):
        import inspect
        src = inspect.getsource(self.App.inventory_product_history)
        self.assertIn('if "user_id" not in session:', src)
        self.assertIn('session.get("role") not in ("Staff", "Admin")', src)
        self.assertIn("403", src)

    def test_a_missing_product_answers_404_json(self):
        import inspect
        src = inspect.getsource(self.App.inventory_product_history)
        self.assertIn("if not history:", src)
        self.assertIn('"Product not found."}), 404', src)

    def test_each_tab_row_carries_the_reports_dossier_url(self):
        import inspect
        src = inspect.getsource(self.App.inventory_product_history)
        self.assertIn('row["kind"] = kind', src)
        self.assertIn('url_for("reports_record", kind=kind, id=row.get("doc_id"))', src)
        for pair in ('("delivered", "iar")', '("withdrawn", "withdraw")',
                     '("returned", "return")'):
            self.assertIn(pair, src)

    def test_the_payload_carries_rows_counts_and_totals(self):
        import inspect
        src = inspect.getsource(self.App.inventory_product_history)
        self.assertIn('"rows": rows', src)
        self.assertIn('"count": len(rows)', src)
        self.assertIn('"total": history["totals"].get(key, 0)', src)
        self.assertIn('"tabs": tabs', src)


class ProductHistoryDataTests(unittest.TestCase):
    """The feed never reads a stored total.

    Delivered / Withdrawn derive from the SIGNED ledger; Returned counts
    APPROVED return DOCUMENTS (2026-12-08), because a direct broken-equipment
    return writes stock OFF ('Return-WriteOff', negative change) and a ledger
    sum would net the tab toward zero.
    """

    def setUp(self):
        self.text = read(CRUD_INVENTORY)
        # get_product_history is the last function in the module.
        self.body = self.text[self.text.index("def get_product_history("):]

    def test_delivered_and_withdrawn_start_from_the_signed_ledger(self):
        self.assertEqual(self.body.count("FROM stock_movements sm"), 2)
        self.assertNotIn("sm.reference_type IN ('Return'", self.body)

    def test_each_flavour_matches_its_column_query(self):
        self.assertIn("sm.reference_type = 'IAR'", self.body)
        self.assertIn("sm.quantity_change > 0", self.body)
        self.assertIn("sm.reference_type = 'Withdrawal'", self.body)
        self.assertIn("sm.quantity_change < 0", self.body)
        self.assertIn("FROM return_items ri", self.body)

    def test_the_rows_join_back_to_their_documents(self):
        for join in ("JOIN iar i ON i.iar_id = sm.reference_id",
                     "JOIN `withdraw` w ON w.withdraw_id = sm.reference_id",
                     "JOIN `return` r ON r.return_id = ri.return_id"):
            self.assertIn(join, self.body)

    def test_the_withdrawal_rows_keep_their_line_purpose(self):
        self.assertIn("GROUP_CONCAT(DISTINCT wi.purpose SEPARATOR ' | ')", self.body)

    def test_the_return_rows_come_from_approved_documents_and_name_the_condition(self):
        self.assertIn("WHERE ri.product_id = %s AND r.status = 'Approved'", self.body)
        self.assertIn("ri.returned_quantity AS qty", self.body)
        self.assertIn("ri.condition_status", self.body)

    def test_rows_are_newest_first(self):
        self.assertEqual(self.body.count("DESC, sm.movement_id DESC"), 2)
        self.assertIn("ORDER BY r.date_returned DESC, r.return_id DESC", self.body)

    def test_the_totals_are_the_sum_of_the_rows(self):
        self.assertIn('"delivered": sum(r[\'qty\'] for r in delivered)', self.body)
        self.assertIn('"withdrawn": sum(r[\'qty\'] for r in withdrawn)', self.body)
        self.assertIn('"returned": sum(r[\'qty\'] for r in returned)', self.body)

    def test_dates_are_iso_and_the_raw_column_is_dropped(self):
        self.assertIn("row['date'] = _iso_date(row.get('rec_date'))", self.body)
        self.assertIn("row.pop('rec_date', None)", self.body)

    def test_an_unknown_product_returns_none_and_an_error_never_raises(self):
        self.assertIn("if not product:", self.body)
        self.assertIn("return None", self.body)
        self.assertIn("except Exception as e:", self.body)


class HistoryWindowScriptTests(unittest.TestCase):
    def setUp(self):
        self.js = read(JS)

    def test_one_window_per_product_and_a_second_product_opens_another(self):
        self.assertIn("var wins = {};", self.js)
        self.assertIn("function openFromTrigger(btn)", self.js)
        self.assertIn("if (existing) {", self.js)
        self.assertIn("wins[rec.id] = rec;", self.js)

    def test_the_feed_is_fetched_fresh_with_the_session(self):
        self.assertIn("fetch(rec.url, {", self.js)
        self.assertIn("credentials: 'same-origin'", self.js)

    def test_rows_open_reports_in_a_new_tab(self):
        self.assertIn("link.target = '_blank';", self.js)
        self.assertIn("link.rel = 'noopener';", self.js)

    def test_the_three_tabs_are_the_three_columns(self):
        self.assertIn("var TAB_KEYS = ['delivered', 'withdrawn', 'returned'];", self.js)
        self.assertIn("data-ih-tab", self.js)

    def test_minimize_docks_and_restores(self):
        for token in ("function minimize(rec)", "function restore(rec)",
                      "classList.add('is-minimized')",
                      "function updateDock()", "ih-dock", "function close(rec)"):
            self.assertIn(token, self.js)

    def test_the_window_drags_by_its_header(self):
        self.assertIn("data-ih-drag", self.js)
        self.assertIn("setPointerCapture", self.js)
        self.assertIn("rec.left = clamp(", self.js)

    def test_escape_closes_the_window_that_has_focus(self):
        self.assertIn("e.key !== 'Escape'", self.js)
        self.assertIn("active.closest('.ih-win')", self.js)

    def test_state_survives_a_reload_in_session_storage(self):
        self.assertIn("var STORE_KEY = 'cpsc.invHistory';", self.js)
        self.assertIn("window.sessionStorage.setItem(STORE_KEY", self.js)
        self.assertIn("function restoreStoredWindows()", self.js)
        for field in ("left: Math.round(w.left)", "top: Math.round(w.top)",
                      "tab: w.tab", "minimized: !!w.minimized"):
            self.assertIn(field, self.js)

    def test_server_text_is_never_pasted_as_markup(self):
        self.assertNotIn("innerHTML = data", self.js)
        self.assertNotIn("insertAdjacentHTML", self.js)
        self.assertNotIn("innerHTML += ", self.js)

    def test_the_script_is_plain_es5_and_loads_last_before_the_sticky_table(self):
        self.assertNotIn("=>", self.js)
        for path in SHEETS:
            text = read(path)
            self.assertLess(text.index("js/inventory_history.js"),
                            text.index("js/table_sticky_scroll.js"), path.name)


class HistoryWindowChromeTests(unittest.TestCase):
    def setUp(self):
        self.css = read(CSS)

    def test_the_window_is_fixed_without_a_backdrop(self):
        body = section(self.css, ".ih-win {", ".ih-win.is-minimized")
        self.assertIn("position: fixed", body)
        self.assertNotIn("inset: 0", body)
        self.assertNotIn("backdrop-filter", self.css)
        self.assertIn("z-index: 1200", body)

    def test_it_sits_below_the_modal_overlays(self):
        self.assertNotIn("z-index: 9999", self.css)

    def test_minimized_windows_and_the_dock_exist(self):
        self.assertIn(".ih-win.is-minimized { display: none; }", self.css)
        dock = section(self.css, ".ih-dock {", ".ih-dock[hidden]")
        self.assertIn("position: fixed", dock)
        self.assertIn("bottom: 18px", dock)
        self.assertIn("flex-direction: column-reverse", dock)

    def test_tabs_and_row_chips_are_styled(self):
        for selector in (".ih-tab.is-active", ".ih-tab-count", ".ih-row",
                         ".ih-qty.is-in", ".ih-qty.is-out", ".ih-chip-svc", ".ih-chip-unserv"):
            self.assertIn(selector, self.css)

    def test_the_condition_chips_name_tokens_that_actually_exist(self):
        # A misspelled suffix falls back to the LIGHT value inside a dark
        # window, which is how the chips shipped unreadable.
        dark = read(ROOT / "static" / "css" / "dark-theme.css")
        for name in ("--dk-chip-ok-bg", "--dk-chip-ok-fg", "--dk-chip-ok-bd",
                     "--dk-icon-bad-bg", "--dk-icon-bad-fg", "--dk-icon-bad-bd"):
            self.assertIn(name + ":", dark)
            self.assertIn("var(" + name, self.css)
        for broken in ("--dk-chip-ok-text", "--dk-chip-ok-edge",
                       "--dk-chip-partial-text", "--dk-chip-partial-edge"):
            self.assertNotIn(broken, self.css)
        svc = section(self.css, ".ih-chip-svc {", "\n")
        self.assertIn("#14532d", svc)
        unserv = section(self.css, ".ih-chip-unserv {", "\n")
        self.assertIn("#a12622", unserv)

    def test_every_colour_resolves_through_a_dark_token(self):
        self.assertIn("var(--dk-surface, #ffffff)", self.css)
        self.assertIn("var(--dk-muted, ", self.css)
        self.assertIn("var(--dk-sky, #53c5f1)", self.css)
        self.assertIn("var(--dk-strong, ", self.css)

    def test_the_new_assets_stay_lf(self):
        for path in (CSS, JS):
            data = path.read_bytes()
            self.assertNotIn(b"\r\n", data, path.name)


if __name__ == "__main__":
    unittest.main()
