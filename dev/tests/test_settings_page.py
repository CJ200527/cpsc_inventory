"""Settings sheets: every card owns its own save controls.

The System Settings card shipped without a save bar (2026-12-04 audit), so
`settings_logic.js` silently bound nothing and the reorder thresholds could
not be changed from the UI. These tests pin the two-card contract:
  * the Admin sheet carries a Profile bar AND a System Settings bar, each
    with its own Cancel and green submit inside its own form;
  * the Staff sheet carries the Profile bar only (no System Settings card);
  * the Appearance (dark mode) block sits outside both forms, so flipping
    the theme can never arm a dirty save bar.
"""

import re
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

ROOT = Path(__file__).resolve().parents[2]
ADMIN_SHEET = ROOT / "Templates" / "Admin Dashboards" / "admin_settings.html"
STAFF_SHEET = ROOT / "Templates" / "Staff Dashboards" / "staff_settings.html"
SETTINGS_JS = ROOT / "static" / "js" / "settings_logic.js"


def read(path):
    return path.read_text(encoding="utf-8")


def form_block(html, form_id):
    """Return the markup of the <form> whose id is `form_id` (start → </form>)."""
    start = html.index('id="%s"' % form_id)
    return html[start:html.index("</form>", start) + len("</form>")]


class SettingsSaveBarTests(unittest.TestCase):
    def setUp(self):
        self.admin = read(ADMIN_SHEET)
        self.staff = read(STAFF_SHEET)
        self.js = read(SETTINGS_JS)

    def test_system_settings_form_has_cancel_and_save(self):
        block = form_block(self.admin, "settings-form")
        self.assertIn('id="settings-save-bar"', block)
        self.assertIn('id="settings-cancel"', block)
        self.assertIn("Save Settings", block)
        self.assertIn("btn-confirm-go", block)

    def test_profile_form_keeps_its_own_save_bar(self):
        block = form_block(self.admin, "profile-form")
        self.assertIn('id="profile-save-bar"', block)
        self.assertIn('id="profile-cancel"', block)
        self.assertIn("Save Profile", block)

    def test_staff_sheet_renders_profile_controls_only(self):
        self.assertIn('id="profile-save-bar"', self.staff)
        self.assertNotIn('id="settings-save-bar"', self.staff)
        self.assertNotIn('id="settings-form"', self.staff)

    def test_logic_binds_the_ids_the_sheets_render(self):
        self.assertIn("bindDirtyForm('profile-form', 'profile-save-bar', 'profile-cancel')", self.js)
        self.assertIn("bindDirtyForm('settings-form', 'settings-save-bar', 'settings-cancel')", self.js)

    def test_appearance_toggle_stays_outside_both_forms(self):
        for form_id in ("profile-form", "settings-form"):
            self.assertNotIn('id="theme-toggle"', form_block(self.admin, form_id))
        self.assertIn('id="theme-toggle"', self.admin)

    def test_admin_sheet_keeps_crlf(self):
        raw = ADMIN_SHEET.read_bytes()
        self.assertEqual(raw.count(b"\r\n"), raw.count(b"\n"))


class SettingsBounceTests(unittest.TestCase):
    """A non-Admin must land on a page they can actually use (2026-12-04 audit).

    /admin/settings used to bounce Staff to `admin_dashboard` — a page only
    Admins may open — so the chain ended on /login and looked like a logout.
    Every other settings redirect goes through `_settings_home()`, and this
    route must follow the same rule: Staff → /staff/settings, anonymous →
    /login.
    """

    @classmethod
    def setUpClass(cls):
        import App  # noqa: WPS433 (imports the Flask app, no DB access)
        cls.App = App

    def _get_as(self, role, user_id):
        client = self.App.app.test_client()
        with client.session_transaction() as sess:
            sess["user_id"] = user_id
            sess["role"] = role
        return client.get("/admin/settings", follow_redirects=False)

    def test_staff_is_sent_to_their_own_settings_sheet(self):
        res = self._get_as("Staff", 1002)
        self.assertEqual(res.status_code, 302)
        self.assertTrue(res.headers["Location"].endswith("/staff/settings"))

    def test_anonymous_is_sent_to_login(self):
        res = self.App.app.test_client().get("/admin/settings", follow_redirects=False)
        self.assertEqual(res.status_code, 302)
        self.assertTrue(res.headers["Location"].endswith("/login"))


if __name__ == "__main__":
    unittest.main()
