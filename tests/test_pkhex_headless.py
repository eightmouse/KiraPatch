import base64
import copy
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import pkhex_headless as headless
from test_saved_party import make_mon


class HeadlessContractTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[1] / '.test-tmp'
        root.mkdir(exist_ok=True)
        self.directory = tempfile.TemporaryDirectory(dir=root)
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.runtime = self.root / 'runtime'
        self.runtime.mkdir()
        self.sources = self.root / 'source'
        self.sources.mkdir()
        for path in (self.runtime / 'PKHeX.Core.dll', self.runtime / 'KiraLegality.dll',
                     self.sources / 'Runner.cs', self.sources / 'host.ps1'):
            path.write_bytes(path.name.encode('ascii'))
        self.pin = {'schema_version': 1, 'engine_version': 'test-engine', 'pwsh': 'test-host',
                    'source_bundle_sha256': 'f' * 64,
                    'runtime_files': {p.name: headless.digest(p.read_bytes()) for p in self.runtime.iterdir()},
                    'source_files': {p.name: headless.digest(p.read_bytes()) for p in self.sources.iterdir()}}
        (self.runtime / 'runtime.json').write_text(json.dumps(self.pin), encoding='utf-8')
        self.patch = mock.patch.object(headless, 'SOURCES', self.sources)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def response(self, command, timeout):
        request = json.loads(Path(command[-1]).read_text(encoding='utf-8'))
        return {'schema_version': 1, 'engine_version': self.pin['engine_version'],
                'engine_sha256': self.pin['runtime_files']['PKHeX.Core.dll'],
                'results': [dict(slot=r['slot'], source_sha256=r['source_sha256'],
                                 normalized_sha256=headless.digest(base64.b64decode(r['normalized_base64'])),
                                 status='legal', parsed=True, valid=True, context_matches=True, structure_valid=True,
                                 checks=[{'valid': True, 'code': 'test'}], report='Test report')
                            for r in request['specimens']]}

    def check(self, mutate=None, mons=None):
        def respond(command, timeout):
            result = self.response(command, timeout)
            if mutate:
                mutate(result)
            return result
        with mock.patch.object(headless, 'read_json_output', side_effect=respond):
            return headless.check_bytes(mons if mons is not None else [make_mon()], 'sapphire', self.runtime)

    def test_exact_byte_identity_and_specimen_scope(self):
        mon = make_mon()
        result = self.check(mons=[mon])
        self.assertEqual(result['status'], 'legal')
        self.assertEqual(result['results'][0]['source_sha256'], headless.digest(mon))
        self.assertFalse(result['signoff_eligible'])
        self.assertEqual(mon, make_mon())

    def test_corrupt_checksum_cannot_reach_engine_or_pass(self):
        mon = bytearray(make_mon())
        mon[35] ^= 1
        with mock.patch.object(headless, 'read_json_output') as host:
            result = headless.check_bytes([bytes(mon)], 'sapphire', self.runtime)
        host.assert_not_called()
        self.assertEqual(result['status'], 'invalid')
        self.assertFalse(result['results'][0]['engine_checked'])

    def test_empty_truncated_and_oversized_batches_rejected(self):
        for mons in ([], [bytes(80)], [make_mon()] * 7):
            with self.subTest(length=len(mons)), self.assertRaises(ValueError):
                self.check(mons=mons)

    def test_runtime_tampering_rejected_before_host(self):
        (self.runtime / 'PKHeX.Core.dll').write_bytes(b'changed')
        with mock.patch.object(headless, 'read_json_output') as host, self.assertRaises(ValueError):
            headless.check_bytes([make_mon()], 'sapphire', self.runtime)
        host.assert_not_called()

    def test_source_change_requires_explicit_reprepare(self):
        (self.sources / 'Runner.cs').write_bytes(b'changed')
        with self.assertRaises(ValueError):
            self.check()

    def test_engine_version_or_hash_mismatch_rejected(self):
        for key in ('engine_version', 'engine_sha256'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.check(lambda r: r.update({key: 'different'}))

    def test_incomplete_duplicate_or_wrong_slot_batch_rejected(self):
        changes = (lambda r: r['results'].clear(),
                   lambda r: r['results'].append(copy.deepcopy(r['results'][0])),
                   lambda r: r['results'][0].update(slot=9))
        for change in changes:
            with self.assertRaises(ValueError):
                self.check(change)

    def test_wrong_input_or_normalized_hash_rejected(self):
        for key in ('source_sha256', 'normalized_sha256'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.check(lambda r: r['results'][0].update({key: 'wrong'}))

    def test_inconsistent_legal_flags_rejected(self):
        for key in ('parsed', 'valid', 'context_matches', 'structure_valid'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.check(lambda r: r['results'][0].update({key: False}))

    def test_missing_report_checks_and_unknown_status_rejected(self):
        changes = (lambda r: r['results'][0].update(report=''),
                   lambda r: r['results'][0].update(checks=[]),
                   lambda r: r['results'][0].update(checks=[{'valid': False}]),
                   lambda r: r['results'][0].update(status='unknown'))
        for change in changes:
            with self.assertRaises(ValueError):
                self.check(change)

    def test_parse_error_is_not_invalid_or_legal(self):
        result = self.check(lambda r: r['results'][0].update(status='error', parsed=False, valid=False))
        self.assertEqual(result['status'], 'error')

    def test_mixed_batch_preserves_failed_specimens(self):
        bad = bytearray(make_mon())
        bad[35] ^= 1
        result = self.check(mons=[make_mon(), bytes(bad)])
        self.assertEqual(result['status'], 'invalid')
        self.assertEqual([r['status'] for r in result['results']], ['legal', 'invalid'])

    def test_timeout_propagates_without_fallback(self):
        with mock.patch.object(headless, 'read_json_output', side_effect=subprocess.TimeoutExpired('test', 1)) as host:
            with self.assertRaises(subprocess.TimeoutExpired):
                headless.check_bytes([make_mon()], 'sapphire', self.runtime)
        self.assertEqual(host.call_count, 1)

    def test_host_bad_json_and_nonzero_exit_are_errors(self):
        for result in (subprocess.CompletedProcess([], 0, 'not json', ''),
                       subprocess.CompletedProcess([], 2, '{}', 'failure')):
            with mock.patch.object(headless.subprocess, 'run', return_value=result):
                with self.assertRaises((ValueError, RuntimeError)):
                    headless.read_json_output(['host'], 1)

    def test_invalid_timeout_rejected_before_launch(self):
        for value in (0, -1, float('inf'), float('nan')):
            with mock.patch.object(headless.subprocess, 'run') as host, self.assertRaises(ValueError):
                headless.read_json_output(['host'], value)
            host.assert_not_called()

    def test_cli_persists_tool_error_and_returns_two(self):
        mon = self.root / 'input.pk3'
        mon.write_bytes(make_mon())
        output = self.root / 'error.json'
        argv = ['headless', 'check', '--runtime', str(self.runtime), '--game', 'sapphire',
                '--file', str(mon), '--output', str(output)]
        with mock.patch.object(sys, 'argv', argv), \
             mock.patch.object(headless, 'check_bytes', side_effect=RuntimeError('calibration failure')), \
             redirect_stdout(io.StringIO()):
            self.assertEqual(headless.main(), 2)
        self.assertEqual(json.loads(output.read_text())['status'], 'error')
        self.assertEqual(mon.read_bytes(), make_mon())

    def test_cli_does_not_overwrite_existing_evidence(self):
        output = self.root / 'existing.json'
        output.write_text('original')
        argv = ['headless', 'check', '--runtime', str(self.runtime), '--game', 'sapphire',
                '--file', 'unused', '--output', str(output)]
        with mock.patch.object(sys, 'argv', argv), mock.patch.object(headless, 'check_bytes') as check, redirect_stdout(io.StringIO()):
            self.assertEqual(headless.main(), 2)
        check.assert_not_called()
        self.assertEqual(output.read_text(), 'original')
