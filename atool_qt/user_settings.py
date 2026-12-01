"""Shared original settings, with Qt controls and conflict-aware persistence."""
from __future__ import annotations

import copy
import json
import logging
import os
import re
from html import escape
from pathlib import Path

from PySide6.QtCore import QObject, Signal, QLockFile
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFontComboBox,
                              QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QScrollArea, QSpinBox, QTabWidget,
                              QToolButton, QVBoxLayout, QWidget, QMessageBox, QTableWidget,
                              QTableWidgetItem, QHeaderView, QAbstractItemView)
from .occs import CommsSettings
from .storage import write_files
from .languages import validate_languages

class ActivityLogBridge(QObject):
    message = Signal(str)


class ActivityLogHandler(logging.Handler):
    """Keep diagnostics in the workspace, including messages from worker threads."""
    def __init__(self, workspace):
        super().__init__()
        self.bridge = ActivityLogBridge(workspace)
        self.bridge.message.connect(workspace.log)

    def emit(self, record):
        try:
            self.bridge.message.emit(self.format(record))
        except RuntimeError:
            # The owning workspace may already have closed.
            pass


DEFAULTS = json.loads(Path(__file__).with_name('settings_defaults.json').read_text())

SMOKE_HELP = {
    'suite_dir': 'Choose the folder containing smoke suite JSON files. Run Smoke Tests lists suites by their name field. '
                  'Relative input paths are resolved from the folder containing this suite file.',
    'output_dir': 'Choose a writable folder for reports, previews, comparison images, and unsent email drafts. '
                  'Leave blank to save beside the suite. New runs create timestamped subfolders.',
    'migration_records_dir': 'Default folder for guided migration JSON records, Markdown reports, suite/input snapshots, and smoke outputs. '
                             'Leave blank to use Local Package Folder/migrations. You can override it when starting a migration. '
                             'Each migration gets its own subfolder. Existing records remain in their original locations.',
    'run_standard': 'Select the standard test by default in the Run Smoke Tests window. '
                    'It generates previews in the tenancy or session defined in the selected suite JSON. You can change this choice before each run.',
    'run_comparison': 'Select comparison testing by default in the Run Smoke Tests window. '
                      'It renders the same inputs in the source and target environments and compares their appearance. '
                      'You can change this choice before each run.',
    'comparison_source_tenancy': 'First environment for the visual comparison, normally non-prod. '
                                 'Used when Comparison Source Session Alias is blank. Requires an authenticated saved session.',
    'comparison_source_session': 'Optional saved session alias for the first comparison environment, for example np. '
                                 'Overrides Comparison Source Tenancy. Leave blank to select by tenancy.',
    'comparison_target_tenancy': 'Second environment for the visual comparison, normally pre-prod. '
                                 'Used when Comparison Target Session Alias is blank. Requires an authenticated saved session.',
    'comparison_target_session': 'Optional saved session alias for the second comparison environment, for example pp. '
                                 'Overrides Comparison Target Tenancy. Leave blank to select by tenancy.',
    'browser_path': 'Full path to the Chrome or Chromium executable used for HTML screenshots and comparisons. '
                    'Choose the executable, not the application folder. Leave blank for automatic detection. '
                    'macOS example: /Applications/Google Chrome.app/Contents/MacOS/Google Chrome. '
                    'Windows example: C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe.',
    'tools_path': 'Folders containing the Poppler tools pdftoppm and pdfinfo and the ImageMagick tools identify and compare. '
                  'Enter folders, not executable files. These folders are added to the existing PATH for smoke tests. '
                  'Browse adds a folder to the list without replacing folders already entered. '
                  'Leave blank if ATool can already find these tools. '
                  + ('Windows example: C:\\Tools\\poppler\\Library\\bin;C:\\Tools\\ImageMagick. Separate folders with semicolons.'
                     if os.name == 'nt' else 'macOS Homebrew example: /opt/homebrew/bin. For multiple folders, use colons: /opt/homebrew/bin:/usr/local/bin.'),
    'request_timeout_seconds': 'Maximum wait for each preview request, in seconds (default 60). '
                                'Increase this for slow packages. This is separate from the time limit for the entire run.',
    'run_timeout_minutes': 'Maximum time for one complete standard or comparison run, in minutes (default 120). '
                            'The two runs each get this limit when both are selected. Reaching it stops remaining work.',
    'concurrency': 'Maximum simultaneous previews: 1 runs requests sequentially; 2 can render both comparison environments '
                   'at the same time (default 2). Use 1 to reduce server load.',
    'comparison_threshold_percent': 'Maximum changed-pixel percentage allowed for a visual comparison to pass (default 1%). '
                                    'Enter 1 for one percent, not 0.01. Enter 0 to require identical pixels. '
                                    'Differences above this limit are marked for review; source data is not changed.',
}


