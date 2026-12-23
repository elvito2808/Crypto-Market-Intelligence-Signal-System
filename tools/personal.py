"""Owner review of recorded observations. No network, orders or model calls."""
from decimal import Decimal as D
from tools.market_data import INTERVALS


def direction(domain, facts):
    """Describe the proxy only. Do not equate missing evidence with stability."""
    name = domain['domain']
    rows = {k: facts[k] for k in domain['evidence_ids'] if k in facts}
    if name in ('technical', 'liquidity'):
        return domain.get('observed_direction','UNDETERMINED'), domain.get('direction_basis')
    votes = []
    basis = {
        'fundamental':'تغییر عرضهٔ ضمنی، بدون فرض فروش',
        'on_chain':'تغییر ارزش قفل‌شده، حساس به قیمت',
        'derivatives':'فشار موقعیت‌ها و نرخ تأمین مالی، کاهش موقعیت باز جهت قطعی ندارد',
        'news':'شاخص احساسات عمومی، اثر رویداد جداگانه بررسی شود',
        'macro':'جهت سهام و ذخایر در مقابل دلار و نرخ بهره',
        'regime':'حرکت اخیر مرجع با همبستگی قوی، بدون استنباط علیت',
    }
    for key, x in rows.items():
        def vote(field, sign=1):
            if x.get(field) is not None:
                votes.append(sign * D(x[field]).compare(0))
        if name=='regime' and abs(D(x.get('r') or 0))>=D('0.7'):
            vote('benchmark_return', 1 if D(x['r'])>0 else -1)
        elif name == 'macro':
            if key in ('macro/dollar','macro/equities','macro/reserves'):
                vote('change_pct', -1 if key=='macro/dollar' else 1)
            elif key=='macro/macro':
                vote('change_bp', -1)
        elif name == 'fundamental' and x.get('implied_supply_change_pct') is not None:
            if abs(D(x['implied_supply_change_pct'])) < D('1e-10'):
                votes.append(0)
            else:
                vote('implied_supply_change_pct', -1)
        elif key == 'on_chain/tvl':
            vote('change_pct')
        elif name == 'derivatives':
            vote('funding_fraction')
        elif name == 'news' and x.get('market_index') is not None:
            votes.append(D(x['market_index']).compare(50))
    if name=='derivatives' and votes and any(D(x.get('oi_change_pct') or 0)<0 for x in rows.values()):
        return 'MIXED', basis[name]
    if name=='news' and any(x.get('material_event') for x in rows.values()):
        return 'UNDETERMINED', basis[name]
    signs=set(votes)-{0}
    label = ('UNDETERMINED' if not votes else 'MIXED' if len(signs)>1 else
             'BULLISH' if 1 in signs else 'BEARISH' if -1 in signs else 'NEUTRAL')
    return label,basis.get(name)


def assessment(report):
    facts=report.get('calculations',{})
    impacts=report.get('evidence_review',{}).get('impact',{})
    long_window=INTERVALS.get(report.get('interval'),0)>=14400
    domains={}
    for d in report.get('domains',[]):
        name=d['domain']
        level=impacts.get(name,{}).get('importance','CONTEXT')
        if (long_window and name in ('macro','fundamental')) or (
                not long_window and name in ('derivatives','news')):
            level='HIGH'
        try:
            label,basis=direction(d,facts)
        except (ValueError,TypeError,ArithmeticError):
            label,basis='UNDETERMINED','خطای تفسیر داده'
        domains[name]=dict(direction=label,basis=basis,importance=level)
    venues=report.get('diagnostics',{}).get('venues',{})
    reasons=[k+'/'+str(v.get('signal_blocker') or v.get('signal_error') or v.get('state'))
             for k,v in venues.items() if not v.get('candidate_side')]
    if report.get('signal_reason') or report.get('reason'):
        reasons.append(report.get('signal_reason') or report['reason'])
    status=report.get('scenario_status')
    if report.get('admission')=='REJECTED' or not venues:
        action='INSUFFICIENT_DATA'
    elif report.get('signals') and status in ('RESEARCH_BUY','RESEARCH_EXIT'):
        action=status.removeprefix('RESEARCH_')
    elif all(v.get('state')=='INSUFFICIENT_EVIDENCE' or v.get('signal_error') or
             v.get('signal_blocker') in ('NO_VALID_BOOK','NO_CONFIRMATION','NO_HORIZON',
                                         'QUOTE_TIME','STAGE_FAILURE') for v in venues.values()):
        action='INSUFFICIENT_DATA'
    else:
        action='WAIT'
    return dict(preliminary=action,domains=domains,review_reasons=reasons,
                requires_host_review=True,method='personal-v1',minimum_net_reward_risk='1')
