"""Fixes 3 and 4: shared rate limit, atomic quota, trusted proxy hops, real body limit."""
import asyncio
import threading
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend import security
from backend.limits import BodyLimitMiddleware


@pytest.fixture(autouse=True)
def database(tmp_path, monkeypatch):
    monkeypatch.setenv("ONCOTARGET_DB", str(tmp_path / "t.db"))
    monkeypatch.delenv("ONCOTARGET_TRUSTED_PROXY_HOPS", raising=False)


def request(host="1.1.1.1", **headers):
    base = {"x-oncotarget-client": "web"}
    base.update({key.replace("_", "-"): value for key, value in headers.items()})
    return SimpleNamespace(headers=base, client=SimpleNamespace(host=host))


def used(subject, column="searches"):
    return security._usage(subject)[column]


def test_parallel_requests_cannot_overspend(monkeypatch):
    monkeypatch.setattr(security, "RATE_LIMIT_PER_MINUTE", 1000)
    security.connect().close()
    outcomes = []
    gate = threading.Barrier(20)

    def worker():
        gate.wait()
        try:
            with security.metered(request(), 5, "search"):
                pass
            outcomes.append("ok")
        except HTTPException as exc:
            outcomes.append(exc.status_code)

    threads = [threading.Thread(target=worker) for _ in range(20)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert outcomes.count("ok") == 8 and outcomes.count(429) == 12
    assert used("ip:1.1.1.1") == 8


def test_failed_or_cancelled_work_is_not_billed():
    with pytest.raises(RuntimeError):
        with security.metered(request(), 5, "search"):
            raise RuntimeError("upstream")
    with security.metered(request(), 5, "search") as charge:
        charge.cancel()
    assert used("ip:1.1.1.1") == 0


def test_rate_limit_is_stored_in_the_database():
    for _ in range(security.RATE_LIMIT_PER_MINUTE):
        security.rate_limit(request())
    with pytest.raises(HTTPException) as caught:
        security.rate_limit(request())
    assert caught.value.status_code == 429
    security.rate_limit(request("2.2.2.2"))
    with security.connect() as conn:  # visible to any other worker
        assert conn.execute("SELECT COUNT(*) FROM rate_hits WHERE client='ip:1.1.1.1'").fetchone()[0] == 40


def test_forwarded_header_ignored_by_default():
    assert security.client_address(request(x_forwarded_for="9.9.9.9")) == "1.1.1.1"


def test_only_the_trusted_hop_is_read(monkeypatch):
    monkeypatch.setenv("ONCOTARGET_TRUSTED_PROXY_HOPS", "1")
    assert security.client_address(request(x_forwarded_for="6.6.6.6, 9.9.9.9")) == "9.9.9.9"
    assert security.client_address(request()) == "1.1.1.1"


def drive(chunks, headers=()):
    """Run the middleware on a chunked request and return (status, bytes the app read)."""
    queue = [{"type": "http.request", "body": c, "more_body": i < len(chunks) - 1} for i, c in enumerate(chunks)]
    sent, seen = [], []

    async def app(scope, receive, send):
        while True:
            message = await receive()
            seen.append(message["body"])
            if not message["more_body"]:
                break
        await send({"type": "http.response.start", "status": 200, "headers": []})

    async def receive():
        return queue.pop(0)

    async def send(message):
        sent.append(message)

    asyncio.run(BodyLimitMiddleware(app, max_bytes=10)({"type": "http", "headers": list(headers)}, receive, send))
    return sent[0]["status"], b"".join(seen)


def test_chunked_body_over_limit_is_rejected():
    assert drive([b"x" * 6, b"x" * 6])[0] == 413


def test_understated_content_length_is_rejected():
    assert drive([b"x" * 50], [(b"content-length", b"2")])[0] == 413


def test_allowed_body_reaches_the_app_unchanged():
    assert drive([b"abc", b"def"]) == (200, b"abcdef")


def test_api_rejects_a_large_body_with_cors_header():
    from backend.main import app
    response = TestClient(app).post("/auth/login", content=b"x" * 1_000_001,
                                    headers={"Origin": "http://localhost:3000", "Content-Type": "application/json"})
    assert response.status_code == 413
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
