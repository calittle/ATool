"""Preview review gates, saved profiles and independent Data-menu entry point."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QApplication, QMessageBox, QWidget

from atool_qt.file_identifier_dialog import (FileIdentifierDialog, IdentifierProfileDialog,
                                             IdentifierProfilesDialog, PROFILE_KEY)
from atool_qt.occs import CommandResult
from atool_qt.user_settings import UserSettings
from tests import test_file_identifier as fixtures


class IdentifierInterfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        fixture = fixtures.FileIdentifierTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture = fixture
        self.workspace = QWidget()
        self.workspace.settings = QSettings(str(fixture.root / 'settings.ini'), QSettings.Format.IniFormat)
        self.workspace.settings.setValue(PROFILE_KEY, json.dumps(fixture.profiles))
        self.workspace.session = None
        def run(operation, callback):
            try:
                result = operation()
            except Exception as error:
                callback(None, str(error))
            else:
                callback(result, '')
        self.workspace.run_local_job = run
        self.dialog = FileIdentifierDialog(self.workspace)
        self.addCleanup(self.dialog.close)
        self.addCleanup(self.workspace.close)

    def test_scan_without_open_package_displays_mixed_files_and_gates_review(self):
        f = self.fixture
        paths = [f.bill(), f.bill('mixed.json', rates=('E-LPT', 'E-RES')), f.statement(), f.write('unknown.json', {})]
        self.dialog.set_paths(paths)
        self.dialog.scan()
        self.assertEqual(4, len(self.dialog.rows))
        states = {}
        for i in range(self.dialog.tree.topLevelItemCount()):
            item = self.dialog.tree.topLevelItem(i)
            states[item.text(6)] = item.checkState(0)
        self.assertEqual(Qt.CheckState.Checked, states['Ready'])
        self.assertEqual(Qt.CheckState.Unchecked, states['Review'])
        self.assertEqual(Qt.CheckState.Unchecked, states['Unresolved'])
        self.assertIn('2 flagged', self.dialog.status.text())
        self.assertIsNone(self.workspace.session)

    def test_edit_name_applies_only_selected_rows_and_clears_stale_preview(self):
        f = self.fixture
        bill, statement = f.bill(), f.statement()
        self.dialog.set_paths([bill, statement])
        self.dialog.scan()
        first, second = (self.dialog.tree.topLevelItem(i) for i in range(2))
        first.setText(5, 'ReviewedBill_ZH_031226.json')
        second.setCheckState(0, Qt.CheckState.Unchecked)
        with patch('atool_qt.file_identifier_dialog.QMessageBox.question', return_value=QMessageBox.StandardButton.Yes):
            self.dialog.apply()
        self.assertTrue((f.root / 'ReviewedBill_ZH_031226.json').exists())
        self.assertTrue(statement.exists())
        self.assertFalse(bill.exists())
        self.assertFalse(self.dialog.apply_button.isEnabled())
        self.assertEqual([], self.dialog.rows)
        self.assertIn('Renames verified', self.dialog.status.text())

    def test_bulk_conversion_adds_generated_json_and_keeps_failed_xml_selected(self):
        root = self.fixture.root
        existing = self.fixture.bill('a.json')
        xml, bad = root / 'a.XML', root / 'broken.xml'
        xml.write_text('<bill/>')
        bad.write_text('<broken')
        xsd = root / 'schema.xsd'
        xsd.touch()
        settings = UserSettings(root / 'user.json')
        settings.payload['occs'].update(use_static_xsd_conversion=True, static_xsd_path=str(xsd))
        submit = Mock(side_effect=lambda *args, **kwargs: Mock(done=True))
        self.workspace.comms = SimpleNamespace(settings=settings, submit=submit)
        with patch('atool_qt.file_identifier_dialog.QFileDialog.getExistingDirectory', return_value=str(root)):
            self.dialog.select_folder()
        self.assertEqual([str(xml), str(bad)], self.dialog.xml_paths())
        self.assertTrue(self.dialog.convert_button.isEnabled())
        self.dialog.convert_xml()
        conversion = self.dialog.conversion_dialog
        self.addCleanup(conversion.close)
        conversion.run_conversion()
        command, completed = submit.call_args.args
        self.assertEqual(str(xml), command[command.index('--input') + 1])
        self.assertEqual(str(xsd), command[command.index('--xsd') + 1])
        output = Path(command[command.index('--output') + 1])
        self.assertEqual('a.json', output.name)
        self.assertEqual(root, output.parent.parent)
        self.assertTrue(output.parent.name.startswith('Converted JSON-'))
        first, second = [output.with_name(f'{output.stem}-{suffix}.json') for suffix in ('one', 'two')]
        for path in (first, second):
            path.write_bytes(existing.read_bytes())
        completed(CommandResult(0, f'Converted XML to JSON [billId=1]: {first}\n'
                                   f'Converted XML to JSON [billId=2]: {second}', '', None))
        command, completed = submit.call_args.args
        self.assertEqual(str(bad), command[command.index('--input') + 1])
        completed(CommandResult(1, '', 'Malformed XML', None))
        self.assertIn('Malformed XML', conversion.log.toPlainText())
        conversion.close()
        self.assertEqual([str(bad)], self.dialog.xml_paths())
        self.assertEqual(xml.stat().st_mtime_ns, first.stat().st_mtime_ns)
        self.assertEqual('<bill/>', xml.read_text())
        self.assertEqual(existing.read_bytes(), second.read_bytes())
        self.dialog.deduplicate.setChecked(False)
        self.dialog.scan()
        self.assertIn(str(existing), {row['source'] for row in self.dialog.rows})
        self.assertTrue({str(first), str(second)} <= {row['source'] for row in self.dialog.rows})
        self.assertIn('XML files awaiting conversion: 1.', self.dialog.status.text())

    def test_option_changes_require_rescan_and_profile_editor_checks_unique_packages(self):
        self.dialog.set_paths([self.fixture.bill()])
        self.dialog.scan()
        self.dialog.deduplicate.setChecked(False)
        self.assertEqual([], self.dialog.rows)
        self.assertFalse(self.dialog.apply_button.isEnabled())
        editor = IdentifierProfilesDialog(self.dialog, self.fixture.profiles)
        self.addCleanup(editor.close)
        editor.table.item(1, 0).setText('CLP_bills')
        editor.save()
        self.assertIn('unique', editor.status.text())
        self.assertNotEqual(editor.result(), editor.DialogCode.Accepted)

    def test_profile_picker_defaults_to_configured_comms_cache_and_keeps_selected_at(self):
        self.workspace.comms = SimpleNamespace(settings={'comms_cache_dir': '~/comms-cache'})
        with patch('atool_qt.file_identifier_dialog.IdentifierProfilesDialog', wraps=IdentifierProfilesDialog) as constructor, \
                patch.object(IdentifierProfilesDialog, 'exec', return_value=IdentifierProfilesDialog.DialogCode.Rejected):
            self.dialog.edit_profiles()
        self.assertEqual('~/comms-cache', constructor.call_args.kwargs['cache_dir'])
        editor = IdentifierProfilesDialog(self.dialog, self.fixture.profiles, cache_dir='~/comms-cache')
        self.addCleanup(editor.close)
        selected = str(self.fixture.root / 'downloaded-at.json')
        with patch('atool_qt.file_identifier_dialog.QFileDialog.getOpenFileName', return_value=(selected, '')) as browse:
            editor.browse_source()
        self.assertEqual(str(Path.home() / 'comms-cache'), browse.call_args.args[2])
        editor.capture()
        self.assertEqual(selected, editor.profiles[0]['clause_source'])
        self.assertEqual(selected, editor.table.item(0, 4).toolTip())

    def test_profile_picker_without_cache_uses_existing_at_folder_and_cancel_preserves_selection(self):
        editor = IdentifierProfilesDialog(self.dialog, self.fixture.profiles)
        self.addCleanup(editor.close)
        original = editor.table.item(0, 4).text()
        with patch('atool_qt.file_identifier_dialog.QFileDialog.getOpenFileName', return_value=('', '')) as browse:
            editor.browse_source()
        self.assertEqual(str(self.fixture.template.parent), browse.call_args.args[2])
        self.assertEqual(original, editor.table.item(0, 4).text())
        editor.table.item(0, 4).setText('')
        with patch('atool_qt.file_identifier_dialog.QFileDialog.getOpenFileName', return_value=('', '')) as browse:
            editor.browse_source()
        self.assertEqual(str(Path.home() / '.atool' / 'occs-bundles'), browse.call_args.args[2])

    def test_generic_profile_form_locates_package_and_configures_identifiers(self):
        at = self.fixture.write('downloaded-at.json', {'$$Id': 'Invoices', 'Documents': [],
                                                     'Meta': {'clause_library': self.fixture.clauses}})
        form = IdentifierProfileDialog(self.dialog, cache_dir='~/comms-cache')
        self.addCleanup(form.close)
        self.assertEqual('', form.inputs['recognition'].text())
        self.assertFalse(form.fit.isChecked())
        with patch('atool_qt.file_identifier_dialog.QFileDialog.getOpenFileName', return_value=(str(at), '')) as browse:
            form.browse_at()
        self.assertEqual(str(Path.home() / 'comms-cache'), browse.call_args.args[2])
        self.assertEqual('Invoices', form.inputs['package'].text())
        self.assertEqual('Invoices', form.inputs['name'].text())
        for key, value in {'name': 'Domestic invoices', 'recognition': '$.invoice empty false',
                           'tariff_path': '$.invoice.plan', 'language_path': '$.invoice.language',
                           'static_scenario': 'INVOICE'}.items():
            form.inputs[key].setText(value)
        form.save()
        self.assertEqual(form.DialogCode.Accepted, form.result())
        self.assertEqual('Invoices', form.profile['package'])
        self.assertEqual('Domestic invoices', form.profile['name'])
        self.assertEqual('$.invoice.plan', form.profile['tariff_path'])

    def test_add_profile_uses_generic_form_and_preserves_cancelled_changes(self):
        editor = IdentifierProfilesDialog(self.dialog, self.fixture.profiles, cache_dir='~/comms-cache')
        self.addCleanup(editor.close)
        extra = dict(self.fixture.profiles[0], name='Another use of bills', recognition='$.other empty false')
        with patch('atool_qt.file_identifier_dialog.IdentifierProfileDialog') as constructor:
            child = constructor.return_value
            child.exec.return_value = child.DialogCode.Accepted = editor.DialogCode.Accepted
            child.profile = extra
            editor.add()
        self.assertEqual(str(Path.home() / 'comms-cache'), constructor.call_args.kwargs['cache_dir'])
        self.assertEqual(3, len(editor.profiles))
        self.assertEqual('CLP_bills', editor.profiles[2]['package'])
        editor.save()
        self.assertEqual(editor.DialogCode.Accepted, editor.result())
        with patch('atool_qt.file_identifier_dialog.IdentifierProfileDialog') as constructor:
            constructor.return_value.exec.return_value = editor.DialogCode.Rejected
            editor.add()
        self.assertEqual(3, len(editor.profiles))

    def test_no_saved_profiles_starts_empty_and_existing_profile_labels_survive_edit(self):
        self.workspace.settings.remove(PROFILE_KEY)
        dialog = FileIdentifierDialog(self.workspace)
        self.addCleanup(dialog.close)
        self.assertEqual([], dialog.profiles)
        self.assertIn('Add a package profile', dialog.status.text())
        original = self.fixture.profiles[0]
        form = IdentifierProfileDialog(self.dialog, original)
        self.addCleanup(form.close)
        form.inputs['name'].setText('Custom profile')
        form.save()
        self.assertEqual(original['scenario_labels'], form.profile['scenario_labels'])
        self.assertTrue(form.profile['fit_scenario'])

    def test_data_menu_identifier_remains_available_without_package(self):
        from atool_qt.window import WorkspaceWindow
        from atool_qt.user_settings import UserSettings
        window = WorkspaceWindow(self.workspace.settings)
        self.addCleanup(window.close)
        window.comms.settings = UserSettings(self.fixture.root / 'user.json')
        window.comms.settings.payload['application']['confirm_on_quit'] = False
        window.session = None
        self.assertTrue(window.identify_action.isEnabled())
        window.identify_files()
        self.addCleanup(window.identifier_dialog.close)
        self.assertTrue(window.identifier_dialog.isVisible())
        self.assertIsNone(window.session)
