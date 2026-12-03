# Guide to Fix "MySQL Access Denied" for cpsc_app

**Date written:** 2026-12-03
**Last verified:** 2026-12-03 (see §10 — this exact procedure fixed the live system)

---

## 0. First, what is actually broken?

Symptom — the login page shows:

> "Database access was denied. The app database account needs to be restored..."

and the console prints:

> `1044 (42000): Access denied for user 'cpsc_app'@'localhost' to database 'production_inventory_db'`

Plain version: MySQL keeps a "permission notebook" — a system table named
`mysql.db` — that lists *who may use which database*. When that one table gets
damaged (an unclean shutdown, hibernation, power loss, or killing `mysqld.exe`),
**every database permission disappears at once**. The app account can still
sign in (its password lives in a different, healthy table), but it has no
permission to open its own database.

**Your app data is NOT damaged.** Only the permission notebook is. The fix is:
put a clean permission notebook in place, then write the two permission lines
back by hand.

Technical names you will see:
- `C:\xampp\mysql\data\mysql\` — the folder holding all MySQL system tables.
- `db.frm` — the table *definition* (blueprint) of `mysql.db`.
- `db.MAD` — the table *data* (the actual permission rows).
- `db.MAI` — the table *index*.
- `C:\xampp\mysql\backup\mysql\` — XAMPP's factory-fresh copy of all system tables (same MariaDB version; safe to copy from).

---

## 1. The one-line version (defense cheat card)

> **Stop -> backup -> start -> (2B only if MySQL won't start) -> paste -> start app.**

| # | Where | What to do |
|---|-------|------------|
| 1 | phpMyAdmin -> **Export** | Tick `phpmyadmin` + `production_inventory_db` -> Go -> save the `.sql` file to the Desktop |
| 2 | XAMPP panel | MySQL **Stop** -> copy `C:\xampp\mysql\data\mysql` to the Desktop -> MySQL **Start** |
| 2B | File Explorer — **only if MySQL won't start** | Move `db.frm`, `db.MAD`, `db.MAI` from `data\mysql` into `data\mysql\old_db_files`; copy the same three from `C:\xampp\mysql\backup\mysql\` into `data\mysql`; Start |
| 3 | phpMyAdmin -> **SQL** tab | Paste the GRANT block (§6) -> Go |
| 4 | phpMyAdmin -> **SQL** tab | Paste the SHOW GRANTS lines (§7) -> Go |
| 5 | Start the app as usual | http://127.0.0.1:5000/login -> **admin / 123** |

If MySQL DOES start on its own (Step 2), you can first try the softer repair in
phpMyAdmin -> SQL tab, and skip 2B when it says OK:

```sql
REPAIR TABLE mysql.db USE_FRM;
```

---

## 2. What you need open

- **XAMPP Control Panel** (Start / Stop buttons for MySQL).
- **phpMyAdmin** — http://localhost/phpmyadmin — log in as **root**, password **blank** (just press Enter).
- **File Explorer**.
- The app's usual launcher (whatever you normally double-click / run to open the system).

---

## 3. Step 1 — Back up the two databases (phpMyAdmin Export)

While MySQL is still running:

1. Open **http://localhost/phpmyadmin** -> log in **root** / blank password.
2. Top tab **Export**.
3. Choose **Custom - display all possible options**.
4. In the left-hand database list, tick **both**:
   - `phpmyadmin`  (this holds your saved **ERD / Designer layout**)
   - `production_inventory_db`  (this holds all app data)
5. Scroll down -> click **Go**.
6. Save the downloaded file to the **Desktop**, e.g. `cpsc_backup_2026-12-03.sql`.

This single `.sql` file is your most portable backup. Keep the latest one on
the Desktop and in your phone notes if possible.

> Why it works even now: root has global privileges from a healthy table, so
> Export can read both databases even while `mysql.db` is broken.

---

## 4. Step 2 — Stop everything, then copy the system folder

1. Close / stop the app (its console window, or `python scripts\stop_local.py`).
2. **XAMPP Control Panel -> MySQL -> Stop.** Wait until the button says **Start**.
   - **NEVER** end `mysqld.exe` from Task Manager and never `taskkill` it. Every
     kill is what keeps damaging these system tables.
3. Open **File Explorer** -> go to `C:\xampp\mysql\data`.
4. Right-click the **`mysql`** folder -> **Copy**.
5. Paste it on the **Desktop**.
   - This folder is the full set of MySQL system tables (about 90+ files,
     ~7 MB). It is the correct thing to back up at this level.
6. **XAMPP Control Panel -> MySQL -> Start.** Wait 10 seconds.

**Outcome A — MySQL turns green:** continue to Step 2.5 (optional repair) or
straight to Step 3.

**Outcome B — "MySQL shutdown unexpectedly":** do Step 2B.

---

## 4.5. Step 2.5 — Optional soft repair (only if MySQL started)

In phpMyAdmin -> **SQL** tab:

```sql
REPAIR TABLE mysql.db USE_FRM;
CHECK TABLE mysql.db;
```

- If `CHECK` says **status: OK** -> go to Step 3.
- If it says **Corrupt** -> do Step 2B.

---

## 5. Step 2B — "MySQL shutdown unexpectedly": replace the broken permission table

This is what actually saved the day on 2026-12-03. MySQL was dying right after
"Server socket created" in `mysql_error.log`, because it could not load the
broken permission table during startup. When that happens, you cannot repair it
from inside MySQL — you replace the table with the factory copy.

1. Make sure MySQL is **stopped** in XAMPP (button shows Start).
2. Open **File Explorer** -> `C:\xampp\mysql\data\mysql\`
3. Create a subfolder there named **`old_db_files`** (only if it does not exist yet).
4. **Move** (drag — do NOT delete) exactly these three files into `old_db_files`:
   - `db.frm`
   - `db.MAD`
   - `db.MAI`

   > Move ONLY these three. Do **not** move `event.frm`, `user.frm`,
   > `global_priv.*`, or anything else. (On 2026-12-03 `event.frm` was swept
   > along by mistake — harmless, but it made the unused `mysql.event` table
   > disappear until it was moved back. See §9.)

5. Open **`C:\xampp\mysql\backup\mysql\`**.
6. Select `db.frm`, `db.MAD`, `db.MAI` -> **Copy**.
7. Paste them into **`C:\xampp\mysql\data\mysql\`** (same names, they slot right in).
8. **XAMPP Control Panel -> MySQL -> Start.** Start once, wait 10 seconds.

**You know it worked when:** XAMPP shows MySQL green and
**http://localhost/phpmyadmin** loads (log in root / blank). A yellow warning
about the phpMyAdmin control user may appear — ignore it; Step 3 fixes it.

**If it STILL says "shutdown unexpectedly":** stop here. Click
**XAMPP -> Logs -> MySQL** (or open `C:\xampp\mysql\data\mysql_error.log`),
copy the **last 25 lines**, and get help with those lines. Do not keep
restarting blindly.

---

## 6. Step 3 — Write the permissions back (SQL)

After the swap the permission notebook is blank (factory state), so MySQL can
boot but `cpsc_app` still has no permission. Write it back:

phpMyAdmin -> **SQL** tab -> paste this whole block -> **Go**:

```sql
FLUSH PRIVILEGES;
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES ON production_inventory_db.* TO 'cpsc_app'@'localhost';
GRANT ALL PRIVILEGES ON phpmyadmin.* TO 'pma'@'localhost';
FLUSH PRIVILEGES;
```

What each line does:
- Line 2: gives the **app account** its normal rights on the app database.
  (It does NOT change the password — the app's saved password keeps working.)
- Line 3: gives **phpMyAdmin's control user** access to its own settings
  database, which is what restores your **Designer ERD layout**.
- `FLUSH PRIVILEGES` makes MySQL re-read the notebook immediately.

You should see a green "Your SQL query has been executed successfully" for
each statement.

> Not needed here: `SETUP_APP_DB_USER.py`. That script *rotates the password*,
> which you only need if login fails with **1045** (wrong password) instead of
> **1044** (no permission). This 1044 procedure never touches the password.

---

## 7. Step 4 — Verify

phpMyAdmin -> **SQL** tab -> paste -> **Go**:

```sql
SHOW GRANTS FOR 'cpsc_app'@'localhost';
SHOW GRANTS FOR 'pma'@'localhost';
CHECK TABLE mysql.db;
```

Expected results:

- `cpsc_app` shows:
  `GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES ON `production_inventory_db`.* TO ...`
- `pma` shows:
  `GRANT ALL PRIVILEGES ON `phpmyadmin`.* TO ...`
- `CHECK TABLE mysql.db` shows **status: OK**.

If either account still shows only `USAGE ON *.*`, the GRANT did not run —
re-paste the block from §6 and check for a red error message.

---

## 8. Step 5 — Start the app and check your data

1. Start the app the way you normally do.
2. Open **http://127.0.0.1:5000/login** -> log in **admin / 123**.
3. Quick checks:
   - Products page lists your catalog.
   - Stock Inventory opens.
   - phpMyAdmin -> `production_inventory_db` -> **Designer**: your ERD layout
     should be back exactly as saved (the coordinates were never lost — the
     broken `pma` permission is what hid them).

---

## 9. File management — what to keep, what never to move

### The three files that matter

| File | What it is |
|------|------------|
| `db.frm` | Definition (blueprint) of the permission table |
| `db.MAD` | Its data (the permission rows) |
| `db.MAI` | Its index |

These live in `C:\xampp\mysql\data\mysql\`. XAMPP's factory originals (same
version, safe to copy) live in `C:\xampp\mysql\backup\mysql\`.

### Folders to keep after a repair

Keep these on the Desktop (or OneDrive Desktop — on this machine the real
Desktop is `C:\Users\user\OneDrive\Desktop`):

1. **`cpsc_backup_<date>.sql`** — the phpMyAdmin Export from §3. The best
   single-file backup (app data + ERD coordinates). Keep the newest.
2. **A copy of the whole `mysql` system folder** — made in §4.
   - If the copy was taken *before* the repair, label it
     `mysql-before-fix-<date>`; its `db.*` files are the broken ones, so it is
     only a rollback history — never restore `db.*` from it.
   - After the fix is verified, make **one fresh copy** and label it
     `mysql-healthy-<date>`. This is the one worth keeping near.
3. **`old_db_files`** — the broken `db.*` moved aside in Step 2B. After
   confirming the fix, move the whole folder OUT of `data\mysql` onto the
   Desktop and rename it `mysql-broken-db-files-<date>`. Keep it until after
   the defense, then it can be deleted.

### Files you may see and should NOT delete

- **`db.MAD-<numbers>.BAK`**, `proxies_priv.MAD-*.BAK`, etc. — MariaDB names a
  damaged data file that way when it attempts its own repair. They are
  history, harmless. Leave them (or move them into the broken-files folder).
- **`event.frm` / `event.MAD` / `event.MAI`** — the (unused by this app)
  MySQL `event` table. They must stay in `data\mysql`. If `event.frm` is
  accidentally moved away, `mysql.event` reports "doesn't exist"
  (error 1146). Harmless for this app, but restore it: stop MySQL, move
  `event.frm` back into `data\mysql`, start MySQL, run
  `CHECK TABLE mysql.event;` (expect OK).

### Never touch

- `mysql.proxies_priv` — **never** run `REPAIR TABLE mysql.proxies_priv` on a
  running server; on 2026-11-20 that crashed `mysqld` outright.
- `instance/db_config.json` — do not edit or delete it "to make the error go
  away". It holds the app's working credentials.
- Do not fall back to connecting the app as root.

---

## 10. Verified results — 2026-12-03

After this exact procedure (Steps 2B -> 3 -> 4 -> 5):

- `CHECK TABLE mysql.db` -> **status: OK**
- `cpsc_app` grants -> `SELECT, INSERT, UPDATE, DELETE, CREATE, REFERENCES, INDEX, ALTER` on `production_inventory_db.*`
- `pma` grants -> `ALL PRIVILEGES` on `phpmyadmin.*`
- App login via `instance/db_config.json` -> **OK**
- Data intact: **5 users, 3 products, 4 purchase requests, 7 deliveries, 7 IARs**
- ERD data intact: `phpmyadmin.pma__table_coords` = 25 rows,
  `pma__pdf_pages` = 2 rows, `pma__designer_settings` = 1 row
  (this phpMyAdmin version stores coordinates in `pma__table_coords`;
  a separate `pma__designer_coords` table does not exist here and is not needed).

---

## 11. Prevention — so it does not happen on defense day

1. **Always stop MySQL from the XAMPP Control Panel** before shutting down,
   hibernating, sleeping, or closing the laptop. Never `taskkill mysqld.exe`.
2. Do not press MySQL Start repeatedly in quick succession; start once and wait.
3. Before a demo/defense, run the read-only health check:
   `python tools\xampp\CHECK_SYSTEM.py` (or `python tools\xampp\REPAIR_DB_ACCESS.py`
   without `--commit` — it only reports).
4. Keep the latest `cpsc_backup_<date>.sql` on the Desktop.
5. Remember the cheat card: **Stop -> backup -> start -> (2B if needed) -> paste -> start app.**

---

## 12. If it still fails — what to send for help

1. The exact error text on the login page and/or the app console.
2. The **last 25 lines** of `C:\xampp\mysql\data\mysql_error.log`
   (or XAMPP -> Logs -> MySQL).
3. Which step you were on and what you clicked.

The log's last lines always name the real reason. "Server socket created" as
the *last* line means the server died while loading permissions — that is
Step 2B territory.

---

## Appendix — related project tools (optional, advanced)

- `tools\xampp\CHECK_SYSTEM.py` — read-only MySQL health report.
- `tools\xampp\REPAIR_DB_ACCESS.py` — dry-run by default; `--commit` backs up
  and repairs listed grant tables, then re-provisions the app account.
  It cannot rebuild a table that already failed its own auto-repair — that is
  exactly when Step 2B (factory swap) is needed instead.
- `tools\xampp\start_mysql.py` / `tools\xampp\stop_mysql.py` — scripted
  clean start/stop if you prefer them over the Control Panel.
