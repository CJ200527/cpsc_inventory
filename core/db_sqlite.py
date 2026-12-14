"""core/db_sqlite.py — SQLite engine for the bundled Windows installer.

WHY THIS FILE EXISTS
    The office version talks to XAMPP/MySQL (core/db_mysql.py). The bundled
    installer (CPSC Inventory Setup.exe) must not depend on MySQL, XAMPP, or
    any pre-installed Python: it ships this module with the app and keeps the
    whole database inside ONE file (default instance/cpsc.db, overridden by
    the DB_PATH environment variable that the installed launcher sets).

    The rest of the app was written against mysql-connector-python, so this
    module is a shim: it presents the same surface (pool-free
    get_db_connection(), cursor(dictionary=True), %s placeholders, commit /
    rollback / lastrowid / rowcount) on top of the sqlite3 module, and
    translates the handful of MySQL-only SQL fragments the queries use.

TRANSLATIONS (all live in _translate, applied to every statement)
    %s                       -> ?                      (qmark params)
    INSERT IGNORE INTO       -> INSERT OR IGNORE INTO
    FOR UPDATE               -> removed (SQLite locks the whole writer)
    CURDATE()                -> date('now','localtime')
    NOW()                    -> datetime('now','localtime')
    DATE_SUB(x, INTERVAL n DAY|MONTH|YEAR)  -> date(x, '-n days|...')
    DATE_ADD(x, INTERVAL n DAY|MONTH|YEAR)  -> date(x, '+n days|...')
    DATE_FORMAT(x, 'fmt')    -> strftime('fmt', x)
    GROUP_CONCAT(a SEPARATOR 's')           -> group_concat(a, 's')
    YEAR/MONTH/DAY(col)      -> CAST(strftime('%Y/%m/%d', col) AS INTEGER)
    CAST(x AS UNSIGNED)      -> CAST(x AS INTEGER)
    CREATE TABLE (runtime ensure functions) -> SQLite DDL, and a NO-OP when
    the table already exists. INFORMATION_SCHEMA lookups are answered straight
    from PRAGMA table_info instead of failing.

    SUBSTRING_INDEX() is registered as a Python function with MySQL
    semantics (the three "next number" MAX(...) queries need it).

    Every date default uses 'localtime' on purpose: this machine is UTC+8 and
    a bare datetime('now') would file new rows 8 hours in the past, which
    would break the "Today / Last 7 Days" filters and the dashboard charts.

WATCH OUT
    * SQLite stores datetimes as TEXT 'YYYY-MM-DD HH:MM:SS'. That sorts
      correctly as a string and App.py already re-parses strings at every
      strftime() call site, so nothing else needed changing.
    * LIKE in SQLite is case-insensitive for ASCII out of the box, matching
      the MySQL collation the search boxes were written against.
    * WAL mode creates cpsc.db-wal / cpsc.db-shm beside the database; the
      installer must keep that folder writable for every user.
"""

import os
import re
import sqlite3
import threading

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB_FILE = os.path.join(PROJECT_ROOT, "instance", "cpsc.db")
SCHEMA_CANDIDATES = (
    os.path.join(PROJECT_ROOT, "schema_sqlite.sql"),
    os.path.join(PROJECT_ROOT, "tools", "sqlite", "schema_sqlite.sql"),
)


class Error(Exception):
    """mysql.connector.Error look-alike so callers can keep except blocks."""

    def __init__(self, msg="", errno=None):
        super().__init__(msg)
        self.msg = msg
        self.errno = errno


# ---------------------------------------------------------------------------
# connection settings
# ---------------------------------------------------------------------------
def _db_path():
    """The database file in effect: DB_PATH env, else instance/cpsc.db."""
    path = (os.environ.get("DB_PATH") or "").strip()
    if not path:
        path = DEFAULT_DB_FILE
    path = os.path.expandvars(os.path.expanduser(path))
    return os.path.abspath(path)


def get_db_settings():
    """Same dict shape as the MySQL engine, plus the file path."""
    path = _db_path()
    return {
        "engine": "sqlite",
        "database": path,
        "db_path": path,
        "host": "sqlite",
        "port": 0,
        "user": "",
        "password": "",
    }


def reset_pool():
    """API parity with the MySQL engine (there is no pool to drop)."""


