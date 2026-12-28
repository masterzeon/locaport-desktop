"""Combine individual price reports and enforce one radius across markets."""

import math
import os
import re
import time
from collections import defaultdict
from itertools import product

import pycountry
import requests

if __package__:
    from . import (
        city_prices,
        fuel,
        fuel_money,
        fuel_regions,
        irish_prices,
        japan_prices,
        retail_prices,
        stations,
    )
else:
    import city_prices
    import fuel
    import fuel_money
    import fuel_regions
    import irish_prices
    import japan_prices
    import retail_prices
    import stations


# Optional operator-provided HERE Fuel Prices access. Never include the
# credential in browser data, exception messages, redirects or logs.
HERE_GRADES = {
    "Regular": "2",
    "Midgrade": "3",
    "Premium": "4",
    "Diesel": "1",
    "B7": "1",
    "U91": "36",
    "E5": "33",
    "E10": "43",
    "LPG": "14",
}


def here_reports(markets, fuel_id, lat, lng, key, radius_km):
    codes = {
        pycountry.countries.get(alpha_2=country).alpha_3: country
        for country in markets
    }
    radius = math.ceil(radius_km * 1000)
    offset = 0
    deadline = time.monotonic() + 60
    while True:
        if time.monotonic() > deadline:
            raise ValueError("Fuel provider timed out")
        page = fuel.fetch(
            "https://fuel.hereapi.com/v3/stations",
            params={
                "in": f"circle:{lat},{lng};r={radius}",
                "fuelTypes": fuel_id,
                "offset": offset,
                "apiKey": key,
            },
            timeout=12,
        )
        for item in page["stations"]:
            try:
                address = item["address"]
                country = codes[address["countryCode"]]
                for price in item["prices"]:
                    if str(price["fuelType"]) != fuel_id or not price.get(
                        "price"
                    ):
                        continue
                    unit = {"l": "L", "gal": "US gal"}[price["unit"].lower()]
                    yield (
                        country,
                        stations.report(
                            name=item.get("name") or item["brand"],
                            address=address.get("label", ""),
                            region=address.get("state", ""),
                            grade=markets[country],
                            price=price["price"],
                            currency=price["currency"],
                            unit=unit,
                            lat=item["position"]["lat"],
                            lng=item["position"]["lng"],
                            observed=price["modified"][:10],
                        ),
                    )
            except stations.BAD_ROW:
                continue
        count = len(page["stations"])
        next_offset = page.get("nextOffset")
        if next_offset is None:
            if not page.get("hasMore") and offset + count >= page.get(
                "total", 0
            ):
                return
            next_offset = offset + count
        if not count or type(next_offset) is not int or next_offset <= offset:
            raise ValueError("Incomplete station pages")
        offset = next_offset


CITY_FEEDS = {"Gasdip", "Sentinelle Auto", "gasprices.fyi", "GasMap Japan"}


def same_city_pump(row, other):
    if row["source"] not in CITY_FEEDS and other["source"] not in CITY_FEEDS:
        return False
    distance = stations.distance_km(row["lat"], row["lng"], other)
    if distance <= 0.012 and row["source"] != other["source"]:
        return True
    if distance > 0.060:
        return False
    if row["country"] == "GB":
        post = re.search(
            r"\b[A-Z]{1,2}\d[A-Z0-9]? \d[A-Z]{2}\b", row["address"]
        )
        if post and post[0] in other["address"]:
            return True
    a, b = (city_prices.slug(r["name"]).split("-")[0] for r in (row, other))
    return len(a) >= 2 and a == b and distance < 0.025


# Grid the sphere in 150 m cubes. Every possible match is in the same
# cube or an immediate neighbour, even at high latitudes or the date line.
MATCH_KM = 0.15
NEIGHBOURS = tuple(product((-1, 0, 1), repeat=3))


def cell(row):
    lat, lng = math.radians(row["lat"]), math.radians(row["lng"])
    radius = 6371 / MATCH_KM
    horizontal = radius * math.cos(lat)
    return (
        math.floor(horizontal * math.cos(lng)),
        math.floor(horizontal * math.sin(lng)),
        math.floor(radius * math.sin(lat)),
    )


