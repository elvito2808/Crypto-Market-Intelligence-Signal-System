"""Owner review of recorded observations. No network, orders or model calls."""
from decimal import Decimal as D
from tools.market_data import INTERVALS
from tools import context_review as context


def direction(domain, facts, asset="", interval="1h"):
    """Describe the proxy only. Do not equate missing evidence with stability."""
    name = domain['domain']
    rows = {k: facts[k] for k in domain['evidence_ids'] if k in facts}
    if name in ('technical', 'liquidity'):
        return domain.get('observed_direction','UNDETERMINED'), domain.get('direction_basis')
    if name=='derivatives':
        return context.derivatives(rows,facts)
    if name=='news':
        return 'UNDETERMINED','جهت خبر دارایی نیازمند بررسی متن است. احساسات عمومی جداست'
    if name=='on_chain':
        return 'UNDETERMINED','ارزش قفل‌شده یا ازدحام به‌تنهایی جریان خرید و فروش را مشخص نمی‌کند'
    votes = []
    basis = {
        'fundamental':'تغییر عرضهٔ ضمنی، بدون فرض فروش',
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
            if abs(D(x['implied_supply_change_pct'])) < context.supply_floor(asset,interval):
                votes.append(0)
            else:
                vote('implied_supply_change_pct', -1)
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
            label,basis=direction(d,facts,report.get('asset',''),report.get('interval','1h'))
        except (ValueError,TypeError,ArithmeticError):
            label,basis='UNDETERMINED','خطای تفسیر داده'
        domains[name]=dict(direction=label,basis=basis,importance=level)
    venues=report.get('diagnostics',{}).get('venues',{})
    reasons=[k+'/'+str(v.get('signal_blocker') or v.get('signal_error') or v.get('state'))
             for k,v in venues.items() if not v.get('candidate_side')]
    if report.get('signal_reason') or report.get('reason'):
        reasons.append(report.get('signal_reason') or report['reason'])
    status=report.get('scenario_status')
    try:
        quotes=context.quotes(report)
    except (ValueError,TypeError,ArithmeticError,KeyError):
        quotes=dict(primary='kucoin',status='INVALID')
    try:
        news=context.headlines(report)
    except (ValueError,TypeError,ArithmeticError):
        news=dict(confidence_effect='REDUCED',coverage='INVALID',market_sentiment='UNDETERMINED')
    uncertainty=[]
    if news['confidence_effect']=='REDUCED':
        uncertainty.append('NEWS_COVERAGE_OR_EVENT')
    if quotes['status']!='ALIGNED':
        uncertainty.append('QUOTE_'+quotes['status'])
    primary=venues.get('kucoin',{})
    pullback=primary.get('pullback',{})
    if pullback.get('status') in ('RETEST_PENDING','LOST','FAILED_BREAK'):
        uncertainty.append('BREAKOUT_'+pullback['status'])

    if report.get('admission')=='REJECTED' or not venues:
        action='INSUFFICIENT_DATA'
    elif not primary or primary.get('signal_error') or primary.get('signal_blocker') in (
            'NO_VALID_BOOK','NO_CONFIRMATION','NO_HORIZON','QUOTE_TIME','STAGE_FAILURE',
            'INSUFFICIENT_DEPTH','OWNER_COST_UNKNOWN'):
        action='INSUFFICIENT_DATA'
        reasons.append('PRIMARY_UNAVAILABLE')
    elif any(x.get('venue')=='kucoin' for x in report.get('signals',[])) and status in ('RESEARCH_BUY','RESEARCH_EXIT'):
        action=status.removeprefix('RESEARCH_')
        if quotes['status']=='DIVERGENT' or (action=='BUY' and pullback.get('status') in
                                              ('RETEST_PENDING','LOST','FAILED_BREAK')):
            action='WAIT'
            reasons.append('PRIMARY_RECHECK')
    elif primary.get('state')=='INSUFFICIENT_EVIDENCE':
        action='INSUFFICIENT_DATA'
    elif report.get('signals'):
        action='WAIT'
        reasons.append('SECONDARY_ONLY')
    else:
        action='WAIT'
    return dict(preliminary=action,domains=domains,review_reasons=reasons,
                quotes=quotes,news=news,confidence_limits=uncertainty,
                confidence='REDUCED' if uncertainty or action=='INSUFFICIENT_DATA' else 'UNRATED',
                supply_floor_pct=str(context.supply_floor(report.get('asset',''),report.get('interval','1h'))),
                requires_host_review=True,method='personal-v2',minimum_net_reward_risk='1')
