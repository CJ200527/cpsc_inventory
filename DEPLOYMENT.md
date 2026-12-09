# Deploying CPSC Inventory to the production office PC

This is the deployment runbook. It covers one machine: the office PC becomes
the server, and every other office computer uses the system through a normal
web browser. Nothing is installed on the client PCs.

Read the whole page once before touching the new PC. Steps marked **BEFORE
FIRST START** cannot be done afterwards without stopping MySQL again.

---

## 1. What runs where

```
Office PC (the server)                          Staff PCs
+-----------------------------------+          +-------------------+
|  CPSC Inventory.bat               |          |  CPSC Staff       |
|    -> scripts/start_system.py     |          |  Inventory.exe    |
|       -> Waitress on 0.0.0.0:5000 | <--LAN-- |    -> Edge/Chrome |
|          -> Flask app (App.py)    |          |       http://     |
|       -> MariaDB (XAMPP)          |          |  <server-ip>:5000 |
|       -> hourly backups           |          |       /login      |
+-------------------|---------------+          +-------------------+
                    v
        backups\db\  +  a second drive (USB / D:) \CPSC-Backups\db
```

- **One launcher**: `CPSC Inventory.bat` starts MySQL if needed, takes a
  backup, starts the web server, prints the addresses, opens the browser and
  keeps taking a backup every hour until you close it.
- **Staff PCs run nothing but a browser.** Each one gets a small file,
  `CPSC Staff Inventory.exe`; double-clicking it opens that PC's browser at
  the office login page. It does **not** start or stop anything — the server
  lives on the office PC only (§3 step 14).
- **The database** is MariaDB from XAMPP, running as a Windows service
  (`CPSCMariaDB`) so Windows starts and stops it cleanly by itself.
- **The only dangerous moment** for this system has always been MySQL being
  switched off uncleanly. A service plus clean shutdowns plus hourly backups
  is the fix. See §7 if there is a UPS available.

---

## 2. What you need on hand

- [ ] The project folder (this whole directory), copied from the laptop.
- [ ] The **`CPSC Staff Launcher`** folder that comes in the same zip:
  `CPSC Staff Inventory.exe`, `server-address.txt`, `README.txt`. One copy for
  every staff PC (a USB stick is enough — nothing is installed there).
- [ ] The clean starter database: `Starter Database\CPSC_Database_Clean_Starter.sql`.
  It creates the `production_inventory_db` database, all its tables, and exactly
  two accounts: **Admin / Admin@123456** and **Staff / Staff@123456**. The
  catalog and every record are empty — the system starts like a brand-new
  office. (To carry the laptop's real records later, see §6: restore a dump
  instead.)
- [ ] XAMPP, **the same version the laptop uses** (MariaDB 10.4.x).
- [ ] Python **3.14** for Windows (64-bit) and the five packages. If the PC
  has no internet, download the installers on another PC:
  `flask mysql-connector-python openpyxl Pillow waitress`
  (save them with `python -m pip download -d C:\pkgs flask mysql-connector-python openpyxl Pillow waitress`
  and install with `python -m pip install --no-index --find-links C:\pkgs flask mysql-connector-python openpyxl Pillow waitress`).
- [ ] A second drive or USB flash drive for the backup mirror (drive letter,
  e.g. `D:`), at least 2 GB free.
- [ ] Administrator rights on the PC.
- [ ] A UPS, if the office has one. If not, skip §7 and read its fallback.

---

## 3. Set up the office PC (in this order)

**Step 1 — put the project in a plain folder.**
Extract the project zip, then copy the folder to `C:\CPSC`. Do **not** keep it
in OneDrive, Desktop or Documents: OneDrive syncs while the server writes, and
the sync can lock or rewrite files under the app.

**Step 2 — install Python 3.14.**
During setup tick **"Add python.exe to PATH"**. Open a new Command Prompt and
check: `python --version` must print 3.14.

**Step 3 — install the packages.**
```
python -m pip install flask mysql-connector-python openpyxl Pillow waitress
```
(offline: use the two commands in §2).

**Step 4 — install XAMPP** to `C:\xampp`. Do not start it yet.

