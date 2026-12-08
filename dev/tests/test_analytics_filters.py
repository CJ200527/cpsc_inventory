"""Analytics-filter regression tests (no pytest needed: stdlib unittest).

Run from the project root:

    python -m unittest discover -s dev/tests -v

These cover the dashboard's two filter resolvers and the bucket labels. The
Stock Flow card reads its window from Start / End date boxes (`_sf_date_range`,
owner call 2026-12-08: the funnel pop-out is gone); Recent Activity keeps its
own period + type filter (`_admin_activity_filter`). They deliberately need no
database: the one helper that reads the earliest activity date is
monkeypatched, and the bucket-label tests drive `_admin_period_counts` with a
fake cursor.
"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import App  # noqa: E402  (import after sys.path is prepared)


ROOT = Path(__file__).resolve().parents[2]
ADMIN_DASH = ROOT / "Templates" / "Admin Dashboards" / "admin_dashboard.html"
STAFF_DASH = ROOT / "Templates" / "Staff Dashboards" / "staff_dashboard.html"

TODAY = date(2026, 10, 30)


class _FakeCursor:
    """Minimal cursor: records the query and returns no rows."""

    def __init__(self):
        self.queries = []

    def execute(self, sql, params=None):
        self.queries.append((sql, params))

    def fetchall(self):
        return []


class PeriodResolutionTests(unittest.TestCase):
    def period(self, chart_filter, filter_year=None, filter_week=0):
        return App._admin_scope_period(chart_filter, filter_year, filter_week, TODAY)

    def test_this_year_is_the_whole_current_year(self):
        start, end, gran = self.period("This Year")
        self.assertEqual((start, end, gran),
                         (date(2026, 1, 1), date(2026, 12, 31), "month"))

    def test_last_year_without_a_year_means_the_previous_year(self):
        start, end, gran = self.period("Last Year")
        self.assertEqual((start, end), (date(2025, 1, 1), date(2025, 12, 31)))
        self.assertEqual(gran, "month")

    def test_last_year_with_an_explicit_year_uses_it(self):
        start, end, _ = self.period("Last Year", 2023)
        self.assertEqual((start, end), (date(2023, 1, 1), date(2023, 12, 31)))

    def test_all_time_without_a_year_is_not_narrowed(self):
        original = App._earliest_activity_date
        App._earliest_activity_date = lambda: date(2024, 6, 15)
        try:
            start, end, gran = self.period("All Time")
        finally:
            App._earliest_activity_date = original
        # All Time begins at the earliest record's month (not January) and runs
        # to the end of the current month - it is bounded, but never narrowed
        # to a single calendar year.
        self.assertEqual(start, date(2024, 6, 1))
        self.assertEqual(end, date(2026, 10, 31))
        self.assertEqual(gran, "month")

    def test_all_time_with_a_year_is_that_calendar_year(self):
        start, end, _ = self.period("All Time", 2025)
        self.assertEqual((start, end), (date(2025, 1, 1), date(2025, 12, 31)))

    def test_quarter_with_a_year(self):
        start, end, _ = self.period("Q2", 2025)
        self.assertEqual((start, end), (date(2025, 4, 1), date(2025, 6, 30)))

    def test_named_month_is_every_day_of_that_month(self):
        start, end, gran = self.period("March", 2024)
        self.assertEqual((start, end, gran),
                         (date(2024, 3, 1), date(2024, 3, 31), "day"))

    def test_fourth_week_runs_to_the_end_of_the_month(self):
        start, end, _ = self.period("March", 2024, 4)
        self.assertEqual((start, end), (date(2024, 3, 22), date(2024, 3, 31)))

    def test_this_month_uses_the_current_month_of_the_anchor_year(self):
        start, end, gran = self.period("This Month", 2025)
        self.assertEqual((start, end, gran),
                         (date(2025, 10, 1), date(2025, 10, 31), "day"))


class SfDateRangeTests(unittest.TestCase):
    """The Stock Flow card's Start / End date boxes (funnel retired 2026-12-08).

    A pair of boxes belongs together: one alone, an unparseable value, a future
    date or a backwards range all fall back to the default window and carry an
    `error` the route flashes, so a hand-typed URL can never render a window it
    refused.
    """

    def scope(self, args, default_period=App.DEFAULT_ADMIN_PERIOD):
        return App._sf_date_range(args, "sf", TODAY, default_period=default_period)

    def test_untouched_default_is_not_a_custom_range(self):
        sc = self.scope({})
        self.assertEqual(sc["label"], "This Year")
        self.assertEqual(sc["count"], 0)
        self.assertEqual(sc["params"], {})
        self.assertEqual((sc["start"], sc["end"]),
                         (date(2026, 1, 1), date(2026, 12, 31)))
        self.assertFalse(sc["is_custom"])
        self.assertIsNone(sc["error"])
        self.assertEqual(sc["start_raw"], "")

    def test_staff_default_window_is_all_time(self):
        original = App._earliest_activity_date
        App._earliest_activity_date = lambda: date(2024, 6, 15)
        try:
            sc = self.scope({}, default_period="All Time")
        finally:
            App._earliest_activity_date = original
        self.assertEqual(sc["label"], "All Time")
        self.assertEqual(sc["start"], date(2024, 6, 1))
        self.assertEqual(sc["count"], 0)

    def test_a_valid_pair_becomes_a_custom_window(self):
        sc = self.scope({"sf_start": "2026-09-01", "sf_end": "2026-09-30"})
        self.assertEqual((sc["start"], sc["end"]),
                         (date(2026, 9, 1), date(2026, 9, 30)))
        self.assertEqual(sc["granularity"], "day")
        self.assertEqual(sc["label"], "SEP 1 - 30 | 2026")
        self.assertEqual(sc["count"], 1)
        self.assertEqual(sc["params"],
                         {"sf_start": "2026-09-01", "sf_end": "2026-09-30"})
        self.assertEqual((sc["start_raw"], sc["end_raw"]),
                         ("2026-09-01", "2026-09-30"))
        self.assertTrue(sc["is_custom"])
        self.assertIsNone(sc["error"])

    def test_the_bucket_grain_follows_the_span(self):
        month = self.scope({"sf_start": "2026-01-01", "sf_end": "2026-06-30"})
        self.assertEqual(month["granularity"], "month")
        year = self.scope({"sf_start": "2024-01-01", "sf_end": "2026-01-01"})
        self.assertEqual(year["granularity"], "year")

    def test_one_date_alone_is_refused_and_falls_back(self):
        sc = self.scope({"sf_start": "2026-09-01"})
        self.assertIn("both a start and an end date", sc["error"])
        self.assertEqual(sc["label"], "This Year")
        self.assertEqual(sc["count"], 0)
        self.assertEqual(sc["start_raw"], "")
        self.assertFalse(sc["is_custom"])

    def test_a_future_date_is_refused(self):
        sc = self.scope({"sf_start": "2026-10-01", "sf_end": "2026-11-30"})
        self.assertIn("future", sc["error"])
        self.assertEqual(sc["count"], 0)
        self.assertEqual(sc["label"], "This Year")

    def test_a_backwards_range_is_refused(self):
        sc = self.scope({"sf_start": "2026-10-20", "sf_end": "2026-10-01"})
        self.assertIn("on or before", sc["error"])
        self.assertEqual(sc["count"], 0)

    def test_an_unparseable_date_is_refused(self):
        sc = self.scope({"sf_start": "09/01/2026", "sf_end": "2026-09-30"})
        self.assertIn("both a start and an end date", sc["error"])
        self.assertEqual(sc["count"], 0)


class BucketLabelTests(unittest.TestCase):
    def labels(self, start, end):
        cur = _FakeCursor()
        labels, values = App._admin_period_counts(
            cur, "purchase_requests", "date_requested", start, end, "month")
        return labels, values

    def test_single_year_keeps_bare_month_names(self):
        labels, values = self.labels(date(2026, 1, 1), date(2026, 12, 31))
        self.assertEqual(labels[0], "Jan")
        self.assertEqual(labels[-1], "Dec")
        self.assertEqual(len(labels), 12)
        self.assertEqual(values, [0] * 12)

    def test_multi_year_names_the_year_so_the_axis_cannot_loop(self):
        labels, _ = self.labels(date(2024, 1, 1), date(2025, 12, 31))
        self.assertEqual(len(labels), 24)
        self.assertEqual(labels[0], "Jan 2024")
        self.assertEqual(labels[11], "Dec 2024")
        self.assertEqual(labels[12], "Jan 2025")
        self.assertEqual(labels[-1], "Dec 2025")
        self.assertEqual(len(set(labels)), 24)

    def test_multi_year_never_uses_an_apostrophe(self):
        """`Oct '25` reads like a date; `Oct 2025` does not."""
        labels, _ = self.labels(date(2024, 1, 1), date(2025, 12, 31))
        self.assertFalse(any("'" in label for label in labels))


class ActivityFilterTests(unittest.TestCase):
    """The Recent Activity card's own filter (period + activity type)."""

    def parse(self, args):
        return App._admin_activity_filter(args)

    def test_defaults_are_today_and_all_activity(self):
        sc = self.parse({})
        self.assertEqual((sc["period"], sc["type"]), ("today", "all"))
        self.assertEqual(sc["label"], "Today")
        self.assertEqual(sc["count"], 0)
        self.assertEqual(sc["params"], {})

    def test_known_values_pass_through(self):
        sc = self.parse({"act_period": "30d", "act_type": "iar"})
        self.assertEqual((sc["period"], sc["type"]), ("30d", "iar"))
        self.assertEqual(sc["label"], "Last 30 Days")
        self.assertEqual(sc["type_label"], "IARs")
        self.assertEqual(sc["count"], 2)
        self.assertEqual(sc["params"],
                         {"act_period": "30d", "act_type": "iar"})

    def test_unknown_values_degrade_to_the_defaults(self):
        sc = self.parse({"act_period": "yesterday", "act_type": "users"})
        self.assertEqual((sc["period"], sc["type"]), ("today", "all"))
        self.assertEqual(sc["count"], 0)

    def test_count_reflects_only_non_default_settings(self):
        self.assertEqual(self.parse({"act_period": "7d"})["count"], 1)
        self.assertEqual(self.parse({"act_type": "return"})["count"], 1)

    def test_every_period_and_type_has_a_label(self):
        self.assertEqual(set(App._ADMIN_ACT_PERIODS),
                         {"today", "7d", "30d", "all"})
        self.assertEqual(set(App._ADMIN_ACT_TYPE_LABELS),
                         {"all", "pr", "iar", "withdraw", "return"})
        for key, (_, predicate) in App._ADMIN_ACT_PERIODS.items():
            if key != "all":
                self.assertIn("{col}", predicate)

    def test_every_branch_module_is_filterable(self):
        keys = {branch[0] for branch in App._ADMIN_ACT_BRANCHES}
        self.assertEqual(keys, {"pr", "iar", "withdraw", "return"})


