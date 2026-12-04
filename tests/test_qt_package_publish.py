"""Staged publish contract and recovery, without a real Comms write."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QObject, QSettings, Qt, Signal
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton
from atool_qt.package_publish import PublishReview
from atool_qt.shared_actions import SharedPicker
from atool_qt.occs import CommandResult
from atool_qt.shared_packages import encode, json_object
from atool_qt.user_settings import UserSettings


class FakeJob(QObject):
    completed=Signal(object)
    def __init__(self):
        super().__init__()
        self.done=False


class PublishTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        from atool_qt.window import WorkspaceWindow
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.window=WorkspaceWindow(QSettings(str(self.root/'qt.ini'),QSettings.Format.IniFormat))
        settings=UserSettings(self.root/'user.json')
        settings.payload['application']['confirm_on_quit']=False
        settings.payload['occs'].update(shared_workspace_dir=str(self.root/'shared'),work_dir=str(self.root/'work'),config_source_session_alias='np',last_config_id='11',active_config_label='CFG11')
        self.window.comms.settings=settings
        source=self.root/'original'
        source.mkdir()
        values={'occs-package.json':dict(schemaVersion='occs-package-bundle/v1',package={'shortName':'Bill'},version={'shortName':'2'},files={},sourceHashes={'assemblyTemplate':'original'}),
                'assembly-template.json':{'$$Id':'Bill','Documents':[{'$$Id':'DOC','Condition':'','Layouts':[]}],'Fields':[{'Name':'Name','Path':'$.name'}]},
                'version-master.json':{},'document-associations.json':{'associations':[]}}
        for name,value in values.items():
            (source/name).write_bytes(encode(value))
        entry=self.window.shared_store().publish(source,initial=True,reason='retrievedFromComms')
        with patch.object(self.window,'require_shared_sync',return_value=True):
            self.assertTrue(self.window.open_shared_entry(entry,'edit'))
        self.calls,self.errors=[],[]
        self.runner=patch.object(self.window,'run_comms_operation',side_effect=self.command)
        self.runner.start()
        self.addCleanup(self.runner.stop)
        reporter=patch.object(self.window,'report_error',side_effect=lambda title,message:self.errors.append((title,message)))
        reporter.start()
        self.addCleanup(reporter.stop)
        sync = patch.object(self.window, 'shared_sync_issue', return_value=('', True))
        sync.start()
        self.addCleanup(sync.stop)
        self.addCleanup(self.close)

    def close(self):
        self.window.package_download_jobs=[]
        self.window.finish_publish()
        self.window.shared_package_dir=None
        self.window.shared_mode='local'
        if self.window.editor:
            self.window.editor.saved=self.window.editor.snapshot()
        self.window.close()

    def test_clean_package_with_invalid_length_path_cannot_publish_or_update_shared(self):
        from atool_qt.editor import PackageEditor
        from atool_qt.session import PackageSession
        root = self.window.current_bundle_dir()
        source = root / 'assembly-template.json'
        payload = json_object(source)
        payload['Fields'][0]['Path'] = '$..rows.length()'
        source.write_bytes(encode(payload))
        session = PackageSession.open(root)
        self.window.session = session
        self.window.editor = PackageEditor(session)
        self.assertFalse(self.window.editor.dirty)
        self.window.comms.settings.payload['occs']['check_jsonpath_length'] = True
        with patch.object(self.window, 'flush_properties'), patch.object(self.window, 'require_shared_sync') as sync:
            self.assertFalse(self.window.publish_package())
            self.assertFalse(self.window.update_shared_package(release=False))
        sync.assert_not_called()
        self.assertFalse(self.calls)
        self.assertEqual(1, len(self.errors))
        self.assertIn('JSONPath preflight failed', self.errors[0][1])
        self.assertIn('JSONPath preflight failed', self.result_text())
        self.window.comms.settings.payload['occs']['check_jsonpath_length'] = False
        with patch.object(self.window, 'flush_properties'), patch.object(self.window, 'require_shared_sync', return_value=True):
            self.assertTrue(self.window.update_shared_package(release=False))
            self.assertTrue(self.window.publish_package())
        self.assertEqual(1, len(self.calls))
        self.window.comms.settings.payload['occs']['check_jsonpath_length'] = True
        with self.assertRaisesRegex(ValueError, 'JSONPath preflight failed'):
            self.window.verify_publish_snapshot()
        self.window.comms.settings.payload['occs']['check_jsonpath_length'] = False
        self.assertIs(self.window.publish_context, self.window.verify_publish_snapshot())

    def command(self,title,args,callback=None,**kwargs):
        self.assertTrue(kwargs.get('close_on_success'))
        job=FakeJob()
        self.calls.append(dict(args=args,callback=callback,options=kwargs,job=job))
        return job

    def complete(self,index,value=None,code=0,cancelled=False, *, confirm_review=True):
        call=self.calls[index]
        result=CommandResult(code,'','',value,cancelled=cancelled)
        call['job'].done=True
        if not cancelled and result.successful:
            if call['callback']:
                try:
                    call['callback'](result)
                except (OSError,ValueError) as error:
                    if call['options'].get('on_failure'):
                        call['options']['on_failure'](str(error))
                    else:
                        raise
        elif not cancelled and call['options'].get('on_failure'):
            call['options']['on_failure'](result.message)
        call['job'].completed.emit(result)
        host = call['options']['host']
        if confirm_review and isinstance(host.page, PublishReview):
            host.page.publish_button.click()

    def result_text(self):
        return self.window.publish_dialog.page.findChild(QLabel).text()

    def select_copy(self, target, **kwargs):
        picker = SharedPicker(self.window, copy_to=True, **kwargs)
        self.addCleanup(picker.close)
        picker.show()
        picker.review_copy(target)
        for title in ('Copy to Shared Storage', 'Publish to Comms…'):
            next(button for button in picker.page.findChildren(QPushButton) if button.text() == title).click()
        return picker

    def begin(self):
        self.assertTrue(self.window.publish_package())
        self.assertEqual(['list-configs','--session','np','--timeout','360000'],self.calls[0]['args'])
        self.complete(0,{'configs':[{'id':'12','shortName':'CLOSED','status':'Closed'},{'id':'11','shortName':'CFG11','status':'Open'}]})
        dialog=self.window.publish_dialog.page
        self.assertEqual(1,dialog.config.count())
        dialog.submit()
        self.assertEqual('11',self.window.comms.settings.get('last_config_id'))
        return self.window.publish_context

    def copied_target(self):
        import shutil
        root=self.root/'target'
        shutil.copytree(self.root/'original', root)
        value=json_object(root/'occs-package.json')
        value.update(package={'shortName':'Target'}, version={'shortName':'3', 'uuid':'target-version'})
        (root/'occs-package.json').write_bytes(encode(value))
        payload=json_object(root/'assembly-template.json')
        payload['$$Id']='Target'
        (root/'assembly-template.json').write_bytes(encode(payload))
        return self.window.shared_store().publish(root,initial=True)

    def test_copy_offers_target_publish_without_switching_source(self):
        from atool_qt.shared_packages import bundle_hashes
        target=self.copied_target()
        window=self.window
        session,editor=window.session,window.editor
        source_root=window.current_bundle_dir()
        session.bundle['manifest']['version']['uuid']='source-version'
        editor.associations=[dict(documentShortName=name, documentConfigUuid=name, documentRelIndex=index,
                                  documentAlwaysTriggerInd=flag, packageVersionConfigUuid='source-version')
                             for index,(name,flag) in enumerate((('DOC',False),('AlwaysDoc',True)),1)]
        editor.save()
        window.refresh_edit()
        source_hashes=bundle_hashes(source_root)
        source_lock=window.shared_store().lock_path(window.shared_package_dir).read_bytes()
        picker = self.select_copy(target)
        context=window.publish_context
        self.assertTrue(context['detached'])
        self.assertEqual(target['package_dir'],context['shared_dir'])
        self.assertEqual('Target',json_object(context['stage']/'occs-package.json')['package']['shortName'])
        from atool_qt.editor import relationship_info
        def assert_triggers(root):
            helper=json_object(root/'document-associations.json')['associations']
            master=json_object(root/'version-master.json')['CommunicationPackageVersionDocuments']
            for actual in ({row['documentConfigUuid']:row['documentAlwaysTriggerInd'] for row in helper},
                           {info['CommunicationDocumentConfigUuid']:info['DocumentAlwaysTriggerInd']
                            for rel in master if (info:=relationship_info(rel))}):
                self.assertIs(actual['DOC'],False)
                self.assertIs(actual['AlwaysDoc'],True)
        assert_triggers(context['stage'])
        self.complete(0,{'configs':[{'id':'11','shortName':'CFG11','status':'Open'}]})
        from PySide6.QtWidgets import QLabel
        self.assertIs(context['host'], picker)
        labels=[label.text() for label in picker.page.findChildren(QLabel)]
        self.assertIn('Target 3',labels)
        picker.page.submit()
        self.complete(1,{'changes':{'assemblyTemplate':True}})
        refreshed=json_object(context['stage']/'occs-package.json')
        refreshed['sourceHashes']={'assemblyTemplate':'server-refreshed'}
        (context['stage']/'occs-package.json').write_bytes(encode(refreshed))
        with patch.object(window,'require_shared_sync',return_value=True):
            self.complete(2,{'changes':{'assemblyTemplate':True}})
        self.assertIs(window.session,session)
        self.assertIs(window.editor,editor)
        self.assertEqual(source_hashes,bundle_hashes(source_root))
        self.assertEqual(source_lock,window.shared_store().lock_path(window.shared_package_dir).read_bytes())
        self.assertIsNone(window.publish_context)
        result=window.shared_store().entry(target['package_dir'])
        self.assertIsNone(result['lock'])
        self.assertEqual('server-refreshed',result['manifest']['sourceHashes']['assemblyTemplate'])
        assert_triggers(result['published_dir'])
        self.assertEqual([],self.errors)

    def test_guided_copy_preserves_session_and_config_scope_and_reports_verified_target(self):
        target=self.copied_target()
        copied,receipts=[],[]
        options=dict(source_alias='guided-np',config_ids=['11'],on_success=receipts.append)
        picker = self.select_copy(target, publish_options=options, on_copied=copied.append)
        self.assertEqual(copied[0]['package_dir'],target['package_dir'])
        self.assertEqual('guided-np',self.calls[0]['args'][2])
        self.complete(0,{'configs':[{'id':'11','shortName':'Selected','status':'Open'},
                                  {'id':'99','shortName':'Outside migration','status':'Open'}]})
        self.assertEqual(picker.page.config.count(),1)
        with self.assertRaisesRegex(ValueError,'selected for this guided migration'):
            self.window.publish_args('99',False)
        picker.page.submit()
        self.complete(1,{'changes':{'assemblyTemplate':False}})
        self.assertEqual(receipts,[dict(package='Target',version='3',config_id='11',source='guided-np',no_changes=True)])
        self.assertIsNone(self.window.publish_context)

    def test_target_publish_cancel_no_changes_and_failure_release_lock(self):
        from atool_qt.shared_packages import bundle_hashes
        target=self.copied_target()
        before=bundle_hashes(target['published_dir'])
        session=self.window.session
        for outcome in ('cancel','config-cancel','decline-review','no-changes','failure'):
            with self.subTest(outcome=outcome):
                self.calls.clear()
                with patch.object(self.window,'require_shared_sync',return_value=True):
                    self.assertTrue(self.window.publish_package(target_entry=target))
                if outcome=='cancel':
                    self.complete(0,cancelled=True)
                elif outcome=='failure':
                    self.complete(0,code=1)
                else:
                    self.complete(0,{'configs':[{'id':'11','status':'Open'}]})
                    if outcome=='config-cancel':
                        self.window.publish_dialog.reject()
                    else:
                        self.window.publish_dialog.page.submit()
                        self.complete(1, {'changes': {'assemblyTemplate': outcome == 'decline-review'}}, confirm_review=False)
                        if outcome == 'decline-review':
                            self.window.publish_dialog.page.cancel_button.click()
                self.assertIsNone(self.window.publish_context)
                self.assertIsNone(self.window.shared_store().entry(target['package_dir'])['lock'])
                self.assertEqual(before,bundle_hashes(target['published_dir']))
                self.assertIs(self.window.session,session)

    def test_target_publish_rejects_existing_lock_including_own_lock(self):
        target=self.copied_target()
        store=self.window.shared_store()
        lock=store.acquire(target)
        with patch.object(self.window,'require_shared_sync',return_value=True):
            self.assertFalse(self.window.publish_package(target_entry=target))
        self.assertEqual(lock,store.entry(target['package_dir'])['lock'])
        self.assertFalse(self.calls)
        store.release(target,expected=lock)

    def test_dry_run_uses_staged_snapshot_and_no_changes_never_publishes(self):
        context=self.begin()
        stage=context['stage']
        args=self.calls[1]['args']
        self.assertEqual(['package','--session','np','save',str(stage),'--config-id','11','--dry-run','--timeout','360000'],args)
        self.assertNotEqual(self.window.current_bundle_dir(),stage)
        self.assertFalse(self.window.documents.isEnabled())
        self.assertFalse(self.window.close_package())
        self.complete(1,{'changes':{'assemblyTemplate':False}})
        self.assertIsNone(self.window.publish_context)
        self.assertEqual(2,len(self.calls))
        self.assertFalse(stage.exists())
        self.assertTrue(self.window.documents.isEnabled())
        self.assertIn('No package changes', self.result_text())

    def test_review_shows_destination_and_distinguishes_changes_from_uploads(self):
        self.begin()
        host = self.window.publish_dialog
        self.complete(1, {'configId': {'shortName': 'andy30Nov26-1', 'name': 'andy30Nov26-1', 'resolved': '459'},
                          'changes': {'assemblyTemplate': True, 'versionMaster': False, 'futureComponent': True},
                          'uploadPlan': {'assemblyTemplate': True, 'versionMaster': True}}, confirm_review=False)
        review = host.page
        labels = [label.text() for label in review.findChildren(QLabel)]
        self.assertIn('Bill', labels)
        self.assertIn('2', labels)
        self.assertIn('np', labels)
        self.assertEqual(labels.count('andy30Nov26-1'), 1)
        self.assertIn('459', labels)
        rows = [[review.changes.topLevelItem(i).text(column) for column in range(3)]
                for i in range(review.changes.topLevelItemCount())]
        self.assertEqual(rows, [['Assembly template', 'Changed', 'Planned'],
                                ['Version master', 'Unchanged', 'Planned'],
                                ['futureComponent', 'Changed', 'Not planned']])
        self.assertTrue(review.cancel_button.isDefault())
        self.assertFalse(review.publish_button.isDefault())
        self.app.setActiveWindow(host)
        review.publish_button.setFocus()
        QTest.keyClick(host, Qt.Key.Key_Return)
        self.assertEqual(3, len(self.calls))
        self.assertNotIn('--dry-run', self.calls[2]['args'])

    def test_review_cancel_escape_and_window_close_never_publish(self):
        for action in ('cancel', 'escape', 'close'):
            with self.subTest(action=action):
                self.calls.clear()
                context = self.begin()
                host = self.window.publish_dialog
                self.complete(1, {'changes': {'assemblyTemplate': True}}, confirm_review=False)
                if action == 'cancel':
                    QTest.keyClick(host, Qt.Key.Key_Return)
                elif action == 'escape':
                    QTest.keyClick(host, Qt.Key.Key_Escape)
                else:
                    host.close()
                self.assertEqual(2, len(self.calls))
                self.assertIsNone(self.window.publish_context)
                self.assertFalse(context['stage'].exists())

    def test_review_uses_selected_config_when_response_omits_details(self):
        self.begin()
        self.complete(1, {'changes': {'assemblyTemplate': True}}, confirm_review=False)
        review = self.window.publish_dialog.page
        labels = [label.text() for label in review.findChildren(QLabel)]
        self.assertIn('CFG11', labels)
        self.assertIn('11', labels)
        self.assertEqual('Not reported', review.changes.topLevelItem(0).text(2))
        review.cancel_button.click()
        self.assertEqual(2, len(self.calls))

    def test_file_changes_while_review_is_open_block_publish(self):
        context = self.begin()
        self.complete(1, {'changes': {'assemblyTemplate': True}}, confirm_review=False)
        path = context['root'] / 'assembly-template.json'
        value = json_object(path)
        value['changedDuringReview'] = True
        path.write_bytes(encode(value))
        self.window.publish_dialog.page.publish_button.click()
        self.assertEqual(2, len(self.calls))
        self.assertIsNone(self.window.publish_context)
        self.assertIn('changed after', self.result_text())

    def test_declining_review_and_cancellation_clean_snapshot(self):
        context=self.begin()
        stage=context['stage']
        self.complete(1, {'changes': {'assemblyTemplate': True}}, confirm_review=False)
        self.window.publish_dialog.page.cancel_button.click()
        self.assertEqual(2,len(self.calls))
        self.assertFalse(stage.exists())
        self.calls=[]
        self.assertTrue(self.window.publish_package())
        stage=self.window.publish_context['stage']
        self.complete(0,cancelled=True)
        self.assertIsNone(self.window.publish_context)
        self.assertFalse(stage.exists())

    def test_publish_keeps_undo_redo_without_reverting_refreshed_metadata(self):
        window = self.window
        window.editor.update_record(window.session.documents[0], {'Descr': 'Edited before publish'}, 'documents')
        window.refresh_edit()
        with patch.object(window, 'require_shared_sync', return_value=True):
            context = self.begin()
        self.complete(1, {'changes': {'assemblyTemplate': True}})
        template = json_object(context['stage'] / 'assembly-template.json')
        template['ServerStamp'] = 'fresh'
        template['Documents'][0]['ServerUuid'] = 'new-document-uuid'
        (context['stage'] / 'assembly-template.json').write_bytes(encode(template))
        manifest_value = json_object(context['stage'] / 'occs-package.json')
        manifest_value['sourceHashes']['assemblyTemplate'] = 'new-source-hash'
        (context['stage'] / 'occs-package.json').write_bytes(encode(manifest_value))
        with patch.object(window, 'require_shared_sync', return_value=True):
            self.complete(2, {'changes': {'assemblyTemplate': True}})
        self.assertFalse(window.editor.dirty)
        self.assertTrue(window.undo_action.isEnabled())
        window.undo_action.trigger()
        self.assertTrue(window.editor.dirty)
        self.assertNotIn('Descr', window.session.payload['Documents'][0])
        self.assertEqual(window.session.payload['Documents'][0]['ServerUuid'], 'new-document-uuid')
        self.assertEqual(window.session.payload['ServerStamp'], 'fresh')
        self.assertEqual(window.session.bundle['manifest']['sourceHashes']['assemblyTemplate'], 'new-source-hash')
        window.redo_action.trigger()
        self.assertEqual(window.session.payload['Documents'][0]['Descr'], 'Edited before publish')
        self.assertFalse(window.editor.dirty)
        window.undo_action.trigger()
        self.assertTrue(window.save_package())
        self.assertEqual(json_object(window.session.source)['ServerStamp'], 'fresh')
        self.assertEqual(self.errors, [])

    def test_publish_external_reference_uses_portable_stage_and_restores_original_location(self):
        from atool_qt.session import PackageSession
        root = self.window.current_bundle_dir()
        external = self.root / 'external-template.json'
        (root / 'assembly-template.json').rename(external)
        value = json_object(root / 'occs-package.json')
        value['files']['assemblyTemplate'] = str(external)
        value['bundlePath'] = str(root)
        (root / 'occs-package.json').write_bytes(encode(value))
        self.window.shared_store().publish(root, self.window.shared_package_dir)
        self.window.editor = None
        self.window.set_session(PackageSession.open(root))
        context = self.begin()
        copied = json_object(context['stage'] / 'occs-package.json')
        self.assertEqual(copied['files']['assemblyTemplate'], 'assembly-template.json')
        self.complete(1, {'changes': {'assemblyTemplate': True}})
        edited = json_object(context['stage'] / 'assembly-template.json')
        edited['ServerRefreshed'] = True
        (context['stage'] / 'assembly-template.json').write_bytes(encode(edited))
        with patch.object(self.window, 'require_shared_sync', return_value=True):
            self.complete(2, {'changes': {'assemblyTemplate': True}})
        self.assertEqual(self.errors, [])
        self.assertTrue(json_object(external)['ServerRefreshed'])
        self.assertEqual(json_object(root / 'occs-package.json')['files']['assemblyTemplate'], str(external))
        self.assertEqual(self.window.session.source.resolve(), external.resolve())
        self.assertTrue(self.window.shared_store().matches(root, self.window.shared_package_dir))

    def test_confirmed_publish_refreshes_local_shared_metadata_and_keeps_mapping(self):
        window=self.window
        window.session.map_data({'name':'Alice'},'input.json')
        revision=window.session.mapping_revision
        context=self.begin()
        self.complete(1,{'package':'Bill','version':'2','changes':{'assemblyTemplate':True},'uploadPlan':{'assemblyTemplate':True,'versionMaster':True}})
        self.assertNotIn('--dry-run',self.calls[2]['args'])
        self.assertEqual(str(context['stage']),self.calls[2]['args'][4])
        value=json_object(context['stage']/'occs-package.json')
        value['sourceHashes']['assemblyTemplate']='updated-by-cli'
        value['bundlePath']=str(context['stage'])
        (context['stage']/'occs-package.json').write_bytes(encode(value))
        with patch.object(window,'require_shared_sync',return_value=True):
            self.complete(2,{'package':'Bill','version':'2','changes':{'assemblyTemplate':True}})
        self.assertIsNone(window.publish_context)
        self.assertFalse(context['stage'].exists())
        self.assertEqual('updated-by-cli',window.session.bundle['manifest']['sourceHashes']['assemblyTemplate'])
        self.assertEqual(str(context['root']),window.session.bundle['manifest']['bundlePath'])
        self.assertTrue(window.session.mapped)
        self.assertEqual(revision,window.session.mapping_revision)
        self.assertEqual({'name':'Alice'},window.session.data)
        self.assertFalse(window.editor.dirty)
        entry=window.shared_store().entry(window.shared_package_dir)
        self.assertEqual('publishedToComms',entry['publication']['operation']['reason'])
        self.assertEqual('publishedToComms',json_object(context['root']/window.shared_store().BASELINE)['reason'])
        self.assertTrue(window.shared_store().matches(context['root'],window.shared_package_dir))
        self.assertIn('Package published to Comms', self.result_text())
        self.assertIn('Package published to Comms',window.statusBar().currentMessage())

    def test_changed_local_or_stage_snapshot_blocks_actual_publish(self):
        context=self.begin()
        path=context['root']/'assembly-template.json'
        value=json_object(path)
        value['externalChange']=True
        path.write_bytes(encode(value))
        self.complete(1,{'changes':{'assemblyTemplate':True}})
        self.assertEqual(2,len(self.calls))
        self.assertIsNone(self.window.publish_context)
        self.assertIn('changed after',self.result_text())
        self.assertTrue(json_object(path)['externalChange'])

    def test_locked_config_retry_resolves_source_config_and_revalidates(self):
        context=self.begin()
        self.complete(1,{'ok':False,'error':{'message':'SFD0375 - Item is locked for editing under ConfigId CFG22'}},code=1)
        next(button for button in self.window.publish_dialog.page.findChildren(QPushButton)
             if button.text() == 'Retry Dry Run').click()
        self.assertEqual(['list-configs','--session','np','--timeout','360000'],self.calls[2]['args'])
        self.complete(2,{'configs':[{'id':'22','shortName':'CFG22','status':'Open'}]})
        self.assertIn('--dry-run',self.calls[3]['args'])
        self.assertEqual('22',self.calls[3]['args'][self.calls[3]['args'].index('--config-id')+1])
        self.assertEqual('22',self.window.comms.settings.get('last_config_id'))
        self.complete(3,{'changes':{}})
        self.assertFalse(context['stage'].exists())


    def test_config_list_failure_and_no_open_configs_never_publish(self):
        self.assertTrue(self.window.publish_package())
        context=self.window.publish_context
        self.complete(0,{'ok':False,'error':{'message':'unavailable'}},code=1)
        self.assertFalse(context['stage'].exists())
        self.assertEqual(1,len(self.calls))
        self.calls=[]
        self.assertTrue(self.window.publish_package())
        self.complete(0,{'configs':[{'id':'1','shortName':'Closed','status':'Closed'}]})
        self.assertIsNone(self.window.publish_context)
        self.assertIn('No valid open',self.result_text())

    def test_sync_warning_after_publish_can_be_declined_in_the_copy_window(self):
        target = self.copied_target()
        picker = self.select_copy(target)
        context = self.window.publish_context
        self.complete(0, {'configs': [{'id': '11', 'status': 'Open'}]})
        picker.page.submit()
        self.complete(1, {'changes': {'assemblyTemplate': True}})
        with patch.object(self.window, 'shared_sync_issue', return_value=('Sync could not be verified.', True)):
            self.complete(2, {'changes': {'assemblyTemplate': True}})
        self.assertIs(context, self.window.publish_context)
        self.assertIn('Sync could not be verified', picker.page.findChild(QLabel).text())
        next(button for button in picker.page.findChildren(QPushButton)
             if button.text() == 'Skip Shared Update').click()
        self.assertIsNone(self.window.publish_context)
        self.assertIsNone(self.window.shared_store().entry(target['package_dir'])['lock'])
        text = picker.page.findChild(QLabel).text()
        self.assertIn('Package published to Comms', text)
        self.assertIn('Shared storage warning', text)
        self.assertIn(str(context['root']), text)

    def test_external_change_during_remote_write_keeps_recovery_copy(self):
        context=self.begin()
        self.complete(1,{'changes':{'assemblyTemplate':True}})
        local=context['root']/'assembly-template.json'
        value=json_object(local)
        value['external']='keep'
        local.write_bytes(encode(value))
        self.complete(2,{'changes':{'assemblyTemplate':True}})
        self.assertEqual('keep',json_object(local)['external'])
        self.assertIsNone(self.window.publish_context)
        recovery=next(context['root'].parent.glob(context['root'].name+'-published-recovery-*'))
        self.assertTrue((recovery/'occs-package.json').is_file())
        self.assertIn('Local refresh failed', self.result_text())
        self.assertIn(str(recovery),self.result_text())


    def test_reviewed_session_target_cannot_change_between_dry_run_and_publish(self):
        context=self.begin()
        self.window.comms.settings.payload['occs']['config_source_session_alias']='other-session'
        self.complete(1,{'changes':{'assemblyTemplate':True}})
        self.assertEqual('np',self.calls[2]['args'][2])
        self.complete(2,cancelled=True)
        self.assertFalse(context['stage'].exists())
        self.assertIsNone(self.window.publish_context)


    def test_canceled_write_retains_cli_refreshed_snapshot_without_changing_local_files(self):
        context=self.begin()
        before=(context['root']/'occs-package.json').read_bytes()
        self.complete(1,{'changes':{'assemblyTemplate':True}})
        value=json_object(context['stage']/'occs-package.json')
        value['sourceHashes']['assemblyTemplate']='possibly-published'
        (context['stage']/'occs-package.json').write_bytes(encode(value))
        self.complete(2,cancelled=True)
        recovery=next(context['root'].parent.glob(context['root'].name+'-published-recovery-*'))
        self.assertEqual('possibly-published',json_object(recovery/'occs-package.json')['sourceHashes']['assemblyTemplate'])
        self.assertEqual(before,(context['root']/'occs-package.json').read_bytes())
        self.assertFalse(context['stage'].exists())
