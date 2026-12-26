"""Offline U-07. Select one ALFRED observation as known at a UTC decision."""
import argparse
from datetime import date, datetime, timedelta
from decimal import Decimal
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

SERIES = {'CPIAUCSL', 'DFF', 'DTWEXBGS', 'WRESBAL', 'SP500'}
SCHEMA = 'cmiss-alfred-v1'


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def day(raw):
    result = date.fromisoformat(raw)
    check(result.isoformat() == raw, 'DATE')
    return result


def utc(raw):
    check(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?Z', raw), 'UTC')
    return datetime.fromisoformat(raw[:-1] + '+00:00')


def select(packet, series, period, as_of):
    """Use complete intervals and optional externally verified timestamp evidence."""
    zone = ZoneInfo('America/Chicago')
    cutoff = utc(as_of)
    today = cutoff.astimezone(zone).date()
    target = day(period)
    check(series in SERIES and packet['series_id'] == series and packet['schema'] == SCHEMA, 'SERIES')
    check(utc(packet['retrieved_at']) >= cutoff, 'ARCHIVE_TOO_EARLY')
    data = packet['response']
    check(data['output_type'] == 1 and type(data['output_type']) is int
          and data['units'] == 'lin' and data['realtime_start'] == '1776-07-04'
          and day(data['realtime_end']) >= today, 'COVERAGE')
    rows = data['observations']
    check(isinstance(rows, list) and type(data['count']) is int and data['count'] == len(rows)
          and type(data['offset']) is int and data['offset'] == 0, 'PARTIAL_PAGE')
    result = dict(series_id=series, period=period, as_of=as_of, scope='HISTORICAL_REVIEW_ONLY',
                  production_authorized=False)
    history = []
    for row in rows:
        if day(row['date']) != target:
            continue
        start, end = day(row['realtime_start']), day(row['realtime_end'])
        check(target <= start <= end <= day(data['realtime_end']), 'INTERVAL')
        history.append((start, end, row['value']))
    history.sort(key=lambda item: item[0])
    for prior, current in zip(history, history[1:]):
        check(prior[1] < current[0], 'OVERLAP')

    evidence = {}
    for item in packet.get('timings', []):
        if day(item['date']) != target:
            continue
        start = day(item['realtime_start'])
        check(start not in evidence and item['series_id'] == series, 'TIMING_ID')
        published, available = utc(item['published_at']), utc(item['available_at'])
        check(published <= available <= utc(packet['retrieved_at'])
              and available.astimezone(zone).date() == start, 'TIMING_ORDER')
        check(re.fullmatch(r'[A-Za-z0-9._-]{1,100}', item['evidence_id']), 'EVIDENCE_ID')
        evidence[start] = item
    by_start = {start: value for start, _, value in history}
    check(all(k in by_start and item['value'] == by_start[k] for k, item in evidence.items()),
          'TIMING_VALUE')

    # Inclusive daily intervals. Do not expose a future revision or its date.
    candidates = [entry for entry in history if entry[0] <= today]
    if not candidates or candidates[-1][1] < today:
        return dict(result, status='NO_VINTAGE')
    start, end, value = candidates[-1]
    if start == today:
        if start not in evidence:
            return dict(result, status='INTRADAY_UNKNOWN')
        if utc(evidence[start]['available_at']) > cutoff:
            if len(candidates) < 2 or candidates[-2][1] != today - timedelta(days=1):
                return dict(result, status='NO_VINTAGE')
            start, end, value = candidates[-2]
    if value == '.':
        return dict(result, status='MISSING_VALUE')
    check(isinstance(value, str) and re.fullmatch(r'-?[0-9]+(?:\.[0-9]+)?', value), 'VALUE')
    if series == 'CPIAUCSL':
        check(Decimal(value) > 0 and target.day == 1, 'CPI')
    if start in evidence:
        timing = evidence[start]
        result.update(time_basis='DOCUMENTED', evidence_id=timing['evidence_id'],
                      published_at=timing['published_at'], available_at=timing['available_at'])
    else:
        result.update(time_basis='PRIOR_VINTAGE_DAY')
    return dict(result, status='AVAILABLE', vintage=start.isoformat(), value=value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('packet', type=Path)
    parser.add_argument('series', choices=sorted(SERIES))
    parser.add_argument('period')
    parser.add_argument('as_of')
    args = parser.parse_args()
    try:
        result = select(json.loads(args.packet.read_bytes()), args.series, args.period, args.as_of)
    except (ValueError, KeyError, TypeError, OSError, OverflowError, ZoneInfoNotFoundError):
        parser.exit(2, 'INVALID_VINTAGE_PACKET_OR_TIMEZONE\n')
    print(json.dumps(result, sort_keys=True))
    return 0 if result['status'] == 'AVAILABLE' else 1


if __name__ == '__main__':
    raise SystemExit(main())
