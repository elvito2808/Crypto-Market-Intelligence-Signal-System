"""Read-only classic KuCoin Spot hourly candle prototype."""
import argparse
import json
import time
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode
from urllib.request import urlopen

ENDPOINT = 'https://api.kucoin.com/api/v1/market/candles'
HOUR = 3600

def utc(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat().replace('+00:00', 'Z')

def normalize(payload, start, end, retrieved):
    if not isinstance(payload, dict) or payload.get('code') != '200000':
        raise ValueError('SOURCE_ERROR')
    rows = payload.get('data')
    if not isinstance(rows, list):
        raise ValueError('INVALID_DATA')
    if start % HOUR or end % HOUR or not 0 < end-start <= 1500*HOUR or end > retrieved:
        raise ValueError('INVALID_WINDOW')
    found = {}
    for row in rows:
        if not isinstance(row, list) or len(row) != 7 or not all(isinstance(x, str) for x in row):
            raise ValueError('INVALID_ROW')
        try:
            t = int(row[0]); o,c,h,l,v,q = map(Decimal,row[1:])
        except (ValueError, InvalidOperation) as exc:
            raise ValueError('INVALID_NUMBER') from exc
        if not all(x.is_finite() for x in (o,c,h,l,v,q)) or min(o,c,h,l)<=0 or min(v,q)<0 or not l<=min(o,c)<=max(o,c)<=h:
            raise ValueError('INVALID_OHLCV')
        if t % HOUR or t in found or t < start or t >= end:
            raise ValueError('INVALID_TIMESTAMP')
        found[t] = dict(open_at=utc(t),close_at=utc(t+HOUR),closed=True,open=str(o),high=str(h),low=str(l),close=str(c),base_volume=str(v),quote_turnover=str(q))
    missing = [utc(t) for t in range(start,end,HOUR) if t not in found]
    flags = []
    if missing: flags.append('GAPS')
    if end != retrieved//HOUR*HOUR: flags.append('HISTORICAL_WINDOW')
    if not found: status='MISSING'
    elif end-HOUR not in found or 'HISTORICAL_WINDOW' in flags: status='STALE'
    elif missing: status='MISSING'
    else: status='OK'
    return dict(schema_version='0.1',instrument_id='KuCoin:Spot:BTC-USDT',source_id='kucoin',source_locator=ENDPOINT,interval='1hour',price_unit='USDT/BTC',base_volume_unit='BTC',quote_turnover_unit='USDT',retrieved_at=utc(retrieved),window_start=utc(start),window_end_exclusive=utc(end),status=status,quality_flags=flags,missing_intervals=missing,candles=[found[t] for t in sorted(found)])

def fetch(count=24, *, clock=time.time, opener=urlopen):
    if not 1<=count<=1500: raise ValueError('INVALID_COUNT')
    end=int(clock())//HOUR*HOUR; start=end-count*HOUR
    url=ENDPOINT+'?'+urlencode(dict(symbol='BTC-USDT',type='1hour',startAt=start,endAt=end-1))
    with opener(url,timeout=15) as response:
        payload=json.load(response)
    return normalize(payload,start,end,int(clock()))

def main():
    p=argparse.ArgumentParser(); p.add_argument('--count',type=int,default=24); args=p.parse_args()
    try:
        result=fetch(args.count)
    except (OSError,ValueError) as exc:
        print(json.dumps({'status':'ERROR','error_code':type(exc).__name__,'detail':str(exc)})); return 1
    print(json.dumps(result,indent=2)); return 0 if result['status']=='OK' else 2

if __name__=='__main__': raise SystemExit(main())
