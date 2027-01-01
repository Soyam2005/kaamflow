"""Kills a real server process at each step, restarts it, and checks the customer is paid exactly once."""
import http.cookiejar
import json
import os
import signal
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]


def start(folder, crash_at=""):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = os.environ | {"DATABASE_URL": f"sqlite:///{folder}/crash.db", "STEP_DELAY": "0.05", "BANK_DELAY": "0.05", "READ_ENV_FILE": "0", "DEMO_LOGIN": "1", "KAAMFLOW_CRASH_AT": "", "ARM": crash_at}
    # Arm the crash only after the sample data is in, so it hits our request.
    code = f"""
import os, uvicorn
from app import config
from app.main import app
@app.post('/arm')
def arm(): config.CRASH_AT = os.environ['ARM']
app.router.routes.insert(0, app.router.routes.pop())
uvicorn.run(app, port={port}, log_level='error')
"""
    p = subprocess.Popen([sys.executable, "-c", code], cwd=ROOT, env=env)
    for _ in range(300):
        try:
            call(port, "/api/health")
            return p, port
        except OSError:
            time.sleep(0.1)
    raise AssertionError("server did not start")


COOKIES = http.cookiejar.CookieJar()
OPEN = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(COOKIES))


def call(port, path, body=None, method=None):
    r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", json.dumps(body).encode() if body is not None else None, {"Content-Type": "application/json"}, method=method)
    with OPEN.open(r, timeout=5) as f:
        return json.load(f)


@pytest.mark.parametrize("point", ["read", "order", "rules", "paid"])
def test_crash_then_restart_pays_once(tmp_path, point):
    p, port = start(tmp_path, point)
    call(port, "/arm", {})
    call(port, "/api/login/demo", {"role": "customer"})  # the same sign-in must survive the restart
    rid = call(port, "/api/requests", {"order_id": 71877, "reason": "wrong_size", "message": "Galat size aaya, refund karo", "wants": "refund"})["id"]
    assert p.wait(timeout=20) == 137

    p, port = start(tmp_path)
    try:
        for _ in range(200):
            r = call(port, f"/api/requests/{rid}")
            if r["closed_at"]:
                break
            time.sleep(0.05)
        assert r["status"] == "refunded"
        with sqlite3.connect(tmp_path / "crash.db") as db:
            steps = [x[0] for x in db.execute("select step from events where request_id=?", (rid,))]
            assert sorted(steps) == ["order", "paid", "read", "restart", "rules", "told"]
            assert db.execute("select count(*) from bank_transfers where key like 'refund-order-71877%'").fetchone() == (1,)
    finally:
        p.send_signal(signal.SIGTERM)
        p.wait(timeout=10)
