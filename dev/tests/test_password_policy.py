"""Sign-up password policy + required Email (stdlib unittest, no server).

The instructor's review asked for two things on the sign-up form:

    * The password helper becomes a PERSISTENT checklist below the password
      box: at least 12 characters, an uppercase letter, a lowercase letter, a
      number and a special character. Each row turns green (auth.js adds
      .is-met) the moment its criterion passes, and the form refuses to submit
      until ALL five are met. App.py::_password_problem mirrors the same
      policy server-side, for sign-up AND password reset.
    * A required Email field below Contact Number, with a visible format
      helper. An invalid address cannot be saved (client pattern + server
      regex in /register), and it is stored in the new users.Email column.

Run:  python -m unittest discover -s dev/tests
"""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

LOGIN_TEMPLATE = ROOT / "Templates" / "LogIn and Registration" / "Loginpage.html"
FORGOT_TEMPLATE = ROOT / "Templates" / "LogIn and Registration" / "forgot_password.html"
AUTH_JS = ROOT / "static" / "js" / "auth.js"
LOGIN_CSS = ROOT / "static" / "css" / "login.css"
FORGOT_CSS = ROOT / "static" / "css" / "forgot_password.css"
CRUD_USERS = ROOT / "CRUD_Operations" / "User_Authentication_and_Management" / "crud_users.py"
APP = ROOT / "App.py"

RULE_KEYS = ("len", "upper", "lower", "number", "special")


class PasswordPolicyTests(unittest.TestCase):
    """App.py owns one policy for every place a password is set."""

    @classmethod
    def setUpClass(cls):
        import App
        cls.app = App

    def test_fully_compliant_password_has_no_problems(self):
        self.assertEqual(self.app._password_problem("Abcdefghij1!"), [])

    def test_each_missing_criterion_is_reported(self):
        cases = {
            "Ab1!": "at least 12 characters",
            "abcdefghij1!": "an uppercase letter (A-Z)",
            "ABCDEFGHIJ1!": "a lowercase letter (a-z)",
            "Abcdefghijk!": "a number (0-9)",
            "Abcdefghij12": "a special character (e.g. ! @ # $)",
        }
        for pw, expected in cases.items():
            with self.subTest(pw=pw):
                self.assertIn(expected, self.app._password_problem(pw))

    def test_twelve_lowercase_letters_are_not_enough(self):
        problems = self.app._password_problem("abcdefghijkl")
        self.assertEqual(len(problems), 3)  # upper, number, special


class EmailValidationTests(unittest.TestCase):
    """_valid_email is what /register checks before touching the database."""

    @classmethod
    def setUpClass(cls):
        import App
        cls.app = App

    def test_valid_addresses_pass(self):
        for value in ("name@example.com", "juan.delacruz@gmail.com",
                      "a_b-c@school.edu.ph"):
            with self.subTest(value=value):
                self.assertTrue(self.app._valid_email(value))

    def test_invalid_addresses_fail(self):
        for value in ("", "plain", "a@b", "a b@example.com",
                      "@example.com", "name@.com", "name@example."):
            with self.subTest(value=value):
                self.assertFalse(self.app._valid_email(value))


class RegisterRouteTests(unittest.TestCase):
    """Both password-setting routes use the shared policy; /register owns email."""

    @classmethod
    def setUpClass(cls):
        cls.app_src = APP.read_text(encoding="utf-8")

    def _register_body(self):
        start = self.app_src.index("def register():")
        end = self.app_src.index('# --- ROUTE 4: Logout Action ---', start)
        return self.app_src[start:end]

    def _forgot_body(self):
        start = self.app_src.index("def forgot_password():")
        end = self.app_src.index('# --- ROUTE 3: Registration Action ---', start)
        return self.app_src[start:end]

    def test_register_uses_the_shared_password_policy(self):
        body = self._register_body()
        self.assertIn("_password_problem(password)", body)
        self.assertNotIn("len(password) < 12", body)

    def test_register_requires_and_validates_email(self):
        body = self._register_body()
        self.assertIn('request.form.get("email"', body)
        self.assertIn("contact_number, email]", body)
        self.assertIn("_valid_email(email)", body)
        self.assertIn("email=email", body)

    def test_forgot_password_uses_the_same_policy(self):
        body = self._forgot_body()
        self.assertIn("_password_problem(new_password)", body)
        self.assertNotIn("len(new_password) < 6", body)

    def test_startup_adds_the_email_column(self):
        self.assertIn("ensure_user_email_column()", self.app_src)


