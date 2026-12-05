#!/usr/bin/env python3
"""Run retail Gen 3 Pokemon generation code directly on a CPU emulator.

Instead of playing the game, this loads a ROM into Unicorn, sets up the
little bit of RAM that CreateMon reads (RNG state and the trainer ID in
the save block), calls CreateMon at its real ROM address and reads the
100-byte Pokemon it writes back.

This is a CPU, not a GBA: no VBlank, no BIOS, no timing. It is meant for
checking what the generation code does for a given RNG seed, across many
seeds, quickly and deterministically.

Requires the pinned `unicorn` package (see requirements-tooling.txt).
"""
from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MODE_THUMB, Uc, UcError
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_PC,
    UC_ARM_REG_R3,
    UC_ARM_REG_SP,
)

from extract_gen3_party_from_state import decrypt_gen3_box_data

ROM_BASE = 0x08000000
EWRAM_BASE = 0x02000000
EWRAM_SIZE = 0x40000
IWRAM_BASE = 0x03000000
IWRAM_SIZE = 0x8000
IO_BASE = 0x04000000
IO_SIZE = 0x1000

STACK_TOP = 0x03007F00
RETURN_SENTINEL = 0x03007FF0  # never executed: emulation stops when PC reaches it
MON_BUFFER = 0x0203F000       # scratch EWRAM for the generated Pokemon
SAVEBLOCK2_BUFFER = 0x0203E000  # scratch EWRAM used as the save block 2 target
SAVEBLOCK1_BUFFER = 0x02030000  # scratch EWRAM used as the save block 1 target (zeroed)

PARTY_MON_SIZE = 100
USE_RANDOM_IVS = 32
OT_ID_PLAYER_ID = 0

LCG_MUL = 0x41C64E6D
LCG_ADD = 0x6073
MASK32 = 0xFFFFFFFF


def lcg_next(state: int) -> int:
    return (state * LCG_MUL + LCG_ADD) & MASK32


@dataclass(frozen=True)
class GameSymbols:
    """Addresses for one ROM revision. All are checked against the ROM on load."""
    name: str
    crc32: int
    create_mon: int
    create_box_mon: int
    random: int
    rng_value: int           # gRngValue (IWRAM)
    save_block2_ptr: int | None  # gSaveBlock2Ptr (FRLG/E); None where save block 2 is static
    save_block2_static: int | None = None  # gSaveBlock2 (RS)
    save_block1_ptr: int | None = None  # gSaveBlock1Ptr (FRLG/E): met location lookup reads it
    trainer_id_offset: int = 0x0A
    # Wild generation (FRLG so far): TryGenerateWildMon, GenerateFishingEncounter,
    # gEnemyParty, and a sample land table (WildPokemonInfo *) for sweeps.
    try_generate_wild: int | None = None
    generate_fishing: int | None = None
    enemy_party: int | None = None
    sample_land_info: int | None = None
    player_party: int | None = None       # gPlayerParty (repel checks read the lead)
    repel_var_offset: int = 0x1040        # VAR_REPEL_STEP_COUNT in save block 1 (FRLG)
    repel_var_address: int | None = None  # absolute address where save block 1 is static (RS)
    # Mass outbreaks (RS/E): SetUpMassOutbreakEncounter and where save block 1 keeps
    # outbreakPokemonSpecies (level at +4, moves at +8).
    outbreak_fn: int | None = None
    outbreak_species_offset: int | None = None
    save_block1_static: int | None = None
    # Feebas (RS/E): FishingWildEncounter, where it starts the battle (the harness
    # stops there), and GetFishingSpotId (the harness picks the spot).
    fishing_encounter: int | None = None
    fishing_encounter_end: int | None = None
    get_fishing_spot: int | None = None


