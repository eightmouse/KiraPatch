![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)
![Python](https://img.shields.io/badge/python-3.8+-blue.svg)
![Target](https://img.shields.io/badge/Target-GBA-orange)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey)
[![Support me on Ko-fi](https://img.shields.io/badge/Support%20Me-Ko--fi-F16061?logo=ko-fi&logoColor=white)](https://ko-fi.com/eightmouse)

# KiraPatch

Higher shiny odds for Gen 3 Pokemon games, with real shinies instead of visual-only ones.

> [!IMPORTANT]
> **Current status:** the public `2.0.0` build works, but it still has rough edges depending on the game and encounter type: possible lag, freezes at aggressive odds, and shinies that are not always as clean as I want.
>
> For `2.0.0`, stick to `1/128` or `1/256`. Anything at `1/32` or below can freeze.
>
> The next version is close. Starters, gifts, statics, legendaries and wild encounters are done for all five games, with odds all the way down to `1/1` and no freezes, and every shiny checked so far is legal in PKHeX. What's left is release prep. See [Next Version Progress](#next-version-progress).

## Disclaimer
KiraPatch is for educational and archival use.

Use it only with ROMs you legally own and dump yourself. Patch clean ROMs only.

## What Is It?
KiraPatch is a patcher for Generation 3 Pokemon GBA games that raises shiny odds while keeping the game on its normal data-writing path.

Supported games:
- FireRed
- LeafGreen
- Ruby
- Sapphire
- Emerald

Supported clean USA/EU revisions are detected by CRC32 before patching. If the ROM is not a known clean match, patching is refused.

## Who Is It For?
Players who want higher shiny odds across normal gameplay without fake, visual-only shinies. Things like:
- shiny starters
- shiny gifts, statics and legendaries
- shiny wild encounters
- no Bad Eggs from broken writes
- no PKHeX legality errors caused by a visual-only threshold hack

## How Does It Work?
A lot of shiny patches just change the shiny check threshold. That makes Pokemon *look* shiny, but the Pokemon data does not match what the game could really produce, so save editors like PKHeX flag them.

KiraPatch does something different. When the game generates a Pokemon, KiraPatch lets it roll again, using the game's own random number generator, a set number of times. If one of those rolls is shiny, that is the Pokemon you get. If none are, you get a normal Pokemon. The number of rolls is what sets your odds.

Each roll is a normal roll the game could have made on its own. The Pokemon is then stored through the game's normal write path, so checksums stay valid and there are no Bad Eggs.

Gen 3 has two main ways of generating Pokemon, and they matter for legality:
- **Method 1**: starters, gifts, statics and legendaries.
- **Method H**: wild encounters. The game picks a nature first, then rolls personality values until one matches.

Modes:
- `auto`, `canonical`, `reroll`: the reroll method above, as shipped in `2.0.0`. Use these for now.
- `pidloop`: the next-version hook. Covers starters, gifts, statics, legendaries and wild encounters in all five games. It becomes the default in the next release.
- `native`, `legacy`: older threshold-style patches. Not recommended if legality matters.

## Are They Real Shinies?
Yes. In `auto`, `canonical` or `reroll`, if the game shows a Pokemon as shiny, PKHeX and other save editors see it as shiny too.

## Are They Legal?
That is the whole point of the reroll modes, but here is where `2.0.0` honestly stands:

| Encounter type | Status in `2.0.0` |
|---|---|
| Starters (Method 1) | Most tested. Clean in local PKHeX checks at `1/128` and `1/256`. |
| Gifts, statics, legendaries (Method 1) | Patched, less tested. |
| Wild encounters (Method H) | Patched, less tested. |
| Eggs | Not covered yet. |

These are results under current PKHeX checks, not a guarantee against every future check. The next version is built to close that gap. See [Next Version Progress](#next-version-progress).

## Which Odds Should I Pick?
For `2.0.0`:

| Odds | Status |
|---|---|
| `1/128`, `1/256` and rarer | Recommended |
| `1/64` | Works, still being hardened |
| `1/32` and lower | Experimental, can freeze |

Base Gen 3 odds are `1/8192`. KiraPatch can only make shinies more common, not rarer.

## How Do I Patch The ROM?
### Standalone Windows EXE
Download `KiraPatch.exe` from the Releases section on the right.

It opens a small window where you can:
- add one or more `.gba` or `.rom` files
- pick your odds
- patch (always in `auto` mode)

The next version comes with a redesigned window: drag and drop, clean ROM and revision detection, an odds slider from vanilla to always, and a light/dark theme switch.

Output files are named `<input_stem>.shiny_1inN.gba`. If that file already exists, a version suffix is added. Your original ROM is never overwritten.

### CLI
```bash
python shiny_patcher.py "Pokemon Emerald.gba" --odds 256 --mode auto
```

### Guided mode
```bash
python shiny_patcher.py --guided
```

Running it with no ROM path also starts guided mode:
```bash
python shiny_patcher.py
```

### Arguments
- `input_rom`: source `.gba` ROM path
- `--odds N`: shiny rate as `1 in N`
- `--mode {auto,canonical,reroll,pidloop,native,legacy}`
- `--output PATH`: optional output ROM path
- `--overwrite-output`: allow replacing an existing output file
- `--guided`: interactive wizard
- `--folder PATH`: folder to scan in guided mode

### Supported clean ROM CRC32 values
- `0xF0815EE7` - Pokemon Ruby Version (USA, Europe) Rev 0
- `0x61641576` - Pokemon Ruby Version (USA, Europe) Rev 1
- `0xAEAC73E6` - Pokemon Ruby Version (USA, Europe) Rev 2
- `0x554DEDC4` - Pokemon Sapphire Version (USA, Europe) Rev 0
- `0xBAFEDAE5` - Pokemon Sapphire Version (Europe) Rev 1
- `0x9CC4410E` - Pokemon Sapphire Version (USA, Europe) Rev 2
- `0xDD88761C` - Pokemon FireRed Version (USA) Rev 0
- `0x84EE4776` - Pokemon FireRed Version (USA, Europe) Rev 1
- `0xD69C96CC` - Pokemon LeafGreen Version (USA) Rev 0
- `0xDAFFECEC` - Pokemon LeafGreen Version (USA, Europe) Rev 1
- `0x1F1C08FB` - Pokemon Emerald Version (USA, Europe) Rev 0

## Next Version Progress
The next version reworks how KiraPatch hooks into the game. The goal is shinies that **can't be distinguished from vanilla**: every Pokemon the patch produces is one an unpatched game could have produced on its own, just on a later roll.

| | Status |
|---|---|
| Starters, gifts, statics, legendaries (Method 1) | Done for all five games |
| Wild encounters (Method H) | Done for all five games |
| Gameplay checks | FireRed, LeafGreen, Ruby and Emerald saves: every shiny legal in PKHeX |
| New patcher window | Done |
| Eggs | After the release |
| Stays at normal odds for now | Unown (FireRed/LeafGreen), Feebas and mass outbreaks (Ruby/Sapphire/Emerald) |

What changed for Method 1:
- **One hook for everything Method 1.** Instead of a separate hook for each caller, a single hook inside the function every Pokemon goes through.
- **No freezes at any setting.** Each attempt costs a few dozen instructions instead of around a hundred thousand, so `1/64` costs about the same as the unpatched game and even `1/1` (shiny almost every time) is fine.
- **Same timing as the game.** The search runs on a copy of the random number generator, and the rest of the Pokemon is generated at the same moment in the frame as the unpatched game would. The first gameplay test without this produced Method 4 starters that PKHeX rejected; with it they come out Method 1 and legal.
- **Nothing overwritten.** The hook lives in the free space at the end of the ROM.
- **Tested against the unpatched game.** Over a million generated Pokemon across all five games, each checked to be identical to what the unpatched game makes from a later seed, plus real gameplay saves from FireRed, LeafGreen, Ruby and Emerald checked with PKHeX: every shiny starter and wild Pokemon legal.

Wild encounters work the same way, except each reroll replays the whole encounter (slot, level, nature, personality) the way the unpatched game would on a later frame:
- **Repels** still block exactly what they would block in the unpatched game.
- **Emerald lead abilities** (Synchronize, Cute Charm, Static, Magnet Pull, Keen Eye, Intimidate, Hustle, Vital Spirit, Pressure) work as normal: the hook runs the game's own code for them.
- **Same mix of PID types as the unpatched game.** Unpatched saves from FireRed, Sapphire and Emerald show the same Method 1/2/4 spread as patched ones.

Cost: at `1/64` a wild encounter takes a few extra frames during the battle transition. In Emerald, a Cute Charm, Static, Magnet Pull, Keen Eye or Intimidate lead takes about a quarter of a second at `1/64` and noticeably longer at very low odds.

Details and numbers: [Method 1 validation](docs/METHOD1_VALIDATION.md) and [wild encounter validation](docs/METHOD_H_VALIDATION.md).

## Development
Validation tooling is development-only and not part of the patcher:
- `tools/gen3_cpu.py` and `tools/cpu_sweep.py` run the game's own Pokemon generation code on a CPU emulator across many RNG seeds and compare patched results with vanilla.
- `tools/extract_gen3_party_from_save.py`, `tools/extract_gen3_boxes_from_save.py` and `tools/pkhex_headless.py` read the party and PC boxes from a real save and check them with PKHeX.Core.

See [Method 1 validation](docs/METHOD1_VALIDATION.md), [wild encounter validation](docs/METHOD_H_VALIDATION.md) and [Tooling v1](docs/TOOLING_BASELINE.md). To run or build the new window: `python -m pip install -r requirements-gui.txt`, then `python kira_patch_gui.py` or `build_standalone.bat`.

## License
Distributed under the MIT License. See `LICENSE` for more information.
