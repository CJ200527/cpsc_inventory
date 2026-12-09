"""Report registry for the Reports module.

WHAT THIS FILE DOES
-------------------
One table definition per report, plus the period resolver every register and
its print sheet share. Keeping the specs out of App.py means the screens, the
print sheet, the CSV export and the tests all read the same description of a
report, so a column cannot exist on paper and be missing on screen.

HOW TO READ A SPEC
------------------
Each entry in REPORT_SPECS answers:
  title / print_title  -> headings on screen and paper
  date_field           -> which column the period filter applies to
                          (None = snapshot report, no date range)
  filters              -> dropdowns shown in the filter panel
  columns              -> table columns in order (key = row dict key)
  totals               -> tfoot values (summed over the FULL filtered set)
  summary_lead/summary -> KPI cards above the table
  empty                -> text shown when nothing matches
  row_link             -> optional click-through to the record

Nothing here touches the database and nothing is formatted for display: the
templates own rendering, this module owns *what* a report contains and *which
period* it covers.
"""

from calendar import monthrange
from datetime import date, datetime

# CHANGE HERE: the window a register opens with when the URL has no period.
# Must be one of RANGES below. "this_year" keeps first load bounded but wide
# enough that an empty current month does not look like a broken report.
DEFAULT_RANGE = "this_year"

# Every accepted period keyword. Adding a new one also needs (a) a label in
# RANGE_CHOICES and (b) a branch in resolve_range(); otherwise URLs carrying
# it silently fall back to DEFAULT_RANGE.
RANGES = ("this_month", "last_month", "this_year", "custom", "all")

# CHANGE HERE: the dropdown choices, in display order. The left value is the
# URL parameter; the right value is what the user reads.
RANGE_CHOICES = (
    ("this_month", "This Month"),
    ("last_month", "Last Month"),
    ("this_year", "This Year"),
    ("custom", "Custom range"),
    ("all", "All time"),
)

RANGE_LABELS = dict(RANGE_CHOICES)


def _fmt_short(d):
    # Uppercase 3-letter month keeps the period pill compact:
    #   JAN 1 - DEC 31 | 2026   (owner request 2026-11-29)
    return f"{d.strftime('%b').upper()} {d.day}"


def _month_bounds(year, month):
    return date(year, month, 1), date(year, month, monthrange(year, month)[1])


def _parse(raw):
    raw = (raw or "").strip()[:10]
    if not raw:
        return None
    try:
        return datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError:
        return None


def _span(start, end):
    # Compact forms, one year mentioned once:
    #   same day        -> NOV 29 | 2026
    #   same month      -> NOV 1 - 30 | 2026
    #   same year       -> JAN 1 - DEC 31 | 2026
    #   two years       -> DEC 15, 2025 - JAN 15, 2026
    if start == end:
        return f"{_fmt_short(start)} | {start.year}"
    if (start.year, start.month) == (end.year, end.month):
        return f"{_fmt_short(start)} - {end.day} | {end.year}"
    if start.year == end.year:
        return f"{_fmt_short(start)} - {_fmt_short(end)} | {end.year}"
    return f"{_fmt_short(start)}, {start.year} - {_fmt_short(end)}, {end.year}"


