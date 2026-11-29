"""Per-module audit modal (stdlib unittest, no database).

    python -m unittest discover -s tests -v

The modal is one shared engine: an area allowlist maps a working module to the
audit rows that belong to it, and `/audit/events` serves the newest slice as
JSON. These tests lock the mapping (a path prefix must never leak into a
sibling module), the two roles' visibility rules (staff lose the IP column and
the sign-in family), the endpoint guards, and the template wiring on every
working page plus both registers.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "CRUD_Operations" / "User_Authentication_and_Management"))

TPL = ROOT / "Templates"


class AreaMappingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import crud_audit
        cls.audit = crud_audit

    def test_every_working_module_has_an_area(self):
        self.assertEqual(
            set(self.audit.AUDIT_AREAS),
            {"pr", "iar", "withdraw", "return", "inventory", "product"})

    def test_every_area_has_a_label_and_paths(self):
        for key, spec in self.audit.AUDIT_AREAS.items():
            with self.subTest(area=key):
                self.assertTrue(spec["label"])
                self.assertTrue(spec["paths"])

    def test_area_label_helper_degrades_to_blank(self):
        self.assertEqual(self.audit.get_area_label("pr"), "Purchase Requests")
        self.assertEqual(self.audit.get_area_label("nope"), "")

    def test_paths_are_matched_as_exact_or_child(self):
        """`/pr` must not capture `/products`, and `/po` not `/products`."""
        clause, params = self.audit._audit_where(area="product")
        self.assertIn("(path = %s OR path LIKE %s)", clause)
        self.assertIn("/products", params)
        self.assertIn("/products/%", params)
        self.assertNotIn("/pr", params)

    def test_inventory_includes_the_stock_moving_approvals(self):
        clause, params = self.audit._audit_where(area="inventory")
        for action in ("approve_delivery_action", "complete_delivery_action",
                       "approve_withdrawal_action", "approve_return_action"):
            with self.subTest(action=action):
                self.assertIn(action, params)
        self.assertIn("/inventory", params)
        self.assertIn("/reports/stock-movement", params)

    def test_unknown_area_adds_no_area_clause(self):
        clause, params = self.audit._audit_where(area="nope")
        self.assertNotIn("path =", clause)
        self.assertEqual(params, [])

    def test_hide_auth_is_the_staff_rule(self):
        clause, params = self.audit._audit_where(area="pr", hide_auth=True)
        self.assertIn("action NOT LIKE %s", clause)
        self.assertIn("auth.%", params)

    def test_period_and_category_still_degrade(self):
        for period in ("nope", "", None):
            clause, params = self.audit._audit_where(period=period)
            self.assertNotIn("created_at", clause)
            self.assertEqual(params, [])
        clause, _ = self.audit._audit_where(period="7d")
        self.assertIn("INTERVAL 6 DAY", clause)
        clause, _ = self.audit._audit_where(category="auth")
        self.assertIn("action LIKE %s", clause)

    def test_rows_accept_a_limit_without_changing_the_clause(self):
        import inspect
        src = inspect.getsource(self.audit.get_audit_rows)
        self.assertIn("LIMIT %s", src)
        self.assertIn("int(limit)", src)

    def test_count_uses_the_same_where_builder(self):
        import inspect
        src = inspect.getsource(self.audit.get_audit_count)
        self.assertIn("_audit_where", src)
        self.assertIn("COUNT(*)", src)


class ReportAreaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import App
        cls.App = App

    def test_every_register_kind_maps_to_a_real_area(self):
        import crud_audit
        self.assertEqual(set(self.App._REPORT_AUDIT_AREA),
                         {"pr", "delivery", "iar", "withdraw", "return",
                          "inventory", "stock-movement"})
        for area in self.App._REPORT_AUDIT_AREA.values():
            with self.subTest(area=area):
                self.assertIn(area, crud_audit.AUDIT_AREAS)

    def test_stock_movement_register_belongs_to_inventory(self):
        self.assertEqual(self.App._REPORT_AUDIT_AREA["stock-movement"], "inventory")

    def test_report_context_carries_the_area(self):
        import inspect
        src = inspect.getsource(self.App._report_context)
        self.assertIn('"audit_area"', src)


class EndpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import App
        cls.App = App
        cls.bind = App.app.url_map.bind("localhost")

    def client(self, role=None):
        client = self.App.app.test_client()
        if role:
            with client.session_transaction() as sess:
                sess["user_id"] = 1
                sess["username"] = "tester"
                sess["role"] = role
                sess["full_name"] = "Test User"
        return client

    def test_route_is_its_own_rule(self):
        self.assertEqual(self.bind.match("/audit/events"),
                         ("audit_events_fragment", {}))

    def test_anonymous_gets_json_401_not_a_redirect(self):
        res = self.client().get("/audit/events?area=pr")
        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.mimetype, "application/json")
        self.assertFalse(res.get_json()["ok"])

    def test_unknown_area_is_refused(self):
        res = self.client("Admin").get("/audit/events?area=chat")
        self.assertEqual(res.status_code, 400)
        self.assertFalse(res.get_json()["ok"])

    def test_retired_users_area_cannot_be_queried(self):
        """Users was removed from the module map when the nav entry replaced it.

        Without this, Staff could read admin user-management events through the
        fragment even though `/admin/users` itself redirects them to login.
        """
        self.assertNotIn("users", self.App.AUDIT_AREAS)
        res = self.client("Staff").get("/audit/events?area=users")
        self.assertEqual(res.status_code, 400)
        self.assertFalse(res.get_json()["ok"])

    def test_admin_and_staff_visibility_rules(self):
        calls = {}

        def fake_rows(**kwargs):
            calls.update(kwargs)
            return [{"log_id": 1, "created_at": None, "username": "u",
                     "role": "Admin", "action": "add_pr_action",
                     "action_label": "Add pr", "entity": "pr_id",
                     "entity_id": 7, "detail": "x", "ip": "127.0.0.1",
                     "method": "POST", "path": "/pr/add", "status": 302,
                     "entity_label": "Purchase request"}]

        original_rows, original_count = self.App.get_audit_rows, self.App.get_audit_count
        self.App.get_audit_rows = fake_rows
        self.App.get_audit_count = lambda **kwargs: 3
        try:
            admin = self.client("Admin").get("/audit/events?area=pr").get_json()
            self.assertTrue(admin["ok"])
            self.assertEqual(admin["count"], 3)
            self.assertEqual(calls["hide_auth"], False)
            self.assertIn("127.0.0.1", admin["html"])   # Admin sees the address

            calls.clear()
            staff = self.client("Staff").get("/audit/events?area=pr").get_json()
            self.assertTrue(staff["ok"])
            self.assertEqual(calls["hide_auth"], True)
            self.assertNotIn("127.0.0.1", staff["html"])  # Staff never does
        finally:
            self.App.get_audit_rows = original_rows
            self.App.get_audit_count = original_count

    def test_period_is_allowlisted(self):
        seen = {}

        def fake_rows(**kwargs):
            seen.update(kwargs)
            return []

        original_rows, original_count = self.App.get_audit_rows, self.App.get_audit_count
        self.App.get_audit_rows = fake_rows
        self.App.get_audit_count = lambda **kwargs: 0
        try:
            self.client("Admin").get("/audit/events?area=pr&period=banana")
            self.assertEqual(seen["period"], "all")
        finally:
            self.App.get_audit_rows = original_rows
            self.App.get_audit_count = original_count


class TemplateWiringTests(unittest.TestCase):
    TARGETS = [
        ("Admin Dashboards/admin_pr_management.html", "pr"),
        ("Admin Dashboards/admin_delivery_dashboard.html", "iar"),
        ("Admin Dashboards/admin_withdraw_dashboard.html", "withdraw"),
        ("Admin Dashboards/admin_return_dashboard.html", "return"),
        ("Admin Dashboards/admin_inventory_dashboard.html", "inventory"),
        ("Admin Dashboards/product_management.html", "product"),
        ("Staff Dashboards/staff_pr_management.html", "pr"),
        ("Staff Dashboards/staff_delivery_dashboard.html", "iar"),
        ("Staff Dashboards/staff_withdraw_dashboard.html", "withdraw"),
        ("Staff Dashboards/staff_return_dashboard.html", "return"),
        ("Staff Dashboards/staff_inventory_dashboard.html", "inventory"),
        ("Staff Dashboards/staff_product_management.html", "product"),
        ("Admin Dashboards/admin_reports_register.html", "{{ audit_area }}"),
        ("Staff Dashboards/staff_reports_register.html", "{{ audit_area }}"),
    ]

    def test_every_working_page_carries_the_modal(self):
        for rel, area in self.TARGETS:
            with self.subTest(template=rel):
                raw = (TPL / rel).read_bytes()
                text = raw.decode("utf-8")
                self.assertEqual(raw.count(b"\r\n"), raw.count(b"\n"))
                self.assertIn(f'data-audit-open="{area}"', text)
                self.assertIn('{% include "_module_audit_modal.html" %}', text)
                self.assertIn("module_audit.css", text)
                self.assertIn("module_audit.js", text)
                self.assertEqual(text.count("module-audit-modal"), 0)  # from the partial
                self.assertEqual(text.count("data-audit-open"), 1)

    def test_modal_partial_is_body_level_and_spinner_free(self):
        text = (TPL / "_module_audit_modal.html").read_text(encoding="utf-8")
        for token in ('id="module-audit-modal"', "data-fragment-url",
                      'id="module-audit-body"', 'id="module-audit-period"',
                      "module-audit-count", "data-audit-close"):
            with self.subTest(token=token):
                self.assertIn(token, text)
        self.assertNotIn("main-wrapper", text)

    def test_rows_partial_has_no_inline_handlers(self):
        text = (TPL / "_module_audit_rows.html").read_text(encoding="utf-8")
        self.assertIn("show_ip", text)
        self.assertIn("audit-empty", text)
        self.assertNotIn("onclick", text)

    def test_script_never_writes_server_text_as_markup(self):
        js = (ROOT / "static/js/module_audit.js").read_text(encoding="utf-8")
        self.assertIn("textContent", js)
        self.assertNotIn("innerHTML = data.error", js)
        self.assertNotIn("innerHTML = message", js)
        for token in ("Escape", "e.target === modal", "data-audit-close", "fetch("):
            with self.subTest(token=token):
                self.assertIn(token, js)

    def test_users_page_has_no_audit_modal(self):
        """The Users toolbar no longer opens a module modal.

        Owner decision 2026-11-03: the trail lives on the dedicated Audit Log
        page, reached from its own Admin-only sidebar entry.
        """
        text = (TPL / "Admin Dashboards/user_management.html").read_text(encoding="utf-8")
        self.assertNotIn("data-audit-open", text)
        self.assertNotIn('_module_audit_modal.html', text)
        self.assertNotIn("module_audit.css", text)
        self.assertNotIn("module_audit.js", text)


class AdminAuditNavTests(unittest.TestCase):
    ADMIN = sorted((TPL / "Admin Dashboards").glob("*.html"))
    STAFF = sorted((TPL / "Staff Dashboards").glob("*.html"))

    def test_every_admin_sheet_has_the_audit_log_nav_entry(self):
        self.assertGreaterEqual(len(self.ADMIN), 14)
        for path in self.ADMIN:
            text = path.read_text(encoding="utf-8")
            with self.subTest(template=path.name):
                self.assertIn("url_for('admin_audit_log')", text)
                self.assertIn("<span>Audit Log</span>", text)
                self.assertIn('href="#i-clock"', text)

    def test_only_the_audit_page_marks_the_entry_active(self):
        for path in self.ADMIN:
            text = path.read_text(encoding="utf-8")
            line = next(line for line in text.splitlines()
                        if "nav-btn" in line and "url_for('admin_audit_log')" in line)
            with self.subTest(template=path.name):
                self.assertEqual(" active" in line,
                                 path.name == "admin_audit_log.html")

    def test_staff_sheets_never_expose_the_admin_log(self):
        for path in self.STAFF:
            with self.subTest(template=path.name):
                self.assertNotIn("admin_audit_log",
                                 path.read_text(encoding="utf-8"))


class AuditTableLayoutTests(unittest.TestCase):
    def test_rows_declare_fixed_columns(self):
        partial = (TPL / "_module_audit_rows.html").read_text(encoding="utf-8")
        self.assertIn("<colgroup>", partial)
        for cls in ("audit-col-when", "audit-col-user", "audit-col-action",
                    "audit-col-record", "audit-col-detail", "audit-col-ip",
                    "audit-col-status"):
            with self.subTest(column=cls):
                self.assertIn(cls, partial)
        self.assertIn('class="audit-detail"', partial)
        self.assertIn('class="audit-ip"', partial)

    def test_css_wraps_detail_instead_of_letting_it_run_under_ip(self):
        css = (ROOT / "static/css/module_audit.css").read_text(encoding="utf-8")
        self.assertIn("table-layout: fixed", css)
        self.assertIn("overflow-wrap: anywhere", css)
        self.assertNotIn("max-width: 320px", css)


if __name__ == "__main__":
    unittest.main()
