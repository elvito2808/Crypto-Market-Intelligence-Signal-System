"""Owner-run metadata helper, exercised exclusively with offline openers."""
import io
import json
from tools.instrument_metadata import capture
from test_identity_metadata import manifest
from tools.kucoin import utc


def fixture_identity():
    identity,_=manifest()
    return {'base':'SOL','quote':'USDT',**identity}


def fake_opener():
    _,responses=manifest()
    urls={v['source_url']:v['payload'] for v in responses.values()}
    def opener(url,timeout):
        assert timeout==8
        assert url in urls
        return io.BytesIO(json.dumps(urls[url]).encode())
    return opener


def test_capture_offline_all_four_venues():
    r=capture(fixture_identity(),opener=fake_opener(),clock=lambda:1700000000)
    assert len(r['manifest'])==4
    assert all(v['status']=='MATCHED_UNVERIFIED_PROVENANCE' for v in r['outcomes'].values())
    assert all(v['retrieved_at']==utc(1700000000) for v in r['manifest'].values())


def test_single_provider_failure_does_not_hide_other_sources():
    opener=fake_opener()
    def partial(url,timeout):
        if 'coinbase.com' in url: raise OSError('blocked')
        return opener(url,timeout)
    r=capture(fixture_identity(),opener=partial,clock=lambda:1700000000)
    assert len(r['manifest'])==3
    assert r['outcomes']['coinbase']['reason']=='OSError'
    assert r['outcomes']['kucoin']['status']=='MATCHED_UNVERIFIED_PROVENANCE'


def test_unsupported_provider_is_explicit():
    identity=fixture_identity()
    identity['venues']['other']={'base':'SOL','quote':'USDT','venue_symbol':'SOL-USDT',
                                 'evidence_locator':'https://example.org/other'}
    r=capture(identity,opener=fake_opener(),clock=lambda:1700000000)
    assert r['outcomes']['other']['status']=='ERROR'
    assert r['outcomes']['other']['reason']=='UNSUPPORTED_METADATA_PROVIDER'
    assert len(r['manifest'])==4
