"""Supplement radius searches with public city listings."""

import csv
import re
import threading
import time
import unicodedata
from collections import OrderedDict
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlsplit

import pycountry

if __package__:
    from . import fuel, fuel_money, stations
else:
    import fuel
    import fuel_money
    import stations

GRADES = {
    "Regular": "",
    "Midgrade": "midgrade",
    "Premium": "premium",
    "Diesel": "diesel",
}


def slug(text):
    ascii_name = unicodedata.normalize("NFKD", text).encode("ascii", "ignore")
    return re.sub("[^a-z0-9]+", "-", ascii_name.decode().lower()).strip("-")


def city_grades(country):
    if country in ("US", "CA"):
        return GRADES
    if country in ("IE", "GB"):
        return {"E10": "", "B7": "diesel"}
    if country == "AU":
        return {"U95": "", "B7": "diesel"}
    if country == "MX":
        return {"B7": "diesel"}
    if country in stations.CITY_MARKETS:
        return {"RON95": "", "RON98": "midgrade", "B7": "diesel"}
    return {}


def city_path(city, country):
    if country in ("US", "CA"):
        return slug(city)
    # The international index replaces non-ASCII characters with
    # separators (Zürich becomes z-rich). Prague lists districts only.
    if country == "CZ" and city in ("Prague", "Královské Vinohrady"):
        return "prague-4"
    return re.sub("[^a-z0-9]+", "-", city.lower()).strip("-") or slug(city)


def city_url(city, state, grade, country):
    grades = city_grades(country)
    if (
        not isinstance(city, str)
        or len(city) > 100
        or not slug(city)
        or grade not in grades
    ):
        raise ValueError
    if country in ("US", "CA"):
        if not isinstance(state, str) or not re.fullmatch("[A-Z]{2}", state):
            raise ValueError
        region = pycountry.subdivisions.get(code=country + "-" + state)
        if not region:
            raise ValueError
    city_name = city_path(city, country)
    path = (
        f"state/{slug(region.name)}/{slug(city)}"
        if country == "US"
        else f"country/{stations.CITY_MARKETS[country]}/{city_name}"
    )
    suffix = "/fuel/" + grades[grade] if grades[grade] else ""
    return "https://gasdip.com/" + path + suffix


class CityPrices(HTMLParser):
    """Read only priced rows, never the city summary or unpriced listings."""

    def __init__(self, url, city, state, grade, country):
        super().__init__()
        self.url, self.city, self.state, self.grade = url, city, state, grade
        self.matches_grade = False
        self.country = country
        self.currency = "USD" if country == "US" else None
        self.rows = []
        self.row = None
        self.field = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        href = attrs.get("href") or ""
        if tag == "option" and "selected" in attrs:
            if re.fullmatch("[A-Z]{3}", attrs.get("value") or ""):
                self.currency = attrs["value"]
        if tag == "a" and "fuel" in classes and "on" in classes:
            self.matches_grade = urljoin(self.url, href) == self.url
        if tag == "li" and "row" in classes:
            self.row = {"price": attrs.get("data-p")}
            self.field = None
        if not self.row:
            return
        if tag == "span":
            self.field = next(
                (c for c in classes if c in ("r-name", "r-addr", "r-price")),
                None,
            )
        if tag == "time" and attrs.get("datetime"):
            self.row["date"] = attrs["datetime"][:10]
        if tag == "a" and "r-go" in classes:
            # Read the coordinates printed in the directions link. Never
            # follow a provider-supplied URL.
            query = parse_qs(urlsplit(href).query)
            self.row["point"] = query.get("destination", [""])[0]

    def handle_data(self, text):
        if self.row and self.field:
            self.row[self.field] = self.row.get(self.field, "") + text

    def handle_endtag(self, tag):
        if tag == "span" or (tag == "b" and self.field == "r-price"):
            self.field = None
        if tag != "li" or not self.row:
            return
        row, self.row = self.row, None
        try:
            lat, lng = row["point"].split(",")
            unit = "gal" if self.country == "US" else "L"
            amount = re.fullmatch(
                r"(?:[A-Z]{1,3}\s*)?[$€£¥]?([0-9.]+)/" + unit,
                row["r-price"].strip(),
            )
            if not amount or not self.currency:
                return
            # US listings expose a second price in the row attribute.
            if self.country == "US" and float(amount[1]) != float(
                row["price"]
            ):
                return
            address = row["r-addr"].strip()
            if self.city.casefold() not in address.casefold():
                address += ", " + self.city
            report = stations.report(
                name=row["r-name"],
                address=address,
                region=self.state or "",
                grade=self.grade,
                price=amount[1],
                currency=self.currency,
                unit="US gal" if unit == "gal" else unit,
                lat=lat,
                lng=lng,
                observed=row.get("date"),
            )
        except stations.BAD_ROW:
            return
        self.rows.append(report)


