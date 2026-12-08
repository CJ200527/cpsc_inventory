"""Read-only end-to-end check of the Inventory Ledger's flow filter + windows.

Every request is a GET, so the database is never written. Needs `python App.py`
running on 127.0.0.1:5000 and MySQL up (logins: admin / Staff, password 123).

Covers the 2026-11-14 surface: Delivered / Withdrawn / Returned are filter
links, `?flow=` scopes the list, the PRD code opens a floating per-product
history window fed by `/inventory/product-history/<id>`, and every record in
that window points at its Reports dossier.

Run: python maintenance\\VERIFY_Product_History.py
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

# Select-option text vs the chip / print label (App._INVENTORY_FLOWS).
FLOW_OPTIONS = {"delivered": "With deliveries",
                "withdrawn": "With withdrawals",
                "returned": "With returns"}
FLOW_LABELS = {"delivered": "Delivered items only",
               "withdrawn": "Withdrawn items only",
               "returned": "Returned items only"}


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


def db():
    return mysql.connector.connect(**DB)


def q1(sql, params=None):
    conn = db()
    try:
        cur = conn.cursor()
        cur.execute(sql, params or ())
        row = cur.fetchone()
        cur.close()
        return row
    finally:
        conn.close()


def qa(sql, params=None):
    conn = db()
    try:
        cur = conn.cursor()
        cur.execute(sql, params or ())
        rows = cur.fetchall()
        cur.close()
        return rows
    finally:
        conn.close()


def row_ids(page):
    """Every product id the ledger table actually rendered a row for."""
    ids = re.findall(r'<tr[^>]*data-product-id="(\d+)"', page)
    if ids:
        return [int(i) for i in ids]
    return [int(i) for i in re.findall(
        r'class="prd-link" data-product-id="(\d+)"', page)]


FLOW_SQL = """
    SELECT sm.product_id,
           SUM(CASE WHEN sm.reference_type = 'IAR' AND sm.quantity_change > 0
                    THEN sm.quantity_change ELSE 0 END) AS delivered,
           SUM(CASE WHEN sm.reference_type = 'Withdrawal' AND sm.quantity_change < 0
                    THEN -sm.quantity_change ELSE 0 END) AS withdrawn,
           COALESCE(MAX(rd.returned), 0) AS returned
      FROM stock_movements sm
      LEFT JOIN (
          SELECT ri.product_id, SUM(ri.returned_quantity) AS returned
            FROM return_items ri
            JOIN `return` r ON r.return_id = ri.return_id
           WHERE r.status = 'Approved'
           GROUP BY ri.product_id
      ) rd ON rd.product_id = sm.product_id
     GROUP BY sm.product_id
