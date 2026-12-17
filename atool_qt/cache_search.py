"""Search the configured Comms cache from the Resources menu."""
from functools import partial
from threading import Event

from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout,
                              QLabel, QLineEdit, QPlainTextEdit, QPushButton, QSplitter,
                              QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from atool_core.cache_search import CACHE_TYPES, search_cache
from .grids import configure_grid


class CacheSearchDialog(QDialog):
    def __init__(self, workspace):
        super().__init__(workspace)
        self.workspace = workspace
        self.cancelled = None
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle('Search Resources')
        self.resize(1000, 640)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.query = QLineEdit()
        self.query.setPlaceholderText('Word or phrase')
        self.query.setToolTip('Search for this word or phrase inside the selected resources.')
        form.addRow('&Find', self.query)
        self.cache = QLineEdit(str(workspace.comms.settings.get('comms_cache_dir') or ''))
        browse = QPushButton('Browse…')
        browse.clicked.connect(self.browse)
        cache_row = QHBoxLayout()
        cache_row.addWidget(self.cache, 1)
        cache_row.addWidget(browse)
        form.addRow('Comms cache', cache_row)
        self.resource_type = QComboBox()
        self.resource_type.setToolTip('Choose which kind of resource to search. Content includes text bodies and JSON metadata.')
        self.resource_type.addItem('All types', None)
        for kind in sorted(CACHE_TYPES.values()):
            self.resource_type.addItem(kind, kind)
        form.addRow('Resource type', self.resource_type)
        self.name_pattern = QLineEdit()
        self.name_pattern.setPlaceholderText('Optional, e.g. *oval*')
        self.name_pattern.setToolTip('Match the full resource name, ignoring case. Use * for any number of characters or ? for one character. Leave blank to include every name.')
        form.addRow('Item &name', self.name_pattern)
        self.latest_only = QCheckBox('Latest version only')
        self.latest_only.setChecked(True)
        self.latest_only.setToolTip('Search the highest cached version identifier for each resource. This includes inactive versions when they are cached.')
        self.case_sensitive = QCheckBox('Match case')
        self.case_sensitive.setToolTip('Match uppercase and lowercase exactly in the search text. The item-name filter always ignores case.')
        self.whole_words = QCheckBox('Whole words')
        self.whole_words.setToolTip('Match complete words. For example, autopay matches “enable autopay” and skips “autopayment”.')
        self.blobs_only = QCheckBox('Text bodies only')
        self.blobs_only.setToolTip('Search text bodies stored in .blob files. Clear this to include JSON metadata for the selected resource type.')
        options = QHBoxLayout()
        for option in (self.latest_only, self.case_sensitive, self.whole_words, self.blobs_only):
            options.addWidget(option)
        options.addStretch()
        form.addRow('Options', options)
        layout.addLayout(form)

        self.status = QLabel('Enter a word or phrase to search the local cache.')
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        splitter = QSplitter(Qt.Orientation.Vertical)
        self.matches = QTreeWidget()
        self.matches.setRootIsDecorated(False)
        self.matches.setHeaderLabels(['Type', 'Resource', 'Version', 'Matching lines', 'Cache file'])
        configure_grid(self.matches)
        for column, width in enumerate((100, 220, 90, 115, 445)):
            self.matches.setColumnWidth(column, width)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        splitter.addWidget(self.matches)
        splitter.addWidget(self.preview)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 1)
        layout.addWidget(splitter, 1)

        buttons = QHBoxLayout()
        self.search_button = QPushButton('Search')
        self.search_button.setDefault(True)
        self.search_button.clicked.connect(self.search)
        self.cancel_button = QPushButton('Cancel Search')
        self.cancel_button.clicked.connect(self.cancel)
        close = QPushButton('Close')
        close.clicked.connect(self.reject)
        for button in (self.cancel_button, close):
            button.setAutoDefault(False)
        buttons.addStretch()
        for button in (self.search_button, self.cancel_button, close):
            buttons.addWidget(button)
        layout.addLayout(buttons)
        self.inputs = (self.query, self.cache, browse, self.resource_type, self.name_pattern,
                       self.latest_only, self.case_sensitive, self.whole_words, self.blobs_only)
        self.finished.connect(self.cancel)
        self.matches.currentItemChanged.connect(self.show_preview)
        self.query.textChanged.connect(self.update_controls)
        self.cache.textChanged.connect(self.update_controls)
        self.update_controls()
        self.query.setFocus()

    def update_controls(self):
        busy = self.cancelled is not None
        for widget in self.inputs:
            widget.setEnabled(not busy)
        self.search_button.setEnabled(not busy and bool(self.query.text().strip() and self.cache.text().strip()))
        self.cancel_button.setEnabled(busy and not self.cancelled.is_set())

    def browse(self):
        folder = QFileDialog.getExistingDirectory(self, 'Choose Comms Cache', self.cache.text())
        if folder:
            self.cache.setText(folder)

    def search(self):
        if not self.search_button.isEnabled():
            return
        self.matches.clear()
        self.preview.clear()
        self.status.setText('Searching cached resources…')
        self.cancelled = Event()
        operation = partial(search_cache, self.cache.text().strip(), self.query.text(),
                            kind=self.resource_type.currentData(), name_pattern=self.name_pattern.text(),
                            latest_only=self.latest_only.isChecked(),
                            case_sensitive=self.case_sensitive.isChecked(), whole_words=self.whole_words.isChecked(),
                            blobs_only=self.blobs_only.isChecked(), cancelled=self.cancelled.is_set)
        self.update_controls()
        self.workspace.run_local_job(operation, self.complete)

    def cancel(self):
        if self.cancelled is not None:
            self.cancelled.set()
            self.status.setText('Cancelling search…')
            self.update_controls()

    @Slot(object, str)
    def complete(self, result, error):
        cancelled = self.cancelled.is_set()
        self.cancelled = None
        self.update_controls()
        if cancelled or error:
            self.status.setText('Search cancelled.' if cancelled else error)
            return
        items = []
        for match in result.matches:
            path = match.path.as_posix()
            item = QTreeWidgetItem([match.kind, match.resource, match.version, '', path])
            item.setData(3, Qt.ItemDataRole.DisplayRole, match.line_count)
            item.setData(0, Qt.ItemDataRole.UserRole, match)
            item.setToolTip(4, path)
            items.append(item)
        self.matches.addTopLevelItems(items)
        if items:
            self.matches.setCurrentItem(self.matches.topLevelItem(0))
        message = (f'Matches in {len(items):,} of {result.scanned:,} files searched.' if result.scanned
                   else 'No searchable files found for these filters.')
        if result.skipped:
            message += f' Skipped {result.skipped:,} unreadable or binary files or folders.'
        self.status.setText(message)

    def show_preview(self, current, _previous):
        if current is None:
            self.preview.clear()
            return
        match = current.data(0, Qt.ItemDataRole.UserRole)
        lines = [match.path.as_posix(), '']
        if match.filtered_master:
            lines.extend(['Line numbers refer to the version-filtered master record.', ''])
        lines.extend(f'{number}  {line}' for number, line in match.preview)
        if match.line_count > len(match.preview):
            lines.append(f'… {match.line_count - len(match.preview):,} more matching lines')
        self.preview.setPlainText('\n'.join(lines))
