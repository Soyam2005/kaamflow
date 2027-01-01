import pytest
from conftest import signed_in
from fastapi.testclient import TestClient

from app import auth, config


@pytest.fixture
def nobody(server):
    from app.main import app
    return TestClient(app)


MANAGER_ONLY = [("GET", "/api/requests"), ("GET", "/api/stats"), ("GET", "/api/rules"), ("PUT", "/api/rules"), ("POST", "/api/requests/4275/decision"), ("PUT", "/api/requests/4275/reason")]


@pytest.mark.parametrize("method,path", MANAGER_ONLY)
def test_manager_pages_are_closed(nobody, shopper, method, path):
    body = {"auto_limit": 99999, "return_days": 60, "action": "approve", "reason": "other"}
    assert nobody.request(method, path, json=body).status_code == 401
    assert shopper.request(method, path, json=body).status_code == 403


def test_every_endpoint_needs_a_sign_in(nobody):
    from app.main import app
    free = {"/api/health", "/api/login", "/api/login/demo", "/api/signup", "/api/logout", "/api/start"}
    for path, methods in app.openapi()["paths"].items():
        for method in methods:
            if path not in free:
                assert nobody.request(method, path.replace("{request_id}", "4275"), json={}).status_code == 401, path


def test_customer_sees_only_their_own_and_nothing_internal(api, shopper):
    priya = next(r["id"] for r in api.get("/api/requests?days=1&q=priya").json()["items"])
    assert shopper.get(f"/api/requests/{priya}").status_code == 404
    assert shopper.post(f"/api/requests/{priya}/reply", json={"text": "hi"}).status_code == 404
    seen = signed_in(role="customer", request_id=priya).get(f"/api/requests/{priya}").json()
    assert not {"advice", "checks", "evidence", "call"} & seen.keys()
    assert "past_refunds" not in seen["person"] and "Arjun" not in str(seen)


def test_password_sign_in_and_out(nobody):
    from app.db import Session
    with Session() as s:
        s.add(auth.User(username="meena", name="Meena", role="manager", password=auth.hash_password("a long password")))
        s.commit()
    assert nobody.post("/api/login", json={"username": "meena", "password": "wrong"}).status_code == 401
    r = nobody.post("/api/login", json={"username": " Meena", "password": "a long password"})
    assert r.status_code == 200 and "httponly" in r.headers["set-cookie"].lower()
    assert nobody.get("/api/me").json()["name"] == "Meena"
    old = nobody.cookies["kaamflow"]
    nobody.post("/api/logout")
    nobody.cookies.set("kaamflow", old)  # a copied cookie is useless after signing out
    assert nobody.get("/api/me").status_code == 401


def test_five_wrong_tries_lock(nobody):
    codes = [nobody.post("/api/login", json={"username": "ghost", "password": "x"}).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


def test_sample_accounts_can_be_turned_off(nobody, monkeypatch):
    assert nobody.post("/api/login", json={"username": "arjun", "password": ""}).status_code == 401
    monkeypatch.setattr(config, "DEMO_LOGIN", False)
    assert nobody.post("/api/login/demo", json={"role": "manager"}).status_code == 404


def new(c, username="soyam.14", name="Soyam M", password="eight chars"):
    return c.post("/api/signup", json={"name": name, "username": username, "password": password})


def test_new_customer_can_sign_up_ask_and_come_back(nobody, api):
    from test_app import until
    assert new(nobody, " Soyam.14 ").json() == {"name": "Soyam M", "role": "customer", "demo": False}
    orders = nobody.get("/api/my/orders").json()
    assert len(orders) == 4 and all(o["request_id"] is None for o in orders)
    sandals = next(o["id"] for o in orders if "sandals" in o["item"])
    rid = nobody.post("/api/requests", json={"order_id": sandals, "reason": "wrong_size", "message": "Galat size aaya, refund karo", "wants": "refund"}).json()["id"]
    until(api, rid, "refunded")
    assert api.get(f"/api/requests/{rid}").json()["sample"] is False
    nobody.post("/api/logout")
    assert nobody.post("/api/login", json={"username": "soyam.14", "password": "eight chars"}).status_code == 200
    assert nobody.get(f"/api/requests/{rid}").json()["status"] == "refunded"


def test_sign_up_never_makes_a_manager(nobody):
    nobody.post("/api/signup", json={"name": "Sneaky", "username": "sneaky", "password": "eight chars", "role": "manager"})
    assert nobody.get("/api/me").json()["role"] == "customer" and nobody.get("/api/stats").status_code == 403


@pytest.mark.parametrize("bad", [{"username": "ARJUN"}, {"username": "a b c"}, {"username": "x"}, {"password": "short"}, {"name": "   "}])
def test_bad_sign_ups_are_refused(nobody, bad):
    assert new(nobody, **{"username": "fine.name", **bad}).status_code in (409, 422)


def test_sign_up_can_be_turned_off(nobody, monkeypatch):
    monkeypatch.setattr(config, "SIGN_UP", False)
    assert new(nobody, "later").status_code == 404


def test_nobody_can_take_over_a_sample_account_with_a_password(nobody, api):
    """A person who signed up cannot be entered through the 'try it' door."""
    new(nobody, "private.one")
    order = nobody.get("/api/my/orders").json()[0]["id"]
    rid = nobody.post("/api/requests", json={"order_id": order, "reason": "wrong_size", "message": "size galat", "wants": "refund"}).json()["id"]
    assert nobody.post("/api/login/demo", json={"role": "customer", "request_id": rid}).status_code == 404
