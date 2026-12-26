import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import expire_scholarships as expiry
import generate_whatsapp_posts as whatsapp
from site_template import render_scholarship_card, render_scholarship_detail_page

TODAY = date(2026, 12, 26)


def listing(slug, deadline, status, eligible="Nigeria, Ghana, Kenya"):
    return {"slug": slug, "title": f"{slug} Scholarship", "level": ["Masters"],
            "country": "Germany", "eligible_countries": eligible,
            "funding_type": "Fully Funded", "deadline": deadline,
            "date_posted": "2026-12-26", "status": status,
            "summary": "A summary.", "meta_description": "Meta.",
            "funder": "Example", "official_url": "https://example.edu/"}


class WhatsAppTests(unittest.TestCase):
    def test_post_contains_eligible_countries_and_url(self):
        post = whatsapp.render_post(listing("example", "2027-01-15", "closing"))
        self.assertIn("Eligible countries: Nigeria, Ghana, Kenya", post)
        self.assertIn("https://jolsaconsulting.com/scholarship-example.html", post)
        self.assertIn("15 January 2027", post)

    def test_closing_soon_window_and_order(self):
        items = [listing("later", "2027-01-08", "closing"),
                 listing("soon", "2027-01-01", "closing"),
                 listing("far", "2027-03-01", "open"),
                 listing("done", "2027-01-02", "closed")]
        self.assertEqual([s["slug"] for s in whatsapp.closing_soon(items, TODAY)],
                         ["soon", "later"])
        self.assertIn("No listed scholarships close",
                      whatsapp.render_closing_soon([], TODAY))

    def test_generate_is_idempotent_and_removes_stale(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = {"scholarships": [listing("open-one", "2027-01-05", "closing"),
                                     listing("closed-one", "2026-10-01", "closed")]}
            (root / "scholarships.json").write_text(json.dumps(data), encoding="utf-8")
            first = whatsapp.generate(root=root, today=TODAY)
            second = whatsapp.generate(root=root, today=TODAY)
            self.assertEqual(sorted(first), sorted(second))
            names = sorted(p.name for p in (root / "automation" / "whatsapp").glob("*.txt"))
            self.assertEqual(names, ["closing-soon.txt", "open-one.txt"])


class ExpiryTests(unittest.TestCase):
    def test_status_transitions(self):
        items = [listing("past", "2026-12-20", "closing"),
                 listing("within", "2027-01-05", "open"),
                 listing("today", "2026-12-26", "open"),
                 listing("far", "2027-06-01", "open"),
                 listing("already", "2026-10-01", "closed")]
        changes = dict((slug, new) for slug, _old, new in expiry.expire(items, TODAY))
        self.assertEqual(changes, {"past": "closed", "within": "closing",
                                   "today": "closing"})

    def test_dry_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = {"scholarships": [listing("past", "2026-12-20", "open")]}
            path = root / "scholarships.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            before = path.read_text(encoding="utf-8")
            changes = expiry.main(root=root, today=TODAY, dry_run=True)
            self.assertEqual(len(changes), 1)
            self.assertEqual(path.read_text(encoding="utf-8"), before)


class TemplateTests(unittest.TestCase):
    def test_card_and_detail_show_eligible_countries(self):
        s = listing("example", "2027-01-15", "closing")
        s["last_verified"] = "2026-12-26"
        card = render_scholarship_card(s)
        self.assertIn("Eligible: <strong>Nigeria, Ghana, Kenya</strong>", card)
        page = render_scholarship_detail_page(s, "<p>Body</p>")
        self.assertIn("Eligible Countries", page)
        self.assertIn("Nigeria, Ghana, Kenya", page)
        self.assertIn("Last Verified", page)

    def test_long_eligible_list_truncated_on_card_only(self):
        s = listing("example", "2027-01-15", "closing",
                    eligible=", ".join(["Nigeria"] * 40))
        self.assertIn("…", render_scholarship_card(s))
        self.assertNotIn("…", render_scholarship_detail_page(s, "<p>x</p>")
                         .split("Eligible Countries")[1].split("</div>")[0])


if __name__ == "__main__":
    unittest.main()
