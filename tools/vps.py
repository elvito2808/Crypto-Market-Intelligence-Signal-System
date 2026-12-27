"""Three-day owner pilot. No network without an explicit action."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from tools import recorder, selected
from tools.analyze import decode
from local import compact

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = 'cmiss-vps-v1'
HOUR = 3600
SLOTS = 72
ERRORS = (OSError, ValueError, LookupError, TypeError, ArithmeticError,
          AttributeError, subprocess.SubprocessError)


def stamp(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat()


def command(args, timeout):
    return subprocess.run(args, cwd=ROOT, timeout=timeout, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, check=False)


def collect(*args, timeout=420):
    proc = command([sys.executable, '-B', 'cmiss.py', '--json', *args], timeout)
    if proc.returncode not in (0, 1):
        raise ValueError('CLI')
    return proc.returncode, decode(proc.stdout)


def screen_view(raw, slot):
    if (raw['version'] != 'kucoin-screen-v1' or raw['venue'] != 'kucoin'
            or raw['market'] != 'SPOT' or raw['quote'] != 'USDT'
            or raw['production_authorized'] is not False
            or raw['scenario_status'] != 'NO_SIGNAL'
            or datetime.fromisoformat(raw['hour_end'].replace('Z', '+00:00')).timestamp() != slot):
        raise ValueError('SCREEN')
    names = [entry['asset'] for entry in raw['ranking']]
    if len(set(names)) != len(names) or any(
            name == 'BTC' or name not in selected.REGISTRY or name not in raw['assets']
            for name in names):
        raise ValueError('UNIVERSE')
    fields = ('version analysis_id scope venue market quote as_of hour_end quote_at '
              'coverage btc breadth rotation ranking assets cost_model journal').split()
    return recorder.evidence({k: raw[k] for k in fields if k in raw}), names[:2]


def sample(row, base):
    if row['production_authorized'] is not False or row['asset'] != base + '-USDT':
        raise ValueError('IDENTITY')
    journal = row.get('journal', {})
    view = compact(dict(analysis=recorder.evidence(row), recorded_at=journal.get('recorded_at')))
    view['journal_status'] = journal.get('status', 'UNKNOWN')
    return view


def report(slot):
    out = dict(schema=SCHEMA, slot_utc=stamp(slot), commit=os.getenv('CMISS_REVISION') or recorder.revision(),
               production_authorized=False, requires_host_review=True,
               samples=[], candidates=[], errors={}, exit_codes={})
    try:
        code, raw = collect('--screen')
        out['exit_codes']['screen'] = code
        out['screen'], names = screen_view(raw, slot)
        out['candidates'] = names
        if not names:
            out['errors']['ranking'] = 'INSUFFICIENT_DATA'
    except ERRORS as exc:
        out['errors']['screen'] = type(exc).__name__
        names = []
    if names:
        try:
            code, rows = collect('--interval', '1h', '--', ','.join(names), timeout=600)
            out['exit_codes']['batch'] = code
            if isinstance(rows, dict):
                rows = [rows]
            if not isinstance(rows, list) or len(rows) != len(names):
                raise ValueError('BATCH')
            for name, row in zip(names, rows):
                try:
                    out['samples'].append(sample(row, name))
                except ERRORS as exc:
                    out['errors'][name] = type(exc).__name__
        except ERRORS as exc:
            out['errors']['batch'] = type(exc).__name__
    out['generated_utc'] = stamp(time.time())
    out['pipeline'] = 'PARTIAL' if out['errors'] or any(out['exit_codes'].values()) else 'COLLECTED'
    return out


def send(path, folder):
    if not re.fullmatch('[A-Za-z0-9_-]{10,128}', folder):
        raise ValueError('FOLDER')
    result = command(['rclone', 'copyto', str(path), 'cmiss:' + path.name,
                      '--drive-root-folder-id', folder, '--immutable', '--retries', '1',
                      '--low-level-retries', '2', '--timeout', '30s'], 100)
    return result.returncode == 0


def flush(directory, folder):
    pending = sorted(directory.glob('CMISS-hour-*.json'), reverse=True)
    for path in pending[:4]:
        if not re.fullmatch(r'CMISS-hour-[0-9]{10}\.json', path.name) or path.is_symlink():
            raise ValueError('PATH')
        if not send(path, folder):
            print('UPLOAD_PENDING', path.name)
            return 1
        path.rename(directory / 'sent' / path.name)
        print('UPLOADED', path.name)
    return int(len(pending) > 4)


def cycle(directory, now, action, folder):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    (directory / 'sent').mkdir(mode=0o700, exist_ok=True)
    slot = int(now) // HOUR * HOUR
    with recorder.lock(directory, 'pilot'):
        start = directory / 'window.json'
        if action == 'arm':
            first = (int(now) - 180) // HOUR * HOUR + HOUR
            recorder.write(start, dict(first=first))
            print('FIRST_UTC', stamp(first), 'END_EXCLUSIVE', stamp(first + SLOTS * HOUR))
            return 0
        if action == 'flush':
            return flush(directory, folder)
        first = json.loads(start.read_bytes())['first']
        if action != 'run' or not first <= slot < first + SLOTS * HOUR:
            print('OUTSIDE_WINDOW')
            return 0
        path = directory / f'CMISS-hour-{slot}.json'
        marker = path.with_suffix('.started')
        if not marker.exists():
            recorder.write(marker, dict(started=stamp(now)))
            proc = command([sys.executable, '-B', '-m', 'tools.api_keys'], 30)
            payload = report(slot)
            payload['key_check'] = 'CHECKED' if not proc.returncode else 'UNAVAILABLE'
            recorder.write(path, payload)
            print(payload['pipeline'], payload['slot_utc'])
        elif not path.exists() and not (directory / 'sent' / path.name).exists():
            recorder.write(path, dict(schema=SCHEMA, slot_utc=stamp(slot), pipeline='INTERRUPTED',
                                      production_authorized=False, samples=[]))
        return flush(directory, folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['arm', 'run', 'flush'])
    args = parser.parse_args()
    os.umask(0o077)
    directory = Path(os.environ['CMISS_DATA_DIR']).resolve() / 'pilot'
    folder = os.environ.get('CMISS_DRIVE_FOLDER', '')
    if args.action != 'arm' and not re.fullmatch('[A-Za-z0-9_-]{10,128}', folder):
        parser.error('CMISS_DRIVE_FOLDER')
    os.environ.update(CMISS_SPLIT='evaluation', CMISS_JOURNAL='1')
    return cycle(directory, time.time(), args.action, folder)


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except ERRORS as exc:
        print('PILOT_ERROR', type(exc).__name__)
        raise SystemExit(1)
