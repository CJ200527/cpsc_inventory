"""Header chrome on every app sheet: bell wiring + avatar → Settings.

Two drift-prone pieces, both reported broken on the Settings sheets:
  * the notification bell is bound by `filter-panel.js`, so a sheet that
    renders `.notif-bell` without that script has a dead bell;
  * the header avatar is the profile shortcut and must link to the role's
    Settings page on EVERY sheet (Admin → admin_settings, Staff →
    staff_settings).
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADMIN_DIR = ROOT / "Templates" / "Admin Dashboards"
STAFF_DIR = ROOT / "Templates" / "Staff Dashboards"
SETTINGS_TEMPLATES = [
    ADMIN_DIR / "admin_settings.html",
    STAFF_DIR / "staff_settings.html",
]


class HeaderAvatarLinkTests(unittest.TestCase):
    def check_folder(self, folder, endpoint, minimum):
        sheets = sorted(folder.glob("*.html"))
        self.assertGreaterEqual(len(sheets), minimum)
        for path in sheets:
            with self.subTest(template=path.name):
                data = path.read_bytes()
                text = data.decode("utf-8")
                self.assertEqual(text.count('class="user-avatar-link"'), 1,
                                 "expected exactly one avatar link")
                self.assertIn("url_for('%s')" % endpoint, text)
                self.assertIn('class="user-avatar-link"', text)
                self.assertIn('<div class="user-avatar">', text)
                self.assertEqual(data.count(b"\r\n"), data.count(b"\n"),
                                 "mixed line endings")

    def test_admin_sheets_link_to_admin_settings(self):
        self.check_folder(ADMIN_DIR, "admin_settings", 13)

    def test_staff_sheets_link_to_staff_settings(self):
        self.check_folder(STAFF_DIR, "staff_settings", 12)


class BellBindingTests(unittest.TestCase):
    def test_every_sheet_with_a_bell_loads_its_binder(self):
        """`.notif-bell` is inert without filter-panel.js — no exceptions."""
        templates = sorted((ROOT / "Templates").rglob("*.html"))
        # Match the markup class, not the CSS selector: the sheets carry
        # class="notif-bell", so a leading dot would match nothing.
        sheets = [p for p in templates if "notif-bell" in p.read_text(encoding="utf-8")]
        self.assertGreaterEqual(len(sheets), 25)
        for path in sheets:
            with self.subTest(template=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertIn("js/filter-panel.js", text)

    def test_settings_sheets_carry_the_bell_and_its_panel(self):
        for path in SETTINGS_TEMPLATES:
            with self.subTest(template=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertEqual(text.count('class="notif-bell"'), 1)
                self.assertEqual(text.count('class="notif-panel"'), 1)
                self.assertIn("js/filter-panel.js", text)


if __name__ == "__main__":
    unittest.main()
