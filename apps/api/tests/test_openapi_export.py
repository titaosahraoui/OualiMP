import json
import subprocess
import sys

from fastapi.testclient import TestClient

from oualimp.config import Settings
from oualimp.main import create_app


def test_openapi_has_health_path():
    spec = create_app().openapi()
    assert "/api/health" in spec["paths"]


def test_openapi_has_customer_and_cash_desk_paths():
    paths = create_app().openapi()["paths"]
    for path in (
        "/api/customers",
        "/api/customers/{customer_id}/account",
        "/api/deposits",
        "/api/cash-closings",
    ):
        assert path in paths


def test_openapi_has_pricing_and_order_paths():
    paths = create_app().openapi()["paths"]
    for path in (
        "/api/products",
        "/api/plants/{plant_id}/price-lists",
        "/api/orders",
        "/api/orders/{order_id}/confirm-payment",
    ):
        assert path in paths


def test_export_script_prints_the_openapi_json():
    out = subprocess.run(
        [sys.executable, "-m", "oualimp.export_openapi"], capture_output=True, text=True, check=True
    ).stdout
    assert json.loads(out)["paths"].keys() == create_app().openapi()["paths"].keys()


def test_docs_and_schema_are_not_served_when_api_docs_is_off():
    """Issue #93: production does not hand out a map of the API."""
    app = create_app(Settings(api_docs=False))
    client = TestClient(app)
    for path in ("/openapi.json", "/docs", "/redoc", "/docs/oauth2-redirect"):
        assert client.get(path).status_code == 404, path
    assert "/api/health" in app.openapi()["paths"]  # export_openapi / gen:contracts still work


def test_docs_and_schema_are_served_by_default():
    client = TestClient(create_app(Settings()))
    for path in ("/openapi.json", "/docs", "/redoc"):
        assert client.get(path).status_code == 200, path
