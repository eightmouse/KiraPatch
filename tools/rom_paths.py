"""Find clean ROMs in .roms/ by checksum, so file names don't matter."""
import zlib
from functools import lru_cache
from pathlib import Path

ROMS = Path(__file__).resolve().parents[1] / '.roms'

# The verified revision of each game, by the names the check tools use.
VERIFIED = {
    'Fire Red': 0xDD88761C,     # FireRed rev 0
    'Leaf Green': 0xDAFFECEC,   # LeafGreen rev 1
    'Ruby': 0xAEAC73E6,         # Ruby rev 2
    'Sapphire': 0x9CC4410E,     # Sapphire rev 2
    'Emerald': 0x1F1C08FB,
}


@lru_cache(maxsize=None)
def _by_crc() -> dict[int, Path]:
    found = {}
    for path in sorted(ROMS.glob('*')):
        if path.is_file() and path.suffix.lower() in ('.gba', '.rom'):
            found.setdefault(zlib.crc32(path.read_bytes()) & 0xFFFFFFFF, path)
    return found


def find_rom(game: str | int) -> Path:
    """Path of a clean ROM in .roms/: a game name from VERIFIED, or a CRC32."""
    crc = VERIFIED[game] if isinstance(game, str) else game
    try:
        return _by_crc()[crc]
    except KeyError:
        raise SystemExit(f'no ROM with CRC {crc:08X} in {ROMS}') from None
