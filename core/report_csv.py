"""core/report_csv.py — one CSV writer for the six report registers.

WHAT THIS FILE DOES
-------------------
The register screen, its print sheet and this exporter all read the same
`report_specs.REPORT_SPECS` description, so a column cannot exist on screen
and be missing from the download. Values are written as data, not display
markup: no peso sign, no thousands separators, ISO dates. That keeps the file
summable and sortable in Excel/LibreOffice.

Two safety rules matter here:

* **UTF-8 BOM** — without it Excel on Windows decodes the file as ANSI and
  mangles `₱`, `–` and names with accents. (The BOM is prepended by the
  route, not by build_csv(), so this module stays easy to preview/test.)
* **Formula-injection guard** — a text cell that begins with `=`, `+`, `-`,
  `@`, TAB or CR is prefixed with an apostrophe. Numbers are never guarded,
  so negative amounts stay numeric.
"""

import csv
import io
from datetime import date, datetime

# These characters tell Excel "the rest of this cell is a formula". A product
# name like "=SUM(A1)" would otherwise execute on the reviewer's machine.
# Do not remove any of them; add a character here if a new spreadsheet app
# starts interpreting something else.
_FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


def _text(value):
    """None becomes an empty cell; everything else becomes a string."""
    if value is None:
        return ""
    return str(value)


def _guard(text):
    """Neutralise a spreadsheet formula while keeping the visible text.

    The apostrophe is Excel's "treat as text" marker, so the reviewer still
    sees the original name, but it is never executed.
    """
    if not text:
        return text
    stripped = text.lstrip()          # "  =A1" is still a formula to Excel
    if stripped and stripped[0] in _FORMULA_STARTS:
        return "'" + text
    return text


def _number(value, fmt):
    """Numbers are written raw so Excel keeps them sortable/summable.

    money      -> two decimals, no currency symbol  (1234.50)
    qty_signed -> plain integer                     (-5 / 5)
    int        -> plain integer
    Bad/missing values become an empty cell instead of crashing the export.
    """
    try:
        if fmt == "money":
            return f"{float(value or 0):.2f}"
        number = int(value or 0)
        if fmt == "qty_signed":
            return str(number)  # CSV stays numeric: no leading '+'
        return str(number)
    except (TypeError, ValueError):
        return ""


def _date(value):
    """Always YYYY-MM-DD (ISO), because that sorts correctly in every tool."""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")
    text = _text(value).strip()
    return text[:10] if len(text) >= 10 else text


def _datetime(value):
    """Always YYYY-MM-DD HH:MM:SS for audit-style timestamps."""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")
    return _text(value).strip()


def _format(value, fmt):
    """One value in CSV form for a spec `fmt`.

    `fmt` comes from core/report_specs.py. Unknown formats fall through to
    guarded text, so adding a spec column with a typo cannot crash an export.
    """
    if fmt == "int_opt":
        # None means "no verdict yet" (a pending delivery receipt): the cell
        # stays empty rather than claiming zero was accepted.
        return "" if value is None else _number(value, "int")
    if fmt in ("money", "int", "qty_signed"):
        return _number(value, fmt)
    if fmt == "date":
        return _date(value)
    if fmt == "datetime":
        return _datetime(value)
    if fmt == "partial":
        return "Partial" if value else "Complete"
    if fmt == "status":
        return _guard(_text(value or "Pending"))
    if fmt == "stock":
        return _guard(_text(value))
    return _guard(_text(value))


def cell(row, column):
    """One CSV cell for one row/column, formatted from the spec's `fmt`."""
    return _format(row.get(column["key"]), column.get("fmt", "text"))


def build_csv(spec, rows, totals=None):
    """The whole register as CSV text (CRLF line endings, no BOM).

    The caller prepends `\\ufeff`; keeping the BOM out of here makes this
    function easy to test and lets stdout previews stay readable.

    spec   : one entry from report_specs.REPORT_SPECS (column labels/fmts)
    rows   : the FULL filtered row list (not just the visible page)
    totals : optional [{"key": ..., "value": ...}, ...] footer values
    """
    out = io.StringIO()
    # CRLF is what Excel expects from Windows; csv handles escaping quotes,
    # commas and embedded newlines for us.
    writer = csv.writer(out, lineterminator="\r\n")
    columns = spec.get("columns") or []
    writer.writerow([c.get("label", c.get("key", "")) for c in columns])
    for row in rows or []:
        writer.writerow([cell(row, c) for c in columns])
    if totals:
        by_key = {t.get("key"): t for t in totals}
        total_row = []
        for column in columns:
            entry = by_key.get(column.get("key"))
            total_row.append(_format(entry.get("value"), column.get("fmt", "text"))
                             if entry else "")
        if total_row:
            # Put the word TOTAL in the first column so the footer reads as a
            # label instead of a data row. Change this word here if needed.
            total_row[0] = "TOTAL"
        writer.writerow(total_row)
    return out.getvalue()
