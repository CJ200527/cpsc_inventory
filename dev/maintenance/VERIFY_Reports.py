"""Read-only end-to-end check of the Reports module against the running app.

Every request is a GET, so the database is never written. Needs `python App.py`
running on 127.0.0.1:5000 and MySQL up (both logins: admin / Staff, password 123).

Run: python maintenance\\VERIFY_Reports.py
"""
import http.cookiejar
import json
import re
import sys
import urllib.parse
import urllib.request

import mysql.connector

BASE = "http://127.0.0.1:5000"
DB = dict(host="127.0.0.1", user="root", database="production_inventory_db")
results = []

REGISTERS = ("pr", "iar", "withdraw", "return", "inventory", "stock-movement")
TITLES = {
    "pr": "PR Register",
    "iar": "IAR Register",
    "withdraw": "Withdrawal Register",
    "return": "Return Register",
    "inventory": "Inventory Snapshot",
    "stock-movement": "Stock Movement Ledger",
}


def check(label, ok, detail=""):
    results.append((label, bool(ok), detail))
    print(("PASS  " if ok else "FAIL  ") + label + (("  -> " + str(detail)) if detail and not ok else ""))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Let the caller see a 302 instead of silently following it."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def opener(follow=True):
    handlers = [urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())]
    if not follow:
        handlers.append(NoRedirect())
    return urllib.request.build_opener(*handlers)


def login(username, follow=True):
    op = opener(follow)
    op.open(BASE + "/login", data=urllib.parse.urlencode(
        {"username": username, "password": "123"}).encode(), timeout=25).read()
    return op


def get(op, path):
    """(status, body) — a 302 raised by NoRedirect is reported, not thrown."""
    try:
        r = op.open(BASE + path, timeout=30)
        return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode("utf-8", "replace")


def sample_numbers():
    """One real document number per module (read-only lookup)."""
    conn = mysql.connector.connect(**DB)
    cur = conn.cursor()
    picks = {}
    for kind, sql in (
        ("pr", "SELECT pr_number FROM purchase_requests ORDER BY pr_id DESC LIMIT 1"),
        ("iar", "SELECT iar_number FROM iar ORDER BY iar_id DESC LIMIT 1"),
        ("withdraw", "SELECT ris_number FROM `withdraw` ORDER BY withdraw_id DESC LIMIT 1"),
        ("return", "SELECT return_number FROM `return` ORDER BY return_id DESC LIMIT 1"),
    ):
        cur.execute(sql)
        row = cur.fetchone()
        picks[kind] = row[0] if row else ""
    conn.close()
    return picks


# ---------------------------------------------------------------- 1. guards
anon = opener(follow=False)
for path in ("/reports", "/reports/pr", "/reports/pr/print", "/reports/record"):
    status, _ = get(anon, path)
    check("anonymous %s redirects to login" % path, status == 302, status)

# --------------------------------------------------------------- 2. admin hub
op = login("admin")
status, hub = get(op, "/reports")
check("admin hub renders", status == 200, status)
check("hub is no longer a redirect (has cards)", 'class="report-card"' in hub)
check("hub groups present", "Transaction Registers" in hub and "Stock Reports" in hub)
for kind in REGISTERS:
    check("hub links to /reports/%s" % kind, 'href="/reports/%s"' % kind in hub)
check("hub links the comparative report", "/admin/reports/comparative" in hub)
check("hub carries the record lookup form",
      'action="/reports/record"' in hub and 'name="q"' in hub)
check("hub marks Reports nav active", 'nav-sec-others active' in hub)

# ------------------------------------------------- 3. registers + print sheets
# The period wording lives in ONE place (report_specs._span), so derive the
# expected label from the same resolver the app uses instead of hardcoding
# it — the 2026-11-29 compact form ("JAN 1 - DEC 31 | 2026") once broke a
# stale copy of the old long wording kept here.
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from core import report_specs  # noqa: E402

CURRENT_YEAR = __import__("datetime").date.today().year
THIS_YEAR_LABEL = report_specs.resolve_range(report_specs.DEFAULT_RANGE)["label"]

