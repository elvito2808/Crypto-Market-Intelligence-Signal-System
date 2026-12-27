"""No network, no real provider credentials."""
import io
import json
from urllib.error import HTTPError
from urllib.parse import parse_qs,urlsplit
import pytest
from tools import api_keys,device_keys,incremental,market_history as mh,btc_context,analyze,current


END=1800000000


def test_private_transfer(tmp_path,monkeypatch):
    pytest.importorskip('cryptography')
    from cryptography.fernet import InvalidToken
    values={k:'synthetic-'+k for k in api_keys.NAMES}
    path=device_keys.request()
    assert device_keys.request()==path and b'PRIVATE' not in path.read_bytes()
    sealed=device_keys.package(path.read_bytes(),values)
    assert all(v.encode() not in sealed for v in values.values())
    device_keys.install(sealed)
    device_keys.install(sealed)
    assert api_keys.values()==values
    monkeypatch.setenv('CMC_API_KEY','')
    assert api_keys.values()['CMC_API_KEY']==''
    monkeypatch.setattr(api_keys.key_vault,'PRIVATE',tmp_path/'other'/'a')
    device_keys.request()
    with pytest.raises((ValueError,InvalidToken)):
        device_keys.install(sealed)
    assert not device_keys.installed().exists()


def fake_api(calls):
    def fetch(url,timeout):
        q=parse_qs(urlsplit(url).query)
        start=int(q['startAt'][0])
        rows=[[str(t),'100','101','102','99','1','100'] for t in range(start,int(q['endAt'][0]),3600)]
        calls.append(len(rows))
        return io.BytesIO(json.dumps(dict(code='200000',data=rows)).encode())
    return fetch


def test_history_and_peer(monkeypatch):
    calls=[]
    monkeypatch.setattr(mh,'sleep',lambda n:None)
    monkeypatch.setattr(btc_context,'time',lambda:END)
    assert mh.refresh(opener=fake_api(calls),clock=lambda:END)['complete']==0
    assert not calls
    assert mh.refresh(True,opener=fake_api(calls),clock=lambda:END)['complete']==19
    assert calls==[1500,661]*19
    incremental.Cache('LINK').save('LINK','news',{'a':1})
    monkeypatch.setenv('CMISS_SPLIT','evaluation')
    cache=incremental.Cache('LINK')
    assert cache.load('LINK','news') is None
    calls.clear()
    assert mh.refresh(True,opener=fake_api(calls),clock=lambda:END)['complete']==19
    meta,rows=btc_context.load('LINK','1h',64,END,cache,fake_api(calls))
    assert meta['reused']==len(rows)==64 and not calls
    monkeypatch.setattr(btc_context,'time',lambda:END+3600)
    meta,rows=btc_context.load('BTC','1h',2161,END+3600,cache,fake_api(calls))
    assert meta['reused']==2160 and calls==[1]


@pytest.mark.parametrize('code',[403,429,451])
def test_denial(monkeypatch,code):
    calls=[]
    def deny(url,timeout):
        calls.append(url)
        raise HTTPError(url,code,'',{},None)
    r=mh.refresh(True,opener=deny)
    assert len(calls)==1 and r['complete']==0
    assert list(r['assets'].values())[-1]['status']=='DEFERRED'
    if code in (403,429):
        monkeypatch.setenv('CMISS_SPLIT','evaluation')
        mh.refresh(True,opener=deny)
        assert len(calls)==1


def test_backup(monkeypatch):
    calls=[]
    def fetch(sources):
        calls.append(sources)
        return {'backup_wire':{'http':200}}, {'backup_wire':[]}
    monkeypatch.setattr(current,'fetch',fetch)
    meta={'wire':{'http':429}}
    current.news_backup(meta,{})
    assert not calls
    meta['wire']['http']=403
    current.news_backup(meta,{})
    assert meta['wire']['http']==403 and meta['backup_wire']['http']==200
    assert calls==[{'backup_wire':'https://decrypt.co/feed'}]


def test_checkpoint(monkeypatch):
    a=mh.track()
    b=mh.track()
    assert a['new_checkpoint'] and not b['new_checkpoint']
    assert b['changes']['LINK']['historical_test_n_change']==0
    assert len(a['assets'])==18 and a['checkpoint']==b['checkpoint']
    assert len(list(incremental.data_root().rglob('*.json.gz')))==1


