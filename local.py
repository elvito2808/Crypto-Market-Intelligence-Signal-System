"""Portable owner workflow. With no arguments this script never contacts the network."""
import argparse
import os
from pathlib import Path
import sys
import tempfile
import time
from zoneinfo import ZoneInfoNotFoundError

ROOT = Path(__file__).resolve().parent


def check(directory):
    from tools import analyze, current, recorder, selected
    from tools.domain_sources import new_york_zone
    new_york_zone()
    if len(selected.REGISTRY) != 19 or any(
            selected.lookup(p['spot']) != p for p in selected.PROFILES):
        raise ValueError('ASSET_REGISTRY')
    if analyze.analyze('BTC/ETH').get('admission') != 'REJECTED':
        raise ValueError('QUOTE_FILTER')
    path = recorder.location(directory, 'evaluation')
    with tempfile.TemporaryDirectory(dir=path) as tmp:
        folder = Path(tmp)
        f = folder / 'check.json.gz'
        with recorder.lock(folder):
            recorder.write(f, {'check': 1})
            if recorder.read(f) != {'check': 1}:
                raise ValueError('READBACK')
    if len(current.VENUES) != 5:
        raise ValueError('VENUE_REGISTRY')


def compact(saved):
    """Allowlist structured observations only. Never copy a response, URL, article or environment."""
    r = saved['analysis']
    fields = ('analysis_id','asset','interval','admission','reason','scenario_status','as_of',
              'window_end','source_counts','conflicts','production_authorized')
    out = {k:r[k] for k in fields if k in r}
    out['recorded_at'] = saved['recorded_at']
    out['review'] = {k:r['review'][k] for k in ('review_at','valid_until') if k in r.get('review',{})}
    out['stages_with_errors'] = sorted(r.get('stage_errors',{}))
    out['sources'] = {k:{f:v[f] for f in ('http','usage','received_at','status','binding','outcome') if f in v}
                      for k,v in r.get('provenance',{}).items()}
    review = r.get('evidence_review',{})
    out['gaps'] = review.get('priority_review',[])
    out['domains'] = {d['domain']:{k:d[k] for k in ('status','observed_direction','evidence_ids') if k in d}
                      for d in r.get('domains',[])}
    out['observations'] = {}
    for ref, row in r.get('calculations',{}).items():
        fields = ('observed_at','available_at','close','previous','ema20','atr14','rsi14','macd_histogram',
                  'relative_volume','bid','ask','spread_bps','market_index','funding_fraction','r',
                  'material_event','circulating','change_bp','oi_change_pct')
        out['observations'][ref] = {k:row[k] for k in fields if k in row}
        if 'articles' in row:
            out['observations'][ref]['article_count'] = len(row['articles'])
    out['signals'] = [{k:s[k] for k in ('signal_id','venue','side','entry','stop','target','exit',
                      'quote_at','review_at','analysis_until','scope') if k in s} for s in r.get('signals',[])]
    return out


def export(path, destination, performance=None):
    from tools import recorder, m07
    samples = []
    for file in path.glob('CMISS-*.json.gz'):
        saved = recorder.read(file)
        if saved.get('protocol') == m07.PROTOCOL and saved['split']=='evaluation':
            samples.append(compact(saved))
    payload = dict(protocol=m07.PROTOCOL, independent_proof=False,
                   samples=sorted(samples,key=lambda item:item['recorded_at']),
                   performance=performance if performance is not None else m07.evaluate(path))
    recorder.write(destination,payload)
    print('Share after review:', destination.name, '| samples:', len(samples))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',nargs='?',default='check',choices=['check','sample','followup','export'])
    parser.add_argument('--keys',action='store_true',help='Privately prompt for optional free data API keys for one sample')
    parser.add_argument('--assets',nargs='+',default=['BTC'])
    parser.add_argument('--interval',default='1h')
    args=parser.parse_args()
    if sys.version_info < (3,12):
        print('Please select Python 3.12 or later in VS Code.')
        return 2
    from tools import analyze, current, m07, recorder, selected
    directory=os.getenv('CMISS_DATA_DIR') or recorder.DEFAULT
    try:
        check(directory)
    except ZoneInfoNotFoundError:
        print('Missing time zones. Run: python -m pip install tzdata')
        return 2
    if args.action=='check':
        print('OFFLINE CHECK PASSED | 19 assets | USDT | 5 venue adapters | private storage OK')
        return 0
    path=recorder.location(directory,'evaluation')
    totals=None
    if args.action=='sample':
        assets=list(dict.fromkeys(asset.upper() for asset in args.assets))
        if not set(assets)<=selected.REGISTRY.keys() or args.interval not in current.INTERVALS:
            parser.error('Use supported tickers and intervals, e.g. --assets BTC ETH --interval 1h')
        if args.keys:
            from getpass import getpass
            from tools.providers import AUTH
            if not sys.stdin.isatty():
                parser.error('Use an interactive terminal for optional keys.')
            for name in sorted({v[0] for v in AUTH.values()}):
                if not os.getenv(name):
                    key=getpass(name+' (Enter to skip): ').strip()
                    if key:
                        os.environ[name]=key
        os.environ.update(CMISS_DATA_DIR=str(path.parent),CMISS_SPLIT='evaluation')
        token=current.batch_limits.set(set())
        try:
            for asset in assets:
                result=analyze.analyze(asset,interval=args.interval)
                recorder.record(result,directory,'evaluation')
                print(asset,result['admission'],result['scenario_status'])
        finally:
            current.batch_limits.reset(token)
    elif args.action=='followup':
        with recorder.lock(path,'forward'):
            totals=m07.evaluate(path,retrieve=True)
    export(path,ROOT/f'CMISS-share-{time.time_ns()}.json',totals)
    return 0


if __name__=='__main__':
    try:
        raise SystemExit(main())
    except (OSError,ValueError,TypeError,LookupError,ArithmeticError,RuntimeError) as exc:
        print('Local check or export failed:',type(exc).__name__)
        raise SystemExit(1)
