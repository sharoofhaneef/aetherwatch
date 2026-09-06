"""AETHERWATCH — global signal monitor.

Collects world events from public feeds, persists them, derives baselines and
short-horizon forecasts, and publishes an atomic JSON snapshot for downstream
consumers (the sentinel layer).
"""

__version__ = "0.1.0"
CALLSIGN = "AETHERWATCH"
SNAPSHOT_SCHEMA_VERSION = 4   # 2: `escalation`; 3: `briefing`; 4: `known_at` + `replay`