# Derived from the ROM bytes and cross-checked against the pret decomp layout:
# CreateMon calls CreateBoxMon; CreateBoxMon calls Random twice for the PID;
# Random's literal pool holds gRngValue and the LCG constants; the
# OT_ID_PLAYER_ID branch loads gSaveBlock2Ptr and reads playerTrainerId at +0xA.
SYMBOLS: dict[int, GameSymbols] = {
    0xDD88761C: GameSymbols(
        name='firered_rev0',
        crc32=0xDD88761C,
        create_mon=0x0803DA54,
        create_box_mon=0x0803DAC4,
        random=0x08044EC8,
        rng_value=0x03005000,
        save_block2_ptr=0x0300500C,
        save_block1_ptr=0x03005008,
        try_generate_wild=0x08082AEC,
        generate_fishing=0x08082B64,
        enemy_party=0x0202402C,
        player_party=0x02024284,
        sample_land_info=0x083C8E90,  # Route 1
    ),
    0xDAFFECEC: GameSymbols(
        name='leafgreen_rev1',
        crc32=0xDAFFECEC,
        create_mon=0x0803DA68,
        create_box_mon=0x0803DAD8,
        random=0x08044EDC,
        rng_value=0x03005000,
        save_block2_ptr=0x0300500C,
        save_block1_ptr=0x03005008,
        try_generate_wild=0x08082AD4,
        generate_fishing=0x08082B4C,
        enemy_party=0x0202402C,
        player_party=0x02024284,
        sample_land_info=0x083C8D3C,  # Route 1
    ),
    0xAEAC73E6: GameSymbols(
        name='ruby_rev2',
        crc32=0xAEAC73E6,
        create_mon=0x0803A798,
        create_box_mon=0x0803A808,
        random=0x08040EA4,
        rng_value=0x03004818,
        save_block2_ptr=None,
        save_block2_static=0x02024EA4,
        try_generate_wild=0x08084ED0,
        generate_fishing=0x08084F38,
        enemy_party=0x030045C0,
        player_party=0x03004360,
        repel_var_address=0x02026AB6,  # gSaveBlock1.vars[VAR_REPEL_STEP_COUNT - 0x4000]
        sample_land_info=0x0839C528,  # Route 101
        outbreak_fn=0x08084F70,
        outbreak_species_offset=0x2AFC,
        save_block1_static=0x02025734,
        fishing_encounter=0x0808543C,
        fishing_encounter_end=0x0808548C,
        get_fishing_spot=0x080849A4,
    ),
    0x9CC4410E: GameSymbols(
        name='sapphire_rev2',
        crc32=0x9CC4410E,
        create_mon=0x0803A798,
        create_box_mon=0x0803A808,
        random=0x08040EA4,
        rng_value=0x03004818,
        save_block2_ptr=None,
        save_block2_static=0x02024EA4,
        try_generate_wild=0x08084ED0,
        generate_fishing=0x08084F38,
        enemy_party=0x030045C0,
        player_party=0x03004360,
        repel_var_address=0x02026AB6,  # gSaveBlock1.vars[VAR_REPEL_STEP_COUNT - 0x4000]
        sample_land_info=0x0839C370,  # Route 101
        outbreak_fn=0x08084F70,
        outbreak_species_offset=0x2AFC,
        save_block1_static=0x02025734,
        fishing_encounter=0x0808543C,
        fishing_encounter_end=0x0808548C,
        get_fishing_spot=0x080849A4,
    ),
    0x1F1C08FB: GameSymbols(
        name='emerald',
        crc32=0x1F1C08FB,
        create_mon=0x08067B4C,
        create_box_mon=0x08067BBC,
        random=0x0806F5CC,
        rng_value=0x03005D80,
        save_block2_ptr=0x03005D90,
        save_block1_ptr=0x03005D8C,
        try_generate_wild=0x080B4F4C,
        generate_fishing=0x080B5024,
        enemy_party=0x02024744,
        player_party=0x020244EC,
        repel_var_offset=0x13DE,  # vars[VAR_REPEL_STEP_COUNT - 0x4000] in save block 1
        sample_land_info=0x08550814,  # Route 101
        outbreak_fn=0x080B505C,
        outbreak_species_offset=0x2B90,
        fishing_encounter=0x080B5734,
        fishing_encounter_end=0x080B5784,
        get_fishing_spot=0x080B48C4,
    ),
    # Other revisions (3.2.0): derived from the ROM bytes with the patcher's own finders
    # (code), by searching the sibling revision's wild table contents (data), and with
    # RAM addresses checked against the code; all pass verify_symbols.
    0x84EE4776: GameSymbols(
        name='firered_rev1',
        crc32=0x84EE4776,
        create_mon=0x0803DA68,
        create_box_mon=0x0803DAD8,
        random=0x08044EDC,
        rng_value=0x03005000,
        save_block2_ptr=0x0300500C,
        save_block1_ptr=0x03005008,
        try_generate_wild=0x08082B00,
        generate_fishing=0x08082B78,
        enemy_party=0x0202402C,
        sample_land_info=0x083C8F00,
        player_party=0x02024284,
    ),
    0xD69C96CC: GameSymbols(
        name='leafgreen_rev0',
        crc32=0xD69C96CC,
        create_mon=0x0803DA54,
        create_box_mon=0x0803DAC4,
        random=0x08044EC8,
        rng_value=0x03005000,
        save_block2_ptr=0x0300500C,
        save_block1_ptr=0x03005008,
        try_generate_wild=0x08082AC0,
        generate_fishing=0x08082B38,
        enemy_party=0x0202402C,
        sample_land_info=0x083C8CCC,
        player_party=0x02024284,
    ),
    0xF0815EE7: GameSymbols(
        name='ruby_rev0',
        crc32=0xF0815EE7,
        create_mon=0x0803A798,
        create_box_mon=0x0803A808,
        random=0x08040E84,
        rng_value=0x03004818,
        save_block2_ptr=None,
        save_block2_static=0x02024EA4,
        try_generate_wild=0x08084EB0,
        generate_fishing=0x08084F18,
        enemy_party=0x030045C0,
        sample_land_info=0x0839C510,
        player_party=0x03004360,
        repel_var_address=0x02026AB6,
        outbreak_fn=0x08084F50,
        outbreak_species_offset=0x2AFC,
        save_block1_static=0x02025734,
        fishing_encounter=0x0808541C,
        fishing_encounter_end=0x0808546C,
        get_fishing_spot=0x08084984,
    ),
    0x61641576: GameSymbols(
        name='ruby_rev1',
        crc32=0x61641576,
        create_mon=0x0803A798,
        create_box_mon=0x0803A808,
        random=0x08040EA4,
        rng_value=0x03004818,
        save_block2_ptr=None,
        save_block2_static=0x02024EA4,
        try_generate_wild=0x08084ED0,
        generate_fishing=0x08084F38,
        enemy_party=0x030045C0,
        sample_land_info=0x0839C528,
        player_party=0x03004360,
        repel_var_address=0x02026AB6,
        outbreak_fn=0x08084F70,
        outbreak_species_offset=0x2AFC,
        save_block1_static=0x02025734,
        fishing_encounter=0x0808543C,
        fishing_encounter_end=0x0808548C,
        get_fishing_spot=0x080849A4,
    ),
    0x554DEDC4: GameSymbols(
        name='sapphire_rev0',
        crc32=0x554DEDC4,
        create_mon=0x0803A798,
        create_box_mon=0x0803A808,
        random=0x08040E84,
        rng_value=0x03004818,
        save_block2_ptr=None,
        save_block2_static=0x02024EA4,
        try_generate_wild=0x08084EB0,
        generate_fishing=0x08084F18,
        enemy_party=0x030045C0,
        sample_land_info=0x0839C358,
        player_party=0x03004360,
        repel_var_address=0x02026AB6,
        outbreak_fn=0x08084F50,
        outbreak_species_offset=0x2AFC,
        save_block1_static=0x02025734,
        fishing_encounter=0x0808541C,
        fishing_encounter_end=0x0808546C,
        get_fishing_spot=0x08084984,
    ),
    0xBAFEDAE5: GameSymbols(
        name='sapphire_rev1',
        crc32=0xBAFEDAE5,
        create_mon=0x0803A798,
        create_box_mon=0x0803A808,
        random=0x08040EA4,
        rng_value=0x03004818,
        save_block2_ptr=None,
        save_block2_static=0x02024EA4,
        try_generate_wild=0x08084ED0,
        generate_fishing=0x08084F38,
        enemy_party=0x030045C0,
        sample_land_info=0x0839C370,
        player_party=0x03004360,
        repel_var_address=0x02026AB6,
        outbreak_fn=0x08084F70,
        outbreak_species_offset=0x2AFC,
        save_block1_static=0x02025734,
        fishing_encounter=0x0808543C,
        fishing_encounter_end=0x0808548C,
        get_fishing_spot=0x080849A4,
    ),
}


