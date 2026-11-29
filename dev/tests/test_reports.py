"""Reports module regression tests (stdlib unittest, no database).

    python -m unittest discover -s tests -v

The period resolver is the piece every register and every print sheet shares,
so it is tested directly. The spec-integrity tests catch the class of mistake
that makes a column appear on paper but not on screen: a `fmt` the template
does not implement, or a hub card pointing at a report that does not exist.
"""

import sys
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from core import report_specs as rs  # noqa: E402


TODAY = date(2026, 11, 2)


class RangeResolverTests(unittest.TestCase):
    def test_default_is_the_current_year(self):
        r = rs.resolve_range("", today=TODAY)
        self.assertEqual(r["key"], "this_year")
        self.assertEqual((r["start"], r["end"]), (date(2026, 1, 1), date(2026, 12, 31)))
        self.assertEqual(r["label"], "JAN 1 - DEC 31 | 2026")
        self.assertIsNone(r["error"])

    def test_unknown_key_falls_back_to_the_default(self):
        r = rs.resolve_range("yesterday-ish", today=TODAY)
        self.assertEqual(r["key"], rs.DEFAULT_RANGE)
        self.assertIsNone(r["error"])

    def test_last_month_spans_full_month(self):
        r = rs.resolve_range("last_month", today=date(2026, 2, 10))
        self.assertEqual((r["start"], r["end"]), (date(2026, 1, 1), date(2026, 1, 31)))
        self.assertEqual(r["label"], "JAN 1 - 31 | 2026")

    def test_last_month_crosses_year_boundary(self):
        r = rs.resolve_range("last_month", today=date(2026, 1, 5))
        self.assertEqual((r["start"], r["end"]), (date(2025, 12, 1), date(2025, 12, 31)))

    def test_this_year_spans_whole_calendar_year(self):
        r = rs.resolve_range("this_year", today=TODAY)
        self.assertEqual((r["start"], r["end"]), (date(2026, 1, 1), date(2026, 12, 31)))
        self.assertEqual(r["label"], "JAN 1 - DEC 31 | 2026")

    def test_all_time_is_unbounded_and_named(self):
        r = rs.resolve_range("all", today=TODAY)
        self.assertEqual(r["key"], "all")
        self.assertIsNone(r["start"])
        self.assertIsNone(r["end"])
        self.assertIn("All time", r["label"])
        self.assertIn("NOV 2, 2026", r["label"])
        self.assertEqual(rs.range_params(r), ("", ""))

    def test_custom_is_taken_literally(self):
        r = rs.resolve_range("custom", "2026-09-01", "2026-09-15", today=TODAY)
        self.assertEqual(r["key"], "custom")
        self.assertEqual((r["start"], r["end"]), (date(2026, 9, 1), date(2026, 9, 15)))
        self.assertEqual(r["label"], "SEP 1 - 15 | 2026")
        self.assertEqual(rs.range_params(r), ("2026-09-01", "2026-09-15"))

    def test_custom_one_sided_says_why_and_falls_back(self):
        r = rs.resolve_range("custom", "2026-09-01", "", today=TODAY)
        self.assertEqual(r["key"], rs.DEFAULT_RANGE)
        self.assertIn("both", r["error"])
        self.assertEqual((r["start"], r["end"]), (date(2026, 1, 1), date(2026, 12, 31)))

    def test_custom_future_is_rejected(self):
        r = rs.resolve_range("custom", "2026-11-01", "2026-12-01", today=TODAY)
        self.assertEqual(r["key"], rs.DEFAULT_RANGE)
        self.assertIn("future", r["error"])

    def test_custom_inverted_is_rejected(self):
        r = rs.resolve_range("custom", "2026-09-20", "2026-09-01", today=TODAY)
        self.assertEqual(r["key"], rs.DEFAULT_RANGE)
        self.assertIn("before", r["error"])

    def test_custom_garbage_is_rejected(self):
        r = rs.resolve_range("custom", "not-a-date", "2026-09-01", today=TODAY)
        self.assertIsNotNone(r["error"])

    def test_range_params_empty_for_named_defaults(self):
        r = rs.resolve_range("this_month", today=TODAY)
        self.assertEqual(rs.range_params(r), ("2026-11-01", "2026-11-30"))


