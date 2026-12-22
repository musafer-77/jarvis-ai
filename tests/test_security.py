from __future__ import annotations

import pytest

from jarvis_ext.security import (
    HostGuardError,
    redact_error_text,
    redact_text,
    validate_dashboard_request,
)

_PORT = 8765


def _headers(host: str = f"127.0.0.1:{_PORT}") -> dict[str, str]:
    return {"Host": host}


def test_redacts_labelled_secrets() -> None:
    assert redact_text("apikey=super-secret&x=1") == "apikey=***&x=1"
    assert redact_text("password: hunter2") == "password=***"
    assert redact_text("client_secret=abc123") == "client_secret=***"
    assert redact_text("pin=1234 otp=654321") == "pin=*** otp=***"
    assert redact_text("key=secret-value") == "key=***"


def test_redacts_prefixed_and_quoted_labelled_secrets() -> None:
    assert redact_text("MY_API_KEY=abc") == "MY_API_KEY=***"
    assert redact_text("access_token=abc") == "access_token=***"
    assert redact_text("MYPASSWORD=abc") == "MYPASSWORD=***"
    assert redact_text("SECRETKEY=abc") == "SECRETKEY=***"
    assert (
        redact_text('{"api_key": "abc"}')
        == '{"api_key": "[REDACTED]"}'
    )
    assert (
        redact_text('{"Authorization": "Basic dXNlcjpwYXNz"}')
        == '{"Authorization": "[REDACTED]"}'
    )
    assert redact_text("monkey=banana") == "monkey=banana"


def test_redacts_bearer_tokens() -> None:
    assert redact_text("Bearer abc.def.ghi") == "Bearer ***"
    assert (
        redact_text("Authorization: Bearer abc.def.ghi")
        == "Authorization=***"
    )
    assert (
        redact_text("Authorization: Basic dXNlcjpwYXNz")
        == "Authorization=***"
    )
    assert (
        redact_text("authorization=abc&x=1")
        == "Authorization=***&x=1"
    )


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("sk-" + "a" * 24, "[REDACTED]"),
        ("ghp_" + "a" * 24, "[REDACTED]"),
        ("github_pat_" + "a" * 24, "[REDACTED]"),
        ("xoxb-" + "a" * 12, "[REDACTED]"),
        ("AKIA" + "A" * 16, "[REDACTED]"),
        ("AIza" + "a" * 35, "[REDACTED]"),
        ("hf_" + "a" * 24, "[REDACTED]"),
    ],
)
def test_redacts_common_token_prefixes(value: str, expected: str) -> None:
    assert redact_text(value) == expected


def test_redacts_jwt_and_telegram_tokens() -> None:
    jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjMifQ.signature"
    telegram = "123456789:" + "a" * 35

    assert "eyJhbGciOiJIUzI1NiJ9" not in redact_text(jwt)
    assert "123456789:" not in redact_text(telegram)
    assert "[REDACTED JWT]" in redact_text(jwt)
    assert "[REDACTED TELEGRAM TOKEN]" in redact_text(telegram)


def test_redacts_private_key_blocks() -> None:
    block = (
        "-----BEGIN RSA PRIVATE KEY-----\n"
        "secret material\n"
        "-----END RSA PRIVATE KEY-----"
    )

    assert redact_text(block) == "[REDACTED PRIVATE KEY]"


def test_redacts_secret_environment_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in (
        "JARVIS_TEST_API_KEY",
        "JARVIS_TEST_APIKEY",
        "JARVIS_TEST_DBPASSWORD",
        "JARVIS_TEST_SECRETKEY",
    ):
        monkeypatch.setenv(name, "env-secret-value")

    assert redact_text("x env-secret-value y") == "x [REDACTED] y"


def test_short_environment_values_are_not_redacted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JARVIS_TEST_API_KEY", "abc")

    assert redact_text("abc") == "abc"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("4111 1111 1111 1111", "[REDACTED CARD]"),
        ("4111-1111-1111-1111", "[REDACTED CARD]"),
        ("4111111111111111", "[REDACTED CARD]"),
    ],
)
def test_redacts_luhn_valid_cards(value: str, expected: str) -> None:
    assert redact_text(value) == expected


def test_leaves_invalid_card_numbers_untouched() -> None:
    assert redact_text("4111 1111 1111 1112") == "4111 1111 1111 1112"


def test_redaction_does_not_match_ordinary_words() -> None:
    value = "the monkey ran past the tokenizer"

    assert redact_text(value) == value


def test_redaction_collapses_whitespace_and_truncates() -> None:
    value = "line\n" * 100

    result = redact_text(value)

    assert "\n" not in result
    assert len(result) == 240
    assert result.endswith("...")


def test_redaction_can_preserve_newlines() -> None:
    value = "first   line\n\nsecond\tline"

    result = redact_text(value, preserve_newlines=True)

    assert result == "first line\n\nsecond line"
    assert "\n" not in redact_text(value)


def test_redact_error_text_preserves_none() -> None:
    assert redact_error_text(None) is None


@pytest.mark.parametrize(
    "host",
    [
        "127.0.0.1:8765",
        "localhost:8765",
        "[::1]:8765",
    ],
)
def test_allows_loopback_hosts(host: str) -> None:
    validate_dashboard_request(_headers(host), host="127.0.0.1", port=_PORT)


@pytest.mark.parametrize(
    "origin",
    [
        "http://127.0.0.1:8765",
        "http://localhost:8765",
        "http://[::1]:8765",
    ],
)
def test_allows_loopback_origins(origin: str) -> None:
    headers = _headers()
    headers["Origin"] = origin

    validate_dashboard_request(headers, host="127.0.0.1", port=_PORT)


@pytest.mark.parametrize(
    "host",
    [
        None,
        "evil.example:8765",
        "127.0.0.1.nip.io:8765",
        "127.0.0.1.:8765",
        "127.0.0.2:8765",
        "10.0.0.1:8765",
        "127.0.0.1:9999",
        "127.0.0.1",
    ],
)
def test_rejects_foreign_hosts(host: str | None) -> None:
    headers: dict[str, str] = {}
    if host is not None:
        headers["Host"] = host

    with pytest.raises(HostGuardError):
        validate_dashboard_request(headers, host="127.0.0.1", port=_PORT)


@pytest.mark.parametrize(
    "origin",
    [
        "null",
        "http://evil.example:8765",
        "https://127.0.0.1:8765",
        "http://127.0.0.1:9999",
        "http://127.0.0.1:8765/",
        "http://127.0.0.1:8765/path",
        "http://user@127.0.0.1:8765",
        "http://[::1",
        "http://127.0.0.1:not-a-port",
    ],
)
def test_rejects_foreign_origins(origin: str) -> None:
    headers = _headers()
    headers["Origin"] = origin

    with pytest.raises(HostGuardError):
        validate_dashboard_request(headers, host="127.0.0.1", port=_PORT)


@pytest.mark.parametrize("port", [0, 65536, True, "8765"])
def test_rejects_invalid_dashboard_port(port: object) -> None:
    with pytest.raises(ValueError):
        validate_dashboard_request(
            _headers(),
            host="127.0.0.1",
            port=port,  # type: ignore[arg-type]
        )
