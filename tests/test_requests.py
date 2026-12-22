"""Owner prompt, per-asset isolation and evidence reporting. No HTTP."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

from tools import analyze, current, selected
from test_current import live


def test_prompt():
    assert selected.request_assets('تحلیل جامع: BTC، ETH, بیت کوین, ETH/USDT') == ['btc','eth']
    assert selected.request_assets('بیت کوین را تحلیل کن') == ['بیت کوین']
    for label in ('GRAM','GRAM/USDT','BTC/ETH','BTC/USD','BTC-USDC','BTC/USDT/USDT','BTC ETH','WBTC','DOGE-PERP'):
        assert selected.lookup(selected.request_assets(label)[0]) is None
    for bad in ('BTC,,ETH', 'تحلیل:', ','.join(['BTC']*21)):
        with pytest.raises(ValueError):
            selected.request_assets(bad)


def test_portable_entry(tmp_path, monkeypatch):
    monkeypatch.delenv('CMISS_DATA_DIR',raising=False)
    script = Path(__file__).resolve().parents[1]/'cmiss.py'
    result = subprocess.run([sys.executable,'-B',str(script),'--json','--','BTC/ETH'],
                            cwd=tmp_path,text=True,capture_output=True)
    assert result.returncode == 1
    assert json.loads(result.stdout)['reason']=='UNSUPPORTED_OWNER_ASSET_OR_PAIR'


def test_mixed_batch(live,monkeypatch,capsys):
    monkeypatch.delenv('CMISS_DATA_DIR',raising=False)
    monkeypatch.setattr(sys,'argv',['cmiss','--json','--','تحلیل: BTC, BTC/ETH، SOL, Solana'])
    original=current.public
    def fail_one(symbol, interval):
        if symbol=='BTC':
            raise RuntimeError('private upstream text')
        return original(symbol, interval)
    monkeypatch.setattr(current,'public',fail_one)
    assert analyze.main()==1
    raw=capsys.readouterr().out
    assert 'private upstream text' not in raw
    failed, unsupported, ok=json.loads(raw)
    assert failed['stage_errors']=={'market_collection':'RuntimeError'}
    assert unsupported['reason']=='UNSUPPORTED_OWNER_ASSET_OR_PAIR'
    assert len({x['analysis_id'] for x in (failed,unsupported,ok)})==3
    assert ok['asset']=='SOL-USDT' and len(ok['domains'])==8


def test_optional_failures(live,monkeypatch):
    collect=current.collect
    def partial(symbol, **opts):
        if symbol=='BTC-USDT' or opts['interval']!='1h':
            raise TimeoutError
        return collect(symbol,**opts)
    monkeypatch.setattr(current,'collect',partial)
    def unavailable(*args):
        raise RuntimeError('sensitive')
    monkeypatch.setattr(current.domain_sources,'news_review',unavailable)
    monkeypatch.setattr(current.domain_sources,'synthesis',unavailable)
    monkeypatch.setattr(current,'briefing',unavailable)
    report=analyze.analyze('SOL')
    assert set(report['stage_errors'])=={'regime','confirmation','news','synthesis','briefing'}
    assert 'technical/kucoin' in report['calculations']
    assert report['review']['valid_until'] is None
    text=current.persian(report)
    assert 'sensitive' not in text and 'خطا در بخش news' in text
    assert all(name in text for name in current.DOMAIN_NAMES.values())


def test_independent_context(live):
    live['stale']=True
    report=analyze.analyze('SOL')
    assert report['reason']=='NO_VERIFIED_CURRENT_WINDOW'
    assert 'fundamental/project' in report['independent_context']
    assert 'calculations' not in report and 'diagnostics' not in report


def test_arb_network():
    p=selected.lookup('ARB')
    assert selected.explorer_api(p).startswith('https://arbitrum.blockscout.com/')
    assert selected.matches_network(p,dict(chainName='Arbitrum One'))
    assert not selected.matches_network(p,dict(chainId='eth'))


def test_missing_news_and_invalid_supply(live,monkeypatch):
    fetch=current.fetch
    def incomplete(urls):
        records,data=fetch(urls)
        data['project']['market_data']={}
        if 'wire' in urls:
            data['wire']=[]
        return records,data
    monkeypatch.setattr(current,'fetch',incomplete)
    report=analyze.analyze('SOL')
    domains={d['domain']:d for d in report['domains']}
    assert domains['fundamental']['unavailable']['project']=='KeyError'
    assert domains['news']['unavailable']['wire']=='NO_RECENT_MATCH'
    assert domains['news']['observed_direction']=='UNDETERMINED'
    assert domains['technical']['direction_basis']=='CLOSE_VS_EMA20_AND_PREVIOUS'
    assert 'بدون خبر تازه مرتبط' in current.persian(report)
    assert report['scenario_status']=='NO_SIGNAL'


def test_rate_limit_scoped_to_batch(monkeypatch):
    calls=[]
    def limited(folder,key,url,authorize):
        calls.append(key)
        return dict(http=429,url=url)
    monkeypatch.setattr(current,'capture',limited)
    token=current.batch_limits.set(set())
    try:
        current.fetch({'project':'https://api.coingecko.com/api/v3/coins/bitcoin'})
        records,_=current.fetch({'project':'https://api.coingecko.com/api/v3/coins/solana',
                                 'wire':'https://cointelegraph.com/rss'})
        assert records['project']['outcome']=='SKIPPED_RATE_LIMIT'
        assert calls==['project','wire']
    finally:
        current.batch_limits.reset(token)
    assert current.batch_limits.get() is None


@pytest.mark.parametrize('network,expected', [('Arbitrum One',True), ('ETH',False)])
def test_token_fallback_requires_matching_network(live,monkeypatch,network,expected):
    profile=selected.lookup('ARB')
    fetch=current.fetch
    def missing_project(urls):
        records,data=fetch(urls)
        data.pop('project')
        data['meta_kucoin']['data'].update(symbol='ARB-USDT',baseCurrency='ARB')
        if 'currency' in urls:
            records['project'].update(http=429,outcome='HTTP_ERROR')
            data['currency']=dict(code='200000',data=dict(currency='ARB',chains=[
                dict(chainName=network,contractAddress=profile['contract'])]))
        if 'explorer' in urls:
            data['explorer']=dict(error='unavailable')
        return records,data
    monkeypatch.setattr(current,'fetch',missing_project)
    report=analyze.analyze('ARB')
    assert (report['admission']=='UNAUTHENTICATED') is expected
    if expected:
        assert report['identity']['venues']==['kucoin']
        assert report['provenance']['explorer']['excluded']=='EXPLORER_INCOMPLETE'
        assert report['owner_summary']['signal_review']['status']=='NO_SIGNAL'
    else:
        assert report['reason']=='NO_VERIFIED_SPOT_IDENTITY'


def test_single_prompt_in_process(live):
    assert analyze.analyze('سولانا را تحلیل کن')['asset']=='SOL-USDT'
    assert analyze.analyze('تحلیل جامع: SOL/USDT')['asset']=='SOL-USDT'
    assert analyze.analyze('GRAM')['reason']=='UNSUPPORTED_OWNER_ASSET_OR_PAIR'
    assert set(selected.REGISTRY)==set('BTC ETH SOL BNB XRP TRX LINK ADA DOGE LTC SUI HBAR UNI ICP ARB FIL VET SEI TIA'.split())
