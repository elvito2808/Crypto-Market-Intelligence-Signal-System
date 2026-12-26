"""Keep developer credentials out of offline tests."""
import pytest
from tools import api_keys


@pytest.fixture(autouse=True)
def isolated_api_keys(tmp_path, monkeypatch):
    monkeypatch.setattr(api_keys, 'FILE', tmp_path / '.cmiss-keys.env')
    monkeypatch.setattr(api_keys.key_vault, 'PRIVATE', tmp_path / 'CMISS-unlock.key')
    monkeypatch.setattr(api_keys.key_vault, 'BUNDLE', tmp_path / 'providers.fernet')
    monkeypatch.delenv(api_keys.key_vault.ENV, raising=False)
    for name in api_keys.NAMES:
        monkeypatch.delenv(name, raising=False)
