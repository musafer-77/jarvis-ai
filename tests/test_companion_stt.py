from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from jarvis_ext import __main__ as cli
from jarvis_ext.companion import (
    CompanionConfig,
    LocalSpeechToText,
    MAX_STT_TIMEOUT_SECONDS,
    MAX_TRANSCRIPT_CHARS,
    SpeechToTextError,
    load_companion_config,
)


def _write_wav(path: Path, data: bytes = b"RIFFfake") -> Path:
    path.write_bytes(data)
    return path


class FakeRunner:
    def __init__(
        self,
        returncode: int = 0,
        stdout: bytes = b"",
        stderr: bytes = b"",
        error: BaseException | None = None,
    ) -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        self.error = error
        self.calls: list[tuple[list[str], dict[str, object]]] = []

    def __call__(
        self,
        args: list[str],
        **kwargs: object,
    ) -> subprocess.CompletedProcess[bytes]:
        self.calls.append((args, kwargs))
        if self.error is not None:
            raise self.error
        return subprocess.CompletedProcess(
            args=args,
            returncode=self.returncode,
            stdout=self.stdout,
            stderr=self.stderr,
        )


def _config(**overrides: object) -> CompanionConfig:
    values: dict[str, object] = {"enabled": True, "stt": True}
    values.update(overrides)
    return CompanionConfig(**values)  # type: ignore[arg-type]


