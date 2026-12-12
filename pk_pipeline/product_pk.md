# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Plain static HTML and CSS: `index.html`, `style.css`, and an optional small `script.js`. No framework, build
step, package manager or external JavaScript. Fonts may load from Google Fonts. Decided by Nodeform Labs; not open.

## Users

Customers of {{NAME}}, a {{CATEGORY}} in {{AREA}}, {{CITY}}, Pakistan. Mostly local people on mid-range or cheap
Android phones (360 px wide, often on mobile data), reading in English, who want to know what the business offers
and how to reach it. They act by opening WhatsApp or calling.

The first reader is the owner of {{NAME}}, who receives a link to this page on WhatsApp and decides whether they
want a website like it. The page must make them think "that is my business, done properly".

## Product Purpose

A one-page website for {{NAME}}, which has no website today. Success is a visitor tapping "Chat on WhatsApp" or
"Call us", and the owner recognising their business in it. There is no sign-up, checkout, booking or account.

## Positioning

The only proper website on its street: clear, fast and specific to this {{CATEGORY}} in {{AREA}}, where competitors
have a Google listing at best. It should feel like it belongs to this business and this city, not like a template.

## Operating Context

- Visitors arrive from a WhatsApp link or a Google Maps listing, on a phone, often outdoors or in a shop.
- One scroll: who the business is, what it offers, where it is, how to get in touch.
- Contact is WhatsApp (https://wa.me/{{WA_NUMBER}}) and phone (tel:+{{WA_NUMBER}}) only. No working forms.
- Google Maps listing: {{MAPS_URL}}. Link to it; never embed a map.
- Social profile: {{SOCIAL_URL}} (link only when not "(none)"; never fetch or copy from it).

## Capabilities and Constraints

- Static files only, published as a demo at a Nodeform Labs URL and removed after 14 days.
- No image files and no photos of any kind: inline SVG is the only imagery. No raster images, no image generation.
- A typographic wordmark of the business name, never an invented logo.
- Fast on a cheap phone: small CSS, no heavy assets, no autoplay, motion that respects reduced-motion.
- No analytics, trackers, pixels or cookies. Any form is non-functional: no `action` URL, and says it is a demo.
- `<meta name="robots" content="noindex, nofollow">` in the head.
- First thing in `<body>`, verbatim, a notice bar saying this is an unofficial design concept by Nodeform Labs;
  in the footer, verbatim, the concept-design line. The build prompt gives the exact markup. These two are the only
  Nodeform Labs branding on the page; the design itself belongs to {{NAME}}, not to Nodeform Labs.

## Brand Commitments

- Name: **{{NAME}}**, exactly as written, set as a typographic wordmark.
- No existing brand, colours, fonts or logo are known. The visual world is open and must suit a {{CATEGORY}} in
  {{CITY}}, Pakistan.
- Voice: warm, plain English, short declarative headlines, no hype.

## Evidence on Hand

- The name, the category ({{CATEGORY}}), the area ({{AREA}}, {{CITY}}), the WhatsApp number and the Google Maps
  listing. Nothing else.
- **Absent, and not to be fabricated:** services, products, prices, menus, opening hours, years in business,
  awards, staff names, reviews, ratings, testimonials, customer counts, certifications. Where such facts would go,
  use clearly marked placeholders such as "Your services and prices here".

## Product Principles

1. **Show, don't claim.** Specific structure for this category (a menu or price list for food and salons, a
   catalogue for shops, services and timings for clinics) beats generic praise.
2. **Never invent a fact.** Placeholders are labelled as placeholders, at a glance.
3. **One action.** WhatsApp is the primary action everywhere; calling is second.
4. **It belongs to the business.** The page looks like this business and city, not like Nodeform Labs and not
   like the last demo.

## Accessibility & Inclusion

Body text at least 4.5:1 contrast, tap targets at least 44 px, readable at 360 px and up to desktop, works without
JavaScript, keyboard focus visible, reduced-motion respected.