def city_feed(city, state, grade, country):
    url = city_url(city, state, grade, country)

    def parse(html):
        parser = CityPrices(url, city, state, grade, country)
        parser.feed(html)
        parser.close()
        return parser.rows if parser.matches_grade else []

    # Use the public currency preference, then read the actual currency
    # from the returned page. Some markets only offer USD.
    return fuel.Feed(
        url, parse, 600, text=True, currency=fuel_money.CURRENCIES[country]
    )


city_cache = OrderedDict()
cache_lock = threading.Lock()


def city_reports(city, state, grade, country):
    """Reuse other fresh city listings without requesting adjacent towns."""
    current = None
    with cache_lock:
        if city:
            key = (country, grade, state, city)
            if key not in city_cache:
                city_cache[key] = city_feed(city, state, grade, country)
                if len(city_cache) > 32:
                    city_cache.popitem(last=False)
            current = city_cache[key]
            city_cache.move_to_end(key)
        others = [
            feed
            for key, feed in reversed(city_cache.items())
            if key[:2] == (country, grade) and feed is not current
        ]
    primary = current.get() if current else []
    rows = list(primary)
    for feed in others:
        if time.monotonic() < feed.expires:
            rows.extend(feed.data)
    # A single station can appear on more than one city's page.
    unique = {}
    for row in rows:
        point = (row["lat"], row["lng"], row["name"])
        unique.setdefault(point, row)
    return list(unique.values()), bool(primary)


# Read the public fuel table's embedded records as text. Never evaluate
# scripts or fetch a URL from a record. Fail closed on an unknown layout.
PILOT_LOCATION = re.compile(
    r'\{locationId:"(\d+)",city:"([^"]+)",state:"([A-Z]{2})",'
    r'country:"(United States|Canada)",interstate:"[^"]*",'
    r"fuelPrices:\[([^\]]+)\]"
)
PILOT_PRICE = re.compile(
    r'\{description:"([^"]+)",price:([0-9.]+)(,isE15:true)?\}'
)
PILOT_GRADES = {
    "Unleaded": "Regular",
    "Plus": "Midgrade",
    "Super": "Premium",
    "Auto Diesel": "Diesel",
}


def pilot_reports(html):
    path = Path(__file__).parent / "static" / "pilot-pumps.csv"
    with path.open(encoding="utf-8", newline="") as file:
        pumps = {row["id"]: row for row in csv.DictReader(file)}
    results = {"US": [], "CA": []}
    for match in PILOT_LOCATION.finditer(html):
        ref, city, state, country, prices = match.groups()
        code = "US" if country == "United States" else "CA"
        pump = pumps.get(ref)
        if (
            not pump
            or pump["country"] != code
            or pump["state"] != state
            or slug(pump["city"]) != slug(city)
        ):
            continue
        rates = {}
        for item, value, e15 in PILOT_PRICE.findall(prices):
            if e15 and item != "Unleaded":
                continue
            grade = "E15" if e15 else PILOT_GRADES.get(item)
            if grade:
                rates[grade] = value
        for grade, price in rates.items():
            try:
                results[code].append(
                    stations.report(
                        name=pump["name"] + " #" + ref,
                        address=", ".join(
                            filter(None, [pump["street_address"], city])
                        ),
                        region=state,
                        grade=grade,
                        price=price,
                        currency="USD" if code == "US" else "CAD",
                        unit="US gal" if code == "US" else "L",
                        lat=pump["lat"],
                        lng=pump["lng"],
                        observed=None,
                    )
                )
            except stations.BAD_ROW:
                continue
    return {code: rows for code, rows in results.items() if rows}


pilot = fuel.Feed(
    "https://pilotcompany.com/fuel-prices", pilot_reports, 1800, text=True
)
