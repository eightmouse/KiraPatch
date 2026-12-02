# Validation Tooling v1

This is development tooling, not part of the distributed patcher. It does not
make Pokemon legal, repair specimens, or certify all Method 1 encounters.
Passing a tooling check only establishes that the verification infrastructure
passed its declared tests with the recorded sources and dependencies.

## Contract

- No legality-window automation, icon colours, or manual-confirmation fallback.
- No mutation of source Pokemon files, saves, the user's PKHeX configuration,
  registry, or OS settings. Normalization operates on an in-memory copy only.
- Legal, invalid, and tool error are distinct states. Unknown is never a pass.
- Record original input hashes, engine version/hash and exact result identity.
- Preserve failures and occupied party members, never rank away bad outputs.
- Use explicit origin game, starter, shininess and ROM revision expectations.
- Never overwrite an existing evidence directory/report.
- Block diagnostic emulator runs unless the readiness certificate matches the
  current shared sources, test dependencies and legality engine.

## Dependencies And Privacy

The frozen v1 target is Windows x64, Python 3.10+ and PowerShell 7 on .NET 10+.
The local reconstruction was exercised with Python 3.13.6. PowerShell's C# compiler
builds the small adapter; a system .NET SDK is not needed. The checked-in
`requirements-tooling.txt` pins the CPU execution test dependency. Install it
in an isolated environment, not into system Python.

```powershell
python -m pip install --require-hashes --only-binary=:all: --no-deps --target artifacts/tooling_dependencies -r requirements-tooling.txt
$env:PYTHONPATH = (Resolve-Path artifacts/tooling_dependencies).Path
```

The wheel hash is locked, not just its version. Prepare and verify an offline
wheelhouse once, then use `--no-index --find-links artifacts/tooling_v1_wheelhouse`
with the installation command above to avoid network/cache dependencies:

```powershell
python -m pip download --require-hashes --only-binary=:all: --no-deps -r requirements-tooling.txt --dest artifacts/tooling_v1_wheelhouse
python tools/tooling_assets.py verify-wheels --directory artifacts/tooling_v1_wheelhouse
python tools/tooling_assets.py pin-emulator --executable "PATH/TO/mGBA.exe" --output artifacts/emulator_pin.json
```

The emulator pin identifies exact executable bytes and size, not an unchecked
version label. Readiness and replay inspection reject a changed executable.
Manual bootstrap must launch that pinned path; the pin is a file-integrity
check, not signed attestation of an arbitrarily opened Windows process.

PKHeX.Core is extracted from a trusted, user-supplied local single-file PKHeX
bundle. Only bundle format 6.0 is supported; other formats fail explicitly.
Neither PKHeX.exe nor its GUI is launched. Do not obtain an engine from an
untrusted source: the Core library executes locally.

Keep runtimes, calibration fixtures, ROMs, checkpoints, saves, reports and local
paths under ignored `artifacts/`. Do not commit those files. Share the generic
source and tests only. PKHeX.Core is not bundled with the shipping patcher.

## Pin The Legality Engine

Use a new runtime directory whenever explicitly changing the engine or adapter:

```powershell
python tools/pkhex_headless.py prepare --pkhex "PATH/TO/PKHeX.exe" --runtime artifacts/legality_runtime
```

Pass `--pwsh PATH/TO/pwsh.exe` if PowerShell is not on PATH. `runtime.json`
records the source bundle, extracted Core, compiled adapter and adapter-source
hashes. Checks reject changed sources/binaries instead of silently rebuilding
or selecting another PKHeX version.

```powershell
python tools/pkhex_headless.py check --runtime artifacts/legality_runtime --game sapphire --file artifacts/party_01.pk3 --output artifacts/legality.json
```

Input is **100-byte raw encrypted party data**, as exported by our saved-party
and replay tools. Arbitrary decrypted PKHeX exports are not silently guessed.
`--game` specifies the expected origin game, not a traded Pokemon's current
save game. The correct game's personal table and party context are supplied
to PKHeX. Core reports use National Dex species IDs; the independent raw
extractor reports Gen 3 internal IDs.

Exit codes: `0` all specimens legal, `1` at least one invalid, `2` tool/input
error. Batch size is one to six. Checksum failure is explicitly marked as a
structural rejection without a completed Core analysis. A Core verdict alone
never establishes delivery or odds.

## Readiness Gate

Create a local calibration JSON with `schema_version: 1` and `cases`. Each case
has a unique `id`, `game`, `file` relative to the manifest, exact `sha256`, and
`expected_status` (`legal` or `invalid`). An optional `expected_code` requires
a particular structured PKHeX failure. Include both legal and invalid controls;
an engine error is not an acceptable invalid result.

```powershell
python tools/tooling_doctor.py --runtime artifacts/legality_runtime --fixtures artifacts/calibration.json --emulator-pin artifacts/emulator_pin.json --output artifacts/offline_readiness.json
```

Without a completed hardware replay this records `offline_ready` but not full
`tooling_ready`, and returns nonzero. It can authorize preparation of a bounded
tool-calibration replay, but cannot authorize a hunt. Missing dependencies,
zero tests, skips, failures, stale hashes, or mismatched calibration block
readiness. An expected-invalid control passing its expectation does not mean
that the specimen itself is legal.

## Bounded Full-Emulator Replay

`prepare_replay.py` produces an isolated ROM copy, checkpoint copy, pinned
controller and a generated `run.lua`. A plan must identify the game/revision,
ROM and checkpoint SHA256, and checkpoint's original ROM SHA256. Cross-ROM
checkpoint reuse is explicitly recorded for A/B regression work, never hidden.
Plans contain ordered button pulses (`frame`, `button`, `hold`), exact capture
frame, before/after party counts, expected REG_IME and two to eight repetitions.
Captures are bounded to at most 3600 frames each; no search-until-shiny loop.

