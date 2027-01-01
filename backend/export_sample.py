"""Writes the sample data the serverless demo starts from. Run: python export_sample.py"""
import json
import os
import tempfile
import time
from pathlib import Path

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/sample.db"
os.environ["LLM_API_KEY"] = ""

from fastapi.testclient import TestClient  # noqa: E402

from app.db import Customer, Order, Request, Session  # noqa: E402
from app.main import SHOPPER, app, full  # noqa: E402
from app.seed import ITEMS, SAID  # noqa: E402

ORDER = ("id", "item", "art", "size", "packed_size", "amount", "payments", "ordered_at", "packed_at", "delivered_at", "delivery_gap_m")

with TestClient(app), Session() as s:
    now = time.time()
    person = lambda c: {"name": c.name, "since": c.since, "upi_last4": c.upi_last4, "past_orders": c.past_orders, "past_refunds": c.past_refunds}
    names = [i[0] for i in ITEMS]
    live = s.query(Request).filter(Request.closed_at.is_(None)).order_by(Request.id).all()
    data = {
        "now": now, "said": SAID, "items": [i[:2] for i in ITEMS],
        "people": {c.id: person(c) for c in s.query(Customer).filter(Customer.id < 20)},
        "me": person(s.get(Customer, SHOPPER)),
        "orders": [{k: getattr(o, k) for k in ORDER} for o in s.query(Order).filter_by(customer_id=SHOPPER)],
        "live": [full(s, r) | {"timings": r.timings, "picked": r.picked_reason, "order": {k: getattr(r.order, k) for k in ORDER}} for r in live],
        "history": [[r.id, r.order.customer_id, names.index(r.order.item), r.reason, r.amount, r.status, round(now - r.created_at), round(r.closed_at - r.created_at), int(r.needed_manager), list(r.timings.values())] for r in s.query(Request).filter(Request.closed_at.is_not(None)).order_by(Request.id)],
    }
out = Path(__file__).parents[1] / "frontend" / "public" / "sample.json"
out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print(out.stat().st_size // 1024, "KB")
