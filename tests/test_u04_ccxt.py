"""Offline U-04 differential evaluation. No exchange fetches or credentials."""
from decimal import Decimal as D
import socket

import pytest

from tools import adaptive, domain_sources, providers
from tools.kucoin import utc

ccxt = pytest.importorskip('ccxt')
T = 1800000000000
NOW = utc(T / 1000)
PROFILE = {'symbol': 'BTC'}
OKX = dict(instId='BTC-USDT-SWAP', instType='SWAP', uly='BTC-USDT', settleCcy='USDT',
           ctType='linear', ctVal='0.01', ctMult='1', ctValCcy='BTC', state='live')
OI = dict(instType='SWAP', instId=OKX['instId'], ts=str(T), oi='120', oiCcy='1.2', oiUsd='72000')


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def blocked(*args, **kwargs):
        pytest.fail('network prohibited')
    monkeypatch.setattr(socket.socket, 'connect', blocked)
    monkeypatch.setattr(socket, 'getaddrinfo', blocked)
    monkeypatch.setattr(ccxt.Exchange, 'fetch', blocked)


def venue(name):
    assert ccxt.__version__ == '4.5.99'
    return getattr(ccxt, name)()


def direct(key, rows):
    output = []
    def include(domain, name, stamp, fields, ttl):
        assert domain == 'derivatives' and key == name
        output.append((stamp, fields))
    if key in ('oi', 'derivatives'):
        adaptive.context(key, dict(code='0', data=rows), 'BTC', 'bitcoin', True, T/1000, include)
    elif key in ('ku_oi', 'settled'):
        providers.parse(key, dict(code='200000', data=rows), PROFILE, NOW, include)
    else:
        domain_sources.parse(key, rows, PROFILE, NOW, include, {})
    result, = output
    return result


def okx_market(exchange, spec):
    m = exchange.parse_market(spec)
    if not (m['active'] and m['swap'] and m['linear'] and not m['inverse']
            and m['symbol'] == 'BTC/USDT:USDT' and m['id'] == OKX['instId']
            and spec.get('ctType') == 'linear' and spec.get('ctValCcy') == 'BTC'
            and spec.get('ctMult') == '1' and m['contractSize'] is not None
            and D(str(m['contractSize'])) == D(spec['ctVal']) > 0):
        raise ValueError('CONTRACT')
    return m


def compare_oi(exchange, spec, row):
    m = okx_market(exchange, spec)
    stamp, fields = direct('oi', [row])
    parsed = exchange.parse_open_interest(row, m)
    amount = D(fields['open_interest_contracts'])
    base = amount * D(spec['ctVal'])
    if (parsed['timestamp'] != T or stamp != NOW or D(str(parsed['openInterestAmount'])) != amount
            or D(row['oiCcy']) != base or D(str(parsed['baseVolume'])) != base):
        raise ValueError('OI_UNIT_OR_TIME')
    return base, parsed


def test_okx_units():
    base, parsed = compare_oi(venue('okx'), OKX, OI)
    assert (parsed['openInterestAmount'], base, parsed['openInterestValue']) == (120, D('1.2'), 72000)


@pytest.mark.parametrize('change', [dict(instType='FUTURES'), dict(ctType='inverse'),
    dict(ctValCcy='USD'), dict(ctMult='2'), dict(ctVal=None), dict(ctVal='0'),
    dict(settleCcy='BTC'), dict(state='suspend')])
def test_bad_contract(change):
    with pytest.raises(ValueError, match='CONTRACT'):
        okx_market(venue('okx'), {**OKX, **change})


@pytest.mark.parametrize('change', [dict(oiCcy='120'), dict(ts=str(T-1))])
def test_bad_oi(change):
    with pytest.raises(ValueError, match='OI_UNIT_OR_TIME'):
        compare_oi(venue('okx'), OKX, {**OI, **change})


def test_default_float_loses_integer_precision():
    row = dict(OI, oi='9007199254740993', oiCcy='90071992547409.93')
    _, direct_fields = direct('oi', [row])
    assert D(direct_fields['open_interest_contracts']) == 9007199254740993
    with pytest.raises(ValueError, match='OI_UNIT_OR_TIME'):
        compare_oi(venue('okx'), OKX, row)


def funding(hours):
    start = T + 3600000
    return dict(instType='SWAP', instId=OKX['instId'], ts=str(T), fundingRate='-0.00015',
                fundingTime=str(start), nextFundingTime=str(start + hours*3600000))


