"""A manager refresh must evaluate only the final selected document, once."""
import unittest
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

from atool_qt.diagnostics import ConditionDiagnostics
from atool_qt.session import PackageSession
from atool_qt.window import ManagerPanel


class ManagerRefreshTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.panel = ManagerPanel('documents')
        self.addCleanup(self.panel.close)
        self.session = PackageSession.from_payload({'Documents': [
            {'$$Id': 'Hidden', 'Condition': '@.enabled == false'},
            {'$$Id': 'Visible', 'Condition': '@.enabled == true'},
        ]})
        self.session.map_data({'enabled': True}, 'sample.json')

    def test_refresh_selects_matched_document_and_builds_one_shared_explanation(self):
        selected = []
        self.panel.selected.connect(selected.append)
        explain = ConditionDiagnostics.explain
        with patch.object(ConditionDiagnostics, 'explain', autospec=True, side_effect=explain) as evaluate:
            self.panel.set_session(self.session)
        self.assertEqual([record['name'] for record in selected], ['Visible'])
        self.assertEqual(evaluate.call_count, 1)
        self.assertIn('PASS', self.panel.clauses_tree.topLevelItem(0).text(1))
        self.assertIn('Document trigger', self.panel.result.toPlainText())

    def test_filter_changes_selection_once_and_clears_details_when_no_results(self):
        self.panel.set_session(self.session)
        selected = []
        self.panel.selected.connect(selected.append)
        self.panel.matched_only.setChecked(False)
        self.panel.search.setText('Hidden')
        self.assertEqual([record['name'] for record in selected], ['Hidden'])
        self.assertEqual(self.panel.clauses_tree.topLevelItem(0).text(1), 'FAIL')
        self.panel.search.setText('No such document')
        self.assertIsNone(selected[-1])
        self.assertEqual(self.panel.clauses_tree.topLevelItemCount(), 0)
        self.assertEqual(self.panel.source.toPlainText(), '')


if __name__ == '__main__':
    unittest.main()
