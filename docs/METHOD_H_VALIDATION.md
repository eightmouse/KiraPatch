# Wild Encounter (Method H) Validation

Wild Pokemon are generated as one chain. This covers all five games.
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
letter-based loop: the letter comes from the chamber and slot, and
`GenerateUnownPersonalityByLetter` draws `Random() << 16 | Random()` until the
PID gives that letter. There is no nature roll.

Ruby/Sapphire (pret `pokeruby`) have the same chain under different names:
`GenerateWildMon(info, area, checkRepel)`, `GenerateFishingWildMon(info, rod)`
and `CreateWildMon`, which gets the nature from `PickWildMonNature()`. Outside
the Safari Zone that is `Random() % 25`. In the Safari Zone it usually
shuffles the natures first (about 300 extra `Random()` calls) to match the
PokeBlock in use. There is no Unown branch. Feebas on Route 119 and mass
outbreaks create their Pokemon through their own paths.

Emerald (pret `pokeemerald`) adds rolls that depend on the lead Pokemon
(`gPlayerParty[0]`, ignored if it is an egg):

| Lead ability | Extra rolls |
|---|---|
| Magnet Pull (land), Static (land, water) | `Random() % 2`, then a slot among Steel / Electric matches |
| Hustle, Vital Spirit, Pressure | `Random() % 2` after the level roll (max level on 0) |
| Keen Eye, Intimidate | `Random() % 2` can cancel the encounter (lead level > 5, wild level <= lead - 5) |
| Cute Charm | `Random() % 3`; on a pass the PID loop also matches the opposite gender |
| Synchronize | `Random() % 2`; on 0 the lead's nature is used without a nature roll |

The Safari Zone PokeBlock shuffle is the same as Ruby/Sapphire.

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
2. Vanilla's own first attempt is kept if it is blocked by repel or no shiny
   is found. Later blocked attempts are skipped. (Unown attempts are evaluated
   with the game's own letter loop; see below.)
   On Ruby/Sapphire the dry-run calls the game's own `PickWildMonNature`, so
   the Safari Zone's extra rolls are reproduced exactly.
3. The chosen start state is committed at vanilla's point in the frame (the
   same scanline wait as Method 1), and the original function then runs
   unchanged, called by the hook.
4. The hook checks the result. Once a frame, the VBlank interrupt calls
   `Random()` (`VBlankIntr` in all five games; that is where Method 2 and 4
   come from). The dry run can't see it, and when VBlank lands before the PID
   is complete the game makes a different, non-shiny Pokemon. So if a shiny was
   expected and the result isn't one, the hook searches again from the current
   state (with the full 1/1 search budget, since the first search already
   decided this encounter is shiny) and reruns the game's function right away,
   up to 8 runs in all. Each result is one uninterrupted run of the game's own
   code from some state; only the last one is kept.

Candidates. Vanilla's own attempt comes first. Every further candidate starts
a fixed, large odd number of RNG steps (0x0A3C9F5B, one multiply-add) after the
previous candidate's start, instead of where the previous attempt ended. In
3.0.0 attempts were chained from the current state, so one encounter searched a
long stretch of the RNG sequence (about 7,000 steps at 1/64, 300,000 at 1/2).
The RNG moves comparatively little between two encounters, so the next one
searched mostly the same stretch: shiny streaks while a stretch held a shiny,
long droughts after an empty one, and an overall rate well below the setting.
The sweeps above pick an unrelated seed for every encounter, so they could not
see it. With jumps, each encounter tests its own candidates.

Real-emulator check (`tools/mgba_wild_check.py`, mGBA 0.10.5, FireRed Route 1
grass, one encounter per frame back to back, real VBlank interrupts):

| Build | Odds | Encounters | Shinies | Rate |
|---|---|---|---|---|
| Chained attempts (3.0.0 search, with step 4) | 1/2 | 283 | 2 | 0.7% |
| Candidate jumps | 1/2 | 364 | 182 | 50.0% |
| Candidate jumps | 1/64 | 14,588 | 213 | 1/68 |
| Candidate jumps, interrupts off | 1/64 | 15,053 | 215 | 1/70 |

A real playthrough at 1/2 on the chained build gave 18 shinies in 55 grass
encounters, in streaks and droughts, in line with the above.

