# tools/xampp — the MySQL rescue kit

Four small scripts that start, stop, check and repair XAMPP's MySQL. They exist
because this machine's MySQL has been damaged twice by an **unclean shutdown**
(the laptop hibernated while `mysqld.exe` was still running). The damage never
looks like a MySQL problem at first — it looks like "the app's password is
wrong", or "login says Access denied", or "MySQL is Running but nothing works".

Run these from the **project folder** (not from `tools\xampp`).

| Script | Writes anything? | Use it when |
|---|---|---|
| `start_mysql.py` | Moves junk files aside | MySQL will not start from the XAMPP panel, or you want to start it from the command line safely |
| `stop_mysql.py` | No (just stops) | Every time before hibernating, shutting down or rebooting |
| `CHECK_SYSTEM.py` | **No — read-only** | Something looks wrong; before a demo; after any repair |
| `REPAIR_DB_ACCESS.py` | Only with `--commit` | `CHECK_SYSTEM` or the login page reports **1044** / a missing grant |

---

## The normal loop

```bat
python tools\xampp\start_mysql.py       :: morning / after a reboot
python scripts\start_local.py           :: start the app
:: ... use the system ...
python scripts\stop_local.py            :: close the app
python tools\xampp\stop_mysql.py        :: NOW it is safe to power off
```

---

## 1. `start_mysql.py` — start MySQL the way that survives this machine

```bat
python tools\xampp\start_mysql.py
```

What it does, in order:

1. If MySQL is already running, it only checks that it answers a query and
   stops there (it never starts a second copy).
2. Deletes `mysql.pid` **only if no `mysqld.exe` is running** (a leftover pid
   file makes MySQL think another copy is alive and refuse to start).
3. Moves *replication debris* out of `C:\xampp\mysql\data` into
   `%TEMP%\opencode\repl_debris_<date>\`. These are files whose names are
   copies of old error-log lines (`master-*.info`, `relay-log-*`,
   `mysql-relay-bin-*`, `multi-master.info`). A few of them make every later
   start die silently right after "Server socket created" with
   *"Failed to initialize multi master structures"*. They are **moved, never
   deleted**, so nothing is lost.
4. Starts `mysqld.exe` with XAMPP's own settings file
   (`--defaults-file=C:\xampp\mysql\bin\my.ini --standalone`).
   **Never launch `mysqld.exe` bare** — it loads MySQL's built-in defaults
   instead of XAMPP's, and the next normal start crashes.
5. Waits up to 90 seconds for a real login + query round-trip.

Success looks like:

```text
[start-mysql] PASS - MySQL is ready (10.4.32-MariaDB, buffer pool 128 MB).
```

If it prints `FAILED`, copy the last log lines it shows and check them with
`CHECK_SYSTEM.py`.

---

## 2. `stop_mysql.py` — stop it **cleanly**, and prove it

```bat
python tools\xampp\stop_mysql.py
```

1. Asks MySQL to shut down (`mysqladmin shutdown`). It never kills the process.
2. Waits until no `mysqld.exe` is left (up to 60 s).
3. Waits a further 3 seconds — Aria (the storage engine that holds MySQL's own
   privilege tables) finishes writing just after the process disappears.
4. Reads `mysql_error.log` and checks whether this run ended in
   *"Shutdown complete"* or needed a crash recovery.

Success looks like:

```text
[stop-mysql] PASS - the log confirms 'Shutdown complete'. It is safe to power off.
```

If it prints `FAILED`, **do not power off**. Open the XAMPP Control Panel and
press Stop for MySQL, then run the command again.

> Why the fuss: every unclean stop can corrupt `mysql.db` /
> `mysql.proxies_priv`. Those are the tables that hold "cpsc_app may use the
> app database". When one is unreadable the app still *authenticates* but gets
> **1044 Access denied** — which looks like a password problem and is not.

---

## 3. `CHECK_SYSTEM.py` — the read-only health report

```bat
python tools\xampp\CHECK_SYSTEM.py
```

Six sections, each printing `[ok]`, `[warn]` or `[FAIL]`:

1. **app account** — can `cpsc_app` connect to `production_inventory_db`?
2. **app tables** — `CHECK TABLE` on all 16 application tables.
3. **grant tables** — `CHECK TABLE` on the eight `mysql.*` privilege tables.
4. **app account grant** — does `cpsc_app` still hold its permission on the
   application database? (`SHOW GRANTS`)
5. **previous MySQL stop** — did this server start need a crash recovery?
   (That means the previous shutdown was unclean.)
6. **InnoDB buffer pool** — should read 128 MB.

It only runs `SELECT`, `SHOW` and `CHECK TABLE`. It never writes a row, never
repairs anything.

```text
[check] SYSTEM OK - safe for the demo.
```

Exit codes: `0` healthy, `1` at least one failure, `2` could not run the deep
checks (MySQL down, or no administrator access).

---

## 4. `REPAIR_DB_ACCESS.py` — the 1044 repair

```bat
python tools\xampp\REPAIR_DB_ACCESS.py            :: dry run — reports, changes nothing
python tools\xampp\REPAIR_DB_ACCESS.py --commit   :: repair
```

Run the dry run first. It prints three lines:

```text
[repair] app login       : OK            (or FAILED - <reason>)
[repair] database grant  : present       (or MISSING)
[repair] damaged tables  : none          (or db, tables_priv, …)
```

With `--commit` it:

1. backs up the `mysql.*` grant-table files to
   `dev\maintenance\backups\sys_repair_<timestamp>\` **before** touching anything;
2. runs `REPAIR TABLE` on each damaged table, then `FLUSH PRIVILEGES`;
3. re-checks the tables;
4. if the grant is still missing, re-provisions the app account with
   `dev\maintenance\SETUP_APP_DB_USER.py`;
5. confirms the app account can log in before printing PASS.

**`mysql.proxies_priv` is never repaired.** On this MariaDB build, repairing it
crashes `mysqld` outright. It is backed up and left alone.

After a successful repair, **restart the app** (it reads the database password
once, at startup):

```bat
python scripts\stop_local.py
python scripts\start_local.py
```

Then prove login works in a browser — a restart alone is not proof.

---

## Decision guide

| Symptom | First step |
|---|---|
| XAMPP panel will not start MySQL | `start_mysql.py` |
| MySQL runs, app says *Database connection failed* | `CHECK_SYSTEM.py` |
| `CHECK_SYSTEM` reports 1044 or "no grant" | `REPAIR_DB_ACCESS.py` (dry run), then `--commit` |
| `CHECK_SYSTEM` reports a damaged table | `REPAIR_DB_ACCESS.py --commit`; if it fails, read the escalation line it prints |
| Login says 1045 (wrong password) | `python dev\maintenance\SETUP_APP_DB_USER.py` |
| Everything is fine but you are about to shut down | `stop_mysql.py` |

## Hard rules

- **Never** kill `mysqld.exe` from Task Manager unless a script explicitly
  tells you to (a wedged process is the only exception, and it needs a decision
  from you first).
- **Never** run `mysqld.exe` without `--defaults-file=…\my.ini`.
- **Never** run `REPAIR TABLE` on `mysql.proxies_priv`.
- **Never** hand-edit files inside `C:\xampp\mysql\data\mysql`.
- Back up `C:\xampp\mysql\data` before any manual repair.

## Environment overrides

All four scripts read the administrator login from the environment when the
default (`root`, no password) is not what your XAMPP uses:

```bat
set DB_ROOT_USER=root
set DB_ROOT_PASSWORD=yourpassword
```
