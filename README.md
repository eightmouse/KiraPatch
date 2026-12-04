![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)
![Python](https://img.shields.io/badge/python-3.10+-blue.svg)
![Target](https://img.shields.io/badge/Target-GBA-orange)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey)
[![Support me on Ko-fi](https://img.shields.io/badge/Support%20Me-Ko--fi-F16061?logo=ko-fi&logoColor=white)](https://ko-fi.com/eightmouse)

# KiraPatch

Higher shiny odds for Gen 3 Pokemon games, with real shinies that match what the game itself can produce.

> [!NOTE]
> **3.1.2** fixes wild shiny odds coming out lower than the setting when encounters are close together (worst at rare odds). Re-patch from your clean ROM. Measured on a real emulator from a real Emerald save: 1/512 gives 1 in 515.
>
> **3.1.1** makes shinies even harder to tell apart from the unpatched game (daycare eggs no longer come in streaks, outbreak and wild shinies line up with the game's own rolls and timing) and removes the old threshold mode. See [What's New](#whats-new-in-310).
>
> **3.1.0** fixed wild shiny odds (in 3.0.0 they were lower than the setting and came in streaks) and now covers every way the games create a Pokemon: mass outbreaks, Feebas, Tanoby Unown and daycare eggs too. Coming from 3.0.0? Re-patch from your clean ROM; see [What's New in 3.1.0](#whats-new-in-310).

## Disclaimer
KiraPatch is for educational and archival use.

Use it only with ROMs you legally own and dump yourself. Patch clean ROMs only.

## What Is It?
KiraPatch is a patcher for Generation 3 Pokemon games (FireRed, LeafGreen, Ruby, Sapphire, Emerald) that raises the shiny odds while keeping everything the game generates exactly as the game would generate it.

It covers:
- shiny starters
- shiny gifts, statics and legendaries
- shiny wild encounters (grass, surfing, fishing, Rock Smash, Sweet Scent)

## How Does It Work?
Most shiny patches just change the shiny check, so a Pokemon *looks* shiny while its data doesn't add up. Save editors like PKHeX flag those.

KiraPatch works differently. When the game is about to create a Pokemon, KiraPatch looks ahead in the game's own random number sequence for the next roll that gives a shiny, then lets the game create the Pokemon from that point exactly as it normally would. The number of rolls it may look ahead is what sets your odds. If none of them is shiny, you get the Pokemon the game would have given you anyway.

So every Pokemon KiraPatch produces is one the unpatched game could have produced on its own, just a few rolls later:
- **Starters, gifts, statics and legendaries** come out as normal Method 1 Pokemon.
- **Wild encounters** reroll the whole encounter (slot, level, nature, personality), so species, level and nature all line up the way the game would do it. Repels still block exactly what they normally block.
- **Emerald lead abilities** (Synchronize, Cute Charm, Static, Magnet Pull, Keen Eye, Intimidate, Hustle, Vital Spirit, Pressure) work as normal. For those cases KiraPatch runs the game's own code.
- **Nothing is overwritten.** The new code lives in the empty space at the end of the ROM, and the original ROM file is never changed.

## Are They Real? Are They Legal?
Yes, they're real shinies: if the game shows a Pokemon as shiny, PKHeX and other save editors see it as shiny too.

On legality, here is what has been tested:

| Test | Result |
|---|---|
| Over a million generated Pokemon across all five games, compared with the unpatched game | Every one matches what the unpatched game produces from the corresponding random state |
| Real playthroughs on FireRed, LeafGreen, Ruby and Emerald, checked with PKHeX (including 26.10.18) | Every shiny starter and wild Pokemon legal |
| Wild Pokemon caught on unpatched FireRed, Sapphire and Emerald | Same mix of PID types (Method 1/2/4) as the patched games |
| Wild shiny rate on a real emulator (mGBA), FireRed, Ruby and Emerald | Matches the setting: about 50% at 1/2, about 1 in 64 at 1/64; from a real Emerald save, 1 in 515 at 1/512 |
| Shiny outbreak Pokemon, Feebas and Tanoby Unown, checked with PKHeX | All legal |

One known difference: the bytes after a nickname's end marker are leftover stack contents. They vary in the unpatched game too, and can differ after patching. Everything else matches.

Full method and numbers: [Method 1 validation](docs/METHOD1_VALIDATION.md) and [wild encounter validation](docs/METHOD_H_VALIDATION.md).

## Which Odds Should I Pick?
Any odds from `1/1` to `1/8192` (the base game) work, without freezes.

| Odds | What to expect |
|---|---|
| `1/256` to `1/64` | A proper hunt that feels rewarding. No noticeable cost. |
| `1/32` to `1/8` | Lots of shinies. Wild encounters take a few extra frames during the battle transition. |
| `1/4` to `1/1` | Shiny almost every time. Wild battles can pause for up to about a second or two before they start. |

In Emerald, a Cute Charm, Static, Magnet Pull, Keen Eye or Intimidate lead (or an active repel, or the Safari Zone) takes the exact path through the game's own code. That's about a quarter of a second per wild encounter at `1/64`, and noticeably longer at very low odds.

## What's New in 3.1.0
**3.1.2:** wild shiny odds now hold even when encounters come close together (3.1.1 searched the same nearby stretch of random numbers again and again, which lowered the rate, most at rare odds). Notes: [RELEASE_NOTES_3.1.2.md](docs/RELEASE_NOTES_3.1.2.md).

**3.1.1:** daycare eggs no longer come in streaks when picked up close together; outbreak shinies always follow a passing "outbreak" roll, as in the unpatched game; wild shinies come from a short, realistic distance ahead in the game's random numbers (an Emerald RNG expert can't date them to an implausible play time); the old threshold mode is gone. A shiny daycare egg hatched in a real FireRed playthrough checks out legal in PKHeX 26.12.2. Notes: [RELEASE_NOTES_3.1.1.md](docs/RELEASE_NOTES_3.1.1.md).

- **Fixed: wild shiny odds.** In 3.0.0 they were lower than the setting you picked and came in streaks with long dry spells. Two causes: encounters close together searched mostly the same stretch of the game's random numbers, and the game's once-a-frame interrupt could spoil a shiny the patch had found. Both are fixed and measured on a real emulator: 1/2 gives about 50% and 1/64 about 1 in 64 in FireRed, Ruby and Emerald. Shinies from 3.0.0 were always legal, and starters, gifts and legendaries were never affected.
- **Mass outbreaks** (Ruby/Sapphire/Emerald, the TV outbreaks like Seedot and Skitty), with ability leads and repels.
- **Feebas** on Route 119 (Ruby/Sapphire/Emerald), with any lead. How often you hook Feebas versus Carvanha is unchanged.
- **Unown in the Tanoby Ruins** (FireRed/LeafGreen), every letter in every chamber.
- **Daycare eggs** in all five games, Emerald's Everstone breeding included. The egg's shininess is decided when you take it from the Day Care Man (in Emerald, when the egg appears), and it hatches shiny.
- **Patcher window:** a "Report a bug" link that opens a pre-filled GitHub issue, a clear message for ROMs that are already patched, and fixes for the stuck drop highlight, Escape in the odds box and a rare stuck "Patching…".

Every way the five games create a Pokemon is now covered: starters, gifts, legendaries, roamers, gift and daycare eggs, and wild encounters (grass, surfing, fishing, Rock Smash, Safari, outbreaks, Feebas, Tanoby Unown).

Full notes: [RELEASE_NOTES_3.1.0.md](docs/RELEASE_NOTES_3.1.0.md).

## How Do I Patch The ROM?
### Standalone Windows EXE
Download `KiraPatch.exe` from the Releases section on the right. It opens a window where you can:
- drag and drop (or browse for) your `.gba` files; each one is checked as a clean, supported ROM
- pick your odds with the slider, or type any value
- patch: a new file is saved next to the original

There's a light and dark theme switch in the top right.

### CLI
```bash
python shiny_patcher.py "Pokemon Emerald.gba" --odds 64
```

### Guided mode
```bash
python shiny_patcher.py --guided
```
Running it with no ROM path also starts guided mode.

### Arguments
- `input_rom`: source `.gba` ROM path
- `--odds N`: shiny rate as `1 in N`, from `1` to `8192`
- `--mode`: `auto` (default). `pidloop`, `canonical` and `reroll` are other names for it. The old `legacy`/`native` threshold mode has been removed: it only changed the game's own shiny check, so its extra "shinies" looked shiny only inside that ROM, while PKHeX, other games and save editors saw normal Pokemon.
- `--output PATH`: optional output ROM path (default `<input_stem>.shiny_1inN.gba`)
- `--overwrite-output`: allow replacing an existing output file
- `--guided`: interactive wizard
- `--folder PATH`: folder to scan in guided mode

### Supported ROMs
ROMs are identified by CRC32 before patching. If a ROM isn't a known clean match, patching is refused.

| Game | Revision | CRC32 |
|---|---|---|
| Pokemon FireRed Version (USA) | Rev 0 | `0xDD88761C` |
| Pokemon LeafGreen Version (USA, Europe) | Rev 1 | `0xDAFFECEC` |
| Pokemon Ruby Version (USA, Europe) | Rev 2 | `0xAEAC73E6` |
| Pokemon Sapphire Version (USA, Europe) | Rev 2 | `0x9CC4410E` |
| Pokemon Emerald Version (USA, Europe) | Rev 0 | `0x1F1C08FB` |

These revisions are recognised but not supported yet, because they haven't been verified with the new engine: FireRed (USA, Europe) Rev 1 `0x84EE4776`, LeafGreen (USA) Rev 0 `0xD69C96CC`, Ruby Rev 0 `0xF0815EE7` and Rev 1 `0x61641576`, Sapphire Rev 0 `0x554DEDC4` and (Europe) Rev 1 `0xBAFEDAE5`.

## Upgrading from 3.0.0
- Re-patch from your clean ROM (not your 3.0.0-patched one, which KiraPatch refuses anyway). Saves carry over.
- Nothing you caught with 3.0.0 needs fixing: its shinies are legal; only the odds were off.

## Upgrading from 2.0.0
- The patching engine is new. `auto` (the default) now uses it, and the old `canonical`/`reroll` names point to it too.
- Re-patch from your clean ROM. Don't patch an already-patched ROM, which KiraPatch refuses anyway.
- Saves carry over: patching only changes how new Pokemon are generated.
- The old 1/32 floor and the freezes are gone; see [Which Odds Should I Pick?](#which-odds-should-i-pick)

## Development
Validation tooling is development-only and not part of the patcher:
- `tools/gen3_cpu.py` and `tools/cpu_sweep.py` run the game's own Pokemon generation code on a CPU emulator across many RNG seeds and compare patched results with the unpatched game.
- `tools/extract_gen3_party_from_save.py`, `tools/extract_gen3_boxes_from_save.py` and `tools/pkhex_headless.py` read the party and PC boxes from a real save and check them with PKHeX.Core.
- `tools/mgba_wild_check.py` measures the wild shiny rate on a real emulator (mGBA), with real interrupts and encounters back to back.
- `tools/check_gift_eggs.py`, `check_roamers.py`, `check_outbreaks.py`, `check_feebas.py`, `check_unown.py` and `check_daycare_eggs.py` run those cases patched and unpatched and check the shiny results with PKHeX.Core.

See [Method 1 validation](docs/METHOD1_VALIDATION.md), [wild encounter validation](docs/METHOD_H_VALIDATION.md) and [Tooling v1](docs/TOOLING_BASELINE.md).

To run or build the window: `python -m pip install -r requirements-gui.txt`, then `python kira_patch_gui.py` or `build_standalone.bat`.

## License
Distributed under the MIT License. See `LICENSE` for more information.
