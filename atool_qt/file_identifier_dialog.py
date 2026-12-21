"""Independent mixed-fileset identification, profile setup and rename preview."""
from __future__ import annotations

import copy
import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QDialogButtonBox,
                              QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                              QMessageBox, QPlainTextEdit, QPushButton, QTableWidget,
                              QTableWidgetItem, QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from .file_identifier import apply_plan, blank_profile, plan_files, validate_profiles
from .data_actions import XmlConversionDialog
from .grids import configure_grid
from .session import read_json

ROLE = Qt.ItemDataRole.UserRole
PROFILE_KEY = 'fileIdentifier/profiles'


class IdentifierProfileDialog(QDialog):
    """Create or edit one profile without package-specific presets."""
    def __init__(self, parent, profile=None, *, cache_dir=''):
        super().__init__(parent)
        self.profile = copy.deepcopy(profile if profile is not None else blank_profile())
        self.cache_dir = cache_dir
        self.setWindowTitle('Edit Profile' if profile is not None else 'Add Profile')
        self.resize(820, 610)
        layout = QVBoxLayout(self)
        help_text = QLabel('Choose a downloaded AT JSON and configure the identifiers that recognize '
                           'this profile’s input files. Use different recognition conditions for profiles '
                           'that share a package; multiple matches will be flagged for review.')
        help_text.setWordWrap(True)
        layout.addWidget(help_text)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.inputs = {}
        for key, title in [('name', 'Profile name'), ('package', 'Package'),
                           ('clause_source', 'Downloaded AT JSON'),
                           ('recognition', 'Recognition condition'),
                           ('tariff_path', 'Tariff identifier (JSONPath)'),
                           ('language_path', 'Language identifier (JSONPath)'),
                           ('generated_path', 'Generation timestamp (optional JSONPath)'),
                           ('scenario_prefix', 'Scenario clause prefix'),
                           ('static_scenario', 'Fixed scenario (optional)'),
                           ('tariff_label', 'Fixed tariff label (optional)')]:
            control = QLineEdit(self.profile.get(key, ''))
            self.inputs[key] = control
            if key == 'clause_source':
                row = QHBoxLayout()
                row.addWidget(control, 1)
                button = QPushButton('Browse / Locate AT…')
                button.clicked.connect(self.browse_at)
                row.addWidget(button)
                form.addRow(title, row)
            else:
                form.addRow(title, control)
        self.inputs['package'].setText(self.profile.get('package') or self.profile.get('name', ''))
        self.inputs['recognition'].setPlaceholderText('Example: $.invoice empty false')
        self.inputs['tariff_path'].setPlaceholderText('Example: $.invoice.rateSchedule')
        self.inputs['language_path'].setPlaceholderText('Example: $.invoice.language')
        self.inputs['generated_path'].setPlaceholderText('Leave blank to use file modification time')
        self.multiple = QCheckBox('Allow multiple distinct tariffs without a review flag')
        self.multiple.setChecked(self.profile.get('allow_multiple_tariffs', False))
        form.addRow(self.multiple)
        self.fit = QCheckBox('Include E-FIT as a scenario when E-FIT tariff/service data is present')
        self.fit.setChecked(self.profile.get('fit_scenario', False))
        form.addRow(self.fit)
        layout.addLayout(form)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        box.accepted.connect(self.save)
        box.rejected.connect(self.reject)
        layout.addWidget(box)

    def browse_at(self):
        current = self.inputs['clause_source'].text().strip()
        directory = (str(Path(self.cache_dir).expanduser()) if self.cache_dir else
                     str(Path(current).expanduser().parent) if current else
                     str(Path.home() / '.atool' / 'occs-bundles'))
        path, _ = QFileDialog.getOpenFileName(self, 'Locate Downloaded AT JSON', directory,
                                             'AT JSON (*.json *.JSON)')
        if not path:
            return
        try:
            payload = read_json(Path(path))
            if not isinstance(payload, dict) or not isinstance(payload.get('Documents'), list):
                raise ValueError('Choose a downloaded Assembly Template JSON containing Documents.')
        except (ValueError, OSError) as error:
            self.status.setText(str(error))
            return
        self.inputs['clause_source'].setText(path)
        package = str(payload.get('$$Id') or '').strip()
        if package:
            self.inputs['package'].setText(package)
            if not self.inputs['name'].text().strip():
                self.inputs['name'].setText(package)
        self.status.setText('AT selected. Configure the recognition condition and identifiers below.')

    def save(self):
        profile = copy.deepcopy(self.profile)
        profile.update({key: value.text().strip() for key, value in self.inputs.items()})
        profile.update(allow_multiple_tariffs=self.multiple.isChecked(), fit_scenario=self.fit.isChecked())
        try:
            validate_profiles([profile])
            if not profile['package']:
                raise ValueError('Choose or enter a package.')
            if not profile['clause_source'] and not profile['static_scenario']:
                raise ValueError('Choose a downloaded AT JSON or enter a fixed scenario.')
        except ValueError as error:
            self.status.setText(str(error))
            return
        self.profile = profile
        self.accept()


