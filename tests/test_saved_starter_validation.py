import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import validate_saved_starter as validator
from extract_gen3_party_from_state import decrypt_gen3_box_data
from test_saved_party import make_mon, make_save
from test_gen3_method1 import generate


def correlated_mon(species=7):
    pid, iv = generate(0x12345678)
    mon = bytearray(make_mon(pid=pid, species=species))
    # Replace IV bits in the fixture's encrypted physical miscellaneous block.
    orders = ('GAEM', 'GAME', 'GEAM', 'GEMA', 'GMAE', 'GMEA', 'AGEM', 'AGME',
              'AEGM', 'AEMG', 'AMGE', 'AMEG', 'EGAM', 'EGMA', 'EAGM', 'EAMG',
              'EMGA', 'EMAG', 'MGAE', 'MGEA', 'MAGE', 'MAEG', 'MEGA', 'MEAG')
    offset = 32 + orders[pid % 24].index('M') * 12 + 4
    struct.pack_into('<I', mon, offset, iv ^ pid ^ 0xAABBCCDD)
    plain = bytearray()
    for at in range(32, 80, 4):
        word = struct.unpack_from('<I', mon, at)[0] ^ pid ^ 0xAABBCCDD
        plain.extend(struct.pack('<I', word))
    struct.pack_into('<H', mon, 28, sum(v[0] for v in struct.iter_unpack('<H', plain)) & 65535)
    assert decrypt_gen3_box_data(bytes(mon)) is not None
    return bytes(mon)


class SavedStarterGateTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[1] / '.test-tmp'
        root.mkdir(exist_ok=True)
        self.directory = tempfile.TemporaryDirectory(dir=root)
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.before = bytes(make_save())
        self.mon = correlated_mon()
        self.after = bytes(make_save(mons=[self.mon], counter=2))

    def validate(self, **changes):
        args = dict(before=self.before, after=self.after, game='firered', starter='SQUIRTLE',
                    expect_shiny=False, runtime=self.root / 'runtime', output=self.root / 'out')
        args.update(changes)
        return validator.validate(**args)

    def test_passing_case_is_not_whole_release_signoff(self):
        with mock.patch.object(validator, 'check_bytes', return_value={'status': 'legal'}):
            report = self.validate()
        self.assertTrue(report['case_passed'])
        self.assertFalse(report['signoff_eligible'])
        self.assertEqual((self.root / 'out' / 'party_01.pk3').read_bytes(), self.mon)
        self.assertEqual((self.root / 'out' / 'after.sav').read_bytes(), self.after)

    def test_legal_engine_verdict_cannot_hide_method1_failure(self):
        after = bytes(make_save(mons=[make_mon()], counter=2))
        with mock.patch.object(validator, 'check_bytes', return_value={'status': 'legal'}):
            report = self.validate(after=after)
        self.assertFalse(report['case_passed'])
        self.assertFalse(report['gates']['method1'])

    def test_shiny_and_starter_expectations_are_mandatory_gates(self):
        for change, gate in (({'expect_shiny': True}, 'expected_shiny'), ({'starter': 'BULBASAUR'}, 'expected_starter')):
            with self.subTest(gate=gate), mock.patch.object(validator, 'check_bytes', return_value={'status': 'legal'}):
                report = self.validate(**change, output=self.root / gate)
            self.assertFalse(report['case_passed'])
            self.assertFalse(report['gates'][gate])

    def test_unchanged_save_cannot_prove_delivery(self):
        with mock.patch.object(validator, 'check_bytes', return_value={'status': 'legal'}):
            report = self.validate(before=self.after)
        self.assertFalse(report['case_passed'])
        self.assertFalse(report['gates']['saved_delivery'])

    def test_invalid_verdict_and_engine_error_remain_distinct(self):
        for status in ('invalid', 'error'):
            with mock.patch.object(validator, 'check_bytes', return_value={'status': status}):
                report = self.validate(output=self.root / status)
            self.assertEqual(report['status'], 'failed' if status == 'invalid' else 'error')
            self.assertFalse(report['case_passed'])

    def test_timeout_preserves_raw_evidence_and_fails(self):
        with mock.patch.object(validator, 'check_bytes', side_effect=subprocess.TimeoutExpired('host', 1)):
            report = self.validate()
        self.assertEqual(report['status'], 'error')
        self.assertEqual((self.root / 'out' / 'party_01.pk3').read_bytes(), self.mon)
        self.assertFalse(json.loads((self.root / 'out' / 'validation.json').read_text())['case_passed'])

    def test_corrupt_save_is_preserved_and_reported_as_error(self):
        report = self.validate(after=b'broken')
        self.assertEqual(report['status'], 'error')
        self.assertEqual((self.root / 'out' / 'after.sav').read_bytes(), b'broken')

    def test_wrong_game_starter_combination_rejected(self):
        with self.assertRaises(ValueError):
            self.validate(starter='TORCHIC')

    def test_evidence_directory_is_never_reused(self):
        (self.root / 'out').mkdir()
        with self.assertRaises(FileExistsError):
            self.validate()

    def test_empty_party_does_not_pass_by_vacuous_all(self):
        report = self.validate(after=bytes(make_save(counter=2)))
        self.assertFalse(report['case_passed'])
        self.assertFalse(report['gates']['full_legality'])
