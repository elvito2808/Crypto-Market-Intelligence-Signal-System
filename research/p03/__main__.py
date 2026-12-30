"""Run one explicitly selected offline cutoff. No repeat or scheduling mode."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from . import engine, ledger


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--dataset', type=Path)
    source.add_argument('--synthetic-fixture', choices=['R01', *engine.STRATEGIES])
    parser.add_argument('--cutoff', required=True, type=int)
    parser.add_argument('--ledger', required=True, type=Path)
    args = parser.parse_args()
    try:
        revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=engine.ROOT,
                                           text=True).strip()
        paths = ['research/p01', 'research/p03', 'tools/selected.py',
                 'docs/v2/p01-strategy-cards.md', 'docs/v2/p01-evaluation-protocol.md']
        if subprocess.check_output(['git', 'status', '--porcelain', '--untracked-files=all',
                                    '--', *paths], cwd=engine.ROOT):
            raise ValueError('DIRTY_ENGINE_SOURCE')
        if args.dataset:
            adapter = engine.Historical(args.dataset)
        else:
            from research.p01 import fixtures
            if args.cutoff != fixtures.T:
                raise ValueError('SYNTHETIC_FIXTURE_CUTOFF')
            frames = {step: fixtures.series(step, args.synthetic_fixture) for step in engine.FRAMES}
            adapter = engine.Synthetic({symbol: frames for symbol in engine.SYMBOLS})
        result = engine.evaluate(adapter, args.cutoff, revision)
        print(json.dumps(ledger.publish(args.ledger, args.cutoff, result), sort_keys=True))
    except ledger.PublicationError as exc:
        print(json.dumps(dict(publication='FAILED', reason=exc.status, **exc.diagnostic)),
              file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f'INPUT_ERROR {exc}', file=sys.stderr)
        return 2
    except (OSError, subprocess.SubprocessError) as exc:
        print(f'INPUT_ERROR {exc.__class__.__name__}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
