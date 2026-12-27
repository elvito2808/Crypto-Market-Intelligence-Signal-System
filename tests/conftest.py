"""Keep developer credentials out of offline tests."""
import pytest
from tools import api_keys, btc_context


@pytest.fixture(autouse=True)
def isolated_api_keys(tmp_path, monkeypatch):
    # No extra network path in existing synthetic on-demand fixtures.
    monkeypatch.setattr(btc_context, 'collect', lambda *args: {})
    monkeypatch.setenv('CMISS_DATA_DIR', str(tmp_path / 'cmiss-data'))
    monkeypatch.delenv('CMISS_SPLIT', raising=False)
    monkeypatch.delenv('CMISS_JOURNAL', raising=False)
    monkeypatch.setattr(api_keys, 'FILE', tmp_path / '.cmiss-keys.env')
    monkeypatch.setattr(api_keys.key_vault, 'PRIVATE', tmp_path / 'CMISS-unlock.key')
    monkeypatch.setattr(api_keys.key_vault, 'BUNDLE', tmp_path / 'providers.fernet')
    monkeypatch.delenv(api_keys.key_vault.ENV, raising=False)
    for name in api_keys.NAMES:
        monkeypatch.delenv(name, raising=False)
