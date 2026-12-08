"""Stock-health dashboard regression tests (stdlib unittest, no database).

Run from the project root:

    python -m unittest discover -s dev/tests -v

The 2026-11-14 redesign turned both dashboards stock-first. On 2026-12-08 the
owner removed the Category Breakdown card and the Asset Value KPI, so the
settled shape is: four inventory KPIs, a Low Stock Watchlist, a Stock Status
ring (counts printed in its legend), a Stock In vs Out chart driven by
always-visible Start/End date boxes, a Top 10 Items Used ranking and activity.
These tests pin that shape AND the absence of the retired surfaces - a
re-introduced `dashCategoryChart` canvas would silently come back with no
drawer.
"""

import inspect
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import App  # noqa: E402  (import after sys.path is prepared)


ROOT = Path(__file__).resolve().parents[2]
ADMIN_DASH = ROOT / "Templates" / "Admin Dashboards" / "admin_dashboard.html"
STAFF_DASH = ROOT / "Templates" / "Staff Dashboards" / "staff_dashboard.html"
CHARTS_JS = ROOT / "static" / "js" / "dashboard_charts.js"
ADMIN_CSS = ROOT / "static" / "css" / "admin_dashboard.css"
STAFF_CSS = ROOT / "static" / "css" / "staff_dashboard.css"


def read_bytes(path):
    return path.read_bytes()


def read(path):
    return path.read_text(encoding="utf-8")


class _FakeCursor:
    """Minimal cursor: records each execute and replays queued rows."""

    def __init__(self, rows=None):
        self.rows = rows or []
        self.queries = []

    def execute(self, sql, params=None):
        self.queries.append((sql, params))

    def fetchall(self):
        return list(self.rows)


class StockKpiCardTests(unittest.TestCase):
    def setUp(self):
        self.cards = App._stock_kpi_cards({
            "total_unique": 12,
            "in_stock_count": 7,
            "low_stock_count": 3,
            "out_of_stock_count": 2,
            "total_asset_value": 1234.5,
        })

    def test_three_cards_in_display_order(self):
        # Owner layout 2026-12-08: the Inventory trio sits beside the PR trio,
        # so the strip is exactly In Stock / Low Stock / Out of Stock.
        self.assertEqual([c["key"] for c in self.cards],
                         ["in_stock", "low", "out"])

    def test_values_are_preformatted(self):
        self.assertEqual([c["value"] for c in self.cards], ["7", "3", "2"])

    def test_every_card_carries_its_inventory_filter_bucket(self):
        # In Stock counts stock > reorder, the SAME line the ledger filter and
        # the Stock Status ring draw - the three buckets partition the tracked
        # items, so no card can disagree with the rows it opens.
        by_key = {c["key"]: c for c in self.cards}
        self.assertEqual(by_key["in_stock"]["stock_status"], "In Stock")
        self.assertEqual(by_key["low"]["stock_status"], "Low Stock")
        self.assertEqual(by_key["out"]["stock_status"], "Out of Stock")

    def test_every_card_has_a_sprite_and_a_tone(self):
        tones = {c["tone"] for c in self.cards}
        self.assertEqual(tones, {"green", "amber", "red"})
        for card in self.cards:
            self.assertTrue(card["icon"])
            self.assertTrue(card["label"])
            self.assertTrue(card["sub"])

    def test_a_broken_summary_degrades_to_zeroes(self):
        cards = App._stock_kpi_cards({"total_unique": "n/a",
                                      "in_stock_count": "n/a"})
        self.assertEqual([c["value"] for c in cards], ["0", "0", "0"])

    def test_an_empty_summary_still_renders_three_cards(self):
        self.assertEqual(len(App._stock_kpi_cards({})), 3)

    def test_asset_value_and_tracked_cards_are_gone(self):
        # Removed 2026-12-08 at the owner's request. A fourth card coming back
        # would break the 3-track trio grid the stylesheets now declare.
        keys = {c["key"] for c in self.cards}
        self.assertNotIn("asset", keys)
        self.assertNotIn("tracked", keys)
        self.assertFalse(hasattr(App, "_product_category_breakdown"))


