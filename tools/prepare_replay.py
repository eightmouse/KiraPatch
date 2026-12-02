"""Prepare/inspect an isolated, hash-bound mGBA replay. Never searches for shinies."""
from __future__ import annotations

import argparse
import binascii
import hashlib
import json
from pathlib import Path
import subprocess

from extract_gen3_party_from_state import PARTY_LAYOUTS
from extract_gen3_party_from_save import describe_mon
from pkhex_headless import check_bytes
from tooling_status import require_ready
from tooling_assets import verify_emulator

ROOT = Path(__file__).resolve().parents[1]
CONTROLLER = ROOT / 'tools' / 'mgba_replay.lua'
CODES = {'ruby': 'AXVE', 'sapphire': 'AXPE', 'emerald': 'BPEE', 'firered': 'BPRE', 'leafgreen': 'BPGE'}
BUTTONS = {name: 1 << index for index, name in enumerate(('A', 'B', 'SELECT', 'START', 'RIGHT', 'LEFT', 'UP', 'DOWN', 'R', 'L'))}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def lua(value) -> str:
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        if any(ord(c) < 32 for c in value):
            raise ValueError('Control characters are not permitted in replay paths or identifiers.')
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return '{' + ','.join(lua(v) for v in value) + '}'
    if isinstance(value, dict):
        return '{' + ','.join('[' + lua(k) + ']=' + lua(v) for k, v in value.items()) + '}'
    raise ValueError('Unsupported replay configuration value.')


def validate_plan(plan: dict) -> dict:
    if not isinstance(plan, dict) or plan.get('schema_version') != 1 or plan.get('game') not in CODES:
        raise ValueError('Unsupported replay plan schema/game.')
    for field, minimum, maximum in (('capture_frame', 1, 3600), ('repetitions', 2, 8),
                                     ('before_count', 0, 6), ('after_count', 1, 6), ('expected_ime', 0, 1), ('revision', 0, 255)):
        if type(plan.get(field)) is not int or not minimum <= plan[field] <= maximum:
            raise ValueError(f'Invalid bounded replay field: {field}')
    for key in ('rom_sha256', 'checkpoint_sha256', 'checkpoint_origin_rom_sha256'):
        value = plan.get(key)
        if not isinstance(value, str) or len(value) != 64 or any(c not in '0123456789abcdef' for c in value):
            raise ValueError(f'Explicit SHA256 is required: {key}')
    inputs = plan.get('inputs')
    if not isinstance(inputs, list) or not 1 <= len(inputs) <= 128:
        raise ValueError('Replay requires a bounded list of inputs.')
    previous_end = -1
    for event in inputs:
        if not isinstance(event, dict):
            raise ValueError('Each replay input must be an object.')
        if event.get('button') not in BUTTONS or type(event.get('frame')) is not int or type(event.get('hold')) is not int:
            raise ValueError('Invalid replay input.')
        if not 1 <= event['hold'] <= 120 or event['frame'] < 0 or event['frame'] < previous_end:
            raise ValueError('Inputs must be ordered, non-overlapping, and bounded.')
        previous_end = event['frame'] + event['hold']
        if previous_end >= plan['capture_frame']:
            raise ValueError('All inputs must finish before capture.')
    return plan