def resolve_range(range_key, date_from="", date_to="", today=None):
    """Resolve a period preset into (start, end, label, error).

    Named periods always span their FULL calendar extent — an in-progress
    month still covers every day of that month, so an empty stretch reads as
    "no records yet" instead of "the report is broken". Only `custom` is taken
    literally, and an impossible custom range says why rather than silently
    falling back (the dashboard's hard-won rule).
    """
    today = today or date.today()
    key = (range_key or "").strip().lower()
    if key not in RANGES:
        key = DEFAULT_RANGE          # unknown/hand-typed value: safe default

    # "All time" is unbounded. No start/end means range_params() returns "",
    # "" and the crud query adds no date predicate.
    if key == "all":
        return {"key": "all", "start": None, "end": None,
                "label": f"All time (through {_fmt_short(today)}, {today.year})", "error": None}

    # Custom is the ONLY literal window. Both dates must parse, must not be
    # in the future, and must be in the right order. On failure we return the
    # default window PLUS an error so the route can flash the reason.
    if key == "custom":
        start = _parse(date_from)
        end = _parse(date_to)
        error = None
        if start is None or end is None:
            error = "Choose both a start and an end date for a custom range."
        elif start > today or end > today:
            error = "A report cannot include future dates."
        elif start > end:
            error = "The start date must be on or before the end date."
        if error:
            fallback = resolve_range(DEFAULT_RANGE, today=today)
            fallback["error"] = error
            return fallback
        return {"key": "custom", "start": start, "end": end,
                "label": _span(start, end), "error": None}

    # Named periods span their FULL calendar extent — including days that
    # have not happened yet — so "this month" always shows every day.
    if key == "last_month":
        # January needs the year rolled back to December of last year.
        year, month = (today.year - 1, 12) if today.month == 1 else (today.year, today.month - 1)
        start, end = _month_bounds(year, month)
    elif key == "this_year":
        start, end = date(today.year, 1, 1), date(today.year, 12, 31)
    else:
        start, end = _month_bounds(today.year, today.month)
        key = "this_month"
    return {"key": key, "start": start, "end": end, "label": _span(start, end), "error": None}


def range_params(resolved):
    """(date_from, date_to) as ISO strings for the crud helpers ('' = unbounded)."""
    if not resolved or not resolved.get("start"):
        return "", ""
    return resolved["start"].isoformat(), resolved["end"].isoformat()


def _sum(rows, key):
    total = 0
    for row in rows:
        value = row.get(key)
        if value is None:
            continue
        try:
            total += value
        except TypeError:
            continue
    return total


def build_totals(rows, spec):
    """tfoot values in column order (keys that sum to nothing are still listed)."""
    return [{"key": item["key"], "label": item["label"], "fmt": item["fmt"],
             "value": _sum(rows, item["key"])} for item in spec.get("totals", [])]


def build_summary(rows, spec):
    """KPI cards for the register strip.

    Each card carries the presentation the system's metric cards use
    (kpi-icons glyph, badge tone, sub-line), so the registry stays the
    single description of a report — the template only loops.
    """
    lead = spec.get("summary_lead") or {}
    cards = [{"label": lead.get("label", "Records"), "value": len(rows), "fmt": "int",
              "icon": lead.get("icon", "k-checks"), "tone": lead.get("tone", "blue"),
              "sub": lead.get("sub", "Rows in the selected period")}]
    for item in spec.get("summary", []):
        cards.append({"label": item["label"], "value": _sum(rows, item["key"]),
                      "fmt": item["fmt"], "icon": item.get("icon", "k-checks"),
                      "tone": item.get("tone", "blue"), "sub": item.get("sub", "")})
    return cards


