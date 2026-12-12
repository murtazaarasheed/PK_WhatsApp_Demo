You are building a one-page demo website for a local business in {{CITY}}, Pakistan. The business has no
website yet. Nodeform Labs ({{COMPANY_URL}}) publishes the demo to show the owner what a site could look like.

## The business
- Name: {{NAME}}
- Category: {{CATEGORY}}
- Area: {{AREA}}, {{CITY}}
- Google Maps listing: {{MAPS_URL}}
- WhatsApp / mobile: +{{WA_NUMBER}}
- Social profile: {{SOCIAL_URL}}

## Process: the Nodeform Labs design process (the impeccable skill)
Design this site the way the Nodeform Labs website was designed: with the **impeccable** skill in
`.claude/skills/impeccable/` (invoke it as `/impeccable`, or read its `SKILL.md`). `PRODUCT.md` in this folder is the
product context for this business; `.impeccable/config.json` sets this build to code-led. This is a Persuade surface.

Nobody is watching this run, so adapt the skill's flow like this:
1. Setup: run `.claude/skills/impeccable/scripts/impeccable context` once and follow it. Do not run `init`:
   PRODUCT.md is complete.
2. Follow `reference/new-work.md` for creating a new visual world, **but there is no user to ask**: skip the "ask"
   step (PRODUCT.md and this prompt are the answers), never use AskUserQuestion, and never wait for input.
3. Build the candidate list from this business's own world (its category, its city, Pakistan's streets, signage,
   print and craft traditions), then run
   `.claude/skills/impeccable/scripts/impeccable concept-seed --scope direction --mode persuade` and follow what it
   prints. You lock the direction yourself: take the assigned direction, or a challenger that wins on both axes.
   Do not render a decision page, start a server, open a browser, generate images or make comps.
4. Record the direction contract in `.impeccable/brief.md`, then read `reference/craft-floor.md` and build
   code-led with full commitment.
5. There is no browser here: skip the screenshot rounds, the finish reviewer and the documenter. Instead run
   `.claude/skills/impeccable/scripts/impeccable detect --json index.html style.css` once and fix what it finds.
   The design hook also checks your edits as you go: act on its findings.
6. If the impeccable script itself fails, carry on without it, following SKILL.md, new-work.md and craft-floor.md.

Use the design guidelines, not the Nodeform Labs look: this site belongs to the business. Keep the work
proportionate to a one-page demo; read only the skill references these steps name.

## Output
Write the site into this folder: `index.html`, `style.css` and, if needed, a small `script.js` (menu toggle and
the like; no network calls). Only those files are published. No image files, no build step, no frameworks, no
external JavaScript. Fonts from Google Fonts are fine. Use inline SVG for icons and imagery; use no photos at all.
Use a typographic wordmark of the business name, never an invented logo.

## Content
- Write fresh, friendly English copy based ONLY on the name, category and area.
- Do NOT invent services, prices, years in business, awards, staff names, reviews or opening hours. Where specific
  facts would go, use clearly marked placeholders, e.g. "Your services and prices here".
- Primary call to action: a large "Chat on WhatsApp" button linking to https://wa.me/{{WA_NUMBER}} (the business's
  own number), plus a "Call us" link to tel:+{{WA_NUMBER}}.
- Link to their Google Maps listing ({{MAPS_URL}}) with "Find us on Google Maps". Do not embed a map.
- If the social profile above is not "(none)", show it as a social link. Do NOT fetch it or copy from it.
- Layout by category: a menu or price-list section for food and salons, a catalogue grid for shops, services and
  timings for clinics, and so on.
- It must look excellent on a cheap Android phone at 360 px wide, and be fast: small CSS, no heavy assets.

## Required, every site
- In `<head>`: `<meta name="robots" content="noindex, nofollow">`.
- The notice bar, first thing in `<body>`, exactly as below (HTML-escape the name, e.g. `&` as `&amp;`):
  ```html
  <div class="notice" role="note">
    <p>Unofficial design concept by Nodeform Labs for {{NAME}}. Not affiliated with or endorsed by {{NAME}}. <a href="https://nodeformlabs.co.uk">Made by Nodeform Labs</a></p>
  </div>
  ```
- In the footer, exactly: `<p class="concept">Concept design by Nodeform Labs — placeholder images; content for
  illustration only. <a href="https://nodeformlabs.co.uk">nodeformlabs.co.uk</a></p>`
- Any form must be non-functional: no `action` URL, and a note that it is a demo.
- No analytics, trackers, pixels or cookies of any kind.

## Finish
Check your files against every rule above. The LAST line of your final message must be exactly one of:
`RESULT: ok` or `RESULT: fail <short reason>`.
