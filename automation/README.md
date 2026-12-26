# Scholarship automation — Africa-wide pipeline

Jolsa targets **Africa broadly: any African country, not only Nigeria.**
Every listing states who can apply in an `eligible_countries` field: a
comma-separated list (`"Nigeria, Ghana, Kenya"`) when the provider names
countries, or a broad accurate label (`"All African countries"`,
`"International (including Africa)"`,
`"Developing countries (including Africa)"`). It appears on the hub card
(shortened if long), in full on the detail page, and in the WhatsApp post.

```text
FIND          FILTER          VERIFY           PUBLISH          POST
RSS sources → Africa-fit   →  human checks  →  merge PR      →  paste into
+ watchlist   score           official page    (site + hub)     WhatsApp Channel
```

## Sources (`automation/sources.json`)

- `type: "rss"` — discovery sites read automatically every Monday 08:00 UTC:
  Scholarship Region, Opportunities for Africans, Opportunity Desk,
  AfterSchoolAfrica, Scholars4Dev. One failing source is a warning in the
  report; the run fails only if **every** source fails. Items are deduped
  across sources by URL and title.
- `type: "watchlist"` — official providers with no reliable RSS (Erasmus
  Mundus, DAAD, Chevening, Commonwealth, Swedish Institute, MEXT, Fulbright,
  Australia Awards, Manaaki NZ, VLIR-UOS, Mastercard Foundation, Stipendium
  Hungaricum). Check these manually — or ask Buddy — around their usual
  application windows and add verified listings by hand.

Discovery sites are **never** official sources. No AI service, API key, or
package installation is required: Node.js 22 runs the collector, Python 3.11
the page tools. The collector respects robots.txt, waits at least two seconds
between requests to each host, and never bypasses blocked pages.

## Africa-fit scoring

Each candidate is scored before drafting (best scores fill the weekly batch
of up to 5 drafts; up to 20 articles checked):

| Signal | Points |
|---|---|
| African eligibility stated (named countries or all-Africa) | +40 |
| Developing-country eligibility (includes Africa) | +30 |
| International eligibility including Africa | +25 |
| Fully funded | +20 |
| Tuition covered / tuition + stipend | +12 |
| Deadline candidate ≥ 14 days away | +15 |
| Study level identified | +5 |
| Partial funding only | −10 |
| Small award (≤ $/€/£1,000, not fully funded) | −20 |
| Deadline candidate already passed | −60 |
| Eligibility restricted to a non-African country | −60 |

A negative total is dropped (reason recorded in the report). Unknown
eligibility is **not** invented: `eligible_countries` stays `null`, the draft
is flagged, and the reviewer must confirm which African countries can apply.
Extracted deadlines are candidates only, never asserted.

## Drafts and verification

Each draft (`automation/drafts/<id>.json` + `.md`) carries:
`discovery_source`, `eligible_countries`, `deadline_candidate`,
`africa_fit {score, reasons}`, `official_url` (best provider candidate),
`last_verified: null`, `verification_status: "unverified"`, and a `listing`
skeleton. Published entries in `scholarships.json` carry `official_url`,
`last_verified`, and `verification_status`.

## Review and publish (weekly human steps, ~10 minutes)

1. Open the Monday PR; read `automation/latest-report.md`.
2. For each draft worth publishing, confirm on the **provider's official
   page**: provider identity, current cycle, eligible African countries,
   funding, deadline. Applications open or opening within 60 days.
3. Complete `listing` from official information, including
   `eligible_countries` (comma-separated). Write original text; do not copy
   the discovery article. Set `verification_status: "verified"`,
   `last_verified` to today, and `reviewed: true`.
4. Promote: `python scripts/publish_scholarship_draft.py automation/drafts/<id>.json`
   (validator requires `reviewed=true`, an official HTTPS `official_url`
   that is not a discovery site, a non-empty `eligible_countries`, and a
   future deadline; past deadlines are blocked).
5. Merge the PR — the listing, hub card and sitemap go live via GitHub Pages.
6. Paste the ready-made post from `automation/whatsapp/<slug>.txt` into the
   Jolsa Scholarships WhatsApp Channel
   (https://whatsapp.com/channel/0029VbERYgA9cDDbPpE5dA14). WhatsApp has no
   official Channel posting API, so this paste is the one manual step;
   unofficial bots risk the number being banned.
7. Friday: paste `automation/whatsapp/closing-soon.txt` as the roundup.

JSON drafts remain as discovery history after merging, preventing repeat
collection. Merging raw drafts alone does not publish a listing.

## WhatsApp post generator

`python3 scripts/generate_whatsapp_posts.py` writes one ready-to-paste post
per open/closing listing to `automation/whatsapp/<slug>.txt` (title, funding,
host, level, eligible countries, deadline, summary, listing URL) plus
`closing-soon.txt` (deadlines within 14 days, soonest first). Idempotent;
posts for listings no longer open/closing are removed. The
`automation/whatsapp/` directory is fully managed by this script.

## Link-preview banners (WhatsApp design card)

WhatsApp builds the designed card that follows a shared link from the
page's `og:image`. Each scholarship has its own 1200×630 **photo-led**
banner at `img/scholarships/<slug>.png` — a real host-country/campus photo
under a navy gradient text panel — generated from `scholarships.json`:

```sh
pip install Pillow   # once
python3 scripts/generate_preview_banners.py --fetch-photos  # get source photos
python3 scripts/generate_preview_banners.py           # (re)create banners
python3 scripts/generate_preview_banners.py --check   # verify 1200×630
```

Source photos (Wikimedia Commons, free licenses only) download to
`automation/banner-photos/<slug>.jpg` and are not committed; photographer
and license for each are recorded in `automation/banner-credits.md`, and
the download sources in `PHOTO_SOURCES` in the generator script. A listing
with no photo falls back to the plain navy design.

Run it after adding a listing or changing a deadline/funding/status, and
commit the PNGs with the listing. Detail pages pick the banner up
automatically (`scholarship_og_image` in `scripts/site_template.py`) and
fall back to the generic site banner when no per-scholarship PNG exists.
Closed listings are marked CLOSED on their banner. Note WhatsApp may cache
the old preview for links already shared; newly shared links get the new
design.


## Status expiry

`python3 scripts/expire_scholarships.py [--dry-run]` flips listings past
their deadline to `closed`, listings within 14 days of deadline to
`closing`, updates detail-page status tags, and regenerates hub, sitemap and
WhatsApp posts — so the site never advertises an expired scholarship as open.

## Setup

Repository settings must allow Actions to create pull requests. The one
manual step Buddy cannot do (no `workflows` permission) is pasting the
updated workflow YAML — exact files and links are in
`automation/WORKFLOW-SETUP.md`. Until then, run the scripts manually or ask
Buddy; collection itself already works with the existing Monday workflow.

## Tests

```sh
node --test scripts/collect-scholarships.test.mjs
python3 -m unittest discover -s scripts -p "test_*.py"
```
