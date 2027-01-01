"""The API. Run with: uvicorn app.main:app --reload"""
import mimetypes
import os
import re
import statistics
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import BackgroundTasks, Cookie, Depends, FastAPI, HTTPException, Query, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select

from . import auth, config, reader, workflow
from .db import Base, Customer, Event, Order, Request, Rules, Session, engine, log
from .seed import seed

DAY = 86400
SHOPPER = 24  # the sample customer behind the "try it" button


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    if engine.dialect.name == "postgresql":
        from langgraph.checkpoint.postgres import PostgresSaver
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool

        pool = ConnectionPool(config.DATABASE_URL.replace("postgres://", "postgresql://", 1), open=True, kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row})
        saver, close = PostgresSaver(pool), pool.close
    else:
        import sqlite3

        from langgraph.checkpoint.sqlite import SqliteSaver

        conn = sqlite3.connect(engine.url.database + ".steps", check_same_thread=False)
        saver, close = SqliteSaver(conn), conn.close
    saver.setup()
    learned = workflow.corrections()
    reader.train(learned)
    app.state.learned = len(learned)
    app.state.engine = workflow.Engine(saver)
    if os.getenv("SEED", "1") == "1":
        delays = config.STEP_DELAY, config.BANK_DELAY
        config.STEP_DELAY = config.BANK_DELAY = 0
        seed(app.state.engine)
        config.STEP_DELAY, config.BANK_DELAY = delays
    auth.add_owner()
    app.state.recovered = app.state.engine.recover()
    yield
    close()


app = FastAPI(title="KaamFlow", version="2.0", lifespan=lifespan)


@app.middleware("http")
async def headers(request, call_next):
    r = await call_next(request)
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["X-Frame-Options"] = "DENY"
    r.headers["Referrer-Policy"] = "same-origin"
    if request.url.path.startswith("/api/"):
        r.headers["Cache-Control"] = "no-store"
    return r


def brief(r: Request) -> dict:
    return {
        "id": r.id, "order_id": r.order_id, "customer": r.order.customer.name, "item": r.order.item, "reason": r.reason,
        "amount": r.amount, "status": r.status, "wants": r.wants, "created_at": r.created_at, "updated_at": r.updated_at,
        "due_at": r.due_at, "call": (r.advice or {}).get("call"),
    }


def order_json(o: Order) -> dict:
    return {"id": o.id, "item": o.item, "art": o.art, "size": o.size, "amount": o.amount, "delivered_at": o.delivered_at}


def full(s, r: Request) -> dict:
    c = r.order.customer
    events = s.scalars(select(Event).where(Event.request_id == r.id).order_by(Event.at, Event.id))
    return brief(r) | {
        "message": r.message, "photo": r.photo, "english": (r.reading or {}).get("english"), "reading": {k: (r.reading or {}).get(k) for k in ("reason", "sure", "corrected")} if r.reading else None, "evidence": r.evidence, "checks": r.checks,
        "advice": r.advice, "needed_manager": r.needed_manager, "decision": r.decision, "note": r.note, "closed_at": r.closed_at, "order": order_json(r.order),
        "person": {"name": c.name, "since": c.since, "upi_last4": c.upi_last4, "past_orders": c.past_orders, "past_refunds": c.past_refunds},
        "sample": bool(s.scalar(select(auth.User.id).where(auth.User.customer_id == c.id, auth.User.password.is_(None)))),
        "events": [{"step": e.step, "text": e.text, "at": e.at} for e in events],
    }


def for_customer(s, r: Request) -> dict:
    """What a customer may see: no advice, checks, evidence, log details or staff names."""
    d = full(s, r)
    for k in ("advice", "checks", "evidence", "english", "reading", "call", "due_at", "sample"):
        d.pop(k)
    d["person"] = {"name": d["person"]["name"], "upi_last4": d["person"]["upi_last4"]}
    d["events"] = [e if e["step"].startswith(("ask", "reply")) else {**e, "text": ""} for e in d["events"] if e["step"] != "restart"]
    return d


def seen_by(u: auth.User) -> list:
    """Visitors looking around never see requests from people who made their own account."""
    if not auth.view_only(u):
        return []
    real = select(auth.User.customer_id).where(auth.User.password.is_not(None), auth.User.customer_id.is_not(None))
    return [Request.order_id.in_(select(Order.id).where(Order.customer_id.not_in(real)))]


