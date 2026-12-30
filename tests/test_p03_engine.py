import copy
from datetime import datetime, timezone
from decimal import Decimal
import json

import pytest

from research.p01 import beta, fixtures
from research.p03 import engine, ledger

T = fixtures.T
REVISION = 'a' * 40


def packet(name):
    return {step: fixtures.series(step, name) for step in engine.FRAMES}


@pytest.fixture(scope='module')
def complete():
    data = {s: packet('S01') for s in engine.SYMBOLS}
    return data, engine.evaluate(engine.Synthetic(data), T, REVISION)


def test_complete_grid_and_overlap(complete):
    _, rows = complete
    assert [(r['symbol'], r['strategy']) for r in rows] == [
        (s,m) for s in engine.SYMBOLS for m in engine.STRATEGIES]
    assert len({r['decision_id'] for r in rows}) == 95
    result = engine.summary(rows)
    assert result['by_status'] == {'SIGNAL': 57, 'NO_SETUP': 38, 'INSUFFICIENT_DATA': 0}
    assert len(result['overlap']) == 19
    assert len({d['risk_group_id'] for d in result['overlap']}) == 19
    assert sum(len(d['signal_ids']) for d in result['overlap']) == 57
    assert all(r['production_authorized'] is False for r in rows)


def test_isolated_symbol_missing(complete):
    data, rows = complete
    partial = dict(data)
    del partial['LINK']
    new = engine.evaluate(engine.Synthetic(partial), T, REVISION)
    assert len(new) == 95
    assert [r for r in new if r['symbol'] != 'LINK'] == [r for r in rows if r['symbol'] != 'LINK']
    failed = [r for r in new if r['symbol'] == 'LINK']
    assert len(failed) == 5
    assert all(r['status'] == 'INSUFFICIENT_DATA' and r['reason'] == 'DATA_INVALID'
               and 'signal' not in r and r['frames']['30m']['source_reason'] == 'SYMBOL_MISSING'
               for r in failed)


def test_all_no_setup():
    flat = packet('R01')
    rows = engine.evaluate(engine.Synthetic(dict.fromkeys(engine.SYMBOLS, flat)), T, REVISION)
    assert engine.summary(rows)['by_status']['NO_SETUP'] == 95
    assert all('signal' not in row for row in rows)


@pytest.mark.parametrize('method',engine.STRATEGIES)
def test_positive_and_reference(method):
    data = packet(method)
    rows = engine.evaluate(engine.Synthetic({'BTC': data}), T, REVISION)
    record = next(r for r in rows if r['strategy'] == method and r['symbol'] == 'BTC')
    state = beta.prepare(data,T)
    reference = beta.decide(method,'B',beta.features(state,method,'B'),T,'BTC-USDT')
    assert record['status'] == reference['status'] == 'SIGNAL'
    signal = record['signal']
    assert signal['id'] == reference['id']
    for field in ('entry','stop','target','risk'):
        expected = reference[field]
        assert abs(Decimal(signal[field])-expected) <= Decimal('1e-10')*max(1,abs(expected))
    for field in ('review_at','valid_until','analysis_until'):
        assert signal[field] == reference[field]
    assert signal['invalidation'][0]['operator'] == '<='
    assert Decimal(signal['invalidation'][0]['level']) == reference['invalidate']
    if method == 'S03':
        assert signal['invalidation'][1] == {'operator': '>=', 'level': signal['target']}
    assert all(row['status'] == 'INSUFFICIENT_DATA' for row in rows[5:])


