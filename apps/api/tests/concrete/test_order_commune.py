import pytest

from concrete.helpers import order_body, priced_plant
from oualimp.modules.geo import get_commune


def alger_commune():
    """A commune of the wilaya of Alger, as stored in the dataset."""
    from oualimp.modules.geo import wilayas

    return wilayas()[15].dairas[0].communes[0]


def test_order_on_a_commune_composes_the_destination(agent_client, db, customer):
    plant, b25, _ = priced_plant(db)
    commune = get_commune(alger_commune().code)
    body = order_body(plant, b25, customer, commune_code=commune.code, destination="Lotissement 20 logements")
    r = agent_client.post("/api/orders", json=body)
    assert r.status_code == 201, r.text
    o = r.json()
    assert o["commune_code"] == commune.code
    assert o["destination"] == f"Lotissement 20 logements, {commune.name}, {commune.daira}, {commune.wilaya_name}"


def test_commune_without_site_detail(agent_client, db, customer):
    plant, b25, _ = priced_plant(db)
    commune = get_commune(alger_commune().code)
    r = agent_client.post(
        "/api/orders", json=order_body(plant, b25, customer, commune_code=commune.code, destination=None)
    )
    assert r.json()["destination"] == f"{commune.name}, {commune.daira}, {commune.wilaya_name}"


def test_unknown_commune_refused(agent_client, db, customer):
    plant, b25, _ = priced_plant(db)
    r = agent_client.post("/api/orders", json=order_body(plant, b25, customer, commune_code=999999))
    assert (r.status_code, r.json()) == (422, {"detail": "commune_unknown"})


def test_site_detail_too_long_with_a_commune(agent_client, db, customer):
    plant, b25, _ = priced_plant(db)
    body = order_body(plant, b25, customer, commune_code=alger_commune().code, destination="x" * 121)
    assert agent_client.post("/api/orders", json=body).json() == {"detail": "destination_too_long"}


@pytest.mark.parametrize("destination", [None, " "])
def test_no_commune_needs_a_destination(agent_client, db, customer, destination):
    plant, b25, _ = priced_plant(db)
    r = agent_client.post("/api/orders", json=order_body(plant, b25, customer, destination=destination))
    assert (r.status_code, r.json()) == (422, {"detail": "destination_required"})


def test_free_text_destination_still_accepted(agent_client, db, customer):
    plant, b25, _ = priced_plant(db)
    o = agent_client.post("/api/orders", json=order_body(plant, b25, customer)).json()
    assert (o["destination"], o["commune_code"]) == ("Chantier Bab Ezzouar", None)