@dataclass(frozen=True)
class GeneratedMon:
    raw: bytes            # 100-byte encrypted party struct as the game wrote it
    pid: int
    otid: int
    species: int
    iv_word: int          # ivs/egg/ability word from the misc substructure
    checksum_valid: bool
    rng_after: int
    instructions: int | None
    random_calls: int = 0     # how many times Random() ran during the call
    commit_state: int | None = None  # wild: RNG state the hook committed (see generate_wild)
    encounter: bool = True           # wild: TryGenerateWildMon returned TRUE

    @property
    def tid(self) -> int:
        return self.otid & 0xFFFF

    @property
    def sid(self) -> int:
        return self.otid >> 16

    @property
    def shiny_value(self) -> int:
        return (self.pid >> 16) ^ (self.pid & 0xFFFF) ^ self.tid ^ self.sid

    @property
    def is_shiny(self) -> bool:
        return self.shiny_value < 8

    @property
    def ivs30(self) -> int:
        return self.iv_word & 0x3FFFFFFF


def _thumb_bl_target(rom: bytes, offset: int) -> int:
    hi, lo = struct.unpack_from('<HH', rom, offset)
    if (hi & 0xF800) != 0xF000 or (lo & 0xF800) != 0xF800:
        raise ValueError(f'no Thumb BL at ROM offset 0x{offset:06X}')
    delta = ((hi & 0x7FF) << 12) | ((lo & 0x7FF) << 1)
    if delta & 0x400000:
        delta -= 0x800000
    return ROM_BASE + offset + 4 + delta


