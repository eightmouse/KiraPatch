#!/usr/bin/env python3
"""Daycare eggs: the game's own egg code, patched vs vanilla, then PKHeX on shiny eggs.

RS/FRLG: SetInitialEggData at pickup (PID high half = its first Random(), low
half stored by the daycare). Emerald: _TriggerPendingDaycareEgg (whole PID,
Random2 high half seeded from gMain.vblankCounter2, Everstone loop), then
SetInitialEggData builds the egg from the stored PID.

Needs the clean ROMs in .roms/ (found by checksum, any file names) and the headless PKHeX runtime in
artifacts/legality_runtime_261202 (see docs/TOOLING_BASELINE.md).

    python tools/check_daycare_eggs.py [output-dir]
"""
import json
import random
import struct
import subprocess
import sys
from pathlib import Path

from unicorn import UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_PC

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT))
from gen3_cpu import Gen3Cpu, MON_BUFFER, SAVEBLOCK2_BUFFER, PARTY_MON_SIZE  # noqa: E402
from cpu_sweep import patch_in_memory, comparable  # noqa: E402
from rom_paths import find_rom  # noqa: E402

# game, ROM, SetInitialEggData, _TriggerPendingDaycareEgg (Emerald), &gMain (Emerald), egg species
CASES = [
    ('firered', 'Fire Red', 0x08046208, None, None, 1),        # Bulbasaur
    ('leafgreen', 'Leaf Green', 0x0804621C, None, None, 1),
    ('ruby', 'Ruby', 0x0804211C, None, None, 280),               # Torchic
    ('sapphire', 'Sapphire', 0x0804211C, None, None, 280),
    ('emerald', 'Emerald', 0x08070A0C, 0x08070114, 0x030022C0, 280),
]
DAYCARE = 0x0203C000
OFFSPRING_PID = 0x118
DAYCARE_MON_SIZE = 0x8C
ITEM_EVERSTONE = 195
OT_NAME = bytes([0xCC, 0xBF, 0xBE, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF])
LCG_MUL, LCG_ADD = 0x41C64E6D, 0x6073
ORDERS = ['GAEM', 'GAME', 'GEAM', 'GEMA', 'GMAE', 'GMEA', 'AGEM', 'AGME', 'AEGM', 'AEMG', 'AMGE', 'AMEG',
          'EGAM', 'EGMA', 'EAGM', 'EAMG', 'EMGA', 'EMAG', 'MGAE', 'MGEA', 'MAGE', 'MAEG', 'MEGA', 'MEAG']
out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'artifacts' / Path(__file__).stem
out_dir.mkdir(parents=True, exist_ok=True)


def trainer_ids(pick: random.Random) -> tuple[int, int]:
    """A real trainer ID pair (from a Ruby save made in play). PKHeX 26.12 checks
    that Ruby/Sapphire IDs come from the game's own ID generation, which made-up
    pairs fail; FireRed/LeafGreen and Emerald accept them too."""
    return 47454, 9243


def give_item(box: bytes, item: int) -> bytes:
    """Set a box Pokemon's held item (Growth substructure) and fix the checksum."""
    pid, otid = struct.unpack_from('<II', box)
    key = pid ^ otid
    words = [struct.unpack_from('<I', box, 32 + 4 * i)[0] ^ key for i in range(12)]
    plain = bytearray(struct.pack('<12I', *words))
    g = ORDERS[pid % 24].index('G') * 12
    struct.pack_into('<H', plain, g + 2, item)
    checksum = sum(struct.unpack('<24H', plain)) & 0xFFFF
    out = bytearray(box)
    struct.pack_into('<H', out, 28, checksum)
    for i in range(12):
        struct.pack_into('<I', out, 32 + 4 * i, struct.unpack_from('<I', plain, 4 * i)[0] ^ key)
    return bytes(out)


