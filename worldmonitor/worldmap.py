"""Coarse ASCII world map.

Land is approximated by boxes rather than a coastline dataset — this is a
display device for plotting event positions, not cartography. Rendering is
equirectangular: column = f(lon), row = f(lat).
"""

from __future__ import annotations

# (lat_south, lat_north, lon_west, lon_east) blocks of land.
_LAND: tuple[tuple[float, float, float, float], ...] = (
    # North America
    (60, 72, -168, -60), (48, 60, -140, -55), (30, 49, -125, -70),
    (25, 31, -115, -80), (14, 25, -106, -87), (8, 15, -84, -78),
    (60, 84, -60, -20),                                    # Greenland
    # South America
    (0, 12, -80, -60), (-20, 0, -78, -35), (-35, -20, -72, -40),
    (-55, -35, -74, -55),
    # Europe
    (50, 60, -10, 30), (40, 50, -9, 40), (60, 71, 5, 60), (36, 40, -9, 28),
    # Africa
    (18, 33, -16, 33), (5, 18, -17, 45), (-15, 5, 9, 42), (-35, -15, 12, 40),
    # Middle East / Asia
    (12, 30, 35, 60), (30, 45, 26, 60), (35, 55, 45, 90), (55, 72, 30, 180),
    (20, 35, 60, 90), (8, 20, 72, 88), (20, 42, 90, 122), (28, 45, 100, 135),
    (0, 20, 92, 110), (-10, 8, 95, 140), (30, 45, 128, 146),
    # Oceania
    (-38, -12, 113, 153), (-47, -34, 166, 179),
    # Antarctica
    (-84, -72, -180, 180),
)


def is_land(lat: float, lon: float) -> bool:
    return any(a <= lat <= b and c <= lon <= d for a, b, c, d in _LAND)


def project(lat: float, lon: float, width: int, height: int) -> tuple[int, int]:
    col = int((lon + 180.0) / 360.0 * (width - 1))
    row = int((90.0 - lat) / 180.0 * (height - 1))
    return max(0, min(width - 1, col)), max(0, min(height - 1, row))


def base_grid(width: int = 78, height: int = 22) -> list[list[str]]:
    grid = [[" "] * width for _ in range(height)]
    for r in range(height):
        lat = 90.0 - (r / max(1, height - 1)) * 180.0
        for c in range(width):
            lon = -180.0 + (c / max(1, width - 1)) * 360.0
            grid[r][c] = "·" if is_land(lat, lon) else " "
    return grid
