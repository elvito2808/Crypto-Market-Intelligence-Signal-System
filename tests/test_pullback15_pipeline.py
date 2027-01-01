"""Offline pipeline/manifest tests; no acquired-data fixtures masquerade as real data."""
import json
import tempfile
import unittest
from decimal import Decimal as D, localcontext
from pathlib import Path
from unittest.mock import patch
from research.pullback15 import core as m
from research.pullback15 import __main__ as cli

class Pipeline(unittest.TestCase):
    def test_development_manifest_and_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            p=root/'metrics.json'; p.write_text('{}')
            f=root/'manifest.json'
            cli.emit(f,{'phase':'development','source_manifest':'source','code':cli.code_hashes(),
                         'artifacts':{'metrics.json':cli.digest(p)}})
            self.assertEqual(cli.verify_development(f,'source'),cli.digest(f))
            with self.assertRaisesRegex(ValueError,'FREEZE'): cli.verify_development(f,'other')
            p.write_text('tamper')
            with self.assertRaisesRegex(ValueError,'ARTIFACT_HASH'): cli.verify_development(f,'source')
            with self.assertRaisesRegex(ValueError,'REQUIRED'): cli.verify_development(None,'source')

    def test_pipeline_writes_all_books_and_stable_marks(self):
        end=m.DAY
        start=0
        bs=[m.Bar(t,D(100),D(101),D(99),D(100),D(1)) for t in range(m.STEP,end+m.STEP,m.STEP)]
        bars={s:bs for s in m.SYMBOLS}
        f={b.end:((),(),D(2)) for b in bs}
        regs={s:{b.end:'OTHER' for b in bs} for s in m.SYMBOLS}
        with tempfile.TemporaryDirectory() as d, localcontext(m.CTX):
            root=Path(d)
            (root/'manifest.json').write_text('{}')
            with patch.object(cli,'phase_bounds',return_value=(start,end)), \
                 patch.object(cli,'load_15',return_value=bars), \
                 patch.object(cli,'p02_frames',return_value={}), \
                 patch.object(cli,'parity'), \
                 patch.object(cli,'regimes_for',return_value=regs), \
                 patch.object(cli,'signals',return_value=f), \
                 patch('builtins.print'):
                cli.run(root,root,root,root/'dev','development')
                cli.run(root,root,root,root/'dev2','development')
                cli.run(root,root,root,root/'val','validation',root/'dev'/'manifest.json')
            manifest=json.loads((root/'dev'/'manifest.json').read_text())
            self.assertEqual(manifest,json.loads((root/'dev2'/'manifest.json').read_text()))
            self.assertEqual(len(json.loads((root/'dev'/'metrics.json').read_text())['results']),72)
            self.assertIn('symbol', (root/'dev'/'A-long-1-BTC-trades.csv').read_text())
            v=json.loads((root/'val'/'manifest.json').read_text())
            self.assertEqual(v['development_manifest'],cli.digest(root/'dev'/'manifest.json'))
            self.assertTrue(all(cli.digest(root/'dev'/name)==sha for name,sha in manifest['artifacts'].items()))

if __name__=='__main__': unittest.main()
