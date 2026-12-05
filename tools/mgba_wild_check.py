#!/usr/bin/env python3
"""Wild shiny rate on a real emulator (mGBA), with real interrupts and timing.

A test copy of a patched ROM (FireRed rev 0, Ruby rev 2 or Emerald) runs one
grass encounter (Route 1 / Route 101)
per frame from the main loop (CallCallbacks replaced), starting at a rotating
scanline, and counts shinies in EWRAM; the counters are read through mGBA's
GDB stub. Encounters come back to back, so the RNG barely moves between them:
the hardest case for a search that must give each encounter its own odds.

Needs mGBA 0.10 (Qt build, for its GDB stub) in tools/mGBA-0.10.5-win64.

    python tools/mgba_wild_check.py <patched ROM> <seconds> [label] [noirq] [createmon|egg]

createmon runs CreateMon (starters, gifts) instead; egg runs the daycare egg code
(SetInitialEggData in RS/FRLG, _TriggerPendingDaycareEgg in Emerald).
"""
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools'))
import shiny_patcher as sp  # noqa: E402
from gen3_cpu import SYMBOLS  # noqa: E402

MGBA = ROOT / 'tools/mGBA-0.10.5-win64/mGBA.exe'
# game code: CallCallbacks, TryGenerateWildMon, grass table, gEnemyParty, gRngValue,
# gSaveBlock2Ptr (None where save block 2 is static)
GAMES = {
    'BPRE': (0x000510, 0x082AEC, 0x083C8E90, 0x0202402C, 0x03005000, 0x0300500C),
    'AXVE': (0x0003A8, 0x084ED0, 0x0839C528, 0x030045C0, 0x03004818, None),
    'AXPE': (0x0003A8, 0x084ED0, 0x0839C370, 0x030045C0, 0x03004818, None),
    'BPEE': (0x00051C, 0x0B4F4C, 0x08550814, 0x02024744, 0x03005D80, 0x03005D90),
}
# CreateMon, SetInitialEggData (RS/FRLG) or _TriggerPendingDaycareEgg (Emerald)
OTHER = {
    'BPRE': (0x03DA54, 0x046208, False),
    'AXVE': (0x03A798, 0x04211C, False),
    'AXPE': (0x03A798, 0x04211C, False),
    'BPEE': (0x067B4C, 0x070114, True),
}
# save block 1 (pointer or static address), is it a pointer, (map group, map number) of the grass route
LOCATION = {
    'BPRE': (0x03005008, True, (3, 19)),      # Route 1
    'BPGE': (0x03005008, True, (3, 19)),
    'AXVE': (0x02025734, False, (0, 16)),     # Route 101
    'AXPE': (0x02025734, False, (0, 16)),
    'BPEE': (0x03005D8C, True, (0, 16)),
}
DUMP = 0x0203F000             # with 'dump': the last DUMP_SLOTS Pokemon, 100 bytes each
DUMP_SLOTS = 24
SEEDS = DUMP + DUMP_SLOTS * 100   # gRngValue before each dumped encounter
DAYCARE = 0x0203FA00          # a zeroed daycare for the egg mode (no Everstone)
SCRATCH = 0x0203FF00          # [0] encounters, [4] shiny, [8] scanline, [12] magic
STEP = 37                     # scanlines between encounters (coprime with 160)

rom_path, seconds = Path(sys.argv[1]), float(sys.argv[2])
label = sys.argv[3] if len(sys.argv) > 3 else rom_path.name
no_irq = 'noirq' in sys.argv[4:]
mode = next((m for m in ('createmon', 'egg') if m in sys.argv[4:]), 'wild')
dump = 'dump' in sys.argv[4:]
# The test boots without a save, so the trainer IDs are 0, an unusual case (both
# zero: the rate comes out a little low). Give the test trainer ordinary IDs.
TRAINER_IDS = (0x5A3C, 0xC1E7)
SB2_STATIC = {'AXVE': 0x02024EA4, 'AXPE': 0x02024EA4}
data = bytearray(rom_path.read_bytes())
# Which clean revision the patched ROM was made from: base=<CRC32>, or the
# verified revision of its game. Addresses come from the harness's tables.
GAME_CODE = bytes(data[0xAC:0xB0]).decode()
DEFAULT_BASE = {'BPRE': 0xDD88761C, 'BPGE': 0xDAFFECEC, 'AXVE': 0xAEAC73E6, 'AXPE': 0x9CC4410E, 'BPEE': 0x1F1C08FB}
BASE = next((int(t[5:], 16) for t in sys.argv[4:] if t.startswith('base=')), DEFAULT_BASE[GAME_CODE])
SYM = SYMBOLS[BASE]


