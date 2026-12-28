"""Determine the fuel markets intersecting a search circle, offline."""

import gzip
import json
import math
from functools import cache
from itertools import pairwise
from pathlib import Path

if __package__:
    from . import stations
else:
    import stations

SCHENGEN = frozenset(
    "AT BE BG HR CZ DK EE FI FR DE GR HU IS IT LV LI LT LU MT NL NO PL "
    "PT RO SK SI ES SE CH".split()
)
DATA = Path(__file__).parent / "static"


def read_data(name):
    with gzip.open(DATA / f"fuel-{name}.json.gz") as file:
        return json.load(file)


@cache
def outlines():
    result = []
    for code, rings in read_data("regions").items():
        for ring in rings:
            points = [(x / 10000, y / 10000) for x, y in ring]
            xs, ys = zip(*points, strict=True)
            result.append((code, (min(xs), min(ys), max(xs), max(ys)), points))
    return result


def touches(points, lat, lng, radius):
    # Project each short coastline or border segment onto a local plane
    # for the nearest point. The final pump check is always great-circle.
    scale = math.cos(math.radians(lat))
    limit = (radius / (math.pi * 6371 / 180)) ** 2
    start = (points[0][0] - lng) * scale, points[0][1] - lat
    for x, y in points[1:]:
        end = (x - lng) * scale, y - lat
        ax, ay = start
        dx, dy = end[0] - ax, end[1] - ay
        t = min(1, max(0, -(ax * dx + ay * dy) / (dx * dx + dy * dy or 1)))
        if (ax + t * dx) ** 2 + (ay + t * dy) ** 2 <= limit:
            return True
        start = end
    return False


def northern_ireland(lat, lng):
    for code, (w, s, e, n), points in outlines():
        if code != "GB-NIR" or not (s <= lat <= n and w <= lng <= e):
            continue
        if (
            sum(
                (a > lat) != (b > lat)
                and lng < x + (lat - a) * (y - x) / (b - a)
                for (x, a), (y, b) in pairwise(points)
            )
            % 2
        ):
            return True
    return False


def scope(country, lat, lng, radius, mode):
    boxes = stations.search_boxes(lat, lng, radius)
    nearby = set()
    for region, (w, s, e, n), points in outlines():
        if region in nearby or region[:2] == country:
            continue
        if any(
            w <= right and e >= left and s <= top and n >= bottom
            for left, bottom, right, top in boxes
        ) and touches(points, lat, lng, radius):
            nearby.add(region)
    auto = set()
    if country in SCHENGEN:
        auto.update(nearby & SCHENGEN)
    if country == "IE" and "GB-NIR" in nearby:
        auto.add("GB")
    if country == "GB" and "IE" in nearby and northern_ireland(lat, lng):
        auto.add("IE")
    reachable = {code[:2] for code in nearby}
    selected = {"auto": auto, "include": reachable, "exclude": set()}[mode]
    return {
        "nearby": sorted(reachable),
        "automatic": sorted(auto),
        "included": sorted(selected),
        "northernIrelandOnly": country == "IE"
        and "GB" in selected
        and mode == "auto",
    }


@cache
def cities():
    return read_data("cities")


def nearest_city(code, lat, lng, radius):
    """Only request a single public city page in each market."""
    # Small circles can contain pumps even when the town centre is
    # outside the circle. Always filter the actual stations afterwards.
    nearest = max(radius, 15)
    match = (None, None)
    for y, x, city, state in cities().get(code, ()):
        if abs(y - lat) > nearest / 110:
            continue
        distance = stations.distance_km(lat, lng, {"lat": y, "lng": x})
        if distance <= nearest:
            nearest = distance
            match = (city, state)
    return match
