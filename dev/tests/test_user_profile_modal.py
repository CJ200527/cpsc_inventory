"""Users page: clickable USR-### cell, profile/history pop-up.

The owner asked for this on the Admin Users page (2026-12-08):

    * the USR-### cell is clickable and opens a pop-up with the account's
      picture + information on the LEFT and its activity history on the RIGHT;
    * a history row opens a second pop-up, which must also show the REASON a
      password reset was requested.

The one-time temporary-password card shipped with this round and was REMOVED
the same day: stored passwords are one-way scrypt hashes, so "show the
password" is impossible, and the owner chose not to replace passwords from
the profile either.

Run:  python -m unittest discover -s dev/tests
"""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

APP = ROOT / "App.py"
CRUD_USERS = ROOT / "CRUD_Operations" / "User_Authentication_and_Management" / "crud_users.py"
CRUD_AUDIT = ROOT / "CRUD_Operations" / "User_Authentication_and_Management" / "crud_audit.py"
TEMPLATE = ROOT / "Templates" / "Admin Dashboards" / "user_management.html"
PAGE_CSS = ROOT / "static" / "css" / "user_management.css"
PAGE_JS = ROOT / "static" / "js" / "user_logic.js"


def read(path):
    return path.read_text(encoding="utf-8")


class ProfileRouteTests(unittest.TestCase):
    """The profile route is a fetch endpoint: JSON for every outcome."""

    @classmethod
    def setUpClass(cls):
        cls.app_source = read(APP)

    def test_profile_route_is_wired(self):
        self.assertIn('@app.route("/admin/users/profile/<int:target_id>")', self.app_source)
        self.assertIn("def admin_user_profile_fragment(target_id):", self.app_source)

    def test_guards_answer_401_403_404(self):
        block = self.app_source[
            self.app_source.index("def admin_user_profile_fragment"):]
        block = block[:block.index("# ====")]
        self.assertIn('"error": "Your session has expired. Sign in again."}), 401', block)
        self.assertIn("Admin access required.", block)
        self.assertIn("That account no longer exists.", block)

    def test_history_is_narrowed_to_that_account(self):
        block = self.app_source[
            self.app_source.index("def admin_user_profile_fragment"):]
        block = block[:block.index("# ====")]
        self.assertIn("get_audit_rows(actor_id=target_id, limit=_USER_HISTORY_LIMIT)", block)

    def test_the_reset_reason_is_a_synthesised_entry(self):
        block = self.app_source[
            self.app_source.index("def admin_user_profile_fragment"):]
        block = block[:block.index("# ====")]
        self.assertIn('"reset_reason": profile.get("reset_reason") or ""', block)
        self.assertIn('"is_reset": True', block)
        self.assertIn("Requested a password reset", block)

    def test_status_words_cover_all_four_codes(self):
        block = self.app_source[
            self.app_source.index("_USER_STATUS_WORDS = "):]
        block = block[:block.index("_USER_HISTORY_LIMIT")]
        for word in ("Active", "Rejected", "Deactivated", "Pending"):
            self.assertIn(word, block)


class TempPasswordRemovalTests(unittest.TestCase):
    """Removed 2026-12-08 — the hashes cannot be shown, so the card is gone."""

    def test_the_route_and_generator_are_gone(self):
        app_source = read(APP)
        self.assertNotIn("def admin_users_temp_password_action", app_source)
        self.assertNotIn("_generate_temp_password", app_source)
        self.assertNotIn("set_user_password", read(CRUD_USERS))

    def test_the_audit_label_is_gone(self):
        self.assertNotIn("admin_users_temp_password_action", read(CRUD_AUDIT))

    def test_no_temp_hooks_remain_in_the_page(self):
        for needle in ("data-temp-url", "up-temp-", "requestTempPassword",
                       "copyTempPassword", "up-copy-btn"):
            self.assertNotIn(needle, read(TEMPLATE), needle)
            self.assertNotIn(needle, read(PAGE_JS), needle)
            self.assertNotIn(needle, read(PAGE_CSS), needle)


class AuditFilterTests(unittest.TestCase):
    """The per-account history reuses the audit reader with one extra filter."""

    @classmethod
    def setUpClass(cls):
        cls.audit = read(CRUD_AUDIT)

    def test_actor_filter_reaches_every_reader(self):
        self.assertEqual(len(re.findall(r"def _audit_where\([^)]*actor_id=None", self.audit, re.S)), 1)
        self.assertEqual(len(re.findall(r"actor_id=None\)", self.audit)), 3)  # where + rows + count

    def test_actor_filter_is_a_bound_parameter(self):
        self.assertIn("where.append(\"user_id = %s\")", self.audit)
        self.assertIn("params.append(int(actor_id))", self.audit)


class TemplateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tpl = read(TEMPLATE)
        cls.html = cls.tpl

    def test_the_usr_cell_is_a_button_with_the_profile_url(self):
        self.assertIn('class="user-id-link"', self.html)
        self.assertIn("onclick=\"openUserProfile(this)\"", self.html)
        self.assertIn("url_for('admin_user_profile_fragment', target_id=u.user_id)", self.html)

    def test_both_modals_exist_with_close_only_footers(self):
        self.assertIn('id="user-profile-modal"', self.html)
        self.assertIn('id="history-detail-modal"', self.html)
        self.assertIn("closeUserProfile()", self.html)
        self.assertIn("closeHistoryDetail()", self.html)

    def test_the_profile_is_two_columns_and_the_history_holds_the_reason(self):
        self.assertIn('class="up-left"', self.html)
        self.assertIn('class="up-right"', self.html)
        self.assertIn('id="up-reset-reason"', self.html)
        self.assertIn('id="hd-reset-reason"', self.html)

    def test_asset_versions_moved(self):
        self.assertIn("css/user_management.css') }}?v=6", self.html)
        self.assertIn("js/user_logic.js') }}?v=5", self.html)

    def test_the_template_stays_crlf(self):
        raw = TEMPLATE.read_bytes()
        self.assertIn(b"\r\n", raw)
        self.assertIsNone(re.search(rb"(?<!\r)\n", raw))


class ScriptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = read(PAGE_JS)

    def test_server_text_is_never_parsed_as_markup(self):
        self.assertNotIn("innerHTML", self.js)
        self.assertIn("textContent", self.js)

    def test_the_profile_fetch_runs_on_the_profile_url(self):
        self.assertIn("fetch(upState.profileUrl", self.js)

    def test_the_handlers_the_template_calls_all_exist(self):
        for fn in ("function openUserProfile(", "function closeUserProfile()",
                   "function openHistoryDetail(", "function closeHistoryDetail()"):
            self.assertIn(fn, self.js)


class StyleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.css = read(PAGE_CSS)

    def test_the_two_column_grid_stacks_on_narrow_screens(self):
        self.assertIn(".up-grid {", self.css)
        self.assertIn("grid-template-columns: 380px minmax(0, 1fr);", self.css)
        self.assertIn("@media (max-width: 900px)", self.css)

    def test_the_colours_are_token_first_for_dark_mode(self):
        block = self.css[self.css.index(".up-box {"):]
        self.assertIn("var(--dk-text,", block)
        self.assertIn("var(--dk-surface", block)
        self.assertIn("var(--dk-muted,", block)
        self.assertIn("var(--dk-sky", block)

    def test_the_clickable_cell_reads_as_a_link(self):
        self.assertIn(".user-id-link {", self.css)
        self.assertIn("var(--dk-sky-text,", self.css)


class EditEmailTests(unittest.TestCase):
    """The Users edit modal carries the Email collected at sign-up (owner
    request 2026-12-08). The whole chain: list read -> edit hook -> modal
    field -> route validation -> UPDATE column."""

    def test_the_list_reads_the_email_column(self):
        self.assertIn("COALESCE(Email, '') AS email", read(CRUD_USERS))

    def test_the_update_writes_the_email(self):
        src = read(CRUD_USERS)
        self.assertIn('contact_number, email=""):', src)
        self.assertIn("Contact_Number = %s, Email = %s", src)

    def test_the_route_validates_and_passes_the_email(self):
        src = read(APP)
        block = src[src.index("def admin_update_user_action"):]
        block = block[:block.index("\n@app.route")]
        self.assertIn('request.form.get("email", "")', block)
        self.assertIn("_valid_email(email)", block)
        self.assertIn("Invalid email address!", block)
        self.assertIn("email=email", block)

    def test_the_template_hooks_and_field_are_wired(self):
        doc = read(TEMPLATE)
        self.assertIn("data-email=\"{{ u.email or '' }}\"", doc)
        self.assertIn('id="edit-email"', doc)
        self.assertIn('name="email"', doc)
        self.assertIn('type="email"', doc)
        self.assertIn("required", doc[doc.index('id="edit-email"'):][:600])

    def test_the_script_fills_the_field_from_the_hook(self):
        js = read(PAGE_JS)
        self.assertIn("dataset.email", js)
        self.assertIn("getElementById('edit-email')", js)


if __name__ == "__main__":
    unittest.main()
