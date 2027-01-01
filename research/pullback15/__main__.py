"""Explicit offline replay; all outputs go to a new private directory."""
from argparse import ArgumentParser
import csv, json, hashlib
from pathlib import Path
from decimal import Decimal, localcontext
from .core import *
from .input import collect, digest, load_15, p02_frames, parity

def emit(path,value):
    with path.open('x') as f:
        json.dump(value,f,default=str,sort_keys=True,separators=(',',':'))
        f.write('\n')

TRADE_FIELDS=('symbol','direction','signal_at','entry_at','exit_at','entry_ref','entry_fill','atr_signal',
              'quantity','stop','target','risk','regime','exit_reason','holding_minutes','mfe','mae','exit_ref',
              'exit_fill','exit_fee','gross','prefee','entry_fee','fees','friction','spread','slippage','costs',
              'net','risk_units','post_stop_3','post_stop_5')

def csv_rows(path,rows):
    fields=TRADE_FIELDS if path.name.endswith('-trades.csv') else sorted({k for row in rows for k in row})
    with path.open('x',newline='') as f:
        if fields:
            w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows)

def regimes_for(old,start,end):
    from research.p04.signals import Calculations,regime
    result={}
    for s,frames in old.items():
        calc=Calculations(frames[14400]); b=calc.bars
        by_end={}
        result[s]={}
        for t in range(start+STEP,end+STEP,STEP):
            closed=t-t%14400
            if closed not in by_end:
                i=b.index(closed)
                if i is None or i<599: raise ValueError('REGIME_WARMUP')
                by_end[closed]=regime({14400:calc.frame(i,False)})
            result[s][t]=by_end[closed]
    return result

def code_hashes():
    root=Path(__file__).parent
    return {p.name:digest(p) for p in sorted(root.glob('*.py'))}

def verify_development(path,source):
    if path is None: raise ValueError('DEVELOPMENT_MANIFEST_REQUIRED')
    m=json.loads(path.read_text())
    if (m.get('phase')!='development' or m.get('source_manifest')!=source
        or m.get('code')!=code_hashes()):
        raise ValueError('DEVELOPMENT_FREEZE_MISMATCH')
    if not m.get('artifacts') or 'metrics.json' not in m['artifacts']:
        raise ValueError('DEVELOPMENT_ARTIFACTS')
    for name,sha in m['artifacts'].items():
        if Path(name).name!=name or digest(path.parent/name)!=sha:
            raise ValueError('DEVELOPMENT_ARTIFACT_HASH')
    return digest(path)

def run(root,p02,archive,out,phase,development_manifest=None):
    start,end=phase_bounds(phase)
    source=digest(root/'manifest.json')
    frozen=verify_development(development_manifest,source) if phase=='validation' else None
    bars=load_15(root,end); old=p02_frames(p02,archive,end); parity(bars,old)
    out.mkdir(parents=True,exist_ok=False)
    canonical={}
    for s,seq in bars.items():
        h=hashlib.sha256()
        for b in seq:
            line=json.dumps([b.end,str(b.o),str(b.h),str(b.l),str(b.c),str(b.v)],separators=(',',':'))+'\n'
            h.update(line.encode())
        canonical[s]={'count':len(seq),'sha256':h.hexdigest()}
    regimes=regimes_for(old,start,end)
    summary={}; diagnostics={}
    for variant in VARIANTS:
        f={s:signals(seq,variant) for s,seq in bars.items()}
        for direction,side in (('long',1),('short',-1)):
            for cost in COSTS:
                label=f'{variant}-{direction}-{cost}'
                for group in ('pooled',*SYMBOLS):
                    bs=bars if group=='pooled' else {group:bars[group]}
                    m,ts,marks=simulate(bs,f,regimes,start,end,variant,side,cost)
                    m['gate_reasons']=gate(m,100 if phase=='development' else 50)
                    summary[label+'/'+group]=m
                    csv_rows(out/f'{label}-{group}-trades.csv',ts)
                    csv_rows(out/f'{label}-{group}-marks.csv',[{'close':t,'equity':e} for t,e in marks])
                    if group=='pooled':
                        for s in SYMBOLS:
                            csv_rows(out/f'{label}-pooled-{s}-trades.csv',[x for x in ts if x['symbol']==s])
                print('replay',phase,label,flush=True)
            # Fixed one-factor diagnostic, not a selectable strategy. No ADX for entry/opposite.
            control={s:{t:(without,without,atr) for t,(_hit,without,atr) in f[s].items()} for s in bars}
            dm,dt,dmarks=simulate(bars,control,regimes,start,end,variant,side,ONE)
            control_label=f'{variant}-{direction}-no-adx-diagnostic'
            diagnostics[control_label]=dm
            csv_rows(out/f'{control_label}-trades.csv',dt)
            csv_rows(out/f'{control_label}-marks.csv',[{'close':t,'equity':e} for t,e in dmarks])
    joint={}
    if phase=='validation':
        dev=json.loads((development_manifest.parent/'metrics.json').read_text())['results']
        for variant in VARIANTS:
            for direction in ('long','short'):
                label=f'{variant}-{direction}'
                key=label+'-1/pooled'
                dr=dev[key]['gate_reasons']; vr=summary[key]['gate_reasons']
                joint[label]={'development_reasons':dr,'validation_reasons':vr,
                    'status':'REJECT_DEVELOPMENT' if dr else 'REJECT_VALIDATION' if vr else 'FURTHER_RESEARCH_ONLY',
                    'final_promotion':'DENIED_THREE_SYMBOLS_NO_FRESH_HOLDOUT'}
    emit(out/'metrics.json',dict(phase=phase,source_manifest=digest(root/'manifest.json'),
        results=summary,no_adx_diagnostics=diagnostics,joint=joint,canonical=canonical,code=code_hashes(),development_manifest=frozen,production_authorized=False))
    files={p.name:digest(p) for p in sorted(out.iterdir())}
    emit(out/'manifest.json',dict(artifacts=files,phase=phase,source_manifest=source,code=code_hashes(),development_manifest=frozen))

def main():
    p=ArgumentParser(); sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('collect'); a.add_argument('--root',type=Path,required=True)
    r=sub.add_parser('replay'); r.add_argument('--root',type=Path,required=True)
    r.add_argument('--p02',type=Path,required=True); r.add_argument('--archive',type=Path,required=True)
    r.add_argument('--out',type=Path,required=True); r.add_argument('--phase',choices=('development','validation'),required=True)
    r.add_argument('--development-manifest',type=Path)
    a=p.parse_args()
    with localcontext(CTX):
        if a.command=='collect': collect(a.root)
        else: run(a.root,a.p02,a.archive,a.out,a.phase,a.development_manifest)
if __name__=='__main__': main()