def describe_connection_error(err):
    """One actionable sentence for a failed probe (mirrors db_mysql)."""
    message = str(err)
    if "unable to open" in message.lower():
        return ("The inventory database file could not be opened "
                f"({_db_path()}). Check that the data folder exists and is "
                "writable, or run the installer again.")
    if "no such table" in message.lower():
        return ("The inventory database file is empty or damaged "
                f"({_db_path()}). Restore the cpsc.db backup or reinstall.")
    return f"Database error: {message}"


def check_connection(timeout=5):
    """Best-effort startup probe. Never raises; returns (ok, message)."""
    path = _db_path()
    try:
        conn = sqlite3.connect(path, timeout=timeout)
        try:
            cur = conn.cursor()
            cur.execute("SELECT 1")
            cur.fetchone()
            cur.close()
        finally:
            conn.close()
    except sqlite3.Error as err:
        return False, describe_connection_error(err)
    except Exception as err:  # never let a probe kill startup
        return False, f"database probe failed: {err}"
    return True, f"connected to '{os.path.basename(path)}' (SQLite)"


# ---------------------------------------------------------------------------
# SQL translation
# ---------------------------------------------------------------------------
_TRANSLATED = {}
_TRANSLATE_LOCK = threading.Lock()

_RE_FOR_UPDATE = re.compile(r"\s+FOR\s+UPDATE\b", re.I)
_RE_GROUP_CONCAT_DISTINCT = re.compile(
    r"GROUP_CONCAT\(\s*DISTINCT\s+(.+?)\s+SEPARATOR\s+'([^']*)'\s*\)", re.I | re.S)
_RE_GROUP_CONCAT = re.compile(r"GROUP_CONCAT\((.+?)\s+SEPARATOR\s+('[^']*')\)", re.I | re.S)
_RE_DATE_SUB = re.compile(r"DATE_SUB\(\s*(.+?)\s*,\s*INTERVAL\s+(\d+)\s+(DAY|MONTH|YEAR)\s*\)", re.I)
_RE_DATE_ADD = re.compile(r"DATE_ADD\(\s*(.+?)\s*,\s*INTERVAL\s+(\d+)\s+(DAY|MONTH|YEAR)\s*\)", re.I)
_RE_DATE_FORMAT = re.compile(r"DATE_FORMAT\(\s*(.+?)\s*,\s*'([^']*)'\s*\)", re.I)
_RE_YEAR = re.compile(r"\bYEAR\(\s*([A-Za-z_][\w.]*)\s*\)", re.I)
_RE_MONTH = re.compile(r"\bMONTH\(\s*([A-Za-z_][\w.]*)\s*\)", re.I)
_RE_DAY = re.compile(r"\bDAY\(\s*([A-Za-z_][\w.]*)\s*\)", re.I)
_RE_UNSIGNED = re.compile(r"CAST\((.+?)\s+AS\s+UNSIGNED\)", re.I)
# MySQL's BINARY operator forces a byte-wise (case-sensitive) comparison.
_RE_BINARY = re.compile(r"\bBINARY\s+([A-Za-z_][\w.]*)", re.I)
# MySQL multi-table UPDATE ... JOIN (SQLite spells it UPDATE ... FROM).
_RE_UPDATE_JOIN = re.compile(
    r"^\s*UPDATE\s+([`\"]?\w+[`\"]?)\s+(\w+)\s+JOIN\s+([`\"]?\w+[`\"]?)\s+(\w+)"
    r"\s+ON\s+(.+?)\s+SET\s+(.+?)\s+WHERE\s+(.+?)\s*;?\s*$",
    re.I | re.S)
_RE_CREATE = re.compile(r"^\s*CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`\"]?(\w+)[`\"]?", re.I)
_RE_ALTER_ADD = re.compile(r"^\s*ALTER\s+TABLE\s+[`\"]?(\w+)[`\"]?\s+ADD\s+(?:COLUMN\s+)?[`\"]?(\w+)[`\"]?", re.I)


def _plural(unit):
    return unit.lower() + "s"


def _strip_union_parens(sql):
    """Drop parentheses around UNION members: MySQL allows '(SELECT ...) UNION
    ALL (SELECT ...)', SQLite requires bare SELECT branches."""
    if "UNION" not in sql.upper():
        return sql

    def match_close(start):
        depth = 0
        for pos in range(start, len(sql)):
            if sql[pos] == "(":
                depth += 1
            elif sql[pos] == ")":
                depth -= 1
                if depth == 0:
                    return pos
        return -1

    out = []
    i = 0
    while i < len(sql):
        if sql[i] == "(":
            close = match_close(i)
            if close != -1:
                inner = sql[i + 1:close]
                rest = sql[close + 1:]
                starts_select = inner.lstrip().upper().startswith("SELECT")
                closes_branch = (rest.strip() == "" or re.match(
                    r"(?i)(UNION|ORDER\s+BY|LIMIT)\b", rest.lstrip()) is not None)
                if starts_select and closes_branch:
                    out.append(_strip_union_parens(inner))
                    i = close + 1
                    continue
        out.append(sql[i])
        i += 1
    return "".join(out)


