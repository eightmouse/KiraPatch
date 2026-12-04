#!/usr/bin/env python3
"""Count PKHeX "Fishy: Unable to match encounter conditions" among wild Pokemon
dumped by tools/mgba_wild_check.py (... dump). Sets the met location to the
test route and an OT name first (the test boot has neither), then checks each
with headless PKHeX.Core.

    python tools/count_fishy.py emerald artifacts/mgba_wild_check/<label>_dump [...]
"""
import json, subprocess, sys
from pathlib import Path
RUNTIME = Path(__file__).resolve().parents[1] / 'artifacts' / 'legality_runtime_261018'
from pathlib import Path
import struct
ORDERS = ['GAEM', 'GAME', 'GEAM', 'GEMA', 'GMAE', 'GMEA', 'AGEM', 'AGME', 'AEGM', 'AEMG', 'AMGE', 'AMEG',
          'EGAM', 'EGMA', 'EAGM', 'EAMG', 'EMGA', 'EMAG', 'MGAE', 'MGEA', 'MAGE', 'MAEG', 'MEGA', 'MEAG']


def set_met_location(box: bytes, location: int) -> bytes:
    pid, otid = struct.unpack_from('<II', box)
    key = pid ^ otid
    plain = bytearray(struct.pack('<12I', *[struct.unpack_from('<I', box, 32 + 4 * i)[0] ^ key for i in range(12)]))
    m = ORDERS[pid % 24].index('M') * 12
    plain[m + 1] = location
    out = bytearray(box)
    struct.pack_into('<H', out, 28, sum(struct.unpack('<24H', plain)) & 0xFFFF)
    for i in range(12):
        struct.pack_into('<I', out, 32 + 4 * i, struct.unpack_from('<I', plain, 4 * i)[0] ^ key)
    return bytes(out)


game, folders = sys.argv[1], sys.argv[2:]
MET = {'emerald': 0x10, 'ruby': 0x10, 'sapphire': 0x10, 'firered': 0x65, 'leafgreen': 0x65}[game]
statuses = {}
reasons = {}
total = fishy = shiny = 0
for d in folders:
    for f in sorted(Path(d).glob('mon_*.pk3')):
        raw = bytearray(set_met_location(f.read_bytes(), MET))
        raw[20:27] = bytes([0xCC, 0xBF, 0xBE, 0xFF, 0xFF, 0xFF, 0xFF])   # OT name (the test boot has none)
        raw = bytes(raw)
        f.write_bytes(raw)
        pid, otid = int.from_bytes(raw[0:4], 'little'), int.from_bytes(raw[4:8], 'little')
        sh = ((pid >> 16) ^ (pid & 0xFFFF) ^ (otid >> 16) ^ (otid & 0xFFFF)) < 8
        res = f.with_suffix('.v3.json')
        res.unlink(missing_ok=True)
        subprocess.run([sys.executable, 'tools/pkhex_headless.py', 'check', '--runtime', str(RUNTIME),
                        '--game', game, '--file', str(f), '--output', str(res)], capture_output=True)
        r = json.load(open(res))['results'][0]
        rep = r['report']
        statuses[r['status']] = statuses.get(r['status'], 0) + 1
        bad = 'Unable to match encounter conditions' in rep
        for line in rep.splitlines():
            if line.startswith('Invalid') or 'Unable' in line:
                reasons[line] = reasons.get(line, 0) + 1
        if 'Wild Encounter' not in rep:
            statuses['not matched as wild'] = statuses.get('not matched as wild', 0) + 1
        total += 1; shiny += sh; fishy += bad
        if bad: print('   fishy:', f.parent.name, f.name, 'shiny' if sh else 'not shiny')
for k, v in sorted(reasons.items(), key=lambda kv: -kv[1]):
    print(f'   {v:3d}  {k}')
print(f'{game}: {total} Pokemon ({shiny} shiny), PKHeX {statuses}, frame-match Fishy: {fishy}')
