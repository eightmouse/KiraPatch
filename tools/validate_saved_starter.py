"""Validate one saved starter case. A passing case is never whole-release signoff."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from extract_gen3_party_from_save import build_report, LAYOUTS
from extract_gen3_party_from_state import STARTER_SPECIES_IDS
from pkhex_headless import check_bytes

STARTERS = {
    'ruby': ('TREECKO', 'TORCHIC', 'MUDKIP'),
    'sapphire': ('TREECKO', 'TORCHIC', 'MUDKIP'),
    'emerald': ('TREECKO', 'TORCHIC', 'MUDKIP'),
    'firered': ('BULBASAUR', 'CHARMANDER', 'SQUIRTLE'),
    'leafgreen': ('BULBASAUR', 'CHARMANDER', 'SQUIRTLE'),
}


def validate(before: bytes, after: bytes, game: str, starter: str, expect_shiny: bool,
             runtime: Path, output: Path, timeout: float = 30) -> dict:
    if game not in STARTERS or starter not in STARTERS[game]:
        raise ValueError('Starter does not belong to the requested game profile.')
    output.mkdir(parents=True, exist_ok=False)
    # Preserve the full input snapshots before parsing or calling an external tool.
    (output / 'before.sav').write_bytes(before)
    (output / 'after.sav').write_bytes(after)
    result = {'schema_version': 1, 'scope': 'single_saved_starter_case', 'game': game,
              'starter': starter, 'expected_shiny': expect_shiny,
              'input_hashes': {'before': hashlib.sha256(before).hexdigest(), 'after': hashlib.sha256(after).hexdigest()},
              'status': 'error', 'case_passed': False, 'signoff_eligible': False,
              'gates': {}, 'error': None}
    try:
        evidence, party = build_report(after, game, baseline=before)
        result['extraction'] = evidence
        for slot, mon in enumerate(party.mons, 1):
            (output / f'party_{slot:02d}.pk3').write_bytes(mon)
        descriptions = evidence['party']
        gates = result['gates']
        gates['saved_delivery'] = evidence['starter_delivery_observed'] is True
        gates['expected_starter'] = len(descriptions) == 1 and descriptions[0]['species'] == STARTER_SPECIES_IDS[starter]
        gates['method1'] = len(descriptions) == 1 and descriptions[0]['method1_status'] == 'matched'
        gates['expected_shiny'] = len(descriptions) == 1 and descriptions[0]['is_shiny'] is expect_shiny
        if party.mons:
            legality = check_bytes(party.mons, game, runtime, timeout)
            result['legality'] = legality
            gates['full_legality'] = legality['status'] == 'legal'
            if legality['status'] == 'error':
                raise RuntimeError('PKHeX did not complete all analyses.')
        else:
            gates['full_legality'] = False
        result['case_passed'] = all(gates.values())
        result['status'] = 'passed' if result['case_passed'] else 'failed'
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as error:
        result['error'] = str(error)
    (output / 'validation.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', choices=tuple(LAYOUTS), required=True)
    parser.add_argument('--starter', type=str.upper, required=True, choices=tuple(STARTER_SPECIES_IDS))
    parser.add_argument('--before', type=Path, required=True)
    parser.add_argument('--after', type=Path, required=True)
    parser.add_argument('--runtime', type=Path, required=True)
    parser.add_argument('--expect', choices=('shiny', 'non-shiny'), required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--timeout', type=float, default=30)
    args = parser.parse_args()
    try:
        result = validate(args.before.read_bytes(), args.after.read_bytes(), args.game, args.starter,
                          args.expect == 'shiny', args.runtime, args.output_dir, args.timeout)
        print(json.dumps(result, indent=2))
        return 0 if result['case_passed'] else 2 if result['status'] == 'error' else 1
    except (OSError, ValueError) as error:
        print(json.dumps({'schema_version': 1, 'status': 'error', 'case_passed': False, 'error': str(error)}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
