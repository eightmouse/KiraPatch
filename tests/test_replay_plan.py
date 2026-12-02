import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import prepare_replay as replay
from tooling_assets import pin_emulator
from test_saved_starter_validation import correlated_mon


def plan():
    return {'schema_version': 1, 'game': 'sapphire', 'revision': 2, 'rom_sha256': 'a' * 64,
            'checkpoint_sha256': 'b' * 64, 'checkpoint_origin_rom_sha256': 'c' * 64,
            'capture_frame': 300, 'repetitions': 2, 'before_count': 0, 'after_count': 1,
            'expected_ime': 1, 'inputs': [{'frame': 0, 'button': 'A', 'hold': 30}]}


class ReplayPlanTests(unittest.TestCase):
    def test_bounded_plan_is_accepted(self):
        self.assertEqual(replay.validate_plan(plan())['repetitions'], 2)

    def test_unbounded_wrong_type_unknown_game_and_missing_hash_rejected(self):
        for key, value in (('repetitions', 100), ('capture_frame', 100000), ('capture_frame', True),
                           ('game', 'unknown'), ('rom_sha256', ''), ('expected_ime', 2)):
            data = plan()
            data[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                replay.validate_plan(data)

    def test_overlapping_inputs_and_buttons_rejected(self):
        for inputs in ([{'frame': 0, 'button': 'BACK', 'hold': 3}],
                       [{'frame': 0, 'button': 'A', 'hold': 30}, {'frame': 10, 'button': 'START', 'hold': 2}],
                       [{'frame': 290, 'button': 'A', 'hold': 20}], [None]):
            data = plan()
            data['inputs'] = inputs
            with self.assertRaises(ValueError):
                replay.validate_plan(data)

    def test_lua_encoding_quotes_paths_and_rejects_control_characters(self):
        self.assertEqual(replay.lua('a"b\\c'), '"a\\"b\\\\c"')
        with self.assertRaises(ValueError):
            replay.lua('bad\npath')

    def test_prepare_cannot_bypass_readiness(self):
        with mock.patch.object(replay, 'require_ready', side_effect=ValueError('not ready')) as ready:
            with self.assertRaises(ValueError):
                replay.prepare(Path('missing'), Path('missing'), Path('missing'), Path('out'), Path('ready'), Path('runtime'))
        ready.assert_called_once()


class ReplayInspectionTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[1] / '.test-tmp'
        root.mkdir(exist_ok=True)
        self.directory = tempfile.TemporaryDirectory(dir=root)
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        executable = self.root / 'emulator.exe'
        executable.write_bytes(b'test-executable')
        identity = pin_emulator(executable, self.root / 'emulator.json')
        self.manifest = {'schema_version': 1, 'plan': plan(), 'rom_crc32': '0x12345678', 'files': {}, 'emulator': identity}
        for name in ('test.gba', 'checkpoint.ss0', 'controller.lua', 'run.lua'):
            raw = replay.CONTROLLER.read_bytes() if name == 'controller.lua' else name.encode()
            (self.root / name).write_bytes(raw)
            self.manifest['files'][name] = hashlib.sha256(raw).hexdigest()
        (self.root / 'session.json').write_text(json.dumps(self.manifest), encoding='utf-8')
        self.capture = {'schema_version': 1, 'status': 'captured', 'rom_crc32': '0x12345678',
                        'repetitions': 2, 'party_count': 1, 'capture_frame': 300, 'ime_after': 1}
        self.write_capture()
        for index in (1, 2):
            (self.root / f'replay_{index:02d}_party_01.pk3').write_bytes(correlated_mon())

    def write_capture(self):
        (self.root / 'capture.json').write_text(json.dumps(self.capture), encoding='utf-8')

    def inspect(self, expectations=None):
        with mock.patch.object(replay, 'check_bytes', return_value={'status': 'legal'}):
            return replay.inspect(self.root, self.root / 'runtime', expectations)

    def golden(self, **changes):
        data = {key: self.manifest['plan'][key] for key in ('rom_sha256', 'checkpoint_sha256', 'capture_frame')}
        data.update(schema_version=1, party=[{'slot': 1, 'species': 7, 'sha256': hashlib.sha256(correlated_mon()).hexdigest()}])
        data.update(changes)
        path = self.root / 'golden.json'
        path.write_text(json.dumps(data), encoding='utf-8')
        return path

    def test_identical_legal_correlated_replays_remain_non_signoff(self):
        report = self.inspect()
        self.assertTrue(report['byte_identical'])
        self.assertTrue(report['all_legal'])
        self.assertTrue(report['all_method1'])
        self.assertFalse(report['signoff_eligible'])
        self.assertFalse(report['golden_match'])

    def test_exact_known_answer_passes(self):
        self.assertTrue(self.inspect(self.golden())['golden_match'])

    def test_two_identical_legal_but_wrong_captures_cannot_pass_golden(self):
        mon = bytearray(correlated_mon())
        mon[90] ^= 1
        for index in (1, 2):
            (self.root / f'replay_{index:02d}_party_01.pk3').write_bytes(mon)
        report = self.inspect(self.golden())
        self.assertTrue(report['byte_identical'])
        self.assertTrue(report['all_legal'])
        self.assertFalse(report['golden_match'])

    def test_known_answer_rejects_wrong_species_and_wrong_replay(self):
        path = self.golden(party=[{'slot': 1, 'species': 280, 'sha256': hashlib.sha256(correlated_mon()).hexdigest()}])
        self.assertFalse(self.inspect(path)['golden_match'])
        with self.assertRaises(ValueError):
            self.inspect(self.golden(rom_sha256='d' * 64))

    def test_changed_emulator_is_rejected(self):
        (self.root / 'emulator.exe').write_bytes(b'changed')
        with self.assertRaises(ValueError):
            self.inspect()

    def test_modified_inputs_are_rejected(self):
        (self.root / 'run.lua').write_text('changed')
        with self.assertRaises(ValueError):
            self.inspect()

    def test_wrong_rom_party_count_and_ime_are_rejected(self):
        for key, wrong in (('rom_crc32', 'wrong'), ('party_count', 2), ('ime_after', 0)):
            old = self.capture[key]
            self.capture[key] = wrong
            self.write_capture()
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.inspect()
            self.capture[key] = old

    def test_error_capture_cannot_pass(self):
        self.capture['status'] = 'error'
        self.write_capture()
        with self.assertRaises(ValueError):
            self.inspect()

    def test_different_replay_bytes_are_not_collapsed_or_ranked(self):
        mon = bytearray(correlated_mon())
        mon[90] ^= 1  # party stat change, no boxed checksum change
        (self.root / 'replay_02_party_01.pk3').write_bytes(mon)
        self.assertFalse(self.inspect()['byte_identical'])

    def test_truncated_capture_rejected(self):
        (self.root / 'replay_01_party_01.pk3').write_bytes(b'broken')
        with self.assertRaises(ValueError):
            self.inspect()
