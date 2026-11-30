"""Checks for the local request gate using a minimal ASGI transport."""
from asyncio import run
import json

import pytest
from fastapi import FastAPI, Request

from security_boundary import LoopbackBoundary, _DOCUMENT_BODY_LIMIT, _VOICE_BODY_LIMIT


app = FastAPI()
app.add_middleware(LoopbackBoundary)


@app.post("/api/check")
async def check(request: Request):
    return {"length": len(await request.body())}


@app.post("/api/documents")
@app.post("/api/voice/transcribe")
@app.post("/api/cases/{case_id}/supporting-documents")
async def check_upload(request: Request):
    return await check(request)


def response(headers, chunks=(b"",), path="/api/check"):
    messages = []
    pending = iter(chunks)

    async def receive():
        body = next(pending, None)
        if body is None:
            return {"type": "http.request", "body": b"", "more_body": False}
        return {"type": "http.request", "body": body, "more_body": True}

    async def send(message):
        messages.append(message)

    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "scheme": "http",
             "method": "POST", "path": path, "raw_path": path.encode(), "query_string": b"",
             "headers": [(key.encode(), value.encode()) for key, value in headers]}
    run(app(scope, receive, send))
    status = messages[0]["status"]
    assert dict(messages[0]["headers"])[b"cache-control"] == b"no-store"
    return status, json.loads(messages[1]["body"])


@pytest.mark.parametrize(("host", "origin"), [
    ("127.0.0.1:49321", "http://127.0.0.1:49321"), ("localhost:3000", "http://localhost:3000"),
    ("[::1]:3000", "http://[::1]:3000"), ("localhost", "http://localhost:80"),
])
def test_same_origin_browser_and_no_origin_local_cli(host, origin):
    assert response([("host", host), ("origin", origin), ("sec-fetch-site", "same-origin")], (b"{}",)) == (200, {"length": 2})
    assert response([("host", host)], (b"{}",)) == (200, {"length": 2})


@pytest.mark.parametrize("other_headers", [
    [("origin", "https://example.invalid")], [("origin", "http://127.0.0.1:49322")],
    [("origin", "null")], [("sec-fetch-site", "cross-site")], [("sec-fetch-site", "same-site")],
    [("origin", "http://127.0.0.1:49321"), ("origin", "http://127.0.0.1:49321")],
])
def test_browser_cross_origin_is_rejected(other_headers):
    assert response([("host", "127.0.0.1:49321"), *other_headers])[0] == 403


@pytest.mark.parametrize("headers", [[], [("host", "example.invalid")], [("host", "localhost:99999")],
                                      [("host", "localhost"), ("host", "localhost")]])
def test_untrusted_or_ambiguous_authority_is_rejected(headers):
    assert response(headers)[0] == 400


def test_declared_and_streaming_limits_are_checked_before_json_is_read():
    loopback = [("host", "localhost")]
    assert response(loopback + [("content-length", "1048577")])[0] == 413
    assert response(loopback, (b"x" * 524289, b"x" * 524288))[0] == 413
    assert response(loopback + [("content-length", "-1")])[0] == 400


@pytest.mark.parametrize(("path", "limit"), [("/api/documents", _DOCUMENT_BODY_LIMIT),
    ("/api/cases/sample/supporting-documents", _DOCUMENT_BODY_LIMIT), ("/api/voice/transcribe", _VOICE_BODY_LIMIT)])
def test_each_upload_has_its_own_bound(path, limit):
    loopback = [("host", "localhost")]
    assert response(loopback + [("content-length", str(limit + 1))], path=path)[0] == 413
    assert response(loopback + [("content-length", "4")], (b"data",), path=path) == (200, {"length": 4})
