import enum
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class User:
    user_id: int
    name: str
    phone: str
    corporate: bool
    city: str


class TravelTypeName(enum.StrEnum):
    ON_FOOT = "Пеший"
    BICYCLE = "Велосипед"
    E_BIKE = "Электробайк"
    MOTORCYCLE = "Мотоцикл"
    CAR = "Автомобиль"
    VAN = "Грузовик"


class TravelType:
    travel_type_id: int
    name: TravelTypeName
    price: float  # Руб/км
    max_distance: int  # km
    max_weight: float  # kg


@dataclass(frozen=True, slots=True)
class Courier:
    courier_id: int
    surname: str
    name: str
    patronymic: str

    travel_type_id: int


@dataclass(frozen=True, slots=True)
class Address:
    address_id: int
    city: str
    street: str
    house: str


class StatusName(enum.StrEnum):
    CREATED = "Создан"
    ASSIGNED = "Назначен курьеру"
    ON_ROUTE = "Принят в доставку"
    DELIVERED = "Доставлен"
    CANCELED_BY_USER = "Отменен клиентом"
    CANCELED_BY_SERVICE = "Отменен сервисом"


@dataclass(frozen=True, slots=True)
class Status:
    status_id: int
    name: StatusName
    final: bool


@dataclass(frozen=True, slots=True)
class Order:
    order_id: int
    sender_id: int
    receiver_id: int
    courier_id: int
    address_from_id: int
    address_to_id: int
    status_id: int
    creation_time: datetime
    assignation_time: datetime | None
    picking_up_time: datetime | None
    delivery_time: datetime | None
    finalising_time: datetime | None
    last_update_time: datetime
    price: float
    distance: float
    rating: float | None
