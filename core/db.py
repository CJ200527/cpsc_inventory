"""core/db.py — database engine dispatcher.
Every module imports its connection helpers from here; which engine answers
depends on the DB_ENGINE environment variable:

  DB_ENGINE=sqlite   the bundled Windows installer (CPSC Inventory Setup.exe).
                     A single file at DB_PATH (default instance/cpsc.db), no
                     MySQL, no XAMPP - see core/db_sqlite.py.
  anything else      the office/XAMPP MySQL server (the default) - see
                     core/db_mysql.py. Unchanged behaviour for the project
                     folder delivered alongside the installer.

The import happens once, at startup, so the rest of the app never branches on
the engine.
"""

import os as _os

ENGINE = (_os.environ.get("DB_ENGINE") or "mysql").strip().lower()

if ENGINE in ("sqlite", "sqlite3"):
    from core.db_sqlite import (  # noqa: F401
        get_db_connection,
        check_connection,
        describe_connection_error,
        get_db_settings,
        reset_pool,
    )
else:
    from core.db_mysql import (  # noqa: F401
        get_db_connection,
        check_connection,
        describe_connection_error,
        get_db_settings,
        reset_pool,
    )
