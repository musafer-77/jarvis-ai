"""JARVIS specialist agents registered on top of OpenJarvis."""

from __future__ import annotations

from jarvis_ext.agents.focused import (
    EventsAgent,
    FocusedSpecialistAgent,
    NewsAgent,
    RegimeAgent,
    RiskAgent,
    TechnicalAgent,
    UsdRatesAgent,
)
from jarvis_ext.agents.gold import GoldAgent
from jarvis_ext.agents.master import MasterAgent

__all__ = [
    "EventsAgent",
    "FocusedSpecialistAgent",
    "GoldAgent",
    "MasterAgent",
    "NewsAgent",
    "RegimeAgent",
    "RiskAgent",
    "TechnicalAgent",
    "UsdRatesAgent",
]