class DataLayerTests(unittest.TestCase):
    """register_user stores the email; the column guard is idempotent."""

    @classmethod
    def setUpClass(cls):
        cls.src = CRUD_USERS.read_text(encoding="utf-8")

    def test_register_user_accepts_and_inserts_email(self):
        self.assertIn('contact_number="", email=""', self.src)
        self.assertIn("Contact_Number, Email, Approved_By", self.src)
        self.assertIn("contact_number, email))", self.src)

    def test_email_column_guard_exists(self):
        self.assertIn("def ensure_user_email_column():", self.src)
        self.assertIn("ADD COLUMN Email VARCHAR(120) NOT NULL DEFAULT ''", self.src)


class ForgotRedesignTests(unittest.TestCase):
    """Reset needs username + contact + email + new password + a reason, and
    deactivates the account so an Admin re-approves it knowingly (2026-12-08)."""

    @classmethod
    def setUpClass(cls):
        cls.app_src = APP.read_text(encoding="utf-8")
        cls.tpl = FORGOT_TEMPLATE.read_text(encoding="utf-8")
        cls.users = CRUD_USERS.read_text(encoding="utf-8")
        cls.js = AUTH_JS.read_text(encoding="utf-8")

    def _forgot_body(self):
        start = self.app_src.index("def forgot_password():")
        end = self.app_src.index('# --- ROUTE 3: Registration Action ---', start)
        return self.app_src[start:end]

    def test_route_requires_all_five_fields(self):
        body = self._forgot_body()
        for field in ('"username"', '"contact_number"', '"email"',
                      '"new_password"', '"reason"'):
            with self.subTest(field=field):
                self.assertIn(field, body)
        self.assertIn("if not all([username, contact_number, email, "
                      "new_password, reason]):", body)

    def test_route_validates_email_and_flashes_approval_notice(self):
        body = self._forgot_body()
        self.assertIn("_valid_email(email)", body)
        self.assertIn("Please wait for admin approval before", body)

    def test_reset_deactivates_and_stores_the_reason(self):
        self.assertRegex(
            self.users,
            r'UPDATE users SET password = %s, Approved_By = 3, "\s+'
            r'"Reset_Reason = %s, Reset_At = NOW\(\) WHERE id = %s;"')

    def test_reset_column_installer_exists(self):
        self.assertIn("def ensure_user_reset_columns():", self.users)

    def test_template_names_the_required_facts(self):
        for label in ("User Name:", "Registered Contact Number:",
                      "Registered Email:", "New Password:", "Reason for Reset:"):
            with self.subTest(label=label):
                self.assertIn(label, self.tpl)
        block = self.tpl[self.tpl.index('name="reason"') - 300:
                         self.tpl.index('name="reason"') + 300]
        self.assertIn("required", block)
        self.assertIn('maxlength="255"', block)
        self.assertIn("Update Password", self.tpl)

    def test_warning_modal_is_confirm_then_post(self):
        self.assertIn("Remember your password next time", self.tpl)
        self.assertIn('id="reset-warning-ok"', self.tpl)
        self.assertIn('class="btn-modal-save btn-confirm-go"', self.tpl)
        self.assertIn("var confirmed = false;", self.js)
        self.assertIn("form.requestSubmit()", self.js)


class TemplateTests(unittest.TestCase):
    """The checklist and the email field are visible markup, not tooltips."""

    @classmethod
    def setUpClass(cls):
        cls.login = LOGIN_TEMPLATE.read_text(encoding="utf-8")
        cls.forgot = FORGOT_TEMPLATE.read_text(encoding="utf-8")

    def test_login_has_the_five_rule_checklist(self):
        for key in RULE_KEYS:
            with self.subTest(key=key):
                self.assertIn(f'data-rule="{key}"', self.login)
        self.assertIn("data-pw-rules", self.login)
        # The hover-only tooltip is gone; the strength meter is a real,
        # visible five-level scale below the password box (2026-12-08).
        self.assertNotIn("longer with Upper and lowercase cases", self.login)
        self.assertIn("data-pw-meter", self.login)
        self.assertIn("data-pw-strength", self.login)
        self.assertEqual(self.login.count("pw-meter-track"), 1)
        self.assertIn("A strong password (all five rules met) is required to save.",
                      self.login)

    def test_forgot_page_carries_the_same_strength_meter(self):
        self.assertIn("data-pw-meter", self.forgot)
        self.assertIn("data-pw-strength", self.forgot)
        self.assertIn("A strong password (all five rules met) is required to save.",
                      self.forgot)

    def test_login_has_required_email_below_contact_number(self):
        contact = self.login.index('name="contact_number"')
        email = self.login.index('name="email"')
        role = self.login.index('name="role"')
        self.assertLess(contact, email)
        self.assertLess(email, role)
        block = self.login[email - 400:email + 700]
        self.assertIn("required", block)
        self.assertIn('pattern="[^@\\s]+@[^@\\s]+\\.[A-Za-z]{2,}"', block)
        self.assertIn("name@example.com", block)

    def test_forgot_page_has_the_same_checklist(self):
        for key in RULE_KEYS:
            with self.subTest(key=key):
                self.assertIn(f'data-rule="{key}"', self.forgot)

    def test_both_pages_serve_the_new_auth_js(self):
        self.assertIn("js/auth.js') }}?v=3", self.login)
        self.assertIn("js/auth.js') }}?v=3", self.forgot)

    def test_templates_stay_crlf(self):
        for path in (LOGIN_TEMPLATE, FORGOT_TEMPLATE):
            raw = path.read_bytes()
            with self.subTest(path=path.name):
                self.assertIn(b"\r\n", raw)
                self.assertIsNone(re.search(rb"(?<!\r)\n", raw))


