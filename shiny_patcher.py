#!/usr/bin/env python3
from __future__ import annotations
import argparse
import binascii
import math
import os
from dataclasses import dataclass, replace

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

# Revisions the reroll engine has been verified on (CPU sweeps against the
# unpatched game plus gameplay saves). Other recognised revisions are refused
# until they have been checked the same way.
VERIFIED_REROLL_CRCS = {
    0xDD88761C,  # FireRed (USA) Rev 0
    0xDAFFECEC,  # LeafGreen (USA, Europe) Rev 1
    0xAEAC73E6,  # Ruby (USA, Europe) Rev 2
    0x9CC4410E,  # Sapphire (USA, Europe) Rev 2
    0x1F1C08FB,  # Emerald (USA, Europe)
    # 3.2.0: every other revision, each verified against its own unpatched game.
    0x84EE4776,  # FireRed (USA, Europe) Rev 1
    0xD69C96CC,  # LeafGreen (USA) Rev 0
    0xF0815EE7,  # Ruby (USA, Europe) Rev 0
    0x61641576,  # Ruby (USA, Europe) Rev 1
    0x554DEDC4,  # Sapphire (USA, Europe) Rev 0
    0xBAFEDAE5,  # Sapphire (Europe) Rev 1
}


def reroll_supported(spec: RomSpec) -> bool:
    return spec.crc32 in VERIFIED_REROLL_CRCS

