#!/usr/bin/env python3
"""Wild shiny rate on a real emulator (mGBA), with real interrupts and timing.

A test copy of a patched ROM (FireRed rev 0, Ruby rev 2 or Emerald) runs one
grass encounter (Route 1 / Route 101)
per frame from the main loop (CallCallbacks replaced), starting at a rotating
scanline, and counts shinies in EWRAM; the counters are read through mGBA's
GDB stub. Encounters come back to back, so the RNG barely moves between them:
the hardest case for a search that must give each encounter its own odds.

Needs mGBA 0.10 (Qt build, for its GDB stub) in tools/mGBA-0.10.5-win64.

    python tools/mgba_wild_check.py <patched ROM> <seconds> [label] [noirq]
"""
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import shiny_patcher as sp  # noqa: E402

MGBA = ROOT / 'tools/mGBA-0.10.5-win64/mGBA.exe'
# game code: CallCallbacks, TryGenerateWildMon, grass table, gEnemyParty, gRngValue,
# gSaveBlock2Ptr (None where save block 2 is static)
GAMES = {
    'BPRE': (0x000510, 0x082AEC, 0x083C8E90, 0x0202402C, 0x03005000, 0x0300500C),
    'AXVE': (0x0003A8, 0x084ED0, 0x0839C528, 0x030045C0, 0x03004818, None),
    'AXPE': (0x0003A8, 0x084ED0, 0x0839C370, 0x030045C0, 0x03004818, None),
    'BPEE': (0x00051C, 0x0B4F4C, 0x08550814, 0x02024744, 0x03005D80, 0x03005D90),
}
SCRATCH = 0x0203FF00          # [0] encounters, [4] shiny, [8] scanline, [12] magic
STEP = 37                     # scanlines between encounters (coprime with 160)

rom_path, seconds = Path(sys.argv[1]), float(sys.argv[2])
label = sys.argv[3] if len(sys.argv) > 3 else rom_path.name
no_irq = len(sys.argv) > 4 and sys.argv[4] == 'noirq'
data = bytearray(rom_path.read_bytes())
CALL_CALLBACKS, TRY_GENERATE, ROUTE1, ENEMY, RNG, SB2_PTR = GAMES[bytes(data[0xAC:0xB0]).decode()]
cave = sp.find_free_space(data, 0x100)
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
a.ldr_lit(0, 'table', ROUTE1)
a.hw(0x2100, 0x2200)                               # area 0, flags 0
a.ldr_lit(3, 'try', (0x08000000 + TRY_GENERATE) | 1)
a.bl_label('call_r3')
if no_irq:
    a.ldr_lit(1, 'ime', 0x04000208)
    a.hw(0x2001, 0x8008)                           # IME = 1
a.ldr_lit(1, 'enemy', ENEMY)
a.hw(0x6125, 0x680A, 0x6162, 0x684B, 0x61A3)       # [16] = seed, [20] = pid, [24] = otid
a.hw(0x680A, 0x684B, 0x405A, 0x0C13, 0x0412, 0x0C12, 0x405A)   # r2 = shiny value
a.hw(0x6820, 0x3001, 0x6020)                       # encounters++
a.hw(0x2A07); a.b_cond(0x8, 'not')                 # bhi
a.hw(0x6860, 0x3001, 0x6060)                       # shiny++
a.label('not')
a.ldr_lit(0, 'magic', 0x4B495241)
a.hw(0x60E0)
a.hw(0xBCF0, 0xBC01, 0x4700)
a.label('call_r3')
a.hw(0x4718)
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
    raw = g.read(SCRATCH, 16)
    enc, shiny, line, magic = (int.from_bytes(raw[i:i + 4], 'little') for i in range(0, 16, 4))
    if '--where' in sys.argv:
        print(f'scratch scanline value {line} (valid 0-227), magic ok {magic == 0x4B495241}')
    print(f'{label}: encounters {enc}, shiny {shiny} ({100 * shiny / max(enc, 1):.1f}%), routine ran: {magic == 0x4B495241}')
finally:
    proc.kill()
