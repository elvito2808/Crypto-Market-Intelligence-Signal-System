"""Lossless synthetic input definitions. No imports from evaluators."""
import hashlib
import json
from datetime import datetime
from decimal import Decimal as D

T = int(datetime.fromisoformat('2026-01-01T10:30:00Z').timestamp())
STEPS = (1800, 3600, 14400)
METHODS = ('S01', 'S02', 'S03', 'S04', 'S05')
SYMBOLS = 'BTC ETH SOL BNB ADA LINK XRP TRX DOGE LTC SUI HBAR UNI ICP ARB FIL VET SEI TIA'.split()


def digest(data):
    return hashlib.sha256(json.dumps(data, separators=(',', ':'), default=str).encode()).hexdigest()


def series(step, name):
    end = T - T % step
    rows = []
    for i in range(600):
        c, span, volume = D(100), D(1), 10
        if name == 'R02':
            span = D(0)
        elif name == 'R06':
            c += i
        elif name == 'R07':
            c += 599-i
        elif name == 'R09':
            volume = 0
        elif name == 'R10':
            c += D(i % 17)/10
            span = D('.5')
            volume += i % 5
        elif name in METHODS:
            if step != 1800 and name != 'S05' and i == 599:
                c = D(101)
            elif step == 1800:
                if name == 'S02' and i >= 596:
                    c = D(('101', '100.5', '100.1', '101')[i-596])
                if i == 599:
                    if name in ('S01', 'S04'):
                        c, volume = D(104), 15
                    if name == 'S03':
                        c = D(94)
                    if name == 'S05':
                        c = D('99.5')
        hi, lo = c+span, c-span
        if i == 599 and name == 'R08':
            hi, lo = 102, 98
        rows.append([end-(599-i)*step, *map(str, (c, hi, lo, c, volume))])
    return rows


def cases():
    for name in ('R01', 'R02', 'R06', 'R07', 'R08', 'R09', 'R10', *METHODS):
        yield name, {step: series(step, name) for step in STEPS}
    for step in STEPS:
        for fault in ('short', 'duplicate', 'gap', 'reverse', 'high', 'low',
                      'negative', 'nan', 'misaligned', 'zero', 'infinity', 'stale'):
            frames = {k: series(k, 'R01') for k in STEPS}
            rows = frames[step]
            if fault == 'short':
                rows.pop(0)
            elif fault == 'duplicate':
                rows[10] = rows[9][:]
            elif fault == 'gap':
                for row in rows[:10]:
                    row[0] -= step
            elif fault == 'reverse':
                rows.reverse()
            elif fault == 'misaligned':
                rows[10][0] += 1
            elif fault == 'stale':
                for row in rows:
                    row[0] -= step
                rows.append([rows[-1][0]+2*step, *rows[-1][1:]])
            else:
                col, value = dict(high=(2,'99'), low=(3,'101'), negative=(5,'-1'),
                                  nan=(4,'NaN'), zero=(3,'0'), infinity=(5,'Infinity'))[fault]
                rows[10][col] = value
            prefix = 'R03' if fault == 'short' else 'R04'
            yield f'{prefix}-{step}-{fault}', frames
    for name in ('R10', 'S01'):
        frames = {k: series(k, name) for k in STEPS}
        for step, rows in frames.items():
            rows.append([rows[-1][0]+step, '900', '901', '899', '900', '90'])
        yield 'R05-'+name, frames


if __name__ == '__main__':
    print(json.dumps({k: digest(v) for k,v in cases()}, indent=2))
