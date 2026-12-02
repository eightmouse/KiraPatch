# KiraPatch 3.0.0

A full rework of how KiraPatch hooks into the game. Every Pokemon it produces is one the unpatched game could have produced on its own, just a few random rolls later.

## What's new
- **Shinies everywhere, in all five games:** starters, gifts, statics, legendaries and wild encounters (grass, surfing, fishing, Rock Smash, Sweet Scent) in FireRed, LeafGreen, Ruby, Sapphire and Emerald.
- **Any odds from 1/1 to 1/8192, with no freezes.** A reroll now costs a few dozen instructions instead of around a hundred thousand.
- **Wild encounters reroll the whole encounter** (slot, level, nature, personality), so everything lines up the way the game would do it. Repels block exactly what they normally block.
- **Emerald lead abilities work as normal:** Synchronize, Cute Charm, Static, Magnet Pull, Keen Eye, Intimidate, Hustle, Vital Spirit and Pressure.
- **Nothing in the game is overwritten.** The new code lives in the empty space at the end of the ROM.
- **New patcher window:** a clean design with light and dark mode, drag and drop, clean-ROM and revision detection, and an odds slider.

## Tested
- Over a million generated Pokemon across all five games, compared with what the unpatched game produces from the same random state.
- Real playthroughs on FireRed, LeafGreen, Ruby and Emerald, checked with PKHeX (including 26.10.18): every shiny starter and wild Pokemon legal.
- Wild Pokemon from unpatched FireRed, Sapphire and Emerald show the same Method 1/2/4 mix as patched ones.

Details: `docs/METHOD1_VALIDATION.md` and `docs/METHOD_H_VALIDATION.md`.

## Known limits
- Not boosted yet: eggs, Unown in the Tanoby Ruins, Feebas and mass outbreaks.
- Supported revisions: FireRed Rev 0, LeafGreen Rev 1, Ruby Rev 2, Sapphire Rev 2 and Emerald. Other revisions are recognised but refused until they're verified.
- In Emerald, a Cute Charm, Static, Magnet Pull, Keen Eye or Intimidate lead takes about a quarter of a second per wild encounter at 1/64, and longer at very low odds.
- The bytes after a nickname's end marker (leftover stack contents) can differ from an unpatched run. Everything else matches.

## Upgrading from 2.0.0
- Re-patch from your clean ROM. Existing saves carry over.
- `auto` (the default) uses the new engine, and `canonical`/`reroll` point to it too. The old 2.0.0 engine has been removed.
