"""Dashboard KPI grid tests (stdlib unittest, no database).

The 2026-12-08 owner layout: THREE rows, each holding two labelled trios,
so one line reads six cards -
    Row 1   Inventory                 | Purchase Requests
    Row 2   Deliveries (DR)           | Acceptance (IAR)
    Row 3   Withdrawals (RIS)         | Returns
Each trio is a small uppercase label spanning its three cards, and each card
is a button that opens `GET /dashboard/kpi-peek` - a record list for that
bucket - whose footer links into the module page already filtered the same
way.

These tests pin the row builder, each module's card vocabulary (label,
bucket, icon, tone), the peek allowlist, the endpoint guards and the 50-row
cap, the markup on both sheets, the token-first CSS contract and the ES5
script. They never touch MySQL: every data read is patched.
"""

import inspect
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import App  # noqa: E402  (import after sys.path is prepared)


ROOT = Path(__file__).resolve().parents[2]
ADMIN_DASH = ROOT / "Templates" / "Admin Dashboards" / "admin_dashboard.html"
STAFF_DASH = ROOT / "Templates" / "Staff Dashboards" / "staff_dashboard.html"
ADMIN_CSS = ROOT / "static" / "css" / "admin_dashboard.css"
STAFF_CSS = ROOT / "static" / "css" / "staff_dashboard.css"
KPI_JS = ROOT / "static" / "js" / "dashboard_kpi.js"


def read(path):
    return path.read_text(encoding="utf-8")


def read_bytes(path):
    return path.read_bytes()


class _FakeCursor:
    def __init__(self, row=None):
        self.row = row or {}

    def execute(self, sql, params=None):
        pass

    def fetchone(self):
        return dict(self.row)

    def close(self):
        pass


class _FakeConn:
    def __init__(self, row=None):
        self._cursor = _FakeCursor(row)

    def cursor(self, dictionary=True):
        return self._cursor

    def close(self):
        pass


def _stock_cards():
    return App._stock_kpi_cards({
        "in_stock_count": 7,
        "low_stock_count": 3,
        "out_of_stock_count": 2,
    })


class SectionBuilderTests(unittest.TestCase):
    def test_three_rows_of_two_trios_in_display_order(self):
        rows = App._dashboard_kpi_sections(_stock_cards())
        self.assertEqual(len(rows), 3)
        for row in rows:
            self.assertEqual(len(row), 2)
        self.assertEqual([[s["key"] for s in row] for row in rows],
                         [["inventory", "pr"], ["dr", "iar"],
                          ["withdraw", "return"]])
        self.assertEqual([[s["title"] for s in row] for row in rows],
                         [["Inventory", "Purchase Requests"],
                          ["Deliveries (DR)", "Acceptance (IAR)"],
                          ["Withdrawals (RIS)", "Returns"]])

    def test_inventory_trio_is_the_three_stock_cards(self):
        cards = _stock_cards()
        rows = App._dashboard_kpi_sections(cards)
        self.assertIs(rows[0][0]["cards"], cards)
        self.assertEqual([c["bucket"] for c in rows[0][0]["cards"]],
                         ["in_stock", "low", "out"])

    def test_every_section_is_a_trio_and_each_card_has_a_payload(self):
        for row in App._dashboard_kpi_sections(_stock_cards()):
            for sec in row:
                with self.subTest(section=sec["key"]):
                    self.assertEqual(len(sec["cards"]), 3)
                    for card in sec["cards"]:
                        for field in ("bucket", "label", "value", "icon",
                                      "tone", "sub"):
                            self.assertIn(field, card)
                        self.assertTrue(card["bucket"])
                        self.assertTrue(card["label"].strip())

    def test_every_card_bucket_is_a_peek_slice(self):
        for row in App._dashboard_kpi_sections(_stock_cards()):
            for sec in row:
                allowed = App._KPI_PEEK_KINDS[sec["key"]]["buckets"]
                for card in sec["cards"]:
                    with self.subTest(section=sec["key"], bucket=card["bucket"]):
                        self.assertIn(card["bucket"], allowed)

    def test_peek_kinds_match_the_row_titles(self):
        row_keys = tuple(key for row in App._DASH_KPI_ROWS for key, _ in row)
        self.assertEqual(tuple(App._KPI_PEEK_KINDS), row_keys)
        for row in App._DASH_KPI_ROWS:
            for key, title in row:
                with self.subTest(kind=key):
                    label = App._KPI_PEEK_KINDS[key]["label"]
                    if key == "inventory":
                        # The ledger's own page name, used as the module label.
                        self.assertEqual(label, "Stock Inventory")
                    else:
                        self.assertEqual(label, title)