def merge_settings(defaults, payload):
    result = copy.deepcopy(defaults)
    for key, value in payload.items():
        result[key] = merge_settings(result[key], value) if isinstance(result.get(key), dict) and isinstance(value, dict) else copy.deepcopy(value)
    return result


def reconcile_settings(original, local, remote):
    """Merge independent edits; lists and individual values remain atomic."""
    if local == original:
        return copy.deepcopy(remote)
    if remote == original or local == remote:
        return copy.deepcopy(local)
    if all(isinstance(value, dict) for value in (original, local, remote)):
        missing = object()
        result = {}
        for key in original.keys() | local.keys() | remote.keys():
            before, ours, theirs = (value.get(key, missing) for value in (original, local, remote))
            if ours == before:
                merged = theirs
            elif theirs == before or ours == theirs:
                merged = ours
            elif missing is not before and missing is not ours and missing is not theirs:
                merged = reconcile_settings(before, ours, theirs)
            else:
                raise ValueError('User settings changed outside ATool. Reopen User Settings before saving.')
            if merged is not missing:
                result[key] = copy.deepcopy(merged)
        return result
    raise ValueError('User settings changed outside ATool. Reopen User Settings before saving.')


class UserSettings(CommsSettings):
    def __init__(self, path=None):
        self.load_error = ''
        try:
            super().__init__(path)
        except (ValueError, OSError) as error:
            self.path = Path(path or Path.home() / '.atool' / '.settings.json')
            self.payload = {}
            self.load_error = str(error)
        language = self.payload.get('language')
        if isinstance(language, dict) and 'mapping' in language:
            legacy_mapping = language.pop('mapping')
            language.setdefault('package_mapping', [{'package': 'CLP_bills', 'mapping': legacy_mapping}])
        self.payload = merge_settings(DEFAULTS, self.payload)
        smoke = self.section('smoke_tests')
        legacy_path = smoke.pop('suite_path', None)
        if legacy_path and isinstance(legacy_path, str) and not smoke.get('suite_dir'):
            smoke['suite_dir'] = str(Path(legacy_path).expanduser().parent)
        self.original_bytes = self.path.read_bytes() if self.path.exists() else None
        self.original_payload = copy.deepcopy(self.payload)

    def section(self, name):
        value = self.payload.get(name, {})
        return value if isinstance(value, dict) else {}

    @property
    def work_dir(self):
        return Path(self.get('work_dir') or Path.home() / '.atool' / 'occs-bundles').expanduser()

    @property
    def shared_dir(self):
        parent = Path.home() / 'clp-working'
        default = parent / 'ATool' if parent.is_dir() else Path.home() / '.atool' / 'shared-workspace'
        return Path(self.get('shared_workspace_dir') or default).expanduser()

    def validate(self, payload):
        for section in DEFAULTS:
            if not isinstance(payload.get(section, {}), dict):
                raise ValueError(f'{section} settings must be a JSON object.')
        validate_languages(payload.get('language', DEFAULTS['language']))
        occs = payload.get('occs', {})
        diagnostics = payload.get('diagnostics', {})
        for key, title, minimum, maximum in (
                ('activity_backlog_kib', 'Activity Backlog (KiB)', 16, 102400),
                ('log_file_max_mib', 'Maximum Log File Size (MiB)', 1, 1024),
                ('log_backup_count', 'Rotated Log Files', 1, 100)):
            value = diagnostics.get(key, DEFAULTS['diagnostics'][key])
            if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
                raise ValueError(f'{title} must be a whole number between {minimum} and {maximum}.')
        if not isinstance(diagnostics.get('log_directory', ''), str):
            raise ValueError('Log Folder must be a path.')
        from .smoke_tests import validate_smoke_settings
        validate_smoke_settings(payload.get('smoke_tests', DEFAULTS['smoke_tests']))
        try:
            timeout = int(occs.get('request_timeout_seconds', 360))
        except (ValueError, TypeError):
            raise ValueError('Request Timeout must be a positive number of seconds.')
        if timeout < 1:
            raise ValueError('Request Timeout must be a positive number of seconds.')
        try:
            sso_timeout = int(occs.get('sso_timeout_seconds', 300))
        except (TypeError, ValueError):
            raise ValueError('SSO Sign-In Timeout must be a positive number of seconds.')
        if sso_timeout < 1:
            raise ValueError('SSO Sign-In Timeout must be a positive number of seconds.')
        pattern = str(occs.get('config_id_filter') or '').strip()
        try:
            re.compile(pattern)
        except re.error as error:
            raise ValueError(f'Configuration Filter is not a valid regular expression: {error}') from error
        if occs.get('use_static_xsd_conversion'):
            path = str(occs.get('static_xsd_path') or '').strip()
            if not path or not Path(path).expanduser().is_file():
                raise ValueError('Select an existing XSD before enabling local XML conversion.')

    def save(self, payload=None, *, require_unchanged=False):
        value = copy.deepcopy(self.payload if payload is None else payload)
        self.validate(value)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(self.path) + '.lock')
        if not lock.tryLock(1000):
            raise ValueError('Another ATool window is saving user settings. Try again.')
        try:
            actual = self.path.read_bytes() if self.path.exists() else None
            if actual != self.original_bytes:
                if require_unchanged or actual is None:
                    raise ValueError('User settings changed outside ATool. Reopen User Settings before saving.')
                remote = UserSettings(self.path)
                if remote.load_error:
                    raise ValueError('User settings changed outside ATool. Reopen User Settings before saving.')
                value = reconcile_settings(self.original_payload, value, remote.payload)
                self.validate(value)
            encoded = (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
            if encoded != actual:
                write_files({self.path: encoded})
            self.original_bytes, self.payload = encoded, value
            self.original_payload = copy.deepcopy(value)
            self._prune_backups()
        finally:
            lock.unlock()

    def _prune_backups(self):
        """Keep the most recent settings recovery copy, including on unchanged saves."""
        pattern = re.compile(
            re.escape(self.path.stem) + r'_backup_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}_\d{6}'
            + re.escape(self.path.suffix))
        try:
            backups = sorted((path for path in self.path.parent.iterdir()
                              if pattern.fullmatch(path.name) and path.is_file()),
                             key=lambda path: path.name, reverse=True)
            for backup in backups[1:]:
                backup.unlink(missing_ok=True)
        except OSError:
            logging.getLogger(__name__).warning('Could not remove old settings backups.', exc_info=True)


class SettingsDialog(QDialog):
    def __init__(self, workspace, store=None):
        super().__init__(workspace)
        self.workspace, self.store = workspace, store if store is not None else workspace.comms.settings
        self.controls = {}
        self.browse_controls = {}
        self.setWindowTitle('User Settings')
        self.resize(770, 650)
        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        general = self.add_tab('General')
        self.add_control(general, 'application', 'confirm_on_quit', 'Confirm on Quit', bool)
        self.add_control(general, 'document_display', 'collapse', 'Collapse Documents', bool)
        self.add_control(general, 'content_editor', 'font_family', 'HTML Font', 'font')
        self.add_control(general, 'diagnostics', 'debug_logging', 'Debug Logging', bool)
        language = self.add_tab('Language')
        self.package_language_table = QTableWidget(0, 2)
        self.package_language_table.setHorizontalHeaderLabels(['Package Name', 'Language Mapping (JSONPath)'])
        for column, help_text in enumerate((
                'Package short name shown in Preview.',
                'Absolute JSONPath of the language field, for example $.billPrint.billDetails.cmElements.billLanguagePreference.')):
            self.package_language_table.horizontalHeaderItem(column).setToolTip(help_text)
        self.package_language_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.package_language_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.package_language_table.setMinimumHeight(140)
        for row in self.store.section('language').get('package_mapping', []):
            self.add_package_language_row(row)
        language.addRow('Package language mapping', self.package_language_table)
        package_buttons = QHBoxLayout()
        self.add_package_language_button, self.remove_package_language_button = QToolButton(), QToolButton()
        self.add_package_language_button.setText('Add')
        self.remove_package_language_button.setText('Remove')
        self.add_package_language_button.clicked.connect(lambda: self.add_package_language_row())
        self.remove_package_language_button.clicked.connect(self.remove_package_language_rows)
        package_buttons.addWidget(self.add_package_language_button)
        package_buttons.addWidget(self.remove_package_language_button)
        package_buttons.addStretch()
        language.addRow(package_buttons)
        self.language_table = QTableWidget(0, 3)
        self.language_table.setHorizontalHeaderLabels(['Label', 'Data', 'Short Name'])
        for column, help_text in enumerate((
                'Language label shown in Preview.',
                'Value written to the package’s mapped language field.',
                'Used in output filenames. Must be unique and contain only letters, numbers, underscores, or hyphens.')):
            self.language_table.horizontalHeaderItem(column).setToolTip(help_text)
        self.language_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.language_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.language_table.setMinimumHeight(200)
        for row in self.store.section('language').get('display_mapping', []):
            self.add_language_row(row)
        language.addRow('Language display mapping', self.language_table)
        language_buttons = QHBoxLayout()
        self.add_language_button, self.remove_language_button = QToolButton(), QToolButton()
        self.add_language_button.setText('Add')
        self.remove_language_button.setText('Remove')
        self.add_language_button.clicked.connect(lambda: self.add_language_row())
        self.remove_language_button.clicked.connect(self.remove_language_rows)
        language_buttons.addWidget(self.add_language_button)
        language_buttons.addWidget(self.remove_language_button)
        language_buttons.addStretch()
        language.addRow(language_buttons)
        language_hint = QLabel('Hover over a column heading for guidance and examples.')
        language_hint.setWordWrap(True)
        language.addRow(language_hint)
        logging_form = self.add_tab('Activity & Logs')
        self.add_control(logging_form, 'diagnostics', 'activity_backlog_kib', 'Activity Backlog (KiB)', int)
        self.add_control(logging_form, 'diagnostics', 'log_directory', 'Log Folder', 'directory')
        self.add_control(logging_form, 'diagnostics', 'log_file_max_mib', 'Maximum Log File Size (MiB)', int)
        self.add_control(logging_form, 'diagnostics', 'log_backup_count', 'Rotated Log Files', int)
        self.controls[('diagnostics', 'activity_backlog_kib')].setToolTip('Oldest Activity entries are discarded when this limit is reached.')
        self.controls[('diagnostics', 'log_backup_count')].setToolTip('Rotated files are retained in addition to the current atool.log.')
        hint = QLabel('Log files retain sanitized details. Debug Logging includes full request/response diagnostics.')
        hint.setWordWrap(True)
        logging_form.addRow(hint)
        comms = self.add_tab('Comms')
        entries = [('cli_path', 'CLI Path', 'file'), ('work_dir', 'Local Package Folder', 'directory'),
                   ('request_timeout_seconds', 'Request Timeout (seconds)', int),
                   ('sso_timeout_seconds', 'SSO Sign-In Timeout (seconds)', int),
                   ('sso_browser_path', 'SSO Browser Executable (optional)', 'file'),
                   ('session_alias', 'Non-Prod Session Alias', str), ('pre_prod_session_alias', 'Pre-Prod Session Alias', str),
                   ('config_source_session_alias', 'Migrate Source Alias', str), ('config_target_session_alias', 'Migrate Target Alias', str),
                   ('config_id_filter', 'Configuration Filter', str), ('shared_workspace_dir', 'Shared Package Folder', 'directory'),
                   ('models_dir', 'Models Folder', 'directory'), ('comms_cache_dir', 'Comms Cache Folder', 'directory'),
                   ('user_name', 'User Name', str), ('retain_lock_after_shared_update', 'Retain Lock After Shared Update', bool),
                   ('use_static_xsd_conversion', 'Use Local XSD Conversion', bool), ('static_xsd_path', 'Static XSD Path', 'file')]
        for key, title, kind in entries:
            self.add_control(comms, 'occs', key, title, kind)
        self.add_control(comms, 'occs', 'check_jsonpath_length', 'Check length() JSONPaths (experimental)', bool)
        self.controls[('occs', 'check_jsonpath_length')].setToolTip(
            'Check relative and recursive paths used with length() before saving, updating shared packages, or publishing. '
            'Off by default while the restriction is being clarified.')
        advanced = self.add_tab('Advanced')
        self.add_control(advanced, 'occs', 'bare_paths_require_match',
                         'Treat bare path clauses as empty false', bool)
        self.controls[('occs', 'bare_paths_require_match')].setToolTip(
            'Require at least one matching value for bare JSONPath clauses when evaluating locally. '
            'Applies to document triggers, layouts, content, clause details, favorites, Data Manager conditions, '
            'and Resolve. Explicit comparisons and empty checks are unchanged. '
            'Does not rewrite package conditions or change Comms output. On by default.')
        self.add_control(advanced, 'occs', 'check_jsonpath_selectors', 'Recommend [0:] versus [*] in JSONPaths', bool)
        self.controls[('occs', 'check_jsonpath_selectors')].setToolTip(
            'Turn off to disable array-slice versus wildcard recommendations in Activity, '
            'Data Manager searches, and JSONPath audit reports. JSONPath syntax checks, '
            'mapping support for both selectors, and the separate length() check stay active.')
        smoke = self.add_tab('Smoke Tests')
        for key,title,kind in (
                ('suite_dir','Suite JSON Folder','directory'), ('output_dir','Output Folder','directory'),
                ('migration_records_dir','Migration Records Folder','directory'),
                ('run_standard','Run Standard Test',bool), ('run_comparison','Run Comparison',bool),
                ('comparison_source_tenancy','Comparison Source Tenancy',str),
                ('comparison_source_session','Comparison Source Session Alias (optional)',str),
                ('comparison_target_tenancy','Comparison Target Tenancy',str),
                ('comparison_target_session','Comparison Target Session Alias (optional)',str),
                ('browser_path','Chrome / Chromium Executable','file'), ('tools_path','Tool Folders (PATH)','directories'),
                ('request_timeout_seconds','Request Timeout (seconds)',int),
                ('run_timeout_minutes','Maximum Time per Run (minutes)',int),
                ('concurrency','Simultaneous Previews',int),
                ('comparison_threshold_percent','Allowed Changed Pixels (%)',float)):
            self.add_control(smoke,'smoke_tests',key,title,kind)
        smoke_help=('Choose a folder of JSON suites, then select a suite by its name in Run Smoke Tests. '
                    'Each suite needs a name and a non-empty tests list. '
                    'The suite defines the standard test tenancy (tenancy or environment) or session alias (session), '
                    'packages, input files, and PDF/HTML outputs. '
                    'Input paths are relative to the suite.\n\n'
                    'A session alias overrides its tenancy. Comparison runs use the source and target settings below. '
                    'Leave Output Folder blank to save beside the suite.\n\n'
                    'Migration Records Folder controls guided migration evidence storage; leave blank to use Local Package Folder/migrations. '
                    'The guide also accepts a folder override for each new migration.\n\n'
                    'Tool Folders adds Poppler/ImageMagick locations to PATH; separate multiple folders with '
                    + ('semicolons.' if os.name == 'nt' else 'colons.') + '\n\n'
                    'Run tests from Package → Run Smoke Tests…. Reports and email drafts are saved; email is not sent.\n\n'
                    'Hover over any input or its label for guidance and examples.')
        help_row=QHBoxLayout()
        self.smoke_help_button=QToolButton()
        self.smoke_help_button.setText('Help…')
        self.smoke_help_button.setToolTip('Show smoke test setup guidance.')
        self.smoke_help_button.clicked.connect(lambda:QMessageBox.information(self,'Smoke Tests Help',smoke_help))
        help_row.addWidget(self.smoke_help_button)
        help_row.addStretch()
        smoke.addRow(help_row)
        preview = self.add_tab('Preview Programs')
        for render_type in DEFAULTS['occs']['preview_open_programs']:
            self.add_control(preview, 'preview_open_programs', render_type, render_type, 'file')
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        settings_file_button = buttons.addButton('Settings File…', QDialogButtonBox.ButtonRole.HelpRole)
        settings_file_button.setToolTip(str(self.store.path))
        settings_file_button.clicked.connect(lambda: QMessageBox.information(self, 'Settings File', str(self.store.path)))
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def add_language_row(self, values=None):
        row = self.language_table.rowCount()
        self.language_table.insertRow(row)
        for column, key in enumerate(('label', 'data', 'short_name')):
            self.language_table.setItem(row, column, QTableWidgetItem((values or {}).get(key, '')))

    def remove_language_rows(self):
        for row in sorted({index.row() for index in self.language_table.selectedIndexes()}, reverse=True):
            self.language_table.removeRow(row)

    def add_package_language_row(self, values=None):
        row = self.package_language_table.rowCount()
        self.package_language_table.insertRow(row)
        for column, key in enumerate(('package', 'mapping')):
            self.package_language_table.setItem(row, column, QTableWidgetItem((values or {}).get(key, '')))

    def remove_package_language_rows(self):
        for row in sorted({index.row() for index in self.package_language_table.selectedIndexes()}, reverse=True):
            self.package_language_table.removeRow(row)

    def add_tab(self, title):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        form = QFormLayout(body)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        scroll.setWidget(body)
        self.tabs.addTab(scroll, title)
        return form

    def add_control(self, form, section, key, title, kind):
        section_payload = self.store.section('occs').get(section, {}) if section == 'preview_open_programs' else self.store.section(section)
        value = section_payload.get(key, '')
        if kind is bool:
            widget = QCheckBox()
            widget.setChecked(bool(value))
        elif kind is int:
            widget = QSpinBox()
            widget.setRange(1, 2147483)
            if section == 'diagnostics':
                widget.setRange(*{'activity_backlog_kib': (16, 102400),
                                  'log_file_max_mib': (1, 1024), 'log_backup_count': (1, 100)}[key])
            elif section == 'smoke_tests':
                widget.setRange(*{'request_timeout_seconds':(1,86400), 'run_timeout_minutes':(1,1440), 'concurrency':(1,2)}[key])
            try:
                widget.setValue(int(value))
            except (ValueError, TypeError):
                widget.setValue(360)
        elif kind is float:
            widget=QDoubleSpinBox()
            widget.setRange(0,100)
            widget.setDecimals(3)
            widget.setValue(float(value))
        elif kind == 'font':
            widget = QFontComboBox()
            widget.insertItem(0, 'System Default')
            widget.setCurrentText(str(value or 'System Default'))
        else:
            widget = QLineEdit(str(value or ''))
            if section == 'diagnostics' and key == 'log_directory':
                widget.setPlaceholderText(str(self.store.path.parent / 'logs'))
            if section == 'occs':
                defaults = {'cli_path': self.store.cli, 'work_dir': str(self.store.work_dir), 'shared_workspace_dir': str(self.store.shared_dir)}
                widget.setPlaceholderText(defaults.get(key, ''))
        self.controls[(section, key)] = widget
        help_text = SMOKE_HELP.get(key) if section == 'smoke_tests' else None
        if help_text:
            help_text = '<qt>' + escape(help_text) + '</qt>'
            widget.setToolTip(help_text)
        if kind in ('file', 'directory', 'directories'):
            row = QHBoxLayout()
            row.addWidget(widget)
            browse = QToolButton()
            browse.setText('Browse…')
            self.browse_controls[(section,key)] = browse
            if help_text:
                browse.setToolTip(help_text)
            def choose():
                initial=widget.text().split(os.pathsep)[0] if kind == 'directories' else widget.text()
                selected = QFileDialog.getExistingDirectory(self, title, initial) if kind in ('directory','directories') else QFileDialog.getOpenFileName(self, title, initial, 'All Files (*)')[0]
                if selected:
                    if kind == 'directories':
                        folders=[folder.strip() for folder in widget.text().split(os.pathsep) if folder.strip()]
                        if selected not in folders:
                            folders.append(selected)
                        selected=os.pathsep.join(folders)
                    elif section == 'smoke_tests' and key == 'browser_path':
                        app=Path(selected)
                        executable=app/'Contents'/'MacOS'/app.stem
                        if app.suffix.lower()=='.app' and executable.is_file():
                            selected=str(executable)
                    widget.setText(selected)
            browse.clicked.connect(choose)
            row.addWidget(browse)
            form.addRow(title, row)
        else:
            form.addRow(title, widget)
        if help_text:
            form.labelForField(row if kind in ('file', 'directory', 'directories') else widget).setToolTip(help_text)

    def save(self):
        payload = copy.deepcopy(self.store.payload)
        for (section, key), widget in self.controls.items():
            value = widget.isChecked() if isinstance(widget, QCheckBox) else widget.value() if isinstance(widget, (QSpinBox,QDoubleSpinBox)) else widget.currentText() if isinstance(widget, QComboBox) else widget.text().strip()
            if section == 'content_editor' and value == 'System Default':
                value = ''
            if section == 'preview_open_programs':
                if not isinstance(payload.get('occs'), dict):
                    payload['occs'] = {}
                if not isinstance(payload['occs'].get(section), dict):
                    payload['occs'][section] = {}
                target = payload['occs'][section]
            else:
                if not isinstance(payload.get(section), dict):
                    payload[section] = {}
                target = payload[section]
            target[key] = value
        payload['language']['display_mapping'] = [
            {key: self.language_table.item(row, column).text().strip()
             for column, key in enumerate(('label', 'data', 'short_name'))}
            for row in range(self.language_table.rowCount())]
        payload['language']['package_mapping'] = [
            {key: self.package_language_table.item(row, column).text().strip()
             for column, key in enumerate(('package', 'mapping'))}
            for row in range(self.package_language_table.rowCount())]
        try:
            self.store.save(payload, require_unchanged=True)
            self.workspace.comms.settings = self.store
            self.workspace.settings.setValue('documentHierarchy', bool(self.store.section('document_display').get('collapse',False)))
            self.workspace.apply_user_settings()
            self.accept()
        except (ValueError, OSError) as error:
            self.status.setText(str(error))


class SettingsActions:
    def install_settings_actions(self):
        self.comms.sign_in_required.connect(self.open_comms_login)
        menu = self.menuBar().addMenu('&Settings')
        self.comms_login_action = self.action('Sign In to Comms…', self.open_comms_login)
        menu.addAction(self.comms_login_action)
        menu.addSeparator()
        self.settings_action = self.action('User Settings…', self.open_user_settings)
        menu.addAction(self.settings_action)
        self.apply_user_settings()

    def open_comms_login(self, alias=None):
        from .comms_login import CommsLoginDialog
        current = getattr(self, 'comms_login_dialog', None)
        if current and current.isVisible():
            if isinstance(alias, str) and alias.strip() and (current.job is None or current.job.done):
                current.alias.setCurrentText(alias.strip())
            current.raise_()
            current.activateWindow()
            return
        self.comms_login_dialog = CommsLoginDialog(self)
        if isinstance(alias, str) and alias.strip():
            self.comms_login_dialog.alias.setCurrentText(alias.strip())
        self.comms_login_dialog.show()

    def open_user_settings(self):
        current = getattr(self, 'user_settings_dialog', None)
        if current and current.isVisible():
            current.raise_()
            current.activateWindow()
            return
        try:
            draft = UserSettings(self.comms.settings.path)
            draft.payload['document_display']['collapse'] = self.documents.hierarchy
        except OSError as error:
            self.report_error('User Settings', str(error))
            return
        dialog = SettingsDialog(self,draft)
        self.user_settings_dialog = dialog
        dialog.show()

    def apply_user_settings(self):
        self.activity.configure(self.comms.settings.section('diagnostics'),
                                default_directory=self.comms.settings.path.parent / 'logs')
        previous = self.refreshing
        self.refreshing = True
        try:
            self.documents.set_hierarchy(self.comms.settings.section('document_display').get('collapse', False))
        finally:
            self.refreshing = previous
        logger = logging.getLogger('atool_qt')
        if not hasattr(self, '_activity_log_handler'):
            for handler in list(logger.handlers):
                if isinstance(handler, ActivityLogHandler) or type(handler) is logging.StreamHandler:
                    logger.removeHandler(handler)
            self._activity_log_handler = ActivityLogHandler(self)
            logger.addHandler(self._activity_log_handler)
        logger.propagate = False
        logger.setLevel(logging.DEBUG if self.comms.settings.section('diagnostics').get('debug_logging') else logging.INFO)
        if hasattr(self, 'content'):
            self.content.apply_settings(self.comms.settings)
        require_match = self.comms.settings.get('bare_paths_require_match', True) is True
        self.data.bare_paths_require_match = require_match
        if self.session is not None and self.session.bare_paths_require_match != require_match:
            self.set_session(self.session, preserve_selection=True)
        if self.session is not None:
            self.refresh_favorites()
        if hasattr(self, 'validation_messages'):
            self.refresh_validation_messages()
        if hasattr(self, 'config_actions'):
            self.update_config_actions()

    def confirm_quit(self):
        if self.comms.settings.section('application').get('confirm_on_quit', True):
            return QMessageBox.question(self, 'Quit ATool', 'Quit ATool?',
                QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel) == QMessageBox.StandardButton.Ok
        return True
