"""Offline station matching and exchange-rate checks."""

import json
import unittest
from datetime import date, timedelta
from unittest.mock import Mock, patch

from src import fuel_money, main, stations
from src import retail_prices as retail


class RetailPriceTests(unittest.TestCase):
    def test_us_prices_require_the_same_station_link(self):
        html = """
        <tr><th><a href="/abc/">Street</a></th>
        <td data-label="Premium">$3.899</td></tr>
        <tr><th><a href="/other/">Station</a></th>
        <td data-label="Diesel">$3.799</td></tr>
        <li class="st" data-lat="40" data-lon="-76" data-price="2.799">
        <h3><a href="/abc/">Retail, 1 Main St</a></h3>
        <p>Posted regular</p></li>
        """
        self.assertFalse(retail.posted(html, "Diesel"))
        self.assertEqual(2.799, retail.posted(html, "Regular")[0]["price"])
        self.assertEqual(3.899, retail.posted(html, "Premium")[0]["price"])

    def test_canadian_cents_grade_and_unambiguous_pin(self):
        html = """
        <option value="ord" selected>Regular gasoline</option>
        Reference point: 43.70, -79.40 · 10 km
        Reported price (CAD cents/L)
        <tr><td>Shell<br>12 MAIN ST — TORONTO</td><td>146.90</td>
        <td>200.00</td><td>Unknown</td></tr>
        """
        index = {("Shell", "12-main-st"): {(43.69, -79.39)}}
        with patch.object(retail, "pumps", return_value=index):
            row = retail.sentinelle(html, "CA", "Regular")[0]
            self.assertAlmostEqual(1.469, row["price"])
            self.assertEqual("CAD", row["currency"])
            self.assertFalse(retail.sentinelle(html, "CA", "Diesel"))
            self.assertFalse(retail.sentinelle(html, "US", "Regular"))
            index["Shell", "12-main-st"].add((43.70, -79.39))
            self.assertFalse(retail.sentinelle(html, "CA", "Regular"))

    def test_japan_station_id_grade_and_age(self):
        html = """
        <script type="application/ld+json">{"@type":"GasStation",
        "url":"https://gasmap.jp/stations/9","name":"Test",
        "address":{"streetAddress":"Somewhere"},
        "geo":{"latitude":35.64,"longitude":139.66}}</script>
        <a href="/stations/1">レギュラー 125</a>
        <a href="/stations/9">レギュラー 165 31 日前 ハイオク 177 軽油 —</a>
        """
        centre = (35.64, 139.66)
        (row,) = retail.japan(html, "Regular", centre)
        self.assertTrue(row["stale"])
        self.assertEqual(
            (date.today() - timedelta(days=31)).isoformat(), row["date"]
        )
        self.assertEqual(165, row["price"])
        self.assertEqual(
            177, retail.japan(html, "Premium", centre)[0]["price"]
        )
        self.assertFalse(retail.japan(html, "Diesel", centre))

    def test_new_indices_are_present(self):
        for code in ("JP", "CA", "US"):
            self.assertGreater(len(retail.pumps(code)), 500)
            self.assertTrue(retail.places()[code])
        with patch.object(stations.coverage, "get", return_value=[]):
            markets = stations.catalog()["countries"]
        self.assertTrue(all("city" not in m for m in markets.values()))

    def test_two_searches_fetch_two_different_quotes(self):
        def sample(rate):
            return Mock(
                status_code=200,
                iter_content=lambda _: [
                    json.dumps(
                        {
                            "success": True,
                            "base": "USD",
                            "date": "2026-12-28T15:40:00Z",
                            "rates": {
                                "EUR": rate,
                                "BADCODE": 5,
                                "JPY": -2,
                                "USD": 2,
                            },
                        }
                    ).encode()
                ],
            )

        data = {
            "country": "US",
            "grade": "Regular",
            "lat": 38,
            "lng": -84,
            "includeRates": True,
        }
        client = main.app.test_client()
        with (
            patch.object(
                main.station_search,
                "search",
                side_effect=lambda *a: {"rows": []},
            ),
            patch(
                "requests.get", side_effect=[sample(0.92), sample(0.91)]
            ) as get,
        ):
            results = [
                client.post("/api/fuel/search", json=data).json["fx"]
                for _ in range(2)
            ]
            self.assertEqual(2, get.call_count)
            self.assertEqual({"USD": 1, "EUR": 0.92}, results[0]["rates"])
            self.assertEqual(0.91, results[1]["rates"]["EUR"])
            self.assertIn("15:40", results[1]["asOf"])
            self.assertNotIn("lat=", get.call_args.args[0])

    def test_failed_fx_sources_never_reuse_old_rates(self):
        failure = Mock(status_code=503)
        backup = Mock(
            status_code=200,
            iter_content=lambda _: [
                json.dumps(
                    [
                        {
                            "base": "USD",
                            "quote": "JPY",
                            "rate": 150,
                            "date": "2026-12-24",
                        }
                    ]
                ).encode()
            ],
        )
        with patch(
            "requests.get",
            side_effect=[
                failure,
                backup,
                failure,
                failure,
            ],
        ):
            data = fuel_money.exchange.get()
            self.assertEqual("Frankfurter", data["source"])
            self.assertEqual(150, data["rates"]["JPY"])
            self.assertEqual({}, fuel_money.exchange.get())
