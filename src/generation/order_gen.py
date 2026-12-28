import random
from datetime import datetime, timedelta

from .catalog import CityCatalog, DemandProfile
from .metrics import MetricSampler, OrderContext
from .models import Address, Courier, Order, StatusName, User

_STATUS_IDS: dict[StatusName, int] = {
    StatusName.CREATED: 1,
    StatusName.ASSIGNED: 2,
    StatusName.ON_ROUTE: 3,
    StatusName.DELIVERED: 4,
    StatusName.CANCELED_BY_USER: 5,
    StatusName.CANCELED_BY_SERVICE: 6,
}


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


class _OrderStatusPicker:

    def pick(self, is_canceled: bool, rng: random.Random) -> StatusName:
        if is_canceled:
            if rng.random() < 0.2:
                return StatusName.CANCELED_BY_SERVICE
            return StatusName.CANCELED_BY_USER
        return StatusName.DELIVERED


class _LifecycleBuilder:

    def build(
            self,
            creation: datetime,
            delivery_time_min: float,
            is_canceled: bool,
            rng: random.Random,
    ) -> dict[str, datetime | None]:
        assign = creation + timedelta(minutes=rng.uniform(1.0, 5.0))

        if is_canceled and rng.random() < 0.4:
            return {
                "assignation_time": assign,
                "picking_up_time": None,
                "delivery_time": None,
                "finalising_time": None,
                "last_update_time": assign + timedelta(minutes=rng.uniform(0.5, 3.0)),
            }

        pickup = assign + timedelta(minutes=rng.uniform(5.0, 20.0))

        if is_canceled and rng.random() < 0.5:
            return {
                "assignation_time": assign,
                "picking_up_time": pickup,
                "delivery_time": None,
                "finalising_time": None,
                "last_update_time": pickup + timedelta(minutes=rng.uniform(1.0, 5.0)),
            }

        if is_canceled:
            in_transit = rng.uniform(1.0, max(2.0, delivery_time_min))
            return {
                "assignation_time": assign,
                "picking_up_time": pickup,
                "delivery_time": None,
                "finalising_time": None,
                "last_update_time": pickup + timedelta(minutes=in_transit),
            }

        deliver = pickup + timedelta(minutes=delivery_time_min)
        final = deliver + timedelta(minutes=rng.uniform(1.0, 3.0))
        return {
            "assignation_time": assign,
            "picking_up_time": pickup,
            "delivery_time": deliver,
            "finalising_time": final,
            "last_update_time": final,
        }


class _RatingBuilder:

    def build(
            self,
            profile: DemandProfile,
            status: StatusName,
            expected_delivery_min: float,
            actual_delivery_min: float | None,
            rng: random.Random,
    ) -> float | None:
        if status == StatusName.CANCELED_BY_USER:
            return None

        if status == StatusName.CANCELED_BY_SERVICE:
            return round(rng.uniform(1.0, 2.5), 1)

        base = profile.rating_mean
        if actual_delivery_min is not None and expected_delivery_min > 0.0:
            delay_ratio = actual_delivery_min / expected_delivery_min
            if delay_ratio > 1.0:
                penalty = min(1.5, (delay_ratio - 1.0) * 2.0)
                base -= penalty

        raw = base + rng.gauss(0.0, 0.4)
        return round(_clamp(raw, 1.0, 5.0), 1)