class StockWatchlistTests(unittest.TestCase):
    def setUp(self):
        self.items = [
            {"product_id": 1, "product_name": "Bond Paper",
             "category": "Consumables", "unit": "Ream",
             "current_stock": 0, "reorder_level": 5},
            {"product_id": 2, "product_name": "Toner",
             "category": "Consumables", "unit": "Cartridge",
             "current_stock": 0, "reorder_level": 2},
            {"product_id": 3, "product_name": "Hammer",
             "category": "Tools", "unit": "pc",
             "current_stock": 4, "reorder_level": 10},
            {"product_id": 4, "product_name": "Drill",
             "category": "Tools", "unit": "pc",
             "current_stock": 10, "reorder_level": 10},
            {"product_id": 5, "product_name": "Projector",
             "category": "Equipment", "unit": "unit",
             "current_stock": 20, "reorder_level": 5},
        ]

    def test_out_of_stock_first_then_biggest_shortfall(self):
        rows, total = App._stock_watchlist(self.items)
        self.assertEqual(total, 4)
        self.assertEqual([r["item_name"] for r in rows],
                         ["Bond Paper", "Toner", "Hammer", "Drill"])

    def test_rows_carry_code_shortfall_and_status(self):
        rows, _ = App._stock_watchlist(self.items)
        bond = rows[0]
        self.assertEqual(bond["product_code"], "PRD-0001")
        self.assertEqual(bond["shortfall"], 5)
        self.assertEqual(bond["status"], "Out of Stock")
        self.assertEqual(rows[2]["shortfall"], 6)
        self.assertEqual(rows[2]["status"], "Low Stock")

    def test_limit_caps_rows_but_not_the_total(self):
        rows, total = App._stock_watchlist(self.items, limit=2)
        self.assertEqual(len(rows), 2)
        self.assertEqual(total, 4)

    def test_unconvertible_quantities_are_skipped_not_crashed(self):
        rows, total = App._stock_watchlist([
            {"product_id": 9, "product_name": "Mystery",
             "current_stock": "n/a", "reorder_level": 3},
        ])
        self.assertEqual((rows, total), ([], 0))

    def test_blank_category_degrades_to_general(self):
        rows, _ = App._stock_watchlist([
            {"product_id": 6, "product_name": "Tape", "category": "",
             "current_stock": 1, "reorder_level": 2},
        ])
        self.assertEqual(rows[0]["category"], "General")


class StockFlowSeriesTests(unittest.TestCase):
    def test_month_labels_align_with_the_buckets(self):
        cur = _FakeCursor([
            {"yr": 2026, "mo": 1, "dy": 5, "qin": 10, "qout": 3},
            {"yr": 2026, "mo": 3, "dy": 1, "qin": 4, "qout": 0},
        ])
        labels, ins, outs = App._stock_flow_series(
            cur, date(2026, 1, 1), date(2026, 3, 31), "month")
        self.assertEqual(labels, ["Jan", "Feb", "Mar"])
        self.assertEqual(ins, [10, 0, 4])
        self.assertEqual(outs, [3, 0, 0])

    def test_multi_year_months_carry_the_year(self):
        cur = _FakeCursor([])
        labels, _, _ = App._stock_flow_series(
            cur, date(2025, 12, 1), date(2026, 2, 28), "month")
        self.assertEqual(labels, ["Dec 2025", "Jan 2026", "Feb 2026"])

    def test_day_granularity_labels_each_day(self):
        cur = _FakeCursor([
            {"yr": 2026, "mo": 1, "dy": 2, "qin": 6, "qout": 1},
        ])
        labels, ins, outs = App._stock_flow_series(
            cur, date(2026, 1, 1), date(2026, 1, 3), "day")
        self.assertEqual(labels, ["Jan 1", "Jan 2", "Jan 3"])
        self.assertEqual(ins, [0, 6, 0])
        self.assertEqual(outs, [0, 1, 0])

    def test_year_granularity_collapses_to_one_bucket(self):
        cur = _FakeCursor([
            {"yr": 2026, "mo": 2, "dy": 1, "qin": 4, "qout": 1},
            {"yr": 2026, "mo": 9, "dy": 1, "qin": 5, "qout": 2},
        ])
        labels, ins, outs = App._stock_flow_series(
            cur, date(2026, 1, 1), date(2026, 12, 31), "year")
        self.assertEqual(labels, ["2026"])
        self.assertEqual(ins, [9])
        self.assertEqual(outs, [3])

    def test_rows_outside_the_window_are_ignored(self):
        cur = _FakeCursor([
            {"yr": 2026, "mo": 1, "dy": 1, "qin": 10, "qout": 0},
            {"yr": 2026, "mo": 6, "dy": 1, "qin": 99, "qout": 99},
        ])
        _, ins, outs = App._stock_flow_series(
            cur, date(2026, 1, 1), date(2026, 1, 31), "month")
        self.assertEqual(ins, [10])
        self.assertEqual(outs, [0])

    def test_garbage_rows_are_skipped(self):
        cur = _FakeCursor([
            {"yr": "x", "mo": 1, "dy": 1, "qin": 5, "qout": 5},
            {"yr": 2026, "mo": 1, "dy": 1, "qin": 2, "qout": 1},
        ])
        _, ins, outs = App._stock_flow_series(
            cur, date(2026, 1, 1), date(2026, 1, 31), "month")
        self.assertEqual(ins, [2])
        self.assertEqual(outs, [1])

    def test_query_reads_both_directions_from_the_signed_ledger(self):
        cur = _FakeCursor([])
        App._stock_flow_series(
            cur, date(2026, 1, 1), date(2026, 1, 31), "month")
        sql, params = cur.queries[0]
        self.assertIn("quantity_change > 0", sql)
        self.assertIn("-quantity_change", sql)
        self.assertIn("FROM stock_movements", sql)
        self.assertEqual(params, ("2026-01-01 00:00:00",
                                  "2026-01-31 23:59:59"))


