import io
import json
import pytest
from tools.market_data import collect, pair, REGISTRY, normalize, Query
S=360000
E=S+7200
def opener_for(failed=()):
    calls=[]
    def opener(url,timeout):
        assert timeout==10
        name=next(p.name for p in REGISTRY if url.startswith(p.endpoint))
        calls.append(name)
        if name in failed: raise OSError('fixture')
        if name=='kucoin': data={'code':'200000','data':[[str(t),'100','101','102','99','1','100'] for t in (S,S+3600)]}
        elif name=='binance': data=[[t*1000,'100','103','99','102','1',(t+3600)*1000-1,'101',1,'0','0','0'] for t in (S,S+3600)]
        elif name=='coinbase': data=[[t,99,104,100,103,1] for t in (S,S+3600)]
        else: data={'code':'0','msg':'','data':[[str(t*1000),'100','102','99','101','1','101','101','1'] for t in (S,S+3600)]}
        return io.BytesIO(json.dumps(data).encode())
    return calls,opener

@pytest.mark.parametrize('failed,mode,n',[((), 'MULTI_SOURCE',4),(('kucoin',),'MULTI_SOURCE',3),(('binance','coinbase','okx'),'SINGLE_SOURCE',1),(('kucoin','binance','okx'),'SINGLE_SOURCE',1),(('kucoin','binance','coinbase','okx'),'NO_DATA',0)])
def test_all_attempted(failed,mode,n):
    calls,opener=opener_for(failed)
    r=collect('SOL',count=2,clock=lambda:E,opener=opener)
    assert sorted(calls)==['binance','coinbase','kucoin','okx']
    assert r['mode']==mode and r['coverage']['counts']['used_for_comparison']==n
    assert r['coverage']['failed']==list(failed)
    assert r['analysis_used_sources'] is None
    if n>1: assert len(r['comparisons'])==2

def test_mapping():
    _,opener=opener_for()
    r=collect('Solana',count=2,clock=lambda:E,opener=opener)
    assert r['pair']=='SOL-USDT'
    assert r['comparisons'][0]['spread_absolute']=='2'
    assert r['sources'][2]['candles'][0]['quote_turnover'] is None
    assert r['sources'][0]['candles'][0]['high']=='102'

def test_unsupported():
    calls,opener=opener_for()
    r=collect('SOL',interval='4h',count=2,clock=lambda:E,opener=opener)
    assert sorted(calls)==['binance','kucoin','okx']
    assert r['coverage']['excluded']==['coinbase']

def test_pair():
    assert pair('ETH/BTC')==('ETH','BTC')
    with pytest.raises(ValueError): pair('SOL?bad')

def test_missing_and_invalid():
    q=Query('SOL','USDT','1h',S,E,E)
    assert normalize([],q)[0]=='MISSING'
    assert normalize([(S,'1','2','1','2','1',None)],q)[0]=='STALE'
    with pytest.raises(ValueError): normalize([(E,'1','2','1','2','1',None)],q)
    with pytest.raises(ValueError): normalize([(S,'NaN','2','1','2','1',None)],q)

def test_bad_response_isolated():
    calls,good=opener_for()
    def opener(url,timeout):
        if 'kucoin' in url: return io.BytesIO(b'not json')
        return good(url,timeout)
    r=collect('SOL',count=2,clock=lambda:E,opener=opener)
    assert r['coverage']['failed']==['kucoin'] and r['mode']=='MULTI_SOURCE'

# M-03.7: no network; deterministic per-venue synthetic candles and wait fixtures.
import threading
import time

class FixtureVenue:
    intervals={'1m':60,'1h':3600,'1d':86400}
    limit=300
    def __init__(self,name,barrier=None,wait=0):
        self.name=name
        self.endpoint='fixture://'+name
        self.barrier=barrier
        self.wait=wait
    def symbol(self,q): return q.base+'-'+q.quote
    def rows(self,q,opener):
        if self.barrier: self.barrier.wait(timeout=1)
        if self.wait: time.sleep(self.wait)
        return [(t,'100','102','99','101','2','202') for t in range(q.start,q.end,q.step)]