def same_pump(row, other):
    if same_city_pump(row, other):
        return True
    if row["source"] == other["source"]:
        return False
    distance = stations.distance_km(row["lat"], row["lng"], other)
    if distance >= MATCH_KM:
        return False
    if distance < 0.025:
        name = city_prices.slug(row["name"])
        if name and name == city_prices.slug(other["name"]):
            return True
    same_pin = all(
        round(row[key], 4) == round(other[key], 4) for key in ("lat", "lng")
    )
    if same_pin and {row["source"], other["source"]} == {
        "Pumperly",
        "Fuel Finder",
    }:
        return True
    address = city_prices.slug(row["address"].split(",")[0])
    return (
        bool(address)
        and (same_pin or any(c.isdigit() for c in address))
        and address == city_prices.slug(other["address"].split(",")[0])
    )


def merge(reports):
    """Combine matching pumps across feeds, retaining distinct neighbours."""
    rows = []
    blocks = defaultdict(list)

    # Current Québec observations take priority over the 7 am snapshot.
    def recency(row):
        return (
            row["source"] == "Régie du Québec via Jauge",
            row.get("date", ""),
            row["source"] not in CITY_FEEDS,
        )

    ordered = sorted(reports, key=recency, reverse=True)
    sources = {row["source"] for row in ordered}
    if len(sources) < 2 and not sources.intersection(CITY_FEEDS):
        return ordered
    for row in ordered:
        x, y, z = cell(row)
        nearby = (
            other
            for i, j, k in NEIGHBOURS
            for other in blocks.get((x + i, y + j, z + k), ())
        )
        if not any(same_pump(row, other) for other in nearby):
            blocks[x, y, z].append(row)
            rows.append(row)
    return rows


# Corresponding retail grades on the US/Mexico border. Preserve the local
# grade in the results. Do not substitute premium or E15 for regular.
MEXICO_GRADES = {"Regular": "E5", "Premium": "E5_98", "Diesel": "B7"}


def market_grade(origin, grade, market):
    if market == "MX" and origin == "US":
        return MEXICO_GRADES.get(grade)
    if market == "US" and origin == "MX":
        return {v: k for k, v in MEXICO_GRADES.items()}.get(grade)
    return grade if grade in stations.grades_for(market) else None


