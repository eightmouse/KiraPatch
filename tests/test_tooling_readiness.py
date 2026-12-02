import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import tooling_doctor as doctor
import tooling_status as status


class ToolingReadinessTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[1] / '.test-tmp'
        root.mkdir(exist_ok=True)
        self.directory = tempfile.TemporaryDirectory(dir=root)
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.certificate = self.root / 'ready.json'
        self.report = {'schema_version': 1, 'tooling_ready': True, 'source_fingerprint': 'sources',
                       'engine_sha256': 'engine', 'regressions': {'passed': True, 'tests_run': 10, 'skipped': 0},
                       'calibrations': [{'passed': True}], 'dependencies': {'test': True},
                       'replay_calibration': {'passed': True, 'result': {'golden_match': True}},
                       'emulator': {'test': True}}
        self.pin = {'runtime_files': {'PKHeX.Core.dll': 'engine'}, 'engine_version': 'test'}

    def require(self):
        self.certificate.write_text(json.dumps(self.report), encoding='utf-8')
        with mock.patch.object(status, 'source_fingerprint', return_value='sources'), \
             mock.patch.object(status, 'verify_emulator', return_value={'test': True}), \
             mock.patch.object(status, 'dependencies', return_value={'test': True}), \
             mock.patch.object(status, 'verify_runtime', return_value=self.pin):
            return status.require_ready(self.certificate, self.root)

    def test_passing_certificate_is_accepted(self):
        self.assertTrue(self.require()['tooling_ready'])

    def test_failed_empty_or_skipped_tests_cannot_pass(self):
        for change in ({'passed': False}, {'tests_run': 0}, {'skipped': 1}):
            with self.subTest(change=change):
                self.report['regressions'] = dict(passed=True, tests_run=10, skipped=0, **{})
                self.report['regressions'].update(change)
                with self.assertRaises(ValueError):
                    self.require()

    def test_source_or_engine_changes_invalidate_certificate(self):
        for key in ('source_fingerprint', 'engine_sha256'):
            with self.subTest(key=key):
                old = self.report[key]
                self.report[key] = 'changed'
                with self.assertRaises(ValueError):
                    self.require()
                self.report[key] = old

    def test_failed_or_missing_calibration_cannot_pass(self):
        for rows in ([], [{'passed': False}]):
            self.report['calibrations'] = rows
            with self.assertRaises(ValueError):
                self.require()

    def test_doctor_stops_before_calibration_when_tests_fail(self):
        with mock.patch.object(doctor, 'source_fingerprint', return_value='sources'), \
             mock.patch.object(doctor, 'verify_emulator', return_value={'test': True}), \
             mock.patch.object(doctor, 'dependencies', return_value={'test': True}), \
             mock.patch.object(doctor, 'verify_runtime', return_value=self.pin), \
             mock.patch.object(doctor, 'run_regressions', return_value={'passed': False}), \
             mock.patch.object(doctor, 'calibrate') as calibrate:
            pinfile = self.root / 'emulator.json'
            pinfile.write_text('{}')
            report = doctor.diagnose(self.root, self.root / 'fixtures.json', emulator_pin=pinfile)
        self.assertFalse(report['tooling_ready'])
        calibrate.assert_not_called()

    def test_missing_hardware_calibration_blocks_normal_runs(self):
        self.report['replay_calibration'] = {'passed': False}
        with self.assertRaises(ValueError):
            self.require()

    def test_changed_test_dependency_invalidates_readiness(self):
        self.report['dependencies'] = {'changed': True}
        with self.assertRaises(ValueError):
            self.require()

    def test_repeatable_legal_replay_without_known_answer_is_not_ready(self):
        self.report['replay_calibration']['result']['golden_match'] = False
        with self.assertRaises(ValueError):
            self.require()

    def test_expected_failures_do_not_hide_broken_calibration(self):
        fixture = self.root / 'cases.json'
        raw = b'input'
        (self.root / 'input.pk3').write_bytes(raw)
        import hashlib
        sha = hashlib.sha256(raw).hexdigest()
        cases = [{'id': str(i), 'game': 'sapphire', 'file': 'input.pk3', 'sha256': sha,
                  'expected_status': expected} for i, expected in enumerate(('legal', 'invalid'))]
        fixture.write_text(json.dumps({'schema_version': 1, 'cases': cases}), encoding='utf-8')
        with mock.patch.object(doctor, 'check_bytes', return_value={'status': 'error', 'results': [{}]}):
            rows = doctor.calibrate(fixture, self.root)
        self.assertFalse(any(row['passed'] for row in rows))

    def test_calibration_requires_hashes_both_polarities_and_unique_ids(self):
        fixture = self.root / 'cases.json'
        for cases in ([], [{'id': 'a', 'expected_status': 'legal'}],
                      [{'id': 'a', 'expected_status': 'legal'}, {'id': 'a', 'expected_status': 'invalid'}]):
            fixture.write_text(json.dumps({'schema_version': 1, 'cases': cases}), encoding='utf-8')
            with self.assertRaises(ValueError):
                doctor.calibrate(fixture, self.root)
