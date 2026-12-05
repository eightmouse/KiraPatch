#!/usr/bin/env python3
"""Feebas (RS/E): the game's own FishingWildEncounter on a Route 119 Feebas spot,
patched vs vanilla at the committed RNG state, then PKHeX on shiny catches
(Feebas and the other Super Rod catches the same attempts can give).

Needs the clean ROMs in .roms/ (found by checksum, any file names) and the headless PKHeX runtime in
artifacts/legality_runtime_261202 (see docs/TOOLING_BASELINE.md). The larger
sweeps (leads, other spots) run through cpu_sweep.py --wild --rod 2 --feebas 1.

    python tools/check_feebas.py [output-dir]
"""
import json
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT))
from gen3_cpu import Gen3Cpu, SAVEBLOCK2_BUFFER, PARTY_MON_SIZE  # noqa: E402
from cpu_sweep import patch_in_memory, comparable  # noqa: E402
from rom_paths import find_rom  # noqa: E402

GAMES = [('ruby', 'Ruby'), ('sapphire', 'Sapphire'), ('emerald', 'Emerald')]
FEEBAS = 328
SPECIES_NAMES = {328: 'Feebas', 330: 'Carvanha'}
OT_NAME = bytes([0xCC, 0xBF, 0xBE, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF])
LCG_MUL, LCG_ADD = 0x41C64E6D, 0x6073
out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'artifacts' / Path(__file__).stem
out_dir.mkdir(parents=True, exist_ok=True)


def trainer_ids(pick: random.Random) -> tuple[int, int]:
    """A real trainer ID pair (from a Ruby save made in play). PKHeX 26.12 checks
    that Ruby/Sapphire IDs come from the game's own ID generation, which made-up
    pairs fail; FireRed/LeafGreen and Emerald accept them too."""
    return 47454, 9243


for game, rom_name in GAMES:
    clean = find_rom(rom_name).read_bytes()
    vanilla = Gen3Cpu(clean)
    patched_rom, _, _ = patch_in_memory(clean, 1, 'auto')
    patched = Gen3Cpu(patched_rom, vanilla.sym, base_rom=clean)
    ot_at = vanilla.sym.save_block2_static or SAVEBLOCK2_BUFFER
    pick = random.Random(5)
    saved = {}
    tries = 0
    while min(saved.get(FEEBAS, 0), 3) < 3 and tries < 60:
        tries += 1
        seed = pick.getrandbits(32)
        tid, sid = trainer_ids(pick)
        where = dict(tid=tid, sid=sid, flags=0, fishing_rod=2, feebas_tile=True,
                     ram_writes=((ot_at, OT_NAME),))
        mon = patched.generate_wild(seed=seed, **where)
        if saved.get(mon.species, 0) >= 3:
            continue
        ref = vanilla.generate_wild(seed=mon.commit_state, **where)
        same = comparable(ref.raw) == comparable(mon.raw) and ref.rng_after == mon.rng_after
        i = saved[mon.species] = saved.get(mon.species, 0) + 1
        f = out_dir / f'{game}_route119_{mon.species}_{i}.pk3'
        f.write_bytes(mon.raw[:PARTY_MON_SIZE])
        res = f.with_suffix('.json')
        res.unlink(missing_ok=True)  # the checker does not overwrite an old report
        subprocess.run([sys.executable, str(ROOT / 'tools/pkhex_headless.py'), 'check', '--runtime',
                        str(ROOT / 'artifacts/legality_runtime_261202'), '--game', game, '--file', str(f),
                        '--output', str(res)], capture_output=True)
        r = json.load(open(res))['results'][0]
        rep = r['report'].splitlines()
        print(f'{game:8s} {SPECIES_NAMES.get(mon.species, mon.species)} lv{mon.raw[84]}: shiny {mon.is_shiny}, '
              f'same as vanilla {same} -> PKHeX {r["status"]} | '
              f'{([x for x in rep if x.startswith("Encounter Type")] or [""])[0]} | '
              f'{([x for x in rep if "PID Type" in x] or [""])[0]} | '
              f'failed: {[c["code"] for c in r["checks"] if not c["valid"]]}')