class DashboardTemplateTests(unittest.TestCase):
    def test_templates_stay_crlf(self):
        for path in (ADMIN_DASH, STAFF_DASH):
            with self.subTest(template=path.name):
                blob = read_bytes(path)
                self.assertEqual(blob.count(b"\n"), blob.count(b"\r\n"))

    def test_admin_serves_the_stock_charts(self):
        doc = read(ADMIN_DASH)
        for canvas in ("dashStockStatusChart", "dashFlowChart"):
            self.assertIn(f'id="{canvas}"', doc)
        for old in ("PrChart", "UsersChart", "WithdrawChart",
                    "dashCategoryChart"):
            self.assertNotIn(old, doc)

    def test_staff_serves_the_stock_charts(self):
        doc = read(STAFF_DASH)
        for canvas in ("staffStockStatusChart", "staffFlowChart"):
            self.assertIn(f'id="{canvas}"', doc)
        for old in ("PrChart", "UsersChart", "WithdrawChart",
                    "staffCategoryChart"):
            self.assertNotIn(old, doc)

    def test_bridge_is_embedded_before_the_chart_script(self):
        for path in (ADMIN_DASH, STAFF_DASH):
            with self.subTest(template=path.name):
                doc = read(path)
                self.assertLess(doc.index('id="dash-chart-data"'),
                                doc.index("dashboard_charts.js') }}?v=10"))
                self.assertIn("chart.umd.min.js') }}?v=1", doc)

    def test_the_bridge_carries_no_category_key(self):
        for path in (ADMIN_DASH, STAFF_DASH):
            with self.subTest(template=path.name):
                doc = read(path)
                self.assertNotIn("'category'", doc)
                self.assertNotIn('"category"', doc)

    def test_panels_render_before_the_script_that_binds_them(self):
        # filter-panel.js looks a panel up by the trigger's aria-controls, so
        # the panel must already be in the DOM when the chart module boots.
        admin = read(ADMIN_DASH)
        self.assertLess(admin.index("{{ activity_filter_panel("),
                        admin.index("dashboard_charts.js') }}?v=10"))
        for path in (ADMIN_DASH, STAFF_DASH):
            with self.subTest(template=path.name):
                doc = read(path)
                self.assertLess(doc.index('class="flow-range"'),
                                doc.index("dashboard_charts.js') }}?v=10"))

    def test_exactly_one_scrollable_flow_chart(self):
        for path in (ADMIN_DASH, STAFF_DASH):
            with self.subTest(template=path.name):
                self.assertEqual(read(path).count("data-chart-scroll"), 1)

    def test_rail_and_legend_point_at_the_flow_canvas(self):
        for path, canvas in ((ADMIN_DASH, "dashFlowChart"),
                             (STAFF_DASH, "staffFlowChart")):
            with self.subTest(template=path.name):
                doc = read(path)
                self.assertIn(f'data-yaxis-for="{canvas}"', doc)
                self.assertIn(f'data-legend-for="{canvas}"', doc)

    def test_kpi_strip_renders_from_the_shared_card_list(self):
        # Owner layout 2026-12-08: three rows of two labelled trios, built by
        # _dashboard_kpi_sections() and rendered by ONE nested loop. The
        # retired flat six-section list and the bare stock_kpis strip are gone.
        for path in (ADMIN_DASH, STAFF_DASH):
            with self.subTest(template=path.name):
                doc = read(path)
                self.assertEqual(doc.count("{% for row in kpi_rows %}"), 1)
                self.assertEqual(doc.count("{% for sec in row %}"), 1)
                self.assertEqual(doc.count("{% for c in sec.cards %}"), 1)
                self.assertEqual(doc.count("{% for sec in kpi_sections %}"), 0)
                self.assertEqual(doc.count("{% for c in stock_kpis %}"), 0)
                self.assertIn('class="kpi-row"', doc)
                self.assertIn('class="kpi-group"', doc)
                self.assertIn("badge-{{ c.tone }}", doc)
                self.assertIn("{{ sec.title }}", doc)

    def test_every_stock_panel_has_an_empty_state(self):
        for path in (ADMIN_DASH, STAFF_DASH):
            with self.subTest(template=path.name):
                doc = read(path)
                self.assertIn("{% if flow_labels %}", doc)
                self.assertIn("{% if watchlist %}", doc)
                self.assertIn("{% if top_items %}", doc)
                self.assertIn("No stock movements for this period yet.", doc)
                self.assertIn("Every tracked item is above its reorder level.",
                              doc)

    def test_retired_chart_surfaces_are_gone(self):
        for path in (ADMIN_DASH, STAFF_DASH):
            with self.subTest(template=path.name):
                doc = read(path)
                self.assertNotIn("PR by Stage", doc)
                self.assertNotIn("Active Users", doc)
                self.assertNotIn("pr_scope", doc)
                self.assertNotIn("wd_scope", doc)

    def test_category_breakdown_card_is_gone(self):
        for path in (ADMIN_DASH, STAFF_DASH):
            with self.subTest(template=path.name):
                doc = read(path)
                self.assertNotIn("Category Breakdown", doc)
                self.assertNotIn("category_rows", doc)
                self.assertNotIn("category_total", doc)
                self.assertNotIn("analytics-50-50", doc)

    def test_analytics_sections_stay_transparent(self):
        # Three wrappers in the SOURCE - the three analytics rows below the
        # KPI grid (watchlist/ring, flow/top10, activity). The KPI rows
        # themselves are plain flex children of .dashboard-container (owner
        # layout 2026-12-08): a wrapper there would paint one white slab
        # behind six cards.
        self.assertEqual(read(ADMIN_DASH).count("transparent-section"), 3)
        self.assertEqual(read(STAFF_DASH).count("transparent-section"), 3)
        for path in (ADMIN_DASH, STAFF_DASH):
            with self.subTest(template=path.name):
                doc = read(path)
                start = doc.index("{% for row in kpi_rows %}")
                grid = doc[start:doc.index("<section", start)]
                self.assertNotIn("transparent-section", grid)

    def test_staff_rows_share_the_admin_card_markup(self):
        # The two dashboards render the same analytics shapes, so the wrappers,
        # panel classes and table classes must stay identical. The Staff sheet
        # once kept its own .table-scroll/.table-wrap copies, which left a light
        # 1px border around both tables in dark mode while Admin's .scroll-panel
        # was themed. Only the canvas ids and the links may differ.
        staff = read(STAFF_DASH)
        for token in ('class="scroll-panel"',
                      'class="data-table snapshot-table"',
                      'class="data-table activity-table"',
                      "analytics-grid analytics-70-30",
                      'class="chart-box"',
                      'class="card-header-side"'):
            with self.subTest(token=token):
                self.assertIn(token, staff)
        # The retired Staff KPI wrapper is `class="kpi-section"`; the anchor
        # form is pinned so the live `.kpi-section-title` heading does not
        # trip the guard.
        for retired in ("table-scroll inventory-scroll", "staff-duo-grid",
                        'class="kpi-section"', "card-subtitle", "table-wrap"):
            with self.subTest(retired=retired):
                self.assertNotIn(retired, staff)

    def test_the_flow_card_carries_date_boxes_not_a_funnel(self):
        # Owner call 2026-12-08: the Stock Flow funnel pop-out is replaced by
        # always-visible Start date / End date inputs.
        for path in (ADMIN_DASH, STAFF_DASH):
            with self.subTest(template=path.name):
                doc = read(path)
                self.assertIn('class="flow-range"', doc)
                self.assertEqual(doc.count('name="sf_start"'), 1)
                self.assertEqual(doc.count('name="sf_end"'), 1)
                self.assertIn('id="sf_start_input"', doc)
                self.assertIn('id="sf_end_input"', doc)
                self.assertIn('max="{{ sf_scope.max_date }}"', doc)
                self.assertNotIn("chart_filter_panel", doc)
                self.assertNotIn("{{ filter_panel(", doc)
        self.assertIn("activity_filter_panel", read(ADMIN_DASH))
        self.assertNotIn("activity_filter_panel", read(STAFF_DASH))

    def test_the_flow_header_keeps_title_pill_and_dates_on_one_line(self):
        # Owner call 2026-12-08: the form moved INSIDE .card-header, so the
        # title, the period pill and the date boxes share one row instead of
        # the form reserving a second row under the label.
        for path in (ADMIN_DASH, STAFF_DASH):
            with self.subTest(template=path.name):
                doc = read(path)
                self.assertIn('class="card-header flow-card-header"', doc)
                start = doc.index('class="card-header flow-card-header"')
                header = doc[start:doc.index("</form>", start)]
                self.assertIn('class="card-count"', header)
                self.assertIn('name="sf_start"', header)
                self.assertIn('name="sf_end"', header)
                self.assertIn("Apply", header)

    def test_the_top10_header_adapts_to_the_card_width(self):
        # The 30% column shrinks below its own text width long before the
        # page does, so a media query cannot catch it. The card is a size
        # container and the header reflows from the CARD's width: wide keeps
        # one line, narrow puts the pill under "Top 10 Items Used .... View
        # Withdrawals" (owner call 2026-12-08).
        for path in (ADMIN_DASH, STAFF_DASH):
            with self.subTest(template=path.name):
                doc = read(path)
                self.assertIn('class="chart-box top10-box"', doc)
                self.assertIn('class="card-header top10-header"', doc)
                self.assertIn('class="card-header-side"', doc)
        for path in (ADMIN_CSS, STAFF_CSS):
            with self.subTest(sheet=path.name):
                css = read(path)
                self.assertIn(".top10-box { container-type: inline-size; }", css)
                self.assertIn("@container (max-width: 400px)", css)
                self.assertIn(".top10-header .card-header-side { display: contents; }",
                              css)
                self.assertIn("grid-template-columns: minmax(0, 1fr) auto;", css)
                self.assertIn(".top10-header .card-link { grid-column: 2; grid-row: 1;", css)
                self.assertIn(".top10-header .card-count {", css)
                self.assertIn("grid-column: 1 / -1;", css)
                self.assertIn("justify-self: start;", css)