Window (3.1.1). A candidate anywhere on the 2^32 cycle can trace back to an
implausible number of RNG steps after boot, which an RNG researcher could see in
Emerald (it restarts its RNG at 0 on every boot). Candidates now sit at
(i * stride) mod window ahead of the current state, with a golden-ratio stride
and a window sized to the odds (`wild_window`): 262,144 steps at 1/64, 65,536
at 1/512 and rarer. The harness's largest commit distance is 254,364 steps at
1/64 and 61,880 at 1/512. mGBA, back to back: FireRed 1/2 55% (375
encounters), 1/64 1 in 66; Ruby 1/64 155 in 11,672; Emerald 1/64 1 in 70.

Candidate sets also start at an offset hashed from the current state, so even
encounters right after one another test unrelated states. The mGBA test boots
without a save, so its trainer IDs were 0; both IDs at 0 is an unusual case where
1/64 comes out lower (harness, 8,000 encounters: 1/73, against 1/64.5 with random
IDs). With ordinary IDs set in the test, mGBA 1/64: FireRed 183 in 11,575,
Ruby 161 in 10,932, Emerald 144 in 10,372 (pooled 1 in 67).

Rare odds (1/512, mGBA, ordinary trainer IDs, about 50,000 encounters each).
The test trainer's own unpatched wild shiny chance is 1 in 8,430 (a PID pair's
shiny chance depends slightly on the trainer IDs; averaged over all IDs it is
1 in 8,192), so 1/512 should come out near 1 in 527 for it:

| Game | Encounters | Shinies | Rate |
|---|---|---|---|
| FireRed | 48,520 | 85 | 1 in 571 |
| Ruby | 54,986 | 102 | 1 in 539 |
| Emerald | 46,167 | 67 | 1 in 689 |

