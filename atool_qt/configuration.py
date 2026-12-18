"""Configuration lifecycle, local shared locks, and lockout controls."""
from __future__ import annotations

import copy
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, available_timezones

from .grids import configure_grid

from PySide6.QtCore import QDate, QSignalBlocker, QTime, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QTimeEdit, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)
from .storage import write_files
from .comms_login import login_args, saved_login_targets
from .migration_login import MigrationLoginForm
from .workflow_dialog import WorkflowDialog, workflow_label


def normalize_configs(value):
    if not isinstance(value.get('configs'), list):
        return []
    return [{key: str(item.get(key) or '').strip() for key in ('id', 'shortName', 'name', 'description', 'status', 'effectiveAt')}
            for item in value.get('configs', []) if isinstance(item, dict) and item.get('id')]


def config_label(config):
    return str(config.get('shortName') or config.get('name') or '').strip()


def config_is_closed(config):
    return config.get('status', '').casefold() == 'closed'


def filtered_configs(configs, pattern=''):
    expression = re.compile(pattern) if pattern else None
    return [config for config in configs if not config_is_closed(config) and
            (not expression or expression.search(' '.join(config.get(key, '') for key in ('shortName', 'name', 'id'))))]


def list_configs_args(settings, alias):
    args = ['list-configs', '--timeout', str(settings.timeout_ms)]
    if alias:
        args += ['--session', alias]
    return args