def prepare(plan_path: Path, rom_path: Path, checkpoint_path: Path, output: Path, certificate: Path, runtime: Path) -> dict:
    readiness = require_ready(certificate, runtime, for_calibration=True)
    plan = validate_plan(json.loads(plan_path.read_text(encoding='utf-8')))
    rom, checkpoint = rom_path.read_bytes(), checkpoint_path.read_bytes()
    if sha(rom) != plan['rom_sha256'] or sha(checkpoint) != plan['checkpoint_sha256']:
        raise ValueError('Replay ROM/checkpoint hashes do not match the plan.')
    code = CODES[plan['game']]
    if len(rom) < 0xC0 or rom[0xAC:0xB0] != code.encode('ascii') or rom[0xBC] != plan['revision']:
        raise ValueError('ROM game code or revision does not match the profile.')
    layout = PARTY_LAYOUTS[code]
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    (output / 'test.gba').write_bytes(rom)
    (output / 'checkpoint.ss0').write_bytes(checkpoint)
    controller = CONTROLLER.read_bytes()
    (output / 'controller.lua').write_bytes(controller)
    config = {'game_code': 'AGB-' + code, 'rom_size': len(rom), 'rom_crc32': binascii.crc32(rom) & 0xFFFFFFFF,
              'checkpoint': (output / 'checkpoint.ss0').as_posix(), 'output': output.as_posix(),
              'party': layout['party'], 'count': layout['count'],
              **{k: plan[k] for k in ('before_count', 'after_count', 'capture_frame', 'repetitions', 'expected_ime')},
              'inputs': [dict(frame=e['frame'], hold=e['hold'], mask=BUTTONS[e['button']]) for e in plan['inputs']]}
    runner = ('local run = dofile(' + lua((output / 'controller.lua').as_posix()) + ')\nrun(' + lua(config) + ')\n').encode('utf-8')
    (output / 'run.lua').write_bytes(runner)
    manifest = {'schema_version': 1, 'scope': 'bounded_replay_not_saved_delivery', 'plan': plan,
                'rom_crc32': f'0x{config["rom_crc32"]:08X}',
                'files': {'test.gba': sha(rom), 'checkpoint.ss0': sha(checkpoint),
                          'controller.lua': sha(controller), 'run.lua': sha(runner)},
                'cross_rom_checkpoint': plan['rom_sha256'] != plan['checkpoint_origin_rom_sha256'],
                'emulator': readiness['emulator'],
                'signoff_eligible': False}
    (output / 'session.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    return manifest


def inspect(session: Path, runtime: Path, expectations: Path | None = None) -> dict:
    manifest = json.loads((session / 'session.json').read_text(encoding='utf-8'))
    if not isinstance(manifest, dict) or manifest.get('schema_version') != 1:
        raise ValueError('Unsupported session schema.')
    plan = validate_plan(manifest['plan'])
    verify_emulator(manifest.get('emulator'))
    files = manifest['files']
    if set(files) != {'test.gba', 'checkpoint.ss0', 'controller.lua', 'run.lua'}:
        raise ValueError('Unexpected session file manifest.')
    for name, expected in files.items():
        if sha((session / name).read_bytes()) != expected:
            raise ValueError(f'Replay session file changed: {name}')
    if sha(CONTROLLER.read_bytes()) != files['controller.lua']:
        raise ValueError('Replay driver changed; hardware calibration must be repeated.')
    capture = json.loads((session / 'capture.json').read_text(encoding='utf-8'))
    if not isinstance(capture, dict) or capture.get('schema_version') != 1 or capture.get('status') != 'captured':
        raise ValueError('Replay did not complete successfully.')
    if any(capture.get(k) != expected for k, expected in (
        ('rom_crc32', manifest['rom_crc32']), ('repetitions', plan['repetitions']),
        ('party_count', plan['after_count']), ('capture_frame', plan['capture_frame']), ('ime_after', plan['expected_ime']))):
        raise ValueError('Capture metadata does not match the prepared replay.')
    expected_party = None
    if expectations is not None:
        golden = json.loads(expectations.read_text(encoding='utf-8'))
        if not isinstance(golden, dict) or golden.get('schema_version') != 1:
            raise ValueError('Unsupported known-answer schema.')
        for key in ('rom_sha256', 'checkpoint_sha256', 'capture_frame'):
            if golden.get(key) != plan[key]:
                raise ValueError(f'Known answer belongs to a different replay: {key}')
        expected_party = golden.get('party')
        if not isinstance(expected_party, list) or len(expected_party) != plan['after_count']:
            raise ValueError('Known answer must identify every captured party slot.')
        for slot, entry in enumerate(expected_party, 1):
            if not isinstance(entry, dict) or entry.get('slot') != slot or type(entry.get('species')) is not int:
                raise ValueError('Invalid known-answer party entry.')
            value = entry.get('sha256')
            if not isinstance(value, str) or len(value) != 64 or any(c not in '0123456789abcdef' for c in value):
                raise ValueError('Each known answer requires an exact party-byte hash.')
    outputs, rows = [], []
    for index in range(1, plan['repetitions'] + 1):
        mons = [(session / f'replay_{index:02d}_party_{slot:02d}.pk3').read_bytes() for slot in range(1, plan['after_count'] + 1)]
        if any(len(mon) != 100 for mon in mons):
            raise ValueError('Captured party member is truncated.')
        outputs.append(b''.join(mons))
        descriptions = [describe_mon(mon, slot, 0) for slot, mon in enumerate(mons, 1)]
        for description in descriptions:
            description.pop('save_offset')
            description['party_address'] = f'0x{PARTY_LAYOUTS[CODES[plan["game"]]]["party"] + (description["slot"] - 1) * 100:08X}'
        rows.append({'replay': index, 'party': descriptions,
                     'legality': check_bytes(mons, plan['game'], runtime)})
        if rows[-1]['legality']['status'] == 'error':
            raise RuntimeError('Replay legality analysis did not complete.')
    golden_match = expected_party is not None and all(
        all(mon['sha256'] == expected['sha256'] and mon['species'] == expected['species']
            for mon, expected in zip(row['party'], expected_party)) for row in rows)
    return {'schema_version': 1, 'scope': 'bounded_replay_not_saved_delivery', 'signoff_eligible': False,
            'golden_checked': expected_party is not None, 'golden_match': golden_match,
            'expectations_sha256': sha(expectations.read_bytes()) if expectations is not None else None,
            'byte_identical': all(raw == outputs[0] for raw in outputs), 'replays': rows,
            'all_legal': all(row['legality']['status'] == 'legal' for row in rows),
            'all_method1': all(mon['method1_status'] == 'matched' for row in rows for mon in row['party'])}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    setup = sub.add_parser('prepare')
    for name in ('plan', 'rom', 'checkpoint', 'output-dir', 'tooling-ready', 'runtime'):
        setup.add_argument('--' + name, type=Path, required=True)
    check = sub.add_parser('inspect')
    check.add_argument('--session', type=Path, required=True)
    check.add_argument('--runtime', type=Path, required=True)
    check.add_argument('--output', type=Path, required=True)
    check.add_argument('--expectations', type=Path, help='Exact known-answer file for tooling calibration')
    args = parser.parse_args()
    try:
        if args.command == 'prepare':
            result = prepare(args.plan, args.rom, args.checkpoint, args.output_dir, args.tooling_ready, args.runtime)
        else:
            if args.output.exists():
                raise ValueError('Refusing to overwrite replay inspection evidence.')
            result = inspect(args.session, args.runtime, args.expectations)
            args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(result, indent=2))
        passed = args.command == 'prepare' or (all(result[k] for k in ('byte_identical', 'all_legal', 'all_method1'))
                                                and (args.expectations is None or result['golden_match']))
        return 0 if passed else 1
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as error:
        print(json.dumps({'status': 'error', 'error': str(error), 'signoff_eligible': False}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