# ── THE REPORT REGISTRY ────────────────────────────────────────────────────
# CHANGE HERE to add/remove a column, label, total, KPI card or filter.
# A column is {"key": <row dict key>, "label": <header>, "fmt": <format>}.
#   fmt values understood by the template/CSV: ref, ref_plain, text,
#   text_strong, strong, fund, money, int, int_opt (blank while None),
#   qty_signed, date, datetime, partial, status, stock.
# The register template loops over these lists — never hand-list columns in a
# template. The print sheet, CSV export and tests all read this same dict.
REPORT_SPECS = {
    # PR register — source: purchase_requests (+ joined requester).
    "pr": {
        "title": "PR Register",
        "print_title": "PURCHASE REQUEST REGISTER",
        "subtitle": "Purchase requests created in the selected period.",
        "date_field": "date_requested",
        "search_placeholder": "Search PR #, requested by...",
        "filters": [
            {"name": "status_filter", "label": "Director Status", "id": "rpt-pr-status",
             "choices": ["All", "Pending", "Approved", "Rejected"]},
            {"name": "po_status_filter", "label": "Procurement Status", "id": "rpt-pr-po",
             "choices": ["All", "Pending", "Approved", "Rejected"]},
        ],
        "columns": [
            {"key": "pr_number", "label": "PR No.", "fmt": "ref"},
            {"key": "date_requested", "label": "Date Requested", "fmt": "datetime"},
            {"key": "requester", "label": "Requested By", "fmt": "text"},
            {"key": "fund_source", "label": "Fund Source", "fmt": "fund"},
            {"key": "total_price", "label": "Amount", "fmt": "money", "align": "right"},
            {"key": "status", "label": "Director", "fmt": "status"},
            {"key": "po_status", "label": "Procurement", "fmt": "status"},
        ],
        "totals": [{"key": "total_price", "label": "TOTAL AMOUNT", "fmt": "money"}],
        "summary_lead": {"icon": "k-pr", "tone": "blue",
                         "sub": "PR documents in this period"},
        "summary": [{"key": "total_price", "label": "Total Amount", "fmt": "money",
                     "icon": "k-asset", "tone": "purple",
                     "sub": "Sum of line totals"}],
        "empty": "No purchase requests were created in this period.",
        "row_link": {"kind": "pr", "number_key": "pr_number", "id_key": "pr_id",
                     "print_endpoint": "pr_print_view", "print_arg": "pr_id"},
    },
    # Delivery register — source: delivery (DR) + its lines and linked IAR.
    # Accepted / Refused stay blank (—) until an IAR inspects THAT receipt, so
    # a pending row never borrows a number from another delivery of its PR.
    "delivery": {
        "title": "Delivery Register",
        "print_title": "DELIVERY RECEIPT REGISTER",
        "subtitle": "Delivery receipts recorded in the selected period.",
        "date_field": "delivery_date",
        "search_placeholder": "Search DR #, supplier, PO #, PR #...",
        "filters": [
            {"name": "status_filter", "label": "Status", "id": "rpt-dr-status",
             "choices": ["All", "Pending", "Received", "Cancelled"]},
        ],
        "columns": [
            {"key": "delivery_number", "label": "DR No.", "fmt": "ref_plain"},
            {"key": "delivery_date", "label": "Delivery Date", "fmt": "date"},
            {"key": "pr_number", "label": "PR No.", "fmt": "ref_plain"},
            {"key": "supplier_name", "label": "Supplier", "fmt": "text"},
            {"key": "po_number", "label": "PO Number", "fmt": "text"},
            {"key": "dr_requested", "label": "Requested", "fmt": "int", "align": "right"},
            {"key": "dr_delivered", "label": "Delivered", "fmt": "int", "align": "right"},
            {"key": "dr_accepted", "label": "Accepted", "fmt": "int_opt", "align": "right"},
            {"key": "dr_refused", "label": "Refused", "fmt": "int_opt", "align": "right"},
            {"key": "delivery_status", "label": "Delivery Status", "fmt": "text"},
            {"key": "status", "label": "Acceptance Status", "fmt": "status"},
            {"key": "iar_number", "label": "IAR No.", "fmt": "ref_plain"},
        ],
        "totals": [
            {"key": "dr_delivered", "label": "TOTAL DELIVERED", "fmt": "int"},
            {"key": "dr_accepted", "label": "TOTAL ACCEPTED", "fmt": "int_opt"},
        ],
        "summary_lead": {"icon": "k-checks", "tone": "blue",
                         "sub": "Delivery receipts in this period"},
        "summary": [
            {"key": "dr_delivered", "label": "Delivered Qty", "fmt": "int",
             "icon": "k-products", "tone": "amber",
             "sub": "Units handed over on these receipts"},
            {"key": "dr_accepted", "label": "Accepted Qty", "fmt": "int",
             "icon": "k-check", "tone": "blue",
             "sub": "Units accepted by an IAR"},
        ],
        "empty": "No delivery receipts were recorded in this period.",
        "row_link": None,
    },
    # IAR register — source: iar (+ joined PR), one row per received delivery.
    "iar": {
        "title": "IAR Register",
        "print_title": "INSPECTION AND ACCEPTANCE REPORT REGISTER",
        "subtitle": "Deliveries received in the selected period.",
        "date_field": "iar_date",
        "search_placeholder": "Search IAR #, supplier, PR #...",
        "filters": [
            {"name": "status_filter", "label": "Status", "id": "rpt-iar-status",
             "choices": ["All", "Pending", "Received", "Incomplete"]},
            {"name": "partial_filter", "label": "Delivery", "id": "rpt-iar-partial",
             "choices": ["All", "Complete", "Partial"]},
        ],
        "columns": [
            {"key": "iar_number", "label": "IAR No.", "fmt": "ref"},
            {"key": "iar_date", "label": "IAR Date", "fmt": "datetime"},
            {"key": "po_date", "label": "PO Date", "fmt": "date"},
            {"key": "supplier_name", "label": "Supplier", "fmt": "text"},
            {"key": "pr_number", "label": "PR No.", "fmt": "ref_plain"},
            {"key": "requester", "label": "Recorded By", "fmt": "text"},
            {"key": "total_qty", "label": "Received Qty", "fmt": "int", "align": "right"},
            {"key": "is_partial", "label": "Delivery", "fmt": "partial"},
            {"key": "status", "label": "Status", "fmt": "status"},
            {"key": "refusal_notes", "label": "Refusal Notes", "fmt": "text"},
        ],
        "totals": [
            {"key": "total_qty", "label": "TOTAL QTY", "fmt": "int"},
            {"key": "total_amount", "label": "TOTAL AMOUNT", "fmt": "money"},
        ],
        "summary_lead": {"icon": "k-iar", "tone": "blue",
                         "sub": "IAR documents in this period"},
        "summary": [
            {"key": "total_qty", "label": "Received Qty", "fmt": "int",
             "icon": "k-check", "tone": "amber",
             "sub": "Units accepted into stock"},
            {"key": "total_amount", "label": "Total Amount", "fmt": "money",
             "icon": "k-asset", "tone": "purple",
             "sub": "Value of deliveries received"},
        ],
        "empty": "No deliveries were received in this period.",
        "row_link": {"kind": "iar", "number_key": "iar_number", "id_key": "iar_id",
                     "print_endpoint": "delivery_print_view", "print_arg": "delivery_id"},
    },
    # Withdrawal register — source: withdrawals (RIS) + their line items.
    "withdraw": {
        "title": "Withdrawal Register",
        "print_title": "REQUISITION AND ISSUE SLIP REGISTER",
        "subtitle": "Items issued in the selected period.",
        "date_field": "date_requested",
        "search_placeholder": "Search RIS #, department, purpose...",
        "filters": [
            {"name": "status_filter", "label": "Status", "id": "rpt-wd-status",
             "choices": ["All", "Pending", "Approved", "Rejected"]},
        ],
        "columns": [
            {"key": "ris_number", "label": "RIS No.", "fmt": "text_strong"},
            {"key": "date_requested", "label": "Date Requested", "fmt": "datetime"},
            {"key": "date_issued", "label": "Date Issued", "fmt": "datetime"},
            {"key": "department", "label": "Department", "fmt": "text"},
            {"key": "purpose", "label": "Purpose", "fmt": "text"},
            {"key": "requester", "label": "Requested By", "fmt": "text"},
            {"key": "total_qty", "label": "Qty", "fmt": "int", "align": "right"},
            {"key": "total_amount", "label": "Amount", "fmt": "money", "align": "right"},
            {"key": "status", "label": "Status", "fmt": "status"},
        ],
        "totals": [
            {"key": "total_qty", "label": "TOTAL QTY", "fmt": "int"},
            {"key": "total_amount", "label": "TOTAL AMOUNT", "fmt": "money"},
        ],
        "summary_lead": {"icon": "k-withdraw", "tone": "blue",
                         "sub": "RIS documents in this period"},
        "summary": [
            {"key": "total_qty", "label": "Total Qty", "fmt": "int",
             "icon": "k-products", "tone": "orange",
             "sub": "Units issued to departments"},
            {"key": "total_amount", "label": "Total Amount", "fmt": "money",
             "icon": "k-asset", "tone": "purple",
             "sub": "Value of items issued"},
        ],
        "empty": "No withdrawals were recorded in this period.",
        "row_link": {"kind": "withdraw", "number_key": "ris_number", "id_key": "withdraw_id",
                     "print_endpoint": "withdraw_print_view", "print_arg": "withdraw_id"},
    },
    # Return register — source: returns + line items. Since 2026-12-08 a Return
    # is filed DIRECTLY against inventory (Equipment only), so the RIS link is
    # optional history and the register names the items instead.
    "return": {
        "title": "Return Register",
        "print_title": "RETURN SLIP REGISTER",
        "subtitle": "Items returned in the selected period.",
        "date_field": "date_returned",
        "search_placeholder": "Search return #, item, department...",
        "filters": [
            {"name": "status_filter", "label": "Status", "id": "rpt-rt-status",
             "choices": ["All", "Pending", "Approved", "Rejected"]},
        ],
        "columns": [
            {"key": "return_number", "label": "Return No.", "fmt": "ref"},
            {"key": "date_returned", "label": "Date Returned", "fmt": "datetime"},
            {"key": "items_summary", "label": "Item(s)", "fmt": "text"},
            {"key": "department", "label": "Department", "fmt": "text"},
            {"key": "requester", "label": "Returned By", "fmt": "text"},
            {"key": "conditions", "label": "Condition", "fmt": "text"},
            {"key": "reason_notes", "label": "Reasons", "fmt": "text"},
            {"key": "total_qty", "label": "Qty", "fmt": "int", "align": "right"},
            {"key": "total_amount", "label": "Amount", "fmt": "money", "align": "right"},
            {"key": "status", "label": "Status", "fmt": "status"},
        ],
        "totals": [
            {"key": "total_qty", "label": "TOTAL QTY", "fmt": "int"},
            {"key": "total_amount", "label": "TOTAL AMOUNT", "fmt": "money"},
        ],
        "summary_lead": {"icon": "k-return", "tone": "blue",
                         "sub": "Return slips in this period"},
        "summary": [
            {"key": "total_qty", "label": "Total Qty", "fmt": "int",
             "icon": "k-products", "tone": "orange",
             "sub": "Units on return slips"},
            {"key": "total_amount", "label": "Total Amount", "fmt": "money",
             "icon": "k-asset", "tone": "purple",
             "sub": "Value of returned items"},
        ],
        "empty": "No returns were recorded in this period.",
        "row_link": {"kind": "return", "number_key": "return_number", "id_key": "return_id",
                     "print_endpoint": "return_print_view", "print_arg": "return_id"},
    },
    # Inventory snapshot — NOT date-filtered (date_field None). Values are
    # computed from the CURRENT stock, so the period selector is hidden.
    "inventory": {
        "title": "Inventory Snapshot",
        "print_title": "STOCK INVENTORY REPORT",
        "subtitle": "Stock on hand, valued at the recorded unit price.",
        "date_field": None,
        "search_placeholder": "Search item, category, unit...",
        "filters": [
            {"name": "stock_status", "label": "Stock Status", "id": "rpt-inv-stock",
             "choices": ["All", "In Stock", "Low Stock", "Out of Stock", "Needs Attention"]},
        ],
        "columns": [
            {"key": "product_code", "label": "Code", "fmt": "ref_plain"},
            {"key": "product_name", "label": "Item", "fmt": "strong"},
            {"key": "details", "label": "Details", "fmt": "text"},
            {"key": "category", "label": "Category", "fmt": "text"},
            {"key": "unit", "label": "Unit", "fmt": "text"},
            {"key": "current_stock", "label": "Stock", "fmt": "int", "align": "right"},
            {"key": "reorder_level", "label": "Reorder", "fmt": "int", "align": "right"},
            {"key": "stock_status", "label": "Status", "fmt": "stock"},
            {"key": "price", "label": "Unit Price", "fmt": "money", "align": "right"},
            {"key": "total_value", "label": "Value", "fmt": "money", "align": "right"},
        ],
        "totals": [{"key": "total_value", "label": "TOTAL VALUE", "fmt": "money"}],
        "summary": [{"key": "total_value", "label": "Total Value", "fmt": "money",
                     "icon": "k-asset", "tone": "purple",
                     "sub": "Stock × unit price"}],
        "empty": "No items match these filters.",
        "row_link": None,
    },
    # Stock movement ledger — every row of stock_movements joined back to its
    # source document. "Balance" is a running per-product figure: it is shown,
    # never summed (totals are In / Out / Net only).
    "stock-movement": {
        "title": "Stock Movement Ledger",
        "print_title": "STOCK MOVEMENT LEDGER",
        "subtitle": "Every receipt, issuance, return and write-off recorded by the system.",
        "date_field": "created_at",
        "search_placeholder": "Search product, document number...",
        "filters": [
            {"name": "reference_type", "label": "Source", "id": "rpt-sm-source",
             "choices": ["All", "IAR", "Withdrawal", "Return", "Return-Unserviceable",
                         "Return-WriteOff"]},
        ],
        "columns": [
            {"key": "created_at", "label": "Date", "fmt": "datetime"},
            {"key": "source_label", "label": "Source", "fmt": "text"},
            {"key": "doc_number", "label": "Document No.", "fmt": "ref_plain"},
            {"key": "doc_ref", "label": "Reference", "fmt": "text"},
            {"key": "product_name", "label": "Item", "fmt": "strong"},
            {"key": "qty_in", "label": "In", "fmt": "int", "align": "right"},
            {"key": "qty_out", "label": "Out", "fmt": "int", "align": "right"},
            {"key": "net_qty", "label": "Change", "fmt": "qty_signed", "align": "right"},
            {"key": "balance_after", "label": "Balance", "fmt": "int", "align": "right"},
            {"key": "fullname", "label": "Recorded By", "fmt": "text"},
        ],
        "totals": [
            {"key": "qty_in", "label": "TOTAL IN", "fmt": "int"},
            {"key": "qty_out", "label": "TOTAL OUT", "fmt": "int"},
            {"key": "net_qty", "label": "NET CHANGE", "fmt": "qty_signed"},
        ],
        "summary_lead": {"icon": "k-checks", "tone": "blue",
                         "sub": "Ledger entries in this period"},
        "summary": [
            {"key": "qty_in", "label": "Stock In", "fmt": "int",
             "icon": "k-iar", "tone": "orange",
             "sub": "Units received into stock"},
            {"key": "qty_out", "label": "Stock Out", "fmt": "int",
             "icon": "k-withdraw", "tone": "red",
             "sub": "Units issued from stock"},
            {"key": "net_qty", "label": "Net Change", "fmt": "qty_signed",
             "icon": "k-check", "tone": "blue",
             "sub": "Stock In minus Stock Out"},
        ],
        "empty": "No stock movements were recorded in this period.",
        "row_link": None,
    },
}

