"""Find Pakistani small businesses with no website and a mobile (WhatsApp) number (plan §5)."""
from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from typing import Callable, Optional
from urllib.parse import urlparse

from pk_pipeline.db import now_iso
from pk_pipeline.places import PlacesClient
from pk_pipeline.usage import CapReached

# A websiteUri on one of these hosts is only a social profile, so the business still has no website.
SOCIAL_HOSTS = ("facebook.com", "fb.com", "instagram.com", "wa.me", "api.whatsapp.com", "linktr.ee",
                "tiktok.com", "youtube.com", "sites.google.com", "business.site")
CHAIN_THRESHOLD = 3  # the same mobile on this many places is a chain or an agency: skipped


def queries(city: str, areas: list[str], categories: list[str]) -> list[tuple[str, str, str]]:
    """(area, category, query text) for every area × category."""
    return [(a, c, f"{c} in {a}, {city}, Pakistan") for a in areas for c in categories]


def plan_run(city: str, areas: list[str], categories: list[str], pages_per_query: int) -> tuple[int, int]:
    """Number of queries, and the most Google requests the run can use."""
    n = len(queries(city, areas, categories))
    return n, n * min(max(pages_per_query, 1), 3)


def mobile(place: dict) -> Optional[str]:
    """Pakistani mobile as 92XXXXXXXXXX, or None (landline or missing)."""
    for field in ("internationalPhoneNumber", "nationalPhoneNumber"):
        digits = re.sub(r"\D", "", place.get(field) or "")
        if re.fullmatch(r"923\d{9}", digits):
            return digits
        if re.fullmatch(r"03\d{9}", digits):
            return "92" + digits[1:]
    return None


def social_only(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == h or host.endswith("." + h) for h in SOCIAL_HOSTS)


def discover(conn: sqlite3.Connection, client: PlacesClient, city: str, areas: list[str], categories: list[str],
             pages_per_query: int = 1, progress: Optional[Callable[[int, int], None]] = None) -> dict:
    counts = dict(scanned=0, no_website=0, mobile=0, chains=0, new=0, duplicates=0, cap_reached=0)
    found: dict[str, tuple[dict, str, str, str]] = {}  # place_id -> (place, area, category, wa_number)
    todo = queries(city, areas, categories)
    for i, (area, category, text) in enumerate(todo):
        try:
            places = client.text_search(text, pages_per_query)
        except CapReached:
            counts["cap_reached"] = 1
            break
        for p in places:
            counts["scanned"] += 1
            website = p.get("websiteUri") or ""
            if p.get("businessStatus") != "OPERATIONAL" or (website and not social_only(website)):
                continue
            counts["no_website"] += 1
            wa = mobile(p)
            if wa and p.get("id") and (p.get("displayName") or {}).get("text"):
                counts["mobile"] += 1
                found.setdefault(p["id"], (p, area, category, wa))
        if progress:
            progress(i + 1, len(todo))

    stored = {r[0]: r[1] for r in conn.execute("SELECT place_id, wa_number FROM pk_leads WHERE name <> ''")}
    per_number = Counter(stored.values())
    per_number.update(wa for pid, (*_, wa) in found.items() if pid not in stored)
    now = now_iso()
    for place_id, (p, area, category, wa) in found.items():
        existing = conn.execute("SELECT name, status FROM pk_leads WHERE place_id = ?", (place_id,)).fetchone()
        if existing and (existing["name"] or existing["status"] == "dnc"):
            counts["duplicates"] += 1  # includes do-not-contact rows, which are never touched
            continue
        if per_number[wa] >= CHAIN_THRESHOLD:
            counts["chains"] += 1
            continue
        website = p.get("websiteUri") or ""
        photos = json.dumps([x["name"] for x in (p.get("photos") or [])[:2] if x.get("name")])
        row = (place_id, p["displayName"]["text"], category, area, city, p.get("googleMapsUri", ""), wa,
               website if social_only(website) else "", photos, now, now, now)
        # A row blanked by the retention rule is filled in again; anything else was skipped above.
        conn.execute("""INSERT INTO pk_leads(place_id, name, category, area, city, maps_url, wa_number, social_url,
                          photo_names, google_fetched_at, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                        ON CONFLICT(place_id) DO UPDATE SET name = excluded.name, category = excluded.category,
                          area = excluded.area, city = excluded.city, maps_url = excluded.maps_url,
                          wa_number = excluded.wa_number, social_url = excluded.social_url,
                          photo_names = excluded.photo_names, google_fetched_at = excluded.google_fetched_at,
                          updated_at = excluded.updated_at
                        WHERE pk_leads.name = '' AND pk_leads.status <> 'dnc'""", row)
        counts["new"] += 1
    conn.commit()
    return counts


def mark_dnc(conn: sqlite3.Connection, ids: list[int]) -> None:
    conn.executemany("UPDATE pk_leads SET status = 'dnc', updated_at = ? WHERE id = ?", [(now_iso(), i) for i in ids])
    conn.commit()


def queue_build(conn: sqlite3.Connection, ids: list[int]) -> int:
    """Queue (or re-queue) leads for a demo build. Do-not-contact leads are never queued."""
    cur = conn.executemany("UPDATE pk_leads SET status = 'new', notes = NULL, updated_at = ? "
                           "WHERE id = ? AND status <> 'dnc' AND name <> ''", [(now_iso(), i) for i in ids])
    conn.commit()
    return cur.rowcount
