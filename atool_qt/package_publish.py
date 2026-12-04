"""Staged Comms publish: Config selection, dry run, review, commit, and shared sync."""
import copy
import re
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from atool_core.jsonpath_preflight import require_valid_length_paths

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QFormLayout, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from .configuration import config_label, filtered_configs, normalize_configs
from .session import PackageSession, read_json
from .shared_packages import bundle_hashes, bundle_paths, copy_bundle_files, encode, manifest, names
from .storage import write_files
from .workflow_dialog import WorkflowDialog, workflow_label


class PublishReview(QWidget):
    """Review the dry-run destination and upload plan before a remote write."""
    def __init__(self, workspace, value, config_id):
        super().__init__()
        host = workspace.publish_context['host']
        layout = QVBoxLayout(self)
        heading = QLabel('Review package changes')
        heading.setStyleSheet('font-weight: bold;')
        layout.addWidget(heading)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        context = workspace.publish_context
        package, version = names(manifest(context['root']))

        def detail(title, text):
            label = QLabel(str(text))
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            label.setWordWrap(True)
            label.setMinimumWidth(0)
            form.addRow(title, label)

        detail('Package', value.get('package') or package)
        detail('Version', value.get('version') or version)
        detail('Comms session', context['source_alias'])
        config = value.get('configId')
        selected = context.get('selected_config', {})
        if not isinstance(config, dict):
            config = dict(selected, resolved=config or config_id)
        config_names = list(dict.fromkeys(str(config[key]) for key in ('shortName', 'name') if config.get(key)))
        detail('Configuration', ' — '.join(config_names) or config_label(selected) or config_id)
        detail('Configuration ID', config.get('resolved') or config.get('id') or config_id)
        layout.addLayout(form)

        self.changes = QTreeWidget()
        self.changes.setRootIsDecorated(False)
        self.changes.setHeaderLabels(['Component', 'Changes', 'Upload'])
        self.changes.setColumnWidth(0, 290)
        self.changes.setColumnWidth(1, 160)
        self.changes.setMinimumHeight(120)
        changes = value.get('changes')
        changes = changes if isinstance(changes, dict) else {}
        plan = value.get('uploadPlan')
        plan = plan if isinstance(plan, dict) else {}
        labels = {'assemblyTemplate': 'Assembly template', 'versionMaster': 'Version master',
                  'documentAssociations': 'Document associations', 'package': 'Package',
                  'manifest': 'Package manifest'}
        for key in dict.fromkeys([*changes, *plan]):
            if not changes.get(key) and not plan.get(key):
                continue
            item = QTreeWidgetItem([labels.get(key, str(key)),
                                   'Changed' if changes.get(key) else 'Unchanged' if key in changes else 'Not reported',
                                   ('Planned' if plan.get(key) else 'Not planned') if plan else 'Not reported'])
            for column in range(3):
                item.setToolTip(column, item.text(column))
            self.changes.addTopLevelItem(item)
        layout.addWidget(self.changes, 1)
        layout.addWidget(QLabel('Publish these changes to Comms?'))
        row = QHBoxLayout()
        row.addStretch()
        self.cancel_button = QPushButton('Cancel')
        self.cancel_button.setDefault(True)
        self.publish_button = QPushButton('Publish')
        self.cancel_button.clicked.connect(host.reject)
        self.publish_button.clicked.connect(lambda: workspace.publish_commit(config_id))
        row.addWidget(self.cancel_button)
        row.addWidget(self.publish_button)
        layout.addLayout(row)


class PublishConfigPage(QWidget):
    def __init__(self,workspace,configs):
        super().__init__()
        self.workspace=workspace
        self.host = workspace.publish_context['host']
        layout=QVBoxLayout(self)
        form=QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.DontWrapRows)
        root=workspace.publish_context['root']
        form.addRow('Package', workflow_label(' '.join(names(manifest(root)))))
        form.addRow('Comms session', workflow_label(workspace.publish_context['source_alias']))
        folder=QPlainTextEdit(str(root))
        folder.setReadOnly(True)
        folder.setFixedHeight(folder.fontMetrics().lineSpacing()*3+16)
        form.addRow('Package Folder',folder)
        self.config=QComboBox()
        for config in configs:
            self.config.addItem(f"{config_label(config) or config['id']} [{config['id']}]",config)
        current=str(workspace.comms.settings.get('last_config_id') or '')
        for index in range(self.config.count()):
            if self.config.itemData(index)['id']==current:
                self.config.setCurrentIndex(index)
                break
        form.addRow('Configuration',self.config)
        layout.addLayout(form)
        layout.addStretch()
        row=QHBoxLayout()
        row.addStretch()
        cancel,submit=QPushButton('Cancel'),QPushButton('Dry Run')
        row.addWidget(cancel)
        row.addWidget(submit)
        layout.addLayout(row)
        cancel.setAutoDefault(False)
        submit.setDefault(True)
        cancel.clicked.connect(self.host.reject)
        submit.clicked.connect(self.submit)
        self.status = workflow_label('')
        layout.insertWidget(layout.count() - 1, self.status)

    def submit(self):
        config=self.config.currentData()
        if config and self.workspace.set_active_config(config, on_error=self.status.setText):
            self.workspace.publish_context['selected_config']=copy.deepcopy(config)
            self.workspace.publish_dry_run(config['id'])


