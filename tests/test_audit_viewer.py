"""Audit Log viewer (stdlib unittest, no database).

    python -m unittest discover -s tests -v

The viewer is read-only by contract: it can filter and page the append-only
trail, never edit or delete a row. These tests lock the route guard, the
friendly-label helpers and the template chrome (KPI strip, sticky table,
body-level detail modal, Users toolbar link).
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "CRUD_Operations" / "User_Authentication_and_Management"))

TEMPLATE = ROOT / "Templates" / "Admin Dashboards" / "admin_audit_log.html"


class AuditRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import App  # noqa: WPS433 (imports the Flask app, no DB access)
        cls.App = App
        cls.bind = App.app.url_map.bind("localhost")

    def test_route_is_its_own_rule(self):
        self.assertEqual(self.bind.match("/admin/audit"),
                         ("admin_audit_log", {}))

    def test_anonymous_is_sent_to_login(self):
        res = self.App.app.test_client().get("/admin/audit", follow_redirects=False)
        self.assertEqual(res.status_code, 302)
        self.assertIn("/login", res.headers["Location"])

    def test_handler_reads_the_trail_and_never_writes(self):
        import inspect
        src = inspect.getsource(self.App.admin_audit_log)
        self.assertIn("get_audit_rows", src)
        self.assertIn("get_audit_summary", src)
        self.assertIn("admin_audit_log.html", src)
        self.assertIn("paginate", src)
        self.assertNotIn("record_event", src)
        self.assertNotIn("UPDATE", src)
        self.assertNotIn("DELETE", src)

    def test_unknown_filter_values_degrade_to_all(self):
        import inspect
        src = inspect.getsource(self.App.admin_audit_log)
        self.assertIn('period not in ("all", "today", "7d", "30d")', src)
        self.assertIn('category not in ("all", "auth", "data")', src)


class AuditHelperTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import crud_audit
        cls.audit = crud_audit

    def test_friendly_action_labels(self):
        self.assertEqual(self.audit._action_label("auth.login.success"), "Signed in")
        self.assertEqual(self.audit._action_label("auth.login.failed"), "Sign-in failed")
        self.assertEqual(self.audit._action_label("auth.logout"), "Signed out")
        self.assertEqual(self.audit._action_label("admin_approve_user_action"),
                         "Admin approve user")
        self.assertEqual(self.audit._action_label(None), "—")

    def test_friendly_entity_labels(self):
        self.assertEqual(self.audit._entity_label("pr_id"), "Purchase request")
        self.assertEqual(self.audit._entity_label("withdraw_id"), "Withdrawal")
        self.assertEqual(self.audit._entity_label("custom_key"), "Custom key")
        self.assertEqual(self.audit._entity_label(""), "—")

    def test_filters_are_allowlisted(self):
        self.assertEqual(set(self.audit.PERIODS), {"all", "today", "7d", "30d"})
        self.assertEqual(set(self.audit.CATEGORIES), {"all", "auth", "data"})


class AuditTemplateTests(unittest.TestCase):
    def setUp(self):
        self.raw = TEMPLATE.read_bytes()
        self.text = self.raw.decode("utf-8")

    def test_template_is_crlf(self):
        self.assertEqual(self.raw.count(b"\r\n"), self.raw.count(b"\n"))

    def test_page_order_is_system_default(self):
        text = self.text
        self.assertLess(text.index("<h1>Audit Log</h1>"),
                        text.index("cards-grid"))
        self.assertLess(text.index("cards-grid"), text.index("control-card"))
        self.assertLess(text.index("control-card"), text.index("table-card"))

    def test_table_is_sticky_and_paged(self):
        for token in ('class="table-card table-scroll-card"',
                      "table-scroll-mirror", "data-table-scroll",
                      '{% include "_pager.html" %}',
                      "table_sticky_scroll.js"):
            with self.subTest(token=token):
                self.assertIn(token, self.text)

    def test_viewer_is_read_only(self):
        for token in ("btn-edit", "btn-delete", "btn-approve", "btn-reject",
                      "openEditModal", "openDeleteUserModal"):
            with self.subTest(token=token):
                self.assertNotIn(token, self.text)

    def test_detail_modal_is_body_level(self):
        self.assertGreater(self.text.index('id="audit-detail-modal"'),
                           self.text.index('class="main-wrapper"'))
        self.assertIn('class="modal-overlay hidden"', self.text)

    def test_scripts_include_header_and_modal_binders(self):
        for token in ("filter-panel.js", "audit_logic.js", "ui_helpers.js"):
            with self.subTest(token=token):
                self.assertIn(token, self.text)
        js = (ROOT / "static/js/audit_logic.js").read_text(encoding="utf-8")
        self.assertIn("openAuditModal", js)
        self.assertIn("Escape", js)
        self.assertIn("e.target === modal", js)

    def test_full_log_is_reached_from_the_admin_sidebar(self):
        """The paged log is its own Admin nav entry (owner call 2026-11-03).

        The Users toolbar no longer hosts an audit button; the sidebar entry is
        the surface, and the module modal footer is the shortcut into it.
        """
        nav_line = next(line for line in self.text.splitlines()
                        if "nav-btn" in line and "url_for('admin_audit_log')" in line)
        self.assertIn("nav-sec-others active", nav_line)
        self.assertIn("<span>Audit Log</span>", nav_line)
        modal = (ROOT / "Templates" / "_module_audit_modal.html").read_text(encoding="utf-8")
        self.assertIn("admin_audit_log", modal)
        users = (ROOT / "Templates" / "Admin Dashboards" / "user_management.html")
        self.assertNotIn("data-audit-open", users.read_text(encoding="utf-8"))

    def test_clock_glyph_exists(self):
        sprite = (ROOT / "static/js/action-icons.js").read_text(encoding="utf-8")
        self.assertIn("'i-clock'", sprite)


if __name__ == "__main__":
    unittest.main()
