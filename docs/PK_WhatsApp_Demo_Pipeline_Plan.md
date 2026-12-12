# Pakistan WhatsApp demo-site pipeline — implementation plan

Owner: Murtaza (Nodeform Labs) · Outreach: Khadeeja Rasheed (manual WhatsApp) · Written 2026-12-12

> **Update 2026-12-12:** all code for this pipeline lives in the `PK_WhatsApp_Demo` repo (package
> `pk_pipeline/`, own SQLite DB). Where this plan says to change Sales_Workflow or demo-builder, build the
> equivalent here and treat those two as read-only references. See `CLAUDE.md`.

Point Claude Code at this file. Work through the phases **in order**, one phase per session where possible, and stop at each "Check" before moving on.

---

## 1. What we are building

A city-targeted lead finder for Pakistani small businesses with **no website** and a **mobile (WhatsApp) number**. It builds a demo website for each one, and puts everything in a Google Sheet that Khadeeja works through by hand.

```
 Sales_Workflow (Streamlit web UI, new "Pakistan leads" page)
   │  pick city + areas + categories → shows how many Google requests it will use
   ▼
 Google Places Text Search (hard-capped under the free tier)
   │  keep: operational, no own website, +92 3xx mobile number
   ▼
 SQLite table pk_leads  (data/sales_agent.db)  ──read-only──►  demo-builder (Mac)
   │                                                            │ build_prompt_pk.md → claude -p
   │                                                            │ push to Nodeform_demos → live on
   │                                                            │ demo.nodeformlabs.co.uk/<slug>/
   ▼                                                            ▼
 Google Sheet "PK Leads"  ◄────────── sync (demo link, WhatsApp link) ──┘
   │  Khadeeja: open WhatsApp link → send → set Status
   └─► Status read back: Do not contact / Interested → stop expiry, never message again
 Expiry job: demos with no interest are removed after 14 days
```

## 2. Decisions already made