def find_call_callbacks(rom: bytearray) -> int:
    """CallCallbacks: ldr r4,=gMain; ldr r0,[r4]; cmp r0,#0; beq; bl; ldr r0,[r4,#4]; cmp r0,#0."""
    hw = lambda o: int.from_bytes(rom[o:o + 2], 'little')
    for o in range(0, 0x3000, 2):
        if hw(o) == 0x6820 and hw(o + 2) == 0x2800 and hw(o + 4) & 0xFF00 == 0xD000 and hw(o + 10) == 0x6860:
            while hw(o) & 0xFF00 != 0xB500:
                o -= 2
            return o
    raise SystemExit('CallCallbacks not found')


CALL_CALLBACKS = find_call_callbacks(data)
TRY_GENERATE = SYM.try_generate_wild - 0x08000000
ROUTE1, ENEMY, RNG, SB2_PTR = SYM.sample_land_info, SYM.enemy_party, SYM.rng_value, SYM.save_block2_ptr
CREATE_MON = SYM.create_mon - 0x08000000
_, EGG_FN, EGG_IS_TRIGGER = OTHER.get(GAME_CODE, (0, 0, False))   # egg mode: verified revisions only
cave = sp.find_free_space(data, 0x140)
a = sp.ThumbAsm(cave)
a.hw(0xB5F0)                                       # push {r4-r7,lr}
a.ldr_lit(4, 'scratch', SCRATCH)
a.hw(0x68A0, 0x3000 | STEP, 0x28A0)                # r0 = scanline + STEP; cmp #160
a.b_cond(0x3, 'lt')                                # blo
a.hw(0x38A0)                                       # subs r0,#160 (stay outside VBlank, where
                                                   # the interrupt handler may hide a scanline)
a.label('lt')
a.hw(0x60A0)                                       # store
a.ldr_lit(1, 'vcount', 0x04000006)
a.label('wait')
a.hw(0x880A, 0x4282); a.b_cond(0x1, 'wait')        # ldrh r2,[r1]; cmp r2,r0; bne
if no_irq:
    a.ldr_lit(1, 'ime', 0x04000208)
    a.hw(0x2000, 0x8008)                           # IME = 0
a.ldr_lit(0, 'rngv', RNG)
a.hw(0x6805)                                       # r5 = gRngValue before
result = ENEMY                                     # where the PID and OT ID end up
code_id = bytes(data[0xAC:0xB0]).decode()
a.ldr_lit(0, 'sb2', SB2_PTR or SB2_STATIC[code_id])
if SB2_PTR:
    a.hw(0x6800)                                   # ldr r0,[r0]
a.ldr_lit(1, 'ids', TRAINER_IDS[0] | TRAINER_IDS[1] << 16)
a.hw(0x8141, 0x0C09, 0x8181)                       # strh r1,[r0,#10] (TID); r1 >>= 16; strh r1,[r0,#12] (SID)
if dump:                                           # stand on the route, so met locations are real
    sb1, indirect, (group, num) = LOCATION[bytes(data[0xAC:0xB0]).decode()]
    a.ldr_lit(0, 'sb1', sb1)
    if indirect:
        a.hw(0x6800)
    a.hw(0x2100 | group, 0x7101, 0x2100 | num, 0x7141)     # location.mapGroup / mapNum
