"""User account status model (stdlib unittest, no database).

    python -m unittest discover -s tests -v

The Users page offers ONE action per intent instead of the old
approve/reject pair doing double duty:

    Pending (0)      -> Approve (needs the admin password) or Reject
    Active (1)       -> Deactivate
    Rejected (2)     -> Approve (needs the admin password)
    Deactivated (3)  -> Activate (needs the admin password)

Only Approved_By = 1 may log in. Every transition is guarded in the data
layer, so a replayed or hand-crafted POST cannot move an account the page
would never offer. These tests lock the data-layer guards, the route
behaviour and the page chrome.
"""

import inspect
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "CRUD_Operations" / "User_Authentication_and_Management"))

TEMPLATE = ROOT / "Templates" / "Admin Dashboards" / "user_management.html"
CSS = ROOT / "static" / "css" / "user_management.css"
DARK_CSS = ROOT / "static" / "css" / "dark-theme.css"
JS = ROOT / "static" / "js" / "user_logic.js"


class StatusCodeTests(unittest.TestCase):
    """The four codes are the contract every layer agrees on."""

    @classmethod
    def setUpClass(cls):
        import crud_users
        cls.users = crud_users

    def test_codes_are_the_four_canonical_values(self):
        self.assertEqual(self.users.STATUS_PENDING, 0)
        self.assertEqual(self.users.STATUS_ACTIVE, 1)
        self.assertEqual(self.users.STATUS_REJECTED, 2)
        self.assertEqual(self.users.STATUS_DEACTIVATED, 3)

    def test_docstring_documents_the_deactivated_code(self):
        doc = self.users.__doc__ or ""
        self.assertIn("3  = Deactivated", doc)

    def test_login_gate_admits_active_only(self):
        src = inspect.getsource(self.users.login_user)
        self.assertIn("!= 1", src)
        self.assertNotIn("!= 0", src)


class TransitionTests(unittest.TestCase):
    """One writer per direction, each with the CURRENT state in the WHERE."""

    @classmethod
    def setUpClass(cls):
        import crud_users
        cls.users = crud_users

    def test_helper_puts_the_current_state_in_the_where(self):
        src = inspect.getsource(self.users._set_approval_status)
        self.assertIn("UPDATE users SET Approved_By", src)
        self.assertIn("Approved_By IN (%s)", src)
        self.assertIn("Approved_By IS NULL", src)
        self.assertIn("rowcount", src)
        self.assertIn("changed == 1", src)

    def test_approve_accepts_every_blocked_state(self):
        src = inspect.getsource(self.users.approve_user)
        self.assertIn("STATUS_ACTIVE", src)
        for state in ("STATUS_PENDING", "STATUS_REJECTED", "STATUS_DEACTIVATED"):
            self.assertIn(state, src)
        self.assertIn("allow_null=True", src)

    def test_reject_only_leaves_pending(self):
        src = inspect.getsource(self.users.reject_user)
        self.assertIn("STATUS_REJECTED", src)
        self.assertIn("(STATUS_PENDING,)", src)
        self.assertNotIn("STATUS_ACTIVE,", src)

    def test_deactivate_only_leaves_active_and_refuses_self(self):
        src = inspect.getsource(self.users.deactivate_user)
        self.assertIn("STATUS_DEACTIVATED", src)
        self.assertIn("(STATUS_ACTIVE,)", src)
        self.assertIn("requester_id", src)
        self.assertIn("return False", src)

    def test_status_lookup_normalises_null_to_pending(self):
        src = inspect.getsource(self.users.get_user_status)
        self.assertIn("int(row[0] or 0)", src)

    def test_filter_maps_the_deactivated_bucket(self):
        src = inspect.getsource(self.users.get_all_users_filtered)
        self.assertIn('approval_filter == "Deactivated"', src)
        self.assertIn("Approved_By = 3", src)
        self.assertIn("Approved_By = 0 OR Approved_By IS NULL", src)


class RouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import App
        cls.App = App
        cls.bind = App.app.url_map.bind("localhost")

    def test_three_transition_routes_are_post_only(self):
        for rule in self.App.app.url_map.iter_rules():
            if rule.rule.startswith("/admin/users/") and any(
                    s in rule.rule for s in ("approve", "reject", "deactivate")):
                self.assertEqual(rule.methods & {"POST"}, {"POST"}, rule.rule)

    def test_deactivate_route_exists(self):
        self.assertEqual(self.bind.match("/admin/users/deactivate/7",
                                         method="POST"),
                         ("admin_deactivate_user_action", {"target_id": 7}))

    def test_approve_checks_the_password_before_writing(self):
        src = inspect.getsource(self.App.admin_approve_user_action)
        self.assertLess(src.index("verify_user_password"), src.index("approve_user("))
        self.assertIn("Wrong admin password", src)

    def test_approve_flash_distinguishes_restored_access(self):
        src = inspect.getsource(self.App.admin_approve_user_action)
        self.assertIn("prev == 3", src)
        self.assertIn("prev == 2", src)
        self.assertIn("login restored", src)

    def test_deactivate_refuses_your_own_account(self):
        src = inspect.getsource(self.App.admin_deactivate_user_action)
        self.assertIn("You cannot deactivate your own account", src)
        self.assertIn("requester_id", src)

    def test_reject_points_at_the_right_action(self):
        src = inspect.getsource(self.App.admin_reject_user_action)
        self.assertIn("use Deactivate instead", src)
        self.assertIn("use Activate instead", src)

    def test_every_handler_is_role_gated(self):
        for handler in (self.App.admin_approve_user_action,
                        self.App.admin_reject_user_action,
                        self.App.admin_deactivate_user_action):
            src = inspect.getsource(handler)
            self.assertIn('session.get("role") == "Admin"', src)

    def test_actions_return_to_the_queue_they_were_taken_from(self):
        src = inspect.getsource(self.App._users_redirect)
        self.assertIn("_USER_LIST_FILTERS", src)
        self.assertIn("approval_filter", self.App._USER_LIST_FILTERS)
        self.assertIn("role_filter", self.App._USER_LIST_FILTERS)
        for handler in (self.App.admin_approve_user_action,
                        self.App.admin_reject_user_action,
                        self.App.admin_deactivate_user_action):
            self.assertIn("_users_redirect()", inspect.getsource(handler))

    def test_page_accepts_the_deactivated_filter(self):
        src = inspect.getsource(self.App.admin_users)
        self.assertIn('"Deactivated"', src)

    def test_kpi_counts_deactivated_accounts(self):
        src = inspect.getsource(self.App._user_kpi)
        self.assertIn("deactivated", src)
        self.assertIn("Approved_By = 3", src)


class TemplateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = TEMPLATE.read_text(encoding="utf-8")
        cls.css = CSS.read_text(encoding="utf-8")
        cls.js = JS.read_text(encoding="utf-8")

    def test_five_kpi_cards_in_one_row(self):
        self.assertEqual(self.text.count('class="metric-card"'), 5)
        for title in ("Total User", "Active User", "Pending User",
                      "Rejected User", "Deactivated User"):
            self.assertIn('class="metric-title">%s' % title, self.text, title)
        self.assertIn("repeat(5, 1fr)", self.css)

    def test_filter_offers_deactivated(self):
        self.assertIn('<option value="Deactivated"', self.text)

    def test_status_column_replaces_approved(self):
        self.assertIn("<th>Status</th>", self.text)
        self.assertNotIn("<th>Approved</th>", self.text)

    def test_each_state_renders_its_own_badge(self):
        self.assertIn('class="badge badge-approved">Active', self.text)
        self.assertIn('class="badge badge-rejected">Rejected', self.text)
        self.assertIn('class="badge badge-deactivated">Deactivated', self.text)
        self.assertIn('class="badge badge-pending">Pending', self.text)

    def test_action_buttons_are_one_per_intent(self):
        self.assertIn('{% if st != 1 %}', self.text)   # Approve / Activate
        self.assertIn('{% if st == 0 %}', self.text)   # Reject
        self.assertIn('{% if st == 1 %}', self.text)   # Deactivate
        self.assertEqual(self.text.count("openUserStatusModal(this)"), 3)

    def test_only_approve_asks_for_the_password(self):
        expected = {'data-url="/admin/users/approve/': "1",
                    'data-url="/admin/users/reject/': "0",
                    'data-url="/admin/users/deactivate/': "0"}
        for marker, flag in expected.items():
            idx = self.text.index(marker)
            window = self.text[idx:idx + 500]
            self.assertIn('data-needs-password="%s"' % flag, window, marker)

    def test_status_modal_matches_the_delete_dialog_chrome(self):
        self.assertIn('id="user-status-modal" class="modal-overlay hidden"',
                      self.text)
        self.assertIn('id="user-status-password-modal" class="modal-overlay hidden"',
                      self.text)
        self.assertEqual(
            self.text.count('data-bs-backdrop="static" data-bs-keyboard="false"'),
            self.text.count('class="modal-overlay hidden"'))
        for modal, end in (("user-status-modal", "user-status-password-modal"),
                           ("user-status-password-modal", "<script")):
            idx = self.text.index('id="%s"' % modal)
            window = self.text[idx:self.text.index(end, idx)]
            self.assertIn('style="width:520px; max-width:95%;"', window)
            self.assertIn("btn-modal-cancel", window)
            self.assertIn("btn-modal-save btn-confirm-go", window)

    def test_password_modal_posts_admin_password(self):
        self.assertIn('id="user-status-password-form" method="POST"', self.text)
        self.assertIn('id="user-status-password" name="admin_password"', self.text)
        self.assertIn('autocomplete="new-password"', self.text)

    def test_confirmation_form_posts_through_the_normal_submit(self):
        self.assertIn('id="user-status-form" method="POST"', self.text)
        self.assertIn("handleUserStatusSubmit(event)", self.text)

    def test_row_urls_are_bare_and_inherit_the_current_filters(self):
        for kind in ("approve", "reject", "deactivate"):
            self.assertIn('data-url="/admin/users/%s/{{ u.user_id }}"' % kind,
                          self.text, kind)
        self.assertIn("window.location.search", self.js)

    def test_handlers_wire_the_row_data_into_the_dialogs(self):
        for fn in ("var pendingUserStatus", "function openUserStatusModal",
                   "function closeUserStatusModal", "function handleUserStatusSubmit",
                   "function backToUserStatusModal"):
            self.assertIn(fn, self.js, fn)
        self.assertIn("data-needs-password", self.js)
        self.assertIn("user-status-password-form').action", self.js)

    def test_template_stays_crlf(self):
        raw = TEMPLATE.read_bytes()
        self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"))

    def test_template_divs_balance(self):
        body = re.sub(r"\{%.*?%\}", "", self.text, flags=re.S)
        body = re.sub(r"\{\{.*?\}\}", "", body, flags=re.S)
        body = re.sub(r"<!--.*?-->", "", body, flags=re.S)
        self.assertEqual(len(re.findall(r"<div\b", body)),
                         len(re.findall(r"</div>", body)))


class DarkModeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.light = CSS.read_text(encoding="utf-8")
        cls.dark = DARK_CSS.read_text(encoding="utf-8")

    def test_deactivated_badge_is_themed_in_both_modes(self):
        self.assertIn(".badge-deactivated {", self.light)
        self.assertIn('html[data-theme="dark"] .badge-deactivated', self.dark)

    def test_slate_kpi_badge_is_themed_in_both_modes(self):
        self.assertIn(".metric-badge.badge-slate", self.light)
        self.assertIn('html[data-theme="dark"] .metric-badge.badge-slate', self.dark)

    def test_users_page_busts_both_edited_assets(self):
        text = TEMPLATE.read_text(encoding="utf-8")
        self.assertIn("css/user_management.css') }}?v=", text)
        self.assertIn("js/user_logic.js') }}?v=", text)


if __name__ == "__main__":
    unittest.main()
