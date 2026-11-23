import pytest

from oualimp.modules.geo import GeoError, get_commune, wilayas


def test_the_2026_division_is_complete():
    ws = wilayas()
    assert (len(ws), sum(len(w.dairas) for w in ws)) == (69, 551)
    assert sum(len(d.communes) for w in ws for d in w.dairas) == 1541
    assert [w.code for w in ws] == list(range(1, 70))
    assert (ws[15].name, ws[58].name, ws[68].name) == ("Alger", "Aflou", "El Abiodh Sidi Cheikh")


def test_get_commune_knows_its_daira_and_wilaya():
    c = get_commune(101)
    assert (c.code, c.name, c.daira, c.wilaya_code, c.wilaya_name) == (101, "Adrar", "Adrar", 1, "Adrar")


def test_unknown_commune():
    with pytest.raises(GeoError) as e:
        get_commune(999999)
    assert e.value.code == "commune_unknown"


def test_api_serves_the_tree_to_any_logged_in_user(agent_client, cashier_client):
    r = agent_client.get("/api/geo/wilayas")
    assert r.status_code == 200
    alger = r.json()[15]
    assert (alger["code"], alger["name"]) == (16, "Alger")
    bab_el_oued = next(d for d in alger["dairas"] if d["name"] == "Bab El Oued")
    assert {"code", "name", "name_ar"} <= set(bab_el_oued["communes"][0])
    assert "max-age" in r.headers["cache-control"]
    assert cashier_client.get("/api/geo/wilayas").status_code == 200