@pytest.mark.parametrize('method,index,field', [
    ('S01',0,'c'),('S02',1,'rsi'),('S03',2,'rsi'),('S04',3,'c'),('S05',4,'low'),
])
def test_exact_boundary(method,index,field,monkeypatch):
    golden = json.loads((engine.ROOT/'docs/v2/p01-preliminary-check.json').read_text(),
                        parse_int=Decimal, parse_float=Decimal)
    data = golden['fixtures'][index]
    boundary = {'S01': data.get('h'), 'S02': Decimal(50), 'S03': Decimal(10),
                'S04': data.get('u'), 'S05': data.get('a')}[method]
    features = engine.alpha.features
    monkeypatch.setattr(engine.alpha,'features',
                        lambda state,s,v: data | {field: boundary} if state and s == method
                        else features(state,s,v))
    rows = engine.evaluate(engine.Synthetic({'BTC':packet(method)}),T,REVISION)
    target = rows[index]
    assert target['strategy'] == method and target['status'] == 'NO_SETUP'
    assert target['reason'] == 'CONDITIONS_FALSE' and 'signal' not in target


def test_future_mutation_is_byte_stable():
    good = packet('S01')
    changed = copy.deepcopy(good)
    for step, rows in changed.items():
        rows.append([T+step, 'invalid future values'])
        rows.insert(0,[T+1, None])
    first = engine.evaluate(engine.Synthetic({'BTC':good}),T,REVISION)
    second = engine.evaluate(engine.Synthetic({'BTC':changed}),T,REVISION)
    assert engine.serialize(first) == engine.serialize(second)
    assert {name: d['latest_end'] for name,d in first[0]['frames'].items()} == {
        '30m': T, '1h': T-T%3600, '4h': T-T%14400}


@pytest.mark.parametrize('mutation,reason', [
    (lambda frame: frame.insert(0,frame[0]), 'DUPLICATE_TIMESTAMP'),
    (lambda frame: frame.pop(7), 'NONCONTIGUOUS_WINDOW'),
    (lambda frame: frame.append([T]), 'MISALIGNED_TIMESTAMP'),
    (lambda frame: frame.append([str(T)]), 'INVALID_TIMESTAMP_TYPE'),
    (lambda frame: frame[0].__setitem__(1,'NaN'), 'INVALID_OHLCV'),
])
def test_frame_faults(mutation,reason):
    data = packet('S01')
    mutation(data[3600])
    rows = engine.evaluate(engine.Synthetic({'BTC':data}),T,REVISION)
    assert all(r['status']=='INSUFFICIENT_DATA' and r['frames']['1h']['source_reason']==reason
               and r['frames']['30m']['valid'] for r in rows[:5])


def test_exceptions_are_explicit(tmp_path, monkeypatch):
    with pytest.raises(ValueError,match='INVALID_CUTOFF'):
        engine.evaluate(engine.Synthetic({}),T+1,REVISION)
    with pytest.raises(ValueError,match='OUT_OF_SCOPE_SYMBOL'):
        engine.Synthetic({'XZY': {}})
    with pytest.raises(ValueError,match='UNSUPPORTED_VARIANT'):
        engine.evaluate(engine.Synthetic({}),T,REVISION,'L')
    (tmp_path/'manifest.json').write_text('{}')
    with pytest.raises(ValueError,match='UNTRUSTED_DATASET'):
        engine.Historical(tmp_path)
    monkeypatch.setattr(engine.alpha,'prepare',lambda *_: None)
    with pytest.raises(RuntimeError,match='ENGINE_PREPARE_FAILED'):
        engine.evaluate(engine.Synthetic({'BTC':packet('S01')}),T,REVISION)


