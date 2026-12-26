#!/usr/bin/env python3
"""Generate ready-to-paste WhatsApp Channel posts from scholarships.json.

WhatsApp offers no official API for posting to Channels, so this writes one
text file per open/closing listing under automation/whatsapp/<slug>.txt plus
a closing-soon.txt roundup (deadlines within 14 days). A human copies each
file into the Jolsa Scholarships Channel
(https://whatsapp.com/channel/0029VbERYgA9cDDbPpE5dA14) and taps send.

Idempotent: rerunning rewrites the same files and removes post files for
listings that are no longer open/closing. The automation/whatsapp/ directory
is fully managed by this script.

Run: python3 scripts/generate_whatsapp_posts.py [--today YYYY-MM-DD]
"""
import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOMAIN = "https://jolsaconsulting.com"
CLOSING_SOON_DAYS = 14


def _fmt_deadline(iso):
    return date.fromisoformat(iso).strftime("%d %B %Y").lstrip("0")


def render_post(s):
    lines = [
        f"🎓 {s['title']}",
        f"💰 Funding: {s['funding_type']}",
        f"🌍 Host country: {s['country']}",
        f"🎯 Level: {'/'.join(s['level'])}",
    ]
    if s.get("eligible_countries"):
        lines.append(f"✅ Eligible countries: {s['eligible_countries']}")
    lines += [
        f"📅 Deadline: {_fmt_deadline(s['deadline'])}",
        "",
        s["summary"],
        "",
        "Full details and how to apply:",
        f"{DOMAIN}/scholarship-{s['slug']}.html",
        "",
        "Please share with someone who needs this 🙏",
    ]
    return "\n".join(lines) + "\n"


def closing_soon(items, today, days=CLOSING_SOON_DAYS):
    horizon = today + timedelta(days=days)
    return sorted(
        (s for s in items
         if s.get("status") in {"open", "closing"}
         and today <= date.fromisoformat(s["deadline"]) <= horizon),
        key=lambda s: s["deadline"],
    )


def render_closing_soon(items, today):
    soon = closing_soon(items, today)
    if not soon:
        return ("⏰ Scholarship deadlines\n\n"
                "No listed scholarships close in the next 14 days. "
                f"Browse all open opportunities: {DOMAIN}/scholarships.html\n")
    lines = ["⏰ Closing soon — scholarship deadlines in the next 14 days", ""]
    for s in soon:
        lines.append(f"• {s['title']}")
        lines.append(f"  📅 {_fmt_deadline(s['deadline'])} · {s['funding_type']}")
        if s.get("eligible_countries"):
            lines.append(f"  ✅ Eligible: {s['eligible_countries']}")
        lines.append(f"  {DOMAIN}/scholarship-{s['slug']}.html")
        lines.append("")
    lines.append("Apply early — do not wait for the last day. Please share 🙏")
    return "\n".join(lines) + "\n"


def generate(root=ROOT, today=None):
    today = today or date.today()
    data = json.loads((root / "scholarships.json").read_text(encoding="utf-8"))
    items = data["scholarships"]
    out_dir = root / "automation" / "whatsapp"
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for s in items:
        if s.get("status") in {"open", "closing"}:
            path = out_dir / f"{s['slug']}.txt"
            path.write_text(render_post(s), encoding="utf-8")
            written.append(path.name)
    (out_dir / "closing-soon.txt").write_text(
        render_closing_soon(items, today), encoding="utf-8")
    written.append("closing-soon.txt")
    for stale in out_dir.glob("*.txt"):
        if stale.name not in written:
            stale.unlink()
    return written


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--today", help="Override today's date (YYYY-MM-DD), for testing")
    args = parser.parse_args()
    today = date.fromisoformat(args.today) if args.today else None
    written = generate(today=today)
    print("WhatsApp posts written: " + ", ".join(sorted(written)))
    sys.exit(0)
