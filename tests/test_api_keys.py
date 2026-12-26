import io
import json
from urllib.error import HTTPError

import pytest

from tools import api_keys as keys, blockscout_mcp as mcp, providers, recorder, m05_public
from test_evm_receipt import packet, TX, H, T, utc


def save(text):
    keys.FILE.write_text(text)
    keys.FILE.chmod(0o600)


def test_local(monkeypatch):
    save('CMC_API_KEY=private-sample\nBLOCKSCOUT_PRO_API_KEY=local-sample')
    assert providers.key_status('unlocks') == 'PRESENT'
    assert keys.get(mcp.KEY) == 'local-sample'
    monkeypatch.setenv('CMC_API_KEY', 'env-sample')
    assert keys.get('CMC_API_KEY') == 'env-sample'
    for text in ['private-sample', 'env-sample', 'local-sample']:
        with pytest.raises(ValueError, match='SECRET_IN_OUTPUT'):
            recorder.encode({'x': text})


def test_mixed(capsys):
    save('COINGECKO_DEMO_API_KEY=CG-fixture\nCRYPTOQUANT_API_KEY=CG-fixture')
    assert providers.key_status('project') == 'PRESENT'
    assert providers.key_status('cq_oi') == 'API_KEY_REQUIRED'
    assert 'CG-fixture' not in capsys.readouterr().err


@pytest.mark.parametrize('code,body,label', [
    (429, {}, 'RATE_LIMITED'), (403, {}, 'ACCESS_RESTRICTED'),
    (200, {'result': 'Max rate limit reached'}, 'RATE_LIMITED'),
    (200, {'error': {'code': -32429}}, 'RATE_LIMITED'),
    (429, {'status': {'error_code': 1010}}, 'QUOTA_EXHAUSTED'),
    (200, {'message': 'Quota exceeded'}, 'QUOTA_EXHAUSTED'),
])
def test_capture_alert(monkeypatch, tmp_path, capsys, code, body, label):
    save('CMC_API_KEY=private-sample')
    reply = io.BytesIO(json.dumps(body).encode())
    reply.status = code
    reply.headers = {'Retry-After': '60'}
    class Fake:
        def open(self, req, timeout):
            assert 'private-sample' in req.unredirected_hdrs.values()
            return reply
    monkeypatch.setattr(m05_public, 'build_opener', lambda *args: Fake())
    m05_public.capture(tmp_path, 'cmc_supply', 'https://pro-api.coinmarketcap.com/', providers.authorize)
    msg = capsys.readouterr().err
    assert keys.last_alert('CMC_API_KEY').endswith(label)
    assert 'CMC_API_KEY' in msg and label in msg and 'private-sample' not in msg


def test_mcp_limit(monkeypatch, capsys):
    save('BLOCKSCOUT_PRO_API_KEY=private-sample')
    class Fake:
        def open(self, req, timeout):
            assert req.full_url == mcp.URL and 'private-sample' in req.unredirected_hdrs.values()
            raise HTTPError(mcp.URL, 429, 'private-sample', {'Retry-After':'60'}, io.BytesIO())
    monkeypatch.setattr(mcp, 'build_opener', lambda *args: Fake())
    with pytest.raises(ValueError, match='HTTP_ERROR'):
        mcp.connect()
    msg = capsys.readouterr().err
    assert 'RATE_LIMITED' in msg and '60' in msg and 'private-sample' not in msg


def test_sse():
    assert mcp.response(b'data: {"method":"notify"}\n\ndata: {"id":2,"result":{"ok":1}}', 2) == {'ok': 1}


def test_mcp_compare(monkeypatch):
    p = packet()
    e = dict(log_index=3, token=dict(address_hash=p['getter']['to']), total=dict(value='1234567'),
             to='0x'+'b'*40, **{'from':'0x'+'0'*40})
    replies = [dict(status='ok', block_number=100, position=1, token_transfers=[e]),
               dict(block_details=dict(height=100, hash=H)), dict(result=18)]
    def read(name, args, ident):
        assert args['chain_id'] == '1'
        if ident == 4:
            assert args['block'] == 100
        return replies[ident-2]
    monkeypatch.setattr(mcp, 'connect', lambda: read)
    assert mcp.compare('LINK', TX, 3, p, utc(T)).startswith('MCP_MATCH')
    replies[-1]['result'] = 6
    with pytest.raises(ValueError, match='DECIMALS'):
        mcp.compare('LINK', TX, 3, p, utc(T))
