"""Regression probes for malformed first-write decisions (stdlib, offline)."""
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.p01 import fixtures
from research.p03 import engine, ledger


class LedgerValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        frames = {step: fixtures.series(step, 'S01') for step in engine.FRAMES}
        cls.rows = engine.evaluate(engine.Synthetic(dict.fromkeys(engine.SYMBOLS, frames)),
                                   fixtures.T, 'a' * 40)

    def rejected(self, rows, reason):
        with TemporaryDirectory() as root:
            with self.assertRaisesRegex(ledger.PublicationError, reason):
                ledger.publish(root, fixtures.T, rows)
            self.assertEqual(list(Path(root).iterdir()), [])

    def test_bad_signal_fields_never_publish(self):
        for key, value in (
            ('entry', '-1'), ('stop', '9999'), ('target', None),
            ('risk', 'NaN'), ('gross_reward_risk', False),
            ('direction', 'SHORT'), ('level_type', 'EXECUTABLE'),
            ('valid_until', '2000-01-01T00:00:00Z'),
            ('review_at', '2000-01-01T00:00:00Z'),
            ('analysis_until', '2000-01-01T00:00:00Z'),
            ('invalidation', []), ('max_holding_hours', True),
            ('initial_horizon_hours', [0, 0]), ('extra', 'forged'),
        ):
            with self.subTest(key=key):
                rows = deepcopy(self.rows)
                rows[0]['signal'][key] = value
                self.rejected(rows, 'INVALID_SIGNAL')

    def test_forged_decision_and_features(self):
        rows = deepcopy(self.rows)
        rows[0]['status'], rows[0]['reason'] = 'NO_SETUP', 'CONDITIONS_FALSE'
        del rows[0]['signal']
        self.rejected(rows, 'INVALID_DECISION')
        for change in (None, {}, self.rows[0]['features'] | {'atr': 'NaN'},
                       self.rows[0]['features'] | {'up': 1},
                       self.rows[0]['features'] | {'extra': '1'}):
            with self.subTest(change=change):
                rows = deepcopy(self.rows)
                rows[0]['features'] = change
                self.rejected(rows, 'INVALID_RECORD')

    def test_provenance_and_frame_conflicts(self):
        rows = deepcopy(self.rows)
        rows[1]['frames']['30m']['window_sha256'] = '0' * 64
        self.rejected(rows, 'INCONSISTENT_SYMBOL_FRAMES')
        rows = deepcopy(self.rows)
        for row in rows:
            row['specification_hashes']['strategy-cards'] = '0' * 64
        self.rejected(rows, 'INVALID_SPECIFICATION_HASH')

    def test_valid_engine_outputs_and_undefined_indicators(self):
        for name in ('R01', 'R02', 'R09', *engine.STRATEGIES):
            with self.subTest(name=name), TemporaryDirectory() as root:
                frames = {step: fixtures.series(step, name) for step in engine.FRAMES}
                rows = engine.evaluate(engine.Synthetic({'BTC': frames}), fixtures.T, 'a' * 40)
                self.assertEqual(ledger.publish(root, fixtures.T, rows)['publication'], 'CREATED')
                self.assertEqual(ledger.publish(root, fixtures.T, rows)['publication'], 'UNCHANGED')

    def test_publication_uses_validated_snapshot(self):
        rows = deepcopy(self.rows)

        def clock():
            rows[0]['signal']['entry'] = '-1'
            return datetime(2026, 12, 30, tzinfo=timezone.utc)

        with TemporaryDirectory() as root:
            outcome = ledger.publish(root, fixtures.T, rows, clock=clock)
            self.assertEqual(outcome['publication'], 'CREATED')
            self.assertEqual(ledger.publish(root, fixtures.T, self.rows)['publication'], 'UNCHANGED')
            self.assertEqual(ledger.read_existing(next(Path(root).glob('*.json')), fixtures.T)
                             ['records'][0], self.rows[0])

    def test_readback_rejects_noncanonical_numeric_types(self):
        with TemporaryDirectory() as root:
            ledger.publish(root, fixtures.T, self.rows)
            path, = Path(root).glob('*.json')
            stored = json.loads(path.read_bytes())
            count = stored['summary']['expected_keys']
            stored['summary']['expected_keys'] = float(count)
            path.write_bytes(engine.serialize(stored) + b'\n')
            with self.assertRaisesRegex(ledger.PublicationError, 'CORRUPT_EXISTING_BATCH'):
                ledger.publish(root, fixtures.T, self.rows)


if __name__ == '__main__':
    unittest.main()
