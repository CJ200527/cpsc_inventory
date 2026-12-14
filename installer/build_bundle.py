"""build_bundle.py — assemble the self-contained CPSC Inventory runtime.

Produces installer\\build\\CPSC Inventory\\:

    python\\   embeddable Python 3.14 + flask/waitress/Pillow/openpyxl + tkinter
    app\\      the Flask application exactly as the office kit ships it,
              plus deploy.ini (engine = sqlite) for the launcher
    seed\\     cpsc.db, the two-account clean database

The target PC needs nothing installed: Inno Setup only has to drop this
folder into Program Files and point shortcuts at python\\pythonw.exe.

Re-runnable; wipes installer\\build first. Downloads into installer\\dl
(kept between runs).

usage:  python installer/build_bundle.py
"""

import importlib.metadata
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUILD = os.path.join(HERE, "build")
DIST = os.path.join(BUILD, "CPSC Inventory")
DL = os.path.join(HERE, "dl")
PY_DIR = os.path.join(DIST, "python")
APP_DIR = os.path.join(DIST, "app")
SEED_DIR = os.path.join(DIST, "seed")

PY_VER = "3.14.7"
PY_URL = f"https://www.python.org/ftp/python/{PY_VER}/python-{PY_VER}-embed-amd64.zip"
HOST_PY = r"C:\Python314"

PACKAGES = ("flask", "waitress", "pillow", "openpyxl")

APP_ENTRIES = ("App.py", "core", "CRUD_Operations", "Templates", "static", "scripts")
SKIP_DIRS = {"__pycache__", ".git", "logs", "instance", "backups", "installer",
             "vibe_images", ".vscode", "dev", "node_modules"}

DEPLOY_INI = "; written by CPSC Inventory Setup.exe — points the launcher at\n" \
             "; the SQLite database in the protected data folder.\n" \
             "[deploy]\nengine = sqlite\ndb_path =\n"


def run(cmd):
    print("  $", " ".join(cmd))
    subprocess.run(cmd, check=True)


def download_python():
    os.makedirs(DL, exist_ok=True)
    target = os.path.join(DL, os.path.basename(PY_URL))
    if not os.path.exists(target) or os.path.getsize(target) < 10_000_000:
        print(f"downloading {PY_URL}")
        urllib.request.urlretrieve(PY_URL, target)
    print(f"  embed zip: {target} ({os.path.getsize(target):,} B)")
    os.makedirs(PY_DIR, exist_ok=True)
    with zipfile.ZipFile(target) as zf:
        zf.extractall(PY_DIR)


def enable_site():
    pth = next(f for f in os.listdir(PY_DIR) if f.endswith("._pth"))
    path = os.path.join(PY_DIR, pth)
    with open(path, "r", encoding="utf-8") as fh:
        lines = [ln.rstrip("\r\n") for ln in fh]
    out = []
    for ln in lines:
        s = ln.strip()
        if s.startswith("#") and "import site" in s:
            out.append("import site")
        else:
            out.append(ln if not s.startswith("#") else "")
    for extra in ("Lib\\site-packages", "Lib"):
        if extra not in out:
            insert_at = len(out)
            for i, ln in enumerate(out):
                if ln.strip() == "import site":
                    insert_at = i
            out.insert(insert_at, extra)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(ln for ln in out if ln is not None) + "\n")
    print(f"  {pth}: site-packages + Lib enabled")


def install_deps():
    site = os.path.join(PY_DIR, "Lib", "site-packages")
    os.makedirs(site, exist_ok=True)
    pins = []
    for pkg in PACKAGES:
        ver = importlib.metadata.version(pkg)
        pins.append(f"{pkg}=={ver}" if pkg != "pillow" else f"pillow=={ver}")
    run([sys.executable, "-m", "pip", "install", "--quiet", "--target", site, *pins])
    print(f"  installed: {', '.join(pins)}")


def copy_tkinter():
    dlls = os.path.join(HOST_PY, "DLLs")
    for name in ("_tkinter.pyd", "tcl90.dll", "tcl9tk90.dll", "zlib1.dll"):
        src = os.path.join(dlls, name)
        if os.path.exists(src):
            shutil.copy2(src, PY_DIR)
    tcl_root = os.path.join(PY_DIR, "tcl")
    os.makedirs(tcl_root, exist_ok=True)
    for name in ("tcl9.0", "tk9.0", "dde1.4", "registry1.3"):
        src = os.path.join(HOST_PY, "tcl", name)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(tcl_root, name), dirs_exist_ok=True)
    tk_src = os.path.join(HOST_PY, "Lib", "tkinter")
    if os.path.isdir(tk_src):
        shutil.copytree(tk_src, os.path.join(PY_DIR, "Lib", "tkinter"),
                        ignore=shutil.ignore_patterns("__pycache__"), dirs_exist_ok=True)
    print("  tkinter copied (pyd + tcl/tk 9.0 + Lib/tkinter)")


def copy_app():
    for entry in APP_ENTRIES:
        src = os.path.join(ROOT, entry)
        dst = os.path.join(APP_DIR, entry)
        if os.path.isdir(src):
            shutil.copytree(
                src, dst,
                ignore=shutil.ignore_patterns(*SKIP_DIRS, *("*.pyc", "*.log")),
                dirs_exist_ok=True)
        elif os.path.exists(src):
            shutil.copy2(src, dst)
    schema_src = os.path.join(ROOT, "tools", "sqlite", "schema_sqlite.sql")
    schema_dst = os.path.join(APP_DIR, "tools", "sqlite")
    os.makedirs(schema_dst, exist_ok=True)
    shutil.copy2(schema_src, os.path.join(schema_dst, "schema_sqlite.sql"))
    seed_src = os.path.join(ROOT, "tools", "sqlite", "cpsc.db")
    os.makedirs(SEED_DIR, exist_ok=True)
    shutil.copy2(seed_src, os.path.join(SEED_DIR, "cpsc.db"))
    with open(os.path.join(APP_DIR, "deploy.ini"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(DEPLOY_INI)
    print(f"  app tree + seed db ({os.path.getsize(os.path.join(SEED_DIR, 'cpsc.db')):,} B)")


def verify():
    pyw = os.path.join(PY_DIR, "python.exe")
    code = ("import flask, waitress, PIL, openpyxl, tkinter, sqlite3, jinja2, werkzeug; "
            "print('deps-ok', sqlite3.sqlite_version)")
    print("verifying bundle interpreter:")
    run([pyw, "-c", code])
    site = os.path.join(PY_DIR, "Lib", "site-packages")
    total, files = 0, 0
    for base, dirs, names in os.walk(DIST):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in names:
            files += 1
            total += os.path.getsize(os.path.join(base, name))
    print(f"bundle: {files} files, {total:,} B -> {DIST}")
    must = ["python\\pythonw.exe", "app\\App.py", "app\\scripts\\launcher.py",
            "app\\deploy.ini", "app\\static\\img\\cpsc_app.ico",
            "app\\static\\img\\cpsc_app_256.png", "app\\templates", "seed\\cpsc.db"]
    missing = [m for m in must if not os.path.exists(os.path.join(DIST, m))]
    if missing:
        raise SystemExit("bundle missing: " + ", ".join(missing))
    print("layout check: ok")


def main():
    if os.path.isdir(BUILD):
        shutil.rmtree(BUILD)
    os.makedirs(APP_DIR)
    print("== python ==")
    download_python()
    enable_site()
    install_deps()
    copy_tkinter()
    print("== application ==")
    copy_app()
    print("== verify ==")
    verify()
    print("BUNDLE READY")
    return 0


if __name__ == "__main__":
    sys.exit(main())
