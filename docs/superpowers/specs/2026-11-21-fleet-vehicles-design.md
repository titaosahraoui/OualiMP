# Fleet and vehicles — design (first draft)

Status: **approved for planning** (2026-11-21). Written without a full requirements session; the owner confirmed that trucks and Pumps are sometimes **rented** and sometimes the **Customer's own**. Plan: `docs/superpowers/plans/2026-11-21-plan-8-fleet.md`.

## 1. Why

Today a Withdrawal stores `truck` (≤ 20 chars) and `driver` (≤ 80 chars) as free text typed by the Commercial Agent (`concrete/models.py`). Nothing checks them, Pumps are only a price, and nobody can answer simple questions:

- Which Mixer Trucks and Pumps does the company have, and which are out of service?
- How many loads / m³ / km did each truck and driver do this month?
- Which Pump went to which Order?

The first version makes the fleet **known** (a list of vehicles and drivers), **used** (picked on every Delivered Withdrawal instead of typed) and **measured** (per-vehicle and per-driver figures). Planning and maintenance come later (§9).

## 2. Goals, non-goals, anti-goals

**Goals**
- A registry of the vehicles the company sends out (Mixer Trucks, Pumps), **owned or rented**, and of drivers, managed by Admin / Manager.
- Per-lessor figures, so the company can check what it owes each rental company.
- Withdrawals pick a truck and a driver from that registry; Orders with a Pump get a Pump assigned.
- A vehicle can be put **out of service** (with a reason) so it cannot be picked.
- Per-vehicle and per-driver figures for a period: loads, m³, estimated km.

**Non-goals (v1)**
- Dispatch board / scheduling trucks ahead of time.
- GPS, fuel, tyres, maintenance planning, insurance/technical-control reminders.
- Driver payroll or bonuses.
- Return-to-Plant tracking (truck back at the Plant).
- Customer vehicles are not registered: a Customer's own truck is a Collected Withdrawal (free text, as today); a Customer's own Pump means the Order has no Pump (`with_pump = false`, nothing charged, nothing recorded).
- Rental contracts, rental prices and paying lessors (v1 only counts what each lessor did).

**Anti-goals** (failure even if it works)
- Slowing the Agent's withdrawal form. Picking a truck must be as fast as typing it.
- Blocking a delivery because the registry is incomplete. There must be a way through (§5.3).
- Touching money. Fleet data never changes a price, a charge or an account entry.

## 3. Approaches considered

| | Approach | Trade-off |
|---|---|---|
| **A (picked)** | **Registry + link**: vehicle and driver tables, Withdrawal gets foreign keys plus the existing text snapshot | Small, fits the current flow, gives real data. No planning yet. |
| B | Full dispatch: schedule loads to trucks per hour, live board | What a large fleet needs, but 3–4× the work and changes how Agents work before we know it helps. |
| C | Keep free text, add autocomplete and reports on the text | Almost free, but "12345-116-16" vs "12345 116 16" breaks every figure; no out-of-service. |

A was picked as the default because it is the base B needs anyway, and C's data would be unreliable.

## 4. Vocabulary (to add to `GLOSSARY.md`)

- **Vehicle**: a Mixer Truck or Pump the company sends out, owned or rented, identified by its registration plate. _Avoid_: engin, camion (alone).
- **Ownership**: `owned` (company vehicle) or `rented` (from a Lessor). A Customer's own vehicle is never a Vehicle.
- **Lessor**: a company the Vehicles or Drivers are rented from. _Avoid_: loueur, sous-traitant.
- **Driver**: a person who drives a Vehicle; an employee, or provided by a Lessor with a rented truck. Not an app user; drivers do not log in. _Avoid_: chauffeur.
- **Home Plant**: the Plant a Vehicle or Driver normally works from. Used for lists and figures, not as a restriction.
- **Out of Service**: a Vehicle that cannot be picked until put back in service (breakdown, maintenance, accident).

## 5. Behaviour

### 5.1 Registry
- Admin and Manager (for their Plants) create and edit Vehicles and Drivers. Agents only read.
- Lessor: name, phone, active. Admin / Manager manage them.
- Vehicle: kind (`mixer_truck` | `pump`), ownership (`owned` | `rented`), Lessor (required when rented, forbidden when owned), plate (unique, normalised: uppercase, spaces and dashes removed for the uniqueness check, shown as typed), label (e.g. "Toupie 3"), capacity m³ (mixer trucks), Home Plant, active.
- Driver: full name, phone, Home Plant, Lessor (null = employee), active. A rented truck may be driven by an employee or by the Lessor's driver; no rule ties them.
- A rented Vehicle that comes back next month is reactivated, not created again (the plate is unique).
- Records are never deleted, only deactivated (history keeps pointing at them).

### 5.2 Out of Service
- Manager or Admin marks a Vehicle Out of Service with a mandatory reason, and puts it back in service. Both are audited.
- An Out of Service or inactive Vehicle cannot be picked on a new Withdrawal or assigned as a Pump. Existing Withdrawals are not affected.