def test_exclusive_cli(monkeypatch):
    for flags in [['--track-btc','--live'],['--history-90d','--screen'],['--history-90d','LINK']]:
        with pytest.raises(SystemExit):
            monkeypatch.setattr('sys.argv',['cmiss.py',*flags])
            analyze.main()


def test_deadline_and_separate_late_record(monkeypatch,tmp_path):
    from tools import forward as fw,forward_log,recorder
    from tools.kucoin import utc
    from test_forward import plan,KEY
    assert fw.review_start(END-381,3600)==END+3600
    assert fw.review_start(END-1200,3600)==END
    assert fw.review_start(END-180,300)==END
    frozen=plan()
    recorder.write(tmp_path/(KEY+'.json.gz'),dict(split='evaluation',analysis=dict(forward_plan=frozen)))
    review=tmp_path/'review.json'
    review.write_text(json.dumps(dict(analysis_id=KEY,decision='WAIT',watch=['range'],reasons=['GAPS'],
                                      forecast={str(n):'RANGE' for n in fw.HORIZONS})))
    monkeypatch.setattr(forward_log.time,'time',lambda:END+1)
    with pytest.raises(ValueError,match='REVIEW_CLOSED '+utc(END)):
        forward_log.register(tmp_path,review)
    assert not list(tmp_path.glob('host-*'))
    forward_log.register(tmp_path,review,late_note=True)
    assert not list(tmp_path.glob('host-*'))
    assert recorder.read(tmp_path/('late-'+KEY+'.json.gz'))['scope']=='LATE_NOTE_ONLY'


def test_incomplete_network_never_complete(monkeypatch):
    monkeypatch.setattr(mh,'sleep',lambda n:None)
    monkeypatch.setattr(mh.selected,'REGISTRY',{'BTC':{}})
    response=lambda *a,**kw:io.BytesIO(b'{"code":"200000","data":[]}')
    r=mh.refresh(True,opener=response)
    assert r['complete']==0 and r['assets']['BTC']['verified_bars']==0
    assert not list(incremental.data_root().rglob('USDT-kucoin-1h-2161.json'))


def test_alternate_context_not_issuer_or_exact_oi():
    from tools.context_review import alternatives,reuse
    report=dict(provenance={k:dict(http=403) for k in ('wire','oi','release','derivatives')},
                calculations={'news/backup_wire':{'headlines':['test']},
                              'derivatives/ku_oi':{'oi_change_pct':'0'},
                              'derivatives/perp':{'funding_fraction':'0.01'}})
    out=alternatives(report)
    assert set(out)=={'wire','oi','derivatives'}
    assert all(v['scope']=='CONTEXT_ONLY' for v in out.values())
    assert reuse({'bars_okx':dict(reason='SKIPPED_ACCESS_DENIED')})['access_deferred']==['bars_okx']


def test_device_corrupt_package(tmp_path):
    pytest.importorskip('cryptography')
    values={k:'synthetic-'+k for k in api_keys.NAMES}
    sealed=json.loads(device_keys.package(device_keys.request().read_bytes(),values))
    sealed['token']='invalid'
    from cryptography.fernet import InvalidToken
    with pytest.raises(InvalidToken):
        device_keys.install(json.dumps(sealed).encode())
    assert not device_keys.installed().exists()


@pytest.mark.parametrize('visible',[True,False])
def test_final_readback_without_fetch(monkeypatch,visible):
    monkeypatch.setattr(mh.selected,'REGISTRY',{'ADA':{}})
    monkeypatch.setattr(mh,'sleep',lambda n:None)
    monkeypatch.setattr(btc_context,'time',lambda:END)
    calls=[]
    reads=[]
    history=mh.btc_risk.history
    def delayed(symbol,now):
        reads.append(symbol)
        if len(reads)==1 or not visible:
            return []
        return history(symbol,now)
    monkeypatch.setattr(mh.btc_risk,'history',delayed)
    r=mh.refresh(True,opener=fake_api(calls),clock=lambda:END)
    row=r['assets']['ADA']
    assert reads==['ADA','ADA'] and calls==[1500,661] and r['requests']==2
    assert row['initial_verified_bars']==0 and row['complete'] is visible
    assert r['status']==('COMPLETE' if visible else 'PARTIAL')
