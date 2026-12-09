"""Read-only local dashboard for JARVIS Gold."""

from __future__ import annotations

from jarvis_ext.ui.data import load_dashboard
from jarvis_ext.ui.render import render_dashboard
from jarvis_ext.ui.server import DashboardServer
from jarvis_ext.ui.types import (
    ActivityEntry,
    AlertOverview,
    DashboardData,
    DashboardError,
    TaskHealth,
)

__all__ = [
    "ActivityEntry",
    "AlertOverview",
    "DashboardData",
    "DashboardError",
    "DashboardServer",
    "TaskHealth",
    "load_dashboard",
    "render_dashboard",
]
