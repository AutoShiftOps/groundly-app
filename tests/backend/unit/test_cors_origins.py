import pytest

from main import allowed_origins_from_config


def test_blank_config_defaults_to_local_development_origins():
    assert allowed_origins_from_config(None) == [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    assert allowed_origins_from_config("  ") == [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]


def test_config_accepts_multiple_explicit_origins_and_deduplicates():
    assert allowed_origins_from_config(
        " https://groundly.autoshiftops.com/ , https://preview.example.net, https://groundly.autoshiftops.com "
    ) == ["https://groundly.autoshiftops.com", "https://preview.example.net"]


@pytest.mark.parametrize(
    "value",
    [
        "*",
        "https://example.com/path",
        "https://user:pass@example.com",
        "javascript:alert(1)",
        "https://example.com?x=1",
    ],
)
def test_config_rejects_wildcard_or_non_origin_values(value):
    with pytest.raises(ValueError):
        allowed_origins_from_config(value)
