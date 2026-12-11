"""scripts/stop_system.py - end of day: stop the app, then MySQL, cleanly.

    python scripts\\stop_system.py          # stop the app server only
    python scripts\\stop_system.py --all    # also stop MySQL IF the launcher started it

Both forms delegate to scripts/launcher.py --stop, which identifies the server
through its own health endpoint (magic string + PID) and its stop token - never
by process name, so another student's app on the same PC is never touched.

MySQL is stopped ONLY when instance/mysql_started_by_cpsc exists, i.e. only a
MySQL that this system started itself. A shared XAMPP/MariaDB that was already
running is left exactly as it was. The stop itself goes through
tools/xampp/stop_mysql.py (mysqladmin shutdown + settle time), never a kill.
"""
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
for _path in (PROJECT_ROOT, SCRIPT_DIR):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from launcher import main as launcher_main


def main():
    args = sys.argv[1:]
    stop_mysql = "--all" in args
    passthrough = [a for a in args if a != "--all"]
    launcher_args = ["--stop", "--headless"] + passthrough
    if not stop_mysql:
        launcher_args.append("--no-stop-mysql")
    return launcher_main(launcher_args)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    sys.exit(main())
