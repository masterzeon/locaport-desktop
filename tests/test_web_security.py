"""Offline regression checks for the local app's browser boundary."""

import unittest
from unittest.mock import patch

from src import main


class BrowserPolicyTests(unittest.TestCase):
    def setUp(self):
        self.client = main.app.test_client()
        self.device = self.enterContext(patch.object(main, "device_call"))
        self.device.return_value = {}
        self.enterContext(patch.object(main, "location", None))

    def test_browser_policy(self):
        page = self.client.get("/")
        self.assertEqual(200, page.status_code)
        policy = page.headers["Content-Security-Policy"]
        self.assertIn("script-src 'self'", policy)
        self.assertIn("frame-ancestors 'none'", policy)
        self.assertNotIn("unsafe-inline", policy)
        self.assertNotIn("unsafe-eval", policy)
        self.assertEqual("nosniff", page.headers["X-Content-Type-Options"])
        self.assertIn("geolocation=()", page.headers["Permissions-Policy"])
        self.assertNotRegex(page.text, r'<script[^>]+src="https?://')
        self.assertNotRegex(page.text, r"\son(click|input|change)=")
        self.assertIn("/static/vendor/leaflet/leaflet.js", page.text)
        self.assertEqual(
            "no-store",
            self.client.get("/list_devices").cache_control.to_header(),
        )

    def test_device_operations_require_local_browser_context(self):
        for headers in (
            {"Origin": "https://example.org"},
            {"Origin": "null"},
            {"Origin": "http://localhost:54322"},
            {"Sec-Fetch-Site": "cross-site"},
            {"Referer": "https://example.org/"},
        ):
            with self.subTest(headers=headers):
                for route in ("/stop_location", "/stop_tunnel", "/exit"):
                    result = self.client.post(route, headers=headers)
                    self.assertEqual(403, result.status_code)
                data = self.client.get("/list_devices", headers=headers)
                self.assertEqual(403, data.status_code)
        self.device.assert_not_called()

    def test_local_urls(self):
        self.assertEqual(
            400,
            self.client.get("/", base_url="http://example.org").status_code,
        )
        origin = "http://127.0.0.1:54322"
        headers = {
            "Origin": origin,
            "Referer": origin + "/",
            "Sec-Fetch-Site": "same-origin",
        }
        response = self.client.post(
            "/stop_location", base_url=origin, headers=headers, json={}
        )
        self.assertEqual(200, response.status_code)
        self.device.assert_called_once()

    def test_invalid_input_never_uses_a_device(self):
        for body in (
            [],
            {},
            {"udid": 5},
            {"udid": " "},
            {"udid": "x" * 129},
            {"udid": "invalid/identifier"},
        ):
            for path in (
                "/connect_device",
                "/enable_developer_mode",
                "/setup_wifi",
            ):
                self.assertEqual(
                    400, self.client.post(path, json=body).status_code
                )
        response = self.client.post(
            "/connect_device", json={"udid": "test", "connType": "other"}
        )
        self.assertEqual(400, response.status_code)
        self.assertEqual(
            413,
            self.client.post("/set_location", json=["x" * 18000]).status_code,
        )
        self.client.post("/update_location", json={"lat": 1, "lng": 2})
        self.assertEqual(
            400, self.client.post("/set_location", data="invalid").status_code
        )
        self.assertEqual(
            400, self.client.post("/set_location", json={}).status_code
        )
        self.device.assert_not_called()
