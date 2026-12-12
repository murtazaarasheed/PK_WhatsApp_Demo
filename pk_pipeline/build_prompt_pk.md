You are building a one-page demo website for a local business in {{CITY}}, Pakistan. The business has no
website yet. Nodeform Labs ({{COMPANY_URL}}) publishes the demo to show the owner what a site could look like.

## The business
- Name: {{NAME}}
- Category: {{CATEGORY}}
- Area: {{AREA}}, {{CITY}}
- Google Maps listing: {{MAPS_URL}}
- WhatsApp / mobile: +{{WA_NUMBER}}
- Social profile: {{SOCIAL_URL}}

## Output
Write the site into the current directory: `index.html`, `style.css` and, if needed, a small `script.js`
(menu toggle and the like; no network calls). No other files, no image files. No build step, no frameworks, no
external JavaScript. Fonts from Google Fonts are fine. Use inline SVG for icons.

## Branding
There is no brand to copy. Choose a palette and type that suit the category and a Pakistani high-street audience.
Use no photos at all. Use a typographic wordmark of the business name, never an invented logo.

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
