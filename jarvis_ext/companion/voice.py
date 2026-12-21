"""Feature-gated offline local text-to-speech through SAPI or Kokoro."""

from __future__ import annotations

import io
import math
import os
import re
import subprocess
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from jarvis_ext.companion.config import CompanionConfig, TTS_ENGINES
from jarvis_ext.security.redaction import redact_text

MAX_SPEAK_CHARS = 2_000
DEFAULT_TIMEOUT_SECONDS = 30.0
KOKORO_SAMPLE_RATE = 24_000
DEFAULT_KOKORO_VOICE = "af_heart"
_KOKORO_VOICE_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_]*$")
_SAPI_SCRIPT = r"""
Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $voiceName = $env:JARVIS_COMPANION_TTS_VOICE
    if ($voiceName) {
        $voices = @(
            $synth.GetInstalledVoices() |
                Where-Object { $_.Enabled } |
                ForEach-Object { $_.VoiceInfo.Name }
        )
        if ($voices -notcontains $voiceName) {
            [Console]::Error.WriteLine('configured SAPI voice is not installed')
            exit 2
        }
        $synth.SelectVoice($voiceName)
    }
    $rateText = $env:JARVIS_COMPANION_TTS_RATE
    if ($rateText) {
        $synth.Rate = [int]$rateText
    }
    $reader = New-Object System.IO.StreamReader(
        [Console]::OpenStandardInput(),
        [System.Text.Encoding]::UTF8
    )
    try {
        $text = $reader.ReadToEnd()
    } finally {
        $reader.Dispose()
    }
    if ([string]::IsNullOrWhiteSpace($text)) {
        [Console]::Error.WriteLine('text to speak is empty')
        exit 3
    }
    $synth.Speak($text)
} finally {
    $synth.Dispose()
}
""".strip()


class VoiceError(RuntimeError):
    """Local companion speech synthesis failed or is disabled."""


@dataclass(frozen=True, slots=True)
class LocalVoice:
    config: CompanionConfig
    runner: Callable[..., subprocess.CompletedProcess[bytes]] | None = None
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    _kokoro_runtime: tuple[str, object] | None = field(
        default=None,
        init=False,
        repr=False,
        compare=False,
    )

    def __post_init__(self) -> None:
        if not isinstance(self.config, CompanionConfig):
            raise ValueError("local voice requires CompanionConfig.")
        if (
            isinstance(self.timeout_seconds, bool)
            or not isinstance(self.timeout_seconds, (int, float))
            or not math.isfinite(self.timeout_seconds)
            or self.timeout_seconds <= 0
        ):
            raise ValueError("voice timeout must be a positive number.")

    def speak(self, text: str) -> None:
        if not self.config.enabled or not self.config.voice:
            raise VoiceError("companion voice is disabled.")
        if not isinstance(text, str):
            raise TypeError("text to speak must be a string.")
        cleaned = redact_text(text, limit=MAX_SPEAK_CHARS).strip()
        if not cleaned:
            raise VoiceError("text to speak must not be empty.")
        engine = (
            os.environ.get("JARVIS_COMPANION_TTS_ENGINE", "").strip().lower()
            or self.config.tts_engine
        )
        if engine not in TTS_ENGINES:
            raise VoiceError("tts engine must be 'sapi' or 'kokoro'.")
        if engine == "sapi":
            self._speak_sapi(cleaned)
            return
        self._speak_kokoro(cleaned)

    def _speak_sapi(self, cleaned: str) -> None:
        args = [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            _SAPI_SCRIPT,
        ]
        env = os.environ.copy()
        voice = (
            os.environ.get("JARVIS_COMPANION_TTS_VOICE", "").strip()
            or self.config.tts_voice
        )
        rate_text = os.environ.get("JARVIS_COMPANION_TTS_RATE", "").strip()
        if rate_text:
            try:
                rate = int(rate_text)
            except ValueError as exc:
                raise VoiceError(
                    "local speech rate must be an integer between -10 and 10."
                ) from exc
            if not -10 <= rate <= 10:
                raise VoiceError(
                    "local speech rate must be an integer between -10 and 10."
                )
        else:
            rate = self.config.tts_rate
        env["JARVIS_COMPANION_TTS_VOICE"] = voice
        env["JARVIS_COMPANION_TTS_RATE"] = str(rate)
        kwargs: dict[str, object] = {
            "input": cleaned.encode("utf-8"),
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "timeout": float(self.timeout_seconds),
            "env": env,
        }
        if os.name == "nt":
            kwargs["creationflags"] = getattr(
                subprocess,
                "CREATE_NO_WINDOW",
                0,
            )
        runner = self.runner or subprocess.run
        try:
            result = runner(args, **kwargs)
        except subprocess.TimeoutExpired as exc:
            raise VoiceError(
                "local speech synthesis timed out."
            ) from exc
        except OSError as exc:
            raise VoiceError(
                "local speech synthesis could not start."
            ) from exc
        if result.returncode != 0:
            stderr = result.stderr or b""
            if isinstance(stderr, bytes):
                error_text = stderr.decode("utf-8", errors="replace")
            else:
                error_text = str(stderr)
            clean_error = redact_text(error_text, limit=240)
            detail = f": {clean_error}" if clean_error else ""
            raise VoiceError(f"local speech synthesis failed{detail}")

    def _speak_kokoro(self, cleaned: str) -> None:
        model_dir = _resolve_kokoro_model_dir(self.config)
        voice_path = _resolve_kokoro_voice_path(model_dir, self.config)
        pipeline = self._kokoro_pipeline(model_dir)
        chunks: list[object] = []
        try:
            for result in pipeline(
                cleaned,
                voice=str(voice_path),
                speed=1.0,
            ):
                audio = getattr(result, "audio", None)
                if audio is not None:
                    chunks.append(audio)
        except Exception as exc:
            raise VoiceError(
                "Kokoro speech synthesis failed: "
                f"{redact_text(str(exc), limit=240)}"
            ) from exc
        if not chunks:
            raise VoiceError("Kokoro speech synthesis returned no audio.")
        _play_wav_bytes(_kokoro_wav_bytes(chunks))

    def _kokoro_pipeline(self, model_dir: Path) -> object:
        key = str(model_dir)
        cached = self._kokoro_runtime
        if cached is not None and cached[0] == key:
            return cached[1]
        try:
            from kokoro import KModel, KPipeline
        except ImportError as exc:
            raise VoiceError(
                "Kokoro speech engine is unavailable; install the kokoro package."
            ) from exc
        try:
            model = KModel(
                repo_id=str(model_dir),
                config=str(model_dir / "config.json"),
                model=str(model_dir / "kokoro-v1_0.pth"),
            )
            pipeline = KPipeline(
                lang_code="a",
                repo_id=str(model_dir),
                model=model,
                device="cpu",
            )
        except Exception as exc:
            raise VoiceError(
                "Kokoro speech engine could not load: "
                f"{redact_text(str(exc), limit=240)}"
            ) from exc
        object.__setattr__(self, "_kokoro_runtime", (key, pipeline))
        return pipeline


