"""Native LocaPort window. Only bundled pages can talk to the app."""

import json
import logging
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PySide6.QtCore import (
    QBuffer,
    QByteArray,
    QIODevice,
    Qt,
    QTimer,
    QUrl,
    Signal,
    Slot,
)
from PySide6.QtGui import QDesktopServices, QIcon, QKeySequence, QShortcut
from PySide6.QtWebEngineCore import (
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineSettings,
    QWebEngineUrlRequestInterceptor,
    QWebEngineUrlRequestJob,
    QWebEngineUrlScheme,
    QWebEngineUrlSchemeHandler,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QMainWindow,
    QMenu,
    QSystemTrayIcon,
)
from shiboken6 import delete, isValid

if __package__:
    from . import transport
    from .app_info import APP_DIR, APP_VERSION_NUMBER, GEOCODER_HOST, ROOT
    from .host_position import PositionRequest
else:
    import transport
    from app_info import APP_DIR, APP_VERSION_NUMBER, GEOCODER_HOST, ROOT
    from host_position import PositionRequest

logger = logging.getLogger("LocaPort")
SCHEME = b"locaport"


def install_launcher(executable, icon):
    """Opt-in Linux Applications entry for an extracted, relocatable ZIP."""
    base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share"
    directory = Path(base) / "applications"
    target = directory / "com.github.masterzeon.locaport.desktop"
    if not str(executable).isprintable() or not str(icon).isprintable():
        raise ValueError("Choose a folder without control characters.")
    # Desktop Entry Exec has its own quoting and field codes. Escape those
    # before escaping backslashes for the outer key/value file.
    quoted = "".join("\\" + c if c in '\\$"`' else c for c in str(executable))
    command = quoted.replace("%", "%%").replace("\\", "\\\\")
    image = str(icon).replace("\\", "\\\\")
    directory.mkdir(parents=True, exist_ok=True)
    target.write_text(
        "[Desktop Entry]\nType=Application\nName=LocaPort\n"
        f'Exec="{command}"\nIcon={image}\n'
        "Terminal=false\nStartupWMClass=LocaPort\nCategories=Utility;\n",
        encoding="utf-8",
    )
    return target


def configure_webengine():
    # Qt searches other browsers' profiles for the Widevine video plugin
    # unless it has an explicit path. LocaPort never plays protected video.
    # A null device cannot have children, so this path cannot load a plugin.
    flag = f"--widevine-path={Path(os.devnull) / 'disabled'}"
    key = "QTWEBENGINE_CHROMIUM_FLAGS"
    flags = os.environ.get(key, "").strip()
    if flag not in flags.split():
        os.environ[key] = f"{flags} {flag}".strip()


def application():
    configure_webengine()
    # Register before creating QApplication. No file access, service
    # workers, CORS bypass or WebChannel bridge is needed.
    scheme = QWebEngineUrlScheme(SCHEME)
    scheme.setSyntax(QWebEngineUrlScheme.Syntax.Host)
    flags = QWebEngineUrlScheme.Flag
    scheme.setFlags(flags.SecureScheme | flags.FetchApiAllowed)
    QWebEngineUrlScheme.registerScheme(scheme)
    app = QApplication(["LocaPort"])
    app.setApplicationName("LocaPort")
    app.setApplicationVersion(APP_VERSION_NUMBER)
    app.setDesktopFileName("com.github.masterzeon.locaport")
    app.setWindowIcon(QIcon(str(ROOT / "images/LocaPort.png")))
    return app


def internal(url):
    return url.scheme() == "locaport" and url.authority() == "app"