**Step 5 — edit `C:\xampp\mysql\bin\my.ini`. BEFORE FIRST START.**
Change exactly these two settings (they are the only ones this project needs):

```ini
[mysqld]
bind-address = 127.0.0.1
innodb_buffer_pool_size = 256M
```

- `bind-address = 127.0.0.1` keeps MySQL reachable only from this PC — the app
  talks to it locally, and no other PC should ever connect to the database
  directly.
- `innodb_buffer_pool_size` 256M is comfortable for office-sized data. If the
  PC has 8 GB of RAM or more, use `512M`. (The laptop shipped with 16M only
  because it was low on memory; that is not the office default.)

**Step 6 — start MySQL once from the XAMPP Control Panel** and confirm it says
Running. Do not use Apache; the project does not need it.

**Step 7 — import the starter database.**
The starter file recreates the database itself, so nothing needs to be created
by hand. Pick whichever is easier for you:

- **phpMyAdmin (one click, no typing):** open `http://localhost/phpmyadmin`
  (Start Apache in the XAMPP Control Panel just for this), click **Import** in
  the top bar, **Choose File** → `Starter Database\CPSC_Database_Clean_Starter.sql`,
  leave every option as it is, click **Import**. A green "Import has been
  successfully finished" is the pass. Then stop Apache again — the project
  does not use it.
- **Command line:**
  ```
  C:\xampp\mysql\bin\mysql.exe -u root -e "SOURCE C:/CPSC/Starter Database/CPSC_Database_Clean_Starter.sql"
  ```

Then verify (either tool works; the command line example):
```
C:\xampp\mysql\bin\mysql.exe -u root -e "SELECT username, Role, Approved_By FROM production_inventory_db.users;"
```
Exactly two rows must appear: `Admin` · `Admin` · `1` and `Staff` · `Staff` · `1`.
The business tables are empty on purpose — this is a fresh office start.

> Credentials note: the system connects as **root with no password**. That is
> intentional for an offline office LAN — it is one less thing to break on a
> fresh PC, and nothing outside this PC can reach MySQL. `instance\db_config.json`
> is not needed and the app does not create one.

**Step 8 — install MySQL as a Windows service.**
Stop MySQL in the XAMPP Control Panel first (Stop button, wait for it to go).
Then, in a **Command Prompt opened as Administrator**, from `C:\CPSC`:

```
python tools\xampp\INSTALL_MYSQL_SERVICE.py install
```

It registers `CPSCMariaDB` with XAMPP's own `my.ini`, sets it to Automatic and
starts it. Verify any time with:

```
python tools\xampp\INSTALL_MYSQL_SERVICE.py          (status)
```

From now on, do **not** start MySQL from the XAMPP Control Panel on this PC —
Windows starts and stops the service. (If you ever want to go back:
`python tools\xampp\INSTALL_MYSQL_SERVICE.py remove`.)

**Step 9 — stop Windows from cutting power unexpectedly.**
- Settings > System > Power > Additional power settings:
  - **Fast Startup: OFF** (Control Panel > Power Options > Choose what the
    power buttons do > untick "Turn on fast startup"). Fast startup "shuts
    down" Windows without a real shutdown, and that is exactly how database
    files get damaged.
  - **Sleep: Never** while plugged in. Screen off is fine.
  - **Lid close: Shut down** (or Do nothing if the PC is a desktop with no lid).
- Never hold the power button. Use Start > Shut down, and double-click the
  **Stop CPSC Production Office Inventory** icon first (§5).

**Step 10 — open the firewall for the web page only.**
Windows Security > Firewall > Advanced settings > Inbound Rules > New Rule >
Port > TCP > **5000** > Allow > tick **Private** only (untick Public) >
name it `CPSC Inventory`.

**Step 11 — give the server PC a fixed address.**
Settings > Network > your adapter > IP assignment > Edit > Manual:
IP `192.168.1.50` (or whatever the router's range is — the last number `.50`),
mask `255.255.255.0`, gateway and DNS = the router's address (often
`192.168.1.1`). Keep this number stable; it is the address staff bookmark.