def _strip_hash_comments(sql):
    """Drop MySQL '#' end-of-line comments; SQLite has no such comment.
    Quote-aware so a '#' inside a literal survives."""
    if "#" not in sql:
        return sql
    lines = []
    for line in sql.split("\n"):
        quote = None
        cut = None
        i = 0
        while i < len(line):
            ch = line[i]
            if quote:
                if ch == quote:
                    if i + 1 < len(line) and line[i + 1] == quote:
                        i += 2
                        continue
                    quote = None
            elif ch in ("'", '"', "`"):
                quote = ch
            elif ch == "#":
                cut = i
                break
            i += 1
        lines.append(line if cut is None else line[:cut])
    return "\n".join(lines)


def _update_join(match):
    table, alias, table2, alias2, cond, sets, where = match.groups()
    sets = re.sub(r"\b%s\." % re.escape(alias), "", sets.strip())
    where = where.strip().rstrip(";").strip()
    return ("UPDATE %s AS %s SET %s FROM %s AS %s WHERE (%s) AND (%s)"
            % (table, alias, sets, table2, alias2, cond.strip(), where))


def _translate(sql):
    """Cache-backed MySQL -> SQLite statement rewrite (see module docstring)."""
    cached = _TRANSLATED.get(sql)
    if cached is not None:
        return cached
    out = sql
    out = _strip_hash_comments(out)
    out = _strip_union_parens(out)
    out = _RE_UPDATE_JOIN.sub(_update_join, out)
    out = _RE_FOR_UPDATE.sub("", out)
    out = re.sub(r"\bINSERT\s+IGNORE\s+INTO\b", "INSERT OR IGNORE INTO", out, flags=re.I)
    # SQLite forbids DISTINCT together with a separator argument; fall back to
    # its default ", " for those (condition lists, distinct item names).
    out = _RE_GROUP_CONCAT_DISTINCT.sub(lambda m: f"group_concat(DISTINCT {m.group(1)})", out)
    out = _RE_GROUP_CONCAT.sub(lambda m: f"group_concat({m.group(1)}, {m.group(2)})", out)
    out = _RE_DATE_SUB.sub(lambda m: f"date({m.group(1)}, '-{m.group(2)} {_plural(m.group(3))}')", out)
    out = _RE_DATE_ADD.sub(lambda m: f"date({m.group(1)}, '+{m.group(2)} {_plural(m.group(3))}')", out)
    out = _RE_DATE_FORMAT.sub(lambda m: f"strftime({m.group(2)!r}, {m.group(1)})", out)
    out = out.replace("CURDATE()", "date('now','localtime')").replace("curdate()", "date('now','localtime')")
    out = re.sub(r"\bNOW\(\s*\)", "datetime('now','localtime')", out, flags=re.I)
    out = _RE_YEAR.sub(lambda m: f"CAST(strftime('%Y', {m.group(1)}) AS INTEGER)", out)
    out = _RE_MONTH.sub(lambda m: f"CAST(strftime('%m', {m.group(1)}) AS INTEGER)", out)
    out = _RE_DAY.sub(lambda m: f"CAST(strftime('%d', {m.group(1)}) AS INTEGER)", out)
    out = _RE_UNSIGNED.sub(lambda m: f"CAST({m.group(1)} AS INTEGER)", out)
    out = _RE_BINARY.sub(lambda m: f"{m.group(1)} COLLATE BINARY", out)
    out = out.replace("%s", "?")
    with _TRANSLATE_LOCK:
        _TRANSLATED[sql] = out
    return out


