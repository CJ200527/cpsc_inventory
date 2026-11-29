"""Read-only end-to-end check of the Inventory Ledger stock-movement modal.

Every request is a GET, so the database is never written. Needs `python App.py`
running on 127.0.0.1:5000 and MySQL up (logins: admin / Staff, password 123).

Covers the 2026-11-02 surface: the ledger's own history modal, the Reports hub
sprite fix, and the clip-pan scroll contract shared by every report table.

Run: python maintenance\\VERIFY_Inventory_Movements.py
"""
import http.cookiejar
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

import mysql.connector

BASE = "http://127.0.0.1:5000"
DB = dict(host="127.0.0.1", user="root", database="production_inventory_db")
results = []


def check(label, ok, detail=""):
    results.append((label, bool(ok), detail))
    print(("PASS  " if ok else "FAIL  ") + label
          + (("  -> " + str(detail)) if detail and not ok else ""))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def opener(follow=True):
    handlers = [urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())]
    if not follow:
        handlers.append(NoRedirect())
    return urllib.request.build_opener(*handlers)


def login(username, follow=True):
    op = opener(follow)
    try:
        op.open(BASE + "/login", data=urllib.parse.urlencode(
            {"username": username, "password": "123"}).encode(), timeout=25).read()
    except urllib.error.HTTPError as err:
        if err.code != 302:
            raise
    return op


def get(op, path):
    try:
        r = op.open(BASE + path, timeout=30)
        return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode("utf-8", "replace")


def db_movement_count():
    conn = mysql.connector.connect(**DB)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM stock_movements")
    total = cur.fetchone()[0]
    conn.close()
    return total


def page_checks(page, role):
    """Shared assertions for both inventory dashboards."""
    check("%s inventory renders" % role, page is not None)
    check("%s toolbar carries the history button" % role,
          'class="btn-action btn-history"' in page
          and "data-stock-movements-open" in page)
    check("%s history button sits in the toolbar" % role,
          page.index("data-stock-movements-open") > page.index('class="filter-controls"'))
    check("%s history button uses the ledger glyph" % role, 'href="#i-ledger"' in page)
    check("%s loads the modal stylesheet" % role, "stock_movements_modal.css" in page)
    check("%s loads the modal script" % role, "stock_movements_modal.js" in page)
    check("%s modal is body level" % role,
          page.index('id="stock-movements-modal"') > page.index('class="main-wrapper"'))
    check("%s modal points at its own fragment" % role,
          'data-fragment-url="/inventory/stock-movements"' in page)
    check("%s modal has count, body and close" % role,
          'id="sm-modal-count"' in page and 'id="stock-movements-body"' in page
          and "data-sm-close" in page)
    check("%s ledger does not link to the reports register" % role,
          "/reports/stock-movement" not in page)
    check("%s print button still present" % role, 'class="btn-action btn-print"' in page)


# ------------------------------------------------------------- 1. route guards
anon = opener(follow=False)
for path in ("/admin/inventory", "/inventory"):
    status, _ = get(anon, path)
    check("anonymous %s redirects to login" % path, status == 302, status)

status, body = get(anon, "/inventory/stock-movements")
try:
    payload = json.loads(body)
except ValueError:
    payload = {}
check("anonymous fragment answers a JSON 401", status == 401, status)
check("401 payload says ok=false with a reason",
      payload.get("ok") is False and bool(payload.get("error")), payload)

# ------------------------------------------------------- 2. the dashboards
op = login("admin")
status, admin_page = get(op, "/admin/inventory")
check("admin inventory is a 200", status == 200, status)
if status == 200:
    page_checks(admin_page, "admin")

staff = login("Staff")
status, staff_page = get(staff, "/inventory")
check("staff inventory is a 200", status == 200, status)
if status == 200:
    page_checks(staff_page, "staff")

status, _ = get(login("Staff", follow=False), "/admin/inventory")
check("staff still cannot open the admin ledger", status == 302, status)

# ------------------------------------------------------- 3. the fragment body
expected = db_movement_count()
status, body = get(op, "/inventory/stock-movements")
payload = json.loads(body) if status == 200 else {}
check("admin fragment renders", status == 200 and payload.get("ok") is True, status)
check("fragment count matches the ledger table",
      payload.get("count") == expected, [payload.get("count"), expected])
html = payload.get("html", "")
check("fragment carries the ledger table",
      'class="sm-table"' in html if expected else 'class="sm-empty"' in html)
if expected:
    check("fragment rows carry source chips and signed quantities",
          'class="sm-source' in html and ("sm-in" in html or "sm-out" in html))
else:
    check("fragment shows the empty state", 'class="sm-empty"' in html)
check("fragment columns start with Date & Time",
      "Date &amp; Time" in html if expected
      else "Approve a delivery to ingest stock" in html)
check("fragment totals footer names the movement count",
      ("TOTAL — %d movement" % expected) in html if expected else "No stock movements yet" in html)
check("fragment has no report chrome (separation)",
      "period-pill" not in html and "Stock Movement Ledger" not in html
      and "GRAND TOTAL" not in html)

status, staff_body = get(staff, "/inventory/stock-movements")
staff_payload = json.loads(staff_body) if status == 200 else {}
check("staff fragment renders the same ledger", status == 200
      and staff_payload.get("ok") is True
      and staff_payload.get("count") == payload.get("count"), status)

# ------------------------------------------------- 4. the report still exists
status, register = get(op, "/reports/stock-movement")
check("reports stock-movement register still renders",
      status == 200 and "<h1>Stock Movement Ledger</h1>" in register, status)
check("the two surfaces have different titles",
      '<h3 id="sm-modal-title">Stock Movement History</h3>' in admin_page
      and "<h1>Stock Movement Ledger</h1>" in register)

# --------------------------------------------------- 5. hub sprite + scroll css
status, hub = get(op, "/reports?menu=1")
check("admin hub loads the KPI sprite", "kpi-icons.js" in hub)
check("admin hub is the hub, not a resumed register", 'class="report-groups"' in hub, status)
for icon in ("k-pr", "k-iar", "k-withdraw", "k-return", "k-movement"):
    check("hub card icon %s has a sprite" % icon, ('href="#%s"' % icon) in hub)
status, staff_hub = get(staff, "/reports?menu=1")
check("staff hub loads the KPI sprite", "kpi-icons.js" in staff_hub)

status, css = get(op, "/static/css/reports_extra.css")
check("reports_extra.css is served", status == 200, status)
check("wrapper clips horizontally", "overflow-x: clip" in css)
check("report header is sticky", ".rpt-table-card thead th" in css
      and "position: sticky" in css)
check("sticky rule has a legacy fallback", "@supports not (overflow: clip)" in css)

status, js = get(op, "/static/js/reports_table_scroll.js")
check("scroll script is served", status == 200, status)
check("scroll script pans with a transform", "translateX(-" in js)
check("scroll script keeps the scrollLeft fallback", "wrap.scrollLeft" in js)

status, comparative = get(op, "/admin/reports/comparative")
check("comparative ledger carries the mirror", "data-rpt-scroll-mirror" in comparative)
check("comparative loads the shared scroll stylesheet", "reports_extra.css" in comparative)

status, dossier_q = get(op, "/reports/record?q=1")
check("dossier page still renders", status == 200, status)

# ------------------------------------------------------------------ summary
failed = [r for r in results if not r[1]]
print("\n%d checks, %d passed, %d failed." % (len(results), len(results) - len(failed), len(failed)))
sys.exit(1 if failed else 0)
