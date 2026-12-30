"""Offline checks for the local UI and device routes. No phone required."""

import logging
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from flask import render_template

from src import devices, fuel, main
from tools.package import VERSION


def resource(**attributes):
    obj = MagicMock(**attributes)
    obj.__aenter__.return_value = obj
    return obj


async def answers(*items):
    for item in items:
        yield item


class SmokeTests(unittest.TestCase):
    def setUp(self):
        self.client = main.app.test_client()
        self.network = self.enterContext(
            patch(
                "requests.sessions.Session.request",
                side_effect=AssertionError("Unexpected network request"),
            )
        )
        self.session = devices.DeviceSession()
        self.enterContext(patch.object(main, "devices", self.session))
        self.enterContext(patch.object(main, "location", None))
        self.addCleanup(self.session.shutdown)

    def tearDown(self):
        self.network.assert_not_called()

    def test_home_without_upstream(self):
        with patch.object(
            main.locale, "getlocale", return_value=("en_US", "UTF-8")
        ):
            response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn('id="connect"', response.text)
        self.assertIn('id="map"', response.text)
        self.assertIn(f"LocaPort {VERSION}", response.text)
        self.assertIn(f"About · v{VERSION}", response.text)
        self.assertEqual(
            main.stations.USER_AGENT.split()[0], f"LocaPort/{VERSION}"
        )

    def test_fuel_prices_load_on_demand(self):
        sample = {
            "regions": [
                {"region": "All", "prices": [{"type": "E10", "price": 150}]}
            ]
        }
        with (
            patch.object(
                fuel,
                "stations",
                fuel.Feed(fuel.AUSTRALIA, fuel.australian, 600),
            ),
            patch.object(fuel, "fetch") as get,
        ):
            get.return_value = sample
            self.assertEqual(self.client.get("/api/fuel_types").json, ["E10"])
            self.assertEqual(
                self.client.get("/api/data/E10").json["price"], 150
            )
            self.assertIn("All", self.client.get("/api/fuel/stations").json)
            get.assert_called_once_with(fuel.AUSTRALIA, timeout=8, text=False)

    def test_templates_ignore_remote_messages(self):
        with main.app.test_request_context("/"):
            for template in ("map.html", "map2.html"):
                with self.subTest(template=template):
                    html = render_template(
                        template,
                        app_version_num=main.APP_VERSION_NUMBER,
                        github_broadcast="<script>REMOTE_TEST</script>",
                        version_message="REMOTE_TEST",
                        error_message="Local error",
                    )
                    self.assertNotIn("REMOTE_TEST", html)
                    self.assertIn("<title>LocaPort</title>", html)
                    self.assertIn("<h1>LocaPort</h1>", html)
                    self.assertIn("About LocaPort", html)
                    self.assertIn("Exit LocaPort?", html)
                    self.assertIn("/static/locaport.js", html)
                    self.assertIn("/credits", html)
                    self.assertIn(f"LocaPort {main.APP_VERSION_NUMBER}", html)
                    self.assertIn("GeoPort by davesc63 and contributors", html)
                    self.assertIn("geoport-desktop/tree/v5.4.0/src", html)
                    self.assertIn("geoport-desktop/blob/v5.4.0/LICENSE", html)
                    self.assertIn('href="/license"', html)
                    self.assertIn("Provided without warranty", html)
                    self.assertIn("Local error", html)

    def test_notices(self):
        for path, text in [
            ("/credits", "davesc63"),
            ("/license", "GNU GENERAL PUBLIC LICENSE"),
            ("/faq", "LocaPort"),
            ("/static/locaport.js", "updateControls"),
        ]:
            with self.client.get(path) as response:
                self.assertEqual(200, response.status_code)
                self.assertIn(text, response.text)

    def test_help_renders_links_without_embedded_html_or_images(self):
        guide = self.client.get("/faq")
        self.assertEqual("text/html", guide.mimetype)
        self.assertIn('id="enable-developer-mode-on-iphone"', guide.text)
        self.assertIn('href="https://developer.apple.com/', guide.text)
        markdown = "<script>alert(1)</script>\n\n![image](https://test/img)"
        with patch.object(type(main.ROOT), "read_text", return_value=markdown):
            html = self.client.get("/faq").text
        self.assertNotIn("<script>alert(1)", html)
        self.assertNotIn("<img", html)

    def test_invalid_coordinates(self):
        for lat, lng in [(91, 0), (0, -181), (True, 0), ("nan", 0), (0, None)]:
            with self.subTest(lat=lat, lng=lng):
                self.assertEqual(
                    400,
                    self.client.post(
                        "/set_location", json={"lat": lat, "lng": lng}
                    ).status_code,
                )

    def test_no_session_cannot_succeed(self):
        result = self.client.post("/set_location", json={"lat": 0, "lng": 0})
        self.assertEqual(503, result.status_code)
        self.assertIn("Connect", result.json["error"])


