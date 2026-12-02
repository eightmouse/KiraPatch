#!/usr/bin/env python3
"""Call CreateMon on a ROM across many RNG seeds and check every result.

Vanilla mode (default) checks that the ROM's own CreateMon matches the
pure-Python Method 1 model for every seed: same PID, same IVs, same RNG
state afterwards, valid checksum, right species and trainer ID.

Example:
    $env:PYTHONPATH = (Resolve-Path artifacts/tooling_dependencies).Path
    python tools/cpu_sweep.py ".roms/Pokemon - Fire Red.gba" --seeds 100000
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from gen3_cpu import Gen3Cpu, method1_from_seed  # noqa: E402

DEFAULT_SPECIES = (1, 4, 7)  # Bulbasaur, Charmander, Squirtle (internal ID == dex ID for Gen 1)


def sweep_vanilla(cpu: Gen3Cpu, seeds: int, rng_seed: int, species: tuple[int, ...],
                  level: int, max_failures: int = 20) -> dict:
    picker = random.Random(rng_seed)
    failures: list[dict] = []
    shinies = 0
    started = time.perf_counter()
    for i in range(seeds):
        seed = picker.getrandbits(32)
        tid, sid = picker.getrandbits(16), picker.getrandbits(16)
        sp = species[i % len(species)]
        mon = cpu.create_mon(seed=seed, species=sp, level=level, tid=tid, sid=sid)
        exp = method1_from_seed(seed)
        problems = []
        if not mon.checksum_valid:
            problems.append('checksum')
        if mon.species != sp:
            problems.append(f'species {mon.species} != {sp}')
        if mon.raw[84] != level:
            problems.append(f'level {mon.raw[84]} != {level}')
        if (mon.tid, mon.sid) != (tid, sid):
            problems.append('trainer id')
        if mon.pid != exp.pid:
            problems.append(f'pid 0x{mon.pid:08X} != 0x{exp.pid:08X}')
        if mon.ivs30 != exp.ivs30:
            problems.append(f'ivs 0x{mon.ivs30:08X} != 0x{exp.ivs30:08X}')
        if mon.rng_after != exp.rng_after:
            problems.append(f'rng_after 0x{mon.rng_after:08X} != 0x{exp.rng_after:08X}')
        if mon.is_shiny:
            shinies += 1
        if problems:
            failures.append({'index': i, 'seed': f'0x{seed:08X}', 'species': sp,
                             'tid': tid, 'sid': sid, 'problems': problems})
            if len(failures) >= max_failures:
                break
    elapsed = time.perf_counter() - started
    checked = i + 1 if seeds else 0
    return {
        'mode': 'vanilla',
        'rom': cpu.sym.name,
        'seeds_checked': checked,
        'sweep_rng_seed': rng_seed,
        'species': list(species),
        'level': level,
        'failures': failures,
        'passed': checked == seeds and not failures,
        'shinies': shinies,
        'expected_shinies': round(checked / 8192, 2),
        'seconds': round(elapsed, 1),
        'calls_per_second': round(checked / elapsed, 1) if elapsed else None,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('rom', type=Path)
    ap.add_argument('--seeds', type=int, default=10_000)
    ap.add_argument('--rng-seed', type=int, default=1, help='seed for picking test seeds (reproducible runs)')
    ap.add_argument('--level', type=int, default=5)
    ap.add_argument('--species', type=int, nargs='+', default=list(DEFAULT_SPECIES))
    ap.add_argument('--output', type=Path, help='write the JSON report here')
    args = ap.parse_args()

    cpu = Gen3Cpu(args.rom)
    report = sweep_vanilla(cpu, args.seeds, args.rng_seed, tuple(args.species), args.level)
    text = json.dumps(report, indent=2)
    print(text)
    if args.output:
        args.output.write_text(text + '\n', encoding='utf-8')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
