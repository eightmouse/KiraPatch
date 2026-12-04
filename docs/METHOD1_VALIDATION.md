# Method 1 Validation

Method 1 covers every Pokemon the games create with a random personality and
the player's trainer ID: starters, gifts, static encounters and legendaries.
This document describes how the `pidloop` hook handles them and how that was
verified. Wild encounters (Method H) and eggs are separate and not covered here.

## Goal

Every Pokemon the patch produces must be one the unpatched game could have
produced on its own, just from a later RNG state. If that holds, no legality
checker can tell a patched Pokemon from a vanilla one, because there is no
difference to find.

## How the hook works

Retail `CreateBoxMon` (pret `src/pokemon.c` in all three decompilations) draws
the personality with `Random32()` (two `Random()` calls), picks the trainer ID,
writes several fields, then draws the IVs with two more `Random()` calls. That
order is what makes a Pokemon Method 1.

`pidloop` replaces only the `Random32()` call:

1. **Search.** Step a private copy of the RNG state with the retail LCG
   (`state * 0x41C64E6D + 0x6073`), two outputs per attempt, until a pair is
   shiny for the player's TID/SID or the attempt limit is reached. Nothing
   global changes during the search, so interrupts don't matter.
2. **Phase.** On hardware the VBlank interrupt calls `Random()` once per frame.
   The game normally generates the PID and IVs early in a frame, before the
   next VBlank. If the search drifted more than 8 scanlines, the hook waits
   until `REG_VCOUNT` returns to the scanline it started on, so the rest of
   `CreateBoxMon` runs at vanilla's point in the frame. This costs at most one
   frame.
3. **Commit.** Write the state after the accepted pair to `gRngValue` and return
   the PID. The IVs are then the next two vanilla `Random()` calls.

Only `OT_ID_PLAYER_ID` rerolls. In-game trades (preset OT ID), enemy trainers
(random OT ID) and fixed personalities pass through untouched.

The hook lives in the trailing `0xFF` free space at the end of the ROM and is
reached through the game's own `_call_via_r1` veneer. No game data is
overwritten. The number of attempts sets the odds:
`1 - (1 - 1/8192)^attempts`, up to 65,536 attempts (about 99.97% shiny).

All five supported games compile this code identically. The differences the
site finder handles: Ruby/Sapphire read the trainer ID from a static
`gSaveBlock2`, and Emerald's `Random()` also bumps an unused debug counter.

## Why the previous approach was replaced

The `canonical` mode in 2.0.0 reruns most of `CreateMon` for each attempt
(about 104,000 instructions per attempt, about 13 million at 1/64). That is
what made low odds freeze. Its hooks are also placed per caller, and its code
caves are runs of zero bytes inside game data rather than free space. Measured
on FireRed it does produce Method 1 shinies at the advertised odds on the main
`CreateMon` path.

## CPU sweeps

`tools/gen3_cpu.py` loads a ROM into Unicorn and calls the game's own
`CreateMon` with a chosen RNG seed and trainer ID. `tools/cpu_sweep.py`
patches the clean ROM in memory and, for every seed, checks that the patched
Pokemon is byte-identical to what unpatched `CreateMon` produces when started
from the accepted attempt's RNG state, along with the attempt count, the final
RNG state, back-to-back calls (200 pairs) and pass-through cases (300 trades,
enemy trainers and fixed personalities).

Unpatched FireRed matched the Python Method 1 model on 100,000 seeds.

| Game | Odds | Pokemon | Shinies | Measured | Result |
|---|---|---|---|---|---|
| FireRed rev 0 | 1/256 | 100,000 | 384 | 1/260 | pass |
| FireRed rev 0 | 1/64 | 100,000 | 1,581 | 1/63 | pass |
| FireRed rev 0 | 1/8 | 50,000 | 6,101 | 1/8.2 | pass |
| FireRed rev 0 | 1/1 | 20,000 | 19,990 | 99.95% | pass |
| LeafGreen rev 1 | 1/64 | 100,000 | 1,560 | 1/64 | pass |
| Ruby rev 2 | 1/64 | 100,000 | 1,608 | 1/62 | pass |
| Ruby rev 2 | 1/1 | 10,000 | 9,999 | 99.99% | pass |
| Sapphire rev 2 | 1/64 | 100,000 | 1,608 | 1/62 | pass |
| Sapphire rev 2 | 1/1 | 10,000 | 9,999 | 99.99% | pass |
| Emerald | 1/64 | 100,000 | 1,608 | 1/62 | pass |
| Emerald | 1/1 | 10,000 | 9,999 | 99.99% | pass |

Every measured rate is inside its 99% interval. Ruby, Sapphire and Emerald
used the same seeds and run the same generation code, so their counts match.

Cost: about 40 to 100 extra instructions per attempt. At 1/64 a Pokemon costs
about 160,000 instructions, against about 148,000 for an unpatched one.

```powershell
$env:PYTHONPATH = (Resolve-Path artifacts/tooling_dependencies).Path
python tools/cpu_sweep.py ".roms/Pokemon - Emerald.gba" --mode pidloop --patch-odds 64 --species 277 280 283 --seeds 100000
```

## Gameplay checks

Starters were picked in mGBA on ROMs patched at 1/1 (the longest searches and
so the hardest timing case), saved in game, extracted with
`tools/extract_gen3_party_from_save.py` and checked with headless PKHeX.Core
26.3.6 (`tools/pkhex_headless.py`).

| Build | Game | Starters | Method 1 | PKHeX |
|---|---|---|---|---|
| First version (real `Random()` per attempt) | FireRed, LeafGreen | 2 | no (Method 4) | invalid |
| Current | FireRed | 5 distinct | yes | all legal |
| Current | LeafGreen | 1 | yes | legal |
| Current | Ruby | 2 (Torchic, Mudkip) | yes | all legal |
| Current | Emerald | 3 (Mudkip, Treecko, Torchic) | yes | all legal |

