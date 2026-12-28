"""Regenerate offline fuel search geography from the two public archives.

See NOTICE.md for data sources. Run with Python 3.12, shapely, pyshp and
pycountry. Pass the Natural Earth map subunits ZIP and GeoNames cities15000
ZIP in that order. No network access or runtime geo dependencies required.
"""

import gzip
import json
import re
import sys
from pathlib import Path
from zipfile import ZipFile

import pycountry
import shapefile
from shapely.geometry import shape

DEST = Path(__file__).resolve().parents[1] / "src" / "static"
REGIONS = set(
    "AT BE BG HR CZ DK EE FI FR DE GR HU IS IT LV LI LT LU MT NL NO PL "
    "PT RO SK SI ES SE CH GB IE MD RS US CA MX JP TW AU".split()
)
PROVINCES = {
    "01": "AB",
    "02": "BC",
    "03": "MB",
    "04": "NB",
    "05": "NL",
    "07": "NS",
    "08": "ON",
    "09": "PE",
    "10": "QC",
    "11": "SK",
    "12": "YT",
    "13": "NT",
    "14": "NU",
}


def write(name, data):
    content = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    (DEST / name).write_bytes(gzip.compress(content.encode(), mtime=0))


def boundaries(path):
    regions = {}
    for item in shapefile.Reader(path).iterShapeRecords():
        record = item.record
        country = pycountry.countries.get(alpha_3=record.ADM0_A3)
        if not country or country.alpha_2 not in REGIONS:
            continue
        code = country.alpha_2
        if code == "FR" and record.GU_A3 != "FXX":
            continue
        if code == "NL" and record.SU_A3 == "NLY":
            continue
        if record.SU_A3 == "NIR":
            code = "GB-NIR"
        geom = shape(item.shape.__geo_interface__).simplify(0.0016)
        for polygon in getattr(geom, "geoms", [geom]):
            # Store only the outer boundary, in ten-thousandths of a degree.
            coords = [
                [round(x * 10000), round(y * 10000)]
                for x, y in polygon.exterior.coords
            ]
            regions.setdefault(code, []).append(coords)
    if missing := REGIONS - regions.keys():
        raise ValueError(f"Missing fuel regions: {sorted(missing)}")
    write("fuel-regions.json.gz", regions)


# GeoNames JP administrative codes in numeric order.
PREFECTURES = (
    "aichi akita aomori chiba ehime fukui fukuoka fukushima gifu gunma "
    "hiroshima hokkaido hyogo ibaraki ishikawa iwate kagawa kagoshima "
    "kanagawa kochi kumamoto kyoto mie miyagi miyazaki nagano nagasaki "
    "nara niigata oita okayama osaka saga saitama shiga shimane shizuoka "
    "tochigi tokushima tokyo tottori toyama wakayama yamagata yamaguchi "
    "yamanashi okinawa"
).split()


def cities(path):
    result = {code: [] for code in sorted(REGIONS)}
    places = {"CA": [], "US": [], "JP": []}
    with ZipFile(path) as archive:
        for line in archive.read("cities15000.txt").decode().splitlines():
            fields = line.split("\t")
            country, state = fields[8], fields[10]
            if country == "JP" and state.isdigit() and 1 <= int(state) <= 47:
                places[country].append(
                    [
                        float(fields[4]),
                        float(fields[5]),
                        fields[2]
                        .lower()
                        .removesuffix(" city")
                        .replace(" ", "-"),
                        PREFECTURES[int(state) - 1],
                    ]
                )
            if country not in result or fields[7] == "PPLX":
                continue
            if country == "CA":
                state = PROVINCES.get(state)
            elif country != "US":
                state = ""
            if state and country in ("US", "CA"):
                places[country].append(
                    [
                        float(fields[4]),
                        float(fields[5]),
                        fields[1],
                        state,
                        fields[0],
                    ]
                )
            if state is not None:
                name = (
                    fields[1]
                    if re.search("[a-zA-Z]", fields[1])
                    else fields[2]
                )
                result[country].append(
                    [float(fields[4]), float(fields[5]), name, state]
                )
    write("fuel-cities.json.gz", result)
    write("fuel-places.json.gz", places)


if __name__ == "__main__":
    boundaries(sys.argv[1])
    cities(sys.argv[2])
