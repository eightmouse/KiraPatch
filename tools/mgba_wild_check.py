#!/usr/bin/env python3
"""Wild shiny rate on a real emulator (mGBA), with real interrupts and timing.

A test copy of a patched FireRed (USA rev 0) runs one Route 1 grass encounter
per frame from the main loop (CallCallbacks replaced), starting at a rotating
scanline, and counts shinies in EWRAM; the counters are read through mGBA's
GDB stub. Encounters come back to back, so the RNG barely moves between them:
the hardest case for a search that must give each encounter its own odds.

Needs mGBA 0.10 (Qt build, for its GDB stub) in tools/mGBA-0.10.5-win64.

    python tools/mgba_wild_check.py <patched FireRed> <seconds> [label] [noirq]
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
CALL_CALLBACKS = 0x000510
TRY_GENERATE = 0x082AEC
ROUTE1 = 0x083C8E90
ENEMY = 0x0202402C
SCRATCH = 0x0203FF00          # [0] encounters, [4] shiny, [8] scanline, [12] magic
STEP = 37                     # scanlines between encounters (coprime with 228)

rom_path, seconds = Path(sys.argv[1]), float(sys.argv[2])
label = sys.argv[3] if len(sys.argv) > 3 else rom_path.name
no_irq = len(sys.argv) > 4 and sys.argv[4] == 'noirq'
data = bytearray(rom_path.read_bytes())
cave = sp.find_free_space(data, 0x100)
a = sp.ThumbAsm(cave)
a.hw(0xB5F0)                                       # push {r4-r7,lr}
a.ldr_lit(4, 'scratch', SCRATCH)
a.hw(0x68A0, 0x3000 | STEP, 0x28E4)                # r0 = scanline + STEP; cmp #228
a.b_cond(0x3, 'lt')                                # blo
a.hw(0x38E4)                                       # subs r0,#228
a.label('lt')
a.hw(0x60A0)                                       # store
a.ldr_lit(1, 'vcount', 0x04000006)
a.label('wait')
a.hw(0x880A, 0x4282); a.b_cond(0x1, 'wait')        # ldrh r2,[r1]; cmp r2,r0; bne
if no_irq:
    a.ldr_lit(1, 'ime', 0x04000208)
    a.hw(0x2000, 0x8008)                           # IME = 0
a.ldr_lit(0, 'rngv', 0x03005000)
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
    sb1, sb2 = (int.from_bytes(g.read(a, 4), 'little') for a in (0x03005008, 0x0300500C))
    print(f'gSaveBlock1Ptr 0x{sb1:08X} gSaveBlock2Ptr 0x{sb2:08X}')
    extra = g.read(SCRATCH + 16, 12)
    seed, pid, otid = (int.from_bytes(extra[i:i + 4], 'little') for i in range(0, 12, 4))
    print(f'last encounter: seed 0x{seed:08X} pid 0x{pid:08X} otid 0x{otid:08X}')
    raw = g.read(SCRATCH, 16)
    enc, shiny, line, magic = (int.from_bytes(raw[i:i + 4], 'little') for i in range(0, 16, 4))
    print(f'{label}: encounters {enc}, shiny {shiny} ({100 * shiny / max(enc, 1):.1f}%), routine ran: {magic == 0x4B495241}')
finally:
    proc.kill()
