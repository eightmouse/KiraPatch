#!/usr/bin/env python3
"""Wild shiny rate on mGBA from a real Emerald save, standing in grass.

A test copy of a patched Emerald ROM boots with the save next to it. In the
copy only:
- ReadKeys reads a RAM word instead of REG_KEYINPUT (active high, so 0 at boot
  means no keys held); the script presses A through mGBA's GDB stub to go from
  the title screen to Continue and into the game;
- CallCallbacks is replaced by a wrapper that runs the game's callbacks as
  usual until a flag is set, then instead runs one wild encounter per frame
  from the grass of the current map (the game's own GetCurrentMapWildMonHeader),
  starting at a rotating scanline, with the save's real party, trainer IDs and
  state, and counts shinies.

    python tools/mgba_save_check.py <patched Emerald ROM> <save> <seconds> [label]
"""
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import shiny_patcher as sp  # noqa: E402

MGBA = ROOT / 'tools/mGBA-0.10.5-win64/mGBA.exe'
CALL_CALLBACKS = 0x00051C
READ_KEYS_LITERAL = 0x000620   # &REG_KEYINPUT, used only by ReadKeys
READ_KEYS_EOR = 0x0005F0       # eors r3,r1 (keys = 0x3FF ^ raw)
G_MAIN = 0x030022C0
TRY_GENERATE = 0x0B4F4C
HEADER_FN = 0x0B4CF8           # GetCurrentMapWildMonHeader
HEADERS = 0x08552D48           # gWildMonHeaders (landMonsInfo at +4, 20 bytes each)
ENEMY = 0x02024744
SB2_PTR = 0x03005D90
KEYS = 0x0203FFF4
SCRATCH = 0x0203FF00           # [0] encounters [4] shiny [8] scanline [12] active [16] header index [20] calls [24] blocked
STEP = 37

rom_path, save_path, seconds = Path(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3])
label = sys.argv[4] if len(sys.argv) > 4 else 'emerald_save'
data = bytearray(rom_path.read_bytes())
if bytes(data[0xAC:0xB0]) != b'BPEE':
    raise SystemExit('Emerald only')
if data[READ_KEYS_LITERAL:READ_KEYS_LITERAL + 4] != (0x04000130).to_bytes(4, 'little') or \
        sp.read_halfword(data, READ_KEYS_EOR) != 0x404B:
    raise SystemExit('unexpected ReadKeys code')
data[READ_KEYS_LITERAL:READ_KEYS_LITERAL + 4] = KEYS.to_bytes(4, 'little')
data[READ_KEYS_EOR:READ_KEYS_EOR + 2] = (0x1C0B).to_bytes(2, 'little')   # adds r3,r1,#0

cave = sp.find_free_space(data, 0x200)
a = sp.ThumbAsm(cave)
fn = lambda off: (0x08000000 + off) | 1
a.hw(0xB5F0)                                       # push {r4-r7,lr}
a.ldr_lit(4, 'scratch', SCRATCH)
a.hw(0x68E0, 0x2800); a.b_cond(0x1, 'active')      # [12] set?
# Not active: what CallCallbacks does.
a.ldr_lit(4, 'gmain', G_MAIN)
a.hw(0x6820, 0x2800); a.b_cond(0x0, 'no_cb1')
a.bl_label('call_r0')
a.label('no_cb1')
a.hw(0x6860, 0x2800); a.b_cond(0x0, 'out')
a.bl_label('call_r0')
a.b('out')
a.label('active')
a.hw(0x6960, 0x3001, 0x6160)                       # calls++
a.hw(0x68A0, 0x3000 | STEP, 0x28A0)                # next scanline, 0-159
a.b_cond(0x3, 'lt')
a.hw(0x38A0)
a.label('lt')
a.hw(0x60A0)
a.ldr_lit(1, 'vcount', 0x04000006)
a.label('wait')
a.hw(0x880A, 0x4282); a.b_cond(0x1, 'wait')
a.ldr_lit(0, 'hdr', fn(HEADER_FN))
a.bl_label('call_r0')                              # r0 = header index
a.hw(0x0400, 0x0C00, 0x6120)                       # u16; [16] = index
a.hw(0x0081, 0x1809, 0x0089)                       # r1 = index * 20
a.ldr_lit(2, 'land', HEADERS + 4)
a.hw(0x1889, 0x6808)                               # r0 = landMonsInfo
a.hw(0x2800); a.b_cond(0x0, 'out')
a.hw(0x2100, 0x2203)                               # land, flags = repel | Keen Eye checks (as walking)
a.ldr_lit(3, 'try', fn(TRY_GENERATE))
a.bl_label('call_r3')
a.hw(0x2800); a.b_cond(0x1, 'encountered')
a.hw(0x69A0, 0x3001, 0x61A0)                       # blocked++ (repel / Keen Eye)
a.b('out')
a.label('encountered')
a.ldr_lit(1, 'enemy', ENEMY)
a.hw(0x680A, 0x684B, 0x405A, 0x0C13, 0x0412, 0x0C12, 0x405A)
a.hw(0x6820, 0x3001, 0x6020)                       # encounters++
a.hw(0x2A07); a.b_cond(0x8, 'out')
a.hw(0x6860, 0x3001, 0x6060)                       # shiny++
a.label('out')
a.hw(0xBCF0, 0xBC01, 0x4700)
a.label('call_r0')
a.hw(0x4700)
a.label('call_r3')
a.hw(0x4718)
a.flush_pool()
code = a.finish()
data[cave:cave + len(code)] = code
data[CALL_CALLBACKS:CALL_CALLBACKS + 8] = sp._entry_patch(CALL_CALLBACKS, cave)

