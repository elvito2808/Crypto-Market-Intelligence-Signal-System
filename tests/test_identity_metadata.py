"""Synthetic public metadata snapshots. No external API requests."""
import copy
import pytest
from tools.identity import verify_instrument_metadata
from tools.market_data import collect
from test_market_data import E, opener_for
from tools.kucoin import utc

SPECS = {
    'kucoin': (
        'SOL-USDT', 'https://api.kucoin.com/api/v2/symbols/SOL-USDT',
        {'code':'200000', 'data':{'symbol':'SOL-USDT','baseCurrency':'SOL','quoteCurrency':'USDT','enableTrading':True}}),
    'binance': (
        'SOLUSDT', 'https://api.binance.com/api/v3/exchangeInfo?symbol=SOLUSDT',
        {'symbols':[{'symbol':'SOLUSDT','baseAsset':'SOL','quoteAsset':'USDT','status':'TRADING','isSpotTradingAllowed':True}]}),
    'coinbase': (
        'SOL-USDT','https://api.exchange.coinbase.com/products/SOL-USDT',
        {'id':'SOL-USDT','base_currency':'SOL','quote_currency':'USDT','status':'online','trading_disabled':False}),
    'okx': (
        'SOL-USDT','https://www.okx.com/api/v5/public/instruments?instType=SPOT&instId=SOL-USDT',
        {'code':'0','data':[{'instType':'SPOT','instId':'SOL-USDT','baseCcy':'SOL','quoteCcy':'USDT','state':'live'}]}),
}

def manifest():
    identity = {'canonical_asset_id':'coingecko:solana','canonical_quote_id':'coingecko:tether','venues':{}}
    evidence = {}
    for name,(sym,url,payload) in SPECS.items():
        identity['venues'][name]={'base':'SOL','quote':'USDT','venue_symbol':sym,'evidence_locator':url}
        evidence[name]={'source_url':url, 'retrieved_at':utc(E), 'payload':copy.deepcopy(payload)}
    return identity,evidence

@pytest.mark.parametrize('venue',list(SPECS))
def test_official_shape_offline_accepted_as_unverified(venue):
    identity,evidence=manifest()
    result=verify_instrument_metadata(venue,identity['venues'][venue],'SOL','USDT',evidence[venue],as_of=E)
    assert result['status']=='METADATA_MATCHED_PROVENANCE_UNVERIFIED'

@pytest.mark.parametrize('venue,edit',[
    ('kucoin',lambda p: p['data'].update(quoteCurrency='USD')),
    ('binance',lambda p: p['symbols'][0].update(baseAsset='ETH')),
    ('coinbase',lambda p: p.update(id='ETH-USDT')),
    ('okx',lambda p: p['data'][0].update(instType='SWAP')),
])
def test_identity_and_market_type_fail_closed(venue,edit):
    identity,evidence=manifest()
    edit(evidence[venue]['payload'])
    with pytest.raises(ValueError):
        verify_instrument_metadata(venue,identity['venues'][venue],'SOL','USDT',evidence[venue],as_of=E)

@pytest.mark.parametrize('venue,edit',[
    ('kucoin',lambda p: p['data'].update(enableTrading=False)),
    ('binance',lambda p: p['symbols'][0].update(status='BREAK')),
    ('coinbase',lambda p: p.update(trading_disabled=True)),
    ('okx',lambda p: p['data'][0].update(state='suspend')),
])
def test_paused_or_disabled_market_rejected(venue,edit):
    identity,evidence=manifest()
    edit(evidence[venue]['payload'])
    with pytest.raises(ValueError,match='INSTRUMENT_NOT_ACTIVE'):
        verify_instrument_metadata(venue,identity['venues'][venue],'SOL','USDT',evidence[venue],as_of=E)

@pytest.mark.parametrize('url',[
    'http://api.kucoin.com/api/v2/symbols/SOL-USDT',
    'https://api.kucoin.com.evil.example/api/v2/symbols/SOL-USDT',
    'https://api.kucoin.com/api/v2/symbols/SOL-USDT?extra=1',
])
def test_false_metadata_source_rejected(url):
    identity,evidence=manifest()
    evidence['kucoin']['source_url']=url
    with pytest.raises(ValueError,match='METADATA_SOURCE_INVALID'):
        verify_instrument_metadata('kucoin',identity['venues']['kucoin'],'SOL','USDT',evidence['kucoin'],as_of=E)

@pytest.mark.parametrize('offset',[-60,86401])
def test_stale_and_future_evidence_rejected(offset):
    identity,evidence=manifest()
    evidence['kucoin']['retrieved_at']=utc(E-offset)
    with pytest.raises(ValueError,match='METADATA_STALE_OR_FUTURE'):
        verify_instrument_metadata('kucoin',identity['venues']['kucoin'],'SOL','USDT',evidence['kucoin'],as_of=E)

def test_metadata_mode_tries_all_verified_sources():
    identity,evidence=manifest()
    calls,opener=opener_for()
    r=collect('SOL', count=2, clock=lambda:E, identity=identity, metadata=evidence,
              require_metadata=True,opener=opener)
    assert sorted(calls)==['binance','coinbase','kucoin','okx']
    assert r['mode']=='MULTI_SOURCE'
    assert r['coverage']['successful']==['kucoin','binance','coinbase','okx']
    assert r['identity_status']=='METADATA_MATCHED_PROVENANCE_UNVERIFIED'
    assert all(x['identity_metadata']['status']=='METADATA_MATCHED_PROVENANCE_UNVERIFIED' for x in r['sources'])

def test_missing_or_mismatched_metadata_excludes_only_affected_venue():
    identity,evidence=manifest()
    del evidence['coinbase']
    evidence['okx']['payload']['data'][0]['quoteCcy']='USD'
    calls,opener=opener_for()
    r=collect('SOL',count=2,clock=lambda:E,identity=identity,metadata=evidence,
              require_metadata=True,opener=opener)
    assert sorted(calls)==['binance','kucoin']
    assert r['coverage']['excluded']==['coinbase','okx']
    assert r['sources'][2]['reason']=='IDENTITY_METADATA_MISSING'
    assert r['sources'][3]['reason']=='INSTRUMENT_IDENTITY_MISMATCH'
    assert r['mode']=='MULTI_SOURCE'

def test_metadata_gate_requires_identity():
    with pytest.raises(ValueError,match='IDENTITY_REQUIRED_FOR_METADATA_GATE'):
        collect('SOL',providers=[],require_metadata=True)

def test_no_metadata_with_required_gate_fails_closed():
    identity,_=manifest()
    calls,opener=opener_for()
    r=collect('SOL',count=2,clock=lambda:E,identity=identity,require_metadata=True,opener=opener)
    assert calls==[]
    assert r['mode']=='NO_DATA'
    assert r['identity_status']=='METADATA_MISSING_OR_REJECTED'
    assert r['metadata_matched_sources']==[]
    assert r['coverage']['excluded']==['kucoin','binance','coinbase','okx']
