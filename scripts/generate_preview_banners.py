#!/usr/bin/env python3
"""Generate per-scholarship link-preview banners (1200x630 PNG).

WhatsApp (and other apps) build the designed card that follows a shared
link from the page's Open Graph tags, especially ``og:image``. Each
scholarship detail page points ``og:image`` at
``img/scholarships/<slug>.png`` when that file exists (see
``scripts/site_template.py``); this script creates those files from
``scholarships.json`` so every listing gets its own preview design instead
of the generic site banner.

Banners are drawn programmatically with Pillow so the text is exact.
Design follows the site palette in ``css/styles.css`` (navy #071426 /
#0d2138, gold #c9a24d, cream #fbf8f1) and its Inter + Playfair Display
pairing; if those fonts are not installed locally, Liberation Sans/Serif
(or DejaVu) are used as metric-compatible stand-ins.

Run:  python3 scripts/generate_preview_banners.py [--check]
      --check  verify every listing has a 1200x630 banner; write nothing.

Requires Pillow:  pip install Pillow
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "img" / "scholarships"
WIDTH, HEIGHT = 1200, 630

NAVY = (7, 20, 38)        # #071426
NAVY_2 = (13, 33, 56)     # #0d2138
GOLD = (201, 162, 77)     # #c9a24d
CREAM = (251, 248, 241)   # #fbf8f1
MUTED = (176, 188, 204)
CLOSED_RED = (176, 84, 72)

# Short display names / extra deadline notes that do not fit the generic
# fields. Keyed by slug; everything else comes from scholarships.json.
OVERRIDES = {
    "stipendium-hungaricum-scholarship-2027": {
        "name": "Stipendium Hungaricum",
        "subtitle": "Scholarship 2027/2028",
        "deadline_note": "Nigerian documents due 28 Dec 2026",
    },
    "chevening-scholarship-2027": {
        "name": "Chevening Scholarship",
        "subtitle": "2027 intake",
    },
    "gates-cambridge-scholarship-2027": {
        "name": "Gates Cambridge Scholarship",
        "subtitle": "2027/28 intake",
        "deadline_note": "Some courses close 6 Jan 2027",
    },
    "daad-scholarship-2027-germany-masters": {
        "name": "DAAD Scholarship",
        "subtitle": "2027 intake",
    },
    "dartmouth-college-king-scholarship-in-united-states-2027-fully-funded": {
        "name": "Dartmouth King Scholars",
        "subtitle": "Program 2027",
    },
}

LEVEL_LABELS = {
    "Undergraduate": "Bachelor's",
    "Masters": "Master's",
    "PhD": "PhD",
    "Fellowships": "Fellowship",
}

FONT_CANDIDATES = {
    "serif_bold": [
        "/usr/share/fonts/truetype/playfair/PlayfairDisplay-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    ],
    "sans": [
        "/usr/share/fonts/truetype/inter/Inter-Regular.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ],
    "sans_bold": [
        "/usr/share/fonts/truetype/inter/Inter-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
}


def _font(kind, size):
    from PIL import ImageFont

    for path in FONT_CANDIDATES[kind]:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _fmt_deadline(iso):
    return date.fromisoformat(iso).strftime("%d %b %Y").lstrip("0")


def banner_text(s):
    """Exact strings drawn on a listing's banner (also used by tests)."""
    o = OVERRIDES.get(s["slug"], {})
    name = o.get("name") or s["title"].split("(")[0].strip()
    closed = s.get("status") == "closed"
    if closed:
        deadline_line = f"CLOSED — deadline was {_fmt_deadline(s['deadline'])}"
    elif o.get("deadline_note") and s["slug"].startswith("gates-"):
        deadline_line = o["deadline_note"]
    else:
        deadline_line = f"Deadline: {_fmt_deadline(s['deadline'])}"
    return {
        "name": name,
        "subtitle": o.get("subtitle", ""),
        "funding": s["funding_type"],
        "country": s["country"],
        "level": "  ·  ".join(LEVEL_LABELS.get(l, l) for l in s["level"]),
        "deadline_line": deadline_line,
        "deadline_note": o.get("deadline_note", "") if not closed else "",
        "closed": closed,
    }


