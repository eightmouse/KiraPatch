#!/usr/bin/env python3
from __future__ import annotations
import argparse
import binascii
import math
import os
from dataclasses import dataclass

from pathlib import Path
from typing import Iterable

@dataclass(frozen=True)
class PatchSite:
    offset: int
    default_value: int
    kind: str  # "odds" or "odds_minus_one"


@dataclass(frozen=True)
class RomSpec:
    name: str
    game_code: str
    revision: str
    crc32: int
    patch_sites: tuple[PatchSite, ...]


@dataclass(frozen=True)
class WrapperHookLayout:
    name: str
    start_delta: int
    start_sig: tuple[int, ...]
    pre_sig_back: int
    pre_sig: tuple[int, ...]
    post_sig: tuple[int, ...]
    retry_offset: int
    counter_sp_word: int
    done_halfwords: tuple[int, ...]
    pokemon_reg: int | None = None
    pokemon_sp_word: int | None = None
    restore_sp_word_from_reg: tuple[int, int] | None = None


@dataclass(frozen=True)
class DirectPostCreateMonHookSite:
    name: str
    hook_callsite: int
    skip_return_offset: int
    retry_target: int
    counter_sp_word: int | None
    resume_halfwords: tuple[int, ...]
    pokemon_reg: int
    counter_ewram_addr: int | None = None
    restore_sp_word_from_reg: tuple[int, int] | None = None
    counter_reg: int | None = None
    retry_call_target: int | None = None
    retry_arg1_reg: int | None = None
    retry_arg2_reg: int | None = None
    retry_arg3_imm: int | None = None


ROM_SPECS: tuple[RomSpec, ...] = (
    RomSpec(
        name="Pokemon Ruby Version (USA, Europe)",
        game_code="AXVE",
        revision="0",
        crc32=0xF0815EE7,
        patch_sites=(
            PatchSite(0x03A8A2, 0x07, "odds_minus_one"),
            PatchSite(0x040968, 0x07, "odds_minus_one"),
            PatchSite(0x0409DE, 0x07, "odds_minus_one"),
            PatchSite(0x040CF4, 0x07, "odds_minus_one"),
            PatchSite(0x14187A, 0x07, "odds_minus_one"),
        ),
    ),
    RomSpec(
        name="Pokemon Ruby Version (USA, Europe) (Rev 1)",
        game_code="AXVE",
        revision="1",
        crc32=0x61641576,
        patch_sites=(
            PatchSite(0x03A8A2, 0x07, "odds_minus_one"),
            PatchSite(0x040988, 0x07, "odds_minus_one"),
            PatchSite(0x0409FE, 0x07, "odds_minus_one"),
            PatchSite(0x040D14, 0x07, "odds_minus_one"),
            PatchSite(0x14189A, 0x07, "odds_minus_one"),
        ),
    ),
    RomSpec(
        name="Pokemon Ruby Version (USA, Europe) (Rev 2)",
        game_code="AXVE",
        revision="2",
        crc32=0xAEAC73E6,
        patch_sites=(
            PatchSite(0x03A8A2, 0x07, "odds_minus_one"),
            PatchSite(0x040988, 0x07, "odds_minus_one"),
            PatchSite(0x0409FE, 0x07, "odds_minus_one"),
            PatchSite(0x040D14, 0x07, "odds_minus_one"),
            PatchSite(0x14189A, 0x07, "odds_minus_one"),
        ),
    ),
    RomSpec(
        name="Pokemon Sapphire Version (USA, Europe)",
        game_code="AXPE",
        revision="0",
        crc32=0x554DEDC4,
        patch_sites=(
            PatchSite(0x03A8A2, 0x07, "odds_minus_one"),
            PatchSite(0x040968, 0x07, "odds_minus_one"),
            PatchSite(0x0409DE, 0x07, "odds_minus_one"),
            PatchSite(0x040CF4, 0x07, "odds_minus_one"),
            PatchSite(0x14187A, 0x07, "odds_minus_one"),
        ),
    ),
    RomSpec(
        name="Pokemon Sapphire Version (Europe) (Rev 1)",
        game_code="AXPE",
        revision="1",
        crc32=0xBAFEDAE5,
        patch_sites=(
            PatchSite(0x03A8A2, 0x07, "odds_minus_one"),
            PatchSite(0x040988, 0x07, "odds_minus_one"),
            PatchSite(0x0409FE, 0x07, "odds_minus_one"),
            PatchSite(0x040D14, 0x07, "odds_minus_one"),
            PatchSite(0x14189A, 0x07, "odds_minus_one"),
        ),
    ),
    RomSpec(
        name="Pokemon Sapphire Version (USA, Europe) (Rev 2)",
        game_code="AXPE",
        revision="2",
        crc32=0x9CC4410E,
        patch_sites=(
            PatchSite(0x03A8A2, 0x07, "odds_minus_one"),
            PatchSite(0x040988, 0x07, "odds_minus_one"),
            PatchSite(0x0409FE, 0x07, "odds_minus_one"),
            PatchSite(0x040D14, 0x07, "odds_minus_one"),
            PatchSite(0x14189A, 0x07, "odds_minus_one"),
        ),
    ),
    RomSpec(
        name="Pokemon FireRed Version (USA)",
        game_code="BPRE",
        revision="0",
        crc32=0xDD88761C,
        patch_sites=(
            PatchSite(0x104A24, 0x08, "odds"),
            PatchSite(0x03DB5E, 0x07, "odds_minus_one"),
            PatchSite(0x044120, 0x07, "odds_minus_one"),
            PatchSite(0x044196, 0x07, "odds_minus_one"),
            PatchSite(0x0444B0, 0x07, "odds_minus_one"),
            PatchSite(0x0F1776, 0x07, "odds_minus_one"),
        ),
    ),
    RomSpec(
        name="Pokemon FireRed Version (USA, Europe) (Rev 1)",
        game_code="BPRE",
        revision="1",
        crc32=0x84EE4776,
        patch_sites=(
            PatchSite(0x104A9C, 0x08, "odds"),
            PatchSite(0x03DB72, 0x07, "odds_minus_one"),
            PatchSite(0x044134, 0x07, "odds_minus_one"),
            PatchSite(0x0441AA, 0x07, "odds_minus_one"),
            PatchSite(0x0444C4, 0x07, "odds_minus_one"),
            PatchSite(0x0F17EE, 0x07, "odds_minus_one"),
        ),
    ),
    RomSpec(
        name="Pokemon LeafGreen Version (USA)",
        game_code="BPGE",
        revision="0",
        crc32=0xD69C96CC,
        patch_sites=(
            PatchSite(0x1049FC, 0x08, "odds"),
            PatchSite(0x03DB5E, 0x07, "odds_minus_one"),
            PatchSite(0x044120, 0x07, "odds_minus_one"),
            PatchSite(0x044196, 0x07, "odds_minus_one"),
            PatchSite(0x0444B0, 0x07, "odds_minus_one"),
            PatchSite(0x0F174E, 0x07, "odds_minus_one"),
        ),
    ),
    RomSpec(
        name="Pokemon LeafGreen Version (USA, Europe) (Rev 1)",
        game_code="BPGE",
        revision="1",
        crc32=0xDAFFECEC,
        patch_sites=(
            PatchSite(0x104A74, 0x08, "odds"),
            PatchSite(0x03DB72, 0x07, "odds_minus_one"),
            PatchSite(0x044134, 0x07, "odds_minus_one"),
            PatchSite(0x0441AA, 0x07, "odds_minus_one"),
            PatchSite(0x0444C4, 0x07, "odds_minus_one"),
            PatchSite(0x0F17C6, 0x07, "odds_minus_one"),
        ),
    ),
    RomSpec(
        name="Pokemon Emerald Version (USA, Europe)",
        game_code="BPEE",
        revision="0",
        crc32=0x1F1C08FB,
        patch_sites=(
            PatchSite(0x031910, 0x08, "odds"),
            PatchSite(0x0C0EE0, 0x08, "odds"),
            PatchSite(0x1346AC, 0x08, "odds"),
            PatchSite(0x067C56, 0x07, "odds_minus_one"),
            PatchSite(0x06E76C, 0x07, "odds_minus_one"),
            PatchSite(0x06E7E2, 0x07, "odds_minus_one"),
            PatchSite(0x06EBE4, 0x07, "odds_minus_one"),
            PatchSite(0x172F46, 0x07, "odds_minus_one"),
        ),
    ),
)

ROM_SPECS_BY_CRC = {spec.crc32: spec for spec in ROM_SPECS}

BASE_SHINY_NUMERATOR = 65536
BASE_THRESHOLD = 8
MAX_NATIVE_THRESHOLD = 255
MAX_CANONICAL_REROLL_ATTEMPTS = 1024
# pidloop attempts cost a few dozen instructions each, so the cap can be far
# higher than the canonical CreateMon replay: 65536 attempts miss a shiny
# only ~0.03% of the time and stay well under a second of CPU time.
PIDLOOP_MAX_ATTEMPTS = 65536
REG_IME_ADDR = 0x04000208
SUPPORTED_CANONICAL_ODDS_FLOOR = 64
STRETCH_CANONICAL_ODDS = 32
THUMB_BL_MIN_DELTA = -0x400000
THUMB_BL_MAX_DELTA = 0x3FFFFE
ROM_EXEC_BASE = 0x08000000
DEBUG_TRACE_EWRAM_ADDR = 0x0203FE80
DEBUG_TRACE_PRIMARY_EWRAM_ADDR = 0x0203FEC0
DEBUG_TRACE_STARTER_DIRECT_EWRAM_ADDR = 0x0203FF00
HOOK_OWNER_FLAG_EWRAM_ADDR = 0x0203FF40
HOOK_GIFT_COUNTER_EWRAM_ADDR = 0x0203FF44
DEBUG_TRACE_STARTER_ALT_EWRAM_ADDR = 0x0203FF80
DEBUG_TRACE_RECORD_SIZE = 0x40
DEBUG_TRACE_COUNT_ENTRY_OFFSET = 0x2C
DEBUG_TRACE_COUNT_RETRY_OFFSET = 0x30
DEBUG_TRACE_COUNT_DONE_OFFSET = 0x34
DEBUG_TRACE_COUNT_SHINY_OFFSET = 0x38
DEBUG_TRACE_COUNT_OWNER_BLOCK_OFFSET = 0x3C
DEBUG_TRACE_MAGIC = 0x5254504B  # 'KPTR'
DEBUG_TRACE_TAG_GIFT = 0x54464947  # 'GIFT'
DEBUG_TRACE_TAG_PRIMARY = 0x4D495250  # 'PRIM'
DEBUG_TRACE_TAG_STARTER_DIRECT = 0x52494453  # 'SDIR'
DEBUG_TRACE_TAG_STARTER_ALT = 0x544C4153  # 'SALT'
DEBUG_TRACE_FLAG_ENTRY = 0x52544E45  # 'ENTR'
DEBUG_TRACE_FLAG_RETRY = 0x59525452  # 'RTRY'
DEBUG_TRACE_FLAG_DONE = 0x454E4F44  # 'DONE'
DEBUG_TRACE_FLAG_INIT = 0x54494E49  # 'INIT'
DEBUG_TRACE_FLAG_READY = 0x59444552  # 'REDY'
DEBUG_TRACE_FLAG_SHINY = 0x4E594853  # 'SHYN'
FIXED_WRAPPER_LAYOUTS = (
    WrapperHookLayout(
        name="fixed-personality wrapper A",
        start_delta=0x344,
        start_sig=(0xB5F0, 0x464F, 0x4646, 0xB4C0, 0xB084, 0x4681),
        pre_sig_back=0x14,
        pre_sig=(0x2001, 0x9000, 0x9401, 0x2000, 0x9002, 0x9003, 0x4648, 0x4641, 0x1C3A, 0x1C33),
        post_sig=(0xB004, 0xBC18, 0x4698, 0x46A1, 0xBCF0, 0xBC01, 0x4700),
        retry_offset=0x20,
        counter_sp_word=4,
        done_halfwords=(0xB004, 0xBC18, 0x4698, 0x46A1, 0xBCF0, 0xBC01, 0x4700),
        pokemon_reg=9,
        restore_sp_word_from_reg=(4, 8),
    ),
    WrapperHookLayout(
        name="fixed-personality wrapper B",
        start_delta=0x3AC,
        start_sig=(0xB5F0, 0x4657, 0x464E, 0x4645, 0xB4E0, 0xB086),
        pre_sig_back=0x14,
        pre_sig=(0x2001, 0x9000, 0x9401, 0x2000, 0x9002, 0x9003, 0x9804, 0x1C39, 0x9A05, 0x4653),
        post_sig=(0xB006, 0xBC38, 0x4698, 0x46A1, 0x46AA, 0xBCF0, 0xBC01, 0x4700),
        retry_offset=0x0E,
        counter_sp_word=6,
        done_halfwords=(0xB006, 0xBC38, 0x4698, 0x46A1, 0x46AA, 0xBCF0, 0xBC01, 0x4700),
        pokemon_sp_word=4,
        restore_sp_word_from_reg=(6, 8),
    ),
    WrapperHookLayout(
        name="fixed-personality wrapper C",
        start_delta=0x4AC,
        start_sig=(0xB5F0, 0x4647, 0xB480, 0xB084, 0x4680),
        pre_sig_back=0x12,
        pre_sig=(0x2001, 0x9000, 0x9401, 0x9002, 0x9503, 0x4640, 0x1C31, 0x1C3A, 0x2320),
        post_sig=(0xB004, 0xBC08, 0x4698, 0xBCF0, 0xBC01, 0x4700),
        retry_offset=0x12,
        counter_sp_word=4,
        done_halfwords=(0xB004, 0xBC08, 0x4698, 0xBCF0, 0xBC01, 0x4700),
        pokemon_reg=8,
        restore_sp_word_from_reg=(4, 8),
    ),
)


@dataclass(frozen=True)
class OddsPlan:
    requested_odds: int
    requested_mode: str
    applied_mode: str
    threshold: int
    effective_bits: int
    effective_one_in: float
    bonus_threshold8: int = 0
    reroll_attempts: int = 1
    reroll_capped: bool = False


def describe_canonical_support_tier(odds: int) -> tuple[str, str | None]:
    if odds < STRETCH_CANONICAL_ODDS:
        return (
            "experimental",
            "Odds below 1/32 are currently experimental and may freeze, hitch, or fail legality checks.",
        )
    if odds < SUPPORTED_CANONICAL_ODDS_FLOOR:
        return (
            "experimental",
            "1/32 is still experimental until it passes the same legality and playability gate as 1/64.",
        )
    return ("current-target", None)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Patch Gen 3 Pokemon ROM shiny odds safely using CRC32 ROM detection "
            "and strict vanilla-byte validation."
        )
    )
    parser.add_argument(
        "input_rom",
        nargs="?",
        type=Path,
        help="Path to input .gba ROM (optional in guided mode)",
    )
    parser.add_argument(
        "--odds",
        type=int,
        metavar="N",
        help=(
            "Desired shiny rate as '1 in N'. Example: 4096 gives approximately 1/4096 "
            "(base game is 8192). Current supported canonical floor is 1/64; more "
            "aggressive odds are still allowed but treated as experimental."
        ),
    )
    parser.add_argument(
        "--mode",
        choices=("auto", "canonical", "legacy", "native", "reroll", "pidloop"),
        default="auto",
        help=(
            "Patch strategy: auto/canonical/reroll uses canonical PID rerolls "
            "(current-standard PKHeX-clean target). legacy/native keep the older "
            "visual-check threshold patch behavior. pidloop is the experimental "
            "next-generation hook (Method 1 only; wild encounters not yet)."
        ),
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Output path for patched ROM. Defaults to <input_stem>.shiny_1inN.gba",
    )
    parser.add_argument(
        "--overwrite-output",
        action="store_true",
        help="Allow overwriting an existing output file.",
    )
    parser.add_argument(
        "--guided",
        action="store_true",
        help="Interactive wizard mode: scan a folder for ROMs and guide patching.",
    )
    parser.add_argument(
        "--folder",
        type=Path,
        default=Path.cwd(),
        help="Folder to scan in guided mode (default: current directory).",
    )
    return parser.parse_args()


def crc32_of_file(path: Path) -> int:
    crc = 0
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            crc = binascii.crc32(chunk, crc)
    return crc & 0xFFFFFFFF


def threshold_from_one_in_n(denominator: int) -> int:
    if denominator <= 0:
        raise ValueError("--odds must be a positive integer.")
    # Base game is threshold 8 => 1/8192. We round to closest representable threshold.
    threshold = round(BASE_SHINY_NUMERATOR / denominator)
    return max(1, min(MAX_NATIVE_THRESHOLD, threshold))


def native_limit_one_in() -> float:
    return BASE_SHINY_NUMERATOR / MAX_NATIVE_THRESHOLD


def build_native_plan(odds: int) -> OddsPlan:
    threshold = threshold_from_one_in_n(odds)
    if round(BASE_SHINY_NUMERATOR / odds) > MAX_NATIVE_THRESHOLD:
        limit = native_limit_one_in()
        raise ValueError(
            f"--mode native cannot represent 1/{odds}. "
            f"Lowest native denominator is about 1/{limit:.2f}."
        )
    return OddsPlan(
        requested_odds=odds,
        requested_mode="native",
        applied_mode="native",
        threshold=threshold,
        effective_bits=16,
        effective_one_in=BASE_SHINY_NUMERATOR / threshold,
    )


def build_reroll_plan(odds: int) -> OddsPlan:
    if odds <= 0:
        raise ValueError("--odds must be a positive integer.")
    target_p = 1.0 / odds
    best: tuple[float, int, int] | None = None
    for bits in range(1, 17):
        max_threshold = min(MAX_NATIVE_THRESHOLD, (1 << bits))
        ideal_threshold = target_p * (1 << bits)
        seed = int(round(ideal_threshold))
        for threshold in (seed - 1, seed, seed + 1):
            if threshold < 1 or threshold > max_threshold:
                continue
            p = threshold / float(1 << bits)
            error = abs(p - target_p)
            candidate = (error, -bits, threshold)
            if best is None or candidate < best:
                best = candidate
    if best is None:
        raise ValueError("Could not build reroll plan for requested odds.")
    _, neg_bits, threshold = best
    bits = -neg_bits
    return OddsPlan(
        requested_odds=odds,
        requested_mode="reroll",
        applied_mode="reroll",
        threshold=threshold,
        effective_bits=bits,
        effective_one_in=(1 << bits) / float(threshold),
    )


def build_canonical_plan(
    odds: int,
    requested_mode: str,
    max_attempts: int = MAX_CANONICAL_REROLL_ATTEMPTS,
    applied_mode: str = "canonical",
) -> OddsPlan:
    if odds <= 0:
        raise ValueError("--odds must be a positive integer.")
    if odds > 8192:
        raise ValueError(
            "Canonical reroll mode supports odds from 1/1 up to 1/8192 only."
        )

    base_p = 1.0 / 8192.0
    target_p = 1.0 / float(odds)
    if target_p < base_p:
        raise ValueError(
            "Canonical mode cannot make odds rarer than base 1/8192."
        )

    if target_p >= 1.0:
        uncapped_attempts = BASE_SHINY_NUMERATOR
    else:
        raw_attempts = math.log1p(-target_p) / math.log1p(-base_p)
        low = max(1, min(BASE_SHINY_NUMERATOR, int(math.floor(raw_attempts))))
        high = max(1, min(BASE_SHINY_NUMERATOR, int(math.ceil(raw_attempts))))
        if low == high:
            uncapped_attempts = low
        else:
            low_p = 1.0 - ((1.0 - base_p) ** low)
            high_p = 1.0 - ((1.0 - base_p) ** high)
            uncapped_attempts = low if abs(low_p - target_p) <= abs(high_p - target_p) else high

    attempts = min(uncapped_attempts, max_attempts)
    reroll_capped = attempts != uncapped_attempts

    effective_p = 1.0 - ((1.0 - base_p) ** attempts)
    effective_one_in = (1.0 / effective_p) if effective_p > 0 else float("inf")

    return OddsPlan(
        requested_odds=odds,
        requested_mode=requested_mode,
        applied_mode=applied_mode,
        threshold=BASE_THRESHOLD,
        effective_bits=16,
        effective_one_in=effective_one_in,
        bonus_threshold8=0,
        reroll_attempts=attempts,
        reroll_capped=reroll_capped,
    )


def build_odds_plan(odds: int, mode: str) -> OddsPlan:
    if mode not in {"auto", "canonical", "legacy", "native", "reroll", "pidloop"}:
        raise ValueError(f"Unsupported mode: {mode}")
    if mode == "pidloop":
        return build_canonical_plan(odds, mode, PIDLOOP_MAX_ATTEMPTS, "pidloop")
    if mode in {"auto", "canonical", "reroll"}:
        return build_canonical_plan(odds, mode)
    legacy_mode = "native" if mode == "legacy" else mode
    if odds <= 0:
        raise ValueError("--odds must be a positive integer.")
    if legacy_mode == "native":
        return build_native_plan(odds)
    raise ValueError(f"Unsupported legacy mode: {mode}")


def read_halfword(data: bytearray, offset: int) -> int:
    return int.from_bytes(data[offset : offset + 2], "little")


def write_halfword(data: bytearray, offset: int, value: int) -> None:
    data[offset : offset + 2] = value.to_bytes(2, "little")


def is_thumb_lsr_imm(instr: int) -> bool:
    return (instr & 0xF800) == 0x0800


def lsr_imm_amount(instr: int) -> int:
    return (instr >> 6) & 0x1F


