"""Reproduce the targeted receipt-time admission and diagnostic record."""
import json
from pathlib import Path
from tools.m06_cases import cases
from tools.m06_study import body,h
from tools.m06_policy import priorities
from tools.m04_contract import build_conservative_plan
from tools.m05_replay import evaluate_snapshot


def targeted():
    records=[]
    for group in ('ident','context','bars','book'):
        folder=Path('/workspace/audit-'+group)
        for row in json.loads((folder/'manifest.json').read_bytes()):
            row['directory']=folder.name
            body(row)
            records.append(row)
    case,=cases(records,audit=True)
    names=list(case['venues'])
    obs=[]
    for r in records:
        if r['directory']=='audit-bars' and '-SOL-5m' in r['name']:
            v=r['name'].split('-')[0]
            if not any(case['venues'][v]['5m']['gaps']):
                obs.append(dict(id=r['name'],domain='technical',source_id=v,closed=True,
                                candles_count=64,observed_at=case['bar_end'],status='OK',
                                available_at=r['received_at'],source_locator=r['url']))
        if r['directory']=='audit-book' and r['name'] in names:
            v=r['name']
            info=case['venues'][v]
            if info['fresh'] and info['top_covers']:
                obs.append(dict(id='book-'+v,domain='liquidity',source_id=v,status='OK',
                                observed_at=h.utc(h._time(case['cutoff']).timestamp()-info['age']),
                                available_at=r['received_at'],source_locator=r['url']))
    request=dict(request_id='audit-'+case['cutoff'],asset='SOL-USDT',market='SPOT',
                 as_of=case['cutoff'],identity_status='REQUIRE_EXTERNAL_VERIFICATION',
                 observations=obs,interval='5m',max_age_seconds=300,
                 coverage=dict(registered=names,selected=names,attempted=names,
                               successful=names,failed=[],excluded=[],used_for_comparison=[]),
                 source_outcomes=[dict(source_id=v,status='OK',reason=None) for v in names])
    plan=build_conservative_plan(request)
    admission=evaluate_snapshot(request,plan,{},trusted_keys={},evaluation_as_of=case['cutoff'],
                                reference_venue='kucoin')
    return dict(records=records,diagnostic=case,plan=plan,admission=admission,
                priorities=priorities(plan['horizon'],['regime']))


if __name__=='__main__':
    print(json.dumps(targeted(),default=str,indent=2))