class ChartModuleTests(unittest.TestCase):
    def setUp(self):
        self.src = read(CHARTS_JS)

    def test_the_two_stock_drawers_exist(self):
        for fn in ("function drawStockStatus(", "function drawFlow(",
                   "function firstCanvas("):
            self.assertIn(fn, self.src)

    def test_the_retired_drawers_are_gone(self):
        for fn in ("function drawPr(", "function drawUsers(",
                   "function drawWithdraw(", "function drawCategory(",
                   "STAGE_COLORS", "USER_PENDING", "CAT_FILL", "CAT_EDGE"):
            self.assertNotIn(fn, self.src)

    def test_one_module_draws_both_pages(self):
        self.assertIn("'dashFlowChart', 'staffFlowChart'", self.src)
        self.assertIn("'dashStockStatusChart', 'staffStockStatusChart'", self.src)

    def test_flow_bars_are_grouped_not_stacked(self):
        self.assertNotIn("stacked: true", self.src)
        self.assertIn("/out/i.test(", self.src)

    def test_the_ring_never_animates(self):
        status_src = self.src.split("function drawStockStatus")[1]
        self.assertIn("animation: false", status_src.split("function drawFlow")[0])

    def test_the_ring_legend_prints_each_count(self):
        # Owner call 2026-12-08: the count is readable without hovering or
        # clicking, so the legend label reads "In Stock · 8". Counts come from
        # the real values, not the padded ghost, so an empty catalog reads 0.
        status_src = self.src.split("function drawStockStatus")[1]
        status_src = status_src.split("function drawFlow")[0]
        self.assertIn("generateLabels", status_src)
        self.assertIn("s.label + ' \\u00B7 ' + real[i]", status_src)

    def test_theme_rebuild_survives(self):
        self.assertIn("function rebuildForTheme(", self.src)
        self.assertIn("'cpsc:themechange'", self.src)

    def test_the_pinned_rail_reads_pixels_by_value_not_index(self):
        # `getPixelForTick` takes a tick INDEX in Chart.js v4: passing the tick
        # VALUE returned null past the last index, `px.toFixed()` threw, and the
        # rail rendered empty on any chart with more than a few ticks.
        rail_src = self.src.split("function renderYAxisRail(")[1]
        rail_src = rail_src.split("function pinnedYAxisPlugin(")[0]
        self.assertIn("y.getPixelForValue(v)", rail_src)
        self.assertNotIn("y.getPixelForTick(", rail_src)
        # `isFinite(null)` is true, so the guard has to test the type first.
        self.assertIn("typeof px !== 'number'", rail_src)


