"""Medium-pass hardening contracts (M1-M8, M10; M9 deliberately descoped).

These tests are database-free on purpose: the suite must run on the offline
demo machine. Where the change is SQL, they assert the exact guard clause;
where it is wiring, they assert the source contract; where it is a pure
function (bell TTL cache, pool sizing), they exercise it directly.
"""

import os
import sys
import logging
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
CRUD_DIR = ROOT / "CRUD_Operations" / "User_Authentication_and_Management"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
APP_SOURCE = (ROOT / "App.py").read_text(encoding="utf-8")


class PrStatusGuardTests(unittest.TestCase):
    def setUp(self):
        self.source = (CRUD_DIR / "crud_pr.py").read_text(encoding="utf-8")

    def test_director_status_update_is_pending_only(self):
        self.assertIn("WHERE pr_id = %s AND status = 'Pending'", self.source)
        # The old unconditional statement must be gone.
        self.assertNotIn(
            "UPDATE purchase_requests SET status = %s WHERE pr_id = %s;",
            self.source,
        )

    def test_status_setter_refuses_unknown_values(self):
        start = self.source.index("def update_pr_status(")
        body = self.source[start:start + 1200]
        self.assertIn('if new_status not in ("Approved", "Rejected")', body)


class SchemaMigrationTests(unittest.TestCase):
    def setUp(self):
        self.source = (ROOT / "dev" / "maintenance" / "ADD_PERFORMANCE_INDEXES.py").read_text(encoding="utf-8")

    def test_username_is_unique_and_listed(self):
        self.assertIn('("users", "uq_users_username", ["username"], True)', self.source)

    def test_audit_listed_indexes(self):
        for table, index, column in [
            ("purchase_requests", "idx_pr_status", "status"),
            ("iar", "idx_iar_status", "status"),
            ("withdraw", "idx_withdraw_status", "status"),
            ("return", "idx_return_status", "status"),
            ("stock_movements", "idx_sm_created", "created_at"),
            ("products", "idx_products_active", "is_active"),
            ("products", "idx_products_category", "category"),
        ]:
            with self.subTest(index=index):
                self.assertIn(f'("{table}", "{index}", ["{column}"], False)', self.source)

    def test_duplicates_refuse_instead_of_deleting(self):
        self.assertIn("HAVING n > 1", self.source)
        self.assertIn("Resolve the duplicates deliberately", self.source)
        self.assertNotIn("DELETE FROM users", self.source)

    def test_migration_is_idempotent(self):
        self.assertIn("_already_covered", self.source)
        self.assertIn("already indexed", self.source)


class BellCacheTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(CRUD_DIR))
        import crud_notifications  # noqa: F401  (import only; no connection)
        cls.cn = crud_notifications

    def setUp(self):
        self.calls = []
        self.original = self.cn._compute_counts
        self.cn._compute_counts = lambda role: (
            self.calls.append(role)
            or ([{"label": "x", "count": 2, "url": "/u"}], 2)
        )
        self.cn.clear_notification_cache()

    def tearDown(self):
        self.cn._compute_counts = self.original
        self.cn.clear_notification_cache()
        os.environ.pop("NOTIF_CACHE_SECONDS", None)

    def test_second_call_is_served_from_cache(self):
        first = self.cn.get_notification_counts("Admin")
        second = self.cn.get_notification_counts("Admin")
        self.assertEqual(first, second)
        self.assertEqual(self.calls, ["Admin"])

    def test_cache_is_per_role(self):
        self.cn.get_notification_counts("Admin")
        self.cn.get_notification_counts("Staff")
        self.assertEqual(self.calls, ["Admin", "Staff"])

    def test_ttl_zero_disables_the_cache(self):
        os.environ["NOTIF_CACHE_SECONDS"] = "0"
        self.cn.get_notification_counts("Admin")
        self.cn.get_notification_counts("Admin")
        self.assertEqual(len(self.calls), 2)

    def test_callers_cannot_mutate_the_cached_items(self):
        items, _ = self.cn.get_notification_counts("Admin")
        items[0]["count"] = 999
        again, _ = self.cn.get_notification_counts("Admin")
        self.assertEqual(again[0]["count"], 2)

    def test_database_failure_is_not_cached(self):
        self.cn._compute_counts = lambda role: None
        self.assertEqual(self.cn.get_notification_counts("Admin"), ([], 0))
        self.assertEqual(self.cn._CACHE, {})

    def test_state_change_clears_the_cache(self):
        self.cn.get_notification_counts("Admin")
        self.cn.clear_notification_cache()
        self.cn.get_notification_counts("Admin")
        self.assertEqual(len(self.calls), 2)


class PoolConfigTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(CRUD_DIR))
        from core import db
        cls.db = db

    def tearDown(self):
        for key in ("DB_POOL_SIZE", "DB_POOL_DISABLED"):
            os.environ.pop(key, None)

    def test_default_pool_size(self):
        self.assertEqual(self.db._pool_size(), self.db.DEFAULT_POOL_SIZE)

    def test_env_override_and_invalid_fallback(self):
        os.environ["DB_POOL_SIZE"] = "25"
        self.assertEqual(self.db._pool_size(), 25)
        os.environ["DB_POOL_SIZE"] = "not-a-number"
        self.assertEqual(self.db._pool_size(), self.db.DEFAULT_POOL_SIZE)

    def test_disable_flag(self):
        self.assertFalse(self.db._pool_disabled())
        os.environ["DB_POOL_DISABLED"] = "1"
        self.assertTrue(self.db._pool_disabled())


class ConnectionDiagnosticTests(unittest.TestCase):
    """A rejected app account must not read as "MySQL is not running"."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(CRUD_DIR))
        from core import db
        cls.db = db

    def _err(self, errno, msg="boom"):
        import mysql.connector
        return mysql.connector.Error(errno=errno, msg=msg)

    def test_access_denied_points_at_the_setup_script(self):
        msg = self.db.describe_connection_error(self._err(1045))
        self.assertIn("1045", msg)
        self.assertIn("SETUP_APP_DB_USER.py", msg)

    def test_unreachable_server_points_at_xampp(self):
        msg = self.db.describe_connection_error(self._err(2003))
        self.assertIn("XAMPP", msg)

    def test_check_connection_never_raises(self):
        with mock.patch.object(self.db.mysql.connector, "connect",
                               side_effect=self._err(1045)):
            ok, msg = self.db.check_connection(timeout=1)
        self.assertFalse(ok)
        self.assertIn("SETUP_APP_DB_USER.py", msg)

    def test_login_flashes_the_access_denied_remedy(self):
        self.assertIn("Database access was denied", APP_SOURCE)
        self.assertIn("SETUP_APP_DB_USER.py", APP_SOURCE)
        self.assertIn("check_connection()", APP_SOURCE)

    def test_lost_grant_points_at_the_repair_script(self):
        # 1044: the account signs in but its per-database grant row is gone.
        # This used to fall through to the generic "Database error" sentence.
        msg = self.db.describe_connection_error(self._err(1044))
        self.assertIn("1044", msg)
        self.assertIn("REPAIR_DB_ACCESS.py", msg)

    def test_damaged_table_points_at_the_health_check(self):
        msg = self.db.describe_connection_error(self._err(1030))
        self.assertIn("CHECK_SYSTEM.py", msg)

    def test_lost_connection_says_mysql_stopped(self):
        msg = self.db.describe_connection_error(self._err(2013))
        self.assertIn("stopped", msg)
        self.assertIn("CHECK_SYSTEM.py", msg)

    def test_login_flash_covers_1044_and_names_the_repair_script(self):
        self.assertIn("(1044, 1045)", APP_SOURCE)
        self.assertIn("REPAIR_DB_ACCESS.py", APP_SOURCE)


class ErrorHandlingTests(unittest.TestCase):
    def test_branded_error_handlers_are_registered(self):
        for code in ("403", "404", "500"):
            with self.subTest(code=code):
                self.assertIn(f"@app.errorhandler({code})", APP_SOURCE)
        self.assertIn("errors/error_page.html", APP_SOURCE)

    def test_500_is_logged(self):
        start = APP_SOURCE.index("def _http_error_page(")
        self.assertIn("app.logger.error", APP_SOURCE[start:start + 900])

    def test_error_page_template_exists_and_is_crlf(self):
        data = (ROOT / "Templates" / "errors" / "error_page.html").read_bytes()
        self.assertGreater(len(data), 0)
        self.assertEqual(data.count(b"\r\n"), data.count(b"\n"))

    def test_safe_render_template_only_falls_back_on_missing_template(self):
        self.assertIn("except TemplateNotFound:", APP_SOURCE)
        start = APP_SOURCE.index("def safe_render_template(")
        body = APP_SOURCE[start:start + 900]
        self.assertNotIn("except Exception:", body)


class SecurityHeaderTests(unittest.TestCase):
    def test_headers_are_set(self):
        for header in ("X-Content-Type-Options", "X-Frame-Options",
                       "Referrer-Policy", "Permissions-Policy",
                       "Content-Security-Policy"):
            with self.subTest(header=header):
                self.assertIn(header, APP_SOURCE)

    def test_csp_keeps_assets_local(self):
        start = APP_SOURCE.index("_SECURITY_CSP = (")
        block = APP_SOURCE[start:start + 700]
        for token in ("default-src 'self'", "script-src 'self'", "frame-ancestors 'self'",
                      "form-action 'self'"):
            with self.subTest(token=token):
                self.assertIn(token, block)

    def test_dev_server_hides_its_version_banner(self):
        self.assertIn('version_string = lambda self: "CPSC Inventory"', APP_SOURCE)


class LoggingSetupTests(unittest.TestCase):
    """The console handler is a feature: Werkzeug prints its `Running on`
    banner only when no ancestor logger has a level handler, so a file-only
    root setup silently removed the localhost URL from the terminal."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT))
        from core import logging_setup
        cls.root = logging_setup.configure_logging()

    def test_root_has_a_console_handler(self):
        streams = [
            h for h in self.root.handlers
            if isinstance(h, logging.StreamHandler)
            and not isinstance(h, logging.FileHandler)
        ]
        self.assertTrue(streams, "root has no console StreamHandler")

    def test_root_has_the_rotating_file_handler(self):
        files = [h for h in self.root.handlers if isinstance(h, logging.FileHandler)]
        self.assertTrue(files, "root has no file handler")

    def test_werkzeug_will_print_its_banner(self):
        # Werkzeug's _log() skips its own stderr handler when this is True.
        self.assertTrue(logging.getLogger("werkzeug").hasHandlers())

    def test_noisy_third_party_logger_is_quieted(self):
        level = logging.getLogger("mysql.connector").level
        self.assertGreaterEqual(level, logging.WARNING)


