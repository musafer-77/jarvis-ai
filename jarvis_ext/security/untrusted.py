"""Bounded, labeled external text for prompt-safe context blocks."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

from jarvis_ext.security.redaction import redact_text

DEFAULT_UNTRUSTED_LIMIT = 2000
MIN_UNTRUSTED_LIMIT = 64
MAX_UNTRUSTED_LIMIT = 8000

_LABEL_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9 _-]{0,63}\Z")
_MAX_SOURCE_LENGTH = 240


@dataclass(frozen=True, kw_only=True)
class UntrustedText:
    """Redacted external text rendered inside explicit advisory boundaries."""

    text: str
    label: str
    source: str | None = None
    limit: int = DEFAULT_UNTRUSTED_LIMIT

    def __post_init__(self) -> None:
        if not isinstance(self.text, str):
            raise TypeError("untrusted text expects a string.")
        if not self.text.strip():
            raise ValueError("untrusted text must not be empty.")
        if not isinstance(self.label, str):
            raise TypeError("untrusted label expects a string.")
        normalized_label = self.label.strip()
        if not _LABEL_PATTERN.fullmatch(normalized_label):
            raise ValueError(
                "untrusted label must start with a letter and contain only "
                "letters, digits, spaces, underscores, or hyphens (max 64)."
            )
        if self.source is not None and not isinstance(self.source, str):
            raise TypeError("untrusted source expects a string or None.")
        if (
            isinstance(self.limit, bool)
            or not isinstance(self.limit, int)
            or not MIN_UNTRUSTED_LIMIT <= self.limit <= MAX_UNTRUSTED_LIMIT
        ):
            raise ValueError(
                f"untrusted limit must be between {MIN_UNTRUSTED_LIMIT} and "
                f"{MAX_UNTRUSTED_LIMIT}."
            )

        normalized_source = None
        if self.source is not None:
            normalized_source = redact_text(
                self.source,
                limit=_MAX_SOURCE_LENGTH,
            )
            normalized_source = normalized_source or None

        object.__setattr__(self, "label", normalized_label)
        object.__setattr__(
            self,
            "text",
            redact_text(self.text, limit=self.limit),
        )
        object.__setattr__(self, "source", normalized_source)

    def render(self) -> str:
        """Render the labeled block with escaped content and attributes."""
        attributes = f'label="{html.escape(self.label, quote=True)}"'
        if self.source is not None:
            attributes += f' source="{html.escape(self.source, quote=True)}"'
        body = html.escape(self.text, quote=True)
        return f"<untrusted {attributes}>\n{body}\n</untrusted>"


def wrap_untrusted(
    value: str,
    *,
    label: str,
    source: str | None = None,
    limit: int = DEFAULT_UNTRUSTED_LIMIT,
) -> str:
    """Redact, bound, and label external text for prompt context."""
    return UntrustedText(
        text=value,
        label=label,
        source=source,
        limit=limit,
    ).render()


__all__ = [
    "DEFAULT_UNTRUSTED_LIMIT",
    "MAX_UNTRUSTED_LIMIT",
    "MIN_UNTRUSTED_LIMIT",
    "UntrustedText",
    "wrap_untrusted",
]