class SimulatedPhone:
    """Exercise the real session and command queue with offline drivers."""

    def prepare_phone(self):
        self.client = main.app.test_client()
        self.session = devices.DeviceSession()
        self.enterContext(patch.object(main, "devices", self.session))
        self.enterContext(patch.object(main, "location", None))
        self.phone = resource(
            udid="test",
            product_version="27.3.1",
            short_info={
                "DeviceName": "Test phone",
                "ProductVersion": "27.3.1",
            },
        )
        self.phone.get_developer_mode_status = AsyncMock(return_value=True)
        self.phone.paired = True
        self.phone.get_enable_wifi_connections = AsyncMock(return_value=True)
        self.phone.set_enable_wifi_connections = AsyncMock()
        self.pair_service = AsyncMock()
        self.pair = self.enterContext(
            patch.object(
                devices.RemotePairingLockdownService,
                "create",
                return_value=self.pair_service,
            )
        )
        self.rsd = resource(
            udid="test",
            product_version="27.3.1",
            get_developer_mode_status=AsyncMock(return_value=True),
        )
        self.simulator = resource(set=AsyncMock(), clear=AsyncMock())
        self.image = AsyncMock()
        self.mux = self.enterContext(
            patch.object(
                devices, "create_using_usbmux", return_value=self.phone
            )
        )
        self.list_devices = self.enterContext(
            patch.object(
                devices,
                "list_devices",
                return_value=[
                    SimpleNamespace(serial="test", connection_type="USB")
                ],
            )
        )
        self.multicast = self.enterContext(
            patch.object(devices, "probe_multicast", return_value=(1, []))
        )
        self.browse = self.enterContext(
            patch.object(
                devices,
                "get_mobdev2_lockdowns",
                side_effect=lambda **kwargs: answers(),
            )
        )
        self.remote_browse = self.enterContext(
            patch.object(
                devices, "get_remote_pairing_tunnel_services", return_value=[]
            )
        )
        self.bonjour = self.enterContext(
            patch.object(
                devices, "create_using_mobdev2", return_value=self.phone
            )
        )
        self.wifi = self.enterContext(
            patch.object(devices, "UserspaceRsdTunnel", return_value=self.rsd)
        )
        self.proxy = self.enterContext(
            patch.object(
                devices.CoreDeviceTunnelProxy,
                "create",
                return_value=AsyncMock(),
            )
        )
        self.tunnel = self.enterContext(
            patch.object(devices, "PreferredRsdTunnel", return_value=self.rsd)
        )
        self.enterContext(
            patch.object(devices, "CryptexdService", return_value=self.image)
        )
        self.mount = self.enterContext(patch.object(devices, "auto_mount"))
        self.dvt = self.enterContext(
            patch.object(devices, "DvtProvider", return_value=resource())
        )
        self.enterContext(
            patch.object(
                devices, "LocationSimulation", return_value=self.simulator
            )
        )
        self.addCleanup(self.session.shutdown)


