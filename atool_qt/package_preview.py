"""Package preview controls and independent, cancellable rendering operations."""
import copy
import json
import re
import tempfile
from datetime import date, datetime
from pathlib import Path
from uuid import uuid4
from atool_core.activity_output import activity_text, HTTP_TRACE_PREFIX, sanitized_http_value

from PySide6.QtCore import QDate, QTimer
from PySide6.QtWidgets import (QCheckBox, QDateEdit, QDialog, QFileDialog, QFormLayout,
    QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QVBoxLayout,
    QScrollArea, QWidget)
from .shared_packages import bundle_hashes, manifest, names, segment
from .languages import language_field, package_language_mapping, validate_languages

RENDER_EXTENSIONS = {
    'PDF': '.pdf', 'HTML': '.html', 'TEXT': '.txt', 'CSV': '.csv',
    'JSON': '.json', 'METADATA': '.json', 'DEBUG': '.json',
}
RENDER_TYPES = tuple(RENDER_EXTENSIONS)


def exclude_charts(payload):
    if isinstance(payload, dict):
        return {key: exclude_charts(value) for key, value in payload.items() if key != 'charts'}
    if isinstance(payload, list):
        return [exclude_charts(value) for value in payload]
    return payload


def preview_outputs(stdout):
    outputs, seen = [], set()
    for line in stdout.splitlines():
        line = re.sub(r'\x1b\[[0-9;]*m', '', line).strip()
        match = re.search(r'Preview written \[([A-Z]+)\](?:\s+\[[^\]]+\])?\s+to\s+(.+)$', line)
        if match and match.groups() not in seen:
            seen.add(match.groups())
            outputs.append(dict(renderType=match[1], path=match[2].strip()))
    return outputs


def preview_response_context(value):
    """Keep response diagnostics without copying the encoded rendered document."""
    if isinstance(value, dict):
        return {key: preview_response_context(item) for key, item in value.items()
                if key != 'AssemblyRenderOutput'}
    if isinstance(value, list):
        return [preview_response_context(item) for item in value]
    return value


