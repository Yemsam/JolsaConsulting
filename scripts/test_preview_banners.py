"""Tests for per-scholarship preview banners (Phase 4)."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import generate_preview_banners as banners  # noqa: E402
import site_template  # noqa: E402

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False


def listings():
    return json.loads((ROOT / "scholarships.json").read_text())["scholarships"]


class BannerTextTests(unittest.TestCase):
    def test_stipendium_not_fully_funded_and_two_deadlines(self):
        s = next(x for x in listings() if x["slug"].startswith("stipendium-"))
        t = banners.banner_text(s)
        self.assertEqual(t["funding"], "Tuition + Stipend")
        self.assertIn("15 Jan 2027", t["deadline_line"])
        self.assertIn("28 Dec 2026", t["deadline_note"])

    def test_closed_listings_say_closed(self):
        for s in listings():
            if s["status"] == "closed":
                t = banners.banner_text(s)
                self.assertTrue(t["deadline_line"].startswith("CLOSED"), s["slug"])


@unittest.skipUnless(HAS_PIL, "Pillow not installed")
class BannerFileTests(unittest.TestCase):
    def test_every_listing_has_1200x630_banner_referenced_by_page(self):
        for s in listings():
            png = ROOT / "img" / "scholarships" / f"{s['slug']}.png"
            self.assertTrue(png.exists(), png)
            with Image.open(png) as im:
                self.assertEqual(im.size, (1200, 630), png)
            self.assertLess(png.stat().st_size, 300 * 1024, png)
            page = (ROOT / f"scholarship-{s['slug']}.html").read_text()
            url = f"https://jolsaconsulting.com/img/scholarships/{s['slug']}.png"
            self.assertIn(f'property="og:image" content="{url}"', page)
            self.assertIn(f'name="twitter:image" content="{url}"', page)

    def test_photo_sources_and_credits_documented(self):
        credits = (ROOT / "automation" / "banner-credits.md").read_text()
        for s in listings():
            self.assertIn(s["slug"], banners.PHOTO_SOURCES)
            self.assertIn("commons.wikimedia.org", credits)
        for slug in banners.PHOTO_SOURCES:
            self.assertIn(slug.split("-")[0], credits.lower())

    def test_template_uses_banner_with_generic_fallback(self):
        s = listings()[0]
        self.assertTrue(
            site_template.scholarship_og_image(s["slug"]).endswith(
                f"/img/scholarships/{s['slug']}.png"))
        self.assertEqual(
            site_template.scholarship_og_image("no-such-slug"),
            "https://jolsaconsulting.com/img/jolsa-consulting-banner.png")


if __name__ == "__main__":
    unittest.main()
