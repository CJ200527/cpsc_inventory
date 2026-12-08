# tools/db

One script lives here: **`SETUP_APP_DB_USER.py`**. It creates (or rotates) the
least-privilege MySQL account the app connects as (`cpsc_app`), grants it
`SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES` on
`production_inventory_db` only, and writes `instance/db_config.json`, which
`core/db.py` reads at startup.

```bat
python tools\db\SETUP_APP_DB_USER.py            :: provision / rotate
python tools\db\SETUP_APP_DB_USER.py --revert   :: remove config + drop the user
```

Run it when login reports **1045** (the app account is missing) or after any
MySQL repair. **It rotates the password on every run**, so the app must be
restarted afterwards (`python scripts\start_local.py`).

`REPAIR_DB_ACCESS.py --commit` (in `tools/xampp`) calls this script
automatically when the app grant is lost, and stores grant-table backups under
`tools/db/backups/` (gitignored).