class PreviewDialog(QDialog):
    def __init__(self, workspace):
        super().__init__(workspace)
        self.workspace = workspace
        self.package_source = workspace.session.source
        self.setWindowTitle('Preview Package')
        self.resize(650, 380)
        layout = QVBoxLayout(self)
        body = QWidget()
        form = QFormLayout(body)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.addRow('Package', QLabel(names(workspace.session.bundle['manifest'])[0]))
        mapped_path = workspace.mapped_data_path()
        self.input = QLineEdit(str(mapped_path or ''))
        self.input.setReadOnly(bool(mapped_path))
        input_row = QHBoxLayout()
        input_row.addWidget(self.input)
        if not mapped_path:
            browse = QPushButton('Browse…')
            browse.clicked.connect(self.browse)
            input_row.addWidget(browse)
        form.addRow('Mapped Data' if mapped_path else 'JSON File', input_row)
        self.language_settings = copy.deepcopy(workspace.comms.settings.section('language'))
        self.languages = {}
        self.mapped_language = None
        language_body = QWidget()
        language_layout = QVBoxLayout(language_body)
        for row in self.language_settings.get('display_mapping', []):
            check = QCheckBox(row['label'])
            check.setToolTip(f"Data: {row['data']}\nShort Name: {row['short_name']}")
            self.languages[row['data']] = check
            language_layout.addWidget(check)
        language_scroll = QScrollArea()
        language_scroll.setWidgetResizable(True)
        language_scroll.setWidget(language_body)
        language_scroll.setMaximumHeight(150)
        form.addRow('Languages', language_scroll)
        self.language_status = QLabel()
        self.language_status.setWordWrap(True)
        form.addRow(self.language_status)
        self.input.textChanged.connect(self.refresh_languages)
        self.refresh_languages()
        self.pre = QCheckBox('Use Pre-Prod Session Alias for this preview')
        form.addRow(self.pre)
        selected = workspace.comms.settings.get('last_preview_render_types') or ['PDF']
        self.renders = {}
        render_row = QGridLayout()
        for index, name in enumerate(RENDER_TYPES):
            check = QCheckBox(name)
            check.setChecked(name in selected)
            if name == 'DEBUG':
                check.setToolTip('Save the Comms request and response alongside the preview.')
            self.renders[name] = check
            render_row.addWidget(check, index // 3, index % 3)
        form.addRow('Render Types', render_row)
        self.timeout = QSpinBox()
        self.timeout.setRange(1, 2147483)
        try:
            seconds = int(workspace.comms.settings.get('last_preview_timeout_seconds') or workspace.comms.settings.timeout_ms // 1000)
        except (ValueError, TypeError):
            seconds = workspace.comms.settings.timeout_ms // 1000
        self.timeout.setValue(seconds)
        form.addRow('Timeout (seconds)', self.timeout)
        self.effective = QDateEdit(QDate.fromString(workspace.current_preview_effective_date(), 'yyyy-MM-dd'))
        self.effective_day = date.today()
        self.effective_edited = False
        self.effective.dateChanged.connect(self.mark_effective_edited)
        self.date_timer = QTimer(self)
        self.date_timer.setInterval(1000)
        self.date_timer.timeout.connect(self.refresh_effective_date)
        self.date_timer.start()
        self.finished.connect(self.date_timer.stop)
        self.effective.setCalendarPopup(True)
        self.effective.setDisplayFormat('yyyy-MM-dd')
        form.addRow('Effective date', self.effective)
        self.exclude = QCheckBox('Exclude Charts')
        self.exclude.setChecked(bool(workspace.comms.settings.get('last_preview_exclude_charts', False)))
        self.open_after = QCheckBox('Open after generation')
        self.open_after.setChecked(True)
        form.addRow(self.exclude)
        form.addRow(self.open_after)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        layout.addWidget(scroll)
        row = QHBoxLayout()
        row.addStretch()
        cancel, submit = QPushButton('Cancel'), QPushButton('Preview')
        submit.setDefault(True)
        cancel.clicked.connect(self.reject)
        submit.clicked.connect(self.submit)
        row.addWidget(cancel)
        row.addWidget(submit)
        layout.addLayout(row)
        available = self.screen().availableGeometry()
        self.resize(min(650, available.width() - 24), min(620, available.height() - 64))

    def mark_effective_edited(self):
        self.effective_edited = True

    def refresh_effective_date(self):
        today = date.today()
        if today != self.effective_day:
            effective = self.workspace.current_preview_effective_date()
            self.effective_day = today
            if not self.effective_edited:
                self.effective.setDate(QDate.fromString(effective, 'yyyy-MM-dd'))
                self.effective_edited = False

    def refresh_languages(self):
        mapped, mapping, available = None, '', False
        try:
            package = names(self.workspace.session.bundle['manifest'])[0]
            mapping = package_language_mapping(self.language_settings, package)
            if not self.input.text().strip():
                raise ValueError('Select a JSON file to detect its language.')
            payload = json.loads(Path(self.input.text()).expanduser().read_text(encoding='utf-8-sig'))
            parent, key = language_field(payload, mapping)
            mapped, available = parent[key], True
            if mapped in self.languages:
                message = '* identifies the language in the input data. Select one or more languages.'
            else:
                message = (f'Input language {mapped!r} has no display mapping. Select a language to replace it, '
                           'or leave all unchecked to preview the input unchanged.')
        except (OSError, ValueError) as error:
            message = f'{error} Leave all unchecked to preview the input unchanged.'
        for row in self.language_settings.get('display_mapping', []):
            check = self.languages[row['data']]
            matches = available and row['data'] == mapped
            check.setEnabled(available)
            check.setToolTip(f"Data: {row['data']}\nShort Name: {row['short_name']}\nMapping: {mapping}"
                             + ('' if available else '\n' + message))
            check.setText(row['label'] + (' *' if matches else ''))
            check.setChecked(matches)
        self.mapped_language = mapped if available and mapped in self.languages else None
        self.language_status.setText(message)

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Select JSON File', '', 'JSON Files (*.json);;All Files (*)')
        if path:
            self.input.setText(path)

    def submit(self):
        if self.workspace.session is None or self.workspace.session.source != self.package_source:
            self.workspace.report_error('Preview Package', 'The package has changed. Reopen Preview Package.')
            self.reject()
            return
        self.refresh_effective_date()
        languages = [value for value, check in self.languages.items() if check.isChecked()]
        if not languages and self.mapped_language is not None:
            self.workspace.report_error('Preview Package', 'Select at least one language.')
            return
        if self.workspace.start_package_preview(self.input.text(), [name for name, check in self.renders.items() if check.isChecked()],
                self.timeout.value(), self.effective.date().toString('yyyy-MM-dd'), pre=self.pre.isChecked(),
                exclude=self.exclude.isChecked(), open_after=self.open_after.isChecked(), languages=languages or None):
            self.accept()


class PackagePreviewActions:
    def install_preview_actions(self):
        self.preview_jobs = []
        self.preview_effective_date = date.today().isoformat()
        self.preview_effective_day = date.today()
        self.preview_action = self.action('Preview…', self.preview_package, 'Ctrl+P')
        self.cancel_preview_action = self.action('Cancel All Previews', self.cancel_package_preview, 'Ctrl+.')
        self.package_menu.insertAction(self.publish_action, self.preview_action)
        self.package_menu.insertAction(self.publish_action, self.cancel_preview_action)
        self.package_menu.aboutToShow.connect(self.update_preview_actions)

    def current_preview_effective_date(self):
        today = date.today()
        if today != self.preview_effective_day:
            self.preview_effective_date = today.isoformat()
            self.preview_effective_day = today
        return self.preview_effective_date

    def mapped_data_path(self):
        if self.session and self.session.mapped:
            if self.session.data_path is not None:
                path = Path(self.session.data_path)
                return path if path.is_file() else None
            path = Path(self.session.data_name).expanduser()
            loaded = str(self.settings.value('lastDataFile', '') or '')
            if loaded:
                loaded_path = Path(loaded).expanduser()
                if loaded_path.name == path.name and loaded_path.is_file():
                    return loaded_path
            if path.is_file():
                return path
        return None

    def update_preview_actions(self):
        if hasattr(self, 'preview_action'):
            running = any(not job.done for job in self.preview_jobs)
            self.preview_action.setEnabled(bool(self.current_bundle_dir()) and not self.package_busy())
            self.cancel_preview_action.setEnabled(running)

    def preview_package(self):
        if not self.current_bundle_dir() or self.package_busy():
            return
        dialog = getattr(self, 'preview_dialog', None)
        if dialog is not None and dialog.isVisible() and dialog.package_source == self.session.source:
            dialog.raise_()
            dialog.activateWindow()
            return
        if dialog is not None:
            dialog.close()
        self.preview_dialog = PreviewDialog(self)
        self.preview_dialog.show()

    def preview_unpublished_reasons(self):
        reasons = []
        if self.editor and self.editor.dirty:
            reasons.append('Current package has unsaved local edits.')
        roots = [(self.current_bundle_dir(), 'Local package copy')]
        if self.shared_package_dir:
            roots.append((Path(self.shared_package_dir) / 'published' / 'current', 'Shared package folder'))
        for root, label in roots:
            if not root:
                continue
            try:
                sources = manifest(root).get('sourceHashes')
                hashes = bundle_hashes(root)
                if isinstance(sources, dict) and any(key in hashes and hashes[key] != str(value) for key, value in sources.items()):
                    reasons.append(label + ' differs from the last Comms publish.')
            except (OSError, ValueError) as error:
                reasons.append(f'Could not verify {label.lower()}: {error}')
        return reasons

    def start_package_preview(self, input_path, renders, seconds, effective, *, pre=False, exclude=False, open_after=True,
                              languages=None):
        temporary = None
        batch_jobs = []
        if not self.current_bundle_dir() or self.package_busy():
            return False
        try:
            source = Path(input_path).expanduser()
            if not input_path.strip() or not source.is_file():
                raise ValueError('Select an existing JSON file.')
            if not renders or any(name not in RENDER_TYPES for name in renders):
                raise ValueError('Select at least one render type.')
            if int(seconds) <= 0:
                raise ValueError('Timeout must be a positive number of seconds.')
            date.fromisoformat(effective)
            alias = str(self.comms.settings.get('pre_prod_session_alias') or '').strip()
            if pre and not alias:
                raise ValueError('Set a Pre-Prod Session Alias in User Settings first.')
            package = names(self.session.bundle['manifest'])[0]
            language_settings = self.comms.settings.section('language')
            language_rows = [None]
            payload = None
            if languages is not None:
                validate_languages(language_settings)
                requested = set(languages)
                if not requested:
                    raise ValueError('Select at least one language.')
                language_rows = [row for row in language_settings['display_mapping'] if row['data'] in requested]
                if len(language_rows) != len(requested):
                    raise ValueError('Selected languages have changed. Reopen Preview Package.')
                payload = json.loads(source.read_text(encoding='utf-8-sig'))
                mapping = package_language_mapping(language_settings, package)
                language_field(payload, mapping)
            reasons = self.preview_unpublished_reasons()
            if reasons and QMessageBox.question(self, 'Preview Package', 'Local and/or Shared Changes have not been published to Comms; preview anyway?\n\n' + '\n'.join(reasons)) != QMessageBox.StandardButton.Yes:
                return False
            output = source.parent / f"{source.stem}-{segment(package)}-{'pre' if pre else 'non'}-{datetime.now():%Y-%m-%d_%H-%M-%S}"
            args = ['preview', '--package', package, '--input', str(source), '--output', str(output),
                    '--timeout', str(int(seconds) * 1000), '--effective-date', effective]
            if pre:
                args[1:1] = ['--session', alias]
            if exclude and payload is None:
                payload = json.loads(source.read_text(encoding='utf-8-sig'))
            variants = []
            for row in language_rows:
                path = source
                variant = payload
                if row:
                    parent, key = language_field(payload, mapping)
                    if parent[key] != row['data']:
                        variant = copy.deepcopy(payload)
                        parent, key = language_field(variant, mapping)
                        parent[key] = row['data']
                if exclude:
                    variant = exclude_charts(variant)
                if exclude or variant is not payload:
                    if temporary is None:
                        temporary = tempfile.TemporaryDirectory(prefix='atool-preview-')
                    path = Path(temporary.name) / f"input-{row['short_name'] if row else 'original'}.json"
                    path.write_text(json.dumps(variant, ensure_ascii=False), encoding='utf-8')
                variants.append((row, path))
            settings = self.comms.settings
            debug = bool(settings.payload.get('diagnostics', {}).get('debug_logging'))
            if debug:
                args.append('--verbose')
                self.log('Preview debug context:\n' + json.dumps(dict(
                    package=package, session=alias if pre else settings.get('session_alias'),
                    input=str(source), preview_inputs=[dict(language=row, path=str(path)) for row, path in variants],
                    output=str(output), languages=language_rows, render_types=renders, timeout_seconds=int(seconds),
                    effective_date=effective, exclude_charts=exclude), indent=2))
            settings.payload.setdefault('occs', {}).update(last_preview_render_types=renders,
                last_preview_timeout_seconds=int(seconds), last_preview_exclude_charts=bool(exclude))
            settings.save()
            self.preview_effective_date = effective
            remaining = len(renders) * len(variants)
            def launch(render, language, input_file):
                description = f"{language['label']} / {render}" if language else render
                def complete(result):
                    message = f'Preview complete ({description}).' if language else 'Preview complete.'
                    self.log(message + '\n' + (result.stdout or render))
                    self.statusBar().showMessage(f'Preview complete ({description}).', 7000)
                    outputs = preview_outputs(result.stdout)
                    errors = []
                    if open_after:
                        for item in outputs:
                            try:
                                self.open_output_file(render if render == 'DEBUG' else item['renderType'], item['path'])
                            except OSError as error:
                                errors.append(str(error))
                    if errors:
                        QMessageBox.warning(self, 'Open Preview', 'Preview files were generated, but could not all be opened.\n\n' + '\n'.join(errors))
                title = f'Preview Package ({description})' if language or len(renders) > 1 else 'Preview Package'
                # Per-render IDs also isolate CLI response/error sidecars.
                render_args = [*args, '--render-type', render]
                render_args[render_args.index('--input') + 1] = str(input_file)
                label = f'-{render.lower()}' if render in ('METADATA', 'DEBUG') else ''
                suffix = f"-{language['short_name']}" if language else ''
                render_args[render_args.index('--output') + 1] = f'{output}{suffix}-{uuid4().hex[:8]}{label}{RENDER_EXTENSIONS[render]}'
                job = self.run_comms_operation(title, render_args, complete,
                    channel='regular', timeout_ms=int(seconds)*1000+30000, close_on_success=True)
                self.preview_jobs.append(job)
                batch_jobs.append(job)
                def finished(result):
                    nonlocal remaining
                    try:
                        if debug:
                            self.log_preview_diagnostics(result)
                    finally:
                        self.preview_jobs.remove(job)
                        remaining -= 1
                        if temporary and remaining == 0:
                            temporary.cleanup()
                        self.update_preview_actions()
                job.completed.connect(finished)
            for language, input_file in variants:
                for render in renders:
                    launch(render, language, input_file)
            self.update_preview_actions()
            return True
        except (ValueError, OSError) as error:
            # A partially submitted batch still owns its temporary inputs until
            # the launched jobs finish cancellation, including queued jobs.
            pending = [job for job in batch_jobs if job in self.preview_jobs]
            remaining = len(pending)
            for job in pending:
                job.cancel()
            if temporary and not pending:
                temporary.cleanup()
            self.report_error('Preview Package', str(error))
            return False

    def log_preview_diagnostics(self, result):
        self.log(f'Preview debug result: exit_code={result.code}, '
                 f'cancelled={result.cancelled}, timed_out={result.timed_out}')
        for label, text in [('stdout', result.stdout), ('stderr', result.stderr)]:
            text = '\n'.join(line for line in text.splitlines() if not line.startswith(HTTP_TRACE_PREFIX))
            if text:
                self.log(f'Preview {label}:\n{activity_text(text)}')
        # Verbose preview writes the API wrapper separately from the rendered file.
        seen = set()
        for line in (result.stdout + '\n' + result.stderr).splitlines():
            line = re.sub(r'\x1b\[[0-9;]*m', '', line).strip()
            match = re.search(r'(?:Response JSON\[[A-Z]+\]: |Saved detailed preview error response to )(.+)$', line)
            if not match or match[1] in seen:
                continue
            seen.add(match[1])
            path = Path(match[1])
            try:
                text = path.read_text(encoding='utf-8-sig')
                if path.suffix == '.json':
                    text = json.dumps(sanitized_http_value(preview_response_context(json.loads(text))), indent=2, ensure_ascii=False)
                else:
                    text = activity_text(text)
                self.log(f'Preview response context ({path}):\n{text}')
            except (OSError, ValueError) as error:
                self.log(f'Could not read preview response context ({path}): {error}')

    def cancel_package_preview(self):
        for job in list(self.preview_jobs):
            if not job.done:
                job.cancel()
