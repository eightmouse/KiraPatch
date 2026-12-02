"""Pinned, read-only PKHeX.Core checker for raw encrypted Gen 3 party data.

No windows, icon interpretation, automatic legalization, or GUI fallback.
Exit codes: 0 legal, 1 invalid, 2 infrastructure/input error.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from extract_gen3_party_from_state import decrypt_gen3_box_data
from pkhex_bundle import extract_core

ROOT = Path(__file__).resolve().parent
SOURCES = ROOT / 'pkhex_headless'
GAMES = ('ruby', 'sapphire', 'emerald', 'firered', 'leafgreen')


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_json_output(command: list[str], timeout: float) -> dict:
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError('Timeout must be a finite positive number.')
    result = subprocess.run(command, capture_output=True, text=True, encoding='utf-8', timeout=timeout,
                            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    if result.returncode:
        raise RuntimeError(f'Headless host failed ({result.returncode}): {result.stderr[-4000:]}')
    payload = json.loads(result.stdout)
    if not isinstance(payload, dict) or payload.get('schema_version') != 1:
        raise ValueError('Unexpected headless response schema.')
    return payload


def host_command(pwsh: str, runtime: Path, mode: str) -> list[str]:
    return [pwsh, '-NoLogo', '-NoProfile', '-NonInteractive', '-File', str(SOURCES / 'host.ps1'),
            '-Mode', mode, '-Core', str(runtime / 'PKHeX.Core.dll'),
            '-Source', str(SOURCES / 'Runner.cs'), '-Assembly', str(runtime / 'KiraLegality.dll')]


def prepare(pkhex: Path, runtime: Path, pwsh: str, timeout: float = 60) -> dict:
    pwsh = shutil.which(pwsh) or str(Path(pwsh).resolve())
    if not Path(pwsh).is_file():
        raise ValueError('PowerShell executable was not found.')
    source = pkhex.read_bytes()
    core = extract_core(source)
    runtime = runtime.resolve()
    runtime.mkdir(parents=True, exist_ok=False)
    (runtime / 'PKHeX.Core.dll').write_bytes(core)
    # The pin is written last; partial builds cannot masquerade as ready runtimes.
    info = read_json_output(host_command(pwsh, runtime, 'build'), timeout)
    pin = {
        'schema_version': 1, 'engine_version': info['engine_version'],
        'source_bundle_sha256': digest(source), 'host_runtime': info['host_runtime'],
        'pwsh': str(Path(pwsh).resolve()),
        'runtime_files': {name: digest((runtime / name).read_bytes())
                          for name in ('PKHeX.Core.dll', 'KiraLegality.dll')},
        'source_files': {name: digest((SOURCES / name).read_bytes()) for name in ('Runner.cs', 'host.ps1')},
    }
    (runtime / 'runtime.json').write_text(json.dumps(pin, indent=2) + '\n', encoding='utf-8')
    return pin


def verify_runtime(runtime: Path) -> dict:
    pin = json.loads((runtime / 'runtime.json').read_text(encoding='utf-8'))
    if not isinstance(pin, dict) or pin.get('schema_version') != 1:
        raise ValueError('Unsupported runtime pin schema.')
    expected = {'runtime_files': ('PKHeX.Core.dll', 'KiraLegality.dll'),
                'source_files': ('Runner.cs', 'host.ps1')}
    for group, names in expected.items():
        hashes = pin[group]
        if set(hashes) != set(names):
            raise ValueError('Incomplete runtime pin.')
        root = runtime if group == 'runtime_files' else SOURCES
        for name in names:
            if digest((root / name).read_bytes()) != hashes[name]:
                raise ValueError(f'Runtime/source hash mismatch: {name}; prepare a new runtime explicitly.')
    return pin


def check_bytes(mons: list[bytes], game: str, runtime: Path, timeout: float = 30) -> dict:
    if game not in GAMES or not mons or len(mons) > 6:
        raise ValueError('Specify a supported game and one to six occupied party specimens.')
    runtime = runtime.resolve()
    pin = verify_runtime(runtime)
    request = {'schema_version': 1, 'game': game, 'specimens': []}
    results = {}
    for slot, mon in enumerate(mons, 1):
        if len(mon) != 100:
            raise ValueError('Only exact 100-byte raw encrypted party specimens are supported.')
        plain = decrypt_gen3_box_data(mon)
        if plain is None:
            results[slot] = {'slot': slot, 'source_sha256': digest(mon), 'status': 'invalid',
                             'engine_checked': False, 'parsed': False, 'valid': False,
                             'report': 'Raw Pokemon checksum mismatch; PKHeX analysis not attempted.'}
            continue
        normalized = mon[:32] + plain + mon[80:]
        request['specimens'].append({'slot': slot, 'source_sha256': digest(mon),
                                    'normalized_base64': base64.b64encode(normalized).decode('ascii')})
    if request['specimens']:
        with tempfile.TemporaryDirectory(prefix='legality_request_', dir=runtime.parent) as directory:
            path = Path(directory) / 'request.json'
            path.write_text(json.dumps(request), encoding='utf-8')
            response = read_json_output(host_command(pin['pwsh'], runtime, 'check') + ['-Request', str(path)], timeout)
        if response.get('engine_version') != pin['engine_version'] or response.get('engine_sha256') != pin['runtime_files']['PKHeX.Core.dll']:
            raise ValueError('The executing legality engine does not match its pin.')
        rows = response.get('results')
        expected = {row['slot']: row for row in request['specimens']}
        if not isinstance(rows, list) or len(rows) != len(expected):
            raise ValueError('Incomplete headless result batch.')
        seen = set()
        for row in rows:
            if not isinstance(row, dict) or type(row.get('slot')) is not int:
                raise ValueError('Malformed headless result slot.')
            slot = row['slot']
            if slot not in expected or slot in seen:
                raise ValueError('Unexpected or duplicate result slot.')
            seen.add(slot)
            original = expected[slot]
            if row.get('source_sha256') != original['source_sha256'] or row.get('normalized_sha256') != digest(base64.b64decode(original['normalized_base64'])):
                raise ValueError('Headless result does not identify the exact input bytes.')
            status = row.get('status')
            if status not in ('legal', 'invalid', 'error') or not isinstance(row.get('parsed'), bool) or not isinstance(row.get('valid'), bool):
                raise ValueError('Malformed headless verdict.')
            if not isinstance(row.get('report'), str) or not row['report']:
                raise ValueError('Missing textual legality report.')
            checks = row.get('checks')
            if not isinstance(checks, list) or not checks or any(not isinstance(c, dict) or not isinstance(c.get('valid'), bool) for c in checks):
                raise ValueError('Missing structured legality checks.')
            if status == 'legal' and (row['parsed'] is not True or row['valid'] is not True or row.get('context_matches') is not True
                                      or row.get('structure_valid') is not True or not all(c['valid'] for c in checks)):
                raise ValueError('Inconsistent legal verdict.')
            if not row['parsed'] and status != 'error':
                raise ValueError('Incomplete analysis must be reported as an error.')
            results[slot] = dict(row, engine_checked=True)
    rows = [results[slot] for slot in range(1, len(mons) + 1)]
    status = 'error' if any(row['status'] == 'error' for row in rows) else 'legal' if all(row['status'] == 'legal' for row in rows) else 'invalid'
    return {'schema_version': 1, 'backend': 'pkhex_core_headless', 'game': game, 'status': status,
            'engine_version': pin['engine_version'], 'engine_sha256': pin['runtime_files']['PKHeX.Core.dll'],
            'source_bundle_sha256': pin['source_bundle_sha256'], 'results': rows,
            'signoff_eligible': False, 'scope': 'specimen_legality_only_not_delivery_or_odds'}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    setup = sub.add_parser('prepare', help='Explicitly pin the Core engine from a trusted local PKHeX bundle')
    setup.add_argument('--pkhex', required=True, type=Path)
    setup.add_argument('--pwsh', default=shutil.which('pwsh'))
    setup.add_argument('--runtime', required=True, type=Path)
    check = sub.add_parser('check')
    check.add_argument('--runtime', required=True, type=Path)
    check.add_argument('--game', required=True, choices=GAMES)
    check.add_argument('--file', required=True, type=Path, nargs='+')
    check.add_argument('--output', type=Path)
    check.add_argument('--timeout', type=float, default=30)
    args = parser.parse_args()
    try:
        if args.command == 'prepare':
            if not args.pwsh:
                raise ValueError('PowerShell 7 on .NET 10 is required; pass --pwsh explicitly.')
            result = prepare(args.pkhex, args.runtime, args.pwsh)
        else:
            if args.output and args.output.exists():
                raise ValueError('Output already exists; refusing to overwrite evidence.')
            result = check_bytes([path.read_bytes() for path in args.file], args.game, args.runtime, args.timeout)
            if args.output:
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(result, indent=2))
        return 0 if result.get('status', 'legal') == 'legal' else 2 if result['status'] == 'error' else 1
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as error:
        result = {'schema_version': 1, 'status': 'error', 'error': str(error), 'signoff_eligible': False}
        if args.command == 'check' and args.output and not args.output.exists():
            try:
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
            except OSError:
                pass  # The same failure remains available on stdout with exit code 2.
        print(json.dumps(result))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
