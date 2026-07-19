"""
StadiumPulse AI — Crowd Density Simulation Engine
Simulates realistic matchday crowd patterns across stadium zones.
"""

import math
import random
import time
from dataclasses import dataclass, field
from typing import Optional

# --------------- Zone Definitions ---------------

ZONE_DEFS = [
    {"id": "north_stand", "name": "North Stand", "capacity": 12000, "adjacent": ["east_concourse", "west_concourse", "gate_plaza_a"]},
    {"id": "south_stand", "name": "South Stand", "capacity": 12000, "adjacent": ["east_concourse", "west_concourse", "gate_plaza_b"]},
    {"id": "east_concourse", "name": "East Concourse", "capacity": 8000, "adjacent": ["north_stand", "south_stand", "food_court_l1"]},
    {"id": "west_concourse", "name": "West Concourse", "capacity": 8000, "adjacent": ["north_stand", "south_stand", "food_court_l1"]},
    {"id": "gate_plaza_a", "name": "Gate Plaza A", "capacity": 6000, "adjacent": ["north_stand", "east_concourse", "west_concourse"]},
    {"id": "gate_plaza_b", "name": "Gate Plaza B", "capacity": 6000, "adjacent": ["south_stand", "east_concourse", "west_concourse"]},
    {"id": "food_court_l1", "name": "Food Court Level 1", "capacity": 4000, "adjacent": ["east_concourse", "west_concourse"]},
    {"id": "food_court_l2", "name": "Food Court Level 2", "capacity": 3000, "adjacent": ["east_concourse", "west_concourse"]},
]

THRESHOLD_WARNING = 75
THRESHOLD_CRITICAL = 85

# Match phases (in simulated minutes from gates open = 0)
# Gates open: T-180min, Kickoff: T=0, Halftime: T=45, Second half: T=60, Full time: T=90
GATES_OPEN = -180
KICKOFF = 0
HALFTIME_START = 45
HALFTIME_END = 60
FULL_TIME = 90
POST_MATCH_CLEAR = 120


@dataclass
class Zone:
    id: str
    name: str
    capacity: int
    adjacent: list[str]
    current_occupancy: int = 0
    trend: str = "stable"  # rising, falling, stable
    throughput: int = 0    # people per hour passing through
    _prev_occupancy: int = 0

    @property
    def density(self) -> float:
        return min(100.0, (self.current_occupancy / self.capacity) * 100) if self.capacity > 0 else 0.0

    @property
    def density_level(self) -> str:
        d = self.density
        if d < 50:
            return "low"
        elif d < 75:
            return "medium"
        elif d < 85:
            return "high"
        else:
            return "critical"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "capacity": self.capacity,
            "occupancy": self.current_occupancy,
            "density": round(self.density, 1),
            "density_level": self.density_level,
            "trend": self.trend,
            "throughput": self.throughput,
            "adjacent": self.adjacent,
        }