if mode == 'wild':
    a.ldr_lit(0, 'table', ROUTE1)
    a.hw(0x2100, 0x2200)                           # area 0, flags 0
    a.ldr_lit(3, 'try', (0x08000000 + TRY_GENERATE) | 1)
    a.bl_label('call_r3')
elif mode == 'createmon':                          # a starter/gift: CreateMon(mon, 1, 5, random IVs, ...)
    a.hw(0xB084, 0x2000, 0x9000, 0x9001, 0x9002, 0x9003)   # sub sp,#16; stack args = 0
    a.ldr_lit(0, 'mon', ENEMY)
    a.hw(0x2101, 0x2205, 0x2320)                   # species 1, level 5, USE_RANDOM_IVS
    a.ldr_lit(6, 'createmon', (0x08000000 + CREATE_MON) | 1)
    a.bl_label('call_r6')
    a.hw(0xB004)                                   # add sp,#16
elif not EGG_IS_TRIGGER:                           # RS/FRLG pickup: SetInitialEggData(mon, 1, daycare)
    a.ldr_lit(2, 'daycare', DAYCARE)
    a.ldr_lit(1, 'low', 0x1234)
    a.hw(0x208C, 0x0040, 0x5211)                   # daycare->offspringPersonality (low half) = 0x1234
    a.ldr_lit(0, 'mon', ENEMY)
    a.hw(0x2101)
    a.ldr_lit(6, 'egg', (0x08000000 + EGG_FN) | 1)
    a.bl_label('call_r6')
else:                                              # Emerald: _TriggerPendingDaycareEgg(daycare)
    a.ldr_lit(0, 'daycare', DAYCARE)
    a.ldr_lit(6, 'egg', (0x08000000 + EGG_FN) | 1)
    a.bl_label('call_r6')
    result = DAYCARE + 0x118                       # PID; the word after it stays 0 (OT ID 0 at boot)
if no_irq:
    a.ldr_lit(1, 'ime', 0x04000208)
    a.hw(0x2001, 0x8008)                           # IME = 1
a.ldr_lit(1, 'enemy', result)
a.hw(0x6125, 0x680A, 0x6162, 0x684B, 0x61A3)       # [16] = seed, [20] = pid, [24] = otid
a.hw(0x680A, 0x684B, 0x405A, 0x0C13, 0x0412, 0x0C12, 0x405A)   # r2 = shiny value
a.hw(0x6820, 0x3001, 0x6020)                       # encounters++
if dump:                                           # copy gEnemyParty[0] into the ring
    a.hw(0x6B20)                                   # r0 = [scratch+48] (slot)
    a.ldr_lit(3, 'seeds', SEEDS)
    a.hw(0x0081, 0x18C9, 0x600D)                   # seeds[slot] = r5 (gRngValue before)
    a.hw(0x2264, 0x4342)                           # r2 = slot * 100
    a.ldr_lit(3, 'dump', DUMP)
    a.hw(0x189B)                                   # r3 = dump + slot * 100
    a.hw(0x3001, 0x2800 | DUMP_SLOTS)
    a.b_cond(0x3, 'slot_ok')
    a.hw(0x2000)
    a.label('slot_ok')
    a.hw(0x6320)                                   # [scratch+48] = next slot
    a.ldr_lit(1, 'enemy2', ENEMY)
    a.hw(0x2219)                                   # 25 words
    a.label('copy')
    a.hw(0xC901, 0xC301, 0x3A01); a.b_cond(0x1, 'copy')    # ldmia r1!,{r0}; stmia r3!,{r0}
    a.ldr_lit(1, 'enemy', result)
    a.hw(0x680A, 0x684B, 0x405A, 0x0C13, 0x0412, 0x0C12, 0x405A)   # recompute r2 = shiny value