class Bundle(QWebEngineUrlSchemeHandler):
    """All network and device work runs off the window's event loop."""

    completed = Signal(object, object)
    exiting = Signal()

    def __init__(self, web_app, parent, *, location_enabled=False):
        super().__init__(parent)
        self.web_app = web_app
        self.location_enabled = location_enabled
        self.position = None
        self.closing = False
        self.pool = ThreadPoolExecutor(max_workers=6)
        self.completed.connect(self.reply, Qt.ConnectionType.QueuedConnection)

    def shutdown(self):
        # Deleting a profile can deliver queued requests even after exec()
        # returns. Stop accepting jobs before draining the worker pool.
        self.closing = True
        if self.position is not None and isValid(self.position):
            self.position.cancel()
        self.pool.shutdown(wait=True, cancel_futures=True)

    def requestStarted(self, job):
        if self.closing:
            job.fail(QWebEngineUrlRequestJob.Error.RequestAborted)
            return
        url = job.requestUrl()
        method = bytes(job.requestMethod()).decode("ascii")
        encoded = QUrl.ComponentFormattingOption.FullyEncoded
        path = url.path(encoded)
        if not internal(url) or not transport.permitted(
            path, method, job.initiator().toString()
        ):
            job.fail(QWebEngineUrlRequestJob.Error.RequestDenied)
            return
        if path == "/api/current-location":
            if not self.location_enabled or method != "POST" or url.hasQuery():
                job.fail(QWebEngineUrlRequestJob.Error.RequestDenied)
                return
            self.locate(job)
            return
        headers = {
            bytes(k).decode("ascii"): bytes(v).decode("latin1")
            for k, v in job.requestHeaders().items()
            if bytes(k).lower() in (b"content-type", b"x-locaport-session")
        }
        body = b""
        if method == "POST":
            source = job.requestBody()
            limit = (
                transport.CSV_LIMIT
                if path == transport.CSV_PATH
                else transport.JSON_LIMIT
            )
            if source is not None:
                if not source.isOpen() and not source.open(
                    QIODevice.OpenModeFlag.ReadOnly
                ):
                    job.fail(QWebEngineUrlRequestJob.Error.RequestFailed)
                    return
                body = bytes(source.read(limit + 1))
                if len(body) > limit:
                    job.fail(QWebEngineUrlRequestJob.Error.RequestDenied)
                    return
        result = self.pool.submit(
            transport.dispatch,
            self.web_app,
            path,
            method,
            headers,
            body,
            query_string=url.query(encoded),
        )
        result.add_done_callback(lambda done: self.completed.emit(job, done))

    def locate(self, job):
        # Location is a desktop capability. Never expose it through Flask
        # or give pages general access to the operating system.
        def send(data):
            if isValid(job) and not self.closing:
                self.send(
                    job,
                    "application/json",
                    {
                        "Cache-Control": "no-store",
                        transport.STATUS_HEADER: "200",
                    },
                    json.dumps(data, allow_nan=False).encode(),
                )

        if (
            self.position is not None
            and isValid(self.position)
            and self.position.reply is not None
        ):
            send({"reason": "busy"})
            return
        self.position = PositionRequest(self, send)
        job.destroyed.connect(self.position.cancel)
        self.position.start()

    @Slot(object, object)
    def reply(self, job, result):
        # Chromium can cancel requests while an operation is in flight.
        if self.closing or not isValid(job):
            return
        if result.cancelled() or result.exception():
            logger.warning("Could not complete an embedded request")
            job.fail(QWebEngineUrlRequestJob.Error.RequestFailed)
            return
        self.send(job, *result.result())

    def send(self, job, mime, headers, data):
        # Qt uses a multimap. Each key needs a list of complete values.
        job.setAdditionalResponseHeaders(
            {
                QByteArray(k.encode()): [QByteArray(v.encode())]
                for k, v in headers.items()
            }
        )
        buffer = QBuffer(job)
        buffer.setData(data)
        buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        exiting = (
            job.requestUrl().path() == "/exit"
            and headers[transport.STATUS_HEADER] == "200"
        )
        job.reply(mime.encode(), buffer)
        if exiting:
            self.exiting.emit()


class NetworkPolicy(QWebEngineUrlRequestInterceptor):
    """Allow only map resources and the two explicit online lookup APIs."""

    endpoints = {
        "tile.openstreetmap.org": ("/",),
        "a.tile.openstreetmap.fr": ("/hot/",),
        "b.tile.openstreetmap.fr": ("/hot/",),
        "c.tile.openstreetmap.fr": ("/hot/",),
        "tileserver.memomaps.de": ("/tilegen/",),
        "server.arcgisonline.com": ("/ArcGIS/rest/services/",),
        "tiles.stadiamaps.com": ("/tiles/",),
        "routing.openstreetmap.de": ("/routed-foot/",),
    }

    def __init__(self, parent, smoke):
        super().__init__(parent)
        self.offline = smoke
        key = os.environ.get("LOCAPORT_STADIA_KEY", "").strip()
        self.key = key.encode() if key.isascii() and key.isprintable() else b""

    def interceptRequest(self, info):
        url = info.requestUrl()
        if url.scheme() in ("locaport", "blob", "data"):
            return
        paths = self.endpoints.get(url.authority(), ())
        allowed = url.path().startswith(paths)
        if GEOCODER_HOST and url.authority() == GEOCODER_HOST:
            allowed = url.path() in ("/search", "/reverse")
        if (
            self.offline
            or url.scheme() != "https"
            or not allowed
            or bytes(info.requestMethod()) != b"GET"
        ):
            info.block(True)
        elif url.authority() == "tiles.stadiamaps.com":
            if self.key and url.path().startswith("/tiles/"):
                info.setHttpHeader(
                    b"Authorization", b"Stadia-Auth " + self.key
                )
            else:
                info.block(True)


class Page(QWebEnginePage):
    """Keep help inside the app and external links outside its origin."""

    def acceptNavigationRequest(self, url, kind, is_main):
        if not is_main:
            return False
        if internal(url):
            return transport.public_page(url.path())
        if kind == self.NavigationType.NavigationTypeLinkClicked:
            open_link(url)
        return False


