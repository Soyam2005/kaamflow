"""Add a person or change a password. It asks for the password, so it never shows on screen.

python -m app.users manager arjun "Arjun Mehta"
python -m app.users customer ananya "Ananya Iyer" --customer 24
"""
import argparse
import getpass

from sqlalchemy import delete, select

from .auth import Login, User, hash_password
from .db import Base, Customer, Session, engine

p = argparse.ArgumentParser()
p.add_argument("role", choices=["manager", "customer"])
p.add_argument("username")
p.add_argument("name")
p.add_argument("--customer", type=int, help="the customer number, for customers")
a = p.parse_args()
if a.role == "customer" and not a.customer:
    p.error("customers need --customer")
text = getpass.getpass("New password (10 letters or more): ")
if len(text) < 10:
    raise SystemExit("Too short. Nothing was saved.")
if getpass.getpass("Type it again: ") != text:
    raise SystemExit("They do not match. Nothing was saved.")
Base.metadata.create_all(engine)
with Session() as s:
    if a.customer and not s.get(Customer, a.customer):
        raise SystemExit(f"There is no customer {a.customer}.")
    name = a.username.strip().lower()
    u = s.scalar(select(User).where(User.username == name)) or User(username=name)
    u.name, u.role, u.customer_id, u.password = a.name, a.role, a.customer, hash_password(text)
    s.add(u)
    s.flush()
    s.execute(delete(Login).where(Login.user_id == u.id))  # a new password signs out old sessions
    s.commit()
print(f"Saved. {a.name} can sign in as {name}.")