def with_lsr_imm_amount(instr: int, amount: int) -> int:
    return (instr & ~0x07C0) | ((amount & 0x1F) << 6)


def is_thumb_ldr_literal(instr: int) -> bool:
    return (instr & 0xF800) == 0x4800


def literal_address_from_ldr(instr_offset: int, instr: int) -> int:
    imm8 = instr & 0xFF
    return ((instr_offset + 4) & ~0x3) + (imm8 * 4)


def patch_reroll_context(
    data: bytearray,
    site_offset: int,
    effective_bits: int,
    seen_literals: set[int],
) -> list[str]:
    changes: list[str] = []
    shift_amount = 32 - effective_bits
    if shift_amount < 16 or shift_amount > 31:
        raise ValueError(
            f"Internal error: invalid shift amount {shift_amount} for reroll mode."
        )

    window_start = max(0, site_offset - 32)
    lsr_sites: list[int] = []
    for offset in range(window_start, site_offset, 2):
        instr = read_halfword(data, offset)
        if is_thumb_lsr_imm(instr) and lsr_imm_amount(instr) == 16:
            lsr_sites.append(offset)
    if len(lsr_sites) < 2:
        raise ValueError(
            f"Reroll mode validation failed near 0x{site_offset:06X}: "
            "could not find two LSR #16 instructions."
        )
    for offset in lsr_sites[-2:]:
        old_instr = read_halfword(data, offset)
        new_instr = with_lsr_imm_amount(old_instr, shift_amount)
        write_halfword(data, offset, new_instr)
        changes.append(
            f"0x{offset:06X}: LSR imm {lsr_imm_amount(old_instr)} -> "
            f"{lsr_imm_amount(new_instr)} (reroll_bits)"
        )

    literal_patched = False
    for offset in range(window_start, site_offset, 2):
        instr = read_halfword(data, offset)
        if not is_thumb_ldr_literal(instr):
            continue
        lit_addr = literal_address_from_ldr(offset, instr)
        if lit_addr < 0 or lit_addr + 4 > len(data):
            continue
        if lit_addr in seen_literals:
            literal_patched = True
            continue
        old_value = int.from_bytes(data[lit_addr : lit_addr + 4], "little")
        if old_value == 0x0000FFFF:
            data[lit_addr : lit_addr + 4] = (0).to_bytes(4, "little")
            seen_literals.add(lit_addr)
            literal_patched = True
            changes.append(
                f"0x{lit_addr:06X}: 0x0000FFFF -> 0x00000000 (reroll_mask_literal)"
            )
    if not literal_patched:
        changes.append(
            f"0x{site_offset:06X}: no local 0x0000FFFF literal found; "
            "kept existing low-half mask path"
        )
    return changes


def decode_thumb_bl_target(data: bytearray, offset: int) -> int:
    if offset < 0 or offset + 4 > len(data):
        raise ValueError(f"BL decode offset out of range: 0x{offset:06X}")
    hw1 = int.from_bytes(data[offset : offset + 2], "little")
    hw2 = int.from_bytes(data[offset + 2 : offset + 4], "little")
    # ARMv4T Thumb BL pair: 11110xxxxxxxxxxx + 11111xxxxxxxxxxx
    if (hw1 & 0xF800) != 0xF000 or (hw2 & 0xF800) != 0xF800:
        raise ValueError(f"Expected Thumb BL at 0x{offset:06X}, found 0x{hw1:04X} 0x{hw2:04X}.")

    imm23 = ((hw1 & 0x07FF) << 12) | ((hw2 & 0x07FF) << 1)
    if hw1 & 0x0400:
        imm23 -= (1 << 23)
    return (offset + 4 + imm23) & 0xFFFFFFFF


def encode_thumb_bl(from_addr: int, target_addr: int) -> bytes:
    delta = target_addr - (from_addr + 4)
    if delta % 2 != 0:
        raise ValueError(
            f"BL target alignment error: 0x{from_addr:06X} -> 0x{target_addr:06X}"
        )
    if delta < THUMB_BL_MIN_DELTA or delta > THUMB_BL_MAX_DELTA:
        raise ValueError(
            f"Thumb BL out of range: 0x{from_addr:06X} -> 0x{target_addr:06X}"
        )

    imm23 = delta & ((1 << 23) - 1)
    hi = (imm23 >> 12) & 0x07FF
    lo = (imm23 >> 1) & 0x07FF
    hw1 = 0xF000 | hi
    hw2 = 0xF800 | lo
    return hw1.to_bytes(2, "little") + hw2.to_bytes(2, "little")


def is_thumb_add_imm0_into_r0(instr: int) -> bool:
    op = (instr >> 11) & 0x1F
    imm3 = (instr >> 6) & 0x07
    rd = instr & 0x07
    return op == 0x03 and imm3 == 0 and rd == 0


def find_code_cave_near(data: bytearray, branch_from: int, required_size: int) -> int:
    if required_size <= 0:
        raise ValueError("Internal error: required code cave size must be positive.")
    if required_size > len(data):
        raise ValueError("ROM too small for canonical reroll hook payload.")

    low = max(0, branch_from + THUMB_BL_MIN_DELTA)
    high = min(len(data) - required_size, branch_from + THUMB_BL_MAX_DELTA)
    low = (low + 3) & ~0x3
    high &= ~0x3
    if high < low:
        raise ValueError("No reachable code cave range for canonical reroll hook.")

    pad_ff = bytes([0xFF]) * required_size
    pad_00 = bytes([0x00]) * required_size

    for off in range(high, low - 1, -4):
        block = bytes(data[off : off + required_size])
        if block == pad_ff or block == pad_00:
            return off

    for off in range(high, low - 1, -4):
        block = data[off : off + required_size]
        if all(b in (0x00, 0xFF) for b in block):
            return off

    raise ValueError(
        f"Could not find a reachable blank code cave near 0x{branch_from:06X} "
        f"(need {required_size} bytes)."
    )


def _match_halfwords(data: bytearray, offset: int, words: tuple[int, ...]) -> bool:
    if offset < 0 or offset + (2 * len(words)) > len(data):
        return False
    return all(read_halfword(data, offset + (i * 2)) == words[i] for i in range(len(words)))


def find_create_mon_start(data: bytearray, cmp_offset: int) -> int:
    create_mon_sig = (0xB5F0, 0x4647, 0xB480, 0xB087, 0x4680)
    window_start = max(0, cmp_offset - 0x240)
    window_end = min(len(data) - (2 * len(create_mon_sig)), cmp_offset + 0x80)

    create_mon_start = -1
    for off in range(window_start, window_end + 1, 2):
        if _match_halfwords(data, off, create_mon_sig):
            create_mon_start = off

    if create_mon_start < 0:
        raise ValueError(
            f"Canonical reroll validation failed near 0x{cmp_offset:06X}: "
            "could not locate CreateMon prologue."
        )
    return create_mon_start


def find_canonical_create_mon_layout(data: bytearray, cmp_offset: int) -> tuple[int, int]:
    # Nearby function prologues are stable in all supported Gen 3 ROMs:
    # - CreateMon:    push {r4-r7,lr}; mov r7,r8; push {r7}; sub sp,#0x1c; mov r8,r0
    # - CreateBoxMon: push {r4-r7,lr}; mov r7,sl; mov r6,sb; mov r5,r8; push {r5-r7}
    create_box_sig = (0xB5F0, 0x4657, 0x464E, 0x4645, 0xB4E0)

    window_start = max(0, cmp_offset - 0x240)
    window_end = min(len(data) - (2 * len(create_box_sig)), cmp_offset + 0x80)

    create_mon_start = find_create_mon_start(data, cmp_offset)
    create_box_start = -1
    for off in range(window_start, window_end + 1, 2):
        if _match_halfwords(data, off, create_box_sig):
            create_box_start = off

    if create_box_start < 0:
        raise ValueError(
            f"Canonical reroll validation failed near 0x{cmp_offset:06X}: "
            "could not locate CreateMon/CreateBoxMon prologues."
        )

    create_box_call = -1
    scan_end = min(len(data) - 4, create_mon_start + 0x80)
    for off in range(create_mon_start, scan_end, 2):
        try:
            target = decode_thumb_bl_target(data, off)
        except ValueError:
            continue
        if target == create_box_start:
            create_box_call = off
            break

    if create_box_call < 0:
        raise ValueError(
            f"Canonical reroll validation failed near 0x{cmp_offset:06X}: "
            "could not locate CreateMon -> CreateBoxMon callsite."
        )

    # Expected CreateMon sequence around callsite:
    #   ... mov r0,r8 ; str r3,[sp,#0x18] ; bl <helper>
    #   ... str r4,[sp,#0] ; str r7,[sp,#4] ; str r5,[sp,#8] ; ldr r0,[sp,#0x40] ; str r0,[sp,#0x0c]
    #   mov r0,r8 ; adds r1,r6,#0 ; add r2,sp,#0x10 ; ldrb r2,[r2] ; ldr r3,[sp,#0x18] ; bl CreateBoxMon
    #   mov r0,r8 ; movs r1,#0x38 ; add r2,sp,#0x10 ; bl SetMonData
    pre_helper_sig = (0x4640, 0x9306)
    if not _match_halfwords(data, create_box_call - 0x1C, pre_helper_sig):
        raise ValueError(
            f"Canonical reroll validation failed at 0x{create_box_call - 0x1C:06X}: "
            "unexpected CreateMon pre-helper sequence."
        )
    pre_sig = (0x4640, 0x1C31, 0xAA04, 0x7812, 0x9B06)
    if not _match_halfwords(data, create_box_call - 0x0A, pre_sig):
        raise ValueError(
            f"Canonical reroll validation failed at 0x{create_box_call - 0x0A:06X}: "
            "unexpected CreateMon argument setup sequence."
        )
    arg_reload_sig = (0x9400, 0x9701, 0x9502, 0x9810, 0x9003)
    if not _match_halfwords(data, create_box_call - 0x14, arg_reload_sig):
        raise ValueError(
            f"Canonical reroll validation failed at 0x{create_box_call - 0x14:06X}: "
            "unexpected CreateMon stack-argument reload sequence."
        )

    hook_callsite = create_box_call + 4
    if (
        read_halfword(data, hook_callsite) != 0x4640
        or read_halfword(data, hook_callsite + 2) != 0x2138
        or read_halfword(data, hook_callsite + 4) != 0xAA04
    ):
        raise ValueError(
            f"Canonical reroll validation failed at 0x{hook_callsite:06X}: "
            "unexpected post-CreateBoxMon sequence."
        )

    # Retry from the full pre-helper block so CreateMon replays the same setup as the first attempt.
    retry_target = create_box_call - 0x1C

    return hook_callsite, retry_target


def find_fixed_personality_wrapper_sites(
    data: bytearray,
    create_mon_start: int,
) -> list[tuple[WrapperHookLayout, int, int]]:
    sites: list[tuple[WrapperHookLayout, int, int]] = []

    for layout in FIXED_WRAPPER_LAYOUTS:
        wrapper_start = create_mon_start + layout.start_delta
        if wrapper_start < 0 or wrapper_start + (2 * len(layout.start_sig)) > len(data):
            raise ValueError(
                f"Canonical reroll validation failed near 0x{create_mon_start:06X}: "
                f"{layout.name} is outside ROM bounds."
            )
        if not _match_halfwords(data, wrapper_start, layout.start_sig):
            raise ValueError(
                f"Canonical reroll validation failed at 0x{wrapper_start:06X}: "
                f"unexpected {layout.name} prologue."
            )

        create_mon_call = -1
        scan_end = min(len(data) - 4, wrapper_start + 0x100)
        for off in range(wrapper_start, scan_end, 2):
            try:
                target = decode_thumb_bl_target(data, off)
            except ValueError:
                continue
            if target == create_mon_start:
                create_mon_call = off
                break

        if create_mon_call < 0:
            raise ValueError(
                f"Canonical reroll validation failed near 0x{wrapper_start:06X}: "
                f"could not locate {layout.name} -> CreateMon callsite."
            )

        pre_sig_start = create_mon_call - layout.pre_sig_back
        if not _match_halfwords(data, pre_sig_start, layout.pre_sig):
            raise ValueError(
                f"Canonical reroll validation failed at 0x{pre_sig_start:06X}: "
                f"unexpected {layout.name} argument setup."
            )

        hook_callsite = create_mon_call + 4
        if not _match_halfwords(data, hook_callsite, layout.post_sig):
            raise ValueError(
                f"Canonical reroll validation failed at 0x{hook_callsite:06X}: "
                f"unexpected {layout.name} epilogue."
            )

        retry_target = wrapper_start + layout.retry_offset
        sites.append((layout, hook_callsite, retry_target))

    return sites


def find_frlg_gift_create_mon_sites(
    data: bytearray,
    create_mon_start: int,
) -> list[DirectPostCreateMonHookSite]:
    pre_sig = (0x2000, 0x9000, 0x9001, 0x9002, 0x9003, 0x1C38, 0x1C31, 0x1C22, 0x2320)
    post_sig = (0xA804, 0x4641, 0x7001, 0x0E2D, 0x7045)
    sites: list[DirectPostCreateMonHookSite] = []

    for off in range(0, len(data) - 4, 2):
        try:
            target = decode_thumb_bl_target(data, off)
        except ValueError:
            continue
        if target != create_mon_start:
            continue
        if not _match_halfwords(data, off - 0x12, pre_sig):
            continue
        if not _match_halfwords(data, off + 4, post_sig):
            continue
        # The FR/LG gift/starter wrapper primes r0 just before the helper call
        # that leads into CreateMon. Retrying from the BL itself skips that setup
        # and reenters with stale state, so we must jump back two bytes earlier.
        retry_target = off - 0x1A
        if retry_target < 0:
            raise ValueError(
                f"Canonical reroll validation failed at 0x{off:06X}: FRLG gift retry target underflow."
            )
        sites.append(
            DirectPostCreateMonHookSite(
                name="FRLG script GiveMon wrapper",
                hook_callsite=off + 4,
                skip_return_offset=off + 4,
                retry_target=retry_target,
                # This wrapper reenters through the real caller path on retries,
                # so the retry counter must survive full wrapper reentry instead
                # of living on the local stack.
                counter_sp_word=None,
                counter_ewram_addr=HOOK_GIFT_COUNTER_EWRAM_ADDR,
                resume_halfwords=(0xA804, 0x4641),
                pokemon_reg=7,
            )
        )

    return sites


def find_frlg_starter_create_mon_sites(
    data: bytearray,
    create_mon_start: int,
) -> list[DirectPostCreateMonHookSite]:
    pre_sig = (0x9100, 0x9001, 0x2000, 0x9002, 0x9003, 0x1C10, 0x21C9, 0x1C32, 0x2320)
    post_sig = (0xB004, 0xBC70, 0xBC01, 0x4700)
    sites: list[DirectPostCreateMonHookSite] = []

    for off in range(0, len(data) - 4, 2):
        try:
            target = decode_thumb_bl_target(data, off)
        except ValueError:
            continue
        if target != create_mon_start:
            continue
        if not _match_halfwords(data, off - 0x12, pre_sig):
            continue
        if not _match_halfwords(data, off + 4, post_sig):
            continue
        retry_target = off - 0x1A
        if retry_target < 0:
            raise ValueError(
                f"Canonical reroll validation failed at 0x{off:06X}: FRLG starter retry target underflow."
            )
        sites.append(
            DirectPostCreateMonHookSite(
                name="FRLG starter direct CreateMon caller",
                hook_callsite=off + 4,
                skip_return_offset=off + 4,
                retry_target=retry_target,
                counter_sp_word=None,
                resume_halfwords=(0xB004, 0xBC70, 0xBC01, 0x4700),
                pokemon_reg=0,
                counter_reg=4,
            )
        )

    return sites


def find_frlg_alt_starter_create_mon_sites(
    data: bytearray,
    create_mon_start: int,
) -> list[DirectPostCreateMonHookSite]:
    pre_sig = (0x9000, 0x9001, 0x9002, 0x9003, 0x4640, 0x1C21, 0x1C2A, 0x2320)
    post_sig = (0x2E00, 0xD009, 0xA804, 0x7006, 0x1C01)
    done_sig = (0xB005, 0xBC08, 0x4698, 0xBCF0, 0xBC01, 0x4700)
    sites: list[DirectPostCreateMonHookSite] = []

    for off in range(0, len(data) - 4, 2):
        try:
            target = decode_thumb_bl_target(data, off)
        except ValueError:
            continue
        if target != create_mon_start:
            continue
        if not _match_halfwords(data, off - 0x10, pre_sig):
            continue
        if not _match_halfwords(data, off + 4, post_sig):
            continue
        if not _match_halfwords(data, off + 0x1C, done_sig):
            continue
        retry_target = off - 0x1A
        if retry_target < 0:
            raise ValueError(
                f"Canonical reroll validation failed at 0x{off:06X}: FRLG alt starter retry target underflow."
            )
        sites.append(
            DirectPostCreateMonHookSite(
                name="FRLG alternate starter CreateMon caller",
                # The alt caller has a small branch/set-data block immediately after
                # CreateMon. Patching there would require relocating a PC-relative
                # conditional branch, so hook the final epilogue instead.
                hook_callsite=off + 0x1C,
                skip_return_offset=off + 0x1C,
                retry_target=retry_target,
                # The alternate caller keeps r4-r7 live across the helper and retry path,
                # so use the saved r7 stack slot as counter storage and restore it on exit.
                counter_sp_word=9,
                resume_halfwords=done_sig,
                pokemon_reg=8,
                restore_sp_word_from_reg=(9, 7),
            )
        )

    return sites


def find_rs_starter_create_mon_sites(
    data: bytearray,
    create_mon_start: int,
) -> list[DirectPostCreateMonHookSite]:
    pre_sig = (0x218F, 0x0049, 0x9500, 0x9501, 0x9502, 0x9503, 0x1C20, 0x2202, 0x2320)
    post_sig = (0x9504, 0x1C20, 0x210C, 0xAA04)
    sites: list[DirectPostCreateMonHookSite] = []

    for off in range(0, len(data) - 4, 2):
        try:
            target = decode_thumb_bl_target(data, off)
        except ValueError:
            continue
        if target != create_mon_start:
            continue
        if not _match_halfwords(data, off - 0x12, pre_sig):
            continue
        if not _match_halfwords(data, off + 4, post_sig):
            continue
        retry_target = off - 0x18
        if retry_target < 0:
            raise ValueError(
                f"Canonical reroll validation failed at 0x{off:06X}: RS starter retry target underflow."
            )
        sites.append(
            DirectPostCreateMonHookSite(
                name="RS starter direct CreateMon caller",
                hook_callsite=off + 4,
                skip_return_offset=off + 4,
                retry_target=retry_target,
                counter_sp_word=5,
                resume_halfwords=(0x9504, 0x1C20),
                pokemon_reg=4,
            )
        )

    return sites



def find_secondary_create_box_wrapper_sites(
    data: bytearray,
    primary_create_box_call: int,
) -> list[tuple[int, int, int, int, tuple[int, ...]]]:
    create_box_start = decode_thumb_bl_target(data, primary_create_box_call)
    wrapper_pre_sig = (0x9500, 0x990E, 0x9101, 0x9302, 0x9910, 0x9103, 0x4649, 0x4642, 0x1C23)
    wrapper_post_sig = (0xB005, 0xBC18, 0x4698, 0x46A1, 0xBCF0, 0xBC01, 0x4700)
    sites: list[tuple[int, int, int, int, tuple[int, ...]]] = []

    for off in range(0, len(data) - 4, 2):
        if off == primary_create_box_call:
            continue
        try:
            target = decode_thumb_bl_target(data, off)
        except ValueError:
            continue
        if target != create_box_start:
            continue
        if not _match_halfwords(data, off - 0x12, wrapper_pre_sig):
            continue
        if not _match_halfwords(data, off + 4, wrapper_post_sig):
            continue
        sites.append((off + 4, off - 0x12, 2, 4, wrapper_post_sig[:2]))

    return sites

def canonical_cmp_site(spec: RomSpec) -> PatchSite:
    candidates = [s for s in spec.patch_sites if s.kind == "odds_minus_one" and s.default_value == 0x07]
    if not candidates:
        raise ValueError("Canonical patch site not found for this ROM.")
    return min(candidates, key=lambda s: s.offset)


def encode_thumb_b_cond(from_addr: int, target_addr: int, cond_code: int) -> bytes:
    delta = target_addr - (from_addr + 4)
    if delta % 2 != 0:
        raise ValueError(
            f"Conditional branch alignment error: 0x{from_addr:06X} -> 0x{target_addr:06X}"
        )
    if delta < -256 or delta > 254:
        raise ValueError(
            f"Conditional branch out of range: 0x{from_addr:06X} -> 0x{target_addr:06X}"
        )
    imm8 = (delta >> 1) & 0xFF
    hw = 0xD000 | ((cond_code & 0xF) << 8) | imm8
    return hw.to_bytes(2, "little")


def encode_thumb_b(from_addr: int, target_addr: int) -> bytes:
    delta = target_addr - (from_addr + 4)
    if delta % 2 != 0:
        raise ValueError(
            f"Branch alignment error: 0x{from_addr:06X} -> 0x{target_addr:06X}"
        )
    if delta < -2048 or delta > 2046:
        raise ValueError(
            f"Branch out of range: 0x{from_addr:06X} -> 0x{target_addr:06X}"
        )
    imm11 = (delta >> 1) & 0x7FF
    hw = 0xE000 | imm11
    return hw.to_bytes(2, "little")


