"""tools/xampp/INSTALL_MYSQL_SERVICE.py — run MySQL as a Windows service (office PC only).

    python tools\\xampp\\INSTALL_MYSQL_SERVICE.py            # status (default)
    python tools\\xampp\\INSTALL_MYSQL_SERVICE.py install    # register + start
    python tools\\xampp\\INSTALL_MYSQL_SERVICE.py remove     # stop + unregister
    python tools\\xampp\\INSTALL_MYSQL_SERVICE.py --name MYNAME install

WHY: a service starts with Windows and is shut down by Windows with a real
clean stop. People switching the PC off at the end of the day never have to
remember the XAMPP Control Panel, which is the whole cause of the corrupted
mysql.* grant tables this project has hit again and again.

DO NOT RUN THIS ON THE LAPTOP THE PROJECT WAS BUILT ON. The laptop keeps its
current XAMPP-panel setup; the service is installed on the fresh office PC,
before its first start. Read DEPLOYMENT.md first.

Safety rules baked in here:
- installing or starting the service is refused while a standalone mysqld is
  running (two servers on one data directory corrupts it);
- `remove` always stops the service first, and never force-kills anything;
- the service uses XAMPP's own my.ini, so buffer sizes and the data directory
  stay exactly as configured.
"""
import argparse
import os
import subprocess
import sys
import time

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MYSQL_BIN = r"C:\xampp\mysql\bin"
MYSQLD = os.path.join(MYSQL_BIN, "mysqld.exe")
DEFAULTS_FILE = os.path.join(MYSQL_BIN, "my.ini")
DEFAULT_NAME = "CPSCMariaDB"


def say(message):
    print(message, flush=True)


def is_admin():
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def sc(args):
    result = subprocess.run(["sc"] + args, capture_output=True, text=True)
    return result.returncode, (result.stdout or "") + (result.stderr or "")


def service_state(name):
    code, out = sc(["query", name])
    if code != 0:
        return None
    for line in out.splitlines():
        line = line.strip()
        if line.startswith("STATE"):
            return line
    return "unknown"


def mysqld_running():
    result = subprocess.run(["tasklist", "/FI", "IMAGENAME eq mysqld.exe"],
                            capture_output=True, text=True)
    return "mysqld.exe" in (result.stdout or "").lower()


def mysql_answers(timeout=4):
    try:
        import mysql.connector
        from core.db import get_db_settings
        conn = mysql.connector.connect(connect_timeout=timeout, **get_db_settings())
        try:
            cur = conn.cursor()
            cur.execute("SELECT 1")
            cur.fetchone()
            cur.close()
        finally:
            conn.close()
        return True
    except Exception:
        return False


def wait_until_answering(tries=30, pause=2.0):
    for _ in range(tries):
        if mysql_answers():
            return True
        time.sleep(pause)
    return False


def preflight():
    problems = []
    if not is_admin():
        problems.append("Run this from a Command Prompt opened as Administrator.")
    if not os.path.isfile(MYSQLD):
        problems.append(f"mysqld.exe not found at {MYSQLD}.")
    if not os.path.isfile(DEFAULTS_FILE):
        problems.append(f"my.ini not found at {DEFAULTS_FILE}.")
    if mysqld_running():
        problems.append(
            "A standalone mysqld is running right now. Stop it cleanly first "
            "(XAMPP Control Panel > Stop, or python tools\\xampp\\stop_mysql.py), "
            "then run this again.")
    if problems:
        for p in problems:
            say(f"[service] STOP - {p}")
        return False
    return True


def show_status(name):
    state = service_state(name)
    if state is None:
        say(f"[service] '{name}' is not installed.")
        say("[service] Install it with:  python tools\\xampp\\INSTALL_MYSQL_SERVICE.py install")
        return 0
    say(f"[service] '{name}' : {state}")
    say(f"[service] Database answers: {'YES' if mysql_answers() else 'NO'}")
    return 0


def install(name):
    if not preflight():
        return 1
    if service_state(name) is not None:
        say(f"[service] '{name}' is already installed. Nothing to do.")
        return 0

    say(f"[service] Registering '{name}' with XAMPP's my.ini ...")
    result = subprocess.run([MYSQLD, "--install", name, f"--defaults-file={DEFAULTS_FILE}"],
                            capture_output=True, text=True)
    if result.returncode != 0:
        say(f"[service] STOP - registration failed: {(result.stderr or result.stdout).strip()}")
        return 1

    code, out = sc(["config", name, "start=", "auto"])
    if code != 0:
        say(f"[service] WARNING - could not set Automatic start: {out.strip()}")
    else:
        say("[service] Start type: Automatic.")

    say("[service] Starting the service ...")
    code, out = sc(["start", name])
    if code != 0:
        say(f"[service] STOP - the service did not start: {out.strip()}")
        say("[service] Check C:\\xampp\\mysql\\data\\mysql_error.log for the reason.")
        return 1

    if wait_until_answering():
        say("[service] PASS - MySQL is running as a service and the database answers.")
        return 0
    say("[service] The service started but the database does not answer yet.")
    say("[service] Check C:\\xampp\\mysql\\data\\mysql_error.log, then run the status command.")
    return 1


def remove(name):
    if not is_admin():
        say("[service] STOP - run this from a Command Prompt opened as Administrator.")
        return 1
    state = service_state(name)
    if state is None:
        say(f"[service] '{name}' is not installed. Nothing to do.")
        return 0

    say(f"[service] Stopping '{name}' (clean shutdown) ...")
    subprocess.run(["net", "stop", name], capture_output=True, text=True)
    for _ in range(30):
        if service_state(name) in (None, "unknown") or "STOPPED" in (service_state(name) or ""):
            break
        time.sleep(2)
    time.sleep(3)  # the same settle window tools/xampp/stop_mysql.py keeps

    say("[service] Unregistering ...")
    result = subprocess.run([MYSQLD, "--remove", name], capture_output=True, text=True)
    if result.returncode != 0:
        say(f"[service] STOP - removal failed: {(result.stderr or result.stdout).strip()}")
        return 1
    say("[service] PASS - the service is removed. MySQL now starts only from the XAMPP panel.")
    return 0


def main():
    parser = argparse.ArgumentParser(description="Manage the CPSC Inventory MySQL service.")
    parser.add_argument("action", nargs="?", default="status",
                        choices=("status", "install", "remove"))
    parser.add_argument("--name", default=DEFAULT_NAME, help=f"service name (default {DEFAULT_NAME})")
    args = parser.parse_args()

    if os.name != "nt":
        say("[service] This script only applies to Windows.")
        return 1
    if args.action == "status":
        return show_status(args.name)
    if args.action == "install":
        return install(args.name)
    return remove(args.name)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    sys.exit(main())
