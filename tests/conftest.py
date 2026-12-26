"""Keep developer credentials out of offline tests."""
import pytest
from tools import api_keys


@pytest.fixture(autouse=True)
def isolated_api_keys(tmp_path, monkeypatch):
    monkeypatch.setattr(api_keys, 'FILE', tmp_path / '.cmiss-keys.env')
    for name in api_keys.NAMES:
        monkeypatch.delenv(name, raising=False)
