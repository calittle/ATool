"""Conversion, generated sample input, and cached layout resolution dialogs."""
from __future__ import annotations

import copy
import json
import re
import tempfile
from datetime import date, datetime
from os import utime
from os.path import expanduser
from pathlib import Path
from xml.etree import ElementTree

from PySide6.QtCore import QThread, QTimer, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QApplication, QComboBox, QDateEdit, QDialog, QFileDialog, QFormLayout, QHBoxLayout,
                              QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox, QSplitter,
                              QTreeWidget, QTreeWidgetItem, QVBoxLayout)
from atool_core.conversion import has_bill_named_outputs
from atool_core.layout_resolver import LayoutResolver, format_report
from .sample_data import SampleBuilder
from .grids import configure_grid
from .resource_actions import RESOURCE_TYPES
from .comms_login import saved_login_targets
from .migration_login import MigrationLoginDialog, selected_password_login


def xml_bill_ids(path):
    result, seen = [], set()
    try:
        for _, element in ElementTree.iterparse(path, events=('end',)):
            if str(element.tag).rsplit('}', 1)[-1] == 'billId':
                value = (element.text or '').strip()
                if value and value not in seen:
                    result.append(value)
                    seen.add(value)
            element.clear()
    except ElementTree.ParseError:
        return []
    return result


def conversion_args(settings, xml_path, reroot='', bill_id='', *, allow_directory=True):
    path_text = str(xml_path)
    xml_path = Path(expanduser(path_text)).absolute()
    is_batch = bool(path_text.strip()) and allow_directory and xml_path.is_dir()
    if not is_batch and not xml_path.is_file():
        target = 'XML file or folder' if allow_directory else 'XML file'
        raise ValueError(f'Select an existing {target}.')
    output = xml_path if is_batch else xml_path.with_suffix('.json')
    args = ['convertxml', '--input', str(xml_path), '--output', str(output), '--append-bill-id',
            '--timeout', str(settings.timeout_ms)]
    if reroot.strip():
        args += ['--reroot', reroot.strip()]
    if not is_batch and bill_id.strip() and bill_id.strip().casefold() != 'all':
        args += ['--extract', bill_id.strip() if '=' in bill_id else f'billId={bill_id.strip()}']
    if settings.get('use_static_xsd_conversion', False):
        xsd = Path(str(settings.get('static_xsd_path', '') or '')).expanduser()
        if not xsd.is_file():
            raise ValueError('Local XSD conversion is enabled, but the configured XSD file does not exist. Update User Settings.')
        args += ['--xsd', str(xsd)]
    return args


def converted_paths(stdout, output, *, is_batch=False, include_default=True):
    paths = []
    directory = output if is_batch else output.parent
    for line in stdout.splitlines():
        line = re.sub(r'\x1b\[[0-9;]*m', '', line)
        match = re.search(r'Converted XML to JSON(?:\s+\[.*?\])?:\s+(.+\.json)\s*$', line)
        if match:
            candidate = Path(match.group(1).strip()).expanduser()
            paths.append(candidate if candidate.is_absolute() else directory / candidate)
    if not paths and not is_batch and include_default:
        paths.append(output)
    return list(dict.fromkeys(paths))


class LocalJob(QThread):
    completed = Signal(object, str)

    def __init__(self, operation, parent=None):
        super().__init__(parent)
        self.operation = operation

    def run(self):
        try:
            result = self.operation()
            self.completed.emit(result, '')
        except Exception as error:
            self.completed.emit(None, str(error))