def verify_symbols(rom: bytes, sym: GameSymbols) -> None:
    """Fail loudly if the address table does not match this ROM."""
    crc = zlib.crc32(rom) & MASK32
    if crc != sym.crc32:
        raise ValueError(f'ROM CRC32 0x{crc:08X} does not match {sym.name} (0x{sym.crc32:08X})')

    def u32(addr: int) -> int:
        return struct.unpack_from('<I', rom, addr - ROM_BASE)[0]

    # Random: ldr r2,=gRngValue; ldr r1,[r2]; ldr r0,=MUL; muls; ldr r1,=ADD; adds; str
    # (Emerald then also increments a debug call counter before returning.)
    def literal(addr: int, rd: int) -> int:
        hw = struct.unpack_from('<H', rom, addr - ROM_BASE)[0]
        if (hw & 0xF800) != 0x4800 or ((hw >> 8) & 7) != rd:
            raise ValueError(f'{sym.name}: Random at 0x{sym.random:08X} does not look like retail Random')
        return u32(((addr + 4) & ~3) + ((hw & 0xFF) << 2))

    if (literal(sym.random, 2) != sym.rng_value or literal(sym.random + 4, 0) != LCG_MUL
            or literal(sym.random + 8, 1) != LCG_ADD):
        raise ValueError(f'{sym.name}: Random at 0x{sym.random:08X} does not reference gRngValue/LCG as expected')

    # CreateMon must call CreateBoxMon; CreateBoxMon must call Random.
    cm = sym.create_mon - ROM_BASE
    if not any(_safe_bl(rom, cm + i) == sym.create_box_mon for i in range(0, 0x80, 2)):
        raise ValueError(f'{sym.name}: CreateMon does not call CreateBoxMon')
    cbm = sym.create_box_mon - ROM_BASE
    if not any(_safe_bl(rom, cbm + i) == sym.random for i in range(0, 0x80, 2)):
        raise ValueError(f'{sym.name}: CreateBoxMon does not call Random')