If editing the PC's IP is awkward, the router can instead **reserve** the same
address for this PC (DHCP reservation) — either way, the office PC's address
must stop changing, or the staff launchers will point at nothing. Whatever
address this PC actually ends up with is the one typed into
`CPSC Staff Launcher\server-address.txt` (step 14).

**Step 12 — put the two one-click icons on the Desktop.**
With the project already at `C:\CPSC`, double-click
**`Create Desktop Shortcut.bat`** once. It places **two** icons on the Desktop:

- **CPSC Production Office Inventory** — the CPSC seal on a navy banner.
  Double-click it to start everything.
- **Stop CPSC Production Office Inventory** — the same seal on a red STOP
  banner. Double-click it to stop the app **and** MySQL cleanly before shutting
  the PC down.

Both shortcuts always point at wherever the project folder actually is, so they
also work if you installed to a different folder.
(If the icons are not on the Desktop yet, that `.bat` was not run — run it once.)

**Step 13 — first run and acceptance test.**
1. Double-click **CPSC Production Office Inventory** on the Desktop. A console
   window opens minimised — that is the server; keep it running (click it on
   the taskbar to see the messages).
2. It prints `This PC: http://127.0.0.1:5000/login` and
   `Other PCs: http://192.168.1.50:5000/login`, then opens the login page.
3. Log in as **`Admin`** / **`Admin@123456`** (username is case-sensitive).
   Open Dashboard, Stock Inventory, Reports — they must all be empty and
   healthy. Log out, log in as **`Staff`** / **`Staff@123456`** and repeat.
4. Open Settings and change both starter passwords now — after that nobody
   else knows them. The password policy needs 12+ characters with upper,
   lower, a number and a symbol.
5. On a second PC, open `http://192.168.1.50:5000/login` and log in.
6. Set up the staff PCs with the small launcher program — see step 14.

> If `instance\secret_key` exists it was copied with the folder — sessions
> survive the move. If it is missing, the app creates one on first start; this
> is harmless, everyone simply logs in once.

**Step 14 — set up each staff PC (no installation).**
The `CPSC Staff Launcher` folder is all a staff PC needs. Nothing is installed
there: no Python, no XAMPP, no black window, nothing to start or stop.