class AuditTrailTests(unittest.TestCase):
    def setUp(self):
        self.source = (CRUD_DIR / "crud_audit.py").read_text(encoding="utf-8")

    def test_table_has_the_expected_columns(self):
        for column in ("action", "username", "role", "entity", "entity_id",
                       "ip", "method", "path", "status", "created_at"):
            with self.subTest(column=column):
                self.assertIn(column, self.source)

    def test_recorder_never_raises(self):
        start = self.source.index("def record_event(")
        body = self.source[start:]
        self.assertIn("except Exception", body)
        self.assertIn("return False", body)

    def test_state_changing_requests_are_recorded(self):
        self.assertIn("_audit_state_change", APP_SOURCE)
        self.assertIn('request.method not in ("POST", "PUT", "PATCH", "DELETE")', APP_SOURCE)
        self.assertIn('_AUDIT_EXEMPT_ENDPOINTS = {"login", "logout", "static"}', APP_SOURCE)

    def test_auth_events_are_explicit(self):
        for event in ("auth.login.success", "auth.login.failed",
                      "auth.login.throttled", "auth.logout"):
            with self.subTest(event=event):
                self.assertIn(event, APP_SOURCE)

    def test_login_clears_prior_session(self):
        start = APP_SOURCE.index("if user:\n            _throttle_clear")
        self.assertIn("session.clear()", APP_SOURCE[start:start + 400])
        self.assertIn("session.permanent = True", APP_SOURCE[start:start + 400])


class JsErrorEscapingTests(unittest.TestCase):
    def test_no_raw_data_error_into_innerhtml(self):
        offenders = []
        for path in sorted((ROOT / "static" / "js").glob("*.js")):
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if "innerHTML" in line and "data.error" in line:
                    if "escHtml(data.error)" not in line:
                        offenders.append(f"{path.name}:{number}")
        self.assertEqual(offenders, [], "unescaped error text: " + ", ".join(offenders))


if __name__ == "__main__":
    unittest.main()
