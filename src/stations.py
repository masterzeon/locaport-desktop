"""Station reports only. Never geocode an area price into a station."""

import csv
import io
import math
import re
import time
from datetime import date, timedelta
from urllib.parse import urlencode

import pycountry

if __package__:
    from . import fuel
    from .app_info import APP_VERSION_NUMBER
else:
    import fuel
    from app_info import APP_VERSION_NUMBER

PUMPERLY = "https://pumperly.com/api/"
USER_AGENT = (
    f"LocaPort/{APP_VERSION_NUMBER} "
    "(+https://github.com/masterzeon/locaport-desktop)"
)
RADIUS_KM = 60 * 1.609344
# Bound the area fetched from remote providers, never the result count.
MAX_RADIUS_KM = 500
LITRES = {"L": 1, "US gal": 3.785411784, "imp gal": 4.54609}
UK_PRICES = "https://cheapfuelnearme.uk/api/v1/stations.json"
CLUB_CSV = (
    "https://github.com/coatless-data/club-gas-prices/releases/"
    "download/current/club-gas-latest.csv"
)
CLUB_COUNTRIES = {"AU", "CA", "GB", "JP", "MX", "TW", "US"}
# Pumperly has no unit field. Omit gases sold by weight and EV tariffs.
LIQUIDS = {
    "E5": "Petrol · E5",
    "E10": "Petrol · E10",
    "E5_98": "Petrol · E5 98",
    "E98_E10": "Petrol · E10 98",
    "E5_PREMIUM": "Premium petrol · E5",
    "B7": "Diesel · B7",
    "B7_PREMIUM": "Premium diesel · B7",
    "B10": "Diesel · B10",
    "B_AGRICULTURAL": "Agricultural diesel",
    "HVO": "Renewable diesel · HVO",
    "LPG": "LPG",
}
# Public city listings distinguish octane, but rarely the ethanol blend.
CITY_MARKETS = {
    "AT": "austria",
    "AU": "australia",
    "BE": "belgium",
    "BG": "bulgaria",
    "CA": "canada",
    "CH": "switzerland",
    "CZ": "czechia",
    "DE": "germany",
    "DK": "denmark",
    "EE": "estonia",
    "ES": "spain",
    "FI": "finland",
    "FR": "france",
    "GB": "united-kingdom",
    "GR": "greece",
    "HR": "croatia",
    "HU": "hungary",
    "IE": "ireland",
    "IS": "iceland",
    "IT": "italy",
    "LI": "liechtenstein",
    "LT": "lithuania",
    "LU": "luxembourg",
    "LV": "latvia",
    "MT": "malta",
    "MX": "mexico",
    "NL": "netherlands",
    "NO": "norway",
    "PL": "poland",
    "PT": "portugal",
    "RO": "romania",
    "RS": "serbia",
    "SE": "sweden",
    "SI": "slovenia",
    "SK": "slovakia",
}
OCTANE = {"RON95": "Petrol · 95 RON", "RON98": "Petrol · 98 RON"}
STANDARD = ("Regular", "Midgrade", "Premium", "Diesel")
SNAPSHOT_GRADES = {
    "AU": {
        "Diesel": "B7",
        "U98": "E5_98",
        "Premium 98": "E5_98",
        "Unleaded 91": "U91",
    },
    "GB": {"Regular": "E10", "Premium": "E5", "Diesel": "B7"},
    "MX": {"Regular": "E5", "Premium": "E5_98"},
    "TW": {"95": "E5", "98": "E5_98", "Diesel": "B7"},
    "US": {"MIDGRAD": "Midgrade"},
}


def grades_for(code):
    if code in ("US", "CA", "JP"):
        names = (
            STANDARD
            if code != "JP"
            else ("Regular", "Premium", "Diesel", "Kerosene")
        )
        if code == "US":
            names += ("E15",)
        return {name: name for name in names}
    if code == "IE":
        return {"E10": "Petrol · E10", "B7": "Diesel · B7"}
    if code == "AU":
        return LIQUIDS | {"U91": "Unleaded 91", "U95": "Unleaded 95"}
    if code in CITY_MARKETS and code not in ("GB", "MX"):
        if code not in DEFAULT_GRADES and code not in coverage.data:
            return OCTANE | {"B7": LIQUIDS["B7"]}
        return LIQUIDS | OCTANE
    return LIQUIDS


