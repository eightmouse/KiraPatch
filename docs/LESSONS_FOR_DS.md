# Lessons from KiraPatch, for KiraPatchDS

A handoff from the Gen 3 project to the DS one. It records what worked, what
went wrong and how it was caught, so the DS work can start from here instead of
rediscovering it. Gen 3 references point at this repo (`shiny_patcher.py`,
`tools/`, `docs/METHOD1_VALIDATION.md`, `docs/METHOD_H_VALIDATION.md`).

## The goal, stated precisely

Every Pokemon the patched game makes must be one the **unpatched game could
have made itself**, from a reachable RNG state, through its own code, at the
odds the person picked. "Legal in PKHeX" is necessary but not enough: the RNG
trace (PID, IVs, nature, slot, level, the frames before them) must line up the
way the game's own code lines it up, and nothing should be traceable to an
implausible state.

Two claims, tested separately:
1. **Indistinguishable:** each Pokemon is a genuine, uninterrupted run of the
   game's own generation code from some RNG state.
2. **Odds:** the shiny rate is what the person picked, in real play, not only
   in a test harness.

Shininess is computed from PID and trainer IDs; it is never stored. A
"threshold patch" (changing the game's shiny check) only makes Pokemon *look*
shiny inside that ROM; everywhere else they're normal. Don't do that.

## The design that works

At the **entry** of the function that generates the Pokemon:

1. Read the current RNG state `s0`. Attempt 0 is vanilla's own attempt from `s0`.
2. Dry-run further candidate attempts on a **private copy** of the RNG state,
   reproducing the game's own rolls in order (slot, level, ability effects,
   nature, PID loop). Where the game's logic is complicated (lead abilities,
   Safari, everstone), call the game's own functions, or a relocated copy of
   them, instead of reimplementing them.
3. Pick the first candidate whose result is shiny; if none, keep `s0`.
4. **Commit** that state to the RNG and let the game's original function run
   untouched. Restore the frame timing first (see interrupts below).
5. **Check the result and retry** if it isn't what the dry run predicted.

Never insert extra RNG calls inside the game's chain (that was the old
version's flaw: the PKHeX developer correctly called it detectable).

Number of candidates `n` so that `1 - (1 - p)^n = 1/odds`, with `p` the game's
own per-attempt shiny chance (1/8192 in Gen 3, averaged over trainer IDs).

## Traps we hit, and how each was caught

