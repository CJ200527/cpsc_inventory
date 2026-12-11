"""core/logging_setup.py — one logging configuration for the whole app (M5).

Before this module the process had no logging framework: 70-odd bare
`print()` calls went to stderr and vanished when the console closed, and a
500 left no trace anywhere. `configure_logging()` attaches a rotating file
handler AND a console handler to the ROOT logger, so every module logger,
Flask's `app.logger` and Werkzeug's server logger are captured in
`logs/app.log` (2 MB x 5 files) and still visible in the terminal.

The console handler is load-bearing, not decoration: Werkzeug's `_log()`
adds its own stderr handler ONLY when no ancestor logger has a level
handler. A file handler alone on root therefore silenced the
`* Running on http://127.0.0.1:5000` banner (the "no localhost anymore"
regression of 2026-11-02). Root owns both handlers, Flask sees one and
skips its duplicate default handler, so each line prints once and is
written to the file once.

Names covered:
  cpsc.audit   — audit-trail write failures (the trail itself lives in MySQL)
  cpsc.request — security-relevant request events
  App          — the application logger (Flask derives it from the module)
"""

import logging
import os
import sys
from logging.handlers import RotatingFileHandler

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Frozen-aware state root, mirroring App.py: a PyInstaller bundle unpacks the
# code under sys._MEIPASS, so resolving logs/ from __file__ would write into a
# directory that disappears (or is read-only) and the log would silently
# vanish. Beside the .exe is the durable location.
if getattr(sys, "frozen", False):
    STATE_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    STATE_DIR = PROJECT_ROOT
# CHANGE HERE: where log files are written. `logs/` is gitignored, and an
# unwritable directory does NOT stop the app — the console handler keeps
# working (see the OSError branch below).
LOG_DIR = os.path.join(STATE_DIR, "logs")
LOG_FILE = os.path.join(LOG_DIR, "app.log")
# CHANGE HERE: each line's shape. %(asctime)s=when, %(levelname)s=severity,
# %(name)s=which logger, %(process)d=PID, %(message)s=the text.
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s [%(process)d]: %(message)s"


def configure_logging():
    """Idempotent root-logger setup. Safe to call twice (tests, wsgi import)."""
    root = logging.getLogger()
    # The flag prevents duplicate handlers when App.py is imported twice by
    # the test suite — without it every log line would print twice.
    if getattr(root, "_cpsc_configured", False):
        return root

    # CHANGE HERE: default verbosity. LOG_LEVEL=DEBUG in the environment adds
    # DEBUG/INFO lines; WARNING quiets the terminal during a demo.
    level_name = (os.environ.get("LOG_LEVEL") or "INFO").strip().upper()
    level = getattr(logging, level_name, logging.INFO)
    formatter = logging.Formatter(LOG_FORMAT)

    # Console handler: keep the terminal useful (and keep Werkzeug's
    # "Running on http://..." banner visible — see the module docstring).
    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setFormatter(formatter)
    console_handler.setLevel(level)
    root.addHandler(console_handler)

    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        # CHANGE HERE: log rotation. 2 MB per file, 5 old files kept, so the
        # app can never fill the disk with logs. Raising maxBytes keeps more
        # history per file; raising backupCount keeps more files.
        file_handler = RotatingFileHandler(
            LOG_FILE, maxBytes=2 * 1024 * 1024, backupCount=5, encoding="utf-8"
        )
        file_handler.setFormatter(formatter)
        file_handler.setLevel(level)
        root.addHandler(file_handler)
    except OSError as err:
        # An unwritable logs/ directory must not stop the app; console logging
        # still works exactly as before.
        logging.getLogger("cpsc").warning("file logging unavailable: %s", err)

    root.setLevel(level)
    # Third-party libraries are chatty at INFO (mysql.connector logs every
    # auth plugin it loads, on every pooled connect). Keep them at WARNING;
    # the INFO lines an operator needs come from the app and Werkzeug.
    logging.getLogger("mysql.connector").setLevel(logging.WARNING)
    root._cpsc_configured = True
    return root
