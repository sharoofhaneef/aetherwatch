"""Runtime configuration. Paths follow the AetherSense layout conventions."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

_DATA_HOME = Path(os.environ.get("XDG_DATA_HOME", "~/.local/share")).expanduser()
_CONFIG_HOME = Path(os.environ.get("XDG_CONFIG_HOME", "~/.config")).expanduser()
_PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _default_data_dir() -> Path:
    """Where the store, snapshot and baked dashboard live.

    Order: explicit env override, then the project's own data/ directory when
    running from a checkout, then the XDG location for a system install.
    """
    override = os.environ.get("WORLDMONITOR_DATA")
    if override:
        return Path(override).expanduser()
    if (_PROJECT_ROOT / "pyproject.toml").exists():
        return _PROJECT_ROOT / "data"
    return _DATA_HOME / "worldmonitor"


@dataclass(frozen=True)
class Config:
    data_dir: Path = field(default_factory=_default_data_dir)
    config_dir: Path = _CONFIG_HOME / "worldmonitor"

    # Poll cadence, seconds. GDELT publishes every 15 min; polling faster than
    # that only burns bandwidth, so each collector carries its own interval.
    poll_interval_s: int = 60

    # Bucket width for all time-series analysis.
    bucket_minutes: int = 15

    # Trailing window used to build per-(region, category) baselines.
    baseline_hours: int = 48

    # A baseline needs at least this many populated buckets before the analyzer
    # will emit a forecast instead of "insufficient_history".
    min_buckets_for_forecast: int = 12

    # Retention for raw events.
    retention_days: int = 30

    archive_max_bytes: int = 20 * 1024 ** 3
    archive_days: int = 365
    sentinel_briefing_tokens: int = 1200
    cloud_models_enabled: bool = False

    enabled_collectors: tuple[str, ...] = (
        "gdelt",
        "usgs",
        "eonet",
        "swpc",
        "rss",
        "iss",
        "markets",
        "gdacs",
        "polymarket",
        "uk_ons",
        "uk_fuel",
        "uk_flood",
    )

    http_timeout_s: float = 20.0
    user_agent: str = "worldmonitor/0.1 (+local research monitor)"

    # Outlet list lives in sources.py, which also carries provenance metadata.

    collector_intervals_s: dict[str, int] = field(
        default_factory=lambda: {
            "gdelt": 900,
            "usgs": 300,
            "eonet": 1800,
            "swpc": 600,
            "rss": 900,
            # Display-only telemetry: sampled slowly and pruned early.
            "iss": 300,
            "markets": 300,
            "gdacs": 900,
            "polymarket": 600,
            "uk_ons": 86400,
            "uk_fuel": 86400,
            "uk_flood": 900,
        }
    )

    @property
    def db_path(self) -> Path:
        return self.data_dir / "events.db"

    @property
    def snapshot_path(self) -> Path:
        return self.data_dir / "snapshot.json"

    @property
    def digest_path(self) -> Path:
        """The snapshot reduced for an agent-sized reader. Derived from
        snapshot.json, never authoritative on its own."""
        return self.data_dir / "digest.json"

    @property
    def state_dir(self) -> Path:
        return self.data_dir / "state"

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.state_dir.mkdir(parents=True, exist_ok=True)


CONFIG = Config()
