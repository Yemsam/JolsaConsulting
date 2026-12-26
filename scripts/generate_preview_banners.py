#!/usr/bin/env python3
"""Generate per-scholarship link-preview banners (1200x630 PNG).

WhatsApp (and other apps) build the designed card that follows a shared
link from the page's Open Graph tags, especially ``og:image``. Each
scholarship detail page points ``og:image`` at
``img/scholarships/<slug>.png`` when that file exists (see
``scripts/site_template.py``); this script creates those files from
``scholarships.json`` so every listing gets its own preview design instead
of the generic site banner.

Banners are photo-led (Bright Scholarship / OpportunityDeck style): a real
host-country/campus photo fills the card, with a navy gradient panel on the
left carrying the exact text, drawn programmatically with Pillow so nothing
is garbled. Design follows the site palette in ``css/styles.css`` (navy
#071426 / #0d2138, gold #c9a24d, cream #fbf8f1) and its Inter + Playfair
Display pairing; if those fonts are not installed locally, Liberation
Sans/Serif (or DejaVu) are used as metric-compatible stand-ins.

Photos live in ``automation/banner-photos/<slug>.jpg`` and are NOT committed
(binary); ``--fetch-photos`` downloads them from Wikimedia Commons using the
documented sources in PHOTO_SOURCES below (see automation/banner-credits.md
for photographer/license per photo). If a listing has no photo, the plain
navy design is rendered instead, so the script never fails for a new listing.

Run:  python3 scripts/generate_preview_banners.py [--fetch-photos] [--check]
      --fetch-photos  download missing source photos from Wikimedia Commons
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
PHOTO_DIR = ROOT / "automation" / "banner-photos"
WIDTH, HEIGHT = 1200, 630

# Source photos (Wikimedia Commons; licenses/credits in
# automation/banner-credits.md). "file" is the Commons file name, fetched via
# Special:FilePath; "focal" is the (x, y) crop centre as fractions, chosen so
# the landmark stays visible right of the navy text panel.
PHOTO_SOURCES = {
    "stipendium-hungaricum-scholarship-2027": {
        "file": "Budapest_masimov_(2).jpg", "focal": (0.62, 0.42)},
    "dartmouth-college-king-scholarship-in-united-states-2027-fully-funded": {
        "file": "Dartmouth_College_campus_2007-06-23_Dartmouth_Hall_02.JPG",
        "focal": (0.58, 0.42)},
    "gates-cambridge-scholarship-2027": {
        "file": "An_iconic_view_of_Cambridge_-_geograph.org.uk_-_4567857.jpg",
        "focal": (0.55, 0.40)},
    "chevening-scholarship-2027": {
        "file": "Palace_of_Westminster_-_17_May_2026.jpg", "focal": (0.45, 0.38)},
    "daad-scholarship-2027-germany-masters": {
        "file": "Berlin-Brandenburg_Gate_overview.jpg", "focal": (0.55, 0.42)},
}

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


def _cover_crop(photo, focal):
    """Resize/crop a photo to fill WIDTHxHEIGHT around the focal point."""
    from PIL import Image

    scale = max(WIDTH / photo.width, HEIGHT / photo.height)
    resized = photo.resize(
        (round(photo.width * scale), round(photo.height * scale)),
        Image.LANCZOS)
    cx, cy = focal[0] * resized.width, focal[1] * resized.height
    left = min(max(int(cx - WIDTH / 2), 0), resized.width - WIDTH)
    top = min(max(int(cy - HEIGHT / 2), 0), resized.height - HEIGHT)
    return resized.crop((left, top, left + WIDTH, top + HEIGHT))


def render_photo_banner(s, photo_path):
    """Photo-led banner: full-bleed photo, navy gradient text panel left."""
    from PIL import Image, ImageDraw, ImageEnhance

    t = banner_text(s)
    with Image.open(photo_path) as raw:
        img = _cover_crop(raw.convert("RGB"),
                          PHOTO_SOURCES.get(s["slug"], {}).get(
                              "focal", (0.5, 0.5)))
    if t["closed"]:
        img = ImageEnhance.Color(img).enhance(0.55)
    # Navy gradient panel: near-opaque at left, fading out by x=880, plus a
    # soft bottom shade so the footer stays legible over the photo.
    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for x in range(980):
        alpha = int(250 * (1 - (x / 980) ** 2.2))
        od.line([(x, 0), (x, HEIGHT)], fill=NAVY + (alpha,))
    for y in range(HEIGHT - 130, HEIGHT):
        alpha = int(215 * (y - (HEIGHT - 130)) / 130)
        od.line([(0, y), (WIDTH, y)], fill=NAVY + (alpha,))
    # Backing panel behind the deadline block for legibility over bright
    # photo areas (white buildings, pale sky, plaza).
    od.rounded_rectangle([48, HEIGHT - 140, 820, HEIGHT - 26], radius=18,
                         fill=NAVY + (208,))
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 14, HEIGHT], fill=GOLD)

    x, max_w = 72, 640
    d.text((x, 54), "JOLSA  CONSULTING  ·  SCHOLARSHIPS",
           font=_font("sans_bold", 25), fill=GOLD)
    d.rectangle([x, 100, x + 96, 105], fill=GOLD)

    y = 126
    for line in _wrap(d, t["name"], _font("serif_bold", 66), max_w):
        d.text((x, y), line, font=_font("serif_bold", 66), fill=CREAM)
        y += 80
    if t["subtitle"]:
        d.text((x, y), t["subtitle"], font=_font("sans", 36), fill=MUTED)
        y += 54

    pill_y = max(y + 18, 348)
    label = t["funding"].upper()
    f_pill = _font("sans_bold", 29)
    pill_w = int(d.textlength(label, font=f_pill)) + 46
    d.rounded_rectangle([x, pill_y, x + pill_w, pill_y + 54],
                        radius=27, fill=CLOSED_RED if t["closed"] else GOLD)
    d.text((x + 23, pill_y + 10), label, font=f_pill, fill=CREAM if t["closed"] else NAVY)

    d.text((x, pill_y + 74), f"{t['country']}   ·   {t['level']}",
           font=_font("sans", 34), fill=CREAM)
    d.text((x, HEIGHT - 122), t["deadline_line"],
           font=_font("sans_bold", 35),
           fill=(240, 150, 138) if t["closed"] else GOLD)
    note = t["deadline_note"]
    if note and not t["deadline_line"].startswith("Some courses"):
        d.text((x, HEIGHT - 76), note, font=_font("sans", 29), fill=MUTED)
    footer = "jolsaconsulting.com"
    f_foot = _font("sans_bold", 29)
    d.text((WIDTH - 48 - d.textlength(footer, font=f_foot), HEIGHT - 66),
           footer, font=f_foot, fill=CREAM)

    if t["closed"]:
        stamp = Image.new("RGBA", (300, 92), (0, 0, 0, 0))
        sd = ImageDraw.Draw(stamp)
        sd.rounded_rectangle([4, 4, 296, 88], radius=14,
                             outline=(240, 150, 138, 255), width=6)
        f_stamp = _font("sans_bold", 52)
        sd.text(((300 - sd.textlength("CLOSED", font=f_stamp)) / 2, 16),
                "CLOSED", font=f_stamp, fill=(240, 150, 138, 255))
        img.paste(stamp.rotate(10, expand=True, resample=Image.BICUBIC),
                  (WIDTH - 360, 44), stamp.rotate(10, expand=True,
                                                  resample=Image.BICUBIC))
    return img


def render_banner(s):
    photo = PHOTO_DIR / f"{s['slug']}.jpg"
    if photo.exists():
        return render_photo_banner(s, photo)
    return render_navy_banner(s)


def render_navy_banner(s):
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


def fetch_photos(listings):
    """Download missing source photos from Wikimedia Commons (1600px)."""
    import urllib.parse
    import urllib.request

    PHOTO_DIR.mkdir(parents=True, exist_ok=True)
    for s in listings:
        src = PHOTO_SOURCES.get(s["slug"])
        dest = PHOTO_DIR / f"{s['slug']}.jpg"
        if not src or dest.exists():
            continue
        url = ("https://commons.wikimedia.org/wiki/Special:FilePath/"
               + urllib.parse.quote(src["file"]) + "?width=1600")
        req = urllib.request.Request(
            url, headers={"User-Agent": "JolsaConsulting banner generator"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            dest.write_bytes(resp.read())
        print(f"fetched {dest.relative_to(ROOT)}")


def load_listings():
    data = json.loads((ROOT / "scholarships.json").read_text())
    return data["scholarships"]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true",
                    help="verify banners exist at 1200x630; write nothing")
    ap.add_argument("--fetch-photos", action="store_true",
                    help="download missing source photos from Wikimedia Commons")
    args = ap.parse_args(argv)

    try:
        from PIL import Image
    except ImportError:
        print("Pillow is required: pip install Pillow", file=sys.stderr)
        return 2

    listings = load_listings()
    if args.fetch_photos and not args.check:
        fetch_photos(listings)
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
        # Quantize: photo PNGs are ~1 MB unquantized; 192 colours keeps the
        # card crisp at preview size while staying WhatsApp-friendly.
        render_banner(s).quantize(colors=192).save(path, "PNG", optimize=True)
        print(f"wrote {path.relative_to(ROOT)} ({path.stat().st_size // 1024} KB)")

    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    if args.check:
        print(f"OK: {len(listings)} banners present at {WIDTH}x{HEIGHT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
