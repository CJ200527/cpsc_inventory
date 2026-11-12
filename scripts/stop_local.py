"""scripts/stop_local.py — stop every CPSC Inventory server holding port 5000.

Why this exists: Windows lets a second `python App.py` bind 127.0.0.1:5000
while an older one is still listening (SO_REUSEADDR). The new start prints no
error, and the browser then talks to whichever process answers — often the
forgotten one, still serving the templates it loaded hours earlier. Restarting
therefore appears to change nothing.

    python scripts\\stop_local.py

It finds every python process whose command line runs App.py or
run_production.py, force-stops them, and waits until port 5000 stops answering.
Safe to run at any time: with nothing running it just says so.
"""
import json
import os
import re
import socket
import subprocess
import sys
import time

HOST = "127.0.0.1"
PORT = 5000

# A process only counts as OUR server when the command line names App.py (or
# the Waitress runner) as a script argument. Quoted Windows paths and both
# slash styles are matched; an unrelated script that merely mentions the name
# in a path segment is not.
_SERVER_ARG = re.compile(r'(^|[\s"/\\])(?:app|run_production)\.py("|\s|$)',
                         re.IGNORECASE)

# CommandLine is the authority here: on 2026-11-13 two servers shared port
# 5000 and netstat showed no LISTENING row at all, so a port scan alone would
# have missed the stale process.
_PROCESS_QUERY = (
    "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | "
    "ForEach-Object { [pscustomobject]@{ "
    "pid = $_.ProcessId; "
    "created = $(if ($_.CreationDate) { $_.CreationDate.ToString('yyyy-MM-dd HH:mm') } else { '?' }); "
    "command = $_.CommandLine } } | ConvertTo-Json -Compress"
)


def port_is_open(host=HOST, port=PORT, timeout=0.4):
    """True when something already answers a TCP connect on host:port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(timeout)
        return probe.connect_ex((host, port)) == 0


def app_processes():
    """Return [{pid, created, command}] for python processes running a server."""
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", _PROCESS_QUERY],
            capture_output=True, text=True, timeout=30,
        )
        rows = json.loads(result.stdout.strip() or "[]")
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    if isinstance(rows, dict):
        rows = [rows]
    me = os.getpid()
    found = []
    for row in rows:
        pid = int(row.get("pid") or 0)
        command = row.get("command") or ""
        if pid and pid != me and _SERVER_ARG.search(command):
            found.append({"pid": pid, "created": row.get("created") or "?",
                          "command": command})
    return found


def stop_app_servers(wait_seconds=8):
    """Stop every python server process. True when port 5000 ends up free."""
    found = app_processes()
    if not found:
        if port_is_open():
            print(f"[stop] nothing to stop, but port {PORT} is still answering")
            print("[stop] - another program owns it. Close that program first.")
            return False
        print("[stop] no CPSC Inventory server is running.")
        return True

    for row in found:
        print(f"[stop] stopping PID {row['pid']} (started {row['created']})")
        print(f"       {row['command']}")
        subprocess.run(["taskkill", "/PID", str(row["pid"]), "/F"],
                       capture_output=True, text=True)

    deadline = time.monotonic() + wait_seconds
    while time.monotonic() < deadline:
        if not port_is_open() and not app_processes():
            print(f"[stop] port {PORT} is free.")
            return True
        time.sleep(0.3)

    print(f"[stop] a server still answers on port {PORT} - stop it by hand.")
    return False


def main():
    # Redirected output is block-buffered: without this the [stop] lines can
    # sit unseen while the child server prints, which looks like a hang.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    return 0 if stop_app_servers() else 1


if __name__ == "__main__":
    sys.exit(main())