class BuilderVocabularyTests(unittest.TestCase):
    def test_pr_trio_leads_with_pending_and_awaits_procurement(self):
        conn = _FakeConn({"total": 9, "pending": 3,
                          "awaiting_procurement": 4,
                          "dual_approved": 2, "rejected": 1})
        with mock.patch.object(App, "get_db_connection", return_value=conn):
            cards = App._pr_dashboard_kpis()
        self.assertEqual(
            [(c["bucket"], c["label"], c["icon"], c["tone"], c["value"])
             for c in cards],
            [("pending", "Pending PR", "k-alert", "amber", "3"),
             ("awaiting", "Awaiting Procurement", "k-check", "blue", "4"),
             ("dual", "Fully Approved", "k-checks", "green", "2")])

    def test_awaiting_procurement_is_its_own_sql_arm(self):
        # Director-approved AND procurement still Pending - the retired
        # "Director Approved" card counted every approval, including the ones
        # procurement had already cleared, so its number never matched the
        # queue it described.
        src = inspect.getsource(App._pr_dashboard_kpis)
        self.assertIn("awaiting_procurement", src)
        self.assertIn("SUM(status = 'Approved' AND COALESCE(po_status, "
                      "'Pending') = 'Pending')", src)

    def test_dr_trio_matches_the_delivery_page(self):
        counts = {"Total": 6, "Pending": 2, "Received": 3, "Cancelled": 1}
        with mock.patch.object(App, "get_dr_status_counts",
                               return_value=counts):
            cards = App._dr_dashboard_kpis()
        self.assertEqual(
            [(c["bucket"], c["label"], c["icon"], c["tone"], c["value"])
             for c in cards],
            [("pending", "Pending Delivery", "k-pending", "amber", "2"),
             ("received", "Received Delivery", "k-checks", "green", "3"),
             ("cancelled", "Cancelled Delivery", "i-x", "red", "1")])

    def test_iar_trio_matches_the_acceptance_page(self):
        conn = _FakeConn({"total": 8, "pending": 2, "injected": 3})
        with mock.patch.object(App, "get_db_connection", return_value=conn), \
             mock.patch.object(App, "get_iar_status_counts",
                               return_value={"complete": 2, "partial": 1}):
            cards = App._iar_dashboard_kpis()
        self.assertEqual(
            [(c["bucket"], c["label"], c["icon"], c["tone"], c["value"])
             for c in cards],
            [("pending", "Pending IAR", "k-pending", "amber", "2"),
             ("complete", "Complete IAR", "k-checks", "green", "2"),
             ("partial", "Partial IAR", "k-alert", "orange", "1")])

    def test_withdraw_trio_matches_the_ris_page(self):
        kpi = {"total": 5, "pending": 2, "approved": 2, "rejected": 1}
        with mock.patch.object(App, "_withdraw_kpi", return_value=kpi):
            cards = App._withdraw_dashboard_kpis()
        self.assertEqual(
            [(c["bucket"], c["label"], c["icon"], c["tone"], c["value"])
             for c in cards],
            [("pending", "Pending Withdrawal", "k-pending", "amber", "2"),
             ("approved", "Approved Withdrawal", "k-checks", "green", "2"),
             ("rejected", "Rejected Withdrawal", "k-reject", "red", "1")])

    def test_return_trio_matches_the_return_page(self):
        kpi = {"total": 4, "pending": 1, "approved": 2, "rejected": 1}
        with mock.patch.object(App, "_return_kpi", return_value=kpi):
            cards = App._return_dashboard_kpis()
        self.assertEqual(
            [(c["bucket"], c["label"], c["icon"], c["tone"], c["value"])
             for c in cards],
            [("pending", "Pending Return", "k-pending", "amber", "1"),
             ("approved", "Approved Return", "k-checks", "green", "2"),
             ("rejected", "Rejected Return", "k-reject", "red", "1")])

    def test_failed_reads_degrade_to_zero_never_raise(self):
        def boom(*args, **kwargs):
            raise RuntimeError("down")
        with mock.patch.object(App, "get_db_connection", side_effect=boom), \
             mock.patch.object(App, "get_dr_status_counts", side_effect=boom), \
             mock.patch.object(App, "get_iar_status_counts", side_effect=boom), \
             mock.patch.object(App, "_withdraw_kpi", side_effect=boom), \
             mock.patch.object(App, "_return_kpi", side_effect=boom):
            for builder in (App._pr_dashboard_kpis, App._dr_dashboard_kpis,
                            App._iar_dashboard_kpis,
                            App._withdraw_dashboard_kpis,
                            App._return_dashboard_kpis):
                with self.subTest(builder=builder.__name__):
                    cards = builder()
                    self.assertTrue(cards)
                    for card in cards:
                        self.assertEqual(card["value"], "0")


