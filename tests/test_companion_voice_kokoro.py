from __future__ import annotations

import io
import shutil
import sys
import types
import wave
from pathlib import Path

import pytest

from jarvis_ext import __main__ as cli
from jarvis_ext.companion import (
    CompanionConfig,
    LocalVoice,
    VoiceError,
    load_companion_config,
)


def _model_dir(tmp_path: Path, *voices: str) -> Path:
    model = tmp_path / "kokoro"
    voices_dir = model / "voices"
    voices_dir.mkdir(parents=True)
    (model / "config.json").write_text("{}", encoding="utf-8")
    (model / "kokoro-v1_0.pth").write_text("weights", encoding="utf-8")
    for voice in voices or ("af_heart",):
        (voices_dir / f"{voice}.pt").write_text("voice", encoding="utf-8")
    return model


class _FakeTensor:
    def __init__(self, values: list[float]) -> None:
        self.values = values

    def detach(self) -> "_FakeTensor":
        return self

    def cpu(self) -> "_FakeTensor":
        return self

    def numpy(self) -> list[float]:
        return self.values


class _FakeResult:
    def __init__(self, audio: object | None) -> None:
        self.audio = audio


class _FakeKokoroModule:
    def __init__(self) -> None:
        self.model_calls: list[dict[str, object]] = []
        self.pipeline_calls: list[dict[str, object]] = []
        self.synth_calls: list[tuple[str, str | None, float | None]] = []
        self.chunks: list[object | None] = [
            _FakeTensor([0.25, -0.25]),
            _FakeTensor([0.5]),
        ]
        self.synth_error: BaseException | None = None

        module = self

        class FakeKModel:
            def __init__(self, **kwargs: object) -> None:
                module.model_calls.append(kwargs)
                self.kwargs = kwargs

        class FakeKPipeline:
            def __init__(self, **kwargs: object) -> None:
                module.pipeline_calls.append(kwargs)
                self.kwargs = kwargs

            def __call__(
                self,
                text: str,
                *,
                voice: str | None = None,
                speed: float | None = None,
            ):
                module.synth_calls.append((text, voice, speed))
                if module.synth_error is not None:
                    raise module.synth_error
                for chunk in module.chunks:
                    yield _FakeResult(chunk)

        self.module = types.ModuleType("kokoro")
        self.module.KModel = FakeKModel
        self.module.KPipeline = FakeKPipeline


class _FakeWinsound:
    SND_MEMORY = 1
    SND_NODEFAULT = 2

    def __init__(self) -> None:
        self.calls: list[tuple[bytes, int]] = []
        self.error: BaseException | None = None

    def PlaySound(self, data: bytes, flags: int) -> None:
        if self.error is not None:
            raise self.error
        self.calls.append((data, flags))


