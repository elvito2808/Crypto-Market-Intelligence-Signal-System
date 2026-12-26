"""Private on-demand journal and quota behavior, entirely offline."""
from tools import analyze, current, incremental, recorder, context_review
from tools.kucoin import utc
from test_current import live


def test_private_journal(live, monkeypatch, tmp_path):
    monkeypatch.delenv('CMISS_DATA_DIR')
    monkeypatch.setattr(incremental, 'data_root', lambda: tmp_path)
    first = analyze.analyze('SOL')
    analyze.record_if_enabled(first)
    assert first['journal']['status'] == 'RECORDED'
    saved = recorder.read(next(tmp_path.rglob('CMISS-*.json.gz')))['analysis']
    assert saved['analysis_id'] == first['analysis_id']
    second = analyze.analyze('SOL')
    second['as_of'] = utc(current.time.time()+10)
    analyze.record_if_enabled(second)
    assert second['comparison']['analysis_id'] == first['analysis_id']
    assert 'rsi14' in second['comparison']['indicators']
    assert 'current_blocker' in second['comparison']
    monkeypatch.setenv('CMISS_JOURNAL','0')
    analyze.record_if_enabled(analyze.analyze('SOL'))
    assert len(list(tmp_path.rglob('CMISS-*.json.gz'))) == 2


def test_shared_macro_and_event_expiry(monkeypatch):
    now = 1800000000
    a,b = incremental.Cache('SOL'),incremental.Cache('LINK')
    incremental.remember(a,'calendar','macro',utc(now),utc(now),
                         {'upcoming':[(utc(now+30),'release')]},300)
    incremental.remember(a,'distribution','fundamental',utc(now),utc(now),{},50)
    assert incremental.snapshot(b,'distribution',now+1) is None
    assert incremental.snapshot(a,'distribution',now+50) is None
    monkeypatch.setattr(current.time,'time',lambda:now+1)
    def unexpected(*args):
        raise AssertionError('duplicate request')
    monkeypatch.setattr(current,'capture',unexpected)
    token=incremental.active.set(b)
    try:
        records,_=current.fetch({'calendar':'https://example.org/calendar'})
        assert records['calendar']['outcome']=='CACHE_HIT'
        assert records['calendar']['received_at']==utc(now)
    finally:
        incremental.active.reset(token)
    assert incremental.snapshot(b,'calendar',now+30) is None
    monkeypatch.setenv('CMISS_SPLIT','evaluation')
    assert incremental.snapshot(incremental.Cache('SOL'),'calendar',now+1) is None


def test_denial_scope_expiry_and_fresh_book(monkeypatch):
    now=[1800000000]
    monkeypatch.setattr(current.time,'time',lambda:now[0])
    calls=[]
    def denied(folder,key,url,*args):
        calls.append(url)
        return dict(http=403,url=url,outcome='HTTP_ERROR',received_at=utc(now[0]))
    monkeypatch.setattr(current,'capture',denied)
    def query(key,url):
        token=incremental.active.set(incremental.Cache('LINK'))
        try:
            return current.fetch({key:url})[0][key]
        finally:
            incremental.active.reset(token)
    url='https://example.org/one'
    assert query('explorer',url)['http']==403
    assert query('explorer',url)['outcome']=='SKIPPED_ACCESS_DENIED'
    assert len(calls)==1
    assert query('explorer',url+'2')['http']==403
    for _ in range(2):
        assert query('book_kucoin',url)['http']==403
    now[0]+=900
    assert query('explorer',url)['http']==403
    assert len(calls)==5


def test_missing_unlock_is_not_supply():
    report=dict(provenance={'cmc_supply':{'http':429},'unlocks':{'http':403}},
                calculations={'fundamental/project':{'circulating':'123'}})
    result=context_review.alternatives(report)
    assert set(result)=={'cmc_supply'}
    assert result['cmc_supply']['scope']=='CONTEXT_ONLY'
    assert report['provenance']['cmc_supply']['http']==429


def test_matching_denials_without_attribution():
    records={k:dict(http=code,sha256='same') for k,code in
             [('wire',403),('fed',403),('macro',429)]}
    assert context_review.reuse(records)['matching_denials']==[['fed','wire']]
