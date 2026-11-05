"""Screen-pagination contract (core/pagination.py + Templates/_pager.html).

The queries stay filter-complete on purpose: KPI strips, totals and print
sheets sum the full set, and only the rendered slice is paged. These tests lock
the slicing, the clamp behaviour and the filter-preserving links.
"""

import sys
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from flask import Flask

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.pagination import DEFAULT_PER_PAGE, PER_PAGE_OPTIONS, paginate  # noqa: E402


def _boot():
    app = Flask(__name__)
    app.secret_key = "test"
    return app


class PaginateTests(unittest.TestCase):
    def setUp(self):
        self.app = _boot()

    def run_paginate(self, items, url="/pr"):
        with self.app.test_request_context(url):
            return paginate(items)

    def test_empty_list_reports_zero(self):
        rows, pager = self.run_paginate([])
        self.assertEqual(rows, [])
        self.assertEqual(pager["total"], 0)
        self.assertEqual(pager["start"], 0)
        self.assertEqual(pager["end"], 0)
        self.assertEqual(pager["pages"], 1)
        self.assertFalse(pager["has_prev"])
        self.assertFalse(pager["has_next"])

    def test_default_first_page(self):
        rows, pager = self.run_paginate(range(120))
        self.assertEqual(rows, list(range(50)))
        self.assertEqual(pager["per_page"], DEFAULT_PER_PAGE)
        self.assertEqual(pager["pages"], 3)
        self.assertEqual((pager["start"], pager["end"]), (1, 50))
        self.assertFalse(pager["has_prev"])
        self.assertTrue(pager["has_next"])

    def test_last_page_is_partial(self):
        rows, pager = self.run_paginate(range(120), "/pr?page=3")
        self.assertEqual(rows, list(range(100, 120)))
        self.assertEqual((pager["start"], pager["end"]), (101, 120))
        self.assertTrue(pager["has_prev"])
        self.assertFalse(pager["has_next"])

    def test_page_is_clamped_to_bounds(self):
        _, high = self.run_paginate(range(120), "/pr?page=99")
        self.assertEqual(high["page"], 3)
        _, low = self.run_paginate(range(120), "/pr?page=0")
        self.assertEqual(low["page"], 1)
        _, junk = self.run_paginate(range(120), "/pr?page=abc")
        self.assertEqual(junk["page"], 1)

    def test_per_page_accepts_only_known_sizes(self):
        for size in PER_PAGE_OPTIONS:
            _, pager = self.run_paginate(range(200), f"/pr?per_page={size}")
            self.assertEqual(pager["per_page"], size)
            self.assertEqual(len(self.run_paginate(range(200), f"/pr?per_page={size}")[0]), size)
        for bad in ("999", "abc", "-1", ""):
            _, pager = self.run_paginate(range(200), f"/pr?per_page={bad}")
            self.assertEqual(pager["per_page"], DEFAULT_PER_PAGE)

    def test_per_page_zero_means_all(self):
        items = list(range(120))
        rows, pager = self.run_paginate(items, "/pr?per_page=0&page=2")
        self.assertEqual(rows, items)
        self.assertEqual(pager["per_page"], 0)
        self.assertEqual(pager["pages"], 1)
        self.assertEqual(pager["page"], 1)
        self.assertFalse(pager["has_next"])

    def test_links_keep_every_filter(self):
        _, pager = self.run_paginate(
            range(120), "/pr?search=bottle&status_filter=Pending&per_page=25&page=2"
        )
        nxt = parse_qs(urlsplit(pager["next_url"]).query)
        self.assertEqual(nxt["search"], ["bottle"])
        self.assertEqual(nxt["status_filter"], ["Pending"])
        self.assertEqual(nxt["per_page"], ["25"])
        self.assertEqual(nxt["page"], ["3"])
        prev = parse_qs(urlsplit(pager["prev_url"]).query)
        self.assertNotIn("page", prev)      # page 1 is the implied default
        self.assertEqual(prev["search"], ["bottle"])

    def test_first_page_link_drops_the_page_argument(self):
        _, pager = self.run_paginate(range(120), "/pr?page=2")
        self.assertNotIn("page", parse_qs(urlsplit(pager["prev_url"]).query))

    def test_size_options_round_trip(self):
        _, pager = self.run_paginate(range(120), "/pr?search=x&per_page=25&page=2")
        by_label = {opt["label"]: opt for opt in pager["size_options"]}
        self.assertEqual(list(by_label), ["25", "50", "100", "All"])
        self.assertTrue(by_label["25"]["current"])
        self.assertFalse(by_label["50"]["current"])

        default_qs = parse_qs(urlsplit(by_label["50"]["url"]).query)
        self.assertNotIn("per_page", default_qs)      # default is implied
        self.assertNotIn("page", default_qs)
        self.assertEqual(default_qs["search"], ["x"])

        all_qs = parse_qs(urlsplit(by_label["All"]["url"]).query)
        self.assertEqual(all_qs["per_page"], ["0"])

    def test_page_links_window_around_current(self):
        _, pager = self.run_paginate(range(1000), "/pr?per_page=25&page=10")
        numbers = [link["n"] for link in pager["links"]]
        self.assertIn(10, numbers)
        self.assertEqual(numbers, list(range(8, 13)))
        self.assertEqual(len([l for l in pager["links"] if l["current"]]), 1)

    def test_badge_total_matches_full_set_not_page(self):
        _, pager = self.run_paginate(range(83), "/reports/stock-movement?per_page=25&page=3")
        self.assertEqual(pager["total"], 83)
        self.assertEqual((pager["start"], pager["end"]), (51, 75))


if __name__ == "__main__":
    unittest.main()
