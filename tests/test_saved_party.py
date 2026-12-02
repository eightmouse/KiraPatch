from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))

from extract_gen3_party_from_save import (
    DATA_SIZE, LAYOUTS, SECTOR_SIZE, SIGNATURE,
    build_report, extract_saved_party, sector_checksum,
)
from extract_gen3_party_from_state import STARTER_SPECIES_IDS, decrypt_gen3_box_data


def make_mon(pid=0x12345678, otid=0xAABBCCDD, species=7):
    # Build synthetic data independently of the extractor's block permutation table.
    orders = ('GAEM', 'GAME', 'GEAM', 'GEMA', 'GMAE', 'GMEA',
              'AGEM', 'AGME', 'AEGM', 'AEMG', 'AMGE', 'AMEG',
              'EGAM', 'EGMA', 'EAGM', 'EAMG', 'EMGA', 'EMAG',
              'MGAE', 'MGEA', 'MAGE', 'MAEG', 'MEGA', 'MEAG')
    blocks = {key: bytearray(12) for key in 'GAEM'}
    struct.pack_into('<HI', blocks['G'], 0, species, 0)
    struct.pack_into('<I', blocks['G'], 4, 125)
    blocks['G'][9] = 70
    struct.pack_into('<H', blocks['A'], 0, 33)
    blocks['E'][0] = 17
    blocks['M'][0] = 23
    mon = bytearray(100)
    struct.pack_into('<II', mon, 0, pid, otid)
    mon[8:18] = bytes([0xBB, 0xFF]) + bytes(8)
    mon[84] = 5
    plain = b''.join(blocks[key] for key in orders[pid % 24])
    struct.pack_into('<H', mon, 28, sum(word[0] for word in struct.iter_unpack('<H', plain)) & 0xFFFF)
    for offset in range(0, 48, 4):
        struct.pack_into('<I', mon, 32 + offset, struct.unpack_from('<I', plain, offset)[0] ^ pid ^ otid)
    return bytes(mon)


def write_slot(data, game, slot, counter, mons=(), rotation=0, count=None, trainer_id=0xAABBCCDD):
    small, tail, count_offset, party_offset = LAYOUTS[game]
    sizes = [small] + [DATA_SIZE] * 3 + [tail] + [DATA_SIZE] * 8 + [0x7D0]
    for sector_id in range(14):
        physical = (sector_id + rotation) % 14
        offset = (slot * 14 + physical) * SECTOR_SIZE
        sector = bytearray(SECTOR_SIZE)
        sector[sizes[sector_id] - 1] = 0xA5
        if sector_id == 0:
            struct.pack_into('<I', sector, 10, trainer_id)
        if sector_id == 1:
            sector[count_offset] = len(mons) if count is None else count
            for index, mon in enumerate(mons):
                sector[party_offset + index * 100:party_offset + (index + 1) * 100] = mon
        struct.pack_into('<HHII', sector, 0xFF4, sector_id, sector_checksum(sector[:sizes[sector_id]]), SIGNATURE, counter)
        data[offset:offset + SECTOR_SIZE] = sector


def make_save(game='firered', mons=(), counter=1):
    data = bytearray(b'\xFF' * 0x20000)
    write_slot(data, game, 0, counter, mons)
    return data


