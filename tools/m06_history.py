"""Frozen offline study. Only the two receipt-time snapshots represent system decisions."""
import json
from collections import Counter
from decimal import Decimal as D, localcontext, Context
from email.utils import parsedate_to_datetime
from pathlib import Path

from tools import m05_sol_case as first, m05_validation as second
from tools.indicators import calculate
from tools.kucoin import utc
from tools.m04_contract import DOMAINS, _time
from tools.m05_archive_audit import audit
from tools.m05_capture_check import check
from tools.m05_domains import require
from tools.market_data import Query, normalize

ROOT = first.ROOT.parent / 'm06-validation'
GRIDS = {'1h': ('1hour', 3600), '30m': ('30min', 1800), '5m': ('5', 300), '1m': ('1', 60)}


def grid(base, interval):
    suffix, step = GRIDS[interval]
    name = base + suffix
    if step >= 1800:
        records, raw = first.read_capture(first.ROOT)
        rows = json.loads(raw[name])['data']
        end = first.END
    else:
        records = second.load(second.ROOT, 'manifest')
        rows = second.load(second.ROOT, 'facts')[name]
        end = second.END
    received = records[name]['received_at']
    require(_time(received).timestamp() >= end, 'INCOMPLETE')
    q = Query(base, 'USDT', interval, end-64*step, end, int(_time(received).timestamp()))
    _, bars, _ = normalize(((int(t), o, h, low, c, v, a) for t, o, c, h, low, v, a in rows), q)
    by_time = {b['open_at']: b for b in bars}
    return received, [by_time.get(utc(t)) for t in range(q.start, end, step)]


def metrics(bars, interval, base='SOL'):
    result = calculate(dict(schema_version='0.2', market='spot', interval=interval,
                            window_start=bars[0]['open_at'], window_end_exclusive=bars[-1]['close_at'],
                            as_of=bars[-1]['close_at'], pair=base+'-USDT', price_unit='USDT/'+base,
                            identity_status='research', sources=[dict(source_id='kucoin', status='OK',
                                                                       candles=bars)]))
    source = result['sources'][0]
    require(source['status'] == 'OK', 'INVALID_SERIES')
    return source['metrics']


def decision(history, interval, at):
    if None in history or len(history) < 34:
        return dict(state='INSUFFICIENT')
    require(_time(history[-1]['close_at']) == _time(at), 'WRONG_CUTOFF')
    m = metrics(history, interval)
    price, prev = (D(b['close']) for b in history[-1:-3:-1])
    atr, ema, hist, rsi = (D(m[k][-1]) for k in ('atr14','ema20','macd_histogram','rsi14'))
    setup = price > max(prev, ema) and hist > 0 and atr > 0 and D(history[-1]['base_volume']) > 0
    candidate = setup and rsi > 50
    result = dict(state='CANDIDATE' if candidate else 'ABSTAIN', rsi45=setup and rsi > 45,
                  rsi55=setup and rsi > 55, rsi14=rsi, ema20=ema, histogram=hist)
    if candidate:
        result.update(trigger=price, stop=price-atr, target=price+2*atr)
    return result


def outcome(proposal, bar, start, end):
    if not bar:
        return dict(outcome='INDETERMINATE')
    require(bar['open_at'] == start and bar['close_at'] == end and bar['closed'] is True, 'EXIT_WINDOW')
    o, h, low, c = (D(bar[k]) for k in ('open','high','low','close'))
    p, s, t = (proposal[k] for k in ('trigger','stop','target'))
    require(0 < s < p < t and 0 < low <= min(o,c) <= max(o,c) <= h, 'INVALID_LEVELS')
    if o <= s or o >= t:
        return dict(outcome='INDETERMINATE')
    if h < p:
        return dict(outcome='UNTRIGGERED')
    if o < p and (low <= s or h >= t):
        return dict(outcome='INDETERMINATE')
    if low <= s:
        status, exit_price = 'STOPPED', s
    elif h >= t:
        status, exit_price = 'TARGET', t
    else:
        status, exit_price = 'EXPIRED', c
    return dict(outcome=status, entry=max(o,p), exit=exit_price)


def net(entry, exit_price, slip):
    rate = D(10+slip)/10000
    return (exit_price*(1-rate)-entry*(1+rate))/entry


def average(values):
    return sum(values)/len(values) if values else None


def summary(events, slip, benchmark=None):
    trades = [net(e['entry'], e['exit'], slip) for e in events if 'entry' in e]
    counts = Counter(e.get('outcome') for e in events if 'outcome' in e)
    n = len(trades)
    gains, losses = [v for v in trades if v > 0], [v for v in trades if v < 0]
    equity = peak = D(1)
    drawdown = D(0)
    for value in trades:
        equity *= 1+value
        peak = max(peak, equity)
        drawdown = max(drawdown, 1-equity/peak)
    complete = not counts['INDETERMINATE'] and all(e['state'] != 'INSUFFICIENT' for e in events)
    stats = dict(win_rate=None, mean_gain=None, mean_loss=None, expectancy=None,
                 profit_factor=None, wilson95=None)
    if n >= 5:
        z, p = D('1.96'), D(len(gains))/n
        center = p + z*z/(2*n)
        half = z*((p*(1-p)+z*z/(4*n))/n).sqrt()
        stats.update(win_rate=p, mean_gain=average(gains), mean_loss=average(losses),
                     expectancy=average(trades), profit_factor=sum(gains)/abs(sum(losses)) if losses else None,
                     wilson95=[(center+x)/(1+z*z/n) for x in (-half, half)])
    return dict(resolved_trades=n, wins=len(gains), losses=len(losses), outcomes=dict(counts), **stats,
                activation=D(n)/sum(counts.values()) if counts and not counts['INDETERMINATE'] else None,
                exposure=D(n)/len(events) if complete and events else None,
                net_return=equity-1 if n and complete else None,
                max_drawdown=drawdown if n and complete else None,
                buy_hold=net(*benchmark, slip) if benchmark else None)