class CrowdSimulation:
    """Simulates realistic matchday crowd density across stadium zones."""

    def __init__(self, speed: float = 1.0):
        """
        Args:
            speed: Simulation speed multiplier (1.0 = real-time, 60.0 = 1 min per second)
        """
        self.zones: dict[str, Zone] = {}
        self.match_minute: float = GATES_OPEN  # Start at gates open
        self.speed = speed
        self.start_time = time.time()
        self.alerts: list[dict] = []
        self._last_tick = time.time()
        self._incident_log: list[dict] = []

        # Initialize zones
        for zdef in ZONE_DEFS:
            self.zones[zdef["id"]] = Zone(
                id=zdef["id"],
                name=zdef["name"],
                capacity=zdef["capacity"],
                adjacent=zdef["adjacent"],
            )

    def _arrival_curve(self, t: float) -> float:
        """Gaussian arrival curve peaking ~60min before kickoff."""
        # Peak at T-60 (gates opened at T-180)
        peak = -60
        sigma = 40
        return math.exp(-0.5 * ((t - peak) / sigma) ** 2)

    def _halftime_surge(self, t: float) -> float:
        """Surge in concourses/food courts during halftime."""
        if HALFTIME_START <= t <= HALFTIME_END:
            mid = (HALFTIME_START + HALFTIME_END) / 2
            sigma = 4
            return math.exp(-0.5 * ((t - mid) / sigma) ** 2)
        return 0.0

    def _exit_wave(self, t: float) -> float:
        """Post-match exit curve."""
        if t >= FULL_TIME:
            peak = FULL_TIME + 10
            sigma = 15
            return math.exp(-0.5 * ((t - peak) / sigma) ** 2)
        return 0.0

    def tick(self, dt_seconds: float = 3.0):
        """Advance simulation by dt_seconds of real time (scaled by speed)."""
        now = time.time()
        real_dt = now - self._last_tick
        self._last_tick = now

        sim_minutes = (real_dt * self.speed) / 60.0
        self.match_minute += sim_minutes

        t = self.match_minute

        for zone in self.zones.values():
            zone._prev_occupancy = zone.current_occupancy

            # Base arrival
            arrival_factor = self._arrival_curve(t)
            halftime_factor = self._halftime_surge(t)
            exit_factor = self._exit_wave(t)

            # Zone-specific behavior
            if zone.id in ("north_stand", "south_stand"):
                # Stands fill up pre-match, empty during halftime, refill, empty post-match
                base = zone.capacity * 0.85 * arrival_factor
                if HALFTIME_START <= t <= HALFTIME_END:
                    base *= 0.6  # Some leave for food
                if t >= FULL_TIME:
                    base *= max(0, 1.0 - exit_factor * 1.5)
                target = base

            elif zone.id in ("east_concourse", "west_concourse"):
                # Concourses have traffic flow — high before match, spike at halftime
                base = zone.capacity * 0.5 * arrival_factor
                base += zone.capacity * 0.8 * halftime_factor
                if t >= FULL_TIME:
                    base = zone.capacity * 0.7 * exit_factor
                target = base

            elif zone.id in ("gate_plaza_a", "gate_plaza_b"):
                # Gate plazas: high before match (entry), high after (exit)
                base = zone.capacity * 0.9 * arrival_factor
                if t >= FULL_TIME:
                    base = zone.capacity * 0.85 * exit_factor
                elif t >= KICKOFF:
                    base = zone.capacity * 0.1  # Low during match
                target = base

            elif zone.id in ("food_court_l1", "food_court_l2"):
                # Food courts: moderate pre-match, massive halftime spike
                base = zone.capacity * 0.3 * arrival_factor
                base += zone.capacity * 0.95 * halftime_factor
                if t >= FULL_TIME:
                    base *= 0.2
                target = base

            else:
                target = zone.capacity * 0.3

            # Add noise
            noise = random.gauss(0, zone.capacity * 0.03)
            target = max(0, min(zone.capacity, target + noise))

            # Smooth transition (don't jump instantly)
            alpha = min(1.0, sim_minutes / 2.0)
            zone.current_occupancy = int(zone.current_occupancy * (1 - alpha) + target * alpha)
            zone.current_occupancy = max(0, min(zone.capacity, zone.current_occupancy))

            # Update trend
            diff = zone.current_occupancy - zone._prev_occupancy
            if diff > zone.capacity * 0.01:
                zone.trend = "rising"
            elif diff < -zone.capacity * 0.01:
                zone.trend = "falling"
            else:
                zone.trend = "stable"

            # Throughput (simulated)
            zone.throughput = int(abs(diff) * (3600 / max(1, real_dt)) * 0.3 + random.randint(50, 200))

        # Check for alerts
        self._check_alerts()

    def _check_alerts(self):
        """Generate alerts for zones exceeding thresholds."""
        new_alerts = []
        for zone in self.zones.values():
            if zone.density >= THRESHOLD_CRITICAL:
                alert = {
                    "zone_id": zone.id,
                    "zone_name": zone.name,
                    "density": zone.density,
                    "level": "critical",
                    "trend": zone.trend,
                    "throughput": zone.throughput,
                    "match_minute": round(self.match_minute, 1),
                    "timestamp": time.time(),
                    "nearby_zones": ", ".join(
                        f"{self.zones[adj].name} ({self.zones[adj].density:.0f}%)"
                        for adj in zone.adjacent if adj in self.zones
                    ),
                }
                new_alerts.append(alert)
            elif zone.density >= THRESHOLD_WARNING:
                alert = {
                    "zone_id": zone.id,
                    "zone_name": zone.name,
                    "density": zone.density,
                    "level": "warning",
                    "trend": zone.trend,
                    "throughput": zone.throughput,
                    "match_minute": round(self.match_minute, 1),
                    "timestamp": time.time(),
                    "nearby_zones": ", ".join(
                        f"{self.zones[adj].name} ({self.zones[adj].density:.0f}%)"
                        for adj in zone.adjacent if adj in self.zones
                    ),
                }
                new_alerts.append(alert)

        self.alerts = new_alerts

    def get_state(self) -> dict:
        """Return the full simulation state."""
        # Determine match phase
        t = self.match_minute
        if t < KICKOFF:
            phase = "pre_match"
            phase_label = f"Pre-Match ({abs(t):.0f} min to kickoff)"
        elif t < HALFTIME_START:
            phase = "first_half"
            phase_label = f"1st Half — {t:.0f}'"
        elif t < HALFTIME_END:
            phase = "halftime"
            phase_label = "Halftime"
        elif t < FULL_TIME:
            phase = "second_half"
            phase_label = f"2nd Half — {t:.0f}'"
        elif t < POST_MATCH_CLEAR:
            phase = "post_match"
            phase_label = f"Post-Match (+{t - FULL_TIME:.0f} min)"
        else:
            phase = "cleared"
            phase_label = "Stadium Cleared"

        total_occupancy = sum(z.current_occupancy for z in self.zones.values())
        total_capacity = sum(z.capacity for z in self.zones.values())

        return {
            "match_minute": round(self.match_minute, 1),
            "phase": phase,
            "phase_label": phase_label,
            "total_occupancy": total_occupancy,
            "total_capacity": total_capacity,
            "overall_density": round((total_occupancy / total_capacity) * 100, 1) if total_capacity > 0 else 0,
            "zones": [z.to_dict() for z in self.zones.values()],
            "alerts": self.alerts,
            "timestamp": time.time(),
        }

    def set_match_minute(self, minute: float):
        """Jump to a specific match minute (for demo control)."""
        self.match_minute = minute
        self._last_tick = time.time()
        # Run a tick to update zone values
        self.tick(0)

    def set_speed(self, speed: float):
        """Change simulation speed."""
        self.speed = max(0.1, min(300.0, speed))
