from datetime import datetime, timezone
from decimal import Decimal as D

import pytest

from research.p02 import history as h


def candle(t):
    return [str(t),'12','13','15','10','2.3','31.7']


def test_scope_and_windows():
    keys = list(h.windows())
    assert len(keys) == 437
    assert len(h.SYMBOLS) == 19
    assert sum((b-a)//1800 for _,a,b in keys) == 424080
    assert all(0 < b-a <= 1800000 and h.request((s,a,b))['endAt'] == b-1 for s,a,b in keys)
    assert h.EVAL == int(datetime(2025,12,30,tzinfo=timezone.utc).timestamp())


def test_descending_partial_and_exact_aggregates():
    start = h.START
    raw = [candle(start+i*1800) for i in reversed(range(21))]
    raw[-1][1] = '11'
    raw[-8][2] = '14'
    raw[-3][3] = '16'
    raw[-4][4] = '9'
    rows, bad, notes, received = h.normalize([(start,start+22*1800,raw)])
    assert len(rows) == received == 21 and not bad
    assert notes[0]['absent'] == [[start+21*1800,start+22*1800]]
    four = h.aggregate(rows,14400)
    assert len(four) == 2
    assert four[0] == (start+14400,D(11),D(16),D(9),D(14),D('18.4'),D('253.6'))
    assert len(h.aggregate(rows,3600)) == 10
    assert [r[0]-start for r in rows if r[0]<=start+37800][-1] == 37800
    assert [r[0]-start for r in h.aggregate(rows,3600) if r[0]<=start+37800][-1] == 36000
    assert [r[0]-start for r in four if r[0]<=start+37800][-1] == 28800
    assert len(h.aggregate(rows[1:],14400)) == 1


@pytest.mark.parametrize('col,value,reason', [
    (0,1758412800,'TIMESTAMP_TYPE'),(0,'1758412801','TIMESTAMP_GRID'),
    (0,str(h.END),'AFTER_CUTOFF'),(3,'11','OHLC_GEOMETRY'),
    (6,'NaN','NONFINITE'),(5,'-1','NEGATIVE_VOLUME'),(1,1,'VALUE_TYPE')])
def test_bad_row(col,value,reason):
    row = candle(h.START)
    row[col] = value
    rows,bad,_,received = h.normalize([(h.START,h.START+1800,[row])])
    assert not rows and received == 1 and reason in bad[0]['reasons']


def test_duplicates_across_pages_and_order():
    start = h.START
    a = candle(start)
    b = a.copy()
    b[5] = '3'
    rows,bad,_,_ = h.normalize([(start,start+1800,[a,a]),(start+1800,start+3600,[b])])
    assert not rows and len(bad) == 3 and all('CONFLICT' in x['reasons'] for x in bad)
    for order, reason in [([0,1,2],'UNEXPECTED_ASCENDING'),([0,2,1],'MIXED_ORDER')]:
        rows,bad,_,_ = h.normalize([(start,start+5400,[candle(start+i*1800) for i in order])])
        assert not rows and all(reason in x['reasons'] for x in bad)


def test_integrity(tmp_path):
    import base64
    key = next(h.windows())
    path = tmp_path/'response.json'
    body = b'{"code":"200000","data":[]}'
    meta = dict(schema=h.SCHEMA,source=h.SOURCE,request=h.request(key),
                body=base64.b64encode(body).decode(),body_sha256=h.digest(body))
    h.save(path,h.encode(meta),immutable=True)
    assert h.read_page(path,key)[1] == body
    with pytest.raises(FileExistsError):
        h.save(path,b'different',immutable=True)
    with pytest.raises(ValueError):
        h.read_page(path,list(h.windows())[1])
    path.write_bytes(h.encode(meta | {'body_sha256':'invalid'}))
    with pytest.raises(ValueError):
        h.read_page(path,key)


def test_ready_requires_contiguity():
    rows = [(i*14400,) for i in range(1,1202) if i!=600]
    assert h.ready(rows,14400) == {1200*14400,1201*14400}


def test_resume_and_retry_after(tmp_path, monkeypatch):
    from io import BytesIO
    from urllib.error import HTTPError

    first, second = list(h.windows())[:2]
    monkeypatch.setattr(h,'windows',lambda: iter((first,second)))
    monkeypatch.setattr(h.time,'sleep',lambda delay: None)
    monkeypatch.setattr(h.time,'time',lambda: 100.0)
    calls = []

    class Response(BytesIO):
        status = 200

    class Opener:
        def open(self, url, timeout):
            calls.append(url)
            if len(calls) == 2:
                raise HTTPError(url,429,'rate limit',{'Retry-After':'60'},BytesIO(b'{}'))
            return Response(b'{"code":"200000","data":[]}')

    monkeypatch.setattr('urllib.request.build_opener',lambda *args: Opener())
    assert h.collect(tmp_path) == 1
    assert len(calls) == 2
    assert h.collect(tmp_path) == 1 and len(calls) == 2
    monkeypatch.setattr(h.time,'time',lambda: 160.0)
    assert h.collect(tmp_path) == 0 and len(calls) == 3 and calls[1] == calls[2]
    assert len(list(tmp_path.glob('raw/*/*/*.json'))) == 3


def test_audit_and_offline_verification(tmp_path, monkeypatch):
    monkeypatch.setattr(h,'SYMBOLS',('BTC',))
    monkeypatch.setattr(h,'END',h.START+4*h.STEP)
    monkeypatch.setattr(h,'EVAL',h.START)
    import base64
    key = next(h.windows())
    payload = h.encode(dict(code='200000',data=[candle(h.START+i*h.STEP) for i in (3,1,0)]))
    record = dict(schema=h.SCHEMA,request=h.request(key),source=h.SOURCE,
                  body=base64.b64encode(payload).decode(),body_sha256=h.digest(payload),http=200,state='OK')
    h.save(h.page_dir(tmp_path,key)/'1.json',h.encode(record),immutable=True)
    assert h.audit(tmp_path) == 0
    import json
    manifest = json.loads((tmp_path/'manifest.json').read_bytes())
    assert manifest['totals'] == dict(expected=4,received=3,valid=3,rejected=0,missing=1,bars_1h=1,bars_4h=0)
    assert manifest['common_usable_slots'] == 0
    assert h.verify(tmp_path) == 0
    (tmp_path/'canonical/BTC/30m.jsonl').write_text('tampered')
    with pytest.raises(ValueError,match='ARTIFACT_INTEGRITY'):
        h.verify(tmp_path)
