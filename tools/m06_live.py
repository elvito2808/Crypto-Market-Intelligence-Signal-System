"""One-shot public evidence capture for Q-M06-DATA-01."""
import time
from tools.m05_public import SOURCES, CHAIN, PRIMARY, supplement, rpc, collect
from tools.m06_expand import GATE, STEPS, url


def cases():
    sources={k:SOURCES[k] for k in ('solana','usdt','chain','news','secondary','macro')}
    sources.update(CHAIN)
    sources.update({k:PRIMARY[k] for k in ('status','native_sol','wrapped_sol','inflation')})
    sources.update({k:v for k,v in supplement(0).items() if k in
                    ('sol_currency','usdt_currency','perp','funding','bank','mint','fees')})
    sources.update(issuance=rpc('getInflationRate',[]),
                   revenue='https://api.llama.fi/summary/fees/solana?dataType=dailyRevenue',
                   flows='https://stablecoins.llama.fi/stablecoincharts/Solana',
                   unlocks='https://api.llama.fi/emissions/solana',
                   fees_public='https://www.kucoin.com/vip/level',
                   gate_fee='https://www.gate.com/fee',
                   binance_fee='https://www.binance.com/en/fee/trading')
    collect('../expanded-context',sources)
    for case,intervals in enumerate([('1h','30m'),('30m','5m')]):
        end=int(time.time())//STEPS[intervals[0]]*STEPS[intervals[0]]
        collect('../expanded-bars'+str(case),{
            f'{v}-{b}-{i}':url(v,b,i,end-64*STEPS[i],end)
            for v in ('kucoin','binance','gate') for b in ('SOL','BTC') for i in intervals})
        collect('../expanded-book'+str(case),dict(kucoin=SOURCES['book_kucoin'],
                binance=SOURCES['book_binance'],gate=GATE+'order_book?currency_pair=SOL_USDT&limit=20',
                ticker='https://api.kucoin.com/api/v1/market/allTickers'))


if __name__=='__main__':
    cases()
