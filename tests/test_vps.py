import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from tools import vps


def screen():
    return dict(version='kucoin-screen-v1', venue='kucoin', market='SPOT',
                quote='USDT', production_authorized=False, scenario_status='NO_SIGNAL',
                hour_end=vps.stamp(3600), assets={'LINK': {}, 'ETH': {}, 'SOL': {}},
                ranking=[dict(asset=x) for x in ('LINK', 'ETH', 'SOL')],
                provenance={'url': 'PRIVATE'})


class Pilot(unittest.TestCase):
    def test_selection_and_export(self):
        view, names = vps.screen_view(screen(), 3600)
        self.assertEqual(names, ['LINK', 'ETH'])
        self.assertNotIn('PRIVATE', json.dumps(view))
        for change in (dict(quote='BTC'), dict(production_authorized=True),
                       dict(ranking=[dict(asset='XX')]), dict(hour_end=vps.stamp(0))):
            with self.assertRaises(ValueError):
                vps.screen_view(dict(screen(), **change), 3600)

    @patch.object(vps, 'collect')
    def test_partial_batch(self, collect):
        row = dict(asset='LINK-USDT', production_authorized=False, interval='1h',
                   analysis_id='CMISS-123456789012', journal=dict(status='RECORDED'))
        collect.side_effect = [(0, screen()), (1, [row, {}])]
        out = vps.report(3600)
        self.assertEqual(out['pipeline'], 'PARTIAL')
        self.assertEqual(out['samples'][0]['asset'], 'LINK-USDT')
        self.assertIn('ETH', out['errors'])
        self.assertEqual(collect.call_count, 2)

    @patch.object(vps, 'collect', return_value=(1, dict(screen(), ranking=[])))
    def test_empty(self, collect):
        self.assertEqual(vps.report(3600)['samples'], [])
        collect.assert_called_once_with('--screen')

    @patch.object(vps, 'collect', side_effect=ValueError('PRIVATE'))
    def test_failure_redacted(self, collect):
        result = vps.report(3600)
        self.assertNotIn('PRIVATE', json.dumps(result))
        self.assertEqual(result['pipeline'], 'PARTIAL')

    @patch.object(vps, 'command', return_value=vps.subprocess.CompletedProcess([], 0))
    @patch.object(vps, 'send', side_effect=[False, True])
    @patch.object(vps, 'report', return_value=dict(pipeline='COLLECTED', slot_utc='test'))
    def test_window_retry_and_duplicate(self, report, send, command):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            slot = 1800000000
            def cycle(offset, action='run'):
                return vps.cycle(directory, slot + offset, action, 'offline')
            cycle(0, 'arm')
            with self.assertRaises(FileExistsError):
                cycle(0, 'arm')
            cycle(-3600)
            cycle(72 * 3600)
            report.assert_not_called()
            self.assertEqual(cycle(180), 1)
            self.assertEqual(cycle(300, 'flush'), 0)
            cycle(600)
            report.assert_called_once_with(slot)
            self.assertEqual(send.call_count, 2)
            self.assertEqual(len(list((directory / 'sent').glob('*.json'))), 1)

    @patch.object(vps, 'command')
    def test_invalid_folder(self, command):
        with self.assertRaises(ValueError):
            vps.send(Path('x'), '../private')
        command.assert_not_called()
