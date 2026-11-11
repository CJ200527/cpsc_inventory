"""core/pagination.py — screen pagination for list pages and report registers.

WHAT THIS FILE DOES
-------------------
Every list route loads the FULL filtered result set, then calls paginate() to
slice only the page the browser will show. That order is deliberate: KPI cards,
register totals, the bell badges and the print sheets all need the whole set,
so pushing LIMIT into SQL would make the dashboard numbers and the paper
disagree.

`page` and `per_page` come from the query string, and every generated link
keeps all other query parameters, so filters and the active report period
survive paging. `per_page=0` means "All" — useful on the PR list, where merge
selection only sees the rows on screen.
"""

from urllib.parse import urlencode

from flask import request

# CHANGE HERE: the sizes offered in the "Rows per page" dropdown. Adding a
# number here immediately offers it everywhere (PR, IAR, withdraw, return,
# inventory, products, users and all six report registers). Keep the tuple
# sorted small-to-large; order is user-visible.
PER_PAGE_OPTIONS = (25, 50, 100)
# CHANGE HERE: the size a page opens with when the URL has no ?per_page=.
# Must be one of PER_PAGE_OPTIONS, otherwise paginate() silently resets to it.
DEFAULT_PER_PAGE = 50
# Sentinel for "show everything" (the dropdown's All option). Do not change
# to a real number — paginate() treats this value specially.
_ALL_PER_PAGE = 0


def _as_int(value, default):
    """Convert a query-string value to int; any junk falls back to `default`."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def paginate(items):
    """Return (page_rows, pager) for the current request's page/per_page.

    page_rows : only the rows for this page (a plain Python list slice).
    pager     : a dict the template renders — totals, prev/next URLs, the
                numbered window and the size dropdown.
    """
    items = list(items or [])          # never mutate the caller's list/query result
    total = len(items)

    # Read ?per_page=; unknown values (e.g. 37) fall back to the default so a
    # hand-edited URL cannot ask for an arbitrary page size.
    requested = _as_int(request.args.get("per_page"), DEFAULT_PER_PAGE)
    if requested not in PER_PAGE_OPTIONS and requested != _ALL_PER_PAGE:
        requested = DEFAULT_PER_PAGE

    if requested == _ALL_PER_PAGE:
        per_page = total or 1          # avoid a zero/zero division on an empty set
        pages = 1
        page = 1
    else:
        per_page = requested
        # Ceiling division: 51 rows at 50/page = 2 pages.
        pages = max(1, (total + per_page - 1) // per_page)
        # Clamp ?page= into range, so ?page=999 lands on the last page instead
        # of rendering an empty table.
        page = min(max(1, _as_int(request.args.get("page"), 1)), pages)

    start = (page - 1) * per_page
    end = min(total, start + per_page)
    rows = items[start:end]            # the ONLY data the table receives

    # Keep every filter/period argument, but drop the two pager-owned keys so
    # link() can decide them from scratch (otherwise they would duplicate).
    base_args = {k: v for k, v in request.args.items() if k not in ("page", "per_page")}

    def link(target_page, target_per_page=None):
        """Build a URL that keeps the current filters and changes only paging."""
        query = dict(base_args)
        size = requested if target_per_page is None else target_per_page
        if size != DEFAULT_PER_PAGE:
            query["per_page"] = str(size)   # omit the default for a clean URL
        if target_page > 1 and pages > 1:
            query["page"] = str(target_page)
        qs = urlencode(query)
        return request.path + (f"?{qs}" if qs else "")

    # Show at most five page numbers, centred on the current page, and never
    # start below 1 or end past the last page.
    window_start = max(1, page - 2)
    window_end = min(pages, window_start + 4)
    window_start = max(1, window_end - 4)

    pager = {
        "total": total,
        "page": page,
        "pages": pages,
        "per_page": requested,
        "start": start + 1 if total else 0,   # 1-based label: "Showing 1–50"
        "end": end,
        "has_prev": page > 1,
        "has_next": page < pages,
        "prev_url": link(page - 1),
        "next_url": link(page + 1),
        "links": [
            {"n": n, "url": link(n), "current": n == page}
            for n in range(window_start, window_end + 1)
        ],
        # The dropdown. "All" maps to the sentinel and links back to page 1.
        "size_options": [
            {"label": "All" if size == _ALL_PER_PAGE else str(size),
             "url": link(1, size),
             "current": size == requested}
            for size in (*PER_PAGE_OPTIONS, _ALL_PER_PAGE)
        ],
    }
    return rows, pager
