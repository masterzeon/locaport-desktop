"""Desktop lifecycle tests that do not need a display or real phone."""

import unittest
from unittest.mock import AsyncMock, Mock, patch

from werkzeug.serving import make_server

from src import desktop, main
from src.devices import DeviceSession


class DesktopTests(unittest.TestCase):
    def setUp(self):
        self.server = self.enterContext(
            make_server("127.0.0.1", 0, main.app, threaded=True)
        )
        self.enterContext(patch.object(main, "server", self.server))
        self.session = self.enterContext(patch.object(main, "devices"))
        self.create = self.enterContext(patch.object(desktop, "create_window"))
        self.browser = self.enterContext(patch.object(desktop, "open_page"))
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def test_desktop_quit_stops_server_and_closes_session(self):
        session = DeviceSession()
        self.addCleanup(session.shutdown)
        simulator = AsyncMock()
        session._simulator = simulator
        session.call(session.simulate, 10, 20)
        window = self.create.return_value

        def run(running, launch_browser):
            self.assertTrue(running())
            self.assertFalse(launch_browser)
            url, stop = self.create.call_args.args
            self.assertEqual(url, self.url)
            stop()

        window.run.side_effect = run
        desktop.run_server(self.server, session.shutdown, launch_browser=False)
        self.browser.assert_not_called()
        simulator.clear.assert_awaited_once_with()
        self.assertIsNone(session._loop)
        window.close.assert_called_once_with()
        self.assertEqual(self.server.fileno(), -1)

    def test_web_exit_closes_desktop(self):
        def run(running, launch_browser):
            self.assertTrue(launch_browser)
            self.assertTrue(running())
            with main.app.test_client() as client:
                self.assertEqual(client.post("/exit").status_code, 200)

        self.create.return_value.run.side_effect = run
        desktop.run_server(self.server, self.session.shutdown)
        self.session.call.assert_called_once()
        self.session.shutdown.assert_called_once_with()
        self.create.return_value.close.assert_called_once_with()
        self.assertEqual(self.server.fileno(), -1)

    def test_no_desktop_preserves_server_mode(self):
        server = Mock(server_port=54322)
        desktop.run_server(server, self.session.shutdown, desktop=False)
        self.create.assert_not_called()
        self.browser.assert_called_once_with("http://127.0.0.1:54322")
        server.serve_forever.assert_called_once()
        self.session.shutdown.assert_called_once_with()

    def test_no_display_and_no_browser(self):
        self.create.return_value = None
        server = Mock(server_port=54323)
        desktop.run_server(server, self.session.shutdown, launch_browser=False)
        self.browser.assert_not_called()
        server.serve_forever.assert_called_once()
        self.session.shutdown.assert_called_once_with()
