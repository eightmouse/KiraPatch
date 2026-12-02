# Method 1 Validation

For the headless legality checker, readiness gate and reusable hardware replay,
see [Tooling Baseline](TOOLING_BASELINE.md). GUI/icon-based legality checks are
retired and cannot serve as acceptance evidence.

## Acceptance Standard

A legal temporary Pokemon found in emulator memory does not prove that the
player received it. Starter signoff requires a Pokemon read from a completed
in-game save, or a separately verified authoritative emulator interface.

The current memory-scan runner is diagnostic. It requires
`--diagnostic-candidates`, and its reports explicitly set `signoff_eligible`
to false. Candidate counts and shiny observations are not measurements of
final-party shiny odds. Older reports without these fields need provenance
review before being used as release evidence.

## Persisted Party Extraction

Run this on copies of an empty-party baseline and a completed in-game save:

```powershell
python tools/extract_gen3_party_from_save.py sapphire after.sav --baseline-save before.sav --output-dir artifacts/saved_party_check
```

To check an existing captured specimen against the saved party, also pass:

```text
--compare-pk3 candidate.pk3
```

For a starter check, also pass `--require-method1`. A correlation mismatch
returns a nonzero exit code while preserving the raw party and report.
The pure `gen3_method1.py` checker recovers seeds for canonical consecutive
PID-low, PID-high, IV1, IV2 outputs. A reversed PID order is available only
as an explicit diagnostic option; it does not silently pass the strict gate.
Correlation is reported separately from complete PKHeX legality.

The extractor:

- Validates all 14 sectors in each available save slot, including checksums,
  unique sector IDs, signatures, and consistent save counters.
- Selects the latest intact slot, accounts for counter rollover, and reports
  rejected slots. Equal counters with different contents are rejected.
- Reads only the stored party count and occupied party slots. It preserves
  invalid Pokemon unchanged and reports failure rather than filtering them out.
- Records the source hash, selected slot, counter, byte offsets, raw Pokemon
  hashes, and candidate comparisons in `evidence.json`.
- Accepts raw 64 KiB and 128 KiB flash files, with or without mGBA's 16-byte
  RTC trailer. Original saves are never modified.
- Rejects reuse of an existing output directory to protect earlier evidence.

The game argument must come from the known ROM under test. This tool does not
identify the game from the filename or certify an arbitrary ROM hack's layout.
The five game choices share three save layouts; checksums alone cannot always
distinguish those layouts when their padding is zero.

`starter_delivery_observed` requires an empty baseline from the same trainer,
a newer saved-game counter, and exactly one structurally valid saved party
member whose trainer ID matches the save. This is a
delivery observation, not a legality verdict. `structure_valid` only checks
Pokemon checksum, species range, and level; it does not validate encounter
rules or metadata. PID/IV correlation has its own `method1_status` field.

`box_data_party_slots` compares the first 80 bytes, which contain identity
and boxed Pokemon data. `exact_party_slots` additionally requires the 20-byte
party extension to match, including battle stats that may change during play.

## Remaining Release Gates

1. Record the source ROM hash/revision, patched ROM hash, code revision, odds,
   and patch settings. Shipping-path evidence must use no debug overrides.
2. Complete starter selection and an in-game save. Establish delivery from the
   empty baseline and keep the saved party bytes, including failed specimens.
3. Check Method 1 correlation independently and obtain a textual legality
   report from a recorded PKHeX version. Structural extraction alone never
   sets `signoff_eligible` to true.
4. Add reproducible RNG cases that execute the actual patched code for shiny
   acceptance, retry exhaustion, and ownership/stack/register preservation.
5. Validate the declared games, ROM revisions, starter choices, and odds. A
   single legal shiny does not establish universal correctness or exact odds.

Starter evidence does not cover other Method 1 encounter families. Gifts,
statics, fossils, and any other promised release paths require separate gates.

## Inspection Fixes

The shared Pokemon decoder previously applied the substructure lookup table
in reverse. It now selects each logical block from the physical position
specified by the retail `GetSubstruct` table. Tests cover all 24 arrangements
and check growth, moves, EVs, and miscellaneous block contents independently.