class XmlConversionDialog(QDialog):
    def __init__(self, workspace, map_after=False, *, sources=(), on_converted=None, parent=None):
        super().__init__(parent or workspace)
        self.workspace, self.map_after, self.job = workspace, map_after, None
        self.sources = tuple(Path(source) for source in sources)
        self.on_converted = on_converted
        self.source_session = workspace.session
        self.setWindowTitle('Convert and Map' if map_after else 'Convert XML')
        self.resize(700, 340)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.xml, self.reroot = QLineEdit(), QLineEdit()
        self.bill = QComboBox()
        self.bill.setEditable(True)
        self.bill.setMinimumContentsLength(20)
        self.bill.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.bill.addItem('All')
        row = QHBoxLayout()
        if self.sources:
            form.addRow('XML Files', QLabel(f'{len(self.sources)} selected'))
        else:
            row.addWidget(self.xml, 1)
            browse = QPushButton('Browse…')
            browse.clicked.connect(self.browse)
            row.addWidget(browse)
            if not map_after:
                folder = QPushButton('Select Folder…')
                folder.clicked.connect(lambda: self.browse(select_directory=True))
                row.addWidget(folder)
            form.addRow('XML File' if map_after else 'XML File or Folder', row)
        form.addRow('Reroot (auto)', self.reroot)
        if not self.sources:
            form.addRow('Bill ID', self.bill)
        self.login_targets, current = saved_login_targets()
        self.session_alias = QComboBox()
        self.session_alias.setEditable(True)
        self.session_alias.addItems(sorted(self.login_targets))
        self.session_alias.setCurrentText(str(workspace.comms.settings.get('session_alias') or current or ''))
        login_row=QHBoxLayout()
        login_row.addWidget(self.session_alias,1)
        self.password_login_button=QPushButton('Password Login…')
        self.password_login_button.setEnabled(not workspace.comms.settings.get('use_static_xsd_conversion', False))
        self.password_login_button.clicked.connect(self.configure_password_login)
        login_row.addWidget(self.password_login_button)
        form.addRow('Comms session', login_row)
        self.login_info = QLabel()
        self.login_info.setTextFormat(Qt.TextFormat.PlainText)
        self.login_info.setWordWrap(True)
        form.addRow(self.login_info)
        self.session_alias.currentTextChanged.connect(self.update_login_info)
        self.update_login_info()
        layout.addLayout(form)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        layout.addWidget(self.log, 1)
        buttons = QHBoxLayout()
        self.run_button = QPushButton('Convert and Map' if map_after else 'Convert')
        self.cancel_button = QPushButton('Cancel Conversion')
        self.cancel_button.setEnabled(False)
        for button in (self.run_button, self.cancel_button):
            buttons.addWidget(button)
        if self.sources:
            close = QPushButton('Close')
            close.clicked.connect(self.reject)
            buttons.addWidget(close)
        layout.addLayout(buttons)
        self.run_button.clicked.connect(self.run_conversion)
        self.cancel_button.clicked.connect(lambda: self.job.cancel() if self.job else None)
        self.xml.textChanged.connect(self.update_bill_availability)
        self.xml.editingFinished.connect(self.refresh_bill_ids)
        self.finished.connect(lambda: self.job.cancel() if self.job and not self.job.done else None)

    def update_login_info(self):
        alias = self.session_alias.currentText().strip()
        target = self.login_targets.get(alias, {})
        local = self.workspace.comms.settings.get('use_static_xsd_conversion', False)
        self.password_login_button.setEnabled(not local)
        if local:
            text = 'Local XSD conversion does not require a Comms login.'
        elif target.get('authType') == 'sso':
            text = 'This session uses SSO. Use a separate Password Login for Oracle-hosted conversion.'
        elif target:
            text = 'This session uses password login for Oracle-hosted conversion.'
        else:
            text = 'Select a Comms environment. Use Password Login to enter or reuse conversion credentials.'
        if not local:
            try:
                login = selected_password_login(self.workspace.comms, alias)
                if login is not None:
                    text = f"Separate password login for conversion and migration: {login['username']}."
            except ValueError:
                text = 'Use Password Login to enter or repair the separate password credentials for this environment.'
        self.login_info.setText(text)

    def configure_password_login(self):
        alias=self.session_alias.currentText().strip()
        if not alias:
            self.status.setText('Select a Comms environment before configuring its password login.')
            return False
        target=self.login_targets.get(alias,{})
        dialog=MigrationLoginDialog(self.workspace,alias,source_uses_sso=target.get('authType')=='sso',purpose='conversion')
        accepted=dialog.exec()==QDialog.DialogCode.Accepted
        self.update_login_info()
        if accepted:
            self.status.setText('Password login selected for XML conversion.' if dialog.credentials is not None else 'Using the normal password session for XML conversion.')
        return accepted

    def reject(self):
        if self.sources and self.job and not self.job.done:
            self.job.cancel()
            return
        super().reject()

    def browse(self, *, initial=False, select_directory=False):
        settings = self.workspace.settings
        directory = settings.value('lastConversionDirectory', '') or settings.value('lastMappingDirectory', '')
        if not directory:
            previous = settings.value('lastDataFile', '')
            directory = str(Path(previous).expanduser().parent) if previous else ''
        if select_directory:
            selected = QFileDialog.getExistingDirectory(self, 'Select XML Folder', directory)
        else:
            selected, _ = QFileDialog.getOpenFileName(self, 'Select XML File', directory, 'XML (*.xml *.XML);;All Files (*)')
        if selected:
            path = Path(selected).resolve()
            settings.setValue('lastConversionDirectory', str(path if select_directory else path.parent))
            self.xml.setText(selected)
            self.refresh_bill_ids()
        elif initial:
            self.reject()

    def update_bill_availability(self, text):
        is_directory = bool(text.strip()) and Path(expanduser(text)).is_dir()
        if is_directory:
            self.bill.clear()
            self.bill.addItem('All')
        self.bill.setEnabled(not is_directory)

    def refresh_bill_ids(self):
        try:
            path = Path(expanduser(self.xml.text()))
            values = xml_bill_ids(path) if path.is_file() else []
        except OSError as error:
            self.status.setText(str(error))
            return
        self.bill.clear()
        self.bill.addItems(['All', *values])
        if len(values) == 1:
            self.bill.setCurrentIndex(1)

    def run_conversion(self):
        private_input=None
        try:
            input_path = next((path for path in self.sources if path.is_file()), '') if self.sources else self.xml.text()
            args = conversion_args(self.workspace.comms.settings, input_path, self.reroot.text(),
                                   self.bill.currentText(), allow_directory=not (self.map_after or self.sources))
            alias = self.session_alias.currentText().strip()
            if alias:
                args += ['--session', alias]
            if '--xsd' not in args:
                try:
                    private_input=selected_password_login(self.workspace.comms,alias)
                except ValueError:
                    if not self.configure_password_login():
                        return
                    private_input=selected_password_login(self.workspace.comms,alias)
                if private_input is None and self.login_targets.get(alias,{}).get('authType')=='sso':
                    if not self.configure_password_login():
                        return
                    private_input=selected_password_login(self.workspace.comms,alias)
                    if private_input is None:
                        raise ValueError('Oracle-hosted conversion requires a separate password login for this SSO environment.')
                if private_input is None and self.login_targets.get(alias,{}).get('authType')=='password':
                    # Let the private bridge import a legacy encrypted CLI login;
                    # the converter must never select unrelated environment credentials.
                    private_input={}
                if private_input is not None:
                    args.append('--atool-password-login')
        except ValueError as error:
            self.status.setText(str(error))
            return
        output = Path(args[args.index('--output') + 1])
        source = Path(args[args.index('--input') + 1])
        is_batch = source.is_dir()
        if not is_batch and self.bill.currentText().casefold() == 'all' and self.bill.count() > 2:
            if QMessageBox.question(self, self.windowTitle(), f'File contains {self.bill.count() - 1} Bill IDs. Convert all?') != QMessageBox.StandardButton.Yes:
                return
        overwrite = ''
        if not self.sources:
            if is_batch and any(path.suffix.casefold() == '.json' for path in output.rglob('*') if path.is_file()):
                overwrite = f'Conversion may overwrite matching JSON files in {output} and its subfolders. Continue?'
            elif not is_batch and (output.is_file() or has_bill_named_outputs(output)):
                overwrite = f'Conversion may overwrite matching JSON files for {source.name}. Continue?'
        if overwrite and QMessageBox.question(self, self.windowTitle(), overwrite) != QMessageBox.StandardButton.Yes:
            return
        self.workspace.settings.setValue('lastConversionDirectory', str(source.resolve() if is_batch else source.resolve().parent))
        self.run_button.setEnabled(False)
        self.password_login_button.setEnabled(False)
        self.session_alias.setEnabled(False)
        self.cancel_button.setEnabled(True)
        self.status.setText('Converting XML…')
        self.log.clear()
        private_options={'private_input':private_input} if private_input is not None else {}
        if self.sources:
            self.convert_selected(args, private_options)
            return
        self.job = self.workspace.comms.submit(
            args, lambda result: self.conversion_finished(result, output, is_batch=is_batch), **private_options)
        self.job.output.connect(self.log.insertPlainText)

    def convert_selected(self, args, private_options):
        input_index, output_index = args.index('--input') + 1, args.index('--output') + 1
        pending = iter(enumerate(self.sources, 1))
        generated, converted, errors = [], [], []

        def advance(cancelled=False):
            for index, source in pending:
                if cancelled:
                    break
                try:
                    timestamp = source.stat()
                    folder = Path(tempfile.mkdtemp(prefix='Converted JSON-', dir=source.parent))
                    output = folder / source.with_suffix('.json').name
                except OSError as error:
                    errors.append(f'{source}: {error}')
                    continue
                command = list(args)
                command[input_index], command[output_index] = str(source), str(output)
                self.status.setText(f'Converting {index} of {len(self.sources)} · {source.name}')
                self.job = self.workspace.comms.submit(command,
                    lambda result: finished(result, source, output, timestamp), **private_options)
                self.job.output.connect(self.log.insertPlainText)
                return
            self.cancel_button.setEnabled(False)
            self.on_converted(converted, generated, errors, cancelled)
            if errors and not cancelled:
                self.log.appendPlainText('\n'.join(errors))
                self.status.setText(f'Generated {len(generated)} JSON files. See the log for conversion errors.')
            elif self.isVisible():
                self.accept()

        def finished(result, source, output, timestamp):
            paths = [path for path in converted_paths(result.stdout, output, include_default=result.successful)
                     if path.is_file()]
            for path in paths:
                try:
                    utime(path, ns=(timestamp.st_atime_ns, timestamp.st_mtime_ns))
                except OSError as error:
                    errors.append(f'{path}: Could not preserve the XML file date: {error}')
            generated.extend(paths)
            if result.successful and paths:
                converted.append(source)
            elif not result.cancelled:
                errors.append(f'{source}: {result.message if not result.successful else "No JSON file was generated."}')
            advance(result.cancelled)

        advance()

    def conversion_finished(self, result, output, *, is_batch=False):
        self.run_button.setEnabled(True)
        self.password_login_button.setEnabled(not self.workspace.comms.settings.get('use_static_xsd_conversion',False))
        self.session_alias.setEnabled(True)
        self.cancel_button.setEnabled(False)
        if not result.successful:
            self.status.setText(result.message)
            return
        paths = [path for path in converted_paths(result.stdout, output, is_batch=is_batch) if path.is_file()]
        if not paths:
            self.status.setText('Conversion completed, but no generated JSON file was found.')
            return
        self.status.setText('Converted files:\n' + '\n'.join(str(path) for path in paths))
        if self.map_after:
            if self.workspace.session is not self.source_session:
                self.status.setText('Conversion completed. The open package changed; map the generated JSON from the Data menu.')
                return
            if self.workspace.job is not None:
                self.status.setText('Conversion completed. A mapping run is already active; map the generated JSON when it finishes.')
                return
            self.run_button.setEnabled(False)
            self.status.setText('Mapping converted JSON…')
            if not self.workspace.map_file(paths[0], on_complete=self.mapping_finished):
                self.run_button.setEnabled(True)
                self.status.setText('Conversion completed, but mapping could not start. Map the generated JSON from the Data menu.')
        else:
            self.accept()

    def mapping_finished(self, session, error):
        self.run_button.setEnabled(True)
        if error:
            self.status.setText('Mapping failed: ' + error)
        else:
            self.accept()


