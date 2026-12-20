import pytest

from prprdk_api.control import users_from_env
from prprdk_api.control_worker import format_json


def test_access_keys_must_be_distinct_and_strong(monkeypatch):
    import json

    for invalid in ({"alice": "secret"}, {"alice": "a" * 64, "bob": "a" * 64}, []):
        monkeypatch.setenv("PRPRDK_CONTROL_USERS", json.dumps(invalid))
        with pytest.raises(RuntimeError, match="Invalid PRPRDK_CONTROL_USERS"):
            users_from_env()


@pytest.mark.parametrize(
    "source",
    ['{"k":1,"k":2}', "NaN", "1e1000", "1.234567890123456789", "[", "[" * 1000],
)
def test_formatter_rejects_ambiguous_input(source):
    with pytest.raises((ValueError, RecursionError)):
        format_json(source)
