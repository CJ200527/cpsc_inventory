# Guide to Fix MySQL Not Starting — `proxies_priv` Corrupt

**Created:** 2026-12-03 · **Verified:** 2026-12-03 · **Applies to:** XAMPP MariaDB 10.4.32, `C:\xampp\mysql`

> Companion file: **Guide to Fix MySQL Access Denied For cpsc_app.md**
> (same folder). That one covers the *app says access denied* failure;
> this one covers *MySQL refuses to start at all*.

---

## 0. What this problem looks like

- **XAMPP Control Panel → Start MySQL** → the server makes a sound, then the
  button pops back to **Start**. It never stays green.
- `C:\xampp\mysql\data\mysql_error.log` (or **XAMPP → Logs → MySQL**) ends with:

  ```
  [Note] Server socket created on IP: '::'.
  [ERROR] mysqld.exe: Index for table '.\mysql\proxies_priv' is corrupt; try to repair it
  [ERROR] Couldn't repair table: mysql.proxies_priv
  [ERROR] Fatal error: Can't open and lock privilege tables: Index for table 'proxies_priv' is corrupt; try to repair it
  [ERROR] Aborting
  ```

- The app then cannot connect; the login page says
  *"Database connection failed"*.

Search phrase if you ever need help:
**"Index for table '.\mysql\proxies_priv' is corrupt"** — that exact line is
the fingerprint of this problem.

### What `proxies_priv` actually is (plain words)

It is MySQL's list of *"who is allowed to act as another user"* (the PROXY
privilege). **This installation has zero entries in it**, so replacing it
loses nothing.

It is an **Aria** table stored as three files in `C:\xampp\mysql\data\mysql\`:

| File | Holds |
|---|---|
| `proxies_priv.frm` | the table's structure |
| `proxies_priv.MAD` | the rows (should be empty) |
| `proxies_priv.MAI` | the index |

Aria tables are fragile when MySQL is **killed or hibernated instead of
stopped** — this exact table died on 2026-11-20 and again on 2026-12-03 from
hard shutdowns. Aria cannot rebuild this table by itself
(`Couldn't repair table` in the log is that failure).