def open_link(url):
    if url.scheme() == "https" and url.host() and not url.userInfo():
        QDesktopServices.openUrl(url)


class Window(QMainWindow):
    def __init__(
        self, web_app, profile, *, smoke=False, location_enabled=False
    ):
        super().__init__()
        self.setWindowTitle("LocaPort")
        self.resize(1280, 820)
        self.profile = profile
        self.bundle = Bundle(
            web_app, profile, location_enabled=location_enabled and not smoke
        )
        web_app.config["HOST_LOCATION"] = self.bundle.location_enabled
        profile.installUrlSchemeHandler(SCHEME, self.bundle)
        profile.setHttpUserAgent(
            profile.httpUserAgent() + f" LocaPort/{APP_VERSION_NUMBER}"
        )
        self.network = NetworkPolicy(profile, smoke)
        profile.setUrlRequestInterceptor(self.network)
        web_app.config["STADIA_ENABLED"] = bool(self.network.key)
        profile.setPersistentCookiesPolicy(
            QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies
        )
        profile.downloadRequested.connect(self.download)
        self.exited = False
        self.bundle.exiting.connect(self.exit_requested)
        attr = QWebEngineSettings.WebAttribute
        for option in (
            attr.ForceDarkMode,
            attr.LocalContentCanAccessFileUrls,
            attr.NavigateOnDropEnabled,
            attr.AllowRunningInsecureContent,
        ):
            profile.settings().setAttribute(option, False)
        self.view = self.make_view(self)
        self.setCentralWidget(self.view)
        QShortcut(QKeySequence.StandardKey.Quit, self, activated=self.close)
        QShortcut(QKeySequence.StandardKey.Close, self, activated=self.close)
        if smoke:
            self.view.loadFinished.connect(self.check_package)
        elif QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(self.windowIcon(), self)
            self.tray.setToolTip("LocaPort")
            menu = QMenu(self)
            menu.addAction("Show LocaPort", self.restore)
            menu.addAction("Quit LocaPort", self.close)
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(self.restore)
            self.tray.show()
        self.view.load(QUrl(transport.ORIGIN + "/"))

    def make_view(self, parent):
        view = QWebEngineView(parent)
        page = Page(self.profile, view)
        page.newWindowRequested.connect(self.show_link)
        view.setPage(page)
        return view

    def restore(self):
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()

    def show_link(self, request):
        url = request.requestedUrl()
        if internal(url) and transport.public_page(url.path()):
            reader = self.make_view(self)
            reader.setWindowFlag(Qt.WindowType.Window)
            reader.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            QShortcut(
                QKeySequence.StandardKey.Close, reader, activated=reader.close
            )
            reader.resize(800, 700)
            reader.setWindowTitle("LocaPort Help")
            reader.load(url)
            reader.show()
        elif request.isUserInitiated():
            open_link(url)

    def download(self, item):
        url = item.url()
        if internal(url) and url.path() == "/static/stations.csv":
            name = "stations.csv"
        elif url.toString().startswith("blob:" + transport.ORIGIN + "/"):
            name = "LocaPort.geojson"
        else:
            item.cancel()
            return
        target, _ = QFileDialog.getSaveFileName(self, "Save a copy", name)
        if not target:
            item.cancel()
            return
        path = Path(target)
        item.setDownloadDirectory(str(path.parent))
        item.setDownloadFileName(path.name)
        item.accept()

    def check_package(self, ok):
        if not ok:
            QApplication.exit(1)
            return
        script = (APP_DIR / "static/desktop-check.js").read_text("utf-8")
        self.view.page().runJavaScript(script)

    def exit_requested(self):
        self.exited = True
        self.close()

    def dispose(self):
        # Wait for in-process calls to finish before device cleanup. Qt
        # requires every page (including Help) to die before its profile.
        self.bundle.shutdown()
        profile = self.profile
        delete(self)
        delete(profile)

    def closeEvent(self, event):
        super().closeEvent(event)
        if event.isAccepted():
            QApplication.quit()


def run(web_app, *, smoke=False):
    app = application()
    if smoke and sys.platform == "darwin":
        # Verify the frozen loader can discover the plugin. Never request
        # permission or open a location provider in a package self-test.
        from PySide6.QtPositioning import QGeoPositionInfoSource

        if "corelocation" not in QGeoPositionInfoSource.availableSources():
            raise RuntimeError("Core Location plugin unavailable")
    profile = (
        QWebEngineProfile(app) if smoke else QWebEngineProfile("LocaPort", app)
    )
    window = Window(web_app, profile, smoke=smoke, location_enabled=not smoke)
    if smoke:
        QTimer.singleShot(45000, lambda: app.exit(1))
    window.show()
    try:
        status = app.exec()
        return 1 if smoke and not window.exited else status
    finally:
        window.dispose()
