"""scripts/start_system.py - one-click start for the office deployment.

    python scripts\\start_system.py
    python scripts\\start_system.py --no-browser --port 5027

A thin delegate to scripts/launcher.py, which does the whole job: confirm
MySQL (start it only when it is down AND this PC is the database host), take a
backup and repeat it hourly, serve on 0.0.0.0:5027 for the staff PCs, and stop
cleanly when the window closes. Trailing arguments are forwarded (--port,
--host, --no-browser, --no-backup, --manage-mysql, ...).

The launcher never kills a process by name, never adopts a foreign listener,
and never stops a MySQL it did not start - so it cannot disturb another
student's system on the same computer.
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
    return launcher_main(["--headless"] + sys.argv[1:])


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    sys.exit(main())