class IdentifierProfilesDialog(QDialog):
    def __init__(self, parent, profiles, *, cache_dir=''):
        super().__init__(parent)
        self.profiles = copy.deepcopy(profiles)
        self.cache_dir = str(Path(cache_dir).expanduser()) if cache_dir.strip() else ''
        self.setWindowTitle('File Identification Profiles')
        self.resize(1100, 520)
        layout = QVBoxLayout(self)
        help_text = QLabel('Each file is tested against every profile. Exactly one must match. '
                           'Add profiles with a package, downloaded AT JSON, and input identifiers. '
                           'Several profiles can use the same package with different recognition conditions.')
        help_text.setWordWrap(True)
        layout.addWidget(help_text)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(['Profile', 'Recognition condition', 'Tariff JSONPath',
                                             'Language JSONPath', 'Downloaded AT JSON', 'Package'])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        layout.addWidget(self.table, 1)
        buttons = QHBoxLayout()
        for title, handler in [('Add Profile…', self.add), ('Edit Profile…', self.edit_profile),
                               ('Remove', self.remove), ('Browse / Locate AT…', self.browse_source),
                               ('Naming Rules…', self.edit_rules)]:
            button = QPushButton(title)
            button.clicked.connect(handler)
            buttons.addWidget(button)
        layout.addLayout(buttons)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        box.accepted.connect(self.save)
        box.rejected.connect(self.reject)
        layout.addWidget(box)
        self.populate()

    def populate(self):
        self.table.setRowCount(len(self.profiles))
        for i, profile in enumerate(self.profiles):
            for j, key in enumerate(('name', 'recognition', 'tariff_path', 'language_path', 'clause_source', 'package')):
                item = QTableWidgetItem(profile.get(key, ''))
                item.setToolTip(item.text())
                self.table.setItem(i, j, item)
        self.table.resizeColumnsToContents()
        if self.profiles:
            self.table.selectRow(0)

    def capture(self):
        for i, profile in enumerate(self.profiles):
            for j, key in enumerate(('name', 'recognition', 'tariff_path', 'language_path', 'clause_source', 'package')):
                profile[key] = self.table.item(i, j).text().strip()

    def add(self):
        self.capture()
        dialog = IdentifierProfileDialog(self, cache_dir=self.cache_dir)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            if any(p['name'].casefold() == dialog.profile['name'].casefold() for p in self.profiles):
                self.status.setText('Profile names must be unique. Choose a different name.')
                return
            self.profiles.append(dialog.profile)
            self.populate()
            self.table.selectRow(len(self.profiles) - 1)

    def edit_profile(self):
        index = self.table.currentRow()
        if index < 0:
            return
        self.capture()
        dialog = IdentifierProfileDialog(self, self.profiles[index], cache_dir=self.cache_dir)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            if any(i != index and p['name'].casefold() == dialog.profile['name'].casefold()
                   for i, p in enumerate(self.profiles)):
                self.status.setText('Profile names must be unique. Choose a different name.')
                return
            self.profiles[index] = dialog.profile
            self.populate()
            self.table.selectRow(index)

    def remove(self):
        index = self.table.currentRow()
        if index >= 0:
            self.capture()
            self.profiles.pop(index)
            self.populate()

    def browse_source(self):
        index = self.table.currentRow()
        if index < 0:
            return
        current = self.table.item(index, 4).text().strip()
        directory = (self.cache_dir or
                     (str(Path(current).expanduser().parent) if current else
                      str(Path.home() / '.atool' / 'occs-bundles')))
        path, _ = QFileDialog.getOpenFileName(self, 'Locate Downloaded AT JSON', directory,
                                             'AT JSON (*.json *.JSON)')
        if path:
            self.table.item(index, 4).setText(path)
            self.table.item(index, 4).setToolTip(path)

    def edit_rules(self):
        index = self.table.currentRow()
        if index < 0:
            return
        self.capture()
        dialog = QDialog(self)
        dialog.setWindowTitle('Profile Naming Rules')
        dialog.resize(760, 620)
        layout = QVBoxLayout(dialog)
        label = QLabel('Edit the profile’s scenario/language aliases, fixed filename labels, optional generation '
                       'timestamp JSONPath, and multiple-tariff policy. Generation timestamps must be ISO 8601. '
                       'An empty generated_path uses local file modification time.')
        label.setWordWrap(True)
        layout.addWidget(label)
        editor = QPlainTextEdit(json.dumps(self.profiles[index], indent=2, ensure_ascii=False))
        layout.addWidget(editor)
        status = QLabel()
        status.setWordWrap(True)
        layout.addWidget(status)
        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        layout.addWidget(box)
        box.rejected.connect(dialog.reject)
        def save():
            try:
                value = json.loads(editor.toPlainText())
                proposed = copy.deepcopy(self.profiles)
                proposed[index] = value
                validate_profiles(proposed)
            except (ValueError, TypeError) as error:
                status.setText(str(error))
                return
            self.profiles[index] = value
            dialog.accept()
        box.accepted.connect(save)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.populate()
            self.table.selectRow(index)

    def save(self):
        try:
            self.capture()
            validate_profiles(self.profiles)
        except (ValueError, TypeError) as error:
            self.status.setText(str(error))
            return
        self.accept()


