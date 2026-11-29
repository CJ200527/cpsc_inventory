"""Stock-health dashboard regression tests (stdlib unittest, no database).

Run from the project root:

    python -m unittest discover -s tests -v

The 2026-11-14 redesign turned both dashboards stock-first: five inventory
KPIs, a Low Stock Watchlist, a Stock Status ring, a Stock In vs Out chart, a
Top 10 Items Used ranking, a Category Breakdown and activity. The PR-stage
chart, the Withdrawn-only cards and the account-state ring are gone, so these
tests pin the new helpers AND the absence of the old chart surfaces - a
re-introduced `dashPrChart` canvas would silently come back with no drawer.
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

    def test_five_cards_in_display_order(self):
        self.assertEqual([c["key"] for c in self.cards],
                         ["tracked", "in_stock", "low", "out", "asset"])

    def test_values_are_preformatted(self):
        self.assertEqual([c["value"] for c in self.cards],
                         ["12", "7", "3", "2", "\u20b11,234.50"])

    def test_queue_cards_carry_the_inventory_filter_bucket(self):
        by_key = {c["key"]: c for c in self.cards}
        self.assertEqual(by_key["tracked"]["stock_status"], "")
        self.assertEqual(by_key["in_stock"]["stock_status"], "In Stock")
        self.assertEqual(by_key["low"]["stock_status"], "Low Stock")
        self.assertEqual(by_key["out"]["stock_status"], "Out of Stock")
        self.assertEqual(by_key["asset"]["stock_status"], "")

    def test_every_card_has_a_sprite_and_a_tone(self):
        tones = {c["tone"] for c in self.cards}
        self.assertEqual(tones, {"purple", "green", "amber", "red", "blue"})
        for card in self.cards:
            self.assertTrue(card["icon"])
            self.assertTrue(card["label"])
            self.assertTrue(card["sub"])

    def test_a_broken_summary_degrades_to_zeroes(self):
        cards = App._stock_kpi_cards({"total_unique": "n/a",
                                      "total_asset_value": "n/a"})
        self.assertEqual([c["value"] for c in cards],
                         ["0", "0", "0", "0", "\u20b10.00"])

    def test_an_empty_summary_still_renders_five_cards(self):
        self.assertEqual(len(App._stock_kpi_cards({})), 5)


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


class CategoryBreakdownTests(unittest.TestCase):
    def test_units_are_summed_per_category(self):
        rows, total = App._product_category_breakdown([
            {"category": "Consumables", "current_stock": 5, "total_value": 50},
            {"category": "Consumables", "current_stock": 5, "total_value": 50},
            {"category": "Tools", "current_stock": 2, "total_value": 500},
        ])
        by_name = {r["category"]: r for r in rows}
        self.assertEqual(total, 2)
        self.assertEqual(by_name["Consumables"]["items"], 2)
        self.assertEqual(by_name["Consumables"]["units"], 10)
        self.assertEqual(by_name["Consumables"]["value"], 100.0)

    def test_sorted_by_value_then_units(self):
        rows, _ = App._product_category_breakdown([
            {"category": "Tools", "current_stock": 2, "total_value": 500},
            {"category": "Consumables", "current_stock": 10, "total_value": 100},
            {"category": "", "current_stock": 1, "total_value": 0},
        ])
        self.assertEqual([r["category"] for r in rows],
                         ["Tools", "Consumables", "General"])

    def test_unconvertible_amounts_do_not_poison_the_bucket(self):
        rows, _ = App._product_category_breakdown([
            {"category": "Tools", "current_stock": "x", "total_value": "y"},
            {"category": "Tools", "current_stock": 3, "total_value": 30},
        ])
        self.assertEqual(rows[0]["units"], 3)
        self.assertEqual(rows[0]["value"], 30.0)

    def test_limit_caps_rows_but_not_the_total(self):
        rows, total = App._product_category_breakdown([
            {"category": f"Cat {i}", "current_stock": i, "total_value": i}
            for i in range(1, 6)
        ], limit=2)
        self.assertEqual(len(rows), 2)
        self.assertEqual(total, 5)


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
        for canvas in ("dashStockStatusChart", "dashFlowChart",
                       "dashCategoryChart"):
            self.assertIn(f'id="{canvas}"', doc)
        for old in ("PrChart", "UsersChart", "WithdrawChart"):
            self.assertNotIn(old, doc)

    def test_staff_serves_the_stock_charts(self):
        doc = read(STAFF_DASH)
        for canvas in ("staffStockStatusChart", "staffFlowChart",
                       "staffCategoryChart"):
            self.assertIn(f'id="{canvas}"', doc)
        for old in ("PrChart", "UsersChart", "WithdrawChart"):
            self.assertNotIn(old, doc)

    def test_bridge_is_embedded_before_the_chart_script(self):
        for path in (ADMIN_DASH, STAFF_DASH):
            with self.subTest(template=path.name):
                doc = read(path)
                self.assertLess(doc.index('id="dash-chart-data"'),
                                doc.index("dashboard_charts.js') }}?v=8"))
                self.assertIn("chart.umd.min.js') }}?v=1", doc)

    def test_panels_render_before_the_script_that_binds_them(self):
        for path in (ADMIN_DASH, STAFF_DASH):
            with self.subTest(template=path.name):
                doc = read(path)
                self.assertLess(doc.index("{{ filter_panel("),
                                doc.index("dashboard_charts.js') }}?v=8"))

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
        for path in (ADMIN_DASH, STAFF_DASH):
            with self.subTest(template=path.name):
                doc = read(path)
                self.assertEqual(doc.count("{% for c in stock_kpis %}"), 1)
                self.assertIn("badge-{{ c.tone }}", doc)

    def test_every_stock_panel_has_an_empty_state(self):
        for path in (ADMIN_DASH, STAFF_DASH):
            with self.subTest(template=path.name):
                doc = read(path)
                self.assertIn("{% if flow_labels %}", doc)
                self.assertIn("{% if category_rows %}", doc)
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

    def test_analytics_sections_stay_transparent(self):
        # The admin sheet mentions the class once in a comment as well; both
        # sheets wrap every one of their four rows in it.
        self.assertEqual(read(ADMIN_DASH).count("transparent-section"), 5)
        self.assertEqual(read(STAFF_DASH).count("transparent-section"), 4)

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
                      "analytics-grid analytics-50-50",
                      'class="chart-box"',
                      'class="card-header-side"'):
            with self.subTest(token=token):
                self.assertIn(token, staff)
        for retired in ("table-scroll inventory-scroll", "staff-duo-grid",
                        "kpi-section", "card-subtitle", "table-wrap"):
            with self.subTest(retired=retired):
                self.assertNotIn(retired, staff)


class ChartModuleTests(unittest.TestCase):
    def setUp(self):
        self.src = read(CHARTS_JS)

    def test_the_three_stock_drawers_exist(self):
        for fn in ("function drawStockStatus(", "function drawFlow(",
                   "function drawCategory(", "function firstCanvas("):
            self.assertIn(fn, self.src)

    def test_the_retired_drawers_are_gone(self):
        for fn in ("function drawPr(", "function drawUsers(",
                   "function drawWithdraw(", "STAGE_COLORS",
                   "USER_PENDING"):
            self.assertNotIn(fn, self.src)

    def test_one_module_draws_both_pages(self):
        self.assertIn("'dashFlowChart', 'staffFlowChart'", self.src)
        self.assertIn("'dashStockStatusChart', 'staffStockStatusChart'", self.src)
        self.assertIn("'dashCategoryChart', 'staffCategoryChart'", self.src)

    def test_flow_bars_are_grouped_not_stacked(self):
        self.assertNotIn("stacked: true", self.src)
        self.assertIn("/out/i.test(", self.src)

    def test_the_ring_never_animates(self):
        status_src = self.src.split("function drawStockStatus")[1]
        self.assertIn("animation: false", status_src.split("function drawFlow")[0])

    def test_category_bars_are_horizontal(self):
        self.assertIn("indexAxis: 'y'", self.src)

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
        for call in ("_stock_kpi_cards(", "_stock_flow_series(",
                     "_stock_watchlist(", "_product_category_breakdown(",
                     "_admin_top_items("):
            self.assertIn(call, src)
        self.assertIn("default_period=DEFAULT_ADMIN_PERIOD", src)

    def test_staff_route_builds_the_same_stock_surfaces(self):
        src = inspect.getsource(App.staff_dashboard)
        for call in ("_stock_kpi_cards(", "_stock_flow_series(",
                     "_stock_watchlist(", "_product_category_breakdown(",
                     "_admin_top_items("):
            self.assertIn(call, src)
        self.assertIn('default_period="All Time"', src)

    def test_staff_activity_dates_are_day_only(self):
        # The date columns are timestamps; the Admin card trims to [:10] and the
        # Staff card must match or a seeded row prints "2026-11-14 00:00:00".
        src = inspect.getsource(App.staff_dashboard)
        self.assertEqual(src.count('))[:10],'), 3)

    def test_the_retired_stage_series_is_gone(self):
        self.assertFalse(hasattr(App, "_admin_period_series"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
