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
|    -> pythonw scripts/launcher.py |          |  Inventory.exe    |
|       -> app window (CPSC UI)     |          |    -> app window  |
|       -> Waitress 0.0.0.0:5027    | <--LAN-- |       -> Edge/    |
|          -> Flask app (App.py)    |          |       Chrome      |
|       -> MariaDB (XAMPP)          |          |  http://          |
|       -> hourly backups           |          |  <server-ip>:5027 |
+-------------------|---------------+          |       /login      |
                    v                          +-------------------+
        backups\db\  +  a second drive (USB / D:) \CPSC-Backups\db
```

- **One launcher, one window**: `CPSC Inventory.bat` starts MySQL if needed,
  takes a backup, starts the web server and opens a small **CPSC window**
  (no black console, no command window at all — the Desktop icon runs
  `pythonw`, which cannot show one). Before the window appears, a short
  (~3 second) animated splash covers the startup checks: the CPSC seal rises
  with a chime, then the system name fades in — blue for the admin launcher,
  green for the staff PC launcher. The splash follows the theme: dark by
  default, a light variant when you switch the window to light. The window
  shows this PC's address, the LAN address staff PCs use, a **DARK/LIGHT
  toggle** and a **Stop & Exit** button. Clicking the Admin PC card opens the
  inventory in the browser, carrying the chosen theme with it.
- **Stop & Exit** in that window stops the web server cleanly. It also states
  in the confirmation exactly what happens to MySQL: if the launcher started
  MySQL it stops it too; if MySQL was already running (for example from the
  XAMPP Control Panel) it stays on, so other systems keep working.
- **Staff PCs run nothing but a browser.** Each one gets the staff launcher
  folder from the kit: `CPSC Staff Inventory.exe`, `server-address.txt` and
  `README.txt`. Double-clicking the exe opens a small window built exactly
  like the admin one (same size, spacing, buttons and divider): a live
  "Server is reachable / not reachable" status, a **LOGIN PAGE** card (click
  it to open the login page in the browser) and a **SERVER ADDRESS FILE**
  card (opens `server-address.txt` in Notepad), a **DARK/LIGHT** toggle and a
  red **Close & Exit** button. It does **not** start or stop anything — the
  server lives on the office PC only (§3 step 14).
- **The database** is MariaDB from XAMPP, running as a Windows service
  (`CPSCMariaDB`) so Windows starts and stops it cleanly by itself.
- **The only dangerous moment** for this system has always been MySQL being
  switched off uncleanly. A service plus clean shutdowns plus hourly backups
  is the fix. See §7 if there is a UPS available.

---

## 2. What you need on hand

The kit is three numbered folders:

- **`1. System Set-up`** — the Python installer and the XAMPP installer used
  in steps 2 and 4 (copy them to the office PC if that PC has no internet),
  plus a copy of `Setup CPSC Inventory.bat` so the package install can be run
  straight from this folder.
- **`2. System Folder (Production Inventory System)`** — the app itself. This
  whole folder goes on the office PC as `C:\CPSC`.
- **`3. Staff Application for Another PC (through IP Address)`** — the staff
  launcher. One copy for every staff PC (a USB stick is enough — nothing is
  installed there).

Inside the system folder:

- The project itself, with **`DEPLOYMENT.md`** (this guide) next to
  `App.py`. For quick access, **`CPSC_Database_Clean_Starter.sql`** and
  **`Create Desktop Shortcut.bat`** sit beside `App.py` too; the same
  starter SQL also lives in `Starter Database\`.
- The clean starter database creates the `production_inventory_db` database,
  all its tables, and exactly two accounts: **Admin / Admin@123456** and
  **Staff / Staff@123456**. The catalog and every record are empty — the
  system starts like a brand-new office. (To carry the laptop's real records
  later, see §6: restore a dump instead.)

You also need:

- [ ] XAMPP, **the same version the laptop uses** (MariaDB 10.4.x).
- [ ] Python **3.14** for Windows (64-bit) and the five packages. If the PC
  has no internet, download the packages on another PC:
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
Copy the whole `2. System Folder (Production Inventory System)` folder to
`C:\CPSC`. Do **not** keep it in OneDrive, Desktop or Documents: OneDrive
syncs while the server writes, and the sync can lock or rewrite files under
the app.

**Step 2 — install Python 3.14** (`1. System Set-up\python-3.14.0-amd64.exe`).
During setup tick **"Add python.exe to PATH"**. Open a new Command Prompt and
check: `python --version` must print 3.14.

**Step 3 — install the packages.**
Double-click **`Setup CPSC Inventory.bat`** once — it ships in folder 1
(`1. System Set-up`) and in `C:\CPSC\Guides and Launchers`. It installs
flask, mysql-connector-python, openpyxl, Pillow and waitress (this one step
needs internet). The command-line equivalent:
```
python -m pip install flask mysql-connector-python openpyxl Pillow waitress
```
(offline: use the two commands in §2).

**Step 4 — install XAMPP** (`1. System Set-up\xampp-windows-x64-...-installer.exe`)
to `C:\xampp`. Do not start it yet.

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
  the top bar, **Choose File** → `C:\CPSC\Starter Database\CPSC_Database_Clean_Starter.sql`,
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
- Never hold the power button. Use Start > Shut down, and use the
  **Stop & Exit** button in the app window first (§5).

**Step 10 — open the firewall for the web page only.**
Windows Security > Firewall > Advanced settings > Inbound Rules > New Rule >
Port > TCP > **5027** > Allow > tick **Private** only (untick Public) >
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
`server-address.txt` (step 14). To see the address this PC really has,
double-click **`Guides and Launchers\Create Desktop Shortcut.bat`** — the app
window also shows the LAN address once it is running (step 13).

**Step 12 — put the one-click start icon on the Desktop.**
With the project already at `C:\CPSC`, double-click
**`Guides and Launchers\Create Desktop Shortcut.bat`** once. It places **one**
icon on the Desktop:

- **CPSC Production Office Inventory System (Admin)** — the CPSC seal on a
  navy-blue tile.
  Double-click it to start everything. The shortcut runs the launcher
  directly with `pythonw`, so no command window can ever appear, not even
  for a moment. (If an old separate "Stop" icon or an icon with the older
  shorter name from an earlier build exists, this same `.bat` removes it —
  stopping now lives inside the app window.)

The shortcut always points at wherever the project folder actually is, so it
also works if you installed to a different folder.
(If the icon is not on the Desktop yet — or was deleted — run that `.bat`
again; it simply recreates it.)

The same run also lists **CPSC Production Office Inventory System (Admin)**
in **Control Panel → Programs and Features** (and Settings → Apps). That entry
has a working **Uninstall** button, and it is deliberately harmless: it
removes only the Desktop icon and the listing — the app folder, the database
and your data stay exactly where they are. Re-running the `.bat` restores
both the icon and the listing any time. The staff launcher has its own
matching entry — **(Staff)** — created the same way on each staff PC
(step 14).

**Step 13 — first run and acceptance test.**
1. Double-click **CPSC Production Office Inventory System (Admin)** on the Desktop. The
   splash plays (seal + chime + system name), then the **CPSC app window**
   appears (no black console, nothing flashing in the taskbar). It shows:
   - a status line with a green dot when the server is ready,
   - a **DARK / LIGHT** toggle at the top-right (dark is the default and
     matches the splash),
   - a card with **This PC** (`127.0.0.1:5027`) marked **Open Inventory**,
   - a card with the **LAN address** staff PCs use, for example
     `http://192.168.1.50:5027/login`,
   - a **Stop & Exit** button in the middle of the window.
