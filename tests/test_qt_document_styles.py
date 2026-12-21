"""Document version style editing through the Comms command boundary."""
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QWidget

from atool_qt.document_styles import DocumentStylesDialog
from atool_qt.occs import CommandResult


class DocumentStylesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_layout_loads_without_version_and_cached_content_selects_its_version(self):
        workspace = QWidget()
        submit = Mock()
        workspace.comms = SimpleNamespace(
            settings=SimpleNamespace(get={'last_config_id': '42'}.get, timeout_ms=12000, cli='occs'),
            submit=submit, style_catalogs={},
        )

        def complete(result):
            submit.call_args.args[1](CommandResult(0, '', '', result))

        layout = DocumentStylesDialog(workspace, 'LayoutName', resource_kind='Layout')
        self.addCleanup(layout.deleteLater)
        self.assertEqual(submit.call_args.args[0][:6],
                         ['resource-styles', 'list', 'layout', 'LayoutName', '--catalog', '--json'])
        complete({'resource': {'uuid': 'layout-id', 'shortName': 'LayoutName'},
                  'styles': [], 'versionUuid': 'layout-id', 'revision': 'original',
                  'catalog': [{'uuid': 'style-id', 'shortName': 'Body'}]})
        layout.picker.setCurrentRow(0)
        layout.add_button.click()
        layout.style_filter.setText('body')
        layout.refresh_styles_button.click()
        self.assertEqual(submit.call_args.args[0][:3], ['resource-styles', 'catalog', '--json'])
        complete({'catalog': [{'uuid': 'style-id', 'shortName': 'Body'},
                              {'uuid': 'new-style', 'shortName': 'Header'}]})
        self.assertEqual(layout.picker.count(), 2)
        self.assertEqual(layout.style_filter.text(), 'body')
        self.assertTrue(layout.picker.item(1).isHidden())
        self.assertTrue(layout.dirty())
        layout.save_button.click()
        command = submit.call_args.args[0]
        self.assertEqual(command[:7], ['resource-styles', 'save', 'layout', 'layout-id', '--config-id', '42', '--file'])
        complete({'styles': layout.rows(), 'versionUuid': 'layout-id', 'revision': 'saved'})
        self.assertFalse(layout.dirty())

        content = DocumentStylesDialog(workspace, 'ContentName', resource_kind='Content',
                                       preferred_version='2.0', parent_layout='LayoutName',
                                       parent_document='DocumentName', effective_date='2026-11-03')
        self.addCleanup(content.deleteLater)
        command = submit.call_args.args[0]
        self.assertIn('--layout', command)
        self.assertEqual(command[command.index('--document') + 1], 'DocumentName')
        self.assertEqual(command[command.index('--effective-date') + 1], '2026-11-03')
        self.assertNotIn('--catalog', command)
        self.assertEqual(content.catalog, {'style-id': 'Body', 'new-style': 'Header'})
        complete({'resource': {'uuid': 'content-id', 'shortName': 'ContentName'},
                  'layoutStyleClasses': ['Header text'],
                  'documentStyleClasses': ['Document footer', 'Header text'],
                  'versions': [{'shortName': '1.0'}, {'shortName': '2.0'}]})
        self.assertEqual(content.versions.currentText(), '2.0')
        self.assertEqual(submit.call_args.args[0][:6],
                         ['resource-styles', 'list', 'content', 'content-id', '2.0', '--json'])
        complete({'version': '2.0', 'versionUuid': 'content-version-id', 'revision': 'original',
                  'styles': [], 'contentStyleClasses': ['Old Class']})
        self.assertEqual(content.status.text(),
                         '0 direct style associations and 1 style class reference on version 2.0.')
        self.assertEqual([content.content_class_input.itemText(i) for i in range(content.content_class_input.count())],
                         ['Header text', 'Document footer'])
        content.refresh_styles_button.click()
        self.assertEqual(submit.call_args.args[0][1:8],
                         ['catalog', '--layout', 'LayoutName', '--document', 'DocumentName',
                          '--effective-date', '2026-11-03'])
        complete({'catalog': [], 'layoutStyleClasses': ['Header text'], 'documentStyleClasses': ['New footer']})
        self.assertEqual(content.content_class_input.itemText(1), 'New footer')
        content.content_classes.setCurrentRow(0)
        content.remove_class_button.click()
        content.content_class_input.setCurrentIndex(0)
        content.add_class_button.click()
        content.content_class_input.setEditText('Header text')
        self.assertFalse(content.add_class_button.isEnabled())
        self.assertTrue(content.save_button.isEnabled())
        content.save_button.click()
        command = submit.call_args.args[0]
        data = json.loads(Path(command[command.index('--file') + 1]).read_text())
        self.assertEqual(data, {'versionUuid': 'content-version-id', 'revision': 'original',
                                'styles': [], 'contentStyleClasses': ['Header text']})
        complete({'version': '2.0', 'versionUuid': 'content-version-id', 'revision': 'saved',
                  'styles': [], 'contentStyleClasses': ['Header text']})
        self.assertFalse(content.dirty())
        self.assertIn('0 direct style associations and 1 style class reference', content.status.text())

    def test_edit_and_save_ordered_associations_under_active_config(self):
        workspace = QWidget()
        preferences = {'last_config_id': '42', 'active_config_label': 'Change', 'session_alias': 'np'}
        submit = Mock()
        workspace.comms = SimpleNamespace(
            settings=SimpleNamespace(get=preferences.get, timeout_ms=12000, cli='occs'),
            submit=submit, style_catalogs={},
        )
        document_uuid = 'a' * 32
        dialog = DocumentStylesDialog(workspace, document_uuid)
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog.windowTitle(), 'Document Styles')

        def complete(value):
            submit.call_args.args[1](CommandResult(0, '', '', value))

        self.assertEqual(submit.call_args.args[0][:6], ['document', '--session', 'np', 'styles', document_uuid, '--catalog'])
        complete({
            'document': {'uuid': document_uuid, 'shortName': 'Bill'},
            'versions': [{'uuid': 'version-2', 'shortName': '2.0'}],
            'catalog': [{'uuid': key, 'shortName': key} for key in 'ABCDE'] + [
                {'uuid': f'other-{index}', 'shortName': f'Other Style {index}'}
                for index in range(100)
            ],
        })
        self.assertEqual(dialog.windowTitle(), 'Document Styles — Bill')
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
        dialog.style_filter.setText('d')
        visible = [dialog.picker.item(index) for index in range(dialog.picker.count())
                   if not dialog.picker.item(index).isHidden()]
        self.assertEqual([item.text() for item in visible], ['D'])
        dialog.picker.setCurrentItem(visible[0])
        self.assertTrue(dialog.replace_button.isEnabled())
        dialog.style_filter.setText('no matching style')
        self.assertFalse(dialog.add_button.isEnabled())
        self.assertFalse(dialog.replace_button.isEnabled())
        dialog.style_filter.clear()
        self.assertTrue(all(not dialog.picker.item(index).isHidden() for index in range(dialog.picker.count())))
        self.assertFalse(dialog.replace_button.isEnabled())
        dialog.picker.setCurrentItem(dialog.picker.findItems('D', Qt.MatchFlag.MatchExactly)[0])
        dialog.replace_button.click()
        dialog.down_button.click()
        dialog.picker.setCurrentItem(dialog.picker.findItems('E', Qt.MatchFlag.MatchExactly)[0])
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
