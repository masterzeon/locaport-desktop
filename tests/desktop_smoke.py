"""Exercise native controls on a desktop or a Linux virtual display."""

import gc
import sys
import unittest
from unittest.mock import Mock, patch
from urllib.request import ProxyHandler, Request, build_opener

from werkzeug.serving import make_server

from src import desktop, main


class NativeDesktopTests(unittest.TestCase):
    def test_open_and_quit(self):
        self.exercise(web_exit=False)

    def test_web_exit(self):
        self.exercise(web_exit=True)

    def exercise(self, *, web_exit):
        # Cleanups run in reverse order. Collect Tk cycles on the main thread
        # after the patches release their references, before the next worker.
        self.addCleanup(gc.collect)
        server = self.enterContext(
            make_server("127.0.0.1", 0, main.app, threaded=True)
        )
        self.enterContext(patch.object(main, "server", server))
        devices = self.enterContext(patch.object(main, "devices"))
        browser = self.enterContext(
            patch.object(desktop.webbrowser, "open", return_value=True)
        )
        url = f"http://127.0.0.1:{server.server_port}"
        http = build_opener(ProxyHandler({}))
        window = desktop.create_window(url, server.shutdown)
        self.assertIsNotNone(
            window, "Desktop tests require a working Tk display"
        )
        self.enterContext(
            patch.object(desktop, "create_window", return_value=window)
        )
        done = Mock()

        def exercise_buttons():
            browser.assert_not_called()
            self.assertEqual(window.root.title(), "LocaPort")
            self.assertEqual(window.mark.width(), 48)
            if sys.platform == "darwin" and desktop.tk.TkVersion >= 9:
                self.assertTrue(window.root.tk.call("tk", "systray", "exists"))
            window.show()
            window.open.invoke()
            browser.assert_called_once_with(url)
            with http.open(url, timeout=5) as response:
                self.assertIn(b"LocaPort", response.read())
            if web_exit:
                request = Request(url + "/exit", data=b"")
                with http.open(request, timeout=5) as response:
                    self.assertEqual(response.status, 200)
            else:
                window.stop.invoke()
                window.stop.invoke()
            done()

        # Tk reports callback exceptions instead of propagating them.
        errors = []

        def failed(kind, exception, traceback):
            errors.append(exception)
            window.root.quit()

        self.enterContext(
            patch.object(window.root, "report_callback_exception", failed)
        )
        window.root.after(100, exercise_buttons)
        window.root.after(15000, self.fail, "Desktop shutdown timed out")
        desktop.run_server(server, devices.shutdown, launch_browser=False)
        if errors:
            raise errors[0]
        done.assert_called_once_with()
        devices.shutdown.assert_called_once_with()
        self.assertEqual(server.fileno(), -1)
