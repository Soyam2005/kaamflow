"""Sample data: eight weeks of closed requests, four waiting for a manager, and one shopper to try."""
import random
import time

from sqlalchemy import text

from .auth import User
from .db import Base, Customer, Event, Order, Request, Rules, Session, engine

DAY = 86400
NAMES = ["Meera Joshi", "Imran Shaikh", "Kavya Rao", "Aman Gupta", "Sana Ali", "Neha Kulkarni", "Vikram Singh", "Ayesha Siddiqui", "Karthik Iyer", "Pooja Desai", "Harpreet Kaur", "Arnab Ghosh"]
ITEMS = [("Cotton kurta, green", "kurta", 1299), ("Kolhapuri sandals", "sandal", 1150), ("Silk saree, maroon", "saree", 5200), ("Block print scarf", "scarf", 649), ("Linen shirt, white", "kurta", 1850), ("Cotton saree, red", "saree", 2350)]
REASONS = [("wrong_size", 33), ("damaged", 23), ("not_arrived", 21), ("changed_mind", 15), ("charged_twice", 8)]
SAID = {
    "wrong_size": "Size galat aaya hai, paisa wapas kar do.",
    "damaged": "The cloth has a stain on it. Please refund.",
    "not_arrived": "Parcel abhi tak nahi aaya.",
    "changed_mind": "Colour pasand nahi aaya, return karna hai.",
    "charged_twice": "I was charged twice for this order.",
}
TORN = "data:image/svg+xml;utf8," + "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 320 180'><rect width='320' height='180' fill='%23F1EADB'/><path d='M0 30h320v110H0z' fill='%238C1F33'/><path d='M0 118h320v14H0z' fill='%23D9A441'/><path d='M178 140l-12-44 10 12 4-30 9 34 10-10-9 38z' fill='%23F1EADB'/><path d='M166 96l10 12 4-30 9 34 10-10' fill='none' stroke='%23FAF6EC' stroke-width='2'/></svg>"


def add_sample_orders(s, customer_id: int, now: float) -> None:
    """Gives a new account something to try: each order has a different problem waiting in our records."""
    # item, art, size, packed size, amount, payments, days since ordered / packed / delivered
    for item, art, size, packed, amount, pays, a, b, d in [
        ("Cotton kurta, blue", "kurta", "M", "L", 2499, 1, 5, 4, 2),
        ("Kolhapuri sandals", "sandal", "8", "7", 1150, 1, 7, 6, 3),
        ("Block print scarf", "scarf", "Free", "Free", 649, 2, 9, 8, 4),
        ("Cotton saree, red", "saree", "Free", "Free", 2350, 1, 18, 17, 13),
    ]:
        s.add(Order(customer_id=customer_id, item=item, art=art, size=size, packed_size=packed, amount=amount, payments=pays, ordered_at=now - a * DAY, packed_at=now - b * DAY, delivered_at=now - d * DAY - 600))


def closed_requests(rng: random.Random, now: float, order_id: int, first_id: int):
    """About 45 a day for 56 days, oldest first."""
    times = []
    for d in range(56):
        n = round(45 + 9 * ((d * 3) % 7 - 3) / 3 + rng.randint(-4, 4) + (55 - d) * -0.15)
        times += [now - d * DAY - 3000 - rng.random() * (DAY - 3000) for _ in range(n)]
    times.sort()
    for i, at in enumerate(times):
        item, art, amount = rng.choice(ITEMS)
        reason = rng.choices([r[0] for r in REASONS], [r[1] for r in REASONS])[0]
        manager = amount > 2000 or rng.random() < 0.08
        if manager and rng.random() > 0.45:
            item, art, amount = ITEMS[rng.choice([0, 1, 3, 4])]
            manager = False
        status = "rejected" if manager and rng.random() < 0.45 else "replaced" if rng.random() < 0.17 else "refunded"
        t = {"read": round(rng.uniform(2, 6), 1), "order": round(rng.uniform(7, 15), 1), "rules": round(rng.uniform(4, 8), 1)}
        if status == "refunded":
            t["bank"] = round(rng.uniform(120, 220), 1)
        took = sum(t.values()) + (rng.uniform(300, 1700) if manager else 0)
        yield dict(id=first_id + i, order_id=order_id + i, who=rng.randint(1, len(NAMES)), item=item, art=art, amount=amount, reason=reason, manager=manager, status=status, timings=t, created=at, closed=at + took)


