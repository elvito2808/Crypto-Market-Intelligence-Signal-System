"""Static, offline SVG panels. No scripts, external fonts or third-party text."""
from html import escape
from pathlib import Path


def panel(name,spec,plan,rows):
    series=[float(v) for v in plan['closes']]
    future=[float(r['close']) for r in rows]
    lines=[('Support',plan['support'],'#51667c'),('Resistance',plan['resistance'],'#51667c')]
    if 'zone' in spec:
        lines.append(('Invalidation',spec['invalidation'],'#c63741'))
        lines.extend((f'T{i}',t['price'],'#087967') for i,t in enumerate(spec['targets'],1))
    prices=series+future+[float(p) for _,p,_ in lines]+list(map(float,spec.get('zone',[])))
    bottom,top=min(prices),max(prices)
    def y(p):
        return 273-246*(float(p)-bottom)/(top-bottom)
    def x(i):
        return 26+i*24
    cut=x(len(series)-1)
    end=x(len(series)+11)
    parts=[f'<h3>{escape(name.upper())}</h3><svg viewBox="0 0 820 310" role="img" aria-label="Closing prices and conditional levels">']
    for i in range(13):
        px=cut+i*24
        parts.append(f'<path d="M{px} 10V282" stroke="#d7e2ea"/>')
        if i in (0,1,3,6,9,12):
            parts.append(f'<text x="{px-5}" y="302">{i}</text>')
    parts.append(f'<text x="26" y="302">20 closed bars · USDT</text>')
    legend=[]
    if 'zone' in spec:
        a,b=spec['zone']
        parts.append(f'<rect x="{cut}" y="{y(b)}" width="{end-cut}" height="{max(1,y(a)-y(b))}" fill="#f3cb62" opacity=".55"/>')
        legend.append(f'Zone {escape(a)} – {escape(b)}')
    for label,price,color in lines:
        parts.append(f'<path d="M26 {y(price)}H{end}" stroke="{color}" stroke-dasharray="6 4"/>')
        legend.append(f'<span style="color:{color}">{label} {escape(price)}</span>')
    for values,offset,color in [(series,0,'#143c64'),([series[-1]]+future,len(series)-1,'#933cc9')]:
        points=' '.join(f'{x(i+offset)},{y(p)}' for i,p in enumerate(values))
        parts.append(f'<polyline points="{points}" stroke="{color}" stroke-width="2.7" fill="none"/>')
    return ''.join(parts)+'</svg><p>'+' · '.join(legend)+'</p>'


def instructions(name,plan):
    text={
        'breakout':f"بسته‌شدن بالای {plan['resistance']} با حجم حداقل {plan['min_volume']}",
        'breakdown':f"بسته‌شدن زیر {plan['support']} با حجم حداقل {plan['min_volume']}، فقط رصد افت",
        'pullback':f"کف حداکثر {plan['touch_limit']}، کندل مثبت بالای حمایت و حجم حداقل {plan['mean_volume']}",
        'range':'هر سه کندل بین حمایت و مقاومت بسته شوند.',
        'price_shadow':'فقط تغییر قیمت در شش کندل، بدون ورود فرضی یا محاسبه سود معامله.',
        'shadow':'فقط بازشدن اولین کندل رصد در محدوده، برای مقایسهٔ فرضی تصمیم صبر'
    }[name]
    if name not in ('range','shadow','price_shadow'):
        text+='، بازشدن کندل بعدی باید در ناحیهٔ طلایی باشد.'
    return '<p dir="rtl">'+escape(text)+'</p>'


def table(rows):
    return '<table>'+''.join('<tr>'+''.join('<td>'+escape(str(x))+'</td>' for x in row)+'</tr>'
                               for row in rows)+'</table>'


