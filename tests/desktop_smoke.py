"""Exercise the actual Qt renderer on a desktop or a Linux virtual display."""

import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QTimer
from PySide6.QtWebEngineCore import QWebEngineProfile

from src import desktop, main

# Drive the existing controls. No test-specific bridge or browser debug port.
EXERCISE = r"""
(async () => {
    if (location.origin !== 'locaport://app' || !map || !isSecureContext) {
        throw Error('origin');
    }
    if (document.querySelector('svg use').getBBox().width <= 0) {
        throw Error('icons');
    }
    if (!element('location-consent').open) throw Error('location choice');
    element('use-location').click();
    for (let i = 0; i < 100 && !marker; ++i) {
        await new Promise(resolve => setTimeout(resolve, 30));
    }
    if (element('coordinates').value !== '41.300000, -72.500000' ||
        map.getZoom() < 13 || connected) throw Error('startup location');
    await new Promise(resolve => {
        element('recenter').click();
        const timer = setInterval(() => {
            if (!element('recenter').disabled) {
                clearInterval(timer);
                resolve();
            }
        }, 30);
    });
    if (element('coordinates').value !== '41.400000, -72.500000') {
        throw Error('retry location');
    }
    await connectDevice();
    if (!connected || deviceSession !== 'session-test') throw Error('session');
    selectPoint(40, -74, true);
    await setLocation();
    if (!simulating) throw Error('simulation');
    await stopLocation();
    const csv = await (await fetch('/static/stations.csv')).text();
    const response = await fetch('/api/fuel/import', {
        method:'POST', headers:{'Content-Type':'text/csv'},
        body:csv.trim()+'\nNZ,Pump,-36,174,Diesel,2.5,NZD,L,A,B,2026-06-04\n'
    });
    if ((await response.json()).NZ.rows[0].name !== 'Pump') {
        throw Error('CSV import');
    }
    document.querySelector('a[title="Help"]').click();
    saved.push({lat:40,lng:-74,name:'Test',description:''});
    exportFile();
    window.testState = 'export';
})().catch(e => {window.testState = e.message});
"""


class NativeDesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = desktop.application()

    def test_preferences_survive_immediate_close_and_reopen(self):
        # A separate process per launch lets Chromium flush and release
        # all profile files before reuse and temporary directory cleanup.
        source = Path(__file__).resolve()
        with tempfile.TemporaryDirectory() as folder:
            for mode in ("write", "read"):
                subprocess.run(
                    [sys.executable, source, folder, mode],
                    env={**os.environ, "PYTHONPATH": str(source.parents[1])},
                    timeout=40,
                    check=True,
                )

    def device(self, operation, *args, **kwargs):
        if operation == main.devices.discover:
            info = {
                "Identifier": "fake",
                "DeviceName": "Test phone",
                "ConnectionType": "USB",
            }
            return {"test": {"USB": [info]}}
        if operation == main.devices.connect:
            return {
                "connected": True,
                "transport": "USB",
                "session": "session-test",
            }
        if operation == main.devices.simulate:
            self.calls.append((args, kwargs.get("session")))
        if operation == main.devices.disconnect:
            self.disconnected = True
        return {}

    def exercise(self, *, via_exit):
        self.calls = []
        self.disconnected = False
        self.enterContext(patch.object(main.devices, "call", self.device))
        # Any Python web server, including one with a dynamic port, fails.
        self.enterContext(
            patch.object(socket.socket, "bind", side_effect=AssertionError)
        )
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        target = folder / "saved.geojson"
        template = folder / "stations.csv"
        self.enterContext(
            patch.object(
                desktop.QFileDialog,
                "getSaveFileName",
                side_effect=lambda parent, title, name: (
                    str(template if name == "stations.csv" else target),
                    "",
                ),
            )
        )
        profile = QWebEngineProfile(self.app)
        fixes = iter([41.3, 41.4])

        def locate(request):
            request.finish(lat=next(fixes), lng=-72.5, accuracy=30)

        self.enterContext(
            patch.object(desktop.PositionRequest, "start", locate)
        )
        window = desktop.Window(main.app, profile, location_enabled=True)
        window.network.offline = True
        self.addCleanup(window.dispose)
        window.show()
        page = window.view.page()
        state = "waiting"
        started = False

        def step(result):
            nonlocal state, started
            if result == "export" and state != "export":
                page.runJavaScript(
                    "document.querySelector('a[download]').click()"
                )
            state = result
            if result == "ready" and not started:
                started = True
                page.runJavaScript(EXERCISE)
            if result != "export" or not target.is_file():
                return
            if not template.is_file() or "station" not in template.read_text():
                return
            readers = window.findChildren(desktop.QWebEngineView)
            if not any(r.title() == "LocaPort Help" for r in readers):
                return
            if "Test" not in target.read_text():
                return
            timer.stop()
            if via_exit:
                page.runJavaScript(
                    "element('exit').click();element('confirm-exit').click()"
                )
            else:
                window.close()

        def poll():
            page.runJavaScript(
                "window.testState || (document.querySelector('#connect')"
                "?.disabled"
                " === false ? 'ready' : 'loading')",
                step,
            )

        timer = QTimer(window)
        timer.timeout.connect(poll)
        timer.start(100)
        limit = QTimer(window)
        limit.setSingleShot(True)
        limit.timeout.connect(lambda: self.app.exit(1))
        limit.start(30000)
        status = self.app.exec()
        timer.stop()
        limit.stop()
        self.assertEqual(status, 0, state)
        self.assertEqual(state, "export")
        self.assertEqual(self.calls, [((40, -74), "session-test")])
        self.assertEqual(window.exited, via_exit)
        self.assertEqual(self.disconnected, via_exit)

    def test_window_close(self):
        self.exercise(via_exit=False)

    def test_exit_button(self):
        self.exercise(via_exit=True)


def check_preferences(folder, mode):
    app = desktop.application()
    main.devices.discover = main.empty_discovery
    profile = QWebEngineProfile("LocaPortTest", app)
    profile.setPersistentStoragePath(str(folder / "settings"))
    profile.setCachePath(str(folder / "cache"))

    def synthetic_location(request):
        # Each launch must request its own fix, never replay a stored one.
        request.finish(lat=40 if mode == "write" else 42, lng=-74, accuracy=50)

    desktop.PositionRequest.start = synthetic_location
    window = desktop.Window(main.app, profile, location_enabled=True)
    window.network.offline = True

    def loaded(ok):
        if not ok:
            app.exit(1)
            return
        change = """
            element('use-location').click();
            element('theme').value = 'light';
            element('theme').dispatchEvent(new Event('change'));
            element('units').value = 'imperial';
            element('units').dispatchEvent(new Event('change'));
        """
        if mode == "write":
            window.view.page().runJavaScript(change)
        expected = 40 if mode == "write" else 42

        def check():
            window.view.page().runJavaScript(
                """element('theme').value === 'light' &&
                element('units').value === 'imperial' &&
                !element('location-consent').open &&
                marker?.getLatLng().lat === """
                + str(expected),
                lambda ok: app.exit(0) if ok else QTimer.singleShot(80, check),
            )

        check()

    window.view.loadFinished.connect(loaded)
    QTimer.singleShot(30000, lambda: app.exit(1))
    window.show()
    try:
        return app.exec()
    finally:
        window.dispose()
        main.devices.shutdown()


if __name__ == "__main__":
    sys.exit(check_preferences(Path(sys.argv[1]), sys.argv[2]))
