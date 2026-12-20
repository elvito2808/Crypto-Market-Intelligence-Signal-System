"""Owner-run, read-only capture of public Spot instrument metadata (NO trading).

Do not call online as the assistant without explicit owner approval; tests inject fixtures.
"""
import argparse
import json
import time
from urllib.parse import urlencode
from urllib.request import urlopen
from urllib.error import HTTPError

from tools.kucoin import utc
from tools.identity import validate_identity, verify_instrument_metadata


def endpoint(name, symbol):
    if name == 'kucoin': return 'https://api.kucoin.com/api/v2/symbols/' + symbol
    if name == 'binance': return 'https://api.binance.com/api/v3/exchangeInfo?' + urlencode({'symbol':symbol})
    if name == 'coinbase': return 'https://api.exchange.coinbase.com/products/' + symbol
    if name == 'okx': return 'https://www.okx.com/api/v5/public/instruments?' + urlencode({'instType':'SPOT','instId':symbol})
    raise ValueError('UNSUPPORTED_METADATA_PROVIDER')


def capture(identity, *, opener=urlopen, clock=time.time):
    """Gather official-shaped public observations; partial failures remain explicit."""
    base, quote = identity['base'], identity['quote']
    bindings = validate_identity(base, quote, identity)
    results = {}
    manifest = {}
    for name,binding in bindings['venues'].items():
        item = {'source_id':name,'attempted':False,'status':'ERROR','reason':None}
        results[name] = item
        try:
            url = endpoint(name,binding['venue_symbol'])
        except ValueError:
            item['reason']='UNSUPPORTED_METADATA_PROVIDER'; continue
        item['attempted'] = True
        try:
            with opener(url,timeout=8) as response:
                data = response.read(500001)
            if len(data)>500000: raise ValueError('METADATA_TOO_LARGE')
            payload=json.loads(data)
            now=int(clock())
            observed={'source_url':url,'retrieved_at':utc(now),'payload':payload}
            parsed=verify_instrument_metadata(name,binding,base,quote,observed,as_of=now)
            manifest[name]=observed
            item.update(status='MATCHED_UNVERIFIED_PROVENANCE',reason=None,retrieved_at=parsed['retrieved_at'])
        except HTTPError as exc:
            item['reason']='HTTP_'+str(exc.code)
        except (OSError,ValueError,TypeError) as exc:
            item['reason']=type(exc).__name__ if not isinstance(exc,ValueError) else str(exc)
    return {'manifest':manifest,'outcomes':results,
            'note':'Matched venue metadata syntax and symbol only. Canonical project/network and independent source authenticity remain unverified.'}


def main():
    p=argparse.ArgumentParser(description='Owner-run public read-only Spot instrument metadata; no credentials')
    p.add_argument('--identity-file',required=True,help='Identity JSON plus explicit base and quote')
    p.add_argument('--output',required=True,help='JSON metadata snapshots saved to this local path')
    a=p.parse_args()
    try:
        with open(a.identity_file,encoding='utf-8-sig') as file: identity=json.load(file)
        report=capture(identity)
        with open(a.output,'w',encoding='utf-8') as file:
            json.dump(report['manifest'],file,ensure_ascii=False,indent=2)
    except (OSError,ValueError,KeyError,TypeError) as exc:
        print(json.dumps({'status':'ERROR','reason':str(exc)}));return 1
    print(json.dumps({'status':'PARTIAL' if any(x['status']=='ERROR' for x in report['outcomes'].values()) else 'OK',
                      'output_file':a.output,'outcomes':report['outcomes'],'note':report['note']},indent=2))
    return 0 if report['manifest'] else 2


if __name__=='__main__': raise SystemExit(main())
