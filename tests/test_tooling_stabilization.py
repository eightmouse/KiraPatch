import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from tooling_assets import pin_emulator, verify_emulator, verify_wheelhouse
from tooling_status import source_files, source_fingerprint
from reproduce_tooling import isolated_environment, copy_calibration


class StabilizationTests(unittest.TestCase):
    def setUp(self):
        base = Path(__file__).resolve().parents[1] / '.test-tmp'
        base.mkdir(exist_ok=True)
        self.directory = tempfile.TemporaryDirectory(dir=base)
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)

    def test_executable_pin_is_exact_and_never_overwritten(self):
        exe = self.root / 'emulator.exe'
        exe.write_bytes(b'original')
        path = self.root / 'emulator.json'
        pin = pin_emulator(exe, path)
        self.assertEqual(verify_emulator(pin), pin)
        with self.assertRaises(FileExistsError):
            pin_emulator(exe, path)
        exe.write_bytes(b'modified')
        with self.assertRaises(ValueError):
            verify_emulator(pin)

    def test_offline_wheel_hash_is_verified(self):
        wheel = self.root / 'package.whl'
        wheel.write_bytes(b'test wheel')
        lock = self.root / 'requirements.txt'
        lock.write_text('package==1 --hash=sha256:' + hashlib.sha256(wheel.read_bytes()).hexdigest())
        self.assertEqual(len(verify_wheelhouse(self.root, lock)['wheels']), 1)
        wheel.write_bytes(b'modified')
        with self.assertRaises(ValueError):
            verify_wheelhouse(self.root, lock)

    def test_empty_wheelhouse_and_unhashed_requirements_are_rejected(self):
        lock = self.root / 'requirements.txt'
        lock.write_text('package==1')
        with self.assertRaises(ValueError):
            verify_wheelhouse(self.root, lock)
        lock.write_text('--hash=sha256:' + '0' * 64)
        with self.assertRaises(ValueError):
            verify_wheelhouse(self.root, lock)

    def manifest(self, names):
        tools = self.root / 'tools'
        tools.mkdir(exist_ok=True)
        (tools / 'tooling_sources.json').write_text(json.dumps({'schema_version': 1, 'files': names}))

    def test_source_fingerprint_works_without_git_or_installed_packages(self):
        self.manifest(['tools/tooling_sources.json', 'source.py'])
        (self.root / 'source.py').write_text('original')
        first = source_fingerprint(self.root)
        self.assertEqual(len(source_files(self.root)), 2)
        (self.root / 'source.py').write_text('modified')
        self.assertNotEqual(source_fingerprint(self.root), first)

    def test_source_manifest_rejects_missing_files_duplicates_and_escape(self):
        for entries in (['tools/tooling_sources.json', 'missing.py'],
                        ['tools/tooling_sources.json'] * 2,
                        ['tools/tooling_sources.json', '../outside.py']):
            self.manifest(entries)
            with self.assertRaises(ValueError):
                source_files(self.root)

    def test_reconstruction_does_not_inherit_python_or_pip_environment(self):
        with mock.patch.dict(os.environ, PYTHONPATH='private-packages', PYTHONHOME='private-home',
                             VIRTUAL_ENV='old-env', PIP_INDEX_URL='https://invalid'):
            env = isolated_environment(self.root)
        self.assertNotIn('PYTHONPATH', env)
        self.assertNotIn('PYTHONHOME', env)
        self.assertNotIn('VIRTUAL_ENV', env)
        self.assertNotIn('PIP_INDEX_URL', env)
        self.assertEqual(env['PIP_NO_INDEX'], '1')

    def test_private_fixture_copy_requires_exact_hash(self):
        raw = self.root / 'input.pk3'
        raw.write_bytes(b'fixture')
        manifest = self.root / 'cases.json'
        manifest.write_text(json.dumps({'schema_version': 1, 'cases': [
            {'id': 'test', 'file': 'input.pk3', 'sha256': '0' * 64}]}))
        with self.assertRaises(ValueError):
            copy_calibration(manifest, self.root / 'copy')
