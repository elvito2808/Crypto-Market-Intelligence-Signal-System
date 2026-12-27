"""Private, checkout-local credentials. No network activity on load or status."""
from datetime import datetime, timezone
import tempfile
import os
from pathlib import Path
import stat
import sys
from tools import key_vault

FILE = Path(__file__).resolve().parents[1] / '.cmiss-keys.env'
NAMES = ('CMC_API_KEY', 'COINGECKO_DEMO_API_KEY', 'ETHERSCAN_API_KEY',
         'HELIUS_API_KEY', 'FRED_API_KEY', 'CRYPTOQUANT_API_KEY', 'BLOCKSCOUT_PRO_API_KEY')


def local_values():
    saved = {}
    try:
        mode = FILE.lstat().st_mode
        if not stat.S_ISREG(mode) or (os.name == 'posix' and mode & 0o077):
            raise PermissionError
        for line in FILE.read_text(encoding='utf8').splitlines():
            name, sep, value = line.partition('=')
            if name in NAMES and sep:
                saved[name] = value.strip()
    except FileNotFoundError:
        pass
    except (OSError, UnicodeError):
        print('CMISS KEY_FILE_UNAVAILABLE — دسترسی فایل کلیدها را بررسی کنید.', file=sys.stderr)
    return {k: saved.get(k, '') for k in NAMES}


def values():
    saved = local_values()
    vault, _ = key_vault.load(NAMES)
    return {k: os.getenv(k, saved[k] or vault.get(k, '')).strip() for k in NAMES}


def protected_values():
    vault, _ = key_vault.load(NAMES)
    protected = set(local_values().values()) | set(vault.values()) | {os.getenv(k, '').strip() for k in NAMES}
    try:
        protected.add(key_vault.unlock().decode('ascii'))
    except (OSError, UnicodeError):
        pass
    return protected


def status(name, keys):
    token = keys.get(name)
    if not token:
        return 'MISSING'
    if token.startswith('CG-') and name != 'COINGECKO_DEMO_API_KEY':
        return 'WRONG_PROVIDER'
    if any(v == token and k != name for k, v in keys.items()) and not (
            name == 'COINGECKO_DEMO_API_KEY' and token.startswith('CG-')):
        return 'DUPLICATE'
    return 'PRESENT'


def get(name):
    keys = values()
    state = status(name, keys)
    if state == 'PRESENT':
        return keys[name]
    if state != 'MISSING':
        print('CMISS', name, state, 'کلید اختصاصی سرویس لازم است.', file=sys.stderr)
    return ''


LABELS = {'QUOTA_EXHAUSTED', 'RATE_LIMITED', 'ACCESS_RESTRICTED'}


def alert_path(name):
    return FILE.with_name(FILE.name + '.' + name + '.alert')


def remember(name, label):
    path = alert_path(name)
    stamp = datetime.now(timezone.utc).isoformat(timespec='seconds')
    try:
        with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, prefix=FILE.name + '.',
                                         delete=False) as tmp:
            tmp.write(stamp + ' ' + label)
        os.replace(tmp.name, path)
    except OSError:
        print('CMISS ALERT_NOT_SAVED', file=sys.stderr)


def last_alert(name):
    path = alert_path(name)
    try:
        if path.is_symlink() or not path.is_file():
            return ''
        stamp, label = path.read_text(encoding='ascii').split()
        if label in LABELS:
            return datetime.fromisoformat(stamp).isoformat() + ' ' + label
    except (OSError, ValueError):
        return ''
    return ''


def notice(name, code, body=None, retry=None):
    """Emit only fixed labels, never server text, URLs, credentials or headers."""
    if name not in NAMES:
        return
    obj = body if isinstance(body, dict) else {}
    meta = obj.get('status')
    meta = meta if isinstance(meta, dict) else {}
    err = obj.get('error')
    err = err if isinstance(err, dict) else {}
    api_code = str(meta.get('error_code', err.get('code', obj.get('code', ''))))
    message = ' '.join(x[:512].lower() for x in (
        obj.get('message'), obj.get('result'), obj.get('error'), meta.get('error_message'),
        err.get('message'), obj.get('error_message')) if isinstance(x, str))
    if (name == 'CMC_API_KEY' and api_code in ('1009', '1010')) or any(
            x in message for x in ('quota exceeded', 'quota exhausted', 'exceeded your quota',
                                   'insufficient credits', 'monthly limit', 'daily limit',
                                   'exceeded the rate limit of your demo plan for this month')):
        reason = 'QUOTA_EXHAUSTED — سهمیه را بررسی و در صورت نیاز کلید مجاز را جایگزین کنید.'
    elif (code == 429 or api_code in ('429', '429000', '-32429')
          or (name == 'CMC_API_KEY' and api_code == '1008')
          or any(x in message for x in ('rate limit', 'too many requests', 'rate exceeded'))):
        reason = 'RATE_LIMITED — تا رفع محدودیت صبر کنید.'
        if type(retry) is int and retry >= 0:
            reason += f' retry_seconds={retry}'
    elif code in (401, 402, 403) or 'invalid api key' in message or 'expired api key' in message:
        reason = 'ACCESS_RESTRICTED — اعتبار کلید و مجوز سرویس را بررسی کنید.'
    else:
        return
    print('CMISS', name, reason, file=sys.stderr)
    remember(name, reason.split()[0])


if __name__ == '__main__':
    keys = values()
    saved = local_values()
    vault, vault_status = key_vault.load(NAMES)
    print('CMISS_VAULT', vault_status)
    for name in NAMES:
        source = ('environment' if name in os.environ else 'file' if saved[name]
                  else 'vault' if name in vault else 'missing')
        print(name, 'file=' + status(name, saved), 'source=' + source, 'effective=' + status(name, keys))
        alert = last_alert(name)
        if alert:
            print(name, 'last_alert', alert)