class SampleDialog(QDialog):
    def __init__(self, workspace, document, payload, report):
        super().__init__(workspace)
        self.setWindowTitle(f"Sample Input — {document['name']}")
        self.resize(860, 640)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel('Generation Report'))
        self.report = QPlainTextEdit('\n'.join(report))
        self.report.setReadOnly(True)
        self.report.setMaximumHeight(150)
        layout.addWidget(self.report)
        layout.addWidget(QLabel('Generated JSON'))
        self.json = QPlainTextEdit(json.dumps(payload, ensure_ascii=False, indent=2))
        layout.addWidget(self.json, 1)
        row = QHBoxLayout()
        save = QPushButton('Save As…')
        save.clicked.connect(self.save)
        row.addStretch()
        row.addWidget(save)
        layout.addLayout(row)
        self.default_name = re.sub(r'[^A-Za-z0-9]+', '_', document['name']).strip('_').lower() + '_sample_input.json'

    def save(self):
        path, _ = QFileDialog.getSaveFileName(self, 'Save Generated Sample Input', self.default_name, 'JSON (*.json);;All Files (*)')
        if path:
            try:
                Path(path).write_text(self.json.toPlainText(), encoding='utf-8')
            except OSError as error:
                QMessageBox.critical(self, 'Save Error', str(error))


