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
