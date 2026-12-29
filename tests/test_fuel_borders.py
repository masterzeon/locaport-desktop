"""Cross-border decisions and currency comparisons, with no live providers."""

import json
import os
import unittest
from unittest.mock import Mock, patch

from src import (
    city_prices,
    fuel_money,
    fuel_regions,
    irish_prices,
    main,
    station_search,
    stations,
)


def pump(name, lat, lng, price, currency, grade="Regular"):
    return stations.report(
        name=name,
        address="",
        region="",
        grade=grade,
        price=price,
        currency=currency,
        unit="US gal" if currency == "USD" else "L",
        lat=lat,
        lng=lng,
        observed="2026-12-23",
    )


class BorderTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("src.retail_prices.reports", return_value=[]))
        self.enterContext(
            patch.dict(
                os.environ,
                LOCAPORT_HERE_FUEL_API_KEY="",
                LOCAPORT_FUELWATCH_API_KEY="",
            )
        )
        self.enterContext(
            patch(
                "requests.sessions.Session.request",
                side_effect=AssertionError("Unexpected provider request"),
            )
        )
        self.clubs = self.enterContext(
            patch.object(stations.clubs, "get", return_value={})
        )
        self.enterContext(
            patch.object(city_prices.pilot, "get", return_value={})
        )
        self.listings = self.enterContext(
            patch.object(city_prices, "city_reports", return_value=([], False))
        )
        self.uk = self.enterContext(
            patch.object(stations.uk, "get", return_value=[])
        )
        self.nearby = self.enterContext(
            patch.object(stations, "nearby", return_value=[])
        )
        self.fx = self.enterContext(
            patch.object(
                fuel_money.exchange,
                "get",
                return_value={
                    "rates": {
                        "USD": 1,
                        "CAD": 1.4,
                        "MXN": 20,
                        "EUR": 0.9,
                        "GBP": 0.8,
                        "DKK": 6.8,
                    }
                },
            )
        )

    def test_border_visibility_and_auto_rules(self):
        cases = [
            ("US", 42.33, -83.05, "CA", False),
            ("MX", 32.51, -117.04, "US", False),
            ("FR", 48.58, 7.75, "DE", True),
            ("DE", 47.66, 9.17, "CH", True),
            ("CH", 47.17, 9.45, "LI", True),
            ("SE", 59.12, 11.33, "NO", True),
            ("RO", 47.16, 27.59, "MD", False),
            ("GB", 54.18, -6.34, "IE", True),
            ("IE", 54.00, -6.41, "GB", True),
        ]
        for code, lat, lng, neighbour, auto in cases:
            with self.subTest(origin=code, neighbour=neighbour):

                def scope(mode):
                    return fuel_regions.scope(code, lat, lng, 45, mode)

                self.assertIn(neighbour, scope("exclude")["nearby"])
                self.assertEqual([], scope("exclude")["included"])
                self.assertIn(neighbour, scope("include")["included"])
                self.assertEqual(auto, neighbour in scope("auto")["included"])
        self.assertFalse(
            fuel_regions.scope("US", 38.05, -84.46, 96.56, "auto")["nearby"]
        )
        self.assertFalse(
            fuel_regions.scope("GB", 54.84, -5.1, 200, "auto")["included"]
        )

    def test_schengen_queries_a_grade_once_and_rechecks_distance(self):
        self.nearby.return_value = [
            pump("German", 54.78, 9.43, 1.9, "EUR", "B7") | {"country": "DE"},
            pump("Danish", 54.83, 9.4, 13, "DKK", "B7") | {"country": "DK"},
            pump("Far", 55.51, 9.4, 9, "DKK", "B7") | {"country": "DK"},
            pump("Other", 54.8, 9.4, 8, "DKK", "E10") | {"country": "DK"},
        ]
        result = station_search.search("DE", "B7", 54.78, 9.43, radius_km=35)
        self.nearby.assert_called_once_with(
            {"DE", "DK"}, "B7", 54.78, 9.43, 35
        )
        foreign, domestic = result["rows"]
        self.assertEqual("Danish", foreign["name"])
        self.assertEqual("German", domestic["name"])
        self.assertAlmostEqual(13 * 0.9 / 6.8, foreign["price"])
        self.assertEqual("EUR", foreign["currency"])
        self.assertEqual(
            {"price": 13, "currency": "DKK", "unit": "L"}, foreign["local"]
        )
        self.assertEqual(2, self.listings.call_count)

    def test_irish_auto_only_includes_northern_ireland(self):
        self.uk.return_value = [
            pump("Newry", 54.18, -6.34, 1.2, "GBP", "E10"),
            pump("Holyhead", 53.31, -4.63, 1.1, "GBP", "E10"),
        ]
        self.listings.side_effect = lambda *args: (
            ([pump("Dundalk", 54, -6.4, 1.6, "EUR", "E10")], True)
            if args[-1] == "IE"
            else ([], False)
        )
        auto = station_search.search("IE", "E10", 54, -6.4, radius_km=180)
        self.assertEqual(
            ["Newry", "Dundalk"], [r["name"] for r in auto["rows"]]
        )
        self.assertAlmostEqual(1.35, auto["rows"][0]["price"])
        both = station_search.search(
            "IE", "E10", 54, -6.4, radius_km=180, border_mode="include"
        )
        self.assertEqual(3, len(both["rows"]))
        self.assertEqual(
            "Dundalk", fuel_regions.nearest_city("IE", 54.175, -6.34, 45)[0]
        )

    def test_usa_canada_sort_converted_prices_and_leave_cache_untouched(self):
        ca = pump("Windsor", 42.31, -83.03, 1.25, "CAD")
        us = pump("Detroit", 42.33, -83.04, 3.2, "USD")
        self.clubs.return_value = {"US": [us], "CA": [ca]}
        for code, lat, lng, name in [
            ("US", 42.33, -83.04, "Detroit"),
            ("CA", 42.31, -83.03, "Windsor"),
        ]:
            args = (code, "Regular", lat, lng)
            auto = station_search.search(*args)
            self.assertEqual([name], [r["name"] for r in auto["rows"]])
            result = station_search.search(*args, border_mode="include")
            first, second = result["rows"]
            self.assertEqual("Detroit", first["name"])
            self.assertLess(first["price"], second["price"])
            self.assertEqual(first["unit"], second["unit"])
            self.assertEqual(first["currency"], second["currency"])
            if code == "US":
                self.assertEqual(1.25, second["local"]["price"])
                self.assertAlmostEqual(
                    1.25 * 3.785411784 / 1.4, second["price"]
                )
        self.assertEqual(1.25, ca["price"])
        self.assertNotIn("local", ca)
        self.fx.return_value = {}
        rows = station_search.search(
            "US", "Regular", 42.33, -83.04, border_mode="include"
        )["rows"]
        self.assertEqual({"USD", "CAD"}, {r["currency"] for r in rows})
        self.assertTrue(all(not r.get("converted") for r in rows))

    def test_mexican_grade_and_invalid_override(self):
        client = main.app.test_client()
        body = {
            "country": "US",
            "grade": "Regular",
            "lat": 32.71,
            "lng": -117.16,
        }

        def lookup(mode):
            return client.post(
                "/api/fuel/search", json=body | {"borderMode": mode}
            )

        self.assertEqual(400, lookup("all").status_code)
        self.clubs.assert_not_called()
        self.nearby.return_value = [
            pump("Tijuana", 32.51, -117.04, 20, "MXN", "E5")
            | {"country": "MX"}
        ]
        self.assertFalse(lookup("auto").json["rows"])
        self.nearby.assert_not_called()
        report = lookup("include").json["rows"][0]
        self.assertEqual("E5", report["localGrade"])
        self.assertEqual("MXN", report["local"]["currency"])
        self.assertAlmostEqual(3.785411784, report["price"])
        body["grade"] = "E15"
        self.assertEqual(["MX"], lookup("include").json["missing"])

    def test_city_index_and_duplicate_pumps(self):
        self.clubs.return_value = {
            "US": [
                pump("Forecourt", 42.33, -83.04, 3.25, "USD"),
                pump("Next door", 42.3305, -83.04, 3.45, "USD"),
            ]
        }
        self.listings.return_value = (
            [
                pump("Shop", 42.33001, -83.04, 3.30, "USD"),
            ],
            True,
        )
        result = station_search.search("US", "Regular", 42.3314, -83.0458)
        self.listings.assert_called_once_with("Detroit", "MI", "Regular", "US")
        self.assertEqual(
            ["Forecourt", "Next door"], [r["name"] for r in result["rows"]]
        )
        self.assertEqual(
            "s-nderborg", city_prices.city_path("Sønderborg", "DK")
        )
        self.assertEqual("z-rich", city_prices.city_path("Zürich", "CH"))

    def test_city_source_only_uses_selected_grade_and_currency(self):
        page = (
            '<option value="EUR" selected>EUR</option>'
            '<a class="fuel on" href="../../country/ireland/dundalk">95</a>'
            '<li class="row"><span class="r-name">Main</span>'
            '<span class="r-addr">High Street</span>'
            '<span class="r-price"><b>€1.72<small>/L</small></b></span>'
            '<a class="r-go" href="?destination=54,-6.4"></a></li>'
        )
        feed = city_prices.city_feed("Dundalk", "", "E10", "IE")
        self.assertEqual("EUR", feed.currency)
        price = feed.parse(page)[0]
        self.assertEqual(1.72, price["price"])
        self.assertEqual("EUR", price["currency"])
        self.assertFalse(
            city_prices.city_feed("Dundalk", "", "B7", "IE").parse(page)
        )
        self.assertFalse(feed.parse(page.replace("selected", "")))

    def test_fuelwatch_cursor_and_currency_rate_validation(self):
        row = {
            "name": "Main",
            "county": "Louth",
            "latitude": 54,
            "longitude": -6.4,
            "prices": [
                {
                    "fuel": "petrol",
                    "price_eur_per_litre": 1.72,
                    "reported_date": "2026-12-23",
                }
            ],
        }
        with patch("requests.get") as get:
            get.side_effect = [
                Mock(
                    status_code=200,
                    iter_content=lambda _: [
                        json.dumps(
                            {
                                "stations": [row],
                                "meta": {"next_cursor": "page2"},
                            }
                        ).encode()
                    ],
                ),
                Mock(
                    status_code=200,
                    iter_content=lambda _: [b'{"stations": [], "meta": {}}'],
                ),
            ]
            rows = list(irish_prices.reports("E10", 54, -6.4, 60, "test"))
            self.assertEqual(1.72, rows[0]["price"])
            self.assertEqual("page2", get.call_args.kwargs["params"]["cursor"])
            self.assertFalse(get.call_args.kwargs["allow_redirects"])
            self.assertNotIn("test", str(get.call_args.kwargs["params"]))
        rate = {
            "quote": "EUR",
            "base": "USD",
            "date": "2026-12-23",
            "rate": 0.95,
        }
        rates = fuel_money.reference_rates(
            [
                rate,
                rate | {"rate": 0},
                rate | {"quote": "XYZ"},
                rate | {"date": "bogus", "rate": 2},
                None,
            ]
        )
        self.assertEqual({"USD": 1, "EUR": 0.95}, rates["rates"])