# A preferred grade is useful once a search has resolved a location.
DEFAULT_GRADES = {
    "AT": "B7",
    "AU": "B7",
    "BE": "E10",
    "DE": "E5",
    "DK": "E10",
    "ES": "E5",
    "FI": "E10",
    "FR": "E10",
    "GB": "E10",
    "GR": "B7",
    "HR": "B7",
    "IE": "E10",
    "IS": "B7",
    "IT": "B7",
    "LT": "E5",
    "LU": "E10",
    "MD": "B7",
    "MX": "E5",
    "NL": "E10",
    "PT": "B7",
    "RO": "B7",
    "RS": "E5",
    "SI": "B7",
    "TW": "E5",
}


def markets(payload):
    """Also expose newly reporting countries without an app update."""
    return sorted(
        {
            row["code"]
            for row in payload["countries"]
            if fuel.positive(row.get("prices"))
            and re.fullmatch("[A-Z]{2}", row.get("code", ""))
        }
    )


def country_name(code):
    country = pycountry.countries.get(alpha_2=code)
    return getattr(country, "common_name", None) or (
        country.name if country else code
    )


def catalog():
    nearby = coverage.get() or set(DEFAULT_GRADES) - {"IE"}
    countries = {}
    for code in CLUB_COUNTRIES.union(nearby, CITY_MARKETS):
        grades = grades_for(code)
        providers = []
        if code in CITY_MARKETS and code != "CA":
            providers.append("city")
        if code == "IE":
            providers.append("ireland")
        if code == "US":
            providers.append("us")
        if code == "CA":
            providers.append("ca")
        if code == "GB":
            providers.append("uk")
        if code == "AU":
            providers.append("australia")
        if code in nearby:
            providers.append("nearby")
        if code in CLUB_COUNTRIES:
            providers.append("clubs")
        countries[code] = {
            "code": code,
            "name": country_name(code),
            "providers": providers,
            "defaultGrade": DEFAULT_GRADES.get(code, next(iter(grades))),
            "grades": grades,
        }
    return {
        "countries": countries,
        "grades": LIQUIDS,
        "radiusKm": RADIUS_KM,
        "maxRadiusKm": MAX_RADIUS_KM,
    }


def number(value):
    if isinstance(value, bool):
        raise TypeError
    return float(value)


def report(
    *, name, address, region, grade, price, currency, unit, lat, lng, observed
):
    """Validate each grade, price and pin as one indivisible observation."""
    lat, lng, price = number(lat), number(lng), number(price)
    if (
        not (-90 <= lat <= 90 and -180 <= lng <= 180)
        or (lat == 0 and lng == 0)
        or not fuel.positive(price)
        or not re.fullmatch("[A-Z]{3}", currency)
        or unit not in fuel.UNITS.values()
        or not name.strip()
        or not grade.strip()
    ):
        raise ValueError
    day = date.fromisoformat(observed) if observed else None
    return {
        "name": name.strip()[:160],
        "address": address.strip()[:250],
        "region": region.strip()[:80],
        "grade": grade.strip()[:50],
        "price": price,
        "currency": currency,
        "unit": unit,
        "lat": lat,
        "lng": lng,
        "date": day.isoformat() if day else "",
        "stale": bool(day and day < date.today() - timedelta(days=7)),
    }


BAD_ROW = (KeyError, TypeError, ValueError, AttributeError, OverflowError)


def nearby_reports(payload, country, grade):
    targets = {country} if isinstance(country, str) else country
    rows = []
    for feature in payload["features"]:
        try:
            data = feature["properties"]
            geometry = feature["geometry"]
            if (
                data["country"] not in targets
                or data["fuelType"] != grade
                or geometry["type"] != "Point"
            ):
                continue
            lng, lat = geometry["coordinates"]
            address = ", ".join(
                filter(None, (data.get("address"), data.get("city")))
            )
            rows.append(
                report(
                    name=data.get("name") or data.get("brand") or address,
                    address=address,
                    region="",
                    grade=grade,
                    price=data["price"],
                    currency=data["currency"],
                    unit="L",
                    lat=lat,
                    lng=lng,
                    observed=data["reportedAt"][:10],
                )
                | {"country": data["country"]}
            )
        except BAD_ROW:
            continue
    return rows


def distance_km(lat, lng, row):
    a, b = math.radians(lat), math.radians(row["lat"])
    delta = math.radians(row["lng"] - lng)
    h = math.sin((a - b) / 2) ** 2 + (
        math.cos(a) * math.cos(b) * math.sin(delta / 2) ** 2
    )
    return 12742 * math.asin(math.sqrt(min(1, h)))


