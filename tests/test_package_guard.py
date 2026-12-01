"""Package reservations must exclude other processes and survive failed opens."""
import subprocess
import os
import sys
import tempfile
import unittest
from pathlib import Path

from atool_qt.package_guard import PackageGuard, session_package_folder, session_package_name


class PackageGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.invoice = self.directory / 'Invoice'
        self.other = self.directory / 'Other'
        self.invoice.mkdir()
        self.other.mkdir()
        self.first = PackageGuard(self.directory)
        self.second = PackageGuard(self.directory)
        self.addCleanup(self.first.release)
        self.addCleanup(self.second.release)

    def test_duplicate_folder_is_blocked_but_other_folders_and_own_refresh_are_allowed(self):
        with self.first.reserve(self.invoice) as commit:
            commit()
        with self.assertRaisesRegex(ValueError, 'already open'):
            with self.second.reserve(self.invoice / '..' / 'Invoice'):
                self.fail('Duplicate reservation succeeded')
        with self.first.reserve(self.invoice) as commit:
            commit()
        with self.second.reserve(self.other) as commit:
            commit()
        self.first.release()
        with self.second.reserve(self.invoice) as commit:
            commit()

    def test_cancelled_or_failed_replacement_keeps_previous_package_reserved(self):
        with self.first.reserve(self.invoice) as commit:
            commit()
        with self.first.reserve(self.other):
            pass  # Cancel before committing.
        with self.assertRaises(RuntimeError):
            with self.first.reserve(self.other):
                raise RuntimeError('Open failed')
        with self.assertRaises(ValueError):
            with self.second.reserve(self.invoice):
                pass
        with self.second.reserve(self.other) as commit:
            commit()

    def test_replacement_releases_previous_package(self):
        for folder in (self.invoice, self.other):
            with self.first.reserve(folder) as commit:
                commit()
        with self.second.reserve(self.invoice) as commit:
            commit()

    def test_live_reservations_do_not_expire_with_age(self):
        with self.first.reserve(self.invoice) as commit:
            commit()
        os.utime(self.first.lock.fileName(), (1, 1))
        with self.assertRaises(ValueError):
            with self.second.reserve(self.invoice):
                pass

    def test_symlink_to_same_folder_is_blocked(self):
        alias = self.directory / 'alias'
        alias.symlink_to(self.invoice, target_is_directory=True)
        with self.first.reserve(self.invoice) as commit:
            commit()
        with self.assertRaisesRegex(ValueError, 'already open'):
            with self.second.reserve(alias):
                self.fail('Folder alias bypassed reservation')

    def test_session_folder_uses_bundle_root_or_raw_template_parent(self):
        from atool_qt.session import PackageSession
        source = self.invoice / 'nested' / 'assembly-template.json'
        session = PackageSession.from_payload({'$$Id': 'Invoice', 'Documents': []}, source)
        session.bundle = {'root': self.invoice}
        self.assertEqual(session_package_folder(session), self.invoice.resolve())
        session.bundle = {}
        self.assertEqual(session_package_folder(session), source.parent.resolve())

    def test_package_identity_uses_manifest_name_across_copies_and_versions(self):
        from atool_qt.session import PackageSession
        for version in ('1', '2'):
            session = PackageSession.from_payload({'$$Id':'Template-' + version, 'Documents':[]})
            session.bundle = {'manifest': {'package': {'shortName':'Invoice'}, 'version': {'shortName':version}}}
            self.assertEqual(session_package_name(session), 'Invoice')
        session.bundle = {}
        self.assertEqual(session_package_name(session), 'Template-2')

    def test_other_process_blocks_open_and_crash_does_not_leave_package_locked(self):
        script = '''
import sys
from atool_qt.package_guard import PackageGuard
guard = PackageGuard(sys.argv[1])
with guard.reserve(sys.argv[2]) as commit:
    commit()
print('reserved', flush=True)
sys.stdin.read()
'''
        child = subprocess.Popen([sys.executable, '-c', script, str(self.directory), str(self.invoice)],
                                 cwd=Path(__file__).resolve().parents[1],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True)
        try:
            self.assertEqual(child.stdout.readline().strip(), 'reserved')
            with self.assertRaisesRegex(ValueError, 'already open'):
                with self.first.reserve(self.invoice):
                    pass
            child.kill()
            child.communicate(timeout=10)
            with self.first.reserve(self.invoice) as commit:
                commit()
        finally:
            if child.poll() is None:
                child.kill()
            child.communicate(timeout=10)
