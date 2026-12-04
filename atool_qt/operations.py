"""Visible, cancellable Comms operations for menu workflows."""
from PySide6.QtWidgets import QDialog, QHBoxLayout, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from .workflow_dialog import workflow_label


class OperationControls:
    def start(self, workspace, title, args, callback=None, *, require_json=False, on_failure=None, channel='regular',
              accept_result=None, timeout_ms=None, close_on_success=True, private_input=None):
        self.close_on_success = close_on_success
        self.auto_closed = False
        self.callback, self.require_json = callback, require_json
        self.on_failure = on_failure
        self.accept_result = accept_result
        layout = QVBoxLayout(self)
        self.status = workflow_label(title + '…')
        layout.addWidget(self.status)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        layout.addWidget(self.output, 1)
        self.output.setVisible(not close_on_success)
        row = QHBoxLayout()
        row.addStretch()
        self.cancel_button = QPushButton('Cancel Operation')
        row.addWidget(self.cancel_button)
        layout.addLayout(row)
        command_args = list(args)
        if require_json and '--json' not in command_args:
            command_args.append('--json')
        private_options = {'private_input': private_input} if private_input is not None else {}
        self.job = workspace.comms.submit(command_args, self.finished_command, channel=channel, timeout_ms=timeout_ms, **private_options)
        self.job.output.connect(self.output.insertPlainText)
        self.cancel_button.clicked.connect(self.cancel)

    def cancel(self):
        self.cancel_button.setEnabled(False)
        self.job.cancel()

    def finished_command(self, result):
        self.cancel_button.setEnabled(False)
        if result.cancelled and self.close_on_success:
            self.canceled()
        elif not result.successful and not (self.accept_result and self.accept_result(result)):
            self.fail(result.message, notify=not result.cancelled)
        elif self.require_json and not isinstance(result.value, dict):
            self.fail('The Comms command did not return a valid JSON object.')
        else:
            try:
                self.complete(result)
            except (ValueError, OSError) as error:
                self.fail(str(error))

    def complete(self, result):
        self.status.setText('Completed.')
        if self.callback:
            self.callback(result)

    def fail(self, message, *, notify=True):
        self.show_failure(message)
        if self.on_failure and notify:
            self.on_failure(message)

    def show_failure(self, message):
        self.status.setText(message)
        self.output.show()


class OperationDialog(QDialog, OperationControls):
    def __init__(self, workspace, title, args, callback=None, **options):
        super().__init__(workspace)
        self.setWindowTitle(title)
        self.resize(480, 120) if options.get('close_on_success', True) else self.resize(720, 430)
        self.start(workspace, title, args, callback, **options)
        self.finished.connect(lambda: self.job.cancel() if not self.job.done else None)

    def canceled(self):
        self.auto_closed = True
        self.reject()

    def complete(self, result):
        super().complete(result)
        if self.close_on_success:
            self.auto_closed = True
            self.accept()

    def show_failure(self, message):
        super().show_failure(message)
        self.resize(720, 430)


class WorkflowOperation(QWidget, OperationControls):
    def __init__(self, workspace, host, title, args, callback, *, cancel_message=None, **options):
        super().__init__(host)
        self.host = host
        self.cancel_message = cancel_message
        self.previous = host.page
        host.show_page(self, keep_previous=True)
        host.operation = self
        self.start(workspace, title, args, callback, **options)
        self.cancel_button.setAutoDefault(False)
        self.cancel_button.setFocus()

    def restore_page(self):
        if self.host.operation is self:
            self.host.operation = None
            if self.previous is not None:
                self.host.show_page(self.previous)

    def complete(self, result):
        self.restore_page()
        super().complete(result)

    def canceled(self):
        self.restore_page()
        if self.cancel_message or self.host.page is self:
            self.host.show_result(self.cancel_message or 'Operation canceled.')

    def fail(self, message, *, notify=True):
        if self.on_failure and notify:
            self.restore_page()
            self.on_failure(message)
        elif self.host.page is self:
            self.host.operation = None
            if self.previous is not None:
                self.previous.deleteLater()
            super().fail(message, notify=notify)
            self.cancel_button.setText('Done')
            self.cancel_button.clicked.disconnect(self.cancel)
            self.cancel_button.clicked.connect(self.host.accept)
            self.cancel_button.setEnabled(True)
            self.cancel_button.setDefault(True)
            self.cancel_button.setFocus()
        else:
            self.host.show_result(message)


class OperationActions:
    def run_comms_operation(self, title, args, callback=None, *, host=None, **options):
        if host is not None:
            return WorkflowOperation(self, host, title, args, callback, **options).job
        dialog = OperationDialog(self, title, args, callback, **options)
        self.operation_dialog = dialog
        if not dialog.auto_closed:
            dialog.show()
        return dialog.job
