"""scripts/stop_system.py — end of day: stop the app, then MySQL, cleanly.

    python scripts\\stop_system.py          # stop the app server only
    python scripts\\stop_system.py --all    # also stop MySQL (clean shutdown)

Stopping the app reuses scripts/stop_local.py, which finds servers by their
process command line (Windows lets two listeners share port 5000, so a port
scan alone is not enough).

Stopping MySQL goes through tools/xampp/stop_mysql.py, which asks the server
to shut down (mysqladmin shutdown), waits for the process to disappear and
then waits an extra three seconds for MariaDB to finish its own cleanup. That
settle time matters: starting MySQL inside it damaged mysql.proxies_priv on
2026-11-20. Neither script ever force-kills mysqld — an unclean stop is what
corrupts XAMPP's Aria grant tables.
"""
import argparse
import os
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)

STOP_LOCAL = os.path.join(PROJECT_ROOT, "scripts", "stop_local.py")
STOP_MYSQL = os.path.join(PROJECT_ROOT, "tools", "xampp", "stop_mysql.py")


def say(message):
    print(message, flush=True)


def run(script, label):
    if not os.path.isfile(script):
        say(f"[stop] {label}: script missing ({script}).")
        return False
    result = subprocess.run([sys.executable, script], cwd=PROJECT_ROOT)
    ok = result.returncode == 0
    say(f"[stop] {label}: {'done' if ok else 'FAILED (see the lines above)'}.")
    return ok


def main():
    parser = argparse.ArgumentParser(description="Stop CPSC Inventory cleanly.")
    parser.add_argument("--all", action="store_true",
                        help="also stop MySQL (recommended before shutting the PC down)")
    args = parser.parse_args()

    say(f"[stop] {datetime_now()}")
    ok = run(STOP_LOCAL, "app server")
    if args.all:
        ok = run(STOP_MYSQL, "MySQL") and ok
        if ok:
            say("[stop] It is now safe to shut the computer down.")
        else:
            say("[stop] MySQL did NOT report a clean stop. Do NOT force-kill it;")
            say("[stop] open the XAMPP Control Panel and press Stop on MySQL.")
    else:
        say("[stop] MySQL is still running. Run with --all before shutting down.")
    return 0 if ok else 1


def datetime_now():
    import time
    return time.strftime("%Y-%m-%d %H:%M:%S")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    sys.exit(main())
