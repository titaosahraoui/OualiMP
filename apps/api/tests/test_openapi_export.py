import json
import subprocess
import sys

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
