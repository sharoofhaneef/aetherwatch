"""Baked HTML dashboard. No server, no extra process — the poller writes the file."""

from .render import bake, DASHBOARD_NAME

__all__ = ["bake", "DASHBOARD_NAME"]
