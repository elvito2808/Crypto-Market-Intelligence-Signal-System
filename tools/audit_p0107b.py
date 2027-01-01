"""Independent audit of fixed P01-07 replay CSVs, source and accounting."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
from decimal import Decimal as D, localcontext
import hashlib
import json
from pathlib import Path

ASSETS = ('BTC', 'ETH', 'BNB')
STEP, DAY = 900, 86400
START, EVAL = 1758412800, 1767052800
DEV_END, VAL_END = EVAL + 219 * DAY, EVAL + 292 * DAY
ONE, CASH = D(1), D(10000)


def digest(file):
    with file.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def near(actual, expected):
    value = D(actual)
    assert abs(value - expected) <= D('1e-25') * max(ONE, abs(expected)), (value, expected)


def source(root, end):
    manifest = json.loads((root / 'manifest.json').read_bytes())
    raw = defaultdict(dict)
    for name, info in manifest['pages'].items():
        file = root / name
        assert digest(file) == info['sha256']
        assert info['end'] <= VAL_END and info['status'] == 200
        for stamp, o, c, h, low, vol, _ in json.loads(file.read_bytes())['data']:
            t = int(stamp) + STEP
            asset = info['symbol']
            if t <= end:
                assert t not in raw[asset] and info['start'] < t <= info['end']
                raw[asset][t] = tuple(map(D, (o, h, low, c, vol)))
    for asset in ASSETS:
        assert sorted(raw[asset]) == list(range(START + STEP, end + STEP, STEP))
    return raw


def averages(values, n, ema=False):
    a = sum(values[:n]) / n
    result = [None] * (n - 1) + [a]
    for value in values[n:]:
        a = (a * (n - 1) + value * 2) / (n + 1) if ema else (a * (n - 1) + value) / n
        result.append(a)
    return result


def technical(data):
    stamps = sorted(data)
    bars = [data[t] for t in stamps]
    closes = [b[3] for b in bars]
    ema9, ema21, ema50 = (averages(closes, n, True) for n in (9, 21, 50))
    gains, losses, ups, downs, ranges = [], [], [], [], []
    for a, b in zip(bars, bars[1:]):
        change = b[3] - a[3]
        gains.append(max(change, 0))
        losses.append(max(-change, 0))
        high, low = max(b[1] - a[1], 0), max(a[2] - b[2], 0)
        ups.append(high if high > low else 0)
        downs.append(low if low > high else 0)
        ranges.append(max(b[1], a[3]) - min(b[2], a[3]))
    gain, loss, up, down, atr = (averages(series, 14) for series in (gains, losses, ups, downs, ranges))
    dx = [100 * abs(a - b) / (a + b) if a + b else D(0) for a, b in zip(up[13:], down[13:])]
    adx = [None] * 14 + averages(dx, 14)
    flags = {}
    for i in range(599, len(stamps)):
        g, lo = gain[i - 1], loss[i - 1]
        rsi = 100 * g / (g + lo) if g + lo else D(50)
        bull = ema9[i] > ema21[i] > ema50[i] and bars[i-1][2] <= ema21[i-1] and closes[i] > ema9[i] and rsi > 50
        bear = ema9[i] < ema21[i] < ema50[i] and bars[i-1][1] >= ema21[i-1] and closes[i] < ema9[i] and rsi < 50
        flags[stamps[i]] = (bull, bear, closes[i-1] <= ema9[i-1], closes[i-1] >= ema9[i-1],
                            adx[i] > 25, atr[i-1])
    return flags


def signal(tech, stamp, side, variant, diagnostic):
    long, short, confirm_long, confirm_short, adx, atr = tech[stamp]
    trend, confirm = (long, confirm_long) if side == 1 else (short, confirm_short)
    return trend and (variant != 'C' or confirm) and (adx or diagnostic) and atr > 0


def adjusted(ref, side, rate):
    return ref * (ONE + side * rate)


def audit_trade(trade, data, tech, side, variant, rate, diagnostic, end):
    entered, exited = int(trade['entry_at']), int(trade['exit_at'])
    assert int(trade['signal_at']) == entered and entered <= exited <= end
    ref = data[entered + STEP][0]
    entry = adjusted(ref, side, rate)
    atr = tech[entered][-1]
    distance = min(D('1.5') * atr, D('.02') * entry)
    stop = entry - side * distance
    target = entry + side * (3 * atr if variant == 'A' else 2 * distance)
    for field, value in (('entry_ref', ref), ('entry_fill', entry), ('atr_signal', atr),
                         ('stop', stop), ('target', target)):
        near(trade[field], value)
    low = high = ref
    found = None
    for t in range(entered, end, STEP):
        o, h, lo, _, _ = data[t + STEP]
        if t > entered and side * (o - stop) <= 0:
            found = t, o, 'GAP_STOP', t + STEP
        elif t > entered and side * (o - target) >= 0:
            found = t, target, 'GAP_TARGET', t + STEP
        elif t > entered and signal(tech, t, -side, variant, diagnostic):
            found = t, o, 'OPPOSITE', t + STEP
        else:
            stop_hit = lo <= stop if side == 1 else h >= stop
            target_hit = h >= target if side == 1 else lo <= target
            if stop_hit:
                found = t + STEP, stop, 'BOTH_STOP' if target_hit else 'STOP', t + STEP
            elif target_hit:
                found = t + STEP, target, 'TARGET', t + STEP
        if found is not None:
            break
        low, high = min(low, lo), max(high, h)
    assert found and (found[0], found[2]) == (exited, trade['exit_reason'])
    _, exit_ref, reason, bar_end = found
    low, high = min(low, exit_ref), max(high, exit_ref)
    qty = D(trade['quantity'])
    exit_fill = adjusted(exit_ref, -side, rate)
    gross = side * (exit_ref - ref) * qty
    prefee = side * (exit_fill - entry) * qty
    entry_fee, exit_fee = entry * qty * rate, exit_fill * qty * rate
    net = prefee - entry_fee - exit_fee
    for field, value in (('exit_ref', exit_ref), ('exit_fill', exit_fill), ('entry_fee', entry_fee),
                         ('exit_fee', exit_fee), ('gross', gross), ('prefee', prefee), ('net', net),
                         ('spread', (gross - prefee) / 2), ('slippage', (gross - prefee) / 2),
                         ('mfe', max(D(0), side * ((high if side == 1 else low) / entry - 1))),
                         ('mae', min(D(0), side * ((low if side == 1 else high) / entry - 1)))):
        near(trade[field], value)
    assert int(trade['holding_minutes']) == (exited - entered) // 60
    if 'STOP' in reason:
        for n in (3, 5):
            probed = [data[t] for t in range(bar_end + STEP, bar_end + (n + 1) * STEP, STEP) if t <= end]
            expected = '' if len(probed) < n else str(any(x[1] >= target if side == 1 else x[2] <= target for x in probed))
            assert trade[f'post_stop_{n}'] == expected
    return entered, exited, entry, qty, net, entry_fee


def audit_book(out, label, metrics, raw, technicals, start, end):
    pieces = label.split('-')
    variant, direction = pieces[:2]
    diagnostic = pieces[-1] == 'diagnostic'
    rate = D('.001') * (ONE if diagnostic else D(pieces[2]))
    members = ASSETS if diagnostic or pieces[-1] == 'pooled' else (pieces[-1],)
    side = 1 if direction == 'long' else -1
    allowed = range(start + STEP, end - 12 * 3600, STEP)
    hits = sum(signal(technicals[s], t, side, variant, diagnostic) for s in members for t in allowed)
    count_no_adx = sum(signal(technicals[s], t, side, variant, True) for s in members for t in allowed)
    assert hits == metrics['signals'] and count_no_adx == metrics['signals_without_adx']
    with (out / f'{label}-trades.csv').open() as f:
        trades = list(csv.DictReader(f))
    assert len(trades) == metrics['resolved']
    unresolved = metrics['unresolved_positions']
    assert hits == len(trades) + len(unresolved) + sum(metrics['nonfills'].values())
    opens, exits_before, exits_after = defaultdict(list), defaultdict(list), defaultdict(list)
    for trade in trades:
        s = trade['symbol']
        assert s in members and trade['direction'] == direction
        a, b, px, q, net, fee = audit_trade(trade, raw[s], technicals[s], side, variant, rate, diagnostic, end)
        opens[a].append((s, px, q, fee, D(trade['stop']), D(trade['risk'])))
        exits = exits_before if trade['exit_reason'].startswith('GAP') or trade['exit_reason']=='OPPOSITE' else exits_after
        exits[b].append((s, px*q + net + fee))
    for pos in unresolved:
        s, a = pos['symbol'], pos['entry_at']
        px, q = D(pos['entry_fill']), D(pos['quantity'])
        fee = rate*px*q
        opens[a].append((s, px, q, fee, D(pos['stop']), None))
    cash, held = CASH, {}
    peak, peak30, dd, dd30, prev = CASH, CASH, D(0), D(0), CASH
    daily = []
    def mark(prices):
        total = cash
        for s, (px,q) in held.items():
            value = adjusted(prices[s], -side, rate)
            total += q * (px + side*(value-px) - value*rate)
        return total
    with (out / f'{label}-marks.csv').open() as f:
        marks = csv.DictReader(f)
        for t, row in zip(range(start, end, STEP), marks, strict=True):
            for s, change in exits_before[t]:
                assert s in held
                del held[s]
                cash += change
            for s, px, q, fee, stop, risk in sorted(opens[t], key=lambda x: ASSETS.index(x[0])):
                assert t in allowed and s not in held and len(held) < 5
                assert signal(technicals[s], t, side, variant, diagnostic)
                assert cash + D('1e-25') >= q * px + fee and q * px <= D(500) + D('1e-25')
                equity = mark({asset: raw[asset][t + STEP][0] for asset in members})
                adverse = adjusted(stop, -side, rate)
                loss = side*(px-adverse)+rate*(px+adverse)
                near(q, min(D(500)/px, max(D(0), equity)*D('.005')/loss))
                if risk is not None:
                    near(risk, loss*q)
                cash -= q * px + fee
                held[s] = px, q
            for s, change in exits_after[t + STEP]:
                assert s in held
                del held[s]
                cash += change
            close = t + STEP
            equity = mark({asset: raw[asset][close][3] for asset in members})
            assert close == int(row['close'])
            near(row['equity'], equity)
            peak = max(peak, equity)
            dd = max(dd, (peak-equity)/peak)
            if close % 1800 == 0:
                peak30 = max(peak30, equity)
                dd30 = max(dd30, (peak30-equity)/peak30)
            if close % DAY == 0:
                daily.append(equity/prev-1)
                prev = equity
    assert set(held) == {p['symbol'] for p in unresolved}
    near(metrics['final_mark'], equity)
    near(metrics['net_profit'], sum(D(t['net']) for t in trades))
    near(metrics['daily_mean'], sum(daily)/len(daily))
    near(metrics['drawdown'], dd)
    near(metrics['drawdown_30m'], dd30)
    for n in (3, 5):
        stops = [t[f'post_stop_{n}'] for t in trades if 'STOP' in t['exit_reason']]
        observed = metrics['post_stop'][str(n)]
        assert observed == {'eligible': len(stops)-stops.count(''), 'hits': stops.count('True'),
                            'censored': stops.count('')}


def audit(root, out):
    manifest = json.loads((out / 'manifest.json').read_bytes())
    assert manifest['source_manifest'] == digest(root / 'manifest.json')
    assert set(manifest['artifacts']) == {p.name for p in out.iterdir()} - {'manifest.json'}
    for name, sha in manifest['artifacts'].items():
        assert digest(out / name) == sha
    m = json.loads((out / 'metrics.json').read_bytes())
    assert m['phase'] == manifest['phase'] and m['production_authorized'] is False
    start, end = {'development': (EVAL, DEV_END), 'validation': (DEV_END, VAL_END)}[m['phase']]
    raw = source(root, end)
    with localcontext() as ctx:
        ctx.prec = 34
        signals = {s: technical(raw[s]) for s in ASSETS}
        assert len(m['results']) == 72 and len(m['no_adx_diagnostics']) == 6
        for label, metrics in m['results'].items():
            setup, group = label.split('/')
            audit_book(out, setup + '-' + group, metrics, raw, signals, start, end)
        for label, metrics in m['no_adx_diagnostics'].items():
            audit_book(out, label, metrics, raw, signals, start, end)
    print(m['phase'], '78 books audited, artifacts', len(manifest['artifacts']))


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    audit(args.source, args.output)
