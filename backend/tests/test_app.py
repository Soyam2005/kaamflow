"""The whole path through the API, with the sample data."""
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import signed_in


def waiting(api, name):
    return next(r for r in api.get("/api/requests?status=waiting").json()["items"] if r["customer"] == name)


def until(api, rid, *states, seconds=10):
    end = time.time() + seconds
    while time.time() < end:
        r = api.get(f"/api/requests/{rid}").json()
        if r["status"] in states and (r["closed_at"] or r["status"] in ("waiting", "asked")):
            return r
        time.sleep(0.05)
    raise AssertionError(r["status"])


def transfers(order_id):
    from app.db import Session, Transfer
    with Session() as s:
        return s.query(Transfer).filter_by(key=f"refund-order-{order_id}").count()


def test_four_wait_with_the_right_advice(api):
    got = {r["customer"]: r["call"] for r in api.get("/api/requests?status=waiting").json()["items"]}
    assert got == {"Priya Nair": "approve", "Rohan Verma": "approve", "Fatima Khan": "check", "Dev Patel": "reject"}


def test_small_proven_refund_needs_nobody(api, shopper):
    rid = shopper.post("/api/requests", json={"order_id": 71877, "reason": "wrong_size", "message": "Size 8 manga tha, 7 aaya. Refund karo", "wants": "refund"}).json()["id"]
    r = until(api, rid, "refunded")
    assert r["decision"] is None and transfers(71877) == 1
    assert [e["step"] for e in r["events"]] == ["read", "order", "rules", "paid", "told"]


def test_second_request_for_an_order_is_refused(api, shopper):
    assert shopper.post("/api/requests", json={"order_id": 71877, "reason": "wrong_size", "message": "again please", "wants": "refund"}).status_code == 409


def test_ask_reply_then_approve(api):
    rid = waiting(api, "Fatima Khan")["id"]
    assert api.post(f"/api/requests/{rid}/decision", json={"action": "ask", "note": ""}).status_code == 422
    assert api.post(f"/api/requests/{rid}/decision", json={"action": "ask", "note": "Did a neighbour take it?"}).json()["status"] == "asked"
    assert signed_in(role="customer", request_id=rid).post(f"/api/requests/{rid}/reply", json={"text": "Nahi, maine sabse pucha"}).json()["status"] == "waiting"
    api.post(f"/api/requests/{rid}/decision", json={"action": "approve"})
    until(api, rid, "refunded")


def test_unclear_message_goes_to_a_manager_who_can_correct_it(api, shopper):
    from app import reader, workflow
    text = "zxcv qwerty 123"
    rid = shopper.post("/api/requests", json={"order_id": 71640, "reason": "other", "message": text, "wants": "refund"}).json()["id"]
    r = until(api, rid, "waiting")
    assert r["advice"]["call"] == "check" and "not sure" in r["advice"]["need"]
    r = api.put(f"/api/requests/{rid}/reason", json={"reason": "charged_twice"}).json()
    assert r["advice"]["call"] == "approve" and r["evidence"]["proof"] == "yes" and r["status"] == "waiting"
    assert workflow.corrections() == [(text, "charged_twice")]
    reader.train(workflow.corrections())  # what a restart does
    assert reader.by_model(text)["reason"] == "charged_twice"
    reader.train()
    api.post(f"/api/requests/{rid}/decision", json={"action": "approve"})
    until(api, rid, "refunded")


def test_twenty_clicks_pay_once(api):
    r = waiting(api, "Priya Nair")
    with ThreadPoolExecutor(20) as pool:
        codes = list(pool.map(lambda _: api.post(f"/api/requests/{r['id']}/decision", json={"action": "approve"}).status_code, range(20)))
    assert codes.count(200) == 1 and codes.count(409) == 19
    until(api, r["id"], "refunded")
    assert transfers(r["order_id"]) == 1


def test_reject_sends_no_money(api):
    r = waiting(api, "Dev Patel")
    api.post(f"/api/requests/{r['id']}/decision", json={"action": "reject", "note": "It came back on day 10."})
    assert until(api, r["id"], "rejected")["note"] == "It came back on day 10."
    assert transfers(r["order_id"]) == 0


def test_cannot_open_someone_elses_order(api, shopper):
    assert shopper.post("/api/requests", json={"order_id": 71834, "reason": "wrong_size", "message": "refund", "wants": "refund"}).status_code == 404


@pytest.mark.parametrize("q,n", [("priya", 1), ("OD-71834", 1), ("%", 0), ("nobody", 0)])
def test_search(api, q, n):
    assert api.get("/api/requests", params={"q": q, "days": 1}).json()["counts"]["all"] == n


def test_stats_add_up(api):
    s = api.get("/api/stats?days=7").json()
    assert s["now"]["total"] == sum(s["now"]["reasons"].values()) == api.get("/api/requests?days=7").json()["counts"]["all"]


def test_new_limit_is_used(api, shopper):
    api.put("/api/rules", json={"auto_limit": 2500, "return_days": 7})
    rid = shopper.post("/api/requests", json={"order_id": 71902, "reason": "wrong_size", "message": "Galat size aaya, paisa wapas", "wants": "refund"}).json()["id"]
    assert until(api, rid, "refunded")["decision"] is None
    api.put("/api/rules", json={"auto_limit": 2000, "return_days": 7})