class ScriptAndStyleTests(unittest.TestCase):
    """auth.js paints .is-met and blocks submit; both sheets style it."""

    @classmethod
    def setUpClass(cls):
        cls.js = AUTH_JS.read_text(encoding="utf-8")
        cls.login_css = LOGIN_CSS.read_text(encoding="utf-8")
        cls.forgot_css = FORGOT_CSS.read_text(encoding="utf-8")

    def test_script_defines_all_five_rules(self):
        for key in RULE_KEYS:
            with self.subTest(key=key):
                self.assertIn(f"key: '{key}'", self.js)

    def test_script_blocks_submit_until_every_rule_is_met(self):
        self.assertIn("function paintPwRules(form)", self.js)
        self.assertIn("classList.toggle('is-met', met)", self.js)
        self.assertIn("if (!paintPwRules(form))", self.js)
        self.assertIn("ev.preventDefault()", self.js)

    def test_strength_scale_has_five_named_levels(self):
        for word in ("Poor", "Not good enough", "Fair", "Good", "Strong"):
            with self.subTest(word=word):
                self.assertIn("'%s'" % word, self.js)

    def test_strength_colours_run_red_to_green(self):
        self.assertIn('.pw-meter[data-level="1"] { --pw-color: var(--dk-red, #d32f2f); }',
                      self.login_css)
        self.assertIn('.pw-meter[data-level="5"] { --pw-color: var(--dk-green, #2e7d32); }',
                      self.login_css)

    def test_both_stylesheets_glow_the_met_rows(self):
        for css in (self.login_css, self.forgot_css):
            with self.subTest(css="login vs forgot"):
                self.assertIn(".pw-rule.is-met", css)
                self.assertIn("box-shadow", css)
                self.assertIn("--dk-green", css)


class SignupLayoutTests(unittest.TestCase):
    """The sign-up form is TWO columns (2026-12-08); the sign-in form is not."""

    @classmethod
    def setUpClass(cls):
        cls.login = LOGIN_TEMPLATE.read_text(encoding="utf-8")
        cls.css = LOGIN_CSS.read_text(encoding="utf-8")

    def test_fields_split_into_two_columns(self):
        signup = self.login[self.login.index('id="signup-form"'):]
        self.assertEqual(signup.count('class="signup-grid"'), 1)
        self.assertEqual(signup.count('class="signup-col"'), 2)
        grid = signup.index('class="signup-grid"')
        col1_end = signup.index("/signup-col 1")
        grid_end = signup.index("/signup-grid")
        # Column 1 holds username + password (with the checklist); the rest
        # (first name, MI, last name, contact, email, role) sits in column 2.
        for field in ('name="username"', 'name="password"', "data-pw-rules"):
            with self.subTest(field=field):
                self.assertLess(grid, signup.index(field))
                self.assertLess(signup.index(field), col1_end)
        for field in ('name="first_name"', 'name="middle_initial"',
                      'name="last_name"', 'name="contact_number"',
                      'name="email"', 'name="role"'):
            with self.subTest(field=field):
                self.assertLess(col1_end, signup.index(field))
                self.assertLess(signup.index(field), grid_end)

    def test_sign_in_form_keeps_its_single_column(self):
        signin = self.login[self.login.index('id="signin-form"'):self.login.index('id="signup-form"')]
        self.assertNotIn("signup-grid", signin)

    def test_styles_widen_signup_and_stack_when_narrow(self):
        self.assertIn("width: 1080px", self.css)
        self.assertIn("#signup-form", self.css)
        self.assertIn("max-width: 640px", self.css)
        self.assertIn("grid-template-columns: 1fr 1fr", self.css)
        self.assertIn("@media (max-width: 1120px)", self.css)

    def test_login_css_is_cache_busted(self):
        self.assertIn("css/login.css') }}?v=3", self.login)


if __name__ == "__main__":
    unittest.main()