BASE_SHINY_NUMERATOR = 65536
BASE_THRESHOLD = 8
# A Method 1 attempt costs a few dozen instructions, so the cap can be high:
# 65536 attempts miss a shiny only ~0.03% of the time.
PIDLOOP_MAX_ATTEMPTS = 65536
REG_IME_ADDR = 0x04000208
THUMB_BL_MIN_DELTA = -0x400000
THUMB_BL_MAX_DELTA = 0x3FFFFE
ROM_EXEC_BASE = 0x08000000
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
            "Desired shiny rate as '1 in N', from 1 (almost always) to 8192 (the base game). "
            "Example: 64 makes shinies about 128 times more likely."
        ),
    )
    parser.add_argument(
        "--mode",
        choices=("auto", "pidloop", "canonical", "reroll"),
        default="auto",
        help=(
            "auto (default): real shinies that match what the unpatched game can produce, "
            "in every way the games create a Pokemon. pidloop, canonical and reroll are "
            "other names for it."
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


def build_reroll_plan(
    odds: int,
    requested_mode: str,
    max_attempts: int = PIDLOOP_MAX_ATTEMPTS,
    applied_mode: str = "pidloop",
) -> OddsPlan:
    """Attempts n such that 1 - (1 - 1/8192)^n is closest to 1/odds."""
    if odds <= 0:
        raise ValueError("--odds must be a positive integer.")
    if odds > 8192:
        raise ValueError("Odds must be between 1/1 and 1/8192 (the base game rate).")

    base_p = 1.0 / 8192.0
    target_p = 1.0 / float(odds)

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


REROLL_MODES = {"auto", "pidloop", "canonical", "reroll"}  # canonical/reroll: 2.x names, same engine now


def build_odds_plan(odds: int, mode: str) -> OddsPlan:
    if mode not in REROLL_MODES:
        raise ValueError(f"Unsupported mode: {mode} (the old legacy/native threshold mode was removed in 3.1.1)")
    return build_reroll_plan(odds, mode)


def read_halfword(data: bytearray, offset: int) -> int:
    return int.from_bytes(data[offset : offset + 2], "little")


def write_halfword(data: bytearray, offset: int, value: int) -> None:
    data[offset : offset + 2] = value.to_bytes(2, "little")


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


def find_create_box_mon_call_layout(data: bytearray, cmp_offset: int) -> tuple[int, int]:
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


def shiny_check_site(spec: RomSpec) -> PatchSite:
    candidates = [s for s in spec.patch_sites if s.kind == "odds_minus_one" and s.default_value == 0x07]
    if not candidates:
        raise ValueError("Canonical patch site not found for this ROM.")
    return min(candidates, key=lambda s: s.offset)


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

    def adr(self, rd: int, label: str) -> None:
        """rd = address of a word-aligned label up to 1020 bytes ahead (add rd,pc,#imm)."""
        self.fixups.append((len(self.code), f"adr{rd}", label))
        self.hw(0xA000 | (rd << 8))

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
            else:  # ldr rd,[pc,#imm] / add rd,pc,#imm
                rd = int(kind[3:])
                base = (addr + 4) & ~3
                offset = target - base
                if offset < 0 or offset % 4 or offset > 1020:
                    raise ValueError(f"literal {label} out of range")
                value = (0xA000 if kind.startswith("adr") else 0x4800) | (rd << 8) | (offset >> 2)
            self.code[pos:pos + 2] = value.to_bytes(2, "little")
        return bytes(self.code)


COND_EQ, COND_NE, COND_LS, COND_PL = 0x0, 0x1, 0x9, 0x5

LCG_MULTIPLIER = 0x41C64E6D
LCG_INCREMENT = 0x6073


def lcg_jump(steps: int) -> tuple[int, int]:
    """(mul, add) that advance the LCG by `steps` in one multiply-add."""
    mul, add, jm, ja = LCG_MULTIPLIER, LCG_INCREMENT, 1, 0
    while steps:
        if steps & 1:
            jm, ja = (jm * mul) & 0xFFFFFFFF, (ja * mul + add) & 0xFFFFFFFF
        add = (add * (mul + 1)) & 0xFFFFFFFF
        mul = (mul * mul) & 0xFFFFFFFF
        steps >>= 1
    return jm, ja


# Wild candidates after vanilla's own attempt start this far apart on the RNG
# cycle. Chaining attempts one after another from the current state made the
# search windows of consecutive encounters overlap (the RNG moves little between
# them), so outcomes clustered: streaks after a shiny stretch, long droughts after
# an empty one. With a large odd jump, each encounter tests its own candidates.
WILD_CANDIDATE_JUMP = 0x0A3C9F5B


def wild_window(attempts: int) -> tuple[int, int]:
    """(window, stride) for wild candidates. Candidates sit at offsets
    (i * stride) mod window ahead of the current state: spread out, so two
    encounters close together test different states, yet never far ahead. A wild
    Pokemon then traces back to a plausible number of RNG steps after boot
    (Emerald restarts its RNG at 0 on every boot), not to an arbitrary point on
    the 2^32 cycle. The window grows with the number of candidates so their
    coverage overlaps little: about 260,000 steps at 1/64, 65,536 at rarer odds."""
    window = 1 << 16
    while window < attempts * 1024 and window < 1 << 24:
        window <<= 1
    stride = int(window * 0.6180339887) | 1                # golden-ratio stride: even spread
    return window, stride


def wild_span(window: int) -> int:
    """Where the window may sit: at a hashed position within this many steps ahead.
    A fixed window right at the current state makes encounters close together
    search the same window again and again; how many shiny-able PID pairs a window
    holds varies by chance, and failing keeps you in a poor window while finding
    a shiny moves you on, so the average rate dropped (about 20% at 1/512 when
    encounters came back to back). Windows at unrelated places in a span at least
    16 times larger remove that."""
    return max(window * 16, 1 << 22)
REG_VCOUNT_ADDR = 0x04000006
SCANLINES_PER_FRAME = 228
# If the search drifts more than this many scanlines from where the hook
# started, wait for that scanline again before committing (see below).
PIDLOOP_PHASE_TOLERANCE = 8
# Never wait for the scanline forever: an interrupt handler (Emerald's VBlank
# sound mixing, for one) can cover the same scanlines every frame, so the main
# code might never see an exact value. Stop anywhere in the tolerance window, and
# after this many checks (a few frames) regardless.
PHASE_WAIT_LIMIT = 0x10000


def _emit_phase_wait(a: "ThumbAsm", prefix: str, target_reg: int) -> None:
    """Wait until REG_VCOUNT is at most PIDLOOP_PHASE_TOLERANCE lines past the
    target scanline (in r<target_reg>), or PHASE_WAIT_LIMIT checks have passed.
    Expects r1 = &REG_VCOUNT; clobbers r2 and r7."""
    a.ldr_lit(7, f"{prefix}limit", PHASE_WAIT_LIMIT)
    a.label(f"{prefix}wait")
    a.hw(0x880A, 0x1A00 | (target_reg << 6) | (2 << 3) | 2)  # ldrh r2,[r1]; subs r2,r2,target
    a.b_cond(COND_PL, f"{prefix}ahead")
    a.hw(0x3200 | SCANLINES_PER_FRAME)                     # adds r2,#228
    a.label(f"{prefix}ahead")
    a.hw(0x2A00 | PIDLOOP_PHASE_TOLERANCE); a.b_cond(COND_LS, f"{prefix}done")
    a.hw(0x3F01); a.b_cond(COND_NE, f"{prefix}wait")       # subs r7,#1
    a.label(f"{prefix}done")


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
    _emit_phase_wait(a, "pl_", 3)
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
    if not reroll_supported(spec):
        raise ValueError(
            f"{spec.name} Rev {spec.revision} isn't supported by this version yet. Supported: "
            "every known revision of FireRed, LeafGreen, Ruby, Sapphire and Emerald."
        )
    cmp_offset = shiny_check_site(spec).offset
    create_box_call = find_create_box_mon_call_layout(data, cmp_offset)[0] - 4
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
        changes += patch_eggs(data, spec, plan, site)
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
# Lead abilities that add Random() calls to Emerald's wild chain:
# Static, Intimidate, Synchronize, Magnet Pull, Pressure, Keen Eye, Hustle,
# Cute Charm, Vital Spirit.
EMERALD_WILD_ABILITIES = (9, 22, 28, 42, 46, 51, 55, 56, 72)
ABILITY_SYNCHRONIZE = 28
EMERALD_LEVEL_ABILITIES = (46, 55, 72)  # Pressure, Hustle, Vital Spirit: one extra level roll
WILD_MAX_ITERATION_FACTOR = 4  # cap on dry-run attempts, including skipped ones
WILD_RETRIES = 8  # runs of the game's own function when VBlank spoils a found shiny


@dataclass(frozen=True)
class FeebasSite:
    """FishingWildEncounter (RS/E): CheckFeebas first, then Feebas or a normal catch."""
    entry: int          # FishingWildEncounter
    check_feebas: int   # CheckFeebas (one Random() % 100 on Route 119)
    cf_call: int        # its `bl CheckFeebas` (the hook resumes right after it)
    feebas_info: int    # the Feebas WildPokemon entry (address)
    header_fn: int      # GetCurrentMapWildMonHeader
    headers: int        # gWildMonHeaders (address)
    merge: int = 0      # where both branches continue (r4 = species): stats, battle start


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
    outbreak: int | None = None    # SetUpMassOutbreakEncounter (RS/E)
    feebas: FeebasSite | None = None  # RS/E: the fishing hook moves up to FishingWildEncounter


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
    create_mon = find_create_mon_start(data, shiny_check_site(spec).offset)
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
    outbreak = _outbreak_site(data, entries, repel) if nature_fn is not None else None
    wild = WildSites(try_generate, fishing_start, generate, land, water, fish_index, level, repel,
                     random_target, umod, enemy_party, nature_fn, unown_branch, None, outbreak)
    if nature_fn is not None:                              # Ruby/Sapphire: Feebas on Route 119
        wild = replace(wild, feebas=_feebas_site(data, wild))
    return wild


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
    create_mon = find_create_mon_start(data, shiny_check_site(spec).offset)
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
    repel_fn = try_targets[try_targets.index(level) + 1]
    outbreak = _outbreak_site(data, entries, repel_fn)
    later = sorted(st for st, _ in entries if st > fishing)
    end = later[0] if later else fishing + 0x40
    if outbreak is not None and outbreak == end:
        end = _function_end(data, outbreak)  # the outbreak setup follows directly: copy it too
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
    if outbreak is not None and not clone.start <= outbreak < clone.end:
        outbreak = None
    wild = WildSites(try_generate, fishing, create_wild, 0, water, 0, level, repel,
                     random_target, None, enemy_party, None, False, clone, outbreak)
    return replace(wild, feebas=_feebas_site(data, wild))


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
    if wild.outbreak is not None:
        _emit_outbreak_roll_check(a, data, wild, pid)
    fb = wild.feebas
    if fb is not None:
        # The game's own CheckFeebas and level roll (Hustle and co. included);
        # then CreateWildMon: the copy on path 1, else the fast nature/PID chain.
        fn = lambda off: (ROM_EXEC_BASE + off) | 1
        a.hw(0x6A78, 0x2800); a.b_cond(COND_EQ, "fb_no")   # ldr r0,[r7,#36]
        a.ldr_lit(3, "checkfeebas", fn(fb.check_feebas)); a.bl_label("call_r3")
        a.hw(0x0600); a.b_cond(COND_EQ, "fb_no")
        a.ldr_lit(0, "fbinfo", fb.feebas_info)
        a.ldr_lit(3, "fblevel", fn(wild.level)); a.bl_label("call_r3")
        a.hw(0x0604, 0x0E24)                               # r4 = level
        a.hw(0x69F8, 0x2801); a.b_cond(COND_NE, "fb_fast")
        a.ldr_lit(0, "fbinfo", fb.feebas_info)
        a.hw(0x8840, 0x1C21)                               # r0 = species; r1 = level
        a.bl(clone_base + (wild.generate - clone.start))
        a.hw(0x2001); a.b("gotc")
        a.label("fb_fast")
        a.ldr_lit(1, "rng", pid.rng_value)
        a.hw(0x6808)
        a.ldr_lit(2, "mul", LCG_MULTIPLIER)
        a.ldr_lit(3, "inc", LCG_INCREMENT)
        a.b("ef_no_level")
        a.label("fb_no")
    a.hw(0x69F8, 0x2801); a.b_cond(COND_NE, "e_eval_fast") # ldr r0,[r7,#28]; path 1 runs the game's code
    a.hw(0x6838, 0x6879)                                   # r0 = info; r1 = area or rod
    a.hw(0x693A, 0x2A00); a.b_cond(COND_NE, "fishc")       # kind?
    a.hw(0x68BA)                                           # r2 = flags
    a.bl(try_clone)
    a.b("gotc")
    a.label("fishc")
    if wild.outbreak is not None:
        a.hw(0x2A02); a.b_cond(COND_NE, "fishc2")          # kind 2: outbreak
        a.hw(0x68B8)                                       # r0 = flags
        a.bl(clone_base + (wild.outbreak - clone.start))
        a.b("gotc")
        a.label("fishc2")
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
    a.hw(0x6939, 0x2902); a.b_cond(COND_EQ, "ef_no_level") # outbreak: no slot/level rolls
    a.hw(0x4350, 0x18C0, 0x4350, 0x18C0)                   # slot, level
    a.hw(0x69F9, 0x2902); a.b_cond(COND_NE, "ef_no_level") # path 2?
    a.hw(0x4350, 0x18C0)                                   # Hustle/Vital Spirit/Pressure roll
    a.label("ef_no_level")
    a.hw(0x69F9, 0x2903); a.b_cond(COND_NE, "ef_nature")   # path 3?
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


def _function_end(data: bytearray, start: int, limit: int = 0x200) -> int:
    """Start of the next function: the first `push {..., lr}` after `start` that is
    not inside a literal pool the code before it loads from."""
    literals: set[int] = set()
    for off in range(start + 2, start + limit, 2):
        hw = read_halfword(data, off - 2)
        if (hw & 0xF800) == 0x4800 and off - 2 not in literals:
            lit = ((off - 2 + 4) & ~3) + ((hw & 0xFF) << 2)
            literals.update((lit, lit + 2))
        if off not in literals and (read_halfword(data, off) & 0xFF00) == 0xB500:
            return off
    raise ValueError(f"wild: no function after 0x{start:06X}")


def _outbreak_site(data: bytearray, entries: list[tuple[int, list[int]]], repel: int) -> int | None:
    """SetUpMassOutbreakEncounter: the CreateWildMon caller whose only call before it is the repel check."""
    found = [st for st, t in entries if t == [repel]]
    return found[0] if len(found) == 1 else None


def _emit_outbreak_roll_check(a: "ThumbAsm", data: bytearray, wild: WildSites, pid: PidLoopSite) -> None:
    """For an outbreak attempt (frame kind 2, r7 = frame): the game reaches
    SetUpMassOutbreakEncounter only after DoMassOutbreakEncounterTest rolled
    Random() % 100 < outbreakPokemonProbability. That roll produced the start
    state, so its value is state >> 16. A candidate whose roll would have failed
    is not a state the game could set up an outbreak from: skip it.
    Clobbers r0-r3."""
    a.hw(0x6938, 0x2802); a.b_cond(COND_NE, "ob_roll_ok")  # ldr r0,[r7,#16]; outbreak?
    ops = _outbreak_level_code(data, wild.outbreak, wild.repel)
    if ops[-1] != ("hw", 0x7800):
        raise ValueError("wild: outbreak level load does not end in ldrb r0,[r0]")
    for n, op in enumerate(ops[:-1]):                      # r0 = &outbreakPokemonLevel
        if op[0] == "lit":
            a.ldr_lit(op[1], f"obroll{n}", op[2])
        else:
            a.hw(op[1])
    a.hw(0x7B40, 0x1C02)                                   # r2 = outbreakPokemonProbability (level + 13)
    a.ldr_lit(1, "rng", pid.rng_value)
    a.hw(0x6809, 0x0C09)                                   # r1 = state >> 16 (the roll's Random())
    a.ldr_lit(0, "k5242", 5242)
    a.hw(0x4348, 0x0CC0, 0x2364, 0x4358, 0x1A09)           # r1 -= ((r1 * 5242) >> 19) * 100
    a.hw(0x2964); a.b_cond(0x3, "ob_roll_mod")             # cmp r1,#100; blo
    a.hw(0x3964)                                           # subs r1,#100
    a.label("ob_roll_mod")
    a.hw(0x4291); a.b_cond(0x3, "ob_roll_ok")              # cmp r1,r2; blo: the roll says outbreak
    a.b("skip")
    a.label("ob_roll_ok")


def _outbreak_level_code(data: bytearray, outbreak: int, repel: int) -> list[tuple]:
    """The instructions SetUpMassOutbreakEncounter runs to load the outbreak level
    into r0 for its repel check: everything after its flag test up to the
    `bl IsWildLevelAllowedByRepel`. PC-relative loads become ("lit", rd, value);
    the rest must be plain register/memory ops and are copied as ("hw", value)."""
    for off in range(outbreak, outbreak + 0x40, 2):
        hw = read_halfword(data, off)
        if (hw & 0xF800) == 0xF000 and decode_thumb_bl_target(data, off) == repel:
            break
    else:
        raise ValueError(f"wild: no repel call in the outbreak setup at 0x{outbreak:06X}")
    start = off
    while start > outbreak and (read_halfword(data, start - 2) & 0xF000) != 0xD000:
        start -= 2
    if start == outbreak:
        raise ValueError("wild: no flag test before the outbreak repel check")
    ops: list[tuple] = []
    for pc in range(start, off, 2):
        hw = read_halfword(data, pc)
        if (hw & 0xF800) == 0x4800:
            lit = ((pc + 4) & ~3) + ((hw & 0xFF) << 2)
            ops.append(("lit", (hw >> 8) & 7, int.from_bytes(data[lit:lit + 4], "little")))
        elif (hw & 0xE000) in (0x0000, 0x2000, 0x6000) or (hw & 0xFC00) == 0x4000 or (hw & 0xF000) == 0x7000:
            ops.append(("hw", hw))                     # shifts/adds, movs/adds imm, ALU, ldr/ldrb imm
        else:
            raise ValueError(f"wild: unexpected outbreak level code at 0x{pc:06X}")
    return ops


def _feebas_site(data: bytearray, wild: WildSites) -> FeebasSite | None:
    """FishingWildEncounter: the only caller of the fishing function. It calls
    CheckFeebas, then either ChooseWildMonLevel(&feebas) + CreateWildMon, or
    GetCurrentMapWildMonHeader + the fishing function."""
    callers = _bl_callers(data, wild.fishing, wild.fishing, min(len(data) - 4, wild.fishing + 0x2000))
    if len(callers) != 1:
        return None
    entry = callers[0]
    while entry > callers[0] - 0x80 and (read_halfword(data, entry) & 0xFF00) != 0xB500:
        entry -= 2
    calls = _bl_targets(data, entry, callers[0] + 4)
    if [t for _, t in calls][1:3] != [wild.level, wild.generate] or len(calls) != 5 or calls[4][1] != wild.fishing:
        return None
    r4_loads = []
    for off in range(entry, callers[0], 2):
        hw = read_halfword(data, off)
        if (hw & 0xFF00) == 0x4C00:                        # ldr r4,[pc,#imm]
            lit = ((off + 4) & ~3) + ((hw & 0xFF) << 2)
            r4_loads.append(int.from_bytes(data[lit:lit + 4], "little"))
    if len(r4_loads) != 2 or 0x3410 not in [read_halfword(data, o) for o in range(calls[3][0], callers[0], 2)]:
        return None                                        # headers + 0x10 = fishMonsInfo
    cf_call = calls[0][0]
    if len(_entry_patch(entry, 0)) > cf_call + 4 - entry:
        return None
    _displaced(data, entry, cf_call - entry)
    after_generate = calls[2][0] + 4
    hw = read_halfword(data, after_generate)
    if (hw & 0xF800) != 0xE000:                            # b <merge> after CreateWildMon
        return None
    merge = after_generate + 4 + 2 * ((hw & 0x7FF) - (0x800 if hw & 0x400 else 0))
    if read_halfword(data, callers[0] + 4) & 0xFFC0 != 0x0400 or merge != callers[0] + 8:
        return None                                        # fishing result -> r4 right before merge
    return FeebasSite(entry, calls[0][1], cf_call, r4_loads[0], calls[3][1], r4_loads[1], merge)


def _unown_site(data: bytearray, generate: int) -> tuple[int, int, int, int]:
    """FRLG GenerateWildMon's Unown branch: (gSaveBlock1Ptr, first chamber map
    number, letter table, GenerateUnownPersonalityByLetter). The letter is
    table[(mapNum - first) * 12 + slot]."""
    for off in range(generate, generate + 0x40, 2):
        if (read_halfword(data, off) & 0xF8FF) == 0x28C9 and (read_halfword(data, off + 2) & 0xFF00) == 0xD000:
            hw = read_halfword(data, off + 2)
            target = off + 6 + 2 * ((hw & 0xFF) - (0x100 if hw & 0x80 else 0))
            break
    else:
        raise ValueError("wild: no Unown branch in GenerateWildMon.")
    loads: dict[int, int] = {}
    base = None
    for pc in range(target, target + 0x30, 2):
        hw = read_halfword(data, pc)
        if (hw & 0xF800) == 0x4800 and (hw >> 8) & 7 not in loads:
            lit = ((pc + 4) & ~3) + ((hw & 0xFF) << 2)
            loads[(hw >> 8) & 7] = int.from_bytes(data[lit:lit + 4], "little")
        elif (hw & 0xFF00) == 0x3900 and base is None:
            base = hw & 0xFF
        elif (hw & 0xF800) == 0xF000:
            if 0 not in loads or 2 not in loads or base is None:
                break
            return loads[0], base, loads[2], decode_thumb_bl_target(data, pc)
    raise ValueError("wild: unexpected Unown branch in GenerateWildMon.")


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
    stub_kinds = [(0, wild.try_generate, try_len)]
    if wild.feebas is None:
        stub_kinds.append((1, wild.fishing, fish_len))
    if wild.outbreak is not None:
        stub_kinds.append((2, wild.outbreak, len(_entry_patch(wild.outbreak, 0))))
    a = ThumbAsm(cave)
    fn = lambda off: (ROM_EXEC_BASE + off) | 1

    def call(name: str, target: int) -> None:  # call a game function through `bx r3`
        a.ldr_lit(3, name, fn(target))
        a.bl_label("call_r3")

    a.label("call_r3")
    a.hw(0x4718, 0x46C0)                                   # bx r3; nop

    # Entry stubs. Search, then run the game's own function as a subroutine. VBlank
    # calls Random() once a frame, and when it lands before the PID is complete it
    # changes the result: if the search expected a shiny and the result is not one,
    # search again from the current state and rerun (WILD_RETRIES runs at most).
    # Every result is one uninterrupted run of the game's own code.
    def shiny_check(out: str) -> None:                     # gEnemyParty[0] shiny -> out
        a.ldr_lit(1, "enemy", wild.enemy_party)
        a.hw(0x680A, 0x684B, 0x405A)                       # r2 = pid ^ otid
        a.hw(0x0C13, 0x0412, 0x0C12, 0x405A, 0x2A07)       # fold halves; cmp #7
        a.b_cond(COND_LS, out)

    for kind, entry, length in stub_kinds:
        a.label(f"stub{kind}")
        a.hw(0xB517, 0xB081)                               # push {r0,r1,r2,r4,lr}; sub sp,#4
        a.hw(0x2400 | WILD_RETRIES)                        # r4 = runs left
        a.label(f"retry{kind}")
        a.hw(0x9801, 0x9902, 0x9A03)                       # args
        if kind == 1:
            a.hw(0x2200)                                   # movs r2,#0 (no repel check)
        if kind == 2:
            a.hw(0x1C02, 0x2000, 0x2100)                   # r2 = flags (arg 0); r0 = r1 = 0
        a.hw(0x2300 | kind, 0x2C00 | WILD_RETRIES)        # movs r3,#kind; first run?
        a.b_cond(COND_EQ, f"first{kind}")
        a.hw(0x3380)                                       # retry: r3 |= 0x80 (no phase wait)
        a.label(f"first{kind}")
        a.bl_label("search")
        a.hw(0x9000)                                       # [sp] = shiny expected
        a.hw(0x9801, 0x9902, 0x9A03)
        a.bl_label(f"orig{kind}")                          # the game's own function
        a.hw(0x9900, 0x2900); a.b_cond(COND_EQ, f"out{kind}")
        if kind != 1:
            a.hw(0x2800); a.b_cond(COND_EQ, f"out{kind}")  # no encounter: keep it
        shiny_check(f"out{kind}")
        a.hw(0x3C01); a.b_cond(COND_NE, f"retry{kind}")
        a.label(f"out{kind}")
        a.hw(0xB001, 0xBC0E, 0xBC10, 0xBC02, 0x4708)       # add sp,#4; pop {r1-r3}; pop {r4}; pop {r1}; bx r1
        a.label(f"orig{kind}")
        for off in range(0, length, 2):
            a.hw(read_halfword(data, entry + off))
        _displaced(data, entry, length)
        a.ldr_lit(3, f"resume{kind}", fn(entry + length))
        a.hw(0x4718)                                       # bx r3
        a.flush_pool()

    fb = wild.feebas
    if fb is not None:
        # FishingWildEncounter(rod): its own prologue, then search, CheckFeebas and
        # the Feebas or normal catch as the game does them (checked and retried
        # like the others), then on into the game's code at the merge point with
        # r4 = species for the stats, angler and battle start.
        def fish_info() -> None:                           # r0 = gWildMonHeaders[map].fishMonsInfo
            call("wildheader", fb.header_fn)
            a.hw(0x0400, 0x0C00)                           # r0 = header index (u16)
            a.hw(0x0081, 0x1809, 0x0089)                   # r1 = index * 20
            a.ldr_lit(2, "fishinfo", fb.headers + 0x10)
            a.hw(0x1889, 0x6808)

        a.label("stub3")
        for off in range(fb.entry, fb.cf_call, 2):
            a.hw(read_halfword(data, off))                 # push {r4,r5,lr}; r5 = rod
        a.hw(0xB082, 0x2000 | WILD_RETRIES, 0x9001)        # sub sp,#8; [sp,#4] = runs left
        a.label("retry3")
        fish_info()
        a.hw(0x1C29, 0x2200)                               # r1 = rod; r2 = 0
        a.hw(0x9B01, 0x2B00 | WILD_RETRIES)                # first run?
        a.b_cond(COND_EQ, "first3")
        a.hw(0x2383); a.b("go3")                           # retry: kind 3 | 0x80 (no phase wait)
        a.label("first3")
        a.hw(0x2303)                                       # kind 3
        a.label("go3")
        a.bl_label("search")
        a.hw(0x9000)                                       # [sp] = shiny expected
        call("checkfeebas", fb.check_feebas)
        a.hw(0x0600); a.b_cond(COND_EQ, "fb_fish")
        a.ldr_lit(0, "fbinfo", fb.feebas_info)
        call("level", wild.level)
        a.hw(0x1C01)                                       # r1 = level
        a.ldr_lit(0, "fbinfo", fb.feebas_info)
        a.hw(0x8844, 0x1C20)                               # r4 = r0 = Feebas species
        call("createwild", wild.generate)
        a.b("fb_check")
        a.label("fb_fish")
        fish_info()
        a.hw(0x1C29)                                       # r1 = rod
        call("fishmon", wild.fishing)
        a.hw(0x0400, 0x0C04)                               # r4 = species
        a.label("fb_check")
        a.hw(0x9800, 0x2800); a.b_cond(COND_EQ, "fb_out")
        shiny_check("fb_out")
        a.hw(0x9801, 0x3801, 0x9001); a.b_cond(COND_NE, "retry3")
        a.label("fb_out")
        a.hw(0xB002)                                       # add sp,#8
        a.ldr_lit(3, "fbmerge", fn(fb.merge))
        a.hw(0x4718)                                       # bx r3
        a.flush_pool()

    # search(info, area_or_rod, flags, kind | retry << 7). Frame: [0]info [4]area
    # [8]flags [12]tid^sid [16]kind [20]start scanline [24]s0 [28]path
    # [32]lead nature [36]check Feebas first [40]retry (commit without the phase wait)
    a.label("search")
    a.hw(0xB5F0, 0xB08B)                                   # push {r4-r7,lr}; sub sp,#44
    a.hw(0x09DC, 0x065B, 0x0E5B, 0x940A)                   # [40] = retry (r3 bit 7); r3 = kind
    a.hw(0x9000, 0x9101, 0x9202, 0x9304)                   # str r0-r3 -> [sp,#0/4/8/16]
    if wild.feebas is not None:
        a.hw(0x2500, 0x9804, 0x2803); a.b_cond(COND_NE, "fb_kind")
        a.hw(0x2001, 0x9004, 0x2501)                       # kind 1 (fishing); r5 = 1
        a.label("fb_kind")
        a.hw(0x9509)                                       # str r5,[sp,#36] (check Feebas first)
    if wild.outbreak is not None:
        # Outbreak: no slot or level rolls, fixed level. If an active repel blocks
        # that level, no attempt can change it, so keep vanilla's own result
        # ([28] = 4); otherwise only the nature onward is searched.
        a.hw(0x9804, 0x2802); a.b_cond(COND_NE, "not_outbreak")
        a.hw(0x2500)                                       # movs r5,#0
        a.hw(0x9802, 0x2101, 0x4208); a.b_cond(COND_EQ, "ob_norepel")
        for n, op in enumerate(_outbreak_level_code(data, wild.outbreak, wild.repel)):
            if op[0] == "lit":                             # r0 = the outbreak level, as the game loads it
                a.ldr_lit(op[1], f"oblvl{n}", op[2])
            else:
                a.hw(op[1])
        call("repel", wild.repel)
        a.hw(0x0600, 0x2800); a.b_cond(COND_NE, "ob_norepel")
        a.hw(0x2504)                                       # path 4: keep vanilla
        a.b("ns_done")
        a.label("ob_norepel")
        if clone is not None:
            a.hw(0x2501)                                   # movs r5,#1: abilities that add rolls dry-run
            a.b("e_norepel")                               # lead-ability classification
        else:
            a.b("ns_done")
        a.label("not_outbreak")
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
    if wild.outbreak is not None:
        a.hw(0x9807, 0x2804); a.b_cond(COND_EQ, "use_s0")  # path 4: no search
    a.ldr_lit(7, "attempts", attempts)
    a.ldr_lit(4, "maxiter", attempts * WILD_MAX_ITERATION_FACTOR)
    # A retry delivers a shiny the first search already found at the chosen odds,
    # so it may search as long as 1/1 does.
    a.hw(0x980A, 0x2800); a.b_cond(COND_EQ, "budget_set")
    a.ldr_lit(7, "retry_attempts", PIDLOOP_MAX_ATTEMPTS)
    a.ldr_lit(4, "retry_maxiter", PIDLOOP_MAX_ATTEMPTS * WILD_MAX_ITERATION_FACTOR)
    a.label("budget_set")
    # Attempt 0 is vanilla's own attempt.
    a.ldr_lit(1, "rng", pid.rng_value)
    a.hw(0x600E, 0xA800)                                   # str r6,[r1]; add r0,sp,#0
    a.bl_label("eval")
    a.hw(0x2802); a.b_cond(COND_EQ, "s0_shiny")            # already shiny: vanilla's own
    a.hw(0x2801); a.b_cond(COND_NE, "use_s0")              # skipped: vanilla
    a.hw(0x3F01); a.b_cond(COND_EQ, "use_s0")              # subs r7,#1 (one attempt allowed)
    # Candidates at s0 + (i * stride) mod window: r5 = current offset, r6 = state.
    window, stride = wild_window(attempts)
    step_mul, step_add = lcg_jump(stride)
    wrap_mul, wrap_add = lcg_jump((stride - window) & 0xFFFFFFFF)
    # Put the window at a position hashed from s0 within the span, so even
    # encounters right after one another search unrelated windows:
    # r6 = advance(s0, h), r5 = 0 (offset within the window).
    bits = wild_span(window).bit_length() - 1
    a.hw(0x1C30)                                           # r0 = s0
    a.ldr_lit(1, "golden", 0x9E3779B1)
    a.hw(0x4348, 0x0800 | ((32 - bits) << 6), 0x2500)      # r0 = (s0 * golden) >> (32 - bits); r5 = 0
    a.adr(2, "pow2_table")                                 # r2 = jump table for 2^k steps
    a.label("hash_loop")
    a.hw(0x2800); a.b_cond(COND_EQ, "next_candidate")      # no bits left
    a.hw(0x0840); a.b_cond(0x3, "hash_skip")               # lsrs r0,#1; bcc
    a.hw(0x6811, 0x434E, 0x6851, 0x1876)                   # r6 = r6 * table[k].mul + table[k].add
    a.label("hash_skip")
    a.hw(0x3208); a.b("hash_loop")                         # next table entry
    a.label("next_candidate")
    a.ldr_lit(1, "win_stride", stride)
    a.hw(0x186D)                                           # r5 += stride
    a.ldr_lit(1, "win_size", window)
    a.hw(0x428D); a.b_cond(0x3, "no_wrap")                 # cmp r5,window; blo
    a.hw(0x1A6D)                                           # r5 -= window
    a.ldr_lit(1, "wrap_mul", wrap_mul)
    a.hw(0x434E)                                           # r6 = advance(r6, stride - window)
    a.ldr_lit(1, "wrap_add", wrap_add)
    a.hw(0x1876)
    a.b("loop")
    a.label("no_wrap")
    a.ldr_lit(1, "step_mul", step_mul)
    a.hw(0x434E)                                           # r6 = advance(r6, stride)
    a.ldr_lit(1, "step_add", step_add)
    a.hw(0x1876)
    a.label("loop")
    a.ldr_lit(1, "rng", pid.rng_value)
    a.hw(0x600E, 0xA800)                                   # str r6,[r1]; add r0,sp,#0
    a.bl_label("eval")
    a.hw(0x2802); a.b_cond(COND_EQ, "commit")              # shiny: commit r6
    a.hw(0x2800); a.b_cond(COND_EQ, "uncounted")           # skipped attempt
    a.hw(0x3F01); a.b_cond(COND_EQ, "use_s0")              # subs r7,#1
    a.label("uncounted")
    a.hw(0x3C01); a.b_cond(COND_EQ, "use_s0")              # subs r4,#1
    a.b("next_candidate")
    a.label("use_s0")
    a.hw(0x2500, 0x9E06); a.b("phase")                     # r5 = 0 (no shiny expected); r6 = s0
    a.label("s0_shiny")
    a.hw(0x2501, 0x9E06); a.b("phase")
    a.label("commit")
    a.hw(0x2501)                                           # r5 = 1: shiny expected
    a.label("phase")
    a.hw(0x980A, 0x2800); a.b_cond(COND_NE, "store")       # a retry runs right away
    # Restore vanilla's frame phase, then gRngValue = r6.
    a.ldr_lit(1, "vcount", REG_VCOUNT_ADDR)
    a.hw(0x9B05)                                           # ldr r3,[sp,#20] (start scanline)
    _emit_phase_wait(a, "wild_", 3)
    a.label("store")
    a.ldr_lit(1, "rng", pid.rng_value)
    a.hw(0x600E, 0x1C28)                                   # str r6,[r1]; return r5
    a.hw(0xB00B, 0xBCF0, 0xBC02, 0x4708)                   # add sp,#44; pop {r4-r7}; pop {r1}; bx r1
    a.flush_pool()
    if len(a.code) % 4:
        a.hw(0x46C0)
    a.label("pow2_table")                                  # (mul, add) advancing 2^k steps
    for k in range(wild_span(window).bit_length() - 1):
        m, c = lcg_jump(1 << k)
        a.code.extend(m.to_bytes(4, "little") + c.to_bytes(4, "little"))

    if clone is not None:
        _emit_clone_eval(a, data, wild, pid, clone, clone_base)
        code = a.finish()
        return code, a.labels["stub0"], a.labels.get("stub1", a.labels.get("stub3")), dict(a.labels)

    # eval(frame): one dry-run attempt from the current gRngValue.
    # Returns 0 skipped (repel/Unown), 1 not shiny, 2 shiny, and leaves
    # gRngValue where the attempt's last PID pair ended.
    a.label("eval")
    a.hw(0xB5F0, 0xB082, 0x1C07)                           # push {r4-r7,lr}; sub sp,#8; adds r7,r0,#0
    a.ldr_lit(0, "ime", REG_IME_ADDR)
    a.hw(0x8801, 0x9100, 0x2100, 0x8001)                   # save IME; IME = 0
    a.hw(0x9701)                                           # str r7,[sp,#4]
    if wild.outbreak is not None:
        _emit_outbreak_roll_check(a, data, wild, pid)
    if wild.feebas is not None:
        # The game's own CheckFeebas; on TRUE its own level roll, then CreateWildMon's
        # nature and PID. On FALSE the attempt goes on as a normal catch.
        a.hw(0x6A78, 0x2800); a.b_cond(COND_EQ, "fb_no")   # ldr r0,[r7,#36]
        call("checkfeebas", wild.feebas.check_feebas)
        a.hw(0x0600); a.b_cond(COND_EQ, "fb_no")
        a.ldr_lit(0, "fbinfo", wild.feebas.feebas_info)
        call("level", wild.level)
        a.ldr_lit(1, "rng", pid.rng_value)
        a.hw(0x6808)                                       # ldr r0,[r1]
        a.ldr_lit(2, "mul", LCG_MULTIPLIER)
        a.ldr_lit(3, "inc", LCG_INCREMENT)
        a.b("nature")
        a.label("fb_no")
    if wild.outbreak is not None:
        a.hw(0x6938, 0x2802); a.b_cond(COND_EQ, "ob_eval")     # outbreak: nature onward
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
        # Unown (Tanoby chambers): the letter comes from the chamber and slot, and
        # the game's own GenerateUnownPersonalityByLetter draws the PID (high half
        # first, until the letter matches). No nature roll.
        sb1_ptr, first_chamber, letters, unown_pid = _unown_site(data, wild.generate)
        a.hw(0x8868, 0x28C9); a.b_cond(COND_NE, "not_unown")   # ldrh r0,[r5,#2]; Unown?
        a.ldr_lit(0, "sb1ptr", sb1_ptr)
        a.hw(0x6800, 0x7941)                               # r1 = gSaveBlock1Ptr->location.mapNum
        a.hw(0x3900 | first_chamber, 0x0609, 0x1609)       # r1 = (s8)(mapNum - first chamber)
        a.hw(0x0048, 0x1840, 0x0080, 0x1980)               # r0 = chamber * 12 + slot
        a.ldr_lit(2, "unownletters", letters)
        a.hw(0x1880, 0x7800)                               # r0 = letter
        call("unownpid", unown_pid)                        # r0 = PID, gRngValue advanced
        a.hw(0x0C01, 0x0400, 0x0C00, 0x4041)               # r1 = (pid >> 16) ^ (pid & 0xFFFF)
        a.hw(0x9F01, 0x68F8, 0x4041)                       # r1 ^= tid ^ sid
        a.hw(0x2202, 0x2907); a.b_cond(COND_LS, "unown_end")
        a.hw(0x2201)
        a.label("unown_end")
        a.b("done")
        a.label("not_unown")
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
    if wild.outbreak is not None:
        a.b("nature")
        a.label("ob_eval")
        a.ldr_lit(1, "rng", pid.rng_value)
        a.hw(0x6808)                                       # ldr r0,[r1]
        a.ldr_lit(2, "mul", LCG_MULTIPLIER)
        a.ldr_lit(3, "inc", LCG_INCREMENT)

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
    return code, a.labels["stub0"], a.labels.get("stub1", a.labels.get("stub3")), dict(a.labels)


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
    outbreak_patch = _entry_patch(wild.outbreak, labels["stub2"]) if wild.outbreak is not None else b""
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
    fish_entry = wild.feebas.entry if wild.feebas is not None else wild.fishing
    fish_patch = _entry_patch(fish_entry, stub_fish)
    data[cave:cave + len(code)] = code
    if block:
        data[clone_base:clone_base + len(block)] = block
    data[wild.try_generate:wild.try_generate + len(try_patch)] = try_patch
    data[fish_entry:fish_entry + len(fish_patch)] = fish_patch
    if outbreak_patch:
        data[wild.outbreak:wild.outbreak + len(outbreak_patch)] = outbreak_patch
    detail = "; nature via PickWildMonNature" if wild.nature_fn else ""
    if clone is not None:
        detail = f"; dry-runs a copy of 0x{clone.start:06X}-0x{clone.end:06X} at 0x{clone_base:06X}"
    if wild.outbreak is not None:
        detail += f"; mass outbreaks at 0x{wild.outbreak:06X}"
    if wild.feebas is not None:
        detail += "; fishing hooked in FishingWildEncounter (Feebas included)"
    return [
        f"0x{wild.try_generate:06X}/0x{fish_entry:06X}: TryGenerateWildMon / fishing "
        f"-> wild hook at 0x{cave:06X} ({len(code)} bytes; up to {plan.reroll_attempts} attempts{detail})",
    ]

# --- Daycare eggs -----------------------------------------------------------------
#
# RS/FRLG: the daycare stores only the PID's low half when the egg is made; the
# high half is the first Random() of SetInitialEggData at pickup, right before
# CreateMon draws the IVs. The hook searches start states for that one call.
# Emerald: _TriggerPendingDaycareEgg makes the whole PID, high half from Random2
# (seeded from gMain.vblankCounter2 as the function starts) and low half from
# Random() (with the Everstone loop using both). The hook seeds Random2 where the
# game does, then runs the rest of the game's own function on each candidate
# main-RNG state, restoring Random2 after each try.

DAYCARE_OFFSPRING_PERSONALITY = 0x118


@dataclass(frozen=True)
class EggSite:
    entry: int               # SetInitialEggData (RS/FRLG) or _TriggerPendingDaycareEgg (Emerald)
    displaced: int           # prologue bytes run by the stub before resuming
    resume: int              # where the original code continues
    seed_rng2: int = 0       # Emerald: SeedRng2
    main_vblank: int = 0     # Emerald: &gMain (vblankCounter2 at +0x24)
    rng2_value: int = 0      # Emerald: gRng2Value


_EGG_PICKUP_TAIL = (0x218C, 0x0049, 0x1864, 0x8821, 0x0400, 0x4301)  # r4 += 0x118; r1 = low | Random() << 16


def find_egg_site(data: bytearray, random_target: int) -> EggSite:
    hits = []
    for off in range(0, len(data) - 16, 2):
        if read_halfword(data, off) != 0x218C or not _match_halfwords(data, off, _EGG_PICKUP_TAIL):
            continue
        try:
            if decode_thumb_bl_target(data, off - 4) != random_target:
                continue
        except ValueError:
            continue
        entry = off - 4
        while entry > off - 0x24 and (read_halfword(data, entry) & 0xFF00) != 0xB500:
            entry -= 2
        if (read_halfword(data, entry) & 0xFF00) == 0xB500:
            hits.append(entry)
    if len(hits) != 1:
        raise ValueError(f"eggs: expected one SetInitialEggData, found {len(hits)}.")
    entry = hits[0]
    length = len(_entry_patch(entry, 0))
    _displaced(data, entry, length)
    return EggSite(entry, length, entry + length)


def find_egg_site_emerald(data: bytearray, random_target: int) -> EggSite:
    hits = []
    for off in range(0, len(data) - 16, 2):
        if read_halfword(data, off) != 0x8C80:                  # ldrh r0,[r0,#0x24]
            continue
        entry = off - 8
        if not _match_halfwords(data, entry, (0xB5F0, 0x1C05, 0x2600)) or (read_halfword(data, off - 2) & 0xFF00) != 0x4800:
            continue
        try:
            seed = decode_thumb_bl_target(data, off + 2)
        except ValueError:
            continue
        body = [t for _, t in _bl_targets(data, off + 6, off + 0x60)]
        if random_target not in body or read_halfword(data, seed + 4) & 0xFF00 != 0x4900:
            continue
        lit = ((off - 2 + 4) & ~3) + ((read_halfword(data, off - 2) & 0xFF) << 2)
        main = int.from_bytes(data[lit:lit + 4], "little")
        lit2 = ((seed + 4 + 4) & ~3) + ((read_halfword(data, seed + 4) & 0xFF) << 2)
        hits.append(EggSite(entry, 6, off + 6, seed, main, int.from_bytes(data[lit2:lit2 + 4], "little")))
    if len(hits) != 1:
        raise ValueError(f"eggs: expected one _TriggerPendingDaycareEgg, found {len(hits)}.")
    return hits[0]


def _emit_tid_sid(a: "ThumbAsm", pid: PidLoopSite) -> None:
    """r1 = TID ^ SID; clobbers r0, r2."""
    a.ldr_lit(0, "sb2", pid.save_block2_ptr)
    if pid.save_block2_indirect:
        a.hw(0x6800)                                       # ldr r0,[r0]
    a.hw(0x7A81, 0x7AC2, 0x0212, 0x4311)                   # r1 = TID
    a.hw(0x7B02, 0x7B43, 0x021B, 0x431A)                   # r2 = SID
    a.hw(0x4051)                                           # eors r1,r2


def _emit_phase_commit(a: "ThumbAsm", pid: PidLoopSite) -> None:
    """Wait for the start scanline (r5) if the search drifted, then gRngValue = r6."""
    a.ldr_lit(1, "vcount", REG_VCOUNT_ADDR)
    _emit_phase_wait(a, "egg_", 5)
    a.label("egg_store")
    a.ldr_lit(1, "rng", pid.rng_value)
    a.hw(0x600E)                                           # str r6,[r1]


def build_egg_hook(cave: int, data: bytearray, egg: EggSite, pid: PidLoopSite, attempts: int) -> bytes:
    a = ThumbAsm(cave)
    fn = lambda off: (ROM_EXEC_BASE + off) | 1
    prologue = [read_halfword(data, egg.entry + o) for o in range(0, egg.displaced, 2)]
    if not egg.seed_rng2:
        # SetInitialEggData(mon, species, daycare): find a start state whose first
        # Random() makes (high << 16 | stored low) shiny.
        a.hw(0xB507, 0xB4F0)                               # push {r0,r1,r2,lr}; push {r4-r7}
        a.hw(0x208C, 0x0040, 0x5A14)                       # r4 = daycare->offspringPersonality (low half)
        _emit_tid_sid(a, pid)
        a.hw(0x404C)                                       # r4 ^= tid ^ sid
        a.ldr_lit(0, "vcount", REG_VCOUNT_ADDR)
        a.hw(0x8805)                                       # r5 = start scanline
        a.ldr_lit(0, "rng", pid.rng_value)
        a.hw(0x6806)                                       # r6 = state
        a.ldr_lit(7, "attempts", attempts)
        a.ldr_lit(2, "mul", LCG_MULTIPLIER)
        a.ldr_lit(3, "inc", LCG_INCREMENT)
        a.label("egg_loop")
        a.hw(0x1C30, 0x4350, 0x18C0)                       # r0 = next(r6)
        a.hw(0x0C01, 0x4061, 0x2907)                       # high ^ low ^ tid ^ sid < 8?
        a.b_cond(COND_LS, "egg_found")
        # Next candidate a large jump further on (as in the wild search): chaining
        # single steps made pickups close together re-search the same states.
        jump_mul, jump_add = lcg_jump(WILD_CANDIDATE_JUMP)
        a.ldr_lit(1, "jump_mul", jump_mul)
        a.hw(0x434E)                                       # muls r6,r1
        a.ldr_lit(1, "jump_add", jump_add)
        a.hw(0x1876)                                       # adds r6,r6,r1
        a.hw(0x3F01); a.b_cond(COND_NE, "egg_loop")
        a.ldr_lit(0, "rng", pid.rng_value)
        a.hw(0x6806)                                       # none: vanilla's own state
        a.label("egg_found")
        _emit_phase_commit(a, pid)
        a.hw(0xBCF0, 0xBC0F, 0x469E)                       # pop {r4-r7}; pop {r0-r3}; mov lr,r3
        a.hw(*prologue)
        a.ldr_lit(3, "resume", fn(egg.resume))
        a.hw(0x4718)                                       # bx r3
        a.flush_pool()
        return a.finish()

    # Emerald: _TriggerPendingDaycareEgg(daycare).
    a.hw(0xB501)                                           # push {r0,lr}
    a.ldr_lit(0, "gmain", egg.main_vblank)
    a.hw(0x8C80)                                           # r0 = gMain.vblankCounter2
    a.ldr_lit(3, "seedrng2", fn(egg.seed_rng2))
    a.bl_label("egg_call_r3")                              # SeedRng2, where the game calls it
    a.hw(0xB4F0, 0xB084)                                   # push {r4-r7}; sub sp,#16
    a.hw(0x9C08)                                           # r4 = daycare ([sp,#32])
    a.ldr_lit(0, "vcount", REG_VCOUNT_ADDR)
    a.hw(0x8805)                                           # r5 = start scanline
    _emit_tid_sid(a, pid)
    a.hw(0x9100)                                           # [sp,#0] = tid ^ sid
    a.ldr_lit(0, "rng2", egg.rng2_value)
    a.hw(0x6800, 0x9001)                                   # [sp,#4] = gRng2Value (seeded)
    a.ldr_lit(0, "rng", pid.rng_value)
    a.hw(0x6806, 0x9602)                                   # r6 = state; [sp,#8] = s0
    a.ldr_lit(7, "attempts", attempts)
    a.label("egg_loop")
    a.ldr_lit(0, "ime", REG_IME_ADDR)
    a.hw(0x8801, 0x9103, 0x2100, 0x8001)                   # [sp,#12] = IME; IME = 0
    a.ldr_lit(0, "rng", pid.rng_value)
    a.hw(0x6006, 0x1C20)                                   # gRngValue = r6; r0 = daycare
    a.bl_label("egg_rest")                                 # the game's own function, after SeedRng2
    a.ldr_lit(0, "ime", REG_IME_ADDR)
    a.hw(0x9903, 0x8001)                                   # restore IME
    a.ldr_lit(0, "rng2", egg.rng2_value)
    a.hw(0x9901, 0x6001)                                   # gRng2Value back to the seeded value
    a.hw(0x208C, 0x0040, 0x5820)                           # r0 = daycare->offspringPersonality
    a.hw(0x0C01, 0x0400, 0x0C00, 0x4041)                   # r1 = hi ^ lo
    a.hw(0x9800, 0x4041, 0x2907)                           # ^= tid ^ sid; < 8?
    a.b_cond(COND_LS, "egg_found")
    jump_mul, jump_add = lcg_jump(WILD_CANDIDATE_JUMP)
    a.ldr_lit(1, "jump_mul", jump_mul)
    a.hw(0x434E)                                           # r6 = next candidate, a large jump on
    a.ldr_lit(1, "jump_add", jump_add)
    a.hw(0x1876)
    a.hw(0x3F01); a.b_cond(COND_NE, "egg_loop")
    a.hw(0x9E02)                                           # none: vanilla's own state
    a.label("egg_found")
    _emit_phase_commit(a, pid)
    a.hw(0xB004, 0xBCF0, 0xBC09, 0x469E)                   # add sp,#16; pop {r4-r7}; pop {r0,r3}; mov lr,r3
    a.label("egg_rest")                                    # the original function, minus SeedRng2
    a.hw(*prologue)
    a.ldr_lit(3, "resume", fn(egg.resume))
    a.hw(0x4718)                                           # bx r3
    a.label("egg_call_r3")
    a.hw(0x4718)
    a.flush_pool()
    return a.finish()


def patch_eggs(data: bytearray, spec: RomSpec, plan: OddsPlan, pid: PidLoopSite) -> list[str]:
    if spec.game_code == "BPEE":
        egg = find_egg_site_emerald(data, pid.random_target)
        what = "_TriggerPendingDaycareEgg"
    else:
        egg = find_egg_site(data, pid.random_target)
        what = "SetInitialEggData"
    size = len(build_egg_hook(0, data, egg, pid, plan.reroll_attempts))
    cave = find_free_space(data, size)
    code = build_egg_hook(cave, data, egg, pid, plan.reroll_attempts)
    if len(code) != size:
        raise ValueError("eggs: hook size changed between passes.")
    patch = _entry_patch(egg.entry, cave)
    if len(patch) > egg.displaced and not egg.seed_rng2:
        raise ValueError("eggs: entry patch longer than the displaced prologue.")
    if egg.seed_rng2 and len(patch) > egg.resume - egg.entry:
        raise ValueError("eggs: entry patch runs past SeedRng2.")
    data[cave:cave + len(code)] = code
    data[egg.entry:egg.entry + len(patch)] = patch
    return [f"0x{egg.entry:06X}: {what} -> daycare egg hook at 0x{cave:06X} "
            f"({len(code)} bytes; up to {plan.reroll_attempts} attempts)"]


def patch_data(data: bytearray, spec: RomSpec, plan: OddsPlan) -> list[str]:
    if plan.applied_mode != "pidloop":
        raise ValueError(f"Unsupported patch mode: {plan.applied_mode}")
    return patch_data_pidloop(data, spec, plan)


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
    print(f"  Mode: {mode}")
    print(f"  Effective odds: ~1/{plan.effective_one_in:.3f}")
    print(f"  Attempts per Pokemon: up to {plan.reroll_attempts}")
    print("  Compatibility: every Pokemon is one the unpatched game can produce.")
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

    for path, crc, spec in detections:
        if spec is not None and not reroll_supported(spec):
            print(f"Skipping {path.name}: {spec.name} Rev {spec.revision} isn't supported by this version yet.")
    supported = [(p, c, s) for (p, c, s) in detections if s is not None and reroll_supported(s)]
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