class SummaryTests(unittest.TestCase):
    def test_totals_sum_decimals(self):
        rows = [{"total_amount": Decimal("10.50")}, {"total_amount": Decimal("2.25")},
                {"total_amount": None}]
        self.assertEqual(rs._sum(rows, "total_amount"), Decimal("12.75"))

    def test_totals_survive_missing_keys(self):
        self.assertEqual(rs._sum([{}], "total_price"), 0)

    def test_build_totals_keeps_column_order(self):
        spec = rs.REPORT_SPECS["withdraw"]
        totals = rs.build_totals([{"total_qty": 3, "total_amount": Decimal("7.00")}], spec)
        self.assertEqual([t["key"] for t in totals], ["total_qty", "total_amount"])
        self.assertEqual([t["value"] for t in totals], [3, Decimal("7.00")])

    def test_build_summary_leads_with_record_count(self):
        cards = rs.build_summary([{}, {}], rs.REPORT_SPECS["pr"])
        self.assertEqual(cards[0]["label"], "Records")
        self.assertEqual(cards[0]["value"], 2)

    def test_every_summary_card_carries_kpi_presentation(self):
        """The strip renders the system metric cards, so every card needs a
        kpi-icons glyph, a badge tone and a sub-line — resolved by the spec,
        never guessed in the template."""
        tones = {"blue", "purple", "orange", "red", "amber"}
        icons = {"k-pr", "k-iar", "k-withdraw", "k-return", "k-products",
                 "k-asset", "k-check", "k-checks", "k-alert", "k-movement",
                 "n-inventory"}
        for kind, spec in rs.REPORT_SPECS.items():
            for card in rs.build_summary([], spec):
                with self.subTest(kind=kind, card=card["label"]):
                    self.assertIn(card["icon"], icons)
                    self.assertIn(card["tone"], tones)
                    self.assertTrue(card["sub"])


class SpecIntegrityTests(unittest.TestCase):
    FORMATS = {"text", "text_strong", "strong", "int", "int_opt", "money", "date",
               "datetime", "status", "stock", "fund", "ref", "ref_plain",
               "partial", "qty_signed"}

    def test_every_report_has_the_required_keys(self):
        for kind, spec in rs.REPORT_SPECS.items():
            with self.subTest(kind=kind):
                for key in ("title", "print_title", "subtitle", "columns", "totals",
                            "summary", "empty", "filters", "search_placeholder"):
                    self.assertIn(key, spec)
                self.assertIn("date_field", spec)
                self.assertIsInstance(spec["columns"], list)
                self.assertTrue(spec["columns"])

    def test_every_column_format_is_implemented(self):
        for kind, spec in rs.REPORT_SPECS.items():
            for col in spec["columns"]:
                with self.subTest(kind=kind, column=col["key"]):
                    self.assertIn(col.get("fmt", "text"), self.FORMATS)

    def test_every_filter_has_an_id_and_choices(self):
        for kind, spec in rs.REPORT_SPECS.items():
            for flt in spec["filters"]:
                with self.subTest(kind=kind, filter=flt["name"]):
                    self.assertTrue(flt["id"])
                    self.assertIn("All", flt["choices"])

    def test_hub_cards_point_at_real_reports(self):
        for group in rs.HUB_GROUPS:
            for card in group["cards"]:
                with self.subTest(card=card["kind"]):
                    self.assertIn(card["kind"], rs.REPORT_SPECS)

    def test_row_links_declare_a_number_and_an_id(self):
        for kind, spec in rs.REPORT_SPECS.items():
            link = spec.get("row_link")
            if not link:
                continue
            with self.subTest(kind=kind):
                self.assertTrue(link["print_endpoint"])
                self.assertTrue(link["number_key"])

    def test_print_titles_are_upper_case(self):
        for kind, spec in rs.REPORT_SPECS.items():
            with self.subTest(kind=kind):
                self.assertEqual(spec["print_title"], spec["print_title"].upper())


