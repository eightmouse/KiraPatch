"""Rebuild Tooling v1 offline in a fresh source folder and isolated Python venv.

All external prerequisites and private fixtures are explicit. This is not a
fresh-machine or fresh-hardware-replay claim; existing capture bytes are used
as golden integration fixtures. No network install, app launch or ROM patching.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from tooling_assets import file_hash, pin_emulator, verify_wheelhouse
from tooling_status import ROOT, source_files, source_fingerprint
from prepare_replay import validate_plan


def isolated_environment(temp: Path) -> dict:
    env = os.environ.copy()
    for key in tuple(env):
        if key.upper() in ('PYTHONPATH', 'PYTHONHOME', 'VIRTUAL_ENV') or key.upper().startswith('PIP_'):
            del env[key]
    env.update(PIP_CONFIG_FILE=os.devnull, PIP_NO_INDEX='1', PIP_DISABLE_PIP_VERSION_CHECK='1',
               PYTHONNOUSERSITE='1', TEMP=str(temp), TMP=str(temp))
    return env


def copy_calibration(manifest: Path, output: Path) -> Path:
    data = json.loads(manifest.read_text(encoding='utf-8'))
    if not isinstance(data, dict) or data.get('schema_version') != 1 or not isinstance(data.get('cases'), list):
        raise ValueError('Invalid calibration manifest.')
    output.mkdir()
    for index, case in enumerate(data['cases'], 1):
        original = (manifest.parent / case['file']).resolve()
        if not original.is_relative_to(manifest.parent.resolve()):
            raise ValueError('Calibration input escapes its declared fixture directory.')
        if file_hash(original) != case['sha256']:
            raise ValueError('Calibration input hash changed.')
        filename = f'case_{index:02d}.pk3'
        shutil.copyfile(original, output / filename)
        case['file'] = filename
    target = output / 'cases.json'
    target.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
    return target


def copy_replay(session: Path, output: Path, emulator: dict) -> Path:
    data = json.loads((session / 'session.json').read_text(encoding='utf-8'))
    plan = validate_plan(data['plan'])
    if set(data['files']) != {'test.gba', 'checkpoint.ss0', 'controller.lua', 'run.lua'}:
        raise ValueError('Unexpected replay input files.')
    if data.get('emulator', {}).get('sha256') != emulator['sha256']:
        raise ValueError('Replay emulator differs from the explicitly supplied executable.')
    output.mkdir()
    for name, sha in data['files'].items():
        if file_hash(session / name) != sha:
            raise ValueError(f'Replay input changed: {name}')
        shutil.copyfile(session / name, output / name)
    shutil.copyfile(session / 'capture.json', output / 'capture.json')
    for index in range(1, plan['repetitions'] + 1):
        for slot in range(1, plan['after_count'] + 1):
            name = f'replay_{index:02d}_party_{slot:02d}.pk3'
            shutil.copyfile(session / name, output / name)
    data['emulator'] = emulator
    data['reproduction'] = {'scope': 'copied_historical_capture_not_a_new_replay',
                            'original_session_sha256': file_hash(session / 'session.json')}
    (output / 'session.json').write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
    return output


def reproduce(output: Path, wheelhouse: Path, pkhex: Path, pwsh: Path, emulator: Path,
              fixtures: Path, replay_session: Path, expectations: Path) -> dict:
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    report = {'schema_version': 1, 'scope': 'fresh_workspace_offline_reconstruction', 'passed': False,
              'fresh_machine_tested': False, 'new_hardware_replay': False, 'steps': [], 'error': None}
    try:
        lock = verify_wheelhouse(wheelhouse)
        source = output / 'source'
        source.mkdir()
        for path in source_files():
            target = source / path.relative_to(ROOT)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
        report['source_fingerprint'] = source_fingerprint()
        if source_fingerprint(source) != report['source_fingerprint']:
            raise ValueError('Fresh source snapshot does not match the declared tooling sources.')
        local_wheels = output / 'wheelhouse'
        local_wheels.mkdir()
        for row in lock['wheels']:
            shutil.copyfile(wheelhouse / row['file'], local_wheels / row['file'])
        report['wheelhouse'] = verify_wheelhouse(local_wheels, source / 'requirements-tooling.txt')
        prerequisites = output / 'prerequisites'
        prerequisites.mkdir()
        local_exe = prerequisites / 'mGBA.exe'
        shutil.copyfile(emulator, local_exe)
        local_pin = prerequisites / 'emulator.json'
        identity = pin_emulator(local_exe, local_pin)
        report['external_prerequisites'] = {
            'base_python': {'path': sys.executable, 'version': sys.version, 'sha256': file_hash(Path(sys.executable))},
            'powershell': {'path': str(pwsh.resolve()), 'sha256': file_hash(pwsh)},
            'pkhex_bundle_sha256': file_hash(pkhex), 'emulator_sha256': identity['sha256']}
        local_cases = copy_calibration(fixtures, output / 'fixtures')
        local_session = copy_replay(replay_session, output / 'replay', identity)
        local_expected = output / 'expectations.json'
        shutil.copyfile(expectations, local_expected)
        temporary = output / 'temp'
        temporary.mkdir()
        env = isolated_environment(temporary)

        def run(name: str, command: list[str], timeout: int = 120) -> None:
            result = subprocess.run(command, cwd=source, env=env, capture_output=True, text=True,
                                    encoding='utf-8', timeout=timeout,
                                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
            (output / (name + '.log')).write_text(result.stdout + '\n' + result.stderr, encoding='utf-8')
            report['steps'].append({'step': name, 'exit_code': result.returncode})
            if result.returncode:
                raise RuntimeError(f'Offline reconstruction failed at {name}; see its preserved log.')

        run('create_venv', [sys.executable, '-E', '-s', '-m', 'venv', str(output / 'venv')])
        python = output / 'venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
        run('offline_install', [str(python), '-E', '-s', '-m', 'pip', 'install', '--no-index', '--no-deps',
                              '--no-cache-dir', '--require-hashes', '--only-binary=:all:', '--find-links', str(local_wheels),
                              '-r', str(source / 'requirements-tooling.txt')])
        probe = ('import sys,json,unicorn; print(json.dumps(dict(prefix=sys.prefix,base=sys.base_prefix,'
                 'unicorn=unicorn.__file__,version=unicorn.__version__,path=sys.path)))')
        run('environment', [str(python), '-E', '-s', '-c', probe])
        environment = json.loads((output / 'environment.log').read_text(encoding='utf-8'))
        if environment['prefix'] == environment['base'] or not Path(environment['unicorn']).resolve().is_relative_to(output / 'venv'):
            raise ValueError('The reconstruction reused an external Python package environment.')
        report['python_environment'] = environment
        run('build_adapter', [str(python), '-E', '-s', str(source / 'tools/pkhex_headless.py'), 'prepare',
                              '--pkhex', str(pkhex.resolve()), '--pwsh', str(pwsh.resolve()), '--runtime', str(output / 'runtime')])
        ready = output / 'readiness.json'
        run('validate', [str(python), '-E', '-s', str(source / 'tools/tooling_doctor.py'),
                         '--runtime', str(output / 'runtime'), '--fixtures', str(local_cases),
                         '--replay-session', str(local_session), '--emulator-pin', str(local_pin),
                         '--expectations', str(local_expected), '--output', str(ready)])
        result = json.loads(ready.read_text(encoding='utf-8'))
        report['passed'] = result.get('tooling_ready') is True
        report['tests_run'] = result['regressions']['tests_run']
        report['skipped'] = result['regressions']['skipped']
        report['readiness_sha256'] = file_hash(ready)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as error:
        report['error'] = str(error)
    (output / 'reproduction.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('output-dir', 'wheelhouse', 'pkhex', 'pwsh', 'emulator', 'fixtures', 'replay-session', 'expectations'):
        parser.add_argument('--' + name, required=True, type=Path)
    args = parser.parse_args()
    try:
        report = reproduce(args.output_dir, args.wheelhouse, args.pkhex, args.pwsh, args.emulator,
                           args.fixtures, args.replay_session, args.expectations)
        print(json.dumps({key: report.get(key) for key in ('passed', 'tests_run', 'skipped', 'error')}, indent=2))
        return 0 if report['passed'] else 2
    except (OSError, ValueError) as error:
        print(json.dumps({'passed': False, 'error': str(error)}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
