"""Asynchronous OCCS CLI transport, using the original application's contracts."""
from __future__ import annotations

import codecs
import json
import logging
import os
import shutil
import signal
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal
from atool_core.activity_output import HTTP_TRACE_PREFIX
from atool_core.resource_cache import ResourceDownload
from .runtime import bundled_runtime


class CommsSettings:
    def __init__(self, path=None):
        self.path = Path(path or Path.home() / '.atool' / '.settings.json')
        self.payload = {}
        if self.path.exists():
            value = json.loads(self.path.read_text(encoding='utf-8'))
            if not isinstance(value, dict):
                raise ValueError('User settings must be a JSON object.')
            self.payload = value

    def get(self, key, default=None):
        settings = self.payload.get('occs', {})
        return settings.get(key, default) if isinstance(settings, dict) else default

    @property
    def cli(self):
        runtime = bundled_runtime()
        default = runtime / 'occs-cli' / 'bin' / 'occs.js' if runtime else None
        sibling = Path(__file__).resolve().parents[2] / 'ccs-tools' / 'OCCS-CLI' / 'bin' / 'occs.js'
        return str(Path(self.get('cli_path') or default or (sibling if sibling.exists() else 'occs')).expanduser())

    @property
    def timeout_ms(self):
        try:
            return max(1000, int(float(self.get('request_timeout_seconds', 360)) * 1000))
        except (TypeError, ValueError):
            return 360000

    @property
    def sso_timeout_ms(self):
        try:
            return max(1000, int(self.get('sso_timeout_seconds', 300)) * 1000)
        except (TypeError, ValueError):
            return 300000

    def command(self, args):
        args = [str(arg) for arg in args]
        content_html_path = None
        if args[:2] == ['content', 'save'] and '--html' in args[4:]:
            html_index = args.index('--html', 4)
            content_html_path = args[html_index + 1]
            del args[html_index:html_index + 2]
        if args[:1] == ['login'] and '--sso' in args:
            if '--sso-timeout' not in args:
                args += ['--sso-timeout', str(self.sso_timeout_ms)]
            browser = str(self.get('sso_browser_path') or '').strip()
            if browser and '--browser-executable' not in args:
                args += ['--browser-executable', str(Path(browser).expanduser())]
        alias = str(self.get('session_alias', '') or '').strip()
        if args and alias and '--session' not in args and args[0] in {'field-usage', 'package', 'content', 'document', 'compare', 'preview', 'convertxml', 'list-configs', 'list-emails', 'list-email-routes', 'create-config'}:
            args = [args[0], '--session', alias, *args[1:]]
        runtime = bundled_runtime()
        node = str(runtime / 'node' / ('node.exe' if os.name == 'nt' else 'node')) if runtime else 'node'
        if args[:1] == ['preview'] and args[-2:] == ['--render-type', 'DEBUG']:
            cli = Path(shutil.which(self.cli) or self.cli).expanduser().resolve()
            bridge = Path(__file__).with_name('debug_preview.mjs')
            return [node, str(bridge), str(cli), *args]
        if content_html_path is not None:
            cli = Path(shutil.which(self.cli) or self.cli).expanduser().resolve()
            bridge = Path(__file__).with_name('content_save.mjs')
            return [node, str(bridge), str(cli), content_html_path, *args]
        if args[:1] == ['migration-login'] or '--atool-migration-login' in args or '--atool-password-login' in args:
            cli = Path(shutil.which(self.cli) or self.cli).expanduser().resolve()
            bridge = Path(__file__).with_name('migration_login.mjs')
            return [node, str(bridge), str(cli), *args]
        return [node, self.cli, *args] if self.cli.endswith('.js') else [self.cli, *args]

    @property
    def cwd(self):
        if bundled_runtime():
            path = Path.home() / '.atool' / 'cli-work'
            path.mkdir(parents=True, exist_ok=True)
            return str(path)
        path = Path(self.cli)
        if not path.exists():
            return None
        return str(path.parent.parent if path.parent.name == 'bin' else path.parent)


