"""Explicitly authorized M-05 public GET and read-only RPC capture only. No implicit retries."""
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from tools.instrument_metadata import endpoint
from tools.market_data import REGISTRY


def utc():
    return datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def capture(directory, name, source, prepare=None, validators=None):
    url, rpc = source if isinstance(source, tuple) else (source, None)
    if rpc and rpc['method'] not in ('getSupply', 'getTokenSupply', 'getEpochInfo', 'getBlockTime', 'getInflationRate'):
        from tools.providers import ledger_request
        if not prepare or source!=ledger_request(name):
            raise ValueError('READ_ONLY_ONLY')
    record = dict(name=name, url=url, started_at=utc(), http=None, sha256=None)
    if rpc:
        record['rpc'] = rpc
    try:
        try:
            request = Request(url, json.dumps(rpc).encode(), {'Content-Type':'application/json'}) if rpc else url
            if validators and not rpc:
                request=Request(url,headers=validators)
            if prepare:
                request=prepare(name,request)
            response = build_opener(NoRedirect).open(request, timeout=12)
        except HTTPError as error:
            response = error
            # One exact, credential-free canonical path only. Never follow arbitrary Location.
            canonical='https://www.bnbchain.org/en/blog/rss'
            if (prepare and name=='release' and not rpc and url==canonical+'/' and error.code==308
                    and error.headers.get('Location') in (canonical,'/en/blog/rss')):
                error.close()
                record.update(redirect_http=308,original_url=url,url=canonical)
                try:
                    response=build_opener(NoRedirect).open(canonical,timeout=12)
                except HTTPError as final:
                    response=final
        with response:
            record.update(http=response.status, server_date=response.headers.get('Date'),
                          age=response.headers.get('Age'), content_type=response.headers.get('Content-Type'))
            if prepare:
                if validators is not None:
                    record.update(etag=response.headers.get('ETag'),last_modified=response.headers.get('Last-Modified'))
                retry=response.headers.get('Retry-After','')
                if response.status==429:
                    from tools.incremental import retry_delay
                    from time import time as clock
                    record['retry_seconds']=retry_delay(retry,clock())
                elif retry.isdigit() and len(retry)<10:
                    record['retry_seconds']=int(retry)
            body = response.read(5000001)
        record['received_at'] = utc()
        if prepare:
            from tools.providers import AUTH, api_keys
            from urllib.parse import quote_plus, quote
            secret=api_keys.get(AUTH[name][0]) if name in AUTH else ''
            if secret:
                payload = None
                if len(body) <= 5000000 and (response.status != 200 or body.lstrip().startswith(b'{')):
                    try:
                        payload = json.loads(body)
                    except (ValueError, RecursionError):
                        pass
                api_keys.notice(AUTH[name][0], response.status, payload, record.get('retry_seconds'))
            if secret and any(form.encode() in body for form in (secret,quote_plus(secret),quote(secret,safe=''))):
                record['outcome']='UNSAFE_RESPONSE'
                return record
        if len(body) > 5000000:
            record['outcome'] = 'TOO_LARGE'
        else:
            record.update(sha256=hashlib.sha256(body).hexdigest(), size=len(body),
                          outcome='RECEIVED' if response.status == 200 else 'HTTP_ERROR')
            if prepare and response.status!=200:
                return record
            (directory / (name+'.raw')).write_bytes(body)
    except OSError as exc:
        record.update(received_at=utc(), outcome=type(getattr(exc,'reason',exc)).__name__ if prepare else type(exc).__name__)
    return record


def collect(directory, sources):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    with ThreadPoolExecutor(4) as pool:
        jobs = [pool.submit(capture, directory, k, v) for k, v in sources.items()]
        records = [job.result() for job in jobs]
    (directory/'manifest.json').write_text(json.dumps(records, indent=2)+'\n')
    for r in records:
        print(r['name'], r['http'], r.get('size'), r.get('server_date'), r['outcome'])


SOURCES = {p.name: endpoint(p.name, 'SOLUSDT' if p.name == 'binance' else 'SOL-USDT')
           for p in REGISTRY}