def setup(cpu, seed, tid, sid, low=None, vblank=None, everstone_parent=None, main=None):
    cpu.reset_ram()
    cpu.set_trainer_id(tid, sid)
    cpu.write(cpu.sym.save_block2_static or SAVEBLOCK2_BUFFER, OT_NAME)
    if everstone_parent is not None:
        cpu.write(DAYCARE, give_item(everstone_parent, ITEM_EVERSTONE))
    if low is not None:
        cpu.write(DAYCARE + OFFSPRING_PID, struct.pack('<H', low))
    if main is not None:
        cpu.write(main + 0x24, struct.pack('<H', vblank))         # gMain.vblankCounter2
    cpu.write_u32(cpu.sym.rng_value, seed)


def committed_state(cpu, func, args):
    """Run func; return the last gRngValue written by code other than Random()."""
    lo, hi = cpu.sym.random, cpu.sym.random + 0x20
    writes = []

    def on_write(uc, _access, _addr, _size, value, _data):
        if not lo <= uc.reg_read(UC_ARM_REG_PC) < hi:
            writes.append(value & 0xFFFFFFFF)
    hook = cpu.uc.hook_add(UC_HOOK_MEM_WRITE, on_write, begin=cpu.sym.rng_value, end=cpu.sym.rng_value + 3)
    try:
        cpu.call(func, args, max_instructions=400_000_000)
    finally:
        cpu.uc.hook_del(hook)
    return writes[-1] if writes else None


def make_egg(cpu, case, seed, tid, sid, low, vblank, everstone_parent):
    game, _, set_initial, trigger, main, species = case
    setup(cpu, seed, tid, sid, None if trigger else low, vblank, everstone_parent, main)
    commit = None
    if trigger:
        commit = committed_state(cpu, trigger, [DAYCARE])
        after_trigger = cpu.read_u32(cpu.sym.rng_value)
        pid = cpu.read_u32(DAYCARE + OFFSPRING_PID)
        cpu.call(set_initial, [MON_BUFFER, species, DAYCARE])
        return cpu._read_mon(MON_BUFFER, None), commit, (pid, after_trigger)
    commit = committed_state(cpu, set_initial, [MON_BUFFER, species, DAYCARE])
    return cpu._read_mon(MON_BUFFER, None), commit, None


for case in CASES:
    game, rom_name = case[0], case[1]
    clean = find_rom(rom_name).read_bytes()
    vanilla = Gen3Cpu(clean)
    variants = [('', None)]
    if case[3]:
        parent = vanilla.create_mon(seed=1, species=280, level=20, tid=1, sid=2).raw[:80]
        variants.append((' Everstone parent', parent))
    for label, parent in variants:
        for odds, n in ((64, 1500 if not parent else 600), (1, 40)):
            patched_rom, _, _ = patch_in_memory(clean, odds, 'auto')
            patched = Gen3Cpu(patched_rom, vanilla.sym, base_rom=clean)
            pick = random.Random(odds * 7 + len(label))
            bad = shiny = saved = 0
            for _ in range(n):
                seed = pick.getrandbits(32)
                tid, sid = trainer_ids(pick)
                low, vblank = pick.randrange(1, 0xFFFF), pick.getrandbits(16)
                egg, commit, trig = make_egg(patched, case, seed, tid, sid, low, vblank, parent)
                if commit is None:
                    bad += 1
                    continue
                ref, _, ref_trig = make_egg(vanilla, case, commit, tid, sid, low, vblank, parent)
                if comparable(ref.raw) != comparable(egg.raw) or ref.rng_after != egg.rng_after or ref_trig != trig:
                    bad += 1
                shiny += egg.is_shiny
                if egg.is_shiny and odds == 1 and saved < 3:
                    saved += 1
                    f = out_dir / f'{game}_daycare_egg{label.strip().replace(" ", "_").lower()}_{saved}.pk3'
                    f.write_bytes(egg.raw[:PARTY_MON_SIZE])
            print(f'{game:9s}{label} 1/{odds:<3d} eggs {n}, shiny {shiny}, mismatches vs vanilla at the committed state {bad}')
    for f in sorted(out_dir.glob(f'{game}_daycare_egg*.pk3')):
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