class RouteMapTests(unittest.TestCase):
    """Static rules must keep beating the `<kind>` converter.

    `/reports/comparative` and `/reports/record` sit beside `/reports/<kind>`;
    if the converter ever won, the legacy comparative page and the dossier
    would be swallowed by the register handler.
    """

    @classmethod
    def setUpClass(cls):
        import App  # noqa: WPS433 (imports the Flask app, no DB access)
        cls.bind = App.app.url_map.bind("localhost")

    def test_hub_and_lookup_are_their_own_endpoints(self):
        self.assertEqual(self.bind.match("/reports")[0], "reports_hub")
        self.assertEqual(self.bind.match("/reports/record")[0], "reports_record")

    def test_legacy_comparative_routes_still_win(self):
        endpoint, args = self.bind.match("/reports/comparative")
        self.assertIn(endpoint, ("admin_comparative_report", "staff_comparative_report"))
        self.assertEqual(args, {})
        self.assertEqual(self.bind.match("/reports/comparative/print")[0],
                         "comparative_print_view")

    def test_compare_fragment_is_not_swallowed_by_the_print_rule(self):
        self.assertEqual(self.bind.match("/reports/comparative/compare"),
                         ("comparative_compare_fragment", {}))

    def test_every_register_kind_resolves(self):
        for kind in rs.REPORT_SPECS:
            with self.subTest(kind=kind):
                self.assertEqual(self.bind.match("/reports/" + kind),
                                 ("reports_register", {"kind": kind}))
                self.assertEqual(self.bind.match("/reports/" + kind + "/print"),
                                 ("reports_register_print", {"kind": kind}))


class TemplateHygieneTests(unittest.TestCase):
    ROOT = Path(__file__).resolve().parents[2]
    TEMPLATES = [
        "Templates/Admin Dashboards/admin_reports_hub.html",
        "Templates/Admin Dashboards/admin_reports_register.html",
        "Templates/Admin Dashboards/admin_reports_record.html",
        "Templates/Admin Dashboards/admin_reports_comparative.html",
        "Templates/Staff Dashboards/staff_reports_hub.html",
        "Templates/Staff Dashboards/staff_reports_register.html",
        "Templates/Staff Dashboards/staff_reports_record.html",
        "Templates/Staff Dashboards/staff_reports_comparative.html",
        "Templates/reports_register_print.html",
    ]

    def test_report_templates_exist_and_are_crlf(self):
        for rel in self.TEMPLATES:
            with self.subTest(template=rel):
                data = (self.ROOT / rel).read_bytes()
                self.assertGreater(len(data), 0)
                self.assertEqual(data.count(b"\r\n"), data.count(b"\n"),
                                 "mixed line endings in " + rel)

    def test_compare_partial_is_crlf(self):
        data = (self.ROOT / "Templates/_reports_compare_body.html").read_bytes()
        self.assertGreater(len(data), 0)
        self.assertEqual(data.count(b"\r\n"), data.count(b"\n"))

    def test_comparative_pages_share_the_compare_body_and_carry_the_modal(self):
        """The inline ?ids= section and the modal must render ONE body.

        A second hand-copied table is exactly the drift the partial prevents.
        """
        for rel in ("Templates/Admin Dashboards/admin_reports_comparative.html",
                    "Templates/Staff Dashboards/staff_reports_comparative.html"):
            with self.subTest(template=rel):
                text = (self.ROOT / rel).read_text(encoding="utf-8")
                self.assertIn('{% include "_reports_compare_body.html" %}', text)
                self.assertIn('id="compare-modal"', text)
                self.assertIn("data-compare-close", text)
                self.assertIn("comparative_compare_fragment", text)
                self.assertEqual(text.count("Merged Compare — Requested vs Received"), 1)
                self.assertNotIn("GRAND TOTAL", text)

    def test_registers_put_kpis_first_and_carry_the_menu_button(self):
        for rel in ("Templates/Admin Dashboards/admin_reports_register.html",
                    "Templates/Staff Dashboards/staff_reports_register.html"):
            with self.subTest(template=rel):
                text = (self.ROOT / rel).read_text(encoding="utf-8")
                self.assertLess(text.index('class="report-kpi-grid"'),
                                text.index('class="control-card"'))
                self.assertLess(text.index('title="Refresh"'),
                                text.index('title="Back to Reports Menu"'))
                self.assertIn("url_for('reports_hub', menu=1)", text)
                self.assertIn('data-rpt-scroll-mirror', text)
                self.assertIn('reports_table_scroll.js', text)

    def test_period_pill_is_plain_text(self):
        """The pill already names the period; a clock glyph inside it duplicated
        the audit button beside it (owner request 2026-11-29)."""
        for rel in ("Templates/Admin Dashboards/admin_reports_register.html",
                    "Templates/Staff Dashboards/staff_reports_register.html"):
            with self.subTest(template=rel):
                text = (self.ROOT / rel).read_text(encoding="utf-8")
                self.assertIn('<span class="period-pill" title="{{ period.label }}">{{ period.label }}</span>', text)
                pill = text.split('class="period-pill"', 1)[1].split('>', 1)[1]
                self.assertNotIn("i-clock", pill.split("</span>", 1)[0])

    def test_every_report_page_carries_the_menu_button(self):
        for rel in ("Templates/Admin Dashboards/admin_reports_register.html",
                    "Templates/Admin Dashboards/admin_reports_record.html",
                    "Templates/Admin Dashboards/admin_reports_comparative.html",
                    "Templates/Staff Dashboards/staff_reports_register.html",
                    "Templates/Staff Dashboards/staff_reports_record.html",
                    "Templates/Staff Dashboards/staff_reports_comparative.html"):
            with self.subTest(template=rel):
                text = (self.ROOT / rel).read_text(encoding="utf-8")
                self.assertIn('title="Back to Reports Menu"', text)
                self.assertIn("#i-back", text)
                self.assertIn("url_for('reports_hub', menu=1)", text)


