"""Extract CC0 station identifiers and coordinates from All The Places.

Download output/pilot_flying_j.geojson from the All The Places archive.
python tools/pilot_pumps.py pilot_flying_j.geojson > src/static/pilot-pumps.csv
"""

import csv
import json
import sys
from pathlib import Path


def export(path, output):
    writer = csv.writer(output, lineterminator="\n")
    fields = ("country", "state", "city", "street_address")
    writer.writerow(["id", "lat", "lng", "name", *fields])
    for feature in json.loads(path.read_text(encoding="utf-8"))["features"]:
        props = feature["properties"]
        if props.get("addr:country") not in ("US", "CA"):
            continue
        lng, lat = feature["geometry"]["coordinates"]
        writer.writerow(
            [
                props["ref"],
                lat,
                lng,
                props["name"],
                *(props.get("addr:" + field, "") for field in fields),
            ]
        )


if __name__ == "__main__":
    export(Path(sys.argv[1]), sys.stdout)
