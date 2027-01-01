"""Tables. Money is whole rupees. Times are seconds since 1970, so every database agrees."""
import time

from sqlalchemy import JSON, Boolean, Float, ForeignKey, Integer, String, Text, UniqueConstraint, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

from . import config


def _url(url: str) -> str:
    url = url.replace("postgres://", "postgresql://", 1)
    return url.replace("postgresql://", "postgresql+psycopg://", 1)


_sqlite = config.DATABASE_URL.startswith("sqlite")
engine = create_engine(
    _url(config.DATABASE_URL),
    connect_args={"check_same_thread": False, "timeout": 30} if _sqlite else {},
    pool_pre_ping=True,
)
Session = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    since: Mapped[float] = mapped_column(Float)
    upi_last4: Mapped[str] = mapped_column(String(4))
    past_orders: Mapped[int] = mapped_column(Integer, default=0)
    past_refunds: Mapped[int] = mapped_column(Integer, default=0)


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    item: Mapped[str] = mapped_column(String(120))
    art: Mapped[str] = mapped_column(String(20), default="kurta")
    size: Mapped[str] = mapped_column(String(10), default="")
    packed_size: Mapped[str] = mapped_column(String(10), default="")
    amount: Mapped[int] = mapped_column(Integer)
    payments: Mapped[int] = mapped_column(Integer, default=1)
    ordered_at: Mapped[float] = mapped_column(Float)
    packed_at: Mapped[float] = mapped_column(Float)
    delivered_at: Mapped[float] = mapped_column(Float)
    # How far from the customer's address the courier marked it delivered.
    delivery_gap_m: Mapped[int] = mapped_column(Integer, default=20)
    customer: Mapped[Customer] = relationship(lazy="joined")


class Request(Base):
    __tablename__ = "requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    message: Mapped[str] = mapped_column(Text)
    photo: Mapped[str | None] = mapped_column(Text, default=None)
    picked_reason: Mapped[str] = mapped_column(String(20), default="other")
    wants: Mapped[str] = mapped_column(String(12), default="refund")
    amount: Mapped[int] = mapped_column(Integer)
    # checking, waiting, asked, sending, refunded, replaced, rejected
    status: Mapped[str] = mapped_column(String(12), default="checking", index=True)
    reason: Mapped[str] = mapped_column(String(20), default="other")
    reading: Mapped[dict | None] = mapped_column(JSON, default=None)
    evidence: Mapped[dict | None] = mapped_column(JSON, default=None)
    checks: Mapped[list | None] = mapped_column(JSON, default=None)
    advice: Mapped[dict | None] = mapped_column(JSON, default=None)
    timings: Mapped[dict | None] = mapped_column(JSON, default=None)
    needed_manager: Mapped[bool] = mapped_column(Boolean, default=False)
    decision: Mapped[str | None] = mapped_column(String(10), default=None)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[float] = mapped_column(Float, default=time.time, index=True)
    updated_at: Mapped[float] = mapped_column(Float, default=time.time)
    due_at: Mapped[float | None] = mapped_column(Float, default=None)
    closed_at: Mapped[float | None] = mapped_column(Float, default=None)
    order: Mapped[Order] = relationship(lazy="joined")


class Event(Base):
    """What KaamFlow did. One row per step, so a repeated step cannot log twice."""
    __tablename__ = "events"
    __table_args__ = (UniqueConstraint("request_id", "step"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("requests.id"), index=True)
    step: Mapped[str] = mapped_column(String(40))
    text: Mapped[str] = mapped_column(Text)
    at: Mapped[float] = mapped_column(Float, default=time.time)


class Transfer(Base):
    """The pretend bank's own record. The unique key is what stops a second payment."""
    __tablename__ = "bank_transfers"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(60), unique=True)
    request_id: Mapped[int] = mapped_column(Integer)
    amount: Mapped[int] = mapped_column(Integer)
    upi_last4: Mapped[str] = mapped_column(String(4))
    at: Mapped[float] = mapped_column(Float, default=time.time)


class Rules(Base):
    __tablename__ = "rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    auto_limit: Mapped[int] = mapped_column(Integer, default=2000)
    return_days: Mapped[int] = mapped_column(Integer, default=7)


def log(s, request_id: int, step: str, text: str) -> None:
    """Add a log line unless this step already wrote one."""
    if not s.query(Event.id).filter_by(request_id=request_id, step=step).first():
        s.add(Event(request_id=request_id, step=step, text=text))