class PeekCellTests(unittest.TestCase):
    def test_blank_values_read_an_em_dash(self):
        for value in (None, "", "   "):
            self.assertEqual(App._peek_cell(value), "\u2014")

    def test_values_are_stripped_and_stringified(self):
        self.assertEqual(App._peek_cell("  DR-001 "), "DR-001")
        self.assertEqual(App._peek_cell(7), "7")

    def test_party_prefers_the_full_name(self):
        row = {"Firstname": "Jose", "Lastname": "Rizal", "username": "jrizal"}
        self.assertEqual(App._peek_party(row), "Jose Rizal")

    def test_party_falls_back_to_the_username(self):
        self.assertEqual(App._peek_party({"username": "cj"}), "cj")
        self.assertEqual(App._peek_party({}), "\u2014")


class PeekRowsTests(unittest.TestCase):
    """Each kind returns its own columns and a module URL on its own page."""

    def assertUrl(self, url, path, **params):
        self.assertTrue(url.startswith(path), url)
        for key, value in params.items():
            self.assertIn(f"{key}={value}", url)

    def test_inventory_buckets_filter_the_ledger(self):
        items = [{"product_id": 7, "product_name": "Bondpaper A4",
                  "category": "Consumables", "current_stock": 9,
                  "reorder_level": 5}]
        for bucket, status in (("in_stock", "In Stock"), ("low", "Low Stock"),
                               ("out", "Out of Stock")):
            with self.subTest(bucket=bucket), \
                 App.app.test_request_context(), \
                 mock.patch.object(App, "get_inventory_items",
                                   return_value=[] if bucket != "in_stock"
                                   else items) as read_items:
                columns, rows, url = App._kpi_peek_rows("inventory", bucket,
                                                        "Admin")
                read_items.assert_called_once_with(stock_status=status,
                                                   received_only=True)
                self.assertEqual(columns,
                                 ["Code", "Item Name", "Category", "On Hand",
                                  "Reorder", "Status"])
                self.assertUrl(url, "/admin/inventory",
                               stock_status=status.replace(" ", "+"))
                if bucket == "in_stock":
                    self.assertEqual(rows[0][0], App._product_code(7))
                    self.assertEqual(rows[0][5], "In Stock")

    def test_pr_buckets_map_to_the_page_filters(self):
        cases = {
            "pending": {"status_filter": "Pending"},
            "awaiting": {"status_filter": "Approved",
                         "po_status_filter": "Pending"},
            "dual": {"status_filter": "Approved",
                     "po_status_filter": "Approved"},
        }
        for bucket, expected in cases.items():
            with self.subTest(bucket=bucket), \
                 App.app.test_request_context(), \
                 mock.patch.object(App, "get_all_purchase_requests",
                                   return_value=[]) as reader:
                _cols, _rows, url = App._kpi_peek_rows("pr", bucket, "Admin")
                self.assertEqual(reader.call_args.kwargs,
                                 dict(user_id=None, **expected))
                self.assertUrl(url, "/pr", **expected)

    def test_dr_buckets_land_on_the_deliveries_tab(self):
        for bucket, status in (("pending", "Pending"),
                               ("received", "Received"),
                               ("cancelled", "Cancelled")):
            with self.subTest(bucket=bucket), \
                 App.app.test_request_context(), \
                 mock.patch.object(App, "get_all_delivery_receipts",
                                   return_value=[]) as reader:
                _cols, _rows, url = App._kpi_peek_rows("dr", bucket, "Admin")
                reader.assert_called_once_with(status_filter=status)
                self.assertUrl(url, "/delivery", tab="dr", dr_status=status)

    def test_iar_buckets_land_on_the_acceptance_tab(self):
        cases = {
            "complete": {"partial_filter": "Complete"},
            "partial": {"partial_filter": "Partial"},
            "pending": {"status_filter": "Pending"},
        }
        for bucket, expected in cases.items():
            with self.subTest(bucket=bucket), \
                 App.app.test_request_context(), \
                 mock.patch.object(App, "get_all_deliveries",
                                   return_value=[]) as reader:
                _cols, _rows, url = App._kpi_peek_rows("iar", bucket, "Admin")
                self.assertUrl(url, "/delivery", tab="iar", **expected)
                kwargs = reader.call_args.kwargs
                self.assertEqual(kwargs.get("partial_filter"),
                                 expected.get("partial_filter", "All"))
                self.assertEqual(kwargs.get("status_filter"),
                                 expected.get("status_filter", "All"))

    def test_withdraw_and_return_filter_by_status(self):
        for kind, reader, page in (
                ("withdraw", "get_all_withdrawals", "/admin/withdraw"),
                ("return", "get_all_returns", "/admin/returns")):
            with self.subTest(kind=kind), \
                 App.app.test_request_context(), \
                 mock.patch.object(App, reader, return_value=[]) as read_slip:
                _cols, _rows, url = App._kpi_peek_rows(kind, "approved",
                                                       "Admin")
                self.assertEqual(read_slip.call_args.kwargs,
                                 {"status_filter": "Approved", "user_id": None})
                self.assertUrl(url, page, status_filter="Approved")


