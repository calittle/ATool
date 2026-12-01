"""Large JSON previews stay bounded while the underlying data stays complete."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

from atool_qt.data_preview import PREVIEW_LIMIT, json_preview
from atool_qt.window import DataPanel


class JsonPreviewTests(unittest.TestCase):
    def test_small_values_keep_complete_formatted_json(self):
        for value in ({'name': '日本語', 'rows': [False, None, 0]}, [], 'text', None):
            with self.subTest(value=value):
                expected = json.dumps(value, ensure_ascii=False, indent=2)
                self.assertEqual(json_preview(value), (expected, False))
                self.assertEqual(json_preview(value, len(expected)), (expected, False))

    def test_stops_before_visiting_rest_of_collection(self):
        # Serializing the entire collection would fail on the last value.
        value = ['x' * PREVIEW_LIMIT, object()]
        preview, shortened = json_preview(value)
        self.assertTrue(shortened)
        self.assertEqual(len(preview), PREVIEW_LIMIT)

    def test_large_string_is_bounded_and_matches_json_prefix(self):
        value = '\n日本語"' * PREVIEW_LIMIT
        preview, shortened = json_preview(value)
        self.assertTrue(shortened)
        self.assertEqual(preview, json.dumps(value, ensure_ascii=False)[:PREVIEW_LIMIT])


class DataPreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.panel = DataPanel()
        self.addCleanup(self.panel.close)

    def test_large_preview_then_small_selection_and_unmap(self):
        payload = {'large': ['x' * 1000] * 200, 'small': {'enabled': True}}
        self.panel.set_data(payload)
        self.assertFalse(self.panel.preview_notice.isHidden())
        self.assertLessEqual(len(self.panel.value.toPlainText()), PREVIEW_LIMIT + 2)
        root = self.panel.tree.topLevelItem(0)
        self.panel.tree.setCurrentItem(root.child(1))
        self.assertTrue(self.panel.preview_notice.isHidden())
        self.assertEqual(json.loads(self.panel.value.toPlainText()), payload['small'])
        self.panel.tree.setCurrentItem(root)
        self.panel.set_data(None, mapped=False)
        self.assertTrue(self.panel.preview_notice.isHidden())

    def test_copy_and_save_keep_full_data_despite_shortened_preview(self):
        payload = {'rows': ['x' * 1000] * 200}
        self.panel.set_data(payload)
        self.assertIs(self.panel.payload, payload)
        with patch('atool_qt.data_editing.QApplication.clipboard') as clipboard:
            self.panel.copy_value()
            self.assertEqual(json.loads(clipboard.return_value.setText.call_args.args[0]), payload)
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'data.json'
            self.panel.write_json(target)
            self.assertEqual(json.loads(target.read_text()), payload)


if __name__ == '__main__':
    unittest.main()
