"""In-process desktop transport checks. No display or physical phone."""

import json
import os
import socket
import sys
import unittest
from unittest.mock import AsyncMock, Mock, patch

from PySide6.QtCore import QUrl

from src import app_info, desktop, main, transport
from src.devices import DeviceSession


class DesktopTests(unittest.TestCase):
    def test_custom_geocoder_is_a_single_https_host(self):
        for invalid in (
            "invalid/path",
            "example.org; script-src *",
            "user@example.org",
            "http://example.org",
            "example.org:443",
            "127.0.0.1",
        ):
            with patch.dict(os.environ, LOCAPORT_NOMINATIM_HOST=invalid):
                self.assertEqual(app_info.geocoder_host(), "")
        host = "search.example.org"
        with patch.dict(os.environ, LOCAPORT_NOMINATIM_HOST=host.upper()):
            self.assertEqual(app_info.geocoder_host(), host)
        with (
            patch.object(main, "GEOCODER_HOST", host),
            patch.object(desktop, "GEOCODER_HOST", host),
        ):
            page = main.app.test_client().get("/")
            policy = page.headers["Content-Security-Policy"]
            self.assertIn('data-geocoder="search.example.org"', page.text)
            self.assertIn("https://" + host, policy)
            self.assertNotIn("nominatim.openstreetmap.org", policy)
            desktop_policy = desktop.NetworkPolicy(None, smoke=False)
            for url, blocked in [
                ("https://search.example.org/search", False),
                ("https://search.example.org/reverse", False),
                ("https://search.example.org/admin", True),
                ("https://nominatim.openstreetmap.org/search", True),
            ]:
                info = Mock()
                info.requestUrl.return_value = QUrl(url)
                info.requestMethod.return_value = b"GET"
                desktop_policy.interceptRequest(info)
                self.assertEqual(info.block.called, blocked)

    def test_skip_browser_profile_search_and_keep_other_qt_flags(self):
        key = "QTWEBENGINE_CHROMIUM_FLAGS"
        with patch.dict(os.environ, {key: "--disable-gpu"}):
            desktop.configure_webengine()
            desktop.configure_webengine()
            self.assertEqual(
                os.environ[key].split(),
                [
                    "--disable-gpu",
                    "--widevine-path=" + os.path.join(os.devnull, "disabled"),
                ],
            )

    def test_queued_requests_are_aborted_during_teardown(self):
        handler = desktop.Bundle(main.app, None)
        handler.shutdown()
        job = Mock()
        handler.requestStarted(job)
        job.fail.assert_called_once_with(
            desktop.QWebEngineUrlRequestJob.Error.RequestAborted
        )

    def test_legacy_region_filter_survives_dispatch(self):
        regions = {"NSW": {"prices": {"E10": {"price": 150}}}}
        with patch.object(main.fuel.stations, "get", return_value=regions):
            _, _, data = transport.dispatch(
                main.app,
                "/api/data/E10",
                "GET",
                {},
                b"",
                query_string="region=NSW",
            )
        self.assertEqual(json.loads(data), {"price": 150})

    def test_only_stadia_tiles_receive_optional_authorization(self):
        with patch.dict(os.environ, LOCAPORT_STADIA_KEY="sample"):
            policy = desktop.NetworkPolicy(None, smoke=False)
        info = Mock()
        info.requestMethod.return_value = b"GET"
        for url in (
            "https://tile.openstreetmap.org/1/2/3.png",
            "https://tiles.stadiamaps.com.example.org/tiles/a.png",
            "https://tiles.stadiamaps.com/other",
            "http://tiles.stadiamaps.com/tiles/a.png",
        ):
            info.requestUrl.return_value = QUrl(url)
            policy.interceptRequest(info)
            info.setHttpHeader.assert_not_called()
        info.requestUrl.return_value = QUrl(
            "https://tiles.stadiamaps.com/tiles/a.png"
        )
        policy.interceptRequest(info)
        info.setHttpHeader.assert_called_once_with(
            b"Authorization", b"Stadia-Auth sample"
        )

    def test_renderer_network_scope(self):
        policy = desktop.NetworkPolicy(None, smoke=False)
        for method, url, blocked in [
            (b"GET", "https://nominatim.openstreetmap.org/search", False),
            (b"GET", "https://nominatim.openstreetmap.org/search-log", True),
            (b"GET", "https://tile.openstreetmap.org/1/1/1.png", False),
            (b"GET", "https://routing.openstreetmap.de/routed-foot/a", False),
            (b"POST", "https://nominatim.openstreetmap.org/search", True),
            (b"GET", "https://tile.openstreetmap.org.example.org/", True),
            (b"GET", "https://example.org/", True),
            (b"GET", "https://tiles.stadiamaps.com/other", True),
            (b"GET", "http://tile.openstreetmap.org/1/1/1.png", True),
        ]:
            with self.subTest(url=url, method=method):
                info = Mock()
                info.requestUrl.return_value = QUrl(url)
                info.requestMethod.return_value = method
                policy.interceptRequest(info)
                self.assertEqual(info.block.called, blocked)

    def test_host_position_requires_enabled_native_origin_and_post(self):
        handler = desktop.Bundle(main.app, None, location_enabled=True)
        self.addCleanup(handler.shutdown)
        job = Mock()
        job.requestUrl.return_value = QUrl(
            "locaport://app/api/current-location"
        )
        with patch.object(handler, "locate") as locate:
            for origin, method, enabled in [
                ("https://example.org", b"POST", True),
                ("", b"POST", True),
                (transport.ORIGIN, b"GET", True),
                (transport.ORIGIN, b"POST", False),
            ]:
                job.requestMethod.return_value = method
                job.initiator.return_value = QUrl(origin)
                handler.location_enabled = enabled
                handler.requestStarted(job)
                locate.assert_not_called()
            handler.location_enabled = True
            handler.requestStarted(job)
            locate.assert_called_once_with(job)

    def test_only_https_links_can_open_externally(self):
        with patch.object(desktop.QDesktopServices, "openUrl") as launch:
            for url in ("file:///tmp/test", "javascript:void(0)", "http://a"):
                desktop.open_link(QUrl(url))
            launch.assert_not_called()
            url = QUrl("https://example.org/help")
            desktop.open_link(url)
            launch.assert_called_once_with(url)

    def test_only_embedded_origin_can_call_handlers(self):
        for source in ("", "null", "file://", "https://app", "locaport://web"):
            self.assertFalse(transport.permitted("/exit", "POST", source))
            self.assertFalse(
                transport.permitted("/list_devices", "GET", source)
            )
        self.assertTrue(transport.permitted("/", "GET", ""))
        self.assertTrue(transport.permitted("/faq", "GET", ""))
        self.assertTrue(transport.permitted("/exit", "POST", transport.ORIGIN))
        for path in ("/static/../exit", "//host", "/static/%2e%2e/exit"):
            self.assertFalse(transport.permitted(path, "GET", ""))
        self.assertFalse(transport.permitted("/", "PUT", transport.ORIGIN))

    def test_device_requests_pass_session_and_error_status(self):
        with patch.object(main, "devices") as device:
            device.call.return_value = {"connected": True, "session": "abc"}
            headers = {"Content-Type": "application/json"}
            mime, reply, body = transport.dispatch(
                main.app,
                "/connect_device",
                "POST",
                headers,
                b'{"udid":"fake","connType":"USB"}',
            )
            self.assertEqual(mime, "application/json")
            self.assertEqual(json.loads(body), {"connected": True})
            self.assertEqual(reply[transport.SESSION_HEADER], "abc")
            headers[transport.SESSION_HEADER] = "abc"
            device.call.side_effect = main.SessionChanged("Changed")
            _, reply, body = transport.dispatch(
                main.app, "/stop_location", "POST", headers, b"{}"
            )
            self.assertEqual(device.call.call_args.kwargs["session"], "abc")
            self.assertEqual(reply[transport.STATUS_HEADER], "409")
            self.assertTrue(json.loads(body)["session_changed"])

    def test_missing_token_cannot_control_a_connected_desktop_session(self):
        device = DeviceSession()
        self.addCleanup(device.shutdown)
        device._session = "current"
        with patch.object(main, "devices", device):
            for path in (
                "/set_location",
                "/stop_location",
                "/stop_tunnel",
                "/exit",
            ):
                _, reply, body = transport.dispatch(
                    main.app,
                    path,
                    "POST",
                    {"Content-Type": "application/json"},
                    b'{"lat": 40, "lng": -72}',
                )
                self.assertEqual(reply[transport.STATUS_HEADER], "409")
                self.assertTrue(json.loads(body)["session_changed"])
                self.assertEqual(device._session, "current")
            device._session = None
            _, reply, _ = transport.dispatch(
                main.app, "/exit", "POST", {}, b""
            )
            self.assertEqual(reply[transport.STATUS_HEADER], "200")

    def test_templates_and_resources_without_socket(self):
        with patch.object(socket.socket, "bind", side_effect=AssertionError):
            for path, content in (
                ("/", b"LocaPort"),
                ("/faq", b"Developer Mode"),
                ("/license", b"GNU GENERAL PUBLIC LICENSE"),
                ("/static/icons.svg", b"<svg"),
            ):
                _, headers, data = transport.dispatch(
                    main.app, path, "GET", {}, b""
                )
                self.assertIn(content, data)
                self.assertIn(
                    "script-src 'self'", headers["Content-Security-Policy"]
                )

    def test_shutdown_clears_simulation_even_on_window_failure(self):
        session = DeviceSession()
        self.addCleanup(session.shutdown)
        simulator = AsyncMock()
        session._simulator = simulator
        session.call(session.simulate, 10, 20)
        with (
            patch.object(main, "devices", session),
            patch.object(sys, "argv", ["LocaPort"]),
            patch.object(socket.socket, "bind", side_effect=AssertionError),
            patch.object(desktop, "run", side_effect=RuntimeError("closed")),
            self.assertRaisesRegex(RuntimeError, "closed"),
        ):
            main.main()
        simulator.clear.assert_awaited_once_with()
        self.assertIsNone(session._loop)
