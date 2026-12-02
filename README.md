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
> I am now reworking how the patch hooks into the game so it is simpler, covers every encounter type the same way, and does not freeze at low odds. See [What's Next](#whats-next).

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
- `auto`, `canonical`, `reroll`: the reroll method above. Use these.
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

These are results under current PKHeX checks, not a guarantee against every future check. The next version is built to close that gap. See [What's Next](#whats-next).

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
- `--mode {auto,canonical,reroll,native,legacy}`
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

## What's Next
The next version is a rework of how KiraPatch hooks into the game. The goal is shinies that **can't be distinguished from vanilla**: every Pokemon the patch produces is one an unpatched game could have produced on its own, just on a later roll.

Planned changes:
- **One hook per encounter family** instead of a separate hook for each caller. Method 1 (starters, gifts, statics, legendaries) gets one hook, wild encounters (Method H) get another.
- **Wild encounters reroll the full encounter**, not just the personality value, so the whole sequence looks exactly like vanilla.
- **No freezes at any setting.** Every reroll loop has a hard limit and falls back to a normal Pokemon. Low odds only cost a short pause, which will be measured and published per encounter type.
- **Much lower odds.** Method 1 could go close to guaranteed shinies. Wild encounters should reach `1/4` or `1/2`.
- **Proper verification.** Every hook is tested directly against the unpatched game across hundreds of thousands of RNG seeds, with a small set of real gameplay runs on top.

Eggs come after that.

## Development
Validation tooling (headless PKHeX checks, save extraction, emulator replay) is documented in [Tooling v1](docs/TOOLING_BASELINE.md) and [Method 1 validation](docs/METHOD1_VALIDATION.md). These are development tools only and are not part of the patcher.

## License
Distributed under the MIT License. See `LICENSE` for more information.
