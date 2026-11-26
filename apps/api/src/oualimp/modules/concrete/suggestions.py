"""What the order form suggests for delivering a quantity: the Plant's free mixer trucks, a plan saying which of
them to send and how many times, and its free Pumps. A hint only, never a reservation; nothing is locked.

The system does not know when a truck is back on site, so "free" means: registered at the Plant, active,
in service, and not on a printed Delivery Note still waiting at the gate. A Pump is free when no unfinished
Order (awaiting confirmation, open or in progress) has it.

The plan, in order of importance: as few rounds as the free fleet allows (a round sends each truck at most once),
then as few rotations as possible, then as little empty capacity as possible, then as few rented trucks as
possible. So 16 m³ goes in two 8 m³ trucks rather than two 12 m³ ones, and 6 m³ in one 8 m³ truck rather than a
12 m³ one."""

import math
import uuid
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from oualimp.modules.concrete.models import Order, OrderStatus, Withdrawal, WithdrawalStatus
from oualimp.modules.fleet import Ownership, Vehicle, VehicleKind, list_vehicles
from oualimp.modules.identity import CurrentUser, ensure_plant_access, get_plant

UNFINISHED = (OrderStatus.AWAITING_PAYMENT, OrderStatus.OPEN, OrderStatus.IN_PROGRESS)


CENT = Decimal("0.01")
_MAX_STATES = 200_000  # beyond this the exact search is skipped for a greedy fill (odd capacities, huge orders)


@dataclass(frozen=True)
class PlannedTruck:
    truck: Vehicle
    trips: int


@dataclass(frozen=True)
class DeliverySuggestion:
    trucks: list[Vehicle]
    busy_trucks: int
    plan: list[PlannedTruck]  # empty when no free truck has a capacity
    rotations: int | None  # total trips in the plan; None when there is no plan
    capacity_m3: Decimal | None  # what the plan's trips carry in all, at least the quantity
    pumps: list[Vehicle]
    busy_pumps: int


def _plant_fleet(db: Session, plant_id: uuid.UUID, kind: VehicleKind) -> list[Vehicle]:
    return [v for v in list_vehicles(db, kind=kind, plant_id=plant_id, pickable=True) if v.home_plant_id == plant_id]


def plan_trips(trucks: list[Vehicle], quantity_m3: Decimal) -> list[PlannedTruck]:
    """Which trucks to send, and how many trips each, to carry `quantity_m3` (see the module docstring)."""
    trucks = [t for t in trucks if t.capacity_m3]
    if not trucks or quantity_m3 <= 0:
        return []
    cents = {t.id: int(t.capacity_m3 / CENT) for t in trucks}
    rounds = math.ceil(int(quantity_m3 / CENT) / sum(cents.values()))
    # Trucks of the same capacity and ownership are interchangeable: plan per group, then share the trips out.
    groups: dict[tuple[int, bool], list[Vehicle]] = defaultdict(list)
    for t in trucks:
        groups[(cents[t.id], t.ownership is Ownership.RENTED)].append(t)
    keys = list(groups)
    unit = math.gcd(*(c for c, _ in keys))
    need = math.ceil(int(quantity_m3 / CENT) / unit)
    sizes = [c // unit for c, _ in keys]
    top = need + max(sizes)
    counts = _exact(keys, sizes, [len(groups[k]) * rounds for k in keys], need, top) if top <= _MAX_STATES else None
    if counts is None:
        counts = _greedy(sizes, [len(groups[k]) * rounds for k in keys], need)
    plan: list[PlannedTruck] = []
    for k, n in zip(keys, counts, strict=True):
        members = groups[k]  # spread evenly: nobody does more than `rounds` trips
        for i, t in enumerate(members):
            plan.append(PlannedTruck(t, n // len(members) + (1 if i < n % len(members) else 0)))
    order = {t.id: i for i, t in enumerate(trucks)}
    return sorted((p for p in plan if p.trips), key=lambda p: order[p.truck.id])


def _exact(keys, sizes, bounds, need, top) -> list[int] | None:
    """Bounded knapsack over load sums: best[s] = (trips, rented trips) for the cheapest way to load exactly s."""
    inf = (math.inf, math.inf)
    best: list[tuple[float, float]] = [inf] * (top + 1)
    best[0] = (0, 0)
    used: list[list[int] | None] = [None] * (top + 1)
    used[0] = [0] * len(keys)
    for g, ((_, rented), size, bound) in enumerate(zip(keys, sizes, bounds, strict=True)):
        k = 1
        while bound > 0:  # binary splitting of the bound: lots of 1, 2, 4... trips
            lot = min(k, bound)
            bound -= lot
            k *= 2
            w = lot * size
            for s in range(top, w - 1, -1):
                prev = best[s - w]
                if prev == inf:
                    continue
                cand = (prev[0] + lot, prev[1] + (lot if rented else 0))
                if cand < best[s]:
                    best[s] = cand
                    used[s] = used[s - w][:]  # type: ignore[index]
                    used[s][g] += lot  # type: ignore[index]
    reachable = [(best[s][0], s, best[s][1]) for s in range(need, top + 1) if best[s] != inf]
    if not reachable:
        return None
    _, s, _ = min(reachable)
    return used[s]


def _greedy(sizes, bounds, need) -> list[int]:
    counts = [0] * len(sizes)
    for g in sorted(range(len(sizes)), key=lambda g: -sizes[g]):
        while need > 0 and counts[g] < bounds[g]:
            counts[g] += 1
            need -= sizes[g]
    return counts


def suggest_delivery(db: Session, plant_id: uuid.UUID, quantity_m3: Decimal, actor: CurrentUser) -> DeliverySuggestion:
    plant = get_plant(db, plant_id)  # 404 plant_not_found
    ensure_plant_access(actor, plant.id)  # 403 plant_forbidden

    trucks = _plant_fleet(db, plant.id, VehicleKind.MIXER_TRUCK)
    loading = set(
        db.scalars(
            select(Withdrawal.vehicle_id).where(
                Withdrawal.status == WithdrawalStatus.CREATED, Withdrawal.vehicle_id.in_([t.id for t in trucks])
            )
        )
    )
    free_trucks = [t for t in trucks if t.id not in loading]
    plan = plan_trips(free_trucks, quantity_m3)

    pumps = _plant_fleet(db, plant.id, VehicleKind.PUMP)
    taken = set(
        db.scalars(
            select(Order.pump_vehicle_id).where(
                Order.status.in_(UNFINISHED), Order.pump_vehicle_id.in_([p.id for p in pumps])
            )
        )
    )
    return DeliverySuggestion(
        trucks=free_trucks,
        busy_trucks=len(trucks) - len(free_trucks),
        plan=plan,
        rotations=sum(p.trips for p in plan) if plan else None,
        capacity_m3=sum((p.truck.capacity_m3 * p.trips for p in plan), Decimal(0)) if plan else None,
        pumps=[p for p in pumps if p.id not in taken],
        busy_pumps=len(taken),
    )