def search_boxes(lat, lng, radius):
    # Round outwards so the provider gets coarse bounds. Filter locally.
    angle = radius / 6371
    height = math.degrees(angle)
    south = max(-90, math.floor((lat - height) * 10) / 10)
    north = min(90, math.ceil((lat + height) * 10) / 10)
    if abs(lat) + height >= 90:
        return [(-180, south, 180, north)]
    width = math.degrees(
        math.asin(math.sin(angle) / math.cos(math.radians(lat)))
    )
    west = math.floor((lng - width) * 10) / 10
    east = math.ceil((lng + width) * 10) / 10
    if west < -180 or east > 180:
        if west < -180:
            west += 360
        else:
            east -= 360
        return [(west, south, 180, north), (-180, south, east, north)]
    return [(west, south, east, north)]


def in_radius(rows, lat, lng, radius_km=RADIUS_KM):
    """Apply the same inclusive circle to every source, without a row cap."""
    max_lat_delta = math.degrees(radius_km / 6371) + 1e-9
    for row in rows:
        if abs(row["lat"] - lat) > max_lat_delta:
            continue
        distance = distance_km(lat, lng, row)
        if distance <= radius_km + 1e-9:
            yield row | {"distance": distance}


def box_reports(bounds, country, grade, depth=0, *, deadline=None):
    if deadline is None:
        deadline = time.monotonic() + 60
    if time.monotonic() > deadline:
        raise ValueError("Station search timed out")
    payload = fuel.fetch(
        PUMPERLY + "stations",
        params={"bbox": ",".join(map(str, bounds)), "fuel": grade},
        headers={"User-Agent": USER_AGENT},
        timeout=12,
    )
    if not payload.get("truncated"):
        yield from nearby_reports(payload, country, grade)
        return
    # A truncated box is an arbitrary subset. Query both halves instead.
    # Stop a malformed provider from recursing indefinitely.
    if depth >= 8:
        raise ValueError("Incomplete station response")
    w, s, e, n = bounds
    if e - w > n - s:
        middle = (w + e) / 2
        parts = [(w, s, middle, n), (middle, s, e, n)]
    else:
        middle = (s + n) / 2
        parts = [(w, s, e, middle), (w, middle, e, n)]
    for part in parts:
        yield from box_reports(
            part, country, grade, depth + 1, deadline=deadline
        )


def price_order(row):
    """Compare like prices, breaking ties by straight-line distance."""
    unit = row["unit"]
    return (
        row["currency"],
        "L" if unit in LITRES else unit,
        row["price"] / LITRES.get(unit, 1),
        row["distance"],
        row["name"],
    )


def nearby(country, grade, lat, lng, radius_km=RADIUS_KM):
    rows = {}
    for bounds in search_boxes(lat, lng, radius_km):
        for row in in_radius(
            box_reports(bounds, country, grade), lat, lng, radius_km
        ):
            # The sub-box edges are inclusive on both sides.
            key = (
                row.get("country"),
                row["lat"],
                row["lng"],
                row.get("name"),
                row.get("address"),
            )
            rows[key] = row
    return sorted(rows.values(), key=price_order)


def quebec_reports(payload):
    """Jauge publishes the Régie's current station readings in cents/L."""
    rows = []
    for item in payload:
        try:
            (
                _,
                lat,
                lng,
                brand,
                name,
                regular,
                premium,
                diesel,
                street,
                city,
            ) = item
            rows.extend(
                quebec_grades(
                    brand or name,
                    ", ".join(filter(None, [street, city])),
                    lat,
                    lng,
                    (regular, premium, diesel),
                    None,
                )
            )
        except BAD_ROW:
            continue
    return rows


def quebec_daily(payload):
    """Use the latest 7 am observations to fill gaps in the live feed."""
    rows = []
    for item in payload["result"]["records"]:
        try:
            rows.extend(
                quebec_grades(
                    item.get("banniere") or item["nom_station"],
                    item["adresse"],
                    item["latitude"],
                    item["longitude"],
                    (
                        item.get("prix_regulier"),
                        item.get("prix_super"),
                        item.get("prix_diesel"),
                    ),
                    item["date_releve"],
                )
            )
        except BAD_ROW:
            continue
    return rows


def quebec_grades(name, address, lat, lng, prices, day):
    for grade, cents in zip(
        ("Regular", "Premium", "Diesel"), prices, strict=True
    ):
        if not fuel.positive(cents):
            continue
        try:
            yield report(
                name=name,
                address=address,
                region="QC",
                grade=grade,
                price=cents / 100,
                currency="CAD",
                unit="L",
                lat=lat,
                lng=lng,
                observed=day,
            )
        except BAD_ROW:
            continue


