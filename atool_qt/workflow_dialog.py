"""One dialog for a sequence of forms, confirmations, and Comms commands."""
from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget


def workflow_label(text):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


class WorkflowDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.page_layout = QVBoxLayout(self)
        self.page_layout.setContentsMargins(0, 0, 0, 0)
        self.page = None
        self.operation = None

    def show_page(self, page, *, keep_previous=False):
        previous = self.page
        if previous is page:
            return
        if previous is not None:
            previous.hide()
            self.page_layout.removeWidget(previous)
            if keep_previous:
                previous.setProperty('workflowSize', self.size())
            else:
                previous.deleteLater()
        self.page = page
        self.page_layout.addWidget(page)
        page.show()
        if size := page.property('workflowSize'):
            self.resize(size)
        for button in page.findChildren(QPushButton):
            button.installEventFilter(self)

    def prompt(self, message, actions, *, keep_previous=False, default=0):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(workflow_label(message))
        layout.addStretch()
        row = QHBoxLayout()
        row.addStretch()
        default_button = None
        for index, (title, callback) in enumerate(actions):
            button = QPushButton(title)
            if index == default:
                default_button = button
            button.clicked.connect(callback)
            row.addWidget(button)
        layout.addLayout(row)
        self.show_page(page, keep_previous=keep_previous)
        self.resize(self.width(), max(160, layout.totalHeightForWidth(self.width()) + 20))
        default_button.setDefault(True)
        default_button.setFocus()

    def show_result(self, message):
        self.prompt(message, [('Done', self.accept)])

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.KeyPress and self.repeated_enter(event):
            return True
        return super().eventFilter(watched, event)

    @staticmethod
    def repeated_enter(event):
        return event.isAutoRepeat() and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)

    def keyPressEvent(self, event):
        if self.repeated_enter(event):
            event.accept()
            return
        super().keyPressEvent(event)

    def reject(self):
        if self.operation is not None and not self.operation.job.done:
            self.operation.cancel()
            return
        super().reject()
