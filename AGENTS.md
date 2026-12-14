# AGENTS.md — Session-Proof Operating Guide (CPSC Inventory, Prototype 2)

> Read this file first in every fresh session. It encodes every rule, default,
> and hard-won lesson so context is never lost. Plan mode = read-only
> (no edits, no shell writes); build mode = edits allowed with verification.

---

## How to read this file

**What this file is:** the engineering rulebook. It records *why* things are
the way they are, so a rule is never "simplified away" by accident. It is not a
tutorial — for that, read `README.md` (how to run and use the system) and
`CODE_GUIDE.md` (which file does what) first.

**The structure, top to bottom:**

| Part | What it holds | When you need it |
|---|---|---|
| **START HERE blocks** (below) | A dated engineering log, **newest first**. Each block describes one shipped round: what the owner asked, what changed, what was verified. | Skim the top 1–2 blocks to learn the current state |
| **§1 Environment** | Paths, commands, MySQL/XAMPP remedies, logins | You cannot start the app or the database |
| **§2 Critical Rules** | The laws that must never be broken | Before any edit |
| **§3 Architecture** | How each module works (PR → DR → IAR, stock math, reports, settings, accounts) | You are changing behaviour, not just looks |
| **§4 Frozen UI Defaults** | Header, buttons, modals, nav, tables, charts, motion, dark mode | You are changing a page, modal or print sheet |
| **§5 Verification Protocol** | Which tests and verifier scripts guard what | Before you say "done" |
| **§6 Key References** | Routes, data-layer files, scripts, palette | You need to find where something lives |

**Three habits that save hours:**

1. The START HERE blocks are **history**. An old block may describe a design
   that was later replaced (for example, the PR-era dashboard was replaced by
   the stock-first dashboard on 2026-11-14). The newest block wins.
2. Anything marked ⚠ is a **known trap** — it was learned by breaking
   something. Do not "clean it up".
3. Database rescue tools now live in **`tools/xampp/`** (start/stop MySQL,
   health check, 1044 repair). The app launchers stay in `scripts/`
   (`start_local.py`, `stop_local.py`, `run_production.py`).

---

> **START HERE (2026-12-14, EVENING - THE AUTOMATIC STAFF LAUNCHER, THE SMOOTH
> ADMIN SPLASH, THE CLEAN TREE, AND THE FIRST COMMIT OF THE SQLITE ROUND).**
> Owner deployed to the school laptop with the admin Setup.exe (success), but
> never ran the staff launcher - staff still copy the address from the admin
> window. He asked to finish the staff launcher with NO address prompt during
> installation ("make it automatic, no issue in detecting the admin ip
> address"), to fix the admin splash stuttering against the smooth staff
> splash, to clean the tree, refresh the USB, commit and push, then uninstall
> and reinstall both apps on this PC.
> - **Staff launcher v4.1 = automatic discovery.** The source now lives in
>   the repo at `staff_launcher/CPSC Staff Inventory.cs` (+ splash assets) and
>   is built by `staff_launcher/build_staff_launcher.bat` with the in-box
>   csc (`/win32icon:staff_app.ico /resource:splash_logo.png
>   /resource:splash_chime.wav`) into `installer\staff\dist\` (git-ignored).
>   `Program.ResolveAddress` order: hand-written `server-address.txt` >
>   `server-detected.txt` (auto-cache) > built-in default only while the
>   search runs. New `Discovery` class: re-checks the cached address first,
>   then sweeps port 5027 across every up IPv4 /24 (own IP first, 64-way
>   `Parallel.ForEach`, 250 ms connects) and accepts a host only when
>   `GET /login` contains "CPSC" (`req.Proxy = null` - school Wi-Fi sets a
>   proxy; `AllowAutoRedirect = false`). Result written to
>   `server-detected.txt` (comment lines + address); a stale cache is
>   re-scanned. Started once from `Main` (runs during the 3.2 s splash) and
>   every 5 s from `RefreshStatus` while unresolved, throttled to one sweep
>   per 15 s. New UI state "Finding the Admin PC on this network ..." with an
>   amber SEARCHING chip; the SERVER ADDRESS FILE card now CREATES
>   server-address.txt (template + current address) before opening Notepad,
>   so pinning by hand is possible when the Wi-Fi isolates clients. CLI:
>   `probe host:port` (exit 0/1), `url` (runs discovery synchronously, writes
>   resolved-url.txt - used for testing). Verified: wrong-marker server
>   rejected (no detection), right-marker found at 192.168.1.8:5027, cache
>   re-scan when the server disappears; probe exit codes 0/1 correct.
> - **Staff setup 1.1 = zero questions.** `cpsc_staff_setup.iss` has no
>   wizard page and no `[Code]` at all; Next -> Install -> Finish, 2,649,467 B,
>   md5 `03ea5e93103549088fac18438630a41e`.
> - **Admin splash smoothness.** `scripts/launcher.py` `_Splash` was
>   re-rendering everything per frame (measured 29-59 ms/frame at 20 ms
>   scheduling = 17-28 fps, the reported lag). Now: medallion reveal sizes
>   pre-resampled at prep (`med_cache`/`_med_for`), text layers cropped to
>   bbox with quantised alpha cache (`_crop_layer`/`_paste_alpha`), halo baked
>   into `bg_haloed` once plus 8 pre-masked `halo_steps` for the reveal, sheen
>   band prebuilt and only moved (`self.sheen`), final 2:1 downscale with
>   `Image.BOX` instead of LANCZOS, and an absolute 16 ms schedule
>   (`_frame_no * 16`) so timer drift never accumulates. Measured 12-17
>   ms/frame (59-77 fps headroom); pixel diff vs the old render is 0.00-0.12
>   mean except the reveal (0.009% pixels) - visually identical. Keep
>   `Image.BOX`; it is the 2:1 area average, LANCZOS costs 2.5x more.
> - **Admin Setup.exe rebuilt** with that launcher: 22,108,406 B, md5
>   `0bdacdce691d0c0663600d011c764003` (bundle 833 files, 53,955,615 B).
> - **Tree cleanup:** deleted `installer/build/` (61 MB), `installer/dl/`
>   (26 MB, re-downloads), `vibe_images/`, `.vscode/`,
>   `instance/sqlite_test/`, `instance/db_config.json.disabled-2026-12-09`,
>   all `logs/*` and every `__pycache__`. KEPT deliberately: `backups/db/`
>   (real-data dumps), the root backup zip (real data, never commit), and
>   `instance/` runtime files (the launcher recreates them; git-ignored).
> - **USB D: refreshed** (`D:\CPSC Production Office Inventory System`, four
>   items, hash-matched): Setup.exe `0bdacdce...`, Staff Setup
>   `03ea5e93...`, `CPSC Inventory Fresh (Project).zip` (170 files,
>   2,237,443 B, md5 `da0244444bf97627b46a5687d87a558b`), and the rewritten
>   `Default Login (Admin and Staff).txt` (1,295 B, md5 `a6d7117d...`) which
>   now says the staff setup asks nothing and documents the SERVER ADDRESS
>   FILE fallback. The classmate folder "ANGELO A - ..." on D: is not ours.
> - ⚠ **A stale pythonw can outlive an uninstall.** A leftover launcher from
>   the old Program Files install held 5027 during this round (the uninstall
>   had removed the files while the process kept running). Check
>   `netstat :5027` before installs/sweep tests and stop the old pythonw.
> - **Installed and verified on this PC** (fresh, after uninstalling the old
>   build): admin uninstall (elevated, silent) removed `{app}`, the HKLM
>   entry, the firewall rule and both shortcuts while keeping
>   `C:\ProgramData\CPSC Production Office Inventory System\data\cpsc.db`;
>   the leftover staff exe was held by a running launcher (PID 15904) - stop
>   it before uninstalling. Both new Setup.exe files installed silently from
>   /tmp copies (hash-matched to the USB files), deploy.ini ASCII pointing
>   at ProgramData, `/login` 200 on :5027, Admin and Staff logins 302 to
>   their dashboards, seed exactly 1001 Admin / 1002 Staff, and the installed
>   staff `CPSC Staff Inventory.exe url` found the live server by itself
>   (`http://192.168.1.8:5027/login`, `server-detected.txt` written). Both
>   apps left installed, admin launcher left serving. Status: committed and
>   pushed this round (see `git log`).

---

> **START HERE (2026-12-14 - THE SELF-CONTAINED SETUP.EXE: BUNDLED PYTHON,
> SQLITE ENGINE, CLEAN TWO-ACCOUNT SEED, AND THE EXACT CONTROL PANEL NAME).**
> Owner's campus laptop failed twice (too many installed systems, outdated
> browsers, XAMPP/MySQL conflicts; even a manual Python + pip install failed).
> He asked for a normal installation wizard he can hand to the teammate: run
> `Setup.exe` -> Next -> Install -> Finish, and the app appears on the Desktop,
> Start Menu and Control Panel. No C: folder copying, **no XAMPP, no MySQL, no
> Python on the target PC, no commands**. The MySQL/XAMPP office kit stays
> untouched and is still the official project-folder deliverable; the Setup.exe
> is the second deliverable. Nothing committed or pushed.
> - **New deliverables (all under `installer/`, all git-ignored output):**
>   - `installer/build_bundle.py` — re-runnable builder. Downloads
>     python-3.14.7-embed-amd64.zip once into `installer/dl/`, unpacks to
>     `installer/build/CPSC Inventory/python`, rewrites `python314._pth`
>     (enables `import site`, adds `Lib\site-packages` + `Lib`), pip-installs
>     host-pinned flask / waitress / pillow / openpyxl with `--target`,
>     transplants tkinter from `C:\Python314` (Tcl/Tk **9.0**: `_tkinter.pyd`,
>     `tcl90.dll`, `tcl9tk90.dll`, `zlib1.dll`, `tcl\` dirs, `Lib\tkinter`),
>     copies App.py / core / CRUD_Operations / Templates / static / scripts
>     (skips `__pycache__ *.pyc *.log instance logs backups installer dev`),
>     copies `tools/sqlite/schema_sqlite.sql` into `app\tools\sqlite\`, the
>     clean seed to `seed\cpsc.db`, writes a placeholder `app\deploy.ini`
>     (`[deploy] engine = sqlite`), then verifies the bundled interpreter
>     imports everything (final bundle: 833 files, ~54 MB).
>   - `installer/cpsc_inventory.iss` — Inno Setup 7 script. `AppId
>     {2F5ED38E-7C9B-4B6E-9E54-3AD2BC0F71A6}`, `PrivilegesRequired=admin`
>     (`PrivilegesRequiredOverridesAllowed=commandline` for per-user),
>     `DefaultDirName={autopf}\CPSC Inventory`, Desktop + Start Menu shortcuts
>     -> `{app}\python\pythonw.exe "{app}\app\scripts\launcher.py"` with
>     `cpsc_app.ico`, `[Dirs] users-modify` on `app\instance`, `app\logs`,
>     `app\backups`, and the DB folder. Build:
>     `"C:\Program Files\Inno Setup 7\ISCC.exe" installer\cpsc_inventory.iss`
>     -> `installer/Output/CPSC Inventory Setup.exe`.
>   - `tools/sqlite/selftest_sqlite.py` — end-to-end verifier on a throwaway
>     copy of the seed (`instance/sqlite_test/`, `DB_ENGINE=sqlite`): both logins,
>     sweep of all parameterless GET routes (shared + admin + staff) failing on
>     5xx or `[...]` SQL-error lines, lowercase-username rejection, full pipeline
>     (PR -> approval -> DR -> IAR -> stock-in -> withdrawal -> stock-out ->
>     return write-off), stock maths 10->6 and 2->1, exact stock_movements
>     ledger, reports/audit/settings, final row counts. Final run: ALL CHECKS
>     PASSED. Never touches the live MySQL DB.
> - **Control Panel name (owner's exact instruction):** DisplayName
>   **`VALDEHUEZA, CJ - CPSC Production Office Inventory System`**, Publisher
>   `VALDEHUEZA, CJ`, in HKLM (machine-wide, shown to all users). AppName stays
>   `CPSC Production Office Inventory System` for the shortcut and install dir.
> - **Database:** SQLite at `C:\ProgramData\CPSC Inventory\data\cpsc.db`
>   (admin mode) or `%LOCALAPPDATA%\CPSC Inventory\data\cpsc.db` (per-user).
>   Seeded `onlyifdoesntexist uninsneveruninstall` -> reinstalls and uninstalls
>   never overwrite or delete it. Seed = exactly two accounts:
>   **Admin | Admin@123456**, **Staff | Staff@123456**. The live disk DB is
>   built once by the app from the embedded schema; the installer ships the
>   seed `cpsc.db` from `tools/sqlite/`.
> - **`deploy.ini` gotchas:** the `.iss` writes it in `[Code]` via
>   `TStringList.SaveToFile`, which is **ANSI** — never put non-ASCII
>   characters in those lines (an em-dash once broke it). `launcher.py` reads
>   it as bytes with UTF-8 -> latin-1 fallback and a BOM strip, because a
>   strict-UTF-8 failure used to silently fall back to MySQL
>   ("database probe failed: Cannot reach MySQL").
> - **Firewall (LAN server role):** `netsh advfirewall` rule
>   `CPSC Inventory 5027` inbound TCP 5027, added on install (delete-then-add
>   so reinstalls never stack duplicates) and deleted on uninstall. Staff PCs
>   open `http://<server-ip>:5027` over Wi-Fi; Waitress still serves
>   `0.0.0.0:5027`, browser -> Waitress -> Flask -> `cpsc.db`.
> - **Uninstall:** removes `{app}` via `[UninstallDelete] filesandordirs`
>   (the runtime `instance/ logs/ backups/ __pycache__` are not in the install
>   log), the shortcuts, the Control Panel entry and the firewall rule. The
>   DB outside `{app}` is never touched.
> - **SQLite translator additions this round:** `core/db_sqlite.py` gained
>   quote-aware `#`-comment stripping (crud_reports' comparative SQL embeds a
>   `# CHANGE HERE:` comment; SQLite has no `#` comments and died on
>   `unrecognized token: "#"`).
> - ⚠ **Inno traps:** `{autodata}` is not a real constant - branch on
>   `IsAdminInstallMode` with `{commonappdata}` / `{localappdata}`. Pascal Script
>   has no `IfThen` - use separate `FirewallAdd()` / `FirewallDelete()`
>   procedures.
> - ⚠ **OneDrive quirk on this dev PC:** running `CPSC Inventory Setup.exe`
>   straight from the OneDrive path exits 2 with no log; an identical copy
>   (same md5) in `/tmp` installs fine. Test installs from a copy, not the
>   OneDrive path.
> - **Verified 2026-12-14 (installer `7cb9508a…`, 22,107,947 B):** clean install
>   exit 0 -> files under `C:\Program Files\CPSC Inventory`, Public Desktop +
>   Start Menu shortcuts, HKLM DisplayName exact, firewall rule live, deploy.ini
>   ASCII, DB seeded, launcher auto-started (`/login` 200 on :5027), Admin and
>   Staff logins OK. Reinstall kept the existing DB (different md5, same 2
>   users). Final elevated uninstall: `{app}` fully gone, DB retained at
>   `C:\ProgramData\CPSC Inventory\data\cpsc.db`, desktop/firewall/registry
>   clean.
> - **Rename round (2026-12-14, later):** owner found the install folder name
>   "CPSC Inventory" too generic. `DefaultDirName` is now
>   `{autopf}\CPSC Production Office Inventory System`; the DB moved to
>   `{commonappdata}\CPSC Production Office Inventory System\data\cpsc.db`
>   (per-user: `{localappdata}\...`); the artifact is now
>   `CPSC Production Office Inventory System Setup.exe` (22,107,965 B, md5
>   `ddeb1762b232e70d9987b614893a9560`; the old-named exe is gone).
>   Re-verified: silent install exit 0, deploy.ini points at the new data path,
>   launcher served `/login` 200, Admin and Staff logins 302 to their
>   dashboards, seed has exactly 1001 Admin / 1002 Staff; uninstall removed
>   the folder + shortcuts + firewall + registry and kept the DB. The
>   firewall rule name stays `CPSC Inventory 5027` so upgrades never leave a
>   duplicate rule.
> - **USB (D:) delivery layout (owner's instruction):** one folder
>   `D:\CPSC Production Office Inventory System` holding exactly three items -
>   the Setup.exe, `CPSC Inventory Fresh (Project).zip`, and
>   `Default Login (Admin and Staff).txt`. The project zip is the long-path
>   fix for "file name too long" copy errors: it excludes `.git`, `instance/`,
>   `logs/`, `backups/`, `vibe_images/`, `installer/build|dl|Output`,
>   `__pycache__` and - ⚠ - the root backup zips that hold real data; it ships
>   `tools/sqlite/cpsc.db` (clean seed) so the bundle can be rebuilt (final:
>   163 files, 1,743,810 B, md5 `5d0636ccadaeb1ae2c75af995ca73599`). The note
>   lists Admin | Admin@123456 (director) and Staff | Staff@123456 (staff PCs)
>   plus the `http://<director-ip>:5027` staff access. The old three-folder
>   kit that was on the USB now sits at `C:\Users\user\usb_old_kit_2026-12-14\`
>   (superseded by the Setup.exe; the live C: kit is untouched).
> - **Status: NOT committed or pushed.** `installer/build/`, `installer/dl/`,
>   `installer/Output/` are in `.gitignore`.

---

> **START HERE (2026-12-12, VERY LATE - BOTH LAUNCHERS IN CONTROL PANEL,
> SHORTCUTS RENAMED WITH (ADMIN)/(STAFF), AND FULL BACKUP ZIPS).** Owner's last
> round for the day: staff must also appear in Control Panel; rename the
> shortcuts to **CPSC Production Office Inventory System (Admin)** and
> **(Staff)**; keep all three folders (project `CPSC Inventory Fresh`, C: kit,
> D: kit) updated; and drop a zip backup of each folder in case of disaster.
> No DB writes; nothing committed or pushed.
> - **Admin names:** `CreateDesktopShortcut.ps1` default `$ShortcutName` is now
>   `CPSC Production Office Inventory System (Admin)`; the Control Panel
>   DisplayName matches. The registry key stays
>   `CPSCProductionOfficeInventory` so an existing entry updates in place
>   instead of leaving an orphan. The script deletes the legacy-named
>   `CPSC Production Office Inventory.lnk` (and in `-Remove` too). Size
>   6,489 B, md5 `82b7dfc5a6ff75542563807dc23abe83`.
> - **Staff names:** `CreateStaffShortcut.ps1` now defaults to
>   `CPSC Production Office Inventory System (Staff)`, deletes the legacy
>   `CPSC Staff Inventory.lnk`, registers
>   `HKCU:\...\Uninstall\CPSCProductionOfficeInventoryStaff` (DisplayName,
>   1.0, Publisher CPSC, InstallLocation, DisplayIcon staff_app.ico,
>   UninstallString -> itself `-Remove`, NoModify/NoRepair), and gained the
>   `-Remove` switch (new + legacy lnk + key). Size 3,942 B, md5
>   `9f72aad35704c75f9fa5c6cff1a09eda`; the bat is unchanged (501 B,
>   `cd17ad3c1d779ad8f9b7be3b0435bbea`).
> - **Desktop:** now holds exactly `CPSC Production Office Inventory System
>   (Admin).lnk` (-> pythonw + kit `scripts\launcher.py`, blue icon) and
>   `CPSC Production Office Inventory System (Staff).lnk` (-> kit staff exe,
>   green icon); both old-named icons were removed by the scripts.
> - **Control Panel:** two HKCU entries with harmless Uninstall buttons.
>   Round-trip proven on staff: running the registered UninstallString removed
>   the lnk + key, and re-running `Create Staff Shortcut.bat` restored both.
> - **Docs:** `DEPLOYMENT.md` (29,488 B, `0aead4788110592f24061664bcb58348`,
>   LF) step 12/13/14, file table, daily-use and troubleshooting now use the
>   new names and mention the staff Control Panel listing; staff
>   `README.txt` (3,747 B, `a1c2f20ee574c4eeb6d1eb40c75fb312`, CRLF) naming +
>   Control Panel note; `Setup CPSC Inventory.bat` (2,985 B,
>   `d1adb5f8058bcb23b8e29689b9c8333b`) completion message points at the
>   (Admin) shortcut - synced to all seven copies (project, plus `1. System
>   Set-up`, system root and `Guides and Launchers` in each kit).
> - **Deployment zip rebuilt:** 168 files, 2,655,023 B, md5
>   `802ee22fbb97e50bd82998c204aa410d`; entries hash-match the kit; D: copy
>   identical.
> - **Backup zips (the "whatever happens" copies), in each folder's root:**
>   `CPSC Inventory Fresh - Backup 2026-12-12.zip` - 959 files,
>   19,256,204 B, `bfb524ab010001aead11e63460f6a1e0`;
>   `CPSC Production Office Inventory System - Backup 2026-12-12.zip` in the
>   C: kit - 184 files, 236,607,745 B, `6cda8bcee32b4f684701f52a5585814b`;
>   the same-named D: kit backup - 172 files, 236,466,751 B,
>   `3bf4b5beaeecaf32ffff1db1420ab4fa`. D: is the clean copy (no
>   `backups\db\`, `instance\`, `logs\`), which is the 12-file difference;
>   C: is the live installation. Each zip contains the folder as-is
>   (installed XAMPP/Python installers included), skips `__pycache__`/`*.pyc`
>   and itself.
> - ⚠ **The backup zips hold real data** - C:'s includes the live DB dumps
>   and `instance\secret_key`. Never commit, push, upload or share them, and
>   keep them out of the deployment zip (that zip only walks the two kit
>   subfolders, so the root-level backups are excluded automatically).
>   The project backup sits untracked in the repo root - do not `git add` it.
> - **Verified:** both registry entries read back with the new names; staff
>   uninstall/reinstall round trip; both Desktop shortcuts resolve to the kit
>   binaries with the right icons; deployment zip and backup zips re-read and
>   hashed after writing; server was not running, so the live `/login` + DB
>   baseline check remains with the owner.
> - **Status: NOT committed or pushed.**

---
> **START HERE (2026-12-12, LATE NIGHT #2 - ICONS CUT OUT AND RAISED, AND THE
> STAFF LAUNCHER GETS A REAL SHORTCUT.** Owner's screenshot: the staff Desktop
> entry was a raw `CPSC Staff Inventory.exe` copy (name + old icon) while the
> admin entry is a clean shortcut; and both icons still showed the white
> square behind the seal with a flat logo. He asked to commit and push BEFORE
> the icon change - done (`c22ca33`, pushed `ec8f10f..c22ca33`); that commit
> also carries the launcher/Control Panel round of the block below, whose
> "NOT committed" status is now historical. No DB writes; server was not
> running this round.
> - **White canvas keyed out:** `tools/icons/build_app_icons.py` (new,
>   reproducible) flood-fills near-white (`>= 232`) from the border, so white
>   trapped inside the seal survives, crops to the artwork (603x621), and
>   lays it on the 22%-radius gradient tile at 66%.
> - ⚠ **Edge decontamination was the real fix:** 67% of the seal's boundary
>   pixels were 200-240 gray (anti-aliased against the white canvas) and read
>   as a white halo. Those pixels are now un-composited from white
>   (`alpha = 255 - min(r,g,b)`, color solved back out of
>   `c = a*F + (1-a)*255`). Do not remove this step.
> - **Raised treatment (all sizes, both themes):** ambient shadow (black 100,
>   offset +3.4% y, blur 2.8%), contact shadow (black 190, +1.5% y, blur
>   1.0%), and a lit top edge = silhouette shifted up 1.2% MINUS the seal
>   itself (blur 0.2%, white x 85). ⚠ A white glow of the whole silhouette
>   reads as another white halo - tried, rejected; the rim must be clipped to
>   the top edge only. On the dark tile the shadow alone is not enough; the
>   lit edge is what makes it look raised.
> - **Outputs:** `static/img/cpsc_app.ico` md5 `81fbf30a6b72c17a6f521a21e0198956`,
>   `cpsc_app_256.png` `852f57bee2f953cafa33258130bf842d`; staff
>   `staff_app.ico` `043ba396be00a0f669297293308ef8bd`, `staff_app_256.png`
>   `d2fbef5318fbe6d2b5b4bae7e9d4b0c1`; preview
>   `vibe_images/icons_v4_preview.png`.
> - **Staff exe rebuilt** with the new icon in the C: kit source:
>   `CPSC Staff Inventory.exe`, 470,016 B, md5
>   `f8d1cd5a3ba07ed2e5372b6519cfd033` (was 478,208 B / `89a8...`); its
>   associated icon extracted = the green seal tile (no "STAFF" band).
> - **Staff shortcut maker (kit):** `Create Staff Shortcut.bat` (CRLF, 501 B,
>   `cd17ad3c1d779ad8f9b7be3b0435bbea`; same trailing-backslash strip as the
>   admin bat but `%HERE:~0,-1%`) + `CreateStaffShortcut.ps1` (LF, 1,518 B,
>   `7b43bdbdb3adf9811de19f88bd7b9467`). Creates Desktop
>   `CPSC Staff Inventory.lnk` (no `.exe` in the name) -> the exe in that
>   folder, icon `source\staff_app.ico,0`, working dir = the folder.
>   `README.txt` (CRLF, 3,467 B, `448cf3e36a56c5e1550e18c0944c3155`) HOW TO
>   USE now has the bat as step 3; synced to C: and D:.
> - **Owner's loose Desktop exe** was byte-identical to the OLD kit build
>   (`89a8...`), so it was moved to the Recycle Bin (restorable); his Desktop
>   now holds `CPSC Production Office Inventory.lnk` + the new
>   `CPSC Staff Inventory.lnk`.
> - **Kits:** admin icons identical in project + C: + D: system roots; staff
>   exe/icons/.cs/bat/ps1/README identical in C: + D: staff roots.
>   `DEPLOYMENT.md` (28,815 B, `3a13ab6ff3d9578f139a3159c7609dc5`, LF):
>   step 14 starts with the shortcut bat (steps renumbered), file table icon
>   row describes the transparent/raised seal and staff row the shortcut
>   maker; all three copies identical.
> - **Zip rebuilt:** `C:\CPSC Production Office Inventory System\CPSC
>   Production Inventory.zip` - 167 files, 2,652,610 B, md5
>   `eb9e54ed7b7ac8fe34fffb487b6ee1e9` (two roots; excludes `instance/`,
>   `backups/`, `logs/`, `__pycache__`, `.git`, `*.pyc`). Entries hash-match
>   the kit.
> - **Verified 2026-12-12:** both icons rendered on magenta at 512 px (no
>   white fringe or halo, shadow + lit top edge visible); shortcut
>   properties read back (target = kit exe, icon = staff ico); the bat ran
>   from the kit exactly as the owner will run it (exit 0); `ie4uinit -show`
>   refreshed the Explorer cache; app server was not running, so the live
>   `/login` + DB baseline check is left for the owner's test.
> - **Status: NOT committed or pushed.**

---
> LISTED IN CONTROL PANEL, AND THE FLASH-DRIVE KIT FOLDERS RENAMED TO MATCH
> C:.** Owner deleted the Desktop icon, ran `Create Desktop Shortcut.bat` from
> the C: kit and got `Resolve-Path : Illegal characters in path`, then found
> the app missing from Control Panel; he also asked to rename the flash-drive
> `System` folder to the C: naming. Nothing committed or pushed; no DB writes.
> - **Root cause of the crash:** `%~dp0` ends in `\`, so the bat passed
>   `-ProjectRoot "C:\...\System\"`. PowerShell treats `\"` as an escaped
>   quote, so the path arrived as `C:\...\System"` (literal quote) and
>   `Resolve-Path` threw. The bat now does `cd /d "%ROOT%"` then
>   `set "ROOT=%CD%"` (never ends in `\`) before calling the PS1 — CRLF,
>   ASCII, 665 B, md5 `0f2ca4fa8229d89992c910be58c5d659`. The PS1 also
>   defends itself: `Trim().Trim('"')` + trailing-backslash strip before
>   `Resolve-Path`.
> - **Control Panel entry (instructor item, lightweight version):**
>   `CreateDesktopShortcut.ps1` now writes
>   `HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\CPSCProductionOfficeInventory`
>   (DisplayName "CPSC Production Office Inventory", 1.0, Publisher CPSC,
>   InstallLocation, DisplayIcon `static\img\cpsc_app.ico,0`,
>   UninstallString -> the same PS1 with `-Remove`, NoModify/NoRepair).
>   No admin rights needed; app shows in Programs and Features and Settings >
>   Apps. `-Remove` now also deletes that key, so the Uninstall button is a
>   real round trip: icon + listing go, the app folder/data do not. Re-running
>   the bat restores both. ⚠ HKCU, not HKLM — per-user by design; a machine-
>   wide installer (Inno Setup) is still the weekend plan.
> - **Flash-drive kit renamed** to the C: names:
>   `1. System Set-up`, `2. System Folder (Production Inventory System)`,
>   `3. Staff Application for Another PC (through IP Address)`; contents
>   hash-verified unchanged (launcher.py `5addf0df…`, doc `58e6dc81…`).
> - **Zip moved:** the old `Desktop\CPSC Production Inventory Deployment\`
>   folder no longer exists (owner cleaned it up). The rebuilt zip now sits at
>   `C:\CPSC Production Office Inventory System\CPSC Production Inventory.zip`
>   — 165 files, 2,685,477 B, md5 `d5c1aa41eaf3cb3335dbcf1fdb3c4855`,
>   excluding `instance/backups/logs/__pycache__`.
> - **DEPLOYMENT.md** step 12 + the file table now describe the re-runnable
>   `.bat`, the harmless Control Panel Uninstall button and the restore rule;
>   synced to both kits (md5 `58e6dc81697098ec60f780055c733a1e`).
> - **Verified 2026-12-12 late:** ran the kit bat exactly as the owner did —
>   no error, `.lnk` -> `pythonw "…\scripts\launcher.py"` with the blue icon
>   from the kit, registry values present; executed the registered
>   UninstallString -> both removed; re-ran the bat -> both restored; the
>   Guides-and-Launchers copy root-detects correctly. Desktop shortcut now
>   points at the C: kit copy.
> - **Status: NOT committed or pushed.**

---

> **START HERE (2026-12-12, NIGHT - DARK/LIGHT TOGGLE ON BOTH LAUNCHERS, THE
> ICON NOW MATCHES EVERYWHERE, NO COMMAND WINDOWS, AND THE STAFF WINDOW IS
> PIXEL-IDENTICAL TO THE ADMIN.** Owner sent five screenshots + a screen
> recording: the admin icon was still the Tk feather in the taskbar while the
> Desktop shortcut showed the old design; the admin status line collided with
> the STOPPING chip; command windows flashed at startup; the window went
> black-and-white after the splash; staff spacing/button lengths/divider still
> differed; and he asked for a DARK/LIGHT toggle (dark default, matching the
> splash) that also carries into the browser and switches the splash. Nothing
> committed or pushed; the live DB was never written (baseline re-verified
> 2026-12-12 night by the running server).
> - **Theme is now a launcher setting.** `scripts/launcher.py` keeps
>   `instance/launcher_theme.txt` (default `dark`), `_Window` has a
>   DARK/LIGHT toggle at the top-right, `_Splash(theme)` has a blue-dark and
>   a blue-light variant, `set_theme()` rebuilds the window and re-applies
>   the ready state (URLs, enabled Stop, card cursors) without clobbering the
>   last status. Opening the browser goes to `/login?theme=dark|light`.
> - **The staff exe got the same everything** (`CPSC Staff Inventory.exe`,
>   478,208 B, md5 `89a81fd2f919682c31f7ffc79a8022ea`): `Palette` class with
>   `%LOCALAPPDATA%\CPSC Inventory\launcher-theme.txt` (shared default dark),
>   dark-splash and light-splash variants, DARK/LIGHT toggle, red Close &
>   Exit, and the window rebuilt to the admin's measured geometry (x 36,
>   eyebrow 28, title 55, status 105, divider 148 at 1 physical px,
>   cards 167 / 280.5 h 101.5, footer 180x46 at client-28). Card borders and
>   the divider are drawn with `SmoothingMode.None` + `FillRectangle`, or GDI+
>   anti-aliasing spreads them over 2-3 rows (pixel-scanned equal to admin).
> - **Web follows the launcher.** `templates/LogIn and Registration/Loginpage.html`'s
>   head bootstrap now also reads `?theme=dark|light` (read-only); that
>   `theme.js?v=2` bind persists the query value into `localStorage` as
>   usual — the file stays the only writer.
> - **Icons:** `static/img/cpsc_app.ico` / `cpsc_app_256.png` are the CPSC
>   seal only on a navy rounded tile (gradient #0A2A53 -> #0D47A1, ring
>   #53C5F1, radius 22%, seal inset 15.5%). The running window calls
>   `iconphoto(True, cpsc_app_256.png)` (no AppUserModelID) so the taskbar
>   matches; the Desktop `.lnk` uses the same `.ico`. Staff keeps its green
>   seal-only tile.
> - **No console windows, no black frame:** `_hide_console()` runs right
>   after stdio setup, the window paints itself (`update()`) before the boot
>   thread starts, and `CreateDesktopShortcut.ps1` prefers
>   `pythonw.exe "scripts\launcher.py"` (windowStyle 1) so nothing can flash.
> - **Status bug:** the admin chip packs right first and the status label is
>   ellipsized, so the long "STOPPING" message can never collide with it.
> - **Kits + zip:** all changed admin files identical in the C:/D:/Desktop
>   kit system roots; staff exe/source/icon/splash identical in all three
>   staff roots. `CPSC Production Inventory.zip` rebuilt from the clean C:
>   kit (two roots, `instance/backups/logs/__pycache__` excluded), 165 files,
>   2,684,240 B, md5 `92aec47067767a6ea941401e7c669c22`, sitting in
>   `Desktop\CPSC Production Inventory Deployment\`.
> - **Verified 2026-12-12 night:** `/login` 200 on 5027 with the query
>   bootstrap and served `theme.js` md5 `d0a1fbd0…`; DB baseline
>   3/8/7/11/11/1/3/3/18 and RET-2026-12-09-003 (return_id 55) Pending; zip
>   entries hash-match the live kit; Desktop shortcut target
>   `C:\Python314\pythonw.exe` with args `"…\scripts\launcher.py"` and icon
>   `static\img\cpsc_app.ico,0`; `launcher.py` still ASCII + LF.
> - **Status: NOT committed or pushed.** Server left running for the
>   owner's test (launcher window + Waitress 5027 + MySQL pid 15272).

---

> **START HERE (2026-12-12, EVENING - SPLASH SCREENS ON BOTH LAUNCHERS, THE
> STAFF WINDOW SIZED AND STYLED LIKE THE ADMIN, AND THE STAFF ICON IS NOW THE
> SEAL ONLY.** Owner's review of a side-by-side screenshot: staff hover was
> invisible, the window size differed, Close & Exit was blue instead of red,
> the two info cards were rounded instead of square, the admin status chip was
> smaller than the staff one, he wanted a distinct staff icon, and he asked
> for a professional animated splash on BOTH launchers that hides the admin
> console, reveals the CPSC logo with a Netflix-style chime, then shows the
> system name - blue for admin, green for staff, same duration. Nothing
> committed or pushed; the live DB was never written (baseline re-verified by
> the running server).
> - **Staff window v4 (`CPSC Staff Inventory.exe`, 389,120 B, md5
>   `b1a59245c394ce469130544482fa894a`, AssemblyVersion 4.0.0.0):**
>   `source/CPSC Staff Inventory.cs` now mirrors the admin window one-for-one
>   at 720x478 logical (901x598 client, 906x633 outer at 125% DPI, admin is
>   919x645 outer - the difference is only window decorations). Info cards are
>   SQUARE-cornered `DrawCard` fills + 1 px `DrawRectangle`; hover raises the
>   accent border (`#6FC6EB`), tint `#EFF8FF`, underlines the URL and swaps the
>   badge tones. **Close & Exit is red** (`#B3261E` text, `#E7B4B2` border,
>   hover fill `#FDEEEE`, press `#F8DEDB`), exactly like admin Stop & Exit.
> - **Admin chip/dot matched to staff:** `_make_chip_images` now renders every
>   status capsule at a fixed staff-height 23 logical px (`pad_x` 10) and the
>   dot is a 4x-supersampled `ImageTk.PhotoImage` (`_make_dot_images`) instead
>   of a raw canvas oval, so ONLINE/OFFLINE is the same size and smoothness on
>   both windows.
> - **Staff icon v3:** `staff_app.ico` (86,368 B, sizes 16-256, transparent
>   corners) = the CPSC seal on a pale circle inside a deep-green rounded tile
>   (gradient `#0D3A24` -> `#156032`, ring `#348C58`) - the lettered STAFF band
>   is gone, the seal inside has no white square. The admin/Desktop icon stays
>   the navy `cpsc_app.ico`.
> - **Splash screens (both launchers, identical 3.2 s timeline):** deep
>   vertical gradient + radial glow, 10 drifting particles, 3 rotating arcs
>   that contract, a flare ring, then the white medallion with the CPSC seal
>   (EaseOutBack scale) at 1.2 s, **chime at 1.23 s**, system name fade
>   `CPSC PRODUCTION OFFICE INVENTORY` + role line (`ADMIN LAUNCHER` /
>   `STAFF PC LAUNCHER`), a sheen pass, then a fade to black at 3.2 s before
>   the real window appears. Admin palette blue/sky, staff green/mint
>   (`#6EE7A8`). Admin: pure Pillow `_Splash` in `scripts/launcher.py`
>   (`_radial_glow()`, pre-rendered char-spaced text layers, `winsound` async
>   WAV); staff: `SplashForm` in the C# exe with `SoundPlayer` from an embedded
>   `splash_chime.wav` and `splash_logo.png` (`/resource:` on the in-box csc
>   build). Splash sits at working-area height/3 on both, so it dissolves
>   right where the window appears (staff was /4, now /3).
> - **The admin console never shows:** `_hide_console()`
>   (GetConsoleWindow + ShowWindow SW_HIDE) runs right after stdio setup, and
>   the Desktop shortcut is created with `WindowStyle 7` (minimized) so the
>   cmd host is never visible. `tools/shortcut/CreateDesktopShortcut.ps1` and
>   the kit copies carry the same 7.
> - ⚠ **`Image.radial_gradient` corners are not transparent** - building the
>   splash glow/halo with it produced a visible dark square behind the
>   medallion. Both are now concentric-ellipse `_radial_glow()` images that
>   fade to alpha 0 at the border. Do not go back.
> - **Assets:** `static/img/splash_logo.png` (white disc + seal, shared),
>   `static/audio/splash_chime.wav` (C5+C5 shimmer, 119,114 B), copies under
>   `3. Staff.../source/` (`splash_logo.png`, `splash_chime.wav`,
>   `staff_app.ico`, `staff_app_256.png`).
> - **Docs:** `DEPLOYMENT.md` splash paragraph (all four copies identical,
>   md5 `23541ce53e7167c317ca51fb39ffca3f`, LF) and this block.
> - **Verified 2026-12-12:** admin splash frames captured (loader arcs,
>   reveal, final logo+name; no square glow); staff v4 exe captured splash
>   (green) + all window states - square cards, red Close & Exit, clear card
>   hover, pink Close hover - and WM_CLOSE exits; a real `launcher.py
>   --no-browser` start brought MySQL up by itself (`mysqld` pid 3100), served
>   `/login` 200 on 0.0.0.0:5027 and drew the admin window (919x645, ONLINE
>   chip, red Stop & Exit); Desktop shortcut re-created with WindowStyle 7
>   verified via WScript.Shell; staff exe + .cs md5 identical in the C: kit,
>   D: kit and Desktop deployment kit; `launcher.py` stays LF/ASCII and
>   compiles.
> - **Status: NOT committed or pushed.** Server left running (launcher GUI
>   window + Waitress on 5027 + MySQL started by `tools/xampp/start_mysql.py`).

---

> **START HERE (2026-12-12, LATER SAME DAY - THE STAFF LAUNCHER NOW COPIES THE
> ADMIN WINDOW, GETS ITS OWN GREEN ICON, AND THE KIT FOLDERS GREW THE SETUP
> BAT, STARTER SQL AND SHORTCUT MAKER AT THE ROOT.** Owner: "take a look at
> the staff its nothing compared to the admin the design is a joke changee
> that again make it look like the admin", plus four folder moves and a
> different staff icon ("i will let you decide and i will see if i like it").
> Nothing committed or pushed; no database work at all this round.
> - **Staff window v3 (`CPSC Staff Inventory.exe`, 133,632 B, md5
>   `3de98f7ff539675c40721e615eef560c`, AssemblyVersion 3.0.0.0):** a full
>   custom GDI+ repaint of `source/CPSC Staff Inventory.cs` that mirrors
>   `scripts/launcher.py` one-for-one - bg `#f4f9fc`, eyebrow "STAFF ACCESS"
>   Segoe UI 8 bold navy, Georgia 21 bold `#12314d` title, 12 px status dot +
>   Segoe UI 11 status line + capsule chip (ONLINE `#e7f5ec`/`#1e7b3c`,
>   OFFLINE `#fbe9e7`/`#b3261e`, CHECKING amber), 1 px `#e2ecf3` divider,
>   two rounded white cards (radius 12, border `#dbe7ef` -> `#9fd9f1` on
>   hover, tint `#f5fbff`), 50 px icon circles (`#eaf6fd` monitor / document
>   glyphs, navy strokes), Consolas 13 bold URLs (underline + `#0b63b8` on
>   hover), Segoe UI 9 gray help, `Open Inventory >` / `Edit >` pills
>   (`#e1f3fe`, hover `#cdebfb`), centered `Close & Exit` pill (180x46,
>   navy on white, hover `#eef7fd`). Card 1 opens `http://<address>/login`
>   (always - the browser can retry), card 2 opens `server-address.txt` in
>   Notepad, the pill closes the window (no confirmation - it stops nothing).
> - **DPI:** `SetProcessDPIAware()` + `AutoScaleMode.None` + one `s =
>   DpiX/96` factor applied to every pixel (fonts stay in points). Layout
>   numbers are logical 720x428. The old WinForms trap holds: never
>   AutoScaleMode.Font.
> - ⚠ **Badge text must be drawn with TextRenderer, not Graphics.DrawString:**
>   DrawString renders wider than the `TextRenderer.MeasureText` width used
>   to size the pill, so "Open Inventory" clipped to "Open Inventor".
> - **Staff icon (owner asked for a distinct one):** `staff_app.ico`
>   (multi-size 16-256, transparent rounded corners) = the same CPSC seal on
>   a pale-mint tile with a deep-green `#1b5e20` band reading **STAFF**, vs
>   the admin's navy "CPSC PRODUCTION OFFICE INVENTORY" band. Generated with
>   the admin icon as the style reference. Embedded with `/win32icon`;
>   `README.txt` rewritten for the two-card window.
> - **Sync:** exe/source/icon/README/server-address identical (md5) in
>   `C:\CPSC Production Office Inventory System. Staff...`,
>   `D:\.... Staff` and the Desktop `CPSC Production Inventory
>   Deployment. Staff PC Launcher`.
> - **Kit folder moves:** (1) `Setup CPSC Inventory.bat` now also ships in
>   `1. System Set-up` / `1. Setup` - the bat gained a `for /d %%D in
>   ("%~dp0...*")` App.py scan and a `Guides and Launchersequirements.txt`
>   fallback, so it works from folder 1 (verified on C: and D:);
>   (2) `CPSC_Database_Clean_Starter.sql` and
>   (3) `Create Desktop Shortcut.bat` now also sit beside `App.py` in both
>   kit system roots. `DEPLOYMENT.md` (§2/§3/§4/§5/§8) updated for all of
>   this and re-synced beside App.py; staff wording now says LOGIN PAGE card.
> - **Verified 2026-12-12:** all three window states captured (ONLINE,
>   hover, OFFLINE) at 906x570 (120 DPI via a DPI-aware PrintWindow
>   harness); `probe` exits 0/1 and `url` writes the right URL; live server
>   `192.168.1.11:5027/login` = 200 throughout; root-detection test bats
>   printed APP_FOUND/PS_FOUND/REQ_FOUND from both folder 1 copies; Setup
>   bat hashes identical in all five locations, shortcut bat all three,
>   starter SQL all four, DEPLOYMENT.md all three (LF 25,821 B).
> - **Status: NOT committed or pushed.**

---
> **START HERE (2026-12-12 - CRISP LAUNCHER UI, THE MYSQL STOP NOTICE, AND A
> REAL STAFF LAUNCHER WINDOW.** Owner picked the admin launcher apart ("buttons
> look cut/pixelized, content blurry, too small, no hover") and then asked for
> the close dialog to say who stops MySQL, plus a staff exe with a window: one
> button that opens the staff link, and close & exit. Nothing committed or
> pushed; the live DB was never written (baseline re-verified).
> - **Why it was blurry/cut:** the process was 96-DPI-unaware, so Windows
>   stretched a 100% bitmap over a 125% screen. `scripts/launcher.py` now calls
>   `_enable_dpi_awareness()` (shcore level 1, fallback SetProcessDPIAware)
>   before `tk.Tk()`, reads the real DPI, and routes every pixel through
>   `_S()`. Buttons/chips/badges/icons are Pillow renders supersampled 4x
>   (segoeuib.ttf) and LANCZOS-downscaled; a canvas polygon fallback stays for
>   Pillow-less PCs. Tk cannot render SVG - the "SVG icons" are vector-drawn
>   and rasterized 4x, which is the crisp equivalent.
> - **Window redesign:** width from `max(_S(720), reqwidth)`, title Georgia 21
>   bold, status line with dot, two address cards (This PC / LAN), the local
>   card carries the **Open Inventory** badge (the separate Open button is
>   gone), hover = border + underline + tint + icon/badge swap, and ONE
>   **Stop & Exit** button centered at the bottom. Admin and LAN cards open the
>   browser on click.
> - **MySQL stop notice (owner: "if my system is the one started xampp it will
>   be the one turn it off"):** the Stop & Exit confirm appends
>   `_mysql_notice()` - with `manage_mysql == "auto"` AND the
>   `instance/mysql_started_by_cpsc` marker it says "MySQL was started by this
>   launcher, so it will stop too..."; otherwise "MySQL was already running
>   before this launcher, so it stays on and other systems keep their
>   database." Verified live by the owner at 00:33: his Stop & Exit stopped the
>   app AND (marker present) MySQL - the dialog told the truth.
> - **Launchers are location-independent:** every `.bat` (CRLF) now uses the
>   ROOT-detection pattern (`set "ROOT=%~dp0"` / `if not exist "%ROOT%App.py"
>   set "ROOT=%~dp0..\"`), so the same file works at the root or inside
>   `Guides and Launchers`; `CreateDesktopShortcut.ps1` falls back to
>   `Guides and Launchers\CPSC Inventory.bat`.
> - **Staff launcher rebuilt (`CPSC Staff Inventory.exe`, 89,088 B, v2):** a
>   WinForms window replaces the silent browser launch - CPSC seal header,
>   SERVER card with the resolved address, live green/red status (5 s timer +
>   TcpClient 1.2 s probe on a Task), the login URL, an
>   **Edit server-address.txt** Notepad link, ONE **Open Inventory** button,
>   and a centered **Close & Exit**. DPI-aware (`SetProcessDPIAware` +
>   `AutoScaleDimensions 96` + `AutoScaleMode.Dpi`; Font-mode autoscale shrank
>   and clipped the form - do not go back). Default address is now
>   `192.168.1.11:5027`; `probe host:port` and `url` switches kept. It never
>   starts MySQL or Python.
> - **Docs:** `DEPLOYMENT.md` rewritten to the current system - port 5027,
>   GUI window instead of the console, ONE desktop shortcut, staff window
>   steps, MySQL notice, Setup bat, kit's three numbered folders - and it now
>   sits **beside App.py** in both kits (moved out of Guides and Launchers).
>   `Starter Database\CPSC_Database_Clean_Starter.sql` now ships in both kit
>   system folders. Staff `README.txt` rewritten for the window.
> - **Verified 2026-12-12:** launcher window captured idle + hover (DPI 120,
>   919x645); Stop & Exit dialog text proved for all three MySQL branches
>   (image captured for the launcher-started case); staff window captured
>   green (server up) and red (dead address copy), all text fits; `probe`
>   exits 0/1 and `url` writes the correct URL; exe md5 identical across the
>   C: kit, D: kit and the Desktop 1-2-3 kit; live after restart pid 19536,
>   LAN `/login` 200, counts 3/8/7/11/11/1/3/3/18, RET-2026-12-09-003 Pending.
> - **Status: NOT committed or pushed.**

---

> **START HERE (2026-12-10 — COMPACT KPI HOLDER: two 5-tile bands in one card,
> Units On Hand replaces nothing, Asset Value stays out; plus the Staff PC
> launcher exe and the two-machine runbook).** The owner's reviewer said the
> dashboard missed UI/UX basics, so the 18-card KPI wall became **ONE holder
> card with TWO labelled bands of five tiles** on BOTH dashboards. Nothing
> committed or pushed; the live database was never touched.
> - **The whole strip is 10 buttons now.** `INVENTORY` = In Stock · Low Stock ·
>   Out of Stock · **Tracked Items** · **Units On Hand**; `PENDING WORK` =
>   Pending PR · Pending Delivery · Pending IAR · Pending Withdrawal · Pending
>   Return. The owner's own words: "all dashboard KPI we will take Pendings KPI
>   only … add a card behind them that looks like a holder", then "Asset Value
>   … change it to Unit on hand". ⚠ **Asset Value must NOT return to either
>   dashboard** (removed 2026-12-08); the Stock Inventory ledger keeps its own
>   separate Asset Value KPI untouched.
> - **`_DASH_KPI_GROUPS` replaces `_DASH_KPI_ROWS` and `_DASH_KPI_TITLES`.**
>   `_PENDING_KPI_SOURCES` maps each module to its Pending card builder (the
>   module builders' `[0]` tile), `_pending_kpi_tile(kind, label, builder)`
>   renders a zero-card fallback so a dashboard never crashes over a count,
>   and `_dashboard_kpi_groups(stock_kpis)` returns
>   `[{key,title,cards}, {key,title,cards}]`. Routes pass `kpi_groups`.
>   Each card carries its own `kind` (`pr/dr/iar/withdraw/return`, or
>   `"inventory"`), rendered `data-kpi-kind="{{ c.kind|default(band.key) }}"`,
>   so the shared peek pop-up and `dashboard_kpi.js` are unchanged.
> - **`_stock_kpi_cards(summary, units_on_hand=0)` appends the two new tiles.**
>   Tracked Items = `summary["total_unique"]` (`k-products`, purple, caption
>   "Items received on an IAR"); Units On Hand = the PYTHON sum of
>   `current_stock` over the SAME `get_inventory_items(received_only=True)`
>   list both routes already fetch (TypeError/ValueError rows skipped), icon
>   `n-inventory`, tone blue, caption "Total units in stock". Both open the
>   peek under bucket **`tracked`** — the inventory allowlist is now
>   `("in_stock","low","out","tracked")`.
> - **Equal-size is one grid, no height guessing.** Both sheets wrap the
>   band loop in ONE `<div class="dashboard-card-container kpi-holder">`; the
>   holder is a 4-row grid (`auto 1fr auto 1fr`), `.kpi-band` is
>   `display: contents`, `.kpi-band .cards-grid` is `repeat(5, minmax(0,1fr))`
>   with `grid-auto-rows: 1fr`, and tiles fill with
>   `var(--dk-surface-2, #f8fbfd)` inside a bordered holder. Breakpoints:
>   1180px → 3 columns, 760px → 2, 460px → 1. The card keeps the OWNER'S
>   `.metric-card` anatomy; the "team mate" grid stays reverted. Chrome:
>   `admin_dashboard.css?v=14`, `staff_dashboard.css?v=12` (page sheets only;
>   settings sheets keep their own versions).
> - **Verified 2026-12-10:** 62/62 signed-in HTTP checks (both roles: the two
>   band titles, 10 tiles in order, `tracked` buckets, peek 200s, version
>   strings) and 12/12 CDP headless-Edge geometry cases (1280/1440/1920 ×
>   both roles × light/dark): one height per case (130.9 px at 1280/1440,
>   117.2 px at 1920), 5+5 columns, aligned value tops per band, zero overflow.
> - **Staff PC launcher (same round).** `CPSC Staff Launcher\` holds
>   `CPSC Staff Inventory.exe` (C# WinForms, 81,408 B, real CPSC icon embedded,
>   built with the in-box csc), `server-address.txt` (one `#`-comment header +
>   one line `host:port`, default `192.168.1.11:5000`) and `README.txt`. It
>   reads the address file, probes TCP 2.5 s, warns but STILL opens
>   `http://<host:port>/login` in the default browser. Test switches:
>   `probe host:port` (exit 0/1) and `url` (writes `resolved-url.txt`); the
>   switch name is `TrimStart('/', '-')`-ed because MSYS rewrites `/probe`.
>   ⚠ A `.bat` cannot carry a custom Explorer icon — only the `.lnk`. The
>   staff PC installs NOTHING: no Python, no XAMPP, no start/stop; it is a
>   pure browser client, and it only works while the admin PC's launcher runs
>   (firewall inbound TCP 5000 on Private networks; stable IP/reservation).
> - **Runbook.** `DEPLOYMENT.md` (kit + project tree, identical, pure LF)
>   gained Step 14 "set up each staff PC", the two-folder §4 note + three
>   launcher rows, the §5 staff-PC daily line and §8 SmartScreen /
>   "server could not be reached" rows. The zip is the two-root
>   `CPSC Production Inventory.zip` (app + Staff Launcher); docs edits require
>   ONE final zip rebuild.
> - **Status: NOT committed or pushed.** `dev/` stays deleted.

---

> **START HERE (2026-12-09 — OFFICE DEPLOYMENT KIT: root/no-password DB,
> one-click LAN launcher, hourly backups, rehearsed restore, UPS runbook).**
> Owner-approved scope: "implement 1 and 2 only … for safe implement also the
> 3" (UPS unconfirmed). Nothing committed or pushed; the live database was
> never modified (counts and RET-2026-12-09-003 verified before and after).
> - **Credentials (item 1): the app runs on XAMPP's root with NO password and
>   no `instance/db_config.json` on disk.** The file was renamed to
>   `instance/db_config.json.disabled-2026-12-09` (gitignored; the whole
>   `instance/` folder stays). `core/db.py`'s docstring and `DEFAULT_DB`
>   comment now state this is deliberate for the offline office LAN; the
>   `cpsc_app` path (step 2 of the credential chain) still works if anyone
>   runs `tools/db/SETUP_APP_DB_USER.py`. ⚠ **Root does NOT prevent the Aria
>   grant-table corruption** — that comes from unclean shutdowns. Prevention
>   is: MySQL as a Windows service, `tools/xampp/stop_mysql.py` (never
>   `taskkill` mysqld, never bare `mysqld.exe`), and the hourly dumps below.
> - **Launcher (item 2), all ASCII + CRLF:** `CPSC Inventory.bat` (double-click
>   → `scripts/start_system.py`) and `Stop CPSC Inventory.bat`
>   (`scripts/stop_system.py --all` → app then MySQL, cleanly).
>   `start_system.py`: ensures MySQL (Windows service first, else
>   `tools/xampp/start_mysql.py`) → takes a startup dump → starts
>   `scripts/run_production.py` (Waitress, `0.0.0.0:5000`, LAN-reachable) →
>   waits for `/login` 200 → hourly `scripts/backup_db.py` thread → opens the
>   browser → prints the LAN URL. It **adopts an already-answering port 5000**
>   instead of double-binding (Windows SO_REUSEADDR). Ctrl+C stops the app
>   server ONLY; MySQL keeps running by design.
> - **Backups:** `scripts/backup_db.py` dumps via `mysqldump.exe` with
>   `MYSQL_PWD` (never `-p…`) into `backups/db/` (gitignored), optional second
>   drive mirror. `scripts/restore_backup.py` refuses while port 5000
>   answers, takes a safety dump of current data, requires typing `RESTORE`
>   (or `--yes`), validates the file (`CREATE TABLE` in first 4 MB), and
>   feeds it to `mysql.exe` on stdin.
> - **UPS (item 3):** nothing to code while the hardware is unconfirmed — the
>   `DEPLOYMENT.md` runbook carries the checklist (UPS on PC + monitor, test
>   pull, graceful shutdown, battery date) on top of the software safety
>   (service, clean shutdown, hourly/daily dumps, rehearsed restore).
> - **`tools/xampp/INSTALL_MYSQL_SERVICE.py` exists but was NOT run on this
>   laptop** — service install and the `my.ini` `innodb_buffer_pool_size`
>   bump are OFFICE-PC steps, done from `DEPLOYMENT.md` before first start.
>   The `.bat` shortcuts assume the project folder path; re-point them if the
>   office copy lives elsewhere.
> - **Verified 2026-12-09:** the newest dump was restored into a throwaway
>   `cpsc_restore_rehearsal` schema (never the live DB) — all 9 key-table
>   counts matched the baseline and RET-2026-12-09-003 read Pending in the
>   copy — then the scratch schema was dropped (`SHOW DATABASES LIKE
>   'cpsc_restore%'` → none). `restore_backup.py` refused while the app
>   answered on 5000 (exit 1, before any prompt) and listed/validated dumps
>   correctly. `start_system.py` was exercised from a stopped state (startup
>   dump written, `/login` 200, `0.0.0.0:5000` LISTENING, LAN banner
>   `http://192.168.1.11:5000/login`), `stop_system.py` stopped only the app
>   and left MySQL answering, and the adoption branch printed
>   "existing server adopted" against an already-running server.
> - **Final serving state (left running):** supervisor `start_system.py`
>   (with hourly backups) → child `run_production.py --host 0.0.0.0 --port
>   5000`. Counts equal the baseline (users 3 · products 8 · PR 7 · delivery
>   11 · iar 11 · withdraw 1 · return 3 · return_items 3 · stock_movements
>   18); RET-2026-12-09-003 (`return_id` 55) still Pending.
> - **Logs/backups are gitignored working artifacts:** `logs/waitress.log`,
>   `logs/launcher_final.out`, `backups/db/*.sql`. Never commit a dump.

---

> **START HERE (2026-12-08, TURNOVER — the dev tree, the logs and the test
> suite are GONE; the visible Audit Log is GONE; the rescue tools live in
> `tools/`).** The project is being handed over after the final defence, so
> the tree was cleaned and every stale reference repointed. Nothing below this
> block was rewritten — the 2026-12-08 blocks under it describe the last
> shipped code state.
> - **`dev/` (tests + maintenance) and `logs/` were DELETED**, along with every
>   `__pycache__`; the app regenerates fresh caches on start. **There is NO
>   test suite in the tree** — `python -m unittest discover -s dev\tests` fails
>   because the folder is absent. Restore it from the last full commit with
>   `git checkout f5f39f0 -- dev`. Do not re-create `dev/` ad hoc.
> - **The visible Audit Log was removed** (`/admin/audit` and `/audit/events`
>   answer 404) but the hidden recorder and the `audit_log` table STAY — the
>   Users profile pop-up's History column reads them. See the block below.
> - **Stale path references in §1/§5/§6 are historical.** Where they say
>   `dev/maintenance/VERIFY_*.py`, `Database_Tables.py`, `SEED_/UNSEED_…` or
>   `test_startup_scripts`, the file does NOT exist in this tree. The SEED/UNSEED
>   scripts and five SQL dumps were salvaged to
>   `C:\Users\user\OneDrive\Desktop\cpsc_dev_salvage_2026-12-08\`.
> - **The database scripts that survive live in `tools/`:** `tools/xampp/`
>   (`CHECK_SYSTEM.py`, start/stop MySQL, `REPAIR_DB_ACCESS.py`) and `tools/db/`
>   (`SETUP_APP_DB_USER.py`, `backups/`). The app launchers stay in `scripts/`.
>   `REPAIR_DB_ACCESS.py` was patched to call `tools/db/SETUP_APP_DB_USER.py` and
>   to store grant-table backups under `tools/db/backups/`.
> - **Verification without the suite:** `python -m py_compile App.py`,
>   `node --check <changed .js>`, `python tools\xampp\CHECK_SYSTEM.py`, then
>   `python scripts\start_local.py` and click through every screen you changed.
> - **Status: NOT committed** (the clean-tree removal and this docs pass are
>   working-tree changes on top of `f5f39f0`).

---

> **START HERE (2026-12-08, latest — THE AUDIT LOG IS GONE FROM THE SCREEN; the
> hidden recorder STAYS so the Users profile History still works).** Owner:
> "can i delete the Audit log because i think we dont need that in the
> inventory we dont deploy this on cloud anyways". Chosen scope, on his answer:
> **visible parts only.** Nothing committed or pushed.
> - **Deleted:** the `/admin/audit` page (`admin_audit_log.html`,
>   `audit_logic.js`), the 13 Admin sidebar entries, the 14 module clock/Activity
>   buttons + their body-level modal, the `GET /audit/events` fragment,
>   `module_audit.js` / `module_audit.css`, `_module_audit_modal.html`,
>   `_module_audit_rows.html`, `_REPORT_AUDIT_AREA` and `_MODULE_AUDIT_LIMIT`.
>   Both `/admin/audit` and `/audit/events` now answer **404**.
> - **KEPT on purpose:** `crud_audit.py` (`ensure_audit_table`, `record_event`,
>   `get_audit_rows`, `_audit_where`, `_AUDIT_ACTION_LABELS`), the generic
>   `after_request` writer, the auth events and the `audit_log` table. The Users
>   profile pop-up (`GET /admin/users/profile/<id>`) reads
>   `get_audit_rows(actor_id=...)` for its **History** column — removing the
>   recorder would empty it. **Do not delete the recorder.** The read-only
>   helpers with no page left (`AUDIT_AREAS`, `get_area_label`,
>   `get_audit_summary`, `EVENTS`) were deliberately NOT trimmed days before the
>   defence; they are unreachable dead weight, listed as optional junk.
> - **Chrome:** `dark-theme.css` lost every `.audit-*` selector and moved to
>   **`?v=16`** on all 27 templates that load it; `delivery_receipt_logic.js`
>   (`placeIarAuditButton` removed) is **`?v=6`** on both delivery sheets;
>   `user_management.css` keeps `.audit-plain` / `.audit-mono` / `.audit-tech`
>   because the profile pop-up uses them (header note says so).
> - **Tests:** `test_audit_viewer.py` (26) and `test_module_audit.py` (28) and
>   the audit assertions in `test_delivery_receipt` / `test_scroll_memory` were
>   deleted or rewritten; `test_dark_mode` now expects **13** Admin sheets and
>   version `{"16"}`; `test_reports` asserts `audit_area` is absent. **Suite is
>   801 tests.**
> - **Verified 2026-12-08:** suite **801 OK**; a signed-in 40-check HTTP probe —
>   both removed routes 404, eleven Admin/Reports pages 200 with no
>   `data-audit-open` / `btn-audit` / `href="/admin/audit"`, `dark-theme.css?v=16`
>   served, and `/admin/users/profile/1016` still returning history rows.
> - **Status: NOT committed or pushed.**

---

> **START HERE (2026-12-08, latest — RETURN NOW CONNECTS TO INVENTORY:
> Equipment only, always Pending, and an approved BROKEN slip prepares the
> write-off).** Instructor rule relayed by the owner: a delivered printer is
> USED directly (not withdrawn) and, when broken, RETURNED to the supply
> office — so the RIS link and Tools are gone, and the Return module feeds the
> Inventory ledger instead of Withdraw. Implemented on owner approval ("nice
> now implement it"), including his caution "there are also changes in return
> edit so keep an eye on the related functions". Nothing committed or pushed.
> - **The new stock maths, direct slips only (`withdraw_id IS NULL`):**
>   create + Pending (always — the auto-approve of Unserviceable is GONE) →
>   Admin approve: **Serviceable = no stock change** ("the equipment was
>   never withdrawn"; the flash says "Serviceable items recorded; inventory
>   unchanged."), **Unserviceable = deduct the quantity**, one
>   `stock_movements` row `reference_type='Return-WriteOff'` with a NEGATIVE
>   change. Approval re-reads the product `FOR UPDATE`, refuses
>   "Only N of '…' are in inventory…" ("Reject or edit the slip first."), then
>   `UPDATE products SET current_stock = current_stock - qty`. **Legacy
>   RIS-linked slips keep the old restock** (+qty, `Return` /
>   `Return-Unserviceable`) — history stays readable, no data rewritten.
> - **Only Equipment is returnable.** `get_return_products()` joins products
>   to a positive `'IAR'` movement (`sm.reference_type = 'IAR' AND
>   sm.quantity_change > 0`), filters `WHERE p.is_active = 1 AND
>   p.category = 'Equipment'`, and emits `pending_qty` (other Pending DIRECT
>   slips) plus `max_returnable = current_stock − pending_qty`, skipping rows
>   at ≤ 0. The picker can therefore never offer what is not in the building,
>   and two Pending slips cannot promise the same unit twice.
> - **The create modal's header is an "Item Name" picker, not a Withdraw
>   Number.** `#return-item-search` + `#return-item-dropdown-list` replace the
>   RIS dropdown (no `name="withdraw_id"` is posted any more); options come
>   from the server-rendered bridge `<select id="return-product-select">`
>   carrying `data-name/-unit/-cat/-specs/-stock`, and picking one adds the
>   line with `qty.max = max_returnable`. Typing filters; already-picked items
>   leave the list. The edit sheet keeps a **"Ref RIS (legacy)"** read-only box
>   so an old slip still shows which RIS it came from.
> - **Edit respects the claim.** `update_return` stays Pending-only, refuses
>   adding/removing lines, and re-checks each quantity against
>   `current_stock − SUM(other Pending direct slips)` with
>   `r.return_id != %s` (the slip's own claim excluded). Over-cap create/edit
>   refuses with the same "… available in inventory." wording; the crafted
>   non-Equipment product is refused server-side.
> - **Every count of "returned" now means APPROVED return DOCUMENTS, not
>   movement sums.** The Inventory Returned column, the Product History
>   Returned tab and `GET /inventory/product-history/<id>` all read approved
>   `return_items`; `dev/maintenance/VERIFY_Product_History.py` FLOW_SQL was
>   rewritten to the same document-based join so the verifier, the ledger and
>   the window agree.
> - **Print** states the new semantics: a direct slip prints "are written
>   off" (broken) or "no inventory quantity changed." (serviceable), a linked
>   slip keeps its RIS line; `class="cond-note"` sits under the condition.
> - **Files:** `CRUD_Operations/User_Authentication_and_Management/
>   crud_returns.py` (picker, create/update caps, approve rewrite),
>   `App.py` (both dashboards pass `available_products`, print branches),
>   both return sheets, `admin_return_logic.js` / `staff_return_logic.js`
>   (**`?v=2`**), `return_print.html`.
> - **Guards:** NEW `dev/tests/test_returns.py` (**44**): the picker SQL
>   (Equipment + IAR + Pending subtraction), no auto-approve, the approval
>   ORDER (lock → check → deduct → write-off row), the legacy restock slice,
>   the edit cap excluding its own claim, route wiring, the sheet's Item Name
>   picker (and the absent Withdraw Number), the ES5-free scripts' payload
>   names, and the print notes. **Suite is 858 tests.**
> - **Verified 2026-12-08:** `python -m unittest discover -s dev/tests` →
>   **858 OK**; a self-cleaning live probe (throwaway slips, baseline
>   counts/stock restored in `finally`) proved: rooms 40 → 38 → 37 as Pending
>   slips claim stock, Serviceable approval changes nothing, Unserviceable
>   approval deducts exactly qty with ONE negative `Return-WriteOff`
>   movement, over-cap create/edit + crafted non-Equipment refused, replayed
>   approval refused, delete is Pending-only; final state `return` 0,
>   `return_items` 0, `Return-WriteOff` 0, Laptop stock 40 — the live
>   database is exactly as found. A saved-page **headless-Edge** walk of the
>   modal scored 10/10: 3 options all `Equipment`, Laptop max 40, picking adds
>   one typed row with `max="40"`, an over-cap quantity trips
>   "Exceeds available stock 40", and the picked item leaves the header list.
> - **Status: NOT committed or pushed.**

---

> **START HERE (2026-12-08, latest — THE THREE INVENTORY ANALYTICS ARE
> REVERTED at the owner's request, and the demo SEED stays planted).** The
> Runs Out Soon / Slow-idle / ABC round was built and then CANCELLED: "ive
> stopped the development because i already see what it is … revert back the
> change, make sure nothing is left, i guess i have to resort to the Stock in
> and out and top 10 and recent activity". Fully removed from BOTH sheets —
> no dead helper, no orphan markup/CSS, no leftover bridge key, no JS drawer,
> no stale test. Nothing committed or pushed.
> - **Layout, both roles:** three KPI rows of two labelled trios (18 peek
>   cards) → **Low Stock Watchlist + Stock Status ring** →
>   **Stock In vs Out (its own `sf` Start/End date boxes) + Top 10 Items
>   Used** → **Recent Activity (Admin, full width)** / **My Recent Activity
>   (Staff)**. That is the whole page.
> - **Removed, and must NOT come back:** the `ia` scope and its
>   `ia_start`/`ia_end` args, `IA_DEFAULT_DAYS`, `ia_keep_params`,
>   `_ia_date_range`, `_withdrawal_usage`, `_stock_coverage_items`,
>   `_slow_moving_items`, `_abc_value_split`, `drawAbc()`, the
>   `.card-footnote` / `.idle-never` CSS, the `abc` bridge key, and
>   `dev/tests/test_inventory_analytics.py` (45 tests, deleted).
> - **Bridge is back to TWO keys:** `#dash-chart-data` carries only
>   `stockStatus` and `flow`. `transparent-section` is **3 source occurrences**
>   per sheet (watchlist/ring, sf/top10, activity) — a fourth means an
>   analytics row crept back.
> - **Scopes:** Admin merges `panel_extra_params = dict(sf_scope["params"])`
>   and `sf_keep_params = dict(act_scope["params"])`; Staff has ONE chart
>   scope and passes `sf_keep_params = {}`. Jinja allows one `**` per
>   `url_for`.
> - **Chrome:** `dashboard_charts.js` **`?v=10`** on both sheets,
>   `admin_dashboard.css` **`?v=12`**, `staff_dashboard.css` **`?v=10`**. Page
>   sheets pure LF, templates pure CRLF.
> - **Suite is 812 tests.**
> - **THE SEED IS STILL PLANTED (2026-12-08, owner-authorized) and the SEED
>   also had to be repaired to walk the DR → IAR chain** (Option B made the
>   old one illegal). `dev/maintenance/SEED_Dashboard_Demo_Data.py` now, per
>   fully approved PR: `create_delivery_receipt(...)` first (full ordered
>   qty), `create_delivery(..., delivery_id=dr_id)` second, then
>   `mark_delivery_receipt_received(dr_id)` — an IAR without a DR is refused
>   server-side. `dr_year_seq` is seeded from the live `delivery_number`s so
>   backdated labels stay date-consistent; every 3rd IAR accepts 100%
>   (Complete) and the rest 90% (a Partial verdict), every 4th IAR stays
>   Pending — so the DR and IAR KPI cards show multiple colours. The return
>   block uses a tolerant `res[0]`/`res[1]` unpack (`create_return` returns
>   THREE values on success, TWO on refusal). ⚠ `delivery_items` and
>   `delivery` are in the SEED `PK` watermark map AND in the UNSEED
>   `PK`/`ORDER` (`delivery_items` first; `iar` before `delivery` because
>   `fk_iar_delivery` is ON DELETE RESTRICT). A seed without those watermarks
>   cannot be rolled back. Seeded: 84 PRs · 24 delivery receipts · 24 IARs ·
>   48 withdrawals · 24 returns · 133 backdated movements across 24 months
>   (Jan 2025 → Dec 2026), no demo users. Backup:
>   `dev/maintenance/backups/pre_demo_seed_2026-12-08.sql`.
> - **⚠ UNSEED BEFORE THE REAL DEMO/DEFENSE:**
>   `python dev/maintenance/UNSEED_Dashboard_Demo_Data.py`. The live database
>   is the owner's final-submission data; the demo history is planted on top
>   and must come back off.
> - **Verified 2026-12-08 (after the revert):** suite **812 OK**; a signed-in
>   HTTP probe over BOTH roles **0 failures** — 3 `<section>`, 3
>   `transparent-section`, none of the analytics identifiers present, bridge
>   keys exactly `["flow","stockStatus"]`, watchlist + Stock In vs Out +
>   Top 10 + `sf_start`/`sf_end` + the activity card all still there, and the
>   served assets read `admin_dashboard.css?v=12`, `staff_dashboard.css?v=10`,
>   `dashboard_charts.js?v=10`. ⚠ The first probe run showed the OLD Admin
>   page (52,932 bytes, `abc` present) because a stale `python App.py` from
>   20:10 — started before the template edits — still owned port 5000 and
>   served its cached Jinja template. It was killed by PID and ONE fresh
>   server (20:46) was started before the probe passed. A stale listener
>   looks exactly like a failed revert; check process CreationDate against
>   the file mtime first.
> - **Status: NOT committed or pushed.** `/login` answers 200 on the fresh
>   detached server.

---

> **START HERE (2026-12-08, latest — EVERY KPI CARD IS THE SAME SIZE AT EVERY
> LAPTOP WIDTH, and the cards are back on the OWNER'S `.metric-card` anatomy
> (the "team mate" label/number/caption + icon grid is REVERTED).** Owner
> screenshot at 100% zoom: "the sizes are not the same even i reduce it to 90 …
> revert it chat maybe my design will make the KPI same size width and length
> to all screen sizes for laptop". Shipped on BOTH dashboards; nothing
> committed or pushed.
> - **Anatomy reverted to the original, dashboard-scoped only.** The
>   `grid-template-areas: "title icon" "value icon" "sub sub"` block, the
>   `display: contents` pair and every `grid-area`/`justify-self` rule are
>   DELETED from both page sheets. A KPI card is again: `.metric-main` flex row
>   (icon badge beside title+value, centred) + `.metric-sub` caption, with the
>   base `.metric-card` look (white, 12px radius, column flex,
>   `justify-content: space-between`). Nothing else that reuses `.metric-card`
>   (inventory, report registers) was touched.
> - **The equal-size mechanism is ONE shared grid, not a height guess.** Both
>   templates wrap the KPI loop in a single
>   `<div class="kpi-rows">` (exactly one per document, opening before
>   `{% for row in kpi_rows %}` and closing after its `{% endfor %}`), and both
>   page sheets carry `.kpi-rows { display: grid; grid-auto-rows: 1fr;
>   gap: 18px 0; }`. Every one of the three lines therefore takes the height of
>   the tallest line. Inside a line: `.kpi-group` is a flex column,
>   `.kpi-group .cards-grid { flex: 1 1 auto; }` and
>   `button.metric-card.kpi-card-btn { height: 100%; }` stretch every card.
>   A `min-height` guess was rejected — at narrower 3-column widths a card
>   grows past it and the rows drift apart again.
> - **Within a row the NUMBER cannot shift.** `.metric-title` is
>   `display: flex; align-items: center; justify-content: center;
>   min-height: 3.15em` (≈36.2px at 11.5px = the measured TWO wrapped title
>   lines), so "OUT OF STOCK" / "AWAITING PROCUREMENT" cannot push their
>   value/caption down relative to a one-line neighbour. The old 2.7em reserve
>   was shorter than two real lines — that was the internal-misalignment bug.
> - **The caption reserve was DELETED, not kept.** The earlier
>   `button.metric-card.kpi-card-btn .metric-sub { min-height: 2.9em; }` block
>   added dead space and equalised nothing (captions are bottom-anchored by
>   `space-between`, which is the owner's design). Caption tops may differ
>   within a row when a caption wraps; their BOTTOM edges align.
> - **Chrome:** `admin_dashboard.css` **`?v=12`**, `staff_dashboard.css`
>   **`?v=10`** (page sheets only; layout-only rules, token-free colours, so
>   `dark-theme.css` needed no edit).
> - **Guards:** `dev/tests/test_dashboard_kpis.py` pins the single
>   `<div class="kpi-rows">` per sheet, `grid-auto-rows: 1fr`, the flex/stretch
>   trio, `min-height: 3.15em`, the ABSENCE of the caption reserve, and the
>   anatomy-absent strings (`grid-template-areas`,
>   `grid-template-columns: minmax(0, 1fr) auto`, `display: contents`,
>   `grid-area:`); `SHEETS` now expects `?v=12` / `?v=10`.
>   **Suite is 812 tests.**
> - **Verified 2026-12-08:** suite **812 OK**; a signed-in HTTP probe (Admin
>   and Staff) confirmed both sheets serve their new CSS versions, exactly one
>   `.kpi-rows`, 3 `.kpi-row`, 6 `.kpi-group`, 18 `kpi-card-btn`, the six trio
>   titles, and the new CSS rules with no anatomy strings; headless Edge at
>   **1280 / 1440 / 1920** on BOTH sheets measured ONE height for all 18 cards
>   per width (**184.2 / 172.2 / 160.2 px**), every row's value tops identical,
>   `gridTemplateAreas: none`, `display: flex`, zero page overflow.
> - **Status: NOT committed or pushed.** The server was restarted after the
>   template edits (`/login` answers 200); the suite's startup-script tests
>   stop the listener, so start it again after any suite run.

---

> **START HERE (2026-12-08 — THE DASHBOARD KPI STRIP IS THREE ROWS OF
> TWO TRIOS, each trio under its own small spanning label; the six labelled
> sections are retired).** Owner review of the sectioned build ("the KPI is too
> big, sometimes 4 sometimes 5"): instead of six stacked sections, each LINE
> carries six cards — a module trio beside a module trio — with "a small label
> above them that spans through the 3 KPI". Approved ("good implement it") and
> shipped on BOTH dashboards.
> - **The layout, verbatim:** row 1 INVENTORY [In Stock · Low Stock · Out of
>   Stock] | PURCHASE REQUESTS [Pending PR · Awaiting Procurement · Fully
>   Approved] · row 2 DELIVERIES (DR) [Pending · Received · Cancelled] |
>   ACCEPTANCE (IAR) [Pending · Complete · Partial] · row 3 WITHDRAWALS (RIS)
>   [Pending · Approved · Rejected] | RETURNS [Pending · Approved · Rejected].
>   18 cards, six labels, all of them button cards opening the
>   `#kpi-peek-overlay` record pop-up with a pre-filtered module link.
> - **`_DASH_KPI_ROWS` + `_dashboard_kpi_sections(stock_kpis)` now return a
>   LIST OF ROWS** (`[[{key,title,cards}, {…}], …]`), the inventory trio is the
>   `_stock_kpi_cards` output minus the retired Tracked/Asset cards
>   (`in_stock`/`low`/`out`, captions "Above the reorder level" etc.), and each
>   route passes `kpi_rows=kpi_rows` to its sheet.
> - **One nested loop on both sheets** (`admin_dashboard.html`,
>   `staff_dashboard.html`): `{% for row in kpi_rows %}<div class="kpi-row">`
>   → `{% for sec in row %}<div class="kpi-group">` →
>   `<h2 class="kpi-group-title">{{ sec.title }}</h2>` → the button loop.
>   The KPI rows are direct flex children of `.dashboard-container` and carry
>   NO `transparent-section` (that class belongs to the analytics only — both
>   sheets hold exactly 3 source occurrences).
> - **CSS:** `.kpi-row` = `repeat(2, minmax(0,1fr))`, `.kpi-group .cards-grid`
>   = `repeat(3, minmax(0,1fr))`, one full-col each at ≤1100px, one card per
>   row ≤640px; `.kpi-group-title` is the small token-first label
>   (`var(--dk-border-soft)`, `var(--dk-muted)`). All in
>   `admin_dashboard.css` **`?v=10`** / `staff_dashboard.css` **`?v=8`**.
>   The card anatomy (`button.metric-card.kpi-card-btn` grid) and the peek
>   modal are unchanged from the previous rounds.
> - **Retired, do not rebuild:** `kpi_sections`, `.kpi-section-title`,
>   `kpi-cols-5`, `_DASH_KPI_TITLES` and the "six labelled sections" reading.
>   The peek allowlist `_KPI_PEEK_KINDS` was trimmed so every kind's buckets
>   equal its rendered trio; `pr/awaiting` still maps to
>   `status_filter=Approved&po_status_filter=Pending`, and inventory buckets
>   keep `received_only=True` (the 9th call site).
> - **Tests aligned (suite 811 OK):** `dev/tests/test_dashboard_kpis.py` was
>   rewritten to 54 tests (row keys `[["inventory","pr"],["dr","iar"],
>   ["withdraw","return"]]`, the six titles, trio vocabularies and peek
>   payloads, endpoint guards, both sheets' loop/label/button wiring, the CSS
>   grids, the ES5 script rules); `test_stock_dashboard` now pins the 3-card
>   inventory trio, the nested loop and the 3 `transparent-section`; the
>   `test_inventory_visibility` caption check follows the surviving In Stock
>   caption.
> - **Verified 2026-12-08 (signed-in HTTP, Admin AND Staff sessions):** both
>   sheets render 3 `.kpi-row`, 6 `.kpi-group`, the six titles in order, 18
>   `kpi-card-btn` cards, 3 analytics `transparent-section`, the new CSS
>   versions and `dashboard_kpi.js?v=1`; every probed bucket's card number
>   equals its peek `total` (inventory 6/6, IAR partial 2/2, others 0/0 on the
>   live data), the `awaiting` URL carries both PR filters, inventory links to
>   each role's own ledger, anonymous peek answers 401 and an unknown bucket
>   400.
> - **Status: NOT committed or pushed** (owner had not asked). The server was
>   restarted after the template edits; `/login` answers 200.

---

> **START HERE (2026-12-08, latest — THE KPI CARD WEARS THE REFERENCE ANATOMY,
> Top 10 counts APPROVED withdrawals only, Users Edit carries Email, pages
> REMEMBER their scroll position, and the dark ring legend is readable).**
> Five owner items in one round: restructure the dashboard KPI cards to the
> reference arrangement (label / number / caption left, icon top-right), make
> the Top 10 Items Used analytics truthful, add Email to the Users Edit form,
> restore the scroll position after a refresh, and fix the invisible dark-mode
> legend. All shipped; nothing committed or pushed.
> - **⚠ SUPERSEDED on 2026-12-08 — the grid anatomy described in the next
>   bullet was REVERTED at the owner's request (see the top START HERE
>   block). Do not rebuild it.**
> - **Card anatomy is a CSS-only rework scoped to the dashboard buttons.**
>   `button.metric-card.kpi-card-btn` is now a grid:
>   `grid-template-areas: "title icon" "value icon" "sub sub"` with
>   `grid-template-columns: minmax(0,1fr) auto` and
>   `grid-template-rows: auto auto 1fr`; `.metric-main` / `.metric-text`
>   become `display: contents` so title/value/sub are the grid items, the icon
>   box is `justify-self: end` at area `icon`, title/sub `text-align: left`,
>   padding `16px 16px 14px` and gap `2px 12px`. The 1fr last row keeps every
>   caption on one baseline across a row of differently-tall cards. The block
>   sits in `admin_dashboard.css` AND `staff_dashboard.css` and is scoped to
>   the button class on purpose — module pages, registers and the audit strip
>   reuse `.metric-card` and keep their centred layout. Measured at 1280/1440/
>   1920 on both sheets: label/value/caption share one left edge, icon left >
>   title right, uniform row heights, zero page overflow.
> - **Top 10 Items Used must count only APPROVED withdrawals.** The ranking
>   read every `withdraw_items` row, so a Pending RIS put its items on the
>   board ("it shows ballpen when in fact the withdrawal ... is still
>   pending"). `_admin_top_items()` gained trailing
>   `parent_status_col=None, parent_status_value=None` kwargs that add
>   ``AND p.<col> = %s`` (the column name is a module constant, the value a
>   bound parameter — never request input); BOTH dashboards pass
>   `parent_status_col="status", parent_status_value="Approved"`. A pending or
>   rejected withdrawal now moves no stock and ranks nothing.
> - **Users Edit shows and saves Email.** The Edit form in
>   `user_management.html` gained the Email field (placed like the sign-up
>   sheet — after Contact Number), `openEditUser` fills it, the POST route
>   validates it with the same `_valid_email` policy, and `crud_users`
>   writes the column. `user_logic.js` **`?v=5`**.
> - **Cards open the record peek** — that wiring is from the previous round
>   and unchanged; the six sections, their order and every `data-kpi-bucket`
>   are untouched.
> - **Scroll memory lives in `ui_helpers.js` (now `?v=6` on all 28
>   templates).** The app scrolls `.main-wrapper`, never the window, so
>   `cpscScrollHost()` resolves that element (falling back to
>   `document.scrollingElement`), `cpscScrollKey()` is
>   `'cpsc.pageScroll:' + location.pathname`, `cpscSaveScroll()` writes
>   `scrollTop` on `pagehide` + `beforeunload`, and `cpscMarkScrollRestore()`
>   plants `'cpscScrollRestore'` before any filter/search GET submit and before
>   every refresh click. On the next parse end the flag is consumed and
>   `cpscScrollHost().scrollTop = wantY` is applied instantly — cancelled the
>   moment the reader wheels/touches/presses a key, exactly like the search-box
>   refocus (`preventScroll: true`). A browser reload restores too, via
>   `performance.getEntriesByType('navigation')[0].type === 'reload'`.
>   Sidebar navigation never plants the flag, so a nav click still opens at
>   the top. ⚠ **The refresh match is a PREFIX** — `a[title^="Refresh"]`
>   — because the module pages say `title="Refresh"` while the Audit Log says
>   `title="Refresh List"`; an exact match silently skipped the audit page
>   (caught in verification). Do not narrow it back.
> - **The dark ring legend was invisible because custom legend items had no
>   ink.** `dashboard_charts.js` (**`?v=10`**) `drawStockStatus`'s
>   `generateLabels` now returns `fontColor: pal.ink` and the label `color` on
>   every item; `themePalette()` pins `ink` dark `#F2F7FB` / light `#0D233A`
>   and `ringEdge` dark `#12222F` / light `#FFFFFF` (the 2px doughnut
>   separators — dark pixels there are structural, never a defect).
>   `Chart.getChart(canvas).legend.legendItems[].fontColor` is the assertion
>   surface; it reads the light ink in dark mode for all three items.
> - **Chrome moved:** `ui_helpers.js` **`?v=6`** on 28 templates,
>   `dashboard_charts.js` **`?v=10`**, `admin_dashboard.css` **`?v=9`**,
>   `staff_dashboard.css` **`?v=7`**, `user_logic.js` **`?v=5`**.
> - **Guards:** `dev/tests/test_scroll_memory.py` (**8**) pins the host/key/
>   save/flag/restore shape, the reload path, the no-scrollTo rules, the
>   search refocus and — added this round — the `a[title^="Refresh"]` prefix
>   (`assertNotIn` the exact spelling) plus the Audit Log's
>   `title="Refresh List"`, and the `?v=6` wiring on all 28 templates.
>   `dev/tests/test_stock_dashboard.py` carries `TopItemsStatusTests` (both
>   dashboards pass the Approved pair, the kwargs add the bound clause);
>   `dev/tests/test_dashboard_kpis.py` carries
>   `test_the_card_anatomy_is_label_value_caption_icon` (the areas/grid/
>   padding contract on both sheets);
>   `dev/tests/test_user_profile_modal.py` carries `EditEmailTests`;
>   `test_dark_mode.py` pins the `?v=10` chart module and
>   `test_ring_legend_text_takes_the_theme_ink` pins the `fontColor`/ink
>   tokens. **Suite is 811 tests.**
> - **Verified 2026-12-08:** suite **811 OK**; the headless-Edge CDP scenario
>   `%TEMP%\cpsc_e2e\d20_round.js` **29/29** (six sections in order and 26
>   cards on both sheets, anatomy geometry equal on all three left edges,
>   icon gap 10–25px, uniform row heights, exact `gridTemplateAreas`, zero
>   overflow, legend ink via `Chart.getChart` in both themes, `ui_helpers.js
>   ?v=6` served, Refresh List from 900px restores >600, F5 restores >350,
>   plain navigation opens at 0) and `d20_widths.js` **12/12** at 1280×720 /
>   1440×900 / Staff 1280. A signed-in render of `/admin_dashboard`
>   serves `ui_helpers.js?v=6`, `dashboard_charts.js?v=10`,
>   `admin_dashboard.css?v=9`, `dashboard_kpi.js?v=1`, six
>   `.kpi-section-title` headings and the `kpi-card-btn` buttons.
> - **Status: NOT committed or pushed.** The local server was restarted after
>   the template edits (Jinja caches them, and the suite's startup-script
>   tests stop it) and `/login` answers 200.

---

> **START HERE (2026-12-08, latest — PENDING LEADS EVERY KPI ROW, the Stock
> Flow header is ONE line, and the Top 10 header reflows by the CARD's width).**
> Owner feedback on the sectioned dashboards ("it looks a mess"): the queue
> that needs a decision must come first, the Stock In vs Out filter must sit
> inline with its title instead of under it, and the Top 10 header collapsed
> into a tower at smaller widths. All three fixed on BOTH sheets.
> - **Pending is the first card in all five module sections** (owner call):
>   PR `pending/all/director/dual/rejected`, DR `pending/all/received/
>   cancelled`, IAR `pending/all/complete/partial/injected`, Withdraw and
>   Return `pending/all/approved/rejected`. Only the CARD order moved in
>   `_pr_dashboard_kpis` / `_dr_dashboard_kpis` / `_iar_dashboard_kpis` /
>   `_withdraw_dashboard_kpis` / `_return_dashboard_kpis` — the section order
>   (Inventory first) and the Inventory strip are untouched, and every
>   `data-kpi-bucket` went with its card. The five builders carry the comment
>   "Pending leads the row (owner call 2026-12-08)…"; do not re-sort them back
>   into the module pages' order.
> - **The Stock Flow form now lives INSIDE `.card-header flow-card-header`.**
>   Before, the form was a sibling under the header, which forced a second row
>   below the label. One flex row now reads: `Stock In vs Out · pill
>   (period label) · Start date · End date · Apply` (plus `Clear` only while
>   a custom range is active), right-aligned, so nothing adds space under the
>   title. The h3 carries `padding-bottom: 7px` and the pill
>   `margin-bottom: 5px` so both sit optically centred on the 32px date
>   boxes; the form is `flex: 1 1 auto; justify-content: flex-end`. The pill
>   moved INSIDE the form (it is the value the form produced). ≤640px the
>   fields drop to their own full-width row. Measured one row, 57px tall.
> - **The Top 10 header reflows on the CARD's width, not the viewport.**
>   `.chart-box.top10-box` is `container-type: inline-size` and
>   `@container (max-width: 400px)` switches `.top10-header` to a two-column
>   `grid` — row 1 = title + `View Withdrawals →` (title `minmax(0,1fr)`,
>   link `auto`, so the link never gets pushed under the title), row 2 = the
>   period pill at the LEFT (`grid-column: 1 / -1; justify-self: start`).
>   `display: contents` on `.card-header-side` lets the pill and link sit in
>   the grid while the markup keeps the wrapper for the wide case. ⚠ A
>   flex-wrap + `order` attempt was tried FIRST and failed: `flex: 1 1 auto`
>   lets the title eat the whole row, so the link wrapped underneath it and
>   the pill joined the link — exactly the wrong tower. The grid is the
>   settled shape; do not "simplify" it back to flex-wrap.
> - **Versions:** `admin_dashboard.css` **`?v=8`**, `staff_dashboard.css`
>   **`?v=6`** (page sheets only; `dark-theme.css` untouched — the new rules
>   are layout-only and every colour already resolves token-first). No
>   template script versions moved.
> - **Guards:** `dev/tests/test_stock_dashboard.py` gains
>   `test_the_flow_header_keeps_title_pill_and_dates_on_one_line` and
>   `test_the_top10_header_adapts_to_the_card_width` (the grid pins replaced
>   the retired `order:` pins). `dev/tests/test_dashboard_kpis.py`
>   `BuilderVocabularyTests` order tuples follow the pending-first rows and
>   `TemplateTests.SHEETS` follows `?v=8` / `?v=6`. **Suite is 794 tests.**
> - **Verified 2026-12-08:** suite **794 OK**; signed-in HTTP probe **84
>   checks, 0 failed**; a NEW headless-Edge layout sweep (`%TEMP%\
>   cpsc_dash_layout.py`) ran BOTH sheets at 1280, 1440 and 1920 — **56/56**:
>   Start/End/Apply on one row, pill centred with the boxes, title level with
>   them, left-to-right order title < pill < start < end < apply, header
>   57px (= one row), Apply inside the card's padding, Top 10 stacked at
>   1280/1440 (cards 255–308px) and one line at 1920 (cards 447–452px), zero
>   page overflow; a dark spot check (`%TEMP%\cpsc_dark_header.py`) measured
>   card `rgba(19,33,48,.78)`, pill dark with `rgb(159,180,196)` text, date
>   boxes `rgb(15,32,48)` / `rgb(219,230,239)` / `color-scheme: dark`,
>   green Apply — **6/6**. Templates remain pure CRLF (541/541, 475/475);
>   the two CSS sheets remain pure LF as before.
> - **Status: NOT committed or pushed** (owner had not asked). Open with the
>   owner: his aside "maybe you are right about small labels on the section"
>   was NOT acted on — the `.kpi-section-title` headings are unchanged and
>   await his explicit decision.

---

> **START HERE (2026-12-08, latest — BOTH DASHBOARDS GAIN SIX LABELLED KPI
> SECTIONS, and every card OPENS A RECORD PEEK with a pre-filtered module
> link).** Owner request: bring the module pages' KPI cards onto the
> dashboards, sectionised Inventory first then PR/DR/IAR/Withdraw/Return, with
> the analytics rows kept BELOW them; cards pop up the records for their
> bucket and offer "Go to <module>" already filtered.
> - **Six sections, one loop template.** `_DASH_KPI_TITLES` in `App.py` orders
>   `inventory · pr · dr · iar · withdraw · return` and
>   `_dashboard_kpi_sections(stock_kpis)` builds `[{key,title,cards}]`; the
>   inventory section carries the SAME four stock cards (Tracked · In Stock ·
>   Low Stock · Out of Stock) so the strip above the analytics is unchanged.
>   Both sheets render ONE
>   `{% for sec in kpi_sections %}` — `<section
>   class="dashboard-card-container transparent-section">` +
>   `<h2 class="kpi-section-title">{{ sec.title }}</h2>` (a VISIBLE heading,
>   owner call, not a caption) + a `.cards-grid` holding the card loop. A
>   5-card section adds `kpi-cols-5`. The three analytics rows stay exactly
>   where they were, below.
> - **Card vocabulary is the module pages' own, verbatim.** PR
>   `all/pending/director/dual/rejected`, DR `all/pending/received/cancelled`,
>   IAR `all/complete/partial/pending/injected`, Withdraw/Return
>   `all/pending/approved/rejected`, each with the module page's icon, tone
>   and sub text. Sources: inline PR SQL, `get_dr_status_counts()`,
>   `get_iar_status_counts()` (+ the inline pending/injected pair),
>   `_withdraw_kpi()` / `_return_kpi()`. A failed read prints
>   `[dashboard_kpis] … error:` and renders `"0"` — a dashboard must never
>   crash over a KPI.
> - **Every card is a `<button class="metric-card kpi-card-btn">`.** The
>   frozen `.metric-card` look is untouched (the button reset lives in
>   `button.metric-card.kpi-card-btn`); each carries `data-kpi-kind`,
>   `data-kpi-bucket`, `data-kpi-title`.
> - **The peek is one body-level pop-up, not a modal reuse.**
>   `#kpi-peek-overlay` (fixed, z 9999, `.is-open`) holds `.kpi-peek-box` —
>   its OWN `.kpi-peek-*` vocabulary on both sheets, because the Staff shell
>   defines no `.modal-overlay`/`.modal-box`/`.hidden` base. Footer =
>   `.btn-modal-cancel` Close + a green `#kpi-peek-go` link; the green is
>   painted in the page sheets because `.btn-confirm-go`'s gradient hover in
>   `modals.css` is scoped to `.modal-overlay`.
> - **`GET /dashboard/kpi-peek?kind=&bucket=&title=`** (JSON): 401 anonymous,
>   403 non-Admin/Staff, 400 unknown kind/bucket or missing pair, 500 on a
>   read failure; 200 payload `{ok,kind,bucket,title,module_label,module_url,
>   columns,rows,total,shown,truncated,limit}` with `_KPI_PEEK_LIMIT = 50`
>   rows shown and the true total reported. The title arg is trimmed to 80;
>   blank falls back to the spec label. Row reads reuse the module readers
>   (`get_delivery_receipts`, IAR, withdraw, return, PR) and the inventory
>   branch calls `get_inventory_items(stock_status=…, received_only=True)` —
>   the NINTH `received_only=True` site, because the pop-up must list exactly
>   what the cards count (`test_inventory_visibility` now pins 9).
> - **Module links are already filtered**: PR `status_filter` (+
>   `po_status_filter` for dual), DR `tab=dr&dr_status=`, IAR
>   `tab=iar` (+`partial_filter` / `status_filter=Received` for injected),
>   withdraw/return `status_filter`, inventory `stock_status`. `all` omits
>   the filter.
> - **`static/js/dashboard_kpi.js` (`?v=1`)** binds `[data-kpi-kind]`, fetches
>   with `credentials:"same-origin"`, renders the table with
>   `createElement`/`textContent` (the only `innerHTML` is `""` clearing),
>   shows "N records" + "showing the first M" when truncated, a 401
>   "session expired" message, Escape/backdrop/Close, and a request sequence
>   guard against stale responses. ES5 only.
> - **Chrome:** `admin_dashboard.css?v=7`, `staff_dashboard.css?v=5` (only the
>   page sheets; token-first `var(--dk-…, <light>)` so `dark-theme.css` needed
>   no edit and no bump).
> - **Guards:** NEW `dev/tests/test_dashboard_kpis.py` (53) — section order and
>   titles, exact per-module card vocabulary, bucket↔allowlist coherence,
>   per-bucket filter kwargs and URLs, endpoint guards + the 50-row cap, both
>   templates' loop/heading/button/modal wiring, the CSS contracts, and the
>   script's ES5/textContent/401 rules. Updated: `test_stock_dashboard`
>   (the strip loop pin, `transparent-section` = 4 SOURCE occurrences — the
>   KPI loop's one wrapper renders six rows — and the retired-token guard now
>   matches `class="kpi-section"` so `.kpi-section-title` is legal) and
>   `test_inventory_visibility` (8 → 9 `received_only=True`).
>   **Suite is 792 tests.**
> - **Verified 2026-12-08:** suite **792 OK**; an 84-check signed-in HTTP
>   probe (both roles, all 26 kind/bucket pairs, 400/401 guards, the 80-char
>   title cap) plus a 52-URL smoke pass showing every `module_url` answers
>   200; headless Edge 1440×900 on BOTH sheets, light AND dark: six visible
>   headings in six rows, grids 4/5/4/5/4/4, every row on one line and
>   edge-aligned, zero page overflow, the pop-up `fixed` at z-index 9999
>   centred ≤980px, overlay dark `rgb(18,34,47)` / cell text
>   `rgb(219,230,239)`, Escape and backdrop close, Go link reading
>   "Go to Stock Inventory".
> - **Status: NOT committed or pushed** (owner had not asked). Queued from
>   the previous round still stands: dashboard KPI cards should open the
>   related records (now done — this round), re-categorising the KPI strip,
>   a supplier-refusal note on deliveries.

---

> **START HERE (2026-12-08, last — BOTH DASHBOARDS DROP TWO CARDS, the Stock
> In vs Out funnel becomes Start/End DATE BOXES, and the Stock Status ring
> PRINTS its counts in the legend).** First dashboard step of the final
> revision: remove the Category Breakdown analytics card and the Asset Value
> KPI, replace the Stock In vs Out funnel with always-visible start/end dates,
> and print how many items sit in each stock state so no one has to hover a
> colour to read its number. Shipped in one round on BOTH dashboards; the
> owner's "start on these first" implies more dashboard steps may follow.
> - **Category Breakdown is GONE from both sheets.** The per-category chart
>   card, its CSS, the `category` key in the chart bridge and
>   `_product_category_breakdown()` were all deleted; Recent Activity now takes
>   the whole last row. Both analytics rows are `.analytics-70-30` and
>   `.analytics-50-50` is retired. Tests assert the literal phrase "Category
>   Breakdown" does not appear in either dashboard, so template comments say
>   "per-category chart card" — do not reintroduce the old wording.
> - **Asset Value is GONE; the KPI strip is FOUR cards** (Tracked · In Stock ·
>   Low Stock · Out of Stock), one row, no empty slot, skeleton grid follows
>   (`.cards-grid` is `repeat(4, 1fr)`; `.metric-value.asset-value` deleted
>   from both dashboard sheets). ⚠ The **Stock Inventory ledger keeps its own
>   Asset Value KPI** — that is a different page and was NOT touched.
> - **The funnel is replaced by two date boxes in the card header.** The
>   Stock In vs Out card carries `<form class="flow-range">` with `Start date`
>   (`name="sf_start"`, `id="sf_start_input"`) and `End date` (`name="sf_end"`,
>   `id="sf_end_input"`), both `max="{{ sf_scope.max_date }}"`, plus an Apply
>   button and a Clear link rendered only while `sf_scope.is_custom`.
>   `_sf_date_range(args, scope, today, default_period=…)` (App.py, above
>   `_stock_flow_series`) is the one resolver: a valid pair becomes the window
>   (day grain ≤31 days, month ≤731, year beyond), its label comes from
>   `report_specs._span` (e.g. `SEP 1 - 30 | 2026`), custom
>   `params = {sf_start, sf_end}` ride into the activity panel as hidden
>   fields, and one-sided / backwards / future / unparseable input falls back
>   to the default window with a flashed error ("Choose both a start and an
>   end date. Showing the default range instead."). Top 10 rides the same
>   window and repeats its pill. **Recent Activity keeps its OWN funnel** on
>   Admin (body-level `activity_filter_panel(act_scope,
>   sf_scope.params)`), which is why `filter-panel.js?v=5` is still loaded.
>   `_admin_scope_period` survives (used by `_sf_date_range`, still tested);
>   `_admin_scope_filter`, `year_options` and `chart_filter_panel` are gone.
>   ⚠ `chart_filter_panel` / `{{ filter_panel(` must not appear in either
>   dashboard or a test fails.
> - **The ring legend prints each count.** `drawStockStatus`'s
>   `plugins.legend.labels.generateLabels` returns
>   `text: s.label + ' \u00B7 ' + real[i]`, so the key reads
>   `In Stock · 8 / Low Stock · 2 / Out of Stock · 0` with no hover; clicking
>   a legend entry still swaps the centre number. `drawCategory`, `CAT_FILL`
>   and `CAT_EDGE` are deleted.
> - **Versions:** `dashboard_charts.js` **`?v=9`** on both sheets,
>   `admin_dashboard.css` `?v=6`, `staff_dashboard.css` `?v=4`. The
>   `.flow-range` family and scoped `html[data-theme="dark"]` date-input
>   rules live in the two page sheets, so `dark-theme.css` needed no edit and
>   carries no bump. Both sheets still pass `filter-panel.js?v=5` (bell +
>   Admin activity funnel only).
> - **Guard:** `dev/tests/test_stock_dashboard.py` and
>   `dev/tests/test_analytics_filters.py` were rewritten in this round —
>   `SfDateRangeTests` (default window, Staff All-Time default, valid pair,
>   grain thresholds, the three refusals), the 4-card KPI asserts, the
>   absence pins (category card, `asset-value`, `analytics-50-50`,
>   `chart_filter_panel`), the date-box markup pins per sheet and the legend
>   count string. `dev/tests/test_dark_mode.py` expects `?v=9`.
>   **Suite is 739 tests.**
> - **Verified 2026-12-08:** suite **739 OK**; signed-in HTTP 200 on
>   `/admin_dashboard` and `/staff_dashboard` (4 `metric-card`s, 4
>   `transparent-section`s, one `sf_start`/`sf_end` pair each, Staff has no
>   activity panel); `?sf_start=2026-09-01&sf_end=2026-09-30` rendered the
>   `SEP 1 - 30 | 2026` pill, refilled inputs and the Clear link; a one-sided
>   range flashed the refusal and fell back to This Year; headless Edge at
>   1440×900 light **and** dark measured 4 equal KPI columns in one row, no
>   page overflow, both canvases drawn, the dark date input resolving
>   `rgb(15,32,48)` / `color-scheme: dark`, and a real Chart.js render whose
>   legend read `In Stock · 8 / Low Stock · 2 / Out of Stock · 0`.
> - **Status at this round's end: NOT committed or pushed** (owner had not
>   asked). The local server was relaunched detached via
>   `Start-Process python App.py` because a harness-timed-out
>   `start_local.py` takes the server down with it. **Queued, do not start
>   unprompted:** dashboard KPI cards should open the related records instead
>   of navigating; re-categorising the KPI strip; a supplier-refusal note on
>   deliveries.

> **START HERE (2026-12-08, last — the STRENGTH METER IS BACK, the RESET
> redemands EMAIL + REASON and deactivates by design, and a USR code opens a
> PROFILE + HISTORY pop-up with a one-time TEMP PASSWORD).** Owner review of
> the sign-up round: the checklist alone is not enough — he wants the old
> colour strength bar restored under the password box (1 hint red → 5 hints
> green) with a helper saying a strong password is required to save; the
> forgot-password sheet must also ask Registered Email and Reason; and an
> Admin must be able to open a user's profile from the Users page. ⚠ This
> SUPERSEDES the "old `.pw-meter` bar is GONE" line in the block below — the
> bar is a REQUIREMENT again.
> - **Strength meter: five named levels, red → green.** `auth.js` (**`?v=3`**
>   on BOTH auth pages) owns `PW_LEVELS = ['—','Poor','Not good enough',
>   'Fair','Good','Strong']` and `paintPwMeter(form, metCount)` writing
>   `data-level` on `[data-pw-meter]` + the word into `[data-pw-strength]`.
>   `login.css` / `forgot_password.css` colour by level —
>   1 `var(--dk-red, #d32f2f)`, 2 `#ef6c00`, 3 `#f9a825`, 4 `#7cb342`,
>   5 `var(--dk-green, #2e7d32)` — so dark mode needs no dark-theme edit.
>   The checklist rows stay (they show WHICH rule is met); the meter shows
>   HOW strong. Submit is still refused until all five rules pass, and the
>   helper under the meter reads "A strong password (all five rules met) is
>   required to save." Both sheets carry the same block.
> - **Forgot password now verifies FIVE facts: Username · Registered Contact
>   Number · Registered Email · New Password · Reason.** The route requires
>   all five, validates `09\d{9}` and `_valid_email`, caps the reason at 255,
>   keeps the throttle, then calls `reset_password_verified()` which matches
>   `BINARY username` + `Contact_Number` and compares the stored `Email`
>   case-insensitively (an account with no email on file is told to ask an
>   Admin). **A successful reset is an intentional deactivation:**
>   `UPDATE users SET password = %s, Approved_By = 3, Reset_Reason = %s,
>   Reset_At = NOW()`. The success flash is "Password updated. Please wait
>   for admin approval before logging in."
> - **The warning is a dialog, not a dead end.** `#reset-warning-modal`
>   ("Remember your password next time") is shown by `auth.js` on submit; Okay
>   sets a `confirmed` flag and calls `form.requestSubmit()` so the POST is
>   still native (never `fetch`-POST a flash form). Cancel/Escape just close.
> - **Columns are installed idempotently.** `users.Reset_Reason VARCHAR(255)
>   NOT NULL DEFAULT ''` + `users.Reset_At DATETIME NULL` are added by
>   `crud_users.ensure_user_reset_columns()` at startup and by
>   `dev/maintenance/ADD_USER_RESET.py` for manual installs.
> - **The Users page USR code is a button** (`class="user-id-link"`,
>   `openUserProfile(this)`, `data-profile-url`). The
>   body-level `#user-profile-modal` is a two-column box — **LEFT = avatar,
>   name, role, status badge, username/contact/email/created, and the reset
>   reason card when one exists; RIGHT = the account's activity history** —
>   each row a `<button class="history-row">` opening `#history-detail-modal`
>   (plain fields first, raw action/method/path/IP/status inside the
>   collapsed "Technical details" `<details>`). All server text is written
>   with `textContent`; ES5 only.
> - **The history feed is the audit log filtered to that ACTOR.**
>   `crud_audit.get_audit_rows(..., actor_id=…)` adds a bound
>   `user_id = %s` clause in `_audit_where()` (and the count twin). The route
>   (`GET /admin/users/profile/<id>`, `admin_user_profile_fragment`) answers
>   **401 JSON** anonymous, **403** non-Admin, **404** unknown, and merges a
>   synthesised `reset_at` entry (what: "Requested a password reset",
>   `is_reset: True`, detail = the typed reason) into the newest 60 events.
> - **"Show the password" is IMPOSSIBLE and nothing is faked instead
>   (owner call, same day).** Scrypt hashes are one-way, so the pop-up does
>   NOT print, guess or replace a password. A one-time temp-password card
>   (admin-password-gated route that generated a policy password and showed
>   it once) was built with this round and **REMOVED on 2026-12-08** when the
>   owner confirmed the hash can never be shown: no
>   `POST /admin/users/temp-password/<id>`, no `_generate_temp_password`,
>   no `crud_users.set_user_password`, no `#up-temp-*` markup/CSS/JS and no
>   `admin_users_temp_password_action` audit label. Recovery is the documented
>   path: Forgot Password (3-fact verification, auto-deactivate) → Admin
>   approves. `dev/tests/test_user_profile_modal.TempPasswordRemovalTests`
>   fails if any hook returns.
> - **`_USER_STATUS_WORDS` covers all four codes now** (0 Pending, 1 Active,
>   2 Rejected, 3 Deactivated) — the profile pop-up prints the word + tone.
> - **Chrome:** `user_management.css` **`?v=6`**, `user_logic.js` **`?v=4`**
>   (page sheets only; the audit sheet keeps its own `?v=4` for the CSS).
>   Modal follows the house pattern: body-level overlay,
>   fixed, z-index 9999, `.hidden` to show/hide, Escape + backdrop close,
>   `.btn-modal-cancel` + `.btn-modal-save.btn-confirm-go`, token-first
>   colours (`var(--dk-…, <light>)`).
> - **Guards:** `dev/tests/test_password_policy.py` is **32** (the meter
>   levels, the red→green CSS pair, the helper sentence on both sheets, plus
>   `ForgotRedesignTests` — the five required fields, email validation, the
>   deactivating UPDATE, the installer, the labels/limits and the
>   confirm-then-post modal); `dev/tests/test_user_profile_modal.py` is
>   **21** (the profile route guards, the `actor_id` filter, template hooks,
>   the temp-password removal pins, textContent-only rendering, styles).
>   Suite is **737 tests**.
> - **Verified 2026-12-08:** suite **737 OK**; a live 28-check HTTP+DB probe
>   (throwaway ZZPROBE account, deleted afterwards) proved the USR hook
>   markup, the profile JSON (status/email/history), 401/403/404 guards,
>   forgot wrong email → no write, valid reset → `Approved_By = 3` + reason
>   stored + new hash works, and the profile then shows the Deactivated
>   state, the reason card and the `is_reset` history row; users count and
>   audit watermark restored. Headless Edge at 1440×900 with the real page +
>   a stubbed fetch: modal `fixed|9999`, two columns side by side
>   (304px / 414px, 14px gap), 58 history rows, history detail opened, and
>   in dark mode **0 light surfaces** inside the modal. After the
>   temp-password removal a signed-in HTTP pass confirmed `/admin/users`
>   serves `?v=6`/`?v=4`, the `openUserProfile` hooks and zero `up-temp` /
>   `data-temp-url` / `requestTempPassword`; `/admin/users/profile/1016`
>   returns Jenelyn with 58 history rows and the removed route answers 404.
>   ⚠ Probe lesson: `/forgot_password` requires an EXACTLY 11-digit contact
>   (`09\d{9}`) — a 12-digit probe value is refused before verification.

> **START HERE (2026-12-08, last — SIGN-UP TEACHES ITS PASSWORD RULES LIVE and
> collects a required EMAIL).** Instructor comment relayed by the owner: the
> password helper was a hover-only `title` tooltip; it must sit BELOW the
> password box as a live checklist — each of the five criteria glows green as
> it is met, and the form only saves when ALL five are met. Plus a new
> required Email below Contact Number with a visible format helper ("not
> valid email no save"). All shipped in one round.
> - **One policy, one function: `App._password_problem(password)`** returns a
>   list of what is missing (12+ chars, `[A-Z]`, `[a-z]`, `\d`,
>   `[^A-Za-z0-9]`) and is used by BOTH `/register` and `/forgot_password`.
>   The reset route still said "at least 6 characters" until this round — a
>   real bypass of the 12-char policy the owner hand-applied; it now shares
>   the same function, so sign-up and reset can never disagree again.
>   `App._valid_email(value)` is `re.fullmatch(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}", ...)`.
> - **The checklist is ONE reusable component.** Both auth templates render
>   `<ul class="pw-rules" data-pw-rules>` with five
>   `<li class="pw-rule" data-rule="len|upper|lower|number|special">`. The
>   tooltip (`title`) and the old `.pw-meter` bar are GONE from both sheets.
>   `auth.js` (**`?v=2`**) owns a `PW_RULES` array, `paintPwRules(form)`
>   toggling `.is-met`, and a submit listener that calls `preventDefault()` +
>   focuses the password box while any rule is unmet. One binder scans
>   `form [data-pw-rules]`, so sign-up and forgot-password use the same code.
> - **Green is token-first** (`--dk-green` fallback `#2e7d32`) with a
>   `0 0 6px 1px rgba(76,175,80,.55)` glow on the dot, so dark mode needed no
>   `dark-theme.css` edit. Blocks live in `login.css` AND
>   `forgot_password.css` (the auth pages do not share a sheet).
> - **Email is a real column with an idempotent installer.**
>   `users.Email VARCHAR(120) NOT NULL DEFAULT ''` is added by
>   `crud_users.ensure_user_email_column()` (called in the same startup block
>   as `ensure_user_profile_columns()`), and by
>   `dev/maintenance/ADD_USER_EMAIL.py` for manual installs. `register_user()`
>   gained a trailing `email=""` kwarg and writes it in the INSERT.
> - **The Email box sits BETWEEN Contact Number and User Role** on the sign-up
>   sheet: `type="email"`, `required`, `pattern` mirroring the server regex,
>   `maxlength="120"`, placeholder `e.g. juandelacruz@gmail.com`, and a hint
>   naming the required format. The server refuses a bad one with
>   "Invalid email address! Use a valid format like name@example.com (no
>   spaces)." — wording kept identical between the hint and the flash.
> - **The sign-up sheet is TWO COLUMNS (same day, owner screenshot: the single
>   320px column overflowed into a page scrollbar).** In sign-up mode the card
>   widens to 1080px and `#signup-form` to 640px; the form carries one
>   `.signup-grid` with two `.signup-col`s — column 1 = User Name + Password
>   (with the live checklist), column 2 = First/MI/Last, Contact, Email, Role —
>   and the submit button stays OUTSIDE the grid. `login.css` (**`?v=2`**, the
>   first cache-bust this sheet has carried) drops back to a single column
>   under 1120px. The sign-in card is untouched (780×520). Measured headless
>   Edge: 1080×641 with 2×305px columns and NO page scrollbar at 1366×768,
>   1600×900 and 1920×1080; 1000px stacks with no horizontal overflow.
> - **Guard:** `dev/tests/test_password_policy.py` (**23** — 4 layout pins
>   added: the two-column split with username+password in col 1, the untouched
>   sign-in form, the widening/stacking CSS, and the `login.css?v=2` bust)
>   pins the problem matrix on `_password_problem`, the email accept/reject
>   lists, both routes, the data layer, the five `data-rule` rows on BOTH
>   sheets, the email placement/attributes/hint, `auth.js?v=2`, CRLF, and the
>   green tokens in both stylesheets. Suite is **707 tests**.
> - **Verified 2026-12-08:** suite **707 OK**; HTTP POSTs over the live server
>   refused a weak password and a bad email with the exact flashes and wrote
>   zero rows, then accepted a valid sign-up (Email stored, scrypt hash,
>   Pending) which was deleted afterwards together with its three `register`
>   audit rows — `users` ZZ-count 0, today's `/register` audit rows 0, owner
>   data untouched. Headless Edge on the live page: empty → all five false;
>   `abcdefghijkl` → len+lower; `Abcdefghij1` → all but special; all-met →
>   true with colour `rgb(46,125,50)` and the glow shadow; submit with 11
>   chars was `defaultPrevented` and an all-green submit was allowed; email
>   validity false for `not-an-email`, true for `a@b.co`.

> **START HERE (2026-11-29, last — THE TREE HAS ONE DEV FOLDER, the Reports
> period pill lost its clock, and the Delivery audit button sits with the
> filter funnel).** Owner instruction: fold `tests/` + `maintenance/` into ONE
> folder, drop `assets/` and keep the Excel workbook beside `App.py`, delete
> `requirements.txt`, remove the clock glyph that duplicated the audit button
> before the Reports period pill, and move the Delivery module-audit icon so it
> reads like every other module page. Then commit and push.
> - **`dev/` holds `dev/maintenance/` and `dev/tests/`.** The move was pure
>   relocation, but the path anchors moved with it: every `dev/tests/test_*.py`
>   computes the project root as `Path(__file__).resolve().parents[2]` (was
>   `parents[1]`), and every moved maintenance script resolves it as the third
>   `os.path.dirname(...)` of `__file__`. The SEED/UNSEED manifest and backup
>   joins are now `os.path.join(ROOT, "dev", "maintenance", …)` — NOT one
>   `"dev/maintenance"` segment. ⚠ A python file moved one level deeper that
>   keeps `parents[1]` silently points at `dev/`, and its verification then
>   fails for the wrong reason. The test command is
>   `python -m unittest discover -s dev/tests` everywhere (README, CODE_GUIDE,
>   AGENTS; the `dev/tests/test_startup_scripts.py` launcher tests are
>   unaffected because they run `scripts/`).
> - **`assets/` is GONE and `PR_Import_Template.xlsx` sits at the root** beside
>   `App.py`. It is still only a REFERENCE copy — `crud_pr_import` builds the
>   download in memory and never reads the file at runtime.
> - **`requirements.txt` is DELETED** at the owner's request. The libraries are
>   installed directly:
>   `python -m pip install flask mysql-connector-python openpyxl Pillow waitress`.
>   Do not reintroduce the file "for convenience" — README §1 and every remedy
>   string name the packages instead.
> - **The Reports period pill is plain text.** Both register templates carry
>   `<span class="period-pill" title="{{ period.label }}">{{ period.label }}</span>`
>   and no glyph; the clock beside it IS the module-audit button, and two
>   clocks in one toolbar read as a duplicate (owner screenshot). Guard:
>   `dev/tests/test_reports.PeriodPillTests.test_period_pill_is_plain_text`.
> - **The Delivery audit button follows the visible tab.** There is still
>   exactly ONE `data-audit-open` node per document (the AGENTS rule), but the
>   Delivery page has two tab panels, so it cannot live in both. It is now the
>   FIRST child of the DR tab's `.filter-controls` — immediately before
>   `.filter-wrap`, exactly like the PR / Withdraw / Return / Inventory pages —
>   and `placeIarAuditButton(which)` (`delivery_receipt_logic.js`) re-parents it
>   into the visible panel's `.filter-controls` on `switchIarTab()` and once on
>   init. `.iar-toolbar` holds ONLY the two tab buttons again. ⚠ The
>   helper inserts before `.filter-wrap` when it exists and falls back to
>   firstChild/appendChild — do not move the button back into the toolbar, and
>   do not add a second audit node to the IAR panel.
> - **`delivery_receipt_logic.js` is `?v=5` on both delivery sheets**
>   (`dev/tests/test_delivery_receipt.py` pins it, and the new
>   `ModuleAuditPlacementTests.test_audit_trigger_sits_before_the_filter_funnel`
>   pins the markup + both JS call sites). Nothing else moved a `?v=`.
> - **Suite is 636 tests** (634 + the two new guards).
> - **Verified 2026-11-29:** `python -m unittest discover -s dev/tests` → **636
>   OK**; `py_compile` on every moved script + `App.py` + `core/`; the app was
>   stopped and relaunched detached (`scripts/start_local.py`) and a signed-in
>   HTTP probe returned the plain pill `JAN 1 - DEC 31 | 2026` with
>   `clock-in-pill: False` on `/reports/pr` and `/reports/delivery`; on both
>   `/delivery?tab=dr` and `?tab=iar` the audit node sits before `.filter-wrap`
>   inside `.filter-controls`, `.iar-toolbar` no longer contains it, exactly one
>   `id="iar-audit-btn"` / one `data-audit-open` render, the page serves
>   `delivery_receipt_logic.js?v=5`, and that served file contains
>   `function placeIarAuditButton(which)` plus the `switchIarTab` call.

---
> **START HERE (2026-11-29 — REPORTS ARE READABLE IN DARK MODE, Reports gains a
> DELIVERY register, the IAR KPI cards filter their own table, and the
> Inventory Snapshot prints a product Code).** Owner screenshots of "Merged
> Compare — Requested vs Received" and "Confirm PR Import" in dark mode:
> "i cant see it"; plus "we dont have Delivery in the Transactions Register",
> "the IAR KPI cards … redirect me to the delivery", and a question whether
> the Reports Inventory Snapshot should match the Stock Inventory page.
> - **The dark-mode miss was a bare `td` colour on the page sheets.**
>   `admin_reports.css` carries `td { color:#333 }` at (0,0,1)-class
>   specificity, which beats any inherited colour, so every register, the
>   comparative card and the compare MODAL body printed near-black text on the
>   dark surface. `dark-theme.css` now pins
>   `html[data-theme="dark"] .rpt-table-card / .compare-card /
>   .compare-modal-body thead th` (`--dk-surface-2`, `#cfe4f2`) and their
>   `tbody td` (`--dk-text` + `--dk-border-soft`), plus the modal row hover.
>   Do not delete these as "duplicates" of the `.data-table` block — report
>   tables are BARE `<table>` elements and match none of it.
> - **The Import preview keeps two inline light-theme colours in JS, so CSS
>   cannot inherit-fix them.** `pr_logic.js` writes
>   `.import-preview-group` (a dark navy heading over a light underline) and
>   `.import-preview-total` (a hard green). `dark-theme.css` overrides both
>   with `!important` (`--dk-strong`, `--dk-border`, `--dk-green`) because
>   inline styles win otherwise. The preview's own rows already use
>   `.item-table`, which the layer themes.
> - **`badge-cancelled` joined the reports badge group, token-first.**
>   `reports_extra.css` was already `?v=5`; the DR register needs a Cancelled
>   chip, so `.badge-cancelled` uses `var(--dk-surface-2, …)` /
>   `var(--dk-muted, …)` / `var(--dk-border, …)` and needs no dark-theme edit.
> - **A Delivery register exists end to end.** `core/report_specs.REPORT_SPECS
>   ["delivery"]` (12 columns: DR No. · Delivery Date · PR No. · Supplier ·
>   PO Number · Requested · Delivered · Accepted · Refused · Delivery Status ·
>   Acceptance Status · IAR No.; Status filter All/Pending/Received/Cancelled;
>   totals only Delivered + Accepted), a hub card BETWEEN PR and IAR, and the
>   `delivery` branch of `_report_context` calling
>   `get_all_delivery_receipts(...)`. Every number is the receipt's own
>   (`dr_requested`, `dr_delivered`, `dr_accepted`, `dr_refused`) — **no
>   cumulative PR-wide sums**.
> - **`int_opt` is a NEW fmt, and it means "blank until a verdict exists".**
>   Accepted/Refused are `None` until an IAR inspects THAT receipt; the screen
>   and paper print **`—`**, the CSV leaves the cell **empty**. Never render
>   `None` as `0` (that is the "lie data" the owner rejects). `int` keeps
>   printing 0, so requested/delivered are unaffected. The three handlers that
>   must move together: the register `render_cell` macro (both sheets), the
>   print sheet's cell loop, `core/report_csv._format`.
> - **The IAR KPI cards were linking to the Deliveries tab.** On
>   `/delivery?tab=iar` the five IAR cards (Count · Complete · Partial ·
>   Pending · Injected) linked to `/delivery?…` with no `tab=`, so each click
>   reopened the DEFAULT Deliveries tab. All five now carry `tab='iar'` beside
>   their own filter, both IAR-sheet filter forms carry a hidden
>   `name="tab" value="iar"` (Refresh and Clear included), so a filtered
>   reload lands back on the page it came from. The DR cards keep `tab='dr'` —
>   that is correct, they filter the Deliveries tab.
> - **The Reports Inventory Snapshot already matched the ledger's ROW SET** —
>   its `_report_context` inventory branch passes `received_only=True` (the
>   2026-11-26 gate), so it lists only IAR-received items, like Stock
>   Inventory. What it lacked was identity: it now leads with a **Code**
>   column (`PRD-NNN` + `_product_code`), so a printed snapshot and the
>   ledger name items the same way. No redesign was needed, and none was
>   made.
> - **The period label is compact (owner request, same day).**
>   `core/report_specs._span` now prints one year, once:
>   `JAN 1 - DEC 31 | 2026` (same year), `NOV 1 - 30 | 2026` (same month),
>   `NOV 29 | 2026` (one day), `DEC 15, 2025 - JAN 15, 2026` (two years), and
>   All time reads `All time (through NOV 29, 2026)`. `_fmt_short` is the
>   single formatter (`%b` uppercased). Screen pill, print "Period:" and every
>   register share it because they all read `period.label`;
>   `dev/tests/test_reports.RangeResolverTests` pins all five forms. Do not
>   reintroduce the long `1 January 2026 – 31 December 2026` wording.
> - **Versions:** `dark-theme.css` **`?v=15`** on all 28 templates,
>   `pr_logic.js` **`?v=8`** on both PR sheets, `reports_extra.css` **`?v=5`**
>   on all 8 reports templates. Nothing else moved.
> - **Guard:** `dev/tests/test_reports.DeliveryRegisterTests` (7),
>   `dev/tests/test_dark_mode.test_report_tables_and_the_import_preview_are_themed`
>   (1), `dev/tests/test_delivery_receipt.IarKpiLandsOnTheIarTabTests` (3);
>   `dev/tests/test_module_audit.ReportAreaTests` now includes `delivery` (its
>   audit area is `iar`), and `dev/tests/test_suggestion_memory` follows
>   `pr_logic.js?v=8`. Suite was **634** then; it is **636** since the
>   2026-11-29 dev-folder / icon round (see the top block).
> - **Verified 2026-11-29:** suite **634 OK**; signed-in HTTP render of
>   `/reports/delivery?range=all` → 200, 7 rows, 12 headers, per-receipt cells
>   (e.g. `DR-2026-007 … 5 · 3 · 2 · 1 · Partial · Received · IAR-2026-007`),
>   `—` wherever no IAR verdict exists, print sheet 200 with
>   `DELIVERY RECEIPT REGISTER`, CSV
>   `cpsc_delivery_register_all-time.csv` with all 12 columns; the hub renders
>   the Delivery Register card; `/delivery?tab=iar` renders the two KPI groups
>   (`tab=dr` ×5, `tab=iar` ×5) and 15 `tab=iar` occurrences; Staff parity for
>   the DR rows and the Inventory Code header; served assets
>   `reports_extra.css?v=5`, `dark-theme.css?v=15`, `pr_logic.js?v=8` with
>   `import-preview-group` / `-total` in the JS. ⚠ Headless Edge produced no
>   DOM on this pass (exit 0, empty dump), so the dark contrast is pinned by
>   the scoped CSS rules + the unit test, not by a screenshot.

> **START HERE (2026-11-26, last — every STOCK surface lists only what an
> ACCEPTED IAR delivered).** Owner report with screenshots: three catalog
> products sat in the Inventory Ledger as "Out of Stock", 3 records, with an
> empty IAR tab — "the Product only shows if it came from IAR and it is
> accepted … we already has this before"; a second screenshot round then
> caught the same three on BOTH dashboards ("you forgot the dashboards").
> Root cause: the ledger and the dashboards listed every
> `products.is_active = 1` row, and an Admin-created product is active at once
> (`crud_products.add_product`), so the catalog and the stock surfaces were
> the same list. The earlier clean-slate runs only *looked* right because the
> clean script deactivates products; the 2026-11-26 re-activation exposed it.
> - **One opt-in gate, defined once.** `get_inventory_items(...,
>   received_only=False)` says `include_flow = bool(include_flow or
>   flow_filter != "all" or received_only)` and then keeps a row only when
>   `r['total_delivered'] > 0` — i.e. a positive `'IAR'` movement in the signed
>   `stock_movements` ledger, the SAME aggregate the Delivered column shows.
>   `get_inventory_summary(received_only=False)` appends
>   `AND EXISTS (… sm.reference_type = 'IAR' AND sm.quantity_change > 0)` to
>   both of its queries, so the KPI cards cannot count products the table
>   hides.
> - **Exactly eight call sites opt in, and that is the whole list.**
>   `_inventory_context()` (summary + items — one function serves Admin and
>   Staff), `inventory_print_view()`, `admin_dashboard()` and
>   `staff_dashboard()` (summary + items each: KPI strip, Low Stock
>   Watchlist, Stock Status ring, Category Breakdown), and the `inventory`
>   branch of `_report_context()` (the Reports register, its print and CSV).
>   ⚠ Do not pass it anywhere else: `get_all_products()` (the PR picker),
>   `get_available_products()` (withdraw/return pickers) and the Products page
>   must keep listing un-received products, or the FIRST delivery of a new
>   item could never be raised. The Product History windows read only signed
>   movements, so a never-received product has nothing to show there anyway.
>   `received_only` also implies `include_flow`, so a caller can never gate on
>   a missing aggregate.
> - **Captions are claims and follow the gate.** The dashboard's Tracked Items
>   caption is "Received through an IAR" (was "Active catalog entries") and
>   the ledger's Total Products caption is "Items received on an IAR" (was
>   "Distinct items in catalog"); `dev/tests/test_inventory_visibility.py` pins
>   both, so the wording cannot drift back to claiming the catalog.
> - **What the reader sees on a fresh database:** Inventory and both
>   dashboards show zeros and their existing empty states (ledger: "No
>   inventory items. Approve deliveries to ingest stock."; watchlist: "Every
>   tracked item is above its reorder level."; the ring ghosts its slices with
>   the centre reading "Tracked"); the Reports inventory register lists no
>   rows; Products still lists the catalog so a PR can be raised; the first
>   IAR approval (which is also what sets `is_active = 1` on a PR-proposed
>   draft) makes the product appear everywhere at once.
> - **The bell follows the same gate.** The "Items needing attention (low &
>   out of stock)" row links into the ledger's `?stock_status=Needs+Attention`,
>   so `crud_notifications._compute_counts` now carries the SAME `EXISTS (…
>   'IAR' … > 0)` in its query and in its `except` fallback; a never-received
>   catalog entry can no longer inflate a queue that, when clicked, shows
>   nothing.
> - **Guard:** `dev/tests/test_inventory_visibility.py` (**17**) pins the flag and
>   its default, the implies-flow expression, the `total_delivered` gate, the
>   summary's two-query gate, all eight opt-in call sites
>   (`App.py` must contain `received_only=True` exactly 8 times), that no bare
>   `get_inventory_items() or []` / `get_inventory_summary()` call remains, the
>   bell's two gated queries, both captions and both sheets' empty state.
>   `dev/tests/test_inventory_flow.py` updated for the new `include_flow`
>   expression. Suite is **623 tests**.
> - **Verified 2026-11-26:** suite **623 OK**; a reversible marked
>   `stock_movements` row (temporary `reference_id`, deleted in `finally`,
>   inserted with a REAL `user_id` — the FK refuses a made-up one) opened and
>   closed the gate everywhere in one pass: closed → 0 product codes on both
>   dashboards, both ledgers and the register; open → the product appeared on
>   the admin dashboard, the staff dashboard, both ledgers, and the Reports
>   register + CSV (1 data row); cleanup → movement count back to 0 and all
>   five surfaces empty again. A signed-in HTTP render (admin and Staff
>   sessions) confirmed both dashboards 200 with no PRD codes, the honest
>   captions and the empty watchlist, both ledgers empty with the empty-state
>   text, the register with no rows, while `/admin/products` still listed the
>   catalog.
>   ⚠ The unit suite stops the local server as part of its startup-script
>   tests — start it again afterwards.

> **START HERE (2026-11-26, last — the Deliveries table reports EACH RECEIPT
> honestly, and one unaccepted delivery is the limit).** Owner screenshots
> showed DR-005/006/007 all printing the same PR-wide "Total Delivered 8" and a
> shared "Total Accepted", and "Total Remaining" reading 0 while units were
> outstanding. He rejected that as "lie data", asked for blanks until a verdict
> exists, for a guard against stacking unaccepted deliveries, for the Amount
> column to leave the list, and for a clean-slate reset to re-test.
> - **Every number belongs to the row's own receipt.** `get_all_delivery_receipts()`
>   emits `dr_requested` (the PR's ordered qty), `dr_delivered` (**this**
>   receipt's qty, `total_qty`) and — only once an IAR inspected THIS receipt —
>   `dr_accepted` / `dr_refused`; before that both are `None` and the template
>   prints **`—`** (`{{ '—' if d.dr_accepted is none else d.dr_accepted | int }}`).
>   The cumulative subqueries are gone; `dr_room` stays INTERNAL to drive the
>   `+`. `delivery_status` is still read-time and acceptance-based (`Complete`
>   when the PR's total accepted reaches `ordered`, else `Partial`, `''` when
>   Cancelled).
> - **One Pending delivery per PR, enforced at three layers.**
>   `get_deliverable_prs_for_dr()` carries
>   `NOT EXISTS (… d.pr_id = pr.pr_id AND d.status = 'Pending')` beside the room
>   clause; `create_delivery_receipt()` refuses after the duplicate-number check
>   ("Delivery DR-… has not been accepted yet. Accept or cancel it before
>   recording another delivery."); `can_add_remaining` now requires
>   `status = 'Received'` on the PR's newest DR, so the amber `+` appears only
>   after acceptance. **Editing the same Pending DR is NOT blocked** — the edit
>   route must stay legal.
> - **Columns (13) on both sheets:** `DR Number · PR Number · Supplier · PO
>   Number · Delivery Date · Requested · Delivered · Accepted · Refused ·
>   Delivery Status · Acceptance Status · IAR · Actions`; empty state
>   `colspan="13"`. **Amount is gone** (money lives in the View record) and
>   **Total Remaining is gone**. Row actions unchanged otherwise.
> - **Guard:** `dev/tests/test_delivery_receipt.py` is **81** — `DeliveryStatusColumnTests`
>   rewritten for the 6 per-receipt headers, the absent Amount/Total Remaining/
>   `total_amount`/`dr_remaining`, the `—` cells and `colspan="13"`; new
>   `PendingDeliveryGuardTests` (create refusal, the edit path staying open, the
>   Received-only `+`); the dropdown test now expects **two** `NOT EXISTS`
>   clauses, one for `dp.status = 'Pending'`. Suite is **606 tests**.
> - **`dev/maintenance/VERIFY_Delivery_Receipt.py` is 58 checks, all passing.** Two
>   behaviours it taught the verifier: the reachable second-IAR refusal wording
>   ("can no longer be accepted", because the route retires the DR first), the
>   delete guard wording ("cannot be deleted"), and that the room check must run
>   AFTER the second DR is Received (a Pending DR always hits the Pending guard
>   first).
> - **Verified 2026-11-26:** suite **606 OK**; verifier **58/58** with baseline
>   counts restored; signed-in HTTP renders on Admin and Staff show the 13
>   headers, no Amount/Total Remaining, `colspan="13"`, `delivery_logic.js?v=11`
>   and `delivery_receipt_logic.js?v=4`; `/delivery`, `/pr`, both product and
>   inventory pages answer 200 on both roles.
> - **Clean slate (same instruction):** backup at
>   `dev/maintenance/backups/pre_dr_table_reset_2026-11-26.sql`, then
>   `PR_Delivery_Inventory_Withdraw_Return_Record_Clean.py` wiped PR/DR/IAR (and
>   the legacy `items` / `stock_movements`), reset counters, kept `users`, and
>   the three catalog products were left **active at stock 0** (the script
>   deactivates them; they were re-activated in the same pass so a PR can be
>   built immediately). `dr_delivered`-era aliases read by other code:
>   `get_dr_remaining()` is untouched.

> **START HERE (2026-11-26, last — the DR and IAR tables freeze their identity
> columns, and row actions sit on ONE line).** Owner review of the two long
> record tables: a sideways pan lost track of which row was being read, and
> the action buttons stacked into a tower that stretched every row.
> - **`data-table-freeze` now has two widths.** The bare attribute freezes TWO
>   cells (inventory ledgers: product code + name; **DR table: DR Number + PR
>   Number**); `data-table-freeze="3"` freezes THREE (**IAR table: merge
>   checkbox + IAR Number + Delivery Number**). Both delivery hosts opt in on
>   both sheets. The mechanism is unchanged: `table_sticky_scroll.js` publishes
>   `--table-pan` from the CLIP branch and the frozen cells counter-translate,
>   so the identity columns hold while the rest of the row slides beneath. The
>   3-column block moves the seam shadow under the last frozen column and
>   cancels the 2-column seam; the ≤760px breakpoint drops both widths.
> - **Row actions are `.row-actions`, not an inline wrapping flex.** The two
>   tables said `style="display:flex;…;flex-wrap:wrap"`, so the narrow Actions
>   column stacked 4–5 buttons vertically (~190px rows). The class sets
>   `flex-wrap: nowrap` and `.table-scroll-host thead th:last-child` carries
>   `min-width: 230px` — the table already pans sideways, so the cell keeps its
>   width instead of compressing. Never reintroduce `flex-wrap: wrap` there.
> - **Scripts:** `table_sticky.css` is **`?v=4` on the four freeze sheets**
>   (2 inventory + 2 delivery); the JS is unchanged. Every other sheet keeps
>   its version — those pages have nothing new to fetch.
> - **Guard:** `dev/tests/test_table_sticky.py` is **25** (`FrozenColumnTests` now
>   pins the four opt-in hosts, the per-sheet 2-vs-3 widths, the 3-column seam
>   rules, the media-query drop and `?v=4`); `dev/tests/test_delivery_receipt.py` is
>   **68** (`DeliveryTableLayoutTests`: both hosts on both sheets, two
>   `.row-actions` wrappers per template, no `flex-wrap:wrap`, both page CSS
>   blocks and the 230px column). Suite is **593 tests**.
> - **Verified 2026-11-26:** suite **593 OK**; a signed-in HTTP render showed
>   `data-table-freeze` on the DR host and `="3"` on the IAR host, 11
>   `.row-actions` wrappers (6 DR + 5 IAR rows) and `table_sticky.css?v=4` on
>   both roles. Headless Edge at 1100×800 with a 260px pan: DR cell 1 held at
>   x=337 while cell 3 moved 527→267; IAR cell 1 held at 337 and cell 3
>   (Delivery Number) at 476; `--table-pan: 260px`; all 6 + 5 rows stayed on a
>   single line (4 and 5 buttons max) at 55px row height.
> - **RESOLVED 2026-11-26 by Option B — see the block at the very top.** The
>   IAR row `+` and the Complete (no-DR) action described here were DELETED;
>   acceptance now starts at a Delivery Receipt row. This bullet is history.

> **START HERE (2026-11-26, last — OPTION B: no IAR can exist without a real
> Delivery Receipt, and a refused share returns to the delivery queue).** Owner
> decision on the open question above: "I would go to A but having no DR to
> back it up is a lie data, it should not be like that." The Complete (no-DR)
> path is GONE, the chain is strictly PR → DR → IAR, and every number on the
> two tabs is derived from rows that actually exist.
> - **The room rule is per product and computed at read time.**
>   `ordered = SUM(pr_items.quantity)`, `accepted =
>   SUM(iar_items.received_quantity)`, `awaiting =
>   SUM(delivery_items.quantity)` over DRs that are not Cancelled and carry no
>   IAR, so **`room = ordered − accepted − awaiting`**.
>   `get_deliverable_prs_for_dr()` keeps a dual-approved PR while
>   `ordered > accepted + awaiting`: units already sitting on a DR that is
>   waiting for inspection are NOT offered twice, while a PR whose IAR refused
>   a share IS offered again. Create AND edit guards refuse anything above
>   `room`, worded once: "Only {room} of '{item}' can still be delivered
>   (ordered …, accepted …, awaiting acceptance …)".
> - **`refused = delivered − accepted` is read-time only, never stored.**
>   `get_all_delivery_receipts()` emits `dr_requested`, `dr_delivered`,
>   `dr_accepted`, `dr_refused`, `dr_room` and the cumulative,
>   acceptance-based `delivery_status` (`Complete` when the PR's total accepted
>   reaches `ordered`, else `Partial`; `''` for Cancelled). Refusing units
>   writes nothing — the untouched quantity simply returns to `room` and the
>   next DR delivers it. The DR table therefore reads `… Qty (this receipt) ·
>   Amount · Total Requested · Total Delivered · Total Accepted · Total Refused
>   · Total Remaining · Delivery Status · Acceptance Status · IAR · Actions`
>   (16 columns).
> - **The Complete (no-DR) path is deleted, not hidden:** no
>   `complete_delivery_action` route, no `create_completion_delivery`, no
>   `get_pr_remaining`, no `#complete-form` / `#complete-modal`, no
>   `openCompleteModal`, no IAR row `+`. `create_delivery` (the IAR write)
>   refuses a call with no `delivery_id` ("Every IAR must accept a Delivery
>   Receipt. Record the delivery on the Deliveries tab first."), refuses a line
>   that was not part of that DR, refuses a second IAR on a DR that already has
>   one, and the route refuses a zero-acceptance submission ("Accept at least
>   one unit. To reject the whole delivery, cancel the delivery receipt
>   instead.") — a real verdict is required, not an empty IAR used as a refusal.
> - **The row actions appear only where the rules allow them.** Accept (IAR) on
>   a Pending DR; Edit on a Pending DR that NO IAR references (a correction may
>   not rewrite an accepted delivery); Delete (password) on a Pending DR with no
>   IAR; and the amber `+` only on the NEWEST live DR of the PR while
>   `room > 0` (`can_add_remaining`). The `+` disappears the moment every
>   outstanding unit is accepted or already on a DR.
> - **BUG FOUND BY THE RENDER PROOF, FIXED:** the Record Delivery option line
>   still read `pr.delivered_qty`, an alias the room query stopped returning —
>   so `/delivery` answered **500** the instant an eligible PR existed, while
>   looking perfectly healthy on the empty database. Both sheets now compute
>   `{{ pr.ordered_qty|int - pr.received_qty|int - pr.awaiting_qty|int }} left`
>   and `DeliveryDropdownRuleTests.test_the_dropdown_option_reads_the_room_aliases`
>   pins it plus the absence of `pr.delivered_qty`. General lesson: a template
>   loop only runs when data exists, so an empty database proves nothing about
>   the code inside it.
> - **Scripts:** `delivery_logic.js` **`?v=11`**, `delivery_receipt_logic.js`
>   **`?v=4`** on both sheets (`dev/tests/test_dark_mode.py` expects `?v=11`).
> - **Guard:** `dev/tests/test_delivery_receipt.py` is **77** —
>   `OptionBAcceptanceGuardTests` (7) pins the DR-less refusal, the PR taken
>   from the DR, the zero-acceptance refusal, the out-of-delivery line refusal,
>   the acceptance-based cumulative map and the DR-scoped `is_partial`;
>   `DeliveryDropdownRuleTests`, `DeliveryStatusColumnTests` and
>   `DeliveryCreateGuardTests` carry the room maths;
>   `DeliveryRemainingActionTests` carries `pr_newest_dr_id` + `dr_room > 0`.
>   Suite is **602 tests**.
> - **Verified 2026-11-26:** suite **602 OK**; a marked, self-cleaning DB probe
>   (28 checks) walked the chain on the live database — rooms 5/1, DR-1
>   delivers 3 + 1 (rooms 2/0, over-delivery refused), IAR-1 accepts 2 + 1 and
>   the DR row reads Requested 6 · Delivered 4 · Accepted 3 · Refused 1 · Room 3
>   · Partial with `+` offered, the refused unit returns to the queue, DR-2
>   delivers the 3, IAR-2 accepts them, DR-2 reads Complete with cumulative
>   Accepted 6 and Room 0, DR-1 stays Partial and no `+` remains, the IAR
>   verdicts read 1 Complete + 1 Partial, a DR-less IAR and a second IAR on the
>   same DR are both refused, and no stock or movement row moved; baseline
>   counts were restored for all 8 tables. A signed-in HTTP render over BOTH
>   roles repeated three states and asserted the delivered HTML: the new DR
>   headers, `Total Accepted` / `Total Refused`, `>Partial<` and `>Complete<`
>   verdicts, `.row-actions`, `editDelivery(` present exactly on the
>   un-inspected DR, `addDeliveryRemaining(` present exactly while room
>   remains, the IAR Delivery Number column, both freeze widths,
>   `table_sticky.css?v=4` and `?v=11`/`?v=4` — marker rows wiped afterwards.
> - **Clean-slate reset (same owner instruction):** PR, DR and IAR rows wiped
>   and their numbering reset; the catalog is exactly 3 active products —
>   Bondpaper A4 (₱250/ream), Laptop - Lenovo LOQ (₱45,000), Epson Ink Black
>   (₱295/bottle) — each at stock 0 so the first IAR approval is what fills the
>   ledger.

> **START HERE (2026-11-26 — the DR gains request/delivery numbers, a
> read-time Partial/Complete status, an in-place EDIT, and a one-PR-one-chain
> dropdown; the IAR filter pop-out stops running off-screen).** Owner review
> of the Deliveries tab ("Deliveries (3)") and the Record Delivery form (a PR
> with an existing DR offered again), plus two approved additions. All six
> items were built without a new approval round.
> - **The tab label is plain "Deliveries".** The count is gone from
>   `#iar-tab-btn-dr` on both sheets; the table below still shows every row.
> - **One PR, one live delivery chain.** `get_deliverable_prs_for_dr()` now
>   carries `AND NOT EXISTS (SELECT 1 FROM delivery d WHERE d.pr_id =
>   pr.pr_id AND d.status <> 'Cancelled')`, so a PR disappears from the Record
>   Delivery dropdown the moment it has a live DR — its remainder is continued
>   from that row's `+` action. **A Cancelled DR counts as no record**, so its
>   PR returns to the dropdown. Every delivered sum (`delivered_qty` and the
>   list's `pr_delivered`) also excludes Cancelled receipts, matching
>   `get_dr_remaining()` and run total; only the legacy PR-direct IAR
>   `ordered > received` guard remains as the extra drop-out.
> - **Delivery Status is computed at read time, never stored.**
>   `get_all_delivery_receipts()` adds `dr_requested`, `dr_delivered`
>   (cumulative through THIS record, via `created_at` + `delivery_id`
>   ordering over non-Cancelled rows), `dr_remaining` and `delivery_status`:
>   `Complete` when the running total reaches the ordered quantity, `Partial`
>   before that, `''` for a Cancelled row (renders `—`). The record that
>   finally meets the request reads Complete while the earlier ones keep
>   reading Partial — the same shape the IAR tab shows.
> - **DR table columns:** `… Qty (this receipt) · Amount · Total Requested ·
>   Total Delivered · Total Remaining · Delivery Status · Acceptance Status`
>   (the old "Status" is renamed Acceptance Status). **IAR table columns:**
>   adds `Delivery Number` beside the IAR number and repeats the DR's
>   Delivery Status, so "this delivery is not finished yet" is visible from
>   the acceptance side too.
> - **Edit in place, no password, Pending only.** New
>   `POST /delivery-receipt/update` → `update_delivery_receipt_action` →
>   `update_delivery_receipt()`. It locks the facts a correction may not
>   touch — `pr_id`, `delivery_number`, `user_id` (the UPDATE's SET clause
>   never names them), re-reads the PR's lines so a crafted POST cannot
>   smuggle a product, refuses a non-Pending DR ("Only a Pending delivery can
>   be edited (…).") and one an IAR already references, and re-runs the
>   over-delivery guard **excluding the DR's own row** (`?exclude_dr=<id>` on
>   the remaining feed). Deleting still needs the admin password — editing is
>   a correction, deleting is destruction.
> - **The modal switches modes.** `delivery_receipt_logic.js`
>   `editDelivery(id)` fetches the details, runs `openDRModal()` FIRST (the
>   reset), then points `#dr-form` at the update route, titles the box
>   `Edit Delivery — DR-…`, relabels the submit `Save Changes (Pending)`,
>   fills the header, pins the PR through `setDRPRLocked(true)` (readonly +
>   `.is-locked` + `var(--dk-lock-bg, #e9ecef)`) and rebuilds the line rows
>   with `max = room + own qty`. Re-opening Record Delivery restores the
>   server's next DR number from `drNextNumberDefault`. The audit map gained
>   `update_delivery_receipt_action` → "Edited a delivery receipt".
> - **The IAR creation modal shows the Delivery Number** — a readonly
>   `#receive-dr-number` filled by `loadDeliveryForIar()` and cleared on a
>   fresh open (`delivery_logic.js`), so the acceptance form names the DR it
>   is creating against.
> - **A legacy filter panel now fits the viewport.** The reported "scrollbar"
>   on the IAR filter was the panel running past the bottom edge at laptop
>   heights (385px tall from y≈391 on a 1366×768 screen). The shared
>   `filter-panel.js` gained `fitLegacyPanel(pop, btn)` on open: it opens
>   below when it fits, flips completely above (`.drop-up`, new
>   `filterPopUp` animation in `modals.css`) when only that fits, and
>   otherwise clamps inside the viewport with a `max-height` only when taller
>   than the screen. This is the LEGACY path, so the Deliveries pop-out, the
>   IAR pop-out and every module-page filter panel gain it together — no
>   per-sheet CSS.
> - **Scripts:** `filter-panel.js` **`?v=5`** (all 26 templates),
>   `delivery_logic.js` **`?v=10`**, `delivery_receipt_logic.js` **`?v=3`** on
>   both sheets; `dev/tests/test_dark_mode.py` expects `?v=10`.
> - **Guard:** `dev/tests/test_delivery_receipt.py` is now **62** — 17 new:
>   `DeliveryDropdownRuleTests` (the NOT EXISTS clause, Cancelled as no
>   record, the plain tab label), `DeliveryStatusColumnTests` (the five DR
>   headers + IAR number/status, the cumulative maths, Cancelled excluded
>   from all three sums), `DeliveryEditActionTests` (the route, no password,
>   Pending/IAR refusals, the locked SET clause, both sheets' hook ids, the
>   JS mode switch and `exclude_dr`), `IarDeliveryNumberFieldTests`, and
>   `FilterPanelFitsViewportTests`. Suite is **586 tests**.
> - **Verified 2026-11-26:** suite **586 OK**; rendered rows read
>   DR-001 100/50/50 Partial → DR-002 100/100/0 Complete, DR-003 32/30/2
>   Partial → DR-004 32/32/0 Complete, DR-005 2/1/1 Partial → DR-006 2/2/0
>   Complete; the dropdown is empty because every dual-approved PR is fully
>   delivered; the edit route refused over-cap ("other receipts 1 + this 2 >
>   ordered 2"), zero quantity, a Received DR, and mismatched arrays, while
>   an identical re-save passed; headless Edge showed the edit modal
>   (action/title/submit/id, PR readonly `rgb(233,236,239)`, caret hidden,
>   prefilled rows with `max` head-room) and create-mode restore; the IAR
>   filter panel measured fully visible at 1366×768, 1280×600 and 1920×1080;
>   a Staff HTTP render showed the new headers, `editDelivery(6)`, the plain
>   tab label and `?v=5`/`?v=3`/`?v=10` (Admin the same).

> **START HERE (2026-11-26 — the DR gains the IAR's `+` row action, the IAR
> picker lists DELIVERIES, and two real save failures are fixed).** Owner
> report from final checking: the second DR of one PR could not be accepted;
> a second DR on an imported PR was refused with "Delivered quantity would
> exceed the request for 'Book Paper (Long)': already 19 + new 2 > ordered
> 19"; and the IAR tab still carried an orphan `+` toolbar button. The owner
> asked for the DR to mirror the IAR flow and for the fixes to be implemented
> directly.
> - **Bug 1 — a locked, empty, `required` P.O. Date blocked the IAR.** A DR
>   is not required to carry a P.O. Date; when it has none the acceptance form
>   used to (a) lock the box and (b) mark it statically `required`, so the
>   second IAR could never be submitted. The static `required` is GONE from
>   `#receive-po-date` on both sheets, and
>   `iarHeaderLockState(formSel, locked, noteId, noteText, poDateEditable)`
>   (`delivery_logic.js`) locks ONLY supplier + P.O. Reference when
>   `poDateEditable`; the note explains "it carries no P.O. Date — type the
>   P.O. Date here. The delivery receipt is not changed." A DR WITH a date
>   still locks all three. The route still requires a P.O. Date on every IAR
>   (`required_header`), keeps the typed value when the DR has none, and
>   never writes it back to the DR. `readonly`, never `disabled`, so every
>   value stays in the POST.
> - **Bug 2 — fully delivered rows broke the positional arrays.** The DR form
>   posts `product_id[]`, `quantity[]` and `unit_price[]` paired BY INDEX. A
>   `remaining <= 0` row already had its quantity and price `disabled`, but
>   its hidden `product_id[]` still posted — so the Teflon quantity landed on
>   Book Paper's id and the cumulative guard refused a legitimate delivery.
>   `loadDRRemaining()` now disables the hidden id **with** them (and zeros the
>   box), and `create_delivery_receipt_action` refuses a length mismatch with
>   "The item rows could not be read." instead of silently mis-pairing.
>   **All three inputs must move together — never disable two of the three.**
> - **Second DR of a PR is allowed again while something is outstanding.**
>   `get_deliverable_prs_for_dr()` no longer excludes PRs that carry an IAR;
>   it selects `delivered_qty`/`received_qty` and keeps a PR while
>   `ordered > delivered AND ordered > received`. `create_delivery_receipt`
>   refuses a line that would re-cover what an IAR already accepted ("… is
>   already accepted on an IAR: received N of ordered M"). One IAR per **DR**
>   is unchanged.
> - **The DR row's `+` mirrors the IAR Complete action.**
>   `get_all_delivery_receipts()` emits `pr_ordered` / `pr_delivered` /
>   `pr_received` and `can_add_remaining`; both sheets render
>   `btn-action btn-complete` + `#i-plus` calling
>   `addDeliveryRemaining({{ d.delivery_id }})`. It fetches the details feed,
>   calls `openDRModal()` (**the reset runs first**), fills supplier / P.O.
>   number / P.O. date / received by / remarks, pins the PR in the hidden
>   field + smart search, then re-runs `loadDRRemaining(pr_id)`. The user
>   changes only what is needed — no re-picking the PR.
> - **The IAR picker is a DELIVERY picker.** Both sheets read
>   `<label for="pr-smart-search">Delivery:</label>`, the toolbar's
>   `onclick="openReceiveModal()"` button is REMOVED (Accept on a DR row is
>   the only way in), and the IAR empty state points at the Deliveries tab.
>   `openReceiveModal()` itself is unchanged — `acceptDelivery()` still calls
>   it.
> - **Scripts:** `delivery_logic.js` **`?v=9`**, `delivery_receipt_logic.js`
>   **`?v=2`**, on both sheets; `dev/tests/test_dark_mode.py` expects `?v=9`.
> - **Guard:** `dev/tests/test_delivery_receipt.py` is **45** — the new
>   `DeliveryRemainingActionTests`, `IarPicksADeliveryTests`,
>   `SecondIarTests` and `FullyDeliveredRowTests` pin the flags, the row `+`
>   and its five prefilled fields, the `Delivery:` label with no orphan
>   button, the missing static `required`, the date-only unlock, the route's
>   required P.O. Date, the disabled triple and the array-length guard. Suite
>   is **569 tests**.
> - **Verified 2026-11-26:** suite **569 OK**; in the live browser (Admin)
>   the DR row `+` opened the pre-filled modal (PR-2026-11-26-002, GAISANO,
>   PO-002, 2026-11-26, CETRIN JR) with the four delivered lines' id/qty/price
>   all disabled and only Teflon enabled; `acceptDelivery(3)` filled and
>   locked supplier / P.O. Reference / P.O. Date with the DR-2026-003 note;
>   forcing the no-date state left ONLY the P.O. Date editable (no `required`,
>   no `tabindex`, `is-locked` removed); console clean. A scripted POST proved
>   the mismatch refusal (no row written), a correct single-row POST created
>   DR-2026-004 (Teflon 2 × 400), and the app's own password-gated DELETE
>   removed it — 3 deliveries, 0 orphan items, Teflon back to 2 and PR-83
>   deliverable again. DR-2026-002 already carries IAR-2026-002 (Pending) in
>   the database.

> **START HERE (2026-11-20 — the IAR's Supplier / P.O. Reference / P.O. Date
> are LOCKED because they COPY the Delivery Receipt).** Owner request after
> reviewing the printed forms: the IAR repeats header facts the DR already
> recorded, so the acceptance sheet must not be able to rewrite them.
> - **Receive IAR (`#receive-form`, both sheets):** picking a DR fills the
>   three fields and locks them through `iarHeaderLockState()` in
>   `delivery_logic.js` (**`?v=8`** on both sheets; the two delivery
>   stylesheets are **`?v=2`**). They use `readonly`, never `disabled` —
>   disabled inputs are NOT submitted. `#receive-header-lock-note` names the
>   DR ("copied from DR-2026-001 …”). A fresh open, the legacy PR-direct
>   loader and both fetch-failure paths unlock/clear it, because a PR with no
>   DR still types these by hand.
> - **Complete IAR (`#complete-form`):** Supplier and P.O. Date are
>   statically `readonly` (P.O. Reference was already), all three carrying
>   `is-locked`, with `#complete-header-lock-note` — that modal only exists for
>   an IAR that already recorded them.
> - **The server is the authority, not just the browser.**
>   `create_delivery_action` re-reads the DR via
>   `get_delivery_receipt_details()` and overwrites supplier / PO reference /
>   PO date, so a crafted POST cannot make the IAR disagree with the DR. A DR
>   is not required to carry a P.O. Date, so a linked DR with none no longer
>   blocks acceptance (only the PR-direct path requires it).
>   `complete_delivery_action` IGNORES the posted copies and passes `None`,
>   letting `create_completion_delivery` re-read the original IAR.
> - **Skin:** `.iar-lock-note` + `input.is-locked` live in
>   `admin_delivery.css` / `staff_delivery.css`, token-first
>   (`var(--dk-lock-bg, #e9ecef)`, `--dk-surface-2`, `--dk-border`,
>   `--dk-muted`, `--dk-sky`), so `dark-theme.css` needed no new rules.
> - **Guard:** `dev/tests/test_delivery_receipt.py::IarHeaderLockTests` (6) pins
>   both notes, the static readonly pair, the lock/unlock calls, the route
>   override and the CSS tokens. Suite is **556 tests**.
> - **Verified 2026-11-20:** signed-in HTTP render on both roles shows the
>   notes and `delivery_logic.js?v=8` / `*_delivery.css?v=2`; in the live
>   browser the three fields flipped `readOnly false → true` when locked, the
>   note appeared with its text, unlock restored typing, dark fill measured
>   `rgb(15,32,48)`, light `#e9ecef`, and the readonly fields still appeared in
>   `FormData` (so the POST is intact).

> **START HERE (2026-11-15, last — the Delivery Receipt REMEMBERS what was
> typed, and it shares that memory with the IAR).** Owner request: the DR
> header boxes should offer what has already been typed; the DR and the IAR
> ask for the same things (supplier, P.O. reference, the person handling the
> goods) so they must draw on ONE saved list; and a repeat that differs only in
> capitalisation must not become a second choice ("Gaisano" vs "gaisano").
> - **The DR sheet was already wired; the DATA LAYER was not.** Both delivery
>   sheets carried `list=` + `data-remember=` (supplier / P.O. / receiving
>   staff) but `get_distinct_values()`'s allowlist knew only `iar`, `withdraw`
>   and `return`, so a value typed on a DR never came back. The allowlist now
>   carries `"delivery": ("supplier_name", "po_number", "received_by")`.
> - **`_clean_values()` is the de-duplication rule, and every feed runs
>   through it.** It trims, drops blanks, collapses case duplicates keeping
>   the FIRST spelling, alpha-sorts case-insensitively and caps at
>   `SUGGESTION_LIMIT` (100). `_union_values()` then merges several feeds into
>   one list with the same rule — that merge is the whole "share the saved
>   data" requirement. Never hand-merge two lists with `set()` again: that is
>   case-SENSITIVE and would put "Gaisano" and "gaisano" side by side.
> - **The shared feeds:** suppliers = `delivery.supplier_name` +
>   `iar.supplier_name`; P.O. references = `delivery.po_number` +
>   `iar.po_reference_number`; the name box (`inspected-options`, used by BOTH
>   the DR "Receiving staff" and the IAR "Inspected by") =
>   `delivery.received_by` + `iar.inspected_by`; departments = Withdraw +
>   Return; **purposes = withdraw line purposes + Return reasons**, and
>   **reasons = Return reasons + withdraw line purposes** (the owner's
>   "sometimes return and withdraw purpose is repeating"). The result is one
>   vocabulary per idea, in both directions.
> - **Units and sizes are remembered too.** `get_distinct_units()` now reads
>   `products.unit` + `pr_items.unit`, and the new `get_distinct_sizes()`
>   reads `products.size` + `pr_items.size`. Both keep the old starter hints
>   (`DEFAULT_UNITS` / `DEFAULT_SIZES`) so a fresh database still suggests
>   "pcs" / "A4", and the merge stops "PCS" appearing beside "pcs".
> - **The Products sheet lost its hard-coded lists.** `unitList` / `sizeList`
>   are now rendered from `existing_units` / `existing_sizes` (passed by both
>   product routes) and the two inputs carry `data-remember`. A unit typed
>   into the catalog appears in the PR row datalist and vice versa.
> - **PR rows now remember.** `pr_logic.js` (`?v=7` on both PR sheets) adds
>   `data-remember` to the fund, unit and size inputs, and a new
>   `<datalist id="size-options">` sits beside the unit/fund lists on both
>   sheets, fed by `existing_sizes`.
> - **The Return Slip needs no new column.** Its `reason` box already carried
>   `reason-options`; the sharing happens in the feed, so a purpose typed on an
>   RIS is offered when returning an item and a return reason is offered when
>   raising one. There is still no "purpose" field on Return — do not add one
>   without asking.
> - **Client half is unchanged and already correct:**
>   `ui_helpers.js` appends a typed value to its datalist on `change` only when
>   no existing option matches `toLowerCase()`, and it never writes back to the
>   input or validates. Keep it suggestion-only.
> - **Guard:** `dev/tests/test_suggestion_memory.py` (**36**) pins the clean/union
>   behaviour, the allowlist, every shared feed (each read from BOTH sources),
>   the DR/IAR/Return/Withdraw/Product/PR wiring on both roles, the client
>   helper's letter-only compare, CRLF hygiene and `pr_logic.js?v=7`.
>   `dev/tests/test_withdraw_purpose.py` now asserts the purpose↔reason pairing.
>   `dev/tests/test_dark_mode.py` expects `?v=7`. Suite is **550 tests** (16 were
>   added on 2026-11-20 for the database tools and the suggestion memory).
> - **Verified 2026-11-15:** suite **534 OK**; a live `test_client` render of
>   `/delivery` showed `supplier-options ['Gaisano']`,
>   `inspected-options ['Cetrin Jr']`, `poref-options ['PO-001']` — the two
>   stored DRs carry `Gaisano` twice and `received_by` as `Cetrin Jr` /
>   `Cetrin JR`, and both produced exactly ONE option each; `/admin/products`
>   and `/staff/products` rendered 14 units and 29 sizes from the catalog,
>   `/pr` rendered the same two lists plus `fund-source-options ['Fund 06']`;
>   a patched render proved `reason-options` and `purpose-options` receive the
>   same vocabulary and that the DR's three inputs all carry the shared
>   datalists.

> **START HERE (2026-11-15 — the Inventory Ledger's Product Code and Item Name
> columns stay visible while the table is PANNED SIDEWAYS).** Owner report:
> checking whether an item is out of stock forced a horizontal scroll, and the
> identity columns scrolled out of sight, so the reader lost track of which
> product the row was about. They asked for the horizontal twin of the sticky
> header. Only the two inventory ledgers carry it.
> - **A sticky `left` inset is IMPOSSIBLE under this contract.** The shared
>   table script pans with `transform: translateX()` on the `<table>` and the
>   wrapper is `overflow-x: clip` (a clip box is not a scrollport). A transform
>   moves paint, not layout, so `position: sticky; left: …` never engages. Do
>   not "simplify" the solution below back to sticky-left.
> - **The solution is a counter-transform on the first two cells.**
>   `table_sticky_scroll.js` publishes `--table-pan: Npx` on the host from the
>   CLIP branch of `setX()` (never the `scrollLeft` fallback), and
>   `.table-scroll-host[data-table-freeze] tbody td:nth-child(-n+2):not([colspan])`
>   carries `transform: translateX(var(--table-pan, 0px))`. The `thead th` pair
>   gets the same counter-transform and `z-index: 4`, so the frozen column
>   heads track their cells. Row cells sit at `z-index: 2`.
> - **Opt-in via `data-table-freeze` on the host** — both inventory sheets only
>   (`admin_inventory_dashboard.html`, `staff_inventory_dashboard.html`). Every
>   other module table is untouched, and a test fails if one opts in.
> - **The frozen cells must be OPAQUE**, because the moving columns pass
>   directly behind them. Tokens on the host: light `--freeze-bg: #f4f8fa` (≈ the
>   glass card surface) / `--freeze-bg-hover: #f8fcff`; dark `#12222f` /
>   `#193243` with `--freeze-edge` black. The hover rule
>   (`…tbody tr:hover td:nth-child(-n+2)…`, specificity 0,5,4) outranks the dark
>   layer's translucent `--dk-hover` tint (0,3,4), so a hovered row keeps a solid
>   seam. A `6px 0 8px -6px` inset shadow marks the pair as pinned.
> - **The empty-state row is excluded** via `:not([colspan])` — it spans every
>   column and must scroll as one.
> - **Under 760px the freeze is dropped** (`transform: none`,
>   `background-color: transparent`). Two frozen columns cannot be spared in a
>   phone-width viewport. Do not raise the UI `?v=` constants without bumping
>   that breakpoint's tests: `table_sticky.css` is now **`?v=3`** and
>   `table_sticky_scroll.js` **`?v=2`** on those two sheets only.
> - **Guard:** `dev/tests/test_table_sticky.py::FrozenColumnTests` (6) pins the
>   publish order inside the clip branch, the counter-translate selectors, the
>   absence of sticky-left, both themes' tokens, the `colspan` exclusion, the
>   phone breakpoint and the two-sheet opt-in. Suite is **497 tests**.
> - **Verified 2026-11-15:** headless Edge at 1400px — after a 287px pan the
>   code/name cells held x 337/454 while the Category column moved 680 → 393,
>   `--table-pan: 287px`, cell `matrix(1, 0, 0, 1, 287, 0)`, light fill
>   `rgb(244,248,250)`, `thead th` sticky at `top: 134px` with the sky header
>   fill; `elementFromPoint` on the PRD button still returned the button (the
>   pinned pair stays clickable); at `main.scrollTop = 900` the header pinned at
>   148px and the frozen cells stayed put; dark pass resolved cell `rgb(18,34,47)`
>   over card `rgba(17,30,44,0.92)` with hover token `#193243`. Hover itself was
>   checked at rule/token level only — headless Edge cannot synthesize
>   `:hover`, and the in-app browser runs at 746px where the freeze is
>   deliberately off.

> **START HERE (2026-11-14, last — the Audit Log KPI strip is FIVE cards, and
> every card FILTERS the table below it).** Owner report from a screenshot: four
> cards sat in a five-track grid leaving a dead slot, and the numbers were not
> clickable. Both are now answered by the same change.
> - **The fifth card is "Data Changes"** (`k-movement`, `badge-purple`), counting
>   the complement of the sign-in family: `SUM(action NOT LIKE 'auth.%')`.
>   `get_audit_summary()` therefore returns `{total, today, week, changes,
>   failed}` and the card reads `audit_kpi.changes`. Never shrink `.cards-grid`
>   to four columns for this page — the strip is the shared 5-card contract.
> - **Each card is `<a class="metric-card">` carrying its own filter:**
>   Total Events → `url_for('admin_audit_log')` · Today → `?period=today` ·
>   Last 7 Days → `?period=7d` · Data Changes → `?category=data` ·
>   Failed Sign-ins → `?event=failed`. The strip carries **NO selected
>   highlight** (owner call 2026-11-14: a bordered/"clicked" card broke the
>   uniformity with every other dashboard). Do not reintroduce `is-active`, a
>   ring or a border on the applied card — the funnel badge and the changed
>   rows are the feedback. Clicking a card applies ONLY its own filter (the
>   cards are absolute shortcuts, not additive), so clicking Today while
>   Failed Sign-ins is applied drops the sign-in narrowing by design; the
>   funnel panel is where filters are combined.
> - **`event` is a NEW allowlisted filter** (`crud_audit.EVENTS =
>   ("all","failed")`), threaded through `_audit_where()` →
>   `get_audit_rows()` / `get_audit_count()` → the route. `failed` adds
>   `action = %s` with the module constant `auth.login.failed`; any unknown word
>   degrades to `all`, so a hand-written URL can only narrow to a real slice.
>   The route validates it beside `period`/`category` and counts it in
>   `active_filter_count`.
> - **The filter panel keeps the card's choice:** the panel form carries
>   `<input type="hidden" name="event" value="{{ event }}">` next to the hidden
>   search field, so applying a period or a category does not silently drop the
>   Failed Sign-ins narrowing. The pager needed no change — it rebuilds from
>   `request.args`.
> - **Chrome:** `user_management.css` (both audit sheets and the Users page,
>   **`?v=4`**) gained `a.metric-card` (no underline, inherit colour, pointer)
>   and `.metric-badge.badge-purple`. That anchor reset is the ONLY card rule —
>   the cards render exactly like the dashboards' cards, border and shadow
>   included. `dark-theme.css` was NOT edited; its `badge-purple` override
>   already existed.
> - **Guard:** `dev/tests/test_audit_viewer.py` is now **26** — the five hrefs,
>   the ABSENCE of `is-active` (template and CSS), the hidden `event` field,
>   `EVENTS`, the `event="failed"` clause + unknown-word fallback, and
>   `changes` in the summary.
> - **Verified 2026-11-14:** suite **491 tests OK**; a Flask-`test_client`
>   probe with `per_page=0` matched the rendered row count to
>   `get_audit_rows()` for all five cards (all 745 · today 163 · 7d 426 ·
>   data 380 · failed 4) with no `is-active` anywhere, the
>   KPIs printing the same numbers, a combined `?category=data&period=7d`
>   intersecting to 212, pager links preserving `category=data`, and the
>   hidden field reading `failed`. Headless Edge at 1440px on the filtered
>   page: grid `200px ×5` in one row, leftover **0**, no page overflow, and
>   all five cards measuring the SAME border and shadow in BOTH themes
>   (light `rgba(255,255,255,0.85)`, dark `rgba(126,190,230,0.2)`), dark purple badge
>   `rgb(42,24,54)` / `rgb(211,164,238)`.

> **START HERE (2026-11-14, last — the Audit Log SPEAKS PLAIN ENGLISH, and the
> jargon moved into a collapsed "Technical details" block).** Owner report: the
> audit page was written for a developer ("Tech terms and the client is not
> familiar with this"); not every admin knows an endpoint name or a status code.
> - **Wording lives in the DATA LAYER** (`crud_audit.py`), so the full log and
>   the per-module Activity modal can never disagree:
>   `_AUDIT_ACTION_LABELS` (~45 entries) maps every live write endpoint to a
>   sentence — `admin_approve_user_action` → "Approved a user account",
>   `create_delivery_action` → "Recorded an inspection and acceptance report
>   (IAR)", `reports.export.csv` → "Downloaded a report as a spreadsheet".
>   `_action_label()` still auto-prettifies anything unmapped, and
>   `dev/tests/test_audit_viewer.py` fails if any live POST endpoint loses its
>   label. **Never put an endpoint name, HTTP verb or status code in a label.**
> - **`_status_label()` / `_status_tone()` turned the codes into words:**
>   2xx/3xx → **Done** (`badge-approved`), 4xx → **Blocked**
>   (`badge-pending`), 5xx → **Failed** (`badge-rejected`). The number is kept
>   in the cell's `title` and in `data-status`, never printed in the table.
> - **`_entity_label(entity, action)` is action-aware:** `delivery_id` renders
>   as "Delivery receipt" for DR events and "IAR" for IAR events, because the
>   one key names two documents.
> - **The table lost the IP column and renamed its headers:** `When | User |
>   Role | What happened | Record affected | Detail | Result | View`
>   (empty state `colspan="8"`), and the row button carries `data-result` (the
>   word) beside `data-action-raw` / `data-method` / `data-path` / `data-ip` /
>   `data-status`.
> - **The detail modal shows the plain fields first**, then
>   `<details id="ad-tech">` labelled "Technical details (for IT support)"
>   holding System action, Request type, Page address, IP address and Response
>   code. `audit_logic.js` forces the disclosure closed on every open, so it
>   never opens by itself. The trail stays forensically complete — the jargon
>   is hidden, not deleted.
> - **Search reaches the words on screen.** `_audit_where()` still matches
>   username/action/path/detail/entity_id/IP, and now also adds
>   `action = <key>` for every label containing the term (plus
>   `entity = <key>` via `_AUDIT_ENTITY_SEARCH_LABELS`, so "delivery receipt"
>   finds the DR rows). Both maps are module constants, so a request value only
>   ever reaches SQL as a parameter.
> - **Chrome:** `.audit-plain` (130px label column + value), `.audit-mono`,
>   `.audit-tech` / `> summary` now live in `static/css/user_management.css`,
>   loaded by both the audit and Users sheets at **`?v=4`** (was `?v=3`; see the
>   KPI-filter block above). The panels keep
>   inline `background:#f8fcff;border:...:#e2f0fb` because `dark-theme.css`
>   already remaps both literals — measured dark panel `rgb(15,32,48)`, labels
>   `rgb(159,180,196)`, values `rgb(219,230,239)`.
> - **The module Activity modal shares the wording** (`_module_audit_rows.html`:
>   "What happened" / "Record affected" / "Result", word badges via
>   `|default()` so legacy/fake rows still render). Staff rules are unchanged:
>   no IP cell, no `auth.%` rows.
> - **Verified 2026-11-14:** suite **487 tests OK**; live probe against MySQL —
>   every distinct action in `audit_log` renders a sentence (24 values), the
>   Admin page shows the plain modal + collapsed tech block and no IP header,
>   the `/audit/events?area=pr` fragment returns word badges, Staff still hides
>   IP, and searches for "purchase request" / "delivery receipt" / "signed in"
>   return rows while a nonsense term returns none. Headless Edge measured both
>   themes (grid `130px 480px`, no page overflow, `<details>` closed).

> **START HERE (2026-11-14, last — the Inventory Ledger gained a per-product
> Product History POP-UP and three clickable flow numbers).** Owner request:
> click a PRD code to see that product's Delivered / Withdrawn / Returned
> documents in a floating window that does NOT block the page, can be
> minimized to a docked pill, and survives a reload; click any of the three
> numbers to filter the list the way Returned already did.
> - **Delivered / Withdrawn / Returned are all FILTER LINKS now.** The flow
>   vocabulary is `flow=delivered|withdrawn|returned` (empty = every item);
>   `_inventory_flow(raw_flow, legacy_returned)` is the one resolver, so
>   `?returned=1` still works and an unknown word degrades to All.
>   `_INVENTORY_FLOWS` owns the chip/print labels ("Delivered items only" …).
>   `get_inventory_items(include_flow=True, flow_filter=…)` runs the same
>   grouped ledger query and drops rows whose `total_<flow>` is 0. The Product
>   filter panel now carries `name="flow"` (All / With deliveries / With
>   withdrawals / With returns) and NO `name="returned"`.
> - **The PRD code is a `<button class="prd-link">`, not a link.** It carries
>   `data-product-id`, `data-product-code` (`PRD-%03d`, the same 3-digit text
>   the cell shows) and `data-history-url`; the three numbers beside it are
>   `<a class="flow-link">` to `?flow=…`. `.returned-link` was renamed
>   `.flow-link` in both inventory sheets — do not reintroduce it.
> - **New endpoint `GET /inventory/product-history/<id>`**
>   (`inventory_product_history`): anonymous → **401 JSON**, non-Staff → 403,
>   unknown id → **404 JSON**, otherwise `{ok, product, tabs:{delivered,
>   withdrawn, returned}}` where each tab is `{rows, count, total}` and every
>   row carries `number`, `date`, `party`, `qty`, `status`, `doc_id`, `kind`
>   and a **Reports dossier URL** (`/reports/record?kind=…&id=…`). The data
>   layer is `crud_inventory.get_product_history()` — three reads over the
>   SAME signed `stock_movements` rows that feed the columns, joined to
>   `iar` / `withdraw` / `return` (+ `return_items` for the condition), so a
>   tab total ALWAYS equals the number that opened it. Only ledger entries
>   appear: a Pending document has not moved stock.
> - **The window is a POP-UP, not a modal.** `static/css/inventory_history.css`
>   + `static/js/inventory_history.js` (CSS `?v=2`, JS `?v=1`, both loaded by
>   both inventory sheets, JS between `theme.js` and `table_sticky_scroll.js`):
>   `.ih-win` is `position: fixed` at `z-index: 1200` (**never 9999** — no
>   backdrop, no focus trap, no `.modal-overlay`), 470px wide, draggable by
>   its header, and the page behind stays clickable. Measured in headless
>   Edge at 1414px: 470×511 at (920,120), right gap 24px, `elementFromPoint`
>   on a ledger row still returns the row button while the window is open.
> - **Tabs, dock and reload memory.** One window PER PRODUCT (`wins{}` keyed
>   by id — a second product opens a second window, staggered 26px), three
>   tabs with live counts, each row an `<a target="_blank" rel="noopener">`
>   so the dossier opens in a NEW browser tab. Minimize `&#8211;` hides the
>   window and adds a **dock pill at bottom-right** (`right/bottom: 18px`,
>   column-reverse, `.ih-pill` + `.ih-pill-x` to dismiss); the pill restores
>   the window with its tab intact. `sessionStorage["cpsc.invHistory"]`
>   persists `{id, code, url, left, top, tab, minimized}` per window, so a
>   reload re-opens them where they were. Escape closes the window that has
>   focus; resize re-clamps them into the viewport.
> - **All server text is written with `textContent`.** Only a STATIC markup
>   string uses `innerHTML`; rows are built with `createElement` and never
>   `innerHTML = data`, and no ES2015+ syntax is used (ES5 only, like every
>   other module script).
> - **The Returned tab's condition chip is token-first, and the SUFFIX
>   matters.** `.ih-chip-svc` reads `--dk-chip-ok-bg/-fg/-bd`;
>   `.ih-chip-unserv` reads `--dk-icon-bad-bg/-fg/-bd` (that family is defined
>   only in dark mode, so light mode takes the fallbacks). A wrong suffix
>   (`-text` / `-edge`, used on 2026-11-14) silently falls back to the LIGHT
>   value inside a dark window — that is how "Unserviceable" became grey on
>   dark navy and "Serviceable" green on green. Light: `#d4edda`/`#14532d`,
>   `#fdecea`/`#a12622`; dark: `#12331f`/`#7ee2a8`, `#3b1a1d`/`#ff9a9a`.
> - **Print carries the flow too:** `/inventory/print?flow=…` echoes
>   "Delivered items only" in its Filters line.
> - **Guard:** `dev/tests/test_inventory_history.py` (**31**: route guards and
>   payload, the three ledger reads and their sign conditions, the window
>   script's tabs/new-tab/dock/drag/Escape/persistence, no `innerHTML` of
>   server data, no arrow functions, the CSS contract — fixed, no backdrop,
>   z-index 1200, dark tokens, LF) and `dev/tests/test_inventory_flow.py` (**34**,
>   rewritten for `flow`): the resolver allowlist + legacy spelling, the row
>   drop, the three flow links, the four select options, chip/print/empty
>   states, and the PRD trigger tokens.
> - **Verified 2026-11-14:** suite **479 tests OK**;
>   `dev/maintenance/VERIFY_Product_History.py` → **83/83** (anonymous 401,
>   product filtered rows compared against SQL for all three flows, the
>   legacy spelling, bogus flow, print label, tab totals vs the ledger,
>   dossier URLs resolving, 404, staff parity, asset contracts);
>   `VERIFY_Inventory_Movements.py` 57/57 and `VERIFY_Reports.py` 164/164
>   still pass; live browser (Staff/Admin session): 21 PRD triggers, window
>   opened on PRD-069 with Delivered 7 / Withdrawn 14 / Returned 6, tab
>   switch rendered 14 rows at total 41, minimize produced the dock pill with
>   the tab remembered, a second product opened a second window, and a reload
>   restored both windows; dark mode resolved window `rgb(18,34,47)`, header
>   `rgb(23,41,58)`, text `rgb(219,230,239)`.

> **START HERE (2026-11-14, earlier — the Stock Inventory shows Delivered /
> Withdrawn / Returned, and RIS purpose sits on every item line).** The
> instructor's third feedback round; the design (including where buttons sit)
> was delegated to the build, so this shape is the approved one.
> - **Three flows came back to the ledger.** `get_inventory_items()` gained two
>   OPT-IN kwargs: `include_flow=True` (the columns) and `returned_only=True`
>   (the narrowing filter). `include_flow = bool(include_flow or
>   returned_only)`, so the dashboard snapshot and the PR/IAR picker keep their
>   old query when they never ask. ONE left join to `stock_movements sm` plus
>   `GROUP BY sm.product_id` yields all three: `delivered`
>   (`reference_type='IAR' AND quantity_change > 0`), `withdrawn`
>   (`'Withdrawal' AND quantity_change < 0`, NEGATED because the ledger is
>   signed) and `returned` (`IN ('Return','Return-Unserviceable')`), plus
>   `returned_unserv` for the muted note.
> - **Returned is both a number and a filter.** The product name and the
>   Returned cell both link to the role's inventory page at `?returned=1` —
>   no new route. The same key is an option in the existing Product filter
>   panel (`name="returned"`, All / Returned only), so URL and panel agree.
>   `active_filter_count` counts it, the funnel badge reports the RESULT rows,
>   an active-filter chip reads "Returned items only" with a Clear link that
>   also drops search/category/stock, and the empty-state `colspan` is 10.
> - **Unserviceable now restocks exactly like Serviceable** ("back to the
>   inventory no matter the status"). `create_return`'s auto-approve branch
>   and `approve_return` both credit `current_stock` and write a movement row;
>   only the label differs (`Return` / `Return-Unserviceable`), so the Register
>   and the movement history still tell them apart. The Returned cell prints
>   the total plus `(N unserv.)`.
> - **RIS purpose moved from the slip header to each item line.** Both withdraw
>   forms carry an eighth "Purpose *" column (`name="purpose[]"`, required per
>   row; a blank row blocks the save with a per-row flash), the header input is
>   GONE from both sheets and both JS files, and `withdraw_items.purpose
>   VARCHAR(255)` is added + backfilled from the header by
>   `dev/maintenance/ADD_WITHDRAW_ITEM_PURPOSE.py` (idempotent; `Database_Tables.py`
>   calls it too). `withdraw.purpose` is KEPT for history/print/reports and is
>   rewritten as the DISTINCT line purposes joined `" | "`; legacy
>   header-only callers still save because `_resolve_line_purposes` applies the
>   header to every line. The view modal, the print sheet (`.line-purpose`
>   under the description, official 6-column grid unchanged) and the details
>   JSON all read the line.
> - **Colours are token-first** (`var(--dk-…, <light hex>)`) in
>   `admin_inventory.css` / `staff_inventory.css` (`?v=2`), so both themes work
>   with no `dark-theme.css` edit and no `?v=14` bump.
> - **Guard:** `dev/tests/test_inventory_flow.py` (34 since the flow-filter pass)
>   and `dev/tests/test_withdraw_purpose.py` (33) pin the SQL arms, the opt-in
>   defaults, the four per-row keys, chip/Clear/print-link/colspan, the
>   10-column print sheet, the CSS block + tokens, both restock paths, and the
>   whole per-line purpose chain (resolver, data layer, routes, both sheets,
>   both JS files, print, migration).
> - **Verified 2026-11-14:** suite **442 tests OK**; a no-commit `Txn` probe
>   ran the real CRUD (create/update withdrawal, blank line refused,
>   all-Unserviceable return 324→325, mixed approve 325→327 and 108→109)
>   then rolled back (no `TXPROBE-%` rows, stock restored); an HTTP probe
>   proved the route forwards `purpose[]` per row and refuses a blank one;
>   both roles render the three flow headers and `returned=1` (21 → 3 rows),
>   the print sheet prints the filter label and three columns, and the Purpose
>   column shows on `/admin/withdraw` + `/staff/withdraw`.
> - **Known data caveat:** the 13 seeded `Return-Unserviceable` movements in
>   today's database pre-date the restock fix and carry `quantity_change = 0`,
>   so their `(N unserv.)` note is absent. A re-SEED (returns filed through
>   `create_return`, qty 1) writes `+qty` rows and the note appears. That is
>   history, not a defect — never rewrite movements to make it show.

> **START HERE (2026-11-14, last — the Staff dashboard now wears the Admin
> card contract EXACTLY).** Owner report: the two dashboards show the same
> stock data but the Staff sheet looked different, most visibly "the table has
> a white border" in dark mode. Root cause: the Staff sheet used its OWN classes
> (`.kpi-section`, `.table-scroll`, `.inventory-scroll`, `.table-wrap`,
> `.staff-duo-grid`, `.card-subtitle`) and `dark-theme.css` only themes
> `.scroll-panel`, so the Staff tables kept a light `#eef2f5` border.
> - **`staff_dashboard.html` now emits the Admin markup**, row for row:
>   `transparent-section` on all four `<section>`s, `.scroll-panel` for the
>   Watchlist, Top 10 and My Recent Activity tables, `data-table snapshot-table`
>   / `data-table activity-table`, `.snap-name` / `.act-time` / `.ref-cell`,
>   and the last row is `.analytics-grid.analytics-50-50` (Category + My Recent
>   Activity) instead of `.staff-duo-grid`. Every Staff binding is untouched
>   (`staffCategoryChart` etc., `data-yaxis-for`, `data-legend-for`,
>   `aria-controls`, the KPI loop, the bridge JSON).
> - **`staff_dashboard.css` (`?v=3`) is now a parity copy**: the Admin
>   `.scroll-panel` family verbatim, `.snapshot-table` / `.activity-table` /
>   `.snap-name` / `.act-time`, `.metric-value.asset-value` 19px, the Admin
>   dashed `.chart-empty` + 30px `.empty-icon`, `.analytics-50-50` with
>   `minmax(0,1fr)` tracks, and `.filter-group` / `.filter-group-title` (the
>   shared `filter_panel` macro emitted them but only the Admin sheet styled
>   them). The retired `.kpi-section`, `.table-scroll`, `.inventory-scroll`,
>   `.table-wrap` and `.staff-duo-grid` rules are DELETED — do not bring them
>   back.
> - **Guard:** `dev/tests/test_stock_dashboard.py::test_staff_rows_share_the_admin_card_markup`
>   pins the shared tokens and the absence of the retired ones;
>   `test_analytics_sections_stay_transparent` now expects **4** on Staff;
>   `dev/tests/test_table_sticky.py::StaffDashboardTests` parses
>   `.scroll-panel .data-table thead th` from the Staff CSS.
> - **Verified 2026-11-14:** suite **381 tests OK**; computed-style parity in
>   headless/virtual-time browsing, light AND dark — identical
>   `padding/gap/radius/border/padding` on `.dashboard-container`, row sections,
>   `.metric-card`, `.chart-box`, `.card-header`, `.card-count`, `.scroll-panel`
>   (dark border `rgb(29,52,72)`), `thead th` (dark `rgb(23,41,58)` on
>   `rgb(207,228,242)`), `tbody td` (dark border `rgb(29,52,72)`), the snapshot /
>   activity cell padding, the leader list and the filter panel. 3 scroll panels
>   on both sheets; zero `.table-scroll` / `.table-wrap` nodes on Staff.

> **START HERE (2026-11-14, later — BOTH DASHBOARDS ARE STOCK-FIRST, and the
> IAR nav entry reads "Delivery & IAR").** Owner decision: the dashboards
> should answer "what do I need to buy / what is moving", not "how are PRs
> doing". The PR-stage chart, the Withdrawn-only cards and the account-state
> donut are **removed from both dashboards**; the data still lives on the PR,
> Withdraw, Reports and Users pages. Do not re-add them without a new decision.
> - **Layout, both roles (Admin then Staff, identical shape):** five Stock
>   Health KPIs (Tracked Items · In Stock · Low Stock · Out of Stock · Asset
>   Value) → **Low Stock Watchlist (70) + Stock Status ring (30)** → **Stock In
>   vs Out (70) + Top 10 Items Used (30)** → **Category Breakdown (50) +
>   Recent Activity (50)**. Staff's activity card is "My Recent Activity" (the
>   only personal-scoped panel); Admin's is the filtered system ledger.
> - **One scope drives the period-bound cards:** `sf` (Stock Flow) drives the
>   In/Out chart **and** the Top 10 ranking beside it. Admin additionally
>   carries `act` (Recent Activity), which already had its own funnel. Each
>   panel receives the OTHER scope's `params` dict whole (`filter_panel('sf',
>   sf_scope, act_scope.params, year_options)` / `activity_filter_panel(act_scope,
>   sf_scope.params)`), because Jinja permits only ONE `**` expansion per
>   `url_for`. Never reintroduce route-side pre-merged `*_clear_params` dicts.
> - **New helpers live in `App.py` next to the old bucket helpers:**
>   `_stock_kpi_cards(summary)`, `_stock_flow_series(cur, start, end,
>   granularity)`, `_stock_watchlist(items, limit=8)`,
>   `_product_category_breakdown(items, limit=8)` and `_product_code(id)`.
>   `_stock_flow_series` reads the **signed** `stock_movements.quantity_change`
>   (IAR +, Withdrawal −, Return +, unserviceable Return 0), so one grouped
>   query yields both directions; it reuses `_admin_bucket_keys()` /
>   `_admin_bucket_labels()`. `_admin_period_series()` was deleted with the PR
>   chart — `_admin_period_counts()` stays (it is tested).
> - **Both KPI strips render the SAME list** (`{% for c in stock_kpis %}`), so
>   the two roles can never drift; only the card LINK differs per sheet. Queue
>   cards carry `stock_status` (`In Stock` / `Low Stock` / `Out of Stock`) and
>   drill into the role's inventory page; Tracked and Asset Value carry `""`.
> - **The watchlist is a table, not a chart** (code, item, category chip,
>   on-hand, reorder, shortfall, status). Out-of-stock rows sort first, then
>   biggest shortfall, so the list reads as a buying order. `watchlist_total`
>   is the FULL count, so the pill can say "8 of 14" when the list is capped.
> - **`dashboard_charts.js` was rewritten for three stock charts and serves
>   both pages** (`dashboard_charts.js?v=8`): `drawStockStatus(canvasId, cfg)`
>   (ring, `animation: false`, legend click moves the centre), `drawFlow(canvasId,
>   cfg)` (GROUPED bars — never stacked, green in / sky out, pinned y-axis rail,
>   HTML legend outside the scroll host) and `drawCategory(canvasId, cfg)`
>   (`indexAxis: 'y'`, product purple). `firstCanvas([...])` picks whichever id
>   exists, so neither template carries chart JS. The retired `drawPr` /
>   `drawUsers` / `drawWithdraw` and `STAGE_COLORS` are gone.
> - **The bridge shape changed** (`#dash-chart-data`): `{stockStatus:{labels,
>   values}, flow:{labels, series:[{name,data}]}, category:{labels, values}}`.
>   The ring's third state is "Out of Stock" (never a pending/rejected account
>   bucket), and a zero total ghosts all three slices with the centre reading
>   "Tracked" — an empty catalog still renders a deliberate chart.
> - **All four period-bound panels keep their empty states** (`{% if
>   flow_labels %}`, `{% if top_items %}`, `{% if watchlist %}`, `{% if
>   category_rows %}`), so a database with no transactions (21 zeroed products)
>   shows deliberate copy rather than a broken page. **The database currently
>   carries demo history again (2026-11-14, owner request)** — one month per
>   calendar month from Jan 2025 through the current month, no demo users —
>   so the empty states are what you see after UNSEED, not today.
> - **The pinned rail reads pixels with `getPixelForValue`, NEVER
>   `getPixelForTick` (fixed 2026-11-14).** Chart.js v4's
>   `getPixelForTick(index)` takes a tick INDEX, so passing the tick VALUE
>   returned `null` past the last index; `px.toFixed()` then threw and the rail
>   painted nothing. It only ever looked right on the clean slate, where the
>   ticks were `0, 1, 2` — the defect appeared the moment real data produced
>   `0, 20, 40 …`. The guard is
>   `typeof px !== 'number' || !isFinite(px)` because `isFinite(null)` is
>   **true**, so a bare `isFinite` would let the null through.
>   `dev/tests/test_stock_dashboard` pins the call, the guard and the absence of
>   the old one.
> - **Guard:** `dev/tests/test_stock_dashboard.py` (46 tests) pins the KPI keys/
>   tones/filters, the watchlist ordering + limit + skip rules, the category
>   math, the four flow granularities (including out-of-window and garbage
>   rows), both templates (CRLF, bridge-before-script, the three canvas ids,
>   absence of the old ids, one scroll chart, rail/legend targets, empty
>   states, `transparent-section`, and the Staff sheet sharing the Admin card
>   markup), the chart module (three drawers, retired
>   drawers absent, grouped-not-stacked, ring never animates, the rail's
>   pixel lookup), and the routes
>   (`default_period=DEFAULT_ADMIN_PERIOD` for Admin, `"All Time"` for Staff).
> - **Verified 2026-11-14 (live + dark + browser, seeded data):**
>   `python -m unittest discover -s dev\tests` → **380 tests OK** (335 + 45) at the
>   time of that pass; the later Staff-parity test brought it to **381**.
>   Both sheets serve `?v=8` and draw 8 rail ticks over 23 buckets; scrolling the
>   host pans the canvas 300px while the rail stays fixed; the dark rebuild
>   (`cpsc:themechange`) re-creates chart, rail and legend; Admin default
>   (This Year) reads 734 in / 84 out, Q3 2025 reads 100 / 26, and both roles
>   render the same watchlist (8 rows of 11 flagged), ring `[10,0,11]`, three
>   categories and five KPIs.

> **START HERE (2026-11-14 — Delivery Receipt shipped as a TAB, and the demo
> history was wiped).** The instructor's reintroduced Delivery step (PR →
> **DR** → IAR) is now usable end to end. Owner chose **no sidebar entry**:
> the DR lives as a **Deliveries tab inside the Delivery &amp; IAR page**
> (`/delivery?tab=dr`, the default; the nav entry and `<h1>` were renamed
> 2026-11-14, the route/function are still `receive_iar`). If the owner ever
> dislikes it, the
> fallback is a sidebar item — do not add one unprompted.
> - **Two tabs on both IAR sheets** (`admin_delivery_dashboard.html`,
>   `staff_delivery_dashboard.html`): `#iar-tab-btn-dr` (Deliveries, default)
>   and `#iar-tab-btn-iar`; panels `#iar-tab-dr` / `#iar-tab-iar`;
>   `switchIarTab()` is in `delivery_logic.js` and dispatches a synthetic
>   `resize` so the tab's sticky mirror re-measures. **Each tab has its own
>   `.table-scroll-mirror`** — two mirrors on one page is deliberate.
> - **Record Delivery** (`#dr-form` → `create_delivery_receipt_action`) picks a
>   dual-approved PR through the smart dropdown (`#dr-pr-select` hidden +
>   `#dr-pr-smart-search` + `.custom-dropdown-item` with `data-did`/`data-pid`,
>   `selectPRItem(el)`), loads `/delivery-receipt/remaining/<pr_id>` and caps
>   every line at the remaining qty. `POST /delivery-receipt/create` never
>   touches stock.
> - **Accept** on the Deliveries row (`acceptDelivery(id)`) switches to the
>   Acceptance tab, opens `#receive-form` and calls `loadDeliveryForIar(id)`:
>   it fetches `/delivery-receipt/details/<id>`, fills supplier / PO reference /
>   PO date, and renders rows into `#delivery-items-tbody` with
>   `max = delivered qty`. The IAR POST then stores `iar.delivery_id` and
>   `mark_delivery_receipt_received()`. **IAR approval remains the only stock
>   step.**
> - **`openReceiveModal()` clears supplier / PO ref / PO date first**, so a
>   fresh open never shows the previous delivery's header while the fetch is in
>   flight (fixed during verification; `delivery_logic.js` is `?v=7` and
>   `dev/tests/test_dark_mode.py` + `dev/tests/test_delivery_receipt.py` pin it).
> - **Two chain boundaries, both intentional:** (1) a PR that already has an
>   IAR is **not** offered for a DR (`LEFT JOIN iar … i.iar_id IS NULL` — the
>   one-IAR-per-PR rule wins), so a partially accepted delivery cannot receive a
>   follow-up DR; (2) the IAR **Complete** action credits the remainder with no
>   DR behind it. Present both as known limits, not bugs, unless the owner asks
>   for a partial-acceptance redesign.
> - **Demo history wiped 2026-11-14 at the owner's request.**
>   `dev/maintenance/PR_Delivery_Inventory_Withdraw_Return_Record_Clean.py` (now
>   starts with `delivery_items`, `delivery`) emptied every transaction table;
>   21 products were kept but zeroed + `is_active = 0`;
>   `dev/maintenance/UNSEED_Demo_Users.py --commit` (new; dry-run by default) removed
>   DemoStaff1 / DemoStaff2 / DemoPending / DemoRejected and left **5 real
>   accounts** (admin 1001, Staff 1002, Cj 1003, Roland 1006, BMM 1008,
>   AUTO_INCREMENT 1009). All dashboards and registers are legitimately empty —
>   that is the clean slate, not a break. Re-seeding goes through SEED only.
> - **Verified 2026-11-14:** `python -m unittest discover -s dev\tests` → **335
>   tests OK** (26 new in `dev/tests/test_delivery_receipt.py`); live browser
>   prefill (supplier/PO/date/IAR number, row `max`, price, total recalc,
>   over-delivery and over-acceptance refusals), a native POST created IAR 66 and
>   flipped DR 5 to Received, `/delivery` served `delivery_logic.js?v=7` on both
>   roles, and every Admin/Staff page returned 200 on the clean database.

> **START HERE (2026-11-13 — user-status flow + confirmation dialogs).** Owner
> request: approving or rejecting a sign-up now confirms first in a dialog, and
> the status model lost its double duty.
> - **The bell is UNCHANGED and deliberate.** It is a **pending-work total**,
>   not an unread counter (`crud_notifications._compute_counts()` sums the admin
>   approvals + PR director/procurement + IAR + withdraw + return + low-stock
>   queues). With seeded history it is effectively never zero — that is the
>   point, and the owner confirmed keeping it. Do not turn it into an
>   acknowledgeable badge without a new decision.
> - **`Approved_By` gained `3 = Deactivated`** (tinyint(1), no DDL). One action
>   per intent: Pending → Approve or Reject · Active → Deactivate · Rejected →
>   Approve · Deactivated → Activate. **Only Approve/Activate asks for the
>   admin password**; Reject and Deactivate are confirmation-only. The full
>   contract is in §3 "User account status = one action per intent".
> - **New:** `/admin/users/deactivate/<id>`, the 5th KPI card (Deactivated,
>   slate), the `Deactivated` filter bucket, the Status column, and two
>   body-level dialogs in `user_management.html` (`#user-status-modal` +
>   `#user-status-password-modal`) driven by `user_logic.js` (`?v=2`; the page
>   sheet is also `?v=2`). Data layer: `approve_user` / `reject_user` /
>   `deactivate_user` / `get_user_status` on one guarded helper.
> - **`dark-theme.css` moved to `?v=14`** (two new slate overrides:
>   `badge-deactivated`, `metric-badge.badge-slate`), and the new
>   `dev/tests/test_user_status.py` (33) pins the codes, the transitions, the
>   routes, the page chrome and the two dark rules.
> - **Verified 2026-11-13:** `python -m unittest discover -s dev\tests` → **295
>   tests OK**; a live walk through the Flask test client against MySQL ran
>   **44 checks, 0 failed** on two throwaway accounts (approve with no / wrong /
>   correct password, login blocked while pending and deactivated, deactivate →
>   activate, reject from pending, reject refused from Active/Deactivated with
>   the "use Deactivate / Activate instead" hint, replayed approve is a no-op,
>   self-deactivate refused, a Staff POST changes nothing, rows and KPI read
>   out correctly), both accounts deleted afterwards (9 users before and
>   after). Headless Edge at 1440px: 5 KPI columns, no page overflow, the
>   confirm box 520px dead-centre, `position: fixed` at z 9999, the password
>   step opening from the confirm with focus in the password field and Cancel
>   returning to it, and both themes measured (`badge-slate` light
>   `rgb(238,242,245)` → dark `rgb(26,42,55)`). Screenshots were unavailable in
>   the in-app browser; the probe used computed styles and rects.
> - **The live Waitress instance must be restarted** to serve the new templates
>   (Jinja caches them); static assets already pick up `?v=2` / `?v=14`.

> **START HERE (2026-11-06 — dark mode SHIPPED, all app sheets + auth pages).**
> Owner decisions: the toggle lives on the Settings page (Admin and Staff), the
> backdrop is the same CPSC photo under a dark veil, sky blue `#53c5f1` stays
> the accent. Scope is **26 app sheets (14 Admin + 12 Staff) + the
> login/sign-up page + forgot-password**; the Staff rollout shipped on the
> same day, so both roles and the auth pages share one per-browser
> preference. Only the print sheets and the error pages stay light.
> - **One switch per settings sheet:** `/admin/settings` and
>   `/staff/settings` → Appearance → Dark Mode, a real `role="switch"` button.
>   On the Admin sheet it sits **outside both settings `<form>`s**; on the
>   Staff sheet it sits **outside `profile-form` and `profile-photo-form`** —
>   so flipping it never arms a dirty save bar on either page. There is no
>   server-side setting — dark mode is per browser.
> - **Preference = `localStorage["cpsc.theme"]` (`"dark"` | `"light"`).** A tiny
>   inline bootstrap **in `<head>` (before first paint)** on every app and auth
>   template sets `data-theme="dark"` on `<html>` only when the stored value is
>   dark, so a fresh browser paints light with the attribute absent and no
>   flash. `theme.js` writes a literal `"light"` when the switch is turned off;
>   that value is inert because every dark rule is scoped to
>   `html[data-theme="dark"]`. Never add a second reader of the key — the
>   bootstrap and `theme.js` are the pair, and `theme.js` is the only writer.
> - **`static/css/dark-theme.css` is the whole layer, linked LAST in `<head>` of
>   all 26 app sheets AND the two auth pages** (`Loginpage.html`,
>   `forgot_password.html`), every one at `?v=14`. Every top-level selector is
>   scoped to `html[data-theme="dark"]`, so the file is inert when the attribute
>   is absent. It redefines the glass tokens (`--glass-*`,
>   `--glass-bg-mid: #0b1a27`, `--glass-header`) and introduces a `--dk-*`
>   vocabulary (`--dk-text`, `--dk-strong`, `--dk-muted`, `--dk-faint`,
>   `--dk-surface`, `--dk-surface-2`, `--dk-border`, `--dk-border-soft`,
>   `--dk-hover`, `--dk-sky` `#53c5f1`, `--dk-sky-text`, `--dk-green`,
>   `--dk-amber`, `--dk-red`, plus the JS-state tokens `--dk-lock-bg`,
>   `--dk-chip-ok-*`, `--dk-chip-partial-*`, `--dk-icon-ok-*`,
>   `--dk-icon-bad-*`). The six print sheets and the error pages **never link
>   it** — print stays ink on white and the error pages stay light, so do not
>   add the link there.
> - **Freeze-safety is unchanged:** `body::before` stays a plain always-painted
>   image (no filter, no opacity gate, no `bg-ready` class); only the `body::after`
>   veil darkens. `--glass-bg-mid` must equal the **actually rendered** backdrop
>   because the browser paints it behind the view-transition snapshots.
> - **`static/js/theme.js` is the only controller** (all 26 app sheets + the two
>   auth pages, where it loads after `auth.js`). It owns apply/persist, both
>   toggles' `aria-checked` and label, cross-tab sync via the `storage` event,
>   and the `cpsc:themechange` CustomEvent. On module sheets it is loaded
>   **immediately before `table_sticky_scroll.js`**, so the sticky table script
>   stays literally last before `</body>`. Never add a second place that writes
>   `localStorage["cpsc.theme"]`.
> - **Auth pages are themed by a scoped `.auth-page` section.** `body` carries
>   `class="auth-page"`; the rules darken `body`, `.container`/`.card`,
>   `.input-wrapper`/`.input-box`/`.fx21-field > input`, labels, hints,
>   `.forgot-pass`, `.back-link`, `.pw-meter` and the two alert bars (including
>   a `-webkit-autofill` inset so autofilled fields do not flash yellow). The
>   focused label uses `--dk-sky-text`, mirroring the page sheet's navy
>   `:focus-within`. `.info-section` and `.btn-primary` are deliberately NOT
>   themed — the sky banner/button is the approved accent. The page's own
>   `login.css`/`forgot_password.css` are untouched, so light mode is
>   byte-identical.
> - **The login skeleton has a dark variant.** `#skeleton-overlay`
>   (`--glass-bg-mid`), `.skeleton-sidebar`, `.skeleton-header` and the
>   `.skeleton-block` shimmer gradient are themed; the markup's inline
>   `background: #cbd5e1` blocks are already remapped to `#24384a` by the
>   attribute rule. The skeleton is server-armed by `?welcome=1` and removed
>   after 1200 ms — measure it with a cloned overlay or a network-throttled load,
>   not by hoping to catch it.
> - **Creation dialogs hover with the dashboard tint.** The page sheets carry a
>   bare `tr:hover td { background:#f8fcff }` that painted a white slab over the
>   row (hiding dark text) inside every add-record modal. The dark layer pins
>   `--dk-hover` on `html[data-theme="dark"] .modal-box tbody tr:hover td`,
>   `.compare-modal-body tbody tr:hover td` and `.item-table tbody tr:hover td`
>   (plus `.candidate-row:hover`). It outranks the bare rule by specificity
>   (0,4,2 vs 0,1,2); do not "simplify" it to a class-only selector.
> - **JS-assigned state colours must use `var(--dk-…, <light hex>)`.** A JS
>   `style.backgroundColor = '#e9ecef'` serialises to `rgb(233, 236, 239)`, so
>   the `[style*="background:#e9ecef"]` remaps can never match it. `pr_logic.js`
>   (`?v=6`: locked quantity/category fields, approve/reject confirm icon) and
>   `delivery_logic.js` (`?v=5`: partial/complete chip) now consume the tokens
>   with the original hex as fallback — dark updates live and light mode stays
>   pixel-identical. The same pattern applies to any future JS colour.
> - **Staff-only chips are pinned by name.** The Staff dashboard renders
>   `.card-subtitle`, `.status-available`, `.status-out`, `.status-delivered`,
>   `.status-returned` and `.type-pill`, which the Admin sheets never emit. All
>   six have explicit dark overrides in the layer (the neutral pills reuse the
>   dark chip tint, the status chips reuse the green/sky/red groups). A probe
>   across both dashboards found these were the last light slabs — a new
>   Staff-only chip class must be added to the sheet or it ships light.
> - **Charts follow the theme.** `dashboard_charts.js` (`?v=6` on BOTH
>   dashboards) exposes `isDark()` / `themePalette()` and destroys + rebuilds
>   every Chart.js instance on `cpsc:themechange`, so ticks, gridlines, the
>   donut centre and its ring edge re-colour instead of staying dark-on-dark.
> - **Print is always ink on white.** `dark-theme.css` ends with an `@media
>   print` block forcing white paper, `#111` text and `color-scheme: light`, so
>   a dark session never yields a grey printout or black PDF.
> - **Specificity traps, all fixed — re-read before touching the layer.**
>   (1) A base rule scoped by an **ID** beats any `html[data-theme="dark"]`
>   class rule: `#view-modal-content .fulfill-pct` is (1,1,0), so the dark
>   override must repeat the ID. (2) The page sheets carry a bare
>   `td { color:#333 }` (`admin_pr.css:205`), which beats a dark rule that does
>   not set `color` — `.item-table td` and `.audit-table td` must set `color`
>   explicitly, not just borders. (3) `.filter-group` inside the already-dark
>   filter panel paints its own `#fbfdfe` slab, so it needs its own override.
>   **Modal interiors are invisible to a page-level contrast sweep** — the
>   `.form-section-card` variants, `.custom-dropdown-list`/`-item`,
>   `.footer-total-display`, `.delivery-row-total`, `.stock-*`, `.audit-*`
>   and `.sm-*` interiors are pinned by name in the sheet and in tests.
> - **Inline notifications/warnings are remapped literal-by-literal.** The
>   detail dialogs and module JS emit light notice bars with inline colours.
>   The remap block covers info (`#f8fcff`, `#e8f4fd`), warning (`#fff8e1`,
>   `#fff3cd`, `#fffaf0`, `#fffaf2`, `#fff4e5`), success (`#e8f5e9`,
>   `#d4edda`) and danger (`#fdecea`, `#fdf2f2`, `#fdf6f6`, `#f8d7da`), and
>   each group sets background + border + `color !important`. White inline
>   surfaces (the Serviceable/Unserviceable selects) and `#ccc` input borders
>   are remapped too. **`#fdf6f6` (rejected PR) and `#fffaf0` (no IAR yet)
>   were the 2026-11-06 misses** — a new inline notice colour must be added
>   here or it ships as a light slab. The test
>   `test_every_literal_found_in_templates_and_js_is_remapped` pins the
>   literals currently in use.
> - **Guard:** `dev/tests/test_dark_mode.py` (44 tests) asserts the wiring on all 26
>   app sheets (stylesheet last, bootstrap in `<head>`, controller placement,
>   controller before `table_sticky_scroll.js`, CRLF), the exclusions (print
>   sheets and error pages never reference it; auth pages DO), the toggle
>   markup on both Settings sheets and its position outside every form, that
>   every top-level selector is scoped, the freeze-safety rules, the chart
>   palette on both dashboards, the auth surfaces, the skeleton variant, the
>   dialog-hover rules, the Staff-only chips, the JS `var()` tokens + script
>   cache-busts, the modal-interior overrides and a single `?v=14` across all
>   28 templates that load the layer.
> - **Verified 2026-11-06:** `python -m unittest discover -s dev\tests` → **260
>   tests OK**; `VERIFY_Reports` 164/164, `VERIFY_Inventory_Movements` 57/57,
>   `VERIFY_Settings_Profile` 52/52 (DB row + avatar bytes restored). Live:
>   dark persists across reload (`data-theme="dark"`, `aria-checked=true`),
>   toggling back sets `localStorage="light"` and the layer goes inert, and
>   neither settings save bar moves. Both roles share one preference: a dark
>   Staff session opens `/login`, `/forgot_password` and the Admin sheets dark,
>   and vice versa. The full Staff surface was probed for light slabs —
>   dashboard, PR/IAR/Withdraw/Return lists plus their creation and detail
>   modals, inventory plus the stock-movements modal, products, Staff settings,
>   the reports hub/registers/filter panel/audit modal/dossier/comparative and
>   the login skeleton — and returned 0 unintended light surfaces; the login
>   and forgot-password pages resolved dark (card `#12222f`, inputs `#0f2030`,
>   muted labels `#9fb4c4`, focus label `#7fd3f5`, sky banner/button still
>   `#53c5f1`) with `dark-theme.css?v=12` last; the skeleton probe resolved
>   overlay `#0b1a27`, dark glass sidebar/header and the dark shimmer gradient;
>   the creation modals contained no non-accent light surfaces, and the CSSOM
>   confirmed the dark dialog hover rule wins.

> **START HERE (2026-11-03 feature pass — fulfilment, audit viewer, CSV,
> activity filter).** Everything the owner approved on 2026-11-02 is shipped.
> - **Per-PR fulfilment is always on for fully approved PRs.** The View modal
>   renders the Requested/Delivered/Outstanding/% table whenever
>   `status = Approved` AND `po_status = Approved`, even at zero delivered
>   (amber "No IAR received yet" note + every line outstanding), so a stalled
>   PR is visible. Rejected PRs get a closed-history note; anything not fully
>   approved keeps the quiet "will appear once fully approved" note. Logic is
>   in `openViewModal` in `static/js/pr_logic.js` (`?v=5`); no backend change.
> - **Audit Log viewer is live at `/admin/audit`** (`admin_audit_log`), and is
>   now a dedicated **Audit Log** entry in the Admin sidebar on all 14 Admin
>   sheets (active only on the audit page itself). It is also the target of the
>   per-module modal footer's "Open full audit log" link (Admin only). The
>   Users-page toolbar trigger was **removed on 2026-11-03** at the owner's
>   request — `/admin/users` has no audit modal any more. Read-only: it filters
>   and pages the append-only `audit_log`, never writes. Filters are an
>   allowlist —
>   `period` ∈ `all·today·7d·30d`, `category` ∈ `all·auth·data`; unknown values
>   degrade to `all`. `crud_audit.get_audit_rows()` / `get_audit_summary()` add
>   friendly `action_label`/`entity_label` values and never raise. The page
>   uses the standard KPI strip, sticky table and a body-level detail modal
>   (`audit_logic.js`). Tests: `dev/tests/test_audit_viewer.py` (15).
> - **CSV export on all six registers** — `GET /reports/<kind>/export`
>   (`reports_register_export`), built from the SAME `_report_context(kind,
>   paginate_rows=False)` as the screen and print sheet, so exports are the
>   full filtered set, never the visible page. `core/report_csv.py` writes UTF-8
>   BOM + CRLF, formats money/int/qty/date/status, and guards formula
>   injection in TEXT cells only (`= + - @ TAB CR` → leading apostrophe;
>   numbers stay numeric). The button (`#i-download`) sits before Print on
>   both register templates. Each download records
>   `reports.export.csv` explicitly because exports are GETs. Tests:
>   `dev/tests/test_report_csv.py` (18).
> - **Recent Activity on the admin dashboard has its own filter** —
>   `act_period` (`today` default · `7d` · `30d` · `all`) and `act_type`
>   (`all` · `pr` · `iar` · `withdraw` · `return`). The route builds the UNION
>   from an allowlisted branch table (`_ADMIN_ACT_BRANCHES`) with a static
>   date predicate per period, so no request value reaches SQL. The card pill
>   names the active window/type and the empty state explains a filtered miss.
>   Its funnel is a THIRD script-placed panel (`activity_filter_panel`), and
>   all three panels carry each other's values as hidden fields. Jinja permits
>   only ONE `**` expansion per call, so the route passes pre-merged
>   `pr_clear_params` / `wd_clear_params` / `act_clear_params` for the Clear
>   links — never reintroduce two `**`s in one `url_for`.
> - **Product save flashes use the system wording:** `Product '…' saved.` /
>   `Product PRD-… saved.` (`App.py`, add and edit routes). No exclamation
>   marks, matching `User USR-… saved.`
> - **Verified 2026-11-03:** `python -m unittest discover -s dev\tests` → **205
>   tests OK** (182 + 23 module-audit); `VERIFY_Reports` 164/164,
>   `VERIFY_Inventory_Movements` 57/57, `VERIFY_Settings_Profile` 52/52
>   against the running app. Live-checked:
>   `/admin/audit` (85 events, KPI strip, detail modal), all six CSV downloads
>   (BOM, filename, rows) for Admin and Staff, every activity-filter state
>   (default today, 7d, 30d, all, per type, bogus → defaults, filtered empty
>   state), and the per-module audit modal on both roles (see the block below).
> - **Dark mode was the last item and shipped on 2026-11-06** (all 26 app
>   sheets + login/sign-up/forgot-password; the Staff rollout followed the
>   Admin pass the same day; see the top START HERE block).

> **START HERE (2026-11-03, per-module audit modal).** The audit trail is now
> readable **inside every working module**, for BOTH roles, without leaving
> the page. Owner decisions: "all the working module pages" (dashboards/chart
> pages excluded), and Staff see "the same rows as admin without the IP and
> sign-in/password events". The earlier idea of persisting an open modal across
> navigation was **retracted** and must not be built — the modal is opened and
> closed in place.
> - **One engine, one endpoint.** `crud_audit.AUDIT_AREAS` maps each module to
>   its audit rows by `path` (`path = X OR path LIKE 'X/%'` — a bare prefix
>   LIKE would let `/pr` capture `/products`). `GET /audit/events?area=&period=`
>   (`audit_events_fragment`) returns JSON `{ok, html, count, shown, label,
>   period, limit}`; anonymous → **401 JSON**, unknown area → **400**, unknown
>   period → `all`. The body HTML comes from `_module_audit_rows.html`; the
>   modal shell is `_module_audit_modal.html`.
> - **Areas:** `pr` (`/pr`, `/admin/pr`, `/po`, `/admin/po`, `/reports/pr`) ·
>   `iar` (`/delivery`, `/reports/iar`) · `withdraw` · `return` · `inventory`
>   (`/inventory`, `/reports/inventory`, `/reports/stock-movement`, PLUS the
>   four stock-moving approvals `approve_delivery_action` /
>   `complete_delivery_action` / `approve_withdrawal_action` /
>   `approve_return_action`, because no write route lives under `/inventory`) ·
>   `product`. **`users` is deliberately not an area (2026-11-03):** the Users
>   page has no audit trigger, its trail is read on the full log, and the
>   fragment answers `area=users` with **400** so Staff cannot read
>   admin user-management events by crafting the URL. The two register
>   templates pass `audit_area` from
>   `_report_context`, so a register reads the same trail as the working page
>   it summarises; `stock-movement` belongs to Inventory.
> - **Role rules are enforced in the data layer.** `get_audit_rows(...,
>   hide_auth=True)` adds `action NOT LIKE 'auth.%'`, and the endpoint never
>   selects/renders `ip` for a non-Admin. Both roles see the same module rows.
>   The staff sheet has no "Open full audit log" link; Admin does (footer).
> - **The modal shows the newest 50** (`_MODULE_AUDIT_LIMIT`) and reports the
>   true total via `get_audit_count()`, with "Showing the latest 50 of N.".
>   Period is re-selectable (All time default · Today · Last 7/30 days) and
>   refetches. It refetches on every open; nothing is cached or persisted.
> - **Chrome is self-contained** (`static/css/module_audit.css`,
>   `static/js/module_audit.js`, CSS `?v=4`): body-level fixed overlay at
>   z-index 9999 shown by `.open`, `.audit-modal-body` is the scrollport and
>   `.audit-table thead th` is `position: sticky; top: 0` inside it. Close =
>   footer button, Escape or backdrop. Server error text is written with
>   `textContent`; only the pre-escaped Jinja fragment uses `innerHTML`.
> - **The table is fixed-layout with a colgroup.** The module page sheets carry
>   a bare `td { white-space: nowrap }` rule, so `_module_audit_rows.html` sets
>   `white-space: normal` + `overflow-wrap: anywhere` on `.audit-table td` and
>   gives each column a percentage `<col>`. Without that reset the long Detail
>   string painted straight across the IP column (the 2026-11-03 "cramped"
>   report). Keep the fixed layout; an auto-layout table lets content re-widen
>   the columns and the overlap returns.
> - **Wiring (14 templates):** the 12 module pages (Admin `/pr`, `/delivery`,
>   `/admin/withdraw`, `/admin/returns`, `/admin/inventory`, `/admin/products`;
>   Staff PR, IAR, Withdraw, Return, Inventory, Products) and both report
>   registers. The button is `.btn-action.btn-audit` (`#i-clock`) at the start
>   of `.filter-controls`. The include + `module_audit.js` sit **before**
>   `table_sticky_scroll.js`, which the sticky-table contract keeps last.
>   `/admin/users` is the deliberate exception — no trigger, no include.
>   Tests: `dev/tests/test_module_audit.py` (23).

> **START HERE (2026-11-02 security & deployment hardening).** C1–C3 + H2–H5
> from the deployability review are shipped. H1 (self-service Admin
> registration) is deliberately NOT changed — the owner wants it, and the
> admin-approval gate is the control.
> - **Session secret lives in `instance/secret_key`, not in `App.py`.**
>   `_load_secret_key()` prefers `FLASK_SECRET_KEY`, else reads/creates the
>   file (48-byte `token_urlsafe`, `0600`), else falls back to an ephemeral key
>   with a console warning. `instance/` is gitignored. **Deleting the file
>   logs everyone out** — that is the rotation procedure, and it is safe
>   because sessions are the only thing it protects. Cookies are now
>   `HttpOnly`, `SameSite=Lax`, 12-hour lifetime; `SESSION_COOKIE_SECURE=1` is
>   opt-in and MUST only be set behind HTTPS (otherwise login appears to work
>   but the cookie is dropped).
> - **Passwords are hashed (scrypt via `generate_password_hash`).** The column
>   was widened to `VARCHAR(255)` by `ensure_password_column_capacity()` and
>   every legacy plaintext row is upgraded by `migrate_plaintext_passwords()`
>   on startup (idempotent). `_password_matches()` still accepts a plaintext
>   row and re-hashes it on the next successful login, but **never re-introduce
>   plaintext for new writes**. Demo logins are unchanged: admin / Staff / Cj,
>   password `123`. `login_user()` now selects by `BINARY username` and checks
>   the password **before** the approval flag, so the two failure modes are
>   distinguishable in code (and the message shown is still generic).
> - **CSRF is enforced by a same-origin Origin/Referer guard**
>   (`before_request`, POST/PUT/PATCH/DELETE). Requests carrying NEITHER header
>   are allowed on purpose: that is what the stdlib verifiers and curl send, and
>   blocking them would break the whole test suite without adding browser
>   protection. Every `redirect(request.referrer or …)` is now `_back(...)`,
>   which only follows a same-origin URL (open-redirect fix).
> - **Rate limiting is in-process** (`_THROTTLE_RULES`): login 5 failures per
>   5 minutes → 5-minute lockout; password reset 5 failures per 15 minutes.
>   Keys are `scope + client IP`, state is a thread-safe dict with
>   `time.monotonic()`. A successful login resets the counter. **Restarting the
>   process clears state**, and multiple *processes* would not share it
>   (Waitress threads do). `X-Forwarded-For` is deliberately not trusted.
> - **List pages and registers are paginated on the SCREEN only**
>   (`core/pagination.py`, `Templates/_pager.html`, 25/50/100/All, default 50).
>   Queries still return the full filtered set, so KPI cards, totals, badge
>   counts and every print sheet stay exact — **never push `LIMIT` into the
>   query or the dashboard numbers and paper will disagree**. `per_page=0`
>   means All. Pager links rebuild `request.path` + all current args, so
>   filters survive paging. Any new list route must unpack `(rows, pager)` and
>   pass `pager=pager`; the badge pattern is
>   `{% if pager and pager.total %}{{ pager.total }}{% endif %}`. Registers use
>   `total_rows` for the "N records" pill because `rows` is the page.
> - **Production run = `python scripts\run_production.py`** (Waitress, `HOST`/`PORT`/
>   `WAITRESS_THREADS`, default `127.0.0.1:5000`, `Server: CPSC Inventory`).
>   `python App.py` stays for the local demo and never enables the debugger
>   unless `FLASK_DEBUG=1`. Waitress is in `requirements.txt` (along with
>   Pillow, which the avatar pipeline always needed).
> - **The app now connects as `cpsc_app`, not root.** `core/db.py` resolves
>   `DB_*` env vars → `instance/db_config.json` → XAMPP defaults. The file is
>   written by `python dev/maintenance/SETUP_APP_DB_USER.py` (random password, grants
>   `SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES` on the
>   one database, no DROP/GRANT/FILE/SUPER). `--revert` removes the file and
>   drops the user. Maintenance scripts (`Database_Cleanup.py`,
>   `Database_Tables.py`, the clean/seed scripts) still connect as root — that
>   is intentional. **`core/db.py` reads the file at import, so restart after
>   provisioning or reverting.**
> - **`mysql.db` (the grant table) was found crashed on 2026-11-02** —
>   MariaDB renamed the bad data file to `db.MAD-261102225106.BAK` and rebuilt
>   the table during the failed `GRANT`; `CHECK TABLE` then reported OK and
>   the three existing db-level rows survived. Backups of the old and new
>   files sit in `%TEMP%\opencode\mysql_db_backup_20261102\`. If a GRANT ever
>   fails with errno 1034 again, check that table first and back it up before
>   repairing — do not hand-edit `mysql.*`.
> - **Header chrome is shared by contract, not by copy (2026-11-02).** Two
>   pieces broke on the Settings sheets because those two files were written
>   last and missed wiring the other 23 already had:
>   (1) the bell — `/admin/settings` and `/staff/settings` rendered the
>   `.notif-bell`/`.notif-panel` markup but never loaded `filter-panel.js`, so
>   the panel could not open. **Every sheet that renders a bell must load
>   `js/filter-panel.js`** (it owns `toggleNotif` / `bindNotifs`); there are no
>   exceptions and `dev/tests/test_header_nav.py` now fails if one appears.
>   (2) the avatar — the header `.user-avatar` is now wrapped in
>   `<a class="user-avatar-link">` on **all 25 app sheets** (Admin → 
>   `admin_settings`, Staff → `staff_settings`), with the link carrying
>   `display:inline-flex`, `border-radius:50%` and `flex:0 0 auto` inline so
>   the 40px circle and the header geometry are unchanged. The inner `<div>`
>   is untouched, so `object-fit: cover` and the initials fallback still work.
>   Keep exactly ONE link per sheet — the test asserts the count, because a
>   second one would nest the avatar.
> - **Verified 2026-11-02:** unit suite 104 tests OK (87 + 11 pagination
>   contract + 2 custom-range toggle + 4 header-chrome tests);
>   `VERIFY_Reports` 164/164, `VERIFY_Inventory_Movements` 57/57,
>   `VERIFY_Settings_Profile` 52/52 — the
>   last two run against the app while it connected as `cpsc_app`, so the
>   limited grants cover every write path. Waitress re-checked with an admin
>   and a staff login (`Server: CPSC Inventory`). Bell + avatar were measured
>   in headless Edge on both settings sheets (panel opens with 7 admin / 6
>   staff rows, `aria-expanded=true`, closes on outside click; link and avatar
>   both 40×40 with `cursor:pointer`).

> **START HERE (2026-11-02 medium hardening pass).** **M1–M8 + M10 shipped;
> M9 is deliberately NOT implemented** (owner decision: reset-without-OTP stays
> as it is; the 6-character minimum was SUPERSEDED 2026-12-08 by the shared
> 12-character + 5-class policy — see the top block). H1 is still deliberately
> untouched.
> - **M1 — status transitions are guarded in the data layer, not the view.**
>   `set_pr_status()` only accepts `Approved`/`Rejected` and its UPDATE carries
>   `AND status = 'Pending'`, so a replayed `POST /admin/pr/reject/<id>` on an
>   already-approved PR returns 302 but changes nothing and rolls back.
>   `set_po_status()` is intentionally still reversible between Approved and
>   Rejected (Admin correction), and it too requires `status='Approved'`.
>   **Any new status writer must follow this shape** — validate the target,
>   put the current state in the WHERE, treat `rowcount == 0` as a refusal.
> - **M2/M3 — indexes live in `dev/maintenance/ADD_PERFORMANCE_INDEXES.py`, not in a
>   hand-written ALTER.** It connects as the app user, reads
>   `information_schema.STATISTICS`, skips anything already covered (by name
>   or by a matching leading column), and adds **8 indexes** including
>   `uq_users_username` (UNIQUE). It **refuses the unique index and changes
>   nothing** if duplicate usernames exist — print-and-stop, never a partial
>   migration. `Contact_Number` is left NON-unique on purpose (households share
>   numbers). Re-running is a no-op, so it is safe in setup docs.
> - **M4 — one connection pool + a bell-count cache.**
>   `db.get_db_connection()` returns a pooled connection
>   (`MySQLConnectionPool`, `pool_reset_session=True`, `DB_POOL_SIZE` default
>   10) and falls back to a plain connection on `PoolError`; `conn.close()`
>   still means "return to pool", so **no caller changed**. `DB_POOL_DISABLED=1`
>   forces the old direct path. `get_notification_counts(role)` is a TTL cache
>   (`NOTIF_CACHE_SECONDS`, default 10, `0` disables) over `_compute_counts`;
>   DB failures return `None` and are **never cached** (a blip cannot stick),
>   and callers get deep copies so they cannot mutate the cache. Every
>   state-changing request clears it in the audit hook below.
> - **M5 — rotating logs + an append-only audit trail.**
>   `logging_setup.configure_logging()` is idempotent and puts **two** handlers
>   on the ROOT logger: a `StreamHandler` to stderr and the rotating
>   `logs/app.log` (2 MB × 5, `LOG_LEVEL`). Flask sees the level handler on root
>   and skips its own duplicate stderr handler; records print once and land in
>   the file once. **The console handler is load-bearing:** Werkzeug's `_log()`
>   adds its own stderr handler only when no ancestor has a level handler, so a
>   file-only root setup silenced the `* Running on http://127.0.0.1:5000`
>   banner (fixed 2026-11-02 — that was the "no localhost anymore" report).
>   `mysql.connector` is pinned to WARNING because it logs every auth plugin on
>   each pooled connect. `logs/` is gitignored.
>   `crud_audit.record_event()` writes to `audit_log` (created by
>   `ensure_audit_table()` at startup) and is **best-effort — it never raises**;
>   a failed audit write must not fail the user's request. A generic
>   `after_request` records every POST/PUT/PATCH/DELETE except
>   `login`/`logout`/`static`, and the auth flow records its own
>   `auth.login.success` / `auth.login.failed` / `auth.login.throttled` /
>   `auth.logout` (logout records BEFORE `session.clear()`). **Never make the
>   audit hook raise** and never put credentials in `detail`.
> - **M6 — real error pages, and `safe_render_template` only forgives a
>   missing template.** 403/404/500 render `Templates/errors/error_page.html`
>   (self-contained, no sprites); 500 logs with `exc_info=True`.
>   `safe_render_template` now catches **only** `TemplateNotFound` (INFO) and
>   falls back to the basename — a Jinja error inside the template must surface
>   as a 500, not be swallowed into a blank page.
> - **M7 was already in place** and is unchanged: HttpOnly / SameSite=Lax /
>   12-hour lifetime, `session.clear()` before login, `session.permanent=True`.
> - **M8 — server messages are escaped before they touch markup.**
>   `data.error` is written with `textContent` or through `escHtml()` in the six
>   module scripts (PR, IAR, Withdraw, Return × both roles). Grep for
>   `innerHTML.*data.error` must stay empty; a new detail endpoint that returns
>   user-influenced text follows the same rule.
> - **M10 — one `after_request` owns the security headers:** CSP
>   (`'self'` + `'unsafe-inline'`, fonts/img data:, `frame-ancestors 'self'`),
>   `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`,
>   `Referrer-Policy: strict-origin-when-cross-origin`,
>   `Permissions-Policy`. Waitress/dev both hide the server version
>   (`WSGIRequestHandler.version_string`). Headers use `setdefault`, so a
>   route can tighten but never silently drop one.
> - **Verified 2026-11-02:** `python -m unittest discover -s dev\tests` — **132
>   tests OK** (`dev/tests/test_medium_hardening.py` adds 28: PR status guard,
>   index-migration safety, bell cache hit/role/TTL/clear/no-cache-on-failure,
>   pool config, error pages, headers, audit trail, JS escaping);
>   `VERIFY_Reports` 164/164, `VERIFY_Inventory_Movements` 57/57,
>   `VERIFY_Settings_Profile` 52/52. Live: M1 replay on an approved PR left it
>   Approved and audited; the 8 indexes exist and re-running reports all
>   present; a pooled query works; audit rows for login success/failure and a PR
>   action; branded 500/404/403; `python scripts\run_production.py` answers
>   `Server: CPSC Inventory` with all five headers.
> - **Operator step NOT automated:** XAMPP's `my.ini` still sets
>   `innodb_buffer_pool_size = 16M`. Raising it needs a MariaDB restart and is
>   left to the operator — nothing in the app or the migration touches `my.ini`.

> **START HERE (2026-11-02 handover, sticky record tables everywhere).**
> - **The Reports table contract is now system-wide.** `static/css/table_sticky.css`
>   + `static/js/table_sticky_scroll.js` (both `?v=1`) give every module list
>   the same two behaviours the reports registers had: the `<thead>` pins
>   while the page scrolls, and a sticky mirror bar ABOVE the table is the
>   only horizontal control for long rows.
> - **Applied to all 13 module templates** — admin `/pr`, `/delivery`,
>   `/withdraw`, `/returns`, `/inventory`, `/admin/products`, `/admin/users`
>   and staff `/pr`, `/delivery`, `/staff/inventory`, `/staff/withdraw`,
>   `/staff/returns`, `/staff/products`. Each table is wrapped in
>   `<div class="table-scroll-host" data-table-scroll>` with a
>   `.table-scroll-mirror` directly above it, and its card carries
>   `table-scroll-card`.
> - **Why the wrapper:** `.table-card` used to own `overflow-x: auto`, which
>   made it the sticky ancestor and buried the header. The card is now
>   `overflow: visible`; the wrapper is `overflow-x: clip; overflow-y: visible`
>   (a clip box is not a scrollport), so `thead th` sticks to `.main-wrapper`
>   and the table is panned with `translateX` from the mirror. `@supports not
>   (overflow: clip)` keeps a `scrollLeft` fallback.
> - **Add-record modals need no wrapper.** `.pr-modal-body`,
>   `.delivery-modal-body` and `.pr-modal-large .modal-body` are already
>   scrollports, so CSS alone pins the item-table header (`top: 0`). Covers
>   PR create/edit, IAR, Withdraw and Return line tables.
> - **The Staff dashboard snapshot panel** scrolls internally and had no
>   sticky header; `staff_dashboard.css` now pins `.scroll-panel .data-table
>   thead th` to `top: 0` — the SAME rule the admin dashboard uses. (It used
>   to pin `.table-scroll .data-table thead th`; that class was retired on
>   2026-11-14 when the Staff sheet adopted the Admin card contract — see the
>   Staff-parity block at the top.)
> - **Measured live (headless Edge, 1100×800):** `/admin/inventory` computed
>   `card overflowX: visible`, `host overflowX: clip`, mirror `is-active` at
>   16px, `--table-sticky-top: 114px`; after `main.scrollTop = 900` the header
>   pinned at 80px, mirror at 84px, thead at 108px (header → bar → header, no
>   overlap); the mirror applied `translateX(-260px)`. PR modal: 19 rows,
>   thead pinned at 0 after 500px of body scroll. Withdraw modal: 17 rows,
   same. Staff page: zero page overflow. Covered by
>   `dev/tests/test_table_sticky.py` (18 tests); suite is now **87 tests**.
> - **The mirror fires on real scroll events.** Under headless virtual time a
>   programmatic `mirror.scrollLeft` did not dispatch `scroll`, so the probe
>   dispatches one explicitly — a real drag/wheel always fires it. Do not
>   "fix" this by driving the transform from a timer.

> **START HERE (2026-11-02 handover, Reports module).**
> - **`/reports` is a real hub now** (never a bare redirect — it only resumes
>   a remembered report, see the state bullet below). Grouped card grid
>   (Transaction Registers · Stock Reports · Performance) plus a Record Lookup
>   box. Routes: `/reports`, `/reports/<kind>`, `/reports/<kind>/print`,
>   `/reports/record?q=…`. `/admin/reports/comparative`,
>   `/reports/comparative` and `/reports/comparative/print` still resolve
>   unchanged, because Werkzeug ranks static rules above the `<kind>`
>   converter — a route-map test locks that in. (The comparative *pages* did
>   gain the compare modal on 2026-11-02; their routes and filters did not.)
> - **One registry owns every report.** `core/report_specs.py` declares columns,
>   totals, summary strip, filters, empty state and the **period resolver**;
>   the screen, the shared print sheet and the unit tests all read it. Six
>   kinds: `pr`, `iar`, `withdraw`, `return`, `inventory`, `stock-movement`.
>   Never hand-build a second list of columns in a template.
> - **Default window is This Year** (This Month · Last Month · This Year ·
>   Custom range · All time). Named periods span their FULL calendar extent;
>   only Custom is literal. An impossible custom range returns an `error`,
>   falls back to the default and the route flashes the reason — the print
>   route redirects instead of printing a period it refused.
> - **Inventory is a snapshot** (`date_field: None`): no range select, no From/
>   To, summary computed from the FILTERED rows, value = `current_stock × price`.
> - **The stock movement ledger never sums `balance_after`.** It is a running
>   balance, not additive; totals are In / Out / Net only.
> - **Print is one shared sheet** (`Templates/reports_register_print.html`) fed
>   by the SAME `_report_context(kind)` as the screen, so paper can never
>   disagree with the screen. Print / Save-as-PDF only — no CSV export, no new
>   record print sheets (the dossier links the four official ones).
> - **Dossier lookup returns EVERY candidate.** A short form like `PR-049` can
>   legitimately match cross-day twins, so `/reports/record` lists them instead
>   of guessing.
> - **Compare Selected opens a MODAL (2026-11-02, owner request), not a new
>   page.** The button no longer navigates: it opens the body-level
>   `#compare-modal` and fetches `/reports/comparative/compare?ids=…` (JSON
>   carrying the rendered table), so the ledger below is never pushed down and
>   the page never refreshes. Close = footer button, Esc, or backdrop; the
>   modal also carries **Print Comparison** (`?ids=` print sheet). The inline
>   section did not disappear — a bookmarked `?ids=` URL still renders it — and
>   both paths render the SAME `Templates/_reports_compare_body.html`, so they
>   cannot drift.
> - **The Reports nav RESUMES the last report screen (2026-11-02).** Every
>   register / dossier / comparative visit stores
>   `session["reports_last_url"]` (`_remember_report_page()`), and
>   `/reports` redirects there unless it is opened as `/reports?menu=1`.
>   That is why the 25 sidebar copies never needed editing: their Reports
>   link still points at `reports_hub`. The **Back to Reports Menu** button
>   (`#i-back`, placed directly AFTER Refresh) is the only way to reach the
>   hub once a report has been opened, and it clears the stored URL so the
>   next nav click stays on the menu. `_safe_report_resume()` refuses print
>   sheets, the compare fragment, bare prefixes, `..`, backslashes and
>   absolute URLs, so a stale value can never loop.
> - **Registers follow the system page order: Header → KPI cards → toolbar
>   → table.** The KPI strip is `.report-kpi-grid` and each card is the SAME
>   `.metric-card` markup the dashboards use (44px `.metric-badge`, 24px
>   `.kpi-icon` from `kpi-icons.js`, `badge-<tone>`), so reports are visually
>   uniform with the dashboards — verified by comparing computed styles on a
>   dashboard and a register (identical). `report_specs.build_summary()` now
>   emits `icon` / `tone` / `sub` per card; the inventory override in
>   `App.py` carries the same three keys.
> - **The horizontal scrollbar is mirrored ABOVE the table.** ⚠ **SUPERSEDED
>   ON THE SAME DAY (2026-11-02) — see the follow-up block below.** The wrapper
>   first scrolled (`overflow-x:auto`), which made it the sticky ancestor; the
>   settled contract is `overflow-x: clip` + `translateX` panning, with the
>   mirror as the ONLY horizontal bar. `.rpt-scroll-mirror` still measures
>   itself from the live top header (`--rpt-mirror-top`), and all rules are
>   scoped to `.rpt-table-card` / `.compare-card` / `.dossier-card`.
> - **Verified:** `python dev/maintenance\VERIFY_Reports.py` — 164 read-only GET checks,
>   0 failed; `python -m unittest discover -s dev\tests` — 54 tests at this pass
>   (69 after the follow-up block below). Admin and
>   Staff both browser-checked (hub, registers, filter panel, dossier, print
>   sheet, compare modal, nav resume, menu button, KPI strip, mirror
>   scrollbar). Screenshots were unavailable in the in-app browser during the
>   pass; layout was confirmed with computed styles, `getBoundingClientRect`
>   and scroll measurements instead.

> **START HERE (2026-11-02 follow-up, hub icons + sticky headers + ledger modal).**
> - **Five hub cards were blank because their sprite never loaded.** The cards
>   asked for `k-*` glyphs while both hub templates loaded only
>   `action-icons.js`/`nav-icons.js`; a `<use>` for an undefined glyph paints
>   nothing. Both hubs now load `kpi-icons.js` in `<head>`. A new `k-movement`
>   (opposed in/out arrows) replaced the semantically wrong `k-check` on the
>   Stock Movement Ledger card. Tests assert every `HUB_GROUPS` icon exists in
>   one of the three sprites and that each hub loads the KPI sprite.
> - **Report tables now have ONE horizontal bar, above the header.** The native
>   bottom bar is gone: the wrapper is `overflow-x: clip; overflow-y: visible`
>   (not a scrollport), so `thead th` sticks against `.main-wrapper` at
>   `var(--rpt-sticky-top)`, and `reports_table_scroll.js` pans the table with
>   `transform: translateX(-Npx)` driven by the mirror bar. Any `overflow-x:
>   auto/hidden` wrapper becomes the sticky ancestor and defeats the page-sticky
>   header — never "simplify" it back. `@supports not (overflow: clip)` keeps
>   the old `scrollLeft` two-bar path, where the header cannot stick.
> - **`reports_extra.css` owns that contract, and the comparative pages were
>   not loading it at all** (fixed 2026-11-02): computed `overflowX` was
>   `visible` and the mirror never bound. Every report page plus the shared
>   compare body now carries the mirror + clip wrapper; sheet at `?v=3`,
>   `reports_table_scroll.js` at `?v=2`.
> - **The Inventory Ledger has its OWN stock-movement history modal** (owner
>   call: same data, different surface). Toolbar button (`#i-ledger`) opens a
>   body-level `#stock-movements-modal` fed by `GET /inventory/stock-movements`
>   (JSON `{ok, html, count, error}`; anonymous → **401 JSON**, never an HTML
>   redirect). It refetches on every open, shows the COMPLETE ledger with no
>   period, and its `thead` is sticky inside `.sm-modal-body`. The Reports
>   register still applies a period and prints. Do not link the ledger to
>   `/reports/stock-movement` and do not merge the endpoints.
> - **Verified:** `python dev/maintenance\VERIFY_Inventory_Movements.py` — 57 read-only
>   checks, 0 failed; `python dev/maintenance\VERIFY_Reports.py` — 164, 0 failed;
>   `python -m unittest discover -s dev\tests` — 69 tests. The modal was measured
>   in headless Edge with the fragment stubbed: fixed at z-index 9999, centred,
>   83 rows, count `83 records`, `thead` at the same offset before and after
>   260px of body scroll, Escape and backdrop both close. Screenshots remain
>   unavailable in the in-app browser.

> **START HERE (2026-11-01 handover, Settings / User Profile pilot).**
> - **`/admin/settings` is now "System and Profile Settings"**: two cards side
>   by side — **User Profile** (left) and **System Settings** (right). The nav
>   entry still reads `Settings`; that is intentional and approved.
> - **Three endpoints, never merged.** `/admin/settings` writes settings only,
>   `/admin/settings/profile` writes the text fields, and
>   `/admin/settings/profile/photo` owns the image. A single handler would let
>   the text form re-upload a file the user never touched (and let the photo
>   form rewrite profile fields).
> - **`admin_settings` POST is allowlisted** (`_SETTINGS_WRITABLE_KEYS`: four
>   thresholds + `auto_approve_unserviceable`). It used to persist *every*
>   posted key, so adding a profile form to that page would have silently
>   turned each profile field into a permanent setting.
> - **Role freeze is structural:** `update_own_profile()`'s UPDATE has no
>   `Role` column and the route never reads `role` from the form. A crafted
>   `role=Admin` from a staff account is verified to change nothing.
> - **Avatars:** filename in `users.profile_picture` (added by the idempotent
>   `ensure_user_profile_columns()`), file in `static/uploads/avatars/`
>   (gitignored, `.gitkeep` only), Pillow re-encode to a 256×256 centre-cropped
>   JPEG with a UUID name, **10 MB cap** + 16 MB `MAX_CONTENT_LENGTH` + friendly
>   413, and a 50 MP dimension guard (raising the byte cap raises the decode
>   risk, so the pixel ceiling moved with it). Replace/remove deletes the old
>   file.
> - **The header photo is session-driven** (`session["avatar"]` →
>   `avatar_url` in the `_inject_notif` context processor), so all **25** sheets
>   show it with zero per-route wiring. Empty → initials circle.
> - **Change Password is a warning modal**, not a form: Okay posts to
>   `/settings/change-password`, which clears the session and lands on
>   `/forgot_password`.
> - **`_settings_home()` makes every settings redirect role-aware** (Admin →
>   `admin_settings`, else `staff_settings`). It used to send Staff to
>   `staff_dashboard`, so a staff profile save bounced them off the page they
>   saved from.
> - **PHASE 2 IS SHIPPED (2026-11-01).** `/staff/settings` renders the SAME
>   User Profile card on the Staff shell — profile only, no System Settings
>   (admin-only). It posts to the SAME three endpoints
>   (`/admin/settings/profile`, `/admin/settings/profile/photo`,
>   `/settings/change-password`); there is no second write path and no second
>   copy of the update logic. Admin hitting the URL is redirected to their own
>   two-card sheet. Every staff sidebar now carries a **Settings** entry under
>   OTHERS, so Staff OTHERS = Product · Report · Settings.
> - **Verified live:** `python dev/maintenance\VERIFY_Settings_Profile.py` — 52 checks,
>   0 failed, database AND avatar files restored afterwards. Browser-checked at 1440px (two
>   531px columns, no overflow), header photo 40×40 `object-fit: cover`, modal
>   Cancel/Okay, per-form save bars, global→category mirror. The Staff sheet was
>   browser-checked at 1440×1000: centred 760px single card, Settings pill
>   active, dirty-bar/Cancel/save/photo add+remove/password modal all working,
>   no horizontal overflow, no console errors on load.
> - **Demo seed data is still planted** — run
>   `python dev/maintenance\UNSEED_Dashboard_Demo_Data.py` before the real demo.

> **2026-10-31 handover (Tier 1 + Tier 2 pass).**
> - **The 2026-10-18 "no y-axis / blank Withdrawn card" bug is FIXED and
>   verified.** Root cause was a *pre-settle timing artifact*, not a layout
>   collapse: `renderYAxisRail()` bailed out whenever Chart.js had no
>   `chartArea` yet, and `settleCharts()` never re-drew the rail after its
>   `update('none')`, so the rail could stay empty forever. Both are now
>   hardened (§4, "Pinned y-axis"). Measured live: 5 ticks on the PR and
>   Withdrawn rails on default, `Last Year` and `All Time` views. Do not
>   re-open this as a `flex: 1` investigation.
> - **Filter year default fixed:** an empty `filter_year` used to resolve to
>   `today.year`, which silently forced a month view. It now resolves to `None`
>   and the card keeps its period label (§4).
> - **`/admin/users` had a console `ReferenceError`** (dead
>   `#custom-date-picker` / `toggleCustomDate` block). Removed from
>   `user_logic.js` and `product_logic.js`.
> - **New since the last handover:** `requirements.txt`, `dev/tests/` (20 stdlib
>   `unittest` tests, `python -m unittest discover -s dev\tests`), refreshed
>   `README.md`, `FLASK_DEBUG` opt-in for `app.run`, multi-year month labels
>   (`Oct 2025` only when the window spans >1 calendar year).
> - **Nothing is committed.** Working tree carries the above on top of
>   `091900c`.
> - **The database holds demo seed data.** Run
>   `python dev/maintenance\UNSEED_Dashboard_Demo_Data.py` before the real demo/defence.
> - **Backlog after the 2026-11-02 planning pass.** Removed from scope by the
>   owner and not to be built: scheduled reports, charts inside reports, moving
>   Import to Settings (Import already lives in the PR module). Report
>   pagination shipped with H3. Approved and in build: always-on PR
>   fulfilment for fully approved PRs, the read-only Admin Audit Log viewer,
>   CSV export on the six registers, the dashboard activity filters and the
>   product save wording; **dark mode shipped 2026-11-06** (all 26 app sheets
>   + auth pages, per-browser `localStorage`; Staff rollout completed the same
>   day). Nothing else is approved — ask before starting anything new.

## 1. Environment
- **Working dir:** `C:\Users\user\OneDrive\Desktop\BSIT 3A 1ST SEM\IM 103 - ADVANCE DATABASE SYSTEM 2\CPSC INVENTORY FRESH`
- **Layout (reorganized 2026-11-05; dev tooling folded into `dev/` on
  2026-11-29):** `App.py`, the Markdown docs, `PR_Import_Template.xlsx` and
  `.gitignore` live at the root (the workbook is a reference copy — the app
  builds the download in memory and never reads the file at runtime).
  `requirements.txt` was DELETED on 2026-11-29 at the owner's request; the
  libraries are installed directly (`flask mysql-connector-python openpyxl
  Pillow waitress`). Shared support modules are a package in **`core/`**
  (`db.py`, `logging_setup.py`, `pagination.py`, `report_specs.py`,
  `report_csv.py`), so every importer uses `from core.db import …`,
  `from core.pagination import paginate`, `from core import report_specs,
  report_csv`. The production runner is **`scripts/run_production.py`**
  (run from the project root). **`dev/` holds `dev/maintenance/` (table
  setup, seed/wipe, verifiers, backups) and `dev/tests/` (the unittest
  suite)** — every dated log block below was written before that move, so
  read its `maintenance/…` and `tests/…` paths as `dev/maintenance/…`
  and `dev/tests/…` today. `core/db.py` and
  `core/logging_setup.py` resolve `instance/` and `logs/` from the PROJECT
  ROOT (the parent of `core/`), never from their own directory.
- **Python:** 3.14 via `python` (never `python3` — that alias is 3.12).
- **Run:** `python scripts\start_local.py` → `http://127.0.0.1:5000` → `/login`.
  It stops every stale `App.py`/`run_production.py` process first, then starts
  `App.py` in the same console. `python scripts\stop_local.py` stops whatever
  holds port 5000. `python App.py` alone still works but now **refuses to bind
  when port 5000 already answers**, instead of silently double-binding.
- **MySQL:** start via **XAMPP Control Panel**. Background/shell server launches
  get reaped (once mid-`CREATE`, leaving an orphan frm — dropped and recovered).
  Credentials: root / no password / `production_inventory_db` (env-overridable).
  **If it will not start, check in this order (2026-10-21):**
  1. **A stale `mysql.pid`** in `C:\xampp\mysql\data` with no `mysqld` behind
     it — the server reads it, decides another instance is running, and exits.
     Delete the file.
  2. **Junk replication debris** in the data dir — relay logs whose NAMES are
     old error messages, plus a `master.info` pointing at them. MariaDB then
     aborts with *"Failed to initialize multi master structures"*. 3,194 such
     files were moved to `%TEMP%\opencode\mysql_replication_debris`
     (reversible) and the server then started in ~4 seconds.
  3. **A garbage row in `mysql.slave_master_info`** whose "master" name is
     literally an old error message — harmless (the server serves fine) but it
     logs `Slave I/O thread exiting`. Clear it with
     `DELETE FROM mysql.slave_master_info;` and restart.
  4. **Never start `mysqld.exe` directly from the shell.** Running bare
     `mysqld.exe` uses MySQL's *built-in defaults* (128 MB buffer pool, 50 MB
     transaction log) instead of XAMPP's `bin\my.ini` (16 MB / 5 MB). On the
     next start with XAMPP's settings, MySQL rewrites its transaction log to a
     different size and aborts mid-boot ("The log sequence number … does not
     match …"). Always start via **XAMPP Control Panel**, or exactly as the
     panel does: `mysqld --defaults-file=C:\xampp\mysql\bin\my.ini --standalone`.
     If you ever mixed the two and the server crashes, delete `mysql.pid` and
     restart with XAMPP's settings file.
  5. **Corrupt grant/system tables (2026-10-31, fixed).** Symptom: the server
     dies during crash recovery with `mysqld got exception 0xc0000005` and a
     backtrace through `parse_user` / `acl_init`, and `REPAIR TABLE mysql.db`
     crashes it identically. The Aria tables in `C:\xampp\mysql\data\mysql`
     were unreadable. Fix used (do not improvise a different one):
     1. Back up **first**: copy `data\production_inventory_db` and `data\mysql`
        to `%TEMP%\opencode\mysql_backup_<date>`.
     2. Build clean system tables in a scratch dir:
        `mysql_install_db.exe --datadir=%TEMP%\opencode\mysql_init`
        (it refuses a non-empty `--datadir`, so never point it at
        `C:\xampp\mysql\data` itself).
     3. Rename `data\mysql` → `data\mysql_corrupt_<date>` (keep it), then copy
        the scratch `mysql` dir into place.
     4. **Copy back the four `innodb_table_stats` / `innodb_index_stats`
        `.frm`+`.ibd` files from the old dir** — they must match the existing
        `ibdata1` data dictionary, or InnoDB refuses them.
     5. Start normally and `CHECK TABLE` all 13 app tables. Harmless
        "log sequence number … is in the future" warnings for the stats pages
        remain and can be ignored.
     Verified after the repair: 9 users / 49 PRs / 18 IARs / 83 movements
     intact.
  6. **The grant tables corrupt AGAIN on any unclean stop — recurring, and
     the app user is what breaks (2026-11-13, 2026-11-20).** The log
     (`C:\xampp\mysql\data\mysql_error.log`, **not** the stale
     `CETWEN.err`) shows `Starting crash recovery` on every start, i.e. MySQL
     is repeatedly hibernated/powered off while running. The app then fails at
     startup and login with **1044** `Access denied for user 'cpsc_app' …
     to database 'production_inventory_db'` — note **1044, not 1045**: the
     account still authenticates, but its row in `mysql.db` (the per-database
     grants) is unreadable or gone. The login page shows the generic
     "Database connection failed" flash.
     - **Diagnose (read-only):** connect as root and `CHECK TABLE mysql.db,
       mysql.user, mysql.global_priv, mysql.tables_priv, mysql.columns_priv,
       mysql.procs_priv, mysql.proxies_priv, mysql.roles_mapping`; then
       `SHOW GRANTS FOR 'cpsc_app'@'localhost'` — only `GRANT USAGE ON *.*`
       means the database grant is lost.
     - **Repair:** back up `data\mysql\*.MAD/.MAI` first, then
       `REPAIR TABLE mysql.db` (online; may report "rows changed 4 to 0",
       which is expected), re-run `python dev/maintenance\SETUP_APP_DB_USER.py`,
       and restore phpMyAdmin with
       `GRANT ALL PRIVILEGES ON \`phpmyadmin\`.* TO 'pma'@'localhost'`.
     - ⚠ **NEVER `REPAIR TABLE mysql.proxies_priv` on a running server — it
       crashed mysqld outright (2026-11-20), after which the server died
       silently right after `Server socket created`.** `aria_chk -r/-o`
       cannot rebuild it either ("Page length and length of keys don't match
       at page: 16384"). The only fix that worked was building a clean image
       with `mysql_install_db.exe --datadir=%TEMP%\opencode\mysql_init_<date>`
       and copying that image's `mysql\proxies_priv.MAD` + `.MAI` over the
       live ones (same MariaDB version, so the schema matches), then starting
       mysqld detached.
     - **The app must be restarted after any repair** — `core/db.py` reads
       `instance/db_config.json` at import, so a running server keeps the old
       password. `python scripts\start_local.py` stops the stale listener
       first.
     - **Prevention is the real fix:** stop MySQL from the XAMPP Control Panel
       before hibernating or shutting down; never `taskkill` mysqld. Run a
       `CHECK TABLE` sweep before the demo/defense.
  The tail of `C:\xampp\mysql\data\mysql_error.log` always names the real
  reason.
  **Do not `Stop-Process` mysqld while the suites need it** — each kill leaves
  an unclean shutdown, and InnoDB then has to do crash recovery on the next
  start, which looks exactly like a hang.
  **A background *shell* child is killed when the harness restarts** (seen
  2026-10-31 → 11-01: `mysqld` and `python App.py` both vanished, leaving a
  stale `mysql.pid` and an unclean shutdown). To keep MySQL alive across a
  restart, launch it **detached** instead of as a shell child:
  `Start-Process -FilePath "C:\xampp\mysql\bin\mysqld.exe" -ArgumentList '--defaults-file=C:\xampp\mysql\bin\my.ini','--standalone' -WindowStyle Hidden`
  — and delete `mysql.pid` first if the last run died. Give it 10–15 s of crash
  recovery, then probe with a real `mysql.connector` connect before assuming it
  is up: `netstat` can still read 0 on `:3306` while the server is mid-recovery.
- **Logins:** admin / Staff / Cj — all password `123`.
- **The app account can disappear while MySQL still says "Running" (2026-11-05).**
  Symptom: login flashes "Database connection failed. Is MySQL/XAMPP running?"
  while XAMPP is up. Root cause: MariaDB's grant tables are Aria; an unclean
  shutdown rolled `mysql.global_priv` back, so `cpsc_app` was gone while the
  orphan `mysql.db` grant row remained. XAMPP being healthy is **not** proof the
  app credentials are. Diagnosis: `python -c` connect as root and query
  `mysql.user` / `mysql.global_priv`, or read the startup line (the app now
  probes with `db.check_connection()` and prints `[db] OK` or
  `[db] ATTENTION - …1045 Access denied…` before the URL; Waitress does the
  same). **Recovery is one command:** `python dev/maintenance\SETUP_APP_DB_USER.py`,
  then restart the app. The script is idempotent, rotates the password,
  rewrites `instance/db_config.json`, verifies the new login, and now
  self-heals the 1396 case by deleting the orphan `mysql.db` row and
  `FLUSH PRIVILEGES` before retrying. **Prevention:** stop MySQL via the XAMPP
  Control Panel (never kill `mysqld.exe`), and re-run the setup script after
  any MySQL repair/reinstall/data-dir restore. Do **not** fall back to root or
  delete `instance/db_config.json` to make the error go away. The login page
  now flashes the access-denied remedy instead of blaming XAMPP, and
  `describe_connection_error()` / `check_connection()` are covered by 4 tests.
- **Passwords are HASHED (scrypt via `generate_password_hash`).** This reversed
  the earlier plaintext law on 2026-11-02; see the security-hardening block at
  the top. `migrate_plaintext_passwords()` upgrades legacy rows on startup, and
  `_password_matches()` re-hashes a plaintext row on first successful login —
  **never write plaintext for a new password**. Demo logins are unchanged
  (password `123`). `__pycache__` staleness once re-hashed passwords — always
  clear caches after Python edits.
- **Midterm freeze (2026-09-27) LIFTED 2026-10-12 for final-stage scope:** per-PR
  views, PR family/batch (decide-first), reports hub, visual overhaul, dark
  mode. Verification protocol unchanged. All other laws stand verbatim.

## 2. Critical Rules (never violate)
1. **Never alter backend bindings:** `input name=`, Jinja `{{ }}`, element `id=`
   (JS hooks), `form action=`, `url_for()` endpoints. Style/markup around them
   freely; bindings never.
2. **Shared workspace doctrine:** all staff share ONE workspace per module —
   every list route passes `user_id=None` (PR, IAR, withdraw, return,
   inventory). Same for admin within admin views. No "my records" filtering
   anywhere. Personal scoping lives ONLY in dashboard KPI counters
   (`my_prs`, `my_withdrawals`, `my_returns` on staff_dashboard).
3. **Approved records are immutable history.** Pending-only edits everywhere.
4. **Titles use em-dashes (`—`, U+2014), not hyphens.** Edit-tool and shell
   matching fail silently on the wrong dash — dump char codes when in doubt.
5. **CRLF line endings** in templates. PowerShell backticks mangle quoting —
   prefer script files over long `-c` one-liners for SQL.

## 3. Architecture (do not redesign without user approval)
- **Two-stage PR approval:** `status` (director) + `po_status` (procurement).
  Only dual-approved PRs enter IAR creation (`get_deliverable_prs`,
  `get_approved_prs_for_delivery`). Merge-print needs director-approval only;
  PO-Rejected is locked out (checkbox + server skip); single prints stay as
  evidence for any status.
- **PR → DR → IAR (Delivery step reinstated 2026-11-14; Option B tightened
  2026-11-26).** The supply office hands goods over on a **Delivery Receipt**
  before the production office accepts them on the IAR. The step lives INSIDE
  the Delivery &amp; IAR page as a tab — **there is no sidebar entry**:
  `/delivery` opens the **Deliveries** tab (default, `?tab=dr`) and
  **Acceptance (IAR)** is the second tab (`?tab=iar`). Since 2026-11-26 every
  IAR is created FROM a DR row — there is no DR-less acceptance path left.
  - Tables: `delivery` (header: `delivery_id`, `pr_id`, `user_id`,
    `delivery_number` `DR-YYYY-NNN` UNIQUE, `supplier_name`, `po_number`,
    `po_date`, `delivery_date`, `received_by`, `remarks`,
    `status ENUM('Pending','Received','Cancelled')`, `created_at`) and
    `delivery_items` (lines mirroring `pr_items` + `delivery_id` CASCADE,
    `pr_item_id` nullable). `iar.delivery_id` is the nullable link back.
    DDL lives in `dev/maintenance/ADD_DELIVERY_TABLES.py` (shared with
    `Database_Tables.py`) and the link in `dev/maintenance/ADD_IAR_DELIVERY_LINK.py`.
  - **Data layer = `crud_delivery_receipt.py`, never `crud_delivery.py`.**
    The latter implements the IAR and kept the old delivery name.
  - **Chain rules:** DR needs a dual-approved PR; delivery is capped by the
    per-product **room** `ordered − accepted − awaiting` (Option B,
    2026-11-26), so partial deliveries can never over-deliver and a unit on a
    DR waiting for inspection cannot be delivered a second time; a DR snapshots
    the PR estimate (or a quoted `unit_price`) and **never changes stock or
    product price**. A PR whose IAR REFUSED a share returns to the dropdown —
    the refused quantity is re-delivered on a NEW DR. One IAR per **DR** still
    holds, and **no IAR can exist without a DR**.
  - **Option B (2026-11-26): acceptance is the only refusal mechanism.**
    `get_deliverable_prs_for_dr()` keeps a PR while
    `ordered > accepted + awaiting` **and it carries no Pending DR** (one
    unaccepted delivery at a time — the later 2026-11-26 pass);
    `get_all_delivery_receipts()` derives the PER-RECEIPT `dr_delivered`
    (`total_qty`), `dr_accepted` / `dr_refused` (both `None` until an IAR
    inspects THAT receipt; the template prints `—`), plus the internal
    `dr_room` and the PR-wide `delivery_status` (`Complete` when the PR's total
    accepted reaches `ordered`, else `Partial`; `''` for Cancelled) at read
    time. Nothing is stored for a refusal — refusing simply leaves room, which
    the next DR fills. The Complete (no-DR) route, helper, modal and IAR row
    `+` were deleted; a zero-acceptance IAR and a DR-less IAR are both refused
    server-side.
  - **Status is one-way:** Pending → Received (an IAR accepted it) or
    Pending → Cancelled. `set_delivery_receipt_status()` puts the current
    state in the WHERE (`rowcount == 0` = refused); a DR referenced by an IAR
    cannot be cancelled or deleted, and a Received DR is immutable history.
  - **`get_awaiting_iar_deliveries()` is the IAR form's picker.** Its options
    carry `data-did` (the DR) beside `data-pid` (the PR); picking one calls
    `loadDeliveryForIar()`, which fills supplier / PO reference / PO date and
    renders one row per DR line with `max = that DR's delivered quantity`.
    Creating the IAR stores `iar.delivery_id` and calls
    `mark_delivery_receipt_received()`; **IAR approval remains the only step
    that credits stock**.
  - **The Deliveries tab** (`?tab=dr`) carries four KPI cards (Total ·
    Pending · Received · Cancelled), the DR table with the shared sticky
    mirror, and **Record Delivery** (`#dr-modal`, `#dr-form`) — a smart
    PR dropdown (`#dr-pr-select` hidden + `#dr-pr-smart-search`) that loads
    the remaining rows and caps input at `remaining_quantity`. **Table columns
    (13):** `DR Number · PR Number · Supplier · PO Number · Delivery Date ·
    Requested · Delivered · Accepted · Refused · Delivery Status · Acceptance
    Status · IAR · Actions` — per-receipt numbers, `—` before an IAR verdict,
    no Amount and no Total Remaining (the first 2026-11-26 layout pass still
    listed both; the last pass removed them). Row actions
    (Option B, 2026-11-26): **Accept (IAR)** on any Pending DR, **Edit** only
    on a Pending DR no IAR references, **Delete** (Admin password) on a Pending
    DR with no IAR, and the amber **`+`** only on the PR's NEWEST **Received**
    DR while `dr_room > 0` (`can_add_remaining` — a Pending DR never offers
    it). A Received DR is read-only. The `+`
    (`btn-action btn-complete`, `#i-plus`) → `addDeliveryRemaining(id)` fetches
    `/delivery-receipt/details/<id>`, calls `openDRModal()` (**the reset runs
    first**), fills supplier / P.O. number / P.O. date / received by /
    remarks, pins the PR, then re-runs `loadDRRemaining(pr_id)` — so the user
    never re-picks the PR. Lines with `remaining <= 0` disable
    `product_id[]`, `quantity[]` **and** `unit_price[]` together; they must
    leave the POST as a set or the positional arrays mis-pair.
  - **No audit button any more (2026-12-08).** The per-module Activity button
    and its modal were removed with the rest of the Audit Log surface. Two
    sticky mirrors still exist (one per tab) and the hidden panel's mirror
    re-measures from `switchIarTab()`'s synthetic resize.
  - **`static/js/delivery_logic.js` (`?v=11`)** owns the IAR form;
    **`static/js/delivery_receipt_logic.js` (`?v=6`)** owns the tabs, the DR
    modal (create, edit and the row **`+`**), the remaining feed and the DR
    table helpers. `filter-panel.js` (`?v=5`) fits every legacy filter
    pop-out inside the viewport. Both sheets load them in that order. New
    classes added for the tab/DR surfaces
    are layout-only, so `dark-theme.css` needed no new rules.
  - **The IAR picker lists Pending DRs, never PRs (2026-11-26).** Its label
    reads **`Delivery:`** and the toolbar's orphan `+ Receive IAR` button is
    gone — acceptance starts at the DR row's Accept button. `po_date` on
    `#receive-form` carries **no static `required`**: when the linked DR has
    one it is copied and locked, and when it has none only that box is left
    typeable (with a note), because the IAR still needs a date. The server
    keeps the typed value and always requires one.
  - **Verified 2026-11-14:** `python dev/maintenance\VERIFY_Delivery_Receipt.py`
    → **40/40**, database restored (8 table counts + product stock/price);
    `python -m unittest discover -s dev\tests` → **335 OK** (26 of them
    `dev/tests/test_delivery_receipt.py`); a live 63-check HTTP+DB probe walked
    the whole chain (over-delivery refused, over-acceptance refused,
    replay-locked statuses, one stock_movements row per accepted IAR,
    Received-DR delete refused) and a browser pass confirmed tab switching,
    DR submit, the IAR prefill and both themes.
  - **Known boundaries (deliberate, not bugs):** one IAR per DR; a DR cannot
    re-cover what an IAR already accepted (the refused share must be delivered
    on a fresh DR); a DR an IAR references can be neither edited, cancelled nor
    deleted; and **the Complete (no-DR) path no longer exists** (deleted
    2026-11-26 under Option B), so every accepted unit traces back to a real
    Delivery Receipt.
- **PR → IAR direct** (no PO tables). Tables: `iar`/`iar_items`
  (`iar_number` yearly `IAR-YYYY-001` UNIQUE, staff-typed `po_date`,
  `iar_date`, NO delivery number), `items.iar_id`, `purchase_requests.po_status`.
  Old `/delivery/*` URLs intentionally kept; function names (`create_delivery`,
  …) kept with `iar_*` aliases.
- **Valuation = moving weighted average.** Blended at IAR approval
  (`(old_stock×old_price + qty×unit_cost)/(old_stock+qty)`), snapshotted at
  withdrawal/request time. Never overwrite, never FIFO (non-perishables).
  Per-batch actuals preserved in `items` ledger. Panel line: outflow +
  remainder always reconcile (10×50 + 10×90 = 1400; out 5×70 = 350;
  15×70 = 1050; 350 + 1050 = 1400 ✓).
- **PR numbers:** global ever-incrementing suffix (`MAX+1`, 3× retry on
  duplicate-key). Short display `PR-001` strips the date — cross-day twins
  are display collisions, not duplicates. Never "fix" by resetting.
- **Fund source lives on PR lines (2026-10-15, replaces family/batch).**
  `pr_items.fund_source` + `iar_items.fund_source` are REQUIRED per row
  (free-typed, datalist memory, blank blocks save zero-writes). Same item on
  different funds is allowed — fund joins the duplicate key
  (`_normalize_pr_dup_key`, `prRowKey`), never product identity (catalog
  variants stay fund-blind). Legacy `purchase_requests.fund_source` header
  is kept warm with the distinct row funds (joined) until all readers move;
  header inputs are gone from both PR templates. Approvals + IAR stay
  per-PR (fund is who-pays, not a workflow splitter).
- **Stock truth:** `products.current_stock` is the ledger; approval paths
  carry `FOR UPDATE` + double-injection guards (`status`, `approved_by`,
  `stock_movements`). `reference_type='IAR'` for IAR movements.
- **Return policy (rewritten 2026-12-08 — Return feeds Inventory, Equipment
  only).** A direct return slip (`withdraw_id IS NULL`) is Equipment coming
  back to the supply office, filed Pending and approved by an Admin:
  **Serviceable = no stock change** (the unit was never withdrawn);
  **Unserviceable/Broken = −qty at approval**, one `stock_movements` row
  `Return-WriteOff` with a negative change, refused if the stock no longer
  covers it ("Reject or edit the slip first."). Quantity caps (create + edit)
  are `current_stock − SUM(other Pending direct slips)` and an edit excludes
  its own claim. The picker lists only Equipment with a positive IAR movement.
  **Legacy RIS-linked slips keep the old restock** (+qty,
  `Return`/`Return-Unserviceable`) so history is never rewritten, and an edit
  of one shows "Ref RIS (legacy)". No path auto-approves any more.
  Only Equipment is returnable (Tools removed). The Inventory Returned column
  and the Product History Returned tab count APPROVED return documents.
- **User account status = one action per intent (2026-11-13).** The owner
  reversed the old approve/reject pair doing double duty; the Users page now
  names what each click does.
  - **Codes:** `0` Pending (also NULL — `{% set st = u.is_approved or 0 %}`
    normalises it) · `1` Active · `2` Rejected · `3` Deactivated.
    `Approved_By` is `tinyint(1)`, which stores 3 — **no migration**.
  - **Transitions, each guarded in the data layer** (M1 shape: the CURRENT
    state is in the WHERE, `rowcount == 0` means nothing moved):
    `approve_user` → 1 from Pending / Rejected / Deactivated (and NULL);
    `reject_user` → 2 from Pending only; `deactivate_user` → 3 from Active
    only, and refuses `requester_id == user_id` so the last Admin cannot lock
    the system out.
  - **One endpoint per direction:** `/admin/users/approve/<id>` serves both
    Approve and Activate (same intent: grant access), `/reject/<id>` refuses a
    sign-up, `/deactivate/<id>` switches an active account off. Deactivate and
    Reject are confirmation-only; **only the granting direction asks for the
    Admin password** (`verify_user_password`, checked before the write). The
    page offers exactly one of Reject / Deactivate per row, so the two intents
    never blur.
  - **Chrome:** two body-level dialogs (`#user-status-modal` step 1,
    `#user-status-password-modal` step 2) built from the delete-flow pattern —
    520px box, locked backdrop, `.btn-modal-cancel` + `.btn-modal-save
    .btn-confirm-go`, no X. Wording lives in the row button's `data-*`
    (`data-action`, `data-message`, `data-needs-password`, `data-url`), so
    `user_logic.js` has no copy of the sentences. Step 2's Cancel returns to
    step 1. The confirmation form uses the normal native submit; only the
    password branch calls `preventDefault()`.
  - **Read-outs:** the Status column renders Active / Rejected / Deactivated /
    Pending, and the KPI row is five cards in one line. `badge-deactivated`
    and `metric-badge.badge-slate` are neutral (never red — a blocked account
    is not an error) and both need the dark-theme override.
- **Settings thresholds = read-time only.** `get_reorder_thresholds()` /
  `effective_reorder_for()` (category overrides Global, unknown → Global).
  Consumers: inventory summary/items, bell, picker snapshot. Never UPDATE
  `products.reorder_level`; safe defaults keep dashboards alive.
- **Self-service profile (2026-11-01).** `/admin/settings` renders TWO cards:
  **User Profile** (left) and **System Settings** (right), each with its own
  `<form>` and its own hide-until-dirty save bar. Laws that must not be broken:
  - **Three endpoints, never merged.** `/admin/settings` (settings only),
    `/admin/settings/profile` (text fields), `/admin/settings/profile/photo`
    (image). One handler would let a text save re-upload a file the user never
    touched, and let the photo form rewrite profile fields.
  - **`admin_settings` POST is ALLOWLISTED** (`_SETTINGS_WRITABLE_KEYS` = four
    thresholds + `auto_approve_unserviceable`). It used to persist every posted
    key; on a page that also carries a profile form that is a silent-write bug.
  - **Role freeze is structural.** `update_own_profile()`'s UPDATE has no
    `Role` column and the route never reads `role` from the form, so a crafted
    `role=Staff`/`role=Admin` is a no-op. Never "fix" this by trusting a hidden
    field, and never expose the role input as editable.
  - **Avatars = filename in the row, file on disk.** `users.profile_picture`
    (added by idempotent `ensure_user_profile_columns()`) holds the bare name;
    the file lives in `static/uploads/avatars/` (gitignored, `.gitkeep` only).
    Every upload is re-encoded by Pillow to a 256×256 centre-cropped JPEG with
    a UUID name — a renamed script can never land on disk. **10 MB per image**
    (`AVATAR_MAX_BYTES`), 16 MB `MAX_CONTENT_LENGTH`, friendly 413.
    **`AVATAR_MAX_PIXELS = 50_000_000` guards the decode**, which matters more
    at 10 MB: the file is fully decoded (crop + LANCZOS) before re-encoding, so
    a small file can still describe an enormous canvas and exhaust memory. The
    pixel check reads the header after `Image.open`, before `verify()`/`convert`.
    Replace/remove deletes the old file. Only `/static/uploads/...` URLs are
    built, never an absolute path. **Three places carry the number and must move
    together:** `AVATAR_MAX_BYTES`, the two `profile-hint` texts ("up to 10 MB")
    on `admin_settings.html` + `staff_settings.html`, and the 413 flash. The
    byte gate rejects *before* decoding, so a padded valid image now passes and
    an 11 MB one still fails.
  - **`avatar_url` comes from the SESSION, not a query.** Login and every
    avatar save write `session["avatar"]`; `_inject_notif` builds the URL for
    all 25 sheets. That is why the header photo appears everywhere instantly
    and why no route needs wiring. Empty → the initials circle (unchanged).
  - **`_settings_home()` makes settings redirects role-aware** (Admin →
    `admin_settings`, else `staff_settings`). Both sheets share the write
    endpoints, so the redirect only decides *where to land*. Do not hardcode
    `url_for("admin_settings")` in those endpoints again, and do not point
    Staff at `staff_dashboard`.
  - **Two sheets, one write path (Phase 2, shipped 2026-11-01).**
    `/admin/settings` is the two-card Admin sheet; `/staff/settings` is the
    profile-only Staff sheet. `/staff/settings` is **presentation-only**:
    it renders `staff_settings.html` and reuses `admin_settings_profile`,
    `admin_settings_profile_photo` and `settings_change_password` verbatim.
    Never add a `/staff/settings/profile*` route — two write paths would let
    the two sheets validate differently. The route redirects a non-Staff
    session to `admin_settings` and an anonymous one to `/login`.
  - **Change Password is a warning modal, not an inline form.** Okay posts to
    `/settings/change-password`, which clears the session and redirects to
    `/forgot_password` (username + contact are verified there). Resetting
    without that verification would be a security regression.
- **Reports module (2026-11-02).** Spec-driven and read-only, on top of
  `core/report_specs.py` + `crud_reports` reads.
  - **`core/report_specs.py` is the single description of a report** — columns,
    `fmt` vocabulary, totals, summary, filters, `date_field`, empty text, and
    `resolve_range()`. Screen, print sheet and `dev/tests/test_reports.py` all read
    it. Adding a column means editing ONE dict; a template that hand-lists
    columns is the drift this module exists to prevent.
  - **Range semantics:** `DEFAULT_RANGE = "this_year"`; `this_month`,
    `last_month`, `this_year` span their full calendar extent, `all` is
    unbounded, `custom` is literal and validated (both dates, `%Y-%m-%d`, no
    future, from ≤ to). Failure returns the default window **plus** an `error`
    string: the register flashes it and the print route redirects back instead
    of printing a period it refused. `date_from`/`date_to` are ignored unless
    `range=custom`.
  - **`_report_context(kind)` is shared by `/reports/<kind>` and
    `/reports/<kind>/print`.** Never compute the register twice — paper and
    screen must not be able to disagree. `reports_register_print` also redirects
    when `context["period"]["error"]` is set.
  - **Filter values are validated against `spec["filters"][].choices`** before
    they reach a query; anything unknown becomes `All`. Every read passes
    `user_id=None` (shared-workspace doctrine).
  - **Row links are built in Python** (`_record_url`, `_print_url` on each
    row; `totals_map`, `print_url`, `back_url` in the context) so the
    templates stay logic-free and `url_for(**kwargs)` is never called from
    Jinja.
  - **`crud_reports.get_stock_movement_rows()`** joins the ledger back to its
    source document with a `CASE`-free set of LEFT JOINs on
    `reference_type`/`reference_id`, adds `qty_in`/`qty_out`/`net_qty` and a
    human `source_label`, and wraps `DATE(sm.created_at)` for range filters.
    Totals are In/Out/Net — **never sum `balance_after`**.
  - **`crud_reports.resolve_record()`** tries exact `BINARY` matches on
    `pr_number` / `iar_number` / `ris_number` / `return_number`, then the
    trailing 3-digit sequence, then bare integers, and returns **all**
    candidates. The dossier page lists them; it never picks one silently.
  - **`crud_reports.get_related_records()`** supplies the dossier's related
    rows (PR ⇄ IAR, Withdrawal ⇄ Return); PR additionally shows
    `get_pr_fulfillment()`.
  - **Data-layer extensions are additive:** `get_all_withdrawals` and
    `get_all_returns` gained trailing `date_from=""` / `date_to=""` kwargs, and
    `get_all_deliveries` gained `total_qty` / `total_amount` scalar subqueries
    (it had neither). `get_all_purchase_requests` now also selects
    `pr.fund_source` so the PR register can show it.
  - **Compare Selected is a fragment, not a page load (2026-11-02).**
    `/reports/comparative/compare?ids=…` returns JSON `{ok, html, numbers,
    count, skipped, error}`. It is deliberately **not** a redirect to `/login`
    on an expired session — it answers `401` with a JSON error, because a
    fetch would silently swallow an HTML redirect. It refuses fewer than two
    ids, missing/deleted PRs (`skipped`) and non-dual-approved PRs (the same
    `get_merged_comparison()` the inline section uses). The rendered body comes
    from `Templates/_reports_compare_body.html`, which the comparative pages
    also `{% include %}` — one copy of that table, so the modal and a
    bookmarked `?ids=` link cannot disagree.
  - **Report state survives the nav (2026-11-02).**
    `_remember_report_page()` stores `request.full_path` (query included) in
    `session["reports_last_url"]` for anything under `/reports/` or
    `/admin/reports/`; `reports_hub()` redirects there unless `?menu=1`, which
    clears it. `_safe_report_resume()` is the gate: it refuses a bare prefix
    (`/reports/`, `/admin/reports/`), `/print`, `/compare`, `..`, `\` and
    anything absolute — a bad stored value degrades to the menu instead of
    looping. **Never re-point the sidebar's Reports link at a report**; the
    resume lives in the hub route so all 25 sheets stay byte-identical
    within their role.
  - **Summary cards carry their presentation (2026-11-02).**
    `build_summary()` emits `{label, value, fmt, icon, tone, sub}`; the icons
    are `kpi-icons.js` sprite names (`k-pr`, `k-iar`, `k-withdraw`,
    `k-return`, `k-asset`, `k-check`, `k-checks`, `k-alert`, `k-products`,
    `n-inventory`) and the tones are `blue · purple · orange · red · amber`
    (`badge-<tone>`). The inventory override in `App.py` builds its four cards
    by hand and must keep all three presentation keys. A new summary metric
    without an icon/tone falls back to `k-checks`/blue — cover it anyway.

## 4. Frozen UI Defaults (apply to every new page/modal/print)
- **Header card (all 14 dashboard sheets):** sky `#aae0f7`, `margin:14px 28px 0`,
  radius 12px, `#94d2ee` edge, `padding:14px 24px`, sticky `top:14px` z-20;
  `main-wrapper` owns scroll + `::before` shim (16px/−2px, body bg `#eaf3f8`,
  z-30); content containers `overflow:visible`; h1 20px de-italic, user-name
  de-italic. Titles (both roles): Purchase Request · Inspection and
  Acceptance Report (IAR) · Inventory Ledger · Requisition and Issue Slip
  (RIS) / Withdraw · Return Slip.
- **Buttons:** actions = 32px monochrome icon buttons, color-on-hover
  (view sky / edit purple / approve green / reject red / print slate).
  Popups = exactly Confirm (`btn-modal-save btn-confirm-go`) + Cancel
  (`btn-modal-cancel`); green Create-PR-exact hover is the default standard.
  Settings Save carries `btn-confirm-go` too (scoped green rule in
  `admin_settings.css`); its bar is right-aligned + hidden until dirty, and
  EACH settings card owns its own bar (profile + system, never one shared bar).
  Popup header glyphs: 22px solid green/red (never white-on-pale).
- **Modals:** 520px decision shells, droplet entrance, no X buttons (explicit
  Cancel/Close footers), hidden-POST-form + JS opener pattern (never native
  `confirm()`).
- **View modals (all 4 modules, both roles):** 1320px boxes (`94vw` cap);
  header grids inherit modal size (never force 12px); button rows
  right-aligned with centered Print icon+word; money totals live once in the
  footer-left (IAR) and are never faked where no money exists (withdraw/return
  show none). Detail-heavy columns stay in See Details, not list tables.
- **Settings / profile page (2026-11-01, admin pilot + staff sheet):** both
  sheets load `admin_settings.css`, so the profile card is byte-identical
  between roles — the ONLY difference is that Staff renders one card instead
  of two. `.settings-layout` is a two-card grid (`minmax(0, 1fr)` twice — the
  `minmax(0, …)` is load-bearing, a default `min-width:auto` track lets a wide
  child blow the page out). `.settings-layout.is-single` (Staff) collapses to
  one track and caps it at `max-width: 760px`, centred — and it must keep
  `width: 100%`, because `.dashboard-container` is a flex column and
  `margin:auto` alone makes the grid shrink-to-fit to ~436px. Cards are
  `.dashboard-card-container.settings-card` so they inherit the frozen card
  chrome; the profile card carries an 88px circular avatar, the name + role
  read-out, and its own photo form. Collapse to one column at `1100px`, and
  stack the photo row at `640px`. The role box is `.profile-readonly` (grey,
  `cursor:not-allowed`) — a locked value, never a disabled-looking input. The
  Change Password button is its own `.profile-pw-btn` style (sky), NOT
  `.btn-modal-cancel` (its red hover reads as destructive). The header avatar
  is the SAME 40px circle on all 25 sheets; a photo fills it with
  `object-fit: cover` and `overflow: hidden` keeps it round, and an empty
  `avatar_url` must always fall back to the initials.
  **`.hidden`, `.modal-overlay` and `.modal-box` all live in
  `admin_settings.css` (2026-11-01).** Every page CSS carries its own copy of
  those three, and the Staff shell (`staff_dashboard.css`) defines **none of
  them**. Without `.hidden` the Change Password modal rendered **open on first
  paint**; without the overlay/box rules it rendered as an **inline 520px block
  in the content column** — no backdrop, no centring, clipped at the right edge
  (`position: static`). Verified live after the fix: 520×520 box dead-centre at
  1440 containing a full-page blurred backdrop, and Cancel closes it. Keep all
  three; `admin_dashboard.css` carries identical values for the Admin sheet, so
  the copy is inert there. The sheet's own `.modal-box` width is overridden
  inline (`style="width:520px; max-width:95%"`) by the markup — do not delete
  the inline style, the sheet rule is 860px.
- **Validation bubbles vs toasts:** row/field errors anchor with
  `setCustomValidity()` + `reportValidity()` on the offending input (native
  bubbles render above modals; typing clears them); `notifyErr()` toasts are
  for form-level errors only (no-PR, date guards + fallback).
- **Suggestion memory:** free-typed header boxes carry `list=` + `data-remember=`
  datalists (server `existing_*` baseline + live `rememberDatalistValue()` in
  `ui_helpers.js`); suggestions only, never auto-fill. Generic
  `get_distinct_values(table, column)` (allowlisted) feeds them.
- **fx21 fields:** structure `.fx21-field > input.effect-21 + span.focus-border`
  + label; box styling is inline per input; parked labels need 26px row rhythm.
  Focus draws the `#53c5f1` rounded border animation (focus-only, never glow).
- **Overlay law (hard-won):** NO popup/panel may render inside a card subtree
  (`.control-card`, `.toolbelt-container`, `.table-card`). The page-load
  `cascade-unveil` animation fill leaves permanent `transform` + `clip-path`
  on those containers, which re-anchors fixed descendants (coordinates
  misfire) and traps z-index (panels slice behind later content). Body-level
  overlays (decision modals) are always safe. Shared guard in `modals.css`
  (`body .cascade-unveil` fill release) — never remove it. Proven pattern:
  filter panel = relative wrap + absolute card + `.open` toggle + native
  mini-form, with Cancel (discard) + Apply (green) + Clear link.
- **Icons:** three inline-SVG sprites (`action-icons.js`, `nav-icons.js`,
  `kpi-icons.js`; all `currentColor`, arcs-free). Reuse across families
  (`i-view` magnifier for search boxes, `n-inventory` for stock states) —
  never draw a duplicate. New glyphs only for genuinely new actions
  (`i-print` for print, `i-eye`/`i-eye-off` for the password reveal toggle).
  Password boxes carry an always-visible `pw-toggle` (`togglePwVisibility()`,
  `mousedown`-guarded so focus never drops); Edge native reveal suppressed.
  **Sprite scripts live in `<head>` (2026-10-17):** all three inject into
  `document.head || document.body` and their `<script>` tags sit in `<head>`
  on all 25 app sheets + login/forgot. They are `<use>` references, so if the
  sprite lands after first paint the icons render as empty slots — and since
  `.sidebar` is frozen into a bitmap by the view-transition morph, a snapshot
  taken in that gap bakes the blanks in and the icons visibly pop back at the
  end of the navigation. Never move a sprite script back to the end of body,
  and never reintroduce `document.body.insertBefore` as the only host.
  **Icon sizing is owned by `action-icons.css` (2026-10-17):** that 2.1 KB file
  is the single home of `.act-icon` / `.nav-icon` / `.kpi-icon` sizing — every
  action button, sidebar icon and KPI glyph is sized by it. It is linked as its
  OWN `<link>` immediately before `modals.css` on all 21 templates. It was
  previously pulled in by `@import` inside `modals.css`, which is
  render-blocking and serialised: the browser had to finish `modals.css`
  (30.7 KB) before it even discovered the icon sheet, delaying first paint on
  every page. Never delete it, never unlink it, and never use `@import` in a
  linked stylesheet. Its per-section nav hues (`.nav-sec-*`) are intentionally
  inactive — `glass-theme.css` sets `.sidebar .nav-btn .nav-icon { color:#111 }`
  at equal specificity but loads later, which is what delivers the approved
  black icons; those hues are the flat-theme fallback if the glass link is
  ever removed.
- **Nav (2026-10-17 rework, all 16 sheets; IAR entry renamed 2026-11-14):**
  Dashboard (no label) /
  Operations: Submit PR · Delivery &amp; IAR · Withdraw · Return / Inventory:
  Stock Inventory / Others: Product · Report · Users · Settings
  (staff Others = Product · Report · **Settings** — no Users). The Admin
  **Audit Log** entry (added 2026-11-03) was REMOVED on 2026-12-08 with the
  whole visible audit surface — do not re-add it; Log Out pinned bottom.
  Uniform black icons +
  labels (logout stays red); hover + active = table-header blue `#53c5f1`
  + white, instant snap (no color transition); sky active pill kept.
  **Sidebar snapshot shows ONE image (2026-10-17):**
  `::view-transition-old(sidebar) { opacity: 0 }` /
  `::view-transition-new(sidebar) { opacity: 1 }`. Leaving both at the default
  stacks the outgoing bitmap under the incoming one — the departing pill
  ghosts through and bitmap text snaps against live text. The panel never
  moves; only the active pill swaps.
  **Grouping is canonical (2026-10-17, owner call):** the `OTHERS` heading sits
  directly ABOVE Product — `Dashboard / OPERATIONS: Submit PR · Delivery &amp; IAR ·
  Withdraw · Return / INVENTORY: Stock Inventory / OTHERS: Product · Report ·
  Users · Settings` (staff drops Users; since 2026-11-01 staff keeps Settings).
  16 of 18 sheets had Product
  stranded under the INVENTORY heading and only the two pilot pages were right,
  which is exactly what read as "the nav panel is different on some pages".
  There are now **12 staff sheets / 13 admin sheets = 25 app sheets** (the
  detailed `/admin/audit` page was deleted 2026-12-08). Add the Settings
  anchor to any new staff sheet, or that page alone will lose the entry.
  Every sidebar is now byte-identical within its role once HTML comments, the
  moving `active` class, inter-tag whitespace and the per-role endpoint prefix
  are normalised — re-run that comparison after ANY sidebar edit, since the
  sheets carry their own copy of the markup and drift silently.
- **Glass theme (2026-10-17, all sheets):** `glass-theme.css` add-on layer
  (one `<link>`, `?v=` cache-busted) — blurred `cpsc_bg.jpg` + sky veil
  backdrop, floating 18px sidebar, frosted header/KPI/table frames.
  Print/login excluded. Rollback = delete the link.
  **Layer law:** it re-skins surfaces and nothing else — it must never
  override the shared cascade settle, and it must never put a
  `backdrop-filter` on `.sidebar` (owner call 2026-10-17): a blurred element
  snapshots badly, the blur is baked into the frozen still and re-samples when
  the live panel returns, which is the visible "panel jumps on navigation".
  Translucent beige + radius + border + shadow keeps the glass look without
  it. The big table/toolbelt frames are unblurred for the same class of
  reason (repaint cost).
  **Backdrop photo (2026-10-17, two measured laws):** `body::before` must stay
  a plain, always-painted image — no `filter`, no `backdrop-filter`, no
  opacity gate, no opacity transition. A `filter` on that full-viewport fixed
  layer is the least reliable thing a browser freezes into a snapshot: the
  photo drops out of the frozen picture and the transition backdrop shows
  through as a white flash. A visibility gate is worse — an earlier
  `body.bg-ready` + `.45s` fade made *every* navigation show a pale,
  photo-less background for ~1s (measured: peak +17 luma, ~1.0s). The veil
  (`body::after`) already washes the photo out, so the runtime blur was never
  needed and dropping it also removed a permanent full-screen blur repaint.
  Cold loads are handled with `<link rel="preload" as="image">` in `<head>`
  (18 glass sheets) plus a cache-warm in `ui_helpers.js` that derives the URL
  from the stylesheet's own href — a warm has no visual effect, a gate always
  does. Never reintroduce `body.bg-ready`.
- **Motion (timing law — single source, no per-page tuning):** morph `.3s`
  out / `.5s` in (`tabOut`/`tabIn`); transition backdrop must equal the
  **actually rendered** backdrop, never browser white and never a brighter
  stand-in — flat theme `#eaf3f8`, glass theme `#BCD1DF` (measured 2026-10-17
  from a screen recording; a stand-in 36 luma too bright showed as a white
  flash through the translucent panels on every navigation); logout is NOT
  morphed (exit = plain
  swap — gating selector excludes `.logout-btn`); stagger `0.1 + i×0.22` (uniform `STEP`,
  no gates), settle `0.9s` (one `body .cascade-unveil` rule in `modals.css`
  beats all page shorthands). Sidebar snapshots frozen, main glides;
  arrivals via one-shot flags (`cpscTabAnim` sidebar clicks,
  `cpscRowsAnim` + scroll keys for filter/search/refresh); reloads/forms
  skip. Pre-hide on all 16 sheets (opacity-0 base, single JS-armed play —
  never auto-play CSS animation beside it, that double-plays). No
  click-lock anywhere (motion is compositor-only). `prefers-reduced-motion`
  respected. Prototype-2 pages only — login/forgot/print sheets have no
  cascade.
  **Freeze-safety law (2026-10-17, earned twice):** nothing that gets
  frozen into a view-transition snapshot may rely on a runtime effect —
  no `filter`, no `backdrop-filter`, no visibility gate, and only ONE of
  old/new images painted (see the nav law above). Both real defects so far
  were the browser faithfully freezing a picture that was never meant to be
  frozen.
- **Hover additions:** Cancel = red gradient (`#e57373→#ef5350`, white,
  `scale(1.05)`); header filter/refresh buttons = white bell-style
  (`#ffffff` bg, `#d0dbe5` border, blue hover kept); merge/compare counter
  buttons use the green Create-PR-exact hover, never blue.
- **KPI doctrine:** admin = 5 pending queues (Low red, PR/IAR blue,
  Withdraw/Return amber); staff = same team-wide 5 minus IAR plus Available
  Products purple (no "My" — shared workspace; personal scoping lives only
  in My Recent Activity); inventory = 4 (Asset blue, Products purple
  `#6a1b9a`, Low orange `#bf360c`, Out red). PR module row = 5 (All blue
  `k-pr`, Pending amber `k-alert`, Director blue `k-check`, Fully green
  `k-checks`, Rejected red `k-reject`); Rejected counts rejected-at-any-stage
  (director OR procurement). IAR module row = 5 (Count blue `k-iar`,
  Complete green `k-checks`, Partial orange `k-alert`, Pending amber
  `k-pending` hourglass, Injected blue `k-check`); Complete/Partial split on
  `COALESCE(is_partial,0)`; Pending = not injected, Injected = Received.
  Withdraw module row = 4 (Total blue `k-withdraw`, Pending amber `k-pending`,
  Approved green `k-checks`, Rejected red `k-reject`); full live-status
  coverage (`Issued` never set by code — no dead 5th).
  Return module row = 4 (Total blue `k-return`, Pending amber `k-pending`,
  Approved green `k-checks`, Rejected red `k-reject`).
  Product catalog row = 5 (Total purple `k-products`, Stocked green `k-check`,
  Consumables blue `k-consumable` stack, Tools amber `k-tools` mallet,
  Equipment purple `k-equipment` crate); Stocked = `current_stock > 0`
  (own `stock` filter, not the reorder-based In Stock).
  Users row = 5, Admin page only (Total blue `k-users`, Active green
  `k-check`, Pending amber `k-pending`, Rejected red `k-reject`,
  **Deactivated slate `badge-slate`/`i-lock`** — added 2026-11-13);
  `Approved_By`: 1 active, 0/NULL pending, 2 rejected, **3 deactivated**
  (tinyint(1) stores 3 — no DDL); login admits `== 1` only; one action per
  intent (see §3 "User account status").
  Badge = 44px box, 8px radius, 1px bordered,
  section tint; 24px glyph; centered icon + label-over-count + sub.
  Five-in-one-line grid (inventory: four); linked to filtered queues.
- **Demo-seed tooling (2026-10-17; span and user rules changed 2026-11-14):**
  `dev/maintenance/SEED_Dashboard_Demo_Data.py` plants history so the analytics
  rows can be judged with real spread; `dev/maintenance/UNSEED_Dashboard_Demo_Data.py`
  puts the database back. Run SEED → review → UNSEED, and **always UNSEED
  before the real demo or the defense.** Since 2026-11-14 the span is **one
  month per calendar month from January 2025 through the current month**
  (dates on the 14th, clamped to the month), so This Year, Last Year, every
  quarter, a named month and a week view all hold records, and it creates
  **no demo users** — activity rides on the owner's real accounts. It also
  dumps the database to `dev/maintenance/backups/pre_demo_seed_<date>.sql` before
  the first write.
  Rules that must not be broken:
  - **Backdate the movements.** `crud_*` stamps `stock_movements.created_at`
    at approval time, so a backdated document still lands its flow in today's
    bucket — Last Year and Q3 read zero while the documents claim otherwise.
    `backdate_movements(watermark)` copies `iar.iar_date` /
    `withdraw.date_requested` / `return.date_returned` onto each seeded
    movement after the loop. Check a non-current window before believing a
    seed worked.
  - SEED records `MAX(pk)` per table BEFORE inserting and writes
    `dev/maintenance/demo_seed_manifest.json` before the first write. UNSEED only ever
    issues `DELETE ... WHERE pk > watermark`, so pre-existing rows are
    structurally unreachable. A missing watermark **aborts** — never defaults to
    0, which would mean "delete everything".
  - Primary keys are read from `information_schema`, never guessed. A wrong
    name once defaulted a watermark to 0 and would have wiped a table.
  - Deletion order is child-before-parent, rebuilt from `information_schema`
    (`items` → `iar` is a real FK). On any delete failure the loop rolls back
    and **keeps the manifest** so it can be retried.
  - The only pre-existing rows SEED mutates are `products`; their exact prior
    stock/price/is_active are captured and restored.
  - **Never run an UNSEED whose manifest predates the last wipe.** The
    2026-11-12 manifest still described pre-wipe stock, so replaying it would
    have resurrected obsolete product values; it was moved to
    `dev/maintenance/backups/demo_seed_manifest.stale-2026-11-12.json` instead.
    A manifest older than the newest clean script is stale by definition.
  - Data is created through the app's own `crud_*` helpers, never raw INSERT,
    so stock maths and weighted-average valuation stay consistent. Any read that
    follows a `crud_*` write must use a **fresh connection** (`q1()`/`x1()`) —
    a long-lived cursor keeps its REPEATABLE READ snapshot and sees stale data.
  - The loop must reach `n = 0` (today): the activity feed is strictly
    `CURDATE()`, so without a today pass the panel is empty.
  - `dev/maintenance/backups/`, `*.sql` and the manifest are gitignored. Never commit a
    dump or the manifest.
- **Dashboard analytics — STOCK-FIRST SINCE 2026-11-14 (authoritative; see the
  top START HERE block).** ⚠ The layout line below was updated 2026-12-10:
  both dashboards open with **ONE holder card holding TWO labelled bands of
  five tiles** (10 buttons, not 18): `INVENTORY` [In Stock · Low Stock · Out of
  Stock · Tracked Items · Units On Hand] | `PENDING WORK` [Pending PR ·
  Pending Delivery · Pending IAR · Pending Withdrawal · Pending Return]. One
  `<div class="dashboard-card-container kpi-holder">` wraps
  `{% for band in kpi_groups %}` → `<section class="kpi-band">` →
  `<h2 class="kpi-band-title">` → `.cards-grid kpi-band-grid` → the button
  loop (`data-kpi-kind` per card, `data-kpi-bucket`, `data-kpi-title`), and
  every card opens the `#kpi-peek-overlay` record pop-up. Only THEN the
  analytics below. ⚠ RETIRED — do not rebuild: `kpi_sections`,
  `.kpi-section-title`, `kpi-cols-5`, `.kpi-rows`/`.kpi-row`/`.kpi-group`,
  `_DASH_KPI_ROWS`, `_dashboard_kpi_sections`, the 3-row/two-trio layout, and
  **Asset Value on either dashboard**.
  **Python:** `_DASH_KPI_GROUPS` (band order + titles), `_PENDING_KPI_SOURCES`
  (each module's Pending builder), `_pending_kpi_tile(kind, label, builder)`
  (zero-card fallback), `_dashboard_kpi_groups(stock_kpis)`,
  `_stock_kpi_cards(summary, units_on_hand=…)`. Units On Hand is a Python sum
  of `current_stock` over the `received_only=True` item list the route
  already fetched — never a new query. The inventory peek allowlist includes
  `tracked` (Tracked Items = `summary["total_unique"]`).
  ⚠ **Every tile is the SAME size at every laptop width (2026-12-10).** The
  holder is `grid-template-rows: auto 1fr auto 1fr`, `.kpi-band` is
  `display: contents`, `.kpi-band .cards-grid` is
  `repeat(5, minmax(0,1fr))` with `grid-auto-rows: 1fr` — tiles in a band take
  the band's height, and `.metric-title` keeps a min-height so a long label
  cannot shift its value. Breakpoints: 1180px → 3 columns, 760px → 2,
  460px → 1. The card keeps the OWNER'S `.metric-card` anatomy (icon badge
  beside title+value, caption below, centred); the label/number/caption +
  top-right icon grid ("team mate" design) was reverted 2026-12-08 and must
  not return. Measured 1280/1440/1920 on both sheets: one height per width
  for all 10 tiles (130.9 / 130.9 / 117.2 px), value tops aligned per band,
  zero overflow. Chrome: `admin_dashboard.css?v=14`,
  `staff_dashboard.css?v=12`.
  Category Breakdown was removed, so the analytics are **Low Stock Watchlist
  (70) + Stock Status ring (30)** → **Stock In vs Out with Start/End date
  boxes (70) + Top 10 Items Used (30)** → **Recent Activity taking the whole
  last row** (Admin; Staff reads My Recent Activity). The Runs Out Soon /
  Slow / Idle / ABC round was built 2026-12-08 and then CANCELLED and fully
  reverted at the owner's request — do not rebuild it. The `sf` (Stock Flow)
  scope drives the In/Out chart and Top 10; Admin keeps a second `act`
  (activity) scope, Staff has `sf` only.
  **The bullets below are the HISTORY of the PR-era dashboard (2026-10-17 →
  2026-11-13).** They are kept because their shared chart/layout contracts
  still bind today (grids, `transparent-section`, the scroll chain, the pinned
  y-axis rail, the duplicate-key trap, the offline Chart.js rule, the
  no-donut-sweep rule, multi-year month labels). Anything that names the PR
  stack, the Withdrawn area, Top 10 Withdrawn or the users donut describes the
  retired design — do not restore it. The 2026-10-17 layout it describes was
  KPI row, then **PR by stage (70%) + Active users (30%)** · **Withdrawn crypto
  area (70%) + Top 10 Withdrawn (30%)** · **Inventory Snapshot (50%) + Recent
  Activity (50%)**; Return analytics had already left Admin (the "Pending
  Returns" KPI stayed as a queue counter).
  - **Chart logic lives in ONE module:** `static/js/dashboard_charts.js`, fed by
    a JSON bridge (`<script type="application/json" id="dash-chart-data">`).
    Both dashboards share this file when Staff reaches parity — never inline
    chart JS in a template, never a second copy of these options.
  - **The withdrawn area chart is ANGULAR, not wavy (owner call 2026-10-17).**
    `tension: 0` with `borderJoinStyle: 'miter'` / `borderCapStyle: 'butt'`.
    The original crypto-style pass used `tension: 0.35`, which drew an S-curve
    through every point; the owner wants straight segments and sharp
    peaks/valleys. Never raise tension without asking.
  - **Every series must share the bucket axis.** Since 2026-11-14 that means
    `_stock_flow_series()` over `_admin_bucket_keys()` / `_admin_bucket_labels()`
    — never a hand-rolled second bucketing, or a series drifts out of line with
    the labels beside it. (The PR-era `_admin_period_series()` was deleted;
    `_admin_period_counts()` remains and is still tested.)
  - **Grids:** `.analytics-70-30` / `.analytics-50-50` are declared beside
    `.analytics-grid`, i.e. ABOVE the shared 1100px collapse — placed after it,
    equal specificity wins everywhere and mobile stays 70/30.
  - **Donut:** since 2026-11-14 it is the **Stock Status ring** — In Stock /
    Low Stock / Out of Stock, green / amber / red, matching the stock badges.
    A faint grey track renders behind a full ring so 100% healthy still reads
    as a proportion; an all-zero catalog ghosts all three slices and the centre
    reads "Tracked". The centre count is drawn by a local Chart.js plugin, not
    HTML, and the legend click rewrites its `value`/`label`/`tint`. (The PR-era
    ring counted `Approved_By`; that surface is gone — accounts are read on the
    Users page.)
  - **Snapshot badges:** the admin sheet needs `.status-in-stock` /
    `-low-stock` / `-out-of-stock`. `.status-badge` alone paints an invisible
    border, so without them the column renders as bare text. The snapshot reads
    `get_inventory_items()` — never a new query — so its statuses inherit the
    read-time `effective_reorder_for()` thresholds and agree with the Inventory
    page and the bell for free.
  - **Activity deep links:** rows are today-only (`DATE(...) = CURDATE()`,
    limit 25) and link to `?open=<id>`. ONE shared handler,
    `cpscOpenFromUrl()` in `ui_helpers.js`, finds the page's existing top-level
    `openViewModal(id)` and calls it, then strips the param so a refresh does
    not re-open. All four modules already fetch `/<module>/details/<id>`, so a
    row opens a record the current filter is hiding. **Never add a second
    modal path.** Every morning the panel is legitimately empty — its empty
    state must read as deliberate, not broken.
  - **Every analytics `<section>` carries `transparent-section`.** That class
    is what stops `.dashboard-card-container` drawing one big white card behind
    a whole row (owner call 2026-10-17). The inventory + activity row was the
    one section that had lost it, so both panels floated inside a single
    rectangle. The per-panel `.chart-box` cards stay — only the shared wrapper
    goes. Scroll panels are capped at `max-height: 330px` with a **sticky,
    opaque** `<thead>` — never make that header translucent or rows read
    through it.
  - **One period filter, one label, three analytics (2026-10-17).** ⚠
    **SUPERSEDED (2026-10-18) — the filter is now PER CARD.** The header
    period filter drove **PR by stage**, **Withdrawn** and **Top 10 Withdrawn
    Products** off one shared period, so filtering PR also moved Withdrawn.
    The owner asked for each card to filter only itself, so there are now TWO
    independent scopes, described below. The rest of this law still holds for
    each scope on its own: the period drives the chart and its pill shows the
    same label, so a card can never disagree with its neighbour.
    They share the single `start / end / granularity` tuple resolved by
    `_admin_scope_period()`, so a card can never disagree with its neighbour.
    Top 10 is already period-aware: `_admin_top_items()` takes
    `start`/`end`/`bounded` and the dashboard passes `limit=10`. **Every
    period-bound card repeats the active label as a `.card-count` pill**, so the
    reader never has to look up to the header to learn the window. A card showing
    both the pill and a drill-down link wraps them in `.card-header-side`;
    `.card-count` is capped at `190px` with an ellipsis (a custom-range label is
    long) and every period pill carries `title` for the full text.
  - **EACH CARD CARRIES ITS OWN FILTER (owner call 2026-10-18; scopes renamed
    2026-11-14).** The admin dashboard has two **scopes**: `sf` (Stock Flow)
    and `act` (Recent Activity); the Staff sheet has `sf` only.
    - `sf_*` → the **Stock In vs Out** chart **and Top 10 Items Used** beside
      it, which rides on it (it has no funnel of its own and its pill names the
      Stock Flow window).
    - `act_*` → the **Recent Activity** card only.
    The URL parameters are prefixed with the scope (`sf_chart_filter`,
    `act_period`, …), so applying one card's filter never disturbs the other.
    `_admin_scope_filter(args, scope, today)` parses a chart scope and returns
    its period, label, count badge and raw values; `_admin_activity_filter`
    does the same for the activity ledger. **The panel's form carries the other
    scope's values as hidden fields** — that is what makes them survive a
    submit. Top 10 therefore MOVES with the Stock Flow filter and does NOT move
    with the activity filter. A Top 10 total that changed when only the
    activity card was filtered would be a bug.
  - **The filter panel is cut down to DEFAULTS ONLY (owner call 2026-10-18).**
    One group, three fields: **Period**, **Year** (for a month view) and
    **Week** (of that month). The By Date and By Year custom ranges are
    **GONE**, and with them the `filter_mode` machinery, the
    "impossible filter" warnings (a future start year, an end year before the
    start year) and the `year` bucket type. Deleting them fixed the complaint
    that produced them. `_admin_scope_period(chart_filter, filter_year,
    filter_week, today)` is the whole resolver.
    - **Weeks of a month**: 1–7, 8–14, 15–21, and the 4th week runs from the
      22nd **to the end of that month** (so no day is orphaned). A week is
      bucketed BY DAY, which the chart code already supported — no new bucket
      type. A week is ignored for a non-month period.
    - The label reads `March 2025` or `2nd Week of March 2025`.
    - Both dashboards use this panel today. The second IIFE in
      `filter-panel.js` (the legacy family-exclusion machinery) is kept for the
      module list pages' older panels — it no-ops on the dashboards, which have
      no `#filter_mode_input`.
  - **Every named period spans its FULL calendar extent — never truncated at
    today (owner call 2026-10-17).** `DEFAULT_ADMIN_PERIOD = "This Year"` is the
    dashboard default, so it opens on **12 buckets**. This Year/Last Year = 12
    months, Q1–Q4 = 3 months, a named month = every day of that month. An
    in-progress period therefore still shows the months that have not happened
    yet, so a reader can see "this month simply has no records" instead of
    wondering whether the chart broke. Only **Custom** is taken literally.
    "All Time" is finally truthful — it runs from `_earliest_activity_date()`
    (a NULL-safe `MIN` over all four modules) to the end of the current month,
    and is now `bounded=True` so Top 10 obeys the same window. Because the
    default is a real period, `active_filter_count` compares against
    `DEFAULT_ADMIN_PERIOD`, not the literal `"All Time"` — otherwise the funnel
    would show a filter the user never applied.
  - **Exactly ONE filter family is in charge (owner call 2026-10-17).** The
    Admin filter panel is three visibly separated groups — **Defaults** (period
    + year-for-month), **Custom Filters → By Date**, **Custom Filters → By
    Year**. Left loose they fight each other: a period silently overrode the
    custom inputs and the analytics looked broken. The server owns the decision.
    A hidden `filter_mode` field (`_FILTER_MODES = ("default","date","year")`)
    says which family is active, and the route **trusts it over the raw
    inputs**: the inactive family's values are discarded rather than merged, so
    a filter can never override another. Hand-written or stale URLs are still
    safe — a missing/unknown `filter_mode` infers from whichever custom pair is
    complete, else falls back to `DEFAULT_ADMIN_PERIOD`; an incomplete, future
    or inverted range also falls back rather than erroring. Because only one
    family counts, `active_filter_count` is `0` for an untouched default and
    `2` for either custom pair. `filter-panel.js` mirrors this (zero per-page
    code, bound by the presence of `#filter_mode_input`): touching a family
    clears the others and dims the inactive groups via `.is-muted`.
  - **Year-range granularity, over a FIXED ten-year window ending at the
    current year (owner call 2026-10-17).** Year mode resolves to
    `chart_filter="YearRange"` → `granularity="year"` → buckets labelled
    `2016`, `2017`, … handled by the `("Y", year)` tuple in
    `_admin_bucket_keys()` and folded into the year bucket by
    `_stock_flow_series()`. The label reads `Year 2025` or
    `Years 2020 → 2026`. **`_YEAR_MIN = now - 10`, `_YEAR_MAX = now`**, and both
    selects list the same 11 options newest-first. This span went through three
    shapes and the reason matters: it was once derived from
    `_earliest_activity_date()` (offering only the years that hold records, and
    rejecting any future year), then widened to a fixed `1995 .. now+10` (which
    reached back far enough but let a *future start year* be chosen, making
    "end before start" a one-click mistake). The settled rule is a plain ten-year
    window ending today. **Widest span is therefore 11 buckets — below the
    13-bucket horizontal-scroll threshold, so a year range never scrolls** (By
    Date ranges and the month view still do). Both the year pair **and** the
    month-view `filter_year` validate against the same bounds, so the dropdown
    and the server can never disagree about which years exist.
    **An EMPTY `filter_year` must resolve to `None`, never `today.year`
    (fixed 2026-10-31).** It used to default to the current year, which
    silently turned every unfiltered visit into a *month* view — the card then
    showed `January … December` of one year while its pill claimed `This Year`,
    and `active_filter_count` disagreed with what the user had chosen. The
    resolver now returns `None` and the period is taken literally.
  - **Multi-year month labels carry the year; single-year ones do not (owner
    call 2026-10-21, extended 2026-10-31).** `_admin_period_counts()` computes
    `multi_year = start.year != end.year`; only then do month buckets render as
    `Mar 2025`. A window inside one calendar year keeps bare `Jan` / `Feb`.
    **Never reintroduce the `Oct '25` apostrophe form** — the owner rejected it.
    The year-range buckets (`2016`, `2017`, …) are unaffected.
  - **An impossible filter must say WHY, never fall back silently (owner call
    2026-10-17).** `?year_from=2036&year_to=2019` used to be discarded, fall back
    to `This Year`, and look like "the filter is broken". Now: the End select
    disables options earlier than Start (and vice versa), the pair is checked
    again on submit so it cannot leave the browser, an inline
    `#year_range_error` names the problem, and the server flashes the same
    reason for any crafted/stale URL that still gets through. `year_wanted`
    scopes that flash so a stale URL carrying year params while **Defaults** is
    active does not raise a warning about a filter nobody is looking at.
  - **Horizontal scroll for long ranges (owner call 2026-10-17).** A custom date
    range or a multi-year window can yield 40+ buckets, which turn the axis into
    overlapping text in a 70%-wide column. Only the **Stock In vs Out** chart
    opts in via `data-chart-scroll` inside a
    `.chart-scroll-host`; `applyScrollWidth()` sets a `min-width` on the inner
    wrap once `> 13` buckets (`SCROLL_BUCKET_PX = 44`) and sets
  `data-scrollable`, which adds 16px so the scrollbar does not clip the last
  bucket. **The donut is never wrapped**, so it keeps resizing. Below the
  threshold nothing is written, so the common case is byte-identical.
  - **The scroll chain is load-bearing, and the legend lives OUTSIDE it (owner
    call 2026-10-17).** Two traps, both hit for real:
    (1) `.analytics-70-30` / `-50-50` / `.analytics-grid` must use
    `minmax(0, …)` tracks **and** `.chart-box` must set `min-width: 0`. A grid
    item's default `min-width: auto` resolves to its min-**content** width, so a
    1428px canvas silently blew the whole 7fr card — and the page — wider and
    `overflow-x: auto` never engaged. Symptom: the card spans the full screen
    and there is no scrollbar anywhere.
    (2) A Chart.js legend is painted **inside the canvas**, i.e. inside the
    scroll area, so it scrolled sideways with the plot and the scrollbar could
    only ever land *under* it. `drawFlow` therefore sets `legend: { display:false }`
    and renders the key as HTML into `<div class="chart-legend"
    data-legend-for="dashFlowChart">` **after** the host — giving plot → scrollbar
    → legend. Use `renderHtmlLegend(canvasId, items)` for any future scrollable
    chart; the donut keeps its canvas legend because it is an interactive
    control surface, not a static key.
  - **Pinned y-axis: the rail is a SIBLING of the scroll host, and the canvas
    must reserve NO gutter (owner call 2026-10-17).** A canvas is one bitmap, so
    part of it cannot be made sticky — the only way to keep the scale readable
    while the plot scrolls is to draw it as HTML *outside* the scroller. The
    load-bearing half is the matching rule: `afterFit: scale => scale.width = 0`
    plus `ticks.display: false`. Any gutter reserved inside the canvas is itself
    inside the scroll area and will slide **under** the rail, putting labels on
    top of bars. Tick values and pixel positions are read back off the live scale
    in `afterDraw`, so the rail cannot drift and a resize re-renders it free.
    **The pixel lookup is `y.getPixelForValue(value)` (fixed 2026-11-14).**
    `getPixelForTick()` takes a tick *index* in Chart.js v4 and silently returns
    `null` for a real value past the last index, after which `px.toFixed()`
    throws and the rail stays blank — the symptom that only appeared once the
    axis had more than a couple of ticks. Guard with
    `typeof px !== 'number' || !isFinite(px)`; `isFinite(null)` is true.
    **✅ RESOLVED 2026-10-31.** The "no y-axis / blank Withdrawn card" was a
    *pre-settle timing artifact*, not a layout bug: `renderYAxisRail()` used to
    bail out when `chartArea` was absent or zero-height, and `settleCharts()`
    never re-drew the rail after its `update('none')`, so the rail could stay
    empty permanently. `renderYAxisRail()` now keeps the last good rail instead
    of wiping it, and `settleCharts()` explicitly calls
    `renderYAxisRail(chart, chart.canvas.id)` after every settle. Verified: 5
    ticks on both rails on default, `Last Year` and `All Time` views. If this
    ever regresses, measure the rail's `children.length` after settle — do not
    re-open it as a layout investigation.
  - **`flex: 1` inside an AUTO-HEIGHT column can collapse to 0 — NOT the cause
    of the 2026-10-18 blank card.** Kept as a warning for future chart boxes.
    `.chart-plot` is `flex: 1; min-height: 0`
    inside `.chart-box`, which is a *content-sized* flex column. Basis `0` plus
    `min-height: 0` can resolve the box to **zero height**; the
    `.chart-canvas-wrap` `min-height: 300px` then overflows and is clipped by
    `.chart-scroll-host { overflow-y: hidden }` — producing a card that renders
    nothing at all. Give the plot an explicit `min-height` (or `flex-basis:
    auto`) so it cannot collapse, and re-measure `getBoundingClientRect()` for
    `.chart-plot` / `.chart-scroll-host` / `.chart-canvas-wrap` / `.y-axis-rail`
    before guessing at any other cause. (Measured 2026-10-31: the plot area was
    a healthy 272px, which is how the timing explanation was confirmed.)
  - **NEVER declare the same key twice in one object literal (owner call
    2026-10-17).** `drawPr`'s `options` carried `plugins` twice; JS resolves
    duplicates silently (last wins), which erased `legend:{display:false}` and
    the whole `tooltip` block. One invisible cause, two unrelated-looking
    symptoms: the canvas legend reappeared at its default `position:'top'`
    (a second legend) and the pinned-axis plugin was never registered (no scale
    numbers). **`node --check` cannot catch this** — it only parses. A
    `verify_no_dup_keys.py` guard was written for exactly this and is
    deliberately scoped to the chart/filter modules; it embeds a self-test that
    re-injects the original defect and asserts it is still detected.
    ⚠ **That script is NOT in the repository (checked 2026-11-01)** — only
    `dev/maintenance/VERIFY_Settings_Profile.py` is committed. Re-create it before
    relying on the word "guard" anywhere below.
  - **No entrance sweep on the donut (owner call 2026-10-17).** A doughnut
    animates `circumference` off requestAnimationFrame, and the page arms a
    0.9s cascade settle plus a view-transition morph; a donut that starts
    sweeping mid-transition can have its rAF loop starved, leaving a half-drawn
    ring that never completes (the owner confirmed it persisted well past a
    second, so it was a stall, not a transient frame). It is now
    `animation: false`. Bars keep theirs — they grow along an axis and read
    fine from a partial state. All three charts are registered in
    `liveCharts` and re-fitted by `settleCharts()` (`resize()` + `update('none')`)
    on window load, after the settle, and on `visibilitychange`.
  - **NEVER bulk-edit templates with PowerShell `Get-Content`/`Set-Content`.**
    The round-trip re-encodes UTF-8 as cp1252 (Set-Content defaults to ASCII),
    destroying `₱`, `—`, `✕`, `→` and stripping the BOM — 20 templates were
    wrecked by one command before this was caught. **Use the `edit` tool, or a
    Python script opened with `encoding="utf-8"` and written as raw bytes.**
    After any bulk template edit, assert: every file decodes as UTF-8, and the
    diff contains only the intended lines.
  - **Chart.js is VENDORED LOCALLY — never point it at a CDN (owner call
    2026-10-18).** The demo machine has no reliable internet, and a missing
    library would leave the analytics blank. `static/js/chart.umd.min.js` is
    Chart.js **v4.4.1** (UMD, MIT, 205,399 bytes, SHA-256
    `D2AF8974E95271638772E9E9524DB5B9A6F58D6EC2D5D781400447B4A31C681E`),
    downloaded from jsDelivr, **committed** (not gitignored) and loaded by
    `admin_dashboard.html` and `staff_dashboard.html` as
    `{{ url_for('static', filename='js/chart.umd.min.js') }}?v=1`. There is
    **no CDN fallback** — the owner asked for a hard offline guarantee.
    `dashboard_charts.js` is the only file that calls `new Chart()`, so those
    two pages are the only ones that need it, and the library loads
    synchronously before `dashboard_charts.js` so `typeof Chart` is defined
    when `boot()` runs. The `if (typeof Chart === 'undefined')` guard stays as
    the safety net: a missing library leaves the server-rendered empty states
    up instead of crashing the page. `verify_offline.py` was written to enforce
    all of this, including that the file is served byte-for-byte — ⚠ **it is
    absent from the tree as of 2026-11-01**, so nothing currently checks it.
    The other two external references are **decorative and already have a
    local primary**: the login background uses local `cpsc_bg.jpg` (the
    Unsplash URL is the layer *under* it) and the sidebar logo uses local
    `cpsc_logo.png` (Wikimedia is only the `onerror` fallback). So the app as
    a whole needs **no network at all**.
  - **A trigger's panel must exist BEFORE the script that binds it (owner
    call 2026-10-18).** `filter-panel.js` looks the panel up by the trigger's
    `aria-controls`, so the panel has to be in the DOM when the binder runs.
    The panels were emitted AFTER the script tag, so the first pass found no
    panel — and the funnel did nothing when clicked. The panels now sit before
    `dashboard_charts.js`. A `verify_filter_bindings.py` script was written to
    assert that order on the **rendered** page — ⚠ **it is not in the tree as of
    2026-11-01**; the order is currently upheld only by reading the template.
  - **Claim a bound flag only AFTER the element is in hand.** The binder used
    to set `data-trigger-bound` / `data-panel-bound` *before* looking the
    panel up, so a trigger whose panel had not been parsed yet was flagged and
    then abandoned — and the later pass skipped it. That is the whole class
    of bug: **look the target up first, then claim it.** The same rule applies
    to every "bind once" flag in this codebase.
  - **Templates are CRLF. Keep them that way.** A macro block inserted with
    plain LF, and a surgical replace that left a lone CR, produced a MIXED
    file — which is how the panel calls ended up glued onto the `tojson` line.
    When you write a template from Python, detect the line ending
    (`"\r\n" if "\r\n" in src else "\n"`) and preserve it; when a bulk script
    touches many templates, normalise them all to CRLF and check the result
    with `CRLF == total \n`. The six print sheets are the historical
    exception (pure LF in HEAD) — leave them alone unless you are editing
    them.
  - **Cache-busting `?v=` goes AFTER the closing paren AND outside `{{ }}`.**
    The only valid form, already used by `glass-theme.css`, is
    `{{ url_for('static', filename='js/x.js') }}?v=4`. Putting it inside
    `url_for(...)` makes it a third argument; putting it inside `{{ }}` is
    invalid Jinja and **500s the page**. Both mistakes were made and both were
    caught only by a render test, never by reading the diff.
  - **A hand-written JS scanner needs regex-literal detection.** `.replace(/"/g,
    '&quot;')` contains a quote inside a *regex*; without handling it the
    scanner treats it as a string opener and silently swallows the rest of the
    file. Comments must also be checked before quotes, or an apostrophe in a
    `// ...` comment does the same.
  - **Check what a verifier actually asserts before trusting red or green.**
    `verify_plain_card.py` asserts a `.chart-box-plain` rule that exists in
    neither HEAD nor the worktree — a verifier for an abandoned design, not a
    regression. A guard that cries wolf gets ignored, which is worse than none.
  - **Emoji → sprite icons (2026-10-17).** `i-clock`, `i-empty` and `i-alert`
    were added to `action-icons.js` and the dashboard empty states, printer
    buttons and product warning now use inline SVG. **Standalone print sheets
    are excluded on purpose** (`pr_print`, `delivery_iar_print`,
    `inventory_print`, `withdraw_print`, `return_print`,
    `reports_compare_print`) because they load no sprite — adding the script to
    a paper sheet would put a `<use>` reference on the printout.
  - **Donut = Active / Pending / Rejected, never "Not active" (owner call
    2026-10-17).** Three real account states (`Approved_By` 1 / 0-NULL / 2), so
    the queue is legible at a glance; an "everything else" bucket told the
    reader nothing. Colours deliberately match the PR stages — green / amber /
    red. **The legend is the control surface:** clicking a state moves the
    centre number and its caption to that state, and the centre plugin reads
    `value`/`label`/`tint` from `options.plugins.dashDonutCentre` rather than
    hardcoding Active. A faint `USER_GHOST` track keeps a 100%-Active ring
    readable as a proportion; the tooltip always shows the real count.
  - **No filter cluster in either dashboard header (2026-11-14).** Both
    headers keep only the bell; every funnel now sits in the card it filters.
    The shared `filter-panel.js` still binds it with zero per-page code, and
    labels + pills render black.
  - **The filter lives on the cards it filters (owner call 2026-10-18).** On
    both dashboards the funnel sits in the **Stock In vs Out** card header —
    immediately BEFORE the `.card-count` pill, so the trigger and the value it
    produced sit together — and on Admin a second funnel sits in **Recent
    Activity**. A funnel means "this card is filterable": the KPI strip, the
    Low Stock Watchlist, the Stock Status ring, the Category Breakdown and Top
    10 (which rides on Stock Flow) have none.
  - **ONE PANEL PER SCOPE, and the scope is named by `aria-controls`.** There
    are two panels on Admin (`chart_filter_panel_sf` + `activity_filter_panel`)
    and one on Staff (`chart_filter_panel_sf`), each rendered by a Jinja macro,
    so the markup is written once. `filter-panel.js` looks a panel up by the
    trigger's `aria-controls`. **The macros take `year_options` (and, on
    Admin, the other scope's params) as arguments**: a Jinja macro sees only
    its own parameters and the globals, never the render context, so a context
    variable used inside one must be passed in or it renders empty.
  - **Top 10 Items Used RIDES ON THE STOCK FLOW FILTER (owner call 2026-10-18).**
    It has no funnel of its own; the Stock In vs Out filter drives it, and its
    pill names that window with the tooltip "Filtered by the Stock Flow
    filter". The backend agrees: `_admin_top_items(...)` is called with
    `bounded=True` and the **sf** scope's start/end, so the ranking obeys
    exactly the window the label claims. (It was briefly an all-time,
    unfiltered card with a muted "All Time" pill — that was correct under the
    old shared-filter model, and was changed back when the scopes became
    independent. If you ever make Top 10 period-bound again, the pill must
    follow the active label AND the query must be bounded — a label that
    disagrees with the data is a lie.)
  - **The Chart Filters panel is ONE body-level card, placed by script
    (owner call 2026-10-18).** It used to be `position:absolute` inside the
    header's `.filter-wrap`. It is now `#chart_filter_panel_<scope>` inside
    `#chart-filter-form`, a **direct child of `<body>`**, and
    `filter-panel.js` measures the clicked funnel and sets `left`/`top` on a
    `position:fixed` panel (right-aligned to the funnel, clamped to the
    viewport, and repositioned on scroll/resize). Two reasons this is body
    level and not per-card:
    (1) a panel nested in a card subtree inherits that card's stacking
    context and can slice behind later content;
    (2) duplicating the panel into each card would give it two elements with
    the same `id="filter_mode_input"`, and `filter-panel.js` reads that id with
    `getElementById` — so the second card's form would drive the first
    card's inputs. **One panel, many triggers.**
    The fixed-position override is SCOPED to `.filter-overlay-form` in
    `admin_dashboard.css` on purpose: the shared `.filter-panel` rule in
    `modals.css` still serves the module list pages, which use the legacy
    `.filter-wrap` + absolute panel.
  - **`filter-panel.js` binds TWO patterns, and BOTH must keep working.**
    (1) **LEGACY** — the module list pages and the Staff dashboard: each
    `.filter-wrap` holds a funnel `.filter-btn` and a `.filter-panel`
    absolutely positioned inside that wrap, so the script only toggles `.open`.
    (2) **SCRIPT-PLACED** — the admin analytics cards, as above. A past pass
    replaced (1) with (2) and **silently killed the filter dropdown on all 16
    list pages**, including the whole Staff set, because every test only ever
    rendered `/admin_dashboard`. `verify_filter_bindings.py` was written as the
    guard: it checks that every `.filter-btn` in every template is reachable
    through one of the two paths, and that the JS binds both. ⚠ **It is absent
    from the tree as of 2026-11-01** — until it is restored, a filter change
    needs a manual check on one legacy list page AND `admin_dashboard`.
  - **The pop-out must stay ATTACHED to its funnel (owner call 2026-10-18).**
    The panel is placed below the funnel, right-aligned with it, 8px away. If
    it does not fit below it flips above — but ONLY when it fits there. If it
    fits neither way it is **capped and scrolls internally**, never detached.
    The earlier fallback pinned a too-tall panel to the bottom of the viewport,
    which left it floating in the middle of the screen and "in front" of
    everything; the owner caught it on screen.
  - **A card header holds at most two right-hand items, so group them.**
    `.card-header` is `justify-content: space-between`: with three children
    (h3, funnel, pill) the funnel would drift into the middle of the card.
    The funnel and the pill therefore live inside `.card-header-side`
    (`display:flex; gap:10px; flex:0 0 auto`), the same wrapper Top 10 uses
    for its pill and drill-down link. `.card-header h3 { min-width: 0 }` lets
    a long title wrap instead of squeezing the pill out.
- **Skeleton contract:** `1200ms`, login-only via server `?welcome=1`
  (`show` class first-paint, flag cleaned by `replaceState`); sidebar lives
  outside `#main-dashboard-content` so nav never fades or animates.
- **Toasts:** server flashes + client `showToast()` twin (same card markup,
  category → `i-check`/`i-x`/`i-bell` + circled tint); flash text is
  emoji-free. One `#toast-container`-scoped block in `modals.css` beats all
  per-page duplicates. Interactive layer: GET-only interceptor, ~850ms
  delayed submit/nav for filter/search/refresh (POSTs never intercepted).
- **Form submits + flashes (hard-won):** NEVER `fetch`-POST a flash +
  redirect form — fetch follows the redirect internally and consumes the
  flash queue, so the visible navigation shows no toast (killed PR saves
  twice). Use native submit; keep the disabled ⏳ button for double-guard.
- **Pending-only edits:** PR/User/Withdraw/Return all edit Pending records
  only (server re-checks status in-transaction). V1 = header + qty/condition
  on the same line set (no add/remove); identity fields frozen (numbers,
  links). Withdraw qty can't drop below already-returned. **Return (2026-12-08)
  revalidates each line against `current_stock − other Pending direct slips`
  with its own slip excluded, and no condition auto-approves on save — every
  slip waits for Admin approval.** RBAC: only User edit is admin-only. The
  Return picker lists Equipment with `current_stock − pending > 0`.
- **Delete = Pending-only + own-admin-password gate:** trash (`i-trash`)
  buttons render Admin-only on Pending rows (PR/IAR/Withdraw/Return/User/
  Product); confirm modal → password modal (`auth-box`, `autocomplete=
  new-password`) → native POST; routes re-check role + `BINARY` password +
  status + children (`pr_items`/`iar_items`/`withdraw_items`/`return_items`
  cascade; catalog/history/users-with-records blocked, self-delete blocked).
  Approved records stay immutable history. Zero new hover CSS (global
  red-Cancel + `btn-confirm-go` green already win).
- **Filters:** anchored panel = relative wrap + absolute card + `.open` toggle + native mini-form; Start/End dates where applicable; Cancel + green Apply + Clear link; count badge = result rows (dot when empty); dashboard chart exception (no rows → active-count). Backend ranges validated (never future, from ≤ to).
- **Bell:** `crud_notifications` single source; rows link filtered; own-voice labels; no Welcome (username + role pill + avatar). The bell is bound by `static/js/filter-panel.js` (`toggleNotif` / `bindNotifs`, `data-notif-bound`, Escape + outside-click close) — **any sheet rendering `.notif-bell` must load that script**, which is exactly what the two Settings sheets were missing until 2026-11-02. The header `.user-avatar` is wrapped in `<a class="user-avatar-link">` on every admin and staff sheet, pointing at that role's Settings page (Admin → `admin_settings`, Staff → `staff_settings`); the link is inline-flex/40px so the header geometry does not move, and there must be exactly one per sheet.
- **Print family:** standalone sheet, `@page` portrait, screen toolbar hidden
  on paper, repeating `thead`, same-tab + `history.back()` Close (no
  `target="_blank"` anywhere). PR (meta-free official doc, fixed VIOS
  signatory), merged multi-fund (per-row fund, screen-only trace strip),
  IAR (photo-mirror + signatory baselines), 20-row Withdrawal Slip
  (`CPSC-SUP-F015`), filter-aware Inventory List, Return Slip (IAR skeleton,
  no doc-code strip).
- **Reports pages (2026-11-02).** Six screen templates + one print sheet, and
  they follow the frozen rules above rather than inventing a look.
  - **Hub = one grouped card grid, not a table of links:** Transaction
    Registers (PR · IAR · RIS/Withdraw · Return), Stock Reports (Inventory ·
    Stock Movement Ledger), Performance (the comparative card), then the
    Record Lookup box. Cards reuse existing sprites (`#k-pr`, `#k-iar`,
    `#k-withdraw`, `#k-return`, `#n-inventory`, `#k-check`, `#n-reports`) —
    no new glyph was drawn. `HUB_GROUPS` in `core/report_specs.py` is the source,
    so a card cannot point at a kind that does not exist (asserted in tests).
  - **A register reuses the LEGACY filter pattern,** `.filter-wrap` +
    `.filter-btn` + `.filter-panel` (the panel rule lives in
    `modals.css:744–767`), bound by `filter-panel.js` with zero per-page JS.
    Do **not** port the body-level script-placed panel here: that pattern
    exists for the dashboard's two independent scopes, and a reports page has
    one scope.
  - **The Range select is the only thing that enables From/To.** Default is
    This Year; `static/js/reports_filters.js` toggles `[data-custom-range]` on
    `[data-range-select]` change, and the **server ignores `date_from`/
    `date_to` unless `range=custom`** — a stale pair can never silently win.
    An impossible custom range falls back to the default window, flashes
    why, and refuses to print (see §3).
    **The script must clear `is-disabled` from the `.filter-field` CHILDREN,
    not only from the row (fixed 2026-11-02).** Both registers render
    `class="filter-field{% if range_key != 'custom' %} is-disabled{% endif %}"`,
    and `reports_extra.css` gives `.filter-field.is-disabled`
    `pointer-events: none`. Toggling the row alone left the date inputs enabled
    (`disabled=false`) but unclickable — the reported "can't pick or type a
    date after choosing Custom range". Verified in headless Edge: default →
    `pointer-events:none`, Custom → `auto`, back to default → `none`.
    `dev/tests/test_reports.CustomRangeToggleTests` guards the class removal.
    `reports_filters.js` is at `?v=2` on both registers (it was `?v=1`).
  - **Every register carries a period pill and a KPI strip,** and
    `active_filter_count` is 0 at the untouched default. Without the pill a
    printed register and its screen can disagree about their own window.
  - **Register page order is system default (2026-11-02):** Header → KPI
    strip → search/action toolbar → records table. The strip is
    `.report-kpi-grid` of `.metric-card`s — the EARLIER `.summary-strip`
    markup is gone (its CSS block was deleted, not just unused). KPI cards
    must stay visually identical to the dashboards: same classes, 44px
    `.metric-badge`, 24px `.kpi-icon` from `kpi-icons.js` (added to the
    register `<head>`), `badge-<tone>`, `metric-sub` caption. Measured live,
    a dashboard card and a register card return byte-identical computed
    styles.
  - **The back button sits directly AFTER Refresh** on every report page
    (register, dossier, comparative), uses `#i-back` and
    `url_for('reports_hub', menu=1)`, and is titled "Back to Reports Menu".
    It is the ONLY way to clear the resume state; do not move it before
    Refresh and do not point it at `/reports` without `menu=1`, or the hub
    will bounce the user straight back to the report they just left.
  - **The horizontal scrollbar is mirrored above the table (2026-11-02).**
    `.rpt-table-card` sets `overflow: visible`; the inner `.rpt-table-scroll`
    keeps `overflow-x:auto`, and a sticky `.rpt-scroll-mirror` (with
    `.rpt-scroll-spacer` at `table.scrollWidth`) is bound two-way by
    `static/js/reports_table_scroll.js` — the native bottom bar still works,
    but the reader never has to scroll a long register to the last row to
    pan sideways. The script measures `--rpt-mirror-top` from the sticky
    header, activates the mirror only when the table really overflows
    (`is-active`), and re-measures on resize / `fonts.ready` /
    `ResizeObserver`. All rules are scoped to `.rpt-table-card`, so the
    comparative tables (and their compare modal body) are unaffected.
    `table { min-width: 1100px }` still means a narrow window scrolls — the
    mirror makes that reachable, it does not remove it.
  - **Missing badge classes render as bare text.** `admin_reports.css` /
    `staff_reports.css` define none of `.badge-received`,
    `.badge-incomplete`, `.badge-issued`, `.status-in-stock/-low-stock/
    -out-of-stock` or `.chip-partial/-complete` — `reports_extra.css` owns
    them, exactly like the dashboard snapshot's status badges. Adding an IAR
    or inventory column without the class is the documented snapshot trap.
  - **`reports_extra.css` is linked as its own `<link>` with `?v=2` OUTSIDE
    `{{ }}`** (`...css') }}?v=2`, bumped 2026-11-02 for the KPI + mirror
    rules). `action-icons.js` moved to `?v=5` on the report sheets for
    `i-back`; `reports_table_scroll.js` loads at `?v=1` on the registers only.
    No other template's `?v=` moved, and none was edited to make room.
  - **`table { min-width: 1100px }` in both reports stylesheets means the
    Stock Movement Ledger scrolls horizontally at 1280px by design** (its
    inner `.table-card` owns `overflow-x:auto`). Never "fix" that by
    shrinking fonts, and never narrow `min-width` for one register.
  - **One shared print sheet renders all six registers**
    (`Templates/reports_register_print.html`): `.doc-head`, `.meta-grid`
    (Report · Period · Total records · Generated on · Generated by · Filters
    applied), `<colgroup>` sized from `columns|length`, repeating `thead`,
    tfoot totals, `.screen-bar` hidden in `@media print`. Deliberately not
    invented: document codes (`CPSC-SUP-…` belongs to the accountable slips),
    signatory blocks, letterhead claims. It loads **no sprite script** (same
    rule as every other print sheet).
  - **The record dossier prints through the four official sheets — there is
    no fifth print sheet.** `_build_dossier()` sets `print_url` to the
    existing `pr_print_view` / IAR / withdraw / return endpoints and
    `open_url` to the module list `?open=<id>`; `cpscOpenFromUrl()` only
    works on those four list routes, so a dossier link that points anywhere
    else silently does nothing.
  - **Compare Selected opens a modal, and that modal owns its chrome
    (owner request 2026-11-02).** The comparative pages load only
    `admin_reports.css` / `staff_reports.css`, and in this project
    `.modal-overlay` / `.modal-box` are defined **per page sheet** (the Staff
    shell defines neither) — so those two files carry the `.compare-modal`
    block. It is a body-level sibling of `.main-wrapper` (never inside a card
    subtree), `position: fixed` at `z-index: 9999`, shown by `.open`, so it
    cannot render on first paint. Close = footer Close + Esc + backdrop;
    Print = "Print Comparison" (same tab). **Never turn the button back into
    a GET navigation** — that is what pushed the merged ledger down to the
    bottom of the page.
  - **`reports_compare.js` is cache-busted on the comparative pages only**
    (`?v=2`, 2026-11-02). No other template loads it, so no other `?v=` moved.
- **Report table scroll contract (2026-11-02, owner-driven).** The native
  bottom horizontal scrollbar is GONE; the mirror strip above the header is
  the only horizontal control, and the `<thead>` follows the page as it
  scrolls. Load-bearing pieces, all in `reports_extra.css` +
  `reports_table_scroll.js`:
  - `.rpt-table-scroll { overflow-x: clip; overflow-y: visible; }`. A clip
    container is **not** a scrollport, so `thead th { position: sticky; top:
    var(--rpt-sticky-top) }` resolves against `.main-wrapper` — the same
    scrollport the page header and mirror use. `overflow-x: auto` or `hidden`
    would make the wrapper the sticky ancestor and bury the header.
  - Panning is `table.style.transform = 'translateX(-Npx)'`, clamped to
    `scrollWidth - clientWidth`, driven by the mirrored bar's `scrollLeft`.
    **Never** set `wrap.scrollLeft` in the clip branch; there is nothing to
    scroll.
  - `reports_table_scroll.js` writes `--rpt-mirror-top` on the mirror and
    `--rpt-sticky-top` on the wrapper (`base + 24` while the mirror is
    active, `base` when it is not), where `base` is measured from
    `.top-header` and `.main-wrapper` — never hardcode a pixel offset.
  - `@supports not (overflow: clip)` keeps the legacy two-bar path
    (`wrap.scrollLeft`); there the header cannot stick to the page, but
    horizontal access still works. Do not delete the fallback.
  - The contract covers all six registers, both comparative ledgers, the
    dossier **Line Items** card (`.dossier-card.is-scroll`) and the shared
    `_reports_compare_body.html`. The compare MODAL body keeps its own
    scrollport with `thead th { top: 0 }`.
  - **The comparative pages never loaded `reports_extra.css`** until
    2026-11-02, so the wrapper computed `overflow: visible` and the mirror
    was inert. Both now link it (`?v=3`); keep that link, or the contract
    silently disables itself on that page.
- **Hub icons are sprite references (2026-11-02).** `HUB_GROUPS` cards declare
  a glyph (`k-pr`, `k-iar`, `k-withdraw`, `k-return`, `n-inventory`,
  `k-movement`) and the template renders `<use href="#…">`, so the hub sheet
  MUST load `kpi-icons.js` (plus the other two sprites). Five cards were blank
  because it did not. `k-movement` is the opposed in/out arrows added for the
  Stock Movement Ledger card — it replaced `k-check`, which read as
  "verified", not "moved".
- **Inventory stock-movement modal (2026-11-02).** The Inventory Ledger has
  its OWN history surface, deliberately separate from the Reports register
  (same `get_stock_movement_rows()` query, different presentation):
  - Toolbar button `.btn-action.btn-history` (`#i-ledger`) inside
    `.filter-controls`, beside Print and the filter funnel.
  - Body-level `#stock-movements-modal` (sibling of `.main-wrapper`, fixed,
    `z-index: 9999`, `.open` to show) — never inside a card subtree.
  - `GET /inventory/stock-movements` (`inventory_stock_movements`) returns
    JSON `{ok, html, count, error}`. It answers **401 JSON** when the session
    expired, because a fetch cannot surface an HTML redirect. It renders
    `_inventory_stock_movements_body.html` with the FULL ledger (no period,
    no filters) and totals In/Out; never sums `balance_after`.
  - `stock_movements_modal.js` refetches on every open, renders loading /
    error / empty states, and closes on footer Close, Escape and backdrop.
  - `.sm-modal-body` is the scroll container; `.sm-table thead th` is
    `position: sticky; top: 0`, so the header follows the rows inside the
    modal.
  - Do **not** link the ledger to `/reports/stock-movement`, and do not
    merge the two endpoints: the report applies a period and prints, the
    ledger shows history in place.
- **Inventory flow numbers + Product History pop-ups (2026-11-14).** Frozen UI
  contract for both inventory sheets:
  - The three flow cells are `<a class="flow-link">` pills to `?flow=<key>`,
    and a zero renders `<span class="flow-num is-zero">0</span>` (never a
    link). `.returned-link` is retired — do not bring it back.
  - The PRD code is a borderless `<button class="prd-link">` (dotted
    underline, sky text, `:focus-visible` outline). It is the ONLY cell that
    opens a window; the numbers only filter.
  - The window is `position: fixed` at **z-index 1200**: below every modal
    overlay (9999), above page content. No backdrop element, no focus trap,
    no `inset: 0` — the page must stay clickable (that is what makes it a
    pop-up). Do not raise it to 9999 to "fix" stacking.
  - Dock pills are `position: fixed; right/bottom: 18px`, `column-reverse`.
    `.ih-win.is-minimized { display: none }` — the window is never unmounted,
    so restoring keeps its tab, scroll and data.
  - Window geometry is persisted per product in
    `sessionStorage["cpsc.invHistory"]`; a reload restores every window.
    Nothing is stored server-side.
  - A record row is `<a target="_blank" rel="noopener">` — the dossier must
    open in a NEW tab so the ledger and the window survive.
  - All node building uses `createElement`/`textContent`; the only
    `innerHTML` is a static template string.
- **System-wide module tables (2026-11-02).** The same contract, generalised
  under neutral names so module pages do not borrow the report scope:
  - `static/css/table_sticky.css` + `static/js/table_sticky_scroll.js`, both
    `?v=1`, linked once per module template. The stylesheet sits directly
    before `glass-theme.css`; the script sits last before `</body>`.
  - Markup per record table: card gets `table-scroll-card`; the
    `.table-scroll-mirror` (with `.table-scroll-spacer`) sits directly above
    `<div class="table-scroll-host" data-table-scroll>`, which closes
    directly after `</table>`. One host and one mirror per page.
  - `.table-card.table-scroll-card { overflow: visible }` is load-bearing —
    without it the card is the sticky ancestor and the header never pins.
    The host is `overflow-x: clip; overflow-y: visible`; do not swap either
    for `auto`/`hidden`.
  - The JS binds on `DOMContentLoaded`, claims `data-table-scroll-bound`
    only after it has found the table, mirror and spacer, and re-measures on
    resize, `fonts.ready`, `ResizeObserver` and `load`. Mirror `scroll`
    drives `translateX`; the `scrollLeft` path exists only under
    `@supports not (overflow: clip)`.
  - Modal item tables are CSS-only: `.pr-modal-body .item-table thead th`,
    `.delivery-modal-body .item-table thead th` and
    `.pr-modal-large .modal-body .item-table thead th` pin to `top: 0`,
    because those bodies already scroll. A new add-record modal must reuse
    one of those bodies (or add its own selector) — a table inside a
    non-scrolling body cannot pin.
  - The Staff dashboard's internal panels use the SAME
    `.scroll-panel .data-table thead th` rule as the Admin dashboard (one rule
    copied verbatim into `staff_dashboard.css`); neither uses the wrapper.
  - **Frozen identity columns (2026-11-15, opt-in `data-table-freeze`;
    two widths since 2026-11-26).** The two inventory ledgers freeze their
    first two cells (Product Code, Item Name) while the table is panned
    horizontally, so Stock Status can be read without losing the row's
    identity. `position: sticky; left` cannot work here (paint-level transform
    inside a clip box), so the cells carry the SAME pan as a counter-transform
    fed by `--table-pan`, which `table_sticky_scroll.js` writes in the clip
    branch only. The cells are opaque per theme and their hover tint is opaque
    too; the empty-state row is excluded with `:not([colspan])`; under 760px
    the freeze is dropped. **The delivery sheets opt in as well:** the DR table
    freezes two cells (DR Number, PR Number) and the IAR table freezes three
    (`data-table-freeze="3"` — merge checkbox, IAR Number, Delivery Number),
    with the seam shadow moved under the last frozen column. Never enable it on
    another module table without a reason and a test update.

## 5. Verification Protocol (every build)
- **Guard inventory (checked 2026-11-14):** the committed verifiers are
  `dev/maintenance/VERIFY_Settings_Profile.py`, `dev/maintenance/VERIFY_Reports.py`,
  `dev/maintenance/VERIFY_Inventory_Movements.py`,
  `dev/maintenance/VERIFY_Product_History.py` (**83 checks, all read-only GETs** —
  the flow filter against SQL for all three flows, the product-history JSON's
  guards and tab totals, the dossier URLs, the window CSS/JS contract) and
  `dev/maintenance/VERIFY_Delivery_Receipt.py` (**58 checks as of 2026-11-26**;
  it creates marked throwaway PRs and deletes them again,
  restoring 8 table counts and the watched product's stock/price — the option
  B path itself: room maths, one Pending delivery at a time, an IAR accepting
  part of a DR, the read-time PER-RECEIPT delivered/accepted/refused numbers
  (`None` until inspected), the refused unit being re-delivered on a new DR,
  and the reference + status delete/cancel guards).
  **Three of them are DATA-DEPENDENT on the clean slate (2026-11-14).** With the
  transaction tables empty and every product `is_active = 0`:
  `VERIFY_Reports.py` reports **148** checks (counts shrink because per-record
  loops have nothing to walk), `VERIFY_Inventory_Movements.py` asserts the
  ledger's empty state instead of its table header,
  `VERIFY_Product_History.py` FAILS its "a product with history exists to
  probe" check (nothing to open a window on), and
  `VERIFY_Delivery_Receipt.py` **prints its prerequisites and exits 2 without
  writing anything** (it needs two active products; since 2026-11-26 it makes
  its own non-approved PR). That is the honest outcome on a clean database, not
  a regression — to run the delivery probe, activate two products first. Use
  the `purchase_requests`/`delivery`/`iar`/`stock_movements` counts and
  `products.is_active` to prove the probe left the database alone.
  `verify_no_dup_keys.py`, `verify_offline.py`, `verify_filter_bindings.py` and
  `verify_plain_card.py` are referenced in §4 but are **not in the
  repository** — every mention below is marked ⚠. Do not report a build as
  "guarded" on the strength of a script that is not there.
- `python -m py_compile <touched .py>` · `node --check <touched .js>` ·
  div open/close balance on every touched template · live render via
  `test_client` (login admin/123) for new routes · `Ctrl+Shift+R` after CSS.
- **Run `python -m unittest discover -s dev\tests` after ANY change here**
  (stdlib `unittest`, no pytest — the demo machine is offline). **801 tests**
  (`dev/tests/test_audit_viewer.py` and `test_module_audit.py` were deleted
  with the visible audit surface on 2026-12-08;
  `dev/tests/test_inventory_analytics.py` was deleted when the three
  inventory analytics were reverted 2026-12-08; the `sf`/`act` filter tests in
  `dev/tests/test_analytics_filters.py` remain). The 2026-12-08 Return rework
  added `dev/tests/test_returns.py` (**44** — the Equipment-only picker SQL
  with its Pending subtraction, the no-auto-approve rule, the approval ORDER
  lock → check → deduct → write-off, the legacy RIS restock slice, the edit
  cap excluding its own claim, route wiring, the Item Name picker sheet, the
  two scripts' payload names and the print notes) and rewrote
  `test_inventory_flow` / `test_inventory_history` expectations around
  document-based Returned counts; `VERIFY_Product_History.py`'s FLOW_SQL now
  joins approved return documents.
  The 2026-12-08 sectioned-KPI pass added `dev/tests/test_dashboard_kpis.py`
  (**53** — the six sections and their order, the exact per-module card
  vocabulary and buckets, the peek endpoint's guards and 50-row cap, the
  per-bucket module URLs, both sheets' loop/heading/button/modal wiring, the
  page-sheet CSS contracts and the script's ES5/textContent/401 rules); it
  also updated `test_stock_dashboard` (the strip is now a section loop; the
  source holds 4 `transparent-section` wrappers because the KPI loop's one
  wrapper renders six rows; the retired-token guard matches
  `class="kpi-section"` so the live `.kpi-section-title` is legal) and
  `test_inventory_visibility` (8 → 9 `received_only=True`, the peek counting
  from the same cards as the ledger).
  The 2026-11-29 pass added 11: `dev/tests/test_reports.py`
  `DeliveryRegisterTests` (7 — the spec's `date_field`/status choices, the
  `int_opt` accepted/refused pair, totals summing only verdict rows, the hub
  card between PR and IAR, a blank CSV cell while a receipt is Pending, the
  em-dash branch on both registers and the print sheet, and the
  `get_all_delivery_receipts(` / `"delivery": "iar"` context wiring),
  `dev/tests/test_dark_mode.py`
  `test_report_tables_and_the_import_preview_are_themed` (1), and
  `dev/tests/test_delivery_receipt.py` `IarKpiLandsOnTheIarTabTests` (3 — the five
  `tab='iar'` KPI links, the two hidden tab fields per sheet, Refresh/Clear
  staying on the tab). ⚠ The `int_opt` fmt is in `FORMATS` and must be handled
  by the register macro, the print sheet and `core/report_csv._format`'s
  "empty while None" rule together.
  The 2026-11-26 Inventory-visibility pass added `dev/tests/test_inventory_visibility.py`
  (**17**): the `received_only` flag and its off default, the implies-flow
  expression, the `total_delivered` gate, the summary's two-query `EXISTS`
  gate, all eight opt-in call sites in `App.py` (and exactly eight), the
  absence of bare `get_inventory_items() or []` / `get_inventory_summary()`
  calls, the bell's two gated queries, the honest captions on the ledger and
  the dashboards, and both sheets' empty state;
  `dev/tests/test_inventory_flow.py` was updated for the new `include_flow`
  expression. Do NOT add `received_only=True` to any other caller — the
  PR/withdraw/return pickers and the Products page are catalog surfaces, and
  a new item must stay selectable there until its first IAR.
  The last 2026-11-26 pass added 4 to `dev/tests/test_delivery_receipt.py` (now
  **81**): `PendingDeliveryGuardTests` (the create refusal while a delivery
  waits, the edit path staying open, the Received-only `+`) and the rewritten
  `DeliveryStatusColumnTests` (the 6 per-receipt headers, the removed
  Amount/Total Remaining columns and aliases, the `—` cells, `colspan="13"`,
  `dr_delivered` belonging to its own receipt, and the dropdown holding BOTH
  `NOT EXISTS` clauses).
  The Option B pass added 8 to `dev/tests/test_delivery_receipt.py` (77 at the
  time):
  `OptionBAcceptanceGuardTests` (7 — the DR-less IAR refusal, the PR taken
  from the DR, the zero-acceptance refusal, the out-of-delivery line refusal,
  the acceptance-based cumulative map, the DR-scoped `is_partial` and the
  deleted Complete path) plus
  `test_the_dropdown_option_reads_the_room_aliases` (the template binding that
  caused a 500 on `/delivery`).
  The 2026-11-26 layout pass added 1 test to `dev/tests/test_table_sticky.py`
  (`FrozenColumnTests.test_three_columns_freeze_and_the_seam_moves_with_them`,
  plus the four-host opt-in matrix) and 6 to `dev/tests/test_delivery_receipt.py`
  (`DeliveryTableLayoutTests` — the DR 2-cell host, the IAR `="3"` host, the
  `.row-actions` wrappers, both page CSS blocks, the shared 3-column rules and
  `table_sticky.css?v=4`). The 2026-11-26 DR-review pass added 5 classes /
  17 tests to
  `dev/tests/test_delivery_receipt.py` (`DeliveryDropdownRuleTests`,
  `DeliveryStatusColumnTests`, `DeliveryEditActionTests`,
  `IarDeliveryNumberFieldTests`, `FilterPanelFitsViewportTests` — the
  one-live-DR dropdown rule, the cumulative Partial/Complete maths, the edit
  route's locks and refusals, the `exclude_dr` head-room, the IAR number
  field, and the shared filter-panel fit).
  The 2026-11-26 pass before it added 4 classes to `dev/tests/test_delivery_receipt.py`
  (`DeliveryRemainingActionTests`, `IarPicksADeliveryTests`, `SecondIarTests`,
  `FullyDeliveredRowTests` — the `can_add_remaining` flags, the row `+` and
  its prefill, the `Delivery:` label, the orphan-button removal, the
  date-only unlock, the required `po_date` on the IAR route, the disabled
  triple on fully delivered rows and the route's parallel-array guard).
  The 2026-11-15 frozen-column pass added 6
  (`dev/tests/test_table_sticky.FrozenColumnTests`: `--table-pan` published from
  the clip branch only, the counter-translate on the first two cells, no
  sticky-left, opaque fill + hover tokens in both themes, the empty-state
  `colspan` exclusion, the 760px drop, and the two-sheet opt-in);
  `dev/tests/test_table_sticky.py` is now **24 tests**. The suggestion-memory pass
  then added 36 (`dev/tests/test_suggestion_memory.py`: `_clean_values` /
  `_union_values`, the `delivery` allowlist entry, every shared feed read from
  BOTH sources, the DR/IAR/Return/Withdraw/Product/PR wiring on both roles,
  the client helper's letter-only compare, CRLF hygiene and `pr_logic.js?v=7`),
  rewrote the purpose tests in `dev/tests/test_withdraw_purpose.py` and bumped the
  `?v=7` expectation in `dev/tests/test_dark_mode.py`. The
  suite's startup-script tests STOP a running local server as part of their
  checks — start it again after a suite run.
  The major groups: 34 inventory-flow tests (`dev/tests/test_inventory_flow.py`:
  the three signed-ledger aggregate arms and their opt-in defaults, the `flow`
  resolver allowlist + the legacy `returned=1` spelling, the row drop on the
  requested flow, the three `flow-link` cells per row, the four select options,
  the chip / print-link / print label / colspan / per-flow empty states, the
  PRD history trigger and the token-first CSS block, and both unserviceable
  restock paths), 31 product-history tests (`dev/tests/test_inventory_history.py`:
  the route's 401/403/404 guards, the dossier URL per row, the three ledger
  reads and their sign conditions, the window script's tabs / new-tab links /
  dock / drag / Escape / sessionStorage memory, no `innerHTML` of server data,
  no arrow functions, script placement before the sticky table, and the CSS
  contract — fixed, no backdrop, z-index 1200, dark tokens, LF), 33
  per-line-purpose tests
  (`dev/tests/test_withdraw_purpose.py`: `_resolve_line_purposes` precedence and
  the distinct `"A | B"` join, the blank-line refusal, the data layer's
  4-way INSERT and update revalidation, both routes, both sheets, both JS
  files, the print sheet, the suggestion feed and the migration; the
  purpose↔reason pairing is pinned here too), 36 suggestion-memory tests
  (`dev/tests/test_suggestion_memory.py`: `_clean_values` trimming / blank-drop /
  case-collapse / first-spelling / case-insensitive sort / cap,
  `_union_values`, the allowlist including `delivery`, unknown table or column
  returning `[]` without touching the database, every shared feed proved to
  read BOTH sources, the DR header hooks, one datalist per sheet per id, the
  IAR / Return / Withdraw / Product / PR wiring on both roles, the client
  helper's `toLowerCase()` compare, CRLF hygiene and `pr_logic.js') }}?v=7`),
  46 stock-dashboard tests
  (`dev/tests/test_stock_dashboard.py`: the five KPI keys/tones/`stock_status`
  buckets and the broken-summary fallback, the Low Stock Watchlist ordering
  (out-of-stock first, then biggest shortfall), limit-vs-total and skip rules,
  the category math + blank→General, the four flow granularities and the
  signed-ledger SQL (including out-of-window and garbage rows), both templates
  (CRLF, bridge before the `?v=8` script, the three canvas ids and absence of
  the retired ones, one `data-chart-scroll`, rail/legend targets, all four
  empty-state guards, `transparent-section`, and the Staff sheet carrying the
  Admin card tokens with none of its retired ones), the chart module (three drawers,
  retired drawers absent, grouped-not-stacked, ring never animates, theme
  rebuild, the rail's `getPixelForValue` lookup), and both routes' helper
  calls + default periods), 81 delivery-receipt tests
  (`dev/tests/test_delivery_receipt.py`: DR numbering/uniqeness, the three statuses,
  the guarded current-state transition, the Received-is-immutable rule, the
  dual-approval refusal, the per-receipt columns (`dr_delivered` from
  `total_qty`, `dr_accepted`/`dr_refused` `None` until inspected, the `—`
  cells, `colspan="13"`, no Amount/Total Remaining), the one-Pending-delivery
  guard (dropdown NOT EXISTS, create refusal, edit path untouched, the
  Received-only `+`), the Delivery Status maths (Cancelled excluded
  from every sum), the six per-receipt DR headers + IAR Delivery Number/Status,
  the edit
  route (Pending-only, no password, PR/Number/user locked in the SET clause,
  `exclude_dr` head-room, both sheets' hooks and the JS mode switch), the IAR
  creation modal's number field, the shared filter-panel viewport fit, a PR
  staying deliverable after an IAR while outstanding remains, the re-cover
  refusal, the cumulative cap, "a DR moves
  no stock", the four routes (POST/GET) and their anonymous 401 JSON, the
  password-gated delete, `mark_delivery_receipt_received` on IAR create, the
  tab markup on both sheets, `data-did` on the picker options, both native
  form posts, the `?v=11`/`?v=6` scripts, CRLF, the
  shared DDL and the clean-script coverage, plus the row `+` and its prefill,
  the `Delivery:` label with no orphan button, the date-only unlock on a DR
  with no P.O. Date, the disabled triple on fully delivered rows, and the
  table layout — the DR 2-cell freeze + IAR 3-cell freeze, the non-wrapping
  `.row-actions` and `table_sticky.css?v=4`),
  12 startup-script tests
  (`dev/tests/test_startup_scripts.py`:
  the App.py/`run_production.py` command-line detection and what it must NOT
  match, the live port probe, the stop path's taskkill `/F` + wait, the
  "unmanaged listener is a failure" case, launch-after-stop order with
  `cwd=PROJECT_ROOT`, the App.py guard running before `app.run`, LF/compile
  hygiene), 33 user-status tests (`dev/tests/test_user_status.py`: the four
  `Approved_By` codes, each transition's current-state guard, the login gate,
  the filter bucket, the three routes (POST-only, password checked before the
  write, self-deactivate refused, role-gated), the 5-card page chrome, the two
  dialogs and their `.btn-modal-cancel` / `.btn-confirm-go` parity with the
  delete flow, the JS handlers, CRLF, and the dark slate overrides), 32
  dashboard tests (`dev/tests/test_analytics_filters.py`:
  period resolution, week bucketing, multi-year labels, the per-scope split,
  Top-10 period binding, and the Recent Activity period/type resolver + card
  chrome), 42 reports tests (range
  resolver, totals, spec integrity, summary icon/tone presentation, hub-card
  sprites, the route map, `_safe_report_resume` accept/refuse cases, template
  CRLF hygiene, the KPI-first + back-button template order, the shared compare
  body, the sticky-header/clip-pan contract, the custom-range toggle clearing
  `.filter-field.is-disabled`), 18 CSV tests
  (`dev/tests/test_report_csv.py`: formatting, formula guard, all six specs, route
  contract, export button), 9
  inventory-movement tests
  (own endpoint, JSON 401, body-level modal wiring, pinned header CSS,
  separation from the Reports register), 25 system-table tests
  (`dev/tests/test_table_sticky.py`: the shared CSS/JS contract, the bound-flag
  order, all 13 module templates opting in exactly once, CRLF, the wrapper
  closing directly after `</table>`, link/script placement, the Staff dashboard
  snapshot rule, and the frozen-column block above — 2-cell inventory/DR hosts,
  the 3-cell IAR host, the seam move and the ≤760px drop), 11 pagination tests (`dev/tests/test_pagination.py`: clamping,
  accepted sizes, All mode, the zero-row case, filter-preserving links, the
  size dropdown round-trip, the page window and the full-set badge total),
  4 header-chrome tests (`dev/tests/test_header_nav.py`: the avatar link on all 25
  sheets pointing at the role's Settings page, exactly one per sheet, CRLF,
  and that every template rendering `notif-bell` also loads
  `js/filter-panel.js`), 44 dark-mode tests (`dev/tests/test_dark_mode.py`: layer
  wiring + version parity across all 25 app sheets and 2 auth pages, the
  print/error exclusions, the toggle on both Settings sheets and its position
  outside every form, every selector scoped, freeze-safety, the auth surfaces,
  the skeleton variant, the creation-dialog hover rules, the Staff-only chips,
  the JS `var()` state tokens and script cache-busts, the chart palette on both
  dashboards and the modal-interior overrides). The
  connection diagnostics add 4 tests (1045 names
  the setup script, 2003 names XAMPP, `check_connection()` never raises, and
  the login remedy is in `App.py`). The remainder are medium-hardening tests.
  Add a test before changing `_admin_scope_period`, `_admin_period_counts`,
  `_admin_activity_filter`, `_stock_kpi_cards`, `_stock_flow_series`,
  `_stock_watchlist`, `_product_category_breakdown`,
  `report_specs.resolve_range`,
  `_safe_report_resume`, `pagination.paginate`, the header chrome or the
  `/reports` route table.
- **After editing a template, restart `python App.py`.** With `FLASK_DEBUG`
  off, Jinja caches templates and the change will not appear.
- **Settings / profile changes: run `python dev/maintenance\VERIFY_Settings_Profile.py`**
  against a running server. 52 assertions cover render, both saves, `fullname`
  sync, the structural role freeze, duplicate username, contact validation,
  PNG accept / `.txt` reject / a 9 MB accept / an 11 MB reject naming the cap,
  old-file cleanup on replace and remove, header propagation to other pages,
  the settings allowlist (a stray key must not persist) and the password flow.
  It snapshots and restores every row **and the original avatar file's bytes**
  — keep both properties when extending it, and never point it at a database
  you cannot restore. (It used to restore only the DB column, so its upload
  step deleted the real photo off disk. Fixed 2026-11-01; that is why the file
  restore check exists.)
- **Reports changes: run `python dev/maintenance\VERIFY_Reports.py`** against a running
  server (`python App.py`) and a live MySQL. 164 checks, **all read-only GETs**,
  so it needs no snapshot/restore step — but that also means it proves the
  surface, not the maths. It covers: anonymous → 302 `/login`; Admin and Staff
  hub (cards, groups, lookup form, Reports pill `active`); all six registers
  (200, exact `<h1>` title, KPI metric cards with a sprite glyph and tone,
  KPI strip ABOVE the toolbar, back button directly after Refresh, period
  pill, print button, filter panel, mirror + `reports_table_scroll.js`);
  **resume semantics** (a register/dossier/comparative visit is remembered,
  `/reports` redirects back to it, `?menu=1` renders the menu and the next
  `/reports` stays on the menu — both roles); the dossier's own
  Back-to-Reports link; all six print sheets (period label,
  `Generated by: … (role)`, `Total records:`, `.screen-bar`, `@media print`,
  `table-header-group`, system footer); unknown kind → 404;
  `/reports/comparative` and `/reports/comparative/print` still resolving to
  the old endpoints; an inverted custom range (used, past dates, so it is not
  rejected as *future*) → warning + print redirect; an empty custom range
  (1990) → empty state with `range=all` offered; real PR / IAR / RIS / Return
  numbers resolving to the right dossier, and an unmatched one to the
  no-match note; the compare modal (hook present, nothing merged on a plain
  visit, two real ids → JSON table with GRAND TOTAL, one id → refusal,
  anonymous → **401 JSON**, staff → 200, and a bookmarked `?ids=` still
  rendering inline).
- **Inventory movement modal changes: run
  `python dev/maintenance\VERIFY_Inventory_Movements.py`** (57 read-only checks).
  It covers the two route guards (anonymous `/admin/inventory` and
  `/inventory` → 302), the fragment's **401 JSON** for an expired session,
  both inventory sheets (toolbar button inside `.filter-controls`, `#i-ledger`,
  CSS + JS links, body-level modal, `data-fragment-url`), staff → admin ledger
  still 302, the fragment's `count` matched against `SELECT COUNT(*) FROM
  stock_movements`, the totals footer, the empty state, absence of report
  chrome, staff reading the same ledger, `/reports/stock-movement` still
  rendering separately, hub sprite glyphs on both hubs, and the clip-pan CSS/JS
  contract.
- **The running server must be THE one that has your edits.** A verifier run
  once failed every KPI check because TWO `python App.py` processes were
  alive; the stale one owned port 5000 and served pre-change markup while
  the file on disk was correct. `netstat -ano | grep ":5000"` can show only
  `TIME_WAIT` rows and still miss the listener, so do not trust it alone:
  list `Win32_Process -Filter "Name='python.exe'"` command lines, kill BOTH
  stale `App.py` PIDs, then start one server and prove it by grepping the
  served page for the new marker (`report-kpi-grid`) before believing a red
  run.
  **Windows lets BOTH processes bind 127.0.0.1:5000 (SO_REUSEADDR), so the
  restart appears to work and nothing changes (2026-11-13).** Closing the
  browser and starting `python App.py` again added a second listener; the
  screenshot still showed the pre-change Users page because requests landed
  on yesterday's process. `netstat -ano` printed no `LISTENING` row at all
  (only `TIME_WAIT` client entries), so the process list is the authority:
  two `python.exe` rows, one from the previous day. Kill **both** by PID,
  start one, then log in with a cookie jar and assert the new markers over
  HTTP — a restart is not evidence on its own. The routine is now
  `python scripts\start_local.py` (stop, then start) and
  `python scripts\stop_local.py` (stop only); `App.py` itself refuses to bind
  while port 5000 answers, and `dev/tests/test_startup_scripts.py` (12) pins the
  detection, the probe and the launch order. Two limits worth knowing: the
  detection matches the script name in `CommandLine`, so a server launched
  under a renamed copy is invisible to the stopper, and the guard cannot see a
  server bound on another port.
- **Browser pass for reports — what it can and cannot prove.** The in-app
  browser reports `visibilityState=hidden`, so `take_screenshot` fails with
  `NATIVE_BROWSER_VIEWPORT_UNAVAILABLE`; the 2026-11-02 pass therefore used
  `take_snapshot` plus `evaluate_script` (computed styles, `getBoundingClientRect`,
  `scrollWidth` vs `clientWidth`). That is enough for "the panel is absolute
  and attached", "badges are painted", "no page overflow", and the filter
  round-trip — **not** for a pixel-level look. Say so rather than claiming a
  visual sign-off. Also: submitting the login form via MCP `click`/`Enter`
  silently did nothing; `document.querySelector('form').requestSubmit()`
  through `evaluate_script` is the working path.
- **When the in-app browser cannot render, probe with headless Edge.** For the
  2026-11-02 Inventory modal the app HTML was saved after a real login, a
  `<base href="http://127.0.0.1:5000/">` was injected, `window.fetch` was
  stubbed with the live fragment JSON, and the measurement script wrote its
  result into `<title>` (`msedge --headless=new --dump-dom
  --virtual-time-budget=6000`). It proved: `.sm-modal` fixed at
  `z-index: 9999`, the box dead-centre, 83 rows, `83 records`, the `thead` at
  the same offset before and after `scrollTop = 260`, Escape and backdrop
  close. Scroll events/transforms are asynchronous — read the transform only
  in a later task, never in the same handler that set it.
- **Staff settings sheet (`/staff/settings`) — check these four every time.**
  (1) anonymous → 302 `/login`; (2) Admin → 302 `/admin/settings`; (3) Staff →
  200 and the Settings pill carries `active`; (4) a save from that page lands
  back on `/staff/settings` (not `staff_dashboard`). The write endpoints are
  the admin ones, so a save that redirects elsewhere means `_settings_home()`
  regressed. Also open Change Password and **measure** it: the overlay must
  compute `position: fixed` with `z-index: 9999` and the box must be centred
  (`(left + right) / 2 == innerWidth / 2`). An inline `position: static` means
  the modal-overlay rules are missing from the page's CSS again. Snapshot and restore the touched `users` row when testing by hand —
  the staff demo account is shared.
- Behavioral rules: never crash a dashboard (safe defaults), flash + redirect
  on invalid input, crafted-URL guards on all merge/print endpoints.
- Never commit/push unless explicitly asked. Never delete records to "fix"
  display issues. Wipe policy: transactions only, keep `users` + `products`.

## 6. Key References
- Routes: `/pr`, `/pr/print/<id>`, `/pr/print_merged`, `/pr/import` (modal +
  validate-first POST + split-preview + confirm; template download),
  `/delivery/*` (IAR),
  `/delivery-receipt/create` · `/delivery-receipt/update` (Pending-only edit,
  no password) · `/delivery-receipt/details/<id>` ·
  `/delivery-receipt/remaining/<pr_id>` (`?exclude_dr=<id>` = the edit form's
  head-room) · `/delivery-receipt/delete/<id>` (password-gated),
  `/withdraw`, `/withdraw/print/<id>`, `/returns`, `/returns/print/<id>`,
  `/inventory`, `/inventory/print` (`?flow=` echoes its label),
  `/inventory/stock-movements` (JSON
  fragment for the ledger's own Stock Movement History modal — 401 JSON on an
  expired session; NOT the Reports register),
  `/inventory/product-history/<id>` (JSON feed for the floating Product
  History windows: 401 JSON / 403 / 404 JSON, `{product, tabs:{delivered,
  withdrawn, returned}}` with one Reports dossier URL per row), `/admin/*`,
  `/api/settings`,
  `/admin/settings` (settings card only), `/staff/settings` (Staff shell,
  profile card only — presentation-only, posts to the admin endpoints),
  `/admin/settings/profile`
  (own text fields), `/admin/settings/profile/photo` (avatar upload/remove),
  `/settings/change-password` (logout → Forgot Password),
  `/reports` (hub — renders the menu, or redirects to the remembered report
  screen; `/reports?menu=1` always renders the menu and clears that memory),
  `/reports/<kind>` (register: `pr` · `iar` · `withdraw` · `return` ·
  `inventory` · `stock-movement`), `/reports/<kind>/print` (shared A4 sheet),
  `/reports/<kind>/export` (CSV of the full filtered set; same
  `_report_context`, `paginate_rows=False`),
  `/reports/record?q=…` (dossier lookup; `?kind=&id=` skips the lookup),
  `/reports/comparative/compare?ids=…` (JSON body for the Compare Selected
  modal; 401 JSON when the session expires, never an HTML redirect),
  `/admin/users/profile/<id>` (JSON for the profile pop-up: account facts plus
  the History column, which reads the hidden audit recorder),
  `/admin/reports/comparative`, `/reports/comparative` (Admin + Staff).
  **`/admin/audit` and `/audit/events` are DELETED (2026-12-08) — they answer
  404. Do not rebuild them.**
  Static rules outrank the `<kind>` converter, so `comparative` and `record`
  still resolve — held by a route-map test in `dev/tests/test_reports.py`.
- Import (live: PR only) — openpyxl `.xlsx` templates, validate-all-first zero-writes,
  `source` column backfill (`Encoded` default, `Imported` badge; workflow
  ENUMs untouched), imported PRs land `Pending/Pending` for the normal flow.
  PR import is LIVE (`crud_pr_import.py` + preview token store, one-shot).
  No inventory import (decision: imports without history are meaningless —
  stock enters only via the PR → IAR flow).
- Core CRUD: `crud_pr` (numbering, duplicates, `set_po_status`),
  `crud_delivery` (IAR-native + aliases), `crud_inventory`, `crud_withdrawal`,
  `crud_returns`, `crud_products` (delete guards), `crud_users`, `crud_settings`,
  `crud_reports` (per-PR requested/delivered/outstanding/%, read-only).
- Palette: sidebar `#f7f0e8` · active `#e1f3fe→#cbebfe` · accent `#53c5f1` ·
  header `#aae0f7` · body `#eaf3f8` · navy `#0d47a1`.
- Clean slate — USE THE SCRIPT FILES (never hand-SQL, the Temp one-off
  skipped the stock zeroing and left phantom quantities once):
  keep-variant `python dev/maintenance/PR_Delivery_Inventory_Withdraw_Return_Record_Clean.py`
  (transactions wiped, `users` + `products` kept, product stock zeroed so no
  ghost quantities survive, retained products deactivated `is_active=0` so the
  ledger renders empty and re-wakes on the next IAR approval, counters reset) or
  full-reset `python dev/maintenance/Database_Cleanup.py` (also clears `products`).
  No orphan sweep lives in the keep-script (post-deactivation every retained
  row looks like a draft — a sweep there would eat the catalog); litter is
  prevented at the source by the PR-delete GC below.
  Retained actives render as Out of Stock by design (ledger `is_active=1` gate).
- PR delete garbage-collects orphan drafts (2026-10-15): `delete_purchase_request`
  snapshots line `product_id`s, then `_delete_orphan_draft()` each
  (draft-only + 6-table zero-reference gate, same transaction). Established /
  history products can never match. Success flash reports the sweep count.
- Final-stage queue (see SESSION for plan + decisions): per-PR remaining
  views → fund-per-line DONE 2026-10-15 (family/batch dropped as unneeded) →
  reports hub **DONE 2026-11-02** (six registers + hub + dossier + one shared
  print sheet; see §3) → report pagination DONE (H3, screen-only
  `core/pagination.py` + `_pager.html`) → **approved 2026-11-02:** always-on PR
  fulfilment for fully approved PRs,
  CSV export on the six
  registers, dashboard activity filters and product-save wording. **Per-module
  audit modal DONE 2026-11-03** (see the START HERE block). **Dark mode
  DONE 2026-11-06** (all 26 app sheets + auth pages, per-browser persistence;
  the Staff rollout shipped the same day). **Removed by
  the owner — never build:** scheduled reports, charts inside reports, and
  moving Import out of the PR module.
