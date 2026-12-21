"""Edit the ordered style associations of a Comms document version."""
import json
import tempfile
from pathlib import Path
from uuid import UUID

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)


class DocumentStylesDialog(QDialog):
    def __init__(self, workspace, document, *, document_name=''):
        super().__init__(workspace)
        self.workspace = workspace
        self.document = document
        settings = workspace.comms.settings
        self.config_id = str(settings.get('last_config_id') or '').strip()
        self.config_label = settings.get('active_config_label') or self.config_id
        self.alias = str(settings.get('session_alias') or '').strip()
        self.baseline = None
        self.catalog = {}
        self.busy = False
        if not document_name:
            try:
                UUID(document)
            except ValueError:
                document_name = document
        self.setWindowTitle(f'Document Styles — {document_name}' if document_name else 'Document Styles')
        self.resize(820, 520)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.versions = QComboBox()
        form.addRow('Document version', self.versions)
        form.addRow('Active Config', QLabel(self.config_label or 'Set an active Config to save changes.'))
        layout.addLayout(form)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(['Style', 'Class'])
        self.tree.setRootIsDecorated(False)
        self.tree.setColumnWidth(0, 230)
        associations = QVBoxLayout()
        associations.addWidget(QLabel('Assigned styles'))
        associations.addWidget(self.tree)

        self.style_filter = QLineEdit()
        self.style_filter.setPlaceholderText('Filter styles…')
        self.style_filter.setAccessibleName('Filter available styles')
        self.style_filter.setClearButtonEnabled(True)
        self.picker = QListWidget()
        self.picker.setAccessibleName('Available styles')
        self.picker.setUniformItemSizes(True)
        available = QVBoxLayout()
        available.addWidget(QLabel('Available styles'))
        available.addWidget(self.style_filter)
        available.addWidget(self.picker)

        lists = QHBoxLayout()
        lists.addLayout(associations, 1)
        lists.addLayout(available, 1)
        layout.addLayout(lists, 1)

        form = QFormLayout()
        self.class_name = QLineEdit()
        form.addRow('Selected association class', self.class_name)
        layout.addLayout(form)

        row = QHBoxLayout()
        self.add_button, self.replace_button, self.remove_button = (
            self.button(row, 'Add', self.add_style),
            self.button(row, 'Replace', self.replace_style),
            self.button(row, 'Remove', self.remove_style),
        )
        self.up_button = self.button(row, 'Move Up', lambda: self.move_style(-1))
        self.down_button = self.button(row, 'Move Down', lambda: self.move_style(1))
        row.addStretch()
        layout.addLayout(row)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        row = QHBoxLayout()
        self.reload_button = self.button(row, 'Reload', self.load_selection)
        row.addStretch()
        self.close_button = self.button(row, 'Close', self.reject)
        self.save_button = self.button(row, 'Save to Comms', self.save)
        layout.addLayout(row)
        self.versions.activated.connect(self.load_selection)
        self.tree.currentItemChanged.connect(self.selection_changed)
        self.class_name.textEdited.connect(self.change_class)
        self.style_filter.textChanged.connect(self.filter_styles)
        self.picker.itemSelectionChanged.connect(self.update_controls)
        self.load_selection()

    @staticmethod
    def button(layout, name, handler):
        button = QPushButton(name)
        button.setAutoDefault(False)
        button.clicked.connect(handler)
        layout.addWidget(button)
        return button

    def rows(self):
        return [self.tree.topLevelItem(i).data(0, Qt.ItemDataRole.UserRole)
                for i in range(self.tree.topLevelItemCount())]

    def dirty(self):
        return self.baseline is not None and self.rows() != self.baseline['styles']

    def discard(self):
        return not self.dirty() or QMessageBox.question(
            self, 'Unsaved Document Styles', 'Discard your unsaved style edits?',
            QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        ) == QMessageBox.StandardButton.Discard

    def reject(self):
        if not self.busy and self.discard():
            super().reject()

    def start(self, action, args, complete, temporary=None):
        self.busy = True
        self.status.setText(action + '…')
        self.update_controls()
        session = ['--session', self.alias] if self.alias else []
        command = ['document', *session, *args, '--json',
                   '--timeout', str(self.workspace.comms.settings.timeout_ms)]

        def finished(result):
            if temporary is not None:
                temporary.cleanup()
            self.busy = False
            try:
                if not result.successful:
                    raise ValueError(result.message)
                if not isinstance(result.value, dict):
                    raise ValueError('OCCS CLI did not return a JSON object.')
                complete(result.value)
            except (KeyError, TypeError, ValueError) as error:
                self.status.setText(str(error))
            self.update_controls()

        try:
            self.workspace.comms.submit(command, finished)
        except Exception:
            if temporary is not None:
                temporary.cleanup()
            self.busy = False
            self.update_controls()
            raise

    def load_selection(self, *_):
        if not self.discard():
            self.versions.setCurrentText(self.baseline['version'])
            return
        version = self.versions.currentData()
        self.baseline = None
        self.tree.clear()
        if version:
            self.start('Loading document styles', ['styles', self.document, version], self.show_styles)
        else:
            self.start('Loading versions and styles', ['styles', self.document, '--catalog'], self.show_versions)

    def show_versions(self, result):
        document = result['document']
        self.document = document['uuid']
        name = document.get('shortName')
        if name and name.casefold() != self.document.casefold():
            self.setWindowTitle(f'Document Styles — {name}')
        self.catalog = {row['uuid']: row['shortName'] for row in result['catalog']}
        self.picker.clear()
        for uuid, name in self.catalog.items():
            item = QListWidgetItem(name, self.picker)
            item.setData(Qt.ItemDataRole.UserRole, uuid)
        self.filter_styles(self.style_filter.text())
        self.versions.clear()
        self.versions.addItem('Choose a version…')
        for row in result['versions']:
            self.versions.addItem(row['shortName'], row['shortName'])
        self.status.setText('Choose a document version.' if result['versions'] else 'This document has no versions.')

    def filter_styles(self, text):
        query = text.strip().casefold()
        with QSignalBlocker(self.picker):
            for index in range(self.picker.count()):
                item = self.picker.item(index)
                item.setHidden(query not in item.text().casefold())
            selected = self.picker.currentItem()
            if selected is not None and selected.isHidden():
                self.picker.setCurrentRow(-1)
        self.update_controls()

    def picked_style(self):
        item = self.picker.currentItem()
        if item is not None and item.isSelected() and not item.isHidden():
            return item.data(Qt.ItemDataRole.UserRole)
        return None

    def show_styles(self, result):
        rows = result['styles']
        self.tree.clear()
        for row in rows:
            self.tree.addTopLevelItem(self.style_item(row))
        self.baseline = result
        self.status.setText(f'{len(rows)} style association(s) on version {result["version"]}.')

    def style_item(self, row):
        item = QTreeWidgetItem([row.get('shortName') or self.catalog.get(row['styleUuid'], row['styleUuid']), row['className']])
        item.setData(0, Qt.ItemDataRole.UserRole, row)
        return item

    def selection_changed(self, *_):
        item = self.tree.currentItem()
        with QSignalBlocker(self.class_name):
            self.class_name.setText(item.text(1) if item else '')
        self.update_controls()

    def change_class(self, value):
        item = self.tree.currentItem()
        if item:
            row = item.data(0, Qt.ItemDataRole.UserRole)
            item.setData(0, Qt.ItemDataRole.UserRole, {**row, 'className': value})
            item.setText(1, value)
            self.update_controls()

    def add_style(self):
        item = self.style_item({'styleUuid': self.picked_style(), 'className': ''})
        self.tree.addTopLevelItem(item)
        self.tree.setCurrentItem(item)
        self.class_name.setFocus()

    def replace_style(self):
        index = self.tree.indexOfTopLevelItem(self.tree.currentItem())
        previous = self.tree.takeTopLevelItem(index).data(0, Qt.ItemDataRole.UserRole)
        item = self.style_item({**previous, 'styleUuid': self.picked_style(), 'shortName': ''})
        self.tree.insertTopLevelItem(index, item)
        self.tree.setCurrentItem(item)

    def remove_style(self):
        self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(self.tree.currentItem()))
        self.update_controls()

    def move_style(self, offset):
        old = self.tree.indexOfTopLevelItem(self.tree.currentItem())
        item = self.tree.takeTopLevelItem(old)
        self.tree.insertTopLevelItem(old + offset, item)
        self.tree.setCurrentItem(item)
        self.update_controls()

    def update_controls(self, *_):
        ready = not self.busy and self.baseline is not None
        index = self.tree.indexOfTopLevelItem(self.tree.currentItem())
        picked = bool(self.picked_style())
        self.versions.setEnabled(not self.busy)
        self.reload_button.setEnabled(not self.busy)
        self.close_button.setEnabled(not self.busy)
        self.tree.setEnabled(ready)
        self.style_filter.setEnabled(not self.busy and bool(self.catalog))
        self.picker.setEnabled(not self.busy and bool(self.catalog))
        self.add_button.setEnabled(ready and picked)
        self.replace_button.setEnabled(ready and picked and index >= 0)
        self.remove_button.setEnabled(ready and index >= 0)
        self.up_button.setEnabled(ready and index > 0)
        self.down_button.setEnabled(ready and 0 <= index < self.tree.topLevelItemCount() - 1)
        self.class_name.setEnabled(ready and index >= 0)
        self.save_button.setEnabled(ready and bool(self.config_id) and self.dirty())

    def save(self):
        data = {key: self.baseline[key] for key in ('versionUuid', 'revision')}
        data['styles'] = self.rows()
        try:
            temporary = tempfile.TemporaryDirectory(prefix='atool-document-styles-')
            path = Path(temporary.name) / 'styles.json'
            path.write_text(json.dumps(data), encoding='utf-8')
        except OSError as error:
            self.status.setText(str(error))
            return
        version = self.baseline['version']
        self.start('Saving document styles',
                   ['set-styles', self.document, version, '--config-id', self.config_id, '--file', str(path)],
                   self.saved, temporary)

    def saved(self, result):
        self.show_styles(result)
        self.status.setText(f'Saved styles on version {result["version"]} under {self.config_label}.')
