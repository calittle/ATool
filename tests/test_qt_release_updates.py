"""Startup release checks and the persistent update indicator."""
import unittest
from unittest.mock import Mock, patch

from PySide6.QtCore import QtMsgType, QUrl
from PySide6.QtNetwork import QNetworkReply
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox, QToolButton

from atool_qt import release_updates


class ReleaseUpdateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = QMainWindow()
        self.window.statusBar()
        self.window.show()
        self.addCleanup(self.window.deleteLater)
        self.addCleanup(self.window.close)

    def finish_check(self, payload, error=QNetworkReply.NetworkError.NoError, *, interactive=False, promote=False):
        with patch.object(release_updates, 'build_info', return_value={'release_tag': 'v2.9.0'}), \
                patch.object(release_updates, 'QNetworkAccessManager') as manager:
            reply = manager.return_value.get.return_value
            reply.error.return_value = error
            reply.readAll.return_value = payload
            release_updates.check_for_updates(self.window, interactive=interactive)
            if promote:
                release_updates.check_for_updates(self.window, interactive=True)
                manager.assert_called_once_with(self.window)
            request = manager.return_value.get.call_args.args[0]
            self.assertEqual(request.url(), QUrl(release_updates.RELEASE_API))
            reply.finished.connect.call_args.args[0]()
            manager.return_value.deleteLater.assert_called_once()

    def test_manual_check_reports_latest_release_and_network_failure(self):
        for payload, error, message in (
            (b'{"tag_name": "v2.9.0"}', QNetworkReply.NetworkError.NoError,
             'You are running the latest ATool release.'),
            (b'', QNetworkReply.NetworkError.TimeoutError,
             'Could not check for ATool updates. Please try again later.'),
        ):
            with self.subTest(message=message):
                self.finish_check(payload, error, interactive=True)
                alert = next(box for box in self.window.findChildren(QMessageBox) if box.isVisible())
                self.assertEqual(alert.text(), message)
                self.assertEqual(self.window.statusBar().currentMessage(), '')
                alert.close()

    def test_manual_check_joins_startup_check_and_reuses_update_icon(self):
        payload = b'{"tag_name": "v2.10.0"}'
        self.finish_check(payload, promote=True)
        alert = next(box for box in self.window.findChildren(QMessageBox) if box.isVisible())
        self.assertEqual(alert.text(), 'ATool version 2.10.0 is available')
        with patch.object(release_updates.QDesktopServices, 'openUrl') as open_url:
            next(button for button in alert.buttons() if button.text() == 'View Releases').click()
            open_url.assert_called_once_with(QUrl(release_updates.RELEASES_URL))
        alert.close()
        self.finish_check(payload, interactive=True)
        icons = self.window.statusBar().findChildren(QToolButton, release_updates.UPDATE_INDICATOR)
        self.assertEqual(len(icons), 1)

    def test_newer_release_alert_and_clickable_status_icon(self):
        self.finish_check(b'{"tag_name": "v2.10.0"}')
        alert = self.window.findChild(QMessageBox)
        self.assertIsNotNone(alert)
        self.assertEqual(alert.text(), 'ATool version 2.10.0 is available')
        alert.close()
        icon = self.window.statusBar().findChild(QToolButton)
        self.assertIsNotNone(icon)
        self.assertEqual(icon.toolTip(), 'ATool version 2.10.0 is available')
        self.window.statusBar().showMessage('Temporary status')
        self.assertTrue(icon.isVisible())
        with patch.object(release_updates.QDesktopServices, 'openUrl') as open_url:
            icon.click()
            open_url.assert_called_once_with(QUrl(release_updates.RELEASES_URL))

    def test_equal_older_invalid_and_unreachable_releases_stay_quiet(self):
        success = QNetworkReply.NetworkError.NoError
        for payload, error in (
            (b'{"tag_name": "v2.9.0"}', success),
            (b'{"tag_name": "v2.8.3"}', success),
            (b'{"tag_name": "v3.0.0-rc.1"}', success),
            (b'invalid JSON', success),
            (b'', QNetworkReply.NetworkError.TimeoutError),
        ):
            with self.subTest(payload=payload, error=error):
                self.finish_check(payload, error)
                self.assertIsNone(self.window.findChild(QMessageBox))
                self.assertIsNone(self.window.statusBar().findChild(QToolButton))

    def test_build_without_release_tag_skips_the_request(self):
        manager = Mock()
        with patch.object(release_updates, 'build_info', return_value={'release_tag': ''}), \
                patch.object(release_updates, 'QNetworkAccessManager', manager):
            release_updates.check_for_updates(self.window)
        manager.assert_not_called()

    def test_wpad_filter_suppresses_only_the_missing_discovery_host_warning(self):
        previous = Mock()
        with patch.object(release_updates, 'qInstallMessageHandler', return_value=previous) as install:
            release_updates.install_wpad_warning_filter()
        handler = install.call_args.args[0]
        context = object()
        warning = QtMsgType.QtWarningMsg
        missing_host = 'The operation couldn’t be completed. (NSURLErrorDomain error -1003.)'
        wpad = f'Execution of PAC script at "http://wpad/wpad.dat" failed: {missing_host}'
        handler(warning, context, wpad)
        handler(warning, context, wpad.replace('http:', r'http\:'))
        previous.assert_not_called()

        custom_pac = wpad.replace('wpad/wpad.dat', 'example.org/proxy.pac')
        timeout = wpad.replace('-1003', '-1001')
        handler(warning, context, custom_pac)
        handler(warning, context, timeout)
        handler(QtMsgType.QtCriticalMsg, context, wpad)
        self.assertEqual([custom_pac, timeout, wpad], [call.args[2] for call in previous.call_args_list])