class CustomRangeToggleTests(unittest.TestCase):
    """Custom range must make the date inputs CLICKABLE, not just enabled.

    The server renders `is-disabled` on the .filter-field wrappers and that
    class owns `pointer-events: none`; toggling only the row left the inputs
    enabled but unclickable (reported 2026-11-02).
    """

    ROOT = Path(__file__).resolve().parents[2]
    REGISTERS = [
        "Templates/Admin Dashboards/admin_reports_register.html",
        "Templates/Staff Dashboards/staff_reports_register.html",
    ]

    def test_script_clears_the_class_that_blocks_clicks(self):
        js = (self.ROOT / "static/js/reports_filters.js").read_text(encoding="utf-8")
        self.assertIn("querySelectorAll('.filter-field')", js)
        self.assertIn("field.classList.toggle('is-disabled'", js)
        self.assertIn("field.disabled = !isCustom", js)

    def test_registers_pair_the_select_with_the_date_row(self):
        for rel in self.REGISTERS:
            with self.subTest(template=rel):
                text = (self.ROOT / rel).read_text(encoding="utf-8")
                self.assertIn("data-range-select", text)
                self.assertIn("data-custom-range", text)
                self.assertIn("name=\"date_from\"", text)
                self.assertIn("name=\"date_to\"", text)
                self.assertIn("is-disabled", text)
                self.assertIn("js/reports_filters.js", text)