@dataclass
class CommandResult:
    code: int
    stdout: str
    stderr: str
    value: dict | None
    cancelled: bool = False
    timed_out: bool = False

    @property
    def successful(self):
        return self.code == 0 and not self.cancelled and not self.timed_out and not (self.value and (self.value.get('success') is False or self.value.get('ok') is False))

    @property
    def message(self):
        if self.cancelled:
            return 'Cancelled.'
        if self.timed_out:
            return 'The Comms request timed out.'
        if self.value:
            error = self.value.get('error')
            if isinstance(error, str) and error.strip():
                return error.strip()
            if isinstance(error, dict) and error.get('message'):
                message = str(error['message'])
                details = error.get('details')
                if isinstance(details, dict):
                    message += '\n' + '\n'.join(f'{key}: {value}' for key, value in details.items())
                return message
            if self.value.get('message'):
                return str(self.value['message'])
        stderr = '\n'.join(line for line in self.stderr.splitlines() if not line.startswith(HTTP_TRACE_PREFIX))
        return stderr.strip() or self.stdout.strip() or f'OCCS CLI exited with status {self.code}.'


class CommandJob(QObject):
    completed = Signal(object)
    output = Signal(str)
    http_trace = Signal(str)

    def __init__(self, settings, args, parent=None, timeout_ms=None, *, private_input=None):
        super().__init__(parent)
        self.settings, self.args = settings, args
        self.private_input = private_input
        self.conversion_home = None
        self.process = QProcess(self)
        if os.name != 'nt':
            parameters = QProcess.UnixProcessParameters()
            parameters.flags = QProcess.UnixProcessFlag.CreateNewSession
            self.process.setUnixProcessParameters(parameters)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timeout_ms = timeout_ms or settings.timeout_ms + 30000
        self.batch_conversion = (
            args[:1] == ['convertxml'] and '--input' in args[:-1]
            and Path(args[args.index('--input') + 1]).is_dir()
        )
        self.stdout = bytearray()
        self.stderr = bytearray()
        self.stderr_display_pending = ''
        self.stderr_discarding = False
        self.stderr_decoder = codecs.getincrementaldecoder('utf-8')(errors='replace')
        self.cancelled = self.timed_out = self.done = False
        self.started_at = None
        self.duration = None
        self.phase = 'original'
        self.login_attempted = self.read_retried = False
        self.login_alias = None
        self.original_failure = None
        self.resource_download = None
        self.running_sso_login = False
        self.service = parent
        self.process.readyReadStandardOutput.connect(self.read_stdout)
        self.process.readyReadStandardError.connect(self.read_stderr)
        self.process.finished.connect(self.finish)
        self.process.errorOccurred.connect(self.process_error)
        self.timer.timeout.connect(self.timeout)

    def start(self):
        if self.started_at is None and not self.done and not self.cancelled:
            self.started_at = time.monotonic()
        self.start_command(self.args)

    @property
    def elapsed_seconds(self):
        if self.duration is not None:
            return self.duration
        return max(0.0, time.monotonic() - self.started_at) if self.started_at is not None else 0.0

    def start_command(self, args, timeout_ms=None):
        if self.done:
            return
        if self.cancelled:
            self.finish(-1)
            return
        self.stdout.clear()
        self.stderr.clear()
        self.stderr_display_pending = ''
        self.stderr_discarding = False
        self.stderr_decoder.reset()
        if args is self.args:
            try:
                if self.resource_download is None:
                    self.resource_download = ResourceDownload(args)
                args = self.resource_download.args
            except (OSError, ValueError) as error:
                self.stderr.extend(str(error).encode())
                self.finish(-1)
                return
        command = self.settings.command(args)
        self.running_sso_login = args[:1] == ['login'] and '--sso' in args
        environment = QProcessEnvironment.systemEnvironment()
        if self.args[:1] == ['smoke']:
            smoke=self.settings.payload.get('smoke_tests',{})
            browser=str(smoke.get('browser_path') or '').strip()
            if browser:
                environment.insert('OCCS_SMOKE_BROWSER',str(Path(browser).expanduser()))
            folders=str(smoke.get('tools_path') or '').strip()
            if folders:
                expanded=os.pathsep.join(str(Path(folder.strip()).expanduser()) for folder in folders.split(os.pathsep) if folder.strip())
                environment.insert('PATH',expanded+os.pathsep+environment.value('PATH'))
        debug = bool(self.settings.payload.get('diagnostics', {}).get('debug_logging'))
        private_login = args[:1] == ['migration-login'] or '--atool-migration-login' in args or '--atool-password-login' in args
        environment.insert('OCCS_HTTP_DEBUG', '1' if debug and self.phase == 'original' and args[:1] != ['login'] and not private_login else '0')
        self.process.setProcessEnvironment(environment)
        if self.settings.cwd:
            self.process.setWorkingDirectory(self.settings.cwd)
        encoded_input = None
        if self.private_input is not None:
            private_input = dict(self.private_input)
            if args[:1] == ['convertxml'] and '--atool-password-login' in args:
                try:
                    self.conversion_home = tempfile.TemporaryDirectory(prefix='atool-conversion-', ignore_cleanup_errors=True)
                except OSError as error:
                    self.stderr.extend(str(error).encode('utf-8'))
                    self.finish(-1)
                    return
                private_input['conversion_home'] = self.conversion_home.name
            encoded_input = json.dumps(private_input).encode('utf-8')
            self.private_input = None
        self.process.start(command[0], command[1:])
        if encoded_input is not None:
            self.process.write(encoded_input)
        self.process.closeWriteChannel()
        if args[:1] == ['login'] and '--sso' in args and timeout_ms is None:
            timeout_ms = self.settings.sso_timeout_ms + 30000
        self.timer.start(timeout_ms or self.timeout_ms)

    def read_stdout(self):
        if not self.process.isOpen():
            return
        chunk = bytes(self.process.readAllStandardOutput())
        self.stdout.extend(chunk)
        if chunk and self.batch_conversion and self.timer.isActive():
            # The CLI applies its request timeout to each conversion in the batch.
            self.timer.start()
        if self.phase == 'original' and self.args[:1] != ['login']:
            self.output.emit(chunk.decode('utf-8', errors='replace'))

    def read_stderr(self):
        if not self.process.isOpen():
            return
        chunk = bytes(self.process.readAllStandardError())
        self.display_stderr(self.stderr_decoder.decode(chunk))

    def display_stderr(self, text, *, flush=False):
        lines = (self.stderr_display_pending + text).split('\n')
        self.stderr_display_pending = '' if flush else lines.pop()
        display = self.phase == 'original' and self.args[:1] != ['login']
        for line in lines:
            if self.stderr_discarding:
                line = '[Oversized diagnostic line omitted]'
                self.stderr_discarding = False
            if len(line) > 1024 * 1024:
                line = '[Oversized diagnostic line omitted]'
            if line.startswith(HTTP_TRACE_PREFIX):
                # Stream diagnostics to their sink without retaining a second
                # copy of every request/response in the operation result.
                if display:
                    self.http_trace.emit(line)
            elif line:
                self.stderr.extend((line + '\n').encode('utf-8'))
                if len(self.stderr) > 256 * 1024:
                    del self.stderr[:-256 * 1024]
                if display:
                    self.output.emit(line + '\n')
        if len(self.stderr_display_pending) > 1024 * 1024:
            self.stderr_display_pending = ''
            self.stderr_discarding = True

    def process_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.stderr.extend(self.process.errorString().encode())
            self.finish(-1)

    def timeout(self):
        self.timed_out = True
        self.stop_process()

    def cancel(self):
        self.cancelled = True
        self.stop_process()

    def stop_process(self):
        if self.process.state() == QProcess.ProcessState.NotRunning:
            self.finish(-1)
        else:
            if os.name != 'nt' and self.process.processId():
                try:
                    # Playwright handles SIGTERM by closing the sign-in browser.
                    os.killpg(int(self.process.processId()), signal.SIGTERM if self.running_sso_login else signal.SIGKILL)
                except ProcessLookupError:
                    self.process.kill()
            elif self.running_sso_login and self.process.processId():
                started, _ = QProcess.startDetached('taskkill', ['/PID', str(self.process.processId()), '/T', '/F'])
                if not started:
                    self.process.kill()
            else:
                self.process.kill()
            QTimer.singleShot(3000 if self.running_sso_login else 1000, self.kill_if_running)

    def kill_if_running(self):
        if not self.done and self.process.state() != QProcess.ProcessState.NotRunning:
            self.process.kill()

    def finish(self, code, *_):
        if self.done:
            return
        self.timer.stop()
        self.read_stdout()
        self.read_stderr()
        self.display_stderr(self.stderr_decoder.decode(b'', final=True), flush=True)
        stdout = self.stdout.decode('utf-8', errors='replace')
        stderr = self.stderr.decode('utf-8', errors='replace')
        try:
            value = json.loads(stdout)
        except ValueError:
            value = None
        if not isinstance(value, dict):
            value = None
        result = CommandResult(code, stdout, stderr, value, self.cancelled, self.timed_out)
        if self.phase == 'login':
            self.service.release_login(self)
            if result.successful:
                self.phase = 'original'
                QTimer.singleShot(0, self.start)
                return
            if not result.cancelled and not result.timed_out:
                result = CommandResult(-1, '', self.original_failure.message + '\n\nAutomatic login failed: ' + result.message, None)
        # Migration uses two sessions and may already have initiated movement.
        # Its caller refreshes both explicitly; never guess an alias or replay it.
        elif not result.successful and not self.cancelled and not self.timed_out and self.args[:1] not in (['migrate'], ['migration-login']) and '--atool-password-login' not in self.args:
            from .comms_login import login_args, sso_expired_error
            try:
                alias = str(self.args[self.args.index('--session') + 1])
            except (ValueError, IndexError):
                alias = str(self.settings.get('session_alias') or '')
            sso_expired = sso_expired_error(result.message) or (unauthorized_error(result.message) and '--sso' in login_args(alias))
            missing_session = 'session not found' in result.message.casefold()
            if self.args[:1] != ['login'] and (sso_expired or missing_session):
                reason = 'Your Comms session was not found.' if missing_session else 'Your Comms SSO session expired or was rejected.'
                result = CommandResult(code or -1, '', reason + ' Sign in using the Comms sign-in window, then retry this operation. You can also open it from Settings → Sign In to Comms….', None)
                self.service.sign_in_required.emit(alias)
            elif not self.login_attempted and self.args[:1] != ['login'] and unauthorized_error(result.message):
                self.login_attempted = True
                self.original_failure = result
                try:
                    self.login_alias = str(self.args[self.args.index('--session') + 1])
                except (ValueError, IndexError):
                    self.login_alias = str(self.settings.get('session_alias') or '')
                self.phase = 'login_wait'
                self.output.emit('Session expired. Refreshing Comms login…\n')
                self.service.acquire_login(self)
                return
            if getattr(self, 'channel', '') == 'read' and not self.read_retried and transient_error(result.message):
                self.read_retried = True
                QTimer.singleShot(2000, self.start)
                return
        if self.resource_download is not None:
            try:
                if result.successful:
                    self.resource_download.commit(stdout, stderr)
            except (OSError, ValueError) as error:
                result = CommandResult(-1, stdout, str(error), None)
            finally:
                self.resource_download.cleanup()
        self.done = True
        self.private_input = None
        if self.conversion_home is not None:
            self.conversion_home.cleanup()
            self.conversion_home = None
        self.duration = self.elapsed_seconds
        self.completed.emit(result)

    def start_login(self):
        from .comms_login import login_args
        self.phase = 'login'
        args = login_args(self.login_alias)
        if '--sso' not in args:
            from .migration_login import selected_password_login
            try:
                credentials=selected_password_login(self.service,self.login_alias)
            except ValueError:
                credentials=None
            if credentials is not None:
                self.private_input=credentials
                args=['migration-login','signin',*args[1:]]
        self.start_command(args, None if '--sso' in args else self.settings.timeout_ms)


