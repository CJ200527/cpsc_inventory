"""scripts/start_local.py - run the system on this computer only (development).

    python scripts\\start_local.py

Starts the launcher headless on 127.0.0.1:5027. A stale CPSC Inventory on that
port is detected through the launcher's health endpoint and stopped cleanly;
a DIFFERENT program on the port is never touched - the start then just
explains the conflict and exits.

Ctrl+C in this console stops the server and takes the final database backup.
Any extra arguments are passed through (--port, --no-browser, ...).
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
    return launcher_main(["--headless", "--host", "127.0.0.1"] + sys.argv[1:])


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    sys.exit(main())