def uk_reports(payload):
    """Fuel Finder prices are in pence per litre, including premium diesel."""
    grades = {"B7S": "B7", "B7P": "B7_PREMIUM"}
    rows = []
    for item in payload["stations"]:
        if item.get("location_repaired") == "district_centre":
            continue  # No station coordinates for these entries.
        for key, value in item.get("prices", {}).items():
            try:
                grade = grades.get(key, key)
                if grade not in LIQUIDS:
                    continue
                rows.append(
                    report(
                        name=item.get("name") or item["brand"],
                        address=", ".join(
                            filter(
                                None, (item.get("town"), item.get("postcode"))
                            )
                        ),
                        region="",
                        grade=grade,
                        price=number(value["pence_per_litre"]) / 100,
                        currency="GBP",
                        unit="L",
                        lat=item["lat"],
                        lng=item["lon"],
                        observed=value["submitted_at"][:10],
                    )
                )
            except BAD_ROW:
                continue
    return rows


def club_report(row):
    currency = row["currency"]
    unit = row["price_unit"]
    price = row["price"]
    if unit == "GBp/L" and currency == "GBP":
        price = number(price) / 100
    elif unit != currency + "/L" and (unit, currency) != ("USD/gal", "USD"):
        raise ValueError
    grade = row["grade"].title()
    if grade == "Other" or row["country"] in ("AU", "TW"):
        grade = row["grade_raw"]
    name = row["name"]
    if row["brand"] == "COSTCO":
        name = "Costco " + name
    elif row["brand"] == "SAMS" and "sam's" not in name.lower():
        name = "Sam's Club " + name
    address = row["address"]
    for field in ("city", "postcode"):
        part = row.get(field)
        if part and part.casefold() not in address.casefold():
            address = ", ".join(filter(None, (address, part)))
    return report(
        name=name,
        address=address,
        region=row["region"],
        grade=grade,
        price=price,
        currency=currency,
        unit="US gal" if unit == "USD/gal" else "L",
        lat=row["lat"],
        lng=row["lon"],
        observed=row["capture_date"],
    )


def station_csv(text, *, clubs=False):
    """Parse a provider snapshot or a local CSV, grouped by ISO country."""
    result = {}
    for item in csv.DictReader(io.StringIO(text, newline="")):
        try:
            code = item["country"].strip().upper()
            if not re.fullmatch("[A-Z]{2}", code):
                continue
            if clubs:
                row = club_report(item)
            else:
                row = report(
                    name=item["station"],
                    address=item.get("address", ""),
                    region=item.get("region", ""),
                    grade=item["grade"],
                    price=item["price"],
                    currency=item["currency"],
                    unit=item["unit"],
                    lat=item["lat"],
                    lng=item["lon"],
                    observed=item.get("date", ""),
                )
        except BAD_ROW:
            continue
        result.setdefault(code, []).append(row)
    return result


def australian_reports(regions):
    # Regional and national rankings often include the same pump. Each
    # fuel type in a ranking can represent a completely different station.
    rows = {}
    for group in regions.values():
        for grade, item in group["prices"].items():
            try:
                row = report(
                    name=item.get("name")
                    or item.get("suburb")
                    or group["name"],
                    address=item.get("suburb", ""),
                    region=item.get("state", ""),
                    grade=grade,
                    price=item["price"] / 100,
                    currency="AUD",
                    unit="L",
                    lat=item["lat"],
                    lng=item["lng"],
                    observed=group["date"],
                )
            except BAD_ROW:
                continue
            rows[row["lat"], row["lng"], grade] = row
    return list(rows.values())


coverage = fuel.Feed(PUMPERLY + "stats", markets, 6 * 60 * 60)
quebec = fuel.Feed(
    "https://prixessence.virkespriser.org/api/points.json",
    quebec_reports,
    5 * 60,
)
QUEBEC_DATASET = '"58f9e2ee-9873-483e-9341-63c4e42fb520"'
quebec_backup = fuel.Feed(
    "https://www.donneesquebec.ca/recherche/api/3/action/datastore_search_sql?"
    + urlencode(
        {
            "sql": f"SELECT * FROM {QUEBEC_DATASET} WHERE date_releve="
            f"(SELECT MAX(date_releve) FROM {QUEBEC_DATASET})"
        }
    ),
    quebec_daily,
    60 * 60,
)
uk = fuel.Feed(UK_PRICES, uk_reports, 60 * 60)
clubs = fuel.Feed(
    CLUB_CSV, lambda s: station_csv(s, clubs=True), 60 * 60, text=True
)
