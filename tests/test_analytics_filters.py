"""Analytics-filter regression tests (no pytest needed: stdlib unittest).

Run from the project root:

    python -m unittest discover -s tests -v

These cover the dashboard's per-card filter resolver and the bucket labels.
They deliberately need no database: the one helper that reads the earliest
activity date is monkeypatched, and the bucket-label test drives
`_admin_period_counts` with a fake cursor.

The regression they exist for (2026-10-30): `_admin_scope_filter` defaulted
`filter_year` to `today.year`, which made "Last Year" resolve to the CURRENT
year, narrowed "All Time" to one calendar year, printed "2026" as the pill
label instead of the period's name, and counted a filter nobody had applied.
"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import App  # noqa: E402  (import after sys.path is prepared)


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


class ScopeFilterTests(unittest.TestCase):
    def scope(self, args, default_period=App.DEFAULT_ADMIN_PERIOD):
        return App._admin_scope_filter(args, "pr", TODAY, default_period=default_period)

    def test_untouched_default_reports_no_active_filter(self):
        sc = self.scope({})
        self.assertEqual(sc["chart_filter"], "This Year")
        self.assertEqual(sc["label"], "This Year")
        self.assertEqual(sc["count"], 0)
        self.assertEqual(sc["filter_year"], "")
        self.assertEqual(sc["start"], date(2026, 1, 1))

    def test_last_year_no_longer_resolves_to_this_year(self):
        """The 2026-10-30 regression: this used to return 2026's data."""
        sc = self.scope({"pr_chart_filter": "Last Year"})
        self.assertEqual(sc["label"], "Last Year")
        self.assertEqual(sc["start"], date(2025, 1, 1))
        self.assertEqual(sc["end"], date(2025, 12, 31))
        self.assertEqual(sc["count"], 1)

    def test_all_time_stays_all_time(self):
        original = App._earliest_activity_date
        App._earliest_activity_date = lambda: date(2024, 6, 15)
        try:
            sc = self.scope({"pr_chart_filter": "All Time"})
        finally:
            App._earliest_activity_date = original
        self.assertEqual(sc["label"], "All Time")
        self.assertEqual(sc["start"], date(2024, 6, 1))
        self.assertEqual(sc["count"], 1)

    def test_staff_default_all_time_is_unbounded(self):
        original = App._earliest_activity_date
        App._earliest_activity_date = lambda: date(2024, 6, 15)
        try:
            sc = self.scope({}, default_period="All Time")
        finally:
            App._earliest_activity_date = original
        self.assertEqual(sc["chart_filter"], "All Time")
        self.assertEqual(sc["label"], "All Time")
        self.assertEqual(sc["count"], 0)
        self.assertEqual(sc["start"], date(2024, 6, 1))

    def test_an_explicit_year_narrows_the_period_and_names_it(self):
        sc = self.scope({"pr_chart_filter": "This Year", "pr_filter_year": "2024"})
        self.assertEqual(sc["start"], date(2024, 1, 1))
        self.assertEqual(sc["label"], "2024")
        self.assertEqual(sc["count"], 1)

    def test_an_out_of_range_year_is_ignored_rather_than_kept(self):
        sc = self.scope({"pr_chart_filter": "This Year", "pr_filter_year": "1900"})
        self.assertEqual(sc["filter_year"], "")
        self.assertEqual(sc["label"], "This Year")
        self.assertEqual(sc["count"], 0)

    def test_a_week_is_dropped_for_a_non_month_period(self):
        sc = self.scope({"pr_chart_filter": "This Year", "pr_filter_week": "2"})
        self.assertEqual(sc["filter_week"], 0)
        self.assertEqual(sc["count"], 0)  # the period is still the default

    def test_scope_prefixes_never_cross(self):
        """The PR card's filter must not be readable by the wd scope."""
        args = {"pr_chart_filter": "Last Year"}
        pr = App._admin_scope_filter(args, "pr", TODAY)
        wd = App._admin_scope_filter(args, "wd", TODAY)
        self.assertEqual(pr["chart_filter"], "Last Year")
        self.assertEqual(wd["chart_filter"], "This Year")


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
    """The card renders one funnel, one body-level panel and no hardcoded
    'Today' label - the whole point of the 2026-11-03 change."""

    @classmethod
    def setUpClass(cls):
        cls.doc = (Path(__file__).resolve().parents[1]
                   / "Templates" / "Admin Dashboards" / "admin_dashboard.html"
                   ).read_text(encoding="utf-8")
        cls.app_src = (Path(__file__).resolve().parents[1] / "App.py"
                       ).read_text(encoding="utf-8")

    def test_card_has_a_funnel_pointing_at_the_activity_panel(self):
        self.assertIn('aria-controls="activity_filter_panel"', self.doc)
        self.assertIn('id="activity_filter_panel"', self.doc)

    def test_panel_is_rendered_once_and_carries_both_chart_scopes(self):
        self.assertEqual(
            self.doc.count("{{ activity_filter_panel("), 1)
        self.assertIn("{% for k, v in pr_scope.params.items() %}", self.doc)
        self.assertIn("{% for k, v in wd_scope.params.items() %}", self.doc)

    def test_chart_panels_carry_the_activity_filter_through(self):
        self.assertIn(
            "filter_panel('pr', pr_scope, wd_scope, year_options, act_scope, pr_clear_params)",
            self.doc)
        self.assertIn(
            "filter_panel('wd', wd_scope, pr_scope, year_options, act_scope, wd_clear_params)",
            self.doc)

    def test_clear_links_use_premerged_params(self):
        """Jinja allows only one ** expansion per call, so the route merges."""
        self.assertNotIn("**other.params, **act.params", self.doc)
        self.assertNotIn("**pr_scope.params, **wd_scope.params", self.doc)
        self.assertIn("act_clear_params", self.app_src)
        self.assertIn("pr_clear_params", self.app_src)
        self.assertIn("wd_clear_params", self.app_src)

    def test_label_and_empty_state_follow_the_filter(self):
        self.assertIn("{{ act_scope.label }}", self.doc)
        self.assertIn("No activity in this view.", self.doc)
        self.assertNotIn("No activity recorded today.", self.doc)
        self.assertNotIn('<span class="card-count">Today', self.doc)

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
