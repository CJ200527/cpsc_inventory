"""scripts/start_local.py — start the dev server with no stale copy behind it.

Runs the stop step first, because Windows happily lets two `python App.py`
processes listen on 127.0.0.1:5000 at the same time: the restart looks fine
and the browser keeps receiving pages from the older process.

    python scripts\\start_local.py

Ctrl+C in this console stops the server, as usual. `python App.py` still works
on its own — it now refuses to start while another server is on port 5000.
"""
import os
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
for _path in (PROJECT_ROOT, SCRIPT_DIR):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from stop_local import port_is_open, stop_app_servers


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    stop_app_servers()
    if port_is_open():
        print("[start] port 5000 is taken by a program this script does not manage.")
        print("[start] close it, then run this again.")
        return 1
    print("[start] launching App.py - Ctrl+C stops the server.")
    return subprocess.call([sys.executable, "App.py"], cwd=PROJECT_ROOT)


if __name__ == "__main__":
    sys.exit(main())
