import pytest

from app.domain_utils import DomainValidationError, normalize_hostname, redact_url


def test_normalizes_url_to_exact_hostname():
    assert normalize_hostname("https://Login.Example.org/path?q=secret") == "login.example.org"


def test_idn_is_canonicalized():
    assert normalize_hostname("https://münich.example") == "xn--mnich-kva.example"


@pytest.mark.parametrize(
    "value", ["", "localhost", "192.0.2.5", "ftp://example.org", "bad_label.example.org"]
)
def test_rejects_unsafe_or_unsupported_values(value):
    with pytest.raises(DomainValidationError):
        normalize_hostname(value)


def test_redacts_query_string_and_fragment():
    assert redact_url("https://example.org/path?token=secret#part") == "https://example.org/path"
