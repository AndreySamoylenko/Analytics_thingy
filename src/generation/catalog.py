"""Справочник городов и их профилей спроса.

Отделяет «что генерировать» (профиль города) от «как генерировать» (самплеры).
``CityCatalog`` создаёт адреса, курьеров и клиентов с реалистичными параметрами.
Статические справочники (Statuses, Tariffs, Travel_types) сюда не входят:
они лежат в CSV и читаются как есть.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from datetime import datetime
from itertools import count

from .models import Address, Courier, User


@dataclass(frozen=True, slots=True)
class DemandProfile:
    """Как «ведёт себя» спрос в городе."""

    orders_per_hour_base: float = 20.0

    # суточное
    main_peak: int = 18
    secondary_peak: int = 10
    amplitude: float = 1.0

    # годовой
    annual_amplitude: float = 0.15
    peak_day: int = 196              # пик спроса в году

    # долгосрочный тренд
    annual_growth: float = 0.0

    corporate_share: float = 0.15
    cancel_prob: float = 0.07
    rating_mean: float = 4.6

    travel_mix: dict[int, float] = field(
        default_factory=lambda: {
            1: 0.3, 2: 0.05, 3: 0.15, 4: 0.05, 5: 0.4, 6: 0.05,
        }
    )

    def intensity(self, at: datetime) -> float:
        """Множитель спроса: суточная × годовая сезонность × тренд"""
        hour = at.hour + at.minute / 60.0 + at.second / 3600.0
        diurnal = (
            1.0 * (math.cos(2 * math.pi * (hour - self.main_peak) / 24) + 1) +
            0.4 * (math.cos(4 * math.pi * (hour - self.secondary_peak) / 24) + 1)
        )

        day_of_year = float(at.timetuple().tm_yday)
        annual = 1.0 + self.annual_amplitude * math.cos(
            2 * math.pi * (day_of_year - self.peak_day) / 365.25
        )
        trend = 1.0 + self.annual_growth * (day_of_year / 365.25)

        return diurnal * annual * trend * self.amplitude


# ------------------------------------------------------------------------------

_GENERIC = DemandProfile()

_STREETS = ("Ленина", "Мира", "Пушкина", "Некрасова", "Гагарина",
            "Советская", "Садовая", "Парковая", "Заводская", "Центральная", "Луговая", "Светланская")

_SURNAMES = ("Кузьмин", "Иванов", "Петров", "Сидоров", "Смирнов", "Попов", "Морозов", "Горняк", "Брекоткин")
_NAMES = ("Николай", "Пётр", "Сергей", "Алексей", "Дмитрий", "Андрей", "Илья", "Иван")
_PATRONYMICS = ("Викторович", "Сергеевич", "Иванович", "Алексеевич", "Петрович", "Ильич", "Максимович")

_COMPANY_TYPES = ("OOO", "АО")
_COMPANIES = ("Тмыв", "СПС", "Горняк", "Мятный карась", "СОВИней", "Урал Газ", "Педант", "Колонтай")


@dataclass(frozen=True, slots=True)
class _Template:
    city: str

    radius_km: float  # «размер» города: от него зависят расстояния заказов
    couriers: int

    profile: DemandProfile


# TODO add difference in courier types
_TEMPLATES: dict[str, _Template] = {
    "Москва": _Template(
        "Москва", 25.0, 15000,
        DemandProfile(orders_per_hour_base=60.0, amplitude=1.2,
                      corporate_share=0.25, cancel_prob=0.08),
    ),
    "Казань": _Template(
        "Казань", 12.0, 3000,
        DemandProfile(orders_per_hour_base=18.0,
                      corporate_share=0.15, cancel_prob=0.06),
    ),
    "Владивосток": _Template(
        "Владивосток", 20.0, 1400,
        DemandProfile(orders_per_hour_base=12.0, amplitude=0.8,
                      corporate_share=0.08, cancel_prob=0.05),
    ),
}


class CityCatalog:
    """Фабрика адресов, курьеров и клиентов по списку городов из конфигурации."""

    @property
    def cities(self) -> list[str]:
        return [t.city for t in self._templates]

    def __init__(self, cities: list[str], seed: int = 0) -> None:
        self._templates = [self._resolve(city) for city in cities]
        self._rng = random.Random(seed)
        self._address_ids = count(1)
        self._courier_ids = count(1)
        self._user_ids = count(1)
        self._couriers_by_city: dict[str, list[Courier]] = {}
        self._users_by_city: dict[str, list[User]] = {}

    @staticmethod
    def _resolve(city: str) -> _Template:
        # Неизвестный город получает обобщённый профиль, чтобы система не падала.
        return _TEMPLATES.get(city, _Template(city, 10.0, 30, _GENERIC))

    def addresses(self, per_city: int = 200) -> list[Address]:
        result = []
        for t in self._templates:
            for _ in range(per_city):
                result.append(Address(
                    address_id=next(self._address_ids),
                    city=t.city,
                    street=self._rng.choice(_STREETS),
                    house=str(self._rng.randint(1, 120)),
                ))
        return result

    def couriers(self) -> list[Courier]:
        result = []
        for t in self._templates:
            ids, weights = zip(*t.profile.travel_mix.items())
            fleet = [
                Courier(
                    courier_id=next(self._courier_ids),
                    surname=self._rng.choice(_SURNAMES),
                    name=self._rng.choice(_NAMES),
                    patronymic=self._rng.choice(_PATRONYMICS),
                    travel_type_id=self._rng.choices(ids, weights)[0],
                )
                for _ in range(t.couriers)
            ]
            self._couriers_by_city[t.city] = fleet
            result.extend(fleet)
        return result

    def users(self, per_city: int = 500) -> list[User]:
        result = []
        for t in self._templates:
            city_users = []
            for _ in range(per_city):
                corporate = self._rng.random() < t.profile.corporate_share
                name = (f"{self._rng.choice(_COMPANY_TYPES)} «{self._rng.choice(_COMPANIES)}»" if corporate
                        else f"{self._rng.choice(_SURNAMES)} {self._rng.choice(_NAMES)}")
                user = User(
                    user_id=next(self._user_ids),
                    name=name,
                    phone=f"+7{self._rng.randint(9_000_000_000, 9_999_999_999)}",
                    corporate=corporate,
                    city=t.city,
                )
                city_users.append(user)
                result.append(user)
            self._users_by_city[t.city] = city_users
        return result

    def profile_for(self, city: str) -> DemandProfile:
        return self._resolve(city).profile

    def couriers_in(self, city: str) -> list[Courier]:
        """Курьеры города: заказ нельзя назначить на курьера из другого города."""
        return self._couriers_by_city[city]

    def users_in(self, city: str) -> list[User]:
        return self._users_by_city[city]
