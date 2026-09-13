"""AETHERWATCH — global signal monitor.

Collects world events from public feeds, persists them, derives baselines and
short-horizon forecasts, and publishes an atomic JSON snapshot for downstream
consumers (the sentinel layer).
"""

__version__ = "0.1.0"
CALLSIGN = "AETHERWATCH"
SNAPSHOT_SCHEMA_VERSION = 6   # 6 adds `uid` to map_points; 5 added bounded `case_briefing`