def write(destination,charts,*,demo=False):
    if not charts:
        return
    html=['''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>CMISS · Conditional watch</title><style>
body{max-width:980px;margin:auto;padding:3%;font:16px/1.6 system-ui;color:#183852;background:#f3f6fa}
section{background:white;padding:2% 4%;margin-bottom:20px;border-radius:16px}
h3{letter-spacing:.1em;margin-top:30px}svg{display:block;width:100%;font-size:13px;fill:#41566d}
p,td{font-variant-numeric:tabular-nums}section+section{break-before:page}
table{width:100%;border-collapse:collapse;font-size:14px}td{padding:7px;border-bottom:1px solid #dfeaf1}
tr:first-child{background:#e2eef4;font-weight:600}p[dir]{font:16px/2 Tahoma,sans-serif}
article{break-inside:avoid}strong{background:#fff0ac;padding:7px}</style>
<h1>CMISS · KuCoin Spot</h1><p>Observation only · Navy = prior closes · Purple = observed future closes · Gold = conditional zone.
Axis 0 marks the last reference close. The observation window begins at the stated UTC time.
Intervening partial bars are omitted. Intrabar highs and lows determine hits, not this close line.</p>''']
    if demo:
        html.append('<strong>SYNTHETIC EXAMPLE · دادهٔ ساختگی برای نمایش، بدون قیمت واقعی</strong>')
    for plan,rows,result in reversed(charts):
        heading=' · '.join(escape(plan[k]) for k in ('asset','interval','analysis_id'))
        html.append(f"<section><h2>{heading}</h2><p>{escape(plan['start'])} → {escape(plan['end'])} · {len(rows)}/12</p>")
        html.append('<p dir="rtl">مقایسهٔ جهت حرکت با اولین قیمت بازشدن در بازهٔ رصد. ناحیهٔ طلایی فقط برای پایش است. برای هر هدف خروج مستقل فرض می‌شود.</p>')
        def label(value):
            return {'UP':'▲ UP','DOWN':'▼ DOWN','RANGE':'◆ RANGE'}.get(value,value)
        base=plan.get('baseline',plan)
        host=result.get('registered_forecast',{})
        comparison=[('Bars','v1','v2','Agent','Observed','Neutral ± %','Due UTC')]
        for n,d in sorted(plan['forecast'].items(),key=lambda x:int(x[0])):
            actual=result.get('forecast',{}).get(n,{})
            comparison.append((n,label(base['forecast'][n]['direction']),
                label(d['direction']) if 'baseline' in plan else '—',
                label(host.get(n,actual.get('host','—'))),label(actual.get('actual','—')),
                round(float(d['neutral_pct']),3),d['due']))
        html.append(table(comparison))
        if 'bands' in plan:
            html.append(table([('Band','Support','Resistance','Selected')]+[
                (k,b['support'],b['resistance'],'✓' if k==plan['selected_band'] else '')
                for k,b in plan['bands'].items()]))
            quality=plan['range_quality']
            html.append('<p>Range · '+escape(quality['grade'])+f" · {float(quality['width_atr']):.2f} ATR</p>")
            html.append(table([('Omitted','Reason')]+list(plan['omission_reasons'].items())))
        for name,spec in plan['scenarios'].items():
            html.append('<article>'+panel(name,spec,plan,rows))
            html.append(instructions(name,plan))
            if spec.get('side')=='PAPER_LONG':
                html.append(table([('Target','Net %','Loss %','Net R/R','Break-even %','Grade','ATR')]+[
                    [t['price']]+[round(float(t[k]),3) if t.get(k) else '—'
                                  for k in ('net_gain_pct','net_loss_pct','reward_risk','break_even_win_pct')]+[t.get('grade','—'),round(float(t['distance_atr']),2) if 'distance_atr' in t else '—']
                    for t in spec['targets']]))
            outcome=result.get('scenarios',{}).get(name,{})
            if outcome.get('checks'):
                html.append(table([('UTC','Conditions')]+[(c['at'],' · '.join(
                    k+'='+str(v) for k,v in c.items() if k!='at')) for c in outcome['checks']]))
            if 'change_pct' in outcome:
                html.append(f"<p>Price change {float(outcome['change_pct']):+.3f}%</p>")
            statuses=[leg['status'] for leg in outcome.get('targets',[])] or [outcome.get('status',result.get('status','PENDING'))]
            html.append('<p>'+escape(spec['condition'])+' · '+escape(' / '.join(statuses))+'</p></article>')
        html.append('</section>')
    with Path(destination).open('x',encoding='utf-8') as file:
        file.write(''.join(html))
