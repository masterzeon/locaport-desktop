"""Offline tests for the international and Australian feeds."""

import unittest
from unittest.mock import Mock, patch

from src import fuel, main


class FuelTests(unittest.TestCase):
    def test_download_limits_apply_to_decoded_bytes(self):
        first = Mock(status_code=200)
        first.iter_content.return_value = [b"123", b"456"]
        second = Mock(status_code=200)
        second.iter_content.return_value = [b'{"value":', b"42}"]
        with patch("requests.get", side_effect=[first, second]) as get:
            with self.assertRaisesRegex(ValueError, "too large"):
                fuel.fetch(fuel.WORLD, timeout=8, limit=5)
            first.close.assert_called_once()
            self.assertEqual({"value": 42}, fuel.fetch(fuel.WORLD, timeout=8))
            self.assertTrue(get.call_args.kwargs["stream"])
            self.assertFalse(get.call_args.kwargs["allow_redirects"])
            self.assertTrue(get.call_args.kwargs["auth"])
            second.close.assert_called_once()

    def test_provider_redirect_policy(self):
        for location, options in (
            ("https://example.org/prices", {}),
            ("http://openvan.camp/prices", {}),
            ("/prices", {"params": {"apiKey": "sample"}}),
            ("/prices", {"headers": {"Authorization": "Bearer sample"}}),
        ):
            with self.subTest(location=location), patch("requests.get") as get:
                get.return_value.status_code = 302
                get.return_value.headers = {"Location": location}
                with self.assertRaises(ValueError):
                    fuel.fetch(fuel.WORLD, timeout=8, **options)
                get.assert_called_once()
                get.return_value.close.assert_called_once()

    def test_snapshot_allows_github_release_asset_redirect(self):
        location = "https://release-assets.githubusercontent.com/sample"
        redirect = Mock(status_code=302, headers={"Location": location})
        csv = Mock(status_code=200)
        csv.iter_content.return_value = [b"\xef\xbb\xbfprice"]
        with patch("requests.get", side_effect=[redirect, csv]) as get:
            result = fuel.fetch(
                "https://github.com/sample", timeout=8, text=True
            )
            self.assertEqual("price", result)
            self.assertEqual(location, get.call_args.args[0])

    def test_prices_follow_provider_grades_and_units(self):
        country = {
            "country_name": "Sample",
            "prices": {
                "gasoline": 3.789,
                "gasoline_premium": 4,
                "premium": 4,
                "diesel": None,
                "other": -1,
                "invalid": True,
                "cng": 0.95,
            },
            "currency": "USD",
            "unit": "gallon",
            "units": {"cng": "kg"},
            "currencies": {"cng": "EUR"},
            "subdivisions": [
                {
                    "name": "Region",
                    "prices": {"gasoline": 4.1},
                    "code": "US-XY",
                    "unit": "gallon",
                    "currency": "USD",
                    "metros": [
                        {
                            "name": "Test city",
                            "prices": {"diesel": 4.8},
                            "stale": True,
                        }
                    ],
                }
            ],
        }
        payload = {
            "success": True,
            "data": {
                "US": country,
                "CA": dict(country, currency="CAD", unit="liter"),
                "NZ": dict(country, is_excluded=True),
                "FR": dict(country, prices={"gasoline": None}),
            },
        }
        with patch.object(
            fuel.world, "get", return_value=fuel.international(payload)
        ):
            data = main.app.test_client().get("/api/fuel/prices").json
        self.assertEqual({"US", "CA"}, set(data))
        prices = data["US"]["prices"]
        self.assertEqual({"gasoline", "gasoline_premium", "cng"}, set(prices))
        self.assertEqual("US gal", prices["gasoline"]["unit"])
        self.assertEqual("L", data["CA"]["prices"]["gasoline"]["unit"])
        self.assertEqual(
            {"price": 0.95, "unit": "kg", "currency": "EUR"}, prices["cng"]
        )
        city = data["US"]["regions"][0]["metros"][0]
        self.assertTrue(city["stale"])
        self.assertEqual("US gal", city["prices"]["diesel"]["unit"])

    def test_cache_expiry_and_provider_failure(self):
        feed = fuel.Feed(fuel.WORLD, fuel.international, 600)
        sample = {
            "success": True,
            "data": {
                "JP": {
                    "country_name": "Japan",
                    "prices": {"gasoline": 170},
                    "currency": "JPY",
                    "unit": "liter",
                },
            },
        }
        with (
            patch.object(fuel, "fetch") as get,
            patch.object(fuel.time, "monotonic", return_value=10) as clock,
        ):
            get.return_value = sample
            self.assertIn("JP", feed.get())
            clock.return_value = 609
            self.assertIn("JP", feed.get())
            get.assert_called_once_with(fuel.WORLD, timeout=8, text=False)
            clock.return_value = 611
            get.side_effect = fuel.requests.Timeout()
            self.assertEqual({}, feed.get())
            self.assertEqual({}, feed.get())
            self.assertEqual(2, get.call_count)
            clock.return_value = 700
            get.side_effect = None
            self.assertIn("JP", feed.get())
