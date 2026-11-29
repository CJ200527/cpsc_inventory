"""Contracts for the database maintenance tools added on 2026-11-20.

CHECK_SYSTEM.py, REPAIR_DB_ACCESS.py, start_mysql.py and stop_mysql.py (all in
tools/xampp/) exist because an unclean MySQL stop damaged MariaDB's Aria grant
table twice and corrupted a table once. The tests are static on purpose: the
suite must never stop MySQL, write a row, or run a repair.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools" / "xampp"
CHECK_PATH = TOOLS / "CHECK_SYSTEM.py"
REPAIR_PATH = TOOLS / "REPAIR_DB_ACCESS.py"
STOP_PATH = TOOLS / "stop_mysql.py"
START_PATH = TOOLS / "start_mysql.py"

_EXECUTE = re.compile(r"\.execute\(\s*f?(['\"])(.+?)\1", re.S)


def _source(path):
    return path.read_text(encoding="utf-8")


def _executed_sql(path):
    return [match.group(2) for match in _EXECUTE.finditer(_source(path))]


class ScriptContractTests(unittest.TestCase):
    def test_all_three_scripts_compile(self):
        for path in (CHECK_PATH, REPAIR_PATH, STOP_PATH):
            with self.subTest(script=path.name):
                compile(_source(path), str(path), "exec")

    def test_health_check_is_read_only(self):
        statements = _executed_sql(CHECK_PATH)
        self.assertTrue(statements, "CHECK_SYSTEM.py issues no SQL at all")
        for statement in statements:
            with self.subTest(sql=statement[:40]):
                self.assertTrue(
                    statement.upper().startswith(("CHECK TABLE", "SHOW ", "SELECT ")),
                    f"write statement in a read-only health check: {statement}",
                )
        self.assertNotIn("REPAIR TABLE", _source(CHECK_PATH))

    def test_proxies_priv_is_never_repaired(self):
        # Repairing mysql.proxies_priv crashes mysqld on this build (2026-11-20).
        source = _source(REPAIR_PATH)
        tables = re.search(r"^GRANT_TABLES = \((.*?)\)", source, re.M | re.S)
        untouched = re.search(r"^UNTOUCHED_TABLES = \((.*?)\)", source, re.M | re.S)
        self.assertIsNotNone(tables)
        self.assertIsNotNone(untouched)
        self.assertNotIn("proxies_priv", tables.group(1))
        self.assertIn("proxies_priv", untouched.group(1))

    def test_repair_backs_up_before_it_writes(self):
        source = _source(REPAIR_PATH)
        backup_at = source.index("backup_files(data_dir, stamp)")
        repair_at = source.index("REPAIR TABLE mysql.")
        self.assertLess(backup_at, repair_at)
        self.assertIn("if copied == 0", source)

    def test_repair_is_a_dry_run_without_commit(self):
        source = _source(REPAIR_PATH)
        self.assertIn('"--commit"', source)
        self.assertIn("if not args.commit:", source)
        self.assertIn("DRY RUN", source)

    def test_stop_script_never_force_kills(self):
        source = _source(STOP_PATH).lower()
        self.assertNotIn("taskkill", source)
        self.assertIn("mysqladmin", source)
        self.assertIn("shutdown", source)
        self.assertIn("wait_until_gone", source)


class StartScriptTests(unittest.TestCase):
    """tools/xampp/start_mysql.py exists for the start that dies with
    "Failed to initialize multi master structures" - the replication debris
    trap. It must clear the debris BEFORE launching and keep a copy."""

    def setUp(self):
        self.source = _source(START_PATH)

    def test_covers_the_documented_debris_names(self):
        for pattern in ("master-*", "relay-log-*", "mysql-relay-bin-*",
                        "multi-master.info"):
            with self.subTest(pattern=pattern):
                self.assertIn(f'"{pattern}"', self.source)

    def test_debris_is_moved_before_the_start_and_never_deleted(self):
        move_at = self.source.index("    move_debris()\n")
        start_at = self.source.index("process = start_server()")
        self.assertLess(move_at, start_at)
        self.assertIn("shutil.move(", self.source)
        self.assertNotIn("os.remove(path)", self.source)

    def test_starts_one_detached_server_with_xampps_ini(self):
        self.assertIn("DETACHED_PROCESS", self.source)
        self.assertIn('"--defaults-file=" + INI_PATH', self.source)
        self.assertIn('"my.ini"', self.source)

    def test_passes_only_after_a_real_query_round_trip(self):
        self.assertIn("ok, detail = probe(", self.source)
        self.assertIn("SELECT VERSION(), @@innodb_buffer_pool_size", self.source)
        # The PASS line must sit inside the branch that saw a successful probe.
        pass_at = self.source.index("PASS - MySQL is ready")
        probe_at = self.source.rindex("ok, detail = probe(", 0, pass_at)
        self.assertGreater(pass_at, probe_at)

    def test_never_force_kills(self):
        self.assertNotIn("taskkill", self.source.lower())
        self.assertNotIn('"/F"', self.source)

    def test_stale_pid_only_cleared_when_nothing_runs(self):
        start = self.source.index("def clear_stale_pid(")
        body = self.source[start:start + 420]
        self.assertIn("if mysqld_pids():", body)
        self.assertIn("return False", body)
        self.assertIn('os.remove(pid_file)', body)


if __name__ == "__main__":
    unittest.main()
