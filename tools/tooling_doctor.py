"""Run regressions and pinned-engine calibration; never launch an emulator or hunt."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest

from pkhex_headless import check_bytes, verify_runtime
from tooling_status import ROOT, source_fingerprint, dependencies
from prepare_replay import inspect as inspect_replay
from tooling_assets import verify_emulator


def run_regressions() -> dict:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    stream = io.StringIO()
    suite = unittest.defaultTestLoader.discover(str(ROOT / 'tests'))
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    return {'passed': result.wasSuccessful() and not result.skipped and result.testsRun > 0,
            'tests_run': result.testsRun, 'skipped': len(result.skipped), 'log': stream.getvalue()}


def calibrate(manifest: Path, runtime: Path) -> list[dict]:
    data = json.loads(manifest.read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ValueError('Calibration manifest must be an object.')
    cases = data.get('cases', [])
    if data.get('schema_version') != 1 or not isinstance(cases, list) or not cases or len(cases) > 32:
        raise ValueError('Calibration requires one to 32 explicitly identified cases.')
    if any(not isinstance(c, dict) or not isinstance(c.get('id'), str) or not c['id'] for c in cases):
        raise ValueError('Calibration cases require explicit string identifiers.')
    ids = [case['id'] for case in cases]
    if len(set(ids)) != len(ids) or {case['expected_status'] for case in cases} != {'legal', 'invalid'}:
        raise ValueError('Calibration needs unique cases and both legal and invalid controls.')
    results = []
    for case in cases:
        path = (manifest.parent / case['file']).resolve()
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != case['sha256']:
            raise ValueError(f'Calibration input hash changed: {case["id"]}')
        checked = check_bytes([raw], case['game'], runtime)
        row = checked['results'][0]
        codes = [c['code'] for c in row.get('checks', [])]
        passed = checked['status'] == case['expected_status']
        if 'expected_code' in case:
            passed = passed and case['expected_code'] in codes
        results.append({'id': case['id'], 'source_sha256': case['sha256'], 'expected_status': case['expected_status'],
                        'observed_status': checked['status'], 'passed': passed, 'legality': checked})
    return results


def diagnose(runtime: Path, fixtures: Path, replay_session: Path | None = None,
             emulator_pin: Path | None = None, expectations: Path | None = None) -> dict:
    report = {'schema_version': 1, 'scope': 'tooling_baseline_not_game_signoff',
              'tooling_ready': False, 'offline_ready': False, 'error': None}
    try:
        report['source_fingerprint'] = source_fingerprint()
        if emulator_pin is None:
            raise ValueError('An explicit emulator pin is required.')
        report['emulator'] = verify_emulator(json.loads(emulator_pin.read_text(encoding='utf-8')))
        pin = verify_runtime(runtime)
        report['engine_version'] = pin['engine_version']
        report['engine_sha256'] = pin['runtime_files']['PKHeX.Core.dll']
        report['dependencies'] = dependencies()
        report['regressions'] = run_regressions()
        if not report['regressions']['passed']:
            raise ValueError('Regression tests failed, were empty, or skipped a required dependency.')
        report['calibrations'] = calibrate(fixtures, runtime)
        report['offline_ready'] = all(c['passed'] for c in report['calibrations'])
        if not report['offline_ready']:
            raise ValueError('Engine calibration did not match its explicit expectations.')
        if replay_session is not None:
            if expectations is None:
                raise ValueError('Full readiness requires explicit known-answer expectations.')
            session = json.loads((replay_session / 'session.json').read_text(encoding='utf-8'))
            if session.get('emulator') != report['emulator']:
                raise ValueError('Replay calibration belongs to a different emulator pin.')
            replay = inspect_replay(replay_session, runtime, expectations)
            passed = all(replay[k] for k in ('byte_identical', 'all_legal', 'all_method1', 'golden_match'))
            report['replay_calibration'] = {'passed': passed, 'session_sha256': hashlib.sha256((replay_session / 'session.json').read_bytes()).hexdigest(),
                                            'result': replay}
            report['tooling_ready'] = passed
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as error:
        report['error'] = str(error)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, required=True)
    parser.add_argument('--replay-session', type=Path, help='Completed hardware replay; required for full readiness')
    parser.add_argument('--emulator-pin', type=Path, required=True)
    parser.add_argument('--expectations', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Readiness output already exists; keep earlier evidence and use a new filename.')
    report = diagnose(args.runtime, args.fixtures, args.replay_session, args.emulator_pin, args.expectations)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    summary = {k: report.get(k) for k in ('tooling_ready', 'offline_ready', 'error', 'source_fingerprint', 'engine_version')}
    summary.update(tests_run=report.get('regressions', {}).get('tests_run', 0),
                   skipped=report.get('regressions', {}).get('skipped', 0),
                   calibration_cases=len(report.get('calibrations', [])),
                   hardware_replay_passed=report.get('replay_calibration', {}).get('passed', False))
    print(json.dumps(summary, indent=2))
    return 0 if report['tooling_ready'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