class ActivityCardTemplateTests(unittest.TestCase):
    """The Stock Flow window is two always-visible date boxes; Recent Activity
    keeps its own funnel and body-level panel, and neither submit may disturb
    the other."""

    @classmethod
    def setUpClass(cls):
        cls.doc = ADMIN_DASH.read_text(encoding="utf-8")
        cls.staff = STAFF_DASH.read_text(encoding="utf-8")
        cls.app_src = (ROOT / "App.py").read_text(encoding="utf-8")

    def test_flow_card_carries_date_boxes_not_a_funnel(self):
        self.assertIn('class="flow-range"', self.doc)
        self.assertIn('name="sf_start"', self.doc)
        self.assertIn('name="sf_end"', self.doc)
        self.assertNotIn("chart_filter_panel", self.doc)
        self.assertNotIn("{{ filter_panel(", self.doc)

    def test_staff_sheet_has_the_same_date_boxes_and_no_activity_panel(self):
        self.assertIn('class="flow-range"', self.staff)
        self.assertNotIn("chart_filter_panel", self.staff)
        self.assertNotIn("activity_filter_panel", self.staff)

    def test_card_has_a_funnel_pointing_at_the_activity_panel(self):
        self.assertIn('aria-controls="activity_filter_panel"', self.doc)
        self.assertIn('id="activity_filter_panel"', self.doc)
        self.assertEqual(self.doc.count("{{ activity_filter_panel("), 1)

    def test_each_form_carries_the_other_scopes_params(self):
        # The activity panel rides along as hidden fields, so applying the
        # activity filter never disturbs the Stock Flow window; the route
        # supplies ONE premerged dict because Jinja allows only one **
        # expansion per url_for.
        self.assertIn("activity_filter_panel(act_scope, panel_extra_params)",
                      self.doc)
        self.assertIn("{% for k, v in other_params.items() %}", self.doc)
        self.assertIn("panel_extra_params = dict(sf_scope[\"params\"])",
                      self.app_src)
        self.assertIn("sf_keep_params = dict(act_scope[\"params\"])",
                      self.app_src)

    def test_clear_links_expand_exactly_one_param_dict(self):
        """Jinja allows only one ** expansion per url_for call, so each form
        receives the other scopes' params premerged into one dict and expands
        it once."""
        self.assertIn("url_for('admin_dashboard', **other_params)",
                      self.doc)
        self.assertIn("url_for('admin_dashboard', **sf_keep_params)",
                      self.doc)
        self.assertNotIn("**act_scope.params, **", self.doc)
        self.assertNotIn("act_clear_params", self.app_src)
        self.assertNotIn("sf_clear_params", self.app_src)

    def test_label_and_empty_state_follow_the_filter(self):
        self.assertIn("{{ act_scope.label }}", self.doc)
        self.assertIn("No activity in this view.", self.doc)
        self.assertNotIn("No activity recorded today.", self.doc)
        self.assertNotIn('<span class="card-count">Today', self.doc)

    def test_route_builds_the_stock_flow_window_from_the_boxes(self):
        self.assertIn('_sf_date_range(request.args, "sf", today,', self.app_src)
        self.assertIn('flash(sf_scope["error"], "error")', self.app_src)

    def test_route_builds_the_query_from_the_allowlisted_branches(self):
        self.assertIn("_admin_activity_filter(request.args)", self.app_src)
        self.assertIn('predicate = _ADMIN_ACT_PERIODS[act_scope["period"]]', self.app_src)
        self.assertIn("if act_scope[\"type\"] in (\"all\", key)", self.app_src)

    def test_product_save_flashes_use_the_system_wording(self):
        self.assertIn("Product '{product_name}' saved.", self.app_src)
        self.assertIn("Product PRD-{target_id:03d} saved.", self.app_src)
        self.assertNotIn("Product '{product_name}' added!", self.app_src)
        self.assertNotIn("Product PRD-{target_id:03d} updated!", self.app_src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
