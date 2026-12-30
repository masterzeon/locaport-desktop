"""Headless browser checks with fake discovery and no external requests."""

import logging
import os
import re
import threading
import unittest
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

from src import fuel, main, stations


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(main.app.config, STADIA_ENABLED=True))
        self.enterContext(patch("src.retail_prices.reports", return_value=[]))
        self.enterContext(
            patch.dict(main.station_search.city_prices.city_cache, clear=True)
        )
        self.enterContext(
            patch.object(
                main.station_search.city_prices,
                "city_reports",
                return_value=([], False),
            )
        )
        self.fx = self.enterContext(
            patch.object(
                main.fuel_money.exchange,
                "get",
                return_value={
                    "rates": {
                        "USD": 1,
                        "CAD": 1.4,
                        "EUR": 0.9,
                        "GBP": 0.8,
                        "JPY": 150,
                        "MXN": 20,
                    },
                    "dates": {"EUR": "2026-12-20"},
                },
            )
        )
        self.enterContext(
            patch.dict(os.environ, LOCAPORT_FUELWATCH_API_KEY="")
        )
        self.errors = []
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
        self.calls = []
        self.queries = []
        self.enterContext(
            patch(
                "requests.sessions.Session.request",
                side_effect=AssertionError("Unexpected network request"),
            )
        )
        self.enterContext(
            patch.object(stations.coverage, "get", return_value=["ES", "AU"])
        )
        self.clubs = self.enterContext(
            patch.object(stations.clubs, "get", return_value={})
        )
        self.enterContext(patch.object(stations.uk, "get", return_value=[]))
        self.nearby = self.enterContext(
            patch.object(stations, "nearby", return_value=[])
        )
        self.world = self.enterContext(
            patch.object(fuel.world, "get", return_value={})
        )
        self.stations = self.enterContext(
            patch.object(fuel.stations, "get", return_value={})
        )
        self.enterContext(
            patch.object(main, "device_call", side_effect=self.device_call)
        )
        self.enterContext(patch.object(main, "location", None))
        self.enterContext(
            patch.object(logging.getLogger("werkzeug"), "level", logging.ERROR)
        )
        server = make_server("127.0.0.1", 0, main.app, threaded=True)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.origin = f"http://127.0.0.1:{server.server_port}"
        browser = self.enterContext(sync_playwright()).chromium.launch()
        self.addCleanup(browser.close)
        self.page = browser.new_page()
        self.page.set_default_timeout(4000)
        self.page.route("**/*", self.route)
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.on("console", self.console)
        self.page.on("dialog", lambda dialog: dialog.accept())
        self.page.goto(self.origin)
        self.find = self.page.locator
        expect(self.find("#connect")).to_be_enabled()

    def console(self, message):
        if message.type == "error":
            self.errors.append(message.text)

    def route(self, route):
        url = route.request.url
        if url.startswith(self.origin + "/"):
            route.continue_()
        elif url.startswith("https://nominatim.openstreetmap.org/"):
            self.queries.append(url)
            route.fulfill(
                json=[
                    {
                        "lat": "41.3",
                        "lon": "-72.5",
                        "display_name": "Test park",
                    }
                ],
                headers={"Access-Control-Allow-Origin": self.origin},
            )
        elif route.request.resource_type == "image":
            route.fulfill(
                content_type="image/svg+xml",
                body=(
                    '<svg xmlns="http://www.w3.org/2000/svg" '
                    'width="256" height="256"/>'
                ),
            )
        else:
            self.errors.append("Unexpected request " + url)
            route.abort()

    def device_call(self, operation, *args, **kwargs):
        self.calls.append((operation.__name__, args))
        if operation == main.devices.discover:
            info = {
                "Identifier": "test",
                "DeviceName": "Test phone",
                "ProductVersion": "27.3",
            }
            return {
                "test": {
                    "USB": [dict(info, ConnectionType="USB")],
                    "Wi-Fi": [dict(info, ConnectionType="Network")],
                }
            }
        if operation == main.devices.setup_wifi:
            return {"wifi": True}
        if operation == main.devices.connect:
            return {
                "connected": True,
                "transport": args[1],
                "ios_version": "27.3",
            }
        return {}

    def tearDown(self):
        self.assertEqual([], self.errors)

    def test_developer_mode_help_on_wifi_and_usb(self):
        p = self.page
        required = {"developer_mode_required": True}
        p.route("**/connect_device", lambda r: r.fulfill(json=required))
        modal = self.find("#developerModeRequiredModal")
        apple = 'a[href^="https://developer.apple.com/documentation/xcode/"]'
        link = modal.locator('a[href^="/faq#"]')
        p.select_option("#device", index=1)
        p.click("#connect")
        expect(modal).to_be_visible()
        expect(modal).to_contain_text("Restart")
        expect(modal.locator(apple)).to_have_count(2)
        expect(self.find("#enable-developer")).to_be_hidden()
        help_path = link.get_attribute("href")
        p.keyboard.press("Escape")
        expect(modal).to_be_hidden()
        shortcut = self.find("#developer-help")
        expect(shortcut).to_be_visible()
        expect(shortcut).to_have_attribute("href", help_path)

        p.select_option("#device", index=0)
        p.click("#connect")
        expect(self.find("#enable-developer")).to_be_visible()
        self.assertNotIn(("enable_developer_mode", ("test",)), self.calls)
        p.click("#enable-developer")
        expect(self.find("#device-status")).to_contain_text("confirmation")
        expect(shortcut).to_be_hidden()
        self.assertIn(("enable_developer_mode", ("test",)), self.calls)

        p.set_viewport_size({"width": 320, "height": 640})
        p.goto(self.origin + help_path)
        heading = self.find("#enable-developer-mode-on-iphone")
        expect(heading).to_be_in_viewport()
        expect(self.find(apple).first).to_be_visible()
        self.assertTrue(p.evaluate("document.body.scrollWidth <= innerWidth"))

    def test_devices_and_simulation(self):
        p = self.page
        expect(self.find("#set-location")).to_be_disabled()
        p.click("#setup-wifi")
        expect(self.find("#device-status")).to_contain_text("Unplug USB")
        p.select_option("#device", index=1)
        expect(self.find("#setup-wifi")).to_be_hidden()
        p.click("#connect")
        expect(self.find("#device-status")).to_contain_text("Wi-Fi")
        p.fill("#place", "Test park")
        p.press("#place", "Enter")
        expect(self.find("#coordinates")).to_have_value(
            "41.300000, -72.500000"
        )
        p.click("#set-location")
        expect(self.find("#connection-state")).to_have_text("Simulating")
        self.assertIn(("simulate", (41.3, -72.5)), self.calls)
        p.click("#stop-location")
        expect(self.find("#device-status")).to_have_text("Simulation stopped.")
        p.click("#disconnect")
        expect(self.find("#connection-state")).to_have_text("Disconnected")
        p.click("#exit")
        p.click("#confirm-exit")
        expect(self.find("#connection-state")).to_have_text("Offline")
        expect(self.find("#refresh")).to_be_disabled()

    def test_manual_point_without_tiles_or_search(self):
        p = self.page
        p.route(
            "https://server.arcgisonline.com/**",
            lambda route: route.fulfill(status=200, body=""),
        )
        p.route(
            "https://tile.openstreetmap.org/**",
            lambda route: route.fulfill(status=200, body=""),
        )
        p.reload()
        expect(self.find("#map-note")).to_contain_text("tiles unavailable")
        p.click("#connect")
        p.fill("#coordinates", "40.1, -72.2")
        p.click("#set-location")
        expect(self.find("#connection-state")).to_have_text("Simulating")
        self.assertIn(("simulate", (40.1, -72.2)), self.calls)

    def test_imported_xml_labels_stay_plain_text(self):
        p = self.page
        p.click('[data-view="saved"]')
        p.set_input_files(
            "#track-file",
            {
                "name": "labels.kml",
                "mimeType": "application/xml",
                "buffer": (
                    b"<kml><Placemark><name><![CDATA[<b>A & B</b>]]></name>"
                    b"<description>&lt;i&gt;note&lt;/i&gt;</description>"
                    b"<Point><coordinates>-72,41</coordinates></Point>"
                    b"</Placemark></kml>"
                ),
            },
        )
        label = "<b>A & B</b>"
        button = self.find("#saved-list button").first
        expect(button).to_have_text(label)
        expect(button).to_have_attribute("title", "<i>note</i>")
        expect(button.locator("b")).to_have_count(0)
        self.find(".saved-pin").dispatch_event("mouseover")
        tooltip = self.find(".leaflet-tooltip")
        expect(tooltip).to_have_text(label)
        expect(tooltip.locator("b")).to_have_count(0)

    def test_kml_and_fuel_selection(self):
        p = self.page
        p.click('[data-view="saved"]')
        p.set_input_files(
            "#track-file",
            {
                "name": "point.kml",
                "mimeType": "application/xml",
                "buffer": (
                    b"<kml><Placemark><name>A &amp; B</name><Point>"
                    b"<coordinates>-72,41,0</coordinates></Point>"
                    b"</Placemark></kml>"
                ),
            },
        )
        expect(self.find("#saved-list")).to_contain_text("A & B")
        expect(self.find("#coordinates")).to_have_value(
            "41.000000, -72.000000"
        )
        self.stations.return_value = fuel.australian(
            {
                "regions": [
                    {
                        "region": "All",
                        "prices": [
                            {
                                "type": "E10",
                                "price": 150,
                                "lat": -31.96,
                                "lng": 115.86,
                            }
                        ],
                    }
                ]
            }
        )
        p.click("#fuel-button")
        p.fill("#fuel-city", "-31.952, 115.861")
        p.press("#fuel-city", "Enter")
        p.select_option("#fuelType", "E10")
        expect(self.find("#fuel-result")).to_contain_text("150")
        p.select_option("#fuel-units", "us")
        expect(self.find("#fuel-result")).to_contain_text("5.6781 AUD/US gal")
        expect(self.find("#units")).to_have_value("auto")
        p.select_option("#fuel-units", "default")
        expect(self.find("#fuel-result")).to_contain_text("150.0 ¢/L")
        self.world.assert_not_called()
        p.click("#select-fuel")
        expect(self.find("#coordinates")).to_have_value(
            "-31.960000, 115.860000"
        )

    def test_map_saved_files_and_mobile(self):
        p = self.page
        p.dblclick("#map", position={"x": 810, "y": 310})
        expect(self.find(".point-pin")).to_be_visible()
        p.click("#save-point")
        p.fill("#point-name", "A <b>park</b>")
        p.click("#save-form button.primary")
        p.click('[data-view="saved"]')
        expect(self.find("#saved-list")).to_have_text("A <b>park</b>Edit")
        self.assertEqual(0, self.find("#saved-list b").count())
        with p.expect_download() as download:
            p.click("#export")
        self.assertEqual(download.value.suggested_filename, "LocaPort.geojson")
        p.select_option("#theme", "dark")
        expect(self.find("html")).to_have_class("dark")
        p.set_viewport_size({"width": 390, "height": 844})
        p.click("#about-button")
        expect(self.find('#about a[href="/license"]')).to_be_visible()
        p.keyboard.press("Escape")
        p.click("#layers")
        p.select_option("#layer", "Satellite")
        expect(self.find("#layer-list")).to_be_hidden()
        self.assertTrue(p.evaluate("document.body.scrollWidth <= innerWidth"))
        p.click('[data-view="point"]')
        p.fill("#coordinates", "0, 0")
        p.press("#coordinates", "Enter")
        expect(self.find("#coordinates")).to_have_value("0.000000, 0.000000")

    def test_route_playback_and_stop(self):
        p = self.page
        p.click("#connect")
        expect(self.find("#connection-state")).to_have_text("Connected")
        p.click('[data-view="route"]')
        p.click("#draw")
        for x in (600, 700):
            p.click("#map", position={"x": x, "y": 240})
        p.click("#draw")
        expect(self.find("#play")).to_be_enabled()
        p.click("#undo")
        expect(self.find("#play")).to_be_disabled()
        p.click("#clear-track")
        p.set_input_files(
            "#track-file",
            {
                "name": "route.gpx",
                "mimeType": "application/gpx+xml",
                "buffer": (
                    b'<gpx xmlns="http://www.topografix.com/GPX/1/1"><trk>'
                    b'<trkseg><trkpt lat="37" lon="-122"/>'
                    b'<trkpt lat="38" lon="-122"/></trkseg></trk></gpx>'
                ),
            },
        )
        p.select_option("#speed", "custom")
        p.fill("#custom-speed", "0")
        expect(self.find("#play")).to_be_disabled()
        p.fill("#custom-speed", "24")
        p.click("#play")
        expect(self.find("#connection-state")).to_have_text("Simulating")
        p.click("#play")
        expect(self.find("#play-label")).to_have_text("Resume route")
        p.click("#play")
        p.click("#stop-location")
        expect(self.find("#play-label")).to_have_text("Play route")
        expect(self.find("#device-status")).to_have_text("Simulation stopped.")
        self.assertIn(("clear", ()), self.calls)

    def test_address_in_point_field(self):
        p = self.page
        p.click("#connect")
        p.fill("#coordinates", "12 Test Street, Hartford, CT")
        p.press("#coordinates", "Tab")
        self.assertFalse(self.queries)
        expect(self.find("#set-location")).to_be_disabled()
        p.press("#coordinates", "Enter")
        expect(self.find("#coordinates")).to_have_value(
            "41.300000, -72.500000"
        )
        expect(self.find("#place")).to_have_value("Test park")
        self.assertEqual(1, len(self.queries))
        self.assertIn("12+Test+Street", self.queries[0])
        p.click("#set-location")
        expect(self.find("#connection-state")).to_have_text("Simulating")
        self.assertIn(("simulate", (41.3, -72.5)), self.calls)
        p.fill("#coordinates", "999, 400")
        p.press("#coordinates", "Enter")
        self.assertEqual(1, len(self.queries))
        expect(self.find("#set-location")).to_be_disabled()

    def test_address_icon_and_no_match(self):
        p = self.page
        p.route(
            "https://nominatim.openstreetmap.org/**",
            lambda route: route.fulfill(
                json=[], headers={"Access-Control-Allow-Origin": self.origin}
            ),
        )
        p.fill("#coordinates", "15 rue inconnue, Lyon")
        p.click("#find-address")
        expect(self.find("#map-note")).to_contain_text("No matching place")
        expect(self.find("#coordinates")).to_have_value(
            "15 rue inconnue, Lyon"
        )
        expect(self.find("#save-point")).to_be_disabled()

    def mock_named_places(self):
        first = {
            "name": "Café Central",
            "display_name": "Café Central, Calle Norte 1, Madrid",
            "lat": "40.420",
            "lon": "-3.70",
            "address": {"country_code": "es", "city": "Madrid"},
        }
        second = dict(
            first,
            display_name="Café Central, Calle Sur 2, Madrid",
            lat="40.408",
            lon="-3.71",
        )

        def reply(route):
            self.queries.append(route.request.url)
            route.fulfill(
                json=[
                    None,
                    dict(first, lat=False),
                    dict(first, lon="999"),
                    first,
                    first,
                    second,
                ],
                headers={"Access-Control-Allow-Origin": self.origin},
            )

        self.page.route("https://nominatim.openstreetmap.org/**", reply)

    def test_pick_a_branch_from_point_and_map(self):
        self.mock_named_places()
        p = self.page
        p.fill("#coordinates", "Café Central, Madrid")
        p.press("#coordinates", "Tab")
        self.assertEqual(self.queries, [])
        p.click("#find-address")
        choices = self.find("#place-choices button")
        expect(choices).to_have_count(2)
        expect(choices.first).to_be_focused()
        expect(choices.first).to_contain_text("Calle Norte 1")
        expect(choices.last).to_contain_text("40.408000, -3.710000")
        expect(self.find("#save-point")).to_be_disabled()
        p.keyboard.press("Tab")
        p.keyboard.press("Enter")
        expect(self.find("#coordinates")).to_have_value("40.408000, -3.710000")
        expect(self.find("#point-match")).to_contain_text("Calle Sur 2")
        expect(self.find("#place")).to_have_value(
            "Café Central, Calle Sur 2, Madrid"
        )
        p.click("#save-point")
        expect(self.find("#point-name")).to_have_value("Café Central")
        p.keyboard.press("Escape")
        p.fill("#place", "Café Central, Madrid")
        p.press("#place", "Enter")
        choices.first.click()
        expect(self.find("#coordinates")).to_have_value("40.420000, -3.700000")
        self.assertEqual(len(self.queries), 1)
        self.assertIn("limit=8", self.queries[0])
        self.assertIn("q=Caf%C3%A9+Central", self.queries[0])
        self.assertNotIn("viewbox", self.queries[0])
        self.assertNotIn("countrycodes", self.queries[0])
        p.fill("#coordinates", "40, -3")
        p.press("#coordinates", "Enter")
        expect(self.find("#point-match")).to_be_hidden()
        expect(self.find("#place")).to_have_value("")
        self.assertEqual(len(self.queries), 1)

    def test_fuel_place_cancel_and_pick_leave_map_unchanged(self):
        self.mock_named_places()
        p = self.page
        p.click("#fuel-button")
        p.fill("#fuel-city", "Café Central, Madrid")
        self.assertFalse(self.queries)
        p.press("#fuel-city", "Enter")
        expect(self.find("#place-dialog")).to_be_visible()
        p.keyboard.press("Escape")
        expect(self.find("#fuel-result")).to_contain_text("choose a place")
        self.nearby.assert_not_called()
        expect(self.find("#fuel-dialog")).to_be_visible()
        p.press("#fuel-city", "Enter")
        self.find("#place-choices button").last.click()
        expect(self.find("#fuel-match")).to_contain_text("Calle Sur 2")
        expect(self.find("#fuel-match")).to_contain_text("40.408000")
        expect(self.find("#fuel-result")).to_contain_text("No reports")
        self.nearby.assert_called_with(
            "ES", "E5", 40.408, -3.71, stations.RADIUS_KM
        )
        self.assertEqual(len(self.queries), 1)
        expect(self.find("#coordinates")).to_have_value("")
        self.assertTrue(p.evaluate("marker == null"))
        p.fill("#fuel-city", "Another place")
        expect(self.find("#fuel-match")).to_be_hidden()

    def test_single_office_is_text_and_reuses_its_address_for_fuel(self):
        name = "Office <img src=x onerror=alert(1)>"
        office = {
            "name": name,
            "display_name": name + ", Test Street",
            "lat": "38.053",
            "lon": "-84.459",
            "category": "office",
            "address": {
                "country_code": "us",
                "city": "Lexington",
                "ISO3166-2-lvl4": "US-KY",
            },
        }

        def reply(route):
            self.queries.append(route.request.url)
            route.fulfill(
                json=[office],
                headers={"Access-Control-Allow-Origin": self.origin},
            )

        p = self.page
        p.route("https://nominatim.openstreetmap.org/**", reply)
        p.fill("#place", "Test Office, Lexington")
        p.press("#place", "Enter")
        expect(self.find("#point-match strong")).to_have_text(name)
        expect(self.find("#point-match img")).to_have_count(0)
        expect(self.find("#place-dialog")).to_be_hidden()
        p.click("#fuel-button")
        expect(self.find("#fuel-match strong")).to_have_text(name)
        expect(self.find("#fuel-match small")).to_have_count(0)
        expect(self.find("#fuel-area")).to_contain_text("Lexington, KY")
        self.assertEqual(len(self.queries), 1)

    def test_auto_theme_and_persistent_overrides(self):
        p = self.page
        p.evaluate("localStorage.setItem('locaport-dark', 'false')")
        p.emulate_media(color_scheme="dark")
        p.reload()
        expect(self.find("#theme")).to_have_value("auto")
        html = self.find("html")
        expect(html).to_have_class("dark")
        p.emulate_media(color_scheme="light")
        expect(html).not_to_have_class("dark")
        p.select_option("#theme", "light")
        p.emulate_media(color_scheme="dark")
        p.reload()
        expect(self.find("#theme")).to_have_value("light")
        expect(html).not_to_have_class("dark")
        p.select_option("#theme", "auto")
        expect(html).to_have_class("dark")

    def test_unlock_and_automatic_discovery(self):
        p = self.page
        p.clock.install()
        p.route(
            "**/list_devices", lambda route: route.fulfill(json={}), times=1
        )
        p.click("#refresh")
        status = self.find("#device-status")
        expect(status).to_contain_text("Unlock")
        expect(status).not_to_have_class("text-danger")
        expect(self.find("#connect")).to_be_disabled()
        p.clock.fast_forward(5200)
        expect(self.find("#connect")).to_be_enabled()
        expect(status).to_be_empty()

    def test_international_prices_and_metro(self):
        p = self.page
        self.world.return_value = fuel.international(
            {
                "success": True,
                "data": {
                    "US": {
                        "country_name": "United States",
                        "unit": "gallon",
                        "currency": "USD",
                        "prices": {"gasoline": 3.3},
                        "subdivisions": [
                            {
                                "name": "Alaska",
                                "code": "US-AK",
                                "currency": "USD",
                                "unit": "gallon",
                                "prices": {"diesel": 4.7},
                                "metros": [
                                    {
                                        "name": "Anchorage",
                                        "code": "US-AK-anchorage",
                                        "prices": {"diesel": 4.8},
                                    }
                                ],
                            }
                        ],
                    },
                    "CA": {
                        "country_name": "Canada",
                        "unit": "liter",
                        "currency": "CAD",
                        "prices": {"gasoline": 1.63},
                    },
                },
            }
        )
        self.world.assert_not_called()
        p.click("#fuel-button")
        p.click("[data-fuel=averages]")
        p.select_option("#fuelCountry", "US")
        expect(self.find("#fuel-result")).to_contain_text("3.30 USD/US gal")
        p.select_option("#fuelRegion", "US-AK")
        expect(self.find("#fuel-result")).to_contain_text("4.70 USD/US gal")
        p.select_option("#fuelMetro", "US-AK-anchorage")
        expect(self.find("#fuel-result")).to_contain_text("4.80 USD/US gal")
        expect(self.find("#fuel-detail")).to_contain_text("Metro average")
        p.select_option("#fuelCountry", "CA")
        expect(self.find("#fuel-metros")).to_be_hidden()
        expect(self.find("#fuel-result")).to_contain_text("163.0 ¢/L (CAD)")
        p.select_option("#fuel-units", "imperial")
        expect(self.find("#fuel-result")).to_contain_text("7.4101 CAD/imp gal")
        p.keyboard.press("Escape")
        p.select_option("#units", "us")
        p.click("#fuel-button")
        p.click("[data-fuel=averages]")
        expect(self.find("#fuel-units")).to_have_value("default")
        expect(self.find("#fuel-result")).to_contain_text("163.0 ¢/L (CAD)")
        p.select_option("#fuel-units", "auto")
        expect(self.find("#fuel-result")).to_contain_text("163.0 ¢/L (CAD)")
        expect(self.find("#units")).to_have_value("us")
        expect(self.find("#fuel-source")).to_be_visible()
        p.click("#select-fuel")
        expect(self.find("#map-note")).to_contain_text("Showing the area")
        expect(self.find("#coordinates")).to_have_value("")
        self.assertIn("countrycodes=ca", self.queries[-1])

    def test_no_color_preference_uses_light(self):
        p = self.page
        p.add_init_script("window.matchMedia = undefined")
        p.reload()
        expect(self.find("#theme")).to_have_value("auto")
        expect(self.find("html")).not_to_have_class("dark")
        self.assertEqual(
            "light",
            p.evaluate(
                "getComputedStyle(document.documentElement).colorScheme"
            ),
        )
        p.select_option("#theme", "dark")
        expect(self.find("html")).to_have_class("dark")

    def test_auto_units_follow_the_view_and_point_offline(self):
        p = self.page
        expect(self.find("#units")).to_have_value("auto")
        scale = self.find(".leaflet-control-scale-line")
        drive = self.find('#speed option[value="50"]')
        for coords, speed, distance in (
            ("40.74, -74", "31.1 mph", "ft|mi"),
            ("43.65, -79.38", "50 km/h", "m|km"),
            ("51.51, -0.12", "31.1 mph", "ft|mi"),
            ("18.47, -66.1", "31.1 mph", "m|km"),
        ):
            p.fill("#coordinates", coords)
            p.press("#coordinates", "Enter")
            expect(drive).to_have_text("Drive · " + speed)
            expect(scale).to_have_count(1)
            expect(scale).to_have_text(re.compile(r" (" + distance + ")$"))
        p.evaluate("map.setView([48.86, 2.35], 12, {animate: false})")
        expect(drive).to_have_text("Drive · 50 km/h")
        self.assertFalse(self.queries)

    def test_saved_unit_override_and_custom_speed(self):
        p = self.page
        p.select_option("#units", "us")
        p.reload()
        expect(self.find("#units")).to_have_value("us")
        p.fill("#coordinates", "48.86, 2.35")
        p.press("#coordinates", "Enter")
        p.click('[data-view="route"]')
        p.select_option("#speed", "custom")
        p.fill("#custom-speed", "30")
        expect(self.find("#speed-unit")).to_have_text("mph")
        p.click("#draw")
        for x in (650, 860):
            p.click("#map", position={"x": x, "y": 300})
        p.click("#draw")
        status = self.find("#route-status")
        expect(status).to_contain_text(" mi · ")
        minutes = status.inner_text().split(" · ")[1]
        for _ in range(3):
            p.select_option("#units", "metric")
            expect(self.find("#custom-speed")).to_have_value("48.28")
            expect(self.find("#speed-unit")).to_have_text("km/h")
            expect(status).to_contain_text(" km · " + minutes)
            p.select_option("#units", "imperial")
            expect(self.find("#custom-speed")).to_have_value("30")
            expect(status).to_contain_text(" mi · " + minutes)
        self.assertAlmostEqual(p.evaluate("speedKmh()"), 48.28032)
        p.fill("#custom-speed", "700")
        expect(status).to_contain_text("621.36 mph")
        p.select_option("#units", "auto")
        expect(self.find("#speed-unit")).to_have_text("km/h")
        expect(status).to_contain_text("999.99 km/h")

    def test_speed_field_units_are_independent(self):
        p = self.page
        p.set_viewport_size({"width": 340, "height": 775})
        p.select_option("#units", "metric")
        p.click('[data-view="route"]')
        picker = self.find("#speed-units")
        expect(picker).to_have_value("default")
        expect(self.find("#speed-mode")).to_have_text("Default")
        picker.select_option("imperial")
        expect(self.find('#speed option[value="50"]')).to_have_text(
            "Drive · 31.1 mph"
        )
        p.select_option("#speed", "custom")
        expect(self.find("#speed-unit")).to_have_text("mph")
        p.fill("#custom-speed", "30")
        self.assertAlmostEqual(p.evaluate("speedKmh()"), 48.28032)
        expect(self.find("#units")).to_have_value("metric")
        picker.select_option("default")
        expect(self.find("#custom-speed")).to_have_value("48.28")
        expect(self.find("#speed-unit")).to_have_text("km/h")
        p.fill("#custom-speed", "50")
        picker.select_option("imperial")
        expect(self.find("#custom-speed")).to_have_value("31.07")
        self.assertEqual(50, p.evaluate("speedKmh()"))
        p.fill("#custom-speed", "")
        picker.select_option("metric")
        expect(self.find("#custom-speed")).to_have_value("")
        self.assertTrue(p.evaluate("document.body.scrollWidth <= innerWidth"))
        picker.select_option("imperial")
        p.reload()
        expect(picker).to_have_value("default")
        expect(self.find("#units")).to_have_value("metric")
        expect(self.find("#speed-unit")).to_have_text("km/h")

    def test_speed_override_survives_auto_country_change(self):
        p = self.page
        p.click('[data-view="route"]')
        p.select_option("#speed", "custom")
        p.select_option("#speed-units", "metric")
        p.fill("#custom-speed", "80")
        p.evaluate("map.setView([40.74, -74], 12, {animate: false})")
        expect(self.find("header .unit-picker span")).to_have_text("mph")
        expect(self.find("#speed-unit")).to_have_text("km/h")
        expect(self.find("#custom-speed")).to_have_value("80")
        p.select_option("#speed-units", "default")
        expect(self.find("#speed-unit")).to_have_text("mph")
        expect(self.find("#custom-speed")).to_have_value("49.71")
        p.evaluate("map.setView([48.86, 2.35], 12, {animate: false})")
        expect(self.find("#custom-speed")).to_have_value("80")
        expect(self.find("#speed-unit")).to_have_text("km/h")

    def test_map_works_when_primary_provider_and_intl_are_missing(self):
        p = self.page
        p.add_init_script("Intl.DisplayNames = undefined;")
        p.route(
            "https://tile.openstreetmap.org/**",
            lambda route: route.fulfill(content_type="image/png", body=b""),
        )
        p.reload()
        expect(self.find("#layer")).to_have_value("World streets")
        expect(
            self.find('img.leaflet-tile-loaded[src*="World_Street_Map"]').first
        ).to_be_visible()
        p.click("#zoom-in")
        expect(self.find("#zoom-out")).to_be_enabled()
        p.click("#fuel-button")
        expect(self.find("#fuel-city")).to_have_value("")

    def test_prompt_width_and_cross_country_search(self):
        p = self.page
        p.click("#fuel-button")
        for width in (320, 390, 435, 832, 1150):
            p.set_viewport_size({"width": width, "height": 850})
            for selector in ("#place", "#coordinates", "#fuel-city"):
                self.assertTrue(
                    self.find(selector).evaluate(
                        """el => {
                        const ctx=document.createElement('canvas')
                            .getContext('2d');
                        const style=getComputedStyle(el);
                        ctx.font=style.fontSize+' '+style.fontFamily;
                        return ctx.measureText(el.placeholder).width
                            <= el.clientWidth;
                    }"""
                    ),
                    f"{selector} at {width}",
                )

        def reply(route):
            self.queries.append(route.request.url)
            route.fulfill(
                json=[
                    {
                        "address": {
                            "country_code": "ca",
                            "city": "Toronto",
                            "ISO3166-2-lvl4": "CA-ON",
                        },
                        "lat": "43.65",
                        "lon": "-79.38",
                    }
                ],
                headers={"Access-Control-Allow-Origin": self.origin},
            )

        p.route("https://nominatim.openstreetmap.org/**", reply)
        p.fill("#fuel-city", "M5V 3L9")
        p.press("#fuel-city", "Enter")
        expect(self.find("#fuel-market")).to_have_text("Canada")
        self.assertIn("postalcode=", self.queries[-1])
        self.assertNotIn("countrycodes=", self.queries[-1])
        expect(self.find("#fuel-city")).to_have_attribute(
            "placeholder", "Postcode, city, address, or coordinates"
        )

    def test_fuel_opens_at_view_and_accepts_a_different_market(self):
        p = self.page
        p.evaluate("map.setView([40.417,-3.704], 13, {animate:false})")
        p.click("#fuel-button")
        expect(self.find("#fuelCountry")).to_have_value("ES")
        expect(self.find("#fuel-market")).to_have_text("Spain")
        expect(self.find("#fuelCountry")).to_be_hidden()
        p.fill("#fuel-city", "48.86,2.35")
        p.press("#fuel-city", "Enter")
        expect(self.find("#fuel-market")).to_have_text("France")
        expect(self.find("#fuel-city")).to_have_value("48.86,2.35")
        self.assertEqual(0, self.find(".point-pin").count())
        p.keyboard.press("Escape")
        expect(self.find("#coordinates")).to_have_value("")

    def test_default_without_stadia_key(self):
        main.app.config["STADIA_ENABLED"] = False
        self.page.emulate_media(color_scheme="dark")
        self.page.reload()
        selector = 'img.leaflet-tile-loaded[src*="tile.openstreetmap.org"]'
        expect(self.find(selector).first).to_be_visible()
        expect(self.find("#layer")).to_have_value("OpenStreetMap")
        expect(self.find("#layer option[value='auto']")).to_have_count(0)
        expect(self.find("html")).to_have_class("dark")
        expect(self.find(".leaflet-tile-pane")).to_have_css("filter", "none")
        expect(
            self.find("#layer option[value='Stadia Bright']")
        ).to_have_count(0)
        self.page.emulate_media(color_scheme="light")
        expect(self.find("html")).not_to_have_class("dark")
        expect(self.find("#layer")).to_have_value("OpenStreetMap")

    def test_layer_failure_returns_to_openstreetmap(self):
        self.page.route(
            "https://tiles.stadiamaps.com/**",
            lambda route: route.fulfill(content_type="image/png", body=b""),
        )
        self.page.click("#layers")
        self.page.select_option("#layer", "Stadia Bright")
        expect(self.find("#map-note")).to_contain_text(
            "Switched to OpenStreetMap"
        )
        expect(self.find("#layer")).to_have_value("OpenStreetMap")

    def test_appearance_does_not_restyle_or_reload_any_map(self):
        p = self.page
        for name in p.locator("#layer option").all_text_contents():
            p.click("#layers")
            p.select_option("#layer", name)
            p.evaluate("window.originalTiles = tiles")
            for mode in ("dark", "light"):
                p.select_option("#theme", mode)
                expect(self.find("html")).to_have_attribute("data-theme", mode)
                expect(self.find("#layer")).to_have_value(name)
                self.assertTrue(p.evaluate("tiles === window.originalTiles"))
                expect(self.find(".leaflet-tile-pane")).to_have_css(
                    "filter", "none"
                )

    def test_world_uses_active_tiles_through_zoom_and_theme_changes(self):
        page = self.page
        page.set_viewport_size({"width": 1474, "height": 912})

        def active_tiles(path):
            selector = f'#map img.leaflet-tile-loaded[src*="{path}"]'
            expect(self.find(selector).first).to_be_visible()

        page.emulate_media(color_scheme="light")
        active_tiles("tile.openstreetmap.org")
        page.emulate_media(color_scheme="dark")
        expect(self.find("html")).to_have_class("dark")
        active_tiles("tile.openstreetmap.org")
        page.click("#layers")
        page.select_option("#layer", "Satellite")
        active_tiles("/World_Imagery/MapServer/tile/")
        page.emulate_media(color_scheme="light")
        page.click("#zoom-in")
        expect(self.find("#zoom-out")).to_be_enabled()
        active_tiles("/World_Imagery/MapServer/tile/3/")
        page.click("#zoom-out")
        expect(self.find("#zoom-out")).to_be_disabled()
        page.click("#layers")
        page.click("#fit-map")
        active_tiles("/World_Imagery/MapServer/tile/2/")
        expect(self.find("#layer")).to_have_value("Satellite")
        expect(self.find("#coordinates")).to_have_value("")
        page.click("#layers")
        page.select_option("#layer", "Alidade Dark")
        active_tiles("/tiles/alidade_smooth_dark/")

    def test_wrapped_map_click_selects_the_visible_place(self):
        page = self.page
        page.set_viewport_size({"width": 1440, "height": 720})
        expect(self.find("#map")).to_have_css("width", "1440px")
        position = {"x": 1315, "y": 272}
        page.dblclick("#map", position=position)
        expect(self.find(".point-pin")).to_be_visible()
        lat, lng = map(float, page.input_value("#coordinates").split(","))
        self.assertGreater(lat, 0)
        self.assertTrue(-180 <= lng < -150)
        point = page.evaluate("map.latLngToContainerPoint(marker.getLatLng())")
        self.assertAlmostEqual(point["x"], position["x"], delta=1)
        self.assertAlmostEqual(point["y"], position["y"], delta=1)

    def test_zoom_from_world_without_searching(self):
        p = self.page
        p.set_viewport_size({"width": 1440, "height": 840})
        p.wait_for_function("() => map.getSize().x === 1440")
        self.find("#crosshair").hover()
        p.mouse.wheel(0, -100)
        p.wait_for_function("() => map.getZoom() > map.getMinZoom()")
        p.click("#layers")
        p.click("#fit-map")
        # Preserve the geography under the pointer across rapid inputs.
        p.mouse.move(732, 330)
        p.evaluate("""window.anchor =
            map.containerPointToLatLng([732, 330])""")
        p.mouse.wheel(0, -100)
        p.wait_for_function("() => map.getZoom() > map.getMinZoom()")
        p.evaluate("window.firstZoom = map.getZoom()")
        p.mouse.wheel(0, -100)
        p.wait_for_function("() => map.getZoom() > window.firstZoom")
        self.assertLessEqual(
            p.evaluate("""map.latLngToContainerPoint(window.anchor)
                .distanceTo([732, 330])"""),
            2,
        )
        expect(self.find("#coordinates")).to_have_value("")
        for _ in range(2):
            zoom = p.evaluate("map.getZoom()")
            p.mouse.dblclick(732, 330)
            self.assertAlmostEqual(zoom + 1, p.evaluate("map.getZoom()"))
        p.click("#zoom-in")
        point = p.evaluate("map.latLngToContainerPoint(marker.getLatLng())")
        self.assertAlmostEqual(point["x"], 732, delta=2)
        self.assertAlmostEqual(point["y"], 330, delta=2)
        self.assertFalse(self.queries)

    def test_browser_region_when_system_country_is_missing(self):
        self.page.add_init_script(
            "Object.defineProperty(navigator, 'language', "
            "{get: () => 'en-US'})"
        )
        with patch.object(main, "get_user_country", return_value=None):
            self.page.reload()
        expect(self.find("header .unit-picker span")).to_have_text("mph")
        self.page.click("#fuel-button")
        for selector in ["#place", "#coordinates", "#fuel-city"]:
            expect(self.find(selector)).to_have_attribute(
                "placeholder", "ZIP code, city, address, or coordinates"
            )
        expect(self.find("#fuel-city")).to_have_value("")
        expect(self.find("#fuel-market")).to_have_text("Auto-detect")

    def test_world_and_full_search_prompts(self):
        page = self.page
        prompt = self.find("#coordinates").get_attribute("placeholder")
        self.assertIn(
            prompt,
            (
                "ZIP code, city, address, or coordinates",
                "Postcode, city, address, or coordinates",
            ),
        )
        expect(self.find('label[for="coordinates"]')).to_have_text(prompt)
        expect(self.find("#coordinates")).to_have_attribute(
            "placeholder", prompt
        )
        for width, height in ((1300, 780), (320, 760), (1320, 840)):
            page.set_viewport_size({"width": width, "height": height})
            page.wait_for_function(
                """() => {
                    if (map.getSize().x !== innerWidth) return false;
                    const c = visibleCenter();
                    const world = map.getPixelWorldBounds();
                    const tl = map.latLngToContainerPoint([85, -180]);
                    const br = map.latLngToContainerPoint([-85, 180]);
                    return Math.abs(c.lat) < 2 && Math.abs(c.lng) < 2
                        && tl.x >= mapOffset() && tl.y >= 0
                        && br.x <= innerWidth && br.y <= map.getSize().y
                        && world.getSize().x <= map.getSize().y + 0.01
                        && map.getZoom() === map.getMinZoom();
                }"""
            )
            for selector in ("#place", "#coordinates"):
                self.assertTrue(
                    self.find(selector).evaluate(
                        """input => {
                            const ctx = document.createElement('canvas')
                                .getContext('2d');
                            ctx.font = getComputedStyle(input).font;
                            const w = ctx.measureText(input.placeholder).width;
                            return w > 0 && w + 15 < input.clientWidth;
                        }"""
                    )
                )
        expect(self.find("#coordinates")).to_have_value("")
        page.click("#zoom-in")
        expect(self.find("#zoom-out")).to_be_enabled()
        page.click("#zoom-out")
        expect(self.find("#zoom-out")).to_be_disabled()
        self.assertTrue(page.evaluate("worldView"))
        page.evaluate("map.setView([10, 10], 5, {animate: false})")
        page.click("#layers")
        page.click("#fit-map")
        expect(self.find("#zoom-out")).to_be_disabled()
        self.assertEqual(0, self.find(".point-pin").count())
        page.fill("#coordinates", "41.38, 2.17")
        page.press("#coordinates", "Enter")
        expect(self.find("#zoom-out")).to_be_enabled()
        page.fill("#coordinates", "")
        expect(self.find("#zoom-out")).to_be_disabled()
        expect(self.find("#coordinates")).to_have_value("")

    def enable_location(self, handler):
        main.app.config["HOST_LOCATION"] = True
        self.page.route(self.origin + "/api/current-location", handler)
        self.page.reload()
        expect(self.find("#location-consent")).to_be_visible()

    def test_shared_startup_location_searches_only_on_opening_fuel(self):
        p = self.page
        requests = []

        def locate(route):
            requests.append(route.request.method)
            route.fulfill(json={"lat": 40.417, "lng": -3.704, "accuracy": 21})

        self.enable_location(locate)
        self.assertFalse(requests)
        p.click("#use-location")
        point = "40.417000, -3.704000"
        expect(self.find("#coordinates")).to_have_value(point)
        expect(self.find("#map-note")).to_contain_text("21 m")
        self.assertGreaterEqual(p.evaluate("map.getZoom()"), 13)
        p.reload()
        expect(self.find("#coordinates")).to_have_value(point)
        self.assertEqual(requests, ["POST", "POST"])
        self.assertNotIn(point, p.evaluate("JSON.stringify(localStorage)"))
        self.nearby.assert_not_called()
        self.assertFalse(self.queries)
        self.nearby.return_value = [
            stations.report(
                name="Test station",
                lat=40.417,
                lng=-3.704,
                address="",
                region="",
                grade="E5",
                price=1.65,
                currency="EUR",
                unit="L",
                observed=None,
            )
        ]
        p.click("#fuel-button")
        expect(self.find("#fuel-city")).to_have_value(point)
        expect(self.find("#fuel-result")).to_have_text("1.65 EUR/L")
        expect(self.find("#select-fuel")).to_be_enabled()
        self.nearby.assert_called_once_with(
            "ES", "E5", 40.417, -3.704, stations.RADIUS_KM
        )
        p.keyboard.press("Escape")
        p.click("#settings")
        p.uncheck("#locate-at-start")
        p.click("#settings-form .primary")
        p.reload()
        expect(self.find("#location-consent")).to_be_hidden()
        expect(self.find("#coordinates")).to_have_value("")
        self.assertEqual(len(requests), 2)

    def test_shared_location_respects_saved_fuel_opt_out(self):
        p = self.page
        p.click("#settings")
        p.uncheck("#auto-fuel-search")
        p.click("#settings-form .primary")
        self.enable_location(
            lambda r: r.fulfill(json={"lat": 40.417, "lng": -3.704})
        )
        p.click("#use-location")
        expect(self.find("#coordinates")).to_have_value("40.417000, -3.704000")
        p.click("#fuel-button")
        expect(self.find("#fuel-city")).to_have_value("40.417000, -3.704000")
        expect(self.find("#fuel-result")).to_contain_text("Press Enter")
        self.nearby.assert_not_called()
        self.assertFalse(self.queries)
        p.press("#fuel-city", "Enter")
        expect(self.find("#fuel-result")).to_contain_text("No reports")
        self.nearby.assert_called_once()

    def test_open_fuel_while_waiting_for_location_uses_new_pin_once(self):
        p = self.page
        held = []
        self.enable_location(held.append)
        p.click("#use-world")
        p.fill("#coordinates", "41.38, 2.17")
        p.press("#coordinates", "Enter")
        with p.expect_request("**/api/current-location"):
            p.click("#recenter")
        p.click("#fuel-button")
        expect(self.find("#fuel-result")).to_contain_text("Finding")
        self.nearby.assert_not_called()
        held[0].fulfill(json={"lat": 40.417, "lng": -3.704})
        expect(self.find("#fuel-city")).to_have_value("40.417000, -3.704000")
        expect(self.find("#fuel-result")).to_contain_text("No reports")
        self.nearby.assert_called_once_with(
            "ES", "E5", 40.417, -3.704, stations.RADIUS_KM
        )

    def test_late_fix_cannot_submit_after_edit_or_close(self):
        p = self.page
        held = []
        self.enable_location(held.append)
        for button in ("#use-location", "#recenter"):
            with p.expect_request("**/api/current-location"):
                p.click(button)
            p.click("#fuel-button")
            expect(self.find("#fuel-result")).to_contain_text("Finding")
            if button == "#use-location":
                p.fill("#fuel-city", "London")
            else:
                p.keyboard.press("Escape")
            held.pop().fulfill(json={"lat": 40.417, "lng": -3.704})
            expect(self.find("#recenter")).to_be_enabled()
            if button == "#use-location":
                expect(self.find("#fuel-city")).to_have_value("London")
                p.keyboard.press("Escape")
            self.nearby.assert_not_called()
            self.assertFalse(self.queries)

    def test_location_denied_preserves_pin_and_manual_retry(self):
        p = self.page
        replies = iter(
            [
                {"reason": "denied"},
                {"reason": "timeout"},
                {"lat": 41, "lng": -72},
            ]
        )
        self.enable_location(lambda r: r.fulfill(json=next(replies)))
        p.click("#use-location")
        expect(self.find("#map-note")).to_contain_text("Location Services")
        p.reload()
        expect(self.find("#location-consent")).to_be_hidden()
        p.fill("#coordinates", "40, -74")
        p.press("#coordinates", "Enter")
        p.click("#recenter")
        expect(self.find("#map-note")).to_contain_text("timed out")
        expect(self.find("#coordinates")).to_have_value(
            "40.000000, -74.000000"
        )
        p.click("#recenter")
        expect(self.find("#coordinates")).to_have_value(
            "41.000000, -72.000000"
        )
        p.click("#settings")
        expect(self.find("#locate-at-start")).not_to_be_checked()

    def test_late_location_cannot_replace_a_manual_selection(self):
        p = self.page
        held = []
        self.enable_location(held.append)
        p.click("#use-world")
        p.reload()
        expect(self.find("#location-consent")).to_be_hidden()
        self.assertFalse(held)
        with p.expect_request("**/api/current-location"):
            p.click("#recenter")
        expect(self.find("#recenter")).to_be_disabled()
        p.fill("#coordinates", "40, -74")
        p.press("#coordinates", "Enter")
        expect(self.find("#recenter")).to_be_enabled()
        held[0].fulfill(json={"lat": 41, "lng": -72})
        expect(self.find("#coordinates")).to_have_value(
            "40.000000, -74.000000"
        )
        self.assertTrue(p.evaluate("pendingPosition === null"))

    def test_review_fuel_location_before_it_leaves_the_tab(self):
        p = self.page
        p.click("#settings")
        p.uncheck("#auto-fuel-search")
        p.click("#settings-form .primary")
        p.reload()
        p.fill("#coordinates", "40.417, -3.704")
        p.press("#coordinates", "Enter")
        p.click("#fuel-button")
        expect(self.find("#fuel-city")).to_have_value("40.417000, -3.704000")
        expect(self.find("#fuel-result")).to_contain_text("Press Enter")
        self.nearby.assert_not_called()
        self.assertFalse(self.queries)
        p.press("#fuel-city", "Enter")
        expect(self.find("#fuel-result")).to_contain_text("No reports")
        self.nearby.assert_called_once()
        p.fill("#fuel-city", "101, -200")
        p.press("#fuel-city", "Enter")
        expect(self.find("#fuel-result")).to_contain_text("latitude")
        self.assertFalse(self.queries)
        self.nearby.assert_called_once()
        p.keyboard.press("Escape")
        expect(self.find("#fuel-city")).to_have_value("")

    def test_search_radius_uses_the_country_and_unit_override(self):
        p = self.page
        p.click("#fuel-button")
        expect(self.find("#fuelCountry")).to_be_hidden()
        expect(self.find("#fuel-city")).to_have_value("")
        self.nearby.assert_not_called()
        for code, point, distance in (
            ("GB", "51.507, -0.128", "60 mi"),
            ("CA", "43.652, -79.38", "96.56 km"),
            ("JP", "35.68, 139.68", "96.56 km"),
            ("US", "38.05, -84.46", "60 mi"),
        ):
            p.fill("#fuel-city", point)
            p.press("#fuel-city", "Enter")
            expect(self.find("#fuelCountry")).to_have_value(code)
            prefix = "ZIP code" if code == "US" else "Postcode"
            expect(self.find("#fuel-city")).to_have_attribute(
                "placeholder", prefix + ", city, address, or coordinates"
            )
            value, unit = distance.split()
            expect(self.find("#fuel-radius")).to_have_value(value)
            expect(self.find("#radius-unit")).to_have_value(unit)
        p.keyboard.press("Escape")
        p.select_option("#units", "metric")
        p.click("#fuel-button")
        p.fill("#fuel-city", "38.05, -84.46")
        p.press("#fuel-city", "Enter")
        expect(self.find("#fuel-radius")).to_have_value("96.56")
        expect(self.find("#radius-unit")).to_have_value("km")

    def test_radius_edit_and_reset_reuse_location(self):
        p = self.page
        self.nearby.return_value = [
            stations.report(
                name=str(i),
                lat=40.417 + i / 100,
                lng=-3.704,
                address="Station Rd",
                grade="E5",
                price=3 - i / 10,
                currency="EUR",
                unit="L",
                region="",
                observed=None,
            )
            for i in (1, 5, 10)
        ]
        p.click("#fuel-button")
        p.fill("#fuel-city", "40.417, -3.704")
        p.press("#fuel-city", "Enter")
        options = self.find("#fuelStation option")
        expect(options).to_have_count(3)
        expect(self.find("#fuel-result")).to_have_text("2.00 EUR/L")
        p.fill("#fuel-radius", "6")
        p.press("#fuel-radius", "Enter")
        expect(options).to_have_count(2)
        expect(self.find("#fuel-result")).to_have_text("2.50 EUR/L")
        self.nearby.assert_called_with("ES", "E5", 40.417, -3.704, 6)
        p.select_option("#radius-unit", "mi")
        expect(self.find("#fuel-radius")).to_have_value("3.7282")
        expect(self.find("#fuel-detail")).to_contain_text("mi")
        p.fill("#fuel-radius", "1")
        p.press("#fuel-radius", "Tab")
        expect(options).to_have_count(1)
        self.nearby.assert_called_with("ES", "E5", 40.417, -3.704, 1.609344)
        p.fill("#fuel-radius", "0")
        expect(self.find("#select-fuel")).to_be_disabled()
        p.click("#radius-reset")
        expect(options).to_have_count(3)
        expect(self.find("#fuel-radius")).to_have_value("60")
        self.assertFalse(self.queries)

    def test_missing_exchange_rate_keeps_the_original_quote(self):
        self.fx.return_value = {}
        self.nearby.return_value = [
            stations.report(
                name="Pump",
                address="Main Street",
                region="",
                grade="E5",
                lat=40.417,
                lng=-3.704,
                price=1.6,
                currency="EUR",
                unit="L",
                observed=None,
            )
        ]
        p = self.page
        p.click("#fuel-button")
        p.fill("#fuel-city", "40.417, -3.704")
        p.press("#fuel-city", "Enter")
        expect(self.find("#fuel-result")).to_have_text("1.60 EUR/L")
        expect(self.find("#border-options")).to_be_hidden()
        p.select_option("#fuel-currency", "USD")
        expect(self.find("#fuel-result")).to_have_text("1.60 EUR/L")
        expect(self.find("#fuel-conversion")).to_contain_text(
            "Exchange rate unavailable"
        )
        p.select_option("#fuel-currency", "auto")
        expect(self.find("#fuel-conversion")).to_be_hidden()

    def test_border_quotes_preferences_and_gps_search(self):
        p = self.page
        self.clubs.return_value = {
            "CA": [
                stations.report(
                    name="Windsor",
                    address="",
                    region="ON",
                    grade="Regular",
                    lat=42.31,
                    lng=-83.03,
                    price=1.05,
                    unit="L",
                    currency="CAD",
                    observed=None,
                )
            ],
            "US": [
                stations.report(
                    name="Detroit",
                    address="",
                    region="MI",
                    grade="Regular",
                    lat=42.33,
                    lng=-83.04,
                    price=3,
                    unit="US gal",
                    currency="USD",
                    observed=None,
                )
            ],
        }
        p.click("#fuel-button")
        prompt = self.find("#coordinates").get_attribute("placeholder")
        self.assertIn(
            prompt,
            (
                "ZIP code, city, address, or coordinates",
                "Postcode, city, address, or coordinates",
            ),
        )
        expect(self.find("#fuel-city")).to_have_attribute(
            "placeholder", prompt
        )
        expect(self.find('label[for="fuel-city"]')).to_have_text(prompt)
        p.fill("#fuel-city", "42.3314, -83.0458")
        p.press("#fuel-city", "Enter")
        stations_list = self.find("#fuelStation option")
        expect(stations_list).to_have_count(1)
        expect(self.find("#fuel-border")).to_have_value("auto")
        expect(self.find("#fuel-result")).to_have_text("3.00 USD/US gal")
        p.select_option("#fuel-border", "include")
        expect(stations_list).to_have_count(2)
        expect(stations_list.first).to_contain_text("Windsor")
        expect(stations_list.first).to_contain_text("105.0 ¢/L (CAD)")
        expect(self.find("#fuel-result")).to_contain_text("2.8391 USD/US gal")
        p.select_option("#fuelStation", index=1)
        p.select_option("#fuel-currency", "EUR")
        p.select_option("#fuel-units", "metric")
        expect(self.find("#fuel-result")).to_contain_text("0.7133 EUR/L")
        expect(self.find("#fuel-detail")).to_contain_text("Detroit")
        p.select_option("#fuel-border", "exclude")
        expect(stations_list).to_have_count(1)
        p.click("#fuel-settings")
        p.select_option("#default-currency", "GBP")
        p.select_option("#default-fuel-units", "imperial")
        p.click("#settings-form .primary")
        expect(self.find("#fuel-result")).to_contain_text("GBP/imp gal")
        p.reload()
        p.click("#settings")
        expect(self.find("#default-currency")).to_have_value("GBP")
        expect(self.find("#default-fuel-units")).to_have_value("imperial")
        p.press("#default-currency", "Escape")
        p.fill("#coordinates", "42.3314, -83.0458")
        p.press("#coordinates", "Enter")
        p.click("#fuel-button")
        expect(self.find("#fuel-result")).to_contain_text("GBP/imp gal")
        p.select_option("#fuel-currency", "auto")
        p.select_option("#fuel-units", "auto")
        expect(self.find("#fuel-result")).to_have_text("3.00 USD/US gal")

    def test_station_list_combines_local_prices_and_rechecks_grade(self):
        p = self.page
        p.fill("#coordinates", "40.417, -3.704")
        p.press("#coordinates", "Enter")
        self.nearby.return_value = [
            stations.report(
                name="Remote",
                lat=40.417,
                lng=-3.704,
                address="",
                region="",
                grade="E5",
                price=1.65,
                currency="EUR",
                unit="L",
                observed=None,
            )
        ]
        p.click("#fuel-button")
        expect(self.find("#fuel-result")).to_have_text("1.65 EUR/L")
        p.click("[data-fuel=file]")
        p.set_input_files(
            "#fuel-file",
            {
                "name": "prices.csv",
                "mimeType": "text/csv",
                "buffer": (
                    b"country,station,lat,lon,grade,price,currency,unit\n"
                    b"ES,Closer,40.42,-3.70,E5,1.56,EUR,L\n"
                    b"ES,Further,40.43,-3.70,E5,1.41,EUR,L\n"
                    b"ES,Other,40.42,-3.70,B7,1.30,EUR,L\n"
                    b"ES,Outside,41.43,-3.70,E5,1.01,EUR,L\n"
                ),
            },
        )
        expect(self.find("#fuelCountry")).to_have_value("ES")
        p.click("[data-fuel=stations]")
        expect(self.find("#fuelStation option")).to_have_count(3)
        expect(self.find("#fuel-result")).to_have_text("1.41 EUR/L")
        expect(self.find("#fuel-detail")).to_contain_text("Local CSV")
        p.fill("#fuel-radius", "1")
        p.press("#fuel-radius", "Enter")
        expect(self.find("#fuelStation option")).to_have_count(2)
        expect(self.find("#fuel-result")).to_have_text("1.56 EUR/L")
        p.select_option("#fuelType", "B7")
        expect(self.find("#fuelStation option")).to_have_count(1)
        expect(self.find("#fuel-result")).to_have_text("1.30 EUR/L")
        self.assertFalse(self.queries)

    def test_station_country_grade_and_point(self):
        p = self.page
        p.fill("#coordinates", "41.38, 2.17")
        p.press("#coordinates", "Enter")
        self.nearby.return_value = [
            {
                "name": "Example",
                "price": 1.63,
                "grade": "E5",
                "currency": "EUR",
                "unit": "L",
                "lat": 41.38,
                "lng": 2.17,
                "address": "Central Rd",
            },
            {
                "name": "Second",
                "price": 1.49,
                "grade": "E5",
                "currency": "EUR",
                "unit": "L",
                "lat": 41.418,
                "lng": 2.201,
                "address": "Park Rd",
            },
        ]
        p.click("#fuel-button")
        expect(self.find("#fuelCountry")).to_have_value("ES")
        expect(self.find("#fuel-radius")).to_have_value("96.56")
        expect(self.find("#radius-unit")).to_have_value("km")
        expect(self.find("#fuel-result")).to_have_text("1.49 EUR/L")
        expect(self.find("#station-count")).to_contain_text("cheapest first")
        expect(self.find("#fuel-city")).to_have_value("41.380000, 2.170000")
        self.nearby.assert_called_once_with(
            "ES", "E5", 41.38, 2.17, stations.RADIUS_KM
        )
        p.select_option("#fuelStation", index=1)
        expect(self.find("#fuel-detail")).to_contain_text("Central Rd")
        p.select_option("#fuel-units", "us")
        expect(self.find("#fuel-detail")).to_contain_text("Central Rd")
        p.select_option("#fuelStation", index=0)
        expect(self.find("#fuel-detail")).to_contain_text("Park Rd")
        p.select_option("#fuel-units", "us")
        expect(self.find("#fuel-detail")).to_contain_text("Park Rd")
        p.click("#select-fuel")
        expect(self.find("#coordinates")).to_have_value("41.418000, 2.201000")
        p.click("#fuel-button")
        expect(self.find("#fuelStation")).to_be_visible()
        self.nearby.assert_called_with(
            "ES", "E5", 41.418, 2.201, stations.RADIUS_KM
        )
        self.nearby.return_value = []
        p.click("#fuel-point")
        expect(self.find("#fuel-result")).to_contain_text("No reports")
        self.nearby.assert_called_with(
            "ES", "E5", 41.418, 2.201, stations.RADIUS_KM
        )
        p.select_option("#fuelType", "B7")
        expect(self.find("#fuel-result")).to_contain_text("No reports")
        self.nearby.assert_called_with(
            "ES", "B7", 41.418, 2.201, stations.RADIUS_KM
        )
        expect(self.find("#select-fuel")).to_be_disabled()
        self.world.assert_not_called()

        def barcelona(route):
            self.queries.append(route.request.url)
            route.fulfill(
                json=[
                    {
                        "lat": "41.38",
                        "lon": "2.17",
                        "address": {"country_code": "es"},
                    }
                ],
                headers={"Access-Control-Allow-Origin": self.origin},
            )

        p.route("https://nominatim.openstreetmap.org/**", barcelona)
        p.fill("#fuel-city", "Barcelona")
        p.press("#fuel-city", "Enter")
        expect(self.find("#fuel-result")).to_contain_text("No reports")
        self.assertNotIn("countrycodes", self.queries[-1])

    def test_us_zip_and_selected_point(self):
        p = self.page
        area = {
            "lat": "38.053",
            "lon": "-84.459",
            "address": {
                "city": "Lexington",
                "country_code": "us",
                "postcode": "40505",
                "ISO3166-2-lvl4": "US-KY",
            },
        }

        def geocode(route):
            url = route.request.url
            self.queries.append(url)
            route.fulfill(
                json=area if "/reverse?" in url else [area],
                headers={"Access-Control-Allow-Origin": self.origin},
            )

        p.route("https://nominatim.openstreetmap.org/**", geocode)
        row = {
            "price": 3.18,
            "grade": "Regular",
            "currency": "USD",
            "unit": "US gal",
            "lat": 38.057123,
            "lng": -84.458321,
            "region": "KY",
            "distance": 0.6,
            "address": "Example Rd, Lexington",
            "source": "Gasdip",
        }
        rows = [row | {"name": "A"}, row | {"name": "B", "lat": 38.06}]
        search = self.enterContext(
            patch.object(
                main.station_search,
                "search",
                return_value={
                    "rows": rows,
                    "cityPrices": True,
                    "failed": [],
                    "sources": ["Gasdip"],
                },
            )
        )
        p.click("#fuel-button")
        p.fill("#fuel-city", "40505")
        search.assert_not_called()
        p.press("#fuel-city", "Enter")
        options = self.find("#fuelStation option")
        expect(options).to_have_count(2)
        self.assertIn("postalcode=40505", self.queries[0])
        search.assert_called_once_with(
            "US",
            "Regular",
            38.053,
            -84.459,
            "Lexington",
            "KY",
            stations.RADIUS_KM,
            "auto",
        )
        expect(self.find("#fuel-area")).to_contain_text("Lexington, KY 40505")
        expect(self.find("#fuel-detail")).to_contain_text("0.4 mi")
        p.fill("#station-filter", "40505")
        expect(options).to_have_count(2)
        p.click("#select-fuel")
        p.click("#fuel-button")
        expect(self.find("#fuel-city")).to_have_value("38.057123, -84.458321")
        expect(options).to_have_count(2)
        self.assertIn("lat=38.057", self.queries[-1])
        self.assertNotIn("38.057123", self.queries[-1])
        search.assert_called_with(
            "US",
            "Regular",
            38.057123,
            -84.458321,
            "Lexington",
            "KY",
            stations.RADIUS_KM,
            "auto",
        )
        p.fill("#fuel-city", "Look elsewhere")
        expect(self.find("#select-fuel")).to_be_disabled()
        p.select_option("#fuel-units", "metric")
        expect(options).to_have_count(0)
        self.assertEqual(2, len(self.queries))

        p.click("#fuel-point")
        expect(options).to_have_count(2)
        p.fill("#station-filter", "40502")
        expect(self.find("#fuel-result")).to_contain_text("Press Enter")
        self.assertEqual(2, len(self.queries))
        p.press("#station-filter", "Enter")
        expect(self.find("#fuel-city")).to_have_value("40502")
        expect(options).to_have_count(2)

        # A map search already returned the address. Reuse it locally.
        p.keyboard.press("Escape")
        p.reload()
        p.fill("#coordinates", "40505")
        p.press("#coordinates", "Enter")
        expect(self.find("#coordinates")).to_have_value(
            "38.053000, -84.459000"
        )
        p.click("#fuel-button")
        expect(options).to_have_count(2)
        self.assertEqual(4, len(self.queries))
        self.assertIn("postalcode=40505", self.queries[-1])

    def test_radius_and_local_station_file(self):
        p = self.page
        self.clubs.return_value = {
            "US": [
                {
                    "name": "A",
                    "price": 3.1,
                    "grade": "Regular",
                    "currency": "USD",
                    "unit": "US gal",
                    "lat": 40,
                    "lng": -74,
                    "region": "NJ",
                    "address": "",
                },
                {
                    "name": "B",
                    "price": 3.19,
                    "grade": "Regular",
                    "currency": "USD",
                    "unit": "US gal",
                    "lat": 43,
                    "lng": -76,
                    "region": "NY",
                    "address": "",
                },
            ]
        }
        p.click("#fuel-button")
        p.fill("#fuel-city", "42.2, -76")
        p.press("#fuel-city", "Enter")
        expect(self.find("#fuelStation option")).to_have_count(1)
        expect(self.find("#fuel-dialog")).not_to_contain_text("Membership")
        expect(self.find("#fuelProvider")).to_have_count(0)
        expect(self.find("#fuel-result")).to_have_text("3.19 USD/US gal")
        expect(self.find("#fuel-detail")).to_contain_text("B · NY")
        p.fill("#station-filter", "missing")
        expect(self.find("#select-fuel")).to_be_disabled()
        p.fill("#station-filter", "B")
        expect(self.find("#fuel-result")).to_have_text("3.19 USD/US gal")
        self.assertEqual(1, len(self.queries))
        self.assertIn("/reverse?", self.queries.pop())
        p.click("[data-fuel=file]")
        p.set_input_files(
            "#fuel-file",
            {
                "name": "prices.csv",
                "mimeType": "text/csv",
                "buffer": (
                    b"country,station,lat,lon,grade,price,currency,unit\n"
                    b'NZ,"Test <b>Station</b>",-36.85,174.76,91,2.69,NZD,L\n'
                ),
            },
        )
        expect(self.find("#fuelCountry")).to_have_value("NZ")
        expect(self.find("#fuel-result")).to_have_text("2.69 NZD/L")
        self.assertEqual(0, self.find("#fuel-detail b").count())
        p.click("#select-fuel")
        expect(self.find("#coordinates")).to_have_value(
            "-36.850000, 174.760000"
        )
        self.assertFalse(self.queries)
