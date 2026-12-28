"""Extra public city listings. Require a station-level grade and exact pin."""

import json
import re
import unicodedata
from collections import defaultdict
from datetime import date, timedelta
from functools import cache, lru_cache
from html import unescape

import pycountry

if __package__:
    from . import city_prices, fuel, fuel_regions, stations
else:
    import city_prices
    import fuel
    import fuel_regions
    import stations


@lru_cache(maxsize=24)
def page(url):
    # Only one on-demand city listing per provider, never follow page URLs.
    return fuel.Feed(url, lambda text: text, 600, text=True)


def plain(text):
    return " ".join(unescape(re.sub("<[^>]*>", " ", text)).split())


def street(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    for part in ("丁目", "番地", "番", "号"):
        text = text.replace(part, "-")
    return re.sub(r"[^\w]+", "-", text).strip("-")


@cache
def pumps(country):
    index = defaultdict(set)
    for brand, address, lat, lng in fuel_regions.read_data("pumps-" + country):
        if country == "JP":
            address = re.sub(
                r"^(東京都|北海道|大阪府|京都府|.{2,3}?県)", "", address
            )
        index[brand, street(address)].add((lat, lng))
    return index


def pin(country, brand, address, centre, limit):
    # A city centre is never a substitute for a station coordinate.
    matches = [
        (y, x)
        for y, x in pumps(country).get((brand, street(address)), ())
        if stations.distance_km(*centre, {"lat": y, "lng": x}) <= limit
    ]
    return matches[0] if len(matches) == 1 else None


@cache
def places():
    return fuel_regions.read_data("places")


def closest(country, lat, lng):
    nearby = []
    for y, x, *details in places()[country]:
        if abs(y - lat) > 0.5:
            continue
        distance = stations.distance_km(lat, lng, {"lat": y, "lng": x})
        if distance <= 50:
            nearby.append((distance, *details))
    return sorted(nearby)


GRADES = {"Regular": "ord", "Premium": "sup", "Diesel": "die"}


def sentinelle(html, country, grade):
    selection = f'<option value="{GRADES[grade]}" selected>'
    measure = "CAD cents/L" if country == "CA" else "USD / US gal"
    if selection not in html or f"Reported price ({measure})" not in html:
        return []
    centre = re.search(
        r"Reference point: ([-.\d]+), ([-.\d]+) · ([.\d]+) km", html
    )
    if not centre:
        return []
    y, x, reach = map(float, centre.groups())
    rows = []
    for body in re.findall(r"<tr>(.*?)</tr>", html, re.S):
        cells = re.findall(r"<td>(.*?)</td>", body, re.S)
        if len(cells) < 2 or not re.fullmatch(r"\d+(?:\.\d+)?", cells[1]):
            continue
        try:
            name, detail = re.split("<br ?/?>", cells[0])[:2]
            address = plain(detail)
            road = address.split(" — ")[0].split(",")[0]
            point = pin(
                country, plain(name), road, (y, x), min(50, reach + 0.1)
            )
            if point:
                rows.append(
                    stations.report(
                        name=plain(name),
                        address=address,
                        region="",
                        grade=grade,
                        price=float(cells[1])
                        / (100 if country == "CA" else 1),
                        currency="CAD" if country == "CA" else "USD",
                        unit="L" if country == "CA" else "US gal",
                        lat=point[0],
                        lng=point[1],
                        # The page timestamps its source, not this price.
                        observed=None,
                    )
                )
        except stations.BAD_ROW:
            continue
    return rows


def posted(html, grade):
    """Pair US listings by URL within the page. Ignore regional estimates."""
    prices = {}
    for table in re.findall("<tr[^>]*>(.*?)</tr>", html, re.S):
        link = re.search(r'<a href="(/[^"]+)"', table)
        if link:
            prices[link[1]] = dict(
                re.findall(
                    r'data-label="([A-Za-z]+)">\$([\d.]+)',
                    table,
                )
            )
    rows = []
    for item in html.split('<li class="st"')[1:]:
        item = item.split("</li>", 1)[0]
        attrs = dict(re.findall(r'data-(lat|lon|price)="([-.\d]+)"', item))
        link = re.search(r'<h3><a href="(/[^"]+)">(.*?)</a>', item)
        if not link:
            continue
        price = prices.get(link[1], {}).get(grade)
        if grade == "Regular" and "Posted regular" in item:
            price = attrs.get("price") or price
        if price:
            name, _, address = plain(link[2]).partition(", ")
            try:
                rows.append(
                    stations.report(
                        name=name,
                        address=address,
                        region="",
                        grade=grade,
                        price=price,
                        currency="USD",
                        unit="US gal",
                        lat=attrs["lat"],
                        lng=attrs["lon"],
                        observed=None,
                    )
                )
            except stations.BAD_ROW:
                continue
    return rows


JP_GRADES = {"Regular": "レギュラー", "Premium": "ハイオク", "Diesel": "軽油"}


def japan(html, grade, centre):
    # The municipal page publishes structured coordinates for a subset
    # of the cards. Join by station ID, never by order in the ranking.
    pins = {}
    for raw in re.findall(
        r'<script type="application/ld\+json">(.*?)</script>', html, re.S
    ):
        try:
            data = json.loads(raw)
            if data.get("@type") == "GasStation":
                ref = data["url"].split("/")[-1]
                geo = data["geo"]
                pins[ref] = (
                    data["name"],
                    data["address"]["streetAddress"],
                    geo["latitude"],
                    geo["longitude"],
                )
        except stations.BAD_ROW:
            continue
    offers = {}
    for ref, body in re.findall(
        r'<a [^>]*href="/stations/(\d+)"[^>]*>(.*?)</a>', html, re.S
    ):
        line = plain(body)
        price = re.search(
            JP_GRADES[grade] + r"\s+(\d{2,3})\b(?:\s+(\d+)\s*日前)?", line
        )
        if not price:
            continue
        try:
            if ref in pins:
                name, address, y, x = pins[ref]
            else:
                prefix = line.split("レギュラー")[0]
                if "ENEOS" not in prefix or "·" not in prefix:
                    continue
                name, address = prefix.split("·", 1)
                name = re.sub(r"^\d+\s+", "", name).strip()
                address = re.sub(r"\s+\d+\s*日前更新.*", "", address).strip()
                address = re.sub(
                    r"^(東京都|北海道|大阪府|京都府|.{2,3}?県)", "", address
                )
                point = pin("JP", "ENEOS", address, centre, 40)
                if not point:
                    continue
                y, x = point
            if "本社" in name:
                continue
            day = None
            if price[2]:
                day = (
                    date.today() - timedelta(days=int(price[2]))
                ).isoformat()
            offers[ref] = stations.report(
                name=name,
                address=address,
                region="",
                grade=grade,
                price=price[1],
                currency="JPY",
                unit="L",
                lat=y,
                lng=x,
                observed=day,
            )
        except stations.BAD_ROW:
            continue
    return list(offers.values())


def reports(country, grade, lat, lng, city=None, state=None):
    """Use local names and fixed provider URLs for one city."""
    nearby = closest(country, lat, lng)
    if not nearby:
        return
    if country == "JP":
        if grade not in JP_GRADES:
            return
        prefecture = nearby[0][2]
        root = "https://gasmap.jp/" + prefecture
        index = page(root).get()
        if not index:
            return
        paths = set(
            re.findall(r'href="/' + prefecture + r'/([a-z0-9-]+)"', index)
        )
        for _, area, region in nearby:
            if region == prefecture and area in paths:
                html = page(root + "/" + area).get()
                if html:
                    yield "GasMap Japan", japan(html, grade, (lat, lng))
                return
        return
    if grade not in stations.STANDARD:
        return
    match = next(
        (
            r
            for r in nearby
            if r[2] == state
            and city_prices.slug(r[1]) == city_prices.slug(city or "")
        ),
        nearby[0],
    )
    _, town, province, identifier = match
    place = city_prices.slug(town)
    if country == "US":
        region = pycountry.subdivisions.get(code="US-" + province)
        if region:
            path = city_prices.slug(region.name) + "/" + place
            html = page("https://gasprices.fyi/" + path + "/").get()
            if html:
                yield "gasprices.fyi", posted(html, grade)
    if grade in GRADES:
        prefix = "united-states" if country == "US" else "canada"
        url = (
            "https://groupesentinelle.ca/auto/en/stations/"
            f"{prefix}/{place}-{identifier}/?c={GRADES[grade]}"
        )
        html = page(url).get()
        if html:
            yield "Sentinelle Auto", sentinelle(html, country, grade)
