"""Search filters against the OCCS CLI cache layout and Resources menu."""
import json
from pathlib import Path
import tempfile
import time
import unittest

from atool_core.cache_search import search_cache


class CacheSearchTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def put(self, path, value):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(value, bytes):
            target.write_bytes(value)
        else:
            target.write_text(value, encoding='utf-8-sig')

    def test_grep_filters_across_multiple_cache_types(self):
        self.put('contents/Auto%2FPay/versions/1.9/old.blob', 'autopay old only')
        self.put('contents/Auto%2FPay/versions/1.10/body.blob', 'autopayer\nTurn on AUTOPAY and autopay.\nTurn off autopay.')
        self.put('contents/Auto%2FPay/versions/1.10/metadata.json', '{"description": "autopay"}')
        self.put('contents/Auto%2FPay/versions/1.10/image.blob', b'autopay\x00abc')
        self.put('documents/Welcome/versions/1.9.json', '{"greeting": "autopay old only"}')
        self.put('documents/Welcome/versions/1.10.json', '{"greeting": "autopayment"}')
        self.put('layouts/Recurring/Recurring.json', '{"label": "autopay"}')
        self.put('emails/index.json', '{"label": "autopay"}')

        result = search_cache(self.root, 'autopay', kind='Content', whole_words=True, blobs_only=True)
        self.assertEqual(1, result.skipped)
        self.assertEqual(1, len(result.matches))
        match = result.matches[0]
        self.assertEqual(('Auto/Pay', '1.10', 2), (match.resource, match.version, match.line_count))
        self.assertEqual((2, 'Turn on AUTOPAY and autopay.'), match.preview[0])
        self.assertEqual('contents/Auto%2FPay/versions/1.10/body.blob', match.path.as_posix())
        self.assertFalse(search_cache(self.root, 'AUTOpay', kind='Content', case_sensitive=True).matches)
        self.assertEqual(2, len(search_cache(self.root, 'autopay', kind='Content', blobs_only=True,
                                             latest_only=False).matches))
        self.assertEqual({'Content', 'Layout', 'Email'},
                         {match.kind for match in search_cache(self.root, 'autopay', whole_words=True).matches})
        self.assertEqual(['1.9'], [match.version for match in search_cache(
            self.root, 'autopay', kind='Document', whole_words=True, latest_only=False).matches])
        self.assertEqual([], search_cache(self.root, 'autopay', cancelled=lambda: True).matches)

    def test_name_filter_matches_decoded_item_names_independently_of_text_case(self):
        self.put('contents/Payment%2FApproval/versions/1/body.blob', 'Enable Autopay.')
        self.put('contents/Reminder/versions/1/body.blob', 'Enable Autopay.')
        self.put('contents/Removal/versions/1/body.blob', 'Enable autopay.')
        result = search_cache(self.root, 'Autopay', kind='Content', case_sensitive=True, name_pattern='*OV?L*')
        self.assertEqual(2, result.scanned)
        self.assertEqual(['Payment/Approval'], [match.resource for match in result.matches])
        self.assertFalse(search_cache(self.root, 'Autopay', name_pattern='oval').matches)

    def test_latest_master_drops_history_but_keeps_current_and_common_metadata(self):
        self.put('documents/Notice/versions/1.9.json', '{}')
        self.put('documents/Notice/versions/1.10.json', '{}')
        self.put('documents/Notice/Notice_master.json', json.dumps({
            'common': 'always searchable',
            'CommunicationDocumentMasterVersions': [
                {'CommunicationDocumentVersionConfigRec': {
                    'CommunicationDocumentVersionConfigInfo': {'ShortName': version, 'Desc': phrase}}}
                for version, phrase in [('1.9', 'retired wording'), ('1.10', 'current wording'), ('1.11', 'undownloaded wording')]
            ],
        }))
        self.assertFalse(search_cache(self.root, 'retired wording').matches)
        self.assertFalse(search_cache(self.root, 'undownloaded wording').matches)
        self.assertEqual(1, len(search_cache(self.root, 'retired wording', latest_only=False).matches))
        match, = search_cache(self.root, 'current wording').matches
        self.assertTrue(match.filtered_master)
        self.assertIn('current wording', match.preview[0][1])
        self.assertEqual(1, len(search_cache(self.root, 'always searchable').matches))

    def test_chart_attachment_directories_do_not_override_latest_version(self):
        self.put('charts/Balance/versions/1.9.json', '{"label": "balance history"}')
        self.put('charts/Balance/versions/1.10.json', '{"label": "balance now"}')
        self.put('charts/Balance/versions/series/series-id.json', '{"label": "balance series"}')
        match, = search_cache(self.root, 'balance', kind='Chart').matches
        self.assertEqual('1.10', match.version)
        self.assertEqual(3, len(search_cache(self.root, 'balance', kind='Chart', latest_only=False).matches))

    def test_resources_menu_searches_without_an_open_package(self):
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QApplication
        from atool_qt.user_settings import UserSettings
        from atool_qt.window import WorkspaceWindow

        app = QApplication.instance() or QApplication([])
        self.put('contents/Approval/versions/1/body.blob',
                 '&amp;' * 70 + '&lt;span&gt;&#34;AUTOPAY&#34; &#61; on&lt;/span&gt;')
        self.put('contents/Welcome/versions/1/body.blob', 'AUTOPAY is available.')
        window = WorkspaceWindow(QSettings(str(self.root / 'qt.ini'), QSettings.Format.IniFormat))
        settings = UserSettings(self.root / 'user.json')
        settings.payload['application']['confirm_on_quit'] = False
        settings.payload['occs']['comms_cache_dir'] = str(self.root)
        window.comms.settings = settings
        self.addCleanup(window.close)

        resources = next(action.menu() for action in window.menuBar().actions() if action.text() == '&Resources')
        action = next(action for action in resources.actions() if action.text() == 'Search...')
        action.trigger()
        dialog = window.cache_search_dialog
        self.addCleanup(dialog.reject)
        self.assertEqual('Search Resources', dialog.windowTitle())
        self.assertEqual(str(self.root), dialog.cache.text())
        self.assertEqual('Latest version only', dialog.latest_only.text())
        self.assertEqual('Text bodies only', dialog.blobs_only.text())
        self.assertTrue(dialog.latest_only.isChecked())
        dialog.query.setText('autopay')
        dialog.resource_type.setCurrentText('Content')
        dialog.name_pattern.setText('*oval*')
        dialog.whole_words.setChecked(True)
        dialog.blobs_only.setChecked(True)
        dialog.search_button.click()
        deadline = time.monotonic() + 5
        while window.local_jobs and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        self.assertEqual([], window.local_jobs)
        self.assertEqual(1, dialog.matches.topLevelItemCount())
        self.assertIn('<span>"AUTOPAY" = on</span>', dialog.preview.toPlainText())
        self.assertNotIn('&amp;', dialog.preview.toPlainText())
        self.assertIn('Matches in 1 of 1 files searched', dialog.status.text())
