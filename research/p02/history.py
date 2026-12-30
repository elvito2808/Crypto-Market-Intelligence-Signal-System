"""Explicit P02 collector and offline audit. All times are UTC epoch seconds."""
import argparse
import base64
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal, localcontext
import hashlib
import os
import json
from pathlib import Path
import tempfile
import time

from tools.selected import REGISTRY

START, END, STEP = 1758412800, 1798588800, 1800
EVAL = START + 100 * 86400
SOURCE = 'https://api.kucoin.com/api/v1/market/candles'
SCHEMA = 'cmiss-p02-1'
SYMBOLS = tuple(REGISTRY)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return (json.dumps(value, separators=(',', ':'), sort_keys=True) + '\n').encode()


def save(path, data, immutable=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    temp = Path(f.name)
    try:
        if immutable:
            os.link(temp, path)
        else:
            temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def windows():
    for symbol in SYMBOLS:
        for start in range(START, END, 1000 * STEP):
            yield symbol, start, min(END, start + 1000 * STEP)


def request(key):
    symbol, start, end = key
    return dict(symbol=symbol+'-USDT', type='30min', startAt=start, endAt=end-1)


def page_dir(root, key):
    return root / 'raw' / key[0] / str(key[1])


def read_page(path, key):
    record = json.loads(path.read_bytes())
    raw = base64.b64decode(record['body'], validate=True)
    if (record['request'] != request(key) or record['source'] != SOURCE
            or record['schema'] != SCHEMA or record['body_sha256'] != digest(raw)):
        raise ValueError('PAGE_INTEGRITY')
    return record, raw


def decode(raw):
    try:
        obj = json.loads(raw, parse_constant=lambda value: value)
        if isinstance(obj, dict):
            code = obj.get('code')
            return code, obj.get('data') if code == '200000' and isinstance(obj.get('data'), list) else None
    except (ValueError, UnicodeError):
        pass
    return None, None


def collect(root):
    """Stop the run after the first failed page. Resume on explicit invocation."""
    from email.utils import parsedate_to_datetime
    import http.client
    import urllib.error
    import urllib.parse
    import urllib.request

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    opener = urllib.request.build_opener(NoRedirect())
    for key in windows():
        directory = page_dir(root, key)
        prior = sorted(directory.glob('*.json'))
        if prior:
            records = [read_page(p, key) for p in prior]
            good = [(r, raw) for r, raw in records if r['state'] == 'OK']
            if good:
                if len(good) != 1 or good[0][0]['http'] != 200 or decode(good[0][1])[1] is None:
                    raise ValueError(f'INVALID_CACHED_SUCCESS {key}')
                continue
            retry_at = max((r.get('retry_at') or 0 for r, _ in records), default=0)
            if time.time() < retry_at:
                print('RETRY_AFTER', key, retry_at, flush=True)
                return 1
        query = urllib.parse.urlencode(request(key))
        raw, status, failure, retry = b'', None, None, None
        try:
            with opener.open(SOURCE+'?'+query, timeout=20) as response:
                status = response.status
                raw = response.read(4_000_001)
        except urllib.error.HTTPError as error:
            status = error.code
            retry = error.headers.get('Retry-After')
            try:
                raw = error.read(4_000_001)
            except http.client.IncompleteRead as incomplete:
                raw, failure = incomplete.partial, 'IncompleteRead'
            except OSError as incomplete:
                failure = type(incomplete).__name__
        except http.client.IncompleteRead as error:
            raw, failure = error.partial, 'IncompleteRead'
        except http.client.HTTPException as error:
            failure = type(error).__name__
        except (OSError, ValueError) as error:
            failure = type(error).__name__
        code, rows = decode(raw)
        retrieved = time.time()
        retry_at = None
        if retry:
            try:
                retry_at = retrieved+int(retry) if retry.isdecimal() else parsedate_to_datetime(retry).timestamp()
            except (ValueError, TypeError, OverflowError):
                failure = 'INVALID_RETRY_AFTER'
        ok = failure is None and status == 200 and rows is not None and len(raw) <= 4_000_000
        record = dict(schema=SCHEMA, request=request(key), source=SOURCE,
                      retrieved_at=datetime.fromtimestamp(retrieved, timezone.utc).isoformat(),
                      http=status, code=code, failure=failure, retry_after=retry,
                      retry_at=retry_at, state='OK' if ok else 'FAILED',
                      body=base64.b64encode(raw).decode(), body_sha256=digest(raw))
        save(directory / f'{time.time_ns()}.json', encode(record), immutable=True)
        print(key, status, code, len(rows) if rows is not None else None, record['state'], flush=True)
        if not ok:
            return 1
        time.sleep(.25)
    return 0


def timestamp(row):
    if (not isinstance(row, list) or not row or type(row[0]) is not str
            or not row[0].isascii() or not row[0].isdecimal() or len(row[0]) > 12):
        return None
    return int(row[0])


def values(row):
    if len(row) != 7:
        raise ValueError('ROW_WIDTH')
    try:
        if any(type(x) is not str for x in row[1:]):
            raise ValueError('VALUE_TYPE')
        o, c, h, low, vol, quote = map(Decimal, row[1:])
    except ArithmeticError as error:
        raise ValueError('INVALID_NUMBER') from error
    if not all(x.is_finite() for x in (o,c,h,low,vol,quote)):
        raise ValueError('NONFINITE')
    if min(vol, quote) < 0:
        raise ValueError('NEGATIVE_VOLUME')
    if not 0 < low <= min(o,c) <= max(o,c) <= h:
        raise ValueError('OHLC_GEOMETRY')
    return o,h,low,c,vol,quote


def intervals(ordered, step=STEP):
    """Return half-open ranges in the same timestamp coordinates."""
    result = []
    for stamp in ordered:
        if result and result[-1][1] == stamp:
            result[-1][1] += step
        else:
            result.append([stamp, stamp+step])
    return result


def total(numbers):
    lo = min(n.as_tuple().exponent for n in numbers)
    hi = max(n.adjusted() for n in numbers)
    with localcontext() as ctx:
        ctx.prec = max(1,hi-lo+3)
        return sum(numbers)


def aggregate(rows, frame):
    if frame not in (3600,14400):
        raise ValueError('FRAME')
    buckets = defaultdict(list)
    for row in rows:
        end = ((row[0]-1)//frame+1)*frame
        buckets[end].append(row)
    result = []
    for end, group in sorted(buckets.items()):
        if [r[0] for r in group] != list(range(end-frame+STEP,end+1,STEP)):
            continue
        result.append((end,group[0][1],max(r[2] for r in group),min(r[3] for r in group),
                       group[-1][4],total([r[5] for r in group]),total([r[6] for r in group])))
    return result


def ready(rows, frame):
    count = 0
    prev = None
    result = set()
    for row in rows:
        end = row[0]
        count = count+1 if prev == end-frame else 1
        if count >= 600:
            result.add(end)
        prev = end
    return result


def normalize(pages):
    candidates = defaultdict(list)
    issues, page_notes = [], []
    received = 0
    for start, end, rows in pages:
        received += len(rows)
        stamps = [timestamp(row) for row in rows]
        ordered = [v for v in stamps if v is not None]
        rises = any(a<b for a,b in zip(ordered,ordered[1:]))
        falls = any(a>b for a,b in zip(ordered,ordered[1:]))
        order = 'mixed' if rises and falls else 'ascending' if rises else 'descending' if falls else 'flat'
        page_notes.append(dict(start=start,end=end,order=order,received=len(rows),
                               absent=intervals(sorted(set(range(start,end,STEP))-set(ordered)))))
        for index, (row, stamp) in enumerate(zip(rows,stamps)):
            reasons = []
            parsed = None
            if stamp is None:
                reasons.append('TIMESTAMP_TYPE')
            else:
                if stamp % STEP:
                    reasons.append('TIMESTAMP_GRID')
                if not start <= stamp < end:
                    reasons.append('OUTSIDE_PAGE')
                if stamp+STEP > END:
                    reasons.append('AFTER_CUTOFF')
            try:
                parsed = values(row) if isinstance(row,list) else None
            except ValueError as error:
                reasons.append(str(error))
            if order == 'mixed':
                reasons.append('MIXED_ORDER')
            if order == 'ascending':
                reasons.append('UNEXPECTED_ASCENDING')
            item = dict(page=start,index=index,open=stamp,reasons=reasons)
            if stamp is not None:
                candidates[stamp].append((parsed,item))
            if reasons:
                issues.append(item)
    canonical = []
    for stamp,entries in sorted(candidates.items()):
        if len(entries)>1:
            conflict = len({v for v,_ in entries if v is not None})>1
            for parsed,item in entries:
                if not item['reasons']:
                    issues.append(item)
                item['reasons'].append('CONFLICT' if conflict else 'DUPLICATE')
        else:
            parsed,item = entries[0]
            if not item['reasons']:
                canonical.append((stamp+STEP,*parsed))
    return canonical, issues, page_notes, received


def audit(root):
    by_symbol = defaultdict(list)
    artifacts = {}
    manifest = dict(schema=SCHEMA, source=SOURCE, interval=[START,END], evaluation_start=EVAL,
                    production_authorized=False, pages=[], symbols={}, artifacts=artifacts)
    for key in windows():
        symbol,start,end = key
        entry = dict(pair=symbol+'-USDT',start=start,end=end,attempts=[],state='NOT_ATTEMPTED')
        manifest['pages'].append(entry)
        for path in sorted(page_dir(root,key).glob('*.json')):
            name = str(path.relative_to(root))
            sha = digest(path.read_bytes())
            artifacts[name] = sha
            try:
                meta,raw = read_page(path,key)
            except (ValueError, KeyError, TypeError, OSError):
                entry['attempts'].append(dict(file=name,state='CORRUPT'))
                continue
            entry['attempts'].append({k:v for k,v in meta.items() if k != 'body'} | {'file':name})
            if meta['state'] == 'OK':
                _,rows = decode(raw)
                if rows is None or meta['http'] != 200:
                    entry['attempts'][-1]['state'] = 'CORRUPT'
                else:
                    by_symbol[symbol].append((start,end,rows))
        states = [a['state'] for a in entry['attempts']]
        if states:
            entry['state'] = ('CORRUPT' if 'CORRUPT' in states or states.count('OK') > 1
                              else 'OK' if 'OK' in states else 'FAILED')
        if entry['state'] == 'CORRUPT':
            by_symbol[symbol] = [p for p in by_symbol[symbol] if p[0] != start]
    eligible = set(range(EVAL+STEP,END+1,STEP))
    common = eligible.copy()
    for symbol in SYMBOLS:
        rows,issues,notes,received = normalize(by_symbol[symbol])
        rows1,rows4 = aggregate(rows,3600),aggregate(rows,14400)
        warm = [ready(data,frame) for frame,data in zip((STEP,3600,14400),(rows,rows1,rows4))]
        usable = {end for end in eligible if all(end-end%frame in ok
                  for frame,ok in zip((STEP,3600,14400),warm))}
        common &= usable
        spans = intervals(r[0]-STEP for r in rows)
        missing = intervals(sorted(set(range(START,END,STEP))-{r[0]-STEP for r in rows}))
        summary = dict(expected=(END-START)//STEP,received=received,valid=len(rows),
                       rejected=len(issues),missing=sum((b-a)//STEP for a,b in missing),
                       bars_1h=len(rows1),bars_4h=len(rows4),
                       longest=max(((b-a)//STEP for a,b in spans),default=0),
                       warmup_at_evaluation_start=all(EVAL in frame for frame in warm),
                       usable_slots=len(usable),actual_open_interval=[spans[0][0],spans[-1][1]] if spans else None,
                       usable_close_intervals=intervals(sorted(usable)))
        manifest['symbols'][symbol] = summary
        for name,data in [('30m',rows),('1h',rows1),('4h',rows4)]:
            # OHLCV rows are directly compatible with P01. Turnover is separate.
            path = root/'canonical'/symbol/(name+'.jsonl')
            body = b''.join(encode([r[0],*(str(v) for v in r[1:6])]) for r in data)
            save(path,body)
            artifacts[str(path.relative_to(root))] = digest(body)
            path = path.with_suffix('.turnover.jsonl')
            body = b''.join(encode([r[0],str(r[6])]) for r in data)
            save(path,body)
            artifacts[str(path.relative_to(root))] = digest(body)
        path = root/'audit'/(symbol+'.json')
        body = encode(dict(missing_open_intervals=missing, rejected=issues, windows=notes))
        save(path,body)
        artifacts[str(path.relative_to(root))] = digest(body)
    manifest['common_usable_slots'] = len(common)
    manifest['common_close_intervals'] = intervals(sorted(common))
    manifest['planned_pages'] = len(manifest['pages'])
    manifest['page_states'] = dict(Counter(p['state'] for p in manifest['pages']))
    attempts = [a for p in manifest['pages'] for a in p['attempts']]
    manifest['requests'] = len(attempts)
    manifest['http_responses'] = sum(a.get('http') is not None for a in attempts)
    manifest['totals'] = {k:sum(s[k] for s in manifest['symbols'].values())
                         for k in ('expected','received','valid','missing','rejected','bars_1h','bars_4h')}
    save(root/'manifest.json',encode(manifest))
    print(json.dumps({k:manifest[k] for k in ('requests','http_responses','page_states','totals','common_usable_slots')},sort_keys=True))
    return int('CORRUPT' in manifest['page_states'])


def verify(root):
    manifest = json.loads((root/'manifest.json').read_bytes())
    for name,expected in manifest['artifacts'].items():
        path = (root/name).resolve()
        if not path.is_relative_to(root) or digest(path.read_bytes()) != expected:
            raise ValueError(f'ARTIFACT_INTEGRITY {name}')
    with tempfile.TemporaryDirectory() as temp:
        scratch = Path(temp)
        if (root/'raw').exists():
            import shutil
            shutil.copytree(root/'raw',scratch/'raw')
        status = audit(scratch)
        if (scratch/'manifest.json').read_bytes() != (root/'manifest.json').read_bytes():
            raise ValueError('MANIFEST_REGENERATION')
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['acquire','audit','verify'])
    parser.add_argument('--root',required=True,type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    repo = Path(__file__).resolve().parents[2]
    if root.is_relative_to(repo) or repo.is_relative_to(root):
        parser.error('dataset root must be separate from the repository')
    return {'acquire':collect,'audit':audit,'verify':verify}[args.action](root)


if __name__ == '__main__':
    raise SystemExit(main())
