"""scripts/run_production.py — WSGI entry point for a real (non-dev) server.

`python App.py` still exists for the local demo: it starts Werkzeug's built-in
server, which is single-process-ish, prints a warning banner, and is not meant
to face users. This runner serves the SAME Flask app through Waitress, a
production WSGI server that needs no configuration and works on Windows.

Run it from the project root so `core` and `App.py` resolve:

    python scripts\\run_production.py        # http://127.0.0.1:5027
    HOST=0.0.0.0 PORT=8080 python scripts\\run_production.py
    python scripts\\run_production.py --host 0.0.0.0 --port 8080

Environment variables (flags win when both are given):
    HOST             bind address            (default 127.0.0.1 — local only)
    PORT             TCP port                (default 5027)
    WAITRESS_THREADS worker threads          (default 4)
    SESSION_COOKIE_SECURE=1  set this ONLY when the site is served over HTTPS
                             (behind a TLS proxy), otherwise login cookies are
                             rejected by the browser.

Nothing here changes App.py, its routes, the database, or `python App.py`.
"""
import argparse
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

TRUE_VALUES = {"1", "true", "yes", "on"}


def _env_int(name, default, minimum=1):
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        print(f"[run_production] {name}='{raw}' is not a number - using {default}.")
        return default
    if value < minimum:
        print(f"[run_production] {name} must be >= {minimum} - using {default}.")
        return default
    return value


def main():
    parser = argparse.ArgumentParser(description="Serve the CPSC Inventory app with Waitress.")
    parser.add_argument("--host", default=os.environ.get("HOST") or "127.0.0.1")
    parser.add_argument("--port", type=int, default=_env_int("PORT", 5027))
    parser.add_argument("--threads", type=int,
                        default=_env_int("WAITRESS_THREADS", 4))
    args = parser.parse_args()

    try:
        from waitress import serve
    except ImportError:
        print("[run_production] Waitress is not installed.")
        print("                 python -m pip install waitress")
        print("                 (offline machine: copy the waitress wheel over and"
              " install it from that file)")
        return 1

    if (os.environ.get("FLASK_DEBUG") or "").strip().lower() in TRUE_VALUES:
        print("[run_production] FLASK_DEBUG is set, but this runner never enables"
              " the Werkzeug debugger. Use `python App.py` if you want tracebacks.")

    if (os.environ.get("SESSION_COOKIE_SECURE") or "").strip().lower() in TRUE_VALUES:
        print("[run_production] SESSION_COOKIE_SECURE=1 - sessions only work over HTTPS.")

    from App import app  # import AFTER waitress check: a missing server is the clearer error
    from core.db import check_connection

    _db_ok, _db_msg = check_connection()
    print(f"[run_production] DB {'OK' if _db_ok else 'ATTENTION'} - {_db_msg}",
          flush=True)

    print(f"[run_production] serving CPSC Inventory on http://{args.host}:{args.port}"
          f"  ({args.threads} threads, Waitress)", flush=True)
    serve(app, host=args.host, port=args.port, threads=args.threads,
          ident="CPSC Inventory")
    return 0


if __name__ == "__main__":
    sys.exit(main())
