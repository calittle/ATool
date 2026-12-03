"""Read-only field impact reports backed by the OCCS CLI resource cache."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout,
                              QLabel, QLineEdit, QPlainTextEdit, QPushButton, QSplitter,
                              QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from .grids import configure_grid


class FieldUsageDialog(QDialog):
    def __init__(self, workspace, field=''):
        super().__init__(workspace)
        self.workspace = workspace
        self.job = None
        self.revision = 0
        self.busy = False
        self.markdown = ''
        self.setWindowTitle('Find Field Usage')
        self.resize(1100, 740)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.field = QLineEdit(field)
        self.cache = QLineEdit(str(workspace.comms.settings.get('comms_cache_dir') or ''))
        self.browse_button = QPushButton('Browse…')
        cache_row = QHBoxLayout()
        cache_row.addWidget(self.cache, 1)
        cache_row.addWidget(self.browse_button)
        form.addRow('Field name', self.field)
        form.addRow('Comms cache', cache_row)
        self.latest_version = QCheckBox('Use Latest Version')
        self.latest_version.setChecked(True)
        self.latest_version.setToolTip('Use the highest cached version identifier of each resource (1.10 follows 1.9), regardless of Active status or effective date. Uncheck to include historical versions.')
        form.addRow('Version scope', self.latest_version)
        layout.addLayout(form)
        hint = QLabel('Inspects the latest cached version of each resource by default. Uncheck Use Latest Version to include history. '
                      'Includes potential indirect impact through parent resources. Unsaved ATool edits are not included. '
                      'Refresh downloads a new snapshot using the Comms connection in User Settings.')
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.status = QLabel('Find usage in the existing cache, or refresh the cache and find usage.')
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.tabs = QTabWidget()
        splitter = QSplitter(Qt.Orientation.Vertical)
        self.matches = QTreeWidget()
        self.matches.setRootIsDecorated(False)
        self.matches.setHeaderLabels(['Usage', 'Owner', 'Version', 'File', 'Location'])
        configure_grid(self.matches)
        self.matches.setSortingEnabled(True)
        for column, width in enumerate((125, 240, 100, 340, 220)):
            self.matches.setColumnWidth(column, width)
        self.evidence = QPlainTextEdit()
        self.evidence.setReadOnly(True)
        splitter.addWidget(self.matches)
        splitter.addWidget(self.evidence)
        self.impact = QPlainTextEdit()
        self.impact.setReadOnly(True)
        self.report = QPlainTextEdit()
        self.report.setReadOnly(True)
        self.tabs.addTab(splitter, 'Matches')
        self.tabs.addTab(self.impact, 'Potential Impact')
        self.tabs.addTab(self.report, 'Full Report')
        layout.addWidget(self.tabs, 1)
        buttons = QHBoxLayout()
        self.find_button = QPushButton('Find Usage')
        self.refresh_button = QPushButton('Refresh Cache and Find')
        self.cancel_button = QPushButton('Cancel Operation')
        self.copy_button = QPushButton('Copy Report')
        self.save_button = QPushButton('Save Report…')
        close = QPushButton('Close')
        for button in (self.find_button, self.refresh_button, self.cancel_button, self.copy_button, self.save_button, close):
            buttons.addWidget(button)
        layout.addLayout(buttons)
        self.find_button.clicked.connect(lambda: self.find())
        self.refresh_button.clicked.connect(lambda: self.find(refresh=True))
        self.cancel_button.clicked.connect(self.cancel)
        self.copy_button.clicked.connect(lambda: QApplication.clipboard().setText(self.markdown))
        self.save_button.clicked.connect(self.save_report)
        self.browse_button.clicked.connect(self.browse)
        close.clicked.connect(self.close)
        self.finished.connect(self.cancel)
        self.field.textChanged.connect(self.invalidate)
        self.cache.textChanged.connect(self.invalidate)
        self.latest_version.toggled.connect(self.invalidate)
        self.matches.currentItemChanged.connect(self.show_evidence)
        self.update_controls()

    def update_controls(self):
        valid = bool(self.field.text().strip() and self.cache.text().strip())
        for button in (self.find_button, self.refresh_button):
            button.setEnabled(valid and not self.busy)
        for widget in (self.field, self.cache, self.browse_button, self.latest_version):
            widget.setEnabled(not self.busy)
        self.cancel_button.setEnabled(self.busy)
        self.copy_button.setEnabled(bool(self.markdown) and not self.busy)
        self.save_button.setEnabled(bool(self.markdown) and not self.busy)

    def invalidate(self, *_):
        self.cancel()
        self.markdown = ''
        self.matches.clear()
        self.evidence.clear()
        self.impact.clear()
        self.report.clear()
        self.update_controls()

    def browse(self):
        folder = QFileDialog.getExistingDirectory(self, 'Choose Comms Cache', self.cache.text())
        if folder:
            self.cache.setText(folder)

    def find(self, refresh=False):
        if self.busy:
            return
        self.invalidate()
        field, cache = self.field.text().strip(), self.cache.text().strip()
        if not field or not cache:
            self.status.setText('Enter a field name and Comms cache folder.')
            return
        if not refresh and not Path(cache).expanduser().is_dir():
            self.status.setText('Cache folder does not exist. Use Refresh Cache and Find to download it.')
            return
        self.busy = True
        self.status.setText('Refreshing ATs, documents, layouts and contents, then scanning…' if refresh else 'Scanning cached resources…')
        self.update_controls()
        revision = self.revision
        args = ['field-usage', field, '--cache', str(Path(cache).expanduser()), '--json']
        if self.latest_version.isChecked():
            args.append('--latest-version')
        if refresh:
            args.append('--refresh')

        def completed(result):
            if revision != self.revision:
                return
            self.busy = False
            value = result.value
            if not result.successful or not isinstance(value, dict) or not isinstance(value.get('matches'), list) or not isinstance(value.get('markdown'), str):
                message = result.message
                if 'unknown command' in message.lower() or 'unknown option' in message.lower():
                    message = 'The configured OCCS CLI does not support field usage. Select an updated CLI in User Settings.'
                elif result.successful:
                    message = 'OCCS CLI returned an invalid field usage response.'
                self.status.setText(message)
                self.update_controls()
                return
            matches = value['matches']
            if any(not isinstance(row, dict) for row in matches):
                self.status.setText('OCCS CLI returned invalid field usage matches.')
                self.update_controls()
                return
            self.markdown = value['markdown']
            for row in matches:
                item = QTreeWidgetItem([str(row.get(key, '')) for key in ('kind', 'owner', 'version', 'file', 'location')])
                for column in range(item.columnCount()):
                    item.setToolTip(column, item.text(column))
                item.setData(0, Qt.ItemDataRole.UserRole, str(row.get('evidence', '')))
                self.matches.addTopLevelItem(item)
            self.report.setPlainText(self.markdown)
            self.impact.setPlainText('\n'.join(map(str, value.get('affectedResources', []))))
            warnings = value.get('warnings', [])
            scope = 'latest cached versions' if self.latest_version.isChecked() else 'all cached versions'
            self.status.setText(f"{len(matches)} matches across {scope}. Cache refreshed: {value.get('refreshedAt') or 'unverified'}."
                                + (f' {len(warnings)} coverage warning(s); see Full Report. First: {str(warnings[0])[:180]}' if warnings else '')
                                + ' Static references indicate potential impact; review the evidence.')
            if self.matches.topLevelItemCount():
                self.matches.setCurrentItem(self.matches.topLevelItem(0))
            self.update_controls()

        self.job = self.workspace.comms.submit(args, completed, channel='download_all' if refresh else 'read',
                                               timeout_ms=3600000 if refresh else None)

    def show_evidence(self, item, *_):
        self.evidence.setPlainText(item.data(0, Qt.ItemDataRole.UserRole) if item else '')

    def cancel(self, *_):
        self.revision += 1
        busy = self.busy
        self.busy = False
        if self.job and not self.job.done:
            self.job.cancel()
        if busy:
            self.status.setText('Field usage operation cancelled.')
        self.update_controls()

    def save_report(self):
        filename, _ = QFileDialog.getSaveFileName(self, 'Save Field Usage Report', 'field-usage.md', 'Markdown (*.md)')
        if filename and self.markdown:
            try:
                Path(filename).write_text(self.markdown, encoding='utf-8')
                self.status.setText('Report saved: ' + filename)
            except OSError as error:
                self.status.setText('Could not save report: ' + str(error))
