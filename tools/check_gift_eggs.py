#!/usr/bin/env python3
"""Gift eggs: the game's own CreateEgg, patched vs vanilla, then PKHeX on shiny eggs.

Needs the clean ROMs in .roms/ (found by checksum, any file names) and the headless PKHeX runtime in
artifacts/legality_runtime_261202 (see docs/TOOLING_BASELINE.md).

    python tools/check_gift_eggs.py [output-dir]
"""
import json
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT))
from gen3_cpu import Gen3Cpu, MON_BUFFER, SAVEBLOCK2_BUFFER, PARTY_MON_SIZE  # noqa: E402
from cpu_sweep import patch_in_memory, lcg_distance, advance  # noqa: E402
from rom_paths import find_rom  # noqa: E402

CASES = [
    ('firered', 'Fire Red', 0x08046150, 175),   # Togepi
    ('ruby', 'Ruby', 0x08042064, 360),           # Wynaut
    ('emerald', 'Emerald', 0x08070954, 360),     # Wynaut
]
OT_NAME = bytes([0xCC, 0xBF, 0xBE, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF])  # "RED"
out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'artifacts' / Path(__file__).stem
out_dir.mkdir(parents=True, exist_ok=True)


def make_egg(cpu, create_egg, species, seed, tid, sid):
    cpu.reset_ram()
    cpu.set_trainer_id(tid, sid)
    base = cpu.sym.save_block2_static or SAVEBLOCK2_BUFFER
    cpu.write(base, OT_NAME)
    cpu.write_u32(cpu.sym.rng_value, seed)
    cpu.call(create_egg, [MON_BUFFER, species, 1])
    mon = cpu._read_mon(MON_BUFFER, None)
    return mon


for game, rom_name, create_egg, species in CASES:
    clean = find_rom(rom_name).read_bytes()
    vanilla = Gen3Cpu(clean)
    for odds, n in ((64, 400), (1, 40)):
        pb, plan, _ = patch_in_memory(clean, odds, 'auto')
        patched = Gen3Cpu(pb, vanilla.sym, base_rom=clean)
        pick = random.Random(odds)
        bad = shiny = 0
        saved = 0
        for i in range(n):
            seed, tid, sid = pick.getrandbits(32), pick.getrandbits(16), pick.getrandbits(16)
            m = make_egg(patched, create_egg, species, seed, tid, sid)
            v0 = make_egg(vanilla, create_egg, species, seed, tid, sid)
            vanilla_calls = v0.random_calls
            k2 = lcg_distance(seed, m.rng_after) - vanilla_calls
            ref = make_egg(vanilla, create_egg, species, advance(seed, k2), tid, sid)
            if k2 < 0 or k2 % 2 or ref.raw != m.raw:
                bad += 1
            shiny += m.is_shiny
            if m.is_shiny and saved < 3 and odds == 1:
                f = out_dir / f'{game}_giftegg_{saved}.pk3'
                f.write_bytes(m.raw[:PARTY_MON_SIZE])
                saved += 1
        print(f'{game:8s} 1/{odds:<3d} eggs {n}, shiny {shiny}, mismatches vs vanilla-at-later-seed {bad}')
    for f in sorted(out_dir.glob(f'{game}_giftegg_*.pk3')):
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