for kind in REGISTERS:
    status, page = get(op, "/reports/%s" % kind)
    check("register %s renders" % kind, status == 200, status)
    check("register %s shows its title" % kind, "<h1>%s</h1>" % TITLES[kind] in page)
    check("register %s has a period pill" % kind, 'class="period-pill"' in page)
    check("register %s carries KPI metric cards" % kind,
          'class="report-kpi-grid"' in page and 'class="metric-badge' in page
          and 'class="kpi-icon"' in page)
    check("register %s puts the KPIs above the toolbar" % kind,
          page.index('class="report-kpi-grid"') < page.index('class="control-card"'))
    check("register %s has a print button" % kind, "/reports/%s/print" % kind in page)
    check("register %s binds the filter panel" % kind,
          'class="filter-wrap"' in page and 'class="filter-panel"' in page)
    check("register %s carries Back-to-Reports after Refresh" % kind,
          'title="Back to Reports Menu"' in page
          and page.index('title="Refresh"') < page.index('title="Back to Reports Menu"'))
    check("register %s has the reachable horizontal scrollbar" % kind,
          'data-rpt-scroll-mirror' in page and 'data-rpt-scroll>' in page
          and "reports_table_scroll.js" in page)

    labels = (("Current stock on hand",) if kind == "inventory"
              else (THIS_YEAR_LABEL,))
    pstatus, sheet = get(op, "/reports/%s/print" % kind)
    check("print %s renders" % kind, pstatus == 200, pstatus)
    check("print %s carries the period label" % kind,
          all(label in sheet for label in labels), [l for l in labels if l not in sheet])
    check("print %s carries the generated-by line" % kind,
          "Generated by:" in sheet and "(Admin)" in sheet)
    check("print %s carries the record count" % kind, "Total records:" in sheet)
    check("print %s hides the screen bar on paper" % kind,
          ".screen-bar" in sheet and "@media print" in sheet)
    check("print %s repeats the table header" % kind,
          "display: table-header-group" in sheet.replace("display:table-header-group",
                                                         "display: table-header-group"))
    check("print %s is the system footer" % kind,
          "System-generated report" in sheet and "CPSC Inventory System" in sheet)

# ------------------------------------- 3b. the Reports nav resumes the screen
# The register loop above leaves stock-movement as the last screen visited.
status, page = get(op, "/reports")
check("/reports resumes the last register (nav click)", status == 200
      and "<h1>Stock Movement Ledger</h1>" in page, status)
check("a resumed register keeps its toolbar and table",
      'class="control-card"' in page and 'class="table-card rpt-table-card"' in page)
status, menu = get(op, "/reports?menu=1")
check("?menu=1 always renders the menu", status == 200 and 'class="report-groups"' in menu)
status, page = get(op, "/reports")
check("menu visit cleared the remembered report", status == 200
      and 'class="report-groups"' in page, status)

# ------------------------------------------------------------ 4. unknown kinds
for path in ("/reports/nope", "/reports/nope/print"):
    status, _ = get(op, path)
    check("%s is a 404" % path, status == 404, status)

# --------------------------------------------------- 5. comparative still works
for path in ("/admin/reports/comparative", "/reports/comparative",
             "/reports/comparative/print"):
    status, page = get(op, path)
    check("legacy %s still resolves" % path, status == 200, status)

# ------------------------------------------------- 5b. compare modal fragment
status, page = get(op, "/admin/reports/comparative")
check("comparative page hosts the compare modal",
      status == 200 and 'id="compare-modal"' in page
      and "/reports/comparative/compare" in page, status)
check("comparative page carries Back-to-Reports",
      'title="Back to Reports Menu"' in page and 'href="#i-back"' in page)
check("compare result is not rendered inline on a plain visit",
      "GRAND TOTAL" not in page)
pr_ids = re.findall(r'class="merge-check" value="(\d+)"', page)
if len(pr_ids) >= 2:
    pair = ",".join(pr_ids[:2])
    status, body = get(op, "/reports/comparative/compare?ids=" + pair)
    try:
        data = json.loads(body)
    except ValueError:
        data = {}
    check("compare fragment returns the merged table as JSON",
          status == 200 and data.get("ok") is True
          and "GRAND TOTAL" in (data.get("html") or ""), status)
    check("compare fragment reports the merged PR numbers",
          len(data.get("numbers") or []) >= 2)
    status, page = get(op, "/admin/reports/comparative?ids=" + pair)
    check("a bookmarked ?ids= URL still renders inline",
          status == 200 and "GRAND TOTAL" in page, status)
else:
    check("compare fragment (no dual-approved PRs to sample)", True)
one = pr_ids[0] if pr_ids else "1"
status, body = get(op, "/reports/comparative/compare?ids=" + one)
try:
    data = json.loads(body)
except ValueError:
    data = {}
check("compare fragment refuses fewer than two ids",
      status == 200 and data.get("ok") is False and "at least 2" in (data.get("error") or ""))
