#!/usr/bin/env python3
"""Export every occupied PC box slot from a Gen 3 save as 100-byte party files.

PC storage spans save sectors 5-13 of the latest valid slot: a 4-byte current
box index, then 14 boxes of 30 80-byte BoxPokemon. Each occupied slot is
written as BoxPokemon + 20 zero bytes, the 100-byte layout the headless PKHeX
checker reads (it recomputes party values from the box data).

    python tools/extract_gen3_boxes_from_save.py sapphire game.sav --output-dir artifacts/boxes
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from extract_gen3_party_from_save import DATA_SIZE, LAYOUTS, SECTORS_PER_SLOT, read_slot  # noqa: E402
from extract_gen3_party_from_state import decrypt_gen3_box_data  # noqa: E402

BOX_COUNT = 14
BOX_SLOTS = 30
BOX_MON_SIZE = 80


def latest_slot(data: bytes, game: str) -> dict[int, int]:
    slot_count = 1 if len(data) in (0x10000, 0x10010) else 2
    best = None
    for slot in range(slot_count):
        info, sectors = read_slot(data, game, slot)
        if info['valid'] and (best is None or info['counter'] > best[0]['counter']):
            best = (info, sectors)
    if best is None:
        raise ValueError('No valid save slot.')
    return best[1]


def storage_bytes(data: bytes, sectors: dict[int, int]) -> bytes:
    return b''.join(data[sectors[i]:sectors[i] + DATA_SIZE] for i in range(5, SECTORS_PER_SLOT))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('game', choices=sorted(LAYOUTS))
    ap.add_argument('save', type=Path)
    ap.add_argument('--output-dir', type=Path, required=True)
    args = ap.parse_args()
    data = args.save.read_bytes()
    storage = storage_bytes(data, latest_slot(data, args.game))
    args.output_dir.mkdir(parents=True, exist_ok=False)
    found = []
    for box in range(BOX_COUNT):
        for slot in range(BOX_SLOTS):
            off = 4 + (box * BOX_SLOTS + slot) * BOX_MON_SIZE
            mon = storage[off:off + BOX_MON_SIZE]
            pid, otid = struct.unpack_from('<II', mon)
            if pid == 0 and otid == 0:
                continue
            name = f'box{box + 1:02d}_{slot + 1:02d}.pk3'
            (args.output_dir / name).write_bytes(mon + bytes(20))
            decrypted = decrypt_gen3_box_data(mon + bytes(20))
            found.append({'file': name, 'pid': f'0x{pid:08X}',
                          'species': struct.unpack_from('<H', decrypted, 0)[0] if decrypted else None})
    (args.output_dir / 'boxes.json').write_text(json.dumps(found, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'occupied': len(found)}, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
