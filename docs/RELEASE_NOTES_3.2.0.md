# KiraPatch 3.2.0

**Every known revision of FireRed, LeafGreen, Ruby, Sapphire and Emerald is now supported.** If KiraPatch refused your ROM before as "not supported yet", it works now.

## Newly supported
| Game | Revision | CRC32 |
|---|---|---|
| FireRed (USA, Europe) | Rev 1 | `0x84EE4776` |
| LeafGreen (USA) | Rev 0 | `0xD69C96CC` |
| Ruby (USA, Europe) | Rev 0 | `0xF0815EE7` |
| Ruby (USA, Europe) | Rev 1 | `0x61641576` |
| Sapphire (USA, Europe) | Rev 0 | `0x554DEDC4` |
| Sapphire (Europe) | Rev 1 | `0xBAFEDAE5` |

The revisions are small bug-fix re-releases: the code that creates Pokemon is the same, only moved around. KiraPatch finds its hook points by code pattern, so it patched all six as-is; this release is about checking that, the same way as the original revisions.

## Tested
Each revision against its own unpatched game, in the CPU harness: starters and gifts (1/64 and 1/1), wild grass (1/64 and 1/1), repel, daycare eggs, Tanoby Unown (FireRed/LeafGreen), mass outbreaks, Feebas and fishing (Ruby/Sapphire). Every result identical to the unpatched game from the committed state. Real emulator (mGBA), 1/64: FireRed Rev 1 1 in 63, Ruby Rev 0 1 in 69. PKHeX.Core 26.12.2: shiny wild and outbreak Pokemon from the new revisions all legal, no notes.

Nothing changed for the revisions that were already supported: patches for them are byte-identical to 3.1.2.
