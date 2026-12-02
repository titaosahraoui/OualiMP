"""Development / test data: one run creates every kind of record and business transaction of the ERP.

Usage: `uv run oualimp seed` (dev database only). Everything goes through the real services, so the
audit chain, document numbers, ledger and Order statuses stay consistent. One transaction: all or
nothing. Refuses to run twice (detected by the Plant code `BLD`).

All seeded accounts use the password `Ouali-demo-2026`.
"""

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from oualimp.clock import algiers_day, now_utc
from oualimp.modules import cashdesk, gate
from oualimp.modules.accounts import EntryKind, post_entry
from oualimp.modules.cashdesk import DepositMethod, OrderPaymentMethod
from oualimp.modules.concrete import OrderKind, create_withdrawal
from oualimp.modules.concrete import adjustments as concrete_adjustments
from oualimp.modules.concrete import changes as concrete_changes
from oualimp.modules.concrete import orders as concrete_orders
from oualimp.modules.concrete import withdrawals as concrete_withdrawals
from oualimp.modules.concrete.schemas import OrderIn
from oualimp.modules.customers import (
    CustomerIn,
    CustomerKind,
    CustomerPatch,
    create_customer,
    update_customer,
)
from oualimp.modules.fleet import Ownership, Vehicle, VehicleKind
from oualimp.modules.fleet import service as fleet
from oualimp.modules.fleet.schemas import DriverIn, DriverPatch, LessorIn, VehicleIn, VehiclePatch
from oualimp.modules.identity import CurrentUser, Plant, Role, User
from oualimp.modules.identity.ceilings import get_role_ceiling, update_ceiling
from oualimp.modules.identity.plants import create_plant, update_plant
from oualimp.modules.identity.users import create_user, update_user
from oualimp.modules.pricing import Admixture, Product, create_price_list
from oualimp.modules.pricing import catalogue
from oualimp.modules.pricing.schemas import AdmixtureIn, ProductIn, ProductPatch

PASSWORD = "Ouali-demo-2026"
MARKER_PLANT = "BLD"
D = Decimal


class AlreadySeeded(Exception):
    pass


def actor_of(user: User) -> CurrentUser:
    return CurrentUser(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        plant_ids=frozenset(p.id for p in user.plants),
    )


@dataclass
class Report:
    lines: list[str]

    def add(self, line: str) -> None:
        self.lines.append(line)


def _bootstrap_admin(db: Session) -> CurrentUser:
    """The seed's own Admin, created without an actor (as `create-admin` does)."""
    user = create_user(
        db,
        username="directeur",
        full_name="Karim Directeur",
        password=PASSWORD,
        role=Role.ADMIN,
        plant_ids=[],
        actor=None,
    )
    return actor_of(user)


def _raise_ceiling(db: Session, role: Role, discount: str, admin: CurrentUser) -> None:
    """Give a role room to grant discounts; never lowers what an Admin already set."""
    c = get_role_ceiling(db, role)
    update_ceiling(db, role, discount_max_pct=max(c.discount_max_pct or D(0), D(discount)), actor=admin)


def _product(db: Session, code: str, name: str, admin: CurrentUser) -> Product:
    existing = db.scalar(select(Product).where(Product.code == code))
    return existing or catalogue.create_product(db, ProductIn(code=code, name=name), admin)


def _admixture(db: Session, name: str, dosage: str, admin: CurrentUser) -> Admixture:
    existing = db.scalar(select(Admixture).where(Admixture.name == name))
    return existing or catalogue.create_admixture(db, AdmixtureIn(name=name, dosage=dosage), admin)


