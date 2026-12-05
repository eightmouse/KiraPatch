#!/usr/bin/env python3
"""Roamers: the game's own creation + met-time rebuild, patched vs vanilla, then PKHeX.

Needs the clean ROMs in .roms/ (found by checksum, any file names) and the headless PKHeX runtime in
artifacts/legality_runtime_261202 (see docs/TOOLING_BASELINE.md).

    python tools/check_roamers.py [output-dir]
"""
import json
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT))
from gen3_cpu import Gen3Cpu, SAVEBLOCK1_BUFFER, SAVEBLOCK2_BUFFER, PARTY_MON_SIZE  # noqa: E402
from cpu_sweep import patch_in_memory, lcg_distance, advance  # noqa: E402
from rom_paths import find_rom  # noqa: E402

# game, rom, CreateInitialRoamerMon, its argument (Emerald: createLatios), CreateRoamerMonInstance,
# static save block 1 (RS) or None, (map group, map num) of a route the roamer visits
CASES = [
    ('firered', 'Fire Red', 0x08141C94, None, 0x08141EF8, None, (3, 19)),    # Raikou, Route 1
    ('ruby', 'Ruby', 0x08134260, None, 0x08134470, 0x02025734, (0, 25)),     # Latios, Route 110
    ('emerald', 'Emerald', 0x08161B94, 1, 0x08161E28, None, (0, 25)),         # Latios, Route 110
]
OT_NAME = bytes([0xCC, 0xBF, 0xBE, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF])
out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'artifacts' / Path(__file__).stem
out_dir.mkdir(parents=True, exist_ok=True)


def roamer(cpu, init, arg, instance, sb1_static, location, seed, tid, sid):
    cpu.reset_ram()
    cpu.set_trainer_id(tid, sid)
    cpu.write(cpu.sym.save_block2_static or SAVEBLOCK2_BUFFER, OT_NAME)
    sb1 = sb1_static or SAVEBLOCK1_BUFFER
    cpu.write(sb1 + 4, bytes(location))
    cpu.write_u32(cpu.sym.rng_value, seed)
    cpu.call(init, [arg or 0])
    calls = cpu.last_random_calls
    rng_after_init = cpu.read_u32(cpu.sym.rng_value)
    cpu.call(instance, [])
    mon = cpu._read_mon(cpu.sym.enemy_party, None)
    return mon, calls, rng_after_init


for game, rom_name, init, arg, instance, sb1, location in CASES:
    clean = find_rom(rom_name).read_bytes()
    vanilla = Gen3Cpu(clean)
    for odds, n in ((64, 300), (1, 30)):
        pb, plan, _ = patch_in_memory(clean, odds, 'auto')
        patched = Gen3Cpu(pb, vanilla.sym, base_rom=clean)
        pick = random.Random(odds + 7)
        bad = shiny = saved = 0
        for i in range(n):
            seed, tid, sid = pick.getrandbits(32), pick.getrandbits(16), pick.getrandbits(16)
            m, _, after = roamer(patched, init, arg, instance, sb1, location, seed, tid, sid)
            _, vcalls, _ = roamer(vanilla, init, arg, instance, sb1, location, seed, tid, sid)
            k = lcg_distance(seed, after) - vcalls
            ref, _, ref_after = roamer(vanilla, init, arg, instance, sb1, location, advance(seed, k), tid, sid)
            if k < 0 or k % 2 or ref.raw != m.raw or ref_after != after:
                bad += 1
            shiny += m.is_shiny
            if m.is_shiny and odds == 1 and saved < 3:
                (out_dir / f'{game}_roamer_{saved}.pk3').write_bytes(m.raw[:PARTY_MON_SIZE])
                saved += 1
        print(f'{game:8s} 1/{odds:<3d} roamers {n}, shiny {shiny}, species {m.species}, '
              f'mismatches vs vanilla-at-later-seed {bad}')
    for f in sorted(out_dir.glob(f'{game}_roamer_*.pk3')):
        res = f.with_suffix('.json')
        res.unlink(missing_ok=True)  # the checker does not overwrite an old report
        subprocess.run([sys.executable, str(ROOT / 'tools/pkhex_headless.py'), 'check', '--runtime',
                        str(ROOT / 'artifacts/legality_runtime_261202'), '--game', game, '--file', str(f),
                        '--output', str(res)], capture_output=True)
        r = json.load(open(res))['results'][0]
        rep = r['report'].splitlines()
        print(f'   PKHeX {f.name}: {r["status"]} | '
              f'{([x for x in rep if x.startswith("Encounter Type")] or [""])[0]} | '
              f'{([x for x in rep if "PID Type" in x] or [""])[0]} | '
              f'failed: {[c["code"] for c in r["checks"] if not c["valid"]]}')
        bad_lines = [x for x in rep if x.startswith('Invalid') or 'Fishy' in x]
        if bad_lines:
            print('      ', bad_lines[:4])
