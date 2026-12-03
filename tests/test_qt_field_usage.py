"""Field usage UI contract, connection selection, cancellation and evidence."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication
from atool_qt.field_usage import FieldUsageDialog
from atool_qt.occs import CommandResult
from atool_qt.session import demo_session
from atool_qt.user_settings import UserSettings
from atool_qt.window import WorkspaceWindow


class FakeJob:
    done = False
    cancelled = False

    def cancel(self):
        self.cancelled = True


class FieldUsageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cache = self.root / 'cache'
        self.cache.mkdir()
        self.window = WorkspaceWindow(QSettings(str(self.root / 'qt.ini'), QSettings.Format.IniFormat))
        settings = UserSettings(self.root / 'user.json')
        settings.payload['application']['confirm_on_quit'] = False
        settings.payload['occs'].update(comms_cache_dir=str(self.cache), session_alias='chosen environment')
        self.window.comms.settings = settings
        self.window.set_session(demo_session())
        self.calls = []
        runner = patch.object(self.window.comms, 'submit', side_effect=self.submit)
        runner.start()
        self.addCleanup(runner.stop)
        self.addCleanup(self.close)

    def submit(self, args, callback, **kwargs):
        job = FakeJob()
        self.calls.append((args, callback, job, kwargs))
        return job

    def close(self):
        for d in getattr(self.window, 'field_usage_dialogs', []):
            d.close()
        self.window.confirm_discard = lambda: True
        self.window.close()
        self.app.clipboard().clear()

    def dialog(self):
        d = FieldUsageDialog(self.window, 'Account')
        self.addCleanup(d.close)
        return d

    def complete(self, index=0, value=None, code=0, stderr=''):
        args, callback, job, _ = self.calls[index]
        job.done = True
        callback(CommandResult(code, '', stderr, value))

    def report(self):
        return {'ok': True, 'markdown': '# Account\n\nPotential usage.', 'matches': [
            {'kind': 'output', 'owner': 'Content:Welcome', 'version': 'v1',
             'file': 'contents/Welcome/versions/v1/a.blob', 'location': 'blob:3', 'evidence': '<comms-data>$Data{"Id":"Account"}</comms-data>'}],
            'affectedResources': ['Content:Welcome', 'Package:Billing'], 'warnings': ['Missing layouts cache.']}

    def test_scan_renders_evidence_coverage_and_export(self):
        d = self.dialog()
        d.find_button.click()
        self.assertEqual(['field-usage', 'Account', '--cache', str(self.cache), '--json', '--latest-version'], self.calls[0][0])
        self.assertEqual('read', self.calls[0][3]['channel'])
        self.assertFalse(d.refresh_button.isEnabled())
        self.complete(value=self.report())
        self.assertEqual(1, d.matches.topLevelItemCount())
        self.assertIn('$Data', d.evidence.toPlainText())
        self.assertIn('Package:Billing', d.impact.toPlainText())
        self.assertIn('Missing layouts', d.status.text())
        d.copy_button.click()
        self.assertEqual(self.report()['markdown'], self.app.clipboard().text())
        output = self.root / 'usage.md'
        with patch('atool_qt.field_usage.QFileDialog.getSaveFileName', return_value=(str(output), '')):
            d.save_button.click()
        self.assertEqual(self.report()['markdown'], output.read_text())
        d.field.setText('Different')
        self.assertFalse(d.copy_button.isEnabled())
        self.assertEqual(0, d.matches.topLevelItemCount())

    def test_refresh_selected_connection_and_cancel_ignores_late_result(self):
        d = self.dialog()
        d.refresh_button.click()
        args = self.calls[0][0]
        self.assertIn('--refresh', args)
        self.assertEqual('download_all', self.calls[0][3]['channel'])
        command = self.window.comms.settings.command(args)
        self.assertEqual('chosen environment', command[command.index('--session') + 1])
        d.cancel_button.click()
        self.assertTrue(self.calls[0][2].cancelled)
        self.complete(value=self.report())
        self.assertEqual('', d.markdown)
        self.assertIn('cancelled', d.status.text())

    def test_missing_cache_can_refresh_and_old_cli_error_is_actionable(self):
        d = self.dialog()
        d.cache.setText(str(self.root / 'new-cache'))
        d.find_button.click()
        self.assertFalse(self.calls)
        self.assertIn('does not exist', d.status.text())
        d.refresh_button.click()
        self.complete(code=1, stderr="error: unknown command 'field-usage'")
        self.assertIn('updated CLI', d.status.text())
        self.assertFalse(d.copy_button.isEnabled())

    def test_toolbar_opens_with_selected_field(self):
        selected = self.window.session.fields[0]
        with patch.object(self.window, 'selected_fields', return_value=[selected]):
            self.window.field_usage_action.trigger()
        d = self.window.field_usage_dialogs[-1]
        self.assertEqual(selected['name'], d.field.text())
        self.assertEqual(str(self.cache), d.cache.text())


    def test_version_checkbox_defaults_latest_and_clears_reports_when_changed(self):
        d = self.dialog()
        self.assertTrue(d.latest_version.isChecked())
        d.find_button.click()
        self.assertIn('--latest-version', self.calls[0][0])
        self.assertFalse(d.latest_version.isEnabled())
        self.complete(value=self.report())
        self.assertIn('latest cached versions', d.status.text())
        d.latest_version.setChecked(False)
        self.assertEqual('', d.markdown)
        self.assertFalse(d.copy_button.isEnabled())
        d.find_button.click()
        self.assertNotIn('--latest-version', self.calls[1][0])
        self.complete(1, value=self.report())
        self.assertIn('all cached versions', d.status.text())
        d.latest_version.setChecked(True)
        d.refresh_button.click()
        self.assertIn('--latest-version', self.calls[2][0])
        self.assertIn('--refresh', self.calls[2][0])