def seed(db: Session) -> list[str]:
    """Create the whole data set. Does not commit. Raises AlreadySeeded on a second run."""
    if db.scalar(select(Plant.id).where(Plant.code == MARKER_PLANT)) is not None:
        raise AlreadySeeded()
    r = Report([])
    admin = _bootstrap_admin(db)

    # --- Plants, ceilings, staff --------------------------------------------------------------
    bld = create_plant(db, code="BLD", name="Centrale Béton Blida", actor=admin)
    orn = create_plant(db, code="ORN", name="Centrale Béton Oran", actor=admin)
    old = create_plant(db, code="TLM", name="Centrale Tlemcen (fermée)", actor=admin)
    update_plant(db, old.id, name=None, active=False, actor=admin)  # a deactivated Plant
    r.add("Plants: BLD, ORN, TLM (inactive)")

    _raise_ceiling(db, Role.COMMERCIAL_AGENT, "5", admin)
    _raise_ceiling(db, Role.MANAGER, "15", admin)

    def staff(username: str, full_name: str, role: Role, plants: list[Plant]) -> CurrentUser:
        u = create_user(
            db,
            username=username,
            full_name=full_name,
            password=PASSWORD,
            role=role,
            plant_ids=[p.id for p in plants],
            actor=admin,
        )
        r.add(f"User {username:<14} {role.value:<17} {','.join(p.code for p in plants) or 'all plants'}")
        return actor_of(u)

    r.add(f"User {'directeur':<14} {'admin':<17} all plants")
    agent_bld = staff("agent.bld", "Samir Benali", Role.COMMERCIAL_AGENT, [bld])
    agent_orn = staff("agent.orn", "Nadia Hamdi", Role.COMMERCIAL_AGENT, [orn])
    cashier = staff("caissier1", "Yacine Mansouri", Role.CASHIER, [bld, orn])
    cashier2 = staff("caissier2", "Amel Djebbar", Role.CASHIER, [bld])
    guard_bld = staff("gardien.bld", "Omar Khelifi", Role.GATE_GUARD, [bld])
    guard_orn = staff("gardien.orn", "Rachid Bouzid", Role.GATE_GUARD, [orn])
    manager = staff("manager", "Leila Saadi", Role.MANAGER, [bld, orn])
    disabled = create_user(
        db,
        username="ancien.agent",
        full_name="Ancien Agent",
        password=PASSWORD,
        role=Role.COMMERCIAL_AGENT,
        plant_ids=[bld.id],
        actor=admin,
    )
    update_user(db, disabled.id, active=False, actor=admin)
    r.add(f"User {'ancien.agent':<14} {'commercial_agent':<17} BLD (disabled)")

    # --- Catalogue and Price Lists ------------------------------------------------------------
    products = {
        code: _product(db, code, name, admin)
        for code, name in [
            ("B15", "Béton B15 propreté"),
            ("B20", "Béton B20"),
            ("B25", "Béton B25"),
            ("B30", "Béton B30"),
            ("B35", "Béton B35 haute résistance"),
        ]
    }
    old_product = _product(db, "B10", "Béton B10 (retiré)", admin)
    catalogue.update_product(db, old_product.id, ProductPatch(active=False), admin)
    plast = _admixture(db, "Plastifiant", "1.2 L/m³", admin)
    retard = _admixture(db, "Retardateur de prise", "0.8 L/m³", admin)
    hydro = _admixture(db, "Hydrofuge", "1.5 L/m³", admin)
    today = algiers_day(now_utc())
    for plant, base in [(bld, 9000), (orn, 9500)]:
        create_price_list(
            db,
            plant.id,
            valid_from=today,
            transport_km=D("60.00"),
            pump_m3=D("800.00"),
            pump_km=D("150.00"),
            products={p.id: D(base + i * 1000) for i, p in enumerate(products.values())},
            admixtures={plast.id: D("600.00"), retard.id: D("750.00"), hydro.id: D("900.00")},
            actor=admin,
        )
    r.add("Catalogue: B10 (inactive) B15 B20 B25 B30 B35; 3 Admixtures; Price Lists for BLD and ORN")

    # --- Fleet --------------------------------------------------------------------------------
    lessor = fleet.create_lessor(db, LessorIn(name="Transports Mitidja Location", phone="0550123456"))
    lessor2 = fleet.create_lessor(db, LessorIn(name="Ouest Engins", phone="0661987654"))

    def vehicle(
        kind: VehicleKind, plate: str, label: str, plant: Plant, cap: str | None = None, rented_from=None
    ) -> Vehicle:
        return fleet.create_vehicle(
            db,
            VehicleIn(
                kind=kind,
                ownership=Ownership.RENTED if rented_from else Ownership.OWNED,
                lessor_id=rented_from.id if rented_from else None,
                plate=plate,
                label=label,
                capacity_m3=D(cap) if cap else None,
                home_plant_id=plant.id,
            ),
            admin,
        )

    truck1 = vehicle(VehicleKind.MIXER_TRUCK, "10234-319-09", "Toupie 01", bld, "8")
    truck2 = vehicle(VehicleKind.MIXER_TRUCK, "10235-319-09", "Toupie 02", bld, "10")
    truck3 = vehicle(VehicleKind.MIXER_TRUCK, "20871-120-09", "Toupie L1 (louée)", bld, "12", lessor)
    truck4 = vehicle(VehicleKind.MIXER_TRUCK, "30412-318-31", "Toupie Oran 01", orn, "10")
    truck5 = vehicle(VehicleKind.MIXER_TRUCK, "30413-318-31", "Toupie Oran L2 (louée)", orn, "8", lessor2)
    broken = vehicle(VehicleKind.MIXER_TRUCK, "10236-317-09", "Toupie 03 (panne)", bld, "8")
    retired = vehicle(VehicleKind.MIXER_TRUCK, "09001-305-09", "Toupie 00 (réformée)", bld, "6")
    pump1 = vehicle(VehicleKind.PUMP, "11002-219-09", "Pompe 36m", bld)
    vehicle(VehicleKind.PUMP, "31055-221-31", "Pompe 42m (louée)", orn, rented_from=lessor2)
    fleet.set_out_of_service(db, broken.id, "Embrayage cassé, en atelier", admin)
    fleet.update_vehicle(db, retired.id, VehiclePatch(active=False), admin)

    def driver(name: str, phone: str, plant: Plant, lessor_=None):
        return fleet.create_driver(
            db,
            DriverIn(full_name=name, phone=phone, home_plant_id=plant.id, lessor_id=lessor_.id if lessor_ else None),
            admin,
        )

    drv1 = driver("Mourad Ait", "0770111222", bld)
    drv2 = driver("Hocine Lamri", "0770333444", bld)
    drv3 = driver("Bilal Messaoudi", "0770555666", bld, lessor)
    drv4 = driver("Kamel Ouahrani", "0770777888", orn)
    gone = driver("Ancien Chauffeur", "0770999000", bld)
    fleet.update_driver(db, gone.id, DriverPatch(active=False), admin)
    r.add("Fleet: 2 Lessors, 7 Mixer Trucks (1 out of service, 1 inactive), 2 Pumps, 5 Drivers (1 inactive)")

    # --- Customers, Opening Balances ----------------------------------------------------------
    def customer(data: CustomerIn):
        return create_customer(db, data, agent_bld)

    cosider = customer(
        CustomerIn(
            kind=CustomerKind.BUSINESS,
            company_name="SARL Cosider Travaux",
            phone="021456789",
            nif="000916001234567",
            rc="16/00-0123456B09",
        )
    )
    batimetal = customer(
        CustomerIn(
            kind=CustomerKind.BUSINESS,
            company_name="EURL Batimetal",
            phone="0550443322",
            nif="000931009876543",
            rc="31/00-0654321B12",
        )
    )
    promo = customer(
        CustomerIn(
            kind=CustomerKind.BUSINESS,
            company_name="Promotion Immobilière El Feth",
            phone="0661223344",
            nif="000909005551234",
        )
    )
    ahmed = customer(CustomerIn(kind=CustomerKind.INDIVIDUAL, name="Ahmed Bouchareb", phone="0555667788"))
    fatima = customer(CustomerIn(kind=CustomerKind.INDIVIDUAL, name="Fatima Zerrouki", phone="0771122334"))
    sleeping = customer(CustomerIn(kind=CustomerKind.INDIVIDUAL, name="Client Inactif", phone="0555000111"))
    update_customer(db, sleeping.id, CustomerPatch(active=False), manager)
    # Opening Balances carried over from the old system: one debt, one credit.
    post_entry(
        db,
        customer_id=batimetal.id,
        kind=EntryKind.OPENING_BALANCE,
        amount=D("-120000.00"),
        actor=admin,
        label="ANC-0042",
        note="Reprise ancien système",
    )
    post_entry(
        db,
        customer_id=promo.id,
        kind=EntryKind.OPENING_BALANCE,
        amount=D("35000.00"),
        actor=admin,
        label="ANC-0077",
        note="Reprise ancien système",
    )
    r.add("Customers: 3 businesses, 3 individuals (1 inactive); 2 Opening Balances")

    # --- Deposits ----------------------------------------------------------------------------
    def deposit(who, method, amount, reference=None, bank=None, note=None, by=cashier):
        return cashdesk.record_deposit(
            db, customer_id=who.id, method=method, amount=D(amount), reference=reference, bank=bank, note=note, actor=by
        )

    deposit(cosider, DepositMethod.TRANSFER, "800000.00", reference="VIR-2026-1187")
    deposit(cosider, DepositMethod.CHEQUE, "250000.00", reference="CHQ-0045512", bank="BNA Agence Blida")
    deposit(batimetal, DepositMethod.BANK_DEPOSIT, "300000.00", reference="VRS-88120", bank="CPA Oran")
    deposit(promo, DepositMethod.CARD, "150000.00", reference="TPE-554")
    deposit(fatima, DepositMethod.CASH, "60000.00")
    wrong = deposit(ahmed, DepositMethod.CASH, "5000.00", note="Saisi par erreur")
    cashdesk.cancel_deposit(db, wrong.id, reason="Montant erroné, client a repris l'argent", actor=cashier)
    # Second Cashier: a day of cash Deposits then a Cash Closing with a small shortfall.
    deposit(fatima, DepositMethod.CASH, "50000.00", by=cashier2)
    deposit(cosider, DepositMethod.CASH, "30000.00", by=cashier2)
    cashdesk.close_cash_desk(
        db, day=today, counted_cash=D("79500.00"), note="Écart de 500 DA, billet manquant", actor=cashier2
    )
    r.add("Deposits: transfer, cheque, bank deposit, card, cash; 1 cancelled; caissier2 desk closed (-500 DA)")

    # --- Orders and their life cycle -----------------------------------------------------------
    def order(
        by: CurrentUser,
        plant: Plant,
        qty: str,
        *,
        cust=None,
        internal=None,
        km=15,
        product="B25",
        admixture=None,
        pump=False,
        pump_vehicle=None,
        collected=False,
        discount="0",
        dest="Chantier",
    ):
        return concrete_orders.create_order(
            db,
            OrderIn(
                plant_id=plant.id,
                kind=OrderKind.INTERNAL if internal else OrderKind.SALE,
                customer_id=cust.id if cust else None,
                internal_recipient=internal,
                destination=dest,
                km=0 if collected and not pump else km,
                product_id=products[product].id,
                admixture_id=admixture.id if admixture else None,
                with_pump=pump,
                pump_vehicle_id=pump_vehicle.id if pump_vehicle else None,
                collected=collected,
                quantity_m3=D(qty),
                discount_pct=D(discount),
            ),
            by,
        )

    def confirm(o):
        """Paid in full in cash at the desk: the payment confirms the Order (ADR 0004)."""
        cashdesk.record_order_payment(
            db,
            order_id=o.id,
            method=OrderPaymentMethod.CASH,
            amount=o.total_ttc,
            reference=None,
            bank=None,
            actor=cashier,
        )
        return o

    def load(o, qty, truck=None, drv=None, by=agent_bld, truck_text=None, driver_text=None):
        return create_withdrawal(
            db,
            o.id,
            quantity_m3=D(qty),
            vehicle_id=truck.id if truck else None,
            driver_id=drv.id if drv else None,
            truck=truck_text,
            driver=driver_text,
            actor=by,
        )

    def exit_gate(w, guard=guard_bld):
        gate.record_exit(db, w.number, guard)
        return w

    # 1. Awaiting payment (the Cashier's queue).
    o1 = order(agent_bld, bld, "10", cust=cosider, dest="Cité 500 logts, Boufarik")
    r.add(f"{o1.number}: awaiting payment")

    # 2. Cancelled before confirmation.
    o2 = order(agent_bld, bld, "6", cust=promo, product="B20", dest="Villa Ouled Yaich")
    concrete_orders.cancel_order(db, o2.id, reason="Client a reporté le coulage", actor=agent_bld)
    r.add(f"{o2.number}: cancelled")

    # 3. Open: confirmed, Pump sent, Admixture, discount within the agent's ceiling. Then a
    #    quantity increase requested and left pending (the Cashier's increase queue).
    o3 = confirm(
        order(
            agent_bld,
            bld,
            "20",
            cust=cosider,
            product="B30",
            admixture=plast,
            pump=True,
            pump_vehicle=pump1,
            km=25,
            discount="3",
            dest="Pont RN1, Chiffa",
        )
    )
    inc_pending = concrete_changes.request_increase(db, o3.id, quantity_m3=D("4"), actor=agent_bld)
    r.add(f"{o3.number}: open, pump + admixture + 3% discount, increase pending ({inc_pending.quantity_m3} m3)")

    # 4. In progress: one load exited (then 1 m³ returned by Adjustment), one on the road, one cancelled;
    #    an increase paid in full at the desk.
    o4 = confirm(order(agent_bld, bld, "24", cust=cosider, admixture=retard, dest="Hôpital Blida, bloc B"))
    w4a = exit_gate(load(o4, "8", truck1, drv1))
    load(o4, "10", truck2, drv2)  # created, not yet scanned at the gate
    w4c = load(o4, "6", truck3, drv3)
    concrete_withdrawals.cancel_withdrawal(db, w4c.id, reason="Toupie en panne au départ", actor=agent_bld)
    concrete_adjustments.create_adjustment(
        db,
        w4a.id,
        quantity_returned_m3=D("1"),
        credit_amount=D("0"),
        reason="1 m³ retourné, refusé sur chantier",
        actor=manager,
    )
    inc = concrete_changes.request_increase(db, o4.id, quantity_m3=D("5"), actor=agent_bld)
    cashdesk.record_order_payment(
        db,
        increase_id=inc.id,
        method=OrderPaymentMethod.CASH,
        amount=inc.amount_ttc,
        reference=None,
        bank=None,
        actor=cashier,
    )  # paid in full: applied
    r.add(f"{o4.number}: in progress, exited + created + cancelled loads, 1 m3 returned, +5 m3 confirmed")

    # 5. Completed, then a credit-only Adjustment by the Manager.
    o5 = confirm(order(agent_bld, bld, "16", cust=batimetal, product="B20", dest="Hangar zone industrielle"))
    exit_gate(load(o5, "8", truck1, drv1))
    w5b = exit_gate(load(o5, "8", truck1, drv2))
    concrete_adjustments.create_adjustment(
        db,
        w5b.id,
        quantity_returned_m3=D("0"),
        credit_amount=D("5000.00"),
        reason="Retard de livraison de 3h",
        actor=manager,
    )
    r.add(f"{o5.number}: completed, credit Adjustment 5 000 DA")

    # 6. Closed early after a partial delivery (credit for the rest).
    o6 = confirm(order(agent_bld, bld, "12", cust=batimetal, dest="Mur de soutènement, Larbaa"))
    exit_gate(load(o6, "6", truck2, drv2))
    concrete_changes.close_early(db, o6.id, reason="Chantier arrêté par le client", actor=manager)
    r.add(f"{o6.number}: closed early after 6 m3")

    # 7. Quantity reduced (an increase was requested then cancelled first).
    o7 = confirm(order(agent_bld, bld, "15", cust=promo, product="B25", dest="Résidence El Feth, Bt C"))
    exit_gate(load(o7, "5", truck3, drv3))
    inc_cancel = concrete_changes.request_increase(db, o7.id, quantity_m3=D("3"), actor=agent_bld)
    concrete_changes.cancel_increase(db, inc_cancel.id, agent_bld)
    concrete_changes.reduce_quantity(db, o7.id, new_quantity_m3=D("10"), reason="Dalle redimensionnée", actor=manager)
    r.add(f"{o7.number}: increase cancelled, quantity reduced 15 -> 10 m3")

    # 8. Collected by the Customer's own truck (no transport in the price).
    o8 = confirm(order(agent_bld, bld, "4", cust=fatima, product="B20", collected=True, dest="Enlèvement usine"))
    exit_gate(load(o8, "4", truck_text="05512-114-09", driver_text="Neveu de Mme Zerrouki"))
    r.add(f"{o8.number}: collected Withdrawal, completed")

    # 9. Override: partly paid, the Cashier asks, the Admin approves, the rest becomes Debt.
    o9 = order(agent_bld, bld, "3", cust=ahmed, product="B20", km=10, dest="Extension maison, Soumaa")
    cashdesk.record_order_payment(
        db,
        order_id=o9.id,
        method=OrderPaymentMethod.CASH,
        amount=D("10000.00"),
        reference=None,
        bank=None,
        actor=cashier,
    )
    req9 = cashdesk.request_override(db, o9.id, actor=cashier)
    cashdesk.approve_request(db, req9.id, reason="Client fidèle, paiement promis sous 48h", actor=admin)
    cashdesk.confirm_payment(db, o9.id, cashier)
    r.add(f"{o9.number}: confirmed with an Admin Override (customer in Debt)")

    # 10. Override granted directly by the Admin, Order still awaiting payment.
    o10 = order(agent_bld, bld, "8", cust=ahmed, product="B25", dest="Garage, Soumaa")
    cashdesk.grant_override(db, o10.id, reason="Accord exceptionnel du directeur", actor=admin)
    r.add(f"{o10.number}: awaiting payment, unused Override")

    # 10b. An Override request waiting in the Admin's À valider inbox.
    o10b = order(agent_bld, bld, "5", cust=fatima, product="B25", dest="Dalle, Ouled Yaich")
    cashdesk.request_override(db, o10b.id, actor=cashier)
    r.add(f"{o10b.number}: awaiting payment, Override request pending (À valider)")

    # 11. Oran: confirmed Order with a Paper Delivery Note (system outage) and a normal load.
    o11 = confirm(order(agent_orn, orn, "18", cust=batimetal, product="B30", km=30, dest="Port d'Oran, quai 4"))
    concrete_withdrawals.create_paper_withdrawal(
        db,
        o11.id,
        paper_number="BLP-ORN-000001",
        quantity_m3=D("8"),
        vehicle_id=truck5.id,
        driver_id=drv4.id,
        exited_at=now_utc(),
        actor=agent_orn,
    )
    exit_gate(load(o11, "10", truck4, drv4, by=agent_orn), guard_orn)
    r.add(f"{o11.number}: Oran, paper Delivery Note + gate exit, completed")

    # 12. Oran: awaiting confirmation with a Manager discount above the agent ceiling.
    o12 = order(
        manager, orn, "30", cust=cosider, product="B35", admixture=hydro, km=40, discount="10", dest="Barrage, Mascara"
    )
    r.add(f"{o12.number}: Oran, awaiting confirmation, 10% Manager discount")

    # 13. Internal Order confirmed at the cash desk with the Internal method, delivered, then an approved increase.
    o13 = order(agent_bld, bld, "10", internal="Sarl Ouali — dépôt central", product="B15", dest="Dépôt central")
    cashdesk.record_order_payment(
        db,
        order_id=o13.id,
        method=OrderPaymentMethod.INTERNAL,
        amount=D("0"),
        reference=None,
        bank=None,
        actor=cashier,
    )
    exit_gate(load(o13, "8", truck1, drv1))
    inc13 = concrete_changes.request_increase(db, o13.id, quantity_m3=D("2"), actor=agent_bld)
    concrete_changes.approve_increase(db, inc13.id, manager)
    r.add(f"{o13.number}: internal, confirmed at the cash desk, 8 m3 exited, +2 m3 approved")

    # 14. Internal Order waiting in the cash desk queue.
    o14 = order(agent_orn, orn, "5", internal="Sarl Ouali — atelier Oran", product="B20", dest="Atelier")
    r.add(f"{o14.number}: internal, awaiting the cash desk")

    return r.lines