def _wrap(draw, text, font, max_width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if draw.textlength(trial, font=font) <= max_width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def render_banner(s):
    from PIL import Image, ImageDraw

    t = banner_text(s)
    img = Image.new("RGB", (WIDTH, HEIGHT), NAVY)
    d = ImageDraw.Draw(img)
    # Subtle decoration: concentric rings clipped at the top-right corner.
    for r in (340, 260, 180):
        d.ellipse([WIDTH - r, -r, WIDTH + r, r], outline=NAVY_2, width=26)
    d.rectangle([0, 0, 14, HEIGHT], fill=GOLD)
    # Thin gold frame inset.
    d.rectangle([34, 34, WIDTH - 35, HEIGHT - 35], outline=(90, 74, 40), width=2)

    x = 84
    # Eyebrow
    d.text((x, 72), "JOLSA  CONSULTING  ·  SCHOLARSHIPS",
           font=_font("sans_bold", 27), fill=GOLD)
    d.rectangle([x, 122, x + 96, 127], fill=GOLD)

    # Scholarship name (serif, echoes Playfair Display headings)
    y = 152
    for line in _wrap(d, t["name"], _font("serif_bold", 76), 980):
        d.text((x, y), line, font=_font("serif_bold", 76), fill=CREAM)
        y += 92
    if t["subtitle"]:
        d.text((x, y + 2), t["subtitle"], font=_font("sans", 38), fill=MUTED)
        y += 58

    # Funding pill
    pill_y = max(y + 22, 376)
    label = t["funding"].upper()
    f_pill = _font("sans_bold", 30)
    pill_w = int(d.textlength(label, font=f_pill)) + 48
    pill_fill = CLOSED_RED if t["closed"] else GOLD
    d.rounded_rectangle([x, pill_y, x + pill_w, pill_y + 56],
                        radius=28, fill=pill_fill)
    d.text((x + 24, pill_y + 11), label, font=f_pill, fill=NAVY)

    # Country · level
    d.text((x, pill_y + 78), f"{t['country']}   ·   {t['level']}",
           font=_font("sans", 36), fill=CREAM)

    # Deadline block, bottom-left; footer bottom-right.
    d.text((x, HEIGHT - 116), t["deadline_line"],
           font=_font("sans_bold", 36),
           fill=CLOSED_RED if t["closed"] else GOLD)
    if t["deadline_note"] and not t["deadline_line"].startswith("Some courses"):
        d.text((x, HEIGHT - 72), t["deadline_note"],
               font=_font("sans", 30), fill=MUTED)
    footer = "jolsaconsulting.com"
    f_foot = _font("sans_bold", 30)
    d.text((WIDTH - 84 - d.textlength(footer, font=f_foot), HEIGHT - 72),
           footer, font=f_foot, fill=MUTED)
    return img


def load_listings():
    data = json.loads((ROOT / "scholarships.json").read_text())
    return data["scholarships"]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true",
                    help="verify banners exist at 1200x630; write nothing")
    args = ap.parse_args(argv)

    try:
        from PIL import Image
    except ImportError:
        print("Pillow is required: pip install Pillow", file=sys.stderr)
        return 2

    listings = load_listings()
    problems = []
    for s in listings:
        path = OUT_DIR / f"{s['slug']}.png"
        if args.check:
            if not path.exists():
                problems.append(f"missing {path.relative_to(ROOT)}")
                continue
            with Image.open(path) as im:
                if im.size != (WIDTH, HEIGHT):
                    problems.append(f"{path.name}: {im.size}, want {(WIDTH, HEIGHT)}")
            continue
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        render_banner(s).save(path, "PNG", optimize=True)
        print(f"wrote {path.relative_to(ROOT)} ({path.stat().st_size // 1024} KB)")

    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    if args.check:
        print(f"OK: {len(listings)} banners present at {WIDTH}x{HEIGHT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
