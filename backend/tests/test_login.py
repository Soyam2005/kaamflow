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
        s.add(auth.User(username="meena", name="Meena", role="customer", password=auth.hash_password("a long password")))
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
    assert new(nobody, " Soyam.14 ").json() == {"name": "Soyam M", "role": "customer", "demo": False, "view": False}
    orders = nobody.get("/api/my/orders").json()
    assert len(orders) == 4 and all(o["request"] is None for o in orders)
    sandals = next(o["id"] for o in orders if "sandals" in o["item"])
    rid = nobody.post("/api/requests", json={"order_id": sandals, "reason": "wrong_size", "message": "Galat size aaya, refund karo", "wants": "refund"}).json()["id"]
    until(api, rid, "refunded")
    assert api.get(f"/api/requests/{rid}").json()["sample"] is False
    nobody.post("/api/logout")
    assert nobody.post("/api/login", json={"username": "soyam.14", "password": "eight chars"}).status_code == 200
    assert nobody.get(f"/api/requests/{rid}").json()["status"] == "refunded"
    listed = next(o["request"] for o in nobody.get("/api/my/orders").json() if o["id"] == sandals)
    assert (listed["id"], listed["status"], listed["amount"]) == (rid, "refunded", 1150)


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


@pytest.fixture
def owner(server, monkeypatch):
    """A shop with a real manager, as on the live site. Removed afterwards."""
    from app.db import Session
    from app.main import app
    monkeypatch.setattr(config, "MANAGER_USERNAME", "boss")
    monkeypatch.setattr(config, "MANAGER_PASSWORD", "a good long one")
    auth.add_owner()
    c = TestClient(app)
    assert c.post("/api/login", json={"username": "boss", "password": "a good long one"}).json()["view"] is False
    yield c
    with Session() as s:
        u = s.scalar(auth.select(auth.User).where(auth.User.username == "boss"))
        s.execute(auth.delete(auth.Login).where(auth.Login.user_id == u.id))
        s.delete(u)
        s.commit()


def waiting_request(c, name):
    from test_app import until
    new(c, name)
    order = c.get("/api/my/orders").json()[0]["id"]
    rid = c.post("/api/requests", json={"order_id": order, "reason": "wrong_size", "message": "size galat aaya", "wants": "refund"}).json()["id"]
    return until(c, rid, "waiting")["id"]


def test_visitors_look_but_only_the_owner_changes(owner, nobody, api):
    visitor = signed_in(role="manager")
    assert visitor.get("/api/me").json()["view"] is True and nobody.get("/api/start").json()["view"] is True
    assert visitor.get("/api/requests").status_code == visitor.get("/api/stats").status_code == visitor.get("/api/rules").status_code == 200
    rid = waiting_request(nobody, "owner.test")
    for method, path, body in [("POST", f"/api/requests/{rid}/decision", {"action": "approve"}), ("POST", f"/api/requests/{rid}/decision", {"action": "ask", "note": "hi"}), ("PUT", f"/api/requests/{rid}/reason", {"reason": "other"}), ("PUT", "/api/rules", {"auto_limit": 99999, "return_days": 60})]:
        assert visitor.request(method, path, json=body).status_code == 403
        assert api.request(method, path, json=body).status_code == 403  # a session from before is held back too
    assert owner.post(f"/api/requests/{rid}/decision", json={"action": "approve"}).status_code == 200


def test_visitors_never_see_real_peoples_requests(owner, nobody):
    visitor, rid = signed_in(role="manager"), waiting_request(nobody, "private.two")
    ids = lambda c: [r["id"] for r in c.get("/api/requests?status=waiting&limit=100").json()["items"]]
    assert rid in ids(owner) and rid not in ids(visitor)
    assert visitor.get(f"/api/requests/{rid}").status_code == 404 and owner.get(f"/api/requests/{rid}").status_code == 200
    assert visitor.get("/api/stats").json()["waiting"]["count"] == len(ids(visitor))


def test_owner_settings_are_safe(server, monkeypatch, nobody):
    monkeypatch.setattr(config, "MANAGER_PASSWORD", "short")
    with pytest.raises(SystemExit):
        auth.add_owner()
    monkeypatch.setattr(config, "MANAGER_PASSWORD", "a good long one")
    monkeypatch.setattr(config, "MANAGER_USERNAME", "arjun")
    with pytest.raises(SystemExit):
        auth.add_owner()
    monkeypatch.setattr(config, "MANAGER_USERNAME", "theowner")
    assert new(nobody, "theowner").status_code == 409


def test_changing_the_owner_password_signs_out_the_old_one(owner, monkeypatch, nobody):
    monkeypatch.setattr(config, "MANAGER_PASSWORD", "another long one")
    auth.add_owner()
    assert owner.get("/api/me").status_code == 401
    assert nobody.post("/api/login", json={"username": "boss", "password": "another long one"}).status_code == 200