class HubIconTests(unittest.TestCase):
    """Every hub card paints a sprite `<use>` reference.

    A glyph that no loaded sprite defines renders as an empty slot, which is
    exactly how five hub cards lost their icons before 2026-11-02: the cards
    asked for `k-*` glyphs while the hub pages never loaded `kpi-icons.js`.
    """

    ROOT = Path(__file__).resolve().parents[2]

    def test_every_hub_card_icon_exists_in_a_sprite(self):
        sprites = "".join(
            (self.ROOT / rel).read_text(encoding="utf-8")
            for rel in ("static/js/action-icons.js", "static/js/nav-icons.js",
                        "static/js/kpi-icons.js")
        )
        for group in rs.HUB_GROUPS:
            for card in group["cards"]:
                with self.subTest(icon=card["icon"]):
                    self.assertIn("'%s'" % card["icon"], sprites)

    def test_hub_pages_load_the_kpi_sprite_before_the_body(self):
        for rel in ("Templates/Admin Dashboards/admin_reports_hub.html",
                    "Templates/Staff Dashboards/staff_reports_hub.html"):
            with self.subTest(template=rel):
                text = (self.ROOT / rel).read_text(encoding="utf-8")
                self.assertIn("kpi-icons.js", text)
                self.assertLess(text.index("kpi-icons.js"), text.index("</head>"))

    def test_dossier_pages_load_the_sprite_for_their_header_icon(self):
        """The dossier header paints `dossier.icon` (`k-pr`, `k-iar`, …).

        Without kpi-icons.js the `<use>` resolves to nothing and the rounded
        icon slot renders as an empty box.
        """
        for rel in ("Templates/Admin Dashboards/admin_reports_record.html",
                    "Templates/Staff Dashboards/staff_reports_record.html"):
            with self.subTest(template=rel):
                text = (self.ROOT / rel).read_text(encoding="utf-8")
                self.assertIn("dossier.icon", text)
                self.assertIn("kpi-icons.js", text)
                self.assertLess(text.index("kpi-icons.js"), text.index("</head>"))


class StickyScrollContractTests(unittest.TestCase):
    """The header sticks to the page while the ONLY horizontal bar sits above it.

    A scrollable wrapper would become the sticky ancestor and bury the page
    sticky, so the wrapper must clip (`overflow-x: clip`) and the script must
    pan the table with a transform. Undo either half and the header stops
    following the scroll.
    """

    ROOT = Path(__file__).resolve().parents[2]

    def test_extra_stylesheet_owns_the_clip_and_sticky_rules(self):
        css = (self.ROOT / "static/css/reports_extra.css").read_text(encoding="utf-8")
        self.assertIn("overflow-x: clip", css)
        self.assertIn(".rpt-table-card thead th", css)
        self.assertIn(".dossier-card.is-scroll thead th", css)
        self.assertIn(".compare-modal-body thead th", css)
        self.assertIn("@supports not (overflow: clip)", css)

    def test_scroll_script_pans_with_transform_and_keeps_a_fallback(self):
        js = (self.ROOT / "static/js/reports_table_scroll.js").read_text(encoding="utf-8")
        self.assertIn("translateX(-", js)
        self.assertIn("overflowX === 'clip'", js)
        self.assertIn("--rpt-sticky-top", js)
        self.assertIn("wrap.scrollLeft", js)

    def test_table_pages_carry_mirror_wrapper_and_script(self):
        pages = ("Templates/Admin Dashboards/admin_reports_register.html",
                 "Templates/Admin Dashboards/admin_reports_comparative.html",
                 "Templates/Admin Dashboards/admin_reports_record.html",
                 "Templates/Staff Dashboards/staff_reports_register.html",
                 "Templates/Staff Dashboards/staff_reports_comparative.html",
                 "Templates/Staff Dashboards/staff_reports_record.html")
        for rel in pages:
            with self.subTest(template=rel):
                text = (self.ROOT / rel).read_text(encoding="utf-8")
                self.assertIn("data-rpt-scroll-mirror", text)
                self.assertIn("data-rpt-scroll>", text)
                self.assertIn("reports_table_scroll.js", text)
                self.assertIn("reports_extra.css", text)

    def test_compare_partial_uses_the_same_scroll_contract(self):
        text = (self.ROOT / "Templates/_reports_compare_body.html").read_text(encoding="utf-8")
        self.assertIn("data-rpt-scroll-mirror", text)
        self.assertIn("data-rpt-scroll>", text)
        self.assertIn("rpt-table-scroll", text)


