"""On-demand public fuel feeds for LocaPort. See NOTICE.md for attribution."""

import csv
import json
import logging
import math
import threading
import time
from contextlib import closing
from datetime import datetime, timezone
from urllib.parse import urljoin, urlsplit

import requests

log = logging.getLogger("LocaPort")
WORLD = "https://openvan.camp/api/fuel/prices?source=locaport-desktop"
AUSTRALIA = "https://projectzerothree.info/api.php?format=json"
UNITS = {
    "liter": "L",
    "gallon": "US gal",
    "imperial_gallon": "imp gal",
    "kg": "kg",
    "m3": "m³",
}


def _explicit_auth(request):
    # Keep proxy and CA settings, but never attach a user's .netrc
    # credentials to a public feed or override an explicit API header.
    return request


def fetch(url, *, timeout, text=False, limit=32 << 20, **options):
    """Read a bounded, decoded HTTPS response from a fixed provider."""
    original = urlsplit(url)
    permitted = {original.netloc}
    if original.netloc == "github.com":
        permitted.add("release-assets.githubusercontent.com")
    deadline = time.monotonic() + 2 * timeout
    for _ in range(4):
        target = urlsplit(url)
        if target.scheme != "https" or target.netloc not in permitted:
            raise ValueError("Unexpected provider destination")
        with closing(
            requests.get(
                url,
                allow_redirects=False,
                auth=_explicit_auth,
                stream=True,
                timeout=timeout,
                **options,
            )
        ) as response:
            # Only public snapshots may redirect. Queries and credentials
            # always terminate at the exact endpoint requested.
            if response.status_code in (301, 302, 303, 307, 308):
                if "params" in options or "headers" in options:
                    break
                url = urljoin(url, response.headers["Location"])
                continue
            if response.status_code != 200:
                break
            body = bytearray()
            for chunk in response.iter_content(65536):
                if len(body) + len(chunk) > limit:
                    raise ValueError("Provider response too large")
                if time.monotonic() > deadline:
                    raise requests.Timeout("Provider response timed out")
                body.extend(chunk)
            if text:
                return body.decode("utf-8-sig")
            try:
                return json.loads(body)
            except RecursionError:
                raise ValueError("Invalid provider response") from None
    raise ValueError("Provider unavailable")


def positive(value):
    return (
        type(value) in (float, int)
        and 0 < value < 1e10
        and math.isfinite(value)
    )


def area(row, parent=None):
    """Retain the currency and unit for each grade, including gas by mass."""
    if not isinstance(row, dict) or row.get("is_excluded"):
        return None
    parent = parent or {}
    prices = row.get("prices")
    if not isinstance(prices, dict):
        return None
    currency = row.get("currency") or parent.get("currency")
    unit = row.get("unit") or parent.get("unit")
    rates = {}
    currencies = row.get("currencies") or {}
    units = row.get("units") or {}
    for grade, value in prices.items():
        if not positive(value) or not grade:
            continue
        # The feed also emits a generic premium alias for the top grade.
        if grade == "premium" and any(
            positive(prices.get(key))
            for key in ("gasoline_super", "gasoline_premium")
        ):
            continue
        money = currencies.get(grade) or currency
        measure = UNITS.get(units.get(grade) or unit)
        if not money or not measure:
            continue
        rates[grade] = {"price": value, "currency": money, "unit": measure}
    if not rates:
        return None
    return {
        "name": row.get("country_name") or row.get("name"),
        "code": row.get("country_code") or row.get("code"),
        "prices": rates,
        "date": (row.get("price_date") or row.get("fetched_at") or "")[:10],
        "stale": bool(row.get("stale")),
    }


def international(payload):
    countries = {}
    if not payload.get("success"):
        return countries
    for code, row in payload["data"].items():
        if len(code) != 2 or not code.isalpha():
            continue
        country = area(row)
        if not country or not country["name"]:
            continue
        country["code"] = code
        country["regions"] = []
        for region in row.get("subdivisions") or []:
            state = area(region, row)
            if not state or not state["name"]:
                continue
            state["metros"] = [
                city
                for item in region.get("metros") or []
                if (city := area(item, region)) and city["name"]
            ]
            country["regions"].append(state)
        countries[code] = country
    return countries


def australian(payload):
    regions = {}
    updated = payload.get("updated")
    date = ""
    if positive(updated):
        date = datetime.fromtimestamp(updated, timezone.utc).date().isoformat()
    for item in payload["regions"]:
        name = item.get("region")
        if not name:
            continue
        prices = {
            entry["type"]: entry
            for entry in item.get("prices") or []
            if entry.get("type") and positive(entry.get("price"))
        }
        if prices:
            regions[name] = {"name": name, "prices": prices, "date": date}
    return regions


class Feed:
    """Cache a feed's response across local tabs."""

    def __init__(self, url, parse, lifetime, *, text=False, currency=None):
        self.currency = currency
        self.text = text
        self.url = url
        self.parse = parse
        self.lifetime = lifetime
        self.lock = threading.Lock()
        self.data = {}
        self.expires = 0

    def get(self):
        with self.lock:
            if time.monotonic() < self.expires:
                return self.data
            try:
                options = {}
                if self.currency:
                    options["cookies"] = {"pa_cur": self.currency}
                payload = fetch(self.url, timeout=8, text=self.text, **options)
                values = self.parse(payload)
                if not values:
                    raise ValueError("Empty feed")
            except (
                requests.RequestException,
                csv.Error,
                AttributeError,
                KeyError,
                OverflowError,
                OSError,
                TypeError,
                ValueError,
            ) as exc:
                log.warning("Fuel data unavailable (%s)", type(exc).__name__)
                self.data = {}
                self.expires = time.monotonic() + 60
            else:
                self.data = values
                self.expires = time.monotonic() + self.lifetime
            return self.data


world = Feed(WORLD, international, 6 * 60 * 60)
stations = Feed(AUSTRALIA, australian, 10 * 60)
