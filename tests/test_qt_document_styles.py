"""Document version style editing through the Comms command boundary."""
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from PySide6.QtWidgets import QApplication, QWidget

from atool_qt.document_styles import DocumentStylesDialog
from atool_qt.occs import CommandResult


class DocumentStylesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_edit_and_save_ordered_associations_under_active_config(self):
        workspace = QWidget()
        preferences = {'last_config_id': '42', 'active_config_label': 'Change', 'session_alias': 'np'}
        submit = Mock()
        workspace.comms = SimpleNamespace(
            settings=SimpleNamespace(get=preferences.get, timeout_ms=12000), submit=submit,
        )
        dialog = DocumentStylesDialog(workspace, 'Bill')
        self.addCleanup(dialog.deleteLater)

        def complete(value):
            submit.call_args.args[1](CommandResult(0, '', '', value))

        self.assertEqual(submit.call_args.args[0][:6], ['document', '--session', 'np', 'styles', 'Bill', '--catalog'])
        complete({
            'document': {'uuid': 'a' * 32},
            'versions': [{'uuid': 'version-2', 'shortName': '2.0'}],
            'catalog': [{'uuid': key, 'shortName': key} for key in 'ABCDE'],
        })
        dialog.versions.setCurrentIndex(1)
        dialog.versions.activated.emit(1)
        self.assertEqual(submit.call_args.args[0][:6], ['document', '--session', 'np', 'styles', 'a' * 32, '2.0'])
        complete({
            'version': '2.0', 'versionUuid': 'version-2', 'revision': 'original',
            'styles': [{'styleUuid': key, 'className': key.lower(), 'relationshipUuid': 'rel-' + key} for key in 'ABC'],
        })
        self.assertFalse(dialog.save_button.isEnabled())
        dialog.tree.setCurrentItem(dialog.tree.topLevelItem(1))
        dialog.remove_button.click()
        dialog.tree.setCurrentItem(dialog.tree.topLevelItem(0))
        dialog.picker.setCurrentIndex(dialog.picker.findData('D'))
        dialog.replace_button.click()
        dialog.down_button.click()
        dialog.picker.setCurrentIndex(dialog.picker.findData('E'))
        dialog.add_button.click()
        dialog.class_name.setText('footer')
        dialog.class_name.textEdited.emit('footer')
        self.assertTrue(dialog.save_button.isEnabled())
        dialog.save_button.click()
        command = submit.call_args.args[0]
        self.assertEqual(command[:8], ['document', '--session', 'np', 'set-styles', 'a' * 32, '2.0', '--config-id', '42'])
        path = Path(command[command.index('--file') + 1])
        data = json.loads(path.read_text())
        self.assertEqual((data['versionUuid'], data['revision']), ('version-2', 'original'))
        self.assertEqual([(row['styleUuid'], row['className']) for row in data['styles']],
                         [('C', 'c'), ('D', 'a'), ('E', 'footer')])
        self.assertFalse(dialog.save_button.isEnabled())
        complete({'version': '2.0', 'versionUuid': 'version-2', 'revision': 'new', 'styles': data['styles']})
        self.assertFalse(path.exists())
        self.assertFalse(dialog.dirty())
        self.assertIn('Saved styles on version 2.0 under Change.', dialog.status.text())