class PhoneTests(SimulatedPhone, unittest.TestCase):
    def setUp(self):
        self.prepare_phone()

    def connect(self, transport="USB"):
        return self.client.post(
            "/connect_device", json={"udid": "test", "connType": transport}
        )

    def test_ios_27_usb_session(self):
        phone = self.client.get("/list_devices").json["test"]["USB"][0]
        self.assertEqual(phone["Identifier"], "test")
        self.assertEqual(
            self.connect().json,
            {"connected": True, "ios_version": "27.3.1", "transport": "USB"},
        )
        self.image.auto_install_ddi.assert_awaited_once()
        self.dvt.assert_called_once_with(self.rsd)
        self.client.post("/update_location", json={"lat": 40.5, "lng": -73.5})
        self.assertEqual(
            self.client.post("/set_location").text, "Location set successfully"
        )
        self.simulator.set.assert_awaited_once_with(40.5, -73.5)
        self.client.post("/set_location", json={"lat": 0, "lng": 11})
        self.simulator.set.assert_awaited_with(0, 11)
        self.tunnel.assert_called_once_with(serial="test")
        self.assertEqual(
            self.client.post("/stop_location").text,
            "Location cleared successfully",
        )
        self.simulator.clear.assert_awaited_once()
        self.client.post("/stop_tunnel")
        self.rsd.__aexit__.assert_awaited_once()
        self.assertEqual(503, self.client.post("/stop_location").status_code)

    def test_failed_tunnel_does_not_report_connected(self):
        self.rsd.__aenter__.side_effect = TimeoutError()
        result = self.connect()
        self.assertEqual(503, result.status_code)
        self.assertIn("timed out", result.json["error"])
        self.assertNotIn("connected", result.json)
        self.phone.__aexit__.assert_awaited_once()
        self.rsd.__aenter__.side_effect = None
        self.assertTrue(self.connect().json["connected"])

    def test_service_unavailable(self):
        self.simulator.__aenter__.side_effect = RuntimeError(
            "Failed to open DVT for private-device at /private/pairing"
        )
        with self.assertLogs("LocaPort", level="WARNING") as messages:
            response = self.connect()
        self.assertEqual(503, response.status_code)
        self.assertIn("Device unavailable", response.json["error"])
        self.assertIn("RuntimeError", str(messages.output))
        for detail in ("private-device", "/private/pairing"):
            self.assertNotIn(detail, str(messages.output) + response.text)
        self.rsd.__aexit__.assert_awaited_once()

    def test_session_survives_lowercased_response_headers(self):
        token = self.connect("Network").headers[main.SESSION_HEADER]
        self.assertRegex(token, r"^[0-9a-f]{48}$")
        result = self.client.post(
            "/set_location",
            headers={main.SESSION_HEADER: token.lower()},
            json={"lat": 40, "lng": -74},
        )
        self.assertEqual(result.status_code, 200)
        self.simulator.set.assert_awaited_once_with(40, -74)

    def test_old_tab_cannot_control_replacement_session(self):
        first = self.connect().headers[main.SESSION_HEADER]
        second = self.connect().headers[main.SESSION_HEADER]
        self.assertNotEqual(first, second)
        point = {"lat": 0, "lng": -10}
        for path in (
            "/set_location",
            "/stop_location",
            "/stop_tunnel",
            "/exit",
        ):
            result = self.client.post(
                path, headers={main.SESSION_HEADER: first}, json=point
            )
            self.assertEqual(409, result.status_code)
            self.assertTrue(result.json["session_changed"])
        self.simulator.set.assert_not_awaited()
        self.simulator.clear.assert_not_awaited()
        result = self.client.post(
            "/set_location", headers={main.SESSION_HEADER: second}, json=point
        )
        self.assertEqual(200, result.status_code)
        self.simulator.set.assert_awaited_once_with(0, -10)

    def test_discovery_never_requests_pairing(self):
        self.phone.udid = None
        found = self.client.get("/list_devices").json
        self.assertEqual(found["test"]["USB"][0]["Identifier"], "test")
        self.assertIs(self.mux.call_args.kwargs["autopair"], False)
        self.phone.udid = "test"
        self.connect()
        self.assertIs(self.mux.call_args.kwargs["autopair"], True)

    def test_mismatched_tunnel_never_mounts_an_image(self):
        self.rsd.udid = "other"
        for transport in ("USB", "Remote", "Bonjour", "Network"):
            result = self.connect(transport)
            self.assertEqual(503, result.status_code)
            self.assertIn("Device changed", result.json["error"])
        self.image.auto_install_ddi.assert_not_awaited()
        self.dvt.assert_not_called()

    def test_stop_forgets_legacy_point(self):
        self.connect()
        self.client.post("/update_location", json={"lat": 0, "lng": 0})
        self.client.post("/stop_location")
        self.assertEqual(400, self.client.post("/set_location").status_code)
        self.simulator.set.assert_not_awaited()

    def test_ios_27_wifi_uses_selected_connection(self):
        self.assertTrue(self.connect("Network").json["connected"])
        self.mux.assert_awaited_once_with(
            serial="test",
            connection_type="Network",
            autopair=False,
            pair_timeout=20,
        )
        provider = self.session.call(
            self.wifi.call_args.kwargs["provider_factory"]
        )
        self.proxy.assert_awaited_once_with(self.phone)
        self.assertIs(provider.service, self.proxy.return_value)
        self.tunnel.assert_not_called()
        self.image.auto_install_ddi.assert_awaited_once()
        self.assertEqual(
            200,
            self.client.post(
                "/set_location", json={"lat": 1, "lng": 2}
            ).status_code,
        )
        self.simulator.set.assert_awaited_once_with(1, 2)
        self.client.post("/stop_tunnel")
        self.simulator.clear.assert_awaited_once()
        self.rsd.__aexit__.assert_awaited_once()

    def test_wifi_version_paths(self):
        for version in (
            "15.8",
            "16.7",
            "17.0",
            "17.3.1",
            "17.4",
            "18.6",
            "26.2",
        ):
            with self.subTest(version=version):
                self.wifi.reset_mock()
                self.phone.product_version = version
                self.assertTrue(self.connect("Network").json["connected"])
                if version.startswith(("15.", "16.")):
                    self.wifi.assert_not_called()
                    self.mount.assert_awaited_with(self.phone)
                elif version.startswith(("17.0", "17.3")):
                    self.wifi.assert_called_once_with(
                        serial="test", remotepairing=True
                    )
                else:
                    self.assertIn(
                        "provider_factory", self.wifi.call_args.kwargs
                    )
                    self.mount.assert_awaited_with(self.rsd)
                self.tunnel.assert_not_called()

    def test_remote_fallback_and_failure(self):
        self.rsd.__aenter__.side_effect = [
            OSError(),
            self.rsd,
            OSError(),
            OSError(),
        ]
        self.assertTrue(self.connect("Network").json["connected"])
        self.wifi.assert_called_with(serial="test", remotepairing=True)
        self.assertIn("Set up Wi-Fi", self.connect("Network").json["error"])
        self.tunnel.assert_not_called()
        self.assertEqual(
            503,
            self.client.post(
                "/set_location", json={"lat": 1, "lng": 2}
            ).status_code,
        )

    def test_unpaired_network_and_wrong_device_are_rejected(self):
        self.phone.paired = False
        self.phone.close = AsyncMock()
        self.assertEqual(503, self.connect("Network").status_code)
        self.phone.close.assert_awaited_once()
        self.phone.paired = True
        self.rsd.udid = "other"
        self.assertEqual(503, self.connect("Network").status_code)
        self.rsd.__aexit__.assert_awaited_once()
        self.dvt.assert_not_called()

    def test_setup_requires_explicit_usb_device(self):
        for data in (
            {},
            {"connType": "Network", "udid": "test"},
            {"connType": "USB", "udid": ""},
        ):
            self.assertEqual(
                400, self.client.post("/setup_wifi", json=data).status_code
            )
        self.mux.assert_not_called()
        self.phone.get_enable_wifi_connections.side_effect = [False, True]
        self.pair_service.connect.side_effect = (
            devices.RemotePairingCompletedError()
        )
        result = self.client.post(
            "/setup_wifi", json={"udid": "test", "connType": "USB"}
        )
        self.assertEqual({"wifi": True}, result.json)
        self.phone.set_enable_wifi_connections.assert_awaited_once_with(True)
        self.pair_service.connect.assert_awaited_once_with(autopair=True)
        self.pair_service.close.assert_awaited_once()

    def test_setup_partial_and_old_device(self):
        data = {"udid": "test", "connType": "USB"}
        self.pair.side_effect = OSError()
        self.assertIn(
            "warning", self.client.post("/setup_wifi", json=data).json
        )
        self.phone.product_version = "16.7"
        self.assertEqual(
            {"wifi": True}, self.client.post("/setup_wifi", json=data).json
        )
        self.pair.assert_awaited_once()
        self.phone.set_enable_wifi_connections.assert_not_awaited()

    def test_discover_deduplicates_wifi_and_keeps_usb(self):
        self.list_devices.return_value.append(
            SimpleNamespace(serial="test", connection_type="Network")
        )
        self.browse.side_effect = lambda **kw: answers(
            ("192.0.2.1", self.phone)
        )
        self.remote_browse.return_value = [
            AsyncMock(remote_identifier="test", handshake_info={})
        ]
        devices_found = self.client.get("/list_devices").json["test"]
        self.assertEqual(set(devices_found), {"USB", "Wi-Fi"})
        self.assertEqual(
            devices_found["Wi-Fi"][0]["ConnectionType"], "Network"
        )
        self.phone.set_enable_wifi_connections.assert_not_awaited()
        self.pair.assert_not_called()

    def test_bonjour_when_mux_is_unavailable(self):
        self.list_devices.side_effect = OSError()
        self.browse.side_effect = lambda **kw: answers(
            ("192.0.2.1", self.phone)
        )
        found = self.client.get("/list_devices").json["test"]["Wi-Fi"][0]
        self.assertEqual(found["ConnectionType"], "Bonjour")
        self.assertTrue(self.connect("Bonjour").json["connected"])
        self.bonjour.assert_awaited_once_with(
            hostname="192.0.2.1", udid="test"
        )
        self.mux.assert_not_called()

    def test_manual_address(self):
        self.session.host = "192.0.2.1"
        self.phone.product_version = "17.2"
        self.assertTrue(self.connect("Manual").json["connected"])
        self.bonjour.assert_awaited_once_with(
            hostname=self.session.host, udid="test"
        )
        self.wifi.assert_called_once_with(
            serial="test",
            remotepairing=True,
            remotepairing_address=(
                self.session.host,
                devices.REMOTEPAIRING_DEFAULT_PORT,
            ),
        )

    def test_remote_discovery_without_wifi_sync(self):
        self.list_devices.return_value = []
        service = AsyncMock(
            remote_identifier="test",
            handshake_info={"peerDeviceInfo": {"name": "Phone"}},
        )
        self.remote_browse.return_value = [service]
        found = self.client.get("/list_devices").json["test"]["Wi-Fi"][0]
        self.assertEqual(found["ConnectionType"], "Remote")
        service.close.assert_awaited_once()
        self.assertTrue(self.connect("Remote").json["connected"])
        self.wifi.assert_called_once_with(serial="test", remotepairing=True)
        self.mux.assert_not_called()

    def test_bonjour_log_keeps_the_error_without_guessing_permissions(self):
        record = logging.LogRecord(
            "pymobiledevice3.bonjour",
            logging.WARNING,
            __file__,
            1,
            "bonjour discovery is blocked: %s. %s",
            (OSError("No route to host"), "Allow Local Network access."),
            None,
        )
        self.assertTrue(main.bonjour_diagnostic(record))
        self.assertIn("No route to host", record.getMessage())
        self.assertNotIn("Local Network", record.getMessage())

    def test_unreachable_wifi_is_not_a_permission_denial(self):
        self.list_devices.return_value = []
        for errors in ([OSError()], [OSError(), PermissionError()]):
            self.multicast.return_value = (len(errors), errors)
            response = self.client.get("/list_devices")
            self.assertEqual(200, response.status_code)
            self.assertEqual({}, response.json)

    def test_unlock_before_permission_and_recover(self):
        self.multicast.return_value = (1, [PermissionError()])
        for transport in ("USB", "Network"):
            self.list_devices.return_value[0].connection_type = transport
            self.mux.side_effect = main.PasswordRequiredError()
            self.assertEqual({}, self.client.get("/list_devices").json)
            self.assertIn("Unlock", self.connect(transport).json["error"])
            self.mux.side_effect = None
            self.assertIn("test", self.client.get("/list_devices").json)
        self.multicast.assert_not_awaited()

    def test_explicit_wifi_access_denial_explains_permission(self):
        self.list_devices.return_value = []
        self.multicast.return_value = (1, [PermissionError()])
        with patch.object(devices.sys, "platform", "darwin"):
            self.assertIn(
                "Local Network", self.client.get("/list_devices").json["error"]
            )

    def test_developer_mode_required(self):
        self.phone.get_developer_mode_status.return_value = False
        for transport in ("USB", "Network"):
            with self.subTest(transport=transport):
                result = self.connect(transport)
                self.assertEqual(result.status_code, 409)
                self.assertTrue(result.json["developer_mode_required"])
        self.tunnel.assert_not_called()

    def test_set_failure_is_returned_and_closes_session(self):
        self.image.auto_install_ddi.side_effect = devices.AlreadyMountedError()
        self.assertTrue(self.connect().json["connected"])
        self.simulator.set.side_effect = RuntimeError("Phone disconnected")
        result = self.client.post("/set_location", json={"lat": 1, "lng": 2})
        self.assertEqual(503, result.status_code)
        self.assertIn("Device unavailable", result.json["error"])
        self.rsd.__aexit__.assert_awaited_once()

    def test_earlier_ios_wifi_and_disconnect(self):
        self.phone.product_version = "17.4"
        self.assertTrue(self.connect("Network").json["connected"])
        self.mount.assert_awaited_once_with(self.rsd)
        self.image.auto_install_ddi.assert_not_awaited()
        self.client.post("/set_location", json={"lat": -90, "lng": 180})
        self.client.post("/stop_tunnel")
        self.simulator.clear.assert_awaited_once()

    def test_pre_tunnel_ios(self):
        self.phone.product_version = "16.7"
        self.assertTrue(self.connect().json["connected"])
        self.dvt.assert_called_once_with(self.phone)
        self.tunnel.assert_not_called()
