"""crud_reports.py — reporting reads (read-only, no DDL).

WHAT THIS FILE DOES
    Supplies the data behind the Reports module: the PR-vs-IAR fulfilment
    numbers, the stock-movement ledger, the record lookup and the "related
    documents" list on a record dossier. Nothing here writes to the database.

WHO CALLS IT
    * App.py `_report_context()`      -> the six register reports
    * App.py `reports_record`         -> `resolve_record`, `get_related_records`
    * App.py comparative routes       -> `get_comparative_rows`,
                                         `get_merged_comparison`
    * pr_logic.js View modal, via API -> `get_pr_fulfillment`
    Note: the register reports also use reads from `crud_pr`, `crud_delivery`
    and friends — this file only holds the report-SPECIFIC maths.

FUNCTION MAP
    get_comparative_rows()   -> one row per fully-approved PR with requested /
                                delivered / outstanding / % (the comparative page)
    get_pr_fulfillment()     -> the same numbers per line, for ONE PR (View modal)
    get_merged_comparison()  -> several PRs flattened into one compare table
    get_stock_movement_rows()-> the stock ledger with its source document attached
    resolve_record()         -> typed document number -> list of matching records
    get_related_records()    -> PR<->IAR and Withdrawal<->Return links for the dossier

THE ONE MATHS RULE
    "Delivered" is ALWAYS `SUM(iar_items.received_quantity)` for that PR, across
    all IARs. `received_quantity` is what actually arrived; ordered/expected
    quantities are never counted. Outstanding = requested - delivered, floored
    at 0, so an over-delivery can never show a negative remainder.

CHANGE HERE
    * what makes a PR comparable   -> the `WHERE pr.status = 'Approved' AND ...`
                                      clause in `get_comparative_rows`, and the same
                                      check in `get_merged_comparison`
    * the ledger's friendly names  -> `_SOURCE_LABELS`
    * the number prefixes the lookup understands -> `_PREFIX_KIND`
    * the tables each report reads  -> `_DOC_SOURCES`

WATCH OUT
    * Shared workspace doctrine: no function here accepts a `user_id`. Both
      roles see identical team-wide numbers — do not add per-user filtering.
    * `resolve_record` must return EVERY candidate. Cross-day PR numbers can
      share a short form like `PR-049`, so the dossier shows a list instead of
      guessing one record.
    * Never sum `balance_after` from `stock_movements`. It is a running balance,
      not an amount; totals are In / Out / Net only.
    * `get_stock_movement_rows` writes the date filter as
      `created_at >= %s AND created_at < DATE_ADD(%s, INTERVAL 1 DAY)` on
      purpose: wrapping the column in `DATE()` would disable the index.
"""


from core.db import get_db_connection