def test_concurrent_all_sources_even_when_first_waits():
    barrier=threading.Barrier(3)
    venues=[FixtureVenue(n,barrier=barrier) for n in ('a','b','c')]
    r=collect('ETH-USDT',count=2,clock=lambda:E,providers=venues,deadline_seconds=2)
    assert r['mode']=='MULTI_SOURCE'
    assert r['coverage']['attempted']==['a','b','c']
    assert r['coverage']['used_for_comparison']==['a','b','c']
    assert all(x['status']=='OK' for x in r['sources'])

def test_hard_deadline_retains_fast_source_and_labels_slow():
    venues=[FixtureVenue('slow',wait=0.8),FixtureVenue('fast')]
    started=time.monotonic()
    r=collect('BTC-USDT',count=2,clock=lambda:E,providers=venues,deadline_seconds=0.08)
    elapsed=time.monotonic()-started
    assert elapsed<0.6
    assert r['mode']=='SINGLE_SOURCE'
    assert r['coverage']['attempted']==['slow','fast']
    assert r['coverage']['successful']==['fast']
    assert r['coverage']['failed']==['slow']
    assert r['sources'][0]['status']=='ERROR'
    assert r['sources'][0]['reason']=='OVERALL_DEADLINE_EXCEEDED'
    assert r['sources'][0]['retrieved_at'] is None
    assert r['sources'][1]['status']=='OK'
    assert r['analysis_used_sources'] is None

def test_all_timeout_produces_no_data():
    r=collect('SOL',count=1,clock=lambda:E,providers=[FixtureVenue('blocked',wait=0.8)],deadline_seconds=0.05)
    assert r['mode']=='NO_DATA' and r['coverage']['failed']==['blocked']
    assert r['sources'][0]['reason']=='OVERALL_DEADLINE_EXCEEDED'

@pytest.mark.parametrize('asset,interval',[
    ('BITCOIN','1m'),('ETH-USDT','1h'),('SOL/USDT','1d'),('ALGO-USDT','1h')])
def test_varied_assets_and_intervals(asset,interval):
    r=collect(asset,interval=interval,count=3,clock=lambda:86400*100,
              providers=[FixtureVenue('a'),FixtureVenue('b')])
    assert r['mode']=='MULTI_SOURCE'
    assert len(r['comparisons'])==3
    assert r['comparisons'][0]['spread_absolute']=='0'
    assert r['identity_status']=='SYMBOL_ONLY_REQUIRES_AGENT_CONFIRMATION'

@pytest.mark.parametrize('value',[0,-1,121,float('inf'),float('nan'),True,'10'])
def test_invalid_deadline(value):
    with pytest.raises(ValueError,match='INVALID_DEADLINE'):
        collect('BTC',providers=[],deadline_seconds=value)

def identity_fixture():
    return dict(canonical_asset_id='coingecko:solana',
                canonical_quote_id='coingecko:tether',
                venues={'a':dict(base='SOL',quote='USDT',venue_symbol='SOL-USDT',
                                 evidence_locator='https://example.org/instrument/a')})

def test_identity_binding_excludes_unbound_venue():
    r=collect('SOL',count=2,clock=lambda:E,providers=[FixtureVenue('a'),FixtureVenue('b')],
              identity=identity_fixture())
    assert r['identity_status']=='SUPPLIED_BINDINGS_REQUIRE_EXTERNAL_VERIFICATION'
    assert r['canonical_asset_id']=='coingecko:solana'
    assert r['coverage']['attempted']==['a']
    assert r['coverage']['excluded']==['b']
    assert r['sources'][1]['reason']=='IDENTITY_BINDING_MISSING'
    assert r['mode']=='SINGLE_SOURCE'

def test_identity_binding_mismatch_is_not_merged():
    identity=identity_fixture()
    identity['venues']['a']['venue_symbol']='SOLUSDT'
    r=collect('SOL',count=2,clock=lambda:E,providers=[FixtureVenue('a')],identity=identity)
    assert r['mode']=='NO_DATA'
    assert r['coverage']['excluded']==['a']
    assert r['sources'][0]['reason']=='IDENTITY_BINDING_MISMATCH'

