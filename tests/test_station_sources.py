"""Use synthetic prices and known station IDs to exercise the free feeds."""

import unittest
from unittest.mock import patch

from src import city_prices, japan_prices, station_search, stations


class ExtraSourceTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("src.retail_prices.reports", return_value=[]))

    def test_pilot_city_country_grade_and_fuel_blend(self):
        html = """
        {locationId:"47",city:"Georgetown",state:"KY",
        country:"United States",interstate:"I-75",fuelPrices:[
        {description:"Unleaded",price:3.19},
        {description:"Plus",price:3.49},
        {description:"Auto Diesel",price:3.99},
        {description:"DEF",price:1.00}]},
        {locationId:"41",city:"Mount Sterling",state:"KY",
        country:"United States",interstate:"I-64",fuelPrices:[
        {description:"Unleaded",price:2.89,isE15:true}]},
        {locationId:"461",city:"Tilbury",state:"ON",
        country:"Canada",interstate:"ON-401",fuelPrices:[
        {description:"Super",price:1.53}]}
        """
        data = "".join(line.strip() for line in html.splitlines())
        rows = city_prices.pilot_reports(data)
        self.assertEqual(
            ["Regular", "Midgrade", "Diesel", "E15"],
            [r["grade"] for r in rows["US"]],
        )
        self.assertEqual("US gal", rows["US"][0]["unit"])
        self.assertEqual(1, len(rows["CA"]))
        ca = rows["CA"][0]
        self.assertEqual(
            ("Premium", "CAD", "L", 1.53),
            (ca["grade"], ca["currency"], ca["unit"], ca["price"]),
        )
        other = city_prices.pilot_reports(data.replace("Tilbury", "Other"))
        self.assertNotIn("CA", other)

    def test_quebec_live_prices_and_official_daily_reports(self):
        point = [
            "a",
            45.5,
            -73.57,
            "Station",
            "",
            139.9,
            None,
            171.9,
            "Rue A",
            "Montréal",
        ]
        current = stations.quebec_reports([[], point, point[:3]])
        self.assertEqual(["Regular", "Diesel"], [r["grade"] for r in current])
        self.assertAlmostEqual(1.399, current[0]["price"])
        self.assertEqual("", current[0]["date"])
        record = {
            "banniere": "Station",
            "adresse": "Rue A, Montréal",
            "date_releve": "2026-12-28",
            "prix_regulier": 146.9,
            "latitude": 45.5,
            "longitude": -73.57,
        }
        daily = stations.quebec_daily({"result": {"records": [record]}})
        with (
            patch.object(stations.clubs, "get", return_value={}),
            patch.object(city_prices.pilot, "get", return_value={}),
            patch.object(
                city_prices, "city_reports", return_value=([], False)
            ),
            patch.object(stations.quebec, "get", return_value=current) as live,
            patch.object(
                stations.quebec_backup, "get", return_value=daily
            ) as backup,
            patch.object(station_search.os, "getenv", return_value=None),
        ):
            found = station_search.search("CA", "Regular", 45.5, -73.57)
            self.assertAlmostEqual(1.399, found["rows"][0]["price"])
            backup.assert_called_once()
            self.assertEqual(1, len(found["rows"]))
            daily.append(daily[0] | {"name": "Another", "lat": 45.51})
            live.return_value = {}
            found = station_search.search("CA", "Regular", 45.5, -73.57)
            self.assertEqual(2, len(found["rows"]))
            self.assertAlmostEqual(1.469, found["rows"][0]["price"])
            self.assertEqual("2026-12-28", found["rows"][0]["date"])

    def test_highway_service_area_requires_exact_direction(self):
        def entry(direction, price):
            return f"""
            <tr><th>海老名SA<span>（{direction}）</span></th><td>
            <img alt="Brand">
            <p class="price price1">レギュラー<em>{price}</em>円</p>
            <p class="price price2">ハイオク<em>180</em>円</p>
            <p class="date">※2026/12/28現在の価格です。</p>
            </td></tr>
            """

        page = "<h2>東名</h2>" + entry("上り", 167) + entry("下り", 171)
        rows = japan_prices.highway_reports(page + entry("unknown", 101))
        self.assertEqual(4, len(rows))
        up, down = [r for r in rows if r["grade"] == "Regular"]
        self.assertEqual((167, 171), (up["price"], down["price"]))
        self.assertEqual("JPY", down["currency"])
        self.assertNotEqual(up["lat"], down["lat"])
        with (
            patch.object(stations.clubs, "get", return_value={}),
            patch.object(japan_prices.highways, "get", return_value=rows),
            patch.object(station_search.os, "getenv", return_value=None),
        ):
            found = station_search.search(
                "JP", "Regular", down["lat"], down["lng"], radius_km=0.05
            )
            self.assertEqual([171], [r["price"] for r in found["rows"]])
            found = station_search.search(
                "JP", "Regular", down["lat"], down["lng"], radius_km=2
            )
            self.assertEqual([167, 171], [r["price"] for r in found["rows"]])
