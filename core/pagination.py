"""core/pagination.py — screen pagination for list pages and report registers.

Queries deliberately stay filter-complete: KPI strips, register totals/tfoot
and the shared print sheets all sum the whole result set. This helper slices
only what the browser renders, which is what keeps list pages small.

`page` and `per_page` come from the query string, and every generated link
keeps all other query parameters, so filters and the active report period
survive paging. `per_page=0` means "All" — useful on the PR list, where merge
selection only sees the rows on screen.
"""

from urllib.parse import urlencode

from flask import request

PER_PAGE_OPTIONS = (25, 50, 100)
DEFAULT_PER_PAGE = 50
_ALL_PER_PAGE = 0


def _as_int(value, default):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def paginate(items):
    """Return (page_rows, pager) for the current request's page/per_page."""
    items = list(items or [])
    total = len(items)

    requested = _as_int(request.args.get("per_page"), DEFAULT_PER_PAGE)
    if requested not in PER_PAGE_OPTIONS and requested != _ALL_PER_PAGE:
        requested = DEFAULT_PER_PAGE

    if requested == _ALL_PER_PAGE:
        per_page = total or 1
        pages = 1
        page = 1
    else:
        per_page = requested
        pages = max(1, (total + per_page - 1) // per_page)
        page = min(max(1, _as_int(request.args.get("page"), 1)), pages)

    start = (page - 1) * per_page
    end = min(total, start + per_page)
    rows = items[start:end]

    base_args = {k: v for k, v in request.args.items() if k not in ("page", "per_page")}

    def link(target_page, target_per_page=None):
        query = dict(base_args)
        size = requested if target_per_page is None else target_per_page
        if size != DEFAULT_PER_PAGE:
            query["per_page"] = str(size)
        if target_page > 1 and pages > 1:
            query["page"] = str(target_page)
        qs = urlencode(query)
        return request.path + (f"?{qs}" if qs else "")

    window_start = max(1, page - 2)
    window_end = min(pages, window_start + 4)
    window_start = max(1, window_end - 4)

    pager = {
        "total": total,
        "page": page,
        "pages": pages,
        "per_page": requested,
        "start": start + 1 if total else 0,
        "end": end,
        "has_prev": page > 1,
        "has_next": page < pages,
        "prev_url": link(page - 1),
        "next_url": link(page + 1),
        "links": [
            {"n": n, "url": link(n), "current": n == page}
            for n in range(window_start, window_end + 1)
        ],
        "size_options": [
            {"label": "All" if size == _ALL_PER_PAGE else str(size),
             "url": link(1, size),
             "current": size == requested}
            for size in (*PER_PAGE_OPTIONS, _ALL_PER_PAGE)
        ],
    }
    return rows, pager