class PeekEndpointTests(unittest.TestCase):
    def client(self, role=None):
        client = App.app.test_client()
        if role:
            with client.session_transaction() as sess:
                sess["user_id"] = 1
                sess["username"] = "tester"
                sess["role"] = role
                sess["full_name"] = "Test User"
        return client

    def test_route_is_its_own_rule(self):
        bind = App.app.url_map.bind("localhost")
        self.assertEqual(bind.match("/dashboard/kpi-peek"),
                         ("dashboard_kpi_peek", {}))

    def test_anonymous_gets_json_401(self):
        res = self.client().get("/dashboard/kpi-peek?kind=pr&bucket=pending")
        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.mimetype, "application/json")
        self.assertFalse(res.get_json()["ok"])

    def test_non_dashboard_role_is_refused(self):
        client = App.app.test_client()
        with client.session_transaction() as sess:
            sess["user_id"] = 1
            sess["role"] = "Guest"
        res = client.get("/dashboard/kpi-peek?kind=pr&bucket=pending")
        self.assertEqual(res.status_code, 403)
        self.assertFalse(res.get_json()["ok"])

    def test_unknown_kind_or_bucket_is_refused(self):
        client = self.client("Admin")
        for query in ("kind=chat&bucket=pending", "kind=pr&bucket=everything",
                      "kind=&bucket="):
            with self.subTest(query=query):
                res = client.get("/dashboard/kpi-peek?" + query)
                self.assertEqual(res.status_code, 400)
                self.assertFalse(res.get_json()["ok"])

    def test_payload_carries_columns_rows_and_the_module_url(self):
        rows = [[f"R-{i}"] for i in range(3)]
        with mock.patch.object(App, "_kpi_peek_rows",
                               return_value=(["No."], rows, "/pr")) as reader:
            res = self.client("Staff").get(
                "/dashboard/kpi-peek?kind=pr&bucket=pending"
                "&title=Pending%20PR")
        reader.assert_called_once_with("pr", "pending", "Staff")
        data = res.get_json()
        self.assertEqual(res.status_code, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(data["title"], "Pending PR")
        self.assertEqual(data["module_label"], "Purchase Requests")
        self.assertEqual(data["module_url"], "/pr")
        self.assertEqual(data["columns"], ["No."])
        self.assertEqual(data["rows"], rows)
        self.assertEqual((data["total"], data["shown"]),
                         (3, 3))
        self.assertFalse(data["truncated"])

    def test_the_list_is_capped_at_fifty_and_notes_the_total(self):
        rows = [[f"R-{i}"] for i in range(60)]
        with mock.patch.object(App, "_kpi_peek_rows",
                               return_value=(["No."], rows, "/pr")):
            data = self.client("Admin").get(
                "/dashboard/kpi-peek?kind=pr&bucket=pending").get_json()
        self.assertEqual(data["limit"], 50)
        self.assertEqual(data["shown"], 50)
        self.assertEqual(data["total"], 60)
        self.assertTrue(data["truncated"])
        self.assertEqual(len(data["rows"]), 50)

    def test_a_blank_title_falls_back_to_the_section_label(self):
        with mock.patch.object(App, "_kpi_peek_rows",
                               return_value=(["No."], [], "/delivery")):
            data = self.client("Admin").get(
                "/dashboard/kpi-peek?kind=dr&bucket=pending").get_json()
        self.assertEqual(data["title"], "Deliveries (DR)")

    def test_the_title_argument_is_capped(self):
        with mock.patch.object(App, "_kpi_peek_rows",
                               return_value=(["No."], [], "/pr")):
            data = self.client("Admin").get(
                "/dashboard/kpi-peek?kind=pr&bucket=pending&title=" + "x" * 200
            ).get_json()
        self.assertEqual(len(data["title"]), 80)

    def test_a_failing_read_answers_json_500(self):
        with mock.patch.object(App, "_kpi_peek_rows",
                               side_effect=RuntimeError("down")):
            res = self.client("Admin").get(
                "/dashboard/kpi-peek?kind=pr&bucket=pending")
        self.assertEqual(res.status_code, 500)
        self.assertFalse(res.get_json()["ok"])


class TemplateTests(unittest.TestCase):
    SHEETS = ((ADMIN_DASH, "?v=12"), (STAFF_DASH, "?v=10"))

    def test_both_sheets_loop_over_the_rows_then_the_trios(self):
        for path, _v in self.SHEETS:
            with self.subTest(template=path.name):
                doc = read(path)
                self.assertEqual(doc.count("{% for row in kpi_rows %}"), 1)
                self.assertEqual(doc.count("{% for sec in row %}"), 1)
                self.assertEqual(doc.count("{% for c in sec.cards %}"), 1)
                self.assertNotIn("{% for sec in kpi_sections %}", doc)
                self.assertNotIn("{% for c in stock_kpis %}", doc)

    def test_the_trio_label_is_a_visible_heading_over_its_cards(self):
        for path, _v in self.SHEETS:
            with self.subTest(template=path.name):
                doc = read(path)
                self.assertIn('<div class="kpi-rows">', doc)
                self.assertEqual(doc.count('<div class="kpi-rows">'), 1)
                self.assertIn('<div class="kpi-row">', doc)
                self.assertIn('<div class="kpi-group">', doc)
                self.assertIn(
                    '<h2 class="kpi-group-title">{{ sec.title }}</h2>', doc)
                self.assertIn('<div class="cards-grid">', doc)

    def test_every_card_is_a_peek_button(self):
        for path, _v in self.SHEETS:
            with self.subTest(template=path.name):
                doc = read(path)
                self.assertIn('class="metric-card kpi-card-btn"', doc)
                self.assertIn('data-kpi-kind="{{ sec.key }}"', doc)
                self.assertIn('data-kpi-bucket="{{ c.bucket }}"', doc)
                self.assertIn('data-kpi-title="{{ c.label }}"', doc)
                self.assertIn('title="{{ c.sub }}"', doc)
                self.assertIn("badge-{{ c.tone }}", doc)

    def test_the_retired_wider_grid_is_gone(self):
        for path, _v in self.SHEETS:
            with self.subTest(template=path.name):
                self.assertNotIn("kpi-cols-5", read(path))

    def test_the_peek_modal_is_body_level_and_complete(self):
        for path, _v in self.SHEETS:
            with self.subTest(template=path.name):
                doc = read(path)
                self.assertLess(doc.index('id="kpi-peek-overlay"'),
                                doc.index('class="sidebar"'))
                for token in ('id="kpi-peek-overlay"',
                              'class="kpi-peek-box"',
                              'role="dialog"', 'aria-modal="true"',
                              'id="kpi-peek-title"', 'id="kpi-peek-sub"',
                              'id="kpi-peek-body"', 'id="kpi-peek-close"',
                              'id="kpi-peek-go"',
                              'class="btn-modal-cancel"',
                              'class="btn-modal-save btn-confirm-go"'):
                    self.assertIn(token, doc)

    def test_the_script_and_stylesheet_are_wired_with_busts(self):
        for path, version in self.SHEETS:
            with self.subTest(template=path.name):
                doc = read(path)
                self.assertIn("dashboard_kpi.js') }}?v=1", doc)
                self.assertIn(version, doc)
                # The peek script runs after the filter binder, and before
                # the sticky-table script that must stay last.
                self.assertLess(doc.index("filter-panel.js') }}"),
                                doc.index("dashboard_kpi.js') }}"))

    def test_the_trio_titles_are_not_hardcoded_in_the_sheets(self):
        # Titles come from _DASH_KPI_ROWS; a hand-typed heading would drift.
        for path, _v in self.SHEETS:
            with self.subTest(template=path.name):
                doc = read(path)
                self.assertIn("{{ sec.title }}", doc)
                self.assertNotIn("Purchase Requests</h2>", doc)
                self.assertNotIn("Withdrawals (RIS)</h2>", doc)

    def test_templates_stay_crlf(self):
        for path, _v in self.SHEETS:
            with self.subTest(template=path.name):
                raw = read_bytes(path)
                self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"))


class StylesheetTests(unittest.TestCase):
    def test_both_sheets_own_the_row_and_peek_rules(self):
        for path in (ADMIN_CSS, STAFF_CSS):
            with self.subTest(sheet=path.name):
                css = read(path)
                for token in (".kpi-row",
                              ".kpi-group",
                              ".kpi-group-title",
                              "button.metric-card.kpi-card-btn",
                              ".kpi-peek-overlay",
                              ".kpi-peek-box",
                              ".kpi-peek-head",
                              ".kpi-peek-body",
                              ".kpi-peek-table",
                              ".kpi-peek-foot",
                              "z-index: 9999"):
                    self.assertIn(token, css)
                self.assertNotIn(".cards-grid.kpi-cols-5", css)

    def test_a_row_holds_two_trios_of_three_cards(self):
        for path in (ADMIN_CSS, STAFF_CSS):
            with self.subTest(sheet=path.name):
                css = read(path)
                block = css[css.index(".kpi-row {"):
                            css.index(".kpi-peek-overlay")]
                self.assertIn(
                    "grid-template-columns: repeat(2, minmax(0, 1fr))", block)
                self.assertIn(
                    ".kpi-group .cards-grid { grid-template-columns: "
                    "repeat(3, minmax(0, 1fr)); }", block)

    def test_the_trios_collapse_on_their_own_breakpoints(self):
        for path in (ADMIN_CSS, STAFF_CSS):
            with self.subTest(sheet=path.name):
                css = read(path)
                block = css[css.index(".kpi-row {"):
                            css.index(".kpi-peek-overlay")]
                self.assertIn("@media (max-width: 1100px)", block)
                self.assertIn(".kpi-row { grid-template-columns: 1fr; }",
                              block)
                self.assertIn("@media (max-width: 640px)", block)
                self.assertIn(".kpi-group .cards-grid "
                              "{ grid-template-columns: 1fr; }", block)

    def test_colours_are_token_first_so_dark_mode_needs_no_edit(self):
        for path in (ADMIN_CSS, STAFF_CSS):
            with self.subTest(sheet=path.name):
                css = read(path)
                block = css[css.index(".kpi-group-title {"):
                            css.index(".kpi-group .cards-grid")]
                self.assertIn("var(--dk-border-soft", block)
                self.assertIn("var(--dk-muted", block)

    def test_the_peek_modal_is_a_fixed_body_level_layer(self):
        for path in (ADMIN_CSS, STAFF_CSS):
            with self.subTest(sheet=path.name):
                css = read(path)
                block = css[css.index(".kpi-peek-overlay"):]
                self.assertIn("position: fixed", block)
                self.assertIn("display: none", block)
                self.assertIn(".kpi-peek-overlay.is-open", block)

    def test_the_cards_keep_the_system_metric_card_anatomy(self):
        # Owner call 2026-12-08 (second pass): the reference
        # "label / number / caption / icon-in-corner" anatomy was REVERTED.
        # The dashboard buttons must fall back to the system's own
        # .metric-card design, so neither sheet may re-grid the card or
        # dissolve .metric-main/.metric-text with display:contents.
        for path in (ADMIN_CSS, STAFF_CSS):
            with self.subTest(sheet=path.name):
                css = read(path)
                block = css[css.index("button.metric-card.kpi-card-btn {"):]
                block = block[:block.index(".kpi-peek-overlay")]
                self.assertNotIn("grid-template-areas", block)
                self.assertNotIn("grid-template-columns: minmax(0, 1fr) auto",
                                 block)
                self.assertNotIn("display: contents", block)
                for retired in ("grid-area: title;", "grid-area: value;",
                                "grid-area: icon;", "grid-area: sub;",
                                "justify-self: end"):
                    self.assertNotIn(retired, block)

    def test_every_card_in_a_line_is_the_same_size(self):
        # Owner, 2026-12-08: "make them the same size width and length to
        # all screen sizes". All three KPI lines share ONE grid
        # (.kpi-rows, grid-auto-rows: 1fr) so every row takes the height of
        # its tallest line; within a line each trio is a flex column whose
        # grid absorbs the leftover height, the cards stretch to 100%, and
        # every label reserves two wrapped lines so a long title cannot
        # shift its number. The caption carries NO reserve (the old 2.9em
        # block left dead space and did not equalise anything).
        for path in (ADMIN_CSS, STAFF_CSS):
            with self.subTest(sheet=path.name):
                css = read(path)
                block = css[css.index(".kpi-rows {"):
                            css.index(".kpi-peek-overlay")]
                self.assertIn("grid-auto-rows: 1fr", block)
                self.assertIn("display: flex", block)
                self.assertIn("flex-direction: column", block)
                self.assertIn(".kpi-group .cards-grid { flex: 1 1 auto; }",
                              block)
                self.assertIn(
                    "button.metric-card.kpi-card-btn { height: 100%; }",
                    block)
                self.assertIn("min-height: 3.15em", block)
                self.assertNotIn(
                    "button.metric-card.kpi-card-btn .metric-sub {", block)

    def test_the_footer_link_carries_its_own_green_fill(self):
        # .btn-confirm-go's green hover is scoped to .modal-overlay in
        # modals.css, and the Staff shell never defines that overlay - so the
        # peek footer must paint its own fill or the Go link ships blue.
        for path in (ADMIN_CSS, STAFF_CSS):
            with self.subTest(sheet=path.name):
                css = read(path)
                self.assertIn(".kpi-peek-foot .btn-modal-save", css)
                self.assertIn("#2e7d32", css)


class ScriptTests(unittest.TestCase):
    def setUp(self):
        self.src = read(KPI_JS)

    def test_it_calls_the_peek_endpoint_with_credentials(self):
        self.assertIn("/dashboard/kpi-peek?kind=", self.src)
        self.assertIn('credentials: "same-origin"', self.src)

    def test_it_binds_every_card_and_every_close_path(self):
        self.assertIn('querySelectorAll("[data-kpi-kind]")', self.src)
        self.assertIn('getElementById("kpi-peek-close")', self.src)
        self.assertIn('getElementById("kpi-peek-go")', self.src)
        self.assertIn('"Escape"', self.src)
        # Backdrop click must check the target, not just close on any click.
        self.assertIn("ev.target === overlay", self.src)

    def test_server_text_is_written_with_textContent_only(self):
        self.assertIn("textContent", self.src)
        # innerHTML is used ONLY to clear the body before rebuilding it; no
        # server string is ever assigned through it.
        self.assertEqual(self.src.count("innerHTML"),
                         self.src.count('innerHTML = "";'))

    def test_it_is_es5(self):
        self.assertNotIn("=>", self.src)
        self.assertNotIn("const ", self.src)
        self.assertNotIn("let ", self.src)
        self.assertNotIn("`", self.src)

    def test_it_reports_the_true_total_and_the_cap(self):
        self.assertIn('" records"', self.src)
        self.assertIn("truncated", self.src)
        self.assertIn("showing the first ", self.src)

    def test_it_explains_an_expired_session(self):
        self.assertIn("status === 401", self.src)
        self.assertIn("session expired", self.src)

    def test_it_labels_the_module_button(self):
        self.assertIn('"Go to " + label', self.src)


class SourceHygieneTests(unittest.TestCase):
    def test_the_route_and_helpers_exist_once(self):
        src = read(ROOT / "App.py")
        self.assertEqual(src.count('@app.route("/dashboard/kpi-peek")'), 1)
        self.assertEqual(src.count("def _dashboard_kpi_sections("), 1)
        self.assertEqual(src.count("def _kpi_peek_rows("), 1)

    def test_both_dashboard_routes_pass_the_rows(self):
        for func in (App.admin_dashboard, App.staff_dashboard):
            with self.subTest(route=func.__name__):
                src = inspect.getsource(func)
                self.assertIn("_dashboard_kpi_sections(", src)
                self.assertIn("kpi_rows=kpi_rows", src)


if __name__ == "__main__":
    unittest.main()