```powershell
python tools/prepare_replay.py prepare --plan artifacts/replay_plan.json --rom artifacts/patched.gba --checkpoint artifacts/before.ss0 --runtime artifacts/legality_runtime --tooling-ready artifacts/offline_readiness.json --output-dir artifacts/replay_session
```

Open the generated `test.gba` in mGBA 0.10+, then load `run.lua` in its Scripting
console. This initial GUI bootstrap remains manual. Subsequent inputs, repeated
checkpoint loads and captures are automatic in emulated frames, independent
of Windows game-key timing. The driver verifies loaded game code, ROM size and
CRC32, asserts party counts/interrupt state, and releases inputs/callbacks on
completion or failure. It does not write RNG or Pokemon memory.

```powershell
python tools/prepare_replay.py inspect --session artifacts/replay_session --runtime artifacts/legality_runtime --expectations artifacts/golden.json --output artifacts/replay_inspection.json
python tools/tooling_doctor.py --runtime artifacts/legality_runtime --fixtures artifacts/calibration.json --emulator-pin artifacts/emulator_pin.json --replay-session artifacts/replay_session --expectations artifacts/golden.json --output artifacts/tooling_ready.json
```

Full readiness requires identical repeat outputs, independent Method 1
correlation, completed legal Core verdicts, and an exact known-answer match.
The separate golden JSON has `schema_version: 1`, the fixture's `rom_sha256`,
`checkpoint_sha256`, `capture_frame`, and a `party` list with each slot's
`slot`, internal `species`, and exact 100-byte `sha256`. Repeatedly capturing
the wrong but legal Pokemon cannot satisfy this gate. Golden expectations
are reviewed reference data, never automatically rewritten to make tests pass.
Changing the driver requires repeating its hardware calibration. This tests
the replay tools, not every game profile or all supported generation paths.

## Offline Reconstruction And CI

`tools/tooling_sources.json` declares the complete shared source snapshot.
Fingerprinting does not require Git or pick up ignored personal probes.
Missing files, duplicate entries and paths escaping the source root fail.

```powershell
python tools/reproduce_tooling.py --output-dir artifacts/fresh_rebuild --wheelhouse artifacts/tooling_v1_wheelhouse --pkhex "PATH/TO/PKHeX.exe" --pwsh "PATH/TO/pwsh.exe" --emulator "PATH/TO/mGBA.exe" --fixtures artifacts/calibration.json --replay-session artifacts/replay_session --expectations artifacts/golden.json
```

This creates a new source directory without `.git` or `.vendor`, a new Python
venv, and a new legality adapter compiled from source. Python environment
injections and pip configuration are removed; dependencies install with
`--no-index --no-cache-dir --require-hashes` from copied, verified wheels.
The explicit Python, PowerShell, PKHeX bundle and emulator prerequisites are
recorded rather than discovered through hidden machine-specific paths.

Private inputs and historical replay captures are copied into the new folder
and checked using the freshly built engine. `reproduction.json` records each
step and its logs. This proves reconstruction in a fresh workspace on the
same machine, not a new-machine OS test or a newly executed hardware replay.
The copied historical `run.lua` remains hashed evidence; it is not executed.
The PowerShell executable is an explicitly supplied external prerequisite.

`python tools/run_tooling_tests.py` runs synthetic tests without private assets
and fails on skips. The GitHub Actions workflow runs that command on Windows
with immutable action revisions and hash-locked Python dependencies. It does
not load/upload ROMs, saves, PKHeX binaries or private integration fixtures.

## Freeze Policy

The command interfaces, version-1 report schemas and source manifest form
Tooling v1. Add new game/encounter fixtures as data, not copies of the harness.
Rerunning validation after a source change is verification, not a tooling
upgrade. Change the foundation only for a demonstrated defect, unsupported
requirement or deliberate dependency migration. Never silently relax gates.
CI completion is separate from local results; a workflow merely being added
does not mean a hosted run has executed.

## Saved Starter Acceptance

```powershell
python tools/validate_saved_starter.py --game sapphire --starter torchic --before artifacts/before.sav --after artifacts/after.sav --expect shiny --runtime artifacts/legality_runtime --output-dir artifacts/saved_case
```

The new evidence directory preserves both input saves and every occupied party
member before validation. Separate gates require observed saved delivery,
expected starter, expected shiny/non-shiny result, Method 1 correlation and
full legality. Tool failures remain distinct from failed game cases. A passing
case is still `signoff_eligible: false`: complete release coverage, build/ROM
provenance, odds and performance are separate requirements.

The old window-automation harness (`starter_odds_audit.py`, `starter_capture.py`,
`gui_harness.py`, the GUI `pkhex_check.py` and related probes) has been removed.
Generation code is now checked directly with the CPU harness (`tools/gen3_cpu.py`,
`tools/cpu_sweep.py`); real gameplay checks use saved games with
`extract_gen3_party_from_save.py` and the headless PKHeX checker.

## Baseline Limits

This removes the need to redesign validation for each starter game, not the
need to add verified case data. Method H can reuse input control, raw capture,
Core checking, provenance and reporting, but needs encounter-specific models
and expectations. Full hardware timing, audio, final save delivery, exact odds
and all caller paths are not inferred from hook unit tests or one replay.

No engineering baseline can honestly promise zero future maintenance. Engine
updates, new platforms and newly supported mechanics require explicit
revalidation. They must never silently weaken existing gates.
