"""Public historical acquisition (explicit collect only) and guarded offline admission."""
from datetime import datetime, timezone
from decimal import Decimal as D, localcontext
import hashlib, json
from pathlib import Path
from .core import START, VAL_END, STEP, SYMBOLS, Bar, CTX

P02_ARCHIVE='ff220f74984355489e20ee57f39be8fee21bd578f972bd8764864c1bf678a45e'
P02_MANIFEST='195667b1c80ac1bb7f68d18810440be262ab894ba9ed03198742be8139ac5a72'
ENDPOINT='https://api.kucoin.com/api/v1/market/candles'
PAGE=1000

def digest(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def write_json(path,x):
    path.write_text(json.dumps(x,sort_keys=True,separators=(',',':'))+'\n',encoding='utf8')

def windows():
    for s in SYMBOLS:
        for a in range(START,VAL_END,PAGE*STEP):
            yield s,a,min(a+PAGE*STEP,VAL_END)

def parse(raw,a,z):
    x=json.loads(raw)
    if x.get('code')!='200000' or not isinstance(x.get('data'),list): raise ValueError('PROVIDER_CODE')
    rows=[]
    for r in x['data']:
        if not isinstance(r,list) or len(r)!=7 or any(not isinstance(v,str) for v in r):
            raise ValueError('PAGE_SCHEMA')
        t=int(r[0]); turnover=D(r[6])
        if str(t)!=r[0] or not turnover.is_finite() or turnover<0: raise ValueError('PAGE_VALUE')
        rows.append(Bar(t+STEP,D(r[1]),D(r[3]),D(r[4]),D(r[2]),D(r[5])))
    if [r.end for r in rows]!=list(range(z,a,-STEP)):
        raise ValueError('PAGE_GRID_OR_ORDER')
    return list(reversed(rows))

def collect(root):
    """Run only in authorized acquisition environment. No live strategy test."""
    from urllib.request import urlopen, Request
    from urllib.parse import urlencode
    from time import sleep
    root=Path(root); root.mkdir(parents=True,exist_ok=True)
    records=root/'manifest.json'
    manifest=json.loads(records.read_text()) if records.exists() else {'schema':'cmiss-p0107-15m-v1','pages':{}}
    if manifest.get('schema')!='cmiss-p0107-15m-v1': raise ValueError('MANIFEST_SCHEMA')
    for s,a,z in windows():
        label=f'{s}-{a}.json'
        path=root/label
        if label in manifest['pages']:
            rec=manifest['pages'][label]
            if digest(path)!=rec['sha256']: raise ValueError('RESUME_HASH')
            parse(path.read_bytes(),a,z)
            continue
        if path.exists(): raise ValueError('UNREGISTERED_PAGE')
        url=ENDPOINT+'?'+urlencode({'symbol':s+'-USDT','type':'15min','startAt':a,'endAt':z-1})
        try:
            with urlopen(Request(url,headers={'Accept':'application/json'}),timeout=30) as resp:
                status=resp.status; raw=resp.read(4_000_001)
        except Exception as e:
            # No raw network errors, retry loops, proxy bypass or credential output.
            raise RuntimeError(f'ACQUISITION_STOP {s} {a} {type(e).__name__} {getattr(e,"code","")}') from None
        if status!=200 or len(raw)>4_000_000: raise ValueError('HTTP_OR_SIZE')
        with localcontext(CTX): parse(raw,a,z)
        path.write_bytes(raw)
        manifest['pages'][label]=dict(symbol=s,start=a,end=z,status=status,url=url,
            retrieved_at=datetime.now(timezone.utc).isoformat(),sha256=digest(path))
        tmp=root/'manifest.tmp'
        write_json(tmp,manifest); tmp.replace(records)
        print('acquired',s,a,z,flush=True)
        sleep(.25)

def load_15(root,end):
    """Integrity and source identity, complete prefix only. Never score or request Holdout."""
    from urllib.parse import urlencode
    root=Path(root); m=json.loads((root/'manifest.json').read_text())
    if m.get('schema')!='cmiss-p0107-15m-v1' or end>VAL_END: raise ValueError('MANIFEST_SCHEMA')
    expected={f'{s}-{a}.json' for s,a,z in windows()}
    if set(m['pages'])!=expected: raise ValueError('PAGE_SET_MISMATCH')
    if set(p.name for p in root.iterdir())!=expected|{'manifest.json'}: raise ValueError('EXTRA_FILES')
    out={s:[] for s in SYMBOLS}
    for s,a,z in windows():
        label=f'{s}-{a}.json'; rec=m['pages'][label]
        url=ENDPOINT+'?'+urlencode({'symbol':s+'-USDT','type':'15min','startAt':a,'endAt':z-1})
        if (rec['symbol'],rec['start'],rec['end'],rec['status'],rec['url'])!=(s,a,z,200,url):
            raise ValueError('SOURCE_METADATA')
        stamp=datetime.fromisoformat(rec['retrieved_at'])
        if stamp.tzinfo is None or stamp.utcoffset().total_seconds()!=0: raise ValueError('RETRIEVAL_UTC')
        path=root/label
        if digest(path)!=rec['sha256']: raise ValueError('PAGE_HASH')
        if a<end:
            out[s].extend(r for r in parse(path.read_bytes(),a,z) if r.end<=end)
    for s,bs in out.items():
        if [b.end for b in bs]!=list(range(START+STEP,end+STEP,STEP)): raise ValueError('PREFIX_GRID')
    return out

def p02_frames(root,archive,end):
    from itertools import islice
    from research.p04.data import Bars
    root=Path(root)
    if digest(Path(archive))!=P02_ARCHIVE or digest(root/'manifest.json')!=P02_MANIFEST:
        raise ValueError('P02_PROVENANCE')
    m=json.loads((root/'manifest.json').read_text())['artifacts']
    result={}
    for s in SYMBOLS:
        result[s]={}
        for step,name in ((1800,'30m'),(14400,'4h')):
            label=f'canonical/{s}/{name}.jsonl'; path=root/label
            if digest(path)!=m[label]: raise ValueError('P02_CANONICAL_HASH')
            count=(end-START)//step
            with path.open() as f: rows=[json.loads(line) for line in islice(f,count)]
            if len(rows)!=count or rows[0][0]!=START+step or rows[-1][0]!=end:
                raise ValueError('P02_PREFIX')
            result[s][step]=Bars(rows,step)
    return result

def parity(bars,old):
    for s,bs in bars.items():
        ref=old[s][1800]
        if len(bs)!=2*len(ref.rows): raise ValueError('PARITY_COUNT')
        for i,(a,b) in enumerate(zip(bs[::2],bs[1::2])):
            expected=(b.end,a.o,max(a.h,b.h),min(a.l,b.l),b.c,a.v+b.v)
            actual=(ref.rows[i][0],ref.o[i],ref.h[i],ref.l[i],ref.c[i],ref.v[i])
            if expected!=actual: raise ValueError(f'P02_PARITY {s} {b.end}')
