"""JARVIS extension package layered on top of OpenJarvis."""

from __future__ import annotations

import sys
from pathlib import Path

# Allow running from a source checkout without installing OpenJarvis.
_src = Path(__file__).resolve().parent.parent / "openjarvis" / "src"
if _src.is_dir() and str(_src) not in sys.path:
    sys.path.insert(0, str(_src))

from . import agents, tools  # noqa: E402,F401

__all__ = ["agents", "tools"]
