import json
import sys
import pytest

from tools import analyze as cli
from test_final_audit import packet
from test_m05_pipeline import at, fixture
from tools.market_data import REGISTRY


def run(monkeypatch, capsys, *args):
    monkeypatch.setattr(sys, 'argv', ['analyze', *map(str,args)])
    monkeypatch.setattr(cli, 'utc', at)
    code = cli.main()
    report = json.loads(capsys.readouterr().out)
    assert report['scenario_status']=='NO_SIGNAL' and report['production_authorized'] is False
    assert not {'offline_hypothesis','entry_condition','stop','targets','envelope'} & report.keys()
    return code, report


def test_example(monkeypatch, capsys):
    code, r = run(monkeypatch, capsys, 'Solana', '--archive')
    assert code == 0 and r['mode']=='HISTORICAL_ONLY' and r['assessment']['decision']=='ABSTAIN'
    assert len(r['domains'])==8 and r['source_counts']['successful']==1
    assert r['domains'][0]['references'][0]['id']=='kucoin-closed-bars'
    for asset in ('ETH','SOL/BTC','../SOL'):
        code, r = run(monkeypatch, capsys, asset, "--archive")
        assert code and 'assessment' not in r


def test_authenticated_once(monkeypatch, capsys, tmp_path):
    payload, cfg = packet()
    (tmp_path/'registry.json').write_text(json.dumps(cfg))
    (tmp_path/'ledger').mkdir()
    path = tmp_path/'input.json'
    args = ['--bundle',path,'--trust',tmp_path]
    path.write_text(json.dumps(payload))
    assert run(monkeypatch,capsys,'BTC',*args)[0]
    mac = payload['envelope']['mac']
    payload['envelope']['mac']='0'*64
    path.write_text(json.dumps(payload))
    code,r=run(monkeypatch,capsys,'SOL',*args)
    assert code and 'domains' not in r
    payload['envelope']['mac']=mac
    path.write_text(json.dumps(payload))
    code,r=run(monkeypatch,capsys,'SOL',*args)
    assert not code and r['admission']=='AUTHENTICATED' and len(r['domains'])==8
    assert r['domains'][0]['evidence_ids'] and 'key_hex' not in json.dumps(r)
    code,r=run(monkeypatch,capsys,'SOL',*args)
    assert code and 'domains' not in r


def test_offline_input(monkeypatch, capsys, tmp_path):
    req,payload,_ = fixture()
    market=payload['market_data']
    market['coverage']=req['coverage']
    for src,provider in zip(market['sources'],REGISTRY):
        src.update(attempted=True,response_valid=True,source_locator=provider.endpoint)
    for provider in REGISTRY[2:]:
        market['sources'].append(dict(source_id=provider.name,source_locator=provider.endpoint,
                                     status='ERROR',attempted=True,reason='HTTP_403'))
    path=tmp_path/'file.json'
    def analyze():
        path.write_text(json.dumps(market))
        return run(monkeypatch,capsys,'SOL','--market',path)
    code,r=analyze()
    assert not code and r['admission']=='UNAUTHENTICATED'
    assert r['calculations']['technical/kucoin']['atr14'] and len(r['cross_venue_correlations'])==1
    assert r['analysis_used_sources'] is None and len(r['domains'])==8
    market['sources'][0]['retrieved_at']=at(1)
    code,r=analyze()
    assert not code and list(r['calculations'])==['technical/binance']
    assert not r['cross_venue_correlations']
    market['sources'][1]['candles'][-1]['closed']=False
    code,r=analyze()
    assert code and not r['calculations']
    market['sources'].pop()
    assert analyze()[1]['admission']=='REJECTED'


@pytest.mark.parametrize('bad',['{}','{"pair":"A","pair":"B"}','null','[NaN]'])
def test_bad_file_no_archive_fallback(tmp_path,bad):
    f=tmp_path/'input'
    f.write_text(bad)
    assert cli.analyze('SOL',market=f)['admission']=='REJECTED'


def test_other_asset_from_existing_adapter(tmp_path, monkeypatch, capsys):
    import io
    from tools.market_data import collect
    from tools.m04_contract import _time

    end = int(_time(at()).timestamp())

    def offline(url, timeout):
        if not url.startswith(REGISTRY[0].endpoint):
            raise OSError('fixture')
        candles = [[str(t),'100','101','102','99','1','100']
                   for t in range(end-64*3600,end,3600)]
        return io.BytesIO(json.dumps(dict(code='200000',data=candles)).encode())

    data = collect('ETH',count=64,clock=lambda:end,opener=offline)
    path = tmp_path/'market.json'
    path.write_text(json.dumps(data))
    code,r=run(monkeypatch,capsys,'Ethereum','--market',path)
    assert not code and r['asset']=='ETH-USDT' and r['coverage_warning']
    assert r['calculations']['technical/kucoin']['close']=='101'
    assert run(monkeypatch,capsys,'SOL','--market',path)[0]
    data['sources'][0]['venue_symbol']='SOL-USDT'
    path.write_text(json.dumps(data))
    assert run(monkeypatch,capsys,'ETH','--market',path)[0]