status, body = get(opener(follow=False), "/reports/comparative/compare?ids=1,2")
check("anonymous compare fragment is refused as JSON (401, no redirect to HTML)",
      status == 401 and "Session expired" in body, status)

# ------------------------------------------------------ 6. period validation
status, page = get(op, "/reports/pr?range=custom&date_from=2020-12-31&date_to=2020-01-01")
check("inverted custom range renders with a warning", status == 200 and "start date must be" in page)
status, page = get(op, "/reports/pr/print?range=custom&date_from=2020-12-31&date_to=2020-01-01")
check("invalid custom print redirects to the register", status == 200 and "<h1>" in page,
      status)

status, page = get(op, "/reports/pr?range=custom&date_from=1990-01-01&date_to=1990-01-02")
check("empty custom range uses the empty state", status == 200
      and "No purchase requests were created in this period." in page, status)
check("empty state offers All time", "range=all" in page)

# --------------------------------------------------------- 7. record lookup
picks = sample_numbers()
expect = {
    "pr": "Purchase Request",
    "iar": "Inspection and Acceptance Report",
    "withdraw": "Requisition and Issue Slip",
    "return": "Return Slip",
}
for kind, label in expect.items():
    number = picks[kind]
    if not number:
        check("record lookup %s (no rows to resolve)" % kind, True)
        continue
    status, page = get(op, "/reports/record?q=" + urllib.parse.quote(number))
    check("record lookup resolves %s" % number, status == 200 and label in page, status)
    check("%s dossier offers both actions" % kind,
          "Print Official Sheet" in page and "Open in module list" in page)
    check("%s dossier carries Back-to-Reports" % kind,
          'title="Back to Reports Menu"' in page and 'href="#i-back"' in page)
    check("%s dossier lists line items" % kind, "Line Items" in page)

status, page = get(op, "/reports/record?q=ZZZ-999")
check("unmatched lookup shows the no-match note", status == 200
      and "No record matches" in page, status)
status, page = get(op, "/reports/record")
check("empty lookup shows the hint", status == 200 and 'name="q"' in page)
status, page = get(op, "/reports")
check("/reports resumes the dossier", status == 200
      and "Record Dossier" in page and 'name="q"' in page, status)
get(op, "/reports?menu=1")  # clear so the staff section starts clean for admin

# ---------------------------------------------------------------- 8. staff
sop = login("Staff")
status, shub = get(sop, "/reports")
check("staff hub renders", status == 200, status)
check("staff hub uses the staff shell", "STAFF PORTAL" in shub and "staff_reports.css" in shub)
check("staff hub keeps the Reports nav active", 'nav-sec-others active' in shub)
status, spage = get(sop, "/reports/pr")
check("staff register renders", status == 200 and "staff_reports.css" in spage, status)
status, spage = get(sop, "/reports")
check("staff Reports nav resumes the last register", status == 200
      and "<h1>PR Register</h1>" in spage, status)
status, smenu = get(sop, "/reports?menu=1")
check("staff ?menu=1 renders the menu", status == 200
      and 'class="report-groups"' in smenu, status)
status, scomp = get(sop, "/reports/comparative")
check("staff comparative page hosts the compare modal",
      status == 200 and 'id="compare-modal"' in scomp
      and "/reports/comparative/compare" in scomp, status)
check("staff comparative page carries Back-to-Reports",
      'title="Back to Reports Menu"' in scomp and 'href="#i-back"' in scomp)
if len(pr_ids) >= 2:
    status, body = get(sop, "/reports/comparative/compare?ids=" + ",".join(pr_ids[:2]))
    try:
        sdata = json.loads(body)
    except ValueError:
        sdata = {}
    check("staff compare fragment renders",
          status == 200 and sdata.get("ok") is True, status)
status, ssheet = get(sop, "/reports/pr/print")
check("staff print renders", status == 200, status)
check("staff print names the staff user", "Generated by:" in ssheet and "(Staff)" in ssheet)
if picks["pr"]:
    status, srec = get(sop, "/reports/record?q=" + urllib.parse.quote(picks["pr"]))
    check("staff dossier renders", status == 200 and "Purchase Request" in srec, status)

# ------------------------------------------------------------------ summary
failed = [r for r in results if not r[1]]
print("\n%d checks, %d passed, %d failed." % (len(results), len(results) - len(failed), len(failed)))
for label, _, detail in failed:
    print("  FAILED:", label, detail)
sys.exit(1 if failed else 0)
