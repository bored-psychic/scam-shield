import os

import pytest

# Set before test modules or their lifespan fixtures start. Existing tests
# patch the APK engine in the API process.
os.environ.setdefault("SHIELD_APK_WORKERS", "0")

# Keys left in the developer's shell must not reach the tests: a Safe Browsing key adds a row to every free-hosted Report (test_email_golden, test_lang),
# and the DataForSEO login pays per call. A test that needs a key sets its own made-up one.
SHELL_KEYS = ("SAFE_BROWSING_KEY", "DATAFORSEO_LOGIN", "DATAFORSEO_PASSWORD", "SHIELD_HASH_API_KEY")
for _key in SHELL_KEYS:
    os.environ.pop(_key, None)


@pytest.fixture(autouse=True)
def isolated_apk_model(tmp_path, monkeypatch):
    from shield import config

    monkeypatch.setattr(config, "APK_MODEL_BASE", tmp_path / "absent_permission_model")
