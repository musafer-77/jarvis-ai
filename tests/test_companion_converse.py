from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from jarvis_ext import __main__ as cli


class FakeRunner:
    def __init__(
        self,
        stdout: bytes = b"what is the trend?",
        returncode: int = 0,
        stderr: bytes = b"",
    ) -> None:
        self.stdout = stdout
        self.returncode = returncode
        self.stderr = stderr
        self.calls: list[tuple[list[str], dict[str, object]]] = []

    def __call__(
        self,
        args: list[str],
        **kwargs: object,
    ) -> subprocess.CompletedProcess[bytes]:
        self.calls.append((args, kwargs))
        return subprocess.CompletedProcess(
            args=args,
            returncode=self.returncode,
            stdout=self.stdout,
            stderr=self.stderr,
        )


class FakeJarvis:
    def __init__(self, calls: list[dict[str, Any]], **kwargs: Any) -> None:
        self.calls = calls
        calls.append({"init": kwargs})

    def ask(self, query: str, **kwargs: Any) -> str:
        self.calls.append(
            {"query": query, **kwargs, "closed_before_return": False}
        )
        return "grounded answer"

    def close(self) -> None:
        self.calls.append({"closed": True})


def _write_config(path: Path, *, enabled: bool, stt: bool) -> None:
    path.write_text(
        f"[companion]\nenabled = {str(enabled).lower()}\n"
        f"stt = {str(stt).lower()}\n",
        encoding="utf-8",
    )


def test_main_configures_console_error_replacement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, str]] = []

    class _Stream:
        def reconfigure(self, **kwargs: str) -> None:
            calls.append(kwargs)

    monkeypatch.setattr(cli.sys, "stdout", _Stream())
    monkeypatch.setattr(cli.sys, "stderr", _Stream())

    cli._configure_console()

    assert calls == [
        {"encoding": "utf-8", "errors": "replace"},
        {"encoding": "utf-8", "errors": "replace"},
    ]


def test_cli_converse_auto_routes_and_splits_streams(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import openjarvis

    config_path = tmp_path / "jarvis.toml"
    _write_config(config_path, enabled=True, stt=True)
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(config_path))
    monkeypatch.delenv("JARVIS_COMPANION_STT_LANGUAGE", raising=False)
    monkeypatch.delenv("JARVIS_COMPANION_STT_TIMEOUT", raising=False)
    runner = FakeRunner(stdout=b"what is the trend?")
    monkeypatch.setattr("subprocess.run", runner)
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(openjarvis, "Jarvis", lambda **kwargs: FakeJarvis(calls, **kwargs))

    assert cli.main(["companion", "converse"]) == 0

    captured = capsys.readouterr()
    assert captured.out.strip() == "grounded answer"
    assert "transcript: what is the trend?" in captured.err
    assert "route: " in captured.err
    assert len(runner.calls) == 1
    assert calls[1]["query"] == "what is the trend?"
    assert calls[1]["agent"] == "technical"
    assert calls[1]["tools"] == ["gold_snapshot"]
    assert calls[1]["max_tokens"] == 256
    assert calls[2] == {"closed": True}


def test_cli_converse_explicit_agent_tools_json(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import openjarvis

    config_path = tmp_path / "jarvis.toml"
    _write_config(config_path, enabled=True, stt=True)
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(config_path))
    monkeypatch.delenv("JARVIS_COMPANION_STT_LANGUAGE", raising=False)
    monkeypatch.delenv("JARVIS_COMPANION_STT_TIMEOUT", raising=False)
    runner = FakeRunner(stdout=b"gold bias please")
    monkeypatch.setattr("subprocess.run", runner)
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(openjarvis, "Jarvis", lambda **kwargs: FakeJarvis(calls, **kwargs))

    assert (
        cli.main(
            [
                "companion",
                "converse",
                "--agent",
                "events",
                "--tools",
                "market_price,news",
                "--max-tokens",
                "64",
                "--json",
            ]
        )
        == 0
    )

    captured = capsys.readouterr()
    assert captured.err == ""
    assert json.loads(captured.out) == {
        "transcript": "gold bias please",
        "agent": "events",
        "route": "explicit",
        "answer": "grounded answer",
    }
    assert calls[1]["agent"] == "events"
    assert calls[1]["tools"] == ["market_price", "news"]
    assert calls[1]["max_tokens"] == 64


def test_cli_converse_requires_enabled_and_stt(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    config_path = tmp_path / "jarvis.toml"
    _write_config(config_path, enabled=False, stt=True)
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(config_path))
    runner = FakeRunner()
    monkeypatch.setattr("subprocess.run", runner)

    assert cli.main(["companion", "converse"]) == 1
    assert "disabled" in capsys.readouterr().err
    _write_config(config_path, enabled=True, stt=False)
    assert cli.main(["companion", "converse"]) == 1
    assert "disabled" in capsys.readouterr().err
    assert runner.calls == []


def test_cli_converse_redacts_errors(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import openjarvis

    config_path = tmp_path / "jarvis.toml"
    _write_config(config_path, enabled=True, stt=True)
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(config_path))
    monkeypatch.delenv("JARVIS_COMPANION_STT_LANGUAGE", raising=False)
    monkeypatch.delenv("JARVIS_COMPANION_STT_TIMEOUT", raising=False)
    runner = FakeRunner(stdout=b"hello")
    monkeypatch.setattr("subprocess.run", runner)
    secret = "sk-abcdefghijklmnopqrstuvwx"

    class _FailingJarvis:
        def __init__(self, **kwargs: object) -> None:
            pass

        def ask(self, query: str, **kwargs: object) -> str:
            raise RuntimeError(f"provider failed token={secret}")

        def close(self) -> None:
            pass

    monkeypatch.setattr(openjarvis, "Jarvis", _FailingJarvis)

    assert cli.main(["companion", "converse", "--json"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "error:" in captured.err
    assert secret not in captured.err
    assert "provider failed" in captured.err