class ResolveDialog(QDialog):
    def __init__(self, workspace):
        super().__init__(workspace)
        self.workspace = workspace
        session = workspace.session
        self.session = session
        self.document = copy.deepcopy(workspace.selected_record('documents'))
        self.package = session.name
        self.result, self.job = None, None
        self.refresh_job = None
        self.closed = False
        self.refreshed_item = None
        self.setWindowTitle(f"Resolve Layout — {self.document['name']}")
        self.resize(930, 680)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"Package: {self.package}    Document: {self.document['name']}"))
        form = QFormLayout()
        self.cache = QLineEdit(str(workspace.comms.settings.get('comms_cache_dir', '') or ''))
        row = QHBoxLayout()
        row.addWidget(self.cache)
        browse = QPushButton('Browse…')
        browse.clicked.connect(self.browse)
        row.addWidget(browse)
        form.addRow('Comms cache', row)
        self.date = QDateEdit()
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat('yyyy-MM-dd')
        from PySide6.QtCore import QDate
        self.date.setDate(QDate.currentDate())
        form.addRow('Effective date', self.date)
        self.page, self.grid_page = QSpinBox(), QSpinBox()
        for widget in (self.page, self.grid_page):
            widget.setRange(1, 2147483647)
            widget.setValue(1)
        form.addRow('PackagePageNum', self.page)
        form.addRow('GRIDPAGENUMBER', self.grid_page)
        row = QHBoxLayout()
        self.layout_picker = QComboBox()
        self.layout_picker.setEditable(True)
        refresh = QPushButton('Refresh')
        refresh.clicked.connect(self.refresh_layouts)
        row.addWidget(self.layout_picker)
        row.addWidget(refresh)
        form.addRow('Layout', row)
        layout.addLayout(form)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        tree_controls = QHBoxLayout()
        collapse, expand = QPushButton('Collapse All'), QPushButton('Expand All')
        tree_controls.addWidget(collapse)
        tree_controls.addWidget(expand)
        self.refresh_item_button = QPushButton('Refresh Item')
        self.refresh_item_button.setEnabled(False)
        self.refresh_item_button.clicked.connect(self.refresh_item)
        tree_controls.addWidget(self.refresh_item_button)
        self.copy_item_name_button = QPushButton('Copy Item Name')
        self.copy_item_name_button.setEnabled(False)
        self.copy_item_name_button.clicked.connect(self.copy_item_name)
        tree_controls.addWidget(self.copy_item_name_button)
        self.copy_item_name_timer = QTimer(self)
        self.copy_item_name_timer.setSingleShot(True)
        self.copy_item_name_timer.setInterval(1500)
        self.copy_item_name_timer.timeout.connect(self.reset_copy_item_name)
        tree_controls.addStretch()
        layout.addLayout(tree_controls)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(['Layout / Content', 'Kind', 'Match', 'Resolved value'])
        configure_grid(self.tree)
        for column, width in enumerate((320, 100, 65, 220)):
            self.tree.setColumnWidth(column, width)
        self.tree.setAlternatingRowColors(True)
        self.tree.currentItemChanged.connect(self.show_resolved_node)
        self.tree.itemSelectionChanged.connect(self.update_refresh_item)
        self.tree.itemSelectionChanged.connect(self.update_copy_item_name)
        collapse.clicked.connect(self.tree.collapseAll)
        expand.clicked.connect(self.tree.expandAll)
        self.report = QPlainTextEdit()
        self.report.setReadOnly(True)
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.addWidget(self.tree)
        splitter.addWidget(self.report)
        splitter.setSizes([400, 120])
        layout.addWidget(splitter, 1)
        row = QHBoxLayout()
        self.run_button, self.save_button = QPushButton('Resolve'), QPushButton('Save…')
        self.save_button.setEnabled(False)
        self.run_button.clicked.connect(self.resolve)
        self.save_button.clicked.connect(self.save)
        row.addStretch()
        for button in (self.run_button, self.save_button):
            row.addWidget(button)
        layout.addLayout(row)
        self.date.dateChanged.connect(self.refresh_layouts)
        self.cache.editingFinished.connect(self.refresh_layouts)
        self.finished.connect(self.close_refresh)
        self.refresh_layouts()

    def selected_resource(self):
        selected = self.tree.selectedItems()
        node = selected[0].data(0, Qt.ItemDataRole.UserRole) if len(selected) == 1 else None
        if isinstance(node, dict) and node.get('kind') in ('document', 'layout', 'content') and node.get('name'):
            return node['kind'], node['name']
        return None

    def update_refresh_item(self):
        self.refresh_item_button.setEnabled(bool(self.selected_resource()) and self.refresh_job is None and self.job is None)

    def reset_copy_item_name(self):
        self.copy_item_name_timer.stop()
        self.copy_item_name_button.setText('Copy Item Name')

    def update_copy_item_name(self):
        self.reset_copy_item_name()
        selected = self.tree.selectedItems()
        self.copy_item_name_button.setEnabled(len(selected) == 1 and bool(selected[0].text(0)))

    def copy_item_name(self):
        selected = self.tree.selectedItems()
        if len(selected) != 1 or not selected[0].text(0):
            return
        QApplication.clipboard().setText(selected[0].text(0))
        self.copy_item_name_button.setText('Copied')
        self.copy_item_name_timer.start()

    def close_refresh(self):
        self.closed = True
        if self.refresh_job is not None and not self.refresh_job.done:
            self.refresh_job.cancel()

    def refresh_item(self):
        resource = self.selected_resource()
        if resource is None or self.refresh_job is not None or self.job is not None:
            return
        kind, name = resource
        cache = Path(self.cache.text().strip()).expanduser()
        if not self.cache.text().strip() or not cache.is_dir():
            self.status.setText('Choose a valid Comms cache directory.')
            return
        spec = next(row for row in RESOURCE_TYPES if row[0].casefold() == kind)
        self.status.setText(f'Refreshing {kind} {name}…')
        self.run_button.setEnabled(False)
        self.refresh_item_button.setEnabled(False)
        self.refresh_job = self.workspace.comms.submit(
            [spec[1], name, '--output', str(cache / spec[3])],
            lambda result: self.item_refreshed(result, resource), channel='resources')

    def item_refreshed(self, result, resource):
        self.refresh_job = None
        if self.closed:
            return
        self.run_button.setEnabled(True)
        self.update_refresh_item()
        if not result.successful:
            self.status.setText(result.message)
            return
        self.refreshed_item = resource
        self.refresh_layouts()
        self.resolve()

    def browse(self):
        path = QFileDialog.getExistingDirectory(self, 'Choose Comms Cache Directory', self.cache.text())
        if path:
            self.cache.setText(path)
            self.refresh_layouts()

    def resolver(self):
        if self.workspace.session is not self.session:
            raise ValueError('The open package has changed. Reopen Resolve for the current package.')
        if not self.cache.text().strip() or not Path(self.cache.text()).expanduser().is_dir():
            raise ValueError('Choose a valid Comms cache directory.')
        self.workspace.flush_properties()
        # Capture the current edits on the UI thread before starting background work.
        template = copy.deepcopy(self.session.payload)
        data = copy.deepcopy(self.session.data)
        return LayoutResolver(Path(self.cache.text()).expanduser(), self.package, self.document['name'], data,
                              effective_date=self.date.date().toString('yyyy-MM-dd'),
                              system_fields={'PackagePageNum': self.page.value(), 'GRIDPAGENUMBER': self.grid_page.value()},
                              assembly_template=template,
                              bare_paths_require_match=self.session.bare_paths_require_match)

    def refresh_layouts(self, *_):
        try:
            version, names = self.resolver().available_layouts()
            previous = self.layout_picker.currentText()
            self.layout_picker.clear()
            self.layout_picker.addItems(names)
            if previous in names:
                self.layout_picker.setCurrentText(previous)
            self.status.setText(f'{len(names)} layouts from cached version {version}.')
        except (OSError, ValueError, StopIteration) as error:
            self.status.setText(f'Layout choices unavailable: {error}')

    def resolve(self):
        if self.refresh_job is not None or (self.job and self.job.isRunning()):
            return
        try:
            resolver = self.resolver()
            name = self.layout_picker.currentText().strip()
            if not name:
                raise ValueError('Choose a layout.')
        except (ValueError, OSError) as error:
            self.status.setText(str(error))
            return
        self.run_button.setEnabled(False)
        self.save_button.setEnabled(False)
        self.result = None
        self.tree.clear()
        self.report.clear()
        self.status.setText(f'Resolving {name}…')
        self.job = self.workspace.run_local_job(lambda: resolver.resolve(name), self.resolved)
        self.update_refresh_item()

    def resolved(self, result, error):
        self.job = None
        if self.closed:
            return
        self.run_button.setEnabled(True)
        if error:
            self.status.setText(error)
            return
        self.result = result
        self.tree.clear()
        refreshed = None
        def add_node(node, parent=None):
            nonlocal refreshed
            kind = node.get('kind', 'condition' if 'expression' in node else 'item')
            name = str(node.get('name') or node.get('target') or node.get('expression') or node.get('raw') or kind)
            passed = node.get('passed')
            match = 'PASS' if passed is True else 'FAIL' if passed is False else 'Unknown'
            value = str(node.get('rendered', ''))
            if not value and 'values' in node:
                value = json.dumps(node['values'], ensure_ascii=False)
            item = QTreeWidgetItem([name, kind.title(), match, ' '.join(value.split())])
            item.setData(0, Qt.ItemDataRole.UserRole, node)
            if refreshed is None and (kind, node.get('name')) == self.refreshed_item:
                refreshed = item
            for column in range(4):
                item.setToolTip(column, value if column == 3 else str(node.get('warning') or node.get('path') or item.text(column)))
                if passed is not None:
                    item.setForeground(column, QColor('#0057d9' if passed else '#c52323'))
            if parent is None:
                self.tree.addTopLevelItem(item)
            else:
                parent.addChild(item)
            for child in [*node.get('children', []), *node.get('parts', [])]:
                add_node(child, item)
            return item
        document = {key: value for key, value in result.items() if key not in ('layout', 'warnings')}
        document.update(kind='document', name=result['document'], passed=result['document_triggered'], children=[result['layout']])
        root = add_node(document)
        if result.get('warnings'):
            add_node(dict(kind='warnings', name='Warnings', children=[dict(kind='warning', name=warning, warning=warning) for warning in result['warnings']]))
        self.tree.expandToDepth(1)
        self.tree.setCurrentItem(refreshed if refreshed is not None else root)
        self.refreshed_item = None
        self.save_button.setEnabled(True)
        self.status.setText(f"Resolved; {len(result.get('warnings', []))} warnings.")

    def show_resolved_node(self, item, previous=None):
        node = item.data(0, Qt.ItemDataRole.UserRole) if item else None
        self.report.setPlainText(json.dumps({key: value for key, value in node.items() if key not in ('children', 'parts')}, ensure_ascii=False, indent=2) if node else '')

    def save(self):
        if self.result is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, 'Save Layout Resolution', '', 'Text report (*.txt);;JSON evidence (*.json);;All Files (*)')
        if path:
            output = json.dumps(self.result, ensure_ascii=False, indent=2) + '\n' if Path(path).suffix.lower() == '.json' else format_report(self.result)
            try:
                Path(path).write_text(output, encoding='utf-8')
                self.status.setText(f'Saved {Path(path).name}.')
            except OSError as error:
                self.status.setText(str(error))


