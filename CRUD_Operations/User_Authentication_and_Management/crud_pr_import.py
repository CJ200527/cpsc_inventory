"""crud_pr_import.py — Excel PR import parser (read-only, no writes).

WHAT THIS FILE DOES
    Reads an uploaded `.xlsx` PR file, checks EVERY row first, and only then
    hands clean groups to `crud_pr.create_purchase_request()`. It also builds
    the downloadable blank template in memory.

WHO CALLS IT
    App.py's PR import routes (`pr_import`, the validate-preview POST and the
    confirm POST). Nothing else.

FUNCTION MAP
    build_pr_template_bytes() -> the sample .xlsx the user downloads
    parse_pr_workbook()       -> uploaded file -> (groups, errors)
    _clean_money()            -> "Php 1,200.50" -> 1200.50
    _clean_qty()              -> "1,000" -> 1000 (whole units only)

THE ZERO-WRITES RULE
    Validation happens entirely here, before anything is saved. If `errors`
    comes back non-empty the caller MUST refuse the whole file — not a single
    row is inserted. A half-imported PR is worse than a refused one.

CHANGE HERE
    * the template's example rows   -> `TEMPLATE_SAMPLES`
    * the column titles / widths   -> `TEMPLATE_HEADERS`, `TEMPLATE_WIDTHS`
    * the accepted spreadsheet headings -> `HEADER_ALIASES` (e.g. add "amount"
      if your office paper says Amount instead of Price)
    * the product categories       -> `CATEGORIES`

WATCH OUT
    * The WHOLE FILE becomes ONE purchase request (same as the manual form);
      every line keeps its own Source/Fund. The per-fund groups returned here
      exist for the preview display only — the confirm route flattens them
      into a single create_purchase_request() call.
    * The duplicate scan uses the same composite key as a typed PR: fund +
      item + category + unit + size + details. The same product on a different
      fund is NOT a duplicate.
    * Never move validation into the confirm step. The preview exists so the
      user can fix the file before anything is written.
"""

import io

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

# CHANGE HERE: the only product categories an imported row may use. This must
# match the categories your data layer and Settings page understand.
CATEGORIES = ("Consumables", "Tools", "Equipment")
_CATEGORY_MAP = {c.lower(): c for c in CATEGORIES}

# Schema limits (see dev/maintenance/Database_Tables.py). Without these a
# too-long cell passes the preview and only dies later inside the confirm
# transaction as a raw database error the user cannot read.
MAX_ROWS = 1000
MAX_ITEM_NAME = 100
MAX_UNIT = 20
MAX_SIZE = 20
MAX_FUND = 50
MAX_PRICE = 99999999.99

# CHANGE HERE: the alternative spreadsheet headings accepted for each column.
# Matching ignores case and extra spaces. Add a spelling here if the office
# changes its paper form (e.g. add "amount" under "price").
HEADER_ALIASES = {
    "source": {"source", "fund", "fund source", "fund_source"},
    "item_name": {"item", "item name", "item_name"},
    "quantity": {"qty", "qu", "quantity"},
    "unit": {"unit"},
    "price": {"price", "unit price", "unit_price"},
    "category": {"category"},
    "size": {"size"},
    "details": {"details", "detail", "specification", "specifications",
                "specs", "description"},
}


# CHANGE HERE: the blank template the user downloads. `TEMPLATE_WIDTHS` are
# Excel column widths in characters; `TEMPLATE_SAMPLES` are the example rows
# (they are never imported — they only show the expected format).
TEMPLATE_HEADERS = ["Source", "Item", "Qty", "Unit", "Price",
                    "Category", "Size", "Details"]
