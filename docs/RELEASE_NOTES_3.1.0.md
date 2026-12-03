# KiraPatch 3.1.0

**If you patched with 3.0.0, re-patch from your clean ROM.** Your saves carry over.

## Fixed: wild shiny odds
In 3.0.0, wild shiny odds were lower than the setting you picked, and came in streaks with long dry spells in between. Every shiny it made was still real and legal, and starters, gifts and legendaries were never affected. There were two causes:
- **Encounters close together searched mostly the same random numbers.** The game's random numbers move only a little between two encounters, so the next encounter's search mostly repeated the last one's. A stretch with a shiny gave several in a row; an empty one gave a long drought. Each encounter now checks its own, separate candidates.
- **The game's once-a-frame interrupt could spoil a shiny the patch had found.** The patch now checks the result and tries again when that happens.

Both fixes were measured on a real emulator (mGBA), with encounters back to back:

| Game | 1/2 | 1/64 |
|---|---|---|
| FireRed | 49% | 1 in 62 |
| Ruby | 53% | 1 in 67 |
| Emerald | 48% | 1 in 68 |

In 3.0.0's search, FireRed at 1/2 gave 2 shinies in 283 encounters in the same test.

The patch also no longer waits for an exact screen line when it lines the encounter back up with the game's timing; a rare case could otherwise freeze the game.

## New: every Pokemon the games create is covered
- **Mass outbreaks** (Ruby, Sapphire, Emerald): the TV outbreaks, including with ability leads and repels.
- **Feebas** on Route 119 (Ruby, Sapphire, Emerald), with any lead. How often you hook Feebas versus Carvanha is unchanged.
- **Unown in the Tanoby Ruins** (FireRed, LeafGreen): every letter in every chamber.
- **Daycare eggs** in all five games, Emerald's Everstone breeding included. In FireRed, LeafGreen, Ruby and Sapphire the egg's shininess is decided when you take it from the Day Care Man; in Emerald when the egg appears.
- Gift eggs (Togepi, Wynaut) and roamers (the legendary beasts, Latios and Latias) are now verified too; they were already boosted in 3.0.0.

## Patcher window
- **Report a bug** opens a pre-filled GitHub issue in your browser (version, games, odds; no file paths). You review and submit it yourself.
- A ROM that is already patched says so, instead of only "unknown CRC".
- The blue drop highlight no longer stays on after dropping ROMs.
- Escape cancels typing the odds.
- An unexpected error shows on that ROM instead of leaving the window stuck on "Patching…".
- The coverage list names everything above.

## Tested
- CPU harness: every new encounter type compared with the unpatched game, at the committed random state, in every game it exists in, with every Emerald lead ability, repels and 1/1.
- Real-emulator rate check (new `tools/mgba_wild_check.py`) in FireRed, Ruby and Emerald, with real interrupts.
- PKHeX.Core 26.10.18: shiny outbreak Pokemon, Feebas, Tanoby Unown legal. Daycare eggs are identical to the unpatched game's; PKHeX flags only the egg name's trailing bytes in the harness, on unpatched eggs too.
- A real FireRed playthrough at 1/2: 25 shinies in 40 grass encounters.

Details: `docs/METHOD1_VALIDATION.md` and `docs/METHOD_H_VALIDATION.md`.

## Known limits
- Supported revisions: FireRed Rev 0, LeafGreen Rev 1, Ruby Rev 2, Sapphire Rev 2 and Emerald. Others are recognised but refused until verified.
- Not yet checked in a real playthrough: outbreaks, Feebas, Tanoby Unown and a hatched daycare egg (all checked in the harness and PKHeX).
- In Emerald, a Cute Charm, Static, Magnet Pull, Keen Eye or Intimidate lead takes about a quarter of a second per wild encounter at 1/64, longer at very low odds.
- Emerald starts its random numbers from the same value on every boot. When soft resetting for a starter, wait a different amount each time; mashing through gives the same few results. This is how Emerald works, patched or not.
