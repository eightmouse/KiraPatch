"""Hash-verified local tooling assets; no downloads, installs, or app launches."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def file_hash(path: Path) -> str:
    state = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            state.update(block)
    return state.hexdigest()


def pin_emulator(executable: Path, output: Path) -> dict:
    executable = executable.resolve()
    if not executable.is_file() or executable.stat().st_size == 0:
        raise ValueError('An existing, trusted emulator executable is required.')
    identity = {'schema_version': 1, 'family': 'mGBA', 'executable': str(executable),
                'sha256': file_hash(executable), 'bytes': executable.stat().st_size}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x', encoding='utf-8') as stream:
        stream.write(json.dumps(identity, indent=2) + '\n')
    return identity


def verify_emulator(identity: dict) -> dict:
    if not isinstance(identity, dict) or identity.get('schema_version') != 1 or identity.get('family') != 'mGBA':
        raise ValueError('Unsupported emulator pin.')
    path = Path(identity['executable'])
    if not path.is_absolute() or type(identity.get('bytes')) is not int or identity['bytes'] <= 0:
        raise ValueError('Invalid emulator file identity.')
    if path.stat().st_size != identity['bytes'] or file_hash(path) != identity.get('sha256'):
        raise ValueError('Emulator executable changed; explicit repinning and calibration are required.')
    return identity


def verify_wheelhouse(directory: Path, requirements: Path | None = None) -> dict:
    requirements = requirements or ROOT / 'requirements-tooling.txt'
    text = requirements.read_text(encoding='utf-8')
    allowed = set(re.findall(r'--hash=sha256:([a-f0-9]{64})\b', text))
    if not allowed:
        raise ValueError('No distribution hashes are locked in the requirements file.')
    wheels = sorted(directory.glob('*.whl'))
    if not wheels:
        raise ValueError('The offline wheelhouse is empty.')
    results = []
    for wheel in wheels:
        sha = file_hash(wheel)
        if sha not in allowed:
            raise ValueError(f'Unexpected or modified offline wheel: {wheel.name}')
        results.append({'file': wheel.name, 'sha256': sha, 'bytes': wheel.stat().st_size})
    return {'schema_version': 1, 'requirements_sha256': file_hash(requirements), 'wheels': results}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    pin = sub.add_parser('pin-emulator')
    pin.add_argument('--executable', type=Path, required=True)
    pin.add_argument('--output', type=Path, required=True)
    wheels = sub.add_parser('verify-wheels')
    wheels.add_argument('--directory', type=Path, required=True)
    args = parser.parse_args()
    try:
        result = pin_emulator(args.executable, args.output) if args.command == 'pin-emulator' else verify_wheelhouse(args.directory)
        print(json.dumps(result, indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({'status': 'error', 'error': str(error)}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