class FileIdentifierDialog(QDialog):
    def __init__(self, workspace):
        super().__init__(workspace)
        self.workspace = workspace
        self.paths, self.rows = [], []
        self.busy = False
        self.profiles = []
        self.setWindowTitle('Identify Files')
        self.resize(1200, 750)
        layout = QVBoxLayout(self)
        label = QLabel('Convert XML to JSON, then use saved package profiles to identify files and review names. '
                       'Dates use file modification time unless the profile specifies a generation timestamp. '
                       'Review rows start unchecked; unresolved files cannot be renamed.')
        label.setWordWrap(True)
        layout.addWidget(label)
        buttons = QHBoxLayout()
        self.controls = []
        for title, handler in [('Select Files…', self.select_files), ('Select Folder…', self.select_folder),
                               ('Package Profiles…', self.edit_profiles), ('Scan / Preview', self.scan)]:
            button = QPushButton(title)
            button.clicked.connect(handler)
            buttons.addWidget(button)
            self.controls.append(button)
        self.convert_button = QPushButton('Convert XML…')
        self.convert_button.clicked.connect(self.convert_xml)
        self.convert_button.setEnabled(False)
        buttons.insertWidget(2, self.convert_button)
        layout.addLayout(buttons)
        self.deduplicate = QCheckBox('Keep one identical copy; archive duplicates in a backup folder when applied')
        self.deduplicate.setChecked(True)
        self.deduplicate.toggled.connect(self.invalidate)
        layout.addWidget(self.deduplicate)
        self.selection = QLabel('No files selected.')
        self.selection.setTextFormat(Qt.TextFormat.PlainText)
        self.selection.setWordWrap(True)
        self.selection.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.selection)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(['File', 'Package', 'Tariff(s)', 'Scenarios', 'Language', 'Proposed filename', 'Status'])
        self.tree.setRootIsDecorated(False)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        configure_grid(self.tree)
        self.tree.itemDoubleClicked.connect(self.edit_name)
        self.tree.currentItemChanged.connect(self.show_details)
        self.tree.itemChanged.connect(self.name_changed)
        layout.addWidget(self.tree, 1)
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setMaximumHeight(150)
        layout.addWidget(self.details)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        actions = QHBoxLayout()
        self.export_button = QPushButton('Save Preview…')
        self.export_button.clicked.connect(self.export)
        self.apply_button = QPushButton('Apply Selected Renames')
        self.apply_button.clicked.connect(self.apply)
        actions.addWidget(self.export_button)
        actions.addStretch()
        actions.addWidget(self.apply_button)
        layout.addLayout(actions)
        self.apply_button.setEnabled(False)
        self.export_button.setEnabled(False)
        try:
            saved = workspace.settings.value(PROFILE_KEY, '')
            self.profiles = json.loads(saved) if saved else []
            if self.profiles:
                validate_profiles(self.profiles)
            else:
                self.status.setText('Add a package profile to configure detection and naming identifiers.')
        except (ValueError, TypeError) as error:
            self.status.setText('Saved profiles could not be loaded: ' + str(error))
            self.profiles = []

    def invalidate(self, *_):
        self.rows = []
        self.tree.clear()
        for path in self.paths:
            status = 'Ready to convert' if Path(path).suffix.lower() == '.xml' else 'Not scanned'
            item = QTreeWidgetItem([Path(path).name, '', '', '', '', '', status])
            item.setData(0, ROLE + 1, path)
            item.setToolTip(0, path)
            self.tree.addTopLevelItem(item)
        self.tree.resizeColumnToContents(0)
        self.details.clear()
        self.apply_button.setEnabled(False)
        self.export_button.setEnabled(False)

    def set_paths(self, paths, *, folder=None):
        self.paths = sorted({str(Path(path).expanduser().absolute()) for path in paths
                             if Path(path).suffix.lower() in ('.json', '.xml')})
        folders = [str(Path(folder).expanduser().absolute())] if folder else sorted({str(Path(path).parent) for path in self.paths})
        xml_count = len(self.xml_paths())
        count = f'{len(self.paths) - xml_count} JSON files and {xml_count} XML files selected.'
        location = ('Folder: ' if len(folders) == 1 else 'Folders: ') + '; '.join(folders) if folders else ''
        self.selection.setText(location + '\n' + count if location else count)
        self.invalidate()
        self.convert_button.setEnabled(bool(xml_count))
        self.status.setText('Convert selected XML files to JSON.' if xml_count
                            else 'Configure package profiles, then scan to preview names.')

    def select_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, 'Select Input Files', '',
                                               'JSON and XML (*.json *.JSON *.xml *.XML)')
        if paths:
            self.set_paths(paths)

    def select_folder(self):
        path = QFileDialog.getExistingDirectory(self, 'Select Folder of Input Files')
        if path:
            try:
                self.set_paths((p for p in Path(path).iterdir() if p.is_file()), folder=path)
            except OSError as error:
                self.status.setText(str(error))

    def xml_paths(self):
        return [path for path in self.paths if Path(path).suffix.lower() == '.xml']

    def convert_xml(self):
        if self.busy or not (sources := self.xml_paths()):
            return
        self.conversion_dialog = XmlConversionDialog(self.workspace, sources=sources, parent=self,
                                                     on_converted=self.xml_converted)
        self.conversion_dialog.open()

    def xml_converted(self, converted, generated, errors, cancelled):
        completed = set(map(str, converted))
        self.set_paths([path for path in self.paths if path not in completed] + generated)
        summary = f'Generated {len(generated)} JSON files from {len(converted)} XML files.'
        if cancelled:
            summary += ' Conversion stopped.'
        if errors:
            summary += f' {len(errors)} conversion issues. See the conversion log.'
        if generated:
            summary += ' Use Scan / Preview to identify the JSON files.'
        self.status.setText(summary)

    def edit_profiles(self):
        cache_dir = self.workspace.comms.settings.get('comms_cache_dir', '') or ''
        dialog = IdentifierProfilesDialog(self, self.profiles, cache_dir=cache_dir)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.profiles = dialog.profiles
            self.workspace.settings.setValue(PROFILE_KEY, json.dumps(self.profiles))
            self.workspace.settings.sync()
            self.invalidate()
            self.status.setText('Package profiles saved. Scan again to use these rules.')

    def set_busy(self, busy):
        self.busy = busy
        for control in [*self.controls, self.deduplicate, self.tree]:
            control.setEnabled(not busy)
        self.convert_button.setEnabled(not busy and bool(self.xml_paths()))
        self.apply_button.setEnabled(not busy and bool(self.rows))
        self.export_button.setEnabled(not busy and bool(self.rows))

    def scan(self):
        paths = [path for path in self.paths if Path(path).suffix.lower() == '.json']
        if not paths:
            self.status.setText('Convert the selected XML files before scanning.' if self.xml_paths()
                                else 'Select JSON or XML files or a folder first.')
            return
        self.invalidate()
        profiles = copy.deepcopy(self.profiles)
        deduplicate = self.deduplicate.isChecked()
        self.set_busy(True)
        self.status.setText('Identifying packages and evaluating scenario clauses…')
        self.workspace.run_local_job(lambda: plan_files(paths, profiles, deduplicate=deduplicate), self.scanned)

    def scanned(self, result, error):
        self.set_busy(False)
        if error:
            self.status.setText(error)
            return
        self.rows = result
        self.tree.blockSignals(True)
        self.tree.clear()
        for i, row in enumerate(self.rows):
            item = QTreeWidgetItem([Path(row['source']).name, row['package'], '+'.join(row['tariffs']),
                                    '_'.join(row['scenarios']), row['language'], row['proposed'], row['status']])
            item.setData(0, ROLE, i)
            if row['status'] in ('Ready', 'Review', 'Duplicate'):
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEditable)
                item.setCheckState(0, Qt.CheckState.Checked if row['status'] != 'Review' else Qt.CheckState.Unchecked)
            for col in range(7):
                item.setToolTip(col, '\n'.join(row['notes']) or item.text(col))
            self.tree.addTopLevelItem(item)
        self.tree.blockSignals(False)
        for col in (0, 1, 4, 6):
            self.tree.resizeColumnToContents(col)
        self.tree.setColumnWidth(5, 370)
        self.apply_button.setEnabled(bool(self.rows))
        self.export_button.setEnabled(bool(self.rows))
        flagged = sum(row['status'] in ('Review', 'Error', 'Unresolved') for row in self.rows)
        status = (f'{len(self.rows)} files scanned; {flagged} flagged for review. '
                  'Double-click a proposed filename to edit it. Check reviewed rows to include them.')
        if xml_count := len(self.xml_paths()):
            status += f' XML files awaiting conversion: {xml_count}.'
        self.status.setText(status)
        if self.rows:
            self.tree.setCurrentItem(self.tree.topLevelItem(0))

    def edit_name(self, item, column):
        index = item.data(0, ROLE)
        if column == 5 and index is not None and self.rows[index]['status'] in ('Ready', 'Review'):
            self.tree.editItem(item, column)

    def name_changed(self, item, column):
        if column == 5 and item.data(0, ROLE) is not None:
            self.rows[item.data(0, ROLE)]['proposed'] = item.text(5).strip()

    def show_details(self, item, previous=None):
        if item is None:
            self.details.clear()
            return
        if item.data(0, ROLE) is None:
            path = item.data(0, ROLE + 1)
            action = 'Use Convert XML to generate JSON.' if Path(path).suffix.lower() == '.xml' else 'Run Scan / Preview to identify this file.'
            self.details.setPlainText(f'File: {path}\n{action}')
            return
        row = self.rows[item.data(0, ROLE)]
        profile = row.get('profile', {})
        lines = [f"File: {row['source']}", f"Profile: {row.get('profile_name') or '(unresolved)'}",
                 f"Package: {row['package'] or '(unresolved)'} — {row['status']}"]
        lines.extend(row['notes'])
        lines += ['Matched clauses: ' + (', '.join(row['matches']) or '(none)'),
                  'Date source: ' + row.get('date_source', '(unavailable)'),
                  'Downloaded AT JSON: ' + (profile.get('clause_source') or '(fixed scenario)'),
                  'Rule-source hash: ' + (row.get('clause_source_sha256') or '(not applicable)')]
        if row['duplicate_of']:
            lines.append('Retained copy: ' + row['duplicate_of'])
        self.details.setPlainText('\n'.join(lines))

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, 'Save Identification Preview', 'identification-preview.json', 'JSON (*.json)')
        if path:
            try:
                Path(path).write_text(json.dumps({'profiles': self.profiles, 'files': self.rows}, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
                self.status.setText('Preview saved: ' + path)
            except OSError as error:
                self.status.setText(str(error))

    def apply(self):
        rows = [copy.deepcopy(self.rows[self.tree.topLevelItem(i).data(0, ROLE)])
                for i in range(self.tree.topLevelItemCount())
                if self.tree.topLevelItem(i).checkState(0) == Qt.CheckState.Checked]
        if not rows:
            self.status.setText('Check at least one resolved file to apply.')
            return
        duplicates = sum(row['status'] == 'Duplicate' for row in rows)
        answer = QMessageBox.question(self, 'Apply File Names',
                                      f'Apply the selected plan to {len(rows)} files?\n'
                                      f'{duplicates} duplicate copies will move into backup folders. '
                                      'A manifest will record original and new paths.')
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.set_busy(True)
        self.status.setText('Applying selected names and verifying contents…')
        self.workspace.run_local_job(lambda: apply_plan(rows), self.applied)

    def applied(self, result, error):
        self.set_busy(False)
        if error:
            self.status.setText(error)
            return
        self.paths = self.xml_paths()
        self.invalidate()
        self.selection.setText(f'XML files awaiting conversion: {len(self.paths)}.' if self.paths
                               else 'Operation complete. Select files again to run another preview.')
        self.status.setText('Renames verified. Recovery manifest: ' + str(result))

    def closeEvent(self, event):
        if self.busy:
            self.status.setText('Wait for the current identification operation to finish.')
            event.ignore()
        else:
            super().closeEvent(event)

    def reject(self):
        if not self.busy:
            super().reject()