| Trap | Symptom | Fix | How it was caught |
|---|---|---|---|
| **VBlank interrupt rolls the RNG** (once a frame in every Gen 3 game) | a found shiny turns into a non-shiny when VBlank lands mid-generation; streaky, timing-dependent | after committing, run the game's function as a subroutine, check the result, retry (no timing wait on retries, full search budget) | the user's hand counts at 1/2; then a harness with simulated VBlank and scanline register |
| **Interrupts held back while masked** fire the moment they're re-enabled | harness model too optimistic | model deferred interrupts | reasoning, then simulation |
| **Chained candidates** (each attempt starting where the last ended) | consecutive encounters search the same stretch of RNG: streaks, then long droughts; real rate far below the setting | candidates spread apart; each encounter tests its own | a real-emulator test with encounters back to back (2 shinies in 283 at 1/2) |
| **A fixed search window near the current state** (to keep distances plausible) | inspection paradox: poor windows get re-searched (failures don't move the RNG), rich ones are left; rate drops, worst at rare odds | window placed at a position hashed from the state within a larger span | Emerald on the real emulator at 1/512: 1 in 689 vs 516; reproduced in the harness only when encounters were chained |
| **Implausible distances** (candidates anywhere on the 2^32 cycle) | an RNG expert can compute "how long after boot" (Emerald restarts its RNG at 0 every boot) | bounded span sized to the odds | reasoning about how experts trace RNG |
| **Waiting for an exact scanline** | a long interrupt handler can cover the same scanline every frame: possible freeze | wait for a small window after the target, with a timeout | an emulator test that hung |
| **A roll made *before* the hooked function** (Gen 3 mass outbreak 50% roll) | PKHeX "Fishy: unable to match encounter conditions" | only accept states whose preceding roll passes | counting Fishy on 40 generated Pokemon |
| **Extra stack use** | one version moved the stack and crashed an Emerald battle | keep stack use within a few bytes of vanilla; measure it | a real gameplay crash |
| **Test-environment artifacts** | a saveless test boot has trainer IDs 0, which skews the rate; made-up trainer IDs fail newer PKHeX trainer-ID checks; nickname trash bytes differ | set ordinary IDs; use real ID pairs from a save; compare nicknames up to the terminator | numbers that disagreed between harness and emulator |

General lesson: **random-seed sweeps hide anything that depends on what came
just before.** Always also test back to back, and on a real emulator.

## The testing playbook

1. **CPU harness against vanilla** (Unicorn): run the game's own generation
   function, patched and unpatched. For the patched run, record the committed
   RNG state; the vanilla run from that state must give a byte-identical
   Pokemon (and RNG state after). Sweep every encounter type, ability lead,
   repel case and odds setting. Track the largest commit distance.
2. **Dry-run exactness:** with interrupts off, every encounter should need
   exactly one run of the game's code (count it with a code hook or breakpoint).
3. **Back-to-back test:** chain encounters (each starts where the last ended,
   0 or 1 steps apart) and compare with random seeds.
4. **Real emulator** (mGBA here; melonDS or DeSmuME for DS): a test copy of
   the ROM generates one encounter per frame at rotating scanlines and counts
   shinies; read the counters through the emulator's GDB stub. Also from a
   **real save** standing in the right spot (drive the title screen through a
   RAM-mapped key word).
5. **Replay:** record the RNG state before each emulator encounter and the
   result; replay in the harness. Identical results mean any rate difference
   comes from *which states* encounters start from, not from the code.
6. **Know the true target:** compute the trainer's own vanilla per-attempt
   shiny chance for its trainer IDs (it varies a few percent around the
   textbook value), so "1/64" is judged against the right number.
7. **PKHeX.Core, headless:** legality plus counting "Fishy" notes, compared
   with *unpatched* Pokemon generated the same way (PKHeX's models flag some
   vanilla Pokemon too). Keep the PKHeX version current; delete old reports
   before re-checking (the headless checker didn't overwrite them).
8. **Real playthrough:** a few hand-counted streaks (count, don't estimate:
   "18 in 55" found a bug "feels streaky" couldn't) and PKHeX checks of real
   saves, including eggs hatched in play.

## Tooling notes from Gen 3

- Find hook sites by **code pattern**, not fixed addresses: revisions move code
  around. Refuse unverified revisions (identified by checksum) until each is
  checked against its own unpatched game.
- A tiny Thumb assembler with labels, literal pools and an `adr` was enough.
- Put new code in genuinely free space and enter it through long-call veneers.
- Find ROMs by checksum, never by file name.
- The patcher identifies ROMs by checksum; users can name files anything.

## Gen 4 starting checklist (for KiraPatchDS)

1. Clean dumps and checksums for the target games and revisions.
2. Unpack/repack the ROM (ndspy): `arm9.bin` (may be compressed), overlays,
   overlay table. Prove an unchanged round trip boots and plays identically.
3. Free space for new code (a known community method), proven with a harmless
   hook.
4. CPU harness on ARM9 that runs the game's own PID/IV generation with the
   right overlay loaded at the right address.
5. Real-emulator setup (melonDS or DeSmuME, GDB stub): read memory, count
   results, drive input.
6. PKHeX on Gen 4 data from a DS save.

Then: starters first, wild next (Method J in Diamond/Pearl/Platinum, Method K
in HeartGold/SoulSilver), eggs, then the special cases. The pret decomps
(pokediamond, pokeplatinum, pokeheartgold) are the map.

## How the user likes to work

- Never add Claude/AI co-author lines to commits, PRs or docs unless asked.
- Commit and push in small steps; keep the README's status current ("what's
  new", "coming next").
- The user publishes GitHub releases: hand over the
  `releases/new?tag=X&title=Y` link, the release notes file and the exe path.
- Honest, low-key wording; measured claims only.