def build_generation_interrupt_guard(cave_offset: int, create_box_target: int) -> bytes:
    """Call retail CreateBoxMon without interrupt-side RNG interleaving."""
    # Keep interrupts enabled between attempts. Masking a whole reroll loop
    # would unnecessarily delay audio/video servicing for many generations.
    halfwords = [
        0xB570,  # push {r4-r6,lr}
        0xB084,  # sub sp,#0x10 (outgoing stack arguments)
    ]
    for word in range(4):
        halfwords.extend((0x9E08 + word, 0x9600 + word))
    literal_pos = cave_offset + 2 * len(halfwords)
    halfwords.extend((0x4D00, 0x882C, 0x2600, 0x802E))  # r5=IME; r4=*IME; *IME=0
    hook = bytearray(b''.join(hw.to_bytes(2, 'little') for hw in halfwords))
    hook.extend(encode_thumb_bl(cave_offset + len(hook), create_box_target))
    for hw in (0x802C, 0xB004, 0xBC70, 0xBC02, 0x4708):
        hook.extend(hw.to_bytes(2, 'little'))  # restore IME, stack, registers, return
    while len(hook) % 4:
        hook.extend(b'\xC0\x46')
    literal_addr = cave_offset + len(hook)
    pc_base = (literal_pos + 4) & ~3
    hook[literal_pos - cave_offset:literal_pos - cave_offset + 2] = (
        0x4D00 | ((literal_addr - pc_base) // 4)
    ).to_bytes(2, 'little')
    hook.extend((0x04000208).to_bytes(4, 'little'))  # REG_IME
    return bytes(hook)


def build_canonical_create_mon_hook(
    cave_offset: int,
    retry_target: int,
    rerolls_remaining: int,
    counter_sp_word: int,
    restore_r3_sp_word: int,
    resume_halfwords: tuple[int, ...],
    skip_caller_returns: tuple[int, ...],
    skip_mode: str = "all",
    debug_trace_tag: int | None = None,
) -> bytes:
    hook = bytearray()
    labels: dict[str, int] = {}
    fixups: list[tuple[str, int, str, int]] = []

    def cur_addr() -> int:
        return cave_offset + len(hook)

    def emit_hw(value: int) -> None:
        hook.extend((value & 0xFFFF).to_bytes(2, "little"))

    def mark(name: str) -> None:
        labels[name] = cur_addr()

    def emit_ldr_literal(rd: int, label: str) -> None:
        pos = cur_addr()
        emit_hw(0x4800 | ((rd & 0x7) << 8))
        fixups.append(("ldr", pos, label, rd))

    def emit_b_cond(cond_code: int, label: str) -> None:
        pos = cur_addr()
        emit_hw(0xD000 | ((cond_code & 0xF) << 8))
        fixups.append(("bcond", pos, label, cond_code))

    def emit_b(label: str) -> None:
        pos = cur_addr()
        emit_hw(0xE000)
        fixups.append(("b", pos, label, 0))

    def emit_trace_count_increment(base_reg: int, count_reg: int, offset: int) -> None:
        emit_hw(encode_thumb_ldr_imm(count_reg, base_reg, offset))
        emit_hw(encode_thumb_add_imm(count_reg, 1))
        emit_hw(encode_thumb_str_imm(count_reg, base_reg, offset))

    def emit_primary_trace_runtime_reset(base_reg: int, scratch_reg: int) -> None:
        emit_hw(0x2300 | (scratch_reg & 0x7))  # movs scratch,#0
        for offset in (
            0x0C,  # retry flag
            0x10,  # done flag
            0x24,  # shiny flag
            DEBUG_TRACE_COUNT_ENTRY_OFFSET,
            DEBUG_TRACE_COUNT_RETRY_OFFSET,
            DEBUG_TRACE_COUNT_DONE_OFFSET,
            DEBUG_TRACE_COUNT_SHINY_OFFSET,
            DEBUG_TRACE_COUNT_OWNER_BLOCK_OFFSET,
        ):
            emit_hw(encode_thumb_str_imm(scratch_reg, base_reg, offset))

    emit_ldr_literal(0, "owner_flag_addr")
    emit_hw(0x6801)  # ldr r1,[r0]
    emit_hw(0x2900)  # cmp r1,#0
    if debug_trace_tag is not None:
        emit_b_cond(0, "owner_clear")  # beq owner_clear
        emit_ldr_literal(0, "trace_addr")
        emit_trace_count_increment(0, 1, DEBUG_TRACE_COUNT_OWNER_BLOCK_OFFSET)
        emit_b("done")
        mark("owner_clear")
    else:
        emit_b_cond(0, "owner_clear")
        emit_b("done")
        mark("owner_clear")

    if skip_mode not in {"all", "fixed-only"}:
        raise ValueError(f"Unsupported primary hook skip mode: {skip_mode}")
    if skip_mode == "fixed-only":
        # Diagnostic mode: preserve the older behavior where the primary hook
        # only yields to outer caller-specific hooks when r4 marks the
        # fixed-personality side. This is useful for isolating whether the newer
        # universal skip ownership logic is suppressing outer FR/LG liveness.
        emit_hw(0x2C00)  # cmp r4,#0
        emit_b_cond(0, "pid_check")  # beq pid_check
    emit_hw(0x980C)  # ldr r0,[sp,#0x30] (saved caller return address)
    for idx, _ in enumerate(skip_caller_returns):
        emit_ldr_literal(1, f"skip_return_{idx}")
        emit_hw(0x4288)  # cmp r0,r1
        emit_b_cond(0, "done")  # beq done (handled by an outer caller-specific hook)
    mark("pid_check")
    emit_hw(0x4640)  # mov r0,r8 (struct Pokemon *)
    emit_hw(0x6802)  # ldr r2,[r0]    (PID)
    emit_hw(0x6843)  # ldr r3,[r0,#4] (OTID)
    if debug_trace_tag is not None:
        emit_ldr_literal(0, "trace_addr")
        emit_ldr_literal(1, "trace_magic")
        emit_hw(encode_thumb_str_imm(1, 0, 0x00))
        emit_ldr_literal(1, "trace_tag")
        emit_hw(encode_thumb_str_imm(1, 0, 0x04))
        emit_ldr_literal(1, "trace_entry")
        emit_hw(encode_thumb_str_imm(1, 0, 0x08))
        emit_hw(encode_thumb_str_imm(2, 0, 0x14))
        emit_hw(encode_thumb_str_imm(3, 0, 0x18))
        emit_hw(0x990C)  # ldr r1,[sp,#0x30] (saved caller return address)
        emit_hw(encode_thumb_str_imm(1, 0, 0x20))
        emit_trace_count_increment(0, 1, DEBUG_TRACE_COUNT_ENTRY_OFFSET)
    emit_hw(0x0C11)  # lsr r1,r2,#16
    emit_hw(0x4051)  # eor r1,r2
    emit_hw(0x0C18)  # lsr r0,r3,#16
    emit_hw(0x4058)  # eor r0,r3
    emit_hw(0x4041)  # eor r1,r0
    emit_hw(0x0409)  # lsl r1,r1,#16
    emit_hw(0x0C09)  # lsr r1,r1,#16
    emit_hw(0x2907)  # cmp r1,#7
    emit_b_cond(9, "shiny_done")  # bls shiny_done (already shiny)

    # Use a caller-specific stack slot so retries persist without clobbering live args.
    emit_hw(0x9800 | (counter_sp_word & 0xFF))  # ldr r0,[sp,#counter_slot]
    emit_hw(0x0C01)  # lsr r1,r0,#16
    emit_ldr_literal(2, "counter_magic_hi")
    emit_hw(0x4291)  # cmp r1,r2
    emit_b_cond(0, "counter_ready")  # beq counter_ready
    if debug_trace_tag is not None:
        emit_ldr_literal(1, "trace_addr")
        emit_primary_trace_runtime_reset(1, 3)
    emit_ldr_literal(0, "counter_init")
    emit_hw(0x9000 | (counter_sp_word & 0xFF))  # str r0,[sp,#counter_slot]

    mark("counter_ready")
    emit_hw(0x0401)  # lsl r1,r0,#16 (isolates low-16 retry counter)
    emit_hw(0x2900)  # cmp r1,#0
    emit_b_cond(0, "done")  # beq done (no retries left)
    emit_hw(0x3801)  # subs r0,#1
    emit_hw(0x9000 | (counter_sp_word & 0xFF))  # str r0,[sp,#counter_slot]
    emit_hw(0x9B00 | (restore_r3_sp_word & 0xFF))  # ldr r3,[sp,#restore_slot]
    if debug_trace_tag is not None:
        emit_ldr_literal(1, "trace_addr")
        emit_ldr_literal(2, "trace_retry")
        emit_hw(encode_thumb_str_imm(2, 1, 0x0C))
        emit_hw(encode_thumb_str_imm(0, 1, 0x1C))
        emit_trace_count_increment(1, 3, DEBUG_TRACE_COUNT_RETRY_OFFSET)
    emit_ldr_literal(0, "retry_addr")
    emit_hw(0x4700)  # bx r0 (jump back to caller retry-entry block)

    mark("shiny_done")
    if debug_trace_tag is not None:
        emit_ldr_literal(0, "trace_addr")
        emit_ldr_literal(1, "trace_shiny")
        emit_hw(encode_thumb_str_imm(1, 0, 0x24))
        emit_trace_count_increment(0, 1, DEBUG_TRACE_COUNT_SHINY_OFFSET)
    emit_b("done")

    mark("done")
    if debug_trace_tag is not None:
        emit_ldr_literal(0, "trace_addr")
        emit_ldr_literal(1, "trace_done")
        emit_hw(encode_thumb_str_imm(1, 0, 0x10))
        emit_trace_count_increment(0, 1, DEBUG_TRACE_COUNT_DONE_OFFSET)
    for hw in resume_halfwords:
        emit_hw(hw)
    emit_hw(0x4770)  # bx lr

    while len(hook) % 4 != 0:
        emit_hw(0x46C0)  # nop

    mark("retry_addr")
    hook.extend((((ROM_EXEC_BASE + retry_target) | 1) & 0xFFFFFFFF).to_bytes(4, "little"))
    mark("counter_init")
    counter_value = 0xA5A50000 | (max(0, rerolls_remaining) & 0xFFFF)
    hook.extend(counter_value.to_bytes(4, "little"))
    mark("counter_magic_hi")
    hook.extend((0x0000A5A5).to_bytes(4, "little"))
    mark("owner_flag_addr")
    hook.extend((HOOK_OWNER_FLAG_EWRAM_ADDR & 0xFFFFFFFF).to_bytes(4, "little"))
    if debug_trace_tag is not None:
        mark("trace_addr")
        hook.extend((DEBUG_TRACE_PRIMARY_EWRAM_ADDR & 0xFFFFFFFF).to_bytes(4, "little"))
        mark("trace_magic")
        hook.extend((DEBUG_TRACE_MAGIC & 0xFFFFFFFF).to_bytes(4, "little"))
        mark("trace_tag")
        hook.extend((debug_trace_tag & 0xFFFFFFFF).to_bytes(4, "little"))
        mark("trace_entry")
        hook.extend((DEBUG_TRACE_FLAG_ENTRY & 0xFFFFFFFF).to_bytes(4, "little"))
        mark("trace_retry")
        hook.extend((DEBUG_TRACE_FLAG_RETRY & 0xFFFFFFFF).to_bytes(4, "little"))
        mark("trace_done")
        hook.extend((DEBUG_TRACE_FLAG_DONE & 0xFFFFFFFF).to_bytes(4, "little"))
        mark("trace_shiny")
        hook.extend((DEBUG_TRACE_FLAG_SHINY & 0xFFFFFFFF).to_bytes(4, "little"))
    for idx, skip_return in enumerate(skip_caller_returns):
        mark(f"skip_return_{idx}")
        hook.extend((skip_return & 0xFFFFFFFF).to_bytes(4, "little"))

    for kind, pos, label, extra in fixups:
        if label not in labels:
            raise ValueError(f"Internal hook fixup error: missing label {label}")
        target = labels[label]
        idx = pos - cave_offset
        if kind == "ldr":
            pc_aligned = (pos + 4) & ~0x3
            delta = target - pc_aligned
            if delta < 0 or delta % 4 != 0 or delta > 1020:
                raise ValueError(
                    f"Literal load out of range at 0x{pos:06X} -> 0x{target:06X}"
                )
            imm8 = delta // 4
            hw = 0x4800 | ((extra & 0x7) << 8) | imm8
            hook[idx : idx + 2] = hw.to_bytes(2, "little")
        elif kind == "bcond":
            hook[idx : idx + 2] = encode_thumb_b_cond(pos, target, extra)
        elif kind == "b":
            hook[idx : idx + 2] = encode_thumb_b(pos, target)
        else:
            raise ValueError(f"Internal hook fixup kind error: {kind}")

    return bytes(hook)


def build_canonical_wrapper_hook(
    cave_offset: int,
    retry_target: int,
    rerolls_remaining: int,
    counter_sp_word: int,
    done_halfwords: tuple[int, ...],
    pokemon_reg: int | None = None,
    pokemon_sp_word: int | None = None,
    restore_sp_word_from_reg: tuple[int, int] | None = None,
) -> bytes:
    hook = bytearray()
    labels: dict[str, int] = {}
    fixups: list[tuple[str, int, str, int]] = []
    mov_r0_from_high = {8: 0x4640, 9: 0x4648, 10: 0x4650}

    if (pokemon_reg is None) == (pokemon_sp_word is None):
        raise ValueError("Wrapper hook requires exactly one Pokemon source.")

    def cur_addr() -> int:
        return cave_offset + len(hook)

    def emit_hw(value: int) -> None:
        hook.extend((value & 0xFFFF).to_bytes(2, "little"))

    def mark(name: str) -> None:
        labels[name] = cur_addr()

    def emit_ldr_literal(rd: int, label: str) -> None:
        pos = cur_addr()
        emit_hw(0x4800 | ((rd & 0x7) << 8))
        fixups.append(("ldr", pos, label, rd))

    def emit_b_cond(cond_code: int, label: str) -> None:
        pos = cur_addr()
        emit_hw(0xD000 | ((cond_code & 0xF) << 8))
        fixups.append(("bcond", pos, label, cond_code))

    if pokemon_reg is not None:
        if pokemon_reg not in mov_r0_from_high:
            raise ValueError(f"Unsupported wrapper Pokemon register r{pokemon_reg}.")
        emit_hw(mov_r0_from_high[pokemon_reg])
    else:
        emit_hw(0x9800 | (pokemon_sp_word & 0xFF))
    emit_hw(0x6802)  # ldr r2,[r0]    (PID)
    emit_hw(0x6843)  # ldr r3,[r0,#4] (OTID)
    emit_hw(0x0C11)  # lsr r1,r2,#16
    emit_hw(0x4051)  # eor r1,r2
    emit_hw(0x0C18)  # lsr r0,r3,#16
    emit_hw(0x4058)  # eor r0,r3
    emit_hw(0x4041)  # eor r1,r0
    emit_hw(0x0409)  # lsl r1,r1,#16
    emit_hw(0x0C09)  # lsr r1,r1,#16
    emit_hw(0x2907)  # cmp r1,#7
    emit_b_cond(9, "shiny_done")  # bls shiny_done (already shiny)

    emit_hw(0x9800 | (counter_sp_word & 0xFF))  # ldr r0,[sp,#counter_slot]
    emit_hw(0x0C01)  # lsr r1,r0,#16
    emit_ldr_literal(2, "counter_magic_hi")
    emit_hw(0x4291)  # cmp r1,r2
    emit_b_cond(0, "counter_ready")  # beq counter_ready
    emit_ldr_literal(0, "counter_init")
    emit_hw(0x9000 | (counter_sp_word & 0xFF))  # str r0,[sp,#counter_slot]

    mark("counter_ready")
    emit_hw(0x0401)  # lsl r1,r0,#16
    emit_hw(0x2900)  # cmp r1,#0
    emit_b_cond(0, "done")  # beq done
    emit_hw(0x3801)  # subs r0,#1
    emit_hw(0x9000 | (counter_sp_word & 0xFF))  # str r0,[sp,#counter_slot]
    emit_ldr_literal(0, "retry_addr")
    emit_hw(0x4700)  # bx r0

    mark("shiny_done")
    mark("done")
    if restore_sp_word_from_reg is not None:
        restore_sp_word, restore_reg = restore_sp_word_from_reg
        if restore_reg not in mov_r0_from_high:
            raise ValueError(f"Unsupported wrapper restore register r{restore_reg}.")
        emit_hw(mov_r0_from_high[restore_reg])
        emit_hw(0x9000 | (restore_sp_word & 0xFF))
    for hw in done_halfwords:
        emit_hw(hw)

    while len(hook) % 4 != 0:
        emit_hw(0x46C0)  # nop

    mark("retry_addr")
    hook.extend((((ROM_EXEC_BASE + retry_target) | 1) & 0xFFFFFFFF).to_bytes(4, "little"))
    mark("counter_init")
    counter_value = 0xA5A50000 | (max(0, rerolls_remaining) & 0xFFFF)
    hook.extend(counter_value.to_bytes(4, "little"))
    mark("counter_magic_hi")
    hook.extend((0x0000A5A5).to_bytes(4, "little"))

    for kind, pos, label, extra in fixups:
        if label not in labels:
            raise ValueError(f"Internal hook fixup error: missing label {label}")
        target = labels[label]
        idx = pos - cave_offset
        if kind == "ldr":
            pc_aligned = (pos + 4) & ~0x3
            delta = target - pc_aligned
            if delta < 0 or delta % 4 != 0 or delta > 1020:
                raise ValueError(
                    f"Literal load out of range at 0x{pos:06X} -> 0x{target:06X}"
                )
            imm8 = delta // 4
            hw = 0x4800 | ((extra & 0x7) << 8) | imm8
            hook[idx : idx + 2] = hw.to_bytes(2, "little")
        elif kind == "bcond":
            hook[idx : idx + 2] = encode_thumb_b_cond(pos, target, extra)
        else:
            raise ValueError(f"Internal hook fixup kind error: {kind}")

    return bytes(hook)


def encode_thumb_mov_r0_from_reg(reg: int) -> int:
    if 0 <= reg <= 7:
        return 0x1C00 | ((reg & 0x7) << 3)
    high_reg_map = {8: 0x4640, 9: 0x4648, 10: 0x4650}
    if reg in high_reg_map:
        return high_reg_map[reg]
    raise ValueError(f"Unsupported Pokemon register r{reg}.")


def encode_thumb_mov_reg_from_r0(reg: int) -> int:
    if 0 <= reg <= 7:
        return 0x1C00 | (reg & 0x7)
    high_reg_map = {8: 0x4680, 9: 0x4688, 10: 0x4690}
    if reg in high_reg_map:
        return high_reg_map[reg]
    raise ValueError(f"Unsupported destination register r{reg}.")


def encode_thumb_str_imm(rd: int, rb: int, imm: int) -> int:
    if not (0 <= rd <= 7 and 0 <= rb <= 7):
        raise ValueError("Thumb STR immediate only supports low registers.")
    if imm < 0 or imm % 4 != 0 or imm > 124:
        raise ValueError(f"Unsupported STR immediate offset: {imm}")
    imm5 = imm // 4
    return 0x6000 | ((imm5 & 0x1F) << 6) | ((rb & 0x7) << 3) | (rd & 0x7)


def encode_thumb_ldr_imm(rd: int, rb: int, imm: int) -> int:
    if not (0 <= rd <= 7 and 0 <= rb <= 7):
        raise ValueError("Thumb LDR immediate only supports low registers.")
    if imm < 0 or imm % 4 != 0 or imm > 124:
        raise ValueError(f"Unsupported LDR immediate offset: {imm}")
    imm5 = imm // 4
    return 0x6800 | ((imm5 & 0x1F) << 6) | ((rb & 0x7) << 3) | (rd & 0x7)


def encode_thumb_add_imm(rd: int, imm: int) -> int:
    if not 0 <= rd <= 7:
        raise ValueError("Thumb ADD immediate only supports low registers.")
    if not 0 <= imm <= 0xFF:
        raise ValueError(f"Unsupported ADD immediate: {imm}")
    return 0x3000 | ((rd & 0x7) << 8) | (imm & 0xFF)


def build_canonical_post_call_hook(
    cave_offset: int,
    retry_target: int,
    rerolls_remaining: int,
    counter_sp_word: int | None,
    counter_ewram_addr: int | None,
    resume_halfwords: tuple[int, ...],
    pokemon_reg: int,
    restore_sp_word_from_reg: tuple[int, int] | None = None,
    counter_reg: int | None = None,
    retry_call_target: int | None = None,
    retry_arg1_reg: int | None = None,
    retry_arg2_reg: int | None = None,
    retry_arg3_imm: int | None = None,
    debug_trace_tag: int | None = None,
    debug_trace_addr: int | None = None,
) -> bytes:
    hook = bytearray()
    labels: dict[str, int] = {}
    fixups: list[tuple[str, int, str, int]] = []

    counter_sources = (
        (1 if counter_sp_word is not None else 0)
        + (1 if counter_reg is not None else 0)
        + (1 if counter_ewram_addr is not None else 0)
    )
    if counter_sources != 1:
        raise ValueError("Post-call hook requires exactly one counter storage source.")

    def cur_addr() -> int:
        return cave_offset + len(hook)

    def emit_hw(value: int) -> None:
        hook.extend((value & 0xFFFF).to_bytes(2, "little"))

    def mark(name: str) -> None:
        labels[name] = cur_addr()

    def emit_ldr_literal(rd: int, label: str) -> None:
        pos = cur_addr()
        emit_hw(0x4800 | ((rd & 0x7) << 8))
        fixups.append(("ldr", pos, label, rd))

    def emit_b_cond(cond_code: int, label: str) -> None:
        pos = cur_addr()
        emit_hw(0xD000 | ((cond_code & 0xF) << 8))
        fixups.append(("bcond", pos, label, cond_code))

    def emit_b(label: str) -> None:
        pos = cur_addr()
        emit_hw(0xE000)
        fixups.append(("b", pos, label, 0))

    def emit_trace_count_increment(base_reg: int, count_reg: int, offset: int) -> None:
        emit_hw(encode_thumb_ldr_imm(count_reg, base_reg, offset))
        emit_hw(encode_thumb_add_imm(count_reg, 1))
        emit_hw(encode_thumb_str_imm(count_reg, base_reg, offset))

    def emit_gift_trace_runtime_reset(base_reg: int, scratch_reg: int) -> None:
        emit_hw(0x2300 | (scratch_reg & 0x7))  # movs scratch,#0
        for offset in (
            0x0C,  # retry flag
            0x10,  # done flag
            0x20,  # init flag
            0x24,  # ready flag
            0x28,  # shiny flag
            DEBUG_TRACE_COUNT_ENTRY_OFFSET,
            DEBUG_TRACE_COUNT_RETRY_OFFSET,
            DEBUG_TRACE_COUNT_DONE_OFFSET,
            DEBUG_TRACE_COUNT_SHINY_OFFSET,
            DEBUG_TRACE_COUNT_OWNER_BLOCK_OFFSET,
        ):
            emit_hw(encode_thumb_str_imm(scratch_reg, base_reg, offset))

    mark("pid_check")
    emit_hw(encode_thumb_mov_r0_from_reg(pokemon_reg))
    emit_hw(0x6802)  # ldr r2,[r0]    (PID)
    emit_hw(0x6843)  # ldr r3,[r0,#4] (OTID)
    if debug_trace_tag is not None:
        emit_ldr_literal(0, "trace_addr")
        emit_ldr_literal(1, "trace_magic")
        emit_hw(encode_thumb_str_imm(1, 0, 0x00))
        emit_ldr_literal(1, "trace_tag")
        emit_hw(encode_thumb_str_imm(1, 0, 0x04))
        emit_ldr_literal(1, "trace_entry")
        emit_hw(encode_thumb_str_imm(1, 0, 0x08))
        emit_hw(encode_thumb_str_imm(2, 0, 0x14))
        emit_hw(encode_thumb_str_imm(3, 0, 0x18))
        emit_trace_count_increment(0, 1, DEBUG_TRACE_COUNT_ENTRY_OFFSET)
    emit_hw(0x0C11)  # lsr r1,r2,#16
    emit_hw(0x4051)  # eor r1,r2
    emit_hw(0x0C18)  # lsr r0,r3,#16
    emit_hw(0x4058)  # eor r0,r3
    emit_hw(0x4041)  # eor r1,r0
    emit_hw(0x0409)  # lsl r1,r1,#16
    emit_hw(0x0C09)  # lsr r1,r1,#16
    emit_hw(0x2907)  # cmp r1,#7
    emit_b_cond(9, "shiny_done")  # bls shiny_done (already shiny)

    if counter_reg is not None:
        emit_hw(encode_thumb_mov_r0_from_reg(counter_reg))
    elif counter_ewram_addr is not None:
        emit_ldr_literal(2, "counter_addr")
        emit_hw(0x6810)  # ldr r0,[r2]
    else:
        emit_hw(0x9800 | (counter_sp_word & 0xFF))  # ldr r0,[sp,#counter_slot]
    emit_hw(0x0C01)  # lsr r1,r0,#16
    emit_ldr_literal(2, "counter_magic_hi")
    emit_hw(0x4291)  # cmp r1,r2
    emit_b_cond(0, "counter_ready_existing")  # beq counter_ready_existing
    if debug_trace_tag is not None:
        emit_ldr_literal(1, "trace_addr")
        emit_gift_trace_runtime_reset(1, 3)
        emit_ldr_literal(2, "trace_init")
        emit_hw(encode_thumb_str_imm(2, 1, 0x20))
    emit_ldr_literal(0, "counter_init")
    if counter_reg is not None:
        emit_hw(encode_thumb_mov_reg_from_r0(counter_reg))
    elif counter_ewram_addr is not None:
        emit_ldr_literal(2, "counter_addr")
        emit_hw(0x6010)  # str r0,[r2]
    else:
        emit_hw(0x9000 | (counter_sp_word & 0xFF))  # str r0,[sp,#counter_slot]
    emit_b("counter_ready")

    mark("counter_ready_existing")
    if debug_trace_tag is not None:
        emit_ldr_literal(1, "trace_addr")
        emit_ldr_literal(2, "trace_ready")
        emit_hw(encode_thumb_str_imm(2, 1, 0x24))

    mark("counter_ready")
    emit_hw(0x0401)  # lsl r1,r0,#16
    emit_hw(0x2900)  # cmp r1,#0
    emit_b_cond(0, "done")  # beq done
    emit_hw(0x3801)  # subs r0,#1
    if counter_reg is not None:
        emit_hw(encode_thumb_mov_reg_from_r0(counter_reg))
    elif counter_ewram_addr is not None:
        emit_ldr_literal(2, "counter_addr")
        emit_hw(0x6010)  # str r0,[r2]
    else:
        emit_hw(0x9000 | (counter_sp_word & 0xFF))  # str r0,[sp,#counter_slot]
    if debug_trace_tag is not None:
        emit_ldr_literal(1, "trace_addr")
        emit_ldr_literal(2, "trace_retry")
        emit_hw(encode_thumb_str_imm(2, 1, 0x0C))
        emit_hw(encode_thumb_str_imm(0, 1, 0x1C))
        emit_trace_count_increment(1, 3, DEBUG_TRACE_COUNT_RETRY_OFFSET)
    if retry_call_target is not None:
        if retry_arg1_reg is None or retry_arg2_reg is None or retry_arg3_imm is None:
            raise ValueError("Direct CreateMon retry loop requires retry arg registers and r3 immediate.")
        emit_hw(encode_thumb_mov_r0_from_reg(pokemon_reg))
        emit_hw(0x1C00 | ((retry_arg1_reg & 0x7) << 3) | 0x1)  # mov r1,rx
        emit_hw(0x1C00 | ((retry_arg2_reg & 0x7) << 3) | 0x2)  # mov r2,rx
        if not 0 <= retry_arg3_imm <= 0xFF:
            raise ValueError(f"Unsupported retry r3 immediate: {retry_arg3_imm}")
        emit_hw(0x2300 | (retry_arg3_imm & 0xFF))  # movs r3,#imm
        emit_ldr_literal(0, "owner_flag_addr")
        emit_hw(0x2101)  # movs r1,#1
        emit_hw(encode_thumb_str_imm(1, 0, 0x00))
        hook.extend(encode_thumb_bl(cur_addr(), retry_call_target))
        emit_ldr_literal(0, "owner_flag_addr")
        emit_hw(0x2100)  # movs r1,#0
        emit_hw(encode_thumb_str_imm(1, 0, 0x00))
        emit_b("pid_check")
    else:
        if counter_ewram_addr is not None:
            emit_ldr_literal(1, "owner_flag_addr")
            emit_hw(0x2001)  # movs r0,#1
            emit_hw(0x6008)  # str r0,[r1]
        emit_ldr_literal(0, "retry_addr")
        emit_hw(0x4700)  # bx r0

    mark("shiny_done")
    if debug_trace_tag is not None:
        emit_ldr_literal(0, "trace_addr")
        emit_ldr_literal(1, "trace_shiny")
        emit_hw(encode_thumb_str_imm(1, 0, 0x28))
        emit_trace_count_increment(0, 1, DEBUG_TRACE_COUNT_SHINY_OFFSET)
    emit_b("done")

    mark("done")
    if debug_trace_tag is not None:
        emit_ldr_literal(0, "trace_addr")
        emit_ldr_literal(1, "trace_done")
        emit_hw(encode_thumb_str_imm(1, 0, 0x10))
        emit_trace_count_increment(0, 1, DEBUG_TRACE_COUNT_DONE_OFFSET)
    if counter_ewram_addr is not None:
        emit_ldr_literal(1, "counter_addr")
        emit_hw(0x2000)  # movs r0,#0
        emit_hw(0x6008)  # str r0,[r1]
        emit_ldr_literal(1, "owner_flag_addr")
        emit_hw(0x6008)  # str r0,[r1]
    if restore_sp_word_from_reg is not None:
        restore_sp_word, restore_reg = restore_sp_word_from_reg
        emit_hw(encode_thumb_mov_r0_from_reg(restore_reg))
        emit_hw(0x9000 | (restore_sp_word & 0xFF))
    for hw in resume_halfwords:
        emit_hw(hw)
    emit_hw(0x4770)  # bx lr

    while len(hook) % 4 != 0:
        emit_hw(0x46C0)  # nop

    mark("retry_addr")
    hook.extend((((ROM_EXEC_BASE + retry_target) | 1) & 0xFFFFFFFF).to_bytes(4, "little"))
    mark("counter_init")
    counter_value = 0xA5A50000 | (max(0, rerolls_remaining) & 0xFFFF)
    hook.extend(counter_value.to_bytes(4, "little"))
    mark("counter_magic_hi")
    hook.extend((0x0000A5A5).to_bytes(4, "little"))
    if counter_ewram_addr is not None:
        mark("counter_addr")
        hook.extend((counter_ewram_addr & 0xFFFFFFFF).to_bytes(4, "little"))
    if retry_call_target is not None or counter_ewram_addr is not None:
        mark("owner_flag_addr")
        hook.extend((HOOK_OWNER_FLAG_EWRAM_ADDR & 0xFFFFFFFF).to_bytes(4, "little"))
    if debug_trace_tag is not None:
        if debug_trace_addr is None:
            debug_trace_addr = DEBUG_TRACE_EWRAM_ADDR
        mark("trace_addr")
        hook.extend((debug_trace_addr & 0xFFFFFFFF).to_bytes(4, "little"))
        mark("trace_magic")
        hook.extend((DEBUG_TRACE_MAGIC & 0xFFFFFFFF).to_bytes(4, "little"))
        mark("trace_tag")
        hook.extend((debug_trace_tag & 0xFFFFFFFF).to_bytes(4, "little"))
        mark("trace_entry")
        hook.extend((DEBUG_TRACE_FLAG_ENTRY & 0xFFFFFFFF).to_bytes(4, "little"))
        mark("trace_retry")
        hook.extend((DEBUG_TRACE_FLAG_RETRY & 0xFFFFFFFF).to_bytes(4, "little"))
        mark("trace_done")
        hook.extend((DEBUG_TRACE_FLAG_DONE & 0xFFFFFFFF).to_bytes(4, "little"))
        mark("trace_init")
        hook.extend((DEBUG_TRACE_FLAG_INIT & 0xFFFFFFFF).to_bytes(4, "little"))
        mark("trace_ready")
        hook.extend((DEBUG_TRACE_FLAG_READY & 0xFFFFFFFF).to_bytes(4, "little"))
        mark("trace_shiny")
        hook.extend((DEBUG_TRACE_FLAG_SHINY & 0xFFFFFFFF).to_bytes(4, "little"))

    for kind, pos, label, extra in fixups:
        if label not in labels:
            raise ValueError(f"Internal hook fixup error: missing label {label}")
        target = labels[label]
        idx = pos - cave_offset
        if kind == "ldr":
            pc_aligned = (pos + 4) & ~0x3
            delta = target - pc_aligned
            if delta < 0 or delta % 4 != 0 or delta > 1020:
                raise ValueError(
                    f"Literal load out of range at 0x{pos:06X} -> 0x{target:06X}"
                )
            imm8 = delta // 4
            hw = 0x4800 | ((extra & 0x7) << 8) | imm8
            hook[idx : idx + 2] = hw.to_bytes(2, "little")
        elif kind == "bcond":
            hook[idx : idx + 2] = encode_thumb_b_cond(pos, target, extra)
        elif kind == "b":
            hook[idx : idx + 2] = encode_thumb_b(pos, target)
        else:
            raise ValueError(f"Internal hook fixup kind error: {kind}")

    return bytes(hook)


def find_preferred_code_cave_near(
    data: bytearray,
    branch_from: int,
    required_size: int,
    preferred_branch_from: int | None = None,
) -> int:
    if preferred_branch_from is not None:
        try:
            cave_offset = find_code_cave_near(data, preferred_branch_from, required_size)
            encode_thumb_bl(branch_from, cave_offset)
            return cave_offset
        except ValueError:
            pass
    return find_code_cave_near(data, branch_from, required_size)


def patch_data_canonical(data: bytearray, spec: RomSpec, plan: OddsPlan) -> list[str]:
    cmp_site = canonical_cmp_site(spec)
    cmp_offset = cmp_site.offset
    hook_payload_size = 0x100

    cmp_hw = read_halfword(data, cmp_offset)
    if (cmp_hw & 0xFF00) != 0x2900:
        raise ValueError(
            f"Canonical reroll validation failed at 0x{cmp_offset:06X}: "
            f"expected cmp Rx,#imm (0x29xx), found 0x{cmp_hw:04X}."
        )

    create_mon_start = find_create_mon_start(data, cmp_offset)
    primary_hook_callsite, primary_retry_target = find_canonical_create_mon_layout(data, cmp_offset)
    if primary_hook_callsite < 0 or primary_hook_callsite + 4 > len(data):
        raise ValueError("ROM layout too small for canonical reroll hook patch.")

    wrapper_sites = find_fixed_personality_wrapper_sites(
        data,
        create_mon_start,
    )
    outer_direct_sites: list[DirectPostCreateMonHookSite] = []
    use_outer_wrapper_c = spec.game_code in {"BPRE", "BPGE"}
    if spec.game_code in {"BPRE", "BPGE"}:
        outer_direct_sites = find_frlg_gift_create_mon_sites(data, create_mon_start)
        outer_direct_sites.extend(find_frlg_starter_create_mon_sites(data, create_mon_start))
        outer_direct_sites.extend(find_frlg_alt_starter_create_mon_sites(data, create_mon_start))

    elif spec.game_code in {"AXVE", "AXPE"}:
        outer_direct_sites = find_rs_starter_create_mon_sites(data, create_mon_start)
    outer_wrapper_sites = [
        site for site in wrapper_sites
        if site[0].name != "fixed-personality wrapper C" or use_outer_wrapper_c
    ]
    skip_exclude_gift_direct = os.environ.get("KIRAPATCH_DEBUG_SKIP_GIFT_DIRECT", "").strip().lower() in {"1", "true", "yes", "on"}
    skip_wrapper_returns = os.environ.get("KIRAPATCH_DEBUG_SKIP_WRAPPER_RETURNS", "").strip().lower() not in {"1", "true", "yes", "on"}

    debug_filter = os.environ.get("KIRAPATCH_DEBUG_FRLG_STARTER_FILTER", "").strip().lower()
    primary_skip_mode = os.environ.get("KIRAPATCH_DEBUG_PRIMARY_SKIP_MODE", "").strip().lower() or "all"
    disable_secondary_wrapper_hooks = os.environ.get("KIRAPATCH_DEBUG_DISABLE_SECONDARY_WRAPPERS", "").strip().lower() in {"1", "true", "yes", "on"}
    trace_frlg_gift = os.environ.get("KIRAPATCH_DEBUG_TRACE_FRLG_GIFT", "").strip().lower() in {"1", "true", "yes", "on"}
    trace_primary_hook = os.environ.get("KIRAPATCH_DEBUG_TRACE_PRIMARY", "").strip().lower() in {"1", "true", "yes", "on"}
    trace_frlg_starters = os.environ.get("KIRAPATCH_DEBUG_TRACE_FRLG_STARTERS", "").strip().lower() in {"1", "true", "yes", "on"}
    include_gift_direct = os.environ.get("KIRAPATCH_DEBUG_INCLUDE_GIFT_DIRECT", "").strip().lower() in {"1", "true", "yes", "on"}
    def is_starter_direct(site: DirectPostCreateMonHookSite) -> bool:
        return site.name == "FRLG starter direct CreateMon caller"

    def is_starter_alt(site: DirectPostCreateMonHookSite) -> bool:
        return site.name == "FRLG alternate starter CreateMon caller"

    def is_gift_direct(site: DirectPostCreateMonHookSite) -> bool:
        return site.name == "FRLG script GiveMon wrapper"

    if spec.game_code == "BPRE" and not debug_filter:
        # FireRed starter signoff should stay on the GiveMon-owned outer reroll
        # path. Letting the primary CreateMon hook observe wrapper returns can
        # still produce mixed legality on otherwise identical 1/256 shiny runs,
        # so keep wrapper ownership self-contained in the shipping path. The
        # legacy starter-direct / alt callers remain available only for
        # debugging.
        outer_direct_sites = [site for site in outer_direct_sites if is_gift_direct(site)]

    if debug_filter and spec.game_code in {"BPRE", "BPGE"}:

        if debug_filter == "direct-only":
            outer_direct_sites = [site for site in outer_direct_sites if is_starter_direct(site)]
            outer_wrapper_sites = []
        elif debug_filter == "alt-only":
            outer_direct_sites = [site for site in outer_direct_sites if is_starter_alt(site)]
            outer_wrapper_sites = []
        elif debug_filter == "gift-only":
            outer_direct_sites = [site for site in outer_direct_sites if is_gift_direct(site)]
            outer_wrapper_sites = []
        elif debug_filter == "gift-wrappers":
            outer_direct_sites = [site for site in outer_direct_sites if is_gift_direct(site)]
        elif debug_filter == "gift-wrappers-primary":
            outer_direct_sites = [site for site in outer_direct_sites if is_gift_direct(site)]
            # Local FireRed starter canary: keep the fixed-personality wrappers
            # patched, but let the primary CreateMon hook continue to observe
            # their returns. This preserves the wrapper-side legality helpers
            # without forcing wrapper ownership over the final starter PID/IV
            # chain.
            skip_wrapper_returns = False
        elif debug_filter == "gift-direct":
            outer_direct_sites = [
                site for site in outer_direct_sites
                if is_gift_direct(site) or is_starter_direct(site)
            ]
            outer_wrapper_sites = []
        elif debug_filter == "wrappers-only":
            outer_direct_sites = []
        elif debug_filter == "no-wrappers":
            outer_wrapper_sites = []
        elif debug_filter == "no-gift":
            outer_direct_sites = [site for site in outer_direct_sites if not is_gift_direct(site)]
        elif debug_filter == "no-alt":
            outer_direct_sites = [site for site in outer_direct_sites if not is_starter_alt(site)]
        elif debug_filter == "no-direct":
            outer_direct_sites = [site for site in outer_direct_sites if not is_starter_direct(site)]
        elif debug_filter == "direct-alt":
            outer_direct_sites = [
                site for site in outer_direct_sites
                if is_starter_direct(site) or is_starter_alt(site)
            ]
            outer_wrapper_sites = []
        elif debug_filter != "all":
            raise ValueError(
                "Unsupported KIRAPATCH_DEBUG_FRLG_STARTER_FILTER value. "
                "Use one of: all, direct-only, alt-only, gift-only, gift-wrappers, gift-wrappers-primary, gift-direct, wrappers-only, "
                "no-wrappers, no-gift, no-alt, no-direct, direct-alt."
            )
    skip_wrapper_sites = outer_wrapper_sites
    # Ruby starters already have a dedicated direct CreateMon hook. Keeping the
    # fixed-personality wrappers out of the reroll path avoids the intro
    # Poochyena getting force-rerolled while we harden the starter path.
    if spec.game_code == "AXVE":
        outer_wrapper_sites = []
        skip_wrapper_sites = wrapper_sites
    skip_return_addrs = []
    if skip_wrapper_returns:
        skip_return_addrs.extend(
            ((ROM_EXEC_BASE + hook_callsite) | 1) & 0xFFFFFFFF
            for _, hook_callsite, _ in skip_wrapper_sites
        )
    skip_direct_sites = outer_direct_sites
    if skip_exclude_gift_direct:
        skip_direct_sites = [
            site for site in skip_direct_sites
            if site.name != "FRLG script GiveMon wrapper"
        ]
    skip_return_addrs.extend(
        ((ROM_EXEC_BASE + site.skip_return_offset) | 1) & 0xFFFFFFFF
        for site in skip_direct_sites
    )
    skip_caller_returns = tuple(skip_return_addrs)
    primary_create_box_call = primary_hook_callsite - 4
    create_box_target = decode_thumb_bl_target(data, primary_create_box_call)
    hook_sites: list[tuple[int, int, int, int, tuple[int, ...]]] = [
        (primary_hook_callsite, primary_retry_target, 5, 6, (0x4640, 0x2138))
    ]
    if not disable_secondary_wrapper_hooks:
        hook_sites.extend(find_secondary_create_box_wrapper_sites(data, primary_create_box_call))

    changes: list[str] = []
    if debug_filter and spec.game_code in {"BPRE", "BPGE"}:
        changes.append(f"[debug] FRLG starter hook filter: {debug_filter}")
    if primary_skip_mode != "all":
        changes.append(f"[debug] primary CreateMon skip mode: {primary_skip_mode}")
    if disable_secondary_wrapper_hooks:
        changes.append("[debug] secondary CreateBoxMon wrapper hooks disabled")
    if skip_exclude_gift_direct:
        changes.append("[debug] primary skip excludes FRLG GiveMon return")
    if not skip_wrapper_returns:
        changes.append("[debug] primary skip excludes wrapper returns")
    if trace_frlg_gift:
        changes.append("[debug] FRLG GiveMon hook trace enabled")
    if trace_primary_hook:
        changes.append("[debug] primary CreateMon hook trace enabled")
    if trace_frlg_starters:
        changes.append("[debug] FRLG starter outer hook trace enabled")
    if include_gift_direct:
        changes.append("[debug] FRLG GiveMon outer hook explicitly included")
    rerolls_remaining = max(0, plan.reroll_attempts - 1)

    for hook_callsite, retry_target, counter_sp_word, restore_r3_sp_word, resume_halfwords in hook_sites:
        cave_offset = find_code_cave_near(data, hook_callsite, hook_payload_size)
        cave = data[cave_offset : cave_offset + hook_payload_size]
        if any(b not in (0x00, 0xFF) for b in cave):
            raise ValueError(
                f"Code cave at 0x{cave_offset:06X} is not blank (not 0x00/0xFF)."
            )

        if resume_halfwords:
            orig_hw0 = read_halfword(data, hook_callsite)
            orig_hw1 = read_halfword(data, hook_callsite + 2)
            if orig_hw0 != resume_halfwords[0]:
                raise ValueError(
                    f"Canonical reroll validation failed at 0x{hook_callsite:06X}: "
                    f"expected 0x{resume_halfwords[0]:04X}, found 0x{orig_hw0:04X}."
                )
            if orig_hw1 != resume_halfwords[1]:
                raise ValueError(
                    f"Canonical reroll validation failed at 0x{hook_callsite + 2:06X}: "
                    f"expected 0x{resume_halfwords[1]:04X}, found 0x{orig_hw1:04X}."
                )
        else:
            if decode_thumb_bl_target(data, hook_callsite) != create_box_target:
                raise ValueError(
                    f"Canonical reroll validation failed at 0x{hook_callsite:06X}: "
                    "expected CreateBoxMon BL wrapper callsite."
                )

        hook = build_canonical_create_mon_hook(
            cave_offset=cave_offset,
            retry_target=retry_target,
            rerolls_remaining=rerolls_remaining,
            counter_sp_word=counter_sp_word,
            restore_r3_sp_word=restore_r3_sp_word,
            resume_halfwords=resume_halfwords,
            skip_caller_returns=skip_caller_returns,
            skip_mode=primary_skip_mode,
            debug_trace_tag=DEBUG_TRACE_TAG_PRIMARY if trace_primary_hook else None,
        )

        data[cave_offset : cave_offset + len(hook)] = hook
        data[hook_callsite : hook_callsite + 4] = encode_thumb_bl(hook_callsite, cave_offset)

        changes.append(
            f"0x{hook_callsite:06X}: replaced with BL 0x{cave_offset:06X} (canonical reroll hook)"
        )
        changes.append(
            f"0x{cave_offset:06X}: wrote {len(hook)}-byte canonical reroll hook "
            f"(reroll_attempts={plan.reroll_attempts}, retry_target=0x{retry_target:06X})"
        )

    for site in outer_direct_sites:
        orig_hw0 = read_halfword(data, site.hook_callsite)
        orig_hw1 = read_halfword(data, site.hook_callsite + 2)
        if orig_hw0 != site.resume_halfwords[0]:
            raise ValueError(
                f"Canonical reroll validation failed at 0x{site.hook_callsite:06X}: "
                f"expected 0x{site.resume_halfwords[0]:04X}, found 0x{orig_hw0:04X}."
            )
        if orig_hw1 != site.resume_halfwords[1]:
            raise ValueError(
                f"Canonical reroll validation failed at 0x{site.hook_callsite + 2:06X}: "
                f"expected 0x{site.resume_halfwords[1]:04X}, found 0x{orig_hw1:04X}."
            )

        cave_offset = find_preferred_code_cave_near(
            data,
            site.hook_callsite,
            hook_payload_size,
            preferred_branch_from=primary_hook_callsite,
        )
        cave = data[cave_offset : cave_offset + hook_payload_size]
        if any(b not in (0x00, 0xFF) for b in cave):
            raise ValueError(
                f"Code cave at 0x{cave_offset:06X} is not blank (not 0x00/0xFF)."
            )

        hook = build_canonical_post_call_hook(
            cave_offset=cave_offset,
            retry_target=site.retry_target,
            rerolls_remaining=rerolls_remaining,
            counter_sp_word=site.counter_sp_word,
            counter_ewram_addr=site.counter_ewram_addr,
            resume_halfwords=site.resume_halfwords,
            pokemon_reg=site.pokemon_reg,
            restore_sp_word_from_reg=site.restore_sp_word_from_reg,
            counter_reg=site.counter_reg,
            retry_call_target=site.retry_call_target,
            retry_arg1_reg=site.retry_arg1_reg,
            retry_arg2_reg=site.retry_arg2_reg,
            retry_arg3_imm=site.retry_arg3_imm,
            debug_trace_tag=(
                DEBUG_TRACE_TAG_GIFT
                if trace_frlg_gift and site.name == "FRLG script GiveMon wrapper"
                else DEBUG_TRACE_TAG_STARTER_DIRECT
                if trace_frlg_starters and site.name == "FRLG starter direct CreateMon caller"
                else DEBUG_TRACE_TAG_STARTER_ALT
                if trace_frlg_starters and site.name == "FRLG alternate starter CreateMon caller"
                else None
            ),
            debug_trace_addr=(
                DEBUG_TRACE_EWRAM_ADDR
                if trace_frlg_gift and site.name == "FRLG script GiveMon wrapper"
                else DEBUG_TRACE_STARTER_DIRECT_EWRAM_ADDR
                if trace_frlg_starters and site.name == "FRLG starter direct CreateMon caller"
                else DEBUG_TRACE_STARTER_ALT_EWRAM_ADDR
                if trace_frlg_starters and site.name == "FRLG alternate starter CreateMon caller"
                else None
            ),
        )
        data[cave_offset : cave_offset + len(hook)] = hook
        data[site.hook_callsite : site.hook_callsite + 4] = encode_thumb_bl(site.hook_callsite, cave_offset)

        changes.append(
            f"0x{site.hook_callsite:06X}: replaced with BL 0x{cave_offset:06X} "
            f"(canonical {site.name} hook)"
        )
        changes.append(
            f"0x{cave_offset:06X}: wrote {len(hook)}-byte canonical {site.name} hook "
            f"(reroll_attempts={plan.reroll_attempts}, retry_target=0x{site.retry_target:06X})"
        )

    for layout, wrapper_hook_callsite, wrapper_retry_target in outer_wrapper_sites:
        wrapper_cave_offset = find_code_cave_near(data, wrapper_hook_callsite, hook_payload_size)
        wrapper_cave = data[wrapper_cave_offset : wrapper_cave_offset + hook_payload_size]
        if any(b not in (0x00, 0xFF) for b in wrapper_cave):
            raise ValueError(
                f"Code cave at 0x{wrapper_cave_offset:06X} is not blank (not 0x00/0xFF)."
            )

        wrapper_hook = build_canonical_wrapper_hook(
            cave_offset=wrapper_cave_offset,
            retry_target=wrapper_retry_target,
            rerolls_remaining=rerolls_remaining,
            counter_sp_word=layout.counter_sp_word,
            done_halfwords=layout.done_halfwords,
            pokemon_reg=layout.pokemon_reg,
            pokemon_sp_word=layout.pokemon_sp_word,
            restore_sp_word_from_reg=layout.restore_sp_word_from_reg,
        )
        data[wrapper_cave_offset : wrapper_cave_offset + len(wrapper_hook)] = wrapper_hook
        data[wrapper_hook_callsite : wrapper_hook_callsite + 4] = encode_thumb_bl(
            wrapper_hook_callsite,
            wrapper_cave_offset,
        )
        changes.append(
            f"0x{wrapper_hook_callsite:06X}: replaced with BL 0x{wrapper_cave_offset:06X} "
            f"(canonical {layout.name} hook)"
        )
        changes.append(
            f"0x{wrapper_cave_offset:06X}: wrote {len(wrapper_hook)}-byte canonical {layout.name} hook "
            f"(reroll_attempts={plan.reroll_attempts}, retry_target=0x{wrapper_retry_target:06X})"
        )

    # A VBlank interrupt advances the same RNG used for PID/IV generation.
    # Replaying full CreateMon calls changes their phase relative to VBlank;
    # protect each retail CreateBoxMon call, not just the shiny acceptance test.
    guard_cave = find_code_cave_near(data, primary_create_box_call, 0x40)
    guard = build_generation_interrupt_guard(guard_cave, create_box_target)
    data[guard_cave:guard_cave + len(guard)] = guard
    data[primary_create_box_call:primary_create_box_call + 4] = encode_thumb_bl(
        primary_create_box_call, guard_cave,
    )
    changes.append(
        f"0x{primary_create_box_call:06X}: protected CreateBoxMon with "
        f"{len(guard)}-byte interrupt guard at 0x{guard_cave:06X}"
    )

    return changes

# ---------------------------------------------------------------------------
# pidloop: reroll only the personality value inside CreateBoxMon.
#
# Retail CreateBoxMon (pret pokefirered/pokeemerald/pokeruby src/pokemon.c):
#
#     personality = hasFixedPersonality ? fixedPersonality : Random32();
#     ... choose OT ID (player / preset / random-no-shiny) ...
#     ... SetBoxMonData calls, none of which use the RNG ...
#     iv1 = Random(); iv2 = Random();
#
# Replacing only the Random32() with a search for the next shiny PID pair
# (or the last pair allowed by the attempt cap) keeps the accepted PID halves
# and the two IV calls consecutive. The result is exactly the Pokemon vanilla
# code would have generated starting from a later RNG state, i.e. Method 1.
# The search runs on a private copy of the RNG state and the rest of
# CreateBoxMon is resumed at vanilla's point in the frame, so the VBlank
# Random() call cannot land between the PID and the IVs.
# Every caller that creates a Pokemon with a random personality (starters,
# gifts, statics, legendaries) goes through this one site.
#
# Fixed-personality callers (wild nature/gender wrappers, Method H) and
# preset/random OT IDs (trades, enemy trainers) are not rerolled here.
# ---------------------------------------------------------------------------


class ThumbAsm:
    """Minimal Thumb assembler: halfwords, labels, branches and a literal pool."""

    def __init__(self, origin: int):
        self.origin = origin  # ROM offset of the first byte
        self.code = bytearray()
        self.labels: dict[str, int] = {}
        self.fixups: list[tuple[int, str, str]] = []  # (pos, kind, label)
        self.pending: dict[str, int] = {}  # literals not yet placed, by label
        self.pool_id = 0

    def here(self) -> int:
        return self.origin + len(self.code)

    def hw(self, *values: int) -> None:
        for value in values:
            self.code.extend((value & 0xFFFF).to_bytes(2, "little"))

    def label(self, name: str) -> None:
        if name in self.labels:
            raise ValueError(f"duplicate label {name}")
        self.labels[name] = self.here()

    def b_cond(self, cond: int, label: str) -> None:
        self.fixups.append((len(self.code), f"bcond{cond}", label))
        self.hw(0xD000 | (cond << 8))

    def b(self, label: str) -> None:
        self.fixups.append((len(self.code), "b", label))
        self.hw(0xE000)

    def bl(self, target_offset: int) -> None:
        self.code.extend(encode_thumb_bl(self.here(), target_offset))

    def bl_label(self, label: str) -> None:
        self.fixups.append((len(self.code), "bl", label))
        self.hw(0xF000, 0xF800)

    def ldr_lit(self, rd: int, name: str, value: int) -> None:
        key = f"lit:{name}#{self.pool_id}"
        self.pending.setdefault(key, value & 0xFFFFFFFF)
        self.fixups.append((len(self.code), f"ldr{rd}", key))
        self.hw(0x4800 | (rd << 8))

    def flush_pool(self) -> None:
        """Place pending literals here. Call only after an unconditional branch or return."""
        if not self.pending:
            return
        if len(self.code) % 4:
            self.hw(0x46C0)
        for key, value in self.pending.items():
            self.labels[key] = self.here()
            self.code.extend(value.to_bytes(4, "little"))
        self.pending.clear()
        self.pool_id += 1

    def finish(self) -> bytes:
        self.flush_pool()
        for pos, kind, label in self.fixups:
            target = self.labels[label]
            addr = self.origin + pos
            if kind.startswith("bcond"):
                delta = (target - (addr + 4)) >> 1
                if not -128 <= delta <= 127:
                    raise ValueError(f"conditional branch to {label} out of range")
                value = 0xD000 | (int(kind[5:]) << 8) | (delta & 0xFF)
            elif kind == "bl":
                self.code[pos:pos + 4] = encode_thumb_bl(addr, target)
                continue
            elif kind == "b":
                delta = (target - (addr + 4)) >> 1
                if not -1024 <= delta <= 1023:
                    raise ValueError(f"branch to {label} out of range")
                value = 0xE000 | (delta & 0x7FF)
            else:  # ldr rd,[pc,#imm]
                rd = int(kind[3:])
                base = (addr + 4) & ~3
                offset = target - base
                if offset < 0 or offset % 4 or offset > 1020:
                    raise ValueError(f"literal {label} out of range")
                value = 0x4800 | (rd << 8) | (offset >> 2)
            self.code[pos:pos + 2] = value.to_bytes(2, "little")
        return bytes(self.code)


COND_EQ, COND_NE, COND_LS, COND_PL = 0x0, 0x1, 0x9, 0x5

LCG_MULTIPLIER = 0x41C64E6D
LCG_INCREMENT = 0x6073
REG_VCOUNT_ADDR = 0x04000006
SCANLINES_PER_FRAME = 228
# If the search drifts more than this many scanlines from where the hook
# started, wait for that scanline again before committing (see below).
PIDLOOP_PHASE_TOLERANCE = 8


@dataclass(frozen=True)
class PidLoopSite:
    pid_site: int            # ROM offset of the first `bl Random` of Random32()
    random_target: int       # ROM offset of Random
    store_halfword: int      # original `str r4,[sp,#imm]` that saves the personality
    ot_type_reg: int         # high register holding otIdType (8-11)
    save_block2_ptr: int     # gSaveBlock2Ptr (IWRAM, FRLG/E) or gSaveBlock2 itself (EWRAM, RS)
    rng_value: int           # address of gRngValue (IWRAM)
    save_block2_indirect: bool = True  # False when save block 2 is static (Ruby/Sapphire)


PIDLOOP_SITE_SIZE = 0x14  # bl Random; adds r4,r0,#0; bl Random; lsls; lsrs; lsls; orrs; str


def decode_random_function(data: bytearray, offset: int) -> int:
    """Return gRngValue's address if `offset` is retail Random(), else raise.

    Expected start (all Gen 3 retail builds):
        ldr r2,=gRngValue; ldr r1,[r2]; ldr r0,=0x41C64E6D; muls r0,r1; ldr r1,=0x6073; adds r0,r0,r1; str r0,[r2]
    Emerald additionally increments a debug call counter before returning.
    """
    def literal(instr_off: int, expected_rd: int) -> int:
        hw = read_halfword(data, instr_off)
        if (hw & 0xF800) != 0x4800 or ((hw >> 8) & 7) != expected_rd:
            raise ValueError("pidloop: personality call target does not look like Random().")
        lit = ((instr_off + 4) & ~3) + ((hw & 0xFF) << 2)
        return int.from_bytes(data[lit:lit + 4], "little")

    rng_value = literal(offset, 2)
    body = tuple(read_halfword(data, offset + 2 * i) for i in (1, 3, 5, 6))
    if (literal(offset + 4, 0) != LCG_MULTIPLIER or literal(offset + 8, 1) != LCG_INCREMENT
            or body != (0x6811, 0x4348, 0x1840, 0x6010) or not 0x03000000 <= rng_value < 0x03008000):
        raise ValueError("pidloop: personality call target does not look like Random().")
    return rng_value


def find_pidloop_site(data: bytearray, create_box_start: int) -> PidLoopSite:
    """Locate Random32() for the personality and the OT-ID inputs in CreateBoxMon."""
    window_end = min(len(data) - 0x20, create_box_start + 0x200)
    site = None
    for off in range(create_box_start, window_end, 2):
        try:
            first = decode_thumb_bl_target(data, off)
            second = decode_thumb_bl_target(data, off + 6)
        except ValueError:
            continue
        if first != second or read_halfword(data, off + 4) != 0x1C04:  # adds r4,r0,#0
            continue
        tail = tuple(read_halfword(data, off + 10 + 2 * i) for i in range(4))
        store = read_halfword(data, off + 18)
        # lsls r4,r4,#16; lsrs r4,r4,#16; lsls r0,r0,#16; orrs r4,r0; str r4,[sp,#imm]
        if tail == (0x0424, 0x0C24, 0x0400, 0x4304) and (store & 0xFF00) == 0x9400:
            site = (off, first, store)
            break
    if site is None:
        raise ValueError("pidloop: could not find Random32() personality call in CreateBoxMon.")
    pid_site, random_target, store = site

    rng_value = decode_random_function(data, random_target)

    # otIdType: `mov rX, <high reg>; cmp rX, #2` (OT_ID_RANDOM_NO_SHINY check).
    ot_reg = None
    for off in range(pid_site + PIDLOOP_SITE_SIZE, pid_site + 0x40, 2):
        mov = read_halfword(data, off)
        if (mov & 0xFFC0) == 0x4640:
            rd = mov & 7
            if read_halfword(data, off + 2) == (0x2800 | (rd << 8) | 2):
                ot_reg = 8 + ((mov >> 3) & 7)
                break
    if ot_reg is None:
        raise ValueError("pidloop: could not find the otIdType comparison after the personality call.")

    # Player branch, either
    #   FRLG/E: `ldr rA,=gSaveBlock2Ptr; ldr rB,[rA]; ldrb rC,[rB,#0xA]`
    #   RS:     `ldr rA,=gSaveBlock2; ldrb rC,[rA,#0xA]` (static save block)
    def is_trainer_id_load(halfword: int, base_reg: int) -> bool:
        return ((halfword & 0xF800) == 0x7800 and ((halfword >> 6) & 0x1F) == 0x0A
                and ((halfword >> 3) & 7) == base_reg)

    sb2 = None
    indirect = True
    for off in range(pid_site + PIDLOOP_SITE_SIZE, pid_site + 0x80, 2):
        ldr = read_halfword(data, off)
        if (ldr & 0xF800) != 0x4800:
            continue
        ra = (ldr >> 8) & 7
        literal = ((off + 4) & ~3) + ((ldr & 0xFF) << 2)
        value = int.from_bytes(data[literal:literal + 4], "little")
        nxt = read_halfword(data, off + 2)
        if (nxt & 0xFFC0) == 0x6800 and ((nxt >> 3) & 7) == ra and is_trainer_id_load(read_halfword(data, off + 4), nxt & 7):
            if 0x03000000 <= value < 0x03008000:
                sb2, indirect = value, True
                break
        if is_trainer_id_load(nxt, ra) and 0x02000000 <= value < 0x02040000:
            sb2, indirect = value, False
            break
    if sb2 is None:
        raise ValueError("pidloop: could not find the player trainer ID load in the OT-ID branch.")

    return PidLoopSite(pid_site, random_target, store, ot_reg, sb2, rng_value, indirect)


PIDLOOP_HOOK_ENTRY = 0


def build_pidloop_hook(cave_offset: int, site: PidLoopSite, attempts: int) -> bytes:
    """Hook code placed in free space; returns the personality in r0.

    1. Search: step a private copy of the RNG state with the retail LCG,
       two outputs per attempt (PID low, PID high), until a pair is shiny for
       the player's TID/SID or `attempts` pairs were drawn. Nothing global is
       touched, so interrupts during the search do not matter.
    2. Phase: VBlank calls Random() on hardware. Vanilla generates the PID
       and IVs at a fixed point in the frame, before VBlank comes round. If
       the search drifted more than a few scanlines from where the hook
       started, wait until REG_VCOUNT reaches the starting scanline again so
       the rest of CreateBoxMon runs at vanilla's point in the frame.
    3. Commit: store the state after the accepted pair into gRngValue and
       return the PID. The IVs are then the next two vanilla Random() calls.

    Only OT_ID_PLAYER_ID rerolls; preset and random-no-shiny OT IDs draw
    exactly one pair, like vanilla. Callee-saved registers are preserved.
    """
    if not 1 <= attempts <= 0xFFFFFFFF:
        raise ValueError("pidloop: attempts must be positive.")
    if cave_offset % 4:
        raise ValueError("pidloop: hook must be word aligned.")
    a = ThumbAsm(cave_offset)
    a.hw(0xB5F0)                                  # push {r4-r7,lr}
    a.hw(0xB081)                                  # sub sp,#4
    a.ldr_lit(1, "vcount", REG_VCOUNT_ADDR)
    a.hw(0x8809, 0x9100)                          # ldrh r1,[r1]; str r1,[sp] (start scanline)
    a.hw(0x4640 | ((site.ot_type_reg - 8) << 3))  # mov r0,<otIdType>
    a.hw(0x2701)                                  # movs r7,#1 (single draw)
    a.hw(0x2801); a.b_cond(COND_EQ, "search")     # OT_ID_PRESET -> vanilla
    a.hw(0x2802); a.b_cond(COND_EQ, "search")     # OT_ID_RANDOM_NO_SHINY -> vanilla
    a.ldr_lit(0, "sb2", site.save_block2_ptr)
    if site.save_block2_indirect:
        a.hw(0x6800)                              # ldr r0,[r0] (gSaveBlock2Ptr -> save block 2)
    a.hw(0x7A81, 0x7AC2, 0x0212, 0x4311)          # r1 = TID (bytes 0xA,0xB)
    a.hw(0x7B02, 0x7B43, 0x021B, 0x431A)          # r2 = SID (bytes 0xC,0xD)
    a.hw(0x4051)                                  # eors r1,r2
    a.hw(0x1C0E)                                  # adds r6,r1,#0 (TID ^ SID)
    a.ldr_lit(7, "attempts", attempts)
    a.label("search")
    a.ldr_lit(1, "rng", site.rng_value)
    a.hw(0x6808)                                  # ldr r0,[r1] (private copy of the state)
    a.ldr_lit(2, "mul", LCG_MULTIPLIER)
    a.ldr_lit(3, "inc", LCG_INCREMENT)
    a.label("loop")
    a.hw(0x4350, 0x18C0, 0x0C04)                  # s = s*M + A; r4 = s >> 16 (PID low)
    a.hw(0x4350, 0x18C0, 0x0C05)                  # s = s*M + A; r5 = s >> 16 (PID high)
    a.hw(0x1C29, 0x4061, 0x4071)                  # r1 = high ^ low ^ TID ^ SID
    a.hw(0x2907); a.b_cond(COND_LS, "found")      # shiny if < 8
    a.hw(0x3F01); a.b_cond(COND_NE, "loop")       # subs r7,#1
    a.label("found")
    a.ldr_lit(1, "vcount", REG_VCOUNT_ADDR)
    a.hw(0x9B00)                                  # ldr r3,[sp] (start scanline)
    a.hw(0x880A)                                  # ldrh r2,[r1]
    a.hw(0x1AD2)                                  # subs r2,r2,r3
    a.b_cond(COND_PL, "drift")
    a.hw(0x3200 | SCANLINES_PER_FRAME)            # adds r2,#228 (wrap)
    a.label("drift")
    a.hw(0x2A00 | PIDLOOP_PHASE_TOLERANCE)        # cmp r2,#tolerance
    a.b_cond(COND_LS, "commit")
    a.label("wait")
    a.hw(0x880A, 0x429A)                          # ldrh r2,[r1]; cmp r2,r3
    a.b_cond(COND_NE, "wait")
    a.label("commit")
    a.ldr_lit(1, "rng", site.rng_value)
    a.hw(0x6008)                                  # str r0,[r1] (gRngValue = state after the pair)
    a.hw(0x042D, 0x432C, 0x1C20)                  # r0 = low | high << 16
    a.hw(0xB001, 0xBCF0, 0xBC02, 0x4708)          # add sp,#4; pop {r4-r7}; pop {r1}; bx r1
    return a.finish()


def find_call_via_r1(data: bytearray, near: int) -> int:
    """Find libgcc's `_call_via_r1` (bx r1; nop) within BL range of `near`.

    GCC-built GBA games link the `_call_via_rX` veneers (bx rX; nop for
    r0..r7, back to back). A BL to `bx r1` with r1 = target|1 is a long call.
    """
    low = max(0, near + THUMB_BL_MIN_DELTA) & ~3
    high = min(len(data) - 32, near + THUMB_BL_MAX_DELTA)
    veneers = b"".join(((0x4700 | (r << 3)).to_bytes(2, "little") + (0x46C0).to_bytes(2, "little")) for r in range(8))
    pos = bytes(data).find(veneers, low, high + len(veneers))
    if pos < 0 or pos % 4:
        raise ValueError("pidloop: could not find the _call_via_rX veneers in BL range.")
    return pos + 4  # _call_via_r1


def find_free_space(data: bytearray, size: int) -> int:
    """Word-aligned offset in the trailing 0xFF padding at the end of the ROM.

    Unlike zero runs in the middle of the ROM, trailing 0xFF padding is never
    read by the game.
    """
    last = len(data) - 1
    while last >= 0 and data[last] == 0xFF:
        last -= 1
    start = (last + 1 + 0x100 + 0xF) & ~0xF  # leave a gap after the last real byte
    if start + size > len(data):
        raise ValueError("pidloop: not enough free space at the end of the ROM.")
    return start


def build_pidloop_site_patch(site: PidLoopSite, entry_offset: int, call_via_r1: int) -> bytes:
    """Replacement for the 20-byte Random32() sequence at the personality site.

        ldr r1,=hook_entry|1
        bl  _call_via_r1          ; long call, returns here with r0 = personality
        adds r4,r0,#0             ; leave r4 as vanilla does
        str r4,[sp,#imm]          ; original personality store
        b   <end of old sequence>
        (padding, literal)
    """
    base = site.pid_site
    out = bytearray(PIDLOOP_SITE_SIZE)
    lit_pos = (base + 0x0C + 3) & ~3
    if lit_pos + 4 > base + PIDLOOP_SITE_SIZE:
        raise ValueError("pidloop: no room for the hook address literal at the site.")
    ldr_off = lit_pos - ((base + 4) & ~3)
    code = bytearray((0x4900 | (ldr_off >> 2)).to_bytes(2, "little"))   # ldr r1,[pc,#..]
    code += encode_thumb_bl(base + 2, call_via_r1)
    code += (0x1C04).to_bytes(2, "little")
    code += site.store_halfword.to_bytes(2, "little")
    delta = (base + PIDLOOP_SITE_SIZE - (base + len(code) + 4)) >> 1
    code += (0xE000 | (delta & 0x7FF)).to_bytes(2, "little")
    out[:len(code)] = code
    for pos in range(len(code), lit_pos - base, 2):
        out[pos:pos + 2] = (0x46C0).to_bytes(2, "little")
    out[lit_pos - base:lit_pos - base + 4] = ((ROM_EXEC_BASE + entry_offset) | 1).to_bytes(4, "little")
    for pos in range(lit_pos - base + 4, PIDLOOP_SITE_SIZE, 2):
        out[pos:pos + 2] = (0x46C0).to_bytes(2, "little")
    return bytes(out)


def patch_data_pidloop(data: bytearray, spec: RomSpec, plan: OddsPlan) -> list[str]:
    cmp_offset = canonical_cmp_site(spec).offset
    create_box_call = find_canonical_create_mon_layout(data, cmp_offset)[0] - 4
    create_box_start = decode_thumb_bl_target(data, create_box_call)
    site = find_pidloop_site(data, create_box_start)
    call_via_r1 = find_call_via_r1(data, site.pid_site)

    size = len(build_pidloop_hook(0, site, plan.reroll_attempts))
    cave = find_free_space(data, size)
    hook = build_pidloop_hook(cave, site, plan.reroll_attempts)
    data[cave:cave + len(hook)] = hook
    data[site.pid_site:site.pid_site + PIDLOOP_SITE_SIZE] = build_pidloop_site_patch(
        site, cave + PIDLOOP_HOOK_ENTRY, call_via_r1)
    changes = []
    if spec.game_code in {"BPRE", "BPGE", "AXVE", "AXPE", "BPEE"}:
        changes = patch_wild(data, spec, plan, site)
    return changes + [
        f"0x{site.pid_site:06X}: CreateBoxMon personality -> pidloop hook at 0x{cave:06X} "
        f"({len(hook)} bytes in end-of-ROM free space, via _call_via_r1 at 0x{call_via_r1:06X}; "
        f"up to {plan.reroll_attempts} PID pairs, otIdType in r{site.ot_type_reg}, "
        f"{'gSaveBlock2Ptr' if site.save_block2_indirect else 'gSaveBlock2'} 0x{site.save_block2_ptr:08X}, "
        f"gRngValue 0x{site.rng_value:08X})",
    ]


# ---------------------------------------------------------------------------
# Wild encounters (Method H), FireRed / LeafGreen.
#
# Retail chain (pret pokefirered src/wild_encounter.c, src/pokemon.c):
#     TryGenerateWildMon(info, area, flags) / GenerateFishingEncounter(info, rod)
#       slot  = ChooseWildMonIndex_*()          1 Random()
#       level = ChooseWildMonLevel(&slot)       1 Random()
#       repel check (TryGenerateWildMon, flags == WILD_CHECK_REPEL; no RNG)
#       GenerateWildMon: nature = Random() % 25, then Random32() pairs until
#       pid % 25 == nature (CreateMonWithNature), then the IVs in CreateBoxMon.
#
# A reroll that kept the slot and level would be visible: tracing back from
# the PID would find nature-matching pairs vanilla would have stopped at, or
# slot/level calls that do not match. So each attempt restarts the whole chain
# from the slot roll, exactly as vanilla would at a later RNG state.
#
# The hook runs at the entry of both functions:
#   1. Dry-run attempts with the game's own slot, level and repel functions
#      and the same nature/PID loop, interrupts masked per attempt. Each
#      attempt starts where the previous one ended.
#   2. If vanilla's own first attempt is blocked by repel or is Unown, change
#      nothing. Later blocked or Unown attempts are skipped without counting.
#   3. Restore vanilla's frame phase (as in pidloop), write the chosen start
#      state to gRngValue and run the original function unchanged.
# ---------------------------------------------------------------------------

SPECIES_UNOWN = 0xC9
WILD_STACK_GAP = 1016  # bytes of the caller's stack the search leaves untouched
# Lead abilities that add Random() calls to Emerald's wild chain:
# Static, Intimidate, Synchronize, Magnet Pull, Pressure, Keen Eye, Hustle,
# Cute Charm, Vital Spirit.
EMERALD_WILD_ABILITIES = (9, 22, 28, 42, 46, 51, 55, 56, 72)
ABILITY_SYNCHRONIZE = 28
EMERALD_LEVEL_ABILITIES = (46, 55, 72)  # Pressure, Hustle, Vital Spirit: one extra level roll
WILD_MAX_ITERATION_FACTOR = 4  # cap on dry-run attempts, including skipped ones


@dataclass(frozen=True)
class WildSites:
    try_generate: int      # TryGenerateWildMon
    fishing: int           # GenerateFishingEncounter
    generate: int          # GenerateWildMon
    land_index: int        # ChooseWildMonIndex_Land
    water_index: int       # ChooseWildMonIndex_WaterRock
    fishing_index: int     # ChooseWildMonIndex_Fishing
    level: int             # ChooseWildMonLevel
    repel: int             # IsWildLevelAllowedByRepel
    random: int            # Random
    umod: int | None       # __umodsi3 (FRLG)
    enemy_party: int       # gEnemyParty (for tooling)
    nature_fn: int | None = None  # PickWildMonNature (RS: Safari Zone adds rolls)
    unown_branch: bool = True     # GenerateWildMon special-cases Unown (FRLG)
    clone: "EmeraldClone | None" = None  # Emerald: dry-run a relocated copy of the game's code


def _bl_targets(data: bytearray, start: int, end: int) -> list[tuple[int, int]]:
    out = []
    off = start
    while off < end:
        try:
            out.append((off, decode_thumb_bl_target(data, off)))
            off += 4
        except ValueError:
            off += 2
    return out


def _bl_callers(data: bytearray, target: int, start: int, end: int) -> list[int]:
    hw = memoryview(bytes(data[start:end + 4])).cast("H")
    out = []
    for i in range(len(hw) - 1):
        a = hw[i]
        if (a & 0xF800) != 0xF000:
            continue
        b = hw[i + 1]
        if (b & 0xF800) != 0xF800:
            continue
        delta = ((a & 0x7FF) << 12) | ((b & 0x7FF) << 1)
        if delta & 0x400000:
            delta -= 0x800000
        if start + 2 * i + 4 + delta == target:
            out.append(start + 2 * i)
    return out


def _function_start(data: bytearray, inside: int, limit: int = 0x200) -> int:
    """Nearest preceding `push {..., lr}` (0xB5xx)."""
    for off in range(inside, max(0, inside - limit), -2):
        if (read_halfword(data, off) & 0xFF00) == 0xB500:
            return off
    raise ValueError(f"wild: no function prologue before 0x{inside:06X}")


def find_wild_sites(data: bytearray, spec: RomSpec, random_target: int) -> WildSites:
    """Locate the wild generation functions.

    FireRed/LeafGreen: GenerateWildMon(species, level, slot) rolls the nature
    inline (`Random() % 25`) and special-cases Unown; its callers are
    TryGenerateWildMon and GenerateFishingEncounter.
    Ruby/Sapphire: CreateWildMon(species, level) gets the nature from
    PickWildMonNature(); its callers include GenerateWildMon(info, area,
    checkRepel) and GenerateFishingWildMon(info, rod), plus the mass outbreak
    and Feebas paths, which are left alone.
    """
    if spec.game_code not in {"BPRE", "BPGE", "AXVE", "AXPE"}:
        raise ValueError("wild encounters are not supported on this game yet.")
    create_mon = find_create_mon_start(data, canonical_cmp_site(spec).offset)
    with_nature = create_mon + FIXED_WRAPPER_LAYOUTS[0].start_delta  # CreateMonWithNature
    if not _match_halfwords(data, with_nature, FIXED_WRAPPER_LAYOUTS[0].start_sig):
        raise ValueError("wild: CreateMonWithNature not where expected.")

    callers = _bl_callers(data, with_nature, max(0, with_nature - 0x100000), min(len(data) - 4, with_nature + 0x100000))
    if len(callers) != 1:
        raise ValueError(f"wild: expected one wild caller of CreateMonWithNature, found {len(callers)}.")
    call = callers[0]
    generate = _function_start(data, call)
    bls = _bl_targets(data, generate, call)

    # gEnemyParty: the last pc-relative load of a RAM address before the call.
    enemy_party = None
    for pos in range(call, max(generate, call - 0x20), -2):
        hw = read_halfword(data, pos)
        if (hw & 0xF800) == 0x4800:
            lit = ((pos + 4) & ~3) + ((hw & 0xFF) << 2)
            value = int.from_bytes(data[lit:lit + 4], "little")
            if 0x02000000 <= value < 0x02040000 or 0x03000000 <= value < 0x03008000:
                enemy_party = value
                break
    if enemy_party is None:
        raise ValueError("wild: could not find gEnemyParty.")
    if read_halfword(data, call - 0x16) == 0x2119:  # movs r1,#25 before bl __umodsi3 (FRLG)
        if read_halfword(data, generate + 0x14) != 0x2CC9:  # cmp r4,#SPECIES_UNOWN
            raise ValueError("wild: GenerateWildMon does not have the expected Unown check.")
        umod, nature_fn, unown_branch = decode_thumb_bl_target(data, call - 0x14), None, True
    else:
        umod, nature_fn, unown_branch = None, bls[-1][1], False  # bl PickWildMonNature

    gen_callers = _bl_callers(data, generate, max(0, generate - 0x2000), min(len(data) - 4, generate + 0x2000))
    entries = []
    for c in gen_callers:
        start = _function_start(data, c)
        entries.append((start, [t for _, t in _bl_targets(data, start, c)]))
    full = [(st, t) for st, t in entries if len(t) == 4]  # land, water/rock, level, repel
    if len(full) != 1:
        raise ValueError("wild: could not identify the land/water generation function.")
    try_generate, (land, water, level, repel) = full[0]
    # Fishing: two calls (slot, level); its slot function sits between the
    # water and level functions, unlike the Feebas/outbreak paths.
    fishing = [(st, t) for st, t in entries
               if len(t) == 2 and t[1] == level and water < t[0] < level]
    if len(fishing) != 1:
        raise ValueError("wild: could not identify the fishing generation function.")
    fishing_start, (fish_index, _) = fishing[0]
    return WildSites(try_generate, fishing_start, generate, land, water, fish_index, level, repel,
                     random_target, umod, enemy_party, nature_fn, unown_branch)


# ---------------------------------------------------------------------------
# Emerald wild encounters: dry-run a relocated copy of the game's own code.
#
# Emerald adds lead-ability rolls all over the chain (Magnet Pull/Static slot
# picks, Hustle/Vital Spirit/Pressure levels, Keen Eye/Intimidate cancels,
# Cute Charm gender, Synchronize nature, Safari PokeBlocks). Instead of
# re-implementing them, the dry-run runs a copy of CreateWildMon,
# TryGenerateWildMon and GenerateFishingWildMon (contiguous in the ROM)
# placed in free space. Calls inside the block keep their relative offsets;
# calls out of it go through long-call veneers; the two PID loops
# (CreateMonWithNature, CreateMonWithGenderNatureLetter) are replaced by
# stand-ins that run the same loop and store the PID in gEnemyParty[0]
# instead of building the Pokemon. gEnemyParty is scratch at that point:
# the real replay starts with ZeroEnemyPartyMons().
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EmeraldClone:
    start: int             # CreateWildMon (block start)
    end: int               # end of GenerateFishingWildMon
    with_nature: int       # CreateMonWithNature
    with_gender: int       # CreateMonWithGenderNatureLetter
    gender_fn: int         # GetGenderFromSpeciesAndPersonality
    get_mon_data: int      # GetMonData
    get_mon_ability: int   # GetMonAbility
    player_party: int      # gPlayerParty
    safari_flag: int       # GetSafariZoneFlag


def find_wild_sites_emerald(data: bytearray, spec: RomSpec, random_target: int) -> WildSites:
    create_mon = find_create_mon_start(data, canonical_cmp_site(spec).offset)
    with_nature = create_mon + FIXED_WRAPPER_LAYOUTS[0].start_delta
    with_gender = create_mon + FIXED_WRAPPER_LAYOUTS[1].start_delta
    for layout, off in ((FIXED_WRAPPER_LAYOUTS[0], with_nature), (FIXED_WRAPPER_LAYOUTS[1], with_gender)):
        if not _match_halfwords(data, off, layout.start_sig):
            raise ValueError("wild: Emerald CreateMon wrappers not where expected.")
    window = (max(0, with_nature - 0x200000), min(len(data) - 4, with_nature + 0x200000))
    nature_callers = _bl_callers(data, with_nature, *window)
    gender_callers = _bl_callers(data, with_gender, *window)
    if len(nature_callers) != 1 or len(gender_callers) != 1:
        raise ValueError("wild: expected one wild caller of each CreateMon wrapper.")
    create_wild = _function_start(data, nature_callers[0], 0x400)
    if _function_start(data, gender_callers[0], 0x400) != create_wild:
        raise ValueError("wild: CreateMon wrappers are not called from the same function.")
    # The Cute Charm call must pass unownLetter 0 (`movs r0,#0; str r0,[sp,#8]`).
    g = gender_callers[0]
    if not any(read_halfword(data, o) == 0x2000 and read_halfword(data, o + 2) == 0x9002 for o in range(g - 0x10, g, 2)):
        raise ValueError("wild: unexpected CreateMonWithGenderNatureLetter arguments.")
    gender_targets = {t for _, t in _bl_targets(data, with_gender, with_gender + 0x100)}
    wild_targets = {t for _, t in _bl_targets(data, create_wild, nature_callers[0])}
    common = sorted((gender_targets & wild_targets) - {random_target})
    gender_fn = None
    for t in common:
        if any(o for o, tt in _bl_targets(data, with_gender, with_gender + 0x100) if tt == t and read_halfword(data, o - 2) == 0x1C21):
            gender_fn = t  # bl after `adds r1,r4,#0` (personality as the second argument)
    if gender_fn is None:
        raise ValueError("wild: could not find GetGenderFromSpeciesAndPersonality.")

    literal = None
    for pos in range(nature_callers[0], nature_callers[0] - 0x20, -2):
        hw = read_halfword(data, pos)
        if (hw & 0xF800) == 0x4800:
            lit = ((pos + 4) & ~3) + ((hw & 0xFF) << 2)
            literal = int.from_bytes(data[lit:lit + 4], "little")
            break
    if literal is None or not 0x02000000 <= literal < 0x02040000:
        raise ValueError("wild: could not find gEnemyParty.")
    enemy_party = literal

    entries = []
    for c in _bl_callers(data, create_wild, max(0, create_wild - 0x3000), min(len(data) - 4, create_wild + 0x3000)):
        start = _function_start(data, c, 0x400)
        entries.append((start, [t for _, t in _bl_targets(data, start, c)]))
    big = [(st, t) for st, t in entries if len(t) >= 6]
    if len(big) != 1:
        raise ValueError("wild: could not identify Emerald TryGenerateWildMon.")
    try_generate, try_targets = big[0]
    fish = [(st, t) for st, t in entries if len(t) == 2 and t[1] in try_targets]
    level = fish[0][1][1] if fish else None
    water = try_targets[try_targets.index(level) - 1] if level in try_targets else None
    fish = [(st, t) for st, t in fish if water is not None and water < t[0] < level]
    if len(fish) != 1:
        raise ValueError("wild: could not identify Emerald GenerateFishingWildMon.")
    fishing = fish[0][0]
    later = sorted(st for st, _ in entries if st > fishing)
    end = later[0] if later else fishing + 0x40
    if not create_wild < try_generate < fishing < end or end - create_wild > 0x400:
        raise ValueError("wild: Emerald wild functions are not contiguous.")
    # Lead checks used by CreateWildMon's Cute Charm test:
    #   ldr rX,=gPlayerParty; adds r0,rX,#0; movs r1,#6; bl GetMonData; ...;
    #   adds r0,rX,#0; bl GetMonAbility
    get_mon_data = get_mon_ability = player_party = None
    for off in range(create_wild, nature_callers[0], 2):
        if read_halfword(data, off) == 0x2106 and get_mon_data is None:  # movs r1,#MON_DATA_SANITY_IS_EGG
            get_mon_data = decode_thumb_bl_target(data, off + 2)
            ldr = read_halfword(data, off - 4)
            if (ldr & 0xF800) == 0x4800:
                lit = ((off - 4 + 4) & ~3) + ((ldr & 0xFF) << 2)
                player_party = int.from_bytes(data[lit:lit + 4], "little")
            nxt = [t for o, t in _bl_targets(data, off + 6, off + 0x16)]
            get_mon_ability = nxt[0] if nxt else None
    nature_fn = [t for _, t in _bl_targets(data, create_wild, nature_callers[0])][-1]
    safari = [t for _, t in _bl_targets(data, nature_fn, nature_fn + 0x10)]
    if None in (get_mon_data, get_mon_ability, player_party) or not safari:
        raise ValueError("wild: could not find the Emerald lead/Safari helpers.")
    repel = try_targets[try_targets.index(level) + 1]
    clone = EmeraldClone(create_wild, end, with_nature, with_gender, gender_fn,
                         get_mon_data, get_mon_ability, player_party, safari[0])
    return WildSites(try_generate, fishing, create_wild, 0, water, 0, level, repel,
                     random_target, None, enemy_party, None, False, clone)


def _clone_external_targets(data: bytearray, clone: EmeraldClone) -> list[int]:
    targets = []
    for off, t in _clone_bl_sites(data, clone):
        if not clone.start <= t < clone.end and t not in (clone.with_nature, clone.with_gender) and t not in targets:
            targets.append(t)
    return targets


def _clone_literal_words(data: bytearray, clone: EmeraldClone) -> set[int]:
    words = set()
    for off in range(clone.start, clone.end, 2):
        hw = read_halfword(data, off)
        if (hw & 0xF800) == 0x4800:
            lit = ((off + 4) & ~3) + ((hw & 0xFF) << 2)
            if not clone.start <= lit < clone.end:
                raise ValueError(f"wild: literal at 0x{lit:06X} is outside the cloned block.")
            words.update((lit, lit + 2))
    return words


def _clone_bl_sites(data: bytearray, clone: EmeraldClone) -> list[tuple[int, int]]:
    literals = _clone_literal_words(data, clone)
    out = []
    off = clone.start
    while off < clone.end - 2:
        if off in literals:
            off += 2
            continue
        try:
            out.append((off, decode_thumb_bl_target(data, off)))
            off += 4
        except ValueError:
            off += 2
    return out


def relocate_clone(data: bytearray, clone: EmeraldClone, base: int, redirect: dict[int, int],
                   veneers: dict[int, int]) -> bytes:
    """Copy [start, end) to `base`, re-encoding every BL for its new place."""
    block = bytearray(data[clone.start:clone.end])
    literals = _clone_literal_words(data, clone)
    for off, target in _clone_bl_sites(data, clone):
        if clone.start <= target < clone.end:
            new_target = base + (target - clone.start)
        elif target in redirect:
            new_target = redirect[target]
        else:
            new_target = veneers[target]
        pos = off - clone.start
        block[pos:pos + 4] = encode_thumb_bl(base + pos, new_target)
    # Every short branch must stay inside the block.
    off = clone.start
    while off < clone.end - 2:
        if off in literals:
            off += 2
            continue
        hw = read_halfword(data, off)
        if (hw & 0xF000) == 0xD000 and (hw & 0x0F00) < 0x0E00:
            delta = (hw & 0xFF) - (0x100 if hw & 0x80 else 0)
            target = off + 4 + 2 * delta
        elif (hw & 0xF800) == 0xE000:
            delta = (hw & 0x7FF) - (0x800 if hw & 0x400 else 0)
            target = off + 4 + 2 * delta
        else:
            off += 2
            continue
        if not clone.start <= target < clone.end:
            raise ValueError(f"wild: branch at 0x{off:06X} leaves the cloned block.")
        off += 2
    return bytes(block)


def _emit_clone_eval(a: "ThumbAsm", data: bytearray, wild: WildSites, pid: PidLoopSite,
                     clone: EmeraldClone, clone_base: int) -> None:
    try_clone = clone_base + (wild.try_generate - clone.start)
    fish_clone = clone_base + (wild.fishing - clone.start)

    # eval(frame): run the copied TryGenerateWildMon / GenerateFishingWildMon.
    a.label("eval")
    a.hw(0xB5F0, 0xB082, 0x1C07)                           # push {r4-r7,lr}; sub sp,#8; adds r7,r0,#0
    a.ldr_lit(0, "ime", REG_IME_ADDR)
    a.hw(0x8801, 0x9100, 0x2100, 0x8001)                   # save IME; IME = 0
    a.hw(0x9701)                                           # str r7,[sp,#4]
    a.hw(0x69F8, 0x2801); a.b_cond(COND_NE, "e_eval_fast") # ldr r0,[r7,#28]; path 1 runs the game's code
    a.hw(0x6838, 0x6879)                                   # r0 = info; r1 = area or rod
    a.hw(0x693A, 0x2A00); a.b_cond(COND_NE, "fishc")       # kind?
    a.hw(0x68BA)                                           # r2 = flags
    a.bl(try_clone)
    a.b("gotc")
    a.label("fishc")
    a.bl(fish_clone)
    a.hw(0x2001)                                           # fishing always creates a Pokemon
    a.label("gotc")
    a.hw(0x0600, 0x2800); a.b_cond(COND_EQ, "skip")        # FALSE: repel / Keen Eye blocked it
    a.ldr_lit(1, "enemy", wild.enemy_party)
    a.hw(0x6808)                                           # r0 = PID recorded by the stand-in
    a.hw(0x0C01, 0x4041, 0x0409, 0x0C09)                   # r1 = (pid >> 16) ^ (pid & 0xFFFF)
    a.hw(0x68FA, 0x4051, 0x2201, 0x2907)                   # r1 ^= tid ^ sid; r2 = 1; cmp r1,#7
    a.b_cond(0x8, "done")                                  # bhi done
    a.hw(0x2202); a.b("done")
    a.label("skip")
    a.hw(0x2200)
    a.label("done")
    a.ldr_lit(0, "ime", REG_IME_ADDR)
    a.hw(0x9900, 0x8001)                                   # restore IME
    a.hw(0x1C10, 0xB002, 0xBCF0, 0xBC02, 0x4708)           # return r2
    a.flush_pool()

    def mod25_r1() -> None:                                # r1 %= 25 for r1 <= 65656; clobbers r7
        a.ldr_lit(7, "k2621", 2621)
        a.hw(0x434F, 0x0C3F)
        a.hw(0x1BC9, 0x00FF, 0x1BC9, 0x007F, 0x1BC9)
        a.hw(0x2919)
        label = f"m{len(a.code)}"
        a.b_cond(0x3, label)
        a.hw(0x3919)
        a.label(label)

    def pid_mod25() -> None:                               # r1 = (r5:r4) % 25; clobbers r7
        a.hw(0x210B, 0x4369, 0x1909)                       # r1 = high*11 + low
        a.hw(0x0C0F, 0x0409, 0x0C09)
        a.hw(0x19C9, 0x007F, 0x19C9, 0x00BF, 0x19C9)
        mod25_r1()

    # Fast path: step over slot and level, nature = Random() % 25, then PID pairs.
    a.label("e_eval_fast")
    a.ldr_lit(1, "rng", pid.rng_value)
    a.hw(0x6808)
    a.ldr_lit(2, "mul", LCG_MULTIPLIER)
    a.ldr_lit(3, "inc", LCG_INCREMENT)
    a.hw(0x4350, 0x18C0, 0x4350, 0x18C0)                   # slot, level
    a.hw(0x69F9, 0x2902); a.b_cond(COND_NE, "ef_no_level") # path 2?
    a.hw(0x4350, 0x18C0)                                   # Hustle/Vital Spirit/Pressure roll
    a.label("ef_no_level")
    a.hw(0x2903); a.b_cond(COND_NE, "ef_nature")           # path 3?
    a.hw(0x4350, 0x18C0, 0x0C01, 0x07C9)                   # Synchronize roll: Random() % 2
    a.b_cond(COND_NE, "ef_nature")                         # odd: normal nature roll
    a.hw(0x6A3E)                                           # r6 = lead nature
    a.b("ef_pid")
    a.label("ef_nature")
    a.hw(0x4350, 0x18C0, 0x0C01)                           # nature roll
    mod25_r1()
    a.hw(0x1C0E)                                           # r6 = nature
    a.label("ef_pid")
    a.hw(0x4350, 0x18C0, 0x0C04, 0x4350, 0x18C0, 0x0C05)
    pid_mod25()
    a.hw(0x42B1); a.b_cond(COND_NE, "ef_pid")
    a.ldr_lit(1, "rng", pid.rng_value)
    a.hw(0x6008, 0x9F01)                                   # gRngValue = state; r7 = frame
    a.hw(0x1C28, 0x4060, 0x68F9, 0x4048, 0x2201, 0x2807)   # r0 = hi^lo^(tid^sid); cmp r0,#7
    a.b_cond(0x8, "done")
    a.hw(0x2202); a.b("done")
    a.flush_pool()

    # Stand-in for CreateMonWithNature(mon, species, level, fixedIV, nature):
    # same Random32() loop on a local copy of the state, PID to gEnemyParty[0].
    a.label("dry_nature")
    a.hw(0xB5F0, 0x9E05, 0x0636, 0x0E36)                   # push; r6 = nature
    a.ldr_lit(1, "rng", pid.rng_value)
    a.hw(0x6808)
    a.ldr_lit(2, "mul", LCG_MULTIPLIER)
    a.ldr_lit(3, "inc", LCG_INCREMENT)
    a.label("dn_loop")
    a.hw(0x4350, 0x18C0, 0x0C04, 0x4350, 0x18C0, 0x0C05)   # r4 = low, r5 = high
    pid_mod25()
    a.hw(0x42B1); a.b_cond(COND_NE, "dn_loop")
    a.ldr_lit(1, "rng", pid.rng_value)
    a.hw(0x6008, 0x042D, 0x432C)                           # gRngValue = state; r4 = pid
    a.ldr_lit(1, "enemy", wild.enemy_party)
    a.hw(0x600C, 0xBCF0, 0xBC01, 0x4700)                   # store pid; return
    a.flush_pool()

    # Stand-in for CreateMonWithGenderNatureLetter(mon, species, level, fixedIV,
    # gender, nature, 0): real Random() calls, nature then gender, as retail.
    a.label("dry_gender")
    a.hw(0xB5F0, 0xB082)                                   # push; sub sp,#8
    a.hw(0x0409, 0x0C09, 0x9100)                           # [sp] = species
    a.hw(0x9E08, 0x0636, 0x0E36)                           # r6 = nature
    a.label("dg_loop")
    a.bl_label(f"v_{wild.random:x}")
    a.hw(0x1C04)                                           # r4 = low
    a.bl_label(f"v_{wild.random:x}")
    a.hw(0x1C05)                                           # r5 = high
    pid_mod25()
    a.hw(0x42B1); a.b_cond(COND_NE, "dg_loop")
    a.hw(0x9800, 0x0429, 0x4321)                           # r0 = species; r1 = pid
    a.bl_label(f"v_{clone.gender_fn:x}")
    a.hw(0x0600, 0x0E00, 0x9907, 0x0609, 0x0E09, 0x4288)   # gender == wanted?
    a.b_cond(COND_NE, "dg_loop")
    a.hw(0x042D, 0x432C)                                   # r4 = pid
    a.ldr_lit(1, "enemy", wild.enemy_party)
    a.hw(0x600C, 0xB002, 0xBCF0, 0xBC01, 0x4700)           # store pid; return
    a.flush_pool()

    # Long-call veneers for calls out of the copied block (and the stand-ins).
    targets = _clone_external_targets(data, clone)
    for t in (wild.random, clone.gender_fn):
        if t not in targets:
            targets.append(t)
    for t in targets:
        if len(a.code) % 4:
            a.hw(0x46C0)
        a.label(f"v_{t:x}")
        a.hw(0xB401)                                       # push {r0}
        a.ldr_lit(0, f"vt_{t:x}", (ROM_EXEC_BASE + t) | 1)
        a.hw(0x4684, 0xBC01, 0x4760)                       # mov ip,r0; pop {r0}; bx ip


def _displaced(data: bytearray, start: int, length: int) -> bytes:
    """Prologue bytes moved into the hook; must not depend on their address."""
    for off in range(start, start + length, 2):
        hw = read_halfword(data, off)
        if (hw & 0xF800) in (0x4800, 0xA000, 0xD000, 0xD800, 0xE000, 0xF000, 0xF800) or (hw & 0xFF00) == 0x4700:
            raise ValueError(f"wild: prologue at 0x{off:06X} is position dependent.")
    return bytes(data[start:start + length])


def _entry_patch(entry: int, target: int) -> bytes:
    """`ldr r3,=target|1; bx r3` at a function entry (r3 is not an argument)."""
    out = bytearray()
    lit = (entry + 4 + 3) & ~3
    out += (0x4B00 | ((lit - ((entry + 4) & ~3)) >> 2)).to_bytes(2, "little")
    out += (0x4718).to_bytes(2, "little")
    while entry + len(out) < lit:
        out += (0x46C0).to_bytes(2, "little")
    out += ((ROM_EXEC_BASE + target) | 1).to_bytes(4, "little")
    return bytes(out)


def build_wild_hook(cave: int, data: bytearray, wild: WildSites, pid: PidLoopSite, attempts: int,
                    clone_base: int = 0) -> tuple[bytes, int, int, dict[str, int]]:
    """Returns (code, TryGenerateWildMon stub, fishing stub, labels)."""
    clone = wild.clone
    try_len = len(_entry_patch(wild.try_generate, 0))
    fish_len = len(_entry_patch(wild.fishing, 0))
    a = ThumbAsm(cave)
    fn = lambda off: (ROM_EXEC_BASE + off) | 1

    def call(name: str, target: int) -> None:  # call a game function through `bx r3`
        a.ldr_lit(3, name, fn(target))
        a.bl_label("call_r3")

    a.label("call_r3")
    a.hw(0x4718, 0x46C0)                                   # bx r3; nop

    # Entry stubs: run the search, then the displaced prologue, then resume.
    for kind, entry, length in ((0, wild.try_generate, try_len), (1, wild.fishing, fish_len)):
        a.label(f"stub{kind}")
        # Leave WILD_STACK_GAP bytes below the caller's stack untouched: the real
        # replay builds the nickname in a stack buffer and copies its trailing
        # bytes, so the search must not change what lies there.
        a.hw(0xB0FF, 0xB0FF)                               # sub sp,#508 (twice)
        a.hw(0xB507)                                       # push {r0,r1,r2,lr}
        if kind == 1:
            a.hw(0x2200)                                   # movs r2,#0 (no repel check)
        a.hw(0x2300 | kind)                                # movs r3,#kind
        a.bl_label("search")
        a.hw(0xBC0F, 0x469E)                               # pop {r0-r3}; mov lr,r3
        a.hw(0xB07F, 0xB07F)                               # add sp,#508 (twice)
        for off in range(0, length, 2):
            a.hw(read_halfword(data, entry + off))
        _displaced(data, entry, length)
        a.ldr_lit(3, f"resume{kind}", fn(entry + length))
        a.hw(0x4718)                                       # bx r3
        a.flush_pool()

    # search(info, area_or_rod, flags, kind). Frame: [0]info [4]area [8]flags
    # [12]tid^sid [16]kind [20]start scanline [24]s0 [28]path [32]lead nature
    a.label("search")
    a.hw(0xB5F0, 0xB08A)                                   # push {r4-r7,lr}; sub sp,#40
    a.hw(0x9000, 0x9101, 0x9202, 0x9304)                   # str r0-r3 -> [sp,#0/4/8/16]
    if clone is not None:
        # [28] = 1 when the game's own code must be dry-run: an active repel,
        # the Safari Zone, an area without a slot roll, or a non-egg lead whose
        # ability adds rolls. Otherwise the chain is slot, level, nature, PID,
        # exactly as in FireRed, and the fast path is exact.
        a.hw(0x2501)                                       # movs r5,#1
        a.hw(0x9804, 0x2800); a.b_cond(COND_NE, "e_norepel")   # fishing: no repel, any area
        a.hw(0x9801, 0x2802); a.b_cond(0x8, "ns_done")         # area > 2: no slot roll
        a.hw(0x9802, 0x2101, 0x4208); a.b_cond(COND_EQ, "e_norepel")  # flags & WILD_CHECK_REPEL?
        a.hw(0x2000)
        call("repel", wild.repel)
        a.hw(0x0600, 0x2800); a.b_cond(COND_EQ, "ns_done")     # repel active
        a.label("e_norepel")
        call("safari", clone.safari_flag)
        a.hw(0x0600, 0x2800); a.b_cond(COND_NE, "ns_done")     # Safari Zone
        a.ldr_lit(0, "party", clone.player_party)
        a.hw(0x2106)                                       # movs r1,#MON_DATA_SANITY_IS_EGG
        call("getmondata", clone.get_mon_data)
        a.hw(0x2800); a.b_cond(COND_NE, "e_fast")          # egg lead: abilities ignored
        a.ldr_lit(0, "party", clone.player_party)
        call("getability", clone.get_mon_ability)
        a.hw(0x0600, 0x0E00)                               # r0 &= 0xFF
        a.hw(0x2800 | ABILITY_SYNCHRONIZE); a.b_cond(COND_EQ, "e_sync")
        for ability in EMERALD_LEVEL_ABILITIES:
            a.hw(0x2800 | ability); a.b_cond(COND_EQ, "e_level")
        for ability in EMERALD_WILD_ABILITIES:
            a.hw(0x2800 | ability); a.b_cond(COND_EQ, "ns_done")
        a.label("e_fast")
        a.hw(0x2500)                                       # path 0: slot, level, nature, PID
        a.b("ns_done")
        a.label("e_level")
        a.hw(0x2502)                                       # path 2: one extra level roll
        a.b("ns_done")
        a.label("e_sync")                                  # path 3: Synchronize
        a.ldr_lit(0, "party", clone.player_party)
        a.hw(0x2100)                                       # movs r1,#MON_DATA_PERSONALITY
        call("getmondata", clone.get_mon_data)
        a.hw(0x0404, 0x0C24, 0x0C05)                       # r4 = low, r5 = high
        a.hw(0x210B, 0x4369, 0x1909, 0x0C0F, 0x0409, 0x0C09)
        a.hw(0x19C9, 0x007F, 0x19C9, 0x00BF, 0x19C9)       # r1 = pid reduced mod 25 (partial)
        a.ldr_lit(7, "k2621", 2621)
        a.hw(0x434F, 0x0C3F, 0x1BC9, 0x00FF, 0x1BC9, 0x007F, 0x1BC9, 0x2919)
        a.b_cond(0x3, "e_sync_mod")
        a.hw(0x3919)
        a.label("e_sync_mod")
        a.hw(0x9108, 0x2503)                               # [32] = lead nature; path 3
        a.b("ns_done")
    # [28] = 1 if slot and level matter: an active repel, an Unown slot, or an
    # area TryGenerateWildMon handles without a slot roll.
    a.hw(0x2501, 0x9802, 0x2801); a.b_cond(COND_NE, "no_repel_flag")
    a.hw(0x2000)                                           # movs r0,#0: level 0 passes unless a repel is active
    call("repel", wild.repel)
    a.hw(0x0600, 0x2800); a.b_cond(COND_EQ, "ns_done")     # repel active: need slot and level
    a.label("no_repel_flag")
    a.hw(0x9804, 0x210A, 0x2800); a.b_cond(COND_NE, "count")     # fishing: 10 slots
    a.hw(0x9801, 0x210C, 0x2800); a.b_cond(COND_EQ, "count")     # land: 12 slots
    a.hw(0x2105, 0x2801); a.b_cond(COND_EQ, "count")             # water: 5 slots
    a.hw(0x2802); a.b_cond(COND_EQ, "count")                     # rocks: 5 slots
    a.b("ns_done")
    a.label("count")
    if wild.unown_branch:
        a.hw(0x9800, 0x6840, 0x3002)                       # r0 = &info->wildPokemon[0].species
        a.label("unown_scan")
        a.hw(0x8802, 0x2AC9); a.b_cond(COND_EQ, "ns_done")
        a.hw(0x3004, 0x3901); a.b_cond(COND_NE, "unown_scan")
    a.hw(0x2500)                                           # movs r5,#0
    a.label("ns_done")
    a.hw(0x9507)                                           # str r5,[sp,#28]
    a.ldr_lit(0, "vcount", REG_VCOUNT_ADDR)
    a.hw(0x8800, 0x9005)                                   # ldrh r0,[r0]; str r0,[sp,#20]
    a.ldr_lit(0, "sb2", pid.save_block2_ptr)
    if pid.save_block2_indirect:
        a.hw(0x6800)                                       # ldr r0,[r0]
    a.hw(0x7A81, 0x7AC2, 0x0212, 0x4311)                   # r1 = TID
    a.hw(0x7B02, 0x7B43, 0x021B, 0x431A)                   # r2 = SID
    a.hw(0x4051, 0x9103)                                   # eors r1,r2; str r1,[sp,#12]
    a.ldr_lit(0, "rng", pid.rng_value)
    a.hw(0x6806, 0x9606)                                   # ldr r6,[r0]; str r6,[sp,#24] (s0)
    a.ldr_lit(7, "attempts", attempts)
    a.ldr_lit(4, "maxiter", attempts * WILD_MAX_ITERATION_FACTOR)
    # Attempt 0 is vanilla's own attempt.
    a.ldr_lit(1, "rng", pid.rng_value)
    a.hw(0x600E, 0xA800)                                   # str r6,[r1]; add r0,sp,#0
    a.bl_label("eval")
    a.hw(0x2801); a.b_cond(COND_NE, "use_s0")              # invalid or already shiny: vanilla
    a.hw(0x3F01); a.b_cond(COND_EQ, "use_s0")              # subs r7,#1 (one attempt allowed)
    a.ldr_lit(1, "rng", pid.rng_value)
    a.hw(0x680E)                                           # ldr r6,[r1] (next start)
    a.label("loop")
    a.ldr_lit(1, "rng", pid.rng_value)
    a.hw(0x600E, 0xA800)                                   # str r6,[r1]; add r0,sp,#0
    a.bl_label("eval")
    a.hw(0x2802); a.b_cond(COND_EQ, "commit")              # shiny: commit r6
    a.ldr_lit(1, "rng", pid.rng_value)
    a.hw(0x680D)                                           # ldr r5,[r1] (end state)
    a.hw(0x2800); a.b_cond(COND_EQ, "uncounted")           # skipped attempt
    a.hw(0x3F01); a.b_cond(COND_EQ, "use_s0")              # subs r7,#1
    a.label("uncounted")
    a.hw(0x1C2E)                                           # adds r6,r5,#0
    a.hw(0x3C01); a.b_cond(COND_EQ, "use_s0")              # subs r4,#1
    a.b("loop")
    a.label("use_s0")
    a.hw(0x9E06)                                           # ldr r6,[sp,#24]
    a.label("commit")
    # Restore vanilla's frame phase, then gRngValue = r6.
    a.ldr_lit(1, "vcount", REG_VCOUNT_ADDR)
    a.hw(0x9B05, 0x880A, 0x1AD2)                           # ldr r3,[sp,#20]; ldrh r2,[r1]; subs r2,r2,r3
    a.b_cond(COND_PL, "drift")
    a.hw(0x3200 | SCANLINES_PER_FRAME)                     # adds r2,#228
    a.label("drift")
    a.hw(0x2A00 | PIDLOOP_PHASE_TOLERANCE); a.b_cond(COND_LS, "store")
    a.label("wait")
    a.hw(0x880A, 0x429A); a.b_cond(COND_NE, "wait")        # ldrh r2,[r1]; cmp r2,r3
    a.label("store")
    a.ldr_lit(1, "rng", pid.rng_value)
    a.hw(0x600E)                                           # str r6,[r1]
    a.hw(0xB00A, 0xBCF0, 0xBC01, 0x4700)                   # add sp,#40; pop {r4-r7}; pop {r0}; bx r0
    a.flush_pool()

    if clone is not None:
        _emit_clone_eval(a, data, wild, pid, clone, clone_base)
        code = a.finish()
        return code, a.labels["stub0"], a.labels["stub1"], dict(a.labels)

    # eval(frame): one dry-run attempt from the current gRngValue.
    # Returns 0 skipped (repel/Unown), 1 not shiny, 2 shiny, and leaves
    # gRngValue where the attempt's last PID pair ended.
    a.label("eval")
    a.hw(0xB5F0, 0xB082, 0x1C07)                           # push {r4-r7,lr}; sub sp,#8; adds r7,r0,#0
    a.ldr_lit(0, "ime", REG_IME_ADDR)
    a.hw(0x8801, 0x9100, 0x2100, 0x8001)                   # save IME; IME = 0
    a.hw(0x9701)                                           # str r7,[sp,#4]
    a.hw(0x69F8, 0x2800); a.b_cond(COND_EQ, "fast")        # ldr r0,[r7,#28]; need slot/level?
    # Slow path: the game's own slot, level and repel functions.
    a.hw(0x2600)                                           # movs r6,#0 (slot)
    a.hw(0x6938, 0x2800); a.b_cond(COND_NE, "fish")        # ldr r0,[r7,#16]; kind?
    a.hw(0x6878, 0x2800); a.b_cond(COND_NE, "not_land")    # ldr r0,[r7,#4]; area
    call("land", wild.land_index)
    a.hw(0x1C06); a.b("have_slot")
    a.label("not_land")
    a.hw(0x2801); a.b_cond(COND_EQ, "water")
    a.hw(0x2802); a.b_cond(COND_NE, "have_slot")
    a.label("water")
    call("water", wild.water_index)
    a.hw(0x1C06); a.b("have_slot")
    a.label("fish")
    a.hw(0x6878)                                           # ldr r0,[r7,#4] (rod)
    call("fishidx", wild.fishing_index)
    a.hw(0x1C06)
    a.label("have_slot")
    a.hw(0x0636, 0x0E36)                                   # r6 &= 0xFF
    a.hw(0x683D, 0x686D, 0x00B0, 0x182D)                   # r5 = info->wildPokemon + slot*4
    a.hw(0x1C28)                                           # adds r0,r5,#0
    call("level", wild.level)
    a.hw(0x0604, 0x0E24)                                   # r4 = level & 0xFF
    a.hw(0x68B8, 0x2801); a.b_cond(COND_NE, "no_repel")    # ldr r0,[r7,#8]; flags == 1?
    a.hw(0x1C20)                                           # adds r0,r4,#0
    call("repel", wild.repel)
    a.hw(0x0600, 0x2800); a.b_cond(COND_EQ, "skip")        # blocked by repel
    a.label("no_repel")
    if wild.unown_branch:
        a.hw(0x8868, 0x28C9); a.b_cond(COND_EQ, "skip")    # ldrh r0,[r5,#2]; Unown?
    a.ldr_lit(1, "rng", pid.rng_value)
    a.hw(0x6808)                                           # ldr r0,[r1] (state after slot and level)
    a.ldr_lit(2, "mul", LCG_MULTIPLIER)
    a.ldr_lit(3, "inc", LCG_INCREMENT)
    a.b("nature")
    # Fast path: slot and level cannot matter, so step over their two calls.
    a.label("fast")
    a.ldr_lit(1, "rng", pid.rng_value)
    a.hw(0x6808)                                           # ldr r0,[r1]
    a.ldr_lit(2, "mul", LCG_MULTIPLIER)
    a.ldr_lit(3, "inc", LCG_INCREMENT)
    a.hw(0x4350, 0x18C0, 0x4350, 0x18C0)                   # two LCG steps

    def mod25_r1() -> None:                                # r1 %= 25 for r1 <= 65656; clobbers r7
        a.ldr_lit(7, "k2621", 2621)
        a.hw(0x434F, 0x0C3F)                               # q = (r1 * 2621) >> 16
        a.hw(0x1BC9, 0x00FF, 0x1BC9, 0x007F, 0x1BC9)       # r1 -= 25q (q + 8q + 16q)
        a.hw(0x2919)                                       # cmp r1,#25
        label = f"m{len(a.code)}"
        a.b_cond(0x3, label)                               # blo
        a.hw(0x3919)                                       # subs r1,#25
        a.label(label)

    a.label("nature")
    if wild.nature_fn is None:
        a.hw(0x4350, 0x18C0, 0x0C01)                       # step; r1 = Random() value
        mod25_r1()
        a.hw(0x1C0E)                                       # r6 = nature
    else:
        # Ruby/Sapphire: call the game's PickWildMonNature on the real state,
        # so Safari Zone PokeBlock rolls are reproduced exactly.
        a.ldr_lit(1, "rng", pid.rng_value)
        a.hw(0x6008)                                       # gRngValue = state
        call("nature", wild.nature_fn)
        a.hw(0x0600, 0x0E06)                               # r6 = nature & 0xFF
        a.ldr_lit(1, "rng", pid.rng_value)
        a.hw(0x6808)                                       # state = gRngValue
        a.ldr_lit(2, "mul", LCG_MULTIPLIER)
        a.ldr_lit(3, "inc", LCG_INCREMENT)
    a.label("pid")
    a.hw(0x4350, 0x18C0, 0x0C04)                           # step; r4 = PID low
    a.hw(0x4350, 0x18C0, 0x0C05)                           # step; r5 = PID high
    a.hw(0x210B, 0x4369, 0x1909)                           # r1 = high*11 + low   (65536 = 11 mod 25)
    a.hw(0x0C0F, 0x0409, 0x0C09)                           # r7 = r1 >> 16; r1 &= 0xFFFF
    a.hw(0x19C9, 0x007F, 0x19C9, 0x00BF, 0x19C9)           # r1 += 11 * r7
    mod25_r1()
    a.hw(0x42B1); a.b_cond(COND_NE, "pid")                 # until pid % 25 == nature
    a.ldr_lit(1, "rng", pid.rng_value)
    a.hw(0x6008, 0x9F01)                                   # gRngValue = state; ldr r7,[sp,#4]
    a.hw(0x1C28, 0x4060, 0x68F9, 0x4048, 0x2201, 0x2807)   # r0 = hi^lo^(tid^sid); r2 = 1; cmp r0,#7
    a.b_cond(0x8, "done")                                  # bhi done (not shiny)
    a.hw(0x2202); a.b("done")                              # shiny
    a.label("skip")
    a.hw(0x2200)                                           # movs r2,#0
    a.label("done")
    a.ldr_lit(0, "ime", REG_IME_ADDR)
    a.hw(0x9900, 0x8001)                                   # restore IME
    a.hw(0x1C10)                                           # adds r0,r2,#0
    a.hw(0xB002, 0xBCF0, 0xBC02, 0x4708)                   # add sp,#8; pop {r4-r7}; pop {r1}; bx r1
    code = a.finish()
    return code, a.labels["stub0"], a.labels["stub1"], dict(a.labels)


def patch_wild(data: bytearray, spec: RomSpec, plan: OddsPlan, pid: PidLoopSite) -> list[str]:
    if spec.game_code == "BPEE":
        wild = find_wild_sites_emerald(data, spec, pid.random_target)
    else:
        wild = find_wild_sites(data, spec, pid.random_target)
    clone = wild.clone
    size = len(build_wild_hook(0, data, wild, pid, plan.reroll_attempts)[0])
    clone_size = (clone.end - clone.start) if clone else 0
    cave = find_free_space(data, size + clone_size + 8)
    clone_base = (cave + size + 3) & ~3
    code, stub_try, stub_fish, labels = build_wild_hook(cave, data, wild, pid, plan.reroll_attempts, clone_base)
    if len(code) != size:
        raise ValueError("wild: hook size changed between passes.")
    block = b""
    if clone is not None:
        block = relocate_clone(
            data, clone, clone_base,
            redirect={clone.with_nature: labels["dry_nature"], clone.with_gender: labels["dry_gender"]},
            veneers={t: labels[f"v_{t:x}"] for t in _clone_external_targets(data, clone)},
        )
    try_patch = _entry_patch(wild.try_generate, stub_try)
    fish_patch = _entry_patch(wild.fishing, stub_fish)
    data[cave:cave + len(code)] = code
    if block:
        data[clone_base:clone_base + len(block)] = block
    data[wild.try_generate:wild.try_generate + len(try_patch)] = try_patch
    data[wild.fishing:wild.fishing + len(fish_patch)] = fish_patch
    detail = "; nature via PickWildMonNature" if wild.nature_fn else ""
    if clone is not None:
        detail = f"; dry-runs a copy of 0x{clone.start:06X}-0x{clone.end:06X} at 0x{clone_base:06X}"
    return [
        f"0x{wild.try_generate:06X}/0x{wild.fishing:06X}: TryGenerateWildMon / fishing "
        f"-> wild hook at 0x{cave:06X} ({len(code)} bytes; up to {plan.reroll_attempts} attempts{detail})",
    ]


def detect_site_format(data: bytearray, site: PatchSite) -> str:
    if site.offset >= len(data):
        raise ValueError(f"Offset 0x{site.offset:06X} is outside ROM size.")

    one = data[site.offset]
    if one == site.default_value:
        return "u8"

    if site.offset + 1 < len(data):
        two = int.from_bytes(data[site.offset : site.offset + 2], "little")
        if two == site.default_value:
            return "u16"

    raise ValueError(
        f"Validation failed at 0x{site.offset:06X}: expected vanilla value "
        f"{site.default_value} (u8/u16), found byte=0x{one:02X}."
    )


def patch_data_legacy(data: bytearray, spec: RomSpec, plan: OddsPlan) -> list[str]:
    threshold = plan.threshold
    if threshold < 1 or threshold > MAX_NATIVE_THRESHOLD:
        raise ValueError("Internal error: threshold must be in range 1..255.")

    minus_one = max(0, threshold - 1)
    changes: list[str] = []
    seen_literals: set[int] = set()

    for site in spec.patch_sites:
        new_value = threshold if site.kind == "odds" else minus_one
        fmt = detect_site_format(data, site)

        if fmt == "u8":
            old = data[site.offset]
            data[site.offset] = new_value
        else:
            old = int.from_bytes(data[site.offset : site.offset + 2], "little")
            data[site.offset : site.offset + 2] = new_value.to_bytes(2, "little")

        changes.append(
            f"0x{site.offset:06X}: {old} -> {new_value} ({site.kind}, {fmt})"
        )

        if plan.applied_mode == "reroll" and plan.effective_bits < 16 and site.kind == "odds_minus_one":
            changes.extend(
                patch_reroll_context(
                    data=data,
                    site_offset=site.offset,
                    effective_bits=plan.effective_bits,
                    seen_literals=seen_literals,
                )
            )

    return changes


def patch_data(data: bytearray, spec: RomSpec, plan: OddsPlan) -> list[str]:
    if plan.applied_mode == "pidloop":
        return patch_data_pidloop(data, spec, plan)
    if plan.applied_mode == "canonical":
        return patch_data_canonical(data, spec, plan)
    return patch_data_legacy(data, spec, plan)


def default_output_path(input_path: Path, odds_denominator: int) -> Path:
    return input_path.with_name(f"{input_path.stem}.shiny_1in{odds_denominator}.gba")


def unique_output_path(path: Path) -> Path:
    if not path.exists():
        return path
    for i in range(2, 1000):
        candidate = path.with_name(f"{path.stem}_v{i}{path.suffix}")
        if not candidate.exists():
            return candidate
    raise ValueError(f"Could not find unique output name for {path}")


def find_gba_files(folder: Path) -> list[Path]:
    return sorted(
        [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".gba"],
        key=lambda p: p.name.lower(),
    )


def choose_from_list(items: Iterable[str], prompt: str) -> int:
    options = list(items)
    if not options:
        raise ValueError("No options available.")
    while True:
        for i, text in enumerate(options, start=1):
            print(f"  {i}. {text}")
        raw = input(prompt).strip()
        try:
            idx = int(raw)
        except ValueError:
            print("Please enter a number.")
            continue
        if 1 <= idx <= len(options):
            return idx - 1
        print(f"Please choose a number between 1 and {len(options)}.")


def prompt_for_odds() -> int:
    preset_values = [8192, 4096, 2048, 1024]
    while True:
        print("Choose shiny odds (1 in N):")
        for i, n in enumerate(preset_values, start=1):
            print(f"  {i}. 1/{n}")
        print(f"  {len(preset_values) + 1}. Custom")
        choice = input("Select option: ").strip()
        try:
            selected = int(choice)
        except ValueError:
            print("Please enter a number.")
            continue

        if 1 <= selected <= len(preset_values):
            return preset_values[selected - 1]
        if selected == len(preset_values) + 1:
            custom = input("Enter custom N for 1/N: ").strip()
            try:
                odds = int(custom)
            except ValueError:
                print("Custom value must be an integer.")
                continue
            if odds > 0:
                return odds
            print("Custom value must be greater than zero.")
            continue
        print(f"Please choose a number between 1 and {len(preset_values) + 1}.")


def patch_rom(
    input_path: Path,
    odds: int,
    mode: str,
    output_path: Path | None,
    overwrite_output: bool,
    auto_rename_output: bool = False,
) -> int:
    if not input_path.exists():
        print(f"Error: input ROM not found: {input_path}")
        return 1

    crc = crc32_of_file(input_path)
    spec = ROM_SPECS_BY_CRC.get(crc)
    if spec is None:
        print(f"Error: unsupported ROM CRC32 0x{crc:08X}.")
        print("Supported CRC32 values:")
        for s in ROM_SPECS:
            print(f"  - 0x{s.crc32:08X}  {s.name}")
        return 1

    try:
        plan = build_odds_plan(odds, mode)
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1

    output_path = output_path or default_output_path(input_path, odds)
    if output_path.resolve() == input_path.resolve():
        print("Error: output path resolves to input ROM. Refusing in-place overwrite.")
        return 1
    if output_path.exists():
        if overwrite_output:
            pass
        elif auto_rename_output:
            output_path = unique_output_path(output_path)
        else:
            print(
                f"Error: output already exists: {output_path}\n"
                "Use --overwrite-output to replace it."
            )
            return 1

    data = bytearray(input_path.read_bytes())
    try:
        changes = patch_data(data, spec, plan)
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(data)
    new_crc = crc32_of_file(output_path)

    print("ROM detected:")
    print(f"  Name:      {spec.name}")
    print(f"  Game code: {spec.game_code}")
    print(f"  Revision:  {spec.revision}")
    print(f"  CRC32:     0x{spec.crc32:08X}")
    print("")
    print("Patch summary:")
    print(f"  Requested odds: 1/{odds}")
    print(f"  Requested mode: {mode}")
    print(f"  Applied mode: {plan.applied_mode}")
    print(f"  Applied threshold: {plan.threshold} (base game is {BASE_THRESHOLD})")
    print(f"  Effective shiny bits: {plan.effective_bits}")
    print(f"  Effective odds: ~1/{plan.effective_one_in:.3f}")
    if plan.applied_mode == "canonical":
        support_tier, support_warning = describe_canonical_support_tier(plan.requested_odds)
        print(f"  Support tier: {support_tier}")
        print(f"  Canonical reroll attempts: {plan.reroll_attempts} total PID roll(s)")
        if plan.reroll_capped:
            if plan.requested_odds == 1:
                print(
                    "  Warning: requested 1/1 is capped in canonical mode to avoid severe lag; "
                    f"using {MAX_CANONICAL_REROLL_ATTEMPTS} rolls."
                )
            else:
                print(
                    "  Warning: requested odds required too many PID rerolls; "
                    f"capped at {MAX_CANONICAL_REROLL_ATTEMPTS} rolls for stability."
                )
        if support_warning:
            print(f"  Warning: {support_warning}")
        print("  Compatibility: PKHeX-canonical shiny logic preserved.")
    elif not (plan.effective_bits == 16 and plan.threshold == BASE_THRESHOLD):
        print("  Compatibility: non-vanilla shiny logic; PKHeX will only flag PID-valid shinies.")
    print(f"  Output ROM: {output_path}")
    print(f"  Output CRC32: 0x{new_crc:08X}")
    print("")
    print("Patched offsets:")
    for line in changes:
        print(f"  - {line}")
    return 0


def run_guided_mode(folder: Path) -> int:
    print("Gen 3 Shiny Odds Patcher (Guided Mode)")
    print(f"Scanning folder: {folder}")

    if not folder.exists() or not folder.is_dir():
        print(f"Error: folder does not exist or is not a directory: {folder}")
        return 1

    gba_files = find_gba_files(folder)
    if not gba_files:
        print("No .gba files found in this folder.")
        return 1

    detections: list[tuple[Path, int, RomSpec | None]] = []
    for rom in gba_files:
        crc = crc32_of_file(rom)
        detections.append((rom, crc, ROM_SPECS_BY_CRC.get(crc)))

    supported = [(p, c, s) for (p, c, s) in detections if s is not None]
    if not supported:
        print("No supported clean ROMs found in this folder.")
        print("Detected .gba files:")
        for path, crc, _ in detections:
            print(f"  - {path.name} (CRC32 0x{crc:08X})")
        return 1

    if len(supported) == 1:
        selected_path, selected_crc, selected_spec = supported[0]
        print(
            f"Found supported ROM: {selected_path.name} "
            f"({selected_spec.name}, CRC32 0x{selected_crc:08X})"
        )
    else:
        print("Multiple supported ROMs found. Choose one:")
        labels = [
            f"{path.name} | {spec.name} | CRC32 0x{crc:08X}"
            for path, crc, spec in supported
        ]
        idx = choose_from_list(labels, "Select ROM number: ")
        selected_path, selected_crc, selected_spec = supported[idx]
        print(
            f"Selected: {selected_path.name} "
            f"({selected_spec.name}, CRC32 0x{selected_crc:08X})"
        )

    odds = prompt_for_odds()
    default_out = default_output_path(selected_path, odds)
    final_out = unique_output_path(default_out) if default_out.exists() else default_out
    print(f"Output will be: {final_out.name}")

    confirm = input("Patch now? [Y/n]: ").strip().lower()
    if confirm in {"n", "no"}:
        print("Cancelled.")
        return 1

    return patch_rom(
        input_path=selected_path,
        odds=odds,
        mode="auto",
        output_path=final_out,
        overwrite_output=False,
        auto_rename_output=True,
    )


def main() -> int:
    args = parse_args()
    if args.guided or args.input_rom is None:
        try:
            return run_guided_mode(args.folder)
        except KeyboardInterrupt:
            print("\nCancelled.")
            return 1

    if args.odds is None:
        print("Error: --odds is required in non-guided mode.")
        return 1

    return patch_rom(
        input_path=args.input_rom,
        odds=args.odds,
        mode=args.mode,
        output_path=args.output,
        overwrite_output=args.overwrite_output,
        auto_rename_output=False,
    )


if __name__ == "__main__":
    raise SystemExit(main())



