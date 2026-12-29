from __future__ import annotations

import random
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime

from .catalog import DemandProfile


def _clamp(value: float, low: float, high: float) -> float:
    # function that constrains value betveen two borders
    return max(low, min(high, value))


@dataclass(frozen=True, slots=True)
class OrderContext:
    created_at: datetime
    hour_of_day: int
    travel_type_id: int
    is_corporate: bool
    distance_km: float = 0.0


class MetricSampler(ABC):
    """Абстрактный класс для сэмплеров"""

    @abstractmethod
    def sample(self, ctx: OrderContext, profile: DemandProfile, rng: random.Random) -> float:
        pass


class DistanceSampler(MetricSampler):
    """Генератор расстояния для заказов"""

    def __init__(self, min_km: float = 1.0, max_km: float = 25.0) -> None:
        self.min_km = min_km
        self.max_km = max_km

    def sample(self, ctx: OrderContext, profile: DemandProfile, rng: random.Random) -> float:
        raw_distance = rng.lognormvariate(1.0, 0.75)
        return round(_clamp(raw_distance, self.min_km, self.max_km), 2)


# class RatingSampler(MetricSampler):
# """Генератор оценок заказов"""

# def sample(self, ctx: OrderContext, profile: DemandProfile, rng: random.Random) -> float:
#   raw_rating = profile.rating_mean + rng.gauss(0.0, 0.6)  #мб надо менять на бета-распределение
#  return round(_clamp(raw_rating, 1.0, 5.0), 1)

class CancellationSampler(MetricSampler):
    """Генератор фактов отмены заказа"""

    def sample(self, ctx: OrderContext, profile: DemandProfile, rng: random.Random) -> float:
        cancel_prob = profile.cancel_prob

        if ctx.is_corporate:
            cancel_prob *= 0.5
        if profile.intensity(ctx.hour_of_day) > 1.8:
            cancel_prob *= 1.2

        return 1.0 if rng.random() < cancel_prob else 0.0


class DeliveryTimeSampler(MetricSampler):
    """Генератор времени доставки"""

    _SPEED: dict[int, float] = {
        1: 5.0,  # пеший
        2: 12.0,  # вело
        3: 20.0,  # электробайк
        4: 40.0,  # мотоцикл
        5: 45.0,  # авто
        6: 35.0,  # грузовик
    }

    def sample(self, ctx: OrderContext, profile: DemandProfile, rng: random.Random) -> float:
        speed = self._SPEED.get(ctx.travel_type_id, 20.0)
        traffic_factor = 1.0 + max(0.0, (profile.intensity(ctx.hour_of_day) - 1.0) * 0.4)
        time_hours = (ctx.distance_km / speed) * traffic_factor
        noise = rng.gauss(0.0, 5.0)
        total = (time_hours * 60) + noise
        return round(_clamp(total, 5.0, 180.0), 1)


class PriceSampler(MetricSampler):
    """Генератор цены"""
    _BASE_RATES: dict[int, float] = {
        1: 150.0, 2: 200.0, 3: 250.0, 4: 300.0, 5: 350.0, 6: 500.0,
    }
    _PER_KM: dict[int, float] = {
        1: 30.0, 2: 25.0, 3: 20.0, 4: 35.0, 5: 40.0, 6: 60.0,
    }

    def sample(self, ctx: OrderContext, profile: DemandProfile, rng: random.Random) -> float:
        base = self._BASE_RATES.get(ctx.travel_type_id, 200.0)
        per_km = self._PER_KM.get(ctx.travel_type_id, 30.0)
        raw = base + per_km * ctx.distance_km
        raw += rng.gauss(0.0, 15.0)  # шум ±15 руб
        return round(_clamp(raw, 50.0, 5000.0), 2)
