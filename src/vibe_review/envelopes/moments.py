"""Weighted central residual statistics and confidence mass."""

from dataclasses import dataclass
from math import fsum, sqrt


@dataclass(slots=True)
class Moments:
    count: int = 0
    mass: float = 0.0
    squared_mass: float = 0.0
    scale: float = 0.0
    center: float = 0.0
    square: float = 0.0
    minimum: float | None = None
    maximum: float | None = None

    def add(self, value, weight):
        if weight == 0:
            return
        if weight < 0:
            raise ValueError("confidence is nonnegative")
        combined = self.mass + weight
        innovation = value - self.center
        center = self.center + innovation * (weight / combined)
        self.square = self.square * (self.mass / combined) + (weight / combined) * innovation * (value - center)
        self.center = center
        self.mass = combined
        if weight > self.scale:
            self.squared_mass *= (self.scale / weight) ** 2
            self.scale = weight
        self.squared_mass += (weight / self.scale) ** 2
        self.count += 1
        self.minimum = value if self.minimum is None else min(self.minimum, value)
        self.maximum = value if self.maximum is None else max(self.maximum, value)

    def merge(self, other):
        if not other.mass:
            return
        if not self.mass:
            for name in self.__dataclass_fields__:
                setattr(self, name, getattr(other, name))
            return
        combined = self.mass + other.mass
        change = other.center - self.center
        left = self.mass / combined
        right = other.mass / combined
        self.square = fsum([self.square * left, other.square * right, change ** 2 * left * right])
        self.center += change * (other.mass / combined)
        self.mass = combined
        scale = max(self.scale, other.scale)
        self.squared_mass = fsum([self.squared_mass * (self.scale / scale) ** 2,
                                  other.squared_mass * (other.scale / scale) ** 2])
        self.scale = scale
        self.count += other.count
        self.minimum = min(self.minimum, other.minimum)
        self.maximum = max(self.maximum, other.maximum)

    def wire(self):
        effective = (self.mass / self.scale) ** 2 / self.squared_mass if self.mass else 0
        if not self.mass:
            return dict(count=0, mean=None, rms=None, spread=None, mass=0, effective=0, range=None)
        spread = sqrt(max(0, self.square))
        return dict(count=self.count, mean=self.center, rms=sqrt(spread ** 2 + self.center ** 2),
                    spread=spread, mass=self.mass, effective=effective, range=[self.minimum, self.maximum])


def scan(readings):
    result = Moments()
    for value, weight in readings:
        result.add(value, weight)
    return result.wire()
