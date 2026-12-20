"""Build the file-indexed capture inventory without redistributing raw bodies."""
import json
from pathlib import Path
from tools.m06_study import OUT, ROOT, body, h, decode, STEPS
from xml.etree import ElementTree


def fields(r):
    name=r['name']
    info=dict(instrument=None,units=None,event_time=None,publication=None)
    if r['http']!=200:
        return info
    raw=body(r)
    if 'interval' in r or r['directory'].startswith('expanded-bars'):
        if 'interval' in r:
            v,b,i=r['venue'],r['base'],r['interval']
        else:
            v,b,i=name.split('-')
        ts=[x[0] for x in decode(v,json.loads(raw),STEPS[i])]
        info.update(instrument=b+'-USDT Spot',units='USDT/'+b+', '+b+', USDT',
                    event_time=[h.utc(min(ts)),h.utc(max(ts)+STEPS[i])])
    elif r['directory'].startswith('expanded-book'):
        d=json.loads(raw)
        d=d.get('data',d)
        stamp=d.get('time',d.get('update'))
        info.update(instrument='SOL-USDT Spot',units='USDT/SOL, SOL',event_time=h.utc(stamp/1000) if stamp else None)
    elif name in ('news','secondary'):
        info['publication']=ElementTree.fromstring(raw).findtext('channel/item/pubDate')
    elif name in ('perp','funding'):
        info.update(instrument='SOLUSDTM perpetual',units='provider contracts or fractional rate')
        if name=='funding':
            info['event_time']=h.utc(json.loads(raw)['data']['timePoint']/1000)
    elif name in ('fees','revenue','flows','chain'):
        d=json.loads(raw)
        t=d['totalDataChart'][-1][0] if isinstance(d,dict) else d[-1]['date']
        info.update(event_time=h.utc(int(t)),units='USD series')
    elif name in ('solana','usdt','mint'):
        info['event_time']=json.loads(raw)['last_updated']
    elif name=='bank':
        info.update(event_time=json.loads(raw)['refRates'][0]['effectiveDate'],units='percent')
    elif name in ('supply_final','mint_final','epoch_final'):
        d=json.loads(raw)['result']
        info.update(event_time=dict(slot=d['absoluteSlot'] if name=='epoch_final' else d['context']['slot']),
                    units={'supply_final':'lamports','mint_final':'USDT raw 6 decimals','epoch_final':'slot'}[name])
    elif r['directory'] in ('expanded-meta','expanded-history') or name=='btc_symbol':
        info['instrument']=('BTC' if 'BTC' in name or name=='btc_symbol' else 'SOL')+'-USDT Spot'
    return info


def inventory():
    rows=[]
    for f in sorted(ROOT.glob('*.jsonl'))+sorted(ROOT.parent.glob('expanded-*/manifest.json')):
        records=json.loads(f.read_bytes()) if f.suffix=='.json' else map(json.loads,f.read_text().splitlines())
        for r in records:
            name=r['name']
            key=f.parent.name+'/'+name
            r.update(directory=f.parent.name,id=key,available_at=r['received_at'],
                     source=r['url'].split('/')[2],flags=[] if r['http']==200 else [r['outcome']])
            if r['sha256']:
                body(r)
            rows.append(r|fields(r))
    return dict(schema='expanded-1',scope='SOL-USDT and BTC-USDT Spot, SOL context',
                lineage='GET URL or RPC → raw bytes → m06_study.decode or m06_cases. UTC bar open in raw rows, price USDT/base, volume base, turnover USDT. Other event/publication times and units per domain report, unknown unless stated. Single collection host.',
                records=rows)


if __name__=='__main__':
    (OUT/'historical-dataset-manifest.json').write_text(json.dumps(inventory(),indent=2)+'\n')
