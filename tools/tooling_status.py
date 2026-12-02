"""Local readiness certificates bind tests and calibration to exact tool sources."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

from pkhex_headless import verify_runtime
from tooling_assets import verify_emulator

ROOT = Path(__file__).resolve().parents[1]


def source_files(root: Path = ROOT) -> list[Path]:
    manifest = root / 'tools' / 'tooling_sources.json'
    data = json.loads(manifest.read_text(encoding='utf-8'))
    if not isinstance(data, dict) or data.get('schema_version') != 1 or not isinstance(data.get('files'), list):
        raise ValueError('Invalid tooling source manifest.')
    names = data['files']
    if not names or len(set(names)) != len(names) or 'tools/tooling_sources.json' not in names:
        raise ValueError('Source manifest is incomplete or contains duplicates.')
    paths = []
    for name in names:
        if not isinstance(name, str) or '\\' in name:
            raise ValueError('Invalid source manifest path.')
        path = root / name
        if Path(name).is_absolute() or '..' in Path(name).parts or not path.resolve().is_relative_to(root.resolve()):
            raise ValueError('Source manifest path escapes its workspace.')
        if not path.is_file():
            raise ValueError(f'Missing declared tooling source: {name}')
        paths.append(path)
    return sorted(paths)


def source_fingerprint(root: Path = ROOT) -> str:
    state = hashlib.sha256()
    for path in source_files(root):
        name = path.relative_to(root).as_posix()
        state.update(name.encode('utf-8') + b'\0' + hashlib.sha256(path.read_bytes()).digest())
    return state.hexdigest()


def dependencies() -> dict:
    try:
        import unicorn
    except ImportError as error:
        raise ValueError('Unicorn CPU execution dependency is missing.') from error
    pins = [line.strip().split('==', 1)[1].split()[0] for line in (ROOT / 'requirements-tooling.txt').read_text().splitlines()
            if line.strip().startswith('unicorn==')]
    if len(pins) != 1 or unicorn.__version__ != pins[0]:
        raise ValueError('Install the exact CPU execution dependency from requirements-tooling.txt.')
    package = Path(unicorn.__file__).parent
    binaries = [p for p in package.rglob('*') if p.is_file() and
                (p.suffix in ('.dll', '.dylib') or '.so' in p.suffixes)]
    if not binaries:
        raise ValueError('Unicorn native execution library is missing.')
    return {'python': sys.version, 'unicorn': unicorn.__version__,
            'native_libraries': {p.relative_to(package).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(binaries)}}


def require_ready(certificate: Path, runtime: Path, *, for_calibration: bool = False) -> dict:
    report = json.loads(certificate.read_text(encoding='utf-8'))
    if not isinstance(report, dict) or report.get('schema_version') != 1 or (report.get('tooling_ready') is not True and
                                            not (for_calibration and report.get('offline_ready') is True)):
        raise ValueError('Tooling readiness has not passed.')
    tests = report.get('regressions', {})
    if tests.get('passed') is not True or tests.get('skipped') != 0 or tests.get('tests_run', 0) <= 0:
        raise ValueError('Readiness requires passing tests without skips.')
    if report.get('source_fingerprint') != source_fingerprint():
        raise ValueError('Tool sources changed; rerun tooling_doctor.py before another emulator run.')
    if report.get('dependencies') != dependencies():
        raise ValueError('Test dependencies changed; rerun tooling_doctor.py.')
    verify_emulator(report.get('emulator'))
    pin = verify_runtime(runtime)
    if report.get('engine_sha256') != pin['runtime_files']['PKHeX.Core.dll']:
        raise ValueError('Readiness certificate belongs to a different legality engine.')
    calibrations = report.get('calibrations', [])
    if not calibrations or not all(row.get('passed') is True for row in calibrations):
        raise ValueError('Missing or failed engine calibration.')
    if not for_calibration and report.get('replay_calibration', {}).get('passed') is not True:
        raise ValueError('Hardware replay calibration has not passed.')
    if not for_calibration and report.get('replay_calibration', {}).get('result', {}).get('golden_match') is not True:
        raise ValueError('Known-answer replay calibration has not passed.')
    return report
