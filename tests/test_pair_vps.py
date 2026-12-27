import unittest
from unittest.mock import patch
from tools import pair_vps as app


def ready():
    return b'CMISS_VAULT DEVICE_READY\nOFFLINE CHECK PASSED\n' + b''.join(
        name.encode() + b' source=vault effective=PRESENT\n' for name in app.api_keys.NAMES)


class Pairing(unittest.TestCase):
    @patch.object(app, 'remote', return_value=ready())
    def test_existing(self, remote):
        app.pair('example.invalid')
        self.assertEqual(remote.call_count, 1)

    @patch.object(app, 'remote')
    def test_reject_host(self, remote):
        with self.assertRaises(ValueError):
            app.pair('user@host')
        remote.assert_not_called()

    @patch.object(app.api_keys, 'values', return_value={})
    @patch.object(app, 'remote', return_value=b'LOCKED')
    def test_missing(self, remote, values):
        with self.assertRaisesRegex(RuntimeError, 'LOCAL_KEYS_UNAVAILABLE'):
            app.pair('example.invalid')
        self.assertEqual(remote.call_count, 1)

    @patch.object(app.api_keys, 'values', return_value={})
    @patch.object(app.api_keys, 'status', return_value='PRESENT')
    @patch.object(app.device_keys, 'package', return_value=b'mock-envelope')
    @patch.object(app, 'remote')
    def test_stdin(self, remote, package, status, values):
        remote.side_effect = [b'LOCKED', b'-----BEGIN PUBLIC KEY-----', ready()]
        app.pair('example.invalid')
        host, cmd, data = remote.call_args.args
        self.assertEqual(data, b'mock-envelope')
        self.assertNotIn('mock-envelope', cmd)
        self.assertIn('sys.stdin.buffer', cmd)