def _resolve_kokoro_model_dir(config: CompanionConfig) -> Path:
    raw = (
        os.environ.get("JARVIS_COMPANION_TTS_MODEL_PATH", "").strip()
        or config.tts_model_path.strip()
    )
    if not raw:
        raise VoiceError("Kokoro TTS model path is not configured.")
    try:
        model_dir = Path(raw).expanduser()
    except (OSError, RuntimeError) as exc:
        raise VoiceError("Kokoro TTS model path is invalid.") from exc
    if not model_dir.is_dir():
        raise VoiceError("Kokoro TTS model directory was not found.")
    for name in ("config.json", "kokoro-v1_0.pth"):
        if not (model_dir / name).is_file():
            raise VoiceError(
                f"Kokoro TTS model directory is missing {name}."
            )
    if not (model_dir / "voices").is_dir():
        raise VoiceError("Kokoro TTS model directory is missing voices.")
    try:
        return model_dir.resolve()
    except OSError as exc:
        raise VoiceError("Kokoro TTS model path is invalid.") from exc


def _resolve_kokoro_voice_path(
    model_dir: Path,
    config: CompanionConfig,
) -> Path:
    voice = (
        os.environ.get("JARVIS_COMPANION_TTS_VOICE", "").strip()
        or config.tts_voice.strip()
        or DEFAULT_KOKORO_VOICE
    )
    if not _KOKORO_VOICE_PATTERN.match(voice):
        raise VoiceError("Kokoro voice id is invalid.")
    path = model_dir / "voices" / f"{voice}.pt"
    if not path.is_file():
        raise VoiceError("configured Kokoro voice is not installed.")
    return path


def _kokoro_wav_bytes(chunks: list[object]) -> bytes:
    try:
        import numpy as np
    except ImportError as exc:
        raise VoiceError(
            "Kokoro speech engine is unavailable; install numpy."
        ) from exc
    arrays: list[object] = []
    for chunk in chunks:
        value: object = chunk
        if hasattr(value, "detach"):
            value = value.detach()
        if hasattr(value, "cpu"):
            value = value.cpu()
        if hasattr(value, "numpy"):
            value = value.numpy()
        try:
            array = np.asarray(value, dtype=np.float32).reshape(-1)
        except (TypeError, ValueError) as exc:
            raise VoiceError(
                "Kokoro speech synthesis returned invalid audio."
            ) from exc
        if array.size:
            arrays.append(array)
    if not arrays:
        raise VoiceError("Kokoro speech synthesis returned no audio.")
    audio = np.concatenate(arrays)
    audio = np.nan_to_num(audio, nan=0.0, posinf=1.0, neginf=-1.0)
    pcm = np.rint(np.clip(audio, -1.0, 1.0) * 32767.0).astype("<i2")
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(KOKORO_SAMPLE_RATE)
        wav_file.writeframes(pcm.tobytes())
    return buffer.getvalue()


def _play_wav_bytes(wav_bytes: bytes) -> None:
    try:
        import winsound
    except ImportError as exc:
        raise VoiceError(
            "Kokoro speech playback requires Windows audio support."
        ) from exc
    flags = winsound.SND_MEMORY | getattr(winsound, "SND_NODEFAULT", 0)
    try:
        winsound.PlaySound(wav_bytes, flags)
    except Exception as exc:
        raise VoiceError(
            "Kokoro speech playback failed: "
            f"{redact_text(str(exc), limit=240)}"
        ) from exc


__all__ = [
    "DEFAULT_KOKORO_VOICE",
    "DEFAULT_TIMEOUT_SECONDS",
    "KOKORO_SAMPLE_RATE",
    "LocalVoice",
    "MAX_SPEAK_CHARS",
    "VoiceError",
]
