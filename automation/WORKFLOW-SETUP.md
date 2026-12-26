# Workflow setup — one manual paste (Buddy cannot edit workflow files)

The Muse GitHub App does not have the `workflows` permission, so Buddy cannot
push anything under `.github/workflows/`. Everything else in Phase 3 works
without this step; this paste wires the new scripts into the weekly schedule
so expiry, WhatsApp posts and multi-source collection run automatically.

## Step 1 — Replace the weekly workflow (2 minutes)

1. Open the editor:
   https://github.com/Yemsam/JolsaConsulting/edit/main/.github/workflows/weekly-scholarship-post.yml
2. Select all, delete, and paste the full YAML below.
3. Click **Commit changes** → commit directly to `main`.

What changed vs the old file: runs the expiry script and WhatsApp generator
before collecting, tests the new tools, collects from all sources in
`automation/sources.json`, and opens the review PR whenever anything changed
(new drafts, expired listings, or refreshed WhatsApp posts) — not only when
new drafts exist.

```yaml
name: Weekly scholarship listing draft

on:
  schedule:
    - cron: "0 8 * * 1" # Mondays 08:00 UTC
  workflow_dispatch: {}

permissions:
  contents: write
  pull-requests: write

concurrency:
  group: weekly-scholarship-discovery
  cancel-in-progress: false

jobs:
  draft-listing:
    runs-on: ubuntu-latest
    timeout-minutes: 25
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: "22"
      - name: Test collector
        run: node --test scripts/collect-scholarships.test.mjs
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - name: Test publishing, WhatsApp generator and expiry
        run: python -m unittest discover -s scripts -p "test_*.py"
      - name: Expire past-deadline listings and refresh WhatsApp posts
        run: |
          python scripts/expire_scholarships.py
          python scripts/generate_whatsapp_posts.py
      - name: Collect from all configured sources and check official pages
        id: generate
        env:
          SCHOLARSHIP_POST_BATCH_SIZE: "5"
          SCHOLARSHIP_MAX_ARTICLES: "20"
        run: node scripts/collect-scholarships.mjs
      - name: Preserve report, including source failures
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: scholarship-discovery-${{ github.run_id }}
          path: automation/
          if-no-files-found: ignore
          retention-days: 30
      - name: Open review pull request if anything changed
        if: steps.generate.outcome == 'success'
        uses: peter-evans/create-pull-request@v6
        with:
          branch: "auto/scholarship-listing-${{ github.run_id }}"
          add-paths: |
            automation/
            scholarships.json
            scholarships.html
            sitemap.xml
            scholarship-*.html
          commit-message: "content: weekly scholarship drafts, expiry and WhatsApp posts"
          title: "[Review needed] Weekly scholarship update (${{ steps.generate.outputs.count }} new draft(s))"
          body: |
            Discovery sources: see `automation/sources.json` and
            `automation/latest-report.md`. No paid AI API is used.
            Targeting is Africa-wide; drafts are scored for Africa fit and
            carry an extracted eligible_countries list to confirm.

            Review each draft in `automation/drafts/` against the provider's
            official page, complete the JSON, set reviewed=true and promote
            with scripts/publish_scholarship_draft.py (see automation/README.md).
            Expired listings may already be flipped to Closed in this PR.
            Ready-to-paste WhatsApp posts are in `automation/whatsapp/`.

            Merging this PR publishes expiry/hub changes; raw drafts alone do
            not publish listings.
```

## Step 2 — Optional Friday closing-soon workflow

Creates a Friday PR with refreshed expiry + `automation/whatsapp/closing-soon.txt`
so the weekend roundup post is ready to paste.

1. Open: https://github.com/Yemsam/JolsaConsulting/new/main/.github/workflows
2. Name the file `friday-closing-soon.yml`, paste the YAML below, commit to `main`.

```yaml
name: Friday closing-soon roundup

on:
  schedule:
    - cron: "0 8 * * 5" # Fridays 08:00 UTC
  workflow_dispatch: {}

permissions:
  contents: write
  pull-requests: write

concurrency:
  group: friday-closing-soon
  cancel-in-progress: false

jobs:
  closing-soon:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - name: Expire listings and regenerate WhatsApp posts
        run: |
          python scripts/expire_scholarships.py
          python scripts/generate_whatsapp_posts.py
      - name: Open pull request if anything changed
        uses: peter-evans/create-pull-request@v6
        with:
          branch: "auto/closing-soon-${{ github.run_id }}"
          add-paths: |
            automation/whatsapp/
            scholarships.json
            scholarships.html
            sitemap.xml
            scholarship-*.html
          commit-message: "content: Friday closing-soon roundup and expiry"
          title: "[Review needed] Friday closing-soon roundup"
          body: |
            Paste `automation/whatsapp/closing-soon.txt` into the Jolsa
            Scholarships WhatsApp Channel after merging. Any listings past
            their deadline have been flipped to Closed.
```

## After pasting

Tell Buddy "done" and he will verify the files on `main`. If GitHub ever
disables a scheduled workflow after 60 days of repository inactivity,
re-enable it under the repo's **Actions** tab.
