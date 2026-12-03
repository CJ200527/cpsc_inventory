"""The official Purchase Request paper sheet (Templates/pr_print.html).

Two things this file guards, both learned the hard way:
  * the form heading is the real document name — "Purchase Request". It once
    rendered as "Purchased Request" on the printed sheet an instructor reads,
    and no test caught it;
  * the sheet stays a PAPER document — no dark-theme layer, no sprite scripts,
    no sidebar — because print must always be ink on white and a <use>
    reference on paper prints as an empty slot.
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHEET = ROOT / "Templates" / "pr_print.html"


class PrPrintHeadingTests(unittest.TestCase):
    def setUp(self):
        self.data = SHEET.read_bytes()
        self.text = self.data.decode("utf-8")

    def test_form_heading_reads_purchase_request(self):
        self.assertIn('<div class="form-title">Purchase Request</div>', self.text)
        self.assertNotIn("Purchased Request", self.text)

    def test_page_title_follows_the_pr_number(self):
        self.assertIn("<title>Purchase Request {{ header.pr_number }} - Print</title>",
                      self.text)

    def test_official_header_block_and_signatory_stay(self):
        for phrase in ("CAMIGUIN POLYTECHNIC STATE COLLEGE",
                       "PRODUCTION OFFICE",
                       "ROLAND L. VIOS",
                       "Director of Production"):
            self.assertIn(phrase, self.text)


class PrPrintPaperRulesTests(unittest.TestCase):
    def setUp(self):
        self.text = SHEET.read_text(encoding="utf-8")

    def test_screen_toolbar_is_hidden_on_paper(self):
        self.assertIn(".screen-bar { display: none !important; }", self.text)
        self.assertIn("class=\"screen-bar\"", self.text)

    def test_no_theme_or_sprite_wiring_on_the_sheet(self):
        for banned in ("dark-theme.css", "glass-theme.css", "action-icons.js",
                       "nav-icons.js", "kpi-icons.js", "theme.js"):
            self.assertNotIn(banned, self.text)

    def test_the_sheet_is_crlf(self):
        data = SHEET.read_bytes()
        self.assertEqual(data.count(b"\r\n"), data.count(b"\n"),
                         "mixed line endings")


if __name__ == "__main__":
    unittest.main()