def funding_key(exchange, row):
    stamp, fields = direct('derivatives', [row])
    start, end = int(row['fundingTime']), int(row['nextFundingTime'])
    if not T < start < end or stamp != NOW:
        raise ValueError('FUNDING_TIME')
    parsed = exchange.parse_funding_rate(row, okx_market(exchange, OKX))
    assert parsed['timestamp'] is None  # ts retained only in raw info
    assert D(str(parsed['fundingRate'])) == D(fields['funding_fraction']) == D('-0.00015')
    assert (parsed['fundingTimestamp'], parsed['nextFundingTimestamp']) == (start, end)
    assert parsed['interval'] == str((end-start)//3600000)+'h'
    return stamp, start, end


@pytest.mark.parametrize('hours', [1, 4, 8])
def test_funding_period(hours):
    assert funding_key(venue('okx'), funding(hours)) == (NOW, T+3600000, T+(hours+1)*3600000)


def test_separate_intervals():
    ex = venue('okx')
    assert len({funding_key(ex, funding(h)) for h in (4, 8)}) == 2


@pytest.mark.parametrize('hours', [0, -1])
def test_bad_period(hours):
    with pytest.raises(ValueError, match='FUNDING_TIME'):
        funding_key(venue('okx'), funding(hours))


def test_settled():
    row = dict(symbol='XBTUSDTM', fundingRate='0.0002', timepoint=T-3600000)
    stamp, fields = direct('settled', [row])
    parsed = venue('kucoinfutures').parse_funding_rate_history(row)
    assert stamp == utc(parsed['timestamp']/1000) == utc(T/1000-3600)
    assert D(fields['settled_fraction']) == D(str(parsed['fundingRate'])) == D('0.0002')
    assert 'funding_fraction' not in fields


@pytest.mark.parametrize('name,key,step', [('gate','stats',300), ('binance','position',300),
                                           ('kucoinfutures','ku_oi',900)])
def test_history(name, key, step):
    def row(t, n):
        if key == 'stats':
            return dict(contract='BTC_USDT', time=t//1000, open_interest=n)
        if key == 'position':
            return dict(symbol='BTCUSDT', timestamp=t, sumOpenInterest=n)
        return dict(symbol='XBTUSDTM', ts=t, openInterest=n)
    rows = [row(T-step*1000, '100'), row(T, '120')]
    stamp, fields = direct(key, rows)
    ex = venue(name)
    parsed = [ex.parse_open_interest(x) for x in rows]
    assert [x['timestamp'] for x in parsed] == [T-step*1000, T]
    assert stamp == NOW and D(fields['oi_change_pct']) == 20
    assert [x['openInterestAmount'] for x in parsed] == [100, 120]
    if key == 'ku_oi':
        assert fields['period_seconds'] == 900 and D(fields['history'][-1][1]) == 120
        assert parsed[-1]['openInterestValue'] is None
    else:
        assert fields['unit'] == ('contracts' if key == 'stats' else 'BTC')
        assert D(fields['open_interest']) == 120
    with pytest.raises(ValueError, match='INTERVAL|OI_GAP'):
        direct(key, [row(T-step*2000, '100'), rows[-1]])


def test_decimal_opt_in_preserves_contracts():
    ex = venue('okx')
    ex.number = D
    row = dict(OI, oi='9007199254740993', oiCcy='90071992547409.93')
    base, parsed = compare_oi(ex, OKX, row)
    assert parsed['openInterestAmount'] == 9007199254740993
    assert base == D('90071992547409.93')


def test_binance_fraction_roundtrip():
    ex = venue('binance')
    value = '123456789.123456789'
    rows = [dict(symbol='BTCUSDT', timestamp=t, sumOpenInterest=n)
            for t, n in [(T-300000, '123456789'), (T, value)]]
    expected = D(direct('position', rows)[1]['open_interest'])
    assert expected == D(value)
    assert D(str(ex.parse_open_interest(rows[-1])['openInterestAmount'])) != expected
    ex.number = D
    assert ex.parse_open_interest(rows[-1])['openInterestAmount'] == expected


def test_observation_timestamp_is_not_settlement():
    ex = venue('okx')
    row = funding(8)
    shifted = dict(row, ts=str(T-60000))
    assert direct('derivatives', [shifted])[0] != direct('derivatives', [row])[0]
    market = okx_market(ex, OKX)
    outputs = [ex.parse_funding_rate(x, market) for x in (row, shifted)]
    assert all(x['timestamp'] is None for x in outputs)
    assert outputs[0]['fundingTimestamp'] == outputs[1]['fundingTimestamp']
    assert outputs[0]['info']['ts'] != outputs[1]['info']['ts']


@pytest.mark.parametrize('bad', [dict(instId='ETH-USDT-SWAP'), dict(instType='SPOT')])
def test_wrong_instrument(bad):
    with pytest.raises(ValueError, match='SWAP_ID'):
        direct('oi', [{**OI, **bad}])


def test_missing_period_stays_unknown():
    row = funding(4)
    del row['nextFundingTime']
    assert 'interval' not in direct('derivatives', [row])[1]
    with pytest.raises(KeyError, match='nextFundingTime'):
        funding_key(venue('okx'), row)