class SavedPartyTests(unittest.TestCase):
    def test_all_games_and_rotated_sectors(self):
        for game in LAYOUTS:
            with self.subTest(game=game):
                data = make_save(game)
                mon = make_mon()
                write_slot(data, game, 1, 2, [mon], rotation=9)
                report, party = build_report(bytes(data), game)
                self.assertEqual(party.mons, [mon])
                self.assertEqual(party.slot, 1)
                self.assertEqual(report['party'][0]['species'], 7)

    def test_all_pokemon_block_orders(self):
        for pid in range(24):
            with self.subTest(pid=pid):
                report, _ = build_report(bytes(make_save(mons=[make_mon(pid)])), 'firered')
                self.assertTrue(report['party'][0]['structure_valid'])
                self.assertEqual(report['party'][0]['species'], 7)
                plain = decrypt_gen3_box_data(make_mon(pid))
                self.assertEqual(int.from_bytes(plain[12:14], 'little'), 33)
                self.assertEqual(plain[24], 17)
                self.assertEqual(plain[36], 23)

    def test_zero_ids_are_not_a_corruption_signal(self):
        report, _ = build_report(bytes(make_save(mons=[make_mon(0, 0)])), 'firered')
        self.assertEqual(report['status'], 'extracted')

    def test_hoenn_starters_use_internal_species_ids(self):
        for name, species in (('TREECKO', 277), ('TORCHIC', 280), ('MUDKIP', 283)):
            with self.subTest(name=name):
                report, _ = build_report(bytes(make_save('sapphire', mons=[make_mon(species=species)])), 'sapphire')
                self.assertEqual(report['party'][0]['species'], STARTER_SPECIES_IDS[name])

    def test_decoy_outside_party_cannot_pass_comparison(self):
        mon, decoy = make_mon(), make_mon(1234)
        data = make_save(mons=[mon])
        data[0x1F000:0x1F064] = decoy
        report, _ = build_report(bytes(data), 'firered', candidate=decoy)
        self.assertEqual(report['candidate_comparison']['box_data_party_slots'], [])

    def test_bad_pokemon_is_preserved_as_a_failed_result(self):
        damaged = bytearray(make_mon())
        damaged[40] ^= 1
        report, party = build_report(bytes(make_save(mons=[bytes(damaged)])), 'firered')
        self.assertEqual(party.mons, [bytes(damaged)])
        self.assertEqual(report['status'], 'invalid_party')
        self.assertFalse(report['signoff_eligible'])

    def test_reject_bad_sector_checksum(self):
        data = make_save(mons=[make_mon()])
        data[0x1000 + 0x38] ^= 1
        with self.assertRaisesRegex(ValueError, 'checksum mismatch'):
            extract_saved_party(bytes(data), 'firered')

    def test_incomplete_new_save_uses_backup_without_inventing_delivery(self):
        data = make_save(counter=1)
        mon = make_mon()
        write_slot(data, 'firered', 1, 2, [mon])
        data[14 * SECTOR_SIZE + 10] ^= 1
        report, party = build_report(bytes(data), 'firered', candidate=mon)
        self.assertEqual(party.slot, 0)
        self.assertEqual(report['party_count'], 0)
        self.assertEqual(report['candidate_comparison']['exact_party_slots'], [])
        self.assertFalse(report['save_slots'][1]['valid'])

    def test_counter_wrap_and_max_counter(self):
        for first, second, selected in ((0xFFFFFFFF, 0, 1), (0, 0xFFFFFFFF, 0), (3, 0xFFFFFFFF, 1)):
            with self.subTest(first=first, second=second):
                data = make_save(counter=first)
                write_slot(data, 'firered', 1, second)
                self.assertEqual(extract_saved_party(bytes(data), 'firered').slot, selected)

    def test_equal_counter_with_different_contents_is_ambiguous(self):
        data = make_save()
        write_slot(data, 'firered', 1, 1, [make_mon()])
        with self.assertRaisesRegex(ValueError, 'Ambiguous'):
            extract_saved_party(bytes(data), 'firered')

    def test_duplicate_sector_id_rejected(self):
        data = make_save()
        struct.pack_into('<H', data, 0x2FF4, 1)
        with self.assertRaisesRegex(ValueError, 'Duplicate sector'):
            extract_saved_party(bytes(data), 'firered')

    def test_mixed_counters_rejected(self):
        data = make_save()
        struct.pack_into('<I', data, 0x2FFC, 9)
        with self.assertRaisesRegex(ValueError, 'inconsistent write counters'):
            extract_saved_party(bytes(data), 'firered')

    def test_party_count_out_of_range(self):
        data = make_save()
        write_slot(data, 'firered', 0, 1, count=7)
        with self.assertRaisesRegex(ValueError, 'exceeds six'):
            extract_saved_party(bytes(data), 'firered')

    def test_rtc_trailer_and_half_size_save(self):
        for size in (0x10000, 0x20000):
            data = bytes(make_save(mons=[make_mon()])[:size]) + bytes(16)
            report, _ = build_report(data, 'firered')
            self.assertEqual(report['party_count'], 1)
            self.assertEqual(report['rtc_trailer_bytes'], 16)

    def test_empty_to_saved_starter_requires_new_counter(self):
        before = bytes(make_save(counter=7))
        after = bytes(make_save(mons=[make_mon()], counter=8))
        report, _ = build_report(after, 'firered', baseline=before, candidate=make_mon())
        self.assertTrue(report['starter_delivery_observed'])
        self.assertEqual(report['candidate_comparison']['exact_party_slots'], [1])
        self.assertEqual(report['legality_status'], 'not_checked')
        self.assertFalse(report['signoff_eligible'])
        report, _ = build_report(after, 'firered', baseline=after)
        self.assertFalse(report['starter_delivery_observed'])

    def test_party_stats_changes_are_distinct_from_box_data_changes(self):
        original = make_mon()
        changed = bytearray(original)
        changed[86] = 10
        report, _ = build_report(bytes(make_save(mons=[bytes(changed)])), 'firered', candidate=original)
        self.assertEqual(report['candidate_comparison']['exact_party_slots'], [])
        self.assertEqual(report['candidate_comparison']['box_data_party_slots'], [1])

    def test_different_trainers_cannot_establish_delivery(self):
        before = bytes(make_save(counter=7))
        after = make_save(counter=8)
        write_slot(after, 'firered', 0, 8, [make_mon(otid=42)], trainer_id=42)
        report, _ = build_report(bytes(after), 'firered', baseline=before)
        self.assertFalse(report['starter_delivery_observed'])
        self.assertFalse(report['baseline']['same_trainer'])

    def test_other_trainers_pokemon_is_not_a_starter_delivery(self):
        before = bytes(make_save(counter=7))
        after = bytes(make_save(counter=8, mons=[make_mon(otid=42)]))
        report, _ = build_report(after, 'firered', baseline=before)
        self.assertFalse(report['starter_delivery_observed'])
        self.assertFalse(report['party'][0]['trainer_matches_save'])

    def test_unsupported_game_and_truncated_save_rejected(self):
        with self.assertRaises(ValueError):
            extract_saved_party(bytes(make_save()), 'unsupported')
        with self.assertRaises(ValueError):
            extract_saved_party(bytes(4000), 'firered')

    def test_cli_preserves_failed_method1_specimen_and_returns_failure(self):
        workspace = Path(__file__).resolve().parents[1]
        temp_root = workspace / '.test-tmp'
        temp_root.mkdir(exist_ok=True)
        self.assertEqual(temp_root.resolve().parent, workspace)
        with tempfile.TemporaryDirectory(dir=temp_root) as directory:
            self.assertEqual(Path(directory).resolve().parent, temp_root.resolve())
            root = Path(directory)
            source = root / 'after.sav'
            source.write_bytes(make_save(mons=[make_mon()]))
            output = root / 'evidence'
            checker = Path(__file__).resolve().parents[1] / 'tools' / 'extract_gen3_party_from_save.py'
            result = subprocess.run([sys.executable, str(checker), 'firered', str(source), '--require-method1', '--output-dir', str(output)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn('FAILED:', result.stdout)
            self.assertEqual((output / 'party_01.pk3').read_bytes(), make_mon())
            self.assertTrue((output / 'evidence.json').is_file())


if __name__ == '__main__':
    unittest.main()
