"""Build the separate ODbL pump lookup from an OpenStreetMap export.

Run this query on overpass-turbo.eu and export the raw JSON results.

[out:json][timeout:55];area["ISO3166-1"="JP"]["admin_level"="2"]->.jp;
way["highway"~"^(services|rest_area)$"]
  ["name"~"サービスエリア|パーキングエリア|SA|PA|ＳＡ|ＰＡ"](area.jp)->.areas;
.areas out geom;
nwr["amenity"="fuel"](around.areas:100);out center;

python tools/japan_pumps.py export.json > src/static/japan-pumps.csv
No price data is included. See NOTICE.md for attribution and licensing.
"""

import csv
import json
import re
import sys
import unicodedata
from collections import defaultdict
from itertools import pairwise
from pathlib import Path


def contains(polygon, lat, lng):
    inside = False
    for a, b in pairwise(polygon):
        if (a["lat"] > lat) != (b["lat"] > lat):
            cross = a["lon"] + (lat - a["lat"]) * (b["lon"] - a["lon"]) / (
                b["lat"] - a["lat"]
            )
            if lng < cross:
                inside = not inside
    return inside


def points(elements):
    areas = [e for e in elements if e["tags"].get("highway")]
    by_area = defaultdict(list)
    for pump in elements:
        if (
            pump["tags"].get("amenity") != "fuel"
            or pump["tags"].get("access") == "private"
        ):
            continue
        coord = pump.get("center", pump)
        lat, lon = coord["lat"], coord["lon"]
        for area in areas:
            geom = area["geometry"]
            if not geom or geom[0] != geom[-1] or not contains(geom, lat, lon):
                continue
            name = unicodedata.normalize("NFKC", area["tags"]["name"])
            name = (
                name.replace("サービスエリア", "SA")
                .replace("パーキングエリア", "PA")
                .replace(" ", "")
            )
            name = name.replace("上り線", "上り").replace("下り線", "下り")
            if not re.fullmatch(r".+(?:SA|PA)\([^)]+\)", name):
                continue
            by_area[name].append((lat, lon, f"{pump['type']}/{pump['id']}"))
    return by_area


if __name__ == "__main__":
    result = points(json.loads(Path(sys.argv[1]).read_text())["elements"])
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["area", "lat", "lng", "osm"])
    for k, items in sorted(result.items()):
        if len(items) == 1:
            writer.writerow([k, *items[0]])
