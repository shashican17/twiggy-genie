import importlib.util
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from twiggy_common.app import create_app

ROOT = Path(__file__).parents[1]


def load(service):
    spec = importlib.util.spec_from_file_location(
        service.replace("-", "_"), ROOT / "services" / service / "app" / "main.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("service", ["commerce-api", "mcp-server", "genie-agent"])
def test_liveness(service):
    with TestClient(load(service).app) as client:
        assert client.get("/health/live").json() == {"status": "ok", "service": service}


def test_not_ready_when_dependency_fails():
    async def broken():
        raise ConnectionError("secret-host:27017")

    res = TestClient(create_app("x", ready=broken)).get("/health/ready")
    assert res.status_code == 503
    assert "secret-host" not in res.text


def test_correlation_id_is_kept_or_replaced():
    client = TestClient(create_app("x"))
    header = "x-correlation-id"
    assert client.get("/health/live", headers={header: "abc-1"}).headers[header] == "abc-1"
    assert client.get("/health/live", headers={header: "bad id!"}).headers[header] != "bad id!"


def test_errors_use_one_envelope():
    res = TestClient(create_app("x")).get("/missing")
    assert res.json()["error"]["code"] == "http_error"


def test_seed_data_integrity():
    seed = ROOT / "data" / "seed"
    restaurants = json.loads((seed / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((seed / "dishes.json").read_text(encoding="utf-8"))
    ids = {r["id"] for r in restaurants}
    assert (len(restaurants), len(ids)) == (120, 120)
    assert (len(dishes), len({d["id"] for d in dishes})) == (3000, 3000)
    assert all(d["restaurant_id"] in ids for d in dishes)
