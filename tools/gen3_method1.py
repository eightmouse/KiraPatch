"""Recover Gen 3 Method 1 RNG seeds without GUI or candidate selection.

See pret/pokeemerald/include/random.h and src/pokemon.c: Random32 followed
by two Random calls supplies the PID and the two 15-bit IV groups.
Correlation alone is not a full encounter-legality verdict.
"""
from __future__ import annotations

MULTIPLIER = 0x41C64E6D
INCREMENT = 0x6073
MASK = 0xFFFFFFFF
INVERSE = pow(MULTIPLIER, -1, 1 << 32)


def recover_method1_seeds(pid: int, iv_word: int, *, high_word_first: bool = False) -> list[int]:
    if not 0 <= pid <= MASK or not 0 <= iv_word <= MASK:
        raise ValueError('PID and IV word must be unsigned 32-bit integers.')
    first, second = pid & 0xFFFF, pid >> 16
    if high_word_first:
        first, second = second, first
    target = iv_word & 0x3FFFFFFF
    matches = []
    for lower_bits in range(0x10000):
        state1 = (first << 16) | lower_bits
        state2 = (state1 * MULTIPLIER + INCREMENT) & MASK
        if state2 >> 16 != second:
            continue
        state3 = (state2 * MULTIPLIER + INCREMENT) & MASK
        state4 = (state3 * MULTIPLIER + INCREMENT) & MASK
        packed_ivs = ((state3 >> 16) & 0x7FFF) | (((state4 >> 16) & 0x7FFF) << 15)
        if packed_ivs == target:
            matches.append(((state1 - INCREMENT) * INVERSE) & MASK)
    return matches
