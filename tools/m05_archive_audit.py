"""Audit preserved HTTP bodies offline. Unavailable originals are never recaptured."""
import json
from pathlib import Path
from xml.etree import ElementTree

from tools.m04_contract import _time
from tools.m05_domains import require
from tools.m05_public import SOURCES, supplement, PRIMARY, CHAIN, rpc
from tools.m05_sol_case import ROOT, END, read_capture, digest, replay_case


def audit(workspace=Path('/workspace')):
    records, tracked = read_capture(ROOT)
    expected = SOURCES | supplement(END) | PRIMARY | CHAIN | {
        'slot_time': rpc('getBlockTime', [483943709])}
    require(records.keys() == expected.keys(), 'SOURCE_SET')
    results = {}
    for key, r in records.items():
        request = (r['url'], r['rpc']) if 'rpc' in r else r['url']
        require(expected[key] == request and _time(r['started_at']) <= _time(r['received_at']),
                'REQUEST_OR_TIME')
        require((r['outcome'], r['http']) in [('RECEIVED', 200), ('HTTP_ERROR', 403),
                ('HTTP_ERROR', 404), ('HTTP_ERROR', 451), ('HTTP_ERROR', 308)], 'HTTP_OUTCOME')
        body = tracked.get(key)
        if body is None:
            path = workspace/r['archive']/(key+'.raw')
            if not path.is_file():
                results[key] = 'UNAVAILABLE'
                continue
            body = path.read_bytes()
        require(digest(body) == r['sha256'] and len(body) == r['size'], 'RAW_INTEGRITY:'+key)
        if r['http'] != 200:
            require(bool(body.strip()), 'EMPTY_ERROR')
            kind = 'error/redirect'
        elif key in ('news','secondary'):
            require(ElementTree.fromstring(body).find('channel/item/title') is not None, 'RSS')
            kind = 'RSS'
        elif key in ('token','inflation','native_sol','wrapped_sol','macro_schedule','cpi'):
            require(b'<html' in body.lower() and b'<title' in body.lower(), 'HTML')
            kind = 'HTML'
        elif key == 'policy':
            require(body.startswith(b'observation_date,DFF'), 'CSV')
            kind = 'CSV'
        else:
            data = json.loads(body)
            if 'rpc' in r:
                require(data['id'] == r['rpc']['id'] and 'result' in data, 'RPC')
            elif key == 'chain':
                require(all('date' in x and 'tvl' in x for x in data), 'TVL')
            elif 'kucoin.com' in r['url']:
                require(data['code'] == '200000' and data['data'], 'KUCOIN')
            else:
                field = {'fees':'totalDataChart','bank':'refRates','treasury':'data',
                         'status':'incidents'}.get(key, 'id')
                require(field in data, 'OBJECT:'+key)
            kind = 'JSON'
        results[key] = dict(schema=kind, http=r['http'], location='Git' if key in tracked else 'workspace')
    require(json.dumps(replay_case(), indent=2)+'\n' == (ROOT/'report.json').read_text(), 'REPLAY_DRIFT')
    return results


if __name__ == '__main__':
    print(json.dumps(audit(), indent=2))
