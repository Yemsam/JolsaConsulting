# Link-preview banner photo credits

The per-scholarship preview banners (`img/scholarships/<slug>.png`, generated
by `scripts/generate_preview_banners.py`) are photo-led: each uses a real
host-country/campus photograph from Wikimedia Commons under a navy gradient
text panel (cropped, gradient overlay and text added — changes indicated
here). Source photos are downloaded to `automation/banner-photos/<slug>.jpg`
with `python3 scripts/generate_preview_banners.py --fetch-photos` and are not
committed; this file is the attribution record.

| Listing | Photo | Photographer | License | Source page |
|---|---|---|---|---|
| Stipendium Hungaricum | Hungarian Parliament Building from Buda Castle Hill across the Danube, Budapest | Asif Masimov | CC BY (as stated on the file page) | https://commons.wikimedia.org/wiki/File:Budapest_masimov_(2).jpg |
| Dartmouth King Scholars | Dartmouth Hall, Dartmouth College campus, Hanover, New Hampshire | Kane5187 | Public domain (released by the author) | https://commons.wikimedia.org/wiki/File:Dartmouth_College_campus_2007-06-23_Dartmouth_Hall_02.JPG |
| Gates Cambridge | "An iconic view of Cambridge" (King's College Chapel and the River Cam) | Richard Humphrey (Geograph Britain and Ireland) | CC BY-SA (as stated on the file page) | https://commons.wikimedia.org/wiki/File:An_iconic_view_of_Cambridge_-_geograph.org.uk_-_4567857.jpg |
| Chevening (closed) | Palace of Westminster, London | Aethonatic | CC0 1.0 Universal Public Domain Dedication | https://commons.wikimedia.org/wiki/File:Palace_of_Westminster_-_17_May_2026.jpg |
| DAAD (closed) | Brandenburg Gate, Berlin, seen from the east | Cezary Piwowarski (Cezary p) | CC BY-SA 3.0 Unported | https://commons.wikimedia.org/wiki/File:Berlin-Brandenburg_Gate_overview.jpg |

Notes:

- No Bright Scholarship, OpportunityDeck, Swedish Institute, university or
  other third-party marketing imagery is used; every photo above is from
  Wikimedia Commons under the stated free license.
- The Gates Cambridge and DAAD banners are adaptations of CC BY-SA photos
  and are therefore shared under the same CC BY-SA terms as their source
  photos, with attribution as above.
- When adding a listing with a new photo, add its row here (photo,
  photographer, license, source page) and its entry to `PHOTO_SOURCES` in
  `scripts/generate_preview_banners.py` before generating the banner. Only
  use clearly free-to-use photos (Wikimedia Commons, Unsplash, Pexels or
  similar, with the license recorded).
