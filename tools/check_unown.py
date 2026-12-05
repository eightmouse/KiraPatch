#!/usr/bin/env python3
"""Tanoby Unown (FRLG): the game's own TryGenerateWildMon in each Tanoby chamber,
patched vs vanilla at the committed RNG state, then PKHeX on shiny Unown.

Needs the clean ROMs in .roms/ (found by checksum, any file names) and the headless PKHeX runtime in
artifacts/legality_runtime_261202 (see docs/TOOLING_BASELINE.md). The larger
sweeps run through cpu_sweep.py --wild --table <chamber table> --map-num <chamber>.

    python tools/check_unown.py [output-dir]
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
from cpu_sweep import patch_in_memory, comparable  # noqa: E402
from rom_paths import find_rom  # noqa: E402

# game, ROM, land tables of the seven chambers (map group 2, numbers 27-33)
GAMES = [
    ('firered', 'Fire Red', (0x083C73D0, 0x083C7408, 0x083C7440, 0x083C7478, 0x083C74B0, 0x083C74E8, 0x083C7520)),
    ('leafgreen', 'Leaf Green', (0x083C727C, 0x083C72B4, 0x083C72EC, 0x083C7324, 0x083C735C, 0x083C7394, 0x083C73CC)),
]
FIRST_CHAMBER = 27
OT_NAME = bytes([0xCC, 0xBF, 0xBE, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF])
LCG_MUL, LCG_ADD = 0x41C64E6D, 0x6073
out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'artifacts' / Path(__file__).stem
out_dir.mkdir(parents=True, exist_ok=True)


def trainer_ids(pick: random.Random) -> tuple[int, int]:
    """A real trainer ID pair (from a Ruby save made in play). PKHeX 26.12 checks
    that Ruby/Sapphire IDs come from the game's own ID generation, which made-up
    pairs fail; FireRed/LeafGreen and Emerald accept them too."""
    return 47454, 9243


for game, rom_name, tables in GAMES:
    clean = find_rom(rom_name).read_bytes()
    vanilla = Gen3Cpu(clean)
    patched_rom, _, _ = patch_in_memory(clean, 1, 'auto')
    patched = Gen3Cpu(patched_rom, vanilla.sym, base_rom=clean)
    ot_at = vanilla.sym.save_block2_static or SAVEBLOCK2_BUFFER
    pick = random.Random(5)
    for chamber in (0, 3, 6):
        for i in range(2):
            seed = pick.getrandbits(32)
            tid, sid = trainer_ids(pick)
            where = dict(tid=tid, sid=sid, flags=0, info=tables[chamber], map_num=FIRST_CHAMBER + chamber,
                         ram_writes=((SAVEBLOCK1_BUFFER + 4, bytes([2])), (ot_at, OT_NAME)))
            mon = patched.generate_wild(seed=seed, **where)
            ref = vanilla.generate_wild(seed=mon.commit_state, **where)
            same = comparable(ref.raw) == comparable(mon.raw) and ref.rng_after == mon.rng_after
            f = out_dir / f'{game}_tanoby{chamber + 1}_{i}.pk3'
            f.write_bytes(mon.raw[:PARTY_MON_SIZE])
            res = f.with_suffix('.json')
            res.unlink(missing_ok=True)  # the checker does not overwrite an old report
            subprocess.run([sys.executable, str(ROOT / 'tools/pkhex_headless.py'), 'check', '--runtime',
                            str(ROOT / 'artifacts/legality_runtime_261202'), '--game', game, '--file', str(f),
                            '--output', str(res)], capture_output=True)
            r = json.load(open(res))['results'][0]
            rep = r['report'].splitlines()
            print(f'{game:9s} chamber {chamber + 1}: species {mon.species}, shiny {mon.is_shiny}, '
                  f'same as vanilla {same} -> PKHeX {r["status"]} | '
                  f'{([x for x in rep if x.startswith("Encounter Type")] or [""])[0]} | '
                  f'{([x for x in rep if "PID Type" in x] or [""])[0]} | '
                  f'failed: {[c["code"] for c in r["checks"] if not c["valid"]]}')