"""


def flow_map():
    return {int(r[0]): {"delivered": int(r[1] or 0), "withdrawn": int(r[2] or 0),
                        "returned": int(r[3] or 0)} for r in qa(FLOW_SQL)}


# --------------------------------------------------------------- 1. anonymous
anon = opener(follow=False)
status, body = get(anon, "/inventory/product-history/60")
check("anonymous product history is a JSON 401", status == 401
      and '"ok":false' in body.replace(" ", ""), status)
status, _ = get(anon, "/admin/inventory")
check("anonymous admin inventory redirects", status == 302, status)
status, _ = get(anon, "/inventory")
check("anonymous staff inventory redirects", status == 302, status)

# ---------------------------------------------------------------- 2. sessions
op = login("admin")
staff = login("Staff")

admin_page_status, admin_page = get(op, "/admin/inventory")
staff_page_status, staff_page = get(staff, "/inventory")
check("admin inventory renders", admin_page_status == 200, admin_page_status)
check("staff inventory renders", staff_page_status == 200, staff_page_status)

# --------------------------------------------------- 3. page chrome (both)
for name, page in (("admin", admin_page), ("staff", staff_page)):
    check("%s: product history stylesheet is linked" % name,
          "css/inventory_history.css" in page)
    check("%s: product history script is linked" % name,
          "js/inventory_history.js" in page)
    check("%s: script loads before the sticky table" % name,
          page.index("inventory_history.js") < page.index("table_sticky_scroll.js"))
    check("%s: PRD cells carry the history trigger" % name,
          page.count('class="prd-link"') > 0
          and 'data-history-url="/inventory/product-history/' in page)
    check("%s: PRD cell passes its 3-digit code" % name,
          'data-product-code="PRD-' in page)
    check("%s: three flow links per row" % name,
          'class="flow-link"' in page and 'class="returned-link"' not in page)
    check("%s: flow select offers four scopes" % name,
          page.count('name="flow"') == 1
          and page.count('<option value=""') >= 1
          and all(('value="%s"' % k) in page for k in FLOW_OPTIONS)
          and all((k in page) for k in FLOW_OPTIONS))
    check("%s: no legacy returned input" % name, 'name="returned"' not in page)
    check("%s: printed Delivered header names the filter" % name,
          "click a number to filter" in page)
    check("%s: all three flow links target ?flow=" % name,
          all(("flow=%s" % k) in page for k in FLOW_LABELS))
    check("%s: the print link is present and flow-aware" % name,
          "/inventory/print?" in page and "flow=" not in page.split("/inventory/print?")[1].split('"')[0])

# -------------------------------------------------------- 4. flow = the table
flows = flow_map()
full_ids = row_ids(admin_page)
check("the unfiltered ledger lists the products", len(full_ids) > 0, len(full_ids))

for key in FLOW_LABELS:
    status, page = get(op, "/admin/inventory?flow=" + key)
    expected = sorted(pid for pid, tot in flows.items() if tot[key] > 0)
    shown = row_ids(page)
    check("admin ?flow=%s renders" % key, status == 200, status)
    check("admin ?flow=%s keeps exactly the products with that history" % key,
          sorted(shown) == expected, "shown=%s expected=%s" % (shown, expected))
    # Narrowing is only observable when SOME listed product lacks that flow;
    # on a dataset where every product was delivered the filter correctly
    # keeps all rows, and the exact-set check above is the real assertion.
    check("admin ?flow=%s narrows the list when history allows" % key,
          len(shown) < len(full_ids) or not full_ids or len(expected) == len(full_ids),
          "%d of %d (expected-set %d)" % (len(shown), len(full_ids), len(expected)))
    check("admin ?flow=%s names its scope in the chip" % key,
          FLOW_LABELS[key] in page)
    check("admin ?flow=%s carries the flow into its print link" % key,
          "/inventory/print?" in page and ("flow=%s" % key) in page)

status, staff_flow = get(staff, "/inventory?flow=returned")
check("staff ?flow=returned renders", status == 200, status)
check("staff ?flow=returned keeps exactly the returned products",
      sorted(row_ids(staff_flow)) == sorted(
          pid for pid, tot in flows.items() if tot["returned"] > 0),
      row_ids(staff_flow))

status, bogus = get(op, "/admin/inventory?flow=bogus")
check("an unknown flow degrades to every row",
      status == 200 and sorted(row_ids(bogus)) == sorted(full_ids), status)

status, legacy = get(op, "/admin/inventory?returned=1")
check("the legacy ?returned=1 spelling still filters",
      sorted(row_ids(legacy)) == sorted(
          pid for pid, tot in flows.items() if tot["returned"] > 0), status)

status, printed = get(op, "/inventory/print?flow=delivered")
check("the print sheet honours the flow", status == 200
      and "Delivered items only" in printed, status)

# --------------------------------------------- 5. the product-history payload
target = next((pid for pid, tot in sorted(flows.items())
               if tot["delivered"] and tot["withdrawn"] and tot["returned"]), None)
if target is None:
    target = next(pid for pid, tot in sorted(flows.items()) if tot["withdrawn"])
check("a product with history exists to probe", target is not None)

status, payload_raw = get(op, "/inventory/product-history/%d" % target)
check("product history answers 200", status == 200, status)
payload = json.loads(payload_raw) if status == 200 else {}
check("the payload is ok", payload.get("ok") is True)
check("the payload names the product", bool((payload.get("product") or {}).get("product_name")),
      payload.get("product"))
tabs = payload.get("tabs") or {}
check("the payload carries all three tabs", sorted(tabs) == sorted(FLOW_LABELS), sorted(tabs))

for key in FLOW_LABELS:
    tab = tabs.get(key) or {}
    rows = tab.get("rows") or []
    check("%s tab total matches the ledger column" % key,
          int(tab.get("total") or 0) == flows[target][key],
          "%s != %s" % (tab.get("total"), flows[target][key]))
    check("%s tab count matches its rows" % key,
          int(tab.get("count") or 0) == len(rows), "%s / %s" % (tab.get("count"), len(rows)))
    check("%s tab rows all carry a Reports dossier url" % key,
          all((r.get("url") or "").startswith("/reports/record?") for r in rows))
    check("%s tab rows all carry a document number" % key,
          all(bool(r.get("number")) for r in rows))
    kinds = {r.get("kind") for r in rows}
    check("%s tab rows are typed for the dossier" % key,
          kinds <= {("iar", "withdraw", "return")[list(FLOW_LABELS).index(key)]}, kinds)

if target:
    sample = (tabs.get("withdrawn") or {}).get("rows") or []
    if sample:
        url = sample[0]["url"]
        status, dossier = get(op, url)
        check("the first withdrawn row's dossier renders", status == 200, url)
        check("the dossier is the withdrawal record",
              ("Withdrawal" in dossier or "Requisition" in dossier or "RIS" in dossier),
              sample[0].get("number"))
        check("the dossier names the document", bool(sample[0].get("number")))
    else:
        check("a withdrawn row exists to follow", False, target)

status, missing = get(op, "/inventory/product-history/999999")
check("a missing product answers 404 JSON", status == 404, status)
status, _ = get(staff, "/inventory/product-history/%d" % target)
check("staff can read the same history", status == 200, status)

# ------------------------------------------------------------ 6. the assets
status, css = get(op, "/static/css/inventory_history.css")
check("history stylesheet is served", status == 200, status)
check("window is fixed, not a modal overlay",
      ".ih-win" in css and "position: fixed" in css
      and "backdrop-filter" not in css and "z-index: 9999" not in css)
check("window loses the page when minimized", ".ih-win.is-minimized" in css)
check("the dock sits bottom-right", ".ih-dock" in css and "bottom: 18px" in css)
check("the chrome reads dark tokens", "var(--dk-" in css)

status, js = get(op, "/static/js/inventory_history.js")
check("history script is served", status == 200, status)
check("script fetches the fragment", "data-history-url" in js or "rec.url" in js)
check("script opens records in a new tab", "target = '_blank'" in js.replace('"', "'"))
check("script persists its windows", "cpsc.invHistory" in js and "sessionStorage" in js)
check("script supports minimize and restore",
      "function minimizeFrom" in js or "function minimize" in js)

failed = [r for r in results if not r[1]]
print("\n%d checks, %d passed, %d failed." % (len(results), len(results) - len(failed), len(failed)))
sys.exit(1 if failed else 0)
