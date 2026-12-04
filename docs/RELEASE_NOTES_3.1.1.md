# KiraPatch 3.1.1

A polish release: everything 3.1.0 makes was already legal, and this makes the results even harder to tell apart from the unpatched game. Re-patch from your clean ROM; saves carry over.

## Fixed
- **Daycare eggs came in streaks** when picked up close together, the same way 3.0.0's wild Pokemon did. Each egg now gets its own independent chance. Real-emulator check at 1/2: FireRed 51%, Ruby 50% (was about 0.2% to 0.5% back to back).
- **Mass outbreaks** (Ruby, Sapphire, Emerald): the game rolls "outbreak Pokemon or normal grass?" just before making the Pokemon. The patch now only uses random states where that roll says "outbreak", so the step before always lines up. Emerald outbreak shinies went from an occasional PKHeX "Fishy" note to none in 40; Ruby's rate matches the unpatched game's (PKHeX's model of Ruby outbreaks flags about one in five unpatched ones too).
- **Wild shinies stay close to where you are in the game's random numbers.** In 3.1.0 a wild shiny could come from anywhere in the game's 4-billion-step random sequence. In Emerald, which restarts that sequence at every boot, an expert could work out an implausible play time from it. Now the patch only looks a short, odds-sized distance ahead: about 250,000 steps at 1/64, 65,000 at rarer odds.

## Removed
- The old **legacy/native threshold mode** (command line only). It only changed the game's own shiny check, so its "shinies" looked shiny only inside that ROM.

## Tested
- Every encounter type compared with the unpatched game in the CPU harness.
- Real-emulator (mGBA) rates at 1/64 with ordinary trainer IDs: FireRed 1 in 63, Ruby 1 in 68, Emerald 1 in 72; at 1/2 about 50%.
- PKHeX "Fishy" counted on Pokemon generated on the real emulator: Emerald patched shows no more than unpatched (all legal).
- PKHeX.Core 26.12.2: outbreak Pokemon, Feebas, Tanoby Unown, and a **shiny daycare egg hatched in a real FireRed playthrough**, all legal.

Details: `docs/METHOD1_VALIDATION.md` and `docs/METHOD_H_VALIDATION.md`.
