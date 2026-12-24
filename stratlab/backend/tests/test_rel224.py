"""rel224: a new container is sent people once it has read what its first page needs, the day's instrument list is read once however many pages
ask for it at the same time, and a container that is told to stop saves its sessions and lets the lease go (24 Dec 2026: the pages after a deploy
took 15 to 30 s, and the new container led 60 s after the old one was killed)."""
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main
from app.kite_service import KiteNotReady, KiteService

ROOT = Path(__file__).resolve().parents[1]


def _service(monkeypatch, reads, fail_first=False):
    k = KiteService()
    monkeypatch.setattr(k, "_require", lambda: None)
    monkeypatch.setattr(k, "_throttle", lambda: None)

    def instruments(exch):
        reads.append(exch)
        if fail_first and len(reads) == 1:
            raise RuntimeError("the broker didn't answer")
        time.sleep(0.05)
        return [{"instrument_token": 1, "tradingsymbol": "RELIANCE", "name": "RELIANCE INDUSTRIES", "instrument_type": "EQ", "segment": "NSE",
                 "lot_size": 1, "exchange_token": 500325}] if exch == "NSE" else []
    monkeypatch.setattr(k.kite, "instruments", instruments, raising=False)
    return k


def test_the_days_instruments_are_read_once_for_every_page_that_asks_at_once(monkeypatch):
    reads = []
    k = _service(monkeypatch, reads)
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(lambda _: k._load_instruments(), range(8)))
    assert sorted(reads) == ["BSE", "NFO", "NSE"] and k._by_token[1]["symbol"] == "RELIANCE"


def test_a_read_that_fails_is_tried_again_by_the_next_page(monkeypatch):
    reads = []
    k = _service(monkeypatch, reads, fail_first=True)
    with pytest.raises(RuntimeError):
        k._load_instruments()
    k._load_instruments()
    assert k._by_token[1]["symbol"] == "RELIANCE"


def test_no_page_waits_for_the_list_while_the_broker_login_is_missing():
    k = KiteService()
    with k._inst_lock:                          # another page's read under way
        out = []
        t = threading.Thread(target=lambda: out.append(pytest.raises(KiteNotReady, k._load_instruments)))
        t.start()
        t.join(5)
        assert out and not t.is_alive()


def test_the_health_check_says_starting_until_the_first_reads_are_in_and_never_for_long(monkeypatch):
    c = TestClient(main.app)
    assert c.get("/health").status_code == 200                           # elsewhere than on the host nothing waits
    monkeypatch.setattr(main, "_first_warm", threading.Event())
    monkeypatch.setattr(main, "_started_at", [time.monotonic()])
    r = c.get("/health")
    assert r.status_code == 503 and r.json()["starting"] and not r.json()["ok"]
    assert c.get("/plans").status_code == 200                            # what does come is served
    main._started_at[0] = time.monotonic() - main.READY_WITHIN - 1       # a source that doesn't answer never keeps a release back
    assert c.get("/health").status_code == 200
    main._started_at[0] = time.monotonic()
    monkeypatch.setattr(main.kite, "ready", lambda: False)
    monkeypatch.setattr(main, "isin_list", lambda: (_ for _ in ()).throw(RuntimeError("no list today")))
    main.warm_first()
    assert c.get("/health").status_code == 200


def _get(port, path="/health"):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())
    except OSError:
        return None, None


def test_the_hosts_start_command_stops_cleanly_when_told_to():
    """The command as railway.json has it, run by a shell as the host does: the signal reaches the server, which ends its lifespan (the live
    sessions saved, the lease let go) instead of being killed."""
    conf = json.loads((ROOT / "railway.json").read_text())["deploy"]
    assert conf["drainingSeconds"] >= 20 and conf["healthcheckPath"] == "/health"
    grace = int(conf["startCommand"].split("--timeout-graceful-shutdown ")[1].split()[0])
    assert grace < conf["drainingSeconds"] - 10                          # time left to save and let go after the last request
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {**os.environ, "PORT": str(port), "PATH": f"{Path(sys.executable).parent}:{os.environ['PATH']}", "PYTHONUNBUFFERED": "1", "LEADER_LEASE": "off", "AUTOFIX": "0"}
    for k in ("RAILWAY_DEPLOYMENT_ID", "MARKET_DATABASE_URL", "DATABASE_URL"):
        env.pop(k, None)
    p = subprocess.Popen(["sh", "-c", conf["startCommand"]], cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        for _ in range(240):
            if _get(port)[0] == 200 or p.poll() is not None:
                break
            time.sleep(0.25)
        assert _get(port)[0] == 200
        p.send_signal(signal.SIGTERM)
        out, _ = p.communicate(timeout=30)
    finally:
        if p.poll() is None:
            p.kill()
    assert "Application shutdown complete" in out, out[-1500:]