work = ROOT / 'artifacts' / 'mgba_save_check'
work.mkdir(parents=True, exist_ok=True)
test_rom = work / f'{label}.gba'
test_rom.write_bytes(data)
shutil.copyfile(save_path, test_rom.with_suffix('.sav'))


class Gdb:
    def __init__(self, port=2345):
        for _ in range(50):
            try:
                self.s = socket.create_connection(('127.0.0.1', port), timeout=5)
                return
            except OSError:
                time.sleep(0.2)
        raise SystemExit('no GDB stub')

    def send(self, body):
        self.s.sendall(f'${body}#{sum(body.encode()) % 256:02x}'.encode())
        return self.recv()

    def recv(self):
        buf = b''
        while True:
            buf += self.s.recv(65536)
            i = buf.find(b'$'); j = buf.find(b'#', i + 1)
            if i >= 0 and j >= 0 and len(buf) >= j + 3:
                self.s.sendall(b'+')
                return buf[i + 1:j].decode(errors='replace')

    def read(self, addr, n):
        return bytes.fromhex(self.send(f'm{addr:x},{n:x}'))

    def write(self, addr, raw):
        return self.send(f'M{addr:x},{len(raw):x}:{raw.hex()}')

    def cont(self):
        self.s.sendall(f'$c#{ord("c"):02x}'.encode())

    def halt(self):
        self.s.sendall(b'\x03')
        return self.recv()


def word(g, addr):
    return int.from_bytes(g.read(addr, 4), 'little')


proc = subprocess.Popen([str(MGBA), '-g', str(test_rom)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    g = Gdb()
    g.cont()
    time.sleep(6)                                  # intro
    for _ in range(14):                            # A through title, menu, Continue
        g.halt(); g.write(KEYS, (1).to_bytes(2, 'little')); g.cont(); time.sleep(0.15)
        g.halt(); g.write(KEYS, (0).to_bytes(2, 'little')); g.cont(); time.sleep(0.85)
    time.sleep(3)
    g.halt()
    sb2 = word(g, SB2_PTR)
    ids = g.read(sb2 + 10, 4)
    tid, sid = int.from_bytes(ids[:2], 'little'), int.from_bytes(ids[2:], 'little')
    cb2 = word(g, G_MAIN + 4)
    print(f'loaded: trainer IDs {tid}/{sid}, callback2 0x{cb2:08X}')
    g.write(SCRATCH + 12, (1).to_bytes(4, 'little'))
    g.cont()
    time.sleep(seconds)
    g.halt()
    enc, shiny, _, _, header, calls, blocked = (word(g, SCRATCH + i) for i in range(0, 28, 4))
    print(f'routine ran {calls} times, {blocked} blocked')
    print(f'{label}: map header {header}, encounters {enc}, shiny {shiny} '
          f'(1 in {enc / max(shiny, 1):.1f}); trainer IDs {tid}/{sid} (TID^SID 0x{tid ^ sid:04X})')
finally:
    proc.kill()
