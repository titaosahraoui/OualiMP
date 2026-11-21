from sqlalchemy import select

from oualimp.modules.audit import AuditEvent
from oualimp.modules.identity import Plant

ZERO = "00000000-0000-0000-0000-000000000000"


def plant_of(db, code="P1"):
    p = db.scalar(select(Plant).where(Plant.code == code))
    if p is None:
        p = Plant(code=code, name=f"Centrale {code}")
        db.add(p)
        db.flush()
    return p


def truck(db, **kw):
    body = {
        "kind": "mixer_truck",
        "ownership": "owned",
        "plate": "12345-116-16",
        "label": "Toupie 1",
        "capacity_m3": "8.00",
        "home_plant_id": str(plant_of(db).id),
    }
    body.update(kw)
    return body


def lessor(client, name="Loueur SARL"):
    r = client.post("/api/fleet/lessors", json={"name": name, "phone": "0555123456"})
    assert r.status_code == 201, r.text
    return r.json()


def audited(db, action):
    return db.scalars(select(AuditEvent).where(AuditEvent.action == action)).all()
