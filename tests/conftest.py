import sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture(scope="session")
def app_module():
    from webapp import app as m
    return m


@pytest.fixture()
def client(app_module):
    app_module._hits.clear()                                   # fresh rate-limit counters per test
    app_module.app.config["TESTING"] = False                   # keep real error handlers
    return app_module.app.test_client()