The first version called the real `Random()` for every attempt. Long searches
pushed IV generation to a random point in the frame and a VBlank landed between
IV1 and IV2. The CPU harness has no VBlank, so it could not see this; the
search-and-phase design above is the fix.

## Gift eggs and roamers

Both are created by a plain `CreateMon` with a random personality and the
player's trainer ID, so they go through the same hook as starters:

- Gift eggs (Togepi in FireRed/LeafGreen, Wynaut in Ruby/Sapphire/Emerald):
  `ScriptGiveEgg` calls `CreateEgg`, which calls `CreateMon` and then sets the
  egg fields.
- Roamers (the FireRed/LeafGreen beasts, Latios/Latias): `CreateInitialRoamerMon`
  calls `CreateMon` once and stores the PID and IVs; `CreateRoamerMonInstance`
  rebuilds the same Pokemon whenever it is met.

`tools/check_gift_eggs.py` and `tools/check_roamers.py` run the game's own
functions in the CPU harness, patched and unpatched, and check the shiny
results with headless PKHeX.Core 26.10.18:

| Case | Games | Checked | Matches vanilla at the later seed | PKHeX on shiny results |
|---|---|---|---|---|
| Gift egg | FireRed (Togepi), Ruby and Emerald (Wynaut) | 440 per game (400 at 1/64, 40 at 1/1) | all | 9 legal, Method 1 |
| Roamer, created then met on a roaming route | FireRed (Entei), Ruby and Emerald (Latios) | 330 per game (300 at 1/64, 30 at 1/1) | all | 9 legal; FireRed and Ruby `Method_1_Roamer` (the retail roamer IV quirk, kept as is), Emerald `Method_1` |

Gifts and legendaries call `CreateMon` the same way as starters, which are
covered by the sweeps and gameplay checks above.

## Daycare eggs

Daycare eggs don't take a random personality from `CreateMon`; the game builds
the PID itself and passes it in:

- Ruby/Sapphire, FireRed/LeafGreen: when the egg appears, the daycare stores a
  low half, `Random() % 0xFFFE + 1`. At pickup, `SetInitialEggData` draws the
  high half with one `Random()` and calls `CreateMon` with
  `high << 16 | low`, which then draws the IVs. The hook sits at the entry of
  `SetInitialEggData` and looks for a start state whose first `Random()` makes
  that PID shiny, then commits it at vanilla's point in the frame (the same
  scanline wait as the starter hook).
- Emerald: `_TriggerPendingDaycareEgg` makes the whole PID when the egg
  appears. The high half comes from a second generator, `Random2`, seeded from
  `gMain.vblankCounter2` as the function starts; the low half from `Random()`
  (with an Everstone parent, both in a loop until the nature matches). The hook
  seeds `Random2` exactly where the game does, then runs the rest of the game's
  own function for each candidate `Random()` state, restoring `Random2` after
  each try. Only the main generator's start state is chosen.

`tools/check_daycare_eggs.py` runs the game's own functions, patched and
unpatched, and builds the egg with `SetInitialEggData`:

| Game | 1/64 | 1/1 | Matches vanilla at the committed state |
|---|---|---|---|
| FireRed, LeafGreen, Ruby, Sapphire | 1,500 eggs each, 25 shiny | 40 of 40 shiny | all |
| Emerald | 1,500 eggs, 24 shiny | 40 of 40 shiny | all |
| Emerald, Everstone parent | 600 eggs, 8 shiny | 40 of 40 shiny | all |

Candidates after vanilla's own state start a large fixed jump apart on the RNG
cycle, as in the wild search (3.1.0 chained them one step at a time, so pickups
close together re-searched the same states). On mGBA with eggs made back to back
(`tools/mgba_wild_check.py ... egg`): chained, FireRed 1/2 gave 5 shiny in 2,265
and Ruby 12 in 2,524; with jumps, FireRed 1/2 51% and 1/64 1 in 66, Ruby 1/2 50%
and 1/64 1 in 61, Emerald 1/2 47 of 105. Starters and gifts (`createmon`) were
already right, about 50% at 1/2 in all three games: a search that finds nothing
leaves the state past everything it tried, so the next one starts fresh.

PKHeX recognizes the shiny eggs (no PID or IV complaints; Gen 3 egg PIDs have
no checkable correlation) but flags the egg nickname's trailing bytes. An
unpatched egg built the same way in the harness gets the identical flag, so it
comes from the harness's memory, not the patch. A real playthrough
confirms it: in a patched FireRed (3.1.0) a Ditto + Bulbasaur pair gave a
shiny egg that hatched into a shiny Bulbasaur, legal with no notes on
PKHeX.Core 26.12.2 (the second, unhatched egg is legal too).

## Still open

- Gameplay checks on Sapphire (its code is identical to Ruby's apart from
  relocations; see the wild encounter document).
- An in-game gift and a legendary. They use the same `CreateMon` path as
  starters, so no difference is expected.
- Other ROM revisions (FireRed rev 1, LeafGreen rev 0, Ruby/Sapphire rev 0 and
  1) need their own harness entries and sweeps.

## Format references

- [Retail save sector logic](https://github.com/pret/pokefirered/blob/master/src/save.c)
- [Pokemon substructure selection](https://github.com/pret/pokeemerald/blob/master/src/pokemon.c)
- [PKHeX save block sizes](https://github.com/kwsch/PKHeX/blob/master/PKHeX.Core/Saves/SAV3.cs)
- [Ruby/Sapphire VBlank RNG call](https://github.com/pret/pokeruby/blob/master/src/main.c)