def _translate_ddl(sql):
    """MySQL CREATE TABLE (runtime ensure functions) -> SQLite DDL."""
    out = sql
    out = re.sub(r"\b(?:BIGINT|INT|INTEGER)\s+AUTO_INCREMENT\s+PRIMARY\s+KEY",
                 "INTEGER PRIMARY KEY AUTOINCREMENT", out, flags=re.I)
    out = re.sub(r"\bAUTO_INCREMENT\b", "", out, flags=re.I)
    out = re.sub(r"\bON\s+UPDATE\s+CURRENT_TIMESTAMP\b", "", out, flags=re.I)
    out = re.sub(r"\bCURRENT_TIMESTAMP\b", "(datetime('now','localtime'))", out, flags=re.I)
    out = re.sub(r",\s*INDEX\s+\w+\s*\([^)]*\)", "", out, flags=re.I)
    out = re.sub(r",\s*KEY\s+\w+\s*\([^)]*\)", "", out, flags=re.I)
    out = re.sub(r",\s*UNIQUE\s+KEY\s+\w+\s*\(([^)]*)\)", r", UNIQUE (\1)", out, flags=re.I)
    out = re.sub(r"\)\s*ENGINE\s*=\s*\w+.*$", ")", out, flags=re.I | re.S)
    return out


# ---------------------------------------------------------------------------
# custom functions with MySQL semantics
# ---------------------------------------------------------------------------
def _concat(*args):
    """MySQL CONCAT(): NULL if any argument is NULL, else the text of all."""
    if any(a is None for a in args):
        return None
    return "".join(str(a) for a in args)


def _substring_index(text, delim, count):
    """MySQL SUBSTRING_INDEX(): the part before/after the nth delimiter."""
    if text is None:
        return None
    if delim is None or str(delim) == "":
        return str(text)
    try:
        count = int(count)
    except (TypeError, ValueError):
        return None
    text, delim = str(text), str(delim)
    if count == 0:
        return ""
    parts = text.split(delim)
    if count > 0:
        return delim.join(parts[:count]) if len(parts) > count else text
    return delim.join(parts[count:]) if len(parts) > -count else text


# ---------------------------------------------------------------------------
# INFORMATION_SCHEMA interception (the ensure_* startup guards)
# ---------------------------------------------------------------------------
_RE_INFO_COLUMN = re.compile(
    r"INFORMATION_SCHEMA\.COLUMNS.*?TABLE_NAME\s*=\s*'([^']+)'.*?COLUMN_NAME\s*=\s*'([^']+)'",
    re.I | re.S)
_RE_INFO_COLUMNS_IN = re.compile(
    r"INFORMATION_SCHEMA\.COLUMNS.*?TABLE_NAME\s*=\s*'([^']+)'.*?COLUMN_NAME\s+IN\s*\(([^)]*)\)",
    re.I | re.S)
_RE_INFO_CHARLEN = re.compile(
    r"CHARACTER_MAXIMUM_LENGTH\s+FROM\s+INFORMATION_SCHEMA\.COLUMNS.*?TABLE_NAME\s*=\s*'([^']+)'",
    re.I | re.S)
_RE_INFO_TABLE = re.compile(
    r"FROM\s+INFORMATION_SCHEMA\.TABLES.*?TABLE_NAME\s*=\s*%s",
    re.I | re.S)


def _table_columns(db, table):
    try:
        rows = db.execute(f"PRAGMA table_info({table})").fetchall()
    except sqlite3.Error:
        return []
    return [str(r[1]) for r in rows]


def _intercept_information_schema(db, sql, params):
    """Answer the ensure_* metadata queries locally; None when not one of them."""
    if "INFORMATION_SCHEMA" not in sql.upper():
        return None
    m = _RE_INFO_CHARLEN.search(sql)
    if m:
        # ensure_password_column_capacity: report a wide-enough column so it
        # never tries MySQL's ALTER ... MODIFY on SQLite.
        return [(255,)]
    m = _RE_INFO_COLUMNS_IN.search(sql)
    if m:
        wanted = re.findall(r"'([^']+)'", m.group(2))
        existing = {c.lower(): c for c in _table_columns(db, m.group(1))}
        return [(existing[w.lower()],) for w in wanted if w.lower() in existing]
    m = _RE_INFO_COLUMN.search(sql)
    if m:
        existing = {c.lower() for c in _table_columns(db, m.group(1))}
        return [(1 if m.group(2).lower() in existing else 0,)]
    if _RE_INFO_TABLE.search(sql):
        name = ""
        if params:
            name = str(params[0])
        found = db.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND lower(name)=lower(?)",
            (name,)).fetchone()[0]
        return [(int(found),)]
    return [(0,)]


