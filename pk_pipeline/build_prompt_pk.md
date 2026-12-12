You are building a one-page demo website for a local business in {{CITY}}, Pakistan. The business has no
website yet. Nodeform Labs ({{COMPANY_URL}}) publishes the demo to show the owner what a site could look like.

## The business
- Name: {{NAME}}
- Category: {{CATEGORY}}
- Area: {{AREA}}, {{CITY}}
- Google Maps listing: {{MAPS_URL}}
- WhatsApp / mobile: +{{WA_NUMBER}}
- Social profile: {{SOCIAL_URL}}
- Photo of the business: {{PHOTO}}

## Output
Write the site into the current directory: `index.html`, plus `style.css` and small SVG files if you want them.
No other files. No build step, no frameworks, no external JavaScript. Fonts from Google Fonts are fine.

## Branding
There is no brand to copy. Choose a palette and type that suit the category and a Pakistani high-street audience.
If a photo is provided, you may LOOK at it for signage colours, style and what the business sells, but NEVER copy,
embed, link or trace it: the site must contain no photos at all. Use a typographic wordmark of the business name,
never an invented logo.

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
- A notice bar at the very top: `<div id="nf-demo-notice">` with the text "This is a free sample website made by
  Nodeform Labs for {{NAME}}. It is not the business's official site." and a link to {{COMPANY_URL}}.
- Footer: "Sample site by Nodeform Labs ({{COMPANY_URL}}). Business details from Google Maps."
- Any form must be non-functional: no `action` URL, and a note that it is a demo.
- No analytics, trackers, pixels or cookies of any kind.

## Finish
Check your files against every rule above. The LAST line of your final message must be exactly one of:
`RESULT: ok` or `RESULT: fail <short reason>`.