def unauthorized_error(message):
    normalized = message.casefold()
    if '401' in normalized and any(marker in normalized for marker in ('unauthorized', 'authorization required', 'status code 401', 'status: 401')):
        return True
    return 'unauthorized' in normalized and any(marker in normalized for marker in ('token may have expired', 'session may have expired', 'occs login', 'please log in again'))


def transient_error(message):
    return any(marker in message.casefold() for marker in ('etimedout', 'econnreset', 'econnrefused', 'eai_again', 'socket hang up'))


class CommsService(QObject):
    """Bounded command queue; job-specific and all-job cancellation."""
    changed = Signal()
    submitted = Signal(object)
    sign_in_required = Signal(str)

    def __init__(self, settings=None, parent=None, concurrency=4):
        super().__init__(parent)
        self.settings = settings or CommsSettings()
        self.concurrency = concurrency
        self.channel_limits = {'regular': concurrency, 'read': 4, 'resources': 4, 'download_all': 1}
        self.active, self.pending = [], []
        self.logins = {}
        self.login_waiters = {}
        self.migration_logins = {}
        self.style_catalogs = {}

    def submit(self, args, callback=None, timeout_ms=None, *, channel='regular', exclusive_key=None, private_input=None):
        if channel not in self.channel_limits:
            raise ValueError('Unknown Comms operation channel.')
        job = CommandJob(self.settings, args, self, timeout_ms, private_input=private_input)
        job.channel = channel
        job.exclusive_key = exclusive_key or self.operation_key(args)
        if callback:
            job.completed.connect(callback)
        job.completed.connect(lambda result: self.finished(job))
        self.pending.append(job)
        self.submitted.emit(job)
        logging.getLogger('atool_qt').debug('Comms operation queued: %s (%s)', str(args[0]) if args else '(empty)', channel)
        QTimer.singleShot(0, self.drain)
        self.changed.emit()
        return job

    def drain(self):
        while self.pending:
            job = next((candidate for candidate in self.pending if
                        sum(active.channel == candidate.channel for active in self.active) < self.channel_limits[candidate.channel] and
                        (not candidate.exclusive_key or all(active.exclusive_key != candidate.exclusive_key for active in self.active))), None)
            if job is None:
                break
            self.pending.remove(job)
            self.active.append(job)
            job.start()
        self.changed.emit()

    @staticmethod
    def operation_key(args):
        args = [str(arg) for arg in args]
        def option(name):
            try:
                return args[args.index(name) + 1].strip().casefold()
            except (ValueError, IndexError):
                return ''
        if args[:1] == ['login']:
            return 'login:' + option('--session')
        config = option('--config-id')
        if config and ((args[:1] == ['package'] and 'save' in args) or args[:1] in (['content'], ['document'], ['close-config'])):
            return 'config:' + config
        if args[:1] == ['migrate']:
            return 'migration:' + option('--source-session') + ':' + option('--target-session')
        return None

    def finished(self, job):
        logging.getLogger('atool_qt').debug('Comms operation finished: %s (%s)', str(job.args[0]) if job.args else '(empty)', job.channel)
        self.release_login(job)
        if job in self.active:
            self.active.remove(job)
        if job in self.pending:
            self.pending.remove(job)
        QTimer.singleShot(0, self.drain)
        self.changed.emit()

    def acquire_login(self, job):
        alias = job.login_alias
        if alias in self.logins:
            self.login_waiters.setdefault(alias, []).append(job)
        else:
            self.logins[alias] = job
            QTimer.singleShot(0, job.start_login)

    def release_login(self, job):
        alias = job.login_alias
        waiters = self.login_waiters.get(alias, [])
        if job in waiters:
            waiters.remove(job)
        if self.logins.get(alias) is job:
            self.logins.pop(alias)
            next_job = next((candidate for candidate in waiters if not candidate.done and not candidate.cancelled), None)
            if next_job:
                waiters.remove(next_job)
                self.logins[alias] = next_job
                QTimer.singleShot(0, next_job.start_login)

    def cancel_all(self):
        for job in list(self.pending) + list(self.active):
            job.cancel()

    def shutdown(self):
        self.cancel_all()
        for job in list(self.active):
            if not job.process.waitForFinished(3500 if job.running_sso_login else 1000):
                job.process.kill()
                job.process.waitForFinished(1000)
