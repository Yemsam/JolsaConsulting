#!/usr/bin/env python3
"""Keep scholarship statuses honest as deadlines approach and pass.

Rules (deadline = the date in scholarships.json):
  - deadline in the past and status open/closing/upcoming  -> closed
  - deadline within 14 days (today included) and status
    open/upcoming                                          -> closing

Updates scholarships.json, the status tag on each changed detail page, then
regenerates the hub + sitemap (scripts/build_scholarships_index.py) and the
WhatsApp posts (scripts/generate_whatsapp_posts.py), so expired listings stop
being advertised everywhere at once.

Run weekly from the GitHub workflow (see automation/WORKFLOW-SETUP.md), or
manually:  python3 scripts/expire_scholarships.py [--dry-run] [--today YYYY-MM-DD]
"""
import argparse
import json
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
CLOSING_WINDOW_DAYS = 14

_STATUS_TAG = {
    "closing": ("Closing soon", "tag-status-closing"),
    "closed": ("Closed", "tag-status-closed"),
    "open": ("Applications open", "tag-status-open"),
    "upcoming": ("Opens soon", "tag-status-closing"),
}


def updated_status(s, today):
    deadline = date.fromisoformat(s["deadline"])
    status = s.get("status", "open")
    if deadline < today and status in {"open", "closing", "upcoming"}:
        return "closed"
    if status in {"open", "upcoming"} and deadline <= today + timedelta(days=CLOSING_WINDOW_DAYS):
        return "closing"
    return status


def expire(items, today):
    """Mutate statuses in place; return [(slug, old, new), ...]."""
    changes = []
    for s in items:
        new = updated_status(s, today)
        if new != s.get("status"):
            changes.append((s["slug"], s.get("status"), new))
            s["status"] = new
    return changes


def update_detail_page(root, slug, new_status):
    path = root / f"scholarship-{slug}.html"
    if not path.exists():
        return False
    label, css = _STATUS_TAG[new_status]
    html = path.read_text(encoding="utf-8")
    new_html, n = re.subn(
        r'(<span class="label">Status</span>\s*<span class="value">)'
        r'<span class="tag tag-status-[a-z]+">[^<]*</span>',
        lambda m: m.group(1) + f'<span class="tag {css}">{label}</span>',
        html, count=1)
    if n and new_html != html:
        path.write_text(new_html, encoding="utf-8")
        return True
    return False


def main(root=ROOT, today=None, dry_run=False):
    today = today or date.today()
    data_path = root / "scholarships.json"
    data = json.loads(data_path.read_text(encoding="utf-8"))
    changes = expire(data["scholarships"], today)
    for slug, old, new in changes:
        print(f"{slug}: {old} -> {new}")
    if not changes:
        print("No status changes needed.")
        return changes
    if dry_run:
        print("Dry run: nothing written.")
        return changes
    data_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n",
                         encoding="utf-8")
    for slug, _old, new in changes:
        update_detail_page(root, slug, new)
    subprocess.run([sys.executable, str(root / "scripts" / "build_scholarships_index.py")],
                   check=True)
    subprocess.run([sys.executable, str(root / "scripts" / "generate_whatsapp_posts.py"),
                    "--today", today.isoformat()], check=True)
    return changes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true",
                        help="Report changes without writing anything")
    parser.add_argument("--today", help="Override today's date (YYYY-MM-DD), for testing")
    args = parser.parse_args()
    main(today=date.fromisoformat(args.today) if args.today else None,
         dry_run=args.dry_run)