# Hub cards shown on /reports. CHANGE HERE to add a report card. `kind` must
# exist in REPORT_SPECS and `icon` must exist in one of the three sprites
# (kpi-icons.js / action-icons.js / nav-icons.js), otherwise the card paints
# an empty icon slot.
HUB_GROUPS = (
    {
        "label": "Transaction Registers",
        "cards": (
            {"kind": "pr", "icon": "k-pr", "title": "PR Register",
             "blurb": "Purchase requests created within a period."},
            {"kind": "delivery", "icon": "k-checks", "title": "Delivery Register",
             "blurb": "Delivery receipts recorded within a period."},
            {"kind": "iar", "icon": "k-iar", "title": "IAR Register",
             "blurb": "Deliveries received within a period."},
            {"kind": "withdraw", "icon": "k-withdraw", "title": "Withdrawal Register",
             "blurb": "Items issued within a period."},
            {"kind": "return", "icon": "k-return", "title": "Return Register",
             "blurb": "Items returned within a period."},
        ),
    },
    {
        "label": "Stock Reports",
        "cards": (
            {"kind": "inventory", "icon": "n-inventory", "title": "Inventory Snapshot",
             "blurb": "Stock on hand, valued, with reorder status."},
            {"kind": "stock-movement", "icon": "k-movement", "title": "Stock Movement Ledger",
             "blurb": "Every receipt, issuance and restock, with running balance."},
        ),
    },
)
