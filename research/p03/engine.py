"""One offline technical decision batch at an explicit UTC cutoff."""
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal, localcontext, ROUND_HALF_EVEN
import hashlib
import json
from pathlib import Path
import re

from research.p01 import alpha
from tools.selected import REGISTRY

ROOT = Path(__file__).resolve().parents[2]
SYMBOLS = tuple(REGISTRY)
STRATEGIES = ('S01', 'S02', 'S03', 'S04', 'S05')
FRAMES = {1800: '30m', 3600: '1h', 14400: '4h'}
MARKET = 'KuCoin Spot'
CARD = 'v1.0-rc2'
SCHEMA = 'cmiss-v2-p03-1'
STATUSES = ('SIGNAL', 'NO_SETUP', 'INSUFFICIENT_DATA')
MAX_HOURS = dict(zip(STRATEGIES, (8, 12, 4, 8, 6)))
HORIZONS = dict(zip(STRATEGIES, ((2, 8), (3, 12), (1, 4), (2, 8), (1, 6))))
P02_MANIFEST = '195667b1c80ac1bb7f68d18810440be262ab894ba9ed03198742be8139ac5a72'
START, STOP = 1758412800, 1798588800


def utc(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def serialize(value):
    def decimal_string(item):
        if isinstance(item, Decimal) and item.is_finite():
            return str(item)
        raise TypeError('Expected JSON values and finite Decimals')
    return json.dumps(value, default=decimal_string, allow_nan=False, sort_keys=True,
                      separators=(',', ':'), ensure_ascii=True).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def identity(symbol, cutoff, strategy):
    return sha(serialize([strategy, CARD, MARKET, symbol + '-USDT', utc(cutoff), 'B']))


def validate_cutoff(cutoff):
    if type(cutoff) is not int or cutoff < 0 or cutoff % 1800:
        raise ValueError('INVALID_CUTOFF')
    try:
        utc(cutoff + 13 * 3600)
    except (ValueError, OverflowError, OSError) as exc:
        raise ValueError('INVALID_CUTOFF') from exc


class Synthetic:
    """Explicit test source. Each value is a mapping of frame sizes to candle rows."""

    identity = {'kind': 'synthetic'}

    def __init__(self, packets):
        if set(packets) - set(SYMBOLS):
            raise ValueError('OUT_OF_SCOPE_SYMBOL')
        self.packets = packets

    def load(self, symbol, step):
        if symbol not in self.packets:
            return None, 'SYMBOL_MISSING'
        packet = self.packets[symbol]
        if not isinstance(packet, dict):
            return None, 'INVALID_SYMBOL_PACKET'
        if step not in packet:
            return None, 'FRAME_MISSING'
        return packet[step], None


class Historical:
    """Only the independently accepted P02 manifest can admit a historical source."""

    def __init__(self, root):
        self.root = Path(root).resolve()
        raw = (self.root / 'manifest.json').read_bytes()
        if sha(raw) != P02_MANIFEST:
            raise ValueError('UNTRUSTED_DATASET')
        manifest = json.loads(raw)
        if (manifest['schema'] != 'cmiss-p02-1' or manifest['interval'] != [START, STOP]
                or set(manifest['symbols']) != set(SYMBOLS)
                or manifest['common_usable_slots'] != 17520
                or any(not self.complete(stats) for stats in manifest['symbols'].values())):
            raise ValueError('DATASET_COVERAGE')
        self.artifacts = manifest['artifacts']
        self.identity = {'kind': 'historical', 'schema': manifest['schema'],
                         'manifest_sha256': P02_MANIFEST}

    @staticmethod
    def complete(stats):
        return (stats['valid'] == 22320 and stats['rejected'] == stats['missing'] == 0
                and stats['bars_1h'] == 11160 and stats['bars_4h'] == 2790
                and stats['longest'] == 22320 and stats['warmup_at_evaluation_start'] is True
                and stats['usable_slots'] == 17520)

    def load(self, symbol, step):
        name = f'canonical/{symbol}/{FRAMES[step]}.jsonl'
        path = (self.root / name).resolve()
        if not path.is_relative_to(self.root):
            return None, 'SOURCE_PATH_REJECTED'
        try:
            raw = path.read_bytes()
        except FileNotFoundError:
            return None, 'SOURCE_FILE_MISSING'
        except OSError:
            return None, 'SOURCE_READ_FAILED'
        if sha(raw) != self.artifacts.get(name):
            return None, 'SOURCE_HASH_MISMATCH'
        try:
            return [json.loads(line) for line in raw.splitlines()], None
        except (ValueError, UnicodeError):
            return None, 'SOURCE_DECODE_FAILED'


def window(rows, step, cutoff, source_reason):
    expected = cutoff - cutoff % step
    first = expected - 599 * step
    report = dict(expected_end=expected, latest_end=None, valid=False, count=0,
                  window_sha256=None, source_reason=source_reason)
    if source_reason:
        return None, report
    if not isinstance(rows, (list, tuple)):
        report['source_reason'] = 'INVALID_FRAME_PACKET'
        return None, report
    selected, closed = [], []
    bad_stamp = False
    for row in rows:
        if not isinstance(row, (list, tuple)) or not row or type(row[0]) is not int:
            bad_stamp = True
            continue
        if row[0] <= cutoff:
            closed.append(row[0])
            if row[0] >= first:
                selected.append(row)
    report.update(latest_end=max(closed, default=None), count=len(selected))
    reason = None
    if bad_stamp:
        reason = 'INVALID_TIMESTAMP_TYPE'
    elif any(end % step for end in closed):
        reason = 'MISALIGNED_TIMESTAMP'
    elif len({row[0] for row in selected}) != len(selected):
        reason = 'DUPLICATE_TIMESTAMP'
    elif [row[0] for row in selected] != list(range(first, expected + 1, step)):
        reason = 'NONCONTIGUOUS_WINDOW'
    elif any(not valid_row(row) for row in selected):
        reason = 'INVALID_OHLCV'
    try:
        report['window_sha256'] = sha(serialize(selected))
    except (TypeError, ValueError):
        reason = reason or 'INVALID_OHLCV'
    report.update(valid=reason is None, source_reason=reason)
    return (selected if reason is None else None), report


def valid_row(row):
    if len(row) != 6 or not all(isinstance(value, str) for value in row[1:]):
        return False
    try:
        o, high, low, c, volume = map(Decimal, row[1:])
        return (all(value.is_finite() for value in (o, high, low, c, volume))
                and 0 < low <= min(o, c) <= max(o, c) <= high and volume >= 0)
    except ArithmeticError:
        return False


def signal_record(method, decision):
    with localcontext() as ctx:
        ctx.prec, ctx.rounding = 34, ROUND_HALF_EVEN
        reward_risk = (decision['target'] - decision['entry']) / decision['risk']
    invalidation = [{'operator': '<=', 'level': decision['invalidate']}]
    if method == 'S03':
        invalidation.append({'operator': '>=', 'level': decision['target']})
    return {key: decision[key] for key in ('id', 'entry', 'stop', 'target', 'risk',
            'review_at', 'valid_until', 'analysis_until')} | dict(
                direction='LONG', level_type='REFERENCE_ONLY', invalidation=invalidation,
                initial_horizon_hours=HORIZONS[method], max_holding_hours=MAX_HOURS[method],
                gross_reward_risk=reward_risk)


def evaluate(source, cutoff, code_revision, variant='B'):
    validate_cutoff(cutoff)
    if variant != 'B':
        raise ValueError('UNSUPPORTED_VARIANT')
    if not re.fullmatch('[a-f0-9]{40}', code_revision):
        raise ValueError('INVALID_REVISION')
    if type(source) not in (Synthetic, Historical):
        raise ValueError('UNTRUSTED_DATASET')
    if type(source) is Historical and not START < cutoff <= STOP:
        raise ValueError('OUTSIDE_DATASET')
    hashes = {name: sha((ROOT / 'docs/v2' / f'p01-{name}.md').read_bytes())
              for name in ('strategy-cards', 'evaluation-protocol')}
    records = []
    for symbol in SYMBOLS:
        inputs, reports = {}, {}
        for step, frame in FRAMES.items():
            rows, issue = source.load(symbol, step)
            inputs[step], reports[frame] = window(rows, step, cutoff, issue)
        state = None
        if all(rows is not None for rows in inputs.values()):
            state = alpha.prepare(inputs, cutoff)
            if state is None:
                raise RuntimeError(f'ENGINE_PREPARE_FAILED {symbol}')
            for step, frame in FRAMES.items():
                if alpha.inspect(state, step)['end'] != reports[frame]['expected_end']:
                    raise RuntimeError(f'ENGINE_FRAME_MISMATCH {symbol} {frame}')
        for method in STRATEGIES:
            features = alpha.features(state, method, variant)
            result = alpha.decide(method, variant, features, cutoff, symbol + '-USDT')
            key = identity(symbol, cutoff, method)
            record = dict(schema=SCHEMA, research_only=True, production_authorized=False,
                          market=MARKET, symbol=symbol, pair=symbol+'-USDT', cutoff_utc=utc(cutoff),
                          strategy=method, card_version=CARD, variant=variant, decision_id=key,
                          code_revision=code_revision, specification_hashes=hashes,
                          dataset=source.identity, frames=reports, features=features,
                          status=result['status'], reason=result['reason'])
            if result['status'] == 'SIGNAL':
                if result['id'] != key:
                    raise RuntimeError('ENGINE_ID_MISMATCH')
                record['signal'] = signal_record(method, result)
            records.append(record)
    return json.loads(serialize(records))


def summary(records):
    def counts(group):
        counts_by_status = Counter(item['status'] for item in group)
        return {status: counts_by_status[status] for status in STATUSES}

    groups = []
    for symbol in SYMBOLS:
        triggered = [row for row in records if row['symbol'] == symbol and row['status'] == 'SIGNAL']
        if len(triggered) > 1:
            first = triggered[0]
            key = [MARKET, first['pair'], first['cutoff_utc'], CARD, 'B']
            groups.append(dict(symbol=symbol, risk_group_id=sha(serialize(key)),
                               signal_ids=[row['decision_id'] for row in triggered]))
    return dict(expected_keys=len(SYMBOLS)*len(STRATEGIES),
                observed_unique_keys=len({row['decision_id'] for row in records}),
                missing=[], extra=[], conflicting=[], by_status=counts(records),
                by_symbol={s: counts(row for row in records if row['symbol'] == s) for s in SYMBOLS},
                by_strategy={s: counts(row for row in records if row['strategy'] == s) for s in STRATEGIES},
                overlap=groups)