class PackagePublishActions:
    def install_publish_actions(self):
        self.publish_context=None
        self.publish_action=self.action('Publish Package to Comms…',self.publish_package,'Ctrl+Shift+U')
        before=next(action for action in self.package_menu.actions() if action.text()=='Check Shared Folder Sync…')
        self.package_menu.insertAction(before,self.publish_action)
        self.package_menu.aboutToShow.connect(self.update_publish_actions)

    def update_publish_actions(self):
        if hasattr(self,'publish_action'):
            self.publish_action.setEnabled(self.shared_mode=='edit' and bool(self.current_bundle_dir()) and not self.package_busy())

    def publish_package(self, *, target_entry=None, source_alias=None, config_ids=None, on_success=None,
                        host=None, reviewed_sync=None):
        detached = target_entry is not None
        if self.package_busy() or (not detached and (not self.current_bundle_dir() or self.shared_mode!='edit' or not self.shared_package_dir)):
            message = 'Open a shared package for edit before publishing to Comms.'
            if host is not None:
                host.show_result(message)
            else:
                self.report_error('Publish Package to Comms', message)
            return False
        if host is None:
            host = WorkflowDialog(self)
            host.setWindowModality(Qt.WindowModality.WindowModal)
            host.resize(750, 460)
            self.publish_dialog = host
        host.setWindowTitle('Publish Package to Comms')
        host.show()

        def review_sync(action, heading):
            message, can_continue = self.shared_sync_issue(action)
            if not can_continue:
                host.show_result(heading + '\n\n' + message)
                return False
            if message and message != reviewed_sync:
                host.prompt(heading + '\n\n' + message,
                            [('Done', host.accept), ('Continue to Publish', lambda: self.publish_package(
                                target_entry=target_entry, source_alias=source_alias, config_ids=config_ids,
                                on_success=on_success, host=host, reviewed_sync=message))])
                return True
            return None

        if detached:
            waiting = review_sync('lock the copied target for publishing', 'Prepare the target package for publishing')
            if waiting is not None:
                return waiting
        temporary=None
        target_lock=None
        store=self.shared_store()
        try:
            if detached:
                root=store.open_copy(target_entry, 'edit', require_unlocked=True)
                shared_dir=target_entry['package_dir']
                target_lock=store.entry(shared_dir)['lock']
            else:
                self.flush_properties()
                if self.editor.dirty and not self.save_package():
                    host.show_result('The package could not be saved.')
                    return False
                root=self.current_bundle_dir().resolve()
                shared_dir=self.shared_package_dir
            if self.comms.settings.get("check_jsonpath_length", False) is True:
                if not detached:
                    require_valid_length_paths(self.session.payload)
                require_valid_length_paths(read_json(bundle_paths(root, manifest(root))['assemblyTemplate']))
            if not detached and not store.matches(root, shared_dir):
                waiting = review_sync('update this shared package', 'Update shared storage before publishing')
                if waiting is not None:
                    return waiting
                store.publish(root, shared_dir, release=False)
            store.verify_update(root,store.entry(shared_dir))
            temporary=tempfile.TemporaryDirectory(prefix='atool-publish-')
            stage=(Path(temporary.name)/'bundle').resolve()
            hashes=bundle_hashes(root)
            original_manifest=copy.deepcopy(manifest(root))
            shutil.copytree(root,stage)
            source_paths=copy_bundle_files(root,stage)
            if bundle_hashes(root)!=hashes:
                temporary.cleanup()
                raise ValueError('The package changed while preparing its publish snapshot.')
            self.publish_context=dict(temporary=temporary,stage=stage,root=root,shared_dir=shared_dir,
                detached=detached,target_lock=target_lock,active_root=self.current_bundle_dir(),
                source_paths=source_paths,original_manifest=original_manifest,source_hashes=hashes,stage_hashes=bundle_hashes(stage),session=self.session,host=host,store=store,retried_configs=set(),
                source_alias=str(source_alias or self.comms.settings.get('config_source_session_alias') or 'np'),
                on_success=on_success,allowed_config_ids=None if config_ids is None else set(config_ids))
            context = self.publish_context

            def closed(_):
                if self.publish_context is context:
                    warning = self.finish_publish()
                    if warning:
                        self.report_error('Release Copied Package Lock', warning)

            host.finished.connect(closed)
            context['closed'] = closed
            self.update_actions()
            alias=context['source_alias']
            def listed(result):
                try:
                    configs=filtered_configs(normalize_configs(result.value),str(self.comms.settings.get('config_id_filter') or ''))
                except re.error as error:
                    self.publish_failed(str(error),'','configs')
                    return
                if config_ids is not None:
                    configs=[config for config in configs if config['id'] in config_ids]
                if not configs:
                    self.publish_failed('No valid open configurations are available. Check the Configuration Filter.','','configs')
                    return
                page = PublishConfigPage(self, configs)
                host.show_page(page)
                host.resize(host.width(), 275)
                page.config.setFocus()
            self.publish_operation('List Publish Configs',['list-configs','--session',alias,'--timeout',str(self.comms.settings.timeout_ms)],listed,
                on_failure=lambda message:self.publish_failed(message,'','configs'))
            return True
        except (OSError,ValueError) as error:
            if self.publish_context is None:
                if temporary:
                    temporary.cleanup()
                if target_lock:
                    try:
                        store.release(target_entry, expected=target_lock)
                    except (OSError, ValueError) as lock_error:
                        host.show_result(f'{error}\n\nCould not release the target lock. {lock_error}')
                        return False
            self.show_publish_result(host, str(error))
            return False

    def publish_operation(self,title,args,callback,*,on_failure=None):
        context=self.publish_context
        def completed(result):
            if self.publish_context is context:
                callback(result)
        def failed(message):
            if self.publish_context is context and on_failure:
                on_failure(message)
        job=self.run_comms_operation(title,args,completed,require_json=True,on_failure=failed,close_on_success=True,
                                     host=context['host'])
        self.package_download_jobs.append(job)
        def finished(result):
            if job in self.package_download_jobs:
                self.package_download_jobs.remove(job)
            if result.cancelled and self.publish_context is context:
                message = 'Publish canceled.'
                if '--dry-run' not in args and args[:1] == ['package']:
                    message += ' Check Comms to verify whether it applied the changes.'
                    try:
                        changed = bundle_hashes(context['stage']) != context['stage_hashes']
                    except (ValueError, OSError):
                        changed = True
                    if changed:
                        try:
                            recovery = self.preserve_publish_snapshot(context)
                            message += '\n\nRefreshed files are available at ' + str(recovery)
                        except OSError as error:
                            message += '\n\nCould not retain the refreshed files. ' + str(error)
                self.show_publish_result(context['host'], message)
            self.update_actions()
        job.completed.connect(finished)
        if job.done:
            self.package_download_jobs.remove(job)
        self.update_actions()
        return job

    def verify_publish_snapshot(self):
        context=self.publish_context
        if not context or self.session is not context['session'] or self.current_bundle_dir()!=context.get('active_root',context['root']):
            raise ValueError('The active package changed. Start a new publish dry run.')
        if bundle_hashes(context['root'])!=context['source_hashes']:
            raise ValueError('Local package files changed after the dry-run snapshot. Start a new dry run.')
        if bundle_hashes(context['stage'])!=context['stage_hashes']:
            raise ValueError('The reviewed publish snapshot changed. Start a new dry run.')
        if self.comms.settings.get("check_jsonpath_length", False) is True:
            require_valid_length_paths(read_json(bundle_paths(context['stage'], manifest(context['stage']))['assemblyTemplate']))
        store = context['store']
        entry = store.entry(context['shared_dir'])
        if not entry:
            raise ValueError('The shared package version is no longer available.')
        store.verify_update(context['root'], entry)
        return context

    def publish_args(self,config,dry_run):
        context=self.verify_publish_snapshot()
        if context.get('allowed_config_ids') is not None and str(config) not in context['allowed_config_ids']:
            raise ValueError('Choose a Config selected for this guided migration before publishing.')
        args=['package','--session',context['source_alias'],'save',str(context['stage']),'--config-id',str(config)]
        if dry_run:
            args+=['--dry-run']
        return args+['--timeout',str(self.comms.settings.timeout_ms)]

    def publish_dry_run(self,config):
        try:
            args=self.publish_args(config,True)
        except (OSError,ValueError) as error:
            self.publish_failed(str(error),config,'validation')
            return
        def reviewed(result):
            self.verify_publish_snapshot()
            changes=result.value.get('changes')
            if self.publish_context.get('on_success') and (not isinstance(changes,dict) or not changes or any(type(value) is not bool for value in changes.values())):
                raise ValueError('The publish dry run did not return verified change flags. Retry before continuing the migration.')
            changed = any(changes.values()) if isinstance(changes, dict) else False
            host = self.publish_context['host']
            if not changed:
                self.statusBar().showMessage('Comms dry run complete: no changes.',5000)
                self.notify_publish_success(config,no_changes=True)
                self.show_publish_result(host, 'Comms dry run complete. No package changes to publish.')
                return
            review = PublishReview(self, result.value, config)
            host.show_page(review)
            host.resize(host.width(), 440)
            review.cancel_button.setDefault(True)
            review.cancel_button.setFocus()
        self.publish_operation('Comms Publish Dry Run',args,reviewed,on_failure=lambda message:self.publish_failed(message,config,'dry-run'))

    def publish_commit(self,config):
        if self.publish_context:
            self.publish_context['config_id']=str(config)
        try:
            args=self.publish_args(config,False)
        except (OSError,ValueError) as error:
            self.publish_failed(str(error),config,'validation')
            return
        self.publish_operation('Publish Package to Comms',args,self.publish_completed,
            on_failure=lambda message:self.publish_failed(message,config,'publish'))

    def publish_summary(self,value):
        context=self.publish_context
        package,version=names(manifest(context['root'])) if context else ('','')
        lines=[f"Package: {value.get('package',package)}",f"Version: {value.get('version',version)}"]
        config=value.get('configId')
        if isinstance(config,dict):
            lines.append('Configuration: '+' - '.join(str(config.get(key) or '') for key in ('shortName','name','resolved') if config.get(key)))
        changes=value.get('changes')
        changed=[str(key) for key,flag in changes.items() if flag] if isinstance(changes,dict) else []
        lines.append('Changed: '+(', '.join(changed) or 'none'))
        plan=value.get('uploadPlan')
        planned=[str(key) for key,flag in plan.items() if flag] if isinstance(plan,dict) else []
        if planned and planned!=changed:
            lines.append('Will upload: '+', '.join(planned))
        return '\n'.join(lines)

    def publish_completed(self,result):
        context=self.publish_context
        try:
            if bundle_hashes(context['root'])!=context['source_hashes']:
                raise ValueError('Local files changed during publishing.')
            value=manifest(context['stage'])
            files={}
            for key,path in bundle_paths(context['stage'],value).items():
                if key=='documentAssociations' and not path.exists():
                    continue
                destination=context['source_paths'][key]
                files[destination]=path.read_bytes()
            for key in ('files','bundlePath'):
                if key in context['original_manifest']:
                    value[key]=copy.deepcopy(context['original_manifest'][key])
                elif key=='bundlePath' and value.get(key)==str(context['stage']):
                    value[key]=str(context['root'])
                elif key=='files':
                    value.pop(key,None)
            files[context['source_paths']['manifest']]=encode(value)
            write_files(files)
            refreshed=PackageSession.open(context['root'])
            if not context.get('detached'):
                previous=self.session
                if previous.mapped:
                    refreshed.map_data(previous.data,previous.data_name)
                    refreshed.data_path=previous.data_path
                    refreshed.mapping_revision=previous.mapping_revision
                previous_editor=self.editor
                from .editor import PackageEditor
                self.editor=PackageEditor(refreshed)
                if previous_editor:
                    self.editor.retain_history(previous_editor)
                self.set_session(refreshed,preserve_selection=True)
                context['session']=refreshed
            self.record_package_mru(*names(refreshed.bundle['manifest']))
            summary = 'Package published to Comms.\n\n' + self.publish_summary(result.value)
        except (OSError, ValueError) as error:
            try:
                recovery = self.preserve_publish_snapshot(context)
            except OSError:
                warning = 'The refreshed publish snapshot could not be retained in local storage.'
            else:
                warning = 'Refreshed files are available at ' + str(recovery)
            self.show_publish_result(context['host'],
                                     f'Published to Comms. Local refresh failed.\n\n{error}\n\n{warning}')
            return
        self.refresh_published_shared_copy(context, summary)

    def refresh_published_shared_copy(self, context, summary, *, reviewed_sync=None):
        if self.publish_context is not context:
            return
        host = context['host']
        action = 'update this shared package after publishing'
        issue, can_continue = self.shared_sync_issue(action)

        def complete(warning=''):
            message = summary
            if warning:
                message += '\n\nShared storage warning:\n' + warning
                if context['detached']:
                    message += '\nRefreshed target files are retained at ' + str(context['root'])
            else:
                self.notify_publish_success(context.get('config_id', ''))
            self.statusBar().showMessage('Package published to Comms.' +
                                         (' Shared storage needs attention.' if warning else ''), 7000)
            self.log(message)
            self.show_publish_result(host, message)

        if not can_continue:
            complete(issue)
            return
        if issue and issue != reviewed_sync:
            host.prompt(summary + '\n\n' + issue,
                        [('Skip Shared Update', lambda: complete('Shared folder sync could not be confirmed.')),
                         ('Update Shared Storage', lambda: self.refresh_published_shared_copy(context, summary,
                                                                                              reviewed_sync=issue))])
            return
        try:
            store = context['store']
            store.publish(context['root'], context['shared_dir'], reason='publishedToComms',
                          release=context['detached'])
            baseline = context['root'] / store.BASELINE
            from .shared_packages import json_object
            metadata = json_object(baseline)
            metadata['reason'] = 'publishedToComms'
            write_files({baseline: encode(metadata)})
        except (OSError, ValueError) as error:
            complete(str(error))
        else:
            complete()

    def notify_publish_success(self,config,*,no_changes=False):
        context=self.publish_context
        if context and context.get('on_success'):
            package,version=names(manifest(context['root']))
            context['on_success'](dict(package=package,version=version,config_id=str(config),
                                       source=context['source_alias'],no_changes=no_changes))

    def preserve_publish_snapshot(self,context):
        recovery=context['root'].parent/(context['root'].name+'-published-recovery-'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
        shutil.copytree(context['stage'],recovery)
        return recovery

    def publish_failed(self, message, config, stage):
        context = self.publish_context
        if context is None:
            return
        host = context['host']
        match = re.search(r"SFD0375\s*-\s*Item is locked for editing under ConfigId\s+([^\s'\".,;]+)", message)
        locked = match.group(1).strip() if match else ''
        if locked and context['allowed_config_ids'] is not None and locked not in context['allowed_config_ids']:
            self.show_publish_result(host, f'The package is locked under Config {locked}, which is outside '
                                           'this guided migration. Resolve the lock before continuing.')
            return
        if (locked and stage in ('dry-run', 'publish') and locked.casefold() != str(config).casefold()
                and locked.casefold() not in context['retried_configs']):
            def retry():
                context['retried_configs'].add(locked.casefold())
                alias = context['source_alias']

                def resolved(result):
                    configs = normalize_configs(result.value)
                    target = next((item for item in configs if locked.casefold() in {
                        str(item.get(key) or '').casefold() for key in ('id', 'shortName', 'name')}),
                        dict(id=locked, shortName=locked))
                    if self.set_active_config(target, on_error=lambda error: self.show_publish_result(host, error)):
                        context['selected_config'] = copy.deepcopy(target)
                        self.publish_dry_run(target['id'])

                self.publish_operation('Resolve Locked Publish Config',
                                       ['list-configs', '--session', alias, '--timeout', str(self.comms.settings.timeout_ms)],
                                       resolved, on_failure=lambda error: self.publish_failed(error, locked, 'configs'))

            host.prompt(f'Package is locked under Config {locked}. Resolve that Config and retry with a new dry run?',
                        [('Cancel', host.reject), ('Retry Dry Run', retry)])
            return
        self.show_publish_result(host, message)

    def show_publish_result(self, host, message):
        warning = self.finish_publish()
        if warning:
            message += '\n\nCould not release the target lock. ' + warning
        host.show_result(message)

    def finish_publish(self):
        context = self.publish_context
        self.publish_context = None
        warning = ''
        if context:
            context['host'].finished.disconnect(context['closed'])
            if context.get('target_lock'):
                try:
                    store = context['store']
                    entry = store.entry(context['shared_dir'])
                    lock = entry.get('lock') if entry else None
                    if lock and lock.get('lockToken') == context['target_lock'].get('lockToken'):
                        store.release(entry, expected=lock)
                except (OSError, ValueError) as error:
                    warning = str(error)
            context['temporary'].cleanup()
        if hasattr(self, 'publish_action'):
            self.update_actions()
        return warning
