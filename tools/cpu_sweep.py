#!/usr/bin/env python3
"""Call CreateMon on a ROM across many RNG seeds and check every result.

Vanilla mode (default) checks that the ROM's own CreateMon matches the
pure-Python Method 1 model for every seed: same PID, same IVs, same RNG
state afterwards, valid checksum, right species and trainer ID.

Patched mode (--patch-odds N) patches the clean ROM in memory with the
current shiny_patcher.py and checks every generated Pokemon against the
unpatched ROM: the result must be byte-identical to what vanilla CreateMon
produces when started from the RNG state of the accepted attempt. It also
reports the measured shiny rate, RNG calls per Pokemon, and whether state
leaks between back-to-back calls.

Example:
    $env:PYTHONPATH = (Resolve-Path artifacts/tooling_dependencies).Path
    python tools/cpu_sweep.py ".roms/Pokemon - Fire Red.gba" --seeds 100000
    python tools/cpu_sweep.py ".roms/Pokemon - Fire Red.gba" --patch-odds 256 --seeds 2000
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
import time
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gen3_cpu import Gen3Cpu, lcg_next, method1_from_seed  # noqa: E402

DEFAULT_SPECIES = (1, 4, 7)  # Bulbasaur, Charmander, Squirtle (internal ID == dex ID for Gen 1)


def sweep_vanilla(cpu: Gen3Cpu, seeds: int, rng_seed: int, species: tuple[int, ...],
                  level: int, max_failures: int = 20) -> dict:
    picker = random.Random(rng_seed)
    failures: list[dict] = []
    shinies = 0
    checked = 0
    started = time.perf_counter()
    for i in range(seeds):
        seed = picker.getrandbits(32)
        tid, sid = picker.getrandbits(16), picker.getrandbits(16)
        sp = species[i % len(species)]
        mon = cpu.create_mon(seed=seed, species=sp, level=level, tid=tid, sid=sid)
        checked += 1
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


def advance(seed: int, steps: int) -> int:
    for _ in range(steps):
        seed = lcg_next(seed)
    return seed


def patch_in_memory(clean: bytes, odds: int, mode: str = 'auto'):
    """Patch with the current shiny_patcher.py, refusing any debug overrides."""
    debug = sorted(k for k in os.environ if k.startswith('KIRAPATCH_DEBUG'))
    if debug:
        raise SystemExit(f'refusing to measure with debug overrides set: {debug}')
    import shiny_patcher as sp
    spec = sp.ROM_SPECS_BY_CRC[zlib.crc32(clean) & 0xFFFFFFFF]
    plan = sp.build_odds_plan(odds, mode)
    data = bytearray(clean)
    changes = sp.patch_data(data, spec, plan)
    return bytes(data), plan, changes


def wilson(k: int, n: int, z: float = 2.576) -> tuple[float, float]:
    """99% Wilson interval for a binomial rate."""
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def attempts_for(plan, seed: int, mon, cap: int) -> tuple[int, bool, int]:
    """(attempts, consistent with the design, RNG state the accepted attempt started from).

    canonical replays CreateBoxMon: 4 Random() calls per attempt (PID x2, IV x2).
    pidloop searches on a private copy of the RNG and only commits the state
    after the accepted PID pair, so the game calls Random() exactly twice (the
    IVs) and the attempt count is recovered from the final RNG state.
    """
    calls = mon.random_calls
    if plan.applied_mode != 'pidloop':
        ok = calls >= 4 and calls % 4 == 0
        return calls // 4, ok, advance(seed, max(0, calls - 4))
    if calls != 2:
        return 0, False, seed
    start = seed
    for k in range(1, cap + 1):
        after_pair = lcg_next(lcg_next(start))
        if lcg_next(lcg_next(after_pair)) == mon.rng_after:
            return k, True, start
        start = after_pair
    return cap + 1, False, seed


def sweep_patched(patched: Gen3Cpu, vanilla: Gen3Cpu, plan, seeds: int, rng_seed: int,
                  species: tuple[int, ...], level: int, cost_samples: int = 5,
                  max_failures: int = 20) -> dict:
    picker = random.Random(rng_seed)
    max_attempts = plan.reroll_attempts  # total attempts, including the first roll
    failures: list[dict] = []
    shinies = capped = over_cap = odd_call_counts = checked = 0
    attempts_hist: dict[int, int] = {}
    started = time.perf_counter()
    for i in range(seeds):
        seed = picker.getrandbits(32)
        tid, sid = picker.getrandbits(16), picker.getrandbits(16)
        sp = species[i % len(species)]
        mon = patched.create_mon(seed=seed, species=sp, level=level, tid=tid, sid=sid)
        checked += 1
        calls = mon.random_calls
        problems = []
        attempts, whole, start = attempts_for(plan, seed, mon, max_attempts)
        if not whole:
            odd_call_counts += 1
            problems.append(f'{calls} Random() calls / final RNG state do not fit {plan.applied_mode}')
        attempts_hist[attempts] = attempts_hist.get(attempts, 0) + 1
        if attempts > max_attempts:
            over_cap += 1
            problems.append(f'{attempts} attempts exceeds cap {max_attempts}')
        if mon.is_shiny:
            shinies += 1
        elif attempts < max_attempts:
            problems.append(f'stopped non-shiny after {attempts}/{max_attempts} attempts')
        else:
            capped += 1
        # Invisibility check: vanilla CreateMon started at the accepted attempt's RNG state.
        ref = vanilla.create_mon(seed=start, species=sp, level=level, tid=tid, sid=sid)
        if ref.raw != mon.raw:
            diff = [o for o in range(100) if ref.raw[o] != mon.raw[o]]
            problems.append(f'differs from vanilla-at-later-seed at bytes {diff[:12]}')
        if ref.rng_after != mon.rng_after:
            problems.append('RNG state after differs from vanilla-at-later-seed')
        if problems:
            failures.append({'index': i, 'seed': f'0x{seed:08X}', 'species': sp, 'tid': tid,
                             'sid': sid, 'random_calls': calls, 'problems': problems})
            if len(failures) >= max_failures:
                break
    elapsed = time.perf_counter() - started

    # Cost: instruction counts on a few calls, to estimate work per attempt.
    cost = []
    for _ in range(cost_samples):
        seed = picker.getrandbits(32)
        tid, sid = picker.getrandbits(16), picker.getrandbits(16)
        m = patched.create_mon(seed=seed, species=species[0], level=level, tid=tid, sid=sid,
                               count_instructions=True)
        cost.append({'attempts': attempts_for(plan, seed, m, max_attempts)[0], 'instructions': m.instructions})
    v = vanilla.create_mon(seed=1, species=species[0], level=level, tid=1, sid=2,
                           count_instructions=True)
    # Extra work over one vanilla CreateMon, spread over the attempts made.
    per_attempt = [(c['instructions'] - v.instructions) / c['attempts']
                   for c in cost if c['attempts'] > 1]
    avg_per_attempt = sum(per_attempt) / len(per_attempt) if per_attempt else None

    lo, hi = wilson(shinies, checked)
    target = 1.0 / plan.effective_one_in
    return {
        'mode': 'patched',
        'patch_mode': plan.applied_mode,
        'rom': patched.sym.name,
        'requested_odds': plan.requested_odds,
        'planned_one_in': round(plan.effective_one_in, 2),
        'max_attempts': max_attempts,
        'seeds_checked': checked,
        'sweep_rng_seed': rng_seed,
        'shinies': shinies,
        'measured_one_in': round(checked / shinies, 2) if shinies else None,
        'measured_one_in_99pct': [round(1 / hi, 1) if hi else None, round(1 / lo, 1) if lo else None],
        'rate_consistent_with_plan': lo <= target <= hi,
        'hit_cap_non_shiny': capped,
        'over_cap': over_cap,
        'rng_call_count_mismatches': odd_call_counts,
        'attempts_histogram_top': sorted(attempts_hist.items(), key=lambda kv: -kv[1])[:10],
        'vanilla_instructions': v.instructions,
        'cost_samples': cost,
        'extra_instructions_per_attempt': round(avg_per_attempt) if avg_per_attempt else None,
        'worst_case_instructions_est': (round(v.instructions + max_attempts * avg_per_attempt)
                                        if avg_per_attempt else None),
        'failures': failures,
        'passed': not failures and checked == seeds,
        'seconds': round(elapsed, 1),
    }


def passthrough_test(patched: Gen3Cpu, vanilla: Gen3Cpu, cases: int, rng_seed: int,
                     species: int, level: int, pidloop: bool = False) -> dict:
    """Pokemon the hook must leave alone must be byte-identical to vanilla from the same seed.

    Covers OT_ID_PRESET (in-game trades), OT_ID_RANDOM_NO_SHINY (enemy
    trainers) and fixed personalities (wild nature/gender wrappers, scripted
    Pokemon).
    """
    picker = random.Random(rng_seed)
    failures = []
    kinds = (
        ('ot_id_preset', dict(ot_id_type=1)),
        ('ot_id_random_no_shiny', dict(ot_id_type=2)),
        ('fixed_personality', dict(has_fixed_personality=True)),
    )
    for i in range(cases):
        name, extra = kinds[i % len(kinds)]
        seed = picker.getrandbits(32)
        tid, sid = picker.getrandbits(16), picker.getrandbits(16)
        args = dict(extra)
        if name == 'ot_id_preset':
            args['fixed_ot_id'] = picker.getrandbits(32)
        if name == 'fixed_personality':
            args['fixed_personality'] = picker.getrandbits(32)
        a = patched.create_mon(seed=seed, species=species, level=level, tid=tid, sid=sid, **args)
        b = vanilla.create_mon(seed=seed, species=species, level=level, tid=tid, sid=sid, **args)
        problems = []
        if a.raw != b.raw:
            problems.append('bytes differ')
        if a.rng_after != b.rng_after:
            problems.append('final RNG state differs')
        # pidloop draws the PID pair itself (same LCG, committed to gRngValue),
        # so a non-fixed personality skips two Random() calls; fixed ones must match.
        skipped = 2 if (pidloop and name != 'fixed_personality') else 0
        if a.random_calls + skipped != b.random_calls:
            problems.append(f'Random() calls {a.random_calls} vs vanilla {b.random_calls}')
        if problems:
            failures.append({'case': name, 'seed': f'0x{seed:08X}', 'tid': tid, 'sid': sid,
                             'problems': problems})
    return {'cases': cases, 'failures': failures[:10], 'passed': not failures}


def leak_test(patched: Gen3Cpu, plan, pairs: int, rng_seed: int, species: int, level: int) -> dict:
    """Two CreateMon calls in a row without clearing RAM, as happens in the real game.

    If the second call does fewer attempts than allowed without finding a
    shiny, state from the first call leaked into it.
    """
    picker = random.Random(rng_seed)
    max_attempts = plan.reroll_attempts
    short = []
    second_shinies = 0
    for _ in range(pairs):
        tid, sid = picker.getrandbits(16), picker.getrandbits(16)
        patched.create_mon(seed=picker.getrandbits(32), species=species, level=level, tid=tid, sid=sid)
        seed = picker.getrandbits(32)
        m = patched.create_mon(seed=seed, species=species, level=level, tid=tid, sid=sid, fresh_ram=False)
        attempts = attempts_for(plan, seed, m, max_attempts)[0]
        if m.is_shiny:
            second_shinies += 1
        elif attempts < max_attempts:
            short.append(attempts)
    return {
        'pairs': pairs,
        'max_attempts': max_attempts,
        'second_call_shinies': second_shinies,
        'second_call_stopped_early_non_shiny': len(short),
        'early_stop_attempts_seen': sorted(set(short))[:10],
        'leak_detected': bool(short),
    }


LCG_MUL = 0x41C64E6D
LCG_ADD = 0x6073


def lcg_distance(start: int, target: int) -> int:
    """k such that advancing `start` k times gives `target` (full-period LCG mod 2^32).

    A jump of 2^i steps flips bit i of the state and leaves lower bits alone,
    so k can be read off one bit at a time.
    """
    mul, add, state, k = LCG_MUL, LCG_ADD, start, 0
    for bit in range(32):
        if (state ^ target) & (1 << bit):
            state = (state * mul + add) & 0xFFFFFFFF
            k |= 1 << bit
        add = (add * (mul + 1)) & 0xFFFFFFFF
        mul = (mul * mul) & 0xFFFFFFFF
    if state != target:
        raise ValueError('states are not on the same LCG cycle')
    return k


def comparable(raw: bytes) -> bytes:
    """Party bytes with the nickname's bytes after its terminator blanked.

    CreateBoxMon copies the species name from a stack buffer, so the bytes after
    the 0xFF terminator are whatever was on the stack: they depend on what ran
    before, in the unpatched game too. Everything else must match exactly.
    """
    data = bytearray(raw)
    name = data[8:18]
    if 0xFF in name:
        end = 8 + name.index(0xFF) + 1
        data[end:18] = bytes(18 - end)
    return bytes(data)


def sweep_wild(patched: Gen3Cpu, vanilla: Gen3Cpu, plan, seeds: int, rng_seed: int,
               max_failures: int = 20, repel_lead_level: int = 0, table: int | None = None,
               area: int = 0, rod: int | None = None, map_num: int | None = None,
               lead: tuple[int, int, int] | None = None, flags_override: int | None = None,
               outbreak: tuple[int, int] | None = None, feebas_tile: bool | None = None) -> dict:
    """Wild encounters (Method H) on the ROM's sample land table.

    For each encounter: the patched Pokemon must be byte-identical to vanilla
    TryGenerateWildMon started from the state the hook committed; that state
    must be a later point of the same RNG sequence; a changed start state is
    only allowed for a shiny; and a non-shiny result must be vanilla's own.
    Half the encounters use the repel flag, which takes the hook's slow path
    through the game's slot/level/repel functions. With repel_lead_level, a
    repel is active and the lead is that level: when vanilla's own attempt is
    blocked there must be no encounter, exactly as in vanilla.
    """
    picker = random.Random(rng_seed)
    failures: list[dict] = []
    shinies = rerolled = vanilla_shiny = checked = blocked = 0
    repel = dict(repel_steps=100, lead_level=repel_lead_level) if repel_lead_level else {}
    where = dict(info=table, area=area, fishing_rod=rod, map_num=map_num, lead=lead, outbreak=outbreak, feebas_tile=feebas_tile)
    max_distance = 0
    started = time.perf_counter()
    for i in range(seeds):
        seed = picker.getrandbits(32)
        while outbreak and (seed >> 16) % 100 >= 50:
            seed = picker.getrandbits(32)    # the game only gets here after the 50% outbreak roll
        tid, sid = picker.getrandbits(16), picker.getrandbits(16)
        flags = i % 2 if rod is None else 0
        if flags_override is not None and rod is None:
            flags = flags_override if i % 2 else 0
        mon = patched.generate_wild(seed=seed, tid=tid, sid=sid, flags=flags, **repel, **where)
        checked += 1
        problems = []
        commit = mon.commit_state
        if commit is None:
            problems.append('hook did not commit an RNG state')
            commit = seed
        ref = vanilla.generate_wild(seed=commit, tid=tid, sid=sid, flags=flags, **repel, **where)
        if (comparable(ref.raw) != comparable(mon.raw) or ref.rng_after != mon.rng_after
                or ref.encounter != mon.encounter):
            problems.append('differs from vanilla at the committed state')
        if not mon.encounter:
            blocked += 1
            first = vanilla.generate_wild(seed=seed, tid=tid, sid=sid, flags=flags, **repel, **where)
            if first.encounter or commit != seed:
                problems.append('no encounter although vanilla had one')
        if flags and repel and mon.encounter and mon.raw[84] < repel_lead_level:
            problems.append(f'level {mon.raw[84]} below the repel lead level')
        distance = lcg_distance(seed, commit)
        max_distance = max(max_distance, distance)
        if mon.is_shiny and mon.encounter:
            shinies += 1
        if commit != seed:
            rerolled += 1
            if not mon.is_shiny:
                problems.append('start state changed without a shiny result')
        elif mon.is_shiny and mon.encounter:
            vanilla_shiny += 1
        if not mon.checksum_valid:
            problems.append('checksum')
        if problems:
            failures.append({'index': i, 'seed': f'0x{seed:08X}', 'tid': tid, 'sid': sid, 'flags': flags,
                             'commit': f'0x{commit:08X}', 'problems': problems})
            if len(failures) >= max_failures:
                break
    elapsed = time.perf_counter() - started

    cost = []
    for i in range(6):
        seed = picker.getrandbits(32)
        tid, sid = picker.getrandbits(16), picker.getrandbits(16)
        m = patched.generate_wild(seed=seed, tid=tid, sid=sid, flags=i % 2 if rod is None else 0,
                                  count_instructions=True, **where)
        cost.append({'flags': i % 2, 'shiny': m.is_shiny, 'instructions': m.instructions})
    v = vanilla.generate_wild(seed=1, tid=1, sid=2, flags=0, count_instructions=True)

    encounters = checked - blocked
    lo, hi = wilson(shinies, encounters)
    target = 1.0 / plan.effective_one_in
    return {
        'mode': 'wild',
        'patch_mode': plan.applied_mode,
        'rom': patched.sym.name,
        'table': f'0x{(table or patched.sym.sample_land_info):08X}',
        'area': ('outbreak' if outbreak else ('route 119 feebas spot' if feebas_tile else 'route 119 water')
                 if feebas_tile is not None else 'fishing' if rod is not None
                 else {0: 'land', 1: 'water', 2: 'rocks'}.get(area, area)),
        'rod': rod,
        'requested_odds': plan.requested_odds,
        'planned_one_in': round(plan.effective_one_in, 2),
        'max_attempts': plan.reroll_attempts,
        'seeds_checked': checked,
        'sweep_rng_seed': rng_seed,
        'shinies': shinies,
        'measured_one_in': round(encounters / shinies, 2) if shinies else None,
        'measured_one_in_99pct': [round(1 / hi, 1) if hi else None, round(1 / lo, 1) if lo else None],
        'rate_consistent_with_plan': lo <= target <= hi,
        'rerolled': rerolled,
        'repel_lead_level': repel_lead_level or None,
        'lead': list(lead) if lead else None,
        'no_encounter_repel_blocked': blocked,
        'vanilla_already_shiny': vanilla_shiny,
        'max_rng_distance': max_distance,
        'vanilla_instructions': v.instructions,
        'cost_samples': cost,
        'failures': failures,
        'passed': not failures and checked == seeds,
        'seconds': round(elapsed, 1),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('rom', type=Path)
    ap.add_argument('--seeds', type=int, default=10_000)
    ap.add_argument('--rng-seed', type=int, default=1, help='seed for picking test seeds (reproducible runs)')
    ap.add_argument('--level', type=int, default=5)
    ap.add_argument('--species', type=int, nargs='+', default=list(DEFAULT_SPECIES))
    ap.add_argument('--output', type=Path, help='write the JSON report here')
    ap.add_argument('--patch-odds', type=int, help='patch the ROM in memory at 1/N and check the result')
    ap.add_argument('--mode', default='auto', help='patch mode for --patch-odds: auto (current) or pidloop (new)')
    ap.add_argument('--leak-pairs', type=int, default=200, help='back-to-back call pairs for the leak test')
    ap.add_argument('--passthrough-cases', type=int, default=300,
                    help='trade / enemy-trainer / fixed-personality cases that must stay vanilla')
    ap.add_argument('--wild', action='store_true', help='sweep wild encounters (Method H) instead of CreateMon')
    ap.add_argument('--repel-lead-level', type=int, default=0,
                    help='wild: repel active with a lead of this level')
    ap.add_argument('--table', help='wild: WildPokemonInfo address (default: the ROM sample land table)')
    ap.add_argument('--area', type=int, default=0, help='wild: 0 land, 1 water, 2 rocks')
    ap.add_argument('--rod', type=int, help='wild: fish with this rod (0 old, 1 good, 2 super)')
    ap.add_argument('--map-num', type=int, help='wild: current map number (Unown chambers need it)')
    ap.add_argument('--lead', type=int, nargs=3, metavar=('SPECIES', 'PID', 'LEVEL'),
                    help='wild: lead Pokemon built with CreateMon (e.g. 63 0 20 = Synchronize Abra)')
    ap.add_argument('--flags', type=int, help='wild: TryGenerateWildMon flags for odd encounters (default 1)')
    ap.add_argument('--outbreak', type=int, nargs=2, metavar=('SPECIES', 'LEVEL'),
                    help='wild: run SetUpMassOutbreakEncounter for this outbreak instead (RS/E)')
    ap.add_argument('--feebas', type=int, choices=(0, 1),
                    help='wild: fish on Route 119 (RS/E) facing a Feebas spot (1) or another spot (0); use with --rod')
    args = ap.parse_args()

    clean = args.rom.read_bytes()
    vanilla = Gen3Cpu(clean)
    if args.wild:
        if args.patch_odds is None:
            raise SystemExit('--wild needs --patch-odds')
        patched_bytes, plan, changes = patch_in_memory(clean, args.patch_odds, args.mode)
        patched = Gen3Cpu(patched_bytes, vanilla.sym, base_rom=clean)
        report = sweep_wild(patched, vanilla, plan, args.seeds, args.rng_seed,
                            repel_lead_level=args.repel_lead_level,
                            table=int(args.table, 0) if args.table else None,
                            area=args.area, rod=args.rod, map_num=args.map_num,
                            lead=tuple(args.lead) if args.lead else None,
                            flags_override=args.flags,
                            outbreak=tuple(args.outbreak) if args.outbreak else None,
                            feebas_tile=None if args.feebas is None else bool(args.feebas))
        report['patch_changes'] = changes
    elif args.patch_odds is None:
        report = sweep_vanilla(vanilla, args.seeds, args.rng_seed, tuple(args.species), args.level)
    else:
        patched_bytes, plan, changes = patch_in_memory(clean, args.patch_odds, args.mode)
        patched = Gen3Cpu(patched_bytes, vanilla.sym, base_rom=clean)
        report = sweep_patched(patched, vanilla, plan, args.seeds, args.rng_seed,
                               tuple(args.species), args.level)
        report['leak_test'] = leak_test(patched, plan, args.leak_pairs, args.rng_seed + 1,
                                        args.species[0], args.level)
        report['passthrough_test'] = passthrough_test(patched, vanilla, args.passthrough_cases,
                                                      args.rng_seed + 2, args.species[0], args.level,
                                                      pidloop=plan.applied_mode == 'pidloop')
        report['passed'] = (report['passed'] and not report['leak_test']['leak_detected']
                            and report['passthrough_test']['passed'])
        report['patch_changes'] = changes
    text = json.dumps(report, indent=2)
    print(text)
    if args.output:
        args.output.write_text(text + '\n', encoding='utf-8')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
