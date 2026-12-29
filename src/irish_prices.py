"""Optional FuelWatch ROI station API. Keep the key on the local server."""

import time

if __package__:
    from . import fuel, stations
else:
    import fuel
    import stations


GRADES = {"E10": "petrol", "B7": "diesel"}


def reports(grade, lat, lng, radius, key):
    deadline = time.monotonic() + 60
    for bounds in stations.search_boxes(lat, lng, radius):
        params = {
            "bbox": ",".join(map(str, bounds)),
            "fuel": GRADES[grade],
            "geocoded": "true",
            "limit": 100,
            "max_age_days": 7,
        }
        cursors = set()
        while True:
            if time.monotonic() > deadline:
                raise ValueError("Irish price search timed out")
            page = fuel.fetch(
                "https://fuelwatch.ie/api/v1/stations",
                headers={"Authorization": "Bearer " + key},
                params=params.copy(),
                timeout=12,
            )
            for item in page["stations"]:
                try:
                    for price in item["prices"]:
                        if price["fuel"] != GRADES[grade]:
                            continue
                        yield stations.report(
                            name=item["name"],
                            address="",
                            region=item["county"],
                            grade=grade,
                            price=price["price_eur_per_litre"],
                            currency="EUR",
                            unit="L",
                            lat=item["latitude"],
                            lng=item["longitude"],
                            observed=price["reported_date"],
                        )
                except stations.BAD_ROW:
                    continue
            cursor = page["meta"].get("next_cursor")
            if not cursor:
                break
            if (
                not isinstance(cursor, str)
                or len(cursor) > 2048
                or cursor in cursors
            ):
                raise ValueError("Incomplete station pages")
            cursors.add(cursor)
            params["cursor"] = cursor
