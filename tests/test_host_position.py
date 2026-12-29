"""One-shot desktop location with synthetic Qt positions. No OS requests."""

import unittest
from unittest.mock import Mock, patch

from PySide6.QtCore import QDateTime, QLocationPermission, Qt
from PySide6.QtPositioning import (
    QGeoCoordinate,
    QGeoPositionInfo,
    QGeoPositionInfoSource,
)

from src import host_position


class PositionTests(unittest.TestCase):
    def setUp(self):
        self.app = self.enterContext(
            patch.object(host_position, "QCoreApplication")
        ).instance.return_value
        self.app.checkPermission.return_value = Qt.PermissionStatus.Granted
        self.enterContext(patch.object(host_position, "QTimer"))
        self.factory = self.enterContext(
            patch.object(host_position, "QGeoPositionInfoSource")
        )
        self.factory.Error = QGeoPositionInfoSource.Error
        self.source = Mock()
        self.factory.createSource.return_value = self.source
        self.factory.createDefaultSource.return_value = self.source
        self.reply = Mock()
        self.request = host_position.PositionRequest(None, self.reply)
        self.addCleanup(self.request.cancel)

    def test_foreground_grant_yields_one_fix(self):
        self.app.checkPermission.side_effect = [
            Qt.PermissionStatus.Undetermined,
            Qt.PermissionStatus.Granted,
        ]
        self.request.start()
        self.source.requestUpdate.assert_not_called()
        permission, context, callback = (
            self.app.requestPermission.call_args.args
        )
        self.assertIs(context, self.request)
        self.assertEqual(
            permission.availability(),
            QLocationPermission.Availability.WhenInUse,
        )
        self.assertEqual(
            permission.accuracy(), QLocationPermission.Accuracy.Approximate
        )
        callback(permission)
        self.source.requestUpdate.assert_called_once_with(15000)
        self.source.startUpdates.assert_not_called()
        info = QGeoPositionInfo(
            QGeoCoordinate(40, -74), QDateTime.currentDateTimeUtc()
        )
        info.setAttribute(QGeoPositionInfo.Attribute.HorizontalAccuracy, 21)
        self.request.updated(info)
        self.request.updated(info)
        self.request.failed(QGeoPositionInfoSource.Error.UpdateTimeoutError)
        self.reply.assert_called_once_with(
            {"lat": 40, "lng": -74, "accuracy": 21}
        )
        self.source.stopUpdates.assert_called_once()

    def test_denial_never_opens_a_provider(self):
        self.app.checkPermission.return_value = Qt.PermissionStatus.Denied
        self.request.start()
        self.factory.createSource.assert_not_called()
        self.factory.createDefaultSource.assert_not_called()
        self.reply.assert_called_once_with({"reason": "denied"})

    def test_unavailable_source(self):
        self.factory.createSource.return_value = None
        self.factory.createDefaultSource.return_value = None
        self.request.start()
        self.reply.assert_called_once_with({"reason": "unavailable"})

    def test_cancel_during_permission_prompt(self):
        self.app.checkPermission.return_value = (
            Qt.PermissionStatus.Undetermined
        )
        self.request.start()
        self.request.cancel()
        self.app.requestPermission.call_args.args[-1]()
        self.source.requestUpdate.assert_not_called()
        self.reply.assert_not_called()

    def test_provider_timeout(self):
        self.request.start()
        self.request.failed(QGeoPositionInfoSource.Error.UpdateTimeoutError)
        self.reply.assert_called_once_with({"reason": "timeout"})

    def test_stale_fix_stays_private(self):
        self.request.start()
        self.request.updated(
            QGeoPositionInfo(
                QGeoCoordinate(40, -74),
                QDateTime.currentDateTimeUtc().addSecs(-300),
            )
        )
        self.reply.assert_called_once_with({"reason": "unavailable"})
