"""Check evaluation publication against the exact verified subject."""
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
TRACE = 'c' * 32
WHEN = '2026-12-15T04:38:55.728Z'
RUN = '526850c1-ea34-4d61-b49e-a005b46229b4'
PROJECT = 'de1dfeca-1655-49e7-91a0-966a42c49f1e'


def outcome(exit_code):
    return {'command': 'verify', 'exit': exit_code, 'passes': not exit_code, 'command_exit': exit_code,
            'junit': {'cases': 1, 'failed': exit_code, 'passed': 1-exit_code, 'unreadable': False},
            'output_tail': 'private'}


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue((Path(__file__).resolve().parents[1] / 'tools/otel_evaluation.py').exists())
        import otel_evaluation as evaluation
        self.e = evaluation

    def test_evp_1_outcomes(self):
        for code in (0, 1):
            self.assertEqual(self.e.score(outcome(code)), 1-code)
        for bad in ({}, dict(outcome(0), command='status'), dict(outcome(0), exit=True), outcome(2),
                    dict(outcome(0), command_exit=1), dict(outcome(0), passes=False),
                    dict(outcome(0), junit=None), dict(outcome(0), junit={'unreadable': True})):
            self.assertIsNone(self.e.score(bad))
        with mock.patch.dict(os.environ, {}, clear=True):
            target = mock.Mock()
            self.assertEqual(self.e.publish(target, {'trace': TRACE, 'outcome': outcome(0)}),'skipped')
            self.assertEqual(target.mock_calls, [])
