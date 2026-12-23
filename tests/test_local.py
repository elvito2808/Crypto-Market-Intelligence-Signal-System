import json
import sys

import local
from tools import current
from test_current import live


def test_offline_default(tmp_path,monkeypatch):
    def no_connection(*args,**kwargs):
        raise AssertionError('Network attempted')
    monkeypatch.setattr(current,'collect',no_connection)
    monkeypatch.setattr(current,'fetch',no_connection)
    monkeypatch.setattr(sys,'argv',['local.py'])
    monkeypatch.setenv('CMISS_DATA_DIR',str(tmp_path))
    assert local.main()==0
    assert not list(tmp_path.rglob('CMISS*'))


def test_owner_sample_and_export(live,tmp_path,monkeypatch):
    monkeypatch.setattr(local,'ROOT',tmp_path)
    monkeypatch.setenv('CMISS_DATA_DIR',str(tmp_path/'private'))
    monkeypatch.setattr(sys,'argv',['local.py','sample','--assets','SOL'])
    monkeypatch.setenv('CMISS_SPLIT','development')
    assert local.main()==0
    output,=tmp_path.glob('CMISS-share-*.json')
    text=output.read_text()
    assert 'https://' not in text and 'feed_text' not in text and 'API_KEY=' not in text
    data=json.loads(text)
    assert data['samples'][0]['asset']=='SOL-USDT'
    assert len(data['samples'][0]['domains'])==8
    assert len(data['samples'][0]['personal_review']['domains'])==8
    assert data['samples'][0]['venues']
    assert not data['independent_proof']
    assert 'technical/kucoin' in data['samples'][0]['observations']
    assert len(list((tmp_path/'private'/'evaluation').glob('CMISS-*.json.gz')))==1


def test_bundled_new_york(monkeypatch):
    from datetime import datetime
    from tools import domain_sources

    def missing(key):
        raise domain_sources.ZoneInfoNotFoundError(key)

    missing.from_file = domain_sources.ZoneInfo.from_file
    monkeypatch.setattr(domain_sources, 'ZoneInfo', missing)
    zone = domain_sources.new_york_zone()
    assert [datetime(2026, m, 1, tzinfo=zone).strftime('%z') for m in (1, 7)] == ['-0500', '-0400']


def test_legacy_and_private_export():
    event=dict(material=True,topics=['security'],locator='https://private',title='secret',
               kind='reported_claim',ref='news/search_news')
    v=dict(state='TRIGGERED',risks=['EVENT_REVIEW'],events=[event],
           risk=dict(cases=[dict(net_reward_risk='0.218',url='secret')]))
    original=dict(recorded_at='t',analysis=dict(diagnostics=dict(venues=dict(kucoin=v))))
    result=local.compact(original)
    assert result['personal_review']['method']=='legacy'
    assert 'signal_blocker' not in result['venues']['kucoin']
    assert result['venues']['kucoin']['events'][0]['topics']==['security']
    assert result['venues']['kucoin']['cost_cases'][0]['net_reward_risk']=='0.218'
    assert 'secret' not in json.dumps(result) and 'https:' not in json.dumps(result)


def test_directions_and_insufficient():
    from tools.personal import assessment, direction
    assert assessment(dict(admission='REJECTED'))['preliminary']=='INSUFFICIENT_DATA'
    for name,key,data,expected in [
        ('macro','macro/dollar',dict(change_pct='1'),'BEARISH'),
        ('regime','regime/kucoin',dict(r='0.93',benchmark_return='0.02'),'BULLISH'),
        ('news','news/search_news',dict(material_event=True),'UNDETERMINED'),
        ('on_chain','on_chain/tvl',dict(change_pct='-1'),'UNDETERMINED'),
        ('fundamental','fundamental/supply_history',dict(implied_supply_change_pct='0'),'NEUTRAL'),
        ('derivatives','derivatives/perp',dict(funding_fraction='.01',oi_change_pct='-5'),'MIXED')]:
        assert direction(dict(domain=name,evidence_ids=[key]),{key:data})[0]==expected
