#!/usr/bin/env python3
"""Read the persisted party, never a searched or legality-ranked memory copy.

Format references: pret/{pokeruby,pokeemerald,pokefirered}/include/global.h,
pret/pokefirered/src/save.c, and PKHeX.Core/Saves/SAV3.cs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from dataclasses import dataclass
from pathlib import Path

from extract_gen3_party_from_state import decrypt_gen3_box_data
from inspect_gen3_pk3 import decode_string
from gen3_method1 import recover_method1_seeds

SECTOR_SIZE = 0x1000
DATA_SIZE = 0xF80
SECTORS_PER_SLOT = 14
SIGNATURE = 0x08012025
# Small block size, final large-block sector size, party count and party offsets.
LAYOUTS = {
    'ruby': (0x890, 0xC40, 0x234, 0x238),
    'sapphire': (0x890, 0xC40, 0x234, 0x238),
    'emerald': (0xF2C, 0xF08, 0x234, 0x238),
    'firered': (0xF24, 0xEE8, 0x34, 0x38),
    'leafgreen': (0xF24, 0xEE8, 0x34, 0x38),
}


@dataclass
class SavedParty:
    slot: int
    counter: int
    party_offset: int
    mons: list[bytes]
    slot_reports: list[dict]
    trainer_identity: bytes
    trainer_id: bytes


def sector_checksum(data: bytes) -> int:
    if len(data) % 4:
        raise ValueError('Sector checksum input must contain whole 32-bit words.')
    total = sum(word[0] for word in struct.iter_unpack('<I', data)) & 0xFFFFFFFF
    return ((total >> 16) + total) & 0xFFFF


def read_slot(data: bytes, game: str, slot: int) -> tuple[dict, dict[int, int]]:
    small_size, tail_size, _, _ = LAYOUTS[game]
    sizes = [small_size] + [DATA_SIZE] * 3 + [tail_size] + [DATA_SIZE] * 8 + [0x7D0]
    errors = []
    sectors: dict[int, int] = {}
    counters = set()
    start = slot * SECTORS_PER_SLOT * SECTOR_SIZE
    for index in range(SECTORS_PER_SLOT):
        offset = start + index * SECTOR_SIZE
        sector = data[offset:offset + SECTOR_SIZE]
        sector_id, checksum, signature, counter = struct.unpack_from('<HHII', sector, 0xFF4)
        if signature != SIGNATURE or sector_id >= SECTORS_PER_SLOT:
            errors.append(f'Physical sector {index}: invalid signature or ID.')
            continue
        counters.add(counter)
        if sector_id in sectors:
            errors.append(f'Duplicate sector ID {sector_id}.')
        sectors[sector_id] = offset
        if sector_checksum(sector[:sizes[sector_id]]) != checksum:
            errors.append(f'Sector ID {sector_id}: checksum mismatch.')
    if set(sectors) != set(range(SECTORS_PER_SLOT)):
        errors.append('Save slot does not contain all 14 sector IDs.')
    if len(counters) != 1:
        errors.append('Save slot has inconsistent write counters.')
    return {
        'slot': slot,
        'counter': next(iter(counters)) if len(counters) == 1 else None,
        'valid': not errors,
        'errors': errors,
    }, sectors


def extract_saved_party(data: bytes, game: str) -> SavedParty:
    if game not in LAYOUTS:
        raise ValueError(f'Unsupported game: {game}')
    if len(data) not in (0x10000, 0x20000, 0x10010, 0x20010):
        raise ValueError('Expected a 64 KiB or 128 KiB Gen 3 flash save, optionally with a 16-byte mGBA RTC trailer.')
    slot_count = 1 if len(data) in (0x10000, 0x10010) else 2
    slots = [read_slot(data, game, slot) for slot in range(slot_count)]
    valid = [(report, sectors) for report, sectors in slots if report['valid']]
    if not valid:
        details = '; '.join(f"slot {report['slot']}: {', '.join(report['errors'])}" for report, _ in slots)
        raise ValueError(f'No intact save slot for {game}: {details}')
    selected, sectors = valid[0]
    if len(valid) == 2:
        other, other_sectors = valid[1]
        first_counter, second_counter = selected['counter'], other['counter']
        if first_counter == second_counter:
            first = b''.join(data[sectors[i]:sectors[i] + DATA_SIZE] for i in range(14))
            second = b''.join(data[other_sectors[i]:other_sectors[i] + DATA_SIZE] for i in range(14))
            if first != second:
                raise ValueError('Ambiguous save: equal counters with different contents.')
        # Retail games special-case UINT32_MAX -> 0 when choosing a save slot.
        elif (first_counter == 0xFFFFFFFF and second_counter == 0) or (
            not (first_counter == 0 and second_counter == 0xFFFFFFFF) and second_counter > first_counter
        ):
            selected, sectors = other, other_sectors
    _, _, count_offset, party_offset = LAYOUTS[game]
    block_start = sectors[1]
    count = data[block_start + count_offset]
    if count > 6:
        raise ValueError(f'Saved party count {count} exceeds six.')
    start = block_start + party_offset
    # Keep occupied entries even when their Pokemon checksum is invalid.
    mons = [data[start + i * 100:start + (i + 1) * 100] for i in range(count)]
    small = sectors[0]
    # Name, gender and trainer ID are identity; byte 9 is a mutable warp flag.
    identity = data[small:small + 9] + data[small + 10:small + 14]
    return SavedParty(selected['slot'], selected['counter'], start, mons, [s[0] for s in slots], identity, data[small + 10:small + 14])


def describe_mon(mon: bytes, slot: int, offset: int) -> dict:
    pid, otid = struct.unpack_from('<II', mon)
    decrypted = decrypt_gen3_box_data(mon)
    shiny_xor = (pid >> 16) ^ (pid & 0xFFFF) ^ (otid >> 16) ^ (otid & 0xFFFF)
    species = int.from_bytes(decrypted[:2], 'little') if decrypted is not None else None
    seeds = recover_method1_seeds(pid, int.from_bytes(decrypted[40:44], 'little')) if decrypted is not None else []
    return {
        'slot': slot, 'save_offset': offset, 'sha256': hashlib.sha256(mon).hexdigest(),
        'pid': f'0x{pid:08X}', 'nickname': decode_string(mon[8:18]),
        'species': species, 'level': mon[84], 'shiny_xor': shiny_xor,
        'is_shiny': shiny_xor < 8, 'pokemon_checksum_valid': decrypted is not None,
        'structure_valid': decrypted is not None and species is not None and 1 <= species <= 411 and 1 <= mon[84] <= 100,
        'method1_status': 'matched' if seeds else 'mismatch' if decrypted is not None else 'not_checked',
        'method1_seeds': [f'0x{seed:08X}' for seed in seeds],
    }


def build_report(data: bytes, game: str, *, candidate: bytes | None = None, baseline: bytes | None = None) -> tuple[dict, SavedParty]:
    party = extract_saved_party(data, game)
    mons = [describe_mon(mon, i + 1, party.party_offset + i * 100) for i, mon in enumerate(party.mons)]
    for description, mon in zip(mons, party.mons):
        description['trainer_matches_save'] = mon[4:8] == party.trainer_id
    report = {
        'schema_version': 1, 'game': game, 'source': 'in_game_flash_save',
        'source_sha256': hashlib.sha256(data).hexdigest(),
        'source_bytes': len(data), 'rtc_trailer_bytes': len(data) % SECTOR_SIZE,
        'save_slot': party.slot, 'save_counter': party.counter,
        'save_slots': party.slot_reports, 'party_count': len(mons), 'party': mons,
        'status': 'extracted' if mons and all(m['structure_valid'] for m in mons) else 'empty_party' if not mons else 'invalid_party',
        'legality_status': 'not_checked', 'signoff_eligible': False,
        'starter_delivery_observed': False,
    }
    if candidate is not None:
        if len(candidate) != 100:
            raise ValueError('Comparison requires a 100-byte party PK3.')
        report['candidate_comparison'] = {
            'sha256': hashlib.sha256(candidate).hexdigest(),
            'exact_party_slots': [i + 1 for i, mon in enumerate(party.mons) if mon == candidate],
            'box_data_party_slots': [i + 1 for i, mon in enumerate(party.mons) if mon[:80] == candidate[:80]],
        }
    if baseline is not None:
        before = extract_saved_party(baseline, game)
        newer = (party.counter == 0 and before.counter == 0xFFFFFFFF) or (
            party.counter > before.counter and not (party.counter == 0xFFFFFFFF and before.counter == 0)
        )
        # A first-starter proof requires an empty baseline and exactly one saved recipient.
        report['baseline'] = {'sha256': hashlib.sha256(baseline).hexdigest(), 'save_counter': before.counter, 'party_count': len(before.mons)}
        same_trainer = before.trainer_identity == party.trainer_identity
        report['baseline']['same_trainer'] = same_trainer
        report['starter_delivery_observed'] = newer and same_trainer and not before.mons and len(mons) == 1 and report['status'] == 'extracted' and mons[0]['trainer_matches_save']
    return report, party


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('game', choices=tuple(LAYOUTS))
    parser.add_argument('save', type=Path)
    parser.add_argument('--output-dir', type=Path, required=True, help='New directory for raw party PK3s and evidence.json')
    parser.add_argument('--compare-pk3', type=Path)
    parser.add_argument('--baseline-save', type=Path)
    parser.add_argument('--require-method1', action='store_true', help='Fail if any occupied party member lacks canonical Method 1 PID/IV correlation')
    args = parser.parse_args()
    # Read once so exported bytes and the source hash describe the same snapshot.
    data = args.save.read_bytes()
    try:
        report, party = build_report(data, args.game,
            candidate=args.compare_pk3.read_bytes() if args.compare_pk3 else None,
            baseline=args.baseline_save.read_bytes() if args.baseline_save else None)
    except ValueError as error:
        parser.exit(2, f'{error}\n')
    report['requirements'] = {
        'method1_requested': args.require_method1,
        'method1_met': bool(report['party']) and all(mon['method1_status'] == 'matched' for mon in report['party']),
    }
    args.output_dir.mkdir(parents=True, exist_ok=False)
    for slot, mon in enumerate(party.mons, 1):
        (args.output_dir / f'party_{slot:02d}.pk3').write_bytes(mon)
    (args.output_dir / 'evidence.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: report[key] for key in ('status', 'party_count', 'save_counter', 'starter_delivery_observed', 'legality_status')}, indent=2))
    print(f'Evidence: {args.output_dir / "evidence.json"}')
    if args.require_method1 and not report['requirements']['method1_met']:
        print('FAILED: saved party does not satisfy the requested Method 1 correlation check.')
        return 1
    if report['status'] != 'extracted':
        return 1
    if args.baseline_save and not report['starter_delivery_observed']:
        return 1
    if args.compare_pk3 and not report['candidate_comparison']['box_data_party_slots']:
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
