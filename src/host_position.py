"""One foreground fix from the computer, independent of the paired phone."""

import math
import sys

from PySide6.QtCore import (
    QCoreApplication,
    QDateTime,
    QLocationPermission,
    QObject,
    Qt,
    QTimer,
)
from PySide6.QtPositioning import QGeoPositionInfo, QGeoPositionInfoSource


class PositionRequest(QObject):
    """A short-lived Qt request on the GUI thread, never a location watch."""

    def __init__(self, parent, reply):
        super().__init__(parent)
        self.reply = reply
        self.source = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(lambda: self.finish(reason="timeout"))
        self.permission = QLocationPermission()
        self.permission.setAvailability(
            QLocationPermission.Availability.WhenInUse
        )
        self.permission.setAccuracy(QLocationPermission.Accuracy.Approximate)

    def start(self):
        app = QCoreApplication.instance()
        status = app.checkPermission(self.permission)
        if status == Qt.PermissionStatus.Undetermined:
            self.timer.start(45000)
            app.requestPermission(self.permission, self, self.authorized)
        else:
            self.authorized()

    def authorized(self, *_):
        if self.reply is None:
            return
        app = QCoreApplication.instance()
        status = app.checkPermission(self.permission)
        if status != Qt.PermissionStatus.Granted:
            self.finish(reason="denied")
            return
        if sys.platform == "darwin":
            self.source = QGeoPositionInfoSource.createSource(
                "corelocation", self
            )
        else:
            self.source = QGeoPositionInfoSource.createDefaultSource(self)
        if self.source is None:
            self.finish(reason="unavailable")
            return
        self.source.positionUpdated.connect(self.updated)
        self.source.errorOccurred.connect(self.failed)
        self.timer.start(16000)
        self.source.requestUpdate(15000)

    def updated(self, info):
        # Some backends can return a stale cached reading on startup.
        age = info.timestamp().secsTo(QDateTime.currentDateTimeUtc())
        if not info.isValid() or abs(age) > 120:
            self.finish(reason="unavailable")
            return
        point = info.coordinate()
        accuracy = info.attribute(
            QGeoPositionInfo.Attribute.HorizontalAccuracy
        )
        self.finish(
            lat=point.latitude(),
            lng=point.longitude(),
            accuracy=accuracy
            if math.isfinite(accuracy) and accuracy > 0
            else None,
        )

    def failed(self, error):
        errors = QGeoPositionInfoSource.Error
        if error == errors.NoError:
            return
        self.finish(
            reason={
                errors.AccessError: "denied",
                errors.UpdateTimeoutError: "timeout",
            }.get(error, "unavailable")
        )

    def cancel(self):
        if self.reply is None:
            return
        self.reply = None
        self.timer.stop()
        if self.source is not None:
            self.source.stopUpdates()
            self.source = None
        self.deleteLater()

    def finish(self, **data):
        reply = self.reply
        if reply is not None:
            self.cancel()
            reply(data)
