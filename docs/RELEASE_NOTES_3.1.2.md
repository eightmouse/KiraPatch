# KiraPatch 3.1.2

**Fixed: wild shiny odds came out lower than the setting when encounters were close together.** Re-patch from your clean ROM; saves carry over. Everything KiraPatch made before was still legal; this is about how often you get a shiny.

## What was wrong
3.1.1 searched a small, fixed stretch of the game's random numbers just ahead of where the game was, so a shiny wouldn't look implausibly far away. But how many shiny chances a stretch holds varies by luck, and the game's random numbers barely move between two encounters. So you kept searching the same stretch: a poor one kept failing (and you stayed in it), a rich one gave a shiny and you moved past it. On average that meant fewer shinies than the setting, worst at rare odds: in Emerald on a real emulator, 1/512 came out around 1 in 690.

## The fix
Each encounter now searches a stretch at a position of its own, still close by (a few million steps at most, normal for a play session), so even back-to-back encounters are independent.

Checked on a real emulator (mGBA) from a real Emerald save standing in grass, back-to-back encounters, against that trainer's exact expected rate:

| Odds | Expected | Measured |
|---|---|---|
| 1/512 | 1 in 516 | 1 in 515 (112 of 57,653) |
| 1/64 | 1 in 64.4 | 1 in 71 (239 of 16,897) |

Every encounter type still matches the unpatched game in the CPU harness.

## Also new
- `tools/mgba_save_check.py` measures the wild rate on mGBA from a real save standing in grass.

Details: `docs/METHOD_H_VALIDATION.md`.