**The cure is to put XAMPP's factory copy of the three files back.**
XAMPP permanently keeps a pristine copy inside
`C:\xampp\mysql\backup\mysql\` (files dated Oct 2019, untouched).

---

## 1. Defense cheat card (60 seconds)

```
Stop/confirm MySQL stopped  →  move 3 damaged files to old_db_files
→  copy 3 factory files from backup\mysql  →  Start MySQL  →  verify  →  app login
```

The three files, every time:

`proxies_priv.frm` · `proxies_priv.MAD` · `proxies_priv.MAI`

---

## 2. Rules you must never break

1. **Never run `mysqld.exe` directly from a terminal.** Only start MySQL from
   the **XAMPP Control Panel** (or `tools\xampp\start_mysql.py`, which uses
   XAMPP's `bin\my.ini`). A bare `mysqld.exe` uses different defaults and
   corrupts the InnoDB logs.
2. **Never run `REPAIR TABLE mysql.proxies_priv`.** On 2026-11-20 it crashed
   the running server. For this table the fix is *replace the files*, never
   *repair*.
3. **Stop MySQL from the panel before shutting down or hibernating the
   laptop.** Never `taskkill` / "End task" on `mysqld.exe`. Every hard kill is
   what keeps re-corrupting these Aria tables (this is the #1 cause).
4. **Do not run the TikTok "rename `data` to `old_data`" video here.** It
   works only in the sense that it replaces the system schema — but it also
   erases both MySQL accounts (`cpsc_app`, `pma`), wipes the ERD, and mixes
   old `ibdata1` with fresh log files. See Appendix A for the full verdict.

---

## 3. What to open

1. **XAMPP Control Panel** (MySQL must be **stopped**; button says *Start*).
2. **File Explorer →** `C:\xampp\mysql\data\mysql` (the live system tables).
3. **File Explorer →** `C:\xampp\mysql\backup\mysql` (the factory copies).
4. `old_db_files` already exists inside `C:\xampp\mysql\data\mysql` — that is
   the junk drawer where damaged files go (it is NOT read by MySQL).

---

## 4. Step 1 — move the damaged three out of the way

In `C:\xampp\mysql\data\mysql`:

1. Select **exactly** these three files:
   `proxies_priv.frm`, `proxies_priv.MAD`, `proxies_priv.MAI`.
2. **Cut** (Ctrl+X) → open the `old_db_files` subfolder → **Paste** (Ctrl+V).

Leave everything else alone. Do not touch the `proxies_priv.MAD-…BAK` files —
they are MariaDB's own leftovers from earlier crashes and are harmless.

---

## 5. Step 2 — copy the factory trio back

In `C:\xampp\mysql\backup\mysql`:

1. Select the same three files:
   `proxies_priv.frm`, `proxies_priv.MAD`, `proxies_priv.MAI`.
2. **Copy** (Ctrl+C) → go back to `C:\xampp\mysql\data\mysql` → **Paste**.

**Check the sizes you just pasted — this proves you copied from the right
folder:**

| File | Must be |
|---|---|
| `proxies_priv.frm` | **2,837 bytes** |
| `proxies_priv.MAD` | **16,384 bytes** |
| `proxies_priv.MAI` | **24,576 bytes** |

If `proxies_priv.MAD` is not 16,384 bytes, you pasted the damaged file back —
cut it out again and redo Step 2.

> Why this works: it is the same technique that fixed `mysql.db` on
> 2026-12-03 at 17:55. Factory files are byte-identical to what MariaDB
> 10.4.32 expects, and the table is empty anyway.

---

## 6. Step 3 — start MySQL

1. **XAMPP Control Panel → Start** (MySQL row).
2. Wait ~15 seconds. The button should read **Stop** and the row should be
   green.
3. Click **Admin** — phpMyAdmin should open.

If it refuses to start, jump to §9 (send me the log tail). Do **not** press
Start/Stop repeatedly — each forced kill makes the next start harder.

---

## 7. Step 4 — verify in phpMyAdmin (SQL tab → paste → Go)

```sql
CHECK TABLE mysql.proxies_priv;
CHECK TABLE mysql.db;
SHOW GRANTS FOR 'cpsc_app'@'localhost';
SHOW GRANTS FOR 'pma'@'localhost';
SELECT COUNT(*) FROM phpmyadmin.pma__table_coords;
```

**Expected (verified 2026-12-03):**

| Query | Expected result |
|---|---|
| `CHECK mysql.proxies_priv` | **OK** |
| `CHECK mysql.db` | **OK** |
| `SHOW GRANTS … cpsc_app` | `GRANT USAGE ON *.*` **and** `GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, REFERENCES, INDEX, ALTER ON production_inventory_db.*` |
| `SHOW GRANTS … pma` | `GRANT USAGE ON *.*` **and** `GRANT ALL PRIVILEGES ON phpmyadmin.*` |
| `COUNT(pma__table_coords)` | **25** |

**Important:** this fix touches only `proxies_priv`, so it does **not**
change any account or grant. If the grant lines are missing, that is a
*different* failure (the `mysql.db` table was damaged by the same crash) —
follow the companion guide
**"Guide to Fix MySQL Access Denied For cpsc_app"**
(factory `db.*` swap + GRANT block). That exact chain happened on
2026-12-03: fixing proxies revealed `mysql.db` was also damaged, and both
were repaired in the same hour.

---

## 8. Step 5 — start the app and check the ERD

1. Start the project app → `http://127.0.0.1:5000/login` → `admin` / `123`.
2. Open phpMyAdmin → `production_inventory_db` → **Designer** tab.
3. Tables should sit in their saved positions — this fix never touches the
   `phpmyadmin` database, which is where the ERD lives
   (`pma__table_coords` = 25 proved it before you even open the tab).

