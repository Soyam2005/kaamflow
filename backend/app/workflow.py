"""The refund workflow, as a LangGraph graph.

read message -> check order -> match rules -> [ask manager -> wait] -> pay / replace / reject -> tell customer

After every step LangGraph saves a checkpoint to the database. If the server dies,
recover() continues each open request from its last checkpoint. A step that was
half done runs again, so every step is written to be safe to run twice.
"""
import logging
import os
import threading
import time
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from . import config, reader, rules
from .db import Event, Request, Rules, Session, Transfer, log

logger = logging.getLogger("kaamflow")
OPEN = ("checking", "sending")


class State(TypedDict, total=False):
    request_id: int
    alone: bool
    decision: str


def crash(point: str) -> None:
    """Testing only. Dies the way a power cut does: no cleanup, no checkpoint."""
    if config.CRASH_AT == point:
        os._exit(137)


def timed(req, name: str, start: float) -> None:
    req.timings = {**(req.timings or {}), name: round(time.time() - start, 2)}
    req.updated_at = time.time()


def read_message(state: State) -> State:
    t = time.time()
    time.sleep(config.STEP_DELAY)
    with Session() as s:
        req = s.get(Request, state["request_id"])
        req.reading = reader.read(req.message)
        found, sure = req.reading["reason"], req.reading["sure"] >= config.SURE
        req.reason = found if (sure and found != "other") or req.picked_reason == "other" else req.picked_reason
        log(s, req.id, "read", "Read the message")
        timed(req, "read", t)
        s.commit()
    crash("read")
    return {}


def check_order(state: State) -> State:
    t = time.time()
    time.sleep(config.STEP_DELAY)
    with Session() as s:
        req = s.get(Request, state["request_id"])
        req.evidence = rules.evidence(req.reason, req.order, bool(req.photo))
        log(s, req.id, "order", f"Checked order OD-{req.order_id}")
        timed(req, "order", t)
        s.commit()
    crash("order")
    return {}


def match_rules(state: State) -> State:
    t = time.time()
    time.sleep(config.STEP_DELAY)
    with Session() as s:
        req = s.get(Request, state["request_id"])
        paid = s.scalar(select(Transfer.id).where(Transfer.key == pay_key(req)))
        req.checks, req.advice, alone = rules.check(req, req.order, req.evidence, s.get(Rules, 1), bool(paid))
        log(s, req.id, "rules", "Matched the refund rules" + ("" if alone else " and paused for a manager"))
        timed(req, "rules", t)
        s.commit()
    crash("rules")
    return {"alone": alone}


def ask_manager(state: State) -> State:
    with Session() as s:
        req = s.get(Request, state["request_id"])
        if req.decision is None:
            req.status, req.needed_manager = "waiting", True
            req.due_at = req.due_at or time.time() + config.DECISION_MINUTES * 60
            s.commit()
    return {}


def wait(state: State) -> State:
    return {"decision": interrupt("manager")}


def pay_key(req) -> str:
    """One key per order, so an order can only ever be refunded once."""
    return f"refund-order-{req.order_id}"


def send_money(req) -> Transfer:
    """The pretend bank. A repeated key returns the first transfer instead of paying again."""
    with Session() as s:
        t = Transfer(key=pay_key(req), request_id=req.id, amount=req.amount, upi_last4=req.order.customer.upi_last4)
        s.add(t)
        try:
            s.commit()
            return t
        except IntegrityError:
            s.rollback()
            return s.scalar(select(Transfer).where(Transfer.key == pay_key(req)))


def pay(state: State) -> State:
    t = time.time()
    with Session() as s:
        req = s.get(Request, state["request_id"])
        req.status = "sending"
        s.commit()
        time.sleep(config.BANK_DELAY)
        transfer = send_money(req)
        crash("paid")  # the worst moment: money has gone, nothing here knows yet
        if transfer.request_id == req.id:
            req.status = "refunded"
            log(s, req.id, "paid", f"Sent {rules.rupees(req.amount)} to UPI ending {transfer.upi_last4}")
        else:
            req.status = "rejected"
            req.note = req.note or "This order was already refunded."
            log(s, req.id, "paid", f"Stopped. KF-{transfer.request_id} already refunded this order")
        timed(req, "bank", t)
        s.commit()
    return {}


def replace(state: State) -> State:
    with Session() as s:
        req = s.get(Request, state["request_id"])
        req.status = "replaced"
        log(s, req.id, "paid", "Arranged a replacement")
        s.commit()
    return {}


def reject(state: State) -> State:
    with Session() as s:
        req = s.get(Request, state["request_id"])
        req.status = "rejected"
        log(s, req.id, "paid", "Closed without a refund")
        s.commit()
    return {}