class DashboardRouteTests(unittest.TestCase):
    def test_admin_route_builds_every_stock_surface(self):
        src = inspect.getsource(App.admin_dashboard)
        for call in ("_sf_date_range(", "_stock_kpi_cards(",
                     "_stock_flow_series(", "_stock_watchlist(",
                     "_admin_top_items("):
            self.assertIn(call, src)
        self.assertIn("default_period=DEFAULT_ADMIN_PERIOD", src)
        self.assertNotIn("_product_category_breakdown(", src)

    def test_staff_route_builds_the_same_stock_surfaces(self):
        src = inspect.getsource(App.staff_dashboard)
        for call in ("_sf_date_range(", "_stock_kpi_cards(",
                     "_stock_flow_series(", "_stock_watchlist(",
                     "_admin_top_items("):
            self.assertIn(call, src)
        self.assertIn('default_period="All Time"', src)
        self.assertNotIn("_product_category_breakdown(", src)

    def test_staff_activity_dates_are_day_only(self):
        # The date columns are timestamps; the Admin card trims to [:10] and the
        # Staff card must match or a seeded row prints "2026-11-14 00:00:00".
        src = inspect.getsource(App.staff_dashboard)
        self.assertEqual(src.count('))[:10],'), 3)

    def test_the_retired_stage_series_is_gone(self):
        self.assertFalse(hasattr(App, "_admin_period_series"))


class TopItemsStatusTests(unittest.TestCase):
    """Owner report 2026-12-08: "Ballpen" ranked on Top 10 Items Used while
    its withdrawal was still Pending - a Pending document has moved no stock,
    so only Approved rows may rank."""

    def test_the_helper_accepts_a_parent_status_slice(self):
        src = inspect.getsource(App._admin_top_items)
        self.assertIn("parent_status_col", src)
        self.assertIn("parent_status_value", src)
        self.assertIn('p.{parent_status_col} = %s', src)

    def test_both_dashboards_rank_only_approved_withdrawals(self):
        for route in (App.admin_dashboard, App.staff_dashboard):
            with self.subTest(route=route.__name__):
                src = inspect.getsource(route)
                self.assertIn('parent_status_col="status"', src)
                self.assertIn('parent_status_value="Approved"', src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
