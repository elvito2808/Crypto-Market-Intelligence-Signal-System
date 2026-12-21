"""Network-free checks of the on-demand path."""
import json
import sys
from unittest.mock import Mock

import pytest

from tools import analyze, current
from test_m05_pipeline import fixture, at


@pytest.fixture
def live(monkeypatch):
    stamp = current._time(at()).timestamp()
    monkeypatch.setattr(current.time, 'time', lambda:stamp+3)
    _,payload,_ = fixture()
    market=payload['market_data']
    switches = {}

    def collect(symbol, **opts):
        from copy import deepcopy
        result=deepcopy(market)
        result['pair']=symbol
        result['coverage']=dict(registered=[p.name for p in current.VENUES], excluded=[])
        result['coverage'].update(selected=result['coverage']['registered'],attempted=result['coverage']['registered'])
        for src,p in zip(result['sources'],current.VENUES):
            src.update(attempted=True,reason=None,source_locator=p.endpoint)
        for p in current.VENUES[2:]:
            result['sources'].append(dict(source_id=p.name, attempted=True, status='ERROR',
                source_locator=p.endpoint, reason='HTTP_403', candles=[], retrieved_at=at()))
        if switches.get('stale'):
            result['window_end_exclusive']=at(-3600)
        if switches.get('conflict'):
            last=result['sources'][1]['candles'][-1]
            last.update(low='49',close='50')
        return result

    def fetch(urls):
        records={k:dict(url=v,received_at=at(2),http=200) for k,v in urls.items()}
        data=dict(project=dict(id=switches.get('project','solana'),symbol='sol',asset_platform_id=None,
                  last_updated=at(),market_data=dict(circulating_supply='23')))
        for prefix,asset in [('', 'SOL'), ('ref_', 'BTC')]:
            data[prefix+'meta_kucoin']=dict(code='200000',data=dict(symbol=asset+'-USDT',
                baseCurrency=asset,quoteCurrency='USDT',enableTrading=True))
            data[prefix+'meta_binance']=dict(symbols=[dict(symbol=asset+'USDT',baseAsset=asset,
                quoteAsset='USDT',status='TRADING',isSpotTradingAllowed=not switches.get('paused'))])
        data['book_kucoin']=dict(code='200000',data=dict(time=(stamp+switches.get('offset',0))*1000,
                                bids=[['99','2']],asks=[['100','2']]))
        return records,data

    monkeypatch.setattr(current,'collect',collect)
    monkeypatch.setattr(current,'fetch',fetch)
    return switches


def test_default_and_persian(live,monkeypatch,capsys):
    monkeypatch.setattr(sys,'argv',['analyze','سولانا'])
    assert analyze.main()==0
    text=capsys.readouterr().out
    assert 'بازار نقدی SOL-USDT' in text and 'NO_SIGNAL' in text
    assert 'technical/kucoin' in text and 'regime/binance' in text
    monkeypatch.setattr(sys,'argv',['analyze','Solana','--json'])
    assert analyze.main()==0
    r=json.loads(capsys.readouterr().out)
    assert r['source_counts']['attempted']==5 and r['source_counts']['successful']==2
    assert r['admission']=='UNAUTHENTICATED' and not r['production_authorized']
    assert len(r['domains'])==8 and 'fundamental/project' in r['calculations']
    assert r['calculations']['liquidity/kucoin']['bid']=='99'
    assert all(ref in r['calculations'] for d in r['domains'] for ref in d['evidence_ids'])


@pytest.mark.parametrize('bad',[dict(project='other'),dict(stale=True)])
def test_no_fallback(live,bad):
    live.update(bad)
    r=analyze.analyze('SOL')
    assert r['admission']=='REJECTED' and 'calculations' not in r and r['scenario_status']=='NO_SIGNAL'


@pytest.mark.parametrize('offset',[-16,4])
def test_time_and_active_market(live,offset):
    live.update(offset=offset,paused=True)
    r=analyze.analyze('SOL')
    assert r['source_coverage']['successful']==['kucoin']
    assert 'liquidity/kucoin' not in r['calculations']


def test_conflict(live):
    live.update(conflict=True)
    r=analyze.analyze('SOL')
    assert 'MARKET_DISAGREEMENT' in r['conflicts'] and r['scenario_status']=='NO_SIGNAL'


def test_ambiguous(monkeypatch):
    monkeypatch.setattr(current,'fetch',lambda urls:({},dict(lookup=dict(coins=[
        dict(name='a',symbol='ZZZ'),dict(name='b',symbol='ZZZ')]))))
    monkeypatch.setattr(current,'collect',Mock(side_effect=AssertionError))
    assert analyze.analyze('zzz')['admission']=='REJECTED'
    assert analyze.analyze('SOL',historical=True,live=True)['admission']=='REJECTED'


def test_lookup_requires_unique_exact_project(monkeypatch):
    coin = dict(name='Example Coin', symbol='EXC', id='example-coin')
    monkeypatch.setattr(current,'fetch',lambda urls:({},dict(lookup=dict(coins=[coin]))))
    assert current.resolve('Example Coin')[:2]==('EXC','example-coin')
    assert current.resolve('بیت‌کوین')[:2]==('BTC','bitcoin')
    with pytest.raises(ValueError):
        current.resolve('Example')
    with pytest.raises(ValueError):
        current.resolve('SOL/BTC')


def test_empty_transport_has_no_fallback(monkeypatch):
    monkeypatch.setattr(current,'fetch',lambda urls:({},{}))
    assert analyze.analyze('unknown name')['admission']=='REJECTED'
