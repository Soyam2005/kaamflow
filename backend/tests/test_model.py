import csv
from pathlib import Path

from app import config, reader
from app.training import messages, real

ROOT = Path(__file__).parents[1]


def load(path):
    return list(csv.DictReader((ROOT / path).open(encoding="utf-8")))


OURS, REVIEWS, PRACTICE = load("evals/messages.csv"), load("evals/real_reviews.csv"), load("data/real_practice.csv")


def right(rows):
    got = [(reader.by_model(r["message"]), r["reason"]) for r in rows]
    return sum(out["reason"] == want for out, want in got) / len(got)


def test_nothing_is_in_both_practice_and_test():
    practice = {m[0].lower() for m in messages()} | {m[0].lower() for m in real()}
    assert not practice & {r["message"].lower() for r in OURS + REVIEWS}
    assert not {r["product"] for r in PRACTICE} & {r["product"] for r in REVIEWS}


def test_it_has_not_got_worse():
    """Floors a little under the measured scores, so a bad change to the practice data is caught."""
    assert right(REVIEWS) >= 0.63
    assert right(OURS) >= 0.80


def test_poor_quality_goes_to_a_manager(api, shopper):
    from test_app import until
    rid = shopper.post("/api/requests", json={"order_id": 71512, "reason": "not_as_shown", "message": "Very poor quality, not like the picture", "wants": "refund"}).json()["id"]
    r = until(api, rid, "waiting")
    assert r["reason"] == "not_as_shown" and r["evidence"]["proof"] == "unclear" and r["needed_manager"]
    api.post(f"/api/requests/{rid}/decision", json={"action": "reject", "note": "Please send a photo"})
    until(api, rid, "rejected")