def seed(engine_runner) -> None:
    Base.metadata.create_all(engine)
    now = time.time()
    with Session() as s:
        if s.get(Rules, 1):
            return
        s.add(Rules(id=1, auto_limit=2000, return_days=7))
        rng = random.Random(7)
        for i, n in enumerate(NAMES, 1):
            s.add(Customer(id=i, name=n, since=now - rng.randint(200, 1500) * DAY, upi_last4=str(rng.randint(1000, 9999)), past_orders=rng.randint(2, 30), past_refunds=rng.randint(0, 3)))
        people = [(20, "Priya Nair", 1030, "4821", 14, 1), (21, "Rohan Verma", 610, "7305", 9, 0), (22, "Fatima Khan", 420, "1968", 6, 0), (23, "Dev Patel", 890, "5540", 21, 4), (24, "Ananya Iyer", 700, "8812", 11, 1)]
        for i, n, d, u, po, pr in people:
            s.add(Customer(id=i, name=n, since=now - d * DAY, upi_last4=u, past_orders=po, past_refunds=pr))
        s.flush()
        # Sample accounts have no password. They only work with the "try it" buttons.
        s.add(User(username="arjun", name="Arjun Mehta", role="manager"))
        for i, n, *_ in people:
            s.add(User(username=n.split()[0].lower(), name=n, role="customer", customer_id=i))
        s.flush()

        rows = list(closed_requests(rng, now, 60001, 2001))
        for r in rows:
            s.add(Order(id=r["order_id"], customer_id=r["who"], item=r["item"], art=r["art"], size="M", packed_size="L" if r["reason"] == "wrong_size" else "M", amount=r["amount"], payments=2 if r["reason"] == "charged_twice" else 1, ordered_at=r["created"] - 6 * DAY, packed_at=r["created"] - 5 * DAY, delivered_at=r["created"] - 2 * DAY))
        s.flush()
        for r in rows:
            s.add(Request(id=r["id"], order_id=r["order_id"], message=SAID[r["reason"]], picked_reason=r["reason"], reason=r["reason"], wants="replacement" if r["status"] == "replaced" else "refund", amount=r["amount"], status=r["status"], timings=r["timings"], needed_manager=r["manager"], created_at=r["created"], updated_at=r["closed"], closed_at=r["closed"]))
        s.flush()

        # size, packed size, amount, payments, days since ordered / packed / delivered, courier distance
        orders = [
            (71834, 20, "Cotton kurta, blue", "kurta", "M", "L", 2499, 1, 5, 4, 2, 20),
            (71790, 21, "Silk saree, maroon", "saree", "Free", "Free", 5200, 1, 6, 5, 1, 15),
            (71762, 22, "Festive lehenga, pink", "saree", "S", "S", 3150, 1, 7, 6, 1, 2100),
            (71455, 23, "Linen shirt set", "kurta", "L", "L", 2080, 1, 15, 14, 10, 30),
            (71902, 24, "Cotton kurta, blue", "kurta", "M", "L", 2499, 1, 5, 4, 2, 20),
            (71877, 24, "Kolhapuri sandals", "sandal", "8", "7", 1150, 1, 7, 6, 3, 25),
            (71640, 24, "Block print scarf", "scarf", "Free", "Free", 649, 2, 9, 8, 4, 10),
            (71512, 24, "Cotton saree, red", "saree", "Free", "Free", 2350, 1, 18, 17, 13, 10),
        ]
        for i, c, item, art, sz, pk, amt, pay, a, b, d, gap in orders:
            s.add(Order(id=i, customer_id=c, item=item, art=art, size=sz, packed_size=pk, amount=amt, payments=pay, ordered_at=now - a * DAY, packed_at=now - b * DAY, delivered_at=now - d * DAY - 600, delivery_gap_m=gap))
        s.flush()
        first = rows[-1]["id"] + 1
        waiting = [
            (71834, "Bhai order galat aaya. Size M manga tha, L mila. Paisa wapas karo.", "wrong_size", None, 18),
            (71790, "Saree ka border phata hua hai. Photo bhej raha hoon, refund chahiye.", "damaged", TORN, 12),
            (71762, "पार्सल अभी तक नहीं मिला, लेकिन ऐप में डिलीवर दिखा रहा है। पैसे वापस कर दीजिए।", "not_arrived", None, 7),
            (71455, "Shirt is too tight. I was travelling so I could not return it in time. Please refund.", "wrong_size", None, 2),
        ]
        for i, (o, msg, why, photo, ago) in enumerate(waiting):
            at = now - ago * 60
            s.add(Request(id=first + i, order_id=o, message=msg, picked_reason=why, photo=photo, wants="refund", amount=next(x[6] for x in orders if x[0] == o), status="checking", created_at=at, updated_at=at, due_at=at + 30 * 60))
        s.commit()
        if engine.dialect.name == "postgresql":
            for t in ("customers", "orders", "requests"):
                s.execute(text(f"SELECT setval(pg_get_serial_sequence('{t}','id'), (SELECT max(id) FROM {t}))"))
            s.commit()

    # These four go through the real workflow, then their times are moved back.
    for i, w in enumerate(waiting):
        engine_runner.run(first + i)
        with Session() as s:
            at = now - w[4] * 60
            for e, gap in zip(s.query(Event).filter_by(request_id=first + i).order_by(Event.id), (4, 15, 21)):
                e.at = at + gap
            r = s.get(Request, first + i)
            r.updated_at, r.timings = at + 21, {"read": 4.0, "order": 11.0, "rules": 6.0}
            s.commit()
