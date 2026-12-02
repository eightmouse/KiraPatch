"""Run public synthetic regressions; fail on skips without private fixtures."""
import json
from tooling_doctor import run_regressions


if __name__ == '__main__':
    result = run_regressions()
    print(json.dumps({key: result[key] for key in ('passed', 'tests_run', 'skipped')}, indent=2))
    if not result['passed']:
        print(result['log'])
    raise SystemExit(0 if result['passed'] else 2)