def tell_customer(state: State) -> State:
    with Session() as s:
        req = s.get(Request, state["request_id"])
        log(s, req.id, "told", f"Told {req.order.customer.name.split()[0]}")
        req.closed_at = req.closed_at or time.time()
        req.updated_at = req.closed_at
        s.commit()
    return {}


def _act(state: State) -> str:
    if state.get("decision") == "reject":
        return "reject"
    with Session() as s:
        return "replace" if s.get(Request, state["request_id"]).wants == "replacement" else "pay"


def build(saver):
    g = StateGraph(State)
    for f in (read_message, check_order, match_rules, ask_manager, wait, pay, replace, reject, tell_customer):
        g.add_node(f.__name__, f)
    g.add_edge(START, "read_message")
    g.add_edge("read_message", "check_order")
    g.add_edge("check_order", "match_rules")
    g.add_conditional_edges("match_rules", lambda st: _act(st) if st["alone"] else "ask_manager", ["pay", "replace", "reject", "ask_manager"])
    g.add_edge("ask_manager", "wait")
    g.add_conditional_edges("wait", _act, ["pay", "replace", "reject"])
    for n in ("pay", "replace", "reject"):
        g.add_edge(n, "tell_customer")
    g.add_edge("tell_customer", END)
    return g.compile(checkpointer=saver)


class Engine:
    """Runs the graph. One request runs on one thread at a time."""

    def __init__(self, saver):
        self.graph = build(saver)
        self._busy: set[int] = set()
        self._again: set[int] = set()  # asked to run while already running
        self._lock = threading.Lock()

    def run(self, request_id: int) -> None:
        """Start a request, or continue it from its last checkpoint."""
        with self._lock:
            if request_id in self._busy:
                self._again.add(request_id)
                return
            self._busy.add(request_id)
        try:
            cfg = {"configurable": {"thread_id": str(request_id)}}
            snap = self.graph.get_state(cfg)
            if not snap.values:
                self.graph.invoke({"request_id": request_id}, cfg)
                snap = self.graph.get_state(cfg)
            elif snap.next and snap.next != ("wait",):
                self.graph.invoke(None, cfg)
                snap = self.graph.get_state(cfg)
            if snap.next == ("wait",):
                with Session() as s:
                    decision = s.get(Request, request_id).decision
                if decision:
                    self.graph.invoke(Command(resume=decision), cfg)
        except Exception:
            # Leave it open. The next restart picks it up from its checkpoint.
            logger.exception("request %s stopped", request_id)
        finally:
            with self._lock:
                self._busy.discard(request_id)
                again = request_id in self._again
                self._again.discard(request_id)
        if again:
            self.run(request_id)

    def recover(self) -> int:
        """Continue everything that was running when the server stopped."""
        with Session() as s:
            ids = list(s.scalars(select(Request.id).where(Request.closed_at.is_(None), (Request.status.not_in(("waiting", "asked"))) | Request.decision.is_not(None))))
            for i in ids:
                log(s, i, "restart", "Server restarted. Continued from the last finished step")
            s.commit()
        for i in ids:
            threading.Thread(target=self.run, args=(i,), daemon=True).start()
        return len(ids)


def correct(s, req: Request, reason: str, by: str) -> None:
    """A manager says what the message really means. Check again, and keep it to learn from."""
    req.reading = {**(req.reading or {}), "corrected": reason}
    req.reason = reason
    req.evidence = rules.evidence(reason, req.order, bool(req.photo))
    paid = s.scalar(select(Transfer.id).where(Transfer.key == pay_key(req)))
    req.checks, req.advice, _ = rules.check(req, req.order, req.evidence, s.get(Rules, 1), bool(paid))
    n = len(s.scalars(select(Event.id).where(Event.request_id == req.id, Event.step.like("reason%"))).all())
    log(s, req.id, f"reason{n + 1}", f"{by} changed the reason to: {reason.replace('_', ' ')}")
    req.updated_at = time.time()


def corrections() -> list[tuple[str, str]]:
    """Every message a manager has corrected, with the right answer."""
    with Session() as s:
        rows = s.scalars(select(Request).where(Request.id.in_(select(Event.request_id).where(Event.step.like("reason%")))))
        return [(r.message, r.reading["corrected"]) for r in rows if (r.reading or {}).get("corrected")]


def decide(request_id: int, decision: str, note: str, by: str) -> bool:
    """Record a decision once. Two clicks at the same moment: only the first one counts."""
    with Session() as s:
        done = s.execute(
            update(Request)
            .where(Request.id == request_id, Request.status.in_(("waiting", "asked")), Request.decision.is_(None))
            .values(decision=decision, note=note, status="sending", updated_at=time.time())
        ).rowcount
        if done:
            log(s, request_id, "decided", f"{by} approved" if decision == "approve" else f"{by} rejected: {note}")
        s.commit()
        return bool(done)