SOURCES.update({
    'native': 'https://solana.com/docs/core/fees',
    'wrapped': 'https://solana.com/docs/tokens/basics/sync-native',
    'tether': 'https://tether.to/en/supported-protocols/',
    'solana': 'https://api.coingecko.com/api/v3/coins/solana',
    'usdt': 'https://api.coingecko.com/api/v3/coins/tether',
    'supply': 'https://api.solana.com/v1/total-supply',
    'chain': 'https://api.llama.fi/v2/historicalChainTvl/Solana',
    'derivatives': 'https://www.okx.com/api/v5/public/funding-rate?instId=SOL-USDT-SWAP',
    'oi': 'https://www.okx.com/api/v5/public/open-interest?instType=SWAP&instId=SOL-USDT-SWAP',
    'news': 'https://solana.com/news/rss.xml',
    'secondary': 'https://www.coindesk.com/arc/outboundfeeds/rss/',
    'macro': 'https://www.federalreserve.gov/feeds/press_monetary.xml',
    'calendar': 'https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm',
    'book_kucoin': 'https://api.kucoin.com/api/v1/market/orderbook/level2_20?symbol=SOL-USDT',
    'book_binance': 'https://api.binance.com/api/v3/depth?symbol=SOLUSDT&limit=20',
    'book_coinbase': 'https://api.exchange.coinbase.com/products/SOL-USDT/book?level=2',
    'book_okx': 'https://www.okx.com/api/v5/market/books?instId=SOL-USDT&sz=20',
})
for asset in ('SOL', 'BTC'):
    for interval in ('1H', '30m'):
        SOURCES[asset+interval] = ('https://www.okx.com/api/v5/market/candles?instId='
                                   + asset+'-USDT&bar='+interval+'&limit=100')


def supplement(end):
    sources = {
        'sol_currency': 'https://api.kucoin.com/api/v3/currencies/SOL',
        'usdt_currency': 'https://api.kucoin.com/api/v3/currencies/USDT',
        'perp': 'https://api-futures.kucoin.com/api/v1/contracts/SOLUSDTM',
        'funding': 'https://api-futures.kucoin.com/api/v1/funding-rate/SOLUSDTM/current',
        'policy': 'https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFF',
        'treasury': 'https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v2/accounting/od/avg_interest_rates?sort=-record_date&page%5Bsize%5D=10',
        'fees': 'https://api.llama.fi/summary/fees/solana',
        'network': 'https://solana.com/docs/core/fees/',
        'wsol': 'https://solana.com/docs/tokens/basics/sync-native/',
        'bank': 'https://markets.newyorkfed.org/api/rates/unsecured/effr/last/10.json',
        'mint': 'https://api.coingecko.com/api/v3/coins/solana/contract/Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB',
    }
    for asset in ('SOL', 'BTC'):
        for interval, step in [('1hour', 3600), ('30min', 1800)]:
            sources[asset+interval] = ('https://api.kucoin.com/api/v1/market/candles?symbol='
                                       + asset+f'-USDT&type={interval}&startAt={end-64*step}&endAt={end-1}')
    return sources

PRIMARY = {
    'native_sol': 'https://solana.com/developers/docs/core/fees',
    'wrapped_sol': 'https://solana.com/developers/docs/tokens/basics/sync-native',
    'token': 'https://solana.com/developers/docs/tokens',
    'status': 'https://status.solana.com/api/v2/incidents.json',
    'inflation': 'https://solana.com/staking',
    'settled': 'https://api-futures.kucoin.com/api/v1/contract/funding-rates?symbol=SOLUSDTM&from=1797714000000&to=1797800400000',
}


def rpc(method, params):
    return ('https://api.mainnet-beta.solana.com',
            dict(jsonrpc='2.0', id=1, method=method, params=params))


FINALIZED = {'commitment': 'finalized'}
CHAIN = {
    'supply_final': rpc('getSupply', [dict(FINALIZED, excludeNonCirculatingAccountsList=True)]),
    'mint_final': rpc('getTokenSupply', ['Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB', FINALIZED]),
    'epoch_final': rpc('getEpochInfo', [FINALIZED]),
    'macro_schedule': 'https://www.bls.gov/schedule/news_release/cpi.htm',
    'cpi': 'https://www.bls.gov/news.release/cpi.nr0.htm',
    'btc_symbol': endpoint('kucoin', 'BTC-USDT'),
}
