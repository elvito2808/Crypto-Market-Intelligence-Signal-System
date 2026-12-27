"""Authenticated CMISS provider bundle. No network, logging or plaintext extraction."""
import argparse
import getpass
import json
import os
from pathlib import Path
import stat
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / '.project' / 'providers.fernet'
PRIVATE = Path.home() / '.config' / 'cmiss' / 'CMISS-unlock.key'
ENV = 'CMISS_VAULT_KEY'


def private_bytes(path):
    mode = path.lstat().st_mode
    if not stat.S_ISREG(mode) or (os.name == 'posix' and mode & 0o077):
        raise PermissionError
    return path.read_bytes().strip()


def unlock():
    if ENV in os.environ:
        return os.environ[ENV].strip().encode('ascii')
    return private_bytes(PRIVATE)


def decode(token, key, names):
    from cryptography.fernet import Fernet
    obj = json.loads(Fernet(key).decrypt(token))
    if (obj['schema'] != 'cmiss-providers-v1' or set(obj['keys']) != set(names)
            or not all(isinstance(v, str) and v and v.isascii() and v.isprintable()
                       and not any(c.isspace() for c in v) for v in obj['keys'].values())):
        raise ValueError
    return obj['keys']


def load(names):
    # Explicit environment override takes precedence, including deliberate disable.
    if ENV not in os.environ:
        from tools import device_keys
        if device_keys.installed().is_file():
            try:
                return device_keys.unpack(private_bytes(device_keys.installed()),names),'DEVICE_READY'
            except ImportError:
                return {},'INSTALL_CRYPTOGRAPHY'
            except Exception:
                return {},'DEVICE_UNAVAILABLE'
    return repository(names)


def repository(names):
    if not BUNDLE.is_file():
        return {}, 'ABSENT'
    try:
        key = unlock()
        if not key:
            return {}, 'LOCKED'
        return decode(BUNDLE.read_bytes(), key, names), 'READY'
    except FileNotFoundError:
        return {}, 'LOCKED'
    except ImportError:
        return {}, 'INSTALL_CRYPTOGRAPHY'
    except Exception:
        return {}, 'UNAVAILABLE'


def seal(values, key, names):
    from cryptography.fernet import Fernet
    payload = json.dumps(dict(schema='cmiss-providers-v1', keys=values), sort_keys=True).encode()
    token = Fernet(key).encrypt(payload)
    if decode(token, key, names) != values:
        raise ValueError
    with tempfile.NamedTemporaryFile(dir=BUNDLE.parent, delete=False) as tmp:
        tmp.write(token + b'\n')
    os.replace(tmp.name, BUNDLE)


def install(source, names):
    key = private_bytes(source)
    decode(BUNDLE.read_bytes(), key, names)
    if PRIVATE.resolve().is_relative_to(ROOT):
        raise ValueError
    PRIVATE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if PRIVATE.exists():
        if private_bytes(PRIVATE) != key:
            raise FileExistsError
        return
    with os.fdopen(os.open(PRIVATE, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'wb') as f:
        f.write(key + b'\n')


def main():
    from tools.api_keys import NAMES, status
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--install', type=Path, help='Path to private unlock file outside Git')
    action.add_argument('--replace', choices=NAMES, help='Update one encrypted entry via hidden prompt')
    args = parser.parse_args()
    try:
        if args.install:
            install(args.install, NAMES)
            print('CMISS_UNLOCK_INSTALLED')
        else:
            import sys
            if not sys.stdin.isatty():
                raise ValueError
            key = unlock()
            values = decode(BUNDLE.read_bytes(), key, NAMES)
            values[args.replace] = getpass.getpass('New provider credential: ').strip()
            if any(status(name, values) != 'PRESENT' for name in NAMES):
                raise ValueError
            seal(values, key, NAMES)
            print('CMISS_ENCRYPTED_ENTRY_UPDATED')
    except Exception:
        parser.exit(1, 'CMISS_VAULT_OPERATION_FAILED\n')


if __name__ == '__main__':
    main()