def test_identity_rejects_wrong_base_or_unverified_locator():
    identity=identity_fixture()
    identity['venues']['a']['base']='ETH'
    with pytest.raises(ValueError,match='INSTRUMENT_IDENTITY_MISMATCH'):
        collect('SOL',count=2,clock=lambda:E,providers=[],identity=identity)
    identity['venues']['a']['base']='SOL'
    identity['venues']['a']['evidence_locator']='http://untrusted.invalid'
    with pytest.raises(ValueError,match='MISSING_IDENTITY_PROVENANCE'):
        collect('SOL',count=2,clock=lambda:E,providers=[],identity=identity)

def test_documented_identity_example_selects_only_mapped_venues():
    from pathlib import Path
    fixture=Path(__file__).resolve().parents[1]/'docs'/'identity-sol-example.json'
    identity=json.loads(fixture.read_text(encoding='utf-8'))
    calls,opener=opener_for()
    r=collect('SOL',count=2,clock=lambda:E,opener=opener,identity=identity)
    assert sorted(calls)==['binance','kucoin']
    assert r['coverage']['excluded']==['coinbase','okx']
    assert r['sources'][2]['reason']=='IDENTITY_BINDING_MISSING'
    assert r['mode']=='MULTI_SOURCE'
    assert r['identity_status']=='SUPPLIED_BINDINGS_REQUIRE_EXTERNAL_VERIFICATION'

def test_cli_identity_file_passed_without_network(tmp_path,monkeypatch,capsys):
    import sys
    import tools.market_data as md
    fixture=identity_fixture()
    filename=tmp_path/'identity.json'
    filename.write_text(json.dumps(fixture),encoding='utf-8')
    args_seen={}
    def offline_collect(asset,interval,count,*,deadline_seconds,identity,metadata,require_metadata):
        args_seen.update(asset=asset,identity=identity,deadline=deadline_seconds)
        return {'mode':'NO_DATA'}
    monkeypatch.setattr(md,'collect',offline_collect)
    monkeypatch.setattr(sys,'argv',['market_data','SOL','--deadline','5','--identity-file',str(filename)])
    assert md.main()==2
    assert args_seen=={'asset':'SOL','identity':fixture,'deadline':5.0}
    assert json.loads(capsys.readouterr().out)=={'mode':'NO_DATA'}

def test_okx_rejects_unconfirmed_candle():
    import tools.market_data as md
    def bad(url,timeout):
        rows=[[str(t*1000),'100','102','99','101','1','101','101',
               '0' if t==S else '1'] for t in (S,S+3600)]
        return io.BytesIO(json.dumps({'code':'0','data':rows}).encode())
    r=collect('SOL',count=2,clock=lambda:E,providers=[md.OKX()],opener=bad)
    assert r['mode']=='NO_DATA'
    assert r['sources'][0]['status']=='ERROR'
    assert r['sources'][0]['reason']=='ValueError'

def test_okx_does_not_use_current_open_candle():
    import tools.market_data as md
    def fixture(url,timeout):
        rows=[[str(t*1000),'100','102','99','101','1','101','101',
               '1' if t<E else '0'] for t in (S,S+3600,E)]
        return io.BytesIO(json.dumps({'code':'0','data':rows}).encode())
    r=collect('SOL',count=2,clock=lambda:E,providers=[md.OKX()],opener=fixture)
    assert r['mode']=='SINGLE_SOURCE'
    assert len(r['sources'][0]['candles'])==2

def test_okx_unsupported_count_explicit():
    import tools.market_data as md
    r=collect('SOL',count=300,clock=lambda:1700000000,providers=[md.OKX()],
              opener=lambda *args,**kwargs: (_ for _ in ()).throw(AssertionError('no call')))
    assert r['coverage']['excluded']==['okx']
    assert r['sources'][0]['reason']=='UNSUPPORTED_INTERVAL_OR_COUNT'
