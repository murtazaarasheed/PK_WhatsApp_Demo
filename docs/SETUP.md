# Setting up the Pakistan pipeline on the Mac

Everything runs on the Mac: searches, builds, git pushes, sheet sync. Do the steps in order and stop at each check.

## 1. Install
```bash
git clone https://github.com/murtazaarasheed/PK_WhatsApp_Demo ~/Documents/GitHub/PK_WhatsApp_Demo
```
```bash
cd ~/Documents/GitHub/PK_WhatsApp_Demo && python3 -m pip install -r requirements.txt
```
```bash
cp .env.example .env
```
Fill in `.env`: `GOOGLE_MAPS_API_KEY`, `SALES_WORKFLOW_DB` (full path to Sales_Workflow's `data/sales_agent.db`),
`DEMOS_REPO` (already set to `/Users/murtazarashid/Documents/GitHub/Nodeform_demos`). Never put `ANTHROPIC_API_KEY` in it.

## 2. Google free tier (plan §4)
- Google Cloud Console → APIs & Services → Places API (New) → Quotas: *SearchTextRequest per day* = 40,
  *GetPhotoMedia per day* = 0 (the pipeline never fetches photos). Optional: a $1 budget alert on the billing account.
- Check: `python3 -m pk_pipeline usage` prints `Google searches this month: N / 950`
  (N includes UK searches when `SALES_WORKFLOW_DB` is set).

## 3. First real search (plan §5 check: one request)
```bash
python3 -m pk_pipeline discover --city Lahore --areas Gulberg --categories "beauty salon"
```
Check the counts it prints and that `usage` went up by exactly 1. Or use the web page:
```bash
./start_dashboard.sh
```
and open http://localhost:8502.

## 4. Claude: Pro only, never credits (plan §7.5)
- In your Claude account settings, turn **extra usage** off.
- Check: `python3 -m pk_pipeline preflight` prints `ok`. Anything else: do not build.

## 5. Two demos by hand (plan §7 check)
Each build is designed with the **impeccable** skill, the same design process as the Nodeform Labs website
(vendored in `skills/impeccable/`). The build folder gets the skill, its design-detector hook and a `PRODUCT.md`
for that business (`pk_pipeline/product_pk.md`); only `index.html`, `style.css` and `script.js` are published.
Once, before the first build, fetch the skill's engine (it downloads from the skill's GitHub releases into
`~/.impeccable` and checks its checksum):
```bash
skills/impeccable/scripts/impeccable engine-probe
```
- Check: it prints `impeccable-engine 0.1.19`. If it can't, builds still run, without the detector.

```bash
python3 -m pk_pipeline build
```
Run it twice. Open both demo links on a phone. Each log in `logs/builds/` must contain `"apiKeySource":"none"`.
Failed builds are kept in `logs/failed/` with the reason in the lead's notes.

## 6. Google Sheet (plan §8)
1. Same Cloud project: enable **Google Sheets API**, create a **service account**, download its JSON key to
   `secrets/sheets-sa.json`.
2. Create the sheet "PK Leads – Nodeform", put its id in `.env` as `PK_SHEET_ID`, share it with the service account
   email (Editor).
3. `python3 -m pk_pipeline sheet-setup` (headers, Status dropdown, protected columns, How-to tab).
4. Share the sheet with Khadeeja (Editor). Check: `python3 -m pk_pipeline sync` adds the two demos.

## 7. Unattended running
```bash
launchd/install.sh
```
Installs the builder (02:00 and every 6 hours; it exits if already running) and the sheet sync (every 15 minutes).
Start or stop the builder from the web page any time. Log: `logs/pk-run-DATE.log`.
- By default it builds only leads you ticked and queued with **Queue for demo build / rebuild**. Turn off
  **Only build leads I queued** (Demo builds section) to let it build every new lead it found.
- It stops as soon as Claude is unavailable: the Pro usage limit, any error Claude reports, an expired login, or
  anything but the Pro login. You get a Mac notification; the lead stays queued. It never retries on its own: the
  next scheduled start (02:00 or 6 hours later) or the Start button runs it again.

## 8. Expiry (plan §9)
```bash
python3 -m pk_pipeline expire --dry-run
```
When the list looks right, set `PK_EXPIRE_ENABLED=1` in `.env`; the builder then expires demos and blanks stale
Google data once a day.