---

## 9. If it still will not start

1. XAMPP → **Logs → MySQL** (or open
   `C:\xampp\mysql\data\mysql_error.log`).
2. Copy the **last 20 lines** and send them with:

   - the exact `[ERROR]` lines (the first one names the failing table),
   - whether the MySQL row in XAMPP says *Start* or flickers.

Do not try anything destructive in the meantime (no file deletions, no
REPAIR commands, no `innodb_force_recovery` edits). One clean answer beats
five guesses.

**Reading the log:** lines like
`InnoDB: Page … log sequence number … is in the future!` are old noise from
2026-10-31 and can be ignored. The line that matters is the **last**
`[ERROR]` before `Aborting`.

---

## 10. What this fix does NOT touch (why it is safe)

| Thing | Where it really lives | Touched? |
|---|---|---|
| All accounts and passwords | `mysql.user` / `mysql.global_priv` | No |
| Database grants (`cpsc_app`, `pma`) | `mysql.db` | No |
| ERD coordinates / saved pages / designer settings | `phpmyadmin` database (InnoDB tables) | No |
| Your app data | `production_inventory_db` folder + `ibdata1` | No |
| InnoDB engine files | `ibdata1`, `ib_logfile0/1` | No |

Only 3 files inside `mysql\` are replaced, and that table is supposed to be
empty. That is why this is the preferred fix over the TikTok method.

---

## 11. Prevention — this is what actually causes it

1. **Always Stop MySQL from the XAMPP Control Panel** before shutting down,
   sleeping, or hibernating the laptop. This single habit prevents most of
   these crashes.
2. Never end `mysqld.exe` from Task Manager and never `taskkill` it.
3. Never launch `mysqld.exe` by double-clicking or from a plain terminal.
4. Never leave non-database folders inside `C:\xampp\mysql\data\`
   (a leftover `mysql_corrupt_…` folder there was crashing the server during
   boot on 2026-12-03 until it was removed).
5. **Before a demo/defense, run this 10-second health check** in phpMyAdmin:

   ```sql
   CHECK TABLE mysql.db, mysql.user, mysql.global_priv, mysql.tables_priv,
               mysql.columns_priv, mysql.procs_priv, mysql.roles_mapping,
               mysql.proxies_priv;
   ```

   Every row must say **OK**. If any says *Corrupt*, do the matching repair
   from the two guides **before** the demo — never during it.
6. After the demo, stop MySQL cleanly from the panel.

---

## 12. Housekeeping (what is safe to delete later)

| Item | Verdict |
|---|---|
| `data\mysql\old_db_files\` | **Keep** — history of what was replaced (tiny). |
| `C:\xampp\mysql\backup\` | **Never delete / never edit** — this is the factory cure kit. |
| `data\mysqld.dmp` | Safe to delete after things are stable (a crash dump from 2026-12-03). |
| `data\mysql\proxies_priv.MAD-…BAK`, `db.MAD-…BAK` | Harmless; delete only if you want tidiness. |
| `data\mysql_corrupt_20261031\` | Already removed 2026-12-03 — keep it that way. |
| `data-BAK-2026-*` folders (Oct 8 / Oct 30 snapshots) | Already removed 2026-12-03 at your request. |
| `data\my.ini` (49 bytes) | Junk copy; MySQL never reads it. Ignore it. |

---

## 13. Verified results — 2026-12-03

- Before the fix: `CHECK mysql.proxies_priv → Corrupt`; server aborted with
  `Index for table '.\mysql\proxies_priv' is corrupt`; `mysqld.dmp` crash
  dump present.
- After the factory swap: `CHECK mysql.proxies_priv → OK`; server starts and
  stays green.
- Same evening, the crash damage also reached `mysql.db`
  (`Page 0: Got error: 176 … Corrupt`) which produced the *access denied*
  error in the app → repaired with the companion guide (factory `db.*` swap +
  GRANT block).
- Final state, re-probed after your repairs:

  ```
  CHECK mysql.db            -> OK
  CHECK mysql.proxies_priv  -> OK
  mysql.db rows             -> 4 (healthy)
  cpsc_app                  -> 8 privileges on production_inventory_db
  pma                       -> ALL PRIVILEGES on phpmyadmin
  pma__table_coords         -> 25  (ERD intact)
  ```

- App login `admin / 123` works; every user database
  (`production_inventory_db`, `eavs_homestay`, `petclinic`,
  `sa_attendance_db`, `test`) untouched.

---

## Appendix A — Verdict on the TikTok "rename data to old_data" video

The method it describes:

1. Rename `C:\xampp\mysql\data` → `old_data`
2. Create a new `data` and copy the whole `C:\xampp\mysql\backup` folder into it
3. Copy your database folders from `old_data` back in (including `ibdata1`),
   skipping `mysql`, `performance_schema`, `phpmyadmin`

**Does it repair the start?** Almost certainly yes — it replaces the corrupt
system tables with factory ones. That part is real.

**Does it keep the ERD?** **No.** The ERD lives in the `phpmyadmin`
*database*, and the video explicitly tells you to skip it. The fresh copy is
empty, so the Designer opens blank.

**Does it keep the app working?** **Not without extra steps.** A factory
`mysql` schema means: `root` password back to blank (fine), but both
`cpsc_app` and `pma` accounts are gone → the app login fails until you run
`python dev/maintenance/SETUP_APP_DB_USER.py` and re-grant `pma`.

**Is it mechanically clean?** Not as written: old `ibdata1` next to the
factory's fresh `ib_logfile0/1` is a log-sequence mismatch — the same
"log sequence number … in the future" noise this machine already has.

**If it ever becomes the only option**, do it this way instead:

1. Copy `data\phpmyadmin` from `old_data` into the new `data` too (keeps ERD).
2. Copy `ibdata1` **and** `ib_logfile0` **and** `ib_logfile1` together
   (keeps the log consistent with the data).
3. Start MySQL, then re-run `python dev/maintenance/SETUP_APP_DB_USER.py`,
   then the GRANT block from the companion guide (restores `cpsc_app` +
   `pma`).
4. Verify with the same five SQL checks as §7.

For today's failure it was not needed: replacing **3 files** was enough and
kept accounts, ERD, and data untouched.

---

## Appendix B — File map used by this guide

```
C:\xampp\mysql\
├─ bin\my.ini                      ← the real config (never start mysqld without it)
├─ backup\mysql\                   ← FACTORY CURE KIT (pristine copies, Oct 2019)
│    ├─ proxies_priv.frm  (2,837 B)
│    ├─ proxies_priv.MAD  (16,384 B)
│    ├─ proxies_priv.MAI  (24,576 B)
│    ├─ db.frm / db.MAD / db.MAI   ← the companion guide's cure kit
│    └─ global_priv.* , event.* …
└─ data\
     ├─ mysql\                      ← live system tables (the patient)
     │    ├─ proxies_priv.*         ← replaced by this guide
     │    ├─ db.*                   ← replaced by the companion guide
     │    └─ old_db_files\          ← damaged originals go here (keep)
     ├─ production_inventory_db\    ← YOUR APP DATA (never touch in repairs)
     ├─ phpmyadmin\                 ← ERD lives here (never touch in repairs)
     ├─ eavs_homestay\ petclinic\ sa_attendance_db\ test\
     ├─ ibdata1 / ib_logfile0 / ib_logfile1
     └─ mysql_error.log             ← read this when anything fails
```

Tools if you prefer scripts (VS Code terminal, from the project folder):

- `python tools\xampp\start_mysql.py` — starts MySQL with XAMPP's config
- `python tools\xampp\stop_mysql.py` — clean stop
- `python tools\xampp\CHECK_SYSTEM.py` — health report
- `python dev\maintenance\SETUP_APP_DB_USER.py` — recreates `cpsc_app`
  if the account itself is ever lost (rotates its password)
