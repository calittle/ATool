"""Settings and configuration behavior; remote commands are captured locally."""
import copy
import json
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QEvent, QSettings, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QMessageBox, QPushButton
from atool_qt.configuration import ConfigLockouts, ConfigPicker, filtered_configs, lockout_window, login_args, normalize_configs
from atool_qt.occs import CommandResult
from atool_qt.session import demo_session
from atool_qt.user_settings import SettingsDialog, UserSettings


def config_result():
    return {'configs': [{'id': '10', 'shortName': 'Alpha', 'name': 'A', 'status': 'Open'},
                        {'id': '20', 'shortName': 'Beta', 'status': 'Open'},
                        {'id': '30', 'shortName': 'Old', 'status': 'Closed'}]}


class SettingsStorageTests(unittest.TestCase):
    def test_bare_path_match_default_for_new_and_existing_settings(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'user.json'
            self.assertIs(True, UserSettings(path).get('bare_paths_require_match'))
            path.write_text(json.dumps({'occs': {'session_alias': 'np'}}))
            settings = UserSettings(path)
            self.assertIs(True, settings.get('bare_paths_require_match'))
            settings.payload['occs']['bare_paths_require_match'] = False
            settings.save()
            self.assertIs(False, UserSettings(path).get('bare_paths_require_match'))

    def test_language_defaults_and_validation(self):
        with tempfile.TemporaryDirectory() as temporary:
            settings = UserSettings(Path(temporary) / 'settings.json')
            language = settings.section('language')
            mapping = '$.billPrint.billDetails.cmElements.billLanguagePreference'
            self.assertNotIn('mapping', language)
            self.assertEqual([{'package': 'CLP_bills', 'mapping': mapping}], language['package_mapping'])
            self.assertEqual([{'label': 'English', 'data': 'ENGLISH', 'short_name': 'EN'},
                              {'label': 'Chinese', 'data': 'CHINESE', 'short_name': 'ZF'}],
                             language['display_mapping'])
            for field, value in [('label', ''), ('data', ''), ('data', 'ENGLISH'),
                                 ('short_name', 'en'), ('short_name', '../ZF'), ('short_name', 'Z/F'),
                                 ('short_name', 'ZF.'), ('short_name', '')]:
                with self.subTest(field=field, value=value):
                    payload = copy.deepcopy(settings.payload)
                    payload['language']['display_mapping'][1][field] = value
                    with self.assertRaises(ValueError):
                        settings.save(payload)
            for mapping in ('', '$', '$..language', '$.bills[*].language', '@.language'):
                payload = copy.deepcopy(settings.payload)
                payload['language']['package_mapping'][0]['mapping'] = mapping
                with self.subTest(mapping=mapping), self.assertRaisesRegex(ValueError, 'Language mapping'):
                    settings.save(payload)
            settings.save()
            self.assertEqual(language, UserSettings(settings.path).section('language'))

    def test_legacy_language_mapping_migrates_without_overwriting_package_mappings(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'settings.json'
            for packages in (None, [{'package': 'Custom', 'mapping': '$.custom'}]):
                language = {'mapping': '$.legacy', 'display_mapping': [
                    {'label': 'French', 'data': 'FR', 'short_name': 'FR'}]}
                if packages is not None:
                    language['package_mapping'] = packages
                path.write_text(json.dumps({'language': language}))
                settings = UserSettings(path)
                migrated = settings.section('language')
                self.assertNotIn('mapping', migrated)
                self.assertEqual(packages if packages is not None else [
                    {'package': 'CLP_bills', 'mapping': '$.legacy'}], migrated['package_mapping'])
                self.assertEqual(language['display_mapping'], migrated['display_mapping'])
                settings.save()
                self.assertEqual(migrated, UserSettings(path).section('language'))

    def test_package_language_mapping_validation(self):
        with tempfile.TemporaryDirectory() as temporary:
            settings = UserSettings(Path(temporary) / 'settings.json')
            for packages in ({}, [{}], [{'package': '', 'mapping': '$.lang'}],
                             [{'package': 'Bill', 'mapping': '$.lang'},
                              {'package': 'Bill', 'mapping': '$.other'}]):
                payload = copy.deepcopy(settings.payload)
                payload['language']['package_mapping'] = packages
                with self.subTest(packages=packages), self.assertRaises(ValueError):
                    settings.save(payload)
            settings.payload['language']['package_mapping'] = []
            settings.save()

    def test_defaults_unknown_settings_validation_and_external_conflict(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'settings.json'
            path.write_text(json.dumps({'occs': {'session_alias': 'np', 'custom': [1]}, 'extra': {'keep': True}}))
            settings = UserSettings(path)
            self.assertTrue(settings.section('application')['confirm_on_quit'])
            self.assertIs(False, settings.get('check_jsonpath_length'))
            self.assertEqual('pp', settings.get('config_target_session_alias'))
            changed = copy.deepcopy(settings.payload)
            changed['occs']['config_id_filter'] = '['
            with self.assertRaisesRegex(ValueError, 'regular expression'):
                settings.save(changed)
            settings.payload['occs']['request_timeout_seconds'] = 120
            settings.save()
            saved = json.loads(path.read_text())
            self.assertEqual({'keep': True}, saved['extra'])
            self.assertEqual([1], saved['occs']['custom'])
            self.assertEqual(120000, settings.timeout_ms)
            settings.payload['occs']['request_timeout_seconds'] = 90
            path.write_text('{}')
            with self.assertRaisesRegex(ValueError, 'changed outside'):
                settings.save()
            self.assertEqual('{}', path.read_text())

    def test_two_windows_merge_routine_saves_and_preserve_unknown_settings(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'settings.json'
            first, second = UserSettings(path), UserSettings(path)
            first.payload['occs']['last_preview_render_types'] = ['HTML']
            first.payload['external_extra'] = {'keep': [1, 2]}
            first.save()
            second.payload['occs']['last_preview_timeout_seconds'] = 220
            second.save()
            saved = UserSettings(path)
            self.assertEqual(saved.get('last_preview_render_types'), ['HTML'])
            self.assertEqual(saved.get('last_preview_timeout_seconds'), 220)
            self.assertEqual(saved.payload['external_extra'], {'keep': [1, 2]})
            self.assertEqual(second.payload, saved.payload)
            first.payload['diagnostics']['debug_logging'] = True
            first.save()
            self.assertEqual(UserSettings(path).get('last_preview_timeout_seconds'), 220)

    def test_two_windows_same_setting_conflict_preserves_disk_and_pending_edit(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'settings.json'
            first, second = UserSettings(path), UserSettings(path)
            first.payload['occs']['last_preview_render_types'] = ['HTML']
            second.payload['occs']['last_preview_render_types'] = ['TEXT']
            first.save()
            before = path.read_bytes()
            with self.assertRaisesRegex(ValueError, 'changed outside'):
                second.save()
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(second.get('last_preview_render_types'), ['TEXT'])
            self.assertFalse(Path(str(path) + '.lock').exists())

    def test_repeated_save_does_not_rewrite_unchanged_settings(self):
        with tempfile.TemporaryDirectory() as temporary:
            settings = UserSettings(Path(temporary) / 'settings.json')
            settings.save()
            with patch('atool_qt.user_settings.write_files') as write:
                settings.save()
            write.assert_not_called()

    def test_settings_keeps_only_previous_saved_contents_as_backup(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / '.settings.json'
            settings = UserSettings(path)
            settings.save()
            self.assertEqual([], list(path.parent.glob('.settings_backup_*.json')))
            for timeout in (100, 200, 300):
                before = path.read_bytes()
                settings.payload['occs']['request_timeout_seconds'] = timeout
                settings.save()
                backups = list(path.parent.glob('.settings_backup_*.json'))
                self.assertEqual(1, len(backups))
                self.assertEqual(before, backups[0].read_bytes())

    def test_unchanged_save_prunes_existing_settings_backups_only(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / '.settings.json'
            settings = UserSettings(path)
            settings.save()
            older = path.parent / '.settings_backup_2026-01-01_00-00-00_000000.json'
            newest = path.parent / '.settings_backup_2026-01-02_00-00-00_000000.json'
            unrelated = [path.parent / name for name in (
                '.settings_backup_manual.json', 'AT_backup_2026-01-01_00-00-00_000000.json',
                '.settings-other_backup_2026-01-01_00-00-00_000000.json')]
            for backup in [older, newest, *unrelated]:
                backup.write_bytes(b'original')
            settings.save()
            self.assertFalse(older.exists())
            for backup in [newest, *unrelated]:
                self.assertEqual(b'original', backup.read_bytes())

    def test_failed_settings_save_keeps_existing_backups(self):
        with tempfile.TemporaryDirectory() as temporary:
            settings = UserSettings(Path(temporary) / '.settings.json')
            settings.save()
            backups = [settings.path.parent / f'.settings_backup_2026-01-0{day}_00-00-00_000000.json'
                       for day in (1, 2)]
            for backup in backups:
                backup.write_bytes(b'recovery')
            before = settings.path.read_bytes()
            settings.payload['occs']['request_timeout_seconds'] = 123
            with patch('atool_qt.user_settings.write_files', side_effect=OSError('save failed')):
                with self.assertRaisesRegex(OSError, 'save failed'):
                    settings.save()
            self.assertEqual(before, settings.path.read_bytes())
            for backup in backups:
                self.assertEqual(b'recovery', backup.read_bytes())

    def test_invalid_external_settings_are_not_overwritten(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'settings.json'
            settings = UserSettings(path)
            settings.save()
            path.write_text('{invalid')
            settings.payload['diagnostics']['debug_logging'] = True
            with self.assertRaisesRegex(ValueError, 'changed outside'):
                settings.save()
            self.assertEqual(path.read_text(), '{invalid')

    def test_locks_windows_boundaries_and_concurrent_changes(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = ConfigLockouts(Path(temporary) / 'lockouts.json')
            payload = store.read()
            payload['locked_config_ids'] = ['AbC']
            payload['extra'] = 'preserved'
            payload['lockout_windows'].append(lockout_window('2026-10-08', '10:00', 'America/New_York', 60))
            store.save(payload)
            self.assertIn('locked', store.message('abc', 'Alpha'))
            self.assertIn('window', store.message('other', now=datetime(2026, 10, 8, 14, 0, tzinfo=timezone.utc)))
            self.assertEqual('', store.message('other', now=datetime(2026, 10, 8, 15, 0, tzinfo=timezone.utc)))
            self.assertEqual('preserved', store.read()['extra'])
            store.path.write_text('{}')
            with self.assertRaisesRegex(ValueError, 'changed'):
                store.save(payload)
            with self.assertRaisesRegex(ValueError, 'Duration'):
                lockout_window('2026-10-08', '10:00', 'UTC', 0)

    def test_config_normalization_filter_and_saved_login_target(self):
        configs = normalize_configs(config_result())
        self.assertEqual(['Alpha', 'Beta'], [config['shortName'] for config in filtered_configs(configs)])
        self.assertEqual(['Alpha'], [config['shortName'] for config in filtered_configs(configs, 'Alpha|10')])
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'session.json'
            path.write_text(json.dumps({'aliases': {'pp': 'target'}, 'sessions': {'target': {
                'customer': 'Customer', 'region': 'Region', 'tenancy': 'Tenancy', 'token': 'not-read'}}}))
            self.assertEqual(['login', '--session', 'pp', '--customer', 'Customer', '--region', 'Region', '--tenancy', 'Tenancy'], login_args('pp', path))
            self.assertNotIn('not-read', str(login_args('pp', path)))


class SettingsConfigInterfaceTests(unittest.TestCase):
    def test_bare_path_setting_persists_and_remaps_current_session(self):
        from atool_qt.session import PackageSession
        from atool_qt.window import condition_details
        path = "$..customerContactDetails[?(@.contactType == 'CM-CMPLTRCH')]"
        session = PackageSession.from_payload({'Documents': [{
            '$$Id': 'Letter', 'Condition': path}], 'Fields': []})
        session.clauses = [{'name': 'Contact', 'expression': path}]
        session.map_data({'billPrint': {}}, 'bill.json')
        self.window.set_session(session)
        self.assertFalse(session.documents[0]['triggered'])
        original = copy.deepcopy(session.payload)
        for enabled in (False, True):
            dialog = SettingsDialog(self.window)
            self.addCleanup(dialog.close)
            control = dialog.controls[('occs', 'bare_paths_require_match')]
            advanced = dialog.tabs.widget(next(i for i in range(dialog.tabs.count())
                                               if dialog.tabs.tabText(i) == 'Advanced'))
            self.assertTrue(advanced.isAncestorOf(control))
            self.assertEqual(not enabled, control.isChecked())
            control.setChecked(enabled)
            dialog.save()
            self.assertEqual(QDialog.DialogCode.Accepted, dialog.result(), dialog.status.text())
            self.assertIs(enabled, UserSettings(self.root / 'user.json').get('bare_paths_require_match'))
            self.assertEqual(not enabled, session.documents[0]['triggered'])
            self.assertEqual(not enabled, condition_details(session, path)['passed'])
            self.assertEqual(original, session.payload)
            self.assertEqual(enabled, self.window.data.bare_paths_require_match)
            self.window.favorites.set_session(session, {'clauses': ['Contact']})
            self.assertEqual(not enabled, self.window.favorites.rows[0][3])
            self.window.data.mode.setCurrentText('Condition')
            self.window.data.search.setText(path)
            self.window.data.run_search()
            self.assertEqual('FAIL' if enabled else 'PASS', self.window.data.tree.topLevelItem(0).text(1))

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from atool_qt.window import WorkspaceWindow
        login_target = patch('atool_qt.configuration.login_args', side_effect=lambda alias: ['login', '--session', alias])
        login_target.start()
        self.addCleanup(login_target.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.window = WorkspaceWindow(QSettings(str(self.root / 'qt.ini'), QSettings.Format.IniFormat))
        settings = UserSettings(self.root / 'user.json')
        settings.payload['application']['confirm_on_quit'] = False
        settings.payload['occs'].update(shared_workspace_dir=str(self.root / 'shared'), session_alias='default', config_source_session_alias='np', config_target_session_alias='pp')
        settings.save()
        self.window.comms.settings = settings
        self.window.set_session(demo_session())
        self.addCleanup(self.finish)

    def finish(self):
        self.window.comms.settings.payload['application']['confirm_on_quit'] = False
        with patch('atool_qt.authoring.QMessageBox.question', return_value=QMessageBox.StandardButton.Discard):
            self.window.close()

    def test_language_settings_table_add_remove_and_persist(self):
        dialog = SettingsDialog(self.window)
        self.addCleanup(dialog.close)
        self.assertIn('Language', [dialog.tabs.tabText(index) for index in range(dialog.tabs.count())])
        self.assertEqual(dialog.language_table.rowCount(), 2)
        dialog.add_language_button.click()
        self.assertEqual(dialog.language_table.rowCount(), 3)
        dialog.save()
        self.assertIn('Each language requires', dialog.status.text())
        self.assertEqual(dialog.language_table.columnCount(), 3)
        for column, value in enumerate(('French', 'FRENCH', 'FR')):
            dialog.language_table.item(2, column).setText(value)
        dialog.language_table.selectRow(1)
        dialog.remove_language_button.click()
        self.assertEqual(dialog.language_table.rowCount(), 2)
        dialog.package_language_table.item(0, 1).setText('$.language')
        dialog.save()
        saved = UserSettings(self.root / 'user.json').section('language')
        self.assertEqual(saved['package_mapping'], [{'package': 'CLP_bills', 'mapping': '$.language'}])
        self.assertEqual(saved['display_mapping'][1],
                         {'label': 'French', 'data': 'FRENCH', 'short_name': 'FR'})

    def test_package_language_table_add_remove_and_persist(self):
        dialog = SettingsDialog(self.window)
        self.addCleanup(dialog.close)
        self.assertEqual(dialog.package_language_table.rowCount(), 1)
        dialog.add_package_language_button.click()
        dialog.save()
        self.assertIn('Package Name', dialog.status.text())
        for column, value in enumerate(('OtherPackage', '$.otherLanguage')):
            dialog.package_language_table.item(1, column).setText(value)
        dialog.package_language_table.selectRow(0)
        dialog.remove_package_language_button.click()
        dialog.save()
        self.assertEqual(UserSettings(self.root / 'user.json').section('language')['package_mapping'],
                         [{'package': 'OtherPackage', 'mapping': '$.otherLanguage'}])

    def test_settings_dialog_persists_hierarchy_and_quit_cancel(self):
        window = self.window
        window.documents.matched_only.setChecked(False)
        dialog = SettingsDialog(window)
        check = dialog.controls[('occs', 'check_jsonpath_length')]
        self.assertFalse(check.isChecked())
        check.setChecked(True)
        dialog.controls[('document_display', 'collapse')].setChecked(True)
        dialog.controls[('occs', 'session_alias')].setText('new')
        dialog.controls[('occs', 'request_timeout_seconds')].setValue(90)
        dialog.save()
        self.assertIs(True, UserSettings(self.root / 'user.json').get('check_jsonpath_length'))
        self.assertEqual('new', window.comms.settings.get('session_alias'))
        self.assertTrue(window.documents.hierarchy)
        self.assertEqual(1, window.documents.tree.topLevelItemCount())
        self.assertEqual(4, len(list(window.documents.items())))
        window.select_name(window.documents, 'BILL_CREDIT')
        self.assertEqual('BILL_CREDIT', window.selected_record('documents')['name'])
        self.assertTrue(window.documents.tree.topLevelItem(0).isExpanded())
        window.documents.search.setText('credit')
        self.assertFalse(window.documents.tree.topLevelItem(0).isHidden())
        window.comms.settings.payload['application']['confirm_on_quit'] = True
        with patch('atool_qt.user_settings.QMessageBox.question', return_value=QMessageBox.StandardButton.Cancel):
            self.assertFalse(window.close())
        window.comms.settings.payload['application']['confirm_on_quit'] = False
        self.assertTrue(window.confirm_quit())
        self.assertEqual(90, json.loads((self.root / 'user.json').read_text())['occs']['request_timeout_seconds'])

    def test_lock_blocks_close_and_migration_even_when_command_uses_short_name(self):
        window = self.window
        self.assertTrue(window.set_active_config({'id': '10', 'shortName': 'Alpha'}))
        with patch('atool_qt.configuration.QMessageBox.question', return_value=QMessageBox.StandardButton.Yes), patch.object(window, 'require_shared_sync', return_value=True):
            self.assertTrue(window.toggle_config_lock('10', 'Alpha'))
        self.assertEqual('Unlock', window.config_actions['Lock'].text())
        with patch.object(window, 'run_comms_operation') as command:
            dialog = ConfigPicker(window, [], 'close', 'np')
            self.assertFalse(window.close_config('np', 'Alpha', 'Alpha', protection_id='10', host=dialog))
            self.assertIn('locked', dialog.page.findChild(QLabel).text())
            window.migrate_config()
            self.assertIn('locked', window.migrate_config_dialog.page.findChild(QLabel).text())
            window.migrate_config_dialog.close()
        command.assert_not_called()
        with patch('atool_qt.configuration.QMessageBox.question', return_value=QMessageBox.StandardButton.Yes), patch.object(window, 'require_shared_sync', return_value=False):
            self.assertFalse(window.toggle_config_lock('10', 'Alpha'))
        self.assertTrue(window.config_is_locked('10'))

    def test_create_list_selection_close_and_migration_command_contracts(self):
        window = self.window
        calls = []
        result = CommandResult(0, '', '', config_result())
        def command(title, args, callback=None, **kwargs):
            calls.append(args)
            if callback:
                callback(result)
        with patch.object(window, 'run_comms_operation', side_effect=command):
            window.load_configs('set')
            self.assertEqual(['list-configs', '--timeout', '360000', '--session', 'default'], calls[-1])
            window.config_dialog.picker.setCurrentIndex(1)
            window.config_dialog.submit()
            self.assertEqual('20', window.comms.settings.get('last_config_id'))
            window.load_configs('close')
            self.assertIn('np', calls[-1])
            dialog = window.config_dialog
            dialog.picker.setCurrentIndex(0)
            dialog.show()
            QTest.keyClick(dialog.picker.lineEdit(), Qt.Key.Key_Return)
            self.assertEqual('list-configs', calls[-1][0])
            self.assertIn('Close Alpha', dialog.page.findChild(QLabel).text())
            QTest.keyClick(dialog, Qt.Key.Key_Return)
            self.assertEqual(['close-config', '--session', 'np', '--config-id', 'Alpha'], calls[-1])
            self.assertIs(window.config_dialog, dialog)
            self.assertIn('Alpha closed', dialog.page.findChild(QLabel).text())
            with patch('atool_qt.configuration.login_args', side_effect=lambda alias: ['login', '--session', alias]), \
                    patch('atool_qt.migration_login.remembered_migration_login', return_value=''):
                next(button for button in dialog.page.findChildren(QPushButton)
                     if button.text() == 'Review Migration').click()
                self.assertEqual('close-config', calls[-1][0])
                QTest.keyClick(dialog, Qt.Key.Key_Return)
            self.assertEqual(['pp', 'np', 'default'], [args[args.index('--session') + 1] for args in calls[-4:-1]])
            self.assertEqual(['migrate', '--source-session', 'np', '--target-session', 'pp'], calls[-1])
        window.create_config()
        dialog = window.create_config_dialog
        dialog.short_name.setText('Created')
        dialog.description.setText('Description')
        created = CommandResult(0, '', '', {'config': {'id': '99', 'shortName': 'Created'}})
        def create_command(title, args, callback=None, **kwargs):
            calls.append(args)
            callback(created)
        with patch.object(window, 'run_comms_operation', side_effect=create_command):
            QTest.keyClick(dialog.short_name, Qt.Key.Key_Return)
            self.assertNotEqual('create-config', calls[-1][0])
            self.assertIn('Created', dialog.page.findChild(QLabel).text())
            QTest.keyClick(dialog, Qt.Key.Key_Return)
            self.assertIn('is now the active configuration', dialog.page.findChild(QLabel).text())
        dialog.close()
        self.assertEqual(['create-config', '--short-name', 'Created', '--name', 'Created', '--desc', 'Description', '--timeout', '360000'], calls[-1])
        self.assertEqual('99', window.comms.settings.get('last_config_id'))
        self.assertEqual('Active: Created', window.active_config_action.text())

    def test_create_keeps_progress_success_and_cancellation_in_the_same_window(self):
        cli = self.root / 'fake-create-config'
        cli.write_text(f"#!{sys.executable}\n"
                       "import json, sys\n"
                       "short = sys.argv[sys.argv.index('--short-name') + 1]\n"
                       "print(json.dumps({'config': {'id': '88', 'shortName': short}}))\n")
        cli.chmod(0o755)
        self.window.comms.settings.payload['occs']['cli_path'] = str(cli)
        for cancel in (True, False):
            self.window.create_config()
            dialog = self.window.create_config_dialog
            self.app.setActiveWindow(dialog)
            dialog.short_name.setText('Inline')
            QTest.keyClick(dialog.short_name, Qt.Key.Key_Return)
            confirm = next(button for button in dialog.page.findChildren(QPushButton)
                           if button.text() == 'Create Config')
            repeat = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier, '', True)
            QApplication.sendEvent(confirm, repeat)
            self.assertIsNone(dialog.operation)
            QTest.keyClick(confirm, Qt.Key.Key_Return)
            operation = dialog.operation
            self.assertIs(operation.window(), dialog)
            self.assertIs(dialog.page, operation)
            job = operation.job
            if cancel:
                QTest.keyClick(dialog, Qt.Key.Key_Escape)
            deadline = time.monotonic() + 5
            while not job.done and time.monotonic() < deadline:
                self.app.processEvents()
                time.sleep(0.01)
            self.assertTrue(job.done)
            self.assertTrue(dialog.isVisible())
            self.assertIsNone(dialog.operation)
            result = dialog.page.findChild(QLabel).text()
            if cancel:
                self.assertIn('Create canceled', result)
                self.assertNotEqual('88', self.window.comms.settings.get('last_config_id'))
            else:
                self.assertIn('now the active configuration', result)
                self.assertEqual('88', self.window.comms.settings.get('last_config_id'))
            dialog.close()

    def test_add_remove_lockout_dialog_updates_same_shared_store(self):
        window = self.window
        window.open_config_lockouts()
        dialog = window.lockouts_dialog
        dialog.add()
        with patch.object(window, 'require_shared_sync', return_value=True):
            dialog.add_dialog.save()
        self.assertEqual(1, dialog.tree.topLevelItemCount())
        dialog.tree.setCurrentItem(dialog.tree.topLevelItem(0))
        with patch.object(window, 'require_shared_sync', return_value=True), patch('atool_qt.configuration.QMessageBox.question', return_value=QMessageBox.StandardButton.Yes):
            dialog.remove()
        self.assertEqual([], window.lockouts().read()['lockout_windows'])
        dialog.close()

    def test_open_settings_cancel_preserves_active_settings_and_manual_view(self):
        from PySide6.QtWidgets import QDialogButtonBox
        window=self.window
        window.toggle_document_view()
        hierarchy=window.documents.hierarchy
        active=window.comms.settings
        before=copy.deepcopy(active.payload)
        original=active.path.read_bytes()
        window.open_user_settings()
        dialog=window.user_settings_dialog
        self.assertIs(window.comms.settings,active)
        self.assertEqual(window.documents.hierarchy,hierarchy)
        self.assertEqual(dialog.controls[('document_display','collapse')].isChecked(),hierarchy)
        dialog.controls[('occs','session_alias')].setText('cancelled')
        dialog.controls[('document_display','collapse')].setChecked(not hierarchy)
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Cancel).click()
        self.assertIs(window.comms.settings,active)
        self.assertEqual(active.payload,before)
        self.assertEqual(active.path.read_bytes(),original)
        self.assertEqual(window.documents.hierarchy,hierarchy)

    def test_settings_all_browse_buttons_update_only_their_draft_field(self):
        from PySide6.QtWidgets import QFileDialog
        dialog=SettingsDialog(self.window)
        directory_keys={'work_dir','shared_workspace_dir','models_dir','comms_cache_dir','log_directory','output_dir','tools_path','suite_dir','migration_records_dir'}
        for key,button in dialog.browse_controls.items():
            widget=dialog.controls[key]
            old=widget.text()
            choice=str(self.root/(key[1]+' chosen'))
            with patch.object(QFileDialog,'getExistingDirectory',return_value=choice) as directory,patch.object(QFileDialog,'getOpenFileName',return_value=(choice,'')) as file:
                button.click()
                self.assertEqual(widget.text(),choice)
                (directory if key[1] in directory_keys else file).assert_called_once()
            with patch.object(QFileDialog,'getExistingDirectory',return_value=''),patch.object(QFileDialog,'getOpenFileName',return_value=('','')):
                button.click()
                self.assertEqual(widget.text(),choice)
        self.assertGreaterEqual(len(dialog.browse_controls),7)
        dialog.reject()

    def test_log_settings_save_and_apply_without_restart(self):
        dialog = SettingsDialog(self.window)
        dialog.controls[('diagnostics', 'activity_backlog_kib')].setValue(64)
        dialog.controls[('diagnostics', 'log_file_max_mib')].setValue(1)
        dialog.controls[('diagnostics', 'log_backup_count')].setValue(2)
        folder = self.root / 'activity logs'
        dialog.controls[('diagnostics', 'log_directory')].setText(str(folder))
        dialog.save()
        activity = self.window.activity
        self.assertEqual(activity.backlog_bytes, 64 * 1024)
        self.assertEqual(activity.file_log.path, folder / 'atool.log')
        self.assertEqual(activity.file_log.max_bytes, 1024 * 1024)
        self.assertEqual(activity.file_log.backups, 2)
        saved = UserSettings(self.window.comms.settings.path)
        self.assertEqual(saved.section('diagnostics')['log_directory'], str(folder))

    def test_top_level_activity_menu_mirrors_activity_actions(self):
        menu = self.window.activity_menu
        self.assertIn(menu.menuAction(), self.window.menuBar().actions())
        self.assertEqual(menu.title(), '&Activity')
        actions = [action for action in menu.actions() if not action.isSeparator()]
        self.assertEqual(actions, list(self.window.activity.menu_actions.values()))

    def test_sso_sign_in_action_and_settings_are_exposed(self):
        dialog = SettingsDialog(self.window)
        self.addCleanup(dialog.close)
        self.assertEqual(dialog.controls[('occs', 'sso_timeout_seconds')].value(), 300)
        self.assertIn(('occs', 'sso_browser_path'), dialog.browse_controls)
        self.window.comms_login_action.trigger()
        login = self.window.comms_login_dialog
        self.addCleanup(login.close)
        self.assertTrue(login.isVisible())
        self.window.comms_login_action.trigger()
        self.assertIs(self.window.comms_login_dialog, login)

    def test_settings_save_installs_validated_draft_and_reopen_can_resolve_file_conflict(self):
        from PySide6.QtWidgets import QDialogButtonBox
        window=self.window
        active=window.comms.settings
        window.open_user_settings()
        dialog=window.user_settings_dialog
        dialog.controls[('occs','session_alias')].setText('new-alias')
        payload=json.loads(active.path.read_text());payload['external_unknown']={'keep':True}
        active.path.write_text(json.dumps(payload))
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save).click()
        self.assertIn('changed',dialog.status.text())
        self.assertIs(window.comms.settings,active)
        dialog.reject()
        window.open_user_settings()
        dialog=window.user_settings_dialog
        dialog.controls[('occs','session_alias')].setText('new-alias')
        dialog.controls[('document_display','collapse')].setChecked(True)
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save).click()
        self.assertIs(window.comms.settings,dialog.store)
        self.assertEqual(window.comms.settings.get('session_alias'),'new-alias')
        self.assertTrue(window.settings.value('documentHierarchy',type=bool))
        self.assertEqual(json.loads(active.path.read_text())['external_unknown'],{'keep':True})

    def test_lockout_calendar_timezone_duration_and_actual_save_cancel_buttons(self):
        from PySide6.QtCore import QDate, QTime
        from PySide6.QtWidgets import QDialogButtonBox, QPushButton
        window = self.window
        window.open_config_lockouts()
        dialog = window.lockouts_dialog
        buttons = {button.text(): button for button in dialog.findChildren(QPushButton)}
        buttons['Add…'].click()
        draft = dialog.add_dialog
        draft.date.setDate(QDate(2026, 12, 31))
        calendar = draft.date.calendarWidget()
        calendar.setCurrentPage(2026, 12)
        calendar.showNextMonth()
        self.assertEqual((2027, 1), (calendar.yearShown(), calendar.monthShown()))
        calendar.showPreviousMonth()
        self.assertEqual((2026, 12), (calendar.yearShown(), calendar.monthShown()))
        draft.time.setTime(QTime(23, 30))
        draft.zone.setCurrentText('America/New_York')
        draft.minutes.setValue(120)
        self.assertEqual({'start': '2026-12-31T23:30:00-05:00', 'end': '2027-01-01T01:30:00-05:00',
                          'timezone': 'America/New_York'}, draft.value())
        self.assertIn('Your local time', draft.status.text())
        save = draft.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save)
        with patch.object(window, 'require_shared_sync', return_value=False):
            save.click()
        self.assertTrue(draft.isVisible())
        self.assertEqual([], window.lockouts().read()['lockout_windows'])
        with patch.object(window, 'require_shared_sync', return_value=True):
            save.click()
        self.assertFalse(draft.isVisible())
        self.assertEqual(1, dialog.tree.topLevelItemCount())
        original = window.lockouts().path.read_bytes()
        dialog.tree.setCurrentItem(dialog.tree.topLevelItem(0))
        with patch('atool_qt.configuration.QMessageBox.question', return_value=QMessageBox.StandardButton.No):
            buttons['Remove'].click()
        self.assertEqual(original, window.lockouts().path.read_bytes())
        buttons['Add…'].click()
        dialog.add_dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Cancel).click()
        self.assertEqual(original, window.lockouts().path.read_bytes())
        buttons['Refresh'].click()
        self.assertEqual(1, dialog.tree.topLevelItemCount())
        dialog.tree.setCurrentItem(dialog.tree.topLevelItem(0))
        with patch('atool_qt.configuration.QMessageBox.question', return_value=QMessageBox.StandardButton.Yes), patch.object(window, 'require_shared_sync', return_value=True):
            buttons['Remove'].click()
        self.assertEqual([], window.lockouts().read()['lockout_windows'])
        dialog.close()
        self.assertFalse(dialog.isVisible())

    def test_config_list_actual_buttons_filter_selection_and_lock_state(self):
        window = self.window
        dialog = ConfigPicker(window, filtered_configs(normalize_configs(config_result())), 'list', 'np')
        dialog.show()
        self.assertFalse(dialog.lock_button.isEnabled())
        self.assertFalse(dialog.submit_button.isEnabled())
        self.assertEqual('Beta', dialog.tree.topLevelItem(0).text(1))
        selected = dialog.tree.topLevelItem(0)
        dialog.tree.setCurrentItem(selected)
        with patch('atool_qt.configuration.QMessageBox.question', return_value=QMessageBox.StandardButton.Yes), patch.object(window, 'require_shared_sync', return_value=True):
            dialog.lock_button.click()
        self.assertEqual('Unlock Configuration', dialog.lock_button.text())
        self.assertEqual('Beta', dialog.current()['shortName'])
        self.assertTrue(window.config_is_locked('20'))
        with patch.object(window, 'run_comms_operation') as command:
            dialog.submit_button.click()
        command.assert_not_called()
        self.assertIn('locked', dialog.status.text())
        dialog.search.setText('Alpha')
        self.assertIsNone(dialog.current())
        self.assertFalse(dialog.lock_button.isEnabled())
        self.assertFalse(dialog.submit_button.isEnabled())
        dialog.search.clear()
        dialog.tree.setCurrentItem(dialog.tree.topLevelItem(0))
        with patch('atool_qt.configuration.QMessageBox.question', return_value=QMessageBox.StandardButton.Yes), patch.object(window, 'require_shared_sync', return_value=True):
            dialog.lock_button.click()
        self.assertFalse(window.config_is_locked('20'))
        self.assertEqual('Lock Configuration', dialog.lock_button.text())
        with patch.object(window, 'close_config', return_value=True) as close:
            dialog.submit_button.click()
            close.assert_not_called()
            next(button for button in dialog.page.findChildren(QPushButton)
                 if button.text() == 'Close Configuration').click()
        close.assert_called_once_with('np', '20', 'Beta', protection_id='20', host=dialog)
        dialog.close()