def need(s, request_id: int) -> Request:
    r = s.get(Request, request_id)
    if not r:
        raise HTTPException(404, "We could not find that request.")
    return r


@app.get("/api/health")
def health():
    return {"ok": True, "database": engine.dialect.name, "reader": "llm" if config.LLM_API_KEY and config.LLM_MODEL else "own model", "corrections_learned": app.state.learned, "continued_after_restart": app.state.recovered}


# ---- sign-in --------------------------------------------------------------

def who(u: auth.User) -> dict:
    return {"name": u.name, "role": u.role, "demo": config.DEMO_LOGIN and u.password is None, "view": auth.view_only(u)}


class SignIn(BaseModel):
    username: str = Field(max_length=80)
    password: str = Field(max_length=200)


@app.post("/api/login")
def login(body: SignIn, response: Response):
    u = auth.check_password(body.username, body.password)
    auth.start(response, u)
    return who(u)


class SignUp(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    username: str = Field(min_length=3, max_length=30)
    password: str = Field(min_length=8, max_length=200)


@app.post("/api/signup", status_code=201)
def signup(body: SignUp, response: Response):
    if not config.SIGN_UP:
        raise HTTPException(404, "New accounts are turned off.")
    name, username = " ".join(body.name.split()), body.username.strip().lower()
    if len(name) < 2:
        raise HTTPException(422, "Enter your name.")
    if not re.fullmatch(r"[a-z0-9._]{3,30}", username):
        raise HTTPException(422, "Use 3 to 30 letters, numbers, dots or underscores for the user name.")
    u = auth.create_customer(username, name, body.password)
    auth.start(response, u)
    return who(u)


class Try(BaseModel):
    role: Literal["manager", "customer"] = "customer"
    request_id: int | None = None  # sign in as the sample customer behind this request


@app.post("/api/login/demo")
def login_demo(body: Try, response: Response):
    if not config.DEMO_LOGIN:
        raise HTTPException(404, "Sample accounts are turned off.")
    with Session() as s:
        q = select(auth.User).where(auth.User.password.is_(None), auth.User.role == body.role)
        if body.role == "customer":
            q = q.where(auth.User.customer_id == (need(s, body.request_id).order.customer_id if body.request_id else SHOPPER))
        u = s.scalar(q)
    if not u:
        raise HTTPException(404, "There is no sample account for this customer.")
    auth.start(response, u)
    return who(u)


@app.post("/api/logout")
def logout(response: Response, kaamflow: str | None = Cookie(None)):
    auth.stop(response, kaamflow)
    return {"ok": True}


@app.get("/api/start")
def start_page():
    with Session() as s:
        owner = s.scalar(select(auth.User.id).where(auth.User.role == "manager", auth.User.password.is_not(None)).limit(1))
    return {"demo": config.DEMO_LOGIN, "signup": config.SIGN_UP, "view": owner is not None}


@app.get("/api/me")
def me(u: auth.User = Depends(auth.anyone)):
    return who(u)


# ---- customer -------------------------------------------------------------

@app.get("/api/my/orders")
def my_orders(u: auth.User = Depends(auth.customer)):
    with Session() as s:
        orders = s.scalars(select(Order).where(Order.customer_id == u.customer_id).order_by(Order.delivered_at.desc())).all()
        newest = select(func.max(Request.id)).where(Request.order_id.in_([o.id for o in orders])).group_by(Request.order_id)
        latest = {r.order_id: r for r in s.scalars(select(Request).where(Request.id.in_(newest)))}
        mine = lambda r: {"id": r.id, "status": r.status, "wants": r.wants, "amount": r.amount, "updated_at": r.updated_at}
        return [order_json(o) | {"request": mine(latest[o.id]) if o.id in latest else None} for o in orders]


class NewRequest(BaseModel):
    order_id: int
    reason: Literal["wrong_size", "damaged", "not_as_shown", "not_arrived", "other"]
    message: str = Field(min_length=3, max_length=1000)
    wants: Literal["refund", "replacement", "person"]
    photo: str | None = Field(None, max_length=900_000, pattern=r"^data:image/(jpeg|png|webp);base64,[A-Za-z0-9+/=]+$")


@app.post("/api/requests", status_code=201)
def create(body: NewRequest, tasks: BackgroundTasks, u: auth.User = Depends(auth.customer)):
    with Session() as s:
        o = s.scalar(select(Order).where(Order.id == body.order_id, Order.customer_id == u.customer_id).with_for_update(of=Order))
        if not o:
            raise HTTPException(404, "We could not find that order.")
        if s.scalar(select(Request.id).where(Request.order_id == o.id, Request.status != "rejected")):
            raise HTTPException(409, "You already have a request for this order.")
        r = Request(order_id=o.id, message=body.message.strip(), picked_reason=body.reason, reason=body.reason, wants=body.wants, photo=body.photo, amount=o.amount)
        s.add(r)
        s.commit()
        tasks.add_task(app.state.engine.run, r.id)
        return {"id": r.id}


@app.get("/api/requests/{request_id}")
def one(request_id: int, u: auth.User = Depends(auth.anyone)):
    with Session() as s:
        if u.role == "manager":
            r = need(s, request_id)
            if not s.scalar(select(Request.id).where(Request.id == r.id, *seen_by(u))):
                raise HTTPException(404, "We could not find that request.")
            return full(s, r)
        return for_customer(s, mine(s, request_id, u))


def mine(s, request_id: int, u: auth.User) -> Request:
    r = need(s, request_id)
    if r.order.customer_id != u.customer_id:
        raise HTTPException(404, "We could not find that request.")
    return r


class Reply(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


@app.post("/api/requests/{request_id}/reply")
def reply(request_id: int, body: Reply, u: auth.User = Depends(auth.customer)):
    with Session() as s:
        r = mine(s, request_id, u)
        if r.status != "asked":
            raise HTTPException(409, "There is no open question on this request.")
        n = s.scalar(select(func.count()).select_from(Event).where(Event.request_id == r.id, Event.step.like("reply%")))
        log(s, r.id, f"reply{n + 1}", f"{r.order.customer.name.split()[0]} replied: {body.text.strip()}")
        r.status, r.updated_at = "waiting", time.time()
        r.due_at = time.time() + config.DECISION_MINUTES * 60
        s.commit()
        return for_customer(s, r)


# ---- manager --------------------------------------------------------------

class Decision(BaseModel):
    action: Literal["approve", "reject", "ask"]
    note: str = Field("", max_length=1000)


@app.post("/api/requests/{request_id}/decision")
def decision(request_id: int, body: Decision, tasks: BackgroundTasks, u: auth.User = Depends(auth.decider)):
    note = body.note.strip()
    if body.action != "approve" and not note:
        raise HTTPException(422, "Write a short note for the customer.")
    with Session() as s:
        r = need(s, request_id)
        if body.action == "ask":
            if r.status != "waiting":
                raise HTTPException(409, "This request is not waiting for you.")
            n = s.scalar(select(func.count()).select_from(Event).where(Event.request_id == r.id, Event.step.like("ask%")))
            log(s, r.id, f"ask{n + 1}", f"Manager asked: {note}")
            r.status, r.updated_at = "asked", time.time()
            s.commit()
            return full(s, r)
    if not workflow.decide(request_id, body.action, note, u.name):
        raise HTTPException(409, "Someone already decided this request.")
    tasks.add_task(app.state.engine.run, request_id)
    with Session() as s:
        return full(s, need(s, request_id))


class Reason(BaseModel):
    reason: Literal["wrong_size", "damaged", "not_as_shown", "not_arrived", "charged_twice", "changed_mind", "other"]


@app.put("/api/requests/{request_id}/reason")
def change_reason(request_id: int, body: Reason, u: auth.User = Depends(auth.decider)):
    with Session() as s:
        r = need(s, request_id)
        if r.status not in ("waiting", "asked") or r.decision:
            raise HTTPException(409, "This request is not waiting for you.")
        workflow.correct(s, r, body.reason, u.name)
        s.commit()
        return full(s, r)


GROUPS = {"waiting": ["waiting"], "checking": ["checking", "sending", "asked"], "refunded": ["refunded"], "replaced": ["replaced"], "rejected": ["rejected"]}


@app.get("/api/requests")
def many(days: int = Query(1, ge=1, le=90), status: str = "all", q: str = Query("", max_length=80), limit: int = Query(9, ge=1, le=100), u: auth.User = Depends(auth.manager)):
    with Session() as s:
        base = select(Request).join(Order, Request.order_id == Order.id).join(Customer, Order.customer_id == Customer.id).where(*seen_by(u))
        if status != "waiting":
            base = base.where(Request.created_at >= time.time() - days * DAY)
        if q.strip():
            word = q.strip().upper().removeprefix("KF-").removeprefix("OD-")
            match = [Customer.name.icontains(q.strip(), autoescape=True)]
            if word.isdigit():
                match += [Request.id == int(word), Order.id == int(word)]
            base = base.where(or_(*match))
        counts = dict(s.execute(base.with_only_columns(Request.status, func.count()).group_by(Request.status)).all())
        groups = {k: sum(counts.get(x, 0) for x in v) for k, v in GROUPS.items()}
        groups["all"] = sum(groups.values())
        if status in GROUPS:
            base = base.where(Request.status.in_(GROUPS[status]))
        order = Request.due_at.asc() if status == "waiting" else Request.created_at.desc()
        return {"items": [brief(r) for r in s.scalars(base.order_by(order).limit(limit))], "counts": groups}


def _window(s, start: float, end: float, only: list) -> dict:
    rows = s.execute(select(Request.status, Request.amount, Request.needed_manager, Request.created_at, Request.closed_at, Request.reason, Request.timings).where(Request.created_at >= start, Request.created_at < end, *only)).all()
    refunded = [r for r in rows if r.status == "refunded"]
    alone = [r for r in rows if r.closed_at and not r.needed_manager]
    quick = [r.closed_at - r.created_at for r in refunded if not r.needed_manager]
    reasons: dict[str, int] = {}
    steps: dict[str, list] = {"read": [], "order": [], "rules": [], "bank": []}
    for r in rows:
        reasons[r.reason] = reasons.get(r.reason, 0) + 1
        for k, v in (r.timings or {}).items():
            steps[k].append(v)
    return {
        "total": len(rows), "refunded": sum(r.amount for r in refunded), "refunds": len(refunded), "alone": len(alone),
        "median": statistics.median(quick) if quick else None, "reasons": reasons,
        "steps": {k: statistics.median(v) if v else 0 for k, v in steps.items()},
    }


@app.get("/api/stats")
def stats(days: int = Query(1, ge=1, le=28), tz: int = Query(330, ge=-900, le=900), u: auth.User = Depends(auth.manager)):
    """tz is the viewer's minutes ahead of UTC, so 'Thursday' means their Thursday."""
    now, only = time.time(), seen_by(u)
    with Session() as s:
        held = s.execute(select(func.count(), func.coalesce(func.sum(Request.amount), 0), func.min(Request.created_at)).where(Request.status == "waiting", *only)).one()
        midnight = (now + tz * 60) // DAY * DAY - tz * 60
        week = []
        for d in range(6, -1, -1):
            a = midnight - d * DAY
            n, m = s.execute(select(func.count(), func.count().filter(Request.needed_manager)).where(Request.created_at >= a, Request.created_at < a + DAY, *only)).one()
            week.append({"start": a, "alone": n - m, "manager": m})
        return {"now": _window(s, now - days * DAY, now + 1, only), "before": _window(s, now - 2 * days * DAY, now - days * DAY, only), "waiting": {"count": held[0], "amount": held[1], "oldest": held[2]}, "week": week}


class RulesBody(BaseModel):
    auto_limit: int = Field(ge=0, le=100000)
    return_days: int = Field(ge=1, le=60)


@app.get("/api/rules")
def get_rules(u: auth.User = Depends(auth.manager)):
    with Session() as s:
        r = s.get(Rules, 1)
        return {"auto_limit": r.auto_limit, "return_days": r.return_days}


@app.put("/api/rules")
def put_rules(body: RulesBody, u: auth.User = Depends(auth.decider)):
    with Session() as s:
        r = s.get(Rules, 1)
        r.auto_limit, r.return_days = body.auto_limit, body.return_days
        s.commit()
        return body


# The built React app, when it is there.
_site = Path(os.getenv("SITE_DIR", Path(__file__).parents[2] / "frontend" / "dist"))
if _site.is_dir():
    mimetypes.add_type("text/javascript", ".js")  # some Windows machines get this wrong
    app.mount("/", StaticFiles(directory=_site, html=True))
