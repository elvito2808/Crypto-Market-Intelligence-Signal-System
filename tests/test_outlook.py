"""Synthetic single-market prospective comparisons."""
import json
from decimal import Decimal as D
import pytest
from tools import outlook, forward as fw, forward_log as log, forward_chart, current, recorder, analyze
from test_forward import T, KEY, bar, utc
from test_current import live


def sample(missing=False,volume='1',old='2'):
    rows=[bar(i) for i in range(-65,-1)]
    rows[-15].update(high='120',low='80')
    seed=fw.levels(rows,D('.01'))
    seed.update(outlook.structure(rows,dict(macd_histogram=[old,'1'])))
    facts={'technical/kucoin':dict(close='100',previous='99',ema20='99',atr14='2',
           relative_volume=volume,macd_histogram='1',prior_regime='UP')}
    if not missing:
        facts['liquidity/kucoin']=dict(ask='100',imbalance='.1')
    report=dict(interval='1h',asset='BTC-USDT',analysis_id=KEY,admission='UNAUTHENTICATED',
                window_end=utc(T-3600),forward_seed=seed,calculations=facts,
                personal_review=dict(method='test',preliminary='INSUFFICIENT_DATA' if missing else 'WAIT'))
    return fw.plan(report,utc(T-3500))


def test_structure_grades_and_factors():
    p=sample()
    assert p['version']==outlook.VERSION and p['baseline']['support']=='80'
    assert p['support']=='99' and p['selected_band']=='local'
    assert p['range_quality']['grade']=='STANDARD'
    assert p['momentum']['positive_fading']
    assert sample(old='0')['forecast']['1']['direction']=='UP'
    assert p['forecast']['1']['direction']=='RANGE'
    assert sample(volume='.2')['forecast']['6']['threshold']==3
    assert len({tuple(v['votes']) for v in p['forecast'].values()})==4
    for target in p['scenarios']['breakout']['targets']:
        assert D(target['distance_atr'])<=D(6).sqrt()
        assert target['grade']==outlook.grade(target['reward_risk'])
    assert outlook.grade(None)=='BELOW_MIN'
    assert p['omission_reasons']['price_shadow']=='REQUIRES_INSUFFICIENT_DATA'


def test_trace_and_price_only():
    p=sample(True)
    rows=[bar(i,h=103,c=102) for i in range(12)]
    result=fw.evaluate(p,rows)
    assert p['omission_reasons']['shadow']=='REQUIRES_WAIT'
    shadow=result['scenarios']['price_shadow']
    assert shadow['status']=='PRICE_OBSERVED' and 'net_pct' not in shadow and 'entry' not in shadow
    checks=result['scenarios']['breakout']['checks']
    assert len(checks)==3 and all(c['close_pass'] and not c['volume_pass'] for c in checks)
    assert not result['scenarios']['range']['checks'][0]['inside']
    assert result['baseline']==fw.evaluate(p['baseline'],rows)
    rows[0]['base_volume']='200'
    assert not fw.scenario(p,'breakout',rows)['checks'][-1]['in_zone']


def test_paired_followup(tmp_path,monkeypatch):
    p=sample(True)
    recorder.write(tmp_path/(KEY+'.json.gz'),dict(split='evaluation',analysis=dict(forward_plan=p)))
    source=tmp_path/'review.json'
    data=dict(analysis_id=KEY,decision='WAIT',watch=['price_shadow'],reasons=['GAPS'],
              forecast={str(n):'DOWN' for n in fw.HORIZONS})
    monkeypatch.setattr(log.time,'time',lambda:T-1)
    source.write_text(json.dumps(data))
    with pytest.raises(ValueError,match='REVIEW_VALUES'):
        log.register(tmp_path,source)
    data['watch']=['range']
    source.write_text(json.dumps(data))
    log.register(tmp_path,source)
    calls=[]
    def fetch(base,frame,left,right,now,cache):
        calls.append(frame)
        return [bar(i,h=100.1,l=99.9) for i in range(12)]
    monkeypatch.setattr(log,'fetch',fetch)
    samples=[dict(recorded_at=p['recorded_at'],forward_plan=p)]
    summary,charts=log.collect(tmp_path,samples,True,T+43200)
    assert calls==['1h']
    assert any('OMITTED / EXPIRED' in pair for pair in summary['paired_scenarios'].values())
    assert len(summary['paired_direction'])==4
    counts={k.split('/')[-1]:v for k,v in summary['paired_direction'].items()}
    assert counts['1']['unscored']==1 and counts['3']['n']==1
    assert all('price_shadow' not in k for k in summary['groups'])
    assert log.collect(tmp_path,samples,False,T+43200)[0]==summary
    page=tmp_path/'test.html'
    forward_chart.write(page,charts)
    assert all(word in page.read_text() for word in ('▼ DOWN','volume_pass','REQUIRES_WAIT','PRICE_OBSERVED','v2'))


def test_book_failure_localized(live,monkeypatch):
    original=current.fetch
    def malformed(urls):
        records,data=original(urls)
        data['book_kucoin']['data']['asks']=[['private','1']]
        data['meta_kucoin']['data']['priceIncrement']='0.01'
        return records,data
    monkeypatch.setattr(current,'fetch',malformed)
    report=analyze.analyze('SOL')
    record=report['provenance']['book_kucoin']
    assert record['book_stage']=='BOOK_PARSE' and record['excluded']=='INVALID_AMOUNT'
    assert 'private' not in str(record)
    assert 'technical/kucoin' in report['calculations'] and 'bands' in report['forward_seed']