TEMPLATE_WIDTHS = [14, 52, 8, 10, 12, 14, 14, 34]
TEMPLATE_SAMPLES = [
    ["Fund 05", "Book Paper (Long)", 19, "ream", 245.00,
     "Consumables", "N/A", "80gsm"],
    ["Fund 05", "EPSON ink - 003 (Black)", 5, "bot.", 650.00,
     "Consumables", "N/A", "Genuine"],
    ["Fund 05 ID", "SD Card 256 Gb", 1, "pcs", 1800.00,
     "Equipment", "N/A", "For camera"],
    ["Fund 06", "Sublimation Ink Cuyi (CMYK)", 5, "set", 1500.00,
     "Consumables", "N/A", "Lanyard printing"],
    ["Fund 06", "Teflon sheets for heat press machine 25x100cm", 2, "pcs",
     400.00, "Tools", "25x100cm", "Heat press accessory"],
]


def build_pr_template_bytes():
    """Generates the sample template in memory (BytesIO) — no disk reads,
    so an open/locked master copy can never break the download."""
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "PR_Items"
    hdr_font = Font(bold=True, color="FFFFFF")
    hdr_fill = PatternFill("solid", fgColor="0D47A1")
    thin = Side(style="thin", color="D0DBE5")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for c, (h, w) in enumerate(zip(TEMPLATE_HEADERS, TEMPLATE_WIDTHS), start=1):
        cell = ws.cell(row=1, column=c, value=h)
        cell.font = hdr_font
        cell.fill = hdr_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border
        ws.column_dimensions[cell.column_letter].width = w
    for r, row in enumerate(TEMPLATE_SAMPLES, start=2):
        for c, v in enumerate(row, start=1):
            cell = ws.cell(row=r, column=c, value=v)
            cell.border = border
            if c == 3:
                cell.number_format = "0"  # whole units only — never 19.00
                cell.alignment = Alignment(horizontal="right")
            elif c == 5:
                cell.number_format = "#,##0.00"
                cell.alignment = Alignment(horizontal="right")
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def _norm_header(value):
    return str(value or "").strip().lower()


def _clean_money(value):
    """'Php 1,200.50' -> 1200.50. Raises ValueError on garbage/negatives."""
    if value is None or (isinstance(value, str) and not value.strip()):
        raise ValueError("missing price")
    if isinstance(value, (int, float)):
        num = float(value)
    else:
        txt = str(value).strip()
        for token in ("Php", "PHP", "php", "P", "\u20b1", ","):
            txt = txt.replace(token, "")
        num = float(txt.strip())
    if num < 0:
        raise ValueError("price must not be negative")
    return round(num, 2)


def _clean_qty(value):
    """Whole units only, at least 1 (paper quirk: '19', '1,000'). Raises."""
    if value is None or (isinstance(value, str) and not value.strip()):
        raise ValueError("missing quantity")
    if isinstance(value, float):
        if not value.is_integer():
            raise ValueError("quantity must be whole units")
        num = int(value)
    elif isinstance(value, int):
        num = value
    else:
        txt = str(value).strip().replace(",", "")
        num = int(float(txt)) if "." in txt else int(txt)
        if "." in txt and not float(txt).is_integer():
            raise ValueError("quantity must be whole units")
    if num < 1:
        raise ValueError("quantity must be at least 1")
    return num


