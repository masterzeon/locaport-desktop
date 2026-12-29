"""Build the address index from All The Places CC0 GeoJSON files.

Pass a directory containing the files in BRANDS (see NOTICE.md). The index
contains station locations and brands only. Prices stay with the providers.
"""

import json
import sys
from pathlib import Path

from fuel_geography import write

BRANDS = {
    "seven_eleven_ca_us": "7-Eleven",
    "speedway_us": "Speedway",
    "circle_k": "Circle K",
    "shell": "Shell",
    "eneos_jp": "ENEOS",
}


def build(root):
    result = {"US": set(), "CA": set(), "JP": set()}
    for dataset, brand in BRANDS.items():
        path = root / (dataset + ".geojson")
        for f in json.loads(path.read_text(encoding="utf-8"))["features"]:
            p = f["properties"]
            country = p.get("addr:country")
            address = p.get("addr:street_address")
            if country not in result or not address:
                continue
            if dataset == "seven_eleven_ca_us" and p.get("name") != brand:
                continue
            lng, lat = f["geometry"]["coordinates"]
            result[country].add((brand, address, round(lat, 6), round(lng, 6)))
    for code, rows in result.items():
        if not rows:
            raise ValueError("Empty pump index")
        write(f"fuel-pumps-{code}.json.gz", sorted(rows))


if __name__ == "__main__":
    build(Path(sys.argv[1]))
