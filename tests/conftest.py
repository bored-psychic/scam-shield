import os

import pytest

# Set before test modules or their lifespan fixtures start. Existing tests
# patch the APK engine in the API process.
os.environ.setdefault("SHIELD_APK_WORKERS", "0")


@pytest.fixture(autouse=True)
def isolated_apk_model(tmp_path, monkeypatch):
    from shield import config

    monkeypatch.setattr(config, "APK_MODEL_BASE", tmp_path / "absent_permission_model")