class DataMenuActions:
    def install_data_actions(self, menu):
        self.local_jobs = []
        self.identify_action = self.action('Identify Files…', self.identify_files)
        self.convert_action = self.action('Convert…', self.convert_xml)
        self.convert_map_action = self.action('Convert and Map…', lambda: self.convert_xml(map_after=True), 'Ctrl+Shift+M')
        self.generate_action = self.action('Generate Sample…', self.generate_sample)
        self.resolve_action = self.action('Resolve…', self.resolve_layout)
        menu.addActions([self.convert_action, self.convert_map_action])
        menu.addSeparator()
        menu.addActions([self.generate_action, self.resolve_action, self.identify_action])
        self.documents.selected.connect(self.update_data_actions)
        self.comms.changed.connect(self.update_data_actions)

    def update_data_actions(self, *_):
        record = self.selected_record('documents')
        available = self.session is not None and not self.package_busy()
        self.convert_map_action.setEnabled(available)
        self.generate_action.setEnabled(available and bool(record and record.get('in_at')))
        self.resolve_action.setEnabled(available and self.session.mapped and bool(record and record.get('in_at')))

    def identify_files(self):
        from .file_identifier_dialog import FileIdentifierDialog
        if getattr(self, 'identifier_dialog', None) and self.identifier_dialog.isVisible():
            self.identifier_dialog.raise_()
            self.identifier_dialog.activateWindow()
            return
        self.identifier_dialog = FileIdentifierDialog(self)
        self.identifier_dialog.show()

    def convert_xml(self, *, map_after=False):
        dialog = XmlConversionDialog(self, map_after)
        self.conversion_dialog = dialog
        dialog.show()
        if map_after:
            QTimer.singleShot(0, lambda: dialog.browse(initial=True) if dialog.isVisible() else None)

    def generate_sample(self):
        record = self.selected_record('documents')
        if not record or not record.get('in_at'):
            return
        self.flush_properties()
        record = self.selected_record('documents')
        fields = [{'path': row['path'], 'name': row['name'], 'descr': row['descr']} for row in self.session.fields]
        builder = SampleBuilder()
        condition = builder._resolve_clause_expression_text_from_entries(self.session.clauses, record['condition'])
        payload, report = builder._generate_sample_input_payload(condition, fields)
        dialog = SampleDialog(self, record, payload, report)
        self.sample_dialog = dialog
        dialog.show()

    def resolve_layout(self):
        if self.session and self.session.mapped and self.selected_record('documents'):
            dialog = ResolveDialog(self)
            self.resolve_dialog = dialog
            dialog.show()

    def run_local_job(self, operation, callback):
        job = LocalJob(operation, self)
        self.local_jobs.append(job)
        job.completed.connect(callback)
        def finished():
            self.local_jobs.remove(job)
            job.deleteLater()
            if self.close_pending and not self.local_jobs:
                self.close()
        job.finished.connect(finished)
        job.start()
        return job
