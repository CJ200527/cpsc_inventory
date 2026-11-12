"""Local server lifecycle scripts (stdlib unittest, no database).

    python -m unittest discover -s tests -v

On Windows a second `python App.py` can bind 127.0.0.1:5000 while an older one
is still listening. The restart prints no error and the browser then receives
pages from the stale process (2026-11-13). The defences are:

    scripts/stop_local.py   stop every App.py / run_production.py process
    scripts/start_local.py  stop first, then launch `python App.py`
    App.py                  refuse to bind when port 5000 already answers
"""

import inspect
import socket
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

import stop_local
import start_local


def _free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class DetectionTests(unittest.TestCase):
    def test_matches_app_and_production_runners(self):
        for command in (
            "C:\\Python314\\python.exe App.py",
            '"C:\\Python314\\python.exe" "c:/x/CPSC INVENTORY FRESH/App.py"',
            "python scripts/run_production.py",
            "C:\\Python314\\python.exe scripts\\run_production.py --port 8080",
        ):
            self.assertTrue(stop_local._SERVER_ARG.search(command), command)

    def test_ignores_unrelated_scripts(self):
        for command in (
            "python scripts/stop_local.py",
            "python scripts/start_local.py",
            "python -m unittest tests/test_user_status.py",
            "python C:\\tools\\MyApp.py",          # a different file ending in App.py
            "python App.pyc",
        ):
            self.assertFalse(stop_local._SERVER_ARG.search(command), command)


class PortProbeTests(unittest.TestCase):
    def test_probe_sees_a_listener_and_a_free_port(self):
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = listener.getsockname()[1]
        try:
            self.assertTrue(stop_local.port_is_open(port=port))
        finally:
            listener.close()
        self.assertFalse(stop_local.port_is_open(port=port, timeout=0.3))


class StopBehaviourTests(unittest.TestCase):
    def setUp(self):
        self._real_processes = stop_local.app_processes
        self._real_port = stop_local.port_is_open

    def tearDown(self):
        stop_local.app_processes = self._real_processes
        stop_local.port_is_open = self._real_port

    def test_nothing_running_reports_a_free_port(self):
        stop_local.app_processes = lambda: []
        stop_local.port_is_open = lambda *args, **kwargs: False
        self.assertTrue(stop_local.stop_app_servers(wait_seconds=0.1))

    def test_unmanaged_listener_is_a_failure_not_a_kill(self):
        stop_local.app_processes = lambda: []
        stop_local.port_is_open = lambda *args, **kwargs: True
        self.assertFalse(stop_local.stop_app_servers(wait_seconds=0.1))

    def test_found_processes_are_force_stopped(self):
        calls = []
        rows = [{"pid": 4242, "created": "2026-11-12 16:59",
                 "command": "python App.py"}]
        stop_local.app_processes = lambda: rows[:]
        stop_local.port_is_open = lambda *args, **kwargs: False

        def fake_run(cmd, **kwargs):
            calls.append(cmd)
            rows.clear()          # taskkill succeeded

        real_run = stop_local.subprocess.run
        stop_local.subprocess.run = fake_run
        try:
            self.assertTrue(stop_local.stop_app_servers(wait_seconds=0.5))
        finally:
            stop_local.subprocess.run = real_run
        self.assertEqual(calls[0][:2], ["taskkill", "/PID"])
        self.assertIn("/F", calls[0])


class LauncherTests(unittest.TestCase):
    def test_start_stops_before_it_launches(self):
        source = inspect.getsource(start_local.main)
        self.assertLess(source.index("stop_app_servers()"),
                        source.index("subprocess.call"))
        self.assertIn('"App.py"', source)
        self.assertIn("cwd=PROJECT_ROOT", source)

    def test_start_aborts_when_the_port_stays_taken(self):
        real_stop, real_port = start_local.stop_app_servers, start_local.port_is_open
        start_local.stop_app_servers = lambda: False
        start_local.port_is_open = lambda *args, **kwargs: True
        try:
            self.assertEqual(start_local.main(), 1)
        finally:
            start_local.stop_app_servers, start_local.port_is_open = real_stop, real_port


class AppGuardTests(unittest.TestCase):
    def setUp(self):
        app_source = (ROOT / "App.py").read_text(encoding="utf-8")
        self.main_block = app_source[app_source.index('if __name__ == "__main__":'):]

    def test_guard_runs_before_app_run(self):
        self.assertLess(self.main_block.index("_port_already_answers()"),
                        self.main_block.index("app.run("))

    def test_guard_points_at_both_remedies(self):
        self.assertIn("scripts\\\\stop_local.py", self.main_block)
        self.assertIn("scripts\\\\start_local.py", self.main_block)

    def test_probe_answers_for_a_bound_and_a_free_port(self):
        import App

        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = listener.getsockname()[1]
        try:
            self.assertTrue(App._port_already_answers(port=port))
        finally:
            listener.close()
        self.assertFalse(App._port_already_answers(port=port, timeout=0.3))


class HygieneTests(unittest.TestCase):
    def test_scripts_are_lf_and_compile_clean(self):
        for name in ("stop_local.py", "start_local.py"):
            raw = (ROOT / "scripts" / name).read_bytes()
            self.assertNotIn(b"\r\n", raw, name)
            compile(raw.decode("utf-8"), name, "exec")


if __name__ == "__main__":
    unittest.main()