The capture harness also used National Dex number 255 when filtering stored
Torchic data. Gen 3 uses internal species ID 280. The starter ID table now
uses internal IDs, including Treecko 277 and Mudkip 283.

These corrections affect inspection and candidate selection. They do not
establish whether a historical generated Pokemon was legal, and they do not
change the shipping ROM hooks.

## Direct Emulator Control

`tools/mgba_starter_control.lua` uses mGBA's documented input callbacks and
memory-read API. It sends bounded GBA button pulses in emulated frames rather
than relying on Windows focus or wall-clock key timing. It does not write
Pokemon data, change RNG state, or search for a passing memory candidate.

Load it through the mGBA Scripting interface. `KiraControl.press("A", 4)`
sends a four-frame input; `KiraControl.status()` reads the current party count;
`KiraControl.stop()` releases inputs and removes its callbacks. The memory
layouts still need validation for each supported ROM revision before broad
signoff. This is a manual control aid, not an unattended starter-hunt runner.

Save checkpoints immediately before generation to build replay cases. Record
the patched ROM hash, checkpoint hash and input timing. Confirm repeatability
by comparing the direct party output across replays; do not assume arbitrary
savestate loading makes every test deterministic.

Run the offline regression suite with:

```text
python -m unittest discover -s tests -v
```

### Generation Interrupt Guard

The canonical CreateMon path now calls retail CreateBoxMon through a small
Thumb trampoline. It copies all four stack arguments, saves REG_IME, masks
interrupts for that single call, and restores the previous REG_IME value and
callee-saved registers before returning. Interrupts are not masked across the
whole reroll loop. Pokemon fields and the retail RNG implementation are not
rewritten by the trampoline.

This addresses a reproduced Sapphire Rev 2 1/256 failure: the final party
specimen had PID/IV correlation only when an extra RNG call was inserted
between PID and IV generation. VBlank calls the same Random function, so
unprotected generation can cross an interrupt and lose Method 1 correlation.
Two replays of the unchanged pre-generation checkpoint with the guard produced
byte-identical party specimens with canonical Method 1 correlation; REG_IME
was enabled again afterwards. These were non-shiny, pre-battle captures, not
new saved-game or full PKHeX signoff evidence.

The guard does not cover PID generation in fixed-personality outer wrappers,
nor independent direct CreateBoxMon callers. Those paths still require their
own correlation and ownership tests. Masking interrupt delivery also requires
audio/video and maximum-attempt latency checks before release.

Do not infer starter coverage from hook names: the existing RS site labelled
"RS starter direct CreateMon caller" creates species 286 at level 2 in
Sapphire's enemy party, not the player's selected starter. Its ownership and
stack-counter handling remain separate audit items, not evidence for closure.

`tests/test_generation_guard.py` checks encoding without extra dependencies.
Its execution tests require the optional `unicorn` Python package and otherwise
report explicit skips. They execute the emitted Thumb instructions and check
register/stack arguments and restoration for both initially enabled and
initially disabled interrupts. A skipped execution test is not a pass.

## Format References

- [Retail save sector logic](https://github.com/pret/pokefirered/blob/master/src/save.c)
- [FR/LG saved party layout](https://github.com/pret/pokefirered/blob/master/include/global.h)
- [Ruby/Sapphire saved party layout](https://github.com/pret/pokeruby/blob/master/include/global.h)
- [Emerald saved party layout](https://github.com/pret/pokeemerald/blob/master/include/global.h)
- [Pokemon substructure selection](https://github.com/pret/pokeemerald/blob/master/src/pokemon.c)
- [PKHeX save block sizes](https://github.com/kwsch/PKHeX/blob/master/PKHeX.Core/Saves/SAV3.cs)
- [mGBA save sizes and RTC trailer](https://github.com/mgba-emu/mgba/blob/master/src/platform/qt/SaveConverter.cpp)
- [Ruby/Sapphire VBlank RNG call](https://github.com/pret/pokeruby/blob/master/src/main.c)
- [Ruby/Sapphire generation sequence](https://github.com/pret/pokeruby/blob/master/src/pokemon_1.c)
