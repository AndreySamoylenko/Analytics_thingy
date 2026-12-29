from __future__ import annotations

import enum
import random
from dataclasses import dataclass


class AnomalyKind(enum.StrEnum):
    """Типы аномалий для заказов."""
    MASS_CANCELLATION = "mass_cancellation"  # всплеск отмен
    EXTREME_DELAY = "extreme_delay"  # аномально долгая доставка
    PRICE_SURGE = "price_surge"  # всплеск цен
    RATING_BOMB = "rating_bomb"  # массовые низкие оценки


class AnomalyPolicy:
    """Решает, случится ли аномалия в текущем заказе и какая именно"""
    def __init__(self, probability: float, strength: float, rng: random.Random) -> None:
        self._probability = probability
        self._strength = strength
        self._rng = rng

    @property
    def strength(self) -> float:
        return self._strength

    def decide(self) -> AnomalyKind | None:
        if self._rng.random() >= self._probability:
            return None
        return self._rng.choice(list(AnomalyKind))