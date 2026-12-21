"""Check the public ATool releases feed and surface available updates."""
import json
import re
import sys

from PySide6.QtCore import Qt, QtMsgType, QUrl, qFormatLogMessage, qInstallMessageHandler
from PySide6.QtGui import QDesktopServices
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import QMessageBox, QStyle, QToolButton

from .build_info import build_info


RELEASE_API = 'https://api.github.com/repos/calittle/ATool/releases/latest'
RELEASES_URL = 'https://github.com/calittle/ATool/releases'


def install_wpad_warning_filter():
    # Qt reports a missing auto-discovery host as an uncategorized warning.
    # Filter the message while leaving the system proxy lookup in place.
    missing_wpad = re.compile(
        r'^Execution of PAC script at "http\\?://wpad/wpad\.dat" failed: .*NSURLErrorDomain error -1003\b')
    previous = None

    def handler(kind, context, message):
        if kind == QtMsgType.QtWarningMsg and missing_wpad.match(message):
            return
        if previous is not None:
            previous(kind, context, message)
        else:
            formatted = qFormatLogMessage(kind, context, message)
            if formatted:
                print(formatted, file=sys.stderr, flush=True)

    previous = qInstallMessageHandler(handler)


def release_version(tag):
    if not isinstance(tag, str):
        return None
    match = re.fullmatch(r'v?([0-9]+)\.([0-9]+)\.([0-9]+)', tag.strip())
    return tuple(map(int, match.groups())) if match else None


def show_update(window, version):
    message = f'ATool version {".".join(map(str, version))} is available'
    button = QToolButton(window)
    button.setAutoRaise(True)
    button.setIcon(window.style().standardIcon(QStyle.StandardPixmap.SP_ArrowUp))
    button.setToolTip(message)
    button.setAccessibleName(message)
    button.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(RELEASES_URL)))
    window.statusBar().addPermanentWidget(button)
    button.show()

    alert = QMessageBox(QMessageBox.Icon.Information, 'ATool Update', message,
                        QMessageBox.StandardButton.Ok, window)
    alert.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    alert.setModal(False)
    alert.show()


def check_for_updates(window):
    installed = release_version(build_info().get('release_tag'))
    if installed is None:
        return

    network = QNetworkAccessManager(window)
    request = QNetworkRequest(QUrl(RELEASE_API))
    request.setRawHeader(b'Accept', b'application/vnd.github+json')
    request.setTransferTimeout(8000)
    reply = network.get(request)

    def finished():
        try:
            if reply.error() != QNetworkReply.NetworkError.NoError or not window.isVisible():
                return
            data = json.loads(bytes(reply.readAll()))
            latest = release_version(data.get('tag_name')) if isinstance(data, dict) else None
            if latest and latest > installed:
                show_update(window, latest)
        except ValueError:
            pass
        finally:
            network.deleteLater()

    reply.finished.connect(finished)
