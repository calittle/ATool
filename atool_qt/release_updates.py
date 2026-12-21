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
UPDATE_INDICATOR = 'atool-update-indicator'
CHECKING_MESSAGE = 'Checking for ATool updates…'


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


def open_releases():
    QDesktopServices.openUrl(QUrl(RELEASES_URL))


def show_result(window, message, *, offer_releases=False):
    alert = QMessageBox(QMessageBox.Icon.Information, 'ATool Update', message,
                        QMessageBox.StandardButton.Ok, window)
    if offer_releases:
        button = alert.addButton('View Releases', QMessageBox.ButtonRole.ActionRole)
        button.clicked.connect(open_releases)
    alert.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    alert.setModal(False)
    alert.show()


def show_update(window, version, *, interactive=False):
    message = f'ATool version {".".join(map(str, version))} is available'
    bar = window.statusBar()
    button = bar.findChild(QToolButton, UPDATE_INDICATOR)
    if button is None:
        button = QToolButton(bar)
        button.setObjectName(UPDATE_INDICATOR)
        button.setAutoRaise(True)
        button.setIcon(window.style().standardIcon(QStyle.StandardPixmap.SP_ArrowUp))
        button.clicked.connect(open_releases)
        bar.addPermanentWidget(button)
    button.setToolTip(message)
    button.setAccessibleName(message)
    button.show()
    show_result(window, message, offer_releases=interactive)


def check_for_updates(window, *, interactive=False):
    pending = getattr(window, '_release_check', None)
    if pending is not None:
        pending['interactive'] |= interactive
        if interactive:
            window.statusBar().showMessage(CHECKING_MESSAGE, 8000)
        return
    installed = release_version(build_info().get('release_tag'))
    if installed is None:
        if interactive:
            show_result(window, 'This build has no release version to compare with GitHub.')
        return

    pending = window._release_check = {'interactive': interactive}
    if interactive:
        window.statusBar().showMessage(CHECKING_MESSAGE, 8000)
    network = QNetworkAccessManager(window)
    request = QNetworkRequest(QUrl(RELEASE_API))
    request.setRawHeader(b'Accept', b'application/vnd.github+json')
    request.setTransferTimeout(8000)
    reply = network.get(request)

    def finished():
        try:
            if not window.isVisible():
                return
            if reply.error() != QNetworkReply.NetworkError.NoError:
                raise ValueError
            data = json.loads(bytes(reply.readAll()))
            latest = release_version(data.get('tag_name')) if isinstance(data, dict) else None
            if latest is None:
                raise ValueError
            if latest > installed:
                show_update(window, latest, interactive=pending['interactive'])
            else:
                indicator = window.statusBar().findChild(QToolButton, UPDATE_INDICATOR)
                if indicator is not None:
                    indicator.hide()
                if pending['interactive']:
                    message = ('You are running the latest ATool release.' if latest == installed else
                               'Your build is newer than the latest published ATool release.')
                    show_result(window, message)
        except ValueError:
            if pending['interactive']:
                show_result(window, 'Could not check for ATool updates. Please try again later.')
        finally:
            if pending['interactive'] and window.statusBar().currentMessage() == CHECKING_MESSAGE:
                window.statusBar().clearMessage()
            window._release_check = None
            network.deleteLater()

    reply.finished.connect(finished)
