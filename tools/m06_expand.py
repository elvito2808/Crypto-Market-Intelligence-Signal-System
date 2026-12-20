"""Explicit public capture. No redirects or retries."""
import time
from datetime import datetime, timezone
from tools.m05_public import capture, SOURCES, Path, json, ThreadPoolExecutor

ROOT = Path('/workspace/expanded-history')
END = int(datetime(2026,12,17,tzinfo=timezone.utc).timestamp())
STEPS = {'1h':3600,'30m':1800,'5m':300}
GATE = 'https://api.gateio.ws/api/v4/spot/'


def pages(step, limit):
    t = END-(365 if step==3600 else 90)*86400
    while t < END:
        end = min(t+limit*step, END)
        yield t,end
        t = end


def url(v,b,i,t,e):
    if v=='kucoin':
        interval = {'1h':'1hour','30m':'30min','5m':'5min'}[i]
        return f'https://api.kucoin.com/api/v1/market/candles?symbol={b}-USDT&type={interval}&startAt={t}&endAt={e-1}'
    if v=='binance':
        return f'https://api.binance.com/api/v3/klines?symbol={b}USDT&interval={i}&startTime={t*1000}&endTime={e*1000-1}&limit=1000'
    return GATE+f'candlesticks?currency_pair={b}_USDT&interval={i}&from={t}&to={e-1}'


def active(v,b,x):
    if v=='gate':
        return x['id']==b+'_USDT' and (x['base'],x['quote'],x['trade_status'])==(b,'USDT','tradable')
    if v=='kucoin':
        r=x['data']
        return r['symbol']==b+'-USDT' and r['enableTrading'] is True and (r['baseCurrency'],r['quoteCurrency'],r['enableTrading'])==(b,'USDT',True)
    r,=x['symbols']
    return r['symbol']==b+'USDT' and r['isSpotTradingAllowed'] is True and (r['baseAsset'],r['quoteAsset'],r['status'],r['isSpotTradingAllowed'])==(b,'USDT','TRADING',True)


def download(v):
    with (ROOT/(v+'.jsonl')).open('x') as out:
        def get(name,locator,**fields):
            time.sleep(.45)
            row=capture(ROOT,name,locator)
            print(json.dumps(row|fields),file=out,flush=True)
            print(name,row['http'],row.get('size'),flush=True)
            return row['http']==200
        assets=[]
        for b in ('SOL','BTC'):
            loc=(GATE+'currency_pairs/SOL_USDT' if v=='gate' else SOURCES[v]).replace('SOL',b)
            name=v+b
            if not get(name,loc) or not active(v,b,json.loads((ROOT/(name+'.raw')).read_bytes())):
                return
            assets.append(b)
        for i,step in STEPS.items():
            for t,e in pages(step, 1499 if v=='kucoin' else 999):
                for b in assets:
                    if not get(f'{v}-{b}-{i}-{t}',url(v,b,i,t,e),venue=v,base=b,interval=i,start=t,end=e):
                        return


if __name__=='__main__':
    ROOT.mkdir()
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(download,['kucoin','binance','gate']))


def gate_tail():
    """Distinct permitted 8800-bar suffix after Gate reported its retention limit."""
    with (ROOT/'gate_tail.jsonl').open('x') as out:
        for t in range(END-8800*300,END,880*300):
            for b in ('SOL','BTC'):
                time.sleep(.5)
                e=t+880*300
                row=capture(ROOT,f'gate-{b}-5m-{t}',url('gate',b,'5m',t,e))
                print(json.dumps(row|dict(venue='gate',base=b,interval='5m',start=t,end=e)),
                      file=out,flush=True)
                if row['http']!=200:
                    return
