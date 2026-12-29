"""Offline station data checks. All observations here are examples."""

import math
import os
import unittest
from unittest.mock import patch

from src import city_prices, fuel, main, station_search, stations

SAMPLE_CITIES = {
    "AT": ("Vienna", 48.208, 16.373, "B7"),
    "AU": ("Perth", -31.952, 115.861, "B7"),
    "BE": ("Brussels", 50.85, 4.352, "E10"),
    "DE": ("Berlin", 52.52, 13.405, "E5"),
    "DK": ("Copenhagen", 55.676, 12.568, "E10"),
    "ES": ("Madrid", 40.417, -3.704, "E5"),
    "FI": ("Helsinki", 60.17, 24.938, "E10"),
    "FR": ("Paris", 48.856, 2.352, "E10"),
    "GB": ("London", 51.507, -0.128, "E10"),
    "GR": ("Athens", 37.984, 23.728, "B7"),
    "HR": ("Zagreb", 45.815, 15.982, "B7"),
    "IE": ("Dublin", 53.35, -6.26, "E10"),
    "IS": ("Reykjavík", 64.147, -21.943, "B7"),
    "IT": ("Rome", 41.903, 12.496, "B7"),
    "LT": ("Vilnius", 54.687, 25.28, "E5"),
    "LU": ("Luxembourg", 49.612, 6.132, "E10"),
    "MD": ("Chișinău", 47.01, 28.864, "B7"),
    "MX": ("Mexico City", 19.433, -99.133, "E5"),
    "NL": ("Amsterdam", 52.368, 4.904, "E10"),
    "PT": ("Lisbon", 38.722, -9.139, "B7"),
    "RO": ("Bucharest", 44.427, 26.103, "B7"),
    "RS": ("Belgrade", 44.813, 20.461, "E5"),
    "SI": ("Ljubljana", 46.057, 14.506, "B7"),
    "TW": ("Taipei", 25.034, 121.565, "E5"),
}


class StationTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("src.retail_prices.reports", return_value=[]))
        self.enterContext(
            patch.object(
                main.station_search.fuel_regions,
                "nearest_city",
                return_value=(None, None),
            )
        )
        self.enterContext(
            patch.dict(main.station_search.city_prices.city_cache, clear=True)
        )
        self.enterContext(
            patch.object(main.fuel_money.exchange, "get", return_value={})
        )
        self.enterContext(
            patch.dict(os.environ, LOCAPORT_FUELWATCH_API_KEY="")
        )
        self.client = main.app.test_client()
        self.enterContext(
            patch.object(
                main.station_search.city_prices.pilot, "get", return_value={}
            )
        )
        self.enterContext(
            patch.object(
                main.station_search.japan_prices.highways,
                "get",
                return_value=[],
            )
        )
        self.enterContext(
            patch.object(stations.quebec_backup, "get", return_value=[])
        )
        self.enterContext(
            patch.object(stations.quebec, "get", return_value=[])
        )
        self.enterContext(
            patch.dict(os.environ, LOCAPORT_HERE_FUEL_API_KEY="")
        )

    def test_catalog_follows_reported_markets(self):
        codes = stations.markets(
            {
                "countries": [
                    {"code": "NZ", "prices": 11},
                    {"code": "DE", "prices": 0},
                    {"code": "INVALID", "prices": 1},
                ]
            }
        )
        with patch.object(stations.coverage, "get", return_value=codes):
            data = self.client.get("/api/fuel/markets").json["countries"]
        for market in data.values():
            self.assertIn(market["defaultGrade"], market["grades"])
        self.assertEqual(["nearby"], data["NZ"]["providers"])
        self.assertEqual(["city"], data["DE"]["providers"])
        self.assertEqual(["us", "clubs"], data["US"]["providers"])
        self.assertIn("australia", data["AU"]["providers"])

    def test_price_is_paired_with_its_station_and_country(self):
        def sample(point, **fields):
            properties = {
                "country": "ES",
                "fuelType": "E5",
                "price": 1.45,
                "currency": "EUR",
                "name": "Test",
                "reportedAt": "2026-06-03T18:39:21Z",
            }
            properties.update(fields)
            return {
                "geometry": {"type": "Point", "coordinates": point},
                "properties": properties,
            }

        features = [
            sample([-3.71, 40.41]),
            sample([-3.7, 40.4], country="PT"),
            sample([-3.7, 40.4], fuelType="B7"),
            sample([-1, 40]),
            sample([0, 0]),
            sample([1, 2], price=None),
            sample([1, None]),
            sample([0, 91]),
            sample([1, True]),
            sample([1]),
            sample([1, 2], price=float("nan")),
            {},
        ]
        with patch.object(fuel, "fetch") as get:
            get.return_value = {"features": features}
            rows = self.client.post(
                "/api/fuel/nearby",
                json={
                    "country": "ES",
                    "grade": "E5",
                    "lat": 40.417,
                    "lng": -3.704,
                },
            ).json
        self.assertEqual(1, len(rows))
        self.assertEqual("2026-06-03", rows[0]["date"])
        self.assertEqual(1.45, rows[0]["price"])
        self.assertEqual((40.41, -3.71), (rows[0]["lat"], rows[0]["lng"]))
        params = get.call_args.kwargs["params"]
        self.assertIn("bbox", params)
        self.assertNotIn("limit", params)
        self.assertNotIn("40.417", params["bbox"])

    def test_dense_station_area_and_date_line(self):
        with (
            patch.object(fuel, "fetch") as get,
            patch.object(stations, "nearby_reports") as reports,
        ):
            reports.return_value = [
                {
                    "lat": 1 + i / 1000,
                    "lng": 2,
                    "name": str(i),
                    "unit": "L",
                    "currency": "EUR",
                    "price": 1.5,
                }
                for i in reversed(range(80))
            ]
            get.return_value = {}
            rows = stations.nearby("ES", "E5", 1, 2)
            self.assertEqual(80, len(rows))
            self.assertEqual(1, rows[0]["lat"])
            self.assertEqual(0, rows[0]["distance"])
        for lat, lng in [(0, -179.9), (50, 179.9), (90, 180)]:
            boxes = stations.search_boxes(lat, lng, 50)
            self.assertEqual(1 if lat == 90 else 2, len(boxes))
            for west, south, east, north in boxes:
                self.assertTrue(-180 <= west < east <= 180)
                self.assertTrue(-90 <= south < north <= 90)

    def test_radius_is_inclusive_in_every_market(self):
        self.assertAlmostEqual(stations.RADIUS_KM, 96.56064)
        codes = set(SAMPLE_CITIES) | stations.CLUB_COUNTRIES
        for code in sorted(codes):
            with self.subTest(code=code):
                _, lat, lng, grade = SAMPLE_CITIES.get(
                    code, ("", 40, -80, "Regular")
                )

                def sample(miles):
                    return {
                        "name": f"Pump {miles}",
                        "address": f"{miles} Test Road",
                        "lat": lat + math.degrees(miles * 1.609344 / 6371),
                        "lng": lng,
                        "grade": grade,
                        "price": 3,
                        "currency": "EUR",
                        "unit": "L",
                    }

                candidates = [sample(m) for m in [60.001, 60, 59.99, 0]]
                local = code in {"US", "CA", "JP"}
                with (
                    patch.dict(os.environ, LOCAPORT_FUELWATCH_API_KEY="test"),
                    patch.object(
                        station_search.irish_prices,
                        "reports",
                        return_value=candidates,
                    ),
                    patch.object(stations, "nearby", return_value=candidates),
                    patch.object(
                        stations.clubs,
                        "get",
                        return_value={code: candidates} if local else {},
                    ),
                    patch.object(stations.uk, "get", return_value=[]),
                    patch.object(fuel.stations, "get", return_value={}),
                ):
                    data = self.client.post(
                        "/api/fuel/search",
                        json={
                            "lat": lat,
                            "lng": lng,
                            "country": code,
                            "grade": grade,
                        },
                    ).json
                self.assertEqual(
                    ["Pump 0", "Pump 59.99", "Pump 60"],
                    [r["name"] for r in data["rows"]],
                )

    def test_custom_radius_and_price_order_in_every_market(self):
        for country in sorted(set(SAMPLE_CITIES) | stations.CLUB_COUNTRIES):
            _, lat, lng, grade = SAMPLE_CITIES.get(
                country, ("", 40, -80, "Regular")
            )

            def pump(km, price):
                return stations.report(
                    name=str(km),
                    address="",
                    region="",
                    currency="EUR",
                    unit="L",
                    observed=None,
                    grade=grade,
                    price=price,
                    lat=lat + math.degrees(km / 6371),
                    lng=lng,
                )

            rows = [
                pump(1, 3),
                pump(10, 2),
                pump(7, 2),
                pump(10.001, 1),
                pump(110, 0.9),
            ]
            with (
                self.subTest(country=country),
                patch.dict(os.environ, LOCAPORT_FUELWATCH_API_KEY="test"),
                patch.object(
                    station_search.irish_prices, "reports", return_value=rows
                ),
                patch.object(
                    stations,
                    "nearby",
                    return_value=rows
                    if country not in stations.CLUB_COUNTRIES
                    else [],
                ),
                patch.object(
                    stations.clubs, "get", return_value={country: rows}
                ),
                patch.object(stations.uk, "get", return_value=[]),
                patch.object(fuel.stations, "get", return_value={}),
            ):
                for radius, expected in [
                    (10, ["7", "10", "1"]),
                    (120, ["110", "10.001", "7", "10", "1"]),
                ]:
                    data = self.client.post(
                        "/api/fuel/search",
                        json={
                            "country": country,
                            "lat": lat,
                            "lng": lng,
                            "grade": grade,
                            "radiusKm": radius,
                        },
                    ).json
                    self.assertEqual(radius, data["radiusKm"])
                    self.assertEqual(
                        expected, [r["name"] for r in data["rows"]]
                    )

    def test_bad_radius_never_contacts_providers(self):
        with patch.object(fuel, "fetch") as get:
            for value in [
                None,
                True,
                0,
                -1,
                "3",
                float("nan"),
                float("inf"),
                [],
                {},
                501,
            ]:
                for endpoint in ("search", "nearby", "us"):
                    body = {
                        "country": "ES",
                        "grade": "Regular" if endpoint == "us" else "E5",
                        "lat": 40,
                        "lng": -3,
                        "radiusKm": value,
                    }
                    response = self.client.post(
                        "/api/fuel/" + endpoint, json=body
                    )
                    self.assertEqual(400, response.status_code)
            get.assert_not_called()

    def test_rank_by_equivalent_price_without_changing_cached_data(self):
        base = stations.report(
            name="Shop",
            address="A",
            region="ON",
            currency="USD",
            unit="L",
            grade="Regular",
            price=1.10,
            lat=43.65,
            lng=-79.38,
            observed=None,
        )
        canadian = base | {
            "name": "Garage",
            "currency": "CAD",
            "price": 1.43,
            "lat": 43.66,
        }
        gallon = base | {
            "name": "Other",
            "currency": "CAD",
            "price": 5,
            "unit": "US gal",
            "lat": 43.67,
        }
        with (
            patch.object(city_prices, "city_feed") as listing,
            patch.object(
                stations.clubs, "get", return_value={"CA": [canadian, gallon]}
            ),
            patch.object(
                main.fuel_money.exchange,
                "get",
                return_value={"rates": {"USD": 1, "CAD": 1.4}},
            ) as rate,
        ):
            listing.return_value.get.return_value = [base]
            rows = station_search.search(
                "CA", "Regular", 43.65, -79.38, "Toronto", "ON"
            )["rows"]
            self.assertEqual(
                ["Other", "Garage", "Shop"], [r["name"] for r in rows]
            )
            self.assertTrue(rows[2]["converted"])
            self.assertAlmostEqual(1.54, rows[2]["price"])
            self.assertEqual("USD", base["currency"])
            rate.return_value = {}
            rows = station_search.search(
                "CA", "Regular", 43.65, -79.38, "Toronto", "ON"
            )["rows"]
            self.assertEqual(
                ["CAD", "CAD", "USD"], [r["currency"] for r in rows]
            )

    def test_matching_keeps_distant_branches_and_the_freshest_quote(self):
        base = {
            "name": "One Brand",
            "address": "1 Road",
            "country": "US",
            "lat": 52,
            "lng": -179.99999,
            "date": "2026-12-23",
            "source": "HERE",
        }
        stale = base | {
            "source": "Gasdip",
            "date": "2026-12-21",
            "lng": 179.99999,
        }
        branch = stale | {"lat": 52.1}
        self.assertEqual(
            [base, branch], station_search.merge([stale, branch, base])
        )

    def test_truncated_area_is_divided_and_edges_are_unique(self):
        def sample(index):
            return {
                "geometry": {
                    "type": "Point",
                    "coordinates": [1, 2 + index / 1000],
                },
                "properties": {
                    "name": str(index),
                    "country": "ES",
                    "fuelType": "E5",
                    "currency": "EUR",
                    "price": 1.44,
                    "reportedAt": "2026-12-01",
                },
            }

        with patch.object(fuel, "fetch") as get:
            get.side_effect = [
                {"truncated": True, "features": [sample(0)]},
                {"features": [sample(i) for i in range(71)]},
                {"features": [sample(i) for i in range(70, 140)]},
            ]
            rows = stations.nearby("ES", "E5", 2, 1)
        self.assertEqual(140, len(rows))
        self.assertEqual("139", rows[-1]["name"])
        self.assertEqual(3, get.call_count)

    def test_optional_radius_provider_follows_pages(self):
        def sample(i):
            return {
                "name": f"Station {i}",
                "address": {"countryCode": "USA", "label": f"{i} Street"},
                "position": {"lat": 40 + i / 1000, "lng": -80},
                "prices": [
                    {"fuelType": "1", "price": 1},
                    {
                        "fuelType": "2",
                        "unit": "gal",
                        "currency": "USD",
                        "modified": "2026-12-01",
                        "price": 2.9,
                    },
                ],
            }

        with (
            patch.dict(os.environ, LOCAPORT_HERE_FUEL_API_KEY="test-only"),
            patch.object(stations.clubs, "get", return_value={}),
            patch.object(fuel, "fetch") as get,
        ):
            get.side_effect = [
                {
                    "stations": [sample(i) for i in range(50)],
                    "nextOffset": 50,
                    "total": 52,
                },
                {"stations": [sample(50), sample(1000)], "total": 52},
            ]
            data = station_search.search("US", "Regular", 40, -80)
            self.assertEqual(51, len(data["rows"]))
            self.assertNotIn("test-only", str(data))
            params = get.call_args.kwargs["params"]
            self.assertEqual(50, params["offset"])
            self.assertIn("r=96561", params["in"])
            self.assertNotIn("allow_redirects", get.call_args.kwargs)

    def test_british_and_australian_sources_combine(self):
        uk = stations.uk_reports(
            {
                "stations": [
                    {
                        "name": "Corner",
                        "lat": 51.8,
                        "lon": -0.1,
                        "prices": {
                            "B7S": {
                                "pence_per_litre": 150.9,
                                "submitted_at": "2026-12-01",
                            }
                        },
                    }
                ]
            }
        )
        with (
            patch.object(stations.uk, "get", return_value=uk),
            patch.object(stations.clubs, "get", return_value={}),
            patch.object(
                stations,
                "nearby",
                return_value=[
                    uk[0] | {"name": "Park", "lat": 51.91},
                ],
            ),
        ):
            data = station_search.search("GB", "B7", 51.5, -0.1)
            self.assertEqual(2, len(data["rows"]))
            self.assertAlmostEqual(1.509, data["rows"][0]["price"])
        au = {
            "AU": [
                {
                    "lat": -31.5,
                    "lng": 115.8,
                    "grade": "Diesel",
                    "name": "Southern",
                    "price": 1.50,
                    "currency": "AUD",
                    "unit": "L",
                    "address": "Southern Rd",
                }
            ]
        }
        with (
            patch.object(stations.clubs, "get", return_value=au),
            patch.object(
                stations, "nearby", side_effect=fuel.requests.Timeout
            ),
            patch.object(fuel.stations, "get", return_value={}),
        ):
            data = station_search.search("AU", "B7", -31.95, 115.86)
            self.assertEqual("B7", data["rows"][0]["grade"])
            self.assertIn("Pumperly", data["failed"])

    def test_us_city_reports_match_grade_and_merge_club_pumps(self):
        url = "https://gasdip.com/state/kentucky/lexington"
        html = f'<a class="fuel on" href="{url}">Regular</a>'

        def listing(name, location, member=False, unit="gal"):
            club = '<span class="club">Members</span>' if member else ""
            return (
                '<li class="row" data-p="3.20">'
                f'<span class="r-name"><b>{name}</b>{club}</span>'
                f'<span class="r-addr">{name} Road</span>'
                '<span class="r-price"><b>$3.20'
                f"<small>/{unit}</small></b><em>+2</em></span>"
                f'<a class="r-go" href="?destination={location}"></a></li>'
            )

        html += listing("Club", "38.06,-84.46", member=True)
        html += listing("Pump &amp; Shop", "38.051,-84.46")
        html += listing("Unrelated", "38.0501,-84.46", unit="L")
        html += listing("Invalid", "99,-84.46")
        html += '<li class="row">No price</li>'
        club = stations.report(
            name="Club",
            address="Club Rd, Lexington",
            region="KY",
            grade="Regular",
            price=2.99,
            unit="US gal",
            currency="USD",
            lat=38.0601,
            lng=-84.46,
            observed="2026-06-01",
        )
        body = {
            "city": "Lexington",
            "state": "KY",
            "grade": "Regular",
            "lat": 38.05,
            "lng": -84.46,
        }
        with (
            patch.object(stations.clubs, "get", return_value={"US": [club]}),
            patch.object(fuel, "fetch") as get,
        ):
            get.return_value = html
            for _ in range(2):
                result = self.client.post("/api/fuel/us", json=body).json
            get.assert_called_once()
            self.assertEqual(url, get.call_args.args[0])
            self.assertTrue(result["cityPrices"])
            club_row, shop = result["rows"]
            self.assertEqual("Pump & Shop", shop["name"])
            self.assertEqual(3.2, shop["price"])
            self.assertEqual("Club Gas Prices", club_row["source"])
            self.assertEqual(2.99, club_row["price"])
            other = body | {"grade": "Diesel"}
            result = self.client.post("/api/fuel/us", json=other).json
            self.assertFalse(result["cityPrices"])
            self.assertEqual([], result["rows"])
            self.assertEqual(url + "/fuel/diesel", get.call_args.args[0])

    def test_us_invalid_location_grade_and_club_fallback(self):
        body = {"lat": 38, "lng": -84, "grade": "Regular"}
        with (
            patch.object(fuel, "fetch") as get,
            patch.object(stations.clubs, "get", return_value={}),
        ):
            for fields in [
                {"city": "Lexington", "state": "../"},
                {"city": ["KY"], "state": "KY"},
                {"state": "KY", "city": ".."},
                {"grade": []},
                {"lat": 123},
            ]:
                response = self.client.post("/api/fuel/us", json=body | fields)
                self.assertEqual(400, response.status_code)
            fallback = self.client.post("/api/fuel/us", json=body)
            self.assertFalse(fallback.json["cityPrices"])
            get.assert_not_called()

    def test_city_lookup_reuses_only_matching_unexpired_reports(self):
        row = {"lat": 38.1, "lng": -84.5, "name": "Shared"}
        other = row | {"lat": 38.2, "name": "Other"}
        with (
            patch.object(city_prices, "city_feed") as feed,
            patch.object(
                city_prices.time, "monotonic", return_value=20
            ) as clock,
        ):
            first, second = feed.return_value, feed.return_value.other
            first.expires = 35
            first.get.return_value = first.data = [row, other]
            second.get.return_value = second.data = [row]
            second.expires = 60
            feed.side_effect = [first, second]
            search = city_prices.city_reports
            search("Georgetown", "KY", "Regular", "US")
            self.assertEqual(
                ([row, other], True),
                search("Lexington", "KY", "Regular", "US"),
            )
            self.assertEqual(([], False), search(None, None, "Diesel", "US"))
            self.assertEqual(([], False), search(None, None, "Regular", "CA"))
            clock.return_value = 40
            self.assertEqual(
                ([row], True), search("Lexington", "KY", "Regular", "US")
            )
            self.assertEqual(2, feed.call_count)
            first.get.assert_called_once()

    def test_invalid_search_and_failed_provider(self):
        body = {"country": "ES", "grade": "E5", "lat": 40, "lng": -3}
        with patch.object(stations, "nearby") as nearby:
            for fields in (
                {"grade": "CNG"},
                {"grade": []},
                {"lat": False},
                {"country": "../"},
                {"country": "ZZ"},
            ):
                response = self.client.post(
                    "/api/fuel/nearby", json=body | fields
                )
                self.assertEqual(400, response.status_code)
            nearby.assert_not_called()
            nearby.side_effect = fuel.requests.Timeout()
            self.assertEqual(
                502,
                self.client.post("/api/fuel/nearby", json=body).status_code,
            )

    def test_club_local_currency_and_volume(self):
        snapshot = (
            "country,name,brand,address,region,lat,lon,grade,price,"
            "price_unit,currency,capture_date\n"
            "GB,A,COSTCO,Street,,51,0,regular,145.9,GBp/L,GBP,2026-06-01\n"
            "US,B,SAMS,Rd,MA,42,-71,diesel,3.19,USD/gal,USD,2026-06-01\n"
            "US,C,COSTCO,Rd,PR,18,-66,regular,0.9,USD/L,USD,2026-06-01\n"
            "US,D,SAMS,Rd,NY,,0,regular,1,USD/L,USD,2026-06-01\n"
        )
        feed = fuel.Feed(
            "https://example.org", stations.clubs.parse, 10, text=True
        )
        with patch.object(fuel, "fetch") as get:
            get.return_value = snapshot
            rows = feed.get()
            self.assertEqual(rows, feed.get())
            get.assert_called_once()
        self.assertEqual(1.459, rows["GB"][0]["price"])
        self.assertEqual(["US gal", "L"], [r["unit"] for r in rows["US"]])
        self.assertEqual(3.19, rows["US"][0]["price"])

    def test_australian_rankings_are_per_grade(self):
        entries = [
            {
                "type": "E10",
                "name": "A",
                "price": 178.9,
                "lat": -33,
                "lng": 151,
            },
            {
                "type": "U98",
                "name": "B",
                "price": 189.9,
                "lat": -34,
                "lng": 150,
            },
        ]
        regions = fuel.australian(
            {
                "regions": [
                    {"region": "All", "prices": entries},
                    {"region": "NSW", "prices": entries},
                ]
            }
        )
        rows = stations.australian_reports(regions)
        self.assertEqual(2, len(rows))
        self.assertEqual(("U98", -34), (rows[1]["grade"], rows[1]["lat"]))
        self.assertAlmostEqual(1.789, rows[0]["price"])

    def test_local_csv_is_validated_with_no_outbound_requests(self):
        path = "/api/fuel/import"
        header = "country,station,lat,lon,grade,price,currency,unit,date\n"
        csv = header + (
            'NZ,"A, B",-36,174,Diesel,2.5,NZD,L,2026-06-04\n'
            "NZ,Invalid,91,0,Diesel,2.5,NZD,L,2026-06-04\n"
            "NZ,Invalid,12,10,Diesel,-1,NZD,L,2026-06-04\n"
        )
        with patch.object(fuel, "fetch") as get:
            response = self.client.post(
                path, data=csv, content_type="text/csv"
            )
            get.assert_not_called()
        rows = response.json["NZ"]["rows"]
        self.assertEqual(["A, B"], [r["name"] for r in rows])
        for data, code in [
            (header, 400),
            (b"\xff", 400),
            ("x" * 4194305, 413),
        ]:
            response = self.client.post(
                path, data=data, content_type="text/csv"
            )
            self.assertEqual(code, response.status_code)