def test_historical_admission_and_mixed_source(tmp_path,monkeypatch):
    from research.p02.history import encode
    stats = dict(valid=22320, rejected=0, missing=0, bars_1h=11160, bars_4h=2790,
                 longest=22320, warmup_at_evaluation_start=True, usable_slots=17520)
    artifacts = {}
    for step,name in engine.FRAMES.items():
        path = tmp_path/f'canonical/BTC/{name}.jsonl'
        path.parent.mkdir(parents=True,exist_ok=True)
        data = b''.join(encode(row) for row in packet('S01')[step])
        path.write_bytes(data)
        artifacts[str(path.relative_to(tmp_path))] = engine.sha(data)
    manifest = dict(schema='cmiss-p02-1',interval=[engine.START,engine.STOP],common_usable_slots=17520,
                    symbols=dict.fromkeys(engine.SYMBOLS,stats),artifacts=artifacts)
    raw = encode(manifest)
    (tmp_path/'manifest.json').write_bytes(raw)
    monkeypatch.setattr(engine,'P02_MANIFEST',engine.sha(raw))
    source = engine.Historical(tmp_path)
    baseline = engine.evaluate(source,T,REVISION)
    assert baseline[0]['status'] == 'SIGNAL' and baseline[5]['status'] == 'INSUFFICIENT_DATA'
    (tmp_path/'canonical/BTC/1h.jsonl').write_text('tampered')
    rows = engine.evaluate(source,T,REVISION)
    assert rows[0]['frames']['1h']['source_reason'] == 'SOURCE_HASH_MISMATCH'
    assert rows[5:] == baseline[5:]
    manifest['common_usable_slots'] = 1
    raw = encode(manifest)
    (tmp_path/'manifest.json').write_bytes(raw)
    monkeypatch.setattr(engine,'P02_MANIFEST',engine.sha(raw))
    with pytest.raises(ValueError,match='DATASET_COVERAGE'):
        engine.Historical(tmp_path)


def test_immutable_repeat_and_conflict(complete,tmp_path):
    _,rows = complete
    def clock(year):
        return lambda: datetime(year,1,1,tzinfo=timezone.utc)
    assert ledger.publish(tmp_path,T,rows,clock=clock(2026))['publication'] == 'CREATED'
    path, = tmp_path.glob('*.json')
    original = path.read_bytes()
    assert ledger.publish(tmp_path,T,rows,clock=clock(2027))['publication'] == 'UNCHANGED'
    assert path.read_bytes() == original
    changed = copy.deepcopy(rows)
    changed[0]['features']['rv'] = '2'
    with pytest.raises(ledger.PublicationError,match='CONTENT_CONFLICT') as error:
        ledger.publish(tmp_path,T,changed)
    assert error.value.diagnostic == {'conflicting':[rows[0]['decision_id']]}
    assert path.read_bytes() == original


def test_prevalidation_and_interruptions(complete,tmp_path,monkeypatch):
    _,rows = complete
    with pytest.raises(ledger.PublicationError,match='INVALID_BATCH_KEYS'):
        ledger.publish(tmp_path,T,rows[:-1])
    invalid = copy.deepcopy(rows)
    invalid[1]['decision_id'] = invalid[0]['decision_id']
    with pytest.raises(ledger.PublicationError,match='INVALID_RECORD'):
        ledger.publish(tmp_path,T,invalid)
    incomplete = copy.deepcopy(rows)
    incomplete[0]['frames'].pop('1h')
    with pytest.raises(ledger.PublicationError,match='INVALID_RECORD'):
        ledger.publish(tmp_path,T,incomplete)
    def interrupted(*args):
        raise OSError('fixture')
    with monkeypatch.context() as patch:
        patch.setattr(ledger.os,'link',interrupted)
        with pytest.raises(ledger.PublicationError,match='PUBLICATION_IO_ERROR'):
            ledger.publish(tmp_path,T,rows)
    assert not list(tmp_path.iterdir())
    with monkeypatch.context() as patch:
        patch.setattr(ledger,'sync_directory',interrupted)
        with pytest.raises(ledger.PublicationError,match='PUBLICATION_IO_ERROR'):
            ledger.publish(tmp_path,T,rows)
    assert ledger.publish(tmp_path,T,rows)['publication'] == 'UNCHANGED'
    path, = tmp_path.glob('*.json')
    path.write_text('{"records":[]}')
    with pytest.raises(ledger.PublicationError,match='CORRUPT_EXISTING_BATCH'):
        ledger.publish(tmp_path,T,rows)
    assert path.read_text() == '{"records":[]}'