1. Copy the whole `CPSC Staff Launcher` folder to the staff PC — the Desktop,
   or anywhere handy (a folder inside that PC's Documents is fine). USB stick
   is the usual way.
2. Open `server-address.txt` in Notepad. Keep the `#` comment lines; make the
   last line the office PC's address from step 11 — one line, exactly like
   `192.168.1.50:5000` (no `http://`, no `/login`). Save and close.
3. Double-click **`CPSC Staff Inventory.exe`**. The browser opens at the
   office login page. Log in as `Staff`.
4. The first time, Windows may say **"Windows protected your PC"**
   (SmartScreen, because the file is not digitally signed): click
   **More info → Run anyway**. It will not ask again on that PC.
5. Optional: right-click the exe → **Send to → Desktop (create shortcut)**, so
   it sits on the Desktop like any other program. Rename the shortcut
   "CPSC Inventory".

It only works while the office PC's launcher is running (step 13). If the page
does not open, check that first — see §8. When the office PC's address ever
changes, this one line in `server-address.txt` is the only thing to update.

---

## 4. What each file does

The transfer zip holds **two folders**: `CPSC Production Inventory` (the
server — goes on the office PC only) and `CPSC Staff Launcher` (the little
browser opener — goes on every staff PC, see step 14).

| File | Purpose |
|---|---|
| **CPSC Production Office Inventory** (Desktop) | The one-click start icon (seal on a navy banner). Created once by `Create Desktop Shortcut.bat`. |
| **Stop CPSC Production Office Inventory** (Desktop) | The one-click stop icon (seal on a red STOP banner). Stops the app **and** MySQL cleanly before shutting the PC down. Created by the same `.bat`. |
| `Create Desktop Shortcut.bat` | Run once: puts **both** icons on the Desktop (they point at this folder, wherever it is). Removable with `tools\shortcut\CreateDesktopShortcut.ps1 -Remove` (removes both). |
| `CPSC Inventory.bat` | What the start icon runs: start everything. |
| `Stop CPSC Inventory.bat` | What the Stop icon runs: stop the app **and** MySQL cleanly (use before shutting the PC down early). |
| `scripts\start_system.py` | The launcher: MySQL check → backup → Waitress → browser → hourly backups. |
| `scripts\stop_system.py` | Stops the app; `--all` also stops MySQL the clean way. |
| `scripts\backup_db.py` | One dump now, prune old ones, copy to the mirror drive. |
| `scripts\restore_backup.py` | Put a dump back (asks you to type `RESTORE`). |
| `scripts\run_production.py` | The web server itself (Waitress). Used by the launcher. |
| `tools\xampp\INSTALL_MYSQL_SERVICE.py` | Registers MySQL as the `CPSCMariaDB` service. |
| `tools\xampp\start_mysql.py` / `stop_mysql.py` | Clean start / stop of MySQL when it is *not* a service. |
| `tools\xampp\CHECK_SYSTEM.py` | Read-only health check (MySQL reachable, tables present). |
| `static\img\cpsc_app.ico` | The start shortcut icon (the CPSC seal on a navy banner). |
| `static\img\cpsc_stop.ico` | The stop shortcut icon (the CPSC seal on a red STOP banner). |
| `Starter Database\CPSC_Database_Clean_Starter.sql` | The clean database: tables + Admin/Staff accounts, no records. |
| `CPSC Staff Launcher\CPSC Staff Inventory.exe` | On a staff PC: opens the browser at the office login page. Copy the folder, nothing else. |
| `CPSC Staff Launcher\server-address.txt` | The office PC's address the exe opens (one line, e.g. `192.168.1.50:5000`). Edit it whenever that address changes. |
| `CPSC Staff Launcher\README.txt` | One-page how-to for the staff PCs. |

---

## 5. Daily use — the staff card

**Morning:** double-click **CPSC Production Office Inventory** on the Desktop.
Wait for the login page. The black console window (it opens minimised — click
it on the taskbar to watch) is the server; leave it running all day.

**On the staff PCs:** double-click **CPSC Staff Inventory**, log in, work. No
black window, nothing to stop — closing the browser is all it takes. If the
page does not open, the office PC's launcher is not running yet.

**During the day:** nothing special. The app saves a backup every hour and
copies it to the second drive.

**End of day:** double-click **Stop CPSC Production Office Inventory** on the
Desktop. It stops the app server, then stops MySQL the clean way, and finishes
with "It is now safe to shut the computer down." Then Start > Shut down.

**If you only want to stop the web app** (MySQL keeps running): `Ctrl + C` in
the black window, answer nothing, close it.

**If the Stop icon is missing:** close the black window (`Ctrl + C`), then run
**Stop CPSC Inventory.bat** — it does the same thing.

**Never** click the X / End Task on the black window *while saving a record*,
and **never** switch the PC off at the wall while it is running.

---

## 6. Backups and restore

- Backups live in `C:\CPSC\backups\db\` named
  `production_inventory_db_YYYYmmdd_HHMMSS.sql`.
- One is taken at every start and every hour while the launcher is open.
  Hourly dumps are kept for 48 hours; one dump per day is kept for 14 days.
- The same files are mirrored to `<drive>:\CPSC-Backups\db` (the second
  drive) so a disk failure does not take both copies.
- If the mirror drive is not connected, the launcher still works — it just
  prints that no mirror was found.

**Restore a backup** (only when the database is wrong or lost):
1. Close the launcher window (`Ctrl + C`).
2. `python scripts\restore_backup.py` — it lists the dumps, newest first, and
   refuses to run while the app is still answering.
3. Pick a number (or `--latest`), read what it will do, type `RESTORE`.
4. It saves a safety dump of the current data first, then restores.
5. Start again with **CPSC Inventory**.

**Rehearse this once** during acceptance (after hours, with the office PC
otherwise idle): run the restore with the newest backup. The data is identical,
so nothing is lost — you are proving the procedure, not changing data.

---

## 7. UPS (if the office has one — or gets one)

A UPS prevents one thing: the PC losing power mid-write. It does **not**
protect against someone holding the power button, so the service and the clean
shutdown habit above remain the first line of defence.

**Checklist on the actual unit:**
- [ ] The office PC **and its monitor** are plugged into the battery-backed
  sockets of the UPS (usually labelled "Battery Backup"), not the surge-only
  side.
- [ ] The router/switch is plugged in too, if there is spare capacity — staff
  on other PCs should still be able to reach the server briefly.
- [ ] The UPS is rated **at least 650 VA** for one office PC + monitor. A
  workstation with a large monitor: 800–1000 VA.
- [ ] Battery age is under 3–4 years. Old batteries hold power for seconds,
  not minutes. Most units show a "replace battery" light.
- [ ] Do a 10-second test: unplug the UPS from the wall while the PC is on.
  The PC must keep running. Plug back in.

**If the UPS has a USB cable and its vendor software**, set "at 20% battery:
shut down Windows". Windows then stops the database service cleanly and no
data is at risk. **If there is no UPS**, nothing extra is needed: the
service + hourly backups + never switching the PC off at the wall is the
protection.

---

## 8. Troubleshooting

| What you see | What it means | Fix |
|---|---|---|
| `Database connection failed. Is MySQL/XAMPP running?` | MySQL is not answering. | `python tools\xampp\CHECK_SYSTEM.py`. If the service is stopped: `net start CPSCMariaDB`. If it was never installed, run the installer (§3 step 8). |
| `Access denied for user 'root'` (1045) | Something changed the root account. | On a fresh PC this means the import/install step was skipped or MySQL was restored from another machine. Re-run the import as root from the XAMPP shell. |
| `Unknown database` (1049) | The dump was not imported. | Re-do §3 step 7. |
| Launcher says the port is already answering | A copy of the app is already running (another black window). | That window is the server — use it, or close it and start again. Do not start a second one. |
| Other PCs cannot open the page | Firewall or address. | Check the firewall rule (§3 step 10) and that the server IP is the one printed by the launcher. Ping the server PC from the client. |
| Staff PC: `CPSC Staff Inventory` warns **"The server could not be reached"**, then the browser shows an error | The office PC is off, its launcher is not running, the firewall blocks port 5000, or the address in `server-address.txt` is wrong. | Check those four in order (§3 steps 10, 13, 14). It still opens the browser so you can log in once the server answers. |
| Staff PC: **"Windows protected your PC"** when double-clicking the launcher | SmartScreen: the exe is not digitally signed. Harmless on the office LAN. | Click **More info → Run anyway** (§3 step 14). |
| Launcher prints `MySQL did not start` | Service and standalone both down. | Read `C:\xampp\mysql\data\mysql_error.log` (last lines name the real reason). Start via the service; only use the XAMPP panel if the service is not installed. |
| Black window closed by accident | The web server stopped; MySQL keeps running. | Double-click **CPSC Inventory** again. Staff see the page come back. |

---

## 9. Never do these

1. **Never `taskkill` / End Task `mysqld.exe`.** An unclean stop is what has
   corrupted XAMPP's grant tables before. Use the service stop, the XAMPP
   panel's Stop, or `tools\xampp\stop_mysql.py`.
2. **Never start `mysqld.exe` by double-clicking it.** It ignores XAMPP's
   `my.ini` and writes its data files with different settings. Use the service
   or `tools\xampp\start_mysql.py`.
3. **Never run two MySQL servers on `C:\xampp\mysql\data`.** If the service is
   installed, the panel's Start button must not be used.
4. **Never run `REPAIR TABLE mysql.proxies_priv` on a running server** — it has
   crashed the server outright.
5. **Never edit `my.ini` while MySQL is running**, and never change the data
   directory after setup.
6. **Never delete `backups\db\`.** Those files are the recovery plan.
7. **Never keep the project inside OneDrive / Desktop / Documents.**
8. **Never hold the power button or switch the PC off at the wall** while the
   system is running.

---

## 10. If something is truly wrong

1. Do **not** touch MySQL. Take the black window's text (or a photo of it).
2. Run `python tools\xampp\CHECK_SYSTEM.py` — it is read-only and prints what
   it finds.
3. Copy the newest dump from `backups\db\` (and from the mirror drive) to a USB
   stick before trying anything else. That copy is your safety net.
4. Only then follow §6 (restore) or §8 (troubleshooting).
