"""Shared test fixtures.

``mensa.py`` imports ``fetch_mensa.fetch_mensa``, which loads the Rust
shared library ``fetch_mensa/target/debug/libmensa_fetcher.so`` at import
time (fetch_mensa.py:4). Tests must run offline and without building that
library, so a stub module is installed before any test module imports
``mensa``. Tests monkeypatch ``mensa.fetch_mensa`` with their own fake.
"""

import sys
import types
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parent.resolve()

_stub = types.ModuleType("fetch_mensa")


def _unused_fetch_mensa():
    raise RuntimeError("fetch_mensa stub: monkeypatch mensa.fetch_mensa in tests")


_stub.fetch_mensa = _unused_fetch_mensa
sys.modules["fetch_mensa"] = _stub

@pytest.fixture(autouse=True)
def _repo_root_cwd(monkeypatch):
    # uksh.py opens "veggie_symbol.png" via a relative path
    monkeypatch.chdir(REPO_ROOT)