def get_comparative_rows(search_query="", date_from="", date_to=""):
    """One row per DUAL-APPROVED PR: requested / delivered / outstanding / %.

    Only status='Approved' AND po_status='Approved' PRs compare — anything
    less never entered IAR creation, so it has no received side.
    date_from/date_to (YYYY-MM-DD) form an explicit range on
    pr.date_requested. Invalid input falls back safely (no crash, no rows
    lost — callers validate before invoking).
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        sql = """
        SELECT pr.pr_id, pr.pr_number, pr.date_requested, pr.status,
               pr.po_status, pr.fund_source,
               u.Firstname, u.Lastname, u.username,
               COALESCE(req.requested_qty, 0) AS requested_qty,
               COALESCE(del.delivered_qty, 0) AS delivered_qty
        FROM purchase_requests pr
        JOIN users u ON pr.user_id = u.id
        LEFT JOIN (
            SELECT pr_id, COALESCE(SUM(quantity), 0) AS requested_qty
            FROM pr_items
            GROUP BY pr_id
        ) req ON req.pr_id = pr.pr_id
        LEFT JOIN (
            SELECT pr_id, COALESCE(SUM(received_quantity), 0) AS delivered_qty
            FROM iar_items
            GROUP BY pr_id
        ) del ON del.pr_id = pr.pr_id
        # CHANGE HERE: which PRs appear on the comparative report. Both gates
        # must say Approved — a PR approved by the director but not yet by
        # procurement has no received side to compare against.
        WHERE pr.status = 'Approved'
          AND COALESCE(pr.po_status, 'Pending') = 'Approved'
        """
        params = []

        if search_query:
            pattern = f"%{search_query}%"
            sql += """ AND (
                pr.pr_number LIKE %s OR
                u.Firstname LIKE %s OR
                u.Lastname LIKE %s OR
                u.username LIKE %s
            )"""
            params.extend([pattern] * 4)

        if date_from and date_to:
            sql += " AND DATE(pr.date_requested) BETWEEN %s AND %s"
            params.extend([date_from, date_to])

        sql += " ORDER BY pr.pr_id DESC;"

        cursor.execute(sql, tuple(params))
        rows = cursor.fetchall() or []
        for r in rows:
            try:
                requested = int(r.get("requested_qty") or 0)
            except (TypeError, ValueError):
                requested = 0
            try:
                delivered = int(r.get("delivered_qty") or 0)
            except (TypeError, ValueError):
                delivered = 0
            outstanding = max(0, requested - delivered)
            pct = round((delivered / requested) * 100, 1) if requested > 0 else 0.0
            r["requested_qty"] = requested
            r["delivered_qty"] = delivered
            r["outstanding_qty"] = outstanding
            r["fulfillment_pct"] = pct
        return rows
    except Exception as err:
        print(f"[get_comparative_rows] DB error: {err}")
        return []
    finally:
        if cursor:
            try:
                cursor.close()
            except Exception:
                pass
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def get_pr_fulfillment(pr_id):
    """Per-line fulfillment for ONE PR: requested vs delivered vs remaining.

    One row per pr_items line (same product on different funds stays on
    separate lines — fund joins the match key, never product identity).
    Delivered = SUM(iar_items.received_quantity) for this PR grouped by
    (product_id, fund_source), all IARs, any status. No status gate: PRs
    with no deliveries yet simply report delivered 0 (callers show their
    "No deliveries yet" note). Read-only, no DDL. Returns
    {"lines": [...], "totals": {...}} (empty lines + zero totals on miss).
    """
    empty_totals = {"requested_qty": 0, "delivered_qty": 0,
                    "outstanding_qty": 0, "fulfillment_pct": 0.0}
    try:
        pid = int(pr_id)
    except (TypeError, ValueError):
        return {"lines": [], "totals": dict(empty_totals)}
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """SELECT pr_item_id, product_id, item_name, unit,
                      COALESCE(fund_source, '') AS fund_source,
                      COALESCE(quantity, 0) AS requested_qty
               FROM pr_items
               WHERE pr_id = %s
               ORDER BY pr_item_id ASC""",
            (pid,),
        )
        requested_rows = cursor.fetchall() or []
        cursor.execute(
            """SELECT product_id,
                      COALESCE(fund_source, '') AS fund_source,
                      COALESCE(SUM(received_quantity), 0) AS delivered_qty
               FROM iar_items
               WHERE pr_id = %s
               GROUP BY product_id, fund_source""",
            (pid,),
        )
        delivered = {}
        for r in cursor.fetchall() or []:
            try:
                key = (int(r["product_id"]),
                       (r.get("fund_source") or "").strip().lower())
                delivered[key] = int(r["delivered_qty"] or 0)
            except (TypeError, ValueError):
                continue
        lines = []
        total_req = total_del = 0
        for r in requested_rows:
            try:
                requested = int(r.get("requested_qty") or 0)
            except (TypeError, ValueError):
                requested = 0
            try:
                key = (int(r["product_id"]),
                       (r.get("fund_source") or "").strip().lower())
            except (TypeError, ValueError):
                key = (0, (r.get("fund_source") or "").strip().lower())
            del_qty = delivered.get(key, 0)
            out = max(0, requested - del_qty)
            pct = round((del_qty / requested) * 100, 1) if requested > 0 else 0.0
            lines.append({
                "pr_item_id": r.get("pr_item_id"),
                "product_id": r.get("product_id"),
                "item_name": r.get("item_name") or "—",
                "unit": r.get("unit") or "",
                "fund_source": (r.get("fund_source") or "").strip() or "—",
                "requested_qty": requested,
                "delivered_qty": del_qty,
                "outstanding_qty": out,
                "fulfillment_pct": pct,
            })
            total_req += requested
            total_del += del_qty
        totals = {
            "requested_qty": total_req,
            "delivered_qty": total_del,
            "outstanding_qty": max(0, total_req - total_del),
            "fulfillment_pct": round((total_del / total_req) * 100, 1) if total_req > 0 else 0.0,
        }
        return {"lines": lines, "totals": totals}
    except Exception as err:
        print(f"[get_pr_fulfillment] DB error: {err}")
        return {"lines": [], "totals": dict(empty_totals)}
    finally:
        if cursor:
            try:
                cursor.close()
            except Exception:
                pass
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def get_merged_comparison(pr_ids):
    """Virtual merged PR-vs-IAR compare (presentation only, no DDL).

    pr_ids: iterable of ints (deduped, order preserved). Returns
    (items, totals, numbers, skipped) where items group by product across
    all given PRs: requested qty overall + per-fund breakdown, delivered
    qty across those PRs' IARs, outstanding, fulfillment %. Missing PRs are
    reported in skipped (callers flash them).
    """
    try:
        clean, seen = [], set()
        for pid in pr_ids or []:
            try:
                pid = int(pid)
            except (TypeError, ValueError):
                continue
            if pid not in seen:
                seen.add(pid)
                clean.append(pid)
    except Exception:
        return [], {}, [], []
    if not clean:
        return [], {}, [], []

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        fmt = ",".join(["%s"] * len(clean))

        cursor.execute(
            f"SELECT pr_id, pr_number, fund_source, status, po_status "
            f"FROM purchase_requests "
            f"WHERE pr_id IN ({fmt})",
            tuple(clean),
        )
        headers = {int(r["pr_id"]): r for r in (cursor.fetchall() or [])}
        numbers, skipped = [], []
        for pid in clean:
            h = headers.get(pid)
            if not h:
                skipped.append(f"PR-{pid:03d} (not found)")
                continue
            if str(h.get("status") or "") != "Approved" or str(h.get("po_status") or "Pending") != "Approved":
                skipped.append(str(h.get("pr_number") or f"PR-{pid:03d}"))
                continue
            numbers.append(str(h.get("pr_number") or f"PR-{pid:03d}"))
        valid = [pid for pid in clean if pid in headers]
        if not valid:
            return [], {}, numbers, skipped
        vfmt = ",".join(["%s"] * len(valid))

        # Requested per product per fund (fund lives on the pr_items line).
        cursor.execute(
            f"""SELECT pi.product_id, pi.item_name, pi.unit, pi.details, pi.size,
                       pi.fund_source AS fund,
                       COALESCE(SUM(pi.quantity), 0) AS requested_qty
                FROM pr_items pi
                JOIN purchase_requests pr ON pr.pr_id = pi.pr_id
                WHERE pi.pr_id IN ({vfmt})
                GROUP BY pi.product_id, pi.item_name, pi.unit, pi.details,
                         pi.size, pi.fund_source
                ORDER BY pi.item_name ASC""",
            tuple(valid),
        )
        requested_rows = cursor.fetchall() or []

        # Delivered per product across those PRs' IARs (any status — only
        # actually received units count).
        cursor.execute(
            f"""SELECT product_id, COALESCE(SUM(received_quantity), 0) AS delivered_qty
                FROM iar_items
                WHERE pr_id IN ({vfmt})
                GROUP BY product_id""",
            tuple(valid),
        )
        delivered = {}
        for r in cursor.fetchall() or []:
            try:
                delivered[int(r["product_id"])] = int(r["delivered_qty"] or 0)
            except (TypeError, ValueError):
                continue

        grouped = {}
        for r in requested_rows:
            try:
                pid = int(r["product_id"])
            except (TypeError, ValueError):
                continue
            try:
                qty = int(r.get("requested_qty") or 0)
            except (TypeError, ValueError):
                qty = 0
            g = grouped.setdefault(pid, {
                "product_id": pid,
                "item_name": r.get("item_name") or "—",
                "unit": r.get("unit") or "",
                "details": r.get("details") or "",
                "size": r.get("size") or "",
                "requested_qty": 0,
                "funds": {},
            })
            g["requested_qty"] += qty
            fund = (r.get("fund") or "—").strip() or "—"
            g["funds"][fund] = g["funds"].get(fund, 0) + qty

        items = []
        total_req = total_del = 0
        for g in grouped.values():
            del_qty = delivered.get(g["product_id"], 0)
            out = max(0, g["requested_qty"] - del_qty)
            pct = round((del_qty / g["requested_qty"]) * 100, 1) if g["requested_qty"] > 0 else 0.0
            g["delivered_qty"] = del_qty
            g["outstanding_qty"] = out
            g["fulfillment_pct"] = pct
            g["fund_list"] = sorted(g["funds"].items())
            items.append(g)
            total_req += g["requested_qty"]
            total_del += del_qty
        items.sort(key=lambda g: str(g["item_name"]).lower())
        totals = {
            "requested_qty": total_req,
            "delivered_qty": total_del,
            "outstanding_qty": max(0, total_req - total_del),
            "fulfillment_pct": round((total_del / total_req) * 100, 1) if total_req > 0 else 0.0,
        }
        return items, totals, numbers, skipped
    except Exception as err:
        print(f"[get_merged_comparison] DB error: {err}")
        return [], {}, [], []
    finally:
        if cursor:
            try:
                cursor.close()
            except Exception:
                pass
        if conn:
            try:
                conn.close()
            except Exception:
                pass


# --- Reports module: stock movement ledger + record lookup -------------------
#
# `stock_movements` is the append-only ledger every module writes to:
#   IAR                   receipt, positive quantity_change
#   Withdrawal            issuance, negative
#   Return                legacy RIS-linked return restock, positive
#   Return-Unserviceable  legacy RIS-linked broken return, also positive
#                         (record-only with 0 before 2026-11-14)
#   Return-WriteOff       direct broken-equipment return, NEGATIVE — the
#                         damaged unit leaves the inventory for good
#                         (since 2026-12-08; Serviceable direct returns move
#                         no stock at all)
# It is the only place a running balance survives, so the ledger report reads
# it directly instead of replaying `items`.

# CHANGE HERE: the document-number prefixes the lookup box understands.
# "WD" and "RIS" both point at withdrawals, "RET" and "RS" both at returns,
# because the printed slips and the stored numbers use different words.
_PREFIX_KIND = {
    "PR": "pr",
    "IAR": "iar",
    "WD": "withdraw", "RIS": "withdraw",
    "RET": "return", "RS": "return",
}

# CHANGE HERE: which table + columns each report kind reads.
# kind -> (table, number column, id column, date column)
_DOC_SOURCES = {
    "pr": ("purchase_requests", "pr_number", "pr_id", "date_requested"),
    "iar": ("iar", "iar_number", "iar_id", "iar_date"),
    "withdraw": ("`withdraw`", "ris_number", "withdraw_id", "date_requested"),
    "return": ("`return`", "return_number", "return_id", "date_returned"),
}

# CHANGE HERE: the wording printed in the ledger's Source column.
_SOURCE_LABELS = {
    "IAR": "Receipt (IAR)",
    "Withdrawal": "Issuance (RIS)",
    "Return": "Return (restock)",
    "Return-Unserviceable": "Return — unserviceable",
    "Return-WriteOff": "Return — broken (write-off)",
}


def get_stock_movement_rows(search_query="", reference_type="All",
                            date_from="", date_to=""):
    """Ledger rows joined back to their source document (read-only).

    Every filter is parameterised; reference_type is validated by the caller
    against the four stored values. Rows gain qty_in / qty_out / net_qty and
    a human source label so the report needs no per-row logic in the template.
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        sql = """
            SELECT sm.movement_id, sm.reference_type, sm.reference_id,
                   sm.quantity_change, sm.balance_after, sm.created_at,
                   p.product_name, p.unit,
                   u.fullname,
                   i.iar_number, ipr.pr_number,
                   w.ris_number, w.department,
                   r.return_number, rw.ris_number AS return_ris
            FROM stock_movements sm
            JOIN products p ON p.product_id = sm.product_id
            LEFT JOIN users u ON u.id = sm.user_id
            LEFT JOIN iar i ON sm.reference_type = 'IAR' AND i.iar_id = sm.reference_id
            LEFT JOIN purchase_requests ipr ON ipr.pr_id = i.pr_id
            LEFT JOIN `withdraw` w ON sm.reference_type = 'Withdrawal'
                                  AND w.withdraw_id = sm.reference_id
            LEFT JOIN `return` r ON sm.reference_type IN ('Return', 'Return-Unserviceable', 'Return-WriteOff')
                                AND r.return_id = sm.reference_id
            LEFT JOIN `withdraw` rw ON rw.withdraw_id = r.withdraw_id
            WHERE 1=1
        """
        params = []
        if date_from and date_to:
            # Sargable form: DATE(created_at) would wrap the column and defeat
            # idx_sm_created, forcing a full scan of the ledger.
            sql += " AND sm.created_at >= %s AND sm.created_at < DATE_ADD(%s, INTERVAL 1 DAY)"
            params.extend([date_from, date_to])
        if reference_type and reference_type != "All":
            sql += " AND sm.reference_type = %s"
            params.append(reference_type)
        if search_query:
            pat = f"%{search_query}%"
            sql += """ AND (
                p.product_name LIKE %s OR p.category LIKE %s OR
                i.iar_number LIKE %s OR ipr.pr_number LIKE %s OR
                w.ris_number LIKE %s OR r.return_number LIKE %s
            )"""
            params.extend([pat] * 6)
        sql += " ORDER BY sm.movement_id DESC"
        cursor.execute(sql, tuple(params))
        rows = cursor.fetchall() or []

        for r in rows:
            ref = r.get("reference_type") or ""
            try:
                change = int(r.get("quantity_change") or 0)
            except (TypeError, ValueError):
                change = 0
            r["qty_in"] = change if change > 0 else 0
            r["qty_out"] = -change if change < 0 else 0
            r["net_qty"] = change
            r["source_label"] = _SOURCE_LABELS.get(ref, ref or "—")
            if ref == "IAR":
                r["doc_number"] = r.get("iar_number") or ""
                r["doc_ref"] = r.get("pr_number") or ""
            elif ref == "Withdrawal":
                r["doc_number"] = r.get("ris_number") or ""
                r["doc_ref"] = r.get("department") or ""
            else:
                r["doc_number"] = r.get("return_number") or ""
                r["doc_ref"] = r.get("return_ris") or ""
            r["fullname"] = r.get("fullname") or "System"
        return rows
    except Exception as err:
        print(f"[get_stock_movement_rows] DB error: {err}")
        return []
    finally:
        if cursor:
            try:
                cursor.close()
            except Exception:
                pass
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def resolve_record(raw):
    """Resolve a typed document number into candidate records.

    Order: an exact match on whichever table the prefix names (PR / IAR / WD /
    RET), then the trailing three-digit sequence (so a short `PR-049` or a bare
    `49` works). Cross-day twins legitimately share a short form, so this
    returns EVERY candidate and the caller presents a list — it never guesses.
    """
    q = "".join((raw or "").split()).upper()
    if not q:
        return []
    head = q.split("-")[0]
    kinds = [_PREFIX_KIND[head]] if head in _PREFIX_KIND else list(_DOC_SOURCES)
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        found = []
        for kind in kinds:
            table, number_col, id_col, date_col = _DOC_SOURCES[kind]
            cursor.execute(
                f"SELECT {id_col} AS rec_id, {number_col} AS number, "
                f"{date_col} AS rec_date, status FROM {table} "
                f"WHERE BINARY {number_col} = %s LIMIT 10",
                (q,),
            )
            for r in cursor.fetchall() or []:
                found.append({"kind": kind, "id": r["rec_id"], "number": r["number"],
                              "date": r.get("rec_date"), "status": r.get("status")})
        if found:
            return found

        tail = q.split("-")[-1]
        if not tail.isdigit():
            return []
        suffix = f"%-{int(tail):03d}"
        for kind in kinds:
            table, number_col, id_col, date_col = _DOC_SOURCES[kind]
            cursor.execute(
                f"SELECT {id_col} AS rec_id, {number_col} AS number, "
                f"{date_col} AS rec_date, status FROM {table} "
                f"WHERE {number_col} LIKE %s ORDER BY {id_col} DESC LIMIT 10",
                (suffix,),
            )
            for r in cursor.fetchall() or []:
                found.append({"kind": kind, "id": r["rec_id"], "number": r["number"],
                              "date": r.get("rec_date"), "status": r.get("status")})
        return found
    except Exception as err:
        print(f"[resolve_record] DB error: {err}")
        return []
    finally:
        if cursor:
            try:
                cursor.close()
            except Exception:
                pass
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def get_related_records(kind, record_id):
    """Documents linked to one record, for the dossier.

    PR → its IARs; IAR → its PR; Withdrawal → its Returns; Return → its
    Withdrawal. Returns a list of {kind, id, number, date, status, relation}.
    """
    queries = {
        "pr": ("SELECT iar_id, iar_number, iar_date, status FROM iar "
               "WHERE pr_id = %s ORDER BY iar_id DESC",
               "iar", "iar_id", "iar_number", "iar_date", "IAR created from this PR"),
        "iar": ("SELECT pr_id, pr_number, date_requested, status FROM purchase_requests "
                "WHERE pr_id = (SELECT pr_id FROM iar WHERE iar_id = %s)",
                "pr", "pr_id", "pr_number", "date_requested", "Purchase request"),
        "withdraw": ("SELECT return_id, return_number, date_returned, status FROM `return` "
                     "WHERE withdraw_id = %s ORDER BY return_id DESC",
                     "return", "return_id", "return_number", "date_returned",
                     "Return filed against this RIS"),
        "return": ("SELECT w.withdraw_id, w.ris_number, w.date_requested, w.status "
                   "FROM `withdraw` w JOIN `return` r ON r.withdraw_id = w.withdraw_id "
                   "WHERE r.return_id = %s",
                   "withdraw", "withdraw_id", "ris_number", "date_requested",
                   "Original withdrawal"),
    }
    plan = queries.get(kind)
    if not plan:
        return []
    sql, link_kind, id_col, number_col, date_col, relation = plan
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(sql, (record_id,))
        rows = cursor.fetchall() or []
        return [{"kind": link_kind, "id": r[id_col], "number": r.get(number_col),
                 "date": r.get(date_col), "status": r.get("status"),
                 "relation": relation} for r in rows]
    except Exception as err:
        print(f"[get_related_records] DB error: {err}")
        return []
    finally:
        if cursor:
            try:
                cursor.close()
            except Exception:
                pass
        if conn:
            try:
                conn.close()
            except Exception:
                pass