def _safe_bl(rom: bytes, offset: int) -> int | None:
    try:
        return _thumb_bl_target(rom, offset)
    except ValueError:
        return None


class Gen3Cpu:
    """One emulator instance holding one ROM. Reuse it across many calls."""

    def __init__(self, rom: Path | str | bytes, symbols: GameSymbols | None = None, *,
                 base_rom: bytes | None = None, verify: bool = True):
        """Load a ROM.

        For a patched ROM, pass the clean ROM it was made from as `base_rom`:
        the address table is verified against the clean bytes (patching moves
        calls around, so the patched bytes would not pass the checks).
        """
        rom = rom if isinstance(rom, (bytes, bytearray)) else Path(rom).read_bytes()
        rom = bytes(rom)
        reference = bytes(base_rom) if base_rom is not None else rom
        crc = zlib.crc32(reference) & MASK32
        self.sym = symbols or SYMBOLS.get(crc)
        if self.sym is None:
            raise ValueError(f'no symbol table for ROM CRC32 0x{crc:08X}')
        if verify:
            verify_symbols(reference, self.sym)
        if len(rom) != len(reference):
            raise ValueError('patched ROM size differs from its base ROM')
        self.rom = rom
        self.patched = base_rom is not None

        uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        uc.mem_map(ROM_BASE, 0x02000000)  # ROM + mirrors window, read/exec
        uc.mem_write(ROM_BASE, rom)
        uc.mem_map(EWRAM_BASE, EWRAM_SIZE)
        uc.mem_map(IWRAM_BASE, IWRAM_SIZE)
        uc.mem_map(IO_BASE, IO_SIZE)
        self.uc = uc
        self.vblank_every = 0      # 0: no interrupts (default)
        self.vblank_phase = 0
        self.vblanks = 0
        self._ewram_clean = bytes(EWRAM_SIZE)
        self._iwram_clean = bytes(IWRAM_SIZE)

    # -- memory helpers -------------------------------------------------
    def read(self, addr: int, size: int) -> bytes:
        return bytes(self.uc.mem_read(addr, size))

    def write(self, addr: int, data: bytes) -> None:
        self.uc.mem_write(addr, data)

    def read_u32(self, addr: int) -> int:
        return struct.unpack('<I', self.read(addr, 4))[0]

    def write_u32(self, addr: int, value: int) -> None:
        self.write(addr, struct.pack('<I', value & MASK32))

    def reset_ram(self) -> None:
        self.write(EWRAM_BASE, self._ewram_clean)
        self.write(IWRAM_BASE, self._iwram_clean)

    def set_trainer_id(self, tid: int, sid: int) -> None:
        if self.sym.save_block1_ptr is not None:
            self.write_u32(self.sym.save_block1_ptr, SAVEBLOCK1_BUFFER)
        otid = struct.pack('<HH', tid & 0xFFFF, sid & 0xFFFF)
        if self.sym.save_block2_ptr is not None:
            self.write_u32(self.sym.save_block2_ptr, SAVEBLOCK2_BUFFER)
            base = SAVEBLOCK2_BUFFER
        else:
            base = self.sym.save_block2_static
        self.write(base + self.sym.trainer_id_offset, otid)

    # -- calls ------------------------------------------------------------
    def call(self, func: int, args: list[int], *, count_instructions: bool = False,
             max_instructions: int = 50_000_000) -> int | None:
        """Call a Thumb function with AAPCS args; return instruction count if requested."""
        uc = self.uc
        sp = STACK_TOP
        stack_args = args[4:]
        if stack_args:
            sp -= 4 * len(stack_args)
            for i, value in enumerate(stack_args):
                self.write_u32(sp + 4 * i, value)
        regs = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)
        for reg, value in zip(regs, args[:4]):
            uc.reg_write(reg, value & MASK32)
        uc.reg_write(UC_ARM_REG_SP, sp)
        uc.reg_write(UC_ARM_REG_LR, RETURN_SENTINEL | 1)

        counter = [0]
        hooks = []
        if count_instructions:
            def on_code(_uc, _addr, _size, _data):
                counter[0] += 1
            hooks.append(uc.hook_add(UC_HOOK_CODE, on_code))
        randoms = [0]

        def on_random(_uc, _addr, _size, _data):
            randoms[0] += 1
        # Fires once per Random() call: hook only Random's first instruction.
        hooks.append(uc.hook_add(UC_HOOK_CODE, on_random, begin=self.sym.random, end=self.sym.random))
        if self.vblank_every:
            # Simulated display timing: `vblank_every` instructions per frame of 228
            # scanlines, REG_VCOUNT follows it, and at scanline 160 (VBlank), if IME
            # is on, the game's VBlankIntr calls Random() once (all five games do).
            # The call starts at scanline `vblank_phase`.
            uc.mem_write(0x04000208, (1).to_bytes(2, 'little'))
            every = self.vblank_every
            clock = [self.vblank_phase * every // 228]
            vblank_at = 160 * every // 228

            pending = [False]

            def on_tick(_uc, _addr, _size, _data):
                clock[0] = (clock[0] + 1) % every
                if clock[0] == vblank_at:
                    pending[0] = True              # IF.VBlank: waits while IME is off
                if pending[0] and uc.mem_read(0x04000208, 2)[0] & 1:
                    pending[0] = False
                    state = int.from_bytes(uc.mem_read(self.sym.rng_value, 4), 'little')
                    uc.mem_write(self.sym.rng_value, lcg_next(state).to_bytes(4, 'little'))
                    self.vblanks += 1

            def on_vcount(_uc, _access, _addr, _size, _value, _data):
                uc.mem_write(0x04000006, (clock[0] * 228 // every).to_bytes(2, 'little'))
            hooks.append(uc.hook_add(UC_HOOK_CODE, on_tick))
            hooks.append(uc.hook_add(UC_HOOK_MEM_READ, on_vcount, begin=0x04000006, end=0x04000007))
        try:
            uc.emu_start(func | 1, RETURN_SENTINEL, count=max_instructions)
        except UcError as exc:
            raise RuntimeError(f'emulation fault calling 0x{func:08X}: {exc}') from exc
        finally:
            for hook in hooks:
                uc.hook_del(hook)
        pc = uc.reg_read(UC_ARM_REG_PC) & ~1
        if pc != RETURN_SENTINEL:
            raise RuntimeError(f'call to 0x{func:08X} did not return (stopped at 0x{pc:08X})')
        self.last_random_calls = randoms[0]
        self.last_return = uc.reg_read(UC_ARM_REG_R0)
        return counter[0] if count_instructions else None

    def _fishing_encounter(self, rod: int, feebas_tile: bool | None, count_instructions: bool) -> int | None:
        """FishingWildEncounter(rod), as the game fishes: on Route 119 facing a Feebas
        spot (True) or another spot (False), or on Route 103 (None). GetFishingSpotId
        is answered from CheckFeebas's own list of Feebas spots, and the call ends
        where the game would start the battle."""
        uc = self.uc
        sb1 = self.sym.save_block1_static or SAVEBLOCK1_BUFFER
        self.write(sb1 + 4, bytes([0, 34 if feebas_tile is not None else 18]))  # ROUTE119 / ROUTE103

        def spot(_uc, _addr, _size, _data):
            first_feebas_spot = struct.unpack('<H', self.read(uc.reg_read(UC_ARM_REG_SP), 2))[0]
            uc.reg_write(UC_ARM_REG_R0, first_feebas_spot if feebas_tile else 0xFFFF)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

        def battle(_uc, _addr, _size, _data):
            uc.reg_write(UC_ARM_REG_PC, RETURN_SENTINEL | 1)

        hooks = [uc.hook_add(UC_HOOK_CODE, spot, begin=self.sym.get_fishing_spot, end=self.sym.get_fishing_spot),
                 uc.hook_add(UC_HOOK_CODE, battle, begin=self.sym.fishing_encounter_end,
                             end=self.sym.fishing_encounter_end)]
        try:
            return self.call(self.sym.fishing_encounter, [rod], count_instructions=count_instructions,
                             max_instructions=400_000_000)
        finally:
            for hook in hooks:
                uc.hook_del(hook)

    def generate_wild(self, *, seed: int, tid: int, sid: int, info: int | None = None, area: int = 0,
                      flags: int = 0, fishing_rod: int | None = None, fresh_ram: bool = True,
                      count_instructions: bool = False, repel_steps: int = 0,
                      lead_level: int = 0, map_num: int | None = None,
                      ram_writes: tuple[tuple[int, bytes], ...] = (),
                      lead: tuple[int, int, int] | None = None,
                      outbreak: tuple | None = None,
                      feebas_tile: bool | None = None) -> GeneratedMon:
        """TryGenerateWildMon(info, area, flags), or GenerateFishingEncounter(info, rod).

        The result is gEnemyParty[0]. `commit_state` on the returned object is
        the last value written to gRngValue by code other than Random(): with
        the wild hook installed, the start state it chose for the replay.
        """
        if self.sym.try_generate_wild is None:
            raise ValueError(f'{self.sym.name}: no wild generation symbols')
        info = info if info is not None else self.sym.sample_land_info
        if fresh_ram:
            self.reset_ram()
        self.set_trainer_id(tid, sid)
        if lead is not None:
            # A real lead (species, personality, level) built by the game's own
            # CreateMon, so its ability, gender and nature read back normally.
            # With two abilities, an even personality selects the first one.
            species, personality, level = lead
            self.write_u32(self.sym.rng_value, 0)
            self.call(self.sym.create_mon, [self.sym.player_party, species, level, USE_RANDOM_IVS,
                                            1, personality, OT_ID_PLAYER_ID, 0])
        for address, value in ram_writes:  # e.g. game flags such as the Safari Zone flag
            self.write(address, value)
        if outbreak is not None:  # (species, level[, moves]) of an active mass outbreak
            sb1 = self.sym.save_block1_static or SAVEBLOCK1_BUFFER
            base = sb1 + self.sym.outbreak_species_offset
            self.write(base, struct.pack('<H', outbreak[0]))
            self.write(base + 4, bytes([outbreak[1]]))
            self.write(base + 0x11, bytes([50]))          # outbreakPokemonProbability
            moves = tuple(outbreak[2]) if len(outbreak) > 2 else (33, 45)  # default Tackle, Growl
            self.write(base + 8, struct.pack('<4H', *(moves + (0,) * (4 - len(moves)))))
        if map_num is not None:  # gSaveBlock1Ptr->location.mapNum (Unown chambers use it)
            self.write(SAVEBLOCK1_BUFFER + 5, bytes([map_num]))
        if repel_steps and lead is None:
            # VAR_REPEL_STEP_COUNT and a healthy, non-egg lead (HP and level live
            # in the unencrypted party extension; the all-zero box data reads as
            # a valid non-egg).
            repel_at = self.sym.repel_var_address or SAVEBLOCK1_BUFFER + self.sym.repel_var_offset
            self.write(repel_at, struct.pack('<H', repel_steps))
        if repel_steps and lead is not None:
            repel_at = self.sym.repel_var_address or SAVEBLOCK1_BUFFER + self.sym.repel_var_offset
            self.write(repel_at, struct.pack('<H', repel_steps))
            self.write(self.sym.player_party + 84, bytes([lead_level]))
            self.write(self.sym.player_party + 86, struct.pack('<H', 20))
        self.write_u32(self.sym.rng_value, seed)
        writes: list[int] = []
        rnd_lo, rnd_hi = self.sym.random, self.sym.random + 0x20

        def on_write(uc, _access, _addr, _size, value, _data):
            pc = uc.reg_read(UC_ARM_REG_PC)
            if not rnd_lo <= pc < rnd_hi:
                writes.append(value & MASK32)

        hook = self.uc.hook_add(UC_HOOK_MEM_WRITE, on_write, begin=self.sym.rng_value,
                                end=self.sym.rng_value + 3)
        try:
            if feebas_tile is not None or (fishing_rod is not None and self.sym.fishing_encounter):
                n = self._fishing_encounter(fishing_rod or 0, feebas_tile, count_instructions)
            elif outbreak is not None:
                n = self.call(self.sym.outbreak_fn, [flags],
                              count_instructions=count_instructions, max_instructions=400_000_000)
            elif fishing_rod is None:
                n = self.call(self.sym.try_generate_wild, [info, area, flags],
                              count_instructions=count_instructions, max_instructions=400_000_000)
            else:
                n = self.call(self.sym.generate_fishing, [info, fishing_rod],
                              count_instructions=count_instructions, max_instructions=400_000_000)
        finally:
            self.uc.hook_del(hook)
        generated = self.last_return & 0xFF
        mon = self._read_mon(self.sym.enemy_party, n)
        object.__setattr__(mon, 'commit_state', writes[-1] if writes else None)
        object.__setattr__(mon, 'encounter', bool(generated) if fishing_rod is None else True)
        return mon

    def _read_mon(self, address: int, instructions: int | None) -> GeneratedMon:
        raw = self.read(address, PARTY_MON_SIZE)
        pid, otid = struct.unpack_from('<II', raw)
        decrypted = decrypt_gen3_box_data(raw)
        if decrypted is None:
            species_out, iv_word, ok = 0, 0, False
        else:
            species_out = struct.unpack_from('<H', decrypted, 0)[0]
            iv_word = struct.unpack_from('<I', decrypted, 40)[0]
            ok = True
        return GeneratedMon(raw, pid, otid, species_out, iv_word, ok,
                            self.read_u32(self.sym.rng_value), instructions, self.last_random_calls)

    def create_mon(self, *, seed: int, species: int, level: int, tid: int, sid: int,
                   fixed_iv: int = USE_RANDOM_IVS, has_fixed_personality: bool = False,
                   fixed_personality: int = 0, ot_id_type: int = OT_ID_PLAYER_ID,
                   fixed_ot_id: int = 0, count_instructions: bool = False,
                   fresh_ram: bool = True) -> GeneratedMon:
        """CreateMon(mon, species, level, fixedIV, hasFixedPersonality, fixedPersonality, otIdType, fixedOtId).

        fresh_ram=False keeps EWRAM/IWRAM (including the stack) from the
        previous call, to test for state that leaks between calls.
        """
        if fresh_ram:
            self.reset_ram()
        self.set_trainer_id(tid, sid)
        self.write_u32(self.sym.rng_value, seed)
        n = self.call(self.sym.create_mon, [
            MON_BUFFER, species, level, fixed_iv,
            int(has_fixed_personality), fixed_personality, ot_id_type, fixed_ot_id,
        ], count_instructions=count_instructions)
        raw = self.read(MON_BUFFER, PARTY_MON_SIZE)
        pid, otid = struct.unpack_from('<II', raw)
        decrypted = decrypt_gen3_box_data(raw)
        if decrypted is None:
            species_out, iv_word, ok = 0, 0, False
        else:
            species_out = struct.unpack_from('<H', decrypted, 0)[0]
            iv_word = struct.unpack_from('<I', decrypted, 40)[0]
            ok = True
        return GeneratedMon(raw, pid, otid, species_out, iv_word, ok,
                            self.read_u32(self.sym.rng_value), n, self.last_random_calls)


# -- pure-Python reference model --------------------------------------------

@dataclass(frozen=True)
class Method1Expectation:
    pid: int
    ivs30: int
    rng_after: int


def method1_from_seed(seed: int) -> Method1Expectation:
    """Vanilla Method 1: PID low, PID high, IV1, IV2 from four consecutive Random() calls."""
    s1 = lcg_next(seed)
    s2 = lcg_next(s1)
    s3 = lcg_next(s2)
    s4 = lcg_next(s3)
    pid = (s1 >> 16) | ((s2 >> 16) << 16)
    ivs30 = ((s3 >> 16) & 0x7FFF) | (((s4 >> 16) & 0x7FFF) << 15)
    return Method1Expectation(pid, ivs30, s4)
