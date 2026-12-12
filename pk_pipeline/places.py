"""Google Places API (New): Text Search and Place Photos, every request counted against the caps first."""
from __future__ import annotations

from typing import Optional

import requests

from pk_pipeline.usage import CapReached, GoogleUsage

SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
PHOTO_URL = "https://places.googleapis.com/v1/{name}/media"
# websiteUri and the phone numbers make this the Text Search Enterprise SKU (1,000 free a month);
# the other fields are in the same SKU at no extra cost.
FIELDS = ",".join("places." + f for f in (
    "id", "displayName", "businessStatus", "websiteUri", "nationalPhoneNumber", "internationalPhoneNumber",
    "googleMapsUri", "primaryTypeDisplayName", "photos")) + ",nextPageToken"


class PlacesError(Exception):
    pass


class PlacesClient:
    def __init__(self, api_key: str, usage: GoogleUsage, session: Optional[requests.Session] = None,
                 timeout: int = 20):
        self.api_key, self.usage = api_key, usage
        self.session = session or requests.Session()
        self.timeout = timeout

    def text_search(self, query: str, pages: int = 1, region: str = "PK", language: str = "en") -> list[dict]:
        """Raw place dicts from up to ``pages`` result pages (20 each, at most 3; each page is a billed request).
        If a cap runs out after the first page, the pages already fetched are returned."""
        out: list[dict] = []
        token = ""
        for _ in range(min(pages, 3)):
            try:
                places, token = self._page(query, token, region, language)
            except CapReached:
                if not out:
                    raise
                break
            out += places
            if not token:
                break
        return out

    def _page(self, query: str, token: str, region: str, language: str) -> tuple[list[dict], str]:
        if not self.api_key:
            raise PlacesError("GOOGLE_MAPS_API_KEY is not set")
        # Counted before the call: a request that reaches Google may be billed even if the reply is lost.
        self.usage.take("search")
        body = {"textQuery": query, "regionCode": region, "languageCode": language, "pageSize": 20}
        if token:
            body["pageToken"] = token
        headers = {"X-Goog-Api-Key": self.api_key, "X-Goog-FieldMask": FIELDS}
        data = self._json(self._send("post", SEARCH_URL, json=body, headers=headers))
        return data.get("places", []) or [], data.get("nextPageToken") or ""

    def photo(self, name: str, out_path: str, max_width: int = 1200) -> None:
        """Download one place photo (Place Photos SKU, counted separately) to ``out_path``."""
        if not self.api_key:
            raise PlacesError("GOOGLE_MAPS_API_KEY is not set")
        self.usage.take("photo")
        resp = self._send("get", PHOTO_URL.format(name=name), params={"maxWidthPx": max_width},
                          headers={"X-Goog-Api-Key": self.api_key})
        with open(out_path, "wb") as f:
            f.write(resp.content)

    def _send(self, method: str, url: str, **kwargs) -> requests.Response:
        try:
            resp = getattr(self.session, method)(url, timeout=self.timeout, **kwargs)
        except requests.RequestException as exc:
            raise PlacesError(f"Google Places unreachable ({exc.__class__.__name__})") from exc
        if resp.status_code in (401, 403):
            raise PlacesError("Google Places rejected the API key (enable Places API (New) and billing)")
        if resp.status_code == 429:
            raise PlacesError("Google Places quota exceeded")
        if resp.status_code >= 400:
            raise PlacesError(f"Google Places returned HTTP {resp.status_code}")
        return resp

    @staticmethod
    def _json(resp: requests.Response) -> dict:
        try:
            return resp.json()
        except ValueError as exc:
            raise PlacesError("Google Places returned an unreadable response") from exc
