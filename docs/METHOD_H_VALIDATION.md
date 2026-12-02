# Wild Encounter (Method H) Validation

Wild Pokemon are generated as one chain. This covers FireRed and LeafGreen;
Ruby, Sapphire and Emerald (Emerald adds ability-based rolls) are next.
Starters, gifts and legendaries are in [Method 1 validation](METHOD1_VALIDATION.md).

## The vanilla chain

From pret `pokefirered` `src/wild_encounter.c` and `src/pokemon.c`:

1. Slot: `ChooseWildMonIndex_Land/WaterRock/Fishing`, one `Random()`.
2. Level: `ChooseWildMonLevel`, one `Random()`.
3. Repel: `IsWildLevelAllowedByRepel` (no RNG). A blocked level means no
   encounter.
4. Nature: `Random() % 25`.
5. PID: `Random32()` pairs until `pid % 25 == nature` (`CreateMonWithNature`).
6. IVs: two `Random()` calls in `CreateBoxMon`.

Whether an encounter happens at all is rolled with a separate generator and
does not touch this sequence. Unown in the Tanoby chambers use their own
letter-based loop.

## Why the whole chain is rerolled

PKHeX traces a wild Pokemon back from its PID: the PID pairs before it must
all have the wrong nature, and the calls before the nature roll must give the
slot and level. Rerolling only the PID would leave nature-matching pairs that
vanilla would have stopped at. So every attempt restarts from the slot roll,
exactly as vanilla would from a later RNG state. The species and level can
differ from vanilla's first attempt, the same as in vanilla.

## How the hook works

The hook runs at the entry of `TryGenerateWildMon` and
`GenerateFishingEncounter`:

1. Dry-run attempts. When slot and level matter (an active repel, or an Unown
   slot in the table), the game's own slot, level and repel functions are
   called with interrupts masked. Otherwise their two calls are just stepped
   over. The nature roll and PID pairs are computed on a private copy of the
   RNG state with an exact fast `mod 25` (65536 = 11 mod 25). Each attempt
   starts where the previous one ended, so attempts are independent.
2. Vanilla's own first attempt is kept if it is blocked by repel, is Unown,
   or no shiny is found. Later blocked or Unown attempts are skipped.
3. The chosen start state is committed at vanilla's point in the frame (the
   same scanline wait as Method 1), and the original function then runs
   unchanged.

Not boosted yet: Unown in the Tanoby chambers.

## CPU sweeps

`tools/cpu_sweep.py --wild` calls the game's own `TryGenerateWildMon` or
`GenerateFishingEncounter` and records the RNG state the hook committed. Every
encounter must be byte-identical to vanilla started from that state (including
whether an encounter happened); that state must be a later point of the same
RNG sequence; a changed start is only allowed for a shiny; and a repel-blocked
vanilla attempt must stay blocked. Half the encounters set the repel flag.

| Game, table | Odds | Encounters | Shinies | Measured | Result |
|---|---|---|---|---|---|
| FireRed, Route 1 grass | 1/64 | 100,000 | 1,482 | 1/67 | pass |
| FireRed, Route 1 grass | 1/8 | 20,000 | 2,555 | 1/7.8 | pass |
| FireRed, Route 1 grass | 1/1 | 2,000 | 2,000 | 100% | pass |
| FireRed, repel with level 3 lead | 1/64 | 20,000 | 283 | 1/63 | pass (2,110 blocked) |
| FireRed, surfing | 1/64 | 20,000 | 297 | 1/67 | pass |
| FireRed, Super Rod | 1/64 | 20,000 | 324 | 1/62 | pass |
| FireRed, Tanoby chamber (Unown) | 1/1 | 300 | 0 | not boosted | pass (none rerolled) |
| LeafGreen, Route 1 grass | 1/64 | 50,000 | 793 | 1/63 | pass |

Cost per encounter: about 250,000 to 500,000 instructions at 1/64 against about
170,000 unpatched (a few frames during the battle transition), and roughly 3
to 15 million at 1/1 (about 0.4 to 2 seconds).

```powershell
$env:PYTHONPATH = (Resolve-Path artifacts/tooling_dependencies).Path
python tools/cpu_sweep.py ".roms/Pokemon - Fire Red.gba" --wild --mode pidloop --patch-odds 64 --seeds 100000
python tools/cpu_sweep.py ".roms/Pokemon - Fire Red.gba" --wild --mode pidloop --patch-odds 64 --repel-lead-level 3
python tools/cpu_sweep.py ".roms/Pokemon - Fire Red.gba" --wild --mode pidloop --patch-odds 64 --table 0x083C7890 --rod 2
```

## Gameplay checks

FireRed saves checked with headless PKHeX.Core 26.3.6 and 26.10.18:

| Save | Wild Pokemon | Legal | Method 1 | Method 2 | Method 4 |
|---|---|---|---|---|---|
| Patched 1/1 and 1/64 | 6 shiny | all | 1 | 2 | 3 |
| Unpatched baseline | 5 | all | 1 | 2 | 2 |

Method 2 and 4 come from the VBlank `Random()` call landing between the PID
and the IVs, which in FireRed are tens of thousands of instructions apart.
The unpatched game shows the same mix, as expected from a hook that replays
the encounter at vanilla's point in the frame. The samples are small.

## Still open

- Ruby, Sapphire and Emerald (Emerald: Synchronize, Cute Charm, Static,
  Magnet Pull and level-boosting abilities add rolls).
- Unown in the Tanoby chambers.
- Rock Smash and Sweet Scent go through `TryGenerateWildMon` and are covered
  by the same hook, but have no dedicated sweep.
