"""Feature-gated offline local text-to-speech through Windows SAPI."""

from __future__ import annotations

import math
import os
import subprocess
from dataclasses import dataclass
from typing import Callable

from jarvis_ext.companion.config import CompanionConfig
from jarvis_ext.security.redaction import redact_text

MAX_SPEAK_CHARS = 2_000
DEFAULT_TIMEOUT_SECONDS = 30.0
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


__all__ = [
    "DEFAULT_TIMEOUT_SECONDS",
    "LocalVoice",
    "MAX_SPEAK_CHARS",
    "VoiceError",
]