class ConfigLockouts:
    def __init__(self, path):
        self.path = Path(path)
        self.original = None

    def read(self):
        self.original = self.path.read_bytes() if self.path.exists() else None
        value = json.loads(self.original) if self.original is not None else {'version': 1, 'locked_config_ids': [], 'lockout_windows': []}
        if not isinstance(value, dict) or not isinstance(value.get('locked_config_ids', []), list) or not isinstance(value.get('lockout_windows', []), list):
            raise ValueError('The shared Config lockout file has invalid contents.')
        value.setdefault('version', 1)
        value.setdefault('locked_config_ids', [])
        value.setdefault('lockout_windows', [])
        return value

    def save(self, payload):
        actual = self.path.read_bytes() if self.path.exists() else None
        if actual != self.original:
            raise ValueError('Config lockouts changed while this operation was open. Refresh and try again.')
        encoded = (json.dumps(payload, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
        write_files({self.path: encoded})
        self.original = encoded

    def message(self, config_id, name='', now=None):
        payload = self.read()
        normalized = str(config_id or '').strip().casefold()
        if normalized and any(normalized == str(item).strip().casefold() for item in payload['locked_config_ids']):
            return f"Config {name or 'the selected configuration'} is locked in the shared ATool lockout file."
        now = now or datetime.now(timezone.utc)
        for window in payload['lockout_windows']:
            if not isinstance(window, dict):
                continue
            try:
                start = datetime.fromisoformat(str(window.get('start', '')).replace('Z', '+00:00'))
                end = datetime.fromisoformat(str(window.get('end', '')).replace('Z', '+00:00'))
                if start.tzinfo and end.tzinfo and start <= now < end:
                    return 'A shared Config lockout window is active until ' + end.astimezone().strftime('%Y-%m-%d %H:%M %Z') + '.'
            except ValueError:
                continue
        return ''


def lockout_window(date_text, time_text, zone_name, minutes):
    if int(minutes) < 1:
        raise ValueError('Duration must be greater than zero.')
    zone = ZoneInfo(zone_name)
    start = datetime.strptime(f'{date_text} {time_text}', '%Y-%m-%d %H:%M').replace(tzinfo=zone)
    end = start + timedelta(minutes=int(minutes))
    return {'start': start.isoformat(), 'end': end.isoformat(), 'timezone': zone_name}


class AddLockoutDialog(QDialog):
    def __init__(self, parent, callback):
        super().__init__(parent)
        self.callback = callback
        self.setWindowTitle('Add Config Lockout')
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.date, self.time, self.zone, self.minutes = QDateEdit(), QTimeEdit(), QComboBox(), QSpinBox()
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat('yyyy-MM-dd')
        self.date.setDate(QDate.currentDate())
        self.time.setDisplayFormat('HH:mm')
        self.time.setTime(QTime.currentTime())
        self.zone.addItems(sorted(available_timezones()))
        local_zone = getattr(datetime.now().astimezone().tzinfo, 'key', '')
        self.zone.setCurrentText(local_zone if local_zone in available_timezones() else 'UTC')
        self.minutes.setRange(1, 5256000)
        self.minutes.setValue(60)
        for title, widget in [('Date', self.date), ('Time (24 hour)', self.time), ('Timezone', self.zone), ('Duration (minutes)', self.minutes)]:
            form.addRow(title, widget)
        layout.addLayout(form)
        self.status = QLabel()
        layout.addWidget(self.status)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        for signal in (self.date.dateChanged, self.time.timeChanged, self.zone.currentTextChanged, self.minutes.valueChanged):
            signal.connect(self.preview)
        self.preview()

    def value(self):
        return lockout_window(self.date.date().toString('yyyy-MM-dd'), self.time.time().toString('HH:mm'), self.zone.currentText(), self.minutes.value())

    def preview(self, *_):
        value = self.value()
        times = [datetime.fromisoformat(value[key]).astimezone().strftime('%Y-%m-%d %H:%M %Z') for key in ('start', 'end')]
        self.status.setText('Your local time:\nStart: ' + times[0] + '\nEnd: ' + times[1])

    def save(self):
        if self.callback(self.value()):
            self.accept()


class LockoutsDialog(QDialog):
    def __init__(self, workspace):
        super().__init__(workspace)
        self.workspace = workspace
        self.setWindowTitle('Config Lockouts')
        self.resize(780, 420)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel('Shared lockout windows block every Config close and migration while active.'))
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(['Start', 'End', 'Timezone', 'Duration'])
        configure_grid(self.tree)
        self.tree.setRootIsDecorated(False)
        layout.addWidget(self.tree, 1)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        row = QHBoxLayout()
        for title, callback in [('Refresh', self.refresh), ('Add…', self.add), ('Remove', self.remove)]:
            button = QPushButton(title)
            button.clicked.connect(callback)
            row.addWidget(button)
        layout.addLayout(row)
        self.refresh()

    def refresh(self):
        self.tree.clear()
        try:
            payload = self.workspace.lockouts().read()
            for value in payload['lockout_windows']:
                if not isinstance(value, dict):
                    continue
                try:
                    start, end = (datetime.fromisoformat(str(value[key]).replace('Z', '+00:00')) for key in ('start', 'end'))
                    zone = ZoneInfo(str(value.get('timezone', 'UTC')))
                    item = QTreeWidgetItem([start.astimezone(zone).strftime('%Y-%m-%d %H:%M'), end.astimezone(zone).strftime('%Y-%m-%d %H:%M'), str(zone), str(end - start)])
                    item.setData(0, Qt.ItemDataRole.UserRole, value)
                    if end.astimezone(timezone.utc) <= datetime.now(timezone.utc):
                        for index in range(4):
                            item.setForeground(index, QColor('#888888'))
                    self.tree.addTopLevelItem(item)
                except (ValueError, KeyError):
                    continue
            self.status.setText(str(self.workspace.lockouts().path))
        except (OSError, ValueError) as error:
            self.status.setText(str(error))

    def mutate(self, operation, description):
        try:
            store = self.workspace.lockouts()
            payload = store.read()
            operation(payload)
            if not self.workspace.require_shared_sync(description):
                return False
            store.save(payload)
            self.refresh()
            return True
        except (OSError, ValueError) as error:
            self.status.setText(str(error))
            return False

    def add(self):
        dialog = AddLockoutDialog(self, lambda window: self.mutate(lambda payload: payload['lockout_windows'].append(window), 'add this shared Config lockout'))
        self.add_dialog = dialog
        dialog.show()

    def remove(self):
        item = self.tree.currentItem()
        if item and QMessageBox.question(self, 'Remove Lockout', 'Remove the selected shared lockout window?') == QMessageBox.StandardButton.Yes:
            value = item.data(0, Qt.ItemDataRole.UserRole)
            self.mutate(lambda payload: payload.__setitem__('lockout_windows', [row for row in payload['lockout_windows'] if row != value]), 'remove this shared Config lockout')


class ConfigPicker(WorkflowDialog):
    def __init__(self, workspace, configs, mode, session_alias):
        super().__init__(workspace)
        self.workspace, self.configs, self.mode, self.session_alias = workspace, configs, mode, session_alias
        self.setWindowTitle({'set': 'Set Active Config', 'list': 'List Configurations', 'close': 'Close Config'}[mode])
        if mode == 'close':
            self.setWindowModality(Qt.WindowModality.WindowModal)
        self.resize(1050 if mode == 'list' else 660, 480 if mode == 'list' else 240)
        self.selection_page = QWidget()
        layout = QVBoxLayout(self.selection_page)
        self.session_label = session_alias or 'OCCS default session'
        self.status = workflow_label(f'Session: {self.session_label}')
        layout.addWidget(self.status)
        if mode == 'list':
            self.search = QLineEdit()
            self.search.setPlaceholderText('Filter configurations')
            filters = QHBoxLayout()
            filters.addWidget(self.search, 1)
            self.include_closed = QCheckBox('Include closed configurations')
            filters.addWidget(self.include_closed)
            layout.addLayout(filters)
            self.tree = QTreeWidget()
            self.tree.setHeaderLabels(['Lock', 'Short name', 'Name', 'Description', 'Status', 'Effective at'])
            configure_grid(self.tree)
            self.tree.setRootIsDecorated(False)
            layout.addWidget(self.tree, 1)
            self.search.textChanged.connect(self.populate)
            self.include_closed.toggled.connect(self.refresh_closed_configs)
            self.tree.currentItemChanged.connect(self.update_controls)
        else:
            self.picker = QComboBox()
            self.picker.setEditable(mode == 'close')
            layout.addWidget(self.picker)
        row = QHBoxLayout()
        row.addStretch()
        self.lock_button = None
        if mode == 'list':
            self.objects_button = QPushButton('View Objects')
            self.objects_button.clicked.connect(self.view_objects)
            row.addWidget(self.objects_button)
            self.lock_button = QPushButton('Lock Configuration')
            self.lock_button.clicked.connect(self.toggle_lock)
            row.addWidget(self.lock_button)
        self.submit_button = QPushButton('Set Config' if mode == 'set' else 'Close Configuration')
        self.submit_button.clicked.connect(self.submit)
        row.addWidget(self.submit_button)
        if mode != 'list':
            cancel = QPushButton('Cancel')
            cancel.clicked.connect(self.close)
            row.addWidget(cancel)
        layout.addLayout(row)
        self.show_page(self.selection_page)
        self.set_configs(configs)
        if mode == 'close':
            self.submit_button.setDefault(True)
            self.picker.setFocus()

    def set_configs(self, configs):
        self.configs = configs
        if self.mode == 'list':
            self.populate()
            return
        self.picker.clear()
        for config in configs:
            self.picker.addItem(config_label(config), config)
        last = str(self.workspace.comms.settings.get('last_config_id') or '').casefold()
        for index, config in enumerate(configs):
            if last and last in {config[key].casefold() for key in ('id', 'shortName', 'name')}:
                self.picker.setCurrentIndex(index)
                break
        self.submit_button.setEnabled(bool(configs) or self.mode == 'close')

    def current(self):
        if self.mode == 'list':
            item = self.tree.currentItem()
            return item.data(0, Qt.ItemDataRole.UserRole) if item else None
        config = self.picker.currentData()
        return config if config and self.picker.currentText() == config_label(config) else None

    def refresh_closed_configs(self, checked):
        if not checked:
            self.populate()
            return
        # Keep the previous filter until the request succeeds, including on cancellation.
        with QSignalBlocker(self.include_closed):
            self.include_closed.setChecked(False)
        args = list_configs_args(self.workspace.comms.settings, self.session_alias) + ['--include-closed']

        def complete(result):
            with QSignalBlocker(self.include_closed):
                self.include_closed.setChecked(True)
            self.status.setText(f'Session: {self.session_label}')
            self.set_configs(normalize_configs(result.value))

        def failed(message):
            self.status.setText(f'Could not load closed configurations.\n{message}')

        self.workspace.run_comms_operation('Load Closed Configurations', args, complete, require_json=True,
                                           on_failure=failed, host=self)

    def populate(self, *_):
        previous = self.current()
        self.tree.clear()
        try:
            locked = {str(value).casefold() for value in self.workspace.lockouts().read()['locked_config_ids']}
        except (ValueError, OSError) as error:
            self.status.setText(str(error))
            locked = set()
        def key(config):
            try:
                return (1, int(config['id']))
            except ValueError:
                return (0, config['id'].casefold())
        configs = self.configs if self.include_closed.isChecked() else filtered_configs(self.configs)
        for config in sorted(configs, key=key, reverse=True):
            if self.search.text().strip().casefold() not in ' '.join(config.values()).casefold():
                continue
            item = QTreeWidgetItem(['Locked' if config['id'].casefold() in locked else '', *[config[key] for key in ('shortName', 'name', 'description', 'status', 'effectiveAt')]])
            item.setData(0, Qt.ItemDataRole.UserRole, config)
            self.tree.addTopLevelItem(item)
            if previous and config['id'] == previous['id']:
                self.tree.setCurrentItem(item)
        self.update_controls()

    def update_controls(self, *_):
        config = self.current()
        can_close = bool(config) and not config_is_closed(config)
        self.submit_button.setEnabled(can_close)
        if self.lock_button:
            self.objects_button.setEnabled(bool(config))
            self.lock_button.setEnabled(can_close)
            if can_close:
                try:
                    locked = self.workspace.config_is_locked(config['id'])
                    self.lock_button.setText('Unlock Configuration' if locked else 'Lock Configuration')
                except (ValueError, OSError) as error:
                    self.status.setText(str(error))
                    self.lock_button.setEnabled(False)

    def view_objects(self):
        config = self.current()
        if config:
            from .config_objects import ConfigObjectsDialog
            dialog = ConfigObjectsDialog(self.workspace, config, self.session_alias, parent=self)
            self.workspace.config_objects_dialog = dialog
            dialog.finished.connect(self.return_from_objects)
            dialog.show()

    def return_from_objects(self, *_):
        if self.isVisible():
            self.raise_()
            self.activateWindow()
            self.tree.setFocus()

    def toggle_lock(self):
        config = self.current()
        if config and self.workspace.toggle_config_lock(config['id'], config_label(config)):
            self.populate()

    def submit(self):
        config = self.current()
        if self.mode == 'set':
            if config and self.workspace.set_active_config(config):
                self.accept()
            return
        if config and config_is_closed(config):
            return
        # The standalone Close dialog uses the short name, as in the original;
        # the configurations list uses its numeric id.
        identity = (config['id'] if self.mode == 'list' else config['shortName'] or config['id']) if config else self.picker.currentText().strip()
        name = config_label(config) if config else identity
        if not identity:
            self.status.setText('Enter a configuration short name or ID.')
            return
        protection_id = config['id'] if config else identity
        message = self.workspace.config_lifecycle_error(protection_id, name)
        if message:
            self.status.setText(message)
            return
        self.prompt(f'Close {name or identity} in {self.session_label}?',
                    [('Back', lambda: self.show_page(self.selection_page)),
                     ('Close Configuration', lambda: self.workspace.close_config(
                         self.session_alias, identity, name, protection_id=protection_id, host=self))],
                    keep_previous=True, default=1)


class CreateConfigDialog(WorkflowDialog):
    def __init__(self, workspace):
        super().__init__(workspace)
        self.workspace = workspace
        self.session_alias = workspace.comms.settings.get('session_alias') or ''
        self.session_label = self.session_alias or 'OCCS default session'
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setWindowTitle('Create Config')
        self.resize(640, 280)
        self.form = QWidget()
        layout = QVBoxLayout(self.form)
        layout.addWidget(workflow_label('Session: ' + self.session_label))
        fields = QFormLayout()
        self.short_name, self.name, self.description = QLineEdit(), QLineEdit(), QLineEdit()
        for title, widget in [('Short name', self.short_name), ('Name', self.name), ('Description', self.description)]:
            fields.addRow(title, widget)
        layout.addLayout(fields)
        self.status = workflow_label('')
        layout.addWidget(self.status)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        create = buttons.button(QDialogButtonBox.StandardButton.Save)
        create.setText('Review')
        create.setDefault(True)
        buttons.accepted.connect(self.submit)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.show_page(self.form)
        self.short_name.setFocus()

    def edit(self):
        self.show_page(self.form)
        self.short_name.setFocus()

    def submit(self):
        short = self.short_name.text().strip()
        if not short:
            self.status.setText('A Config short name is required.')
            return
        self.status.clear()
        name = self.name.text().strip() or short
        description = self.description.text().strip()
        self.prompt(f'Create an open configuration in {self.session_label}?\n\nShort name: {short}\nName: {name}'
                    + (f'\nDescription: {description}' if description else ''),
                    [('Back', self.edit), ('Create Config', lambda: self.create(short, name, description))],
                    keep_previous=True, default=1)

    def create(self, short, name, description):
        if self.session_alias != (self.workspace.comms.settings.get('session_alias') or ''):
            self.edit()
            self.status.setText('The Comms session changed. Reopen Create Config to use the new session.')
            return
        args = ['create-config', '--short-name', short, '--name', name,
                '--desc', description, '--timeout', str(self.workspace.comms.settings.timeout_ms)]

        def complete(result):
            config = result.value.get('config')
            if not isinstance(config, dict) or not (config.get('id') or config.get('shortName')):
                raise ValueError('Comms did not return the created configuration identity.')
            if self.workspace.set_active_config(config, on_error=lambda message: self.show_result(
                    f'{short} was created in {self.session_label}. Could not set it active.\n\n{message}')):
                self.show_result(f'{short} was created in {self.session_label} and is now the active configuration.')

        self.workspace.run_comms_operation('Creating configuration', args, complete, require_json=True, host=self,
                                           cancel_message='Create canceled. Check Comms to see whether the configuration was created.')


class ConfigurationActions:
    def install_config_actions(self):
        menu = self.menuBar().addMenu('&Config')
        self.config_actions = {}
        for title, callback in [('Set…', lambda: self.load_configs('set')), ('Lock', self.toggle_active_config_lock),
                                ('Lockouts…', self.open_config_lockouts), ('Create…', self.create_config),
                                ('List', lambda: self.load_configs('list')), ('Close…', lambda: self.load_configs('close')),
                                ('Migrate', self.migrate_config)]:
            action = self.action(title, callback)
            self.config_actions[title] = action
            if title in {'Create…', 'Close…'}:
                menu.addSeparator()
            menu.addAction(action)
        menu.addSeparator()
        self.active_config_action = self.action('Active: (not set)', lambda: None)
        self.active_config_action.setEnabled(False)
        menu.addAction(self.active_config_action)
        self.update_config_actions()

    def lockouts(self):
        return ConfigLockouts(self.comms.settings.shared_dir / 'config-lockouts.json')

    def config_is_locked(self, config_id):
        return any(str(value).strip().casefold() == str(config_id).strip().casefold() for value in self.lockouts().read()['locked_config_ids'])

    def update_config_actions(self):
        name = self.comms.settings.get('active_config_label') or ''
        identity = self.comms.settings.get('last_config_id') or ''
        self.active_config_action.setText('Active: ' + (name or '(not set)'))
        self.config_actions['Lock'].setEnabled(bool(name and identity))
        try:
            self.config_actions['Lock'].setText('Unlock' if identity and self.config_is_locked(identity) else 'Lock')
        except (ValueError, OSError):
            self.config_actions['Lock'].setText('Lock')

    def set_active_config(self, config, *, on_error=None):
        report = on_error or (lambda message: self.report_error('Set Config', message))
        identity = str(config.get('id') or config.get('shortName') or '').strip()
        if not identity:
            report('The selected Config has no usable identifier.')
            return False
        payload = copy.deepcopy(self.comms.settings.payload)
        payload.setdefault('occs', {}).update(last_config_id=identity, last_config_protection_id=identity, active_config_label=config_label(config))
        try:
            self.comms.settings.save(payload)
        except (ValueError, OSError) as error:
            report(str(error))
            return False
        self.update_config_actions()
        self.statusBar().showMessage('Active Config set to ' + config_label(config), 5000)
        if hasattr(self, 'content'):
            self.content.update_save_availability()
        return True

    def load_configs(self, mode):
        alias = self.comms.settings.get('config_source_session_alias', 'np') if mode == 'close' else self.comms.settings.get('session_alias') or ''
        alias = alias or saved_login_targets()[1]
        args = list_configs_args(self.comms.settings, alias)
        dialog = None
        if mode == 'close':
            dialog = ConfigPicker(self, [], mode, alias)
            self.config_dialog = dialog
            dialog.show()

        def complete(result):
            configs = normalize_configs(result.value)
            if mode in ('set', 'close'):
                try:
                    configs = filtered_configs(configs, self.comms.settings.get('config_id_filter') or '')
                except re.error as error:
                    message = f'Configuration filter is invalid. {error}'
                    if dialog is None:
                        self.report_error('Configuration Filter', message)
                    else:
                        dialog.status.setText(message)
                    configs = filtered_configs(configs)
            if dialog is not None:
                dialog.set_configs(configs)
            else:
                self.config_dialog = ConfigPicker(self, configs, mode, alias)
                self.config_dialog.show()

        def failed(message):
            dialog.status.setText(f'Could not load open configurations from {dialog.session_label}. '
                                  f'Enter a short name or ID to continue.\n\n{message}')

        return self.run_comms_operation('Load Configurations', args, complete, require_json=True,
                                        on_failure=failed if dialog else None, host=dialog)

    def toggle_active_config_lock(self):
        self.toggle_config_lock(self.comms.settings.get('last_config_id') or '', self.comms.settings.get('active_config_label') or '')

    def toggle_config_lock(self, identity, name=''):
        if not identity:
            return False
        try:
            store = self.lockouts()
            payload = store.read()
            existing = next((value for value in payload['locked_config_ids'] if str(value).strip().casefold() == identity.strip().casefold()), None)
            if QMessageBox.question(self, 'Unlock Config' if existing else 'Lock Config',
                    f"{'Unlock' if existing else 'Lock'} {name or 'the selected configuration'}?" + ('' if existing else '\n\nATool will prevent closing or migrating it.')) != QMessageBox.StandardButton.Yes:
                return False
            payload['locked_config_ids'] = [value for value in payload['locked_config_ids'] if str(value).strip().casefold() != identity.strip().casefold()] if existing else [*payload['locked_config_ids'], identity.strip()]
            if not self.require_shared_sync('update this shared Config lock'):
                return False
            store.save(payload)
            self.update_config_actions()
            return True
        except (ValueError, OSError) as error:
            self.report_error('Config Lockouts', str(error))
            return False

    def open_config_lockouts(self):
        self.lockouts_dialog = LockoutsDialog(self)
        self.lockouts_dialog.show()

    def create_config(self):
        self.create_config_dialog = CreateConfigDialog(self)
        self.create_config_dialog.show()

    def config_lifecycle_error(self, identity, name=''):
        try:
            return self.lockouts().message(identity, name)
        except (ValueError, OSError) as error:
            return str(error)

    def config_lifecycle_allowed(self, identity, name=''):
        message = self.config_lifecycle_error(identity, name)
        if message:
            self.report_error('Config Protected', message)
            return False
        return True

    def close_config(self, alias, identity, name='', *, protection_id=None, host):
        protection_id = protection_id or identity
        message = self.config_lifecycle_error(protection_id, name)
        if message:
            host.show_result(message)
            return False
        payload = copy.deepcopy(self.comms.settings.payload)
        payload.setdefault('occs', {})['last_config_id'] = identity
        payload['occs']['last_config_protection_id'] = protection_id
        try:
            self.comms.settings.save(payload)
        except (ValueError, OSError) as error:
            host.show_result(str(error))
            return False
        args = ['close-config'] + (['--session', alias] if alias else []) + ['--config-id', identity]

        def complete(result):
            closed = f'{name or identity} closed in {alias or "the OCCS default session"}.'
            host.prompt(closed, [('Done', host.accept),
                        ('Review Migration', lambda: self.migrate_config(host=host, identity=protection_id,
                                                                        closed=closed))])
        self.run_comms_operation('Closing configuration', args, complete, host=host,
                                 cancel_message='Close canceled. Check the configuration status in Comms.')
        return True

    def migrate_config(self, *, host=None, identity=None, closed=''):
        settings = self.comms.settings
        source = settings.get('config_source_session_alias', 'np')
        target = settings.get('config_target_session_alias', 'pp')
        if identity is None:
            identity = settings.get('last_config_protection_id') or settings.get('last_config_id') or ''
        if host is None:
            host = WorkflowDialog(self)
            host.setWindowModality(Qt.WindowModality.WindowModal)
            host.setWindowTitle('Migrate Config')
            host.resize(700, 390)
            self.migrate_config_dialog = host
        message = self.config_lifecycle_error(identity)
        if message:
            host.show_result(message)
            host.show()
            return

        page = QWidget()
        layout = QVBoxLayout(page)
        if closed:
            layout.addWidget(workflow_label(closed))
        layout.addWidget(workflow_label('Migrate all eligible configurations?'))
        login = MigrationLoginForm(self, source, target, source_uses_sso='--sso' in login_args(source))
        layout.addWidget(login)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        migrate = buttons.button(QDialogButtonBox.StandardButton.Ok)
        migrate.setText('Migrate Configs')
        buttons.rejected.connect(host.reject)
        layout.addStretch()
        layout.addWidget(buttons)

        def submit():
            credentials = login.validated_credentials()
            refresh_aliases = (target,) if credentials is not None else (target, source, settings.get('session_alias'))
            aliases = list(dict.fromkeys(alias for alias in refresh_aliases if alias))

            def refresh(remaining):
                if remaining:
                    self.run_comms_operation('Refreshing Comms session ' + remaining[0], login_args(remaining[0]),
                                             lambda result: refresh(remaining[1:]), host=host)
                    return
                message = self.config_lifecycle_error(identity)
                if message:
                    host.show_result(message)
                    return
                args = ['migrate', '--source-session', source, '--target-session', target]
                options = {}
                if credentials is not None:
                    args += ['--atool-migration-login', '--timeout', str(settings.timeout_ms)]
                    options = {'private_input': credentials, 'require_json': True}
                self.run_comms_operation('Migrating configurations', args, lambda result: host.show_result(
                    f'The migration command for {source} → {target} finished. Check Comms for configuration status.'), host=host,
                    cancel_message='Migration canceled. Check the migration status in Comms before retrying.', **options)

            refresh(aliases)

        buttons.accepted.connect(login.guard(submit))
        host.show_page(page)
        host.resize(host.width(), max(330, layout.totalHeightForWidth(host.width())))
        host.show()
        migrate.setDefault(True)
        login.migration_username.setFocus()
