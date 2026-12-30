"""Publish a complete cutoff batch using an exclusive same-directory link."""
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal
import json
import os
import re
from pathlib import Path
import tempfile

from . import engine


class PublicationError(RuntimeError):
    def __init__(self, status, **diagnostic):
        self.status = status
        self.diagnostic = diagnostic
        super().__init__(status)


def valid_details(row, cutoff):
    frames, hashes, source = row['frames'], row['specification_hashes'], row['dataset']
    if (not isinstance(frames, dict) or set(frames) != set(engine.FRAMES.values())
            or not isinstance(hashes, dict) or set(hashes) != {'strategy-cards','evaluation-protocol'}
            or not all(isinstance(value, str) and re.fullmatch('[a-f0-9]{64}', value)
                       for value in hashes.values())
            or not isinstance(row['code_revision'], str)
            or not re.fullmatch('[a-f0-9]{40}', row['code_revision'])
            or source not in ({'kind': 'synthetic'}, {'kind': 'historical',
                'schema': 'cmiss-p02-1', 'manifest_sha256': engine.P02_MANIFEST})
            or row['features'] is not None and not isinstance(row['features'], dict)):
        return False
    expected_fields = {'expected_end','latest_end','valid','count','window_sha256','source_reason'}
    for step, name in engine.FRAMES.items():
        frame = frames[name]
        if (not isinstance(frame, dict) or set(frame) != expected_fields
                or type(frame['valid']) is not bool
                or type(frame['expected_end']) is not int
                or frame['expected_end'] != cutoff-cutoff%step
                or type(frame['count']) is not int or frame['count'] < 0
                or (frame['latest_end'] is not None and
                    (type(frame['latest_end']) is not int or frame['latest_end'] > cutoff))
                or (frame['window_sha256'] is not None and
                    (not isinstance(frame['window_sha256'], str) or
                     not re.fullmatch('[a-f0-9]{64}', frame['window_sha256'])))):
            return False
        if frame['valid']:
            if (frame['count'] != 600 or frame['latest_end'] != frame['expected_end']
                    or frame['source_reason'] is not None or frame['window_sha256'] is None):
                return False
        elif (not isinstance(frame['source_reason'], str)
              or row['status'] != 'INSUFFICIENT_DATA' or row['features'] is not None):
            return False
    return True


def validate_decision(row, cutoff):
    """Check that the immutable decision is consistent with the frozen evidence.

    This checks internal consistency, not authenticity of caller-supplied data.
    Historical authenticity is bounded by the admitted manifest and frame loader.
    """
    method = row['strategy']
    features = row['features']
    all_valid = all(frame['valid'] for frame in row['frames'].values())
    if not all_valid:
        if features is not None:
            raise PublicationError('INVALID_RECORD', decision_id=row['decision_id'])
        decoded = None
    else:
        required = set(engine.alpha._REQUIRED[method].split())
        boolean_fields = {'up', 'trend', 'touch', 'above', 'down', 'range'}
        if not isinstance(features, dict) or set(features) != required:
            raise PublicationError('INVALID_RECORD', decision_id=row['decision_id'])
        decoded = {}
        for name, value in features.items():
            if name in boolean_fields and type(value) is bool:
                decoded[name] = value
            elif name not in boolean_fields and value is None:
                # The frozen feature evaluator emits None for undefined indicators.
                decoded[name] = None
            elif name not in boolean_fields and type(value) is str:
                try:
                    number = Decimal(value)
                except ArithmeticError as exc:
                    raise PublicationError('INVALID_RECORD', decision_id=row['decision_id']) from exc
                if not number.is_finite() or str(number) != value:
                    raise PublicationError('INVALID_RECORD', decision_id=row['decision_id'])
                decoded[name] = number
            else:
                raise PublicationError('INVALID_RECORD', decision_id=row['decision_id'])
    try:
        decision = engine.alpha.decide(method, 'B', decoded, cutoff, row['pair'])
        if (row['status'], row['reason']) != (decision['status'], decision['reason']):
            raise PublicationError('INVALID_DECISION', decision_id=row['decision_id'])
        if row['status'] == 'SIGNAL':
            expected = engine.signal_record(method, decision)
            if engine.serialize(row['signal']) != engine.serialize(expected):
                raise PublicationError('INVALID_SIGNAL', decision_id=row['decision_id'])
    except (ArithmeticError, KeyError, TypeError, ValueError) as exc:
        raise PublicationError('INVALID_RECORD', decision_id=row['decision_id']) from exc


