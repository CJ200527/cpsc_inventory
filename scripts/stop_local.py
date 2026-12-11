"""scripts/stop_local.py - stop the CPSC Inventory server that is running.

    python scripts\\stop_local.py

The stop is handled by scripts/launcher.py --stop, which identifies the server
through its own health endpoint (magic string + PID) and its stop token. It
never kills a process by name, so another student's Flask app on the same
machine is never touched. MySQL is left running.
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
    return launcher_main(["--stop", "--headless"] + sys.argv[1:])


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    sys.exit(main())