def test_stt_config_defaults_profiles_and_validation(
    tmp_path: Path,
) -> None:
    root = Path(__file__).resolve().parents[1]
    base = load_companion_config(root / "config" / "jarvis.toml")
    bonsai = load_companion_config(root / "config" / "jarvis.bonsai.toml")
    assert base == bonsai
    assert base.stt is False
    assert base.stt_language == ""
    assert base.stt_timeout_seconds == 30.0
    assert base.memory_context is False

    path = tmp_path / "jarvis.toml"
    path.write_text(
        "[companion]\n"
        "enabled = true\n"
        "stt = true\n"
        "stt_language = 'en-US'\n"
        "stt_timeout_seconds = 12.5\n"
        "memory_context = true\n",
        encoding="utf-8",
    )
    config = load_companion_config(path)
    assert config.stt is True
    assert config.stt_language == "en-US"
    assert config.stt_timeout_seconds == 12.5
    assert config.memory_context is True
    payload = config.to_dict()
    assert payload["stt"] is True
    assert payload["stt_language"] == "en-US"
    assert payload["stt_timeout_seconds"] == 12.5
    assert payload["memory_context"] is True

    bad_stt = tmp_path / "bad-stt.toml"
    bad_stt.write_text("[companion]\nstt = 'yes'\n", encoding="utf-8")
    with pytest.raises(ValueError, match="stt must be a boolean"):
        load_companion_config(bad_stt)

    bad_context = tmp_path / "bad-context.toml"
    bad_context.write_text(
        "[companion]\nmemory_context = 'yes'\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="memory_context must be a boolean"):
        load_companion_config(bad_context)

    bad_language = tmp_path / "bad-language.toml"
    bad_language.write_text(
        "[companion]\nstt_language = 'english!'\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="stt_language"):
        load_companion_config(bad_language)

    bad_timeout = tmp_path / "bad-timeout.toml"
    bad_timeout.write_text(
        "[companion]\nstt_timeout_seconds = 0\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="stt_timeout_seconds"):
        load_companion_config(bad_timeout)

    with pytest.raises(ValueError, match="stt must be a boolean"):
        CompanionConfig(stt="yes")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="memory_context"):
        CompanionConfig(memory_context="yes")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="stt_language"):
        CompanionConfig(stt_language="en_US")
    with pytest.raises(ValueError, match="stt_timeout_seconds"):
        CompanionConfig(stt_timeout_seconds=True)
    with pytest.raises(ValueError, match="stt_timeout_seconds"):
        CompanionConfig(stt_timeout_seconds=MAX_STT_TIMEOUT_SECONDS + 1)
    with pytest.raises(ValueError, match="timeout"):
        LocalSpeechToText(_config(), timeout_seconds=-1)
    with pytest.raises(ValueError, match="timeout"):
        LocalSpeechToText(_config(), timeout_seconds=float("nan"))


def test_stt_disabled_gate_does_not_run_shell(tmp_path: Path) -> None:
    wav = _write_wav(tmp_path / "sample.wav")
    for overrides in (
        {"enabled": False, "stt": True},
        {"enabled": True, "stt": False},
        {"enabled": False, "stt": False},
    ):
        runner = FakeRunner(stdout=b"hello")
        stt = LocalSpeechToText(_config(**overrides), runner=runner)
        with pytest.raises(SpeechToTextError, match="disabled"):
            stt.transcribe_file(wav)
        with pytest.raises(SpeechToTextError, match="disabled"):
            stt.listen()
        assert runner.calls == []


def test_stt_validates_wav_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    runner = FakeRunner(stdout=b"hello")
    stt = LocalSpeechToText(_config(), runner=runner)
    with pytest.raises(SpeechToTextError, match="not found"):
        stt.transcribe_file(tmp_path / "missing.wav")
    with pytest.raises(SpeechToTextError, match="not found"):
        stt.transcribe_file(tmp_path)
    with pytest.raises(SpeechToTextError, match="\\.wav"):
        stt.transcribe_file(_write_wav(tmp_path / "sample.mp3"))
    with pytest.raises(SpeechToTextError, match="empty"):
        stt.transcribe_file(_write_wav(tmp_path / "empty.wav", b""))
    monkeypatch.setattr("jarvis_ext.companion.stt.MAX_WAV_BYTES", 4)
    with pytest.raises(SpeechToTextError, match="too large"):
        stt.transcribe_file(_write_wav(tmp_path / "big.wav", b"12345"))
    assert runner.calls == []


def test_stt_transcribe_success_env_and_transcript_redaction(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.delenv("JARVIS_COMPANION_STT_LANGUAGE", raising=False)
    monkeypatch.delenv("JARVIS_COMPANION_STT_TIMEOUT", raising=False)
    wav = _write_wav(tmp_path / "sample.wav")
    runner = FakeRunner(
        stdout=(
            b"  Buy gold now Authorization: Bearer secretvalue12345  "
        )
    )
    stt = LocalSpeechToText(
        _config(stt_language="en-GB", stt_timeout_seconds=12.0),
        runner=runner,
    )
    transcript = stt.transcribe_file(wav)
    assert transcript == "Buy gold now Authorization=***"
    assert "secretvalue12345" not in transcript
    assert len(runner.calls) == 1
    args, kwargs = runner.calls[0]
    assert args[0] == "powershell.exe"
    assert "-NoProfile" in args
    assert "-NonInteractive" in args
    assert "SetInputToWaveStream" in args[-1]
    assert str(wav) not in " ".join(args)
    env = kwargs["env"]
    assert isinstance(env, dict)
    assert env["JARVIS_COMPANION_STT_MODE"] == "file"
    assert env["JARVIS_COMPANION_STT_WAV"] == str(wav.resolve())
    assert env["JARVIS_COMPANION_STT_LANGUAGE"] == "en-GB"
    assert kwargs["timeout"] == 12.0
    assert kwargs["input"] == b""

    long_runner = FakeRunner(stdout=("word " * 5000).encode("utf-8"))
    long_transcript = LocalSpeechToText(
        _config(),
        runner=long_runner,
    ).transcribe_file(wav)
    assert len(long_transcript) <= MAX_TRANSCRIPT_CHARS
    assert long_transcript.endswith("...")


def test_stt_listen_success_and_env_overrides(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("JARVIS_COMPANION_STT_LANGUAGE", raising=False)
    monkeypatch.delenv("JARVIS_COMPANION_STT_TIMEOUT", raising=False)
    runner = FakeRunner(stdout=b"what is the gold bias")
    stt = LocalSpeechToText(_config(stt_language="en-US"), runner=runner)
    assert stt.listen() == "what is the gold bias"
    _, kwargs = runner.calls[0]
    env = kwargs["env"]
    assert isinstance(env, dict)
    assert env["JARVIS_COMPANION_STT_MODE"] == "mic"
    assert "JARVIS_COMPANION_STT_WAV" not in env
    assert env["JARVIS_COMPANION_STT_LANGUAGE"] == "en-US"
    assert kwargs["timeout"] == 30.0

    monkeypatch.setenv("JARVIS_COMPANION_STT_LANGUAGE", "en-GB")
    monkeypatch.setenv("JARVIS_COMPANION_STT_TIMEOUT", "7.5")
    override_runner = FakeRunner(stdout=b"hello")
    LocalSpeechToText(_config(), runner=override_runner).listen()
    _, override_kwargs = override_runner.calls[0]
    override_env = override_kwargs["env"]
    assert isinstance(override_env, dict)
    assert override_env["JARVIS_COMPANION_STT_LANGUAGE"] == "en-GB"
    assert override_kwargs["timeout"] == 7.5

    monkeypatch.setenv("JARVIS_COMPANION_STT_LANGUAGE", "english!")
    with pytest.raises(SpeechToTextError, match="language"):
        LocalSpeechToText(_config(), runner=FakeRunner()).listen()
    monkeypatch.delenv("JARVIS_COMPANION_STT_LANGUAGE")

    monkeypatch.setenv("JARVIS_COMPANION_STT_TIMEOUT", "0")
    with pytest.raises(SpeechToTextError, match="timeout"):
        LocalSpeechToText(_config(), runner=FakeRunner()).listen()
    monkeypatch.setenv("JARVIS_COMPANION_STT_TIMEOUT", "fast")
    with pytest.raises(SpeechToTextError, match="timeout"):
        LocalSpeechToText(_config(), runner=FakeRunner()).listen()
    monkeypatch.setenv(
        "JARVIS_COMPANION_STT_TIMEOUT",
        str(MAX_STT_TIMEOUT_SECONDS + 1),
    )
    with pytest.raises(SpeechToTextError, match="timeout"):
        LocalSpeechToText(_config(), runner=FakeRunner()).listen()


def test_stt_failures_are_redacted_and_bounded(tmp_path: Path) -> None:
    wav = _write_wav(tmp_path / "sample.wav")
    failed = LocalSpeechToText(
        _config(),
        runner=FakeRunner(
            returncode=6,
            stderr=b"speech recognition failed: Bearer secretvalue12345",
        ),
    )
    with pytest.raises(SpeechToTextError) as exc_info:
        failed.transcribe_file(wav)
    assert "secretvalue12345" not in str(exc_info.value)
    assert "failed" in str(exc_info.value)

    with pytest.raises(SpeechToTextError, match="no speech"):
        LocalSpeechToText(
            _config(),
            runner=FakeRunner(stdout=b"   "),
        ).listen()

    timeout = LocalSpeechToText(
        _config(),
        runner=FakeRunner(
            error=subprocess.TimeoutExpired(["powershell.exe"], 30)
        ),
    )
    with pytest.raises(SpeechToTextError, match="timed out"):
        timeout.listen()

    missing = LocalSpeechToText(
        _config(),
        runner=FakeRunner(error=FileNotFoundError("missing")),
    )
    with pytest.raises(SpeechToTextError, match="could not start"):
        missing.listen()


def test_cli_transcribe_and_listen(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    config_path = tmp_path / "jarvis.toml"
    config_path.write_text(
        "[companion]\nenabled = true\nstt = true\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(config_path))
    monkeypatch.delenv("JARVIS_COMPANION_STT_LANGUAGE", raising=False)
    monkeypatch.delenv("JARVIS_COMPANION_STT_TIMEOUT", raising=False)
    wav = _write_wav(tmp_path / "sample.wav")
    runner = FakeRunner(stdout=b"good morning jarvis")

    def fake_run(args: object, **kwargs: object) -> object:
        return runner(args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr("subprocess.run", fake_run)
    assert cli.main(["companion", "transcribe", str(wav)]) == 0
    assert capsys.readouterr().out.strip() == "good morning jarvis"
    assert cli.main(["companion", "transcribe", str(wav), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload == {
        "transcript": "good morning jarvis",
        "source": "file",
    }
    assert cli.main(["companion", "listen"]) == 0
    assert capsys.readouterr().out.strip() == "good morning jarvis"
    assert cli.main(["companion", "listen", "--format", "json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload == {
        "transcript": "good morning jarvis",
        "source": "microphone",
    }
    assert cli.main(["companion", "transcribe", str(tmp_path / "no.wav")]) == 1
    assert "error:" in capsys.readouterr().err

    config_path.write_text(
        "[companion]\nenabled = false\nstt = true\n",
        encoding="utf-8",
    )
    assert cli.main(["companion", "transcribe", str(wav)]) == 1
    assert "disabled" in capsys.readouterr().err
    assert cli.main(["companion", "listen"]) == 1
    assert "disabled" in capsys.readouterr().err
    assert len(runner.calls) == 4