### 5.3 On the Withdrawal (Delivered only)
- The free-text `truck` / `driver` inputs become two pickers: Mixer Truck and Driver. Default list = Home Plant first, then other Plants (trucks move between Plants).
- The picker shows capacity; a load larger than the truck capacity is **refused** (proposal: it is a safety and quality issue; correct me if overloads are normal).
- The withdrawal keeps the `truck` and `driver` text columns as a **snapshot** (plate, driver name at that time), exactly like `created_by_name`; the Delivery Note and gate screen keep reading them, so they do not change.
- **Way through**: if a truck or driver is missing from the list, a Manager can add it in seconds from the same form (a "new vehicle" shortcut visible to Managers). Agents cannot type free text for Delivered Withdrawals.
- Collected Withdrawals keep free-text truck and driver (customer's truck).
- Paper Delivery Notes: same pickers, but the Out of Service check is skipped (the truck was on the road at the time).

### 5.4 Pump on the Order
- An Order with `with_pump = true` can have a Pump assigned by the Agent (optional at creation, can be set or changed until the Order is completed). Changing it is recorded on the Order, not audited.
- Proposal: one Pump per Order. If big pours use two Pumps, this becomes a list.

### 5.5 Figures
- New **Fleet** page (Manager for their Plants, Admin company-wide), period picker like the dashboard:
  - Per Vehicle: loads, m³, estimated km, days used.
  - Per Driver: loads, m³, estimated km.
  - Per Pump: Orders served, m³ pumped.
  - Per Lessor: loads, m³, estimated km of its Vehicles, and Orders / m³ of its Pumps; this is what the company checks the Lessor's bill against.
  - Every table shows Ownership; totals split owned / rented.
- **Estimated km** = 2 × Order `km` per exited Delivered Withdrawal (round trip). Labelled "estimated" on screen; real km needs odometer readings (§9).
- Only Exited Withdrawals count; cancelled ones never do.
- **Attribution:** figures use each Vehicle's *current* Lessor and Ownership and each Order's *current* Pump, not the values at load time. Lessors are listed only when they have activity in the period.
- The Order creation form has no Pump picker: the Pump is set on the Order page, also while the Order awaits confirmation.

## 6. Data model

```
lessor(id, name unique, phone null, active, created_at, updated_at)
vehicle(id, kind[mixer_truck|pump], ownership[owned|rented], lessor_id null → lessor, plate, plate_key unique, label, capacity_m3 null,
        home_plant_id, active, out_of_service_since null, out_of_service_reason null,
        created_at, updated_at)
driver(id, full_name, phone null, home_plant_id, lessor_id null → lessor, active, created_at, updated_at)
      check: (ownership = 'rented') = (lessor_id is not null) on vehicle

withdrawal  + vehicle_id null → vehicle,  + driver_id null → driver
            (existing truck/driver text columns stay as the snapshot)
order       + pump_vehicle_id null → vehicle
```

- New module `fleet` owns `lessor`, `vehicle` and `driver`. Public pick checks: `pick_truck`, `pick_driver`, `pick_pump` (see the plan).
- `concrete` calls `fleet` through its package only (module rule, §4 of the overview). The Fleet figures live in the read-only `dashboard` module (`GET /api/dashboard/fleet`), which may read other modules' tables; in `fleet` they would make `fleet` and `concrete` import each other.
- Existing rows: `vehicle_id` / `driver_id` stay null. No back-fill from the old text (too messy); figures start from the go-live date of this module.
- Lock order: fleet rows are read, never locked, during a Withdrawal.

## 7. API (sketch)

```
GET/POST        /api/fleet/vehicles          ?kind=&plant_id=&pickable=true
GET/PATCH       /api/fleet/vehicles/{id}
POST            /api/fleet/vehicles/{id}/out-of-service   {reason}
POST            /api/fleet/vehicles/{id}/back-in-service
GET/POST        /api/fleet/lessors
GET/PATCH       /api/fleet/lessors/{id}
GET/POST        /api/fleet/drivers
GET/PATCH       /api/fleet/drivers/{id}
GET             /api/dashboard/fleet?from=&to=&plant_id=
Withdrawal create:  truck/driver text → vehicle_id + driver_id (Delivered); text kept for Collected
Order create/update: + pump_vehicle_id
```

## 8. Screens

- **Fleet → Vehicles** list (kind, plate, label, Home Plant, status badge), edit drawer, Out of Service button with reason.
- **Fleet → Drivers** list and edit drawer.
- **Fleet → Lessors** list and edit drawer.
- Pickers show a "loué" badge and the Lessor name next to rented Vehicles.
- **Fleet → Figures** tables by vehicle, driver, pump, with the period picker.
- **Withdrawal form**: two searchable selects (type the plate or label, Enter) replacing the two text inputs.
- **Order form**: Pump select shown when "with pump" is ticked.
- Sidebar: new "Flotte" group (Manager, Admin).

## 9. Later phases (not in this draft)

1. **Return scan**: Gate Guard scans the BL again when the truck comes back → real trip time, trucks "on the road" now.
2. **Odometer and fuel**: readings per vehicle, real km and consumption.
3. **Maintenance**: service intervals, technical control and insurance expiry reminders.
4. **Dispatch board**: assign upcoming loads to trucks and drivers by hour.

## 10. Owner answers and defaults taken

- **Rented and Customer vehicles** (owner, 2026-11-21): trucks and Pumps are sometimes rented, sometimes the Customer's own. Rented → Ownership + Lessor (§5.1). Customer's own → not registered (§2).
- Defaults taken without an answer (change them in review): vehicles and drivers can work at any Plant (Home Plant only sorts lists); a load above truck capacity is refused; one Pump per Order; Manager and Admin manage the registry (no new role).

## 11. Left to the builder

Migration split, exact validation lengths, French labels, picker component details, test layout (follow the existing `concrete` tests).