a.hw(0x2A07); a.b_cond(0x8, 'not')                 # bhi
a.hw(0x6860, 0x3001, 0x6060)                       # shiny++
a.label('not')
a.ldr_lit(0, 'magic', 0x4B495241)
a.hw(0x60E0)
a.hw(0xBCF0, 0xBC01, 0x4700)
a.label('call_r3')
a.hw(0x4718)
a.label('call_r6')
a.hw(0x4730)                                       # bx r6
a.flush_pool()
code = a.finish()
data[cave:cave + len(code)] = code
data[CALL_CALLBACKS:CALL_CALLBACKS + 8] = sp._entry_patch(CALL_CALLBACKS, cave)
work = ROOT / 'artifacts' / 'mgba_wild_check'
work.mkdir(parents=True, exist_ok=True)
test_rom = work / f'{label}.gba'
test_rom.write_bytes(data)


class Gdb:
    def __init__(self, port=2345):
        for _ in range(50):
            try:
                self.s = socket.create_connection(('127.0.0.1', port), timeout=5)
                break
            except OSError:
                time.sleep(0.2)
        else:
            raise SystemExit('no GDB stub')

    def send(self, body: str) -> str:
        pkt = f'${body}#{sum(body.encode()) % 256:02x}'.encode()
        self.s.sendall(pkt)
        return self.recv()

    def recv(self) -> str:
        buf = b''
        while True:
            buf += self.s.recv(65536)
            i = buf.find(b'$')
            j = buf.find(b'#', i + 1)
            if i >= 0 and j >= 0 and len(buf) >= j + 3:
                self.s.sendall(b'+')
                return buf[i + 1:j].decode(errors='replace')

    def read(self, addr: int, n: int) -> bytes:
        return bytes.fromhex(self.send(f'm{addr:x},{n:x}'))

    def cont(self):
        self.s.sendall(f'$c#{ord("c"):02x}'.encode())

    def interrupt(self):
        self.s.sendall(b'\x03')
        return self.recv()


proc = subprocess.Popen([str(MGBA), '-g', str(test_rom)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    g = Gdb()
    g.cont()
    time.sleep(seconds)
    g.interrupt()
    if SB2_PTR:
        sb2 = int.from_bytes(g.read(SB2_PTR, 4), 'little')
        if not 0x02000000 <= sb2 < 0x02040000:
            print(f'gSaveBlock2Ptr is 0x{sb2:08X}: trainer ID would come from BIOS memory, result not valid')
    extra = g.read(SCRATCH + 16, 12)
    seed, pid, otid = (int.from_bytes(extra[i:i + 4], 'little') for i in range(0, 12, 4))
    print(f'last encounter: seed 0x{seed:08X} pid 0x{pid:08X} otid 0x{otid:08X}')
    regs = bytes.fromhex(g.send('g'))
    pc, lr, sp_ = (int.from_bytes(regs[i * 4:i * 4 + 4], 'little') for i in (15, 14, 13))
    if '--where' in sys.argv:
        print(f'stopped at pc 0x{pc:08X} lr 0x{lr:08X} sp 0x{sp_:08X}')
    if dump:
        mons = b''.join(g.read(DUMP + i * 100, 100) for i in range(DUMP_SLOTS))
        out = work / f'{label}_dump'
        out.mkdir(exist_ok=True)
        seeds = g.read(SEEDS, DUMP_SLOTS * 4)
        for i in range(DUMP_SLOTS):
            (out / f'mon_{i:02d}.pk3').write_bytes(mons[i * 100:(i + 1) * 100])
        (out / 'seeds.txt').write_text(' '.join(f'{int.from_bytes(seeds[i * 4:i * 4 + 4], "little"):08X}'
                                                for i in range(DUMP_SLOTS)))
        print(f'dumped {DUMP_SLOTS} Pokemon to {out}')
    raw = g.read(SCRATCH, 16)
    enc, shiny, line, magic = (int.from_bytes(raw[i:i + 4], 'little') for i in range(0, 16, 4))
    if '--where' in sys.argv:
        print(f'scratch scanline value {line} (valid 0-227), magic ok {magic == 0x4B495241}')
    print(f'{label}: encounters {enc}, shiny {shiny} ({100 * shiny / max(enc, 1):.1f}%), routine ran: {magic == 0x4B495241}')
finally:
    proc.kill()
