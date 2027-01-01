"""Sign-in. Passwords are stored as scrypt hashes, sessions as hashes of random tokens."""
import hashlib
import hmac
import os
import secrets
import threading
import time

from fastapi import Cookie, Depends, HTTPException, Response
from sqlalchemy import Float, ForeignKey, String, delete, select
from sqlalchemy.orm import Mapped, mapped_column

from . import config
from .db import Base, Session

COOKIE = "kaamflow"
LASTS = 7 * 86400


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    role: Mapped[str] = mapped_column(String(10))  # manager or customer
    password: Mapped[str | None] = mapped_column(String(200), default=None)  # none: cannot sign in with a password
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), default=None)


class Login(Base):
    __tablename__ = "logins"
    token: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    until: Mapped[float] = mapped_column(Float)


def hash_password(text: str) -> str:
    salt = os.urandom(16)
    return f"{salt.hex()}:{hashlib.scrypt(text.encode(), salt=salt, n=2**14, r=8, p=1).hex()}"


def password_ok(text: str, stored: str | None) -> bool:
    salt, want = (stored or "00" * 16 + ":" + "00" * 64).split(":")
    got = hashlib.scrypt(text.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()
    return hmac.compare_digest(got, want) and stored is not None


_fails: dict[str, list[float]] = {}
_lock = threading.Lock()


def check_password(username: str, text: str) -> User:
    """Five wrong tries lock that name for 15 minutes."""
    name, now = username.strip().lower(), time.time()
    with _lock:
        for k in [k for k, v in _fails.items() if v[-1] < now - 900]:
            del _fails[k]
        if len(_fails.get(name, [])) >= 5:
            raise HTTPException(429, "Too many wrong tries. Wait 15 minutes and try again.")
    with Session() as s:
        user = s.scalar(select(User).where(User.username == name))
    if not password_ok(text, user.password if user else None):
        with _lock:
            _fails.setdefault(name, []).append(now)
        raise HTTPException(401, "That name and password do not match.")
    with _lock:
        _fails.pop(name, None)
    return user


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start(response: Response, user: User) -> None:
    token = secrets.token_urlsafe(32)
    with Session() as s:
        s.execute(delete(Login).where(Login.until < time.time()))
        s.add(Login(token=_hash(token), user_id=user.id, until=time.time() + LASTS))
        s.commit()
    # httponly: page scripts cannot read it. lax: other websites cannot send it with their forms.
    response.set_cookie(COOKIE, token, max_age=LASTS, httponly=True, samesite="lax", secure=config.HTTPS)


def stop(response: Response, token: str | None) -> None:
    if token:
        with Session() as s:
            s.execute(delete(Login).where(Login.token == _hash(token)))
            s.commit()
    response.delete_cookie(COOKIE)


def anyone(kaamflow: str | None = Cookie(None)) -> User:
    with Session() as s:
        user = kaamflow and s.scalar(select(User).join(Login, Login.user_id == User.id).where(Login.token == _hash(kaamflow), Login.until > time.time()))
    if not user:
        raise HTTPException(401, "Please sign in.")
    return user


def manager(user: User = Depends(anyone)) -> User:
    if user.role != "manager":
        raise HTTPException(403, "Only managers can do this.")
    return user


def customer(user: User = Depends(anyone)) -> User:
    if user.role != "customer" or not user.customer_id:
        raise HTTPException(403, "Only customers can do this.")
    return user
