"""Edit the ordered style associations of a Comms resource."""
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
    def __init__(self, workspace, document, *, document_name='', resource_kind='Document',
                 preferred_version='', parent_layout='', parent_document='', effective_date=''):
        super().__init__(workspace)
        self.workspace = workspace
        self.document = document
        self.resource_kind = resource_kind
        self.preferred_version = preferred_version
        self.parent_layout = parent_layout
        self.parent_document = parent_document
        self.effective_date = effective_date
        settings = workspace.comms.settings
        self.config_id = str(settings.get('last_config_id') or '').strip()
        self.config_label = settings.get('active_config_label') or self.config_id
        self.alias = str(settings.get('session_alias') or '').strip()
        self.catalog_key = (settings.cli, self.alias)
        self.baseline = None
        self.catalog = {}
        self.busy = False
        if not document_name:
            try:
                UUID(document)
            except ValueError:
                document_name = document
        self.setWindowTitle(f'{resource_kind} Styles — {document_name}' if document_name else f'{resource_kind} Styles')
        self.resize(820, 520)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.versions = QComboBox()
        if resource_kind != 'Layout':
            form.addRow(f'{resource_kind} version', self.versions)
        else:
            self.versions.setParent(self)
            self.versions.hide()
        form.addRow('Active Config', QLabel(self.config_label or 'Set an active Config to save changes.'))
        layout.addLayout(form)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(['Style', 'Class'])
        self.tree.setRootIsDecorated(False)
        self.tree.setColumnWidth(0, 230)
        associations = QVBoxLayout()
        associations.addWidget(QLabel('Direct style associations' if resource_kind == 'Content' else 'Assigned styles'))
        associations.addWidget(self.tree)

        self.style_filter = QLineEdit()
        self.style_filter.setPlaceholderText('Filter styles…')
        self.style_filter.setAccessibleName('Filter available styles')
        self.style_filter.setClearButtonEnabled(True)
        self.picker = QListWidget()
        self.picker.setAccessibleName('Available styles')
        self.picker.setUniformItemSizes(True)
        available = QVBoxLayout()
        catalog_header = QHBoxLayout()
        catalog_header.addWidget(QLabel('Available styles'), 1)
        self.refresh_styles_button = self.button(catalog_header, 'Refresh Styles', self.refresh_catalog)
        self.refresh_styles_button.setToolTip('Fetch the current style catalog from Comms')
        available.addLayout(catalog_header)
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
        if resource_kind == 'Content':
            layout.addWidget(QLabel('Style class references'))
            self.content_classes = QListWidget()
            self.content_classes.setAccessibleName('Style class references')
            self.content_classes.setMaximumHeight(78)
            layout.addWidget(self.content_classes)
            row = QHBoxLayout()
            self.content_class_input = QComboBox()
            self.content_class_input.setEditable(True)
            self.content_class_input.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
            self.content_class_input.setAccessibleName('Style class name')
            self.content_class_input.lineEdit().setPlaceholderText(
                'Choose or enter a style class name' if parent_layout or parent_document else 'Enter a style class name')
            if parent_layout or parent_document:
                hint = 'Suggestions come from styles on the nearest layout and selected document version in Comms.'
                self.content_class_input.setToolTip(hint)
                self.content_class_input.lineEdit().setToolTip(hint)
            row.addWidget(self.content_class_input, 1)
            self.add_class_button = self.button(row, 'Add Class', self.add_content_class)
            self.remove_class_button = self.button(row, 'Remove Class', self.remove_content_class)
            layout.addLayout(row)
            self.content_class_input.editTextChanged.connect(self.update_controls)
            self.content_classes.itemSelectionChanged.connect(self.update_controls)
            self.resize(820, 650)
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
        if self.catalog_key in self.workspace.comms.style_catalogs:
            self.set_catalog(self.workspace.comms.style_catalogs[self.catalog_key])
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
        return self.baseline is not None and (
            self.rows() != self.baseline['styles']
            or self.resource_kind == 'Content'
            and self.content_class_names() != self.baseline.get('contentStyleClasses', [])
        )

    def discard(self):
        return not self.dirty() or QMessageBox.question(
            self, f'Unsaved {self.resource_kind} Styles', 'Discard your unsaved style edits?',
            QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        ) == QMessageBox.StandardButton.Discard

    def reject(self):
        if not self.busy and self.discard():
            super().reject()

    def start(self, action, args, complete, temporary=None, *, group=None):
        self.busy = True
        self.status.setText(action + '…')
        self.update_controls()
        session = ['--session', self.alias] if self.alias else []
        group = group or ('document' if self.resource_kind == 'Document' else 'resource-styles')
        command = [group, *session, *args, '--json',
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
            if self.resource_kind != 'Layout':
                self.versions.setCurrentText(self.baseline['version'])
            return
        version = self.versions.currentData()
        self.baseline = None
        self.tree.clear()
        if self.resource_kind == 'Content':
            self.content_classes.clear()
        catalog_option = [] if self.catalog_key in self.workspace.comms.style_catalogs else ['--catalog']
        if self.resource_kind == 'Layout':
            self.start('Loading layout styles', self.style_args('list') + catalog_option, self.show_resource)
        elif version:
            self.start(f'Loading {self.resource_kind.lower()} styles', self.style_args('list', version), self.show_styles)
        else:
            args = self.style_args('list') + catalog_option + self.class_context_args()
            self.start('Loading versions and styles', args, self.show_resource)

    def class_context_args(self):
        options = (('--layout', self.parent_layout), ('--document', self.parent_document),
                   ('--effective-date', self.effective_date))
        return [part for option, value in options if value for part in (option, value)]

    def style_args(self, operation, version=None):
        if self.resource_kind == 'Document':
            args = ['styles' if operation == 'list' else 'set-styles', self.document]
        else:
            args = [operation, self.resource_kind.lower(), self.document]
        return args + ([version] if version else [])

    def show_resource(self, result):
        document = result.get('resource') or result['document']
        self.document = document['uuid']
        name = document.get('shortName')
        if name and name.casefold() != self.document.casefold():
            self.setWindowTitle(f'{self.resource_kind} Styles — {name}')
        if 'catalog' in result:
            self.cache_catalog(result)
        if self.resource_kind == 'Content':
            self.set_class_suggestions(result)
        if self.resource_kind == 'Layout':
            self.show_styles(result)
            return
        self.versions.clear()
        self.versions.addItem('Choose a version…')
        for row in result['versions']:
            self.versions.addItem(row['shortName'], row['shortName'])
        preferred = self.versions.findData(self.preferred_version)
        self.preferred_version = ''
        if preferred > 0:
            self.versions.setCurrentIndex(preferred)
            self.load_selection()
        else:
            kind = self.resource_kind.lower()
            self.status.setText(f'Choose a {kind} version.' if result['versions'] else f'This {kind} has no versions.')

    def refresh_catalog(self):
        args = ['catalog'] + self.class_context_args()
        self.start('Refreshing available styles', args, self.catalog_refreshed, group='resource-styles')

    def catalog_refreshed(self, result):
        self.cache_catalog(result)
        if self.resource_kind == 'Content' and ('layoutStyleClasses' in result or 'documentStyleClasses' in result):
            self.set_class_suggestions(result, self.content_class_input.currentText())
        self.status.setText(f'Refreshed the catalog. {len(self.catalog)} available styles.')

    def set_class_suggestions(self, result, text=''):
        classes = dict.fromkeys(result.get('layoutStyleClasses', []) + result.get('documentStyleClasses', []))
        with QSignalBlocker(self.content_class_input):
            self.content_class_input.clear()
            self.content_class_input.addItems(list(classes))
            self.content_class_input.setCurrentIndex(-1)
            self.content_class_input.setEditText(text)

    def cache_catalog(self, result):
        catalog = {row['uuid']: row['shortName'] for row in result['catalog']}
        self.workspace.comms.style_catalogs[self.catalog_key] = catalog
        self.set_catalog(catalog)

    def set_catalog(self, catalog):
        self.catalog = catalog
        selected = self.picked_style()
        with QSignalBlocker(self.picker):
            self.picker.clear()
            for uuid, name in catalog.items():
                item = QListWidgetItem(name, self.picker)
                item.setData(Qt.ItemDataRole.UserRole, uuid)
                if uuid == selected:
                    self.picker.setCurrentItem(item)
        self.filter_styles(self.style_filter.text())
        for index, row in enumerate(self.rows()):
            self.tree.topLevelItem(index).setText(0, row.get('shortName') or catalog.get(row['styleUuid'], row['styleUuid']))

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
        if self.resource_kind == 'Content':
            self.content_classes.clear()
            self.content_classes.addItems(result.get('contentStyleClasses', []))
            self.content_class_input.setCurrentIndex(-1)
            self.content_class_input.clearEditText()
        self.baseline = result
        target = f' on version {result["version"]}' if result.get('version') else ''
        self.status.setText(f'{self.association_summary(result)}{target}.')

    def association_summary(self, result):
        count = len(result['styles'])
        associations = 'association' if count == 1 else 'associations'
        if self.resource_kind != 'Content':
            return f'{count} style {associations}'
        classes = len(result.get('contentStyleClasses', []))
        references = 'reference' if classes == 1 else 'references'
        return f'{count} direct style {associations} and {classes} style class {references}'

    def content_class_names(self):
        return [self.content_classes.item(index).text() for index in range(self.content_classes.count())]

    def add_content_class(self):
        name = self.content_class_input.currentText().strip()
        if name and name not in self.content_class_names():
            self.content_classes.addItem(name)
            self.content_class_input.setCurrentIndex(-1)
            self.content_class_input.clearEditText()
            self.update_controls()

    def remove_content_class(self):
        self.content_classes.takeItem(self.content_classes.currentRow())
        self.update_controls()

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
        self.refresh_styles_button.setEnabled(not self.busy)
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
        if self.resource_kind == 'Content':
            name = self.content_class_input.currentText().strip()
            self.content_class_input.setEnabled(ready)
            self.content_classes.setEnabled(ready)
            self.add_class_button.setEnabled(ready and bool(name) and name not in self.content_class_names())
            self.remove_class_button.setEnabled(ready and bool(self.content_classes.selectedItems()))
        self.save_button.setEnabled(ready and bool(self.config_id) and self.dirty())

    def save(self):
        data = {key: self.baseline[key] for key in ('versionUuid', 'revision')}
        data['styles'] = self.rows()
        if self.resource_kind == 'Content':
            data['contentStyleClasses'] = self.content_class_names()
        try:
            temporary = tempfile.TemporaryDirectory(prefix='atool-document-styles-')
            path = Path(temporary.name) / 'styles.json'
            path.write_text(json.dumps(data), encoding='utf-8')
        except OSError as error:
            self.status.setText(str(error))
            return
        self.start(f'Saving {self.resource_kind.lower()} styles',
                   self.style_args('save', self.baseline.get('version')) + ['--config-id', self.config_id, '--file', str(path)],
                   self.saved, temporary)

    def saved(self, result):
        self.show_styles(result)
        target = f' on version {result["version"]}' if result.get('version') else ''
        if self.resource_kind == 'Content':
            self.status.setText(f'Saved {self.association_summary(result)}{target} under {self.config_label}.')
        else:
            self.status.setText(f'Saved styles{target} under {self.config_label}.')