@pytest.fixture
def kokoro_runtime(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> tuple[_FakeKokoroModule, _FakeWinsound, Path]:
    fake_kokoro = _FakeKokoroModule()
    fake_sound = _FakeWinsound()
    model_dir = _model_dir(tmp_path)
    monkeypatch.setitem(sys.modules, "kokoro", fake_kokoro.module)
    monkeypatch.setitem(sys.modules, "winsound", fake_sound)
    monkeypatch.delenv("JARVIS_COMPANION_TTS_ENGINE", raising=False)
    monkeypatch.delenv("JARVIS_COMPANION_TTS_MODEL_PATH", raising=False)
    monkeypatch.delenv("JARVIS_COMPANION_TTS_VOICE", raising=False)
    monkeypatch.delenv("JARVIS_COMPANION_TTS_RATE", raising=False)
    return fake_kokoro, fake_sound, model_dir


def test_kokoro_config_loads_and_profiles_default_to_sapi(
    tmp_path: Path,
) -> None:
    root = Path(__file__).resolve().parents[1]
    base = load_companion_config(root / "config" / "jarvis.toml")
    bonsai = load_companion_config(root / "config" / "jarvis.bonsai.toml")
    assert base == bonsai
    assert base.tts_engine == "sapi"
    assert base.tts_model_path == ""
    assert base.to_dict()["tts_engine"] == "sapi"
    assert base.to_dict()["tts_model_path"] == ""

    path = tmp_path / "kokoro.toml"
    path.write_text(
        "[companion]\n"
        "tts_engine = ' KOKORO '\n"
        "tts_model_path = ' C:/models/kokoro '\n"
        "tts_voice = ' af_heart '\n",
        encoding="utf-8",
    )
    config = load_companion_config(path)
    assert config.tts_engine == "kokoro"
    assert config.tts_model_path == "C:/models/kokoro"
    assert config.tts_voice == "af_heart"

    bad_engine = tmp_path / "bad-engine.toml"
    bad_engine.write_text(
        "[companion]\ntts_engine = 'espeak'\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="tts_engine"):
        load_companion_config(bad_engine)

    bad_model = tmp_path / "bad-model.toml"
    bad_model.write_text(
        "[companion]\ntts_model_path = 42\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="tts_model_path"):
        load_companion_config(bad_model)

    with pytest.raises(ValueError, match="tts_engine"):
        CompanionConfig(tts_engine="espeak")
    with pytest.raises(ValueError, match="tts_model_path"):
        CompanionConfig(tts_model_path=42)  # type: ignore[arg-type]


def test_disabled_voice_does_not_load_kokoro(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setitem(sys.modules, "kokoro", None)
    disabled = LocalVoice(
        CompanionConfig(
            enabled=True,
            voice=False,
            tts_engine="kokoro",
            tts_model_path=str(tmp_path / "missing"),
        )
    )
    with pytest.raises(VoiceError, match="disabled"):
        disabled.speak("hello")


def test_kokoro_validates_local_model_and_voice(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.delenv("JARVIS_COMPANION_TTS_MODEL_PATH", raising=False)
    monkeypatch.delenv("JARVIS_COMPANION_TTS_VOICE", raising=False)
    base = dict(enabled=True, voice=True, tts_engine="kokoro")
    with pytest.raises(VoiceError, match="not configured"):
        LocalVoice(CompanionConfig(**base)).speak("hello")
    with pytest.raises(VoiceError, match="not found"):
        LocalVoice(
            CompanionConfig(
                **base,
                tts_model_path=str(tmp_path / "missing"),
            )
        ).speak("hello")

    model_dir = _model_dir(tmp_path)
    (model_dir / "kokoro-v1_0.pth").unlink()
    with pytest.raises(VoiceError, match="missing kokoro-v1_0.pth"):
        LocalVoice(
            CompanionConfig(**base, tts_model_path=str(model_dir))
        ).speak("hello")
    (model_dir / "kokoro-v1_0.pth").write_text("weights", encoding="utf-8")
    with pytest.raises(VoiceError, match="missing voices"):
        shutil.rmtree(model_dir / "voices")
        LocalVoice(
            CompanionConfig(**base, tts_model_path=str(model_dir))
        ).speak("hello")

    model_dir = _model_dir(tmp_path / "second")
    config = CompanionConfig(
        **base,
        tts_model_path=str(model_dir),
        tts_voice="../escape",
    )
    with pytest.raises(VoiceError, match="voice id is invalid"):
        LocalVoice(config).speak("hello")
    config = CompanionConfig(
        **base,
        tts_model_path=str(model_dir),
        tts_voice="am_michael",
    )
    with pytest.raises(VoiceError, match="voice is not installed"):
        LocalVoice(config).speak("hello")


def test_kokoro_synthesizes_and_plays_in_memory(
    monkeypatch: pytest.MonkeyPatch,
    kokoro_runtime: tuple[_FakeKokoroModule, _FakeWinsound, Path],
) -> None:
    np = pytest.importorskip("numpy")
    fake_kokoro, fake_sound, model_dir = kokoro_runtime
    config = CompanionConfig(
        enabled=True,
        voice=True,
        tts_engine="kokoro",
        tts_model_path=str(model_dir),
    )
    token = "Authorization: Bearer abcdefghijklmnopqrstuvwxyz"
    voice = LocalVoice(config)
    voice.speak(f"Hello {token} " + ("x" * 10_000))

    assert len(fake_kokoro.model_calls) == 1
    model_call = fake_kokoro.model_calls[0]
    assert model_call["repo_id"] == str(model_dir.resolve())
    assert model_call["config"] == str(model_dir / "config.json")
    assert model_call["model"] == str(model_dir / "kokoro-v1_0.pth")
    assert len(fake_kokoro.pipeline_calls) == 1
    pipeline_call = fake_kokoro.pipeline_calls[0]
    assert pipeline_call["lang_code"] == "a"
    assert pipeline_call["repo_id"] == str(model_dir.resolve())
    assert pipeline_call["device"] == "cpu"
    assert pipeline_call["model"].kwargs["model"] == str(
        model_dir / "kokoro-v1_0.pth"
    )

    assert len(fake_kokoro.synth_calls) == 1
    text, voice_path, speed = fake_kokoro.synth_calls[0]
    assert "abcdefghijklmnopqrstuvwxyz" not in text
    assert len(text) <= 2000
    assert voice_path == str(model_dir / "voices" / "af_heart.pt")
    assert speed == 1.0

    assert len(fake_sound.calls) == 1
    wav_bytes, flags = fake_sound.calls[0]
    assert flags == fake_sound.SND_MEMORY | fake_sound.SND_NODEFAULT
    with wave.open(io.BytesIO(wav_bytes), "rb") as wav_file:
        assert wav_file.getnchannels() == 1
        assert wav_file.getsampwidth() == 2
        assert wav_file.getframerate() == 24_000
        assert wav_file.getnframes() == 3
        samples = np.frombuffer(
            wav_file.readframes(3), dtype="<i2"
        ).astype(float)
    assert samples.tolist() == [
        round(0.25 * 32767),
        round(-0.25 * 32767),
        round(0.5 * 32767),
    ]

    voice.speak("Second message")
    assert len(fake_kokoro.model_calls) == 1
    assert len(fake_kokoro.pipeline_calls) == 1
    assert len(fake_kokoro.synth_calls) == 2
    assert len(fake_sound.calls) == 2


def test_kokoro_env_overrides_engine_model_and_voice(
    monkeypatch: pytest.MonkeyPatch,
    kokoro_runtime: tuple[_FakeKokoroModule, _FakeWinsound, Path],
) -> None:
    fake_kokoro, fake_sound, model_dir = kokoro_runtime
    (model_dir / "voices" / "custom.pt").write_text(
        "voice", encoding="utf-8"
    )
    monkeypatch.setenv("JARVIS_COMPANION_TTS_ENGINE", "kokoro")
    monkeypatch.setenv("JARVIS_COMPANION_TTS_MODEL_PATH", str(model_dir))
    monkeypatch.setenv("JARVIS_COMPANION_TTS_VOICE", "custom")
    config = CompanionConfig(enabled=True, voice=True, tts_engine="sapi")
    LocalVoice(config).speak("Override")
    assert fake_kokoro.synth_calls[0][1] == str(
        model_dir / "voices" / "custom.pt"
    )
    assert len(fake_sound.calls) == 1

    monkeypatch.setenv("JARVIS_COMPANION_TTS_ENGINE", "unknown")
    with pytest.raises(VoiceError, match="tts engine"):
        LocalVoice(config).speak("Bad engine")


def test_kokoro_errors_are_typed_and_redacted(
    monkeypatch: pytest.MonkeyPatch,
    kokoro_runtime: tuple[_FakeKokoroModule, _FakeWinsound, Path],
    tmp_path: Path,
) -> None:
    fake_kokoro, fake_sound, model_dir = kokoro_runtime
    config = CompanionConfig(
        enabled=True,
        voice=True,
        tts_engine="kokoro",
        tts_model_path=str(model_dir),
    )

    fake_kokoro.chunks = [None]
    with pytest.raises(VoiceError, match="no audio"):
        LocalVoice(config).speak("empty")

    fake_kokoro.chunks = [_FakeTensor([0.1])]
    fake_kokoro.synth_error = RuntimeError(
        "Authorization: Bearer secretvalue12345"
    )
    with pytest.raises(VoiceError) as synth_error:
        LocalVoice(config).speak("error")
    assert "secretvalue12345" not in str(synth_error.value)

    fake_kokoro.synth_error = None
    fake_sound.error = RuntimeError("Bearer othersecret12345")
    with pytest.raises(VoiceError) as playback_error:
        LocalVoice(config).speak("error")
    assert "othersecret12345" not in str(playback_error.value)

    fake_sound.error = None
    monkeypatch.setitem(sys.modules, "kokoro", None)
    with pytest.raises(VoiceError, match="unavailable"):
        LocalVoice(config).speak("missing package")

    model_dir2 = _model_dir(tmp_path / "loaderr")
    fake_module = _FakeKokoroModule()
    fake_module.module.KModel = lambda **kwargs: (_ for _ in ()).throw(
        RuntimeError("Bearer loadsecret12345")
    )
    monkeypatch.setitem(sys.modules, "kokoro", fake_module.module)
    config2 = CompanionConfig(
        enabled=True,
        voice=True,
        tts_engine="kokoro",
        tts_model_path=str(model_dir2),
    )
    with pytest.raises(VoiceError) as load_error:
        LocalVoice(config2).speak("load error")
    assert "loadsecret12345" not in str(load_error.value)


def test_kokoro_cli_speak_uses_configured_engine(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    kokoro_runtime: tuple[_FakeKokoroModule, _FakeWinsound, Path],
    tmp_path: Path,
) -> None:
    fake_kokoro, fake_sound, model_dir = kokoro_runtime
    config_path = tmp_path / "jarvis.toml"
    config_path.write_text(
        "[companion]\n"
        "enabled = true\n"
        "voice = true\n"
        "tts_engine = 'kokoro'\n"
        f"tts_model_path = '{model_dir.as_posix()}'\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(config_path))

    assert cli.main(["companion", "speak", "Hello", "there"]) == 0
    assert "Spoke local companion message." in capsys.readouterr().out
    assert len(fake_kokoro.synth_calls) == 1
    assert fake_kokoro.synth_calls[0][0] == "Hello there"
    assert len(fake_sound.calls) == 1

    fake_kokoro.synth_error = RuntimeError(
        "Authorization: Bearer clisecret12345"
    )
    assert cli.main(["companion", "speak", "Fail"]) == 1
    captured = capsys.readouterr()
    assert "clisecret12345" not in captured.err
    assert "Kokoro speech synthesis failed" in captured.err