def validate(records, cutoff):
    expected = [(s, m) for s in engine.SYMBOLS for m in engine.STRATEGIES]
    if not isinstance(records, list) or not all(isinstance(row, dict) for row in records):
        raise PublicationError('INVALID_BATCH')
    actual = [(row.get('symbol'), row.get('strategy')) for row in records]
    if any(not all(isinstance(value, str) for value in key) for key in actual):
        raise PublicationError('INVALID_BATCH_KEY')
    if actual != expected:
        raise PublicationError('INVALID_BATCH_KEYS', missing=sorted(set(expected)-set(actual)),
                               extra=sorted(set(actual)-set(expected)),
                               duplicate=sorted(key for key,n in Counter(actual).items() if n > 1))
    provenance = ('code_revision', 'specification_hashes', 'dataset')
    expected_hashes = {name: engine.sha((engine.ROOT / 'docs/v2' / f'p01-{name}.md').read_bytes())
                       for name in ('strategy-cards', 'evaluation-protocol')}
    symbol_frames = {}
    required = {'frames', 'features', 'reason', *provenance}
    for (symbol, strategy), row in zip(expected, records):
        decision_id = engine.identity(symbol, cutoff, strategy)
        fields = dict(schema=engine.SCHEMA, research_only=True, production_authorized=False,
                      market=engine.MARKET, pair=symbol+'-USDT', cutoff_utc=engine.utc(cutoff),
                      card_version=engine.CARD, variant='B', decision_id=decision_id)
        reasons = {'SIGNAL': ('TRIGGERED',), 'NO_SETUP': ('CONDITIONS_FALSE','LEVEL_GEOMETRY'),
                   'INSUFFICIENT_DATA': ('DATA_INVALID',)}
        status = row.get('status')
        if (not required.issubset(row)
                or any(type(row.get(k)) is not type(v) or row[k] != v for k,v in fields.items())
                or not isinstance(status, str) or row.get('reason') not in reasons.get(status, ())
                or any(row[k] != records[0][k] for k in provenance) or not valid_details(row, cutoff)):
            raise PublicationError('INVALID_RECORD', decision_id=decision_id)
        if row['specification_hashes'] != expected_hashes:
            raise PublicationError('INVALID_SPECIFICATION_HASH', decision_id=decision_id)
        if symbol in symbol_frames and symbol_frames[symbol] != row['frames']:
            raise PublicationError('INCONSISTENT_SYMBOL_FRAMES', decision_id=decision_id)
        symbol_frames[symbol] = row['frames']
        signal = row.get('signal')
        if status == 'SIGNAL':
            if not isinstance(signal, dict) or signal.get('id') != decision_id or not {
                'entry', 'stop', 'target', 'risk', 'review_at', 'valid_until', 'analysis_until',
                'invalidation', 'direction', 'level_type', 'initial_horizon_hours',
                'max_holding_hours', 'gross_reward_risk',
            }.issubset(signal):
                raise PublicationError('INVALID_SIGNAL', decision_id=decision_id)
        elif 'signal' in row:
            raise PublicationError('UNEXPECTED_SIGNAL', decision_id=decision_id)
        if set(row) != set(fields) | required | {'symbol','strategy','status'} | (
                {'signal'} if status == 'SIGNAL' else set()):
            raise PublicationError('UNEXPECTED_RECORD_FIELDS', decision_id=decision_id)
        validate_decision(row, cutoff)


def content(records, cutoff):
    validate(records, cutoff)
    return dict(schema=engine.SCHEMA, cutoff_utc=engine.utc(cutoff), variant='B',
                records=records, summary=engine.summary(records))


def read_existing(path, cutoff):
    try:
        raw = path.read_bytes()
        prior = json.loads(raw)
        stored = content(prior['records'], cutoff)
        fingerprint = engine.sha(engine.serialize(stored))
        generated = datetime.fromisoformat(prior['generated_at'])
        envelope = stored | {'fingerprint': fingerprint, 'generated_at': prior['generated_at']}
        if (generated.utcoffset() != timezone.utc.utcoffset(None)
                or raw != engine.serialize(envelope) + b'\n'):
            raise ValueError('EXISTING_BATCH_INTEGRITY')
        return prior
    except (OSError, ValueError, TypeError, KeyError, PublicationError) as exc:
        raise PublicationError('CORRUPT_EXISTING_BATCH') from exc


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def publish(root, cutoff, records, *, clock=lambda: datetime.now(timezone.utc)):
    engine.validate_cutoff(cutoff)
    root = Path(root).resolve()
    if root.is_relative_to(engine.ROOT) or engine.ROOT.is_relative_to(root):
        raise PublicationError('LEDGER_MUST_BE_OUTSIDE_REPO')
    # Validate, hash and publish one snapshot even if callers later mutate their input.
    records = deepcopy(records)
    batch = content(records, cutoff)
    fingerprint = engine.sha(engine.serialize(batch))
    path = root / f'{cutoff}-B.json'

    def reconcile():
        prior = read_existing(path, cutoff)
        if prior['fingerprint'] != fingerprint:
            differing = [row['decision_id'] for row, old in zip(records, prior['records']) if row != old]
            raise PublicationError('CONTENT_CONFLICT', conflicting=differing)
        sync_directory(root)
        return dict(publication='UNCHANGED', fingerprint=fingerprint, summary=batch['summary'])

    try:
        root.mkdir(parents=True, exist_ok=True)
        if path.exists():
            return reconcile()
        now = clock()
        if now.tzinfo is None or now.utcoffset() is None:
            raise PublicationError('INVALID_GENERATION_CLOCK')
        batch.update(generated_at=now.astimezone(timezone.utc).isoformat(), fingerprint=fingerprint)
        data = engine.serialize(batch) + b'\n'
        with tempfile.NamedTemporaryFile(dir=root, prefix='.pending-', delete=False) as handle:
            pending = Path(handle.name)
            try:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
                handle.close()
                try:
                    os.link(pending, path)
                except FileExistsError:
                    return reconcile()
                sync_directory(root)
            finally:
                pending.unlink(missing_ok=True)
        return dict(publication='CREATED', fingerprint=fingerprint, summary=batch['summary'])
    except OSError as exc:
        raise PublicationError('PUBLICATION_IO_ERROR') from exc
