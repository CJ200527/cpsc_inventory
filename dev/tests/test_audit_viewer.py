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

ROOT = Path(__file__).resolve().parents[2]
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
        self.assertIn('event not in ("all", "failed")', src)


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
                         "Approved a user account")
        self.assertEqual(self.audit._action_label("po_approve_pr_action"),
                         "Approved a purchase request (procurement step)")
        self.assertEqual(self.audit._action_label(None), "—")

    def test_every_label_reads_as_a_sentence_not_an_endpoint(self):
        """The client reads this page, not a developer.

        A label that still looks like `approve_pr_action` means the map drifted
        back to raw endpoint names.
        """
        for action, label in self.audit._AUDIT_ACTION_LABELS.items():
            with self.subTest(action=action):
                self.assertNotEqual(label, action)
                self.assertNotIn("_", label)
                self.assertTrue(label[0].isupper())
                self.assertIn(" ", label)

    def test_every_live_write_endpoint_has_a_plain_label(self):
        import App
        for rule in App.app.url_map.iter_rules():
            if "POST" not in (rule.methods or ()):
                continue
            if rule.endpoint in ("login", "logout", "static"):
                continue
            with self.subTest(endpoint=rule.endpoint):
                self.assertIn(rule.endpoint, self.audit._AUDIT_ACTION_LABELS)

    def test_status_reads_as_a_word(self):
        self.assertEqual(self.audit._status_label(200), "Done")
        self.assertEqual(self.audit._status_label(302), "Done")
        self.assertEqual(self.audit._status_label(403), "Blocked")
        self.assertEqual(self.audit._status_label(500), "Failed")
        self.assertEqual(self.audit._status_label(None), "—")
        self.assertEqual(self.audit._status_tone(200), "approved")
        self.assertEqual(self.audit._status_tone(403), "pending")
        self.assertEqual(self.audit._status_tone(500), "rejected")

    def test_friendly_entity_labels(self):
        self.assertEqual(self.audit._entity_label("pr_id"), "Purchase request")
        self.assertEqual(self.audit._entity_label("withdraw_id"), "Withdrawal")
        self.assertEqual(self.audit._entity_label("custom_key"), "Custom key")
        self.assertEqual(self.audit._entity_label(""), "—")
        self.assertEqual(self.audit._entity_label("delivery_id", "create_delivery_action"), "IAR")
        self.assertEqual(self.audit._entity_label(
            "delivery_id", "create_delivery_receipt_action"), "Delivery receipt")

    def test_filters_are_allowlisted(self):
        self.assertEqual(set(self.audit.PERIODS), {"all", "today", "7d", "30d"})
        self.assertEqual(set(self.audit.CATEGORIES), {"all", "auth", "data"})
        self.assertEqual(set(self.audit.EVENTS), {"all", "failed"})

    def test_failed_sign_ins_card_maps_to_one_action(self):
        """The KPI card's word never reaches SQL — it resolves to one family."""
        clause, params = self.audit._audit_where(event="failed")
        self.assertIn("action = %s", clause)
        self.assertEqual(params, ["auth.login.failed"])

    def test_unknown_event_degrades_to_every_event(self):
        clause, params = self.audit._audit_where(event="banana")
        self.assertNotIn("action = %s", clause)
        self.assertEqual(params, [])

    def test_summary_counts_data_changes(self):
        """The fifth card needs a real number to click (no database here)."""
        import inspect
        src = inspect.getsource(self.audit.get_audit_summary)
        self.assertIn('"changes": 0', src)
        self.assertIn("AS changes", src)
        self.assertIn("action NOT LIKE 'auth.%'", src)

    def test_search_reaches_the_plain_wording(self):
        """A reader searches the words on screen, not the stored endpoint."""
        clause, params = self.audit._audit_where(
            search="approved a purchase request")
        self.assertIn("action = %s", clause)
        self.assertIn("approve_pr_action", params)
        self.assertIn("po_approve_pr_action", params)
        self.assertNotIn("approved a purchase request", params)

        clause, params = self.audit._audit_where(search="delivery receipt")
        self.assertIn("entity = %s", clause)
        self.assertIn("delivery_id", params)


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

    def test_table_speaks_plain_language(self):
        """Headers read as questions an office admin can answer (2026-11-14)."""
        for header in ("<th>When</th>", "<th>User</th>", "<th>Role</th>",
                       "<th>What happened</th>", "<th>Record affected</th>",
                       "<th>Result</th>"):
            with self.subTest(header=header):
                self.assertIn(header, self.text)
        self.assertNotIn("<th>Action</th>", self.text)
        self.assertNotIn("<th>IP</th>", self.text)
        self.assertNotIn('class="audit-ip"', self.text)
        self.assertEqual(self.text.count('colspan="8"'), 1)

    def test_modal_shows_plain_fields_first_and_tech_details_collapsed(self):
        plain = self.text.index('class="audit-plain"')
        tech = self.text.index('<details class="audit-tech" id="ad-tech">')
        self.assertLess(plain, tech)
        for field in ("ad-time", "ad-user", "ad-role", "ad-action", "ad-entity",
                      "ad-detail", "ad-result"):
            with self.subTest(field=field):
                self.assertIn('id="%s"' % field, self.text)
        for tech_field in ("ad-action-raw", "ad-method", "ad-path", "ad-ip",
                           "ad-status"):
            with self.subTest(field=tech_field):
                self.assertIn('id="%s"' % tech_field, self.text)
        self.assertIn("Technical details (for IT support)", self.text)
        self.assertIn("data-result=", self.text)

    def test_kpi_cards_filter_the_table(self):
        """Every KPI card is a shortcut into the filter it counts (2026-11-14).

        Five cards fill the five-track grid, and each href lands on the filter
        that produces the number printed on it. The strip carries NO selected
        highlight (owner call 2026-11-14) so it stays uniform with every other
        dashboard; the funnel badge is what reports the applied filter.
        """
        self.assertEqual(self.text.count('class="metric-card'), 5)
        for href in ("{{ url_for('admin_audit_log') }}",
                     "{{ url_for('admin_audit_log', period='today') }}",
                     "{{ url_for('admin_audit_log', period='7d') }}",
                     "{{ url_for('admin_audit_log', category='data') }}",
                     "{{ url_for('admin_audit_log', event='failed') }}"):
            with self.subTest(href=href):
                self.assertIn(href, self.text)
        self.assertNotIn("is-active", self.text)
        self.assertIn("Records created or edited", self.text)
        self.assertIn("audit_kpi.changes", self.text)
        # The panel's own form must keep the card's choice when it re-submits.
        self.assertIn('<input type="hidden" name="event" value="{{ event }}">',
                      self.text)
        self.assertIn("badge-purple", self.text)

    def test_css_ships_the_plain_panel_styles(self):
        css = (ROOT / "static/css/user_management.css").read_text(encoding="utf-8")
        for token in (".audit-plain", "grid-template-columns: 130px",
                      ".audit-mono", ".audit-tech", ".audit-tech > summary",
                      "a.metric-card",
                      ".metric-badge.badge-purple"):
            with self.subTest(token=token):
                self.assertIn(token, css)
        self.assertNotIn(".metric-card.is-active", css)
        self.assertIn("user_management.css') }}?v=4", self.text)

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