Resolved in 3.1.2 (see "Window position" below). Before that: Emerald came out about 12% low in the mGBA test (1/64: 1 in 74 with
interrupts, 1 in 78 without, against 1 in 66 expected), while the harness gives
1 in 66 for the same trainer both back to back and from random seeds, and its
dry run is exact (one run of the game's code per encounter). The mGBA test boots
into a test loop without a save, the title screen or a party; whether that
setup differs from a real Emerald game is not settled yet. FireRed and Ruby
match in both.

Window position (3.1.2). A window right at the current state has an
inspection-paradox problem. How many shiny-able PID pairs a window holds varies
by chance (about 16 on average at 1/64, 4 at 1/512). Encounters close together
search almost the same window; failing keeps the RNG where it is, so a poor
window gets searched over and over, while a rich one is left after the first
shiny. The average rate drops, more at rarer odds. Random-seed sweeps cannot see
it; encounters back to back can (harness, 1/64: 1 in 83 and 1 in 133 chained
against 1 in 64.5 from random seeds; mGBA from a real Emerald save at 1/512:
1 in 689 against 1 in 516 expected). The window now sits at a position hashed
from the current state within a span of max(16 x window, 4,194,304) steps
(`wild_span`), so even back-to-back encounters search unrelated windows:
harness chained 1 in 70, random 1 in 74 (1 in 66 expected); mGBA from the real
Emerald save, 1/512: 112 in 57,653 = 1 in 515 (516 expected), 1/64: 239 in
16,897 = 1 in 71 (64.4 expected). Largest commit distance in the sweeps:
4,354,287 steps at 1/64 and rarer.

Fishy (3.1.1). `tools/count_fishy.py` checks wild Pokemon dumped from the mGBA
test with PKHeX.Core. Emerald, Route 101, 96 each, all legal: unpatched 2
"Unable to match encounter conditions", patched 1/2 0 (49 shiny), patched 1/64
2. The test starts encounters at every point in the frame, so VBlank sometimes
lands between the early rolls; unpatched Emerald shows it as often. Outbreaks:
candidates whose 50% outbreak roll would fail are skipped; 40 shiny outbreak
Pokemon gave 0 Fishy in Emerald and 6 in Ruby, where unpatched Ruby outbreaks
give 8 of 40 (PKHeX's RS swarm model).

3.0.0 did not have step 4. How much it lost depended on where in the frame the
encounter started: with the CPU harness's simulated VBlank (one `Random()` at
scanline 160, the scanline register following the clock), FireRed at 1/2 gave
12 shinies in 30 when the encounter started at scanline 40 but none in 30 at
scanline 150. With step 4: 20 of 40 at scanline 40 and 19 of 40 at scanline
150, where every shiny needed 2 to 5 runs. Starters, gifts, roamers and eggs
were not affected: their hooks set the state a few instructions before the PID
is drawn.

Stack: while the game's function runs, the hook keeps its own 24-byte frame
(the arguments for a rerun, the run count, the caller's return address) on the
stack. Measured in the harness, the deepest point during wild generation is
24 bytes (FireRed), 8 (Ruby) and 12 (Emerald) below vanilla's. The 3.0.0
battle crash came from a 1,016-byte gap; the deepest stack use in the games is
in battle and menu code, not here.

Emerald: when an active repel, the Safari Zone or a lead ability with extra
rolls is involved, each attempt runs a relocated copy of the game's own
`CreateWildMon`, `TryGenerateWildMon` and `GenerateFishingWildMon` (they are
contiguous in the ROM). Calls out of the copy go through long-call veneers,
and the two PID loops are replaced by stand-ins that run the same loop and
store the PID in `gEnemyParty[0]`, which the real replay clears first. So all
ability rolls come from the game's own code, in its order. Synchronize and the
level abilities, which only add a fixed roll, and leads without a relevant
ability use the fast path instead.

Nickname trailing bytes: `CreateBoxMon` copies the species name from a stack
buffer, so the bytes after the name's terminator are leftover stack contents.
They depend on whatever ran before, in the unpatched game too, and the search
leaves different leftovers there. The sweeps therefore compare the nickname
only up to its terminator; every other byte must match. An earlier attempt to
keep those bytes identical by moving the stack 1 KB down overflowed the small
main stack into IWRAM variables and crashed an Emerald battle, so it was
removed.

Mass outbreaks (RS, Emerald): `SetUpMassOutbreakEncounter` gets the same kind
of entry stub. It has no slot or level roll (the species and level are
fixed), so attempts start at the nature roll. If the encounter asks for a repel
check and an active repel blocks the outbreak level (loaded with the game's own
instructions), no attempt can change that, so vanilla's result is kept. In
Emerald the outbreak function directly follows `GenerateFishingWildMon`, so it
is part of the relocated copy, and leads with extra rolls (Cute Charm and
Synchronize) go through it exactly as in `TryGenerateWildMon`.

Feebas (RS, Emerald): `FishingWildEncounter` calls `CheckFeebas` first. On
Route 119 that is one `Random() % 100` roll (a Feebas spot gives Feebas below
50), and only then either the Feebas level roll and `CreateWildMon`, or
`GenerateFishingWildMon`. So in these games the fishing hook sits at the entry
of `FishingWildEncounter` (its only caller) instead: the stub looks up the
map's fishing table as the game does, and each attempt runs the game's own
`CheckFeebas` and, for Feebas, its own level roll before the usual nature and
PID chain (Emerald: through the relocated `CreateWildMon` when a lead ability
adds rolls). Feebas and normal catches are searched together, so the share of
Feebas among shinies stays what it is in the unpatched game.

Unown (FRLG Tanoby chambers): slot and level matter there (the letter depends
on the slot), so tables with Unown take the slow path through the game's own
slot and level functions. For an Unown slot the attempt then reads the chamber
from the save, looks the letter up in the game's table and calls the game's own
`GenerateUnownPersonalityByLetter`, so the high-half-first loop is exact.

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
| FireRed, Tanoby chambers 1-7 (Unown) | 1/64 | 1,500 each | 17 to 27 | 1/56 to 1/88 | pass |
| FireRed, Tanoby chamber, repel | 1/64 | 1,500 | 12 | 1/63 of 750 unblocked | pass (750 blocked) |
| FireRed, Tanoby chamber (Unown) | 1/1 | 60 | 60 | 100% | pass |
| LeafGreen, Tanoby chambers 1 and 7 | 1/64 | 3,500 | 51 | 1/69 | pass |
| LeafGreen, Route 1 grass | 1/64 | 50,000 | 793 | 1/63 | pass |
| Ruby, Route 101 grass | 1/64 | 100,000 | 1,532 | 1/65 | pass |
| Ruby, Route 101 grass | 1/1 | 1,000 | 999 | 99.9% | pass |
| Ruby, repel with level 3 lead | 1/64 | 20,000 | 209 | 1/68 | pass (5,811 blocked) |
| Ruby, surfing | 1/64 | 20,000 | 325 | 1/62 | pass |
| Ruby, Super Rod | 1/64 | 20,000 | 341 | 1/59 | pass |
| Ruby, Safari Zone flag set | 1/64 | 300 | 6 | small sample | pass |
| Sapphire, Route 101 grass | 1/64 | 50,000 | 758 | 1/66 | pass |
| Emerald, Route 101 grass | 1/64 | 50,000 | 806 | 1/62 | pass |
| Emerald, Route 101 grass | 1/1 | 500 | 500 | 100% | pass |
| Emerald, Synchronize lead | 1/64 | 10,000 | 154 | 1/65 | pass |
| Emerald, Hustle lead | 1/64 | 10,000 | 175 | 1/57 | pass |
| Emerald, Cute Charm lead | 1/64 | 5,000 | 70 | 1/71 | pass |
| Emerald, Static lead, partly Electric table | 1/64 | 5,000 | 77 | 1/65 | pass |
| Emerald, Keen Eye lead (level 20) | 1/64 | 5,000 | 60 | 1/63 | pass (1,237 cancelled) |
| Emerald, repel with a level 3 lead | 1/64 | 4,000 | 44 | 1/68 | pass (1,159 blocked) |
| Ruby, mass outbreak | 1/64 | 5,000 | 84 | 1/60 | pass |
| Ruby, mass outbreak | 1/1 | 100 | 100 | 100% | pass |
| Ruby, outbreak, repel with a level 3 lead | 1/64 | 2,000 | 36 | 1/56 | pass |
| Ruby, outbreak, repel with a level 40 lead | 1/64 | 2,000 | 17 | 1/59 of 1,000 unblocked | pass (1,000 blocked, kept vanilla) |
| Sapphire, mass outbreak | 1/64 | 2,000 | 36 | 1/56 | pass |
| Emerald, mass outbreak | 1/64 | 5,000 | 84 | 1/60 | pass |
| Emerald, mass outbreak | 1/1 | 100 | 100 | 100% | pass |
| Emerald, outbreak, Synchronize lead | 1/64 | 2,000 | 22 | 1/91 | pass |
| Emerald, outbreak, Cute Charm lead | 1/64 | 2,000 | 29 | 1/69 | pass |
| Emerald, outbreak, Hustle / Static / Keen Eye lead | 1/64 | 2,000 each | 36 each | 1/56 | pass |
| Emerald, outbreak, repel with a level 3 lead | 1/64 | 2,000 | 36 | 1/56 | pass |
| Emerald, outbreak, repel with a level 40 lead | 1/64 | 2,000 | 17 | 1/59 of 1,000 unblocked | pass (1,000 blocked, kept vanilla) |
| Ruby, Route 119 Feebas spot, Super Rod | 1/64 | 4,000 | 57 | 1/70 | pass |
| Ruby, Route 119 Feebas spot, Old Rod | 1/64 | 2,000 | 27 | 1/74 | pass |
| Ruby, Route 119 other spot | 1/64 | 2,000 | 34 | 1/59 | pass |
| Ruby / Emerald, Feebas spot | 1/1 | 100 each | 99 each | 99% | pass |
| Sapphire, Route 119 Feebas spot | 1/64 | 2,000 | 27 | 1/74 | pass |
| Emerald, Route 119 Feebas spot | 1/64 | 4,000 | 57 | 1/70 | pass |
| Emerald, Feebas spot, Synchronize / Cute Charm / Hustle / Static / Suction Cups lead | 1/64 | 2,000 each | 27 to 36 | 1/56 to 1/74 | pass |
| Ruby / Sapphire / Emerald, Route 103 fishing (all rods) | 1/64 | 13,000 total | 200 | 1/65 | pass |

Cost per encounter: about 250,000 to 500,000 instructions at 1/64 against about
170,000 unpatched (a few frames during the battle transition), and roughly 3
to 15 million at 1/1 (about 0.4 to 2 seconds). In Emerald, a Cute Charm, Static, Magnet
Pull, Keen Eye or Intimidate lead, an active repel or the Safari Zone take the
exact path at about 2.1 to 2.5 million instructions at 1/64 (roughly a quarter
of a second); at 1/1 those cases are slow.

```powershell
$env:PYTHONPATH = (Resolve-Path artifacts/tooling_dependencies).Path
python tools/cpu_sweep.py ".roms/Pokemon - Fire Red.gba" --wild --mode pidloop --patch-odds 64 --seeds 100000
python tools/cpu_sweep.py ".roms/Pokemon - Fire Red.gba" --wild --mode pidloop --patch-odds 64 --repel-lead-level 3
python tools/cpu_sweep.py ".roms/Pokemon - Fire Red.gba" --wild --mode pidloop --patch-odds 64 --table 0x083C7890 --rod 2
python tools/cpu_sweep.py ".roms/Pokemon - Emerald.gba" --wild --mode pidloop --patch-odds 64 --flags 3 --lead 63 0 20
python tools/cpu_sweep.py ".roms/Pokemon - Emerald.gba" --wild --mode pidloop --patch-odds 64 --flags 3 --outbreak 300 20 --lead 35 0 20
python tools/check_outbreaks.py
python tools/cpu_sweep.py ".roms/Pokemon - Ruby.gba" --wild --mode pidloop --patch-odds 64 --rod 2 --feebas 1
python tools/check_feebas.py
python tools/cpu_sweep.py ".roms/Pokemon - Fire Red.gba" --wild --mode pidloop --patch-odds 64 --table 0x083C73D0 --map-num 27
python tools/check_unown.py
```

Shiny Tanoby Unown (`tools/check_unown.py`): 12 from chambers 1, 4 and 7 in
FireRed and LeafGreen at 1/1, all identical to vanilla at the committed state
and legal, `Method_1_Unown`.

Shiny Route 119 catches (`tools/check_feebas.py`): 15 from Ruby, Sapphire and
Emerald at 1/1, all identical to vanilla at the committed state and legal
(Feebas `SwarmFish50`, Carvanha Super Rod, `Method_1`). At 1/1 on a Feebas
spot, 209 of 400 shinies are Feebas (52%), the same split as unpatched.

Shiny outbreak Pokemon (`tools/check_outbreaks.py`, PKHeX.Core 26.10.18 and 26.12.2): the TV
outbreaks Seedot on Route 102 and Skitty on Route 116, 3 each in Ruby and
Emerald at 1/1, all 12 shiny, identical to vanilla at the committed state,
legal, encounter `SwarmGrass50`, `Method_1`. The Synchronize outbreak sweep's
1/91 is within normal spread for 2,000 encounters.

## Gameplay checks

FireRed saves checked with headless PKHeX.Core 26.3.6 and 26.10.18:

| Save | Wild Pokemon | Legal | Method 1 | Method 2 | Method 4 |
|---|---|---|---|---|---|
| Patched 1/1 and 1/64 | 6 shiny | all | 1 | 2 | 3 |
| Unpatched baseline | 5 | all | 1 | 2 | 2 |

Ruby saves (patched 1/1 and 1/64), checked with PKHeX.Core 26.10.18 and 26.12.2: both
starters (Torchic, Mudkip) shiny, legal, Method 1; 8 wild Pokemon from Route
101 grass, all shiny and legal (3 Method 1, 5 Method 4). An unpatched
Sapphire save (Route 101 grass, party and PC box) gives 19 wild Pokemon:
10 Method 1, 1 Method 2, 8 Method 4. The patched mix is in line with vanilla
for Ruby/Sapphire too.

Emerald saves, checked with PKHeX.Core 26.10.18 and 26.12.2:

| Save | Lead | Wild Pokemon | Legal | Method 1 | Method 2 |
|---|---|---|---|---|---|
| Patched 1/1 | Synchronize Abra (Hardy) | 9, all shiny, 5 Hardy | all | 0 | 9 |
| Patched 1/64 | Keen Eye Wingull, then Cute Charm Skitty | 15, 2 shiny | all | 3 | 12 |
| Unpatched | starter | 12 | all | 0 | 12 |

Both patched starters (Treecko, Torchic) are shiny, legal and Method 1. The
Synchronize lead's nature shows up in about half the catches, as expected,
and the exact path (Keen Eye, Cute Charm) ran through many battles without
problems. Vanilla Emerald wild Pokemon are almost all Method 2, and the
patched ones match. Box Pokemon are exported without their party fields, so
the headless checker reports them as structurally incomplete; PKHeX's own
checks found nothing wrong with any of them.

These results also stand for Sapphire. Every function the hooks touch or
call (`CreateMon` through `CreateMonWithNature`, `Random`, the
`wild_encounter.c` functions, `VarGet`) has the same instructions in Ruby and
Sapphire; the only byte differences are pointers to game data and `BL`
offsets to functions placed a few bytes apart. The hooks resolve to the same
addresses and the emitted hook code is identical apart from its own
location, and the Sapphire CPU sweeps run Sapphire's own code.

Method 2 and 4 come from the VBlank `Random()` call landing between the PID
and the IVs, which in FireRed are tens of thousands of instructions apart.
The unpatched game shows the same mix, as expected from a hook that replays
the encounter at vanilla's point in the frame. The samples are small.

## Still open

- Mass outbreaks, Feebas and Tanoby Unown have harness, mGBA and PKHeX checks,
  but no playthrough check yet.
- Rock Smash and Sweet Scent go through `TryGenerateWildMon` and are covered
  by the same hook, but have no dedicated sweep.
