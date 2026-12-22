"""Distance and delivery ETA calculations (M2).

ETA = dish prep_minutes + distance-based travel time (Haversine formula).
"""

from __future__ import annotations

import math

EARTH_RADIUS_KM = 6371.0
MINUTES_PER_KM = 2.5
MIN_TRAVEL_MINUTES = 4


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute great-circle distance in kilometers between two coordinates."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.asin(min(1.0, math.sqrt(a)))
    return EARTH_RADIUS_KM * c


def compute_travel_minutes(distance_km: float) -> int:
    """Convert distance in km to scooter delivery travel minutes."""
    return max(MIN_TRAVEL_MINUTES, round(distance_km * MINUTES_PER_KM))


def compute_delivery_eta(prep_minutes: int, distance_km: float) -> int:
    """Compute total delivery ETA = prep_minutes + distance-based travel time."""
    return int(prep_minutes) + compute_travel_minutes(distance_km)