# ---------------------------------------------------------------------------
# connection / cursor objects
# ---------------------------------------------------------------------------
class _Cursor:
    """sqlite3 cursor wearing the mysql-connector cursor interface."""

    def __init__(self, connection):
        self._connection = connection
        self._db = connection._db
        self._dictionary = connection._dictionary
        self._cur = self._db.cursor()
        self._prepared = None
        self._buffer = None

    # -- execute -----------------------------------------------------------
    def execute(self, sql, params=None):
        params = () if params is None else params
        self._prepared = None
        self._buffer = None
        info = _intercept_information_schema(self._db, sql, params)
        if info is not None:
            self._prepared = info
            return None

        create = _RE_CREATE.match(sql)
        if create:
            name = create.group(1)
            exists = self._db.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND lower(name)=lower(?)",
                (name,)).fetchone()[0]
            if not exists:
                self._cur.execute(_translate_ddl(sql))
            return None

        alter = _RE_ALTER_ADD.match(sql)
        if alter:
            existing = {c.lower() for c in _table_columns(self._db, alter.group(1))}
            if alter.group(2).lower() in existing:
                return None
            self._cur.execute(_translate_ddl(sql))
            return None

        self._cur.execute(_translate(sql), tuple(params))
        return None

    def executemany(self, sql, seq_of_params):
        self._prepared = None
        self._buffer = None
        self._cur.executemany(_translate(sql), [tuple(p) for p in seq_of_params])
        return None

    # -- results -----------------------------------------------------------
    def _buffer_rows(self):
        if self._buffer is None:
            if self._prepared is not None:
                self._buffer = list(self._prepared)
            else:
                rows = self._cur.fetchall()
                if self._dictionary:
                    names = [d[0] for d in (self._cur.description or [])]
                    rows = [dict(zip(names, row)) for row in rows]
                self._buffer = rows
        return self._buffer

    def fetchone(self):
        rows = self._buffer_rows()
        return rows.pop(0) if rows else None

    def fetchmany(self, size=1):
        rows = self._buffer_rows()
        chunk = rows[:size]
        del rows[:len(chunk)]
        return chunk

    def fetchall(self):
        rows = self._buffer_rows()
        out = list(rows)
        rows.clear()
        return out

    def __iter__(self):
        return iter(self.fetchall())

    @property
    def description(self):
        if self._prepared is not None:
            return None
        return self._cur.description

    @property
    def lastrowid(self):
        return self._cur.lastrowid

    @property
    def rowcount(self):
        return self._cur.rowcount

    @property
    def arraysize(self):
        return self._cur.arraysize

    @arraysize.setter
    def arraysize(self, value):
        self._cur.arraysize = value

    def close(self):
        self._cur.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


class _Connection:
    """sqlite3 connection wearing the mysql-connector connection interface."""

    def __init__(self, path):
        self.path = path
        self._dictionary = False
        self._db = sqlite3.connect(path, timeout=30, isolation_level="",
                                   check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.execute("PRAGMA busy_timeout=30000")
        self._db.create_function("CONCAT", -1, _concat, deterministic=False)
        self._db.create_function("SUBSTRING_INDEX", 3, _substring_index, deterministic=True)

    def cursor(self, dictionary=False, buffered=True, **kwargs):
        child = _Cursor(self)
        child._dictionary = bool(dictionary)
        return child

    def commit(self):
        self._db.commit()

    def rollback(self):
        self._db.rollback()

    def close(self):
        try:
            self._db.close()
        except sqlite3.Error:
            pass

    def ping(self, reconnect=True, attempts=1, delay=0):
        return True

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


# ---------------------------------------------------------------------------
# startup: create the schema when the database file is brand new
# ---------------------------------------------------------------------------
def _ensure_schema(path):
    conn = sqlite3.connect(path, timeout=30)
    try:
        have = conn.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='users'"
        ).fetchone()[0]
        if have:
            return
        for candidate in SCHEMA_CANDIDATES:
            if os.path.exists(candidate):
                with open(candidate, "r", encoding="utf-8") as fh:
                    conn.executescript(fh.read())
                conn.commit()
                print(f"[db_sqlite] created a fresh database from {candidate}")
                return
        raise Error(f"Database file {path} has no schema and no schema_sqlite.sql "
                    "was found beside the application. Reinstall, or copy "
                    "schema_sqlite.sql next to App.py.")
    finally:
        conn.close()


def get_db_connection():
    """A fresh connection to the SQLite file (one per caller, closed by them)."""
    path = _db_path()
    folder = os.path.dirname(path)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder, exist_ok=True)
    if not os.path.exists(path):
        _ensure_schema(path)
    return _Connection(path)
