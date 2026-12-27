"""Pair the installed CMISS service via the owner's existing SSH host trust."""
import argparse
import re
import subprocess
import sys
from tools import api_keys, device_keys

OWNER = 'cd /opt/cmiss && runuser -u cmiss -- env HOME=/var/lib/cmiss CMISS_DATA_DIR=/var/lib/cmiss/data /usr/bin/python3 -B -m '
PUBLIC = '/var/lib/cmiss/.config/cmiss/CMISS-public.txt'


def remote(host, command, payload=None):
    options = {} if payload is None else {'input': payload}
    result = subprocess.run(['ssh', '-T', '-o', 'StrictHostKeyChecking=yes',
                             'root@' + host, command], stdout=subprocess.PIPE,
                            timeout=180, **options)
    if result.returncode:
        raise RuntimeError('SSH_OR_REMOTE_COMMAND_FAILED')
    return result.stdout


def pair(host):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.-]*', host):
        raise ValueError('HOST')
    check = 'cd /opt/cmiss && bash deploy/control.sh check'
    state = remote(host, check)
    if b'CMISS_VAULT DEVICE_READY' not in state:
        values = api_keys.values()
        if not all(api_keys.status(k, values) == 'PRESENT' for k in api_keys.NAMES):
            raise RuntimeError('LOCAL_KEYS_UNAVAILABLE')
        public = remote(host, OWNER + 'tools.device_keys --request >/dev/null && cat ' + PUBLIC)
        if not public.startswith(b'-----BEGIN PUBLIC KEY-----') or len(public) > 2048:
            raise RuntimeError('INVALID_PUBLIC_REQUEST')
        payload = device_keys.package(public, values)
        # SSH passes the encrypted bytes directly to the installer, without a temp file.
        installer = OWNER.removesuffix('-m ') + (
            "-c 'import sys; from tools.device_keys import install; "
            "install(sys.stdin.buffer.read(65537))'")
        state = remote(host, installer + ' && ' + check, payload)
    count = sum(any(line.startswith(k.encode() + b' ') and line.endswith(b'effective=PRESENT')
                    for line in state.splitlines()) for k in api_keys.NAMES)
    print('VPS_KEYS_PRESENT', count, '/', len(api_keys.NAMES))
    if (b'CMISS_VAULT DEVICE_READY' not in state or count != len(api_keys.NAMES)
            or b'OFFLINE CHECK PASSED' not in state):
        raise RuntimeError('VPS_CHECK_FAILED')
    print('DEVICE_READY | OFFLINE CHECK PASSED | NO TIMER CHANGE')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('server')
    args = parser.parse_args()
    try:
        pair(args.server)
    except RuntimeError as exc:
        sys.exit(str(exc) if str(exc) in {'LOCAL_KEYS_UNAVAILABLE', 'VPS_CHECK_FAILED',
                 'INVALID_PUBLIC_REQUEST', 'SSH_OR_REMOTE_COMMAND_FAILED'} else 'PAIRING_FAILED')
    except Exception as exc:
        sys.exit('PAIRING_FAILED ' + type(exc).__name__)
