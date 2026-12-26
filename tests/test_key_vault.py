"""Use temporary synthetic credentials only."""
import pytest
from tools import api_keys as keys, key_vault as vault, recorder

Fernet = pytest.importorskip('cryptography.fernet').Fernet


@pytest.fixture
def bundle(tmp_path):
    key = Fernet.generate_key()
    source = tmp_path / 'external.key'
    source.write_bytes(key)
    source.chmod(0o600)
    values = {name: 'synthetic-' + name for name in keys.NAMES}
    vault.seal(values, key, keys.NAMES)
    return source, values


def test_install_and_reopen(bundle):
    source, values = bundle
    assert vault.load(keys.NAMES) == ({}, 'LOCKED')
    vault.install(source, keys.NAMES)
    vault.install(source, keys.NAMES)
    assert keys.values() == values
    for secret in [*values.values(), source.read_text()]:
        assert secret.encode() not in vault.BUNDLE.read_bytes()
        with pytest.raises(ValueError, match='SECRET_IN_OUTPUT'):
            recorder.encode({'x':secret})


def test_environment_and_precedence(bundle, monkeypatch):
    source, values = bundle
    monkeypatch.setenv(vault.ENV, source.read_text())
    assert keys.values() == values
    name = keys.NAMES[0]
    keys.FILE.write_text(name+'=local-value')
    keys.FILE.chmod(0o600)
    assert keys.get(name) == 'local-value'
    monkeypatch.setenv(name, 'env-value')
    assert keys.get(name) == 'env-value'
    monkeypatch.setenv(name, '')
    assert not keys.get(name)


def test_wrong_key_and_tamper(bundle, monkeypatch):
    source, values = bundle
    monkeypatch.setenv(vault.ENV, Fernet.generate_key().decode())
    assert vault.load(keys.NAMES) == ({}, 'UNAVAILABLE')
    monkeypatch.setenv(vault.ENV, source.read_text())
    token = bytearray(vault.BUNDLE.read_bytes())
    token[70] ^= 1
    vault.BUNDLE.write_bytes(token)
    assert vault.load(keys.NAMES) == ({}, 'UNAVAILABLE')
    assert not any(keys.values().values())


def test_bad_entry_no_overwrite(bundle):
    source, values = bundle
    old = vault.BUNDLE.read_bytes()
    values[keys.NAMES[0]] = 'invalid entry'
    with pytest.raises(ValueError):
        vault.seal(values, source.read_bytes(), keys.NAMES)
    assert old == vault.BUNDLE.read_bytes()


def test_refuse_other_installation(bundle):
    source, _ = bundle
    other = Fernet.generate_key()
    vault.PRIVATE.write_bytes(other)
    vault.PRIVATE.chmod(0o600)
    with pytest.raises(FileExistsError):
        vault.install(source, keys.NAMES)
    assert vault.PRIVATE.read_bytes() == other
