"""Diagnostic cases only. Absence of producer provenance blocks admission."""
import json
from decimal import Decimal as D
from tools.m06_study import OUT, body, decode, h, ind, require, Query, normalize, STEPS
from tools.m05_domains import sweep


def cases(records, *, audit=False):
    result=[]
    grids=[('5m','1m')] if audit else [('1h','30m'),('30m','5m')]
    for n,intervals in enumerate(grids):
        books='audit-book' if audit else 'expanded-book'+str(n)
        bars='audit-bars' if audit else 'expanded-bars'+str(n)
        cutoff=max(r['received_at'] for r in records if r['directory']==books)
        now=h._time(cutoff).timestamp()
        end=int(now)//STEPS[intervals[0]]*STEPS[intervals[0]]
        sources={}
        for r in records:
            if r['directory'] in (bars,books,'expanded-context','expanded-meta','audit-ident','audit-context'):
                require(h._time(r['received_at']).timestamp()<=now,'LATE')
                sources[r['directory'],r['name']]=r
        def get(directory,key):
            return json.loads(body(sources[directory,key]),parse_float=str)
        ticker=get(books,'ticker')['data']
        rate,=[x for x in ticker['ticker'] if x['symbol']=='SOL-USDT']
        venues={}
        for v in ('kucoin','binance','gate'):
            book=get(books,v)
            book=book.get('data',book)
            ask,buy=sweep(book['asks'],D(1),1)
            bid,sell=sweep(book['bids'],D(1),-1)
            stamp=book.get('time',book.get('update'))
            age=now-stamp/1000 if stamp else None
            fee=D(rate['takerFeeRate'])*D(rate['takerCoefficient']) if v=='kucoin' else None
            item=dict(ask=ask,bid=bid,impact_pct=[buy,sell],age=age,
                      fresh=age is not None and 0<=age<=15,
                      spread=D(book['asks'][0][0])-D(book['bids'][0][0]),
                      top_covers=all(D(book[k][0][1])>=1 for k in ('asks','bids')),
                      round_trip=ask-bid+(ask+bid)*fee+D('.02') if fee else None)
            for i in intervals:
                step=h.GRIDS[i][1]
                streams=[]
                for b in ('SOL','BTC'):
                    raw=get(bars,f'{v}-{b}-{i}')
                    status,rows,gaps=normalize(decode(v,raw,step),Query(b,'USDT',i,end-64*step,end,int(now)))
                    streams.append((rows,gaps))
                gaps=[s[1] for s in streams]
                view=dict(gaps=gaps)
                if not any(gaps):
                    x,y=[ind.returns([D(r['close']) for r in s[0]])[1:] for s in streams]
                    view.update(h.decision(streams[0][0],i,h.utc(end)),r=ind.corr(x,y),
                                split=[ind.corr(x[:31],y[:31]),ind.corr(x[31:],y[31:])],
                                volatility=h.metrics(streams[0][0],i)['return_volatility20_pct'][-1])
                item[i]=view
            venues[v]=item
        result.append(dict(cutoff=cutoff,bar_end=h.utc(end),ticker_age=now-ticker['time']/1000,
                           fee=rate['takerFeeRate'],venues=venues,production_authorized=False,
                           status='NO_SIGNAL',reason='No authenticated producer or complete material context',
                           admitted_sources=[],diagnostic_sources=list(venues)))
    return result


if __name__=='__main__':
    rows=json.loads((OUT/'historical-dataset-manifest.json').read_bytes())['records']
    print(json.dumps(cases(rows),default=str,indent=2))