def search(
    country,
    grade,
    lat,
    lng,
    city=None,
    state=None,
    radius_km=stations.RADIUS_KM,
    border_mode="auto",
):
    border = fuel_regions.scope(country, lat, lng, radius_km, border_mode)
    targets = [country, *border["included"]]
    grades = {
        market: market_grade(country, grade, market) for market in targets
    }
    border["grades"] = grades
    by_market = defaultdict(list)
    sources = []
    failed = []
    missing = []
    configured = os.getenv("LOCAPORT_HERE_FUEL_API_KEY")
    irish_key = os.getenv("LOCAPORT_FUELWATCH_API_KEY")

    def add(market, name, rows):
        if name not in sources:
            sources.append(name)
        mapping = stations.SNAPSHOT_GRADES.get(market, {})
        matched = (
            r
            for r in rows
            if mapping.get(r["grade"], r["grade"]) == grades[market]
        )
        for row in stations.in_radius(matched, lat, lng, radius_km):
            if (
                market == "GB"
                and border["northernIrelandOnly"]
                and not fuel_regions.northern_ireland(row["lat"], row["lng"])
            ):
                continue
            by_market[market].append(
                row
                | {
                    "grade": grade,
                    "localGrade": grades[market],
                    "country": market,
                    "source": name,
                }
            )

    def snapshot(market, name, data):
        if data:
            add(market, name, data)
        elif name not in failed:
            failed.append(name)

    # One bounding-box query per grade even if a circle spans several
    # Pumperly countries. Split truncated responses before filtering.
    areas = defaultdict(set)
    here = defaultdict(dict)
    for market, kind in grades.items():
        if not kind:
            missing.append(market)
            continue
        if kind in city_prices.city_grades(market):
            place = (
                (city, state)
                if market == country and market in ("US", "CA") and city
                else fuel_regions.nearest_city(market, lat, lng, radius_km)
            )
            listings, found = city_prices.city_reports(*place, kind, market)
            if listings:
                add(market, "Gasdip", listings)
            if place[0] and not found:
                failed.append("Gasdip")
        if market in ("US", "CA", "JP"):
            try:
                for source, extras in retail_prices.reports(
                    market,
                    kind,
                    lat,
                    lng,
                    city if market == country else None,
                    state if market == country else None,
                ):
                    add(market, source, extras)
            except (requests.RequestException, *stations.BAD_ROW):
                failed.append("City listings")
        if market in ("US", "CA"):
            snapshot(
                market,
                "Pilot Flying J",
                city_prices.pilot.get().get(market, []),
            )
        if (
            market == "CA"
            and kind != "Midgrade"
            and any(
                w <= -57 and e >= -80 and s <= 63 and n >= 44.9
                for w, s, e, n in stations.search_boxes(lat, lng, radius_km)
            )
        ):
            snapshot(
                market, "Régie du Québec via Jauge", stations.quebec.get()
            )
            snapshot(
                market, "Régie du Québec · daily", stations.quebec_backup.get()
            )
        if kind in stations.LIQUIDS and (
            (market in stations.DEFAULT_GRADES and market != "IE")
            or market in stations.coverage.data
            or (market == country and market not in stations.CITY_MARKETS)
        ):
            areas[kind].add(market)
        if market == "IE" and irish_key and kind in irish_prices.GRADES:
            try:
                add(
                    market,
                    "FuelWatch Ireland",
                    list(
                        irish_prices.reports(
                            kind, lat, lng, radius_km, irish_key
                        )
                    ),
                )
            except (requests.RequestException, *stations.BAD_ROW):
                failed.append("FuelWatch Ireland")
        if market == "JP" and kind in ("Regular", "Premium", "Diesel"):
            snapshot(
                market, "高速GS · Highway GS", japan_prices.highways.get()
            )
        if market == "GB":
            snapshot(market, "Fuel Finder", stations.uk.get())
        if market == "AU":
            snapshot(
                market,
                "Project Zero Three",
                stations.australian_reports(fuel.stations.get()),
            )
        if market in stations.CLUB_COUNTRIES:
            snapshot(
                market, "Club Gas Prices", stations.clubs.get().get(market, [])
            )
        if configured and kind in HERE_GRADES:
            here[HERE_GRADES[kind]][market] = kind
        elif (
            (
                (market == "IE" and not irish_key)
                or (
                    market not in stations.DEFAULT_GRADES
                    and market not in stations.CLUB_COUNTRIES
                )
            )
            and market not in areas.get(kind, ())
            and not by_market[market]
        ):
            missing.append(market)

    # Countries sharing a HERE fuel type also share the same paged search.
    for fuel_id, markets in here.items():
        try:
            grouped = defaultdict(list)
            for code, row in here_reports(
                markets, fuel_id, lat, lng, configured, radius_km
            ):
                grouped[code].append(row)
            for code in markets:
                add(code, "HERE", grouped[code])
        except (requests.RequestException, *stations.BAD_ROW):
            failed.append("HERE")

    for kind, markets in areas.items():
        try:
            target = next(iter(markets)) if len(markets) == 1 else markets
            rows = stations.nearby(target, kind, lat, lng, radius_km)
            for market in sorted(markets):
                add(
                    market,
                    "Pumperly",
                    (r for r in rows if r.get("country", country) == market),
                )
        except (requests.RequestException, *stations.BAD_ROW):
            failed.append("Pumperly")
    rows = [row for market in targets for row in merge(by_market[market])]
    # Preserve the forecourt quote alongside the origin-country equivalent.
    need_rates = any(
        r["currency"] != fuel_money.CURRENCIES.get(code, r["currency"])
        for r in rows
        for code in (country, r["country"])
    )
    fx = fuel_money.exchange.get() if need_rates else None
    rates = (fx or {}).get("rates", {})
    for row in rows:
        local = fuel_money.local_price(row, row["country"], rates)
        if row["country"] != country:
            row["local"] = local
        row.update(fuel_money.local_price(row, country, rates))
    return {
        "rows": sorted(rows, key=stations.price_order),
        "radiusKm": radius_km,
        "fx": fx,
        "sources": sources,
        "failed": sorted(set(failed)),
        "cityPrices": bool(CITY_FEEDS.intersection(sources)),
        "border": border,
        "missing": missing,
    }