| Topic | Decision |
|---|---|
| Lead source | Google Places API (New) Text Search, reusing `app/integrations/listings/google_places.py` |
| Google cost | £0. Hard cap in code, kept under each free monthly allowance, plus a Google Cloud quota as a backstop |
| UI | A new page in the existing Streamlit dashboard (`python -m app.main dashboard`) |
| Lead store | New table `pk_leads` in the existing SQLite DB (separate from the UK `companies` table, whose `market` CHECK only allows engineering/general, so UK outreach can't touch these leads) |
| Demo builds | Existing `~/Documents/demo-builder` with a new Pakistan mode and its own brief. Static HTML, pushed by git to `Nodeform_demos` (Hostinger auto-deploy) |
| Build rate | Aggressive: keep building until the Claude usage limit is hit, wait for the reset, carry on |
| Outreach | Manual, by Khadeeja, from a separate SIM, using wa.me links. No WhatsApp API, no automated sending |
| Message | English, friendly, from "Khadeeja", invites a chat, **no price**, includes an opt-out line |
| Sheet | One Google Sheet shared with Khadeeja. Written by a service account. No commission columns |
| Photos and content after a yes | Collected over WhatsApp. The final site is built by hand (out of scope) |
| Demo lifetime | 14 days, unless Status is Replied / Interested / Won |

## 3. Assumptions (say if any is wrong)

1. **Confirmed:** the Mac stays on, plugged in, awake and online while builds run. All builds, git pushes and sheet syncs run on it. If it sleeps, everything pauses (the launchd job restarts the runner when it wakes).
2. The Google Maps API key (`GOOGLE_MAPS_API_KEY` in `.env`) and its billing account are the same ones the UK pipeline uses. **Google's free allowance is per billing account and per SKU, so UK and Pakistan usage share one budget.** The cap below therefore counts both.
3. **Confirmed:** builds run on the existing **Claude Pro** login via `claude -p`. Pro has a rolling 5-hour usage window and a weekly cap. A demo on the current brief costs about $2 of API-equivalent usage and ~5 minutes, so expect roughly **3–6 demos per 5-hour window, about 15–25 a day** running round the clock, fewer once the weekly cap bites. The runner simply waits out each limit (see §7.4). Murtaza won't be using Claude himself while away, so the builder can have the whole Pro allowance.
   **No paid credits, ever.** The builder must only use the Pro subscription, never API credits or pay-as-you-go. The existing UK builds already did: their logs show `"apiKeySource":"none"`. §7.5 makes that a hard guard.
4. Demo banner and footer still say **Nodeform Labs** (the brand the site is published under). Only the WhatsApp message is from Khadeeja.
5. `nodeformlabs.co.uk` works as the company link in the demo banner for Pakistani prospects. No separate Pakistan brand for now.
6. Khadeeja has a Google account to share the sheet with.
7. Leads go in English only. Demo copy is in English.

## 4. Staying inside Google's free tier (Phase 1)

### The numbers
- Free allowance per SKU per month (resets at midnight US Pacific time on the 1st): Essentials 10,000 · Pro 5,000 · **Enterprise 1,000**.
- Our Text Search asks for `websiteUri` and `nationalPhoneNumber`, which bills as **Text Search Enterprise → 1,000 free requests/month**. Each request returns at most 20 places, and each extra results page is another request (up to 3 pages per query).
- Fetching a place photo is a separate Enterprise SKU (**Place Photos → 1,000 free/month**).
- So the free monthly maximum is about 1,000 searches (up to ~20,000 places scanned) and 1,000 photos.

### Code changes
1. **Count in Pacific time, not UTC.** `google_usage()` in `app/integrations/listings/router.py` keys the month on UTC. Google resets at Pacific midnight, 7–8 hours later. Requests made in the first hours of the 1st (UTC) count towards Google's *previous* month. Switch the date and month keys to `America/Los_Angeles` via `zoneinfo`.
2. **Hard monthly caps, not settings.** Add module constants (not user-editable settings):
   `GOOGLE_TEXT_SEARCH_HARD_CAP = 950`, `GOOGLE_PHOTO_HARD_CAP = 950`. That leaves 50 spare for miscounts.
   The effective cap is `min(setting, hard cap)`. The Settings page can lower it but never raise it above the hard cap.
3. **Check before every page, not every query.** `_text_search()` loops up to 3 pages, while `allowed()` is checked per call. Move the check and count into `_page()` so a query can't overshoot by 2.
4. **Count photos separately**, in a second counter (`google_photo_usage`) with the same structure.
5. **Daily cap:** the existing `google_max_requests_per_day = 30` throttles the vacation burst. Keep the setting, but let the Pakistan page override it per run up to whatever is left of the monthly cap.
6. **Backstop in Google Cloud Console (Murtaza does this by hand):** APIs & Services → Places API (New) → Quotas. Set *SearchTextRequest per day* to 40 and *GetPhotoMedia per day* to 40. Optionally set a $1 budget alert on the billing account. This catches anything the code miscounts.

### Check
- Unit tests: Pacific month rollover; the cap stops mid-query at page 2; the photo counter is independent of the search counter; the hard cap can't be exceeded via settings.
- The dashboard shows "Google searches this month: N / 950 · photos: M / 950".

## 5. Pakistan lead discovery (Phase 2) — Sales_Workflow

### 5.1 Provider changes (`google_places.py`)
- Currently hard-coded: `regionCode: "GB"`, `languageCode: "en-GB"` and the query suffix `", UK"`. Make region, language and suffix parameters (default to the current UK values so nothing else changes). Pakistan: `regionCode "PK"`, `languageCode "en"`, query `"{category} in {area}, {city}, Pakistan"`.
- Add `internationalPhoneNumber` and `photos` to the field mask. Same Enterprise SKU, no extra cost. Map them into `Listing.extra` (`intl_phone`, `photo_names`: up to 2 photo resource names).
- Don't store `rating`, reviews or hours for Pakistani leads (not needed).

### 5.2 New migration `0006_pk_leads.sql`
```sql
CREATE TABLE pk_leads (
  id INTEGER PRIMARY KEY,
  place_id TEXT NOT NULL UNIQUE,          -- storable indefinitely under Google's terms
  name TEXT NOT NULL,
  category TEXT, area TEXT, city TEXT,
  maps_url TEXT,                           -- googleMapsUri
  wa_number TEXT,                          -- E.164 without +, e.g. 923001234567
  social_url TEXT,                         -- websiteUri when it is only Facebook/Instagram/etc.
  photo_names TEXT,                        -- JSON list, used once at build time
  status TEXT NOT NULL DEFAULT 'new',      -- new | building | demo_ready | build_failed | sent | replied | interested | won | lost | dnc | expired
  demo_url TEXT, demo_slug TEXT, demo_built_at TEXT,
  sent_at TEXT, notes TEXT,
  google_fetched_at TEXT NOT NULL,         -- for the retention rule (§9)
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX ix_pk_leads_status ON pk_leads(status);
```

### 5.3 `app/services/pk_leads.py`
- `plan_run(city, areas, categories, pages_per_query)` returns the number of queries and the **maximum** requests the run will use. The UI shows this next to the remaining budget before anything runs.
- `discover(ctx, city, areas, categories, pages_per_query=1, max_requests=…)`: runs the queries through the provider (respecting the caps) and keeps a place only if **all** of these are true:
  - `businessStatus == "OPERATIONAL"`
  - no real website: `websiteUri` is empty **or** its host is one of facebook.com, fb.com, instagram.com, wa.me, api.whatsapp.com, linktr.ee, tiktok.com, youtube.com, sites.google.com, business.site (keep the social link in `social_url`)
  - Pakistani mobile: normalise `internationalPhoneNumber`, falling back to `nationalPhoneNumber`, to digits. Accept `^923\d{9}$` or `^03\d{9}$` (converted to `92…`). Landlines are dropped.
  - not a chain: the same `wa_number` seen on 3 or more places is skipped
  - `place_id` not already in `pk_leads` (rows with status `dnc` are never re-added or updated)
- Upsert the survivors with status `new`. Return counts: scanned, no-website, mobile, new, duplicates.
- Run it as a background job through the existing jobs/progress machinery (`app/scheduler/jobs.py`, `app/utils/progress.py`) so the page shows progress.
- Self-check: tests with a fixture response covering website / social link / landline / mobile / duplicate / closed / chain.

### Check
Run one area and one category against the real API with `pages_per_query=1` (one request). Inspect the rows. The usage counter shows 1.

## 6. Web UI (Phase 3) — new Streamlit page `app/dashboard/views/pakistan.py`

Register it in `dashboard_main.py` under "Sales" as "Pakistan leads" (🇵🇰).

**Section A — Find leads**
- City (text, e.g. Lahore) · Areas (multi-line text, one per line: Gulberg, DHA Phase 5, Johar Town…) · Categories (multiselect of presets plus free text: beauty salon, barber, restaurant, café, bakery, tailor, boutique, dental clinic, pharmacy, gym, tuition centre, mobile repair, car workshop, real estate agent, furniture shop, printing, photographer, event decorator) · Results pages per query (1–3, default 1).
- Live line: "This run will use up to N of your remaining R free Google searches this month." The Run button is disabled if N > R.
- After the run: the counts from `discover()`.

**Section B — Leads table**
- A filterable table of `pk_leads` (status, city, category), showing name, area, Maps link, demo link and status.
- Actions on selected rows: *Mark do-not-contact*, *Queue for demo build*, *Rebuild demo*.

**Section C — Demo builds**
- Shows "N leads waiting for a demo" and whether the builder is running (pgrep `run_pk.sh|build.py`).
- Buttons: *Start continuous builder* (launches `~/Documents/demo-builder/run_pk.sh` detached via `subprocess.Popen(start_new_session=True)`) and *Stop after current build* (touches a `STOP` file the runner checks).
- A tail of the latest runner log.

**Section D — Google Sheet**
- *Sync now* button, last sync time, and a link to the sheet.

Keep it to plain Streamlit widgets, in the same style as the other views.

## 7. Demo builder Pakistan mode (Phase 4) — `~/Documents/demo-builder`

### 7.1 Lead selection
`build.py --pk --next N`: read `pk_leads` **read-only** (`?mode=ro`), as `score.py` already does for `companies`. Select `status = 'new'` in creation order. No scoring step: having no website is the qualifier.

The builder must not write to the Sales_Workflow DB (that rule stays). It records results in its own `built_pk.csv` (`lead_id, place_id, name, slug, demo_url, status, built_at, result`). Sales_Workflow reads that CSV during sync and updates `pk_leads.status/demo_url` (see §8).

### 7.2 Photos (optional, transient)
- When `photo_names` is present and the photo budget allows, fetch at most **1** photo per lead (`GET https://places.googleapis.com/v1/{name}/media?maxWidthPx=1200`) into `logs/pk_photos/<slug>.jpg`. Count it against the photo cap. **The photo counter lives in Sales_Workflow's DB, so expose a tiny CLI there: `python -m app.main pk-photo <place_id> <out_path>`.** It checks the cap, counts, downloads, and the builder calls it.
- The brief lets Claude *look at* the photo for colours, signage, style and what the shop sells, and **forbids copying it into the site**.
- Delete the photo file as soon as that build finishes (success or failure).
- A setting `PK_USE_PHOTOS=1|0` in a `.env` for demo-builder. Default 1.

### 7.3 New brief `build_prompt_pk.md`
Copy `build_prompt.md` and change:
- "UK local business" → "local business in {{CITY}}, Pakistan". No current website: drop the website research section and `{{WEBSITE}}` / `{{SCREENSHOT}}`. Add `{{CATEGORY}} {{AREA}} {{MAPS_URL}} {{WA_NUMBER}} {{SOCIAL_URL}} {{PHOTO}}` (PHOTO is either a path or "(none)").
- Branding: there's no brand to copy. Choose a palette and type that suit the category and a Pakistani high-street audience. If a photo is provided, take cues from signage colours. A typographic wordmark of the business name, never a made-up logo.
- Content: write fresh, friendly English copy based only on the name, category and area. **Do not invent** services, prices, years, awards, staff or reviews. Where specific facts would go, use clearly marked placeholders ("Your services and prices here").
- Primary call to action: a **"Chat on WhatsApp"** button → `https://wa.me/{{WA_NUMBER}}` (the business's own number) plus a `tel:` link. A link to their Google Maps listing (`{{MAPS_URL}}`) instead of an embedded map.
- Layout ideas by category (menu or price-list section for food and salons, catalogue grid for shops, services and timings for clinics). Must look excellent on a cheap Android phone at 360 px.
- If `{{SOCIAL_URL}}` is set, show it as a social link. **Don't fetch it or copy from it.**
- Notice bar and footer text, noindex meta, the non-functional form rule, and no trackers: **unchanged** (`check_site()` stays valid).
- Same `RESULT:` final-line contract.

### 7.4 Continuous runner `run_pk.sh`
Based on `nightly.sh` (same preflight, pull, clean-repo check, logging and summary), but:
- Loop: `build.py --pk --next 1` → if ok, `git add <slug>`, commit, push (one push per demo, so each goes live straight away) → repeat while leads remain and no `STOP` file exists.
- **One build at a time.** On Pro, the usage limit (not time) sets the daily total, so parallel builds would only hit the limit sooner and add locking for no gain.
- **Stretch the Pro allowance:** pass `--model sonnet` to `claude -p` for Pakistan builds (one-page sites don't need the largest model). Make it a constant `PK_MODEL` at the top of `build.py` so it's easy to change after reviewing the first demos.
- **Usage-limit handling:** if `claude -p` output contains the usage-limit message, or the preflight "OK" check fails, sleep 30 minutes and retry the preflight. Never mark a lead failed because of a usage limit. Leave it `new`.
- Wrap in `caffeinate -i`. Log to `logs/pk-run-DATE.log`.
- A failed build is moved to `logs/failed/` (existing behaviour) and recorded as `fail`, not retried automatically ("Rebuild demo" in the UI clears it).

### 7.5 Guard: Pro subscription only, no credits
`claude -p` silently switches to paid API billing if it finds an API key in its environment. So:
1. **Strip billing variables** before every `claude` call (in `build.py`'s `subprocess.run` and in the preflight in `run_pk.sh`): remove `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_BASE_URL`, `CLAUDE_CODE_USE_BEDROCK`, `CLAUDE_CODE_USE_VERTEX` from the child's env (`env = {k: v for k, v in os.environ.items() if k not in BILLING_VARS}`; in bash, `env -u … claude …`).
2. **Preflight proves it.** Change the preflight to `claude -p --model haiku --output-format stream-json --verbose 'Reply with exactly: OK'`. Continue only if the output contains `"apiKeySource":"none"` (the subscription login) **and** the reply is OK. Anything else → write "Claude is not on the Pro login — stopped to avoid charges" to the summary, send a macOS notification, exit. No retry loop.
3. **Every build log is checked too.** `build.py` reads the init line of each stream-json log; if `apiKeySource` isn't `none`, mark the build failed and touch `STOP` so the runner halts.
4. **Usage limit = wait, never pay.** When Pro's limit is reached, the runner sleeps (§7.4). It never retries with another provider or model.
5. **Murtaza, once:** if Claude's "extra usage" (pay beyond your plan's limits) is turned on in your Claude account settings, turn it off. That's the only way Pro itself can bill extra, and it can't be checked from code.
6. Sales_Workflow's Pakistan features make **no AI calls** at all (search, filters, sheet and message template are plain code), so its `AI_PROVIDER` setting doesn't matter for this work. Don't add any.
7. Self-check: a test that the child env never contains the billing variables, and that a fake log with `"apiKeySource":"ANTHROPIC_API_KEY"` fails the build and creates `STOP`.

### 7.6 launchd
Add `uk.co.nodeformlabs.demo-pk.plist`: starts `run_pk.sh` at 02:00 and also every 6 hours. The script exits immediately if already running. This restarts the builder if it crashed or the Mac rebooted.

### Check
`build.py --selftest` still passes. Add a test for the `--pk` selection and placeholder filling. Then build 2 real demos by hand, look at them on a phone, and only then start the runner.

## 8. Google Sheet (Phase 5) — Sales_Workflow `app/integrations/sheets.py` + `app/services/pk_sheet.py`

### Setup (Murtaza, once)
1. In the same Google Cloud project: enable **Google Sheets API** and create a **service account**. Download its JSON key to `secrets/sheets-sa.json` (gitignored).
2. Create the sheet "PK Leads – Nodeform". Share it with the service account email (Editor) and with Khadeeja (Editor).
3. `.env`: `PK_SHEET_ID=…`, `GOOGLE_SA_JSON=secrets/sheets-sa.json`, `DEMO_BUILDER_DIR=~/Documents/demo-builder`.
4. Dependency: `gspread` (the only new package).

### Sheet layout (tab "Leads")
| Col | Header | Written by | Notes |
|---|---|---|---|
| A | Lead ID | script | `pk_leads.id`, hidden |
| B | Business | script | |
| C | Category | script | |
| D | Area | script | area, city |
| E | Google Maps | script | `=HYPERLINK(maps_url,"Open in Maps")` |
| F | Demo site | script | `=HYPERLINK(demo_url,"View demo")`, or "expired" |
| G | Send on WhatsApp | script | `=HYPERLINK("https://wa.me/<num>?text=<urlencoded message>","Send message")` |
| H | Status | **Khadeeja** | dropdown: To send, Sent, Replied, Interested, Won, Lost, Do not contact |
| I | Date sent | **Khadeeja** | date |
| J | Notes | **Khadeeja** | |
| K | Demo expires | script | built date + 14 days |

- Protect A–G and K (editable only by the owner and the service account). Khadeeja edits H–J.
- Rows are added **only once the demo is live** (status `demo_ready`), newest at the bottom.
- No phone number column: the number lives only inside the WhatsApp link (less data on the sheet).

### Sync logic (`sync()`; runs from the UI button and every 15 minutes via the existing scheduler)
1. Read `built_pk.csv` → set `pk_leads.status = demo_ready` (or `build_failed`) with `demo_url` and slug.
2. Read the sheet columns A and H–J → map Status to `pk_leads.status` (`Do not contact` → `dnc`, and so on), copy `sent_at` and notes.
3. Append rows for `demo_ready` leads not yet on the sheet (Status = "To send").
4. Mark expired demos in column F.
5. Batch the writes (one `batch_update`) to stay inside Sheets API limits.

### Check
A test with a fake gspread worksheet: append, status read-back, DNC mapping, and that a lead marked DNC never reappears after a rediscovery run.

## 9. Retention, expiry and the Google terms (Phase 6)

### Demo expiry (`~/Documents/demo-builder/expire_pk.py`, run by `run_pk.sh` once a day)
- For each `ok` row in `built_pk.csv` older than 14 days: look up the lead's status (read-only from `pk_leads`). If the status is `replied`, `interested` or `won`, **keep** the demo.
- Otherwise: `git rm -r <slug>`, then commit and push once for the batch. Record `expired` in `built_pk.csv`, which sync turns into "expired" in column F.
- Dry-run flag `--dry-run` that prints what it would remove. Run it dry the first time.

### Google data retention (practical middle ground)
`place_id` may be kept forever. The rest (name, number, Maps URL) is Google content.
- `pk_leads` rows still at status `new` or `build_failed` whose `google_fetched_at` is more than 30 days old have their Google fields blanked. They can be re-fetched by place_id if ever needed.
- Rows that became real conversations (`replied` or later) keep their details. At that point the business has talked to you directly, so the details are theirs to you, not Google's.
- In the sheet: rows for expired demos with Status `To send` or `Lost` are deleted after 30 days.

## 10. The outreach message (template in `pk_sheet.py`, one constant)

```
Hi {name} team! 👋

I'm Khadeeja from Nodeform Labs. I found {name} on Google Maps and noticed you don't have a website yet, so we made a free sample site for you to see what it could look like:

{demo_url}

If you like it, I'd be happy to chat about making it yours with your own photos, menu/services and details. No obligation at all 😊

(If you'd prefer not to hear from us, just reply STOP and we won't message again.)
```
The opt-out line is required (PECA s.25 requires an unsubscribe option in direct marketing). A STOP reply → Khadeeja sets Status to "Do not contact".

## 11. Guidance for Khadeeja (put on a second tab, "How to")

- Use WhatsApp Business on the separate SIM. Fill in the profile: name, "Nodeform Labs" in the description, a profile photo. A blank profile gets blocked more often.
- **Warm-up:** week 1 at most 10 messages a day, week 2 at most 20, then at most 30. Spread them through the day, not in one burst.
- Send the message unchanged (tap the link, check, send). Don't send follow-ups to people who don't reply. One message only.
- If two or more people block or report in a day, stop for 2 days and tell Murtaza.
- When someone is interested: collect their photos, logo, services, prices and hours over WhatsApp. Set Status to Interested. Murtaza builds the final site.

## 12. Build order for Claude Code sessions

| Session | Repo | Work | Done when |
|---|---|---|---|
| 1 | Sales_Workflow | §4 caps (Pacific month, hard caps, per-page check, photo counter) + tests | tests pass; dashboard shows both counters |
| 2 | Sales_Workflow | §5 provider params, migration 0006, `pk_leads.py`, `pk-photo` CLI + tests | one real 1-request run produces correct rows |
| 3 | Sales_Workflow | §6 Streamlit page | Murtaza runs a search from the browser |
| 4 | demo-builder | §7 `--pk` mode, `build_prompt_pk.md`, §7.5 no-credits guard, 2 manual builds | 2 demos look right on a phone; both logs show `"apiKeySource":"none"` |
| 5 | demo-builder | `run_pk.sh`, usage-limit wait, launchd, `expire_pk.py --dry-run` | runner builds 5 unattended, survives one usage-limit wait, and pushes |
| 6 | Sales_Workflow | §8 sheet sync + scheduler job | rows appear, status read-back works |
| 7 | both | pilot: 1 city, 2 categories, 10 demos → Khadeeja sends 5 | replies tracked in the sheet; then scale up |

**Rules for every session:** read the repo's CLAUDE.md first. Don't change UK behaviour (the defaults stay as they are). Use existing helpers and patterns. Add tests next to the existing ones (`tests/`), `build.py --selftest`. Never commit secrets (`.env`, `secrets/`). Never use Anthropic API credits: builds go through the Pro login only (§7.5), and nothing else calls an AI model. Never write to the Sales_Workflow DB from demo-builder. Ask before deleting anything in `Nodeform_demos`.

## 13. Kick-off prompt for session 1

> Read `docs/PK_WhatsApp_Demo_Pipeline_Plan.md` and the repo's CLAUDE.md. Implement Phase 1 (§4) only: Pacific-time monthly counting in `google_usage`, hard caps of 950 for Text Search and Place Photos that settings cannot raise, the cap check and count moved into `GooglePlacesProvider._page`, a separate photo counter, and the dashboard counters. Keep UK behaviour unchanged. Add tests for each item and run the full test suite. Summarise what changed and anything I must do in Google Cloud Console.

## 14. Still open

- Does the UK pipeline still need Google searches this month? Until decided, the 950 cap counts UK and Pakistan searches together (same key and billing account), which keeps the total free either way.
- Khadeeja's Google account email: Murtaza adds her to the sheet by hand after Session 6. Nothing in the code depends on it.