class OrderGenerator:
    """Фасад генерации одного заказа для конкретного города"""

    def __init__(
            self,
            city: str,
            catalog: CityCatalog,
            samplers: dict[str, MetricSampler],
            rng: random.Random,
    ) -> None:
        self._city = city
        self._catalog = catalog
        self._samplers = samplers
        self._rng = rng
        self._profile: DemandProfile = catalog.profile_for(city)
        self._couriers: list[Courier] = catalog.couriers_in(city)
        self._users: list[User] = catalog.users_in(city)
        self._addresses: list[Address] = [
            a for a in catalog.addresses() if a.city == city
        ]
        self._status_picker = _OrderStatusPicker()
        self._lifecycle_builder = _LifecycleBuilder()
        self._rating_builder = _RatingBuilder()

    @property
    def city(self) -> str:
        return self._city

    @property
    def profile(self) -> DemandProfile:
        return self._profile

    def _pick_two(self, items: list) -> tuple:
        if len(items) < 2:
            raise ValueError(f"В городе {self._city} недостаточно сущностей для пары")
        first = self._rng.choice(items)
        second = self._rng.choice(items)
        while second == first:
            second = self._rng.choice(items)
        return first, second

    def generate(self, at: datetime, order_id: int) -> Order:
        rng = self._rng
        sender, receiver = self._pick_two(self._users)
        courier = rng.choice(self._couriers)
        from_addr, to_addr = self._pick_two(self._addresses)
        ctx = OrderContext(
            created_at=at,
            hour_of_day=at.hour,
            travel_type_id=courier.travel_type_id,
            is_corporate=sender.corporate,
            distance_km=0.0,
        )

        distance = self._samplers["distance"].sample(ctx, self._profile, rng)

        ctx = OrderContext(
            created_at=at,
            hour_of_day=at.hour,
            travel_type_id=courier.travel_type_id,
            is_corporate=sender.corporate,
            distance_km=distance,
        )

        price = self._samplers["price"].sample(ctx, self._profile, rng)
        expected_min = self._samplers["delivery_time"].sample(ctx, self._profile, rng)
        cancellation = self._samplers["cancellation"].sample(ctx, self._profile, rng)

        is_canceled = cancellation == 1.0
        status = self._status_picker.pick(is_canceled, rng)

        lc = self._lifecycle_builder.build(
            creation=at,
            delivery_time_min=expected_min,
            is_canceled=is_canceled,
            rng=rng,
        )

        actual_min: float | None = None
        if lc["delivery_time"] is not None and lc["picking_up_time"] is not None:
            delta = lc["delivery_time"] - lc["picking_up_time"]
            actual_min = delta.total_seconds() / 60.0

        rating = self._rating_builder.build(
            profile=self._profile,
            status=status,
            expected_delivery_min=expected_min,
            actual_delivery_min=actual_min,
            rng=rng,
        )

        return Order(
            order_id=order_id,
            sender_id=sender.user_id,
            receiver_id=receiver.user_id,
            courier_id=courier.courier_id,
            address_from_id=from_addr.address_id,
            address_to_id=to_addr.address_id,
            status_id=_STATUS_IDS[status],
            creation_time=at,
            assignation_time=lc["assignation_time"],
            picking_up_time=lc["picking_up_time"],
            delivery_time=lc["delivery_time"],
            finalising_time=lc["finalising_time"],
            last_update_time=lc["last_update_time"],
            price=price,
            distance=distance,
            rating=rating,
        )


class OrderBatchGenerator:
    """Генератор пачки заказов с весами по интенсивности спроса """

    def __init__(
            self,
            catalog: CityCatalog,
            samplers: dict[str, MetricSampler],
            seed: int,
    ) -> None:
        self._rng = random.Random(seed)
        self._generators: list[OrderGenerator] = [
            OrderGenerator(city, catalog, samplers, self._rng)
            for city in catalog.cities
        ]
        self._order_ids = iter(range(1, 10 ** 9))

    @property
    def cities(self) -> list[str]:
        return [g.city for g in self._generators]

    def generate_batch(self, at: datetime, size: int) -> list[Order]:
        if not self._generators:
            return []

        weights = [g.profile.intensity(at.hour) for g in self._generators]

        orders: list[Order] = []
        for _ in range(size):
            generator = self._rng.choices(self._generators, weights=weights, k=1)[0]
            orders.append(generator.generate(at, next(self._order_ids)))
        return orders