def parse_pr_workbook(stream):
    """Returns (groups, errors). groups = [{fund, items, total}] in
    first-seen Source order; items match create_purchase_request() payloads.
    errors = ['Row 7: ...', ...]. Empty-data file -> single error."""
    errors = []
    try:
        wb = load_workbook(stream, read_only=True, data_only=True)
    except Exception:
        return [], [" unreadable Excel file (.xlsx only)."]
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return [], [" the file is empty."]
    if len(rows) - 1 > MAX_ROWS:
        return [], [" the file has too many rows (%d). The maximum is %d."
                    % (len(rows) - 1, MAX_ROWS)]
    col = {}
    for idx, cell in enumerate(rows[0]):
        key = _norm_header(cell)
        for field, aliases in HEADER_ALIASES.items():
            if key in aliases and field not in col:
                col[field] = idx
    missing = [f for f in ("source", "item_name", "quantity", "unit",
                           "price", "category") if f not in col]
    if missing:
        return [], [" header row not recognized (missing: %s). Use the official template." % ", ".join(missing)]
    items = []
    for lineno, row in enumerate(rows[1:], start=2):
        def _cell(field):
            i = col[field]
            return row[i] if i < len(row) else None

        def _text(field):
            return str(_cell(field) or "").strip()

        if not any(str(c or "").strip() for c in row):
            continue  # fully blank row
        label = "Row %d" % lineno
        name = _text("item_name")
        if not name:
            errors.append("%s: missing Item name." % label)
            continue
        if len(name) > MAX_ITEM_NAME:
            errors.append("%s ('%s…'): Item name is too long (max %d characters)."
                          % (label, name[:24], MAX_ITEM_NAME))
            continue
        fund = _text("source")
        if not fund:
            errors.append("%s ('%s'): missing Source/Fund." % (label, name))
            continue
        if len(fund) > MAX_FUND:
            errors.append("%s ('%s'): Source/Fund is too long (max %d characters)."
                          % (label, name, MAX_FUND))
            continue
        try:
            qty = _clean_qty(_cell("quantity"))
        except (ValueError, TypeError, AttributeError):
            errors.append("%s ('%s'): bad Quantity (whole units, 1 or more)." % (label, name))
            continue
        try:
            price = _clean_money(_cell("price"))
        except (ValueError, TypeError, AttributeError):
            errors.append("%s ('%s'): bad Price (number, 0 or more)." % (label, name))
            continue
        if price > MAX_PRICE:
            errors.append("%s ('%s'): Price is too large (max {:,.2f}).".format(MAX_PRICE)
                          % (label, name))
            continue
        cat = _CATEGORY_MAP.get(_text("category").lower())
        if not cat:
            errors.append("%s ('%s'): Category must be Consumables, Tools, or Equipment." % (label, name))
            continue
        unit = _text("unit") or "pcs"
        size = _text("size") or "N/A"
        if len(unit) > MAX_UNIT:
            errors.append("%s ('%s'): Unit is too long (max %d characters)."
                          % (label, name, MAX_UNIT))
            continue
        if len(size) > MAX_SIZE:
            errors.append("%s ('%s'): Size is too long (max %d characters)."
                          % (label, name, MAX_SIZE))
            continue
        items.append({
            "item_name": name,
            "category": cat,
            "unit": unit,
            "size": size,
            "details": _text("details"),
            "price": price,
            "quantity": qty,
            "_fund": fund,
        })
    if not items and not errors:
        return [], [" no item rows found."]
    if errors:
        return [], errors
    # Per-fund duplicate scan (same guard as typed PRs, but row-aware).
    # CHANGE HERE: what counts as "the same item" inside one fund. Adding a
    # field below makes near-identical rows stricter; removing one allows more.
    seen = {}
    for it in items:
        key = (it["_fund"].lower(),
               it["item_name"].strip().lower(),
               it["category"].lower(),
               it["unit"].strip().lower(),
               it["size"].strip().lower(),
               it["details"].strip().lower())
        if key in seen:
            errors.append("Duplicate of an earlier row ('%s' under %s) — merge their quantities instead."
                          % (it["item_name"], it["_fund"]))
        else:
            seen[key] = True
    if errors:
        return [], errors
    groups = []
    order = []
    for it in items:
        if it["_fund"] not in order:
            order.append(it["_fund"])
    for fund in order:
        g_items = []
        for it in items:
            if it["_fund"] == fund:
                row = dict(it)
                row["fund_source"] = it["_fund"]
                del row["_fund"]
                g_items.append(row)
        total = sum(r["price"] * r["quantity"] for r in g_items)
        groups.append({"fund": fund, "items": g_items, "total": round(total, 2)})
    return groups, []