2. Set the toggle to the look you want. The launcher remembers it on this
   PC, the splash uses the same mode on the next start, and the browser
   opens the web system in that same mode. (Any user can still flip the
   theme inside the web system's Settings.)
3. Click the **This PC** card (or its **Open Inventory** badge) to open the
   login page in the browser.
4. Log in as **`Admin`** / **`Admin@123456`** (username is case-sensitive).
   Open Dashboard, Stock Inventory, Reports — they must all be empty and
   healthy. Log out, log in as **`Staff`** / **`Staff@123456`** and repeat.
5. Open Settings and change both starter passwords now — after that nobody
   else knows them. The password policy needs 12+ characters with upper,
   lower, a number and a symbol.
6. On a second PC, open `http://192.168.1.50:5027/login` and log in.
7. Set up the staff PCs with the staff launcher folder — see step 14.

> If `instance\secret_key` exists it was copied with the folder — sessions
> survive the move. If it is missing, the app creates one on first start; this
> is harmless, everyone simply logs in once.

**Step 14 — set up each staff PC (no installation).**
The staff launcher folder (`3. Staff Application for Another PC (through IP
Address)`) is all a staff PC needs. Nothing is installed there: no Python, no
XAMPP, no server, nothing to start or stop.

1. Copy the whole `3. Staff Application...` folder to the staff PC — the
   Desktop, or anywhere handy (a folder inside that PC's Documents is fine).
   USB stick is the usual way.
2. Open `server-address.txt` in Notepad. Keep the `#` comment lines; make the
   last line the office PC's address from step 11 — one line, exactly like
   `192.168.1.50:5027` (no `http://`, no `/login`). Save and close.
3. Double-click **`Create Staff Shortcut.bat`** once. It puts
   **CPSC Production Office Inventory System (Staff)** on that PC's
   Desktop — the green CPSC seal icon, no `.exe` in the name, pointing at
   the launcher in this folder. Double-click that shortcut from then on.
   (Deleted it? Run the `.bat` again; nothing is installed.)
   The same run also lists it in **Control Panel → Programs and Features**
   as **(Staff)**; that Uninstall button only removes the shortcut and the
   listing, never the folder.
4. Double-click the new **CPSC Production Office Inventory System (Staff)**
   shortcut. The green
   splash plays, then
   a window opens with exactly the admin layout and spacing (same size,
   same cards, same divider, same button lengths): green/red dot with
   **ONLINE**/**OFFLINE**, a **DARK / LIGHT** toggle (dark by default), the
   **LOGIN PAGE** card and the **SERVER ADDRESS FILE** card. When the status
   is green, click the **LOGIN PAGE** card (or its **Open Inventory >** pill)
   — the browser opens at the office login page in the same theme. Log in
   as `Staff`.
   - The status turns red ("Server not reachable - check the Admin PC.") when
     the office PC is off or its app window is not running. The card still
     opens the browser so you can retry.
   - The **SERVER ADDRESS FILE** card (or its **Edit >** pill) opens
     `server-address.txt` in Notepad, so the address can be fixed without
     hunting for the file.
   - **Close & Exit** (red, like the admin Stop & Exit) closes the window;
     nothing else on this PC is affected.
5. The first time, Windows may say **"Windows protected your PC"**
   (SmartScreen, because the file is not digitally signed): click
   **More info → Run anyway**. It will not ask again on that PC.

It only works while the office PC's launcher window is open (step 13). If the
page does not open, check that first — see §8. When the office PC's address
ever changes, this one line in `server-address.txt` is the only thing to
update.

---

## 4. What each file does

The kit holds **three numbered folders**: `1. System Set-up` (installers and
`Setup CPSC Inventory.bat`), `2. System Folder (Production Inventory System)`
(the server — goes on the office PC only) and
`3. Staff Application for Another PC (through IP Address)`
(the small browser opener — goes on every staff PC, see step 14).

| File | Purpose |
|---|---|
| **CPSC Production Office Inventory System (Admin)** (Desktop) | The one-click start icon (CPSC seal on a navy-blue tile — the same tile the running window shows in the taskbar). Created once by `Create Desktop Shortcut.bat`. |
| `Guides and Launchers\Create Desktop Shortcut.bat` | Run once (re-runnable): puts the start icon on the Desktop and lists the app in Control Panel → Programs and Features (points at this folder, wherever it is). Also removes an old leftover "Stop" icon. The listing's Uninstall button only removes the icon and the listing; `tools\shortcut\CreateDesktopShortcut.ps1 -Remove` does the same from a terminal. |
| `Guides and Launchers\Setup CPSC Inventory.bat` | Run once on a new PC: installs the five Python packages (needs internet once). |
| `Setup CPSC Inventory.bat` (kit folder 1) | The same file, kept with the installers so the package step can be run before the system folder is copied. |
| `Create Desktop Shortcut.bat` (beside `App.py`) | The same file as the copy in `Guides and Launchers`, for quick access from the system folder root. |
| `CPSC_Database_Clean_Starter.sql` (beside `App.py`) | The same starter database as `Starter Database\`, for a quick phpMyAdmin import. |
| `Guides and Launchers\CPSC Inventory.bat` | The start script (the Desktop icon now runs `scripts\launcher.py` with `pythonw` directly, so no console can flash; this `.bat` stays as the fallback). Works double-clicked from the root or the `Guides and Launchers` folder. |
| `Guides and Launchers\Stop CPSC Inventory.bat` | Fallback: stops the app and MySQL cleanly if the app window is gone. |
| `scripts\launcher.py` | The app window: animated splash (dark/light) -> MySQL check -> backup -> Waitress on 5027 -> browser in the chosen theme -> hourly backups -> **Stop & Exit**. |
| `scripts\stop_system.py` | Stops the app; `--all` also stops MySQL the clean way. Used by the Stop `.bat`. |
| `scripts\backup_db.py` | One dump now, prune old ones, copy to the mirror drive. |
| `scripts\restore_backup.py` | Put a dump back (asks you to type `RESTORE`). |
| `scripts\run_production.py` | The web server itself (Waitress). Used by the launcher. |
| `tools\xampp\INSTALL_MYSQL_SERVICE.py` | Registers MySQL as the `CPSCMariaDB` service. |
| `tools\xampp\start_mysql.py` / `stop_mysql.py` | Clean start / stop of MySQL when it is *not* a service. |
| `tools\xampp\CHECK_SYSTEM.py` | Read-only health check (MySQL reachable, tables present). |
| `static\img\cpsc_app.ico` / `cpsc_app_256.png` | The admin icon: the CPSC seal with its white canvas cut away (transparent, edge-cleaned) and lifted by a shadow + lit top edge, on a navy-blue rounded tile. Used by the Desktop shortcut AND by the running window's taskbar button, so they always match. The staff launcher carries the same seal treatment on a green tile, so the two are easy to tell apart. Rebuilt by `tools\icons\build_app_icons.py`. |
| `Starter Database\CPSC_Database_Clean_Starter.sql` | The clean database: tables + Admin/Staff accounts, no records (a copy sits beside `App.py`). |
| `DEPLOYMENT.md` | This runbook (next to `App.py`). |
| `3. Staff...\CPSC Staff Inventory.exe` | On a staff PC: the launcher window (green splash, admin-identical layout, status + **LOGIN PAGE** card + **SERVER ADDRESS FILE** card + **DARK/LIGHT** toggle + red **Close & Exit**). Carries the green seal tile as its own icon. Copy the folder, nothing else. |
| `3. Staff...\Create Staff Shortcut.bat` | Run once on each staff PC: puts **CPSC Production Office Inventory System (Staff)** (no `.exe` in the name, green seal icon) on that PC's Desktop, and lists it in Control Panel → Programs and Features with a harmless Uninstall. Re-runnable; `CreateStaffShortcut.ps1` does the work. |
| `3. Staff...\server-address.txt` | The office PC's address the launcher opens (one line, e.g. `192.168.1.50:5027`). Edit it whenever that address changes — the window can open it for you. |
| `3. Staff...\README.txt` | One-page how-to for the staff PCs. |
| `3. Staff...\source\CPSC Staff Inventory.cs` | The launcher's C# source plus `staff_app.ico`, `staff_app_256.png`, `splash_logo.png` and `splash_chime.wav` (for rebuilding; not needed on staff PCs). |

---

## 5. Daily use — the staff card

**Morning:** double-click **CPSC Production Office Inventory System (Admin)**
on the Desktop.
After a few seconds the **app window** opens with a green status line and two
address cards; the browser opens the login page. Leave the window open all
day — it is the server.

**On the staff PCs:** double-click **CPSC Production Office Inventory System
(Staff)**, check the status
turns green, click the **LOGIN PAGE** card, log in, work. **Close & Exit** (or
just closing the browser) is all it takes — nothing on that PC needs stopping.
If the status is red, the office PC's window is not open yet.

**During the day:** nothing special. The app saves a backup every hour and
copies it to the second drive.

**End of day:** open the app window and click **Stop & Exit**. The
confirmation tells you exactly what will happen to MySQL:
- *"MySQL was started by this launcher, so it will stop too..."* — click Yes;
  the server and MySQL both stop cleanly.
- *"MySQL was already running before this launcher, so it stays on..."* — the
  server stops and MySQL keeps running for any other system on this PC.
Then Start > Shut down.

**If you only want to stop the web app** (MySQL keeps running): use
**Stop & Exit** while MySQL was started outside the launcher, or run
**`Guides and Launchers\Stop CPSC Inventory.bat`** — it stops the app and
MySQL the clean way.

**Never** switch the PC off at the wall while it is running, and never kill
`mysqld.exe` (§9).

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
1. Click **Stop & Exit** in the app window (or close it).
2. `python scripts\restore_backup.py` — it lists the dumps, newest first, and
   refuses to run while the app is still answering.
3. Pick a number (or `--latest`), read what it will do, type `RESTORE`.
4. It saves a safety dump of the current data first, then restores.
5. Start again with **CPSC Production Office Inventory System (Admin)**.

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
| The app window says the port is already answering | A copy of the app is already running (another app window). | That window is the server — use it, or Stop & Exit it and start again. Do not start a second one. |
| The app window never appears | Python or a package is missing. | Run `Guides and Launchers\Setup CPSC Inventory.bat`, then try again. |
| Other PCs cannot open the page | Firewall or address. | Check the firewall rule (§3 step 10) and that the server IP is the one shown on the LAN card. Ping the server PC from the client. |
| Staff window: red dot + **OFFLINE**, **"Server not reachable - check the Admin PC."** | The office PC is off, its app window is not running, the firewall blocks port 5027, or the address in `server-address.txt` is wrong. | Check those four in order (§3 steps 10, 13, 14). The **LOGIN PAGE** card still opens the browser so you can retry once the server answers; the **SERVER ADDRESS FILE** card fixes the address. |
| Staff PC: **"Windows protected your PC"** when double-clicking the launcher | SmartScreen: the exe is not digitally signed. Harmless on the office LAN. | Click **More info → Run anyway** (§3 step 14). |
| Launcher window prints `MySQL did not start` | Service and standalone both down. | Read `C:\xampp\mysql\data\mysql_error.log` (last lines name the real reason). Start via the service; only use the XAMPP panel if the service is not installed. |
| App window closed by accident | The web server stopped; MySQL keeps running. | Double-click **CPSC Production Office Inventory System (Admin)** again. Staff see the page come back. |
| The Stop & Exit dialog says MySQL "will stop too" and another system on this PC uses MySQL | The launcher started MySQL, so it owns it. | If another system needs MySQL, start MySQL yourself (XAMPP Control Panel / its own service) **before** starting CPSC Inventory; the dialog will then say MySQL "stays on". |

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

1. Do **not** touch MySQL. Take a photo of the app window (or of any error
   message).
2. Run `python tools\xampp\CHECK_SYSTEM.py` — it is read-only and prints what
   it finds.
3. Copy the newest dump from `backups\db\` (and from the mirror drive) to a USB
   stick before trying anything else. That copy is your safety net.
4. Only then follow §6 (restore) or §8 (troubleshooting).