def study(interval, shorter=None):
    receipt, bars = grid('SOL', interval)
    step = GRIDS[interval][1]
    sub = grid('SOL', shorter)[1] if shorter else []
    events = []
    start = int(_time(bars[0]['open_at']).timestamp())
    for i in range(34, 64):
        at, end = utc(start+i*step), utc(start+(i+1)*step)
        event = decision(bars[:i], interval, at)
        event.update(at=at, expiry=end, forward_observed=bars[i] is not None)
        if shorter:
            idx = next((j for j, b in enumerate(sub) if b and b['close_at'] == at), None)
            event['confirmation'] = decision(sub[:idx+1], shorter, at)['state'] if idx is not None else 'INSUFFICIENT'
        if event['state'] == 'CANDIDATE':
            event.update(outcome(event, bars[i], at, end))
            if 'entry' in event:
                event['net'] = net(event['entry'], event['exit'], 5)
        events.append(event)
    benchmark = (D(bars[34]['open']), D(bars[-1]['close'])) if None not in bars[34:] else None
    return dict(received_at=receipt, start=utc(start), slots=len(bars), available=sum(bool(b) for b in bars),
                states=dict(Counter(e['state'] for e in events)),
                sensitive={k:sum(e.get(k,False) for e in events) for k in ('rsi45','rsi55')},
                paired=sum(e.get('confirmation','INSUFFICIENT')!='INSUFFICIENT' and
                           e['state']!='INSUFFICIENT' for e in events) if shorter else None,
                confirmed=sum(e.get('confirmation')==e['state']=='CANDIDATE' for e in events) if shorter else None,
                costs={str(s):summary(events,s,benchmark) for s in (0,5,10)}, events=events)


def admission(records, cutoff):
    late = []
    for key, r in records.items():
        require(r['url'].startswith('https://') and _time(r['started_at']) <= _time(r['received_at'])
                and (r['http']==200) == (r['outcome']=='RECEIVED'), 'BAD_RECORD')
        if _time(r['received_at']) > _time(cutoff):
            require(r.get('phase') != 'case' and 'phase' in r, 'FUTURE_EVIDENCE')
            late.append(key)
        else:
            require(r.get('phase','case') == 'case', 'BAD_PHASE')
    return late


def manifest(workspace=Path('/workspace')):
    with localcontext(Context(prec=28)):
        return _manifest(workspace)


def _manifest(workspace):
    original = audit(workspace)
    current = check(workspace)
    records, tracked = first.read_capture(first.ROOT)
    copies = 0
    for key, body in tracked.items():
        row = records[key]
        path = workspace/row['archive']/(row['name']+'.raw')
        if path.is_file():
            require(path.read_bytes() == body, 'LOCAL_COPY_DRIFT')
            copies += 1
    batches = []
    for rows, cutoff, missing in [(records, '2026-12-20T21:01:39.684274Z',
                                   [k for k,v in original.items() if v == 'UNAVAILABLE']),
                                  (second.load(second.ROOT,'manifest'), second.CUTOFF, current['unavailable'])]:
        late = admission(rows, cutoff)
        delays = {k:int((_time(r['received_at'])-parsedate_to_datetime(r['server_date'])).total_seconds())
                  for k,r in rows.items() if r.get('server_date')}
        batches.append(dict(cutoff=cutoff, server_lag_over_60s={k:v for k,v in delays.items() if v>60},
                            server_ahead=[k for k,v in delays.items() if v<0],
                            missing_server_date=sorted(rows.keys()-delays.keys()), http=dict(Counter(r['http'] for r in rows.values())),
                            raw_verified=len(rows)-len(missing), manifest_only=missing,
                            excluded_late=late, eligible_by_time=len(rows)-len(late)))
    return dict(first=first.PIN, retained=len(tracked), matching_local_duplicates=copies, second=second.PINS, batches=batches,
                protocol=first.digest((ROOT/'historical-evaluation-protocol.md').read_bytes()))


def evaluate():
    with localcontext(Context(prec=28)):
        return _evaluate()


def _evaluate():
    reports = []
    for root, r in [(first.ROOT, first.replay_case()), (second.ROOT, second.replay())]:
        require(json.dumps(r, indent=2)+'\n' == (root/'report.json').read_text(), 'REPORT_DRIFT')
        domains = {v['domain']:[v['status'],v['direction'],v['rationale']] for v in r['domain_assessments']}
        require(set(domains)==set(DOMAINS) and len(r['domain_assessments'])==8 and
                r['scenario_status']==r['replay_scenario_status']=='NO_SIGNAL' and
                not r['production_authorized'] and r['offline_hypothesis'] is None, 'SYSTEM_DRIFT')
        reports.append(dict(at=r['as_of'], domains=domains, coverage=r['source_coverage'],
                            outcomes=r['source_outcomes'], reasons=r['missing_data'], scenario=None,
                            decision=r['scenario_status'], subsequent=None))
    with localcontext(Context(prec=40)):
        research = {k:study(k, {'1h':'30m','5m':'1m'}.get(k)) for k in GRIDS}
    return dict(system=dict(records=reports, decisions=len(reports), no_signal_rate=1,
                            conditional_rate=0, cash=0, **summary([{'state':'ABSTAIN'}]*len(reports),5)),
                retrospective_only=research)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--manifest', action='store_true')
    print(json.dumps(manifest() if parser.parse_args().manifest else evaluate(), indent=2, default=str))