class DeliveryRegisterTests(unittest.TestCase):
    """The Delivery Receipt register (added 2026-11-29 at the owner's request).

    It reports each receipt's OWN numbers: accepted/refused are blank until an
    IAR inspects that receipt, so the register uses `int_opt` (None -> em dash)
    instead of the plain `int` format that would print a false 0.
    """

    ROOT = Path(__file__).resolve().parents[2]

    def test_the_spec_is_date_bound_and_status_filtered(self):
        spec = rs.REPORT_SPECS["delivery"]
        self.assertEqual(spec["date_field"], "delivery_date")
        flt = spec["filters"][0]
        self.assertEqual(flt["name"], "status_filter")
        self.assertEqual(set(flt["choices"]),
                         {"All", "Pending", "Received", "Cancelled"})

    def test_accepted_and_refused_are_optional_integers(self):
        columns = {c["key"]: c for c in rs.REPORT_SPECS["delivery"]["columns"]}
        self.assertEqual(columns["dr_accepted"]["fmt"], "int_opt")
        self.assertEqual(columns["dr_refused"]["fmt"], "int_opt")
        # Requested/delivered always carry a number for a stored receipt.
        self.assertEqual(columns["dr_requested"]["fmt"], "int")
        self.assertEqual(columns["dr_delivered"]["fmt"], "int")

    def test_totals_sum_only_rows_that_carry_a_verdict(self):
        totals = rs.build_totals(
            [{"dr_delivered": 5, "dr_accepted": 4},
             {"dr_delivered": 2, "dr_accepted": None}],
            rs.REPORT_SPECS["delivery"])
        by_key = {t["key"]: t["value"] for t in totals}
        self.assertEqual(by_key["dr_delivered"], 7)
        self.assertEqual(by_key["dr_accepted"], 4)

    def test_hub_places_it_between_pr_and_iar(self):
        registers = [c["kind"] for c in rs.HUB_GROUPS[0]["cards"]]
        self.assertEqual(registers[:3], ["pr", "delivery", "iar"])

    def test_csv_writes_a_blank_cell_while_pending(self):
        from core import report_csv
        self.assertEqual(report_csv._format(None, "int_opt"), "")
        self.assertEqual(report_csv._format(3, "int_opt"), "3")

    def test_both_sheets_and_the_print_sheet_render_the_dash(self):
        for rel in ("Templates/Admin Dashboards/admin_reports_register.html",
                    "Templates/Staff Dashboards/staff_reports_register.html",
                    "Templates/reports_register_print.html"):
            with self.subTest(template=rel):
                text = (self.ROOT / rel).read_text(encoding="utf-8")
                self.assertIn("int_opt", text)
                self.assertIn("is not none else '—'", text)

    def test_the_context_reads_the_delivery_receipt_feed(self):
        app = (self.ROOT / "App.py").read_text(encoding="utf-8")
        self.assertIn('elif kind == "delivery":', app)
        self.assertIn("get_all_delivery_receipts(\n                search_query=search", app)
        self.assertIn('"delivery": "iar"', app)


class ReportResumeTests(unittest.TestCase):
    """The Reports nav resumes the last report screen; `?menu=1` is the menu.

    Resuming a print sheet or the compare fragment would either leave the
    user on paper or bounce straight back, so those are refused.
    """

    @classmethod
    def setUpClass(cls):
        import App  # noqa: WPS433
        cls.resume = staticmethod(App._safe_report_resume)

    def test_register_urls_with_filters_resume(self):
        for url in ("/reports/pr?range=all",
                    "/reports/stock-movement?range=this_month&search=x",
                    "/admin/reports/comparative",
                    "/reports/record?q=PR-049"):
            with self.subTest(url=url):
                self.assertEqual(self.resume(url), url)

    def test_never_resumes_the_hub_print_sheets_or_fragments(self):
        for bad in ("/reports", "/reports/", "/admin/reports/",
                    "/reports/pr/print", "/reports/comparative/print",
                    "/reports/comparative/compare?ids=1,2",
                    "/reports/../logout", "https://example.com/reports/pr",
                    "", None):
            with self.subTest(target=bad):
                self.assertIsNone(self.resume(bad))


if __name__ == "__main__":
    unittest.main()
