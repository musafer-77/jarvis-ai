"""Feature-gated offline local speech-to-text through Windows SAPI."""

from __future__ import annotations

import math
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from jarvis_ext.companion.config import (
    CompanionConfig,
    MAX_STT_TIMEOUT_SECONDS,
)
from jarvis_ext.security.redaction import redact_text

MAX_WAV_BYTES = 20_000_000
MAX_TRANSCRIPT_CHARS = 4_000
DEFAULT_TIMEOUT_SECONDS = 30.0
_LANGUAGE_PATTERN = re.compile(r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})?$")
_SAPI_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$mode = $env:JARVIS_COMPANION_STT_MODE
$cultureName = $env:JARVIS_COMPANION_STT_LANGUAGE
$recognizers = [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers()
$info = $null
if ($cultureName) {
    $info = $recognizers |
        Where-Object { $_.Culture.Name -ieq $cultureName } |
        Select-Object -First 1
    if (-not $info) {
        [Console]::Error.WriteLine('configured SAPI recognizer culture is not installed')
        exit 2
    }
} else {
    $info = $recognizers |
        Where-Object { $_.Culture.Name -ieq 'en-US' } |
        Select-Object -First 1
    if (-not $info) {
        $info = $recognizers | Select-Object -First 1
    }
    if (-not $info) {
        [Console]::Error.WriteLine('no SAPI speech recognizer is installed')
        exit 2
    }
}
$engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine($info)
try {
    $engine.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
    if ($mode -eq 'file') {
        $audioPath = $env:JARVIS_COMPANION_STT_WAV
        if (-not $audioPath -or -not (Test-Path -LiteralPath $audioPath -PathType Leaf)) {
            [Console]::Error.WriteLine('audio file was not found')
            exit 4
        }
        $stream = [System.IO.File]::OpenRead($audioPath)
        try {
            $engine.SetInputToWaveStream($stream)
            $pieces = New-Object System.Collections.Generic.List[string]
            while ($true) {
                try {
                    $result = $engine.Recognize()
                } catch {
                    if ($pieces.Count -gt 0) {
                        break
                    }
                    throw
                }
                if ($null -eq $result) {
                    break
                }
                $pieces.Add($result.Text)
            }
            [Console]::Out.Write(($pieces -join ' '))
        } finally {
            $stream.Dispose()
        }
    } elseif ($mode -eq 'mic') {
        $engine.SetInputToDefaultAudioDevice()
        $engine.InitialSilenceTimeout = [TimeSpan]::FromSeconds(5)
        $engine.BabbleTimeout = [TimeSpan]::FromSeconds(10)
        $engine.EndSilenceTimeout = [TimeSpan]::FromMilliseconds(800)
        $result = $engine.Recognize()
        if ($null -ne $result) {
            [Console]::Out.Write($result.Text)
        }
    } else {
        [Console]::Error.WriteLine('invalid speech input mode')
        exit 5
    }
} catch {
    [Console]::Error.WriteLine('speech recognition failed: ' + $_.Exception.Message)
    exit 6
} finally {
    $engine.Dispose()
}
""".strip()


class SpeechToTextError(RuntimeError):
    """Local companion speech recognition failed or is disabled."""


@dataclass(frozen=True, slots=True)
class LocalSpeechToText:
    config: CompanionConfig
    runner: Callable[..., subprocess.CompletedProcess[bytes]] | None = None
    timeout_seconds: float | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.config, CompanionConfig):
            raise ValueError("local speech-to-text requires CompanionConfig.")
        if self.timeout_seconds is not None and (
            isinstance(self.timeout_seconds, bool)
            or not isinstance(self.timeout_seconds, (int, float))
            or not math.isfinite(self.timeout_seconds)
            or self.timeout_seconds <= 0
            or self.timeout_seconds > MAX_STT_TIMEOUT_SECONDS
        ):
            raise ValueError(
                "speech-to-text timeout must be a positive number up to "
                f"{int(MAX_STT_TIMEOUT_SECONDS)}."
            )

    def transcribe_file(self, wav_path: str | Path) -> str:
        self._require_enabled()
        if not isinstance(wav_path, (str, Path)):
            raise TypeError("audio path must be a string or Path.")
        path = Path(wav_path).expanduser()
        if not path.is_file():
            raise SpeechToTextError("audio file was not found.")
        if path.suffix.lower() != ".wav":
            raise SpeechToTextError("audio file must be a .wav file.")
        try:
            size = path.stat().st_size
        except OSError as exc:
            raise SpeechToTextError("audio file could not be read.") from exc
        if size <= 0:
            raise SpeechToTextError("audio file is empty.")
        if size > MAX_WAV_BYTES:
            raise SpeechToTextError("audio file is too large.")
        return self._run("file", path.resolve())

    def listen(self) -> str:
        self._require_enabled()
        return self._run("mic", None)

    def _require_enabled(self) -> None:
        if not self.config.enabled or not self.config.stt:
            raise SpeechToTextError("companion speech-to-text is disabled.")

    def _run(self, mode: str, wav: Path | None) -> str:
        timeout = self._effective_timeout()
        language = (
            os.environ.get("JARVIS_COMPANION_STT_LANGUAGE", "").strip()
            or self.config.stt_language
        )
        if language and not _LANGUAGE_PATTERN.match(language):
            raise SpeechToTextError(
                "speech-to-text language must look like en-US or en."
            )
        args = [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            _SAPI_SCRIPT,
        ]
        env = os.environ.copy()
        env["JARVIS_COMPANION_STT_MODE"] = mode
        env["JARVIS_COMPANION_STT_LANGUAGE"] = language
        if wav is not None:
            env["JARVIS_COMPANION_STT_WAV"] = str(wav)
        kwargs: dict[str, object] = {
            "input": b"",
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "timeout": timeout,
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
            raise SpeechToTextError(
                "local speech recognition timed out."
            ) from exc
        except OSError as exc:
            raise SpeechToTextError(
                "local speech recognition could not start."
            ) from exc
        if result.returncode != 0:
            stderr = result.stderr or b""
            if isinstance(stderr, bytes):
                error_text = stderr.decode("utf-8", errors="replace")
            else:
                error_text = str(stderr)
            clean_error = redact_text(error_text, limit=240)
            detail = f": {clean_error}" if clean_error else ""
            raise SpeechToTextError(
                f"local speech recognition failed{detail}"
            )
        stdout = result.stdout or b""
        if isinstance(stdout, bytes):
            raw_text = stdout.decode("utf-8", errors="replace")
        else:
            raw_text = str(stdout)
        transcript = redact_text(raw_text, limit=MAX_TRANSCRIPT_CHARS)
        if not transcript:
            raise SpeechToTextError("no speech was recognized.")
        return transcript

    def _effective_timeout(self) -> float:
        base = (
            float(self.timeout_seconds)
            if self.timeout_seconds is not None
            else float(self.config.stt_timeout_seconds)
        )
        override = os.environ.get("JARVIS_COMPANION_STT_TIMEOUT", "").strip()
        if not override:
            return base
        try:
            value = float(override)
        except ValueError as exc:
            raise SpeechToTextError(
                "speech-to-text timeout must be a positive number up to "
                f"{int(MAX_STT_TIMEOUT_SECONDS)}."
            ) from exc
        if (
            not math.isfinite(value)
            or value <= 0
            or value > MAX_STT_TIMEOUT_SECONDS
        ):
            raise SpeechToTextError(
                "speech-to-text timeout must be a positive number up to "
                f"{int(MAX_STT_TIMEOUT_SECONDS)}."
            )
        return value


__all__ = [
    "DEFAULT_TIMEOUT_SECONDS",
    "LocalSpeechToText",
    "MAX_TRANSCRIPT_CHARS",
    "MAX_WAV_BYTES",
    "SpeechToTextError",
]
