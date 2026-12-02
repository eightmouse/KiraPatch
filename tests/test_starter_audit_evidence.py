from argparse import Namespace
from contextlib import redirect_stderr
import io
from pathlib import Path
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
# These tests exercise reporting and argument guards without loading Win32 UI code.
with mock.patch.dict(sys.modules, {'gui_harness': types.ModuleType('gui_harness')}):
    import starter_odds_audit as audit


class DiagnosticAuditTests(unittest.TestCase):
    def test_implicit_signoff_run_is_blocked_before_patching_or_launching(self):
        with mock.patch.object(sys, 'argv', ['audit', 'sapphire']), mock.patch.object(audit, 'load_cases') as cases, mock.patch.object(audit.subprocess, 'run') as run, redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as result:
                audit.main()
        self.assertEqual(result.exception.code, 2)
        cases.assert_not_called()
        run.assert_not_called()

    def test_even_a_legal_candidate_cannot_make_summary_signoff_eligible(self):
        args = Namespace(case='firered', odds=256, mode='auto', iterations=1, entry='save', reuse_mgba=False)
        rows = [{'capture_ok': True, 'pid': '0x12345678', 'is_shiny': True, 'pkhex_status': 'legal'}]
        report = audit.build_summary(args, 'test', 1, 0, 0.6, 0, 0, rows, 1, 1)
        self.assertFalse(report['signoff_eligible'])
        self.assertEqual(report['evidence_scope'], 'diagnostic_memory_candidates')

    def test_diagnostic_acknowledgement_cannot_bypass_tooling_readiness(self):
        with mock.patch.object(sys, 'argv', ['audit', 'sapphire', '--diagnostic-candidates']), \
             mock.patch.object(audit, 'load_cases') as cases, redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                audit.main()
        cases.assert_not_called()


if __name__ == '__main__':
    unittest.main()
