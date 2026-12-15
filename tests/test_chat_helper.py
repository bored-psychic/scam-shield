import json
import secrets

import httpx
import pytest
from fastapi.testclient import TestClient

from chat_helper import create_app

EXTENSION_ID = "a" * 32
ORIGIN = "chrome-extension://" + EXTENSION_ID
HEADERS = {"Origin": ORIGIN}
BODY = {"system": "Private fixture instruction", "messages": [{"role": "user", "text": "Private fixture question"}],
        "max_words": 120}


@pytest.fixture(autouse=True)
def settings(monkeypatch):
    monkeypatch.setenv("CHAT_PROVIDER", "ollama")
    monkeypatch.setenv("SCAM_SHIELD_EXTENSION_ID", EXTENSION_ID)


def client(handler=None):
    def unexpected(request):
        pytest.fail("unexpected outbound request")
    return TestClient(create_app(transport=httpx.MockTransport(handler or unexpected)))


@pytest.mark.parametrize("origin", [None, "https://example.org", "chrome-extension://" + "b" * 32])
def test_origin(origin):
    assert client().post("/chat", json=BODY, headers={"Origin": origin} if origin else {}).status_code == 403


def test_origin_unset(monkeypatch):
    monkeypatch.delenv("SCAM_SHIELD_EXTENSION_ID")
    assert client().post("/chat", json=BODY, headers=HEADERS).status_code == 403


@pytest.mark.parametrize("change", [{"messages": []}, {"messages": [{"role": "assistant", "text": "x"}]},
                                    {"messages": [{"role": "user", "text": "x", "quote": "x"}]},
                                    {"system": 3}, {"max_words": 119}, {"max_words": 120.0},
                                    {"extra": "x"}, {"system": "é" * 8000}])
def test_schema(change):
    assert client().post("/chat", json={**BODY, **change}, headers=HEADERS).status_code == 400


def test_missing_key(monkeypatch):
    monkeypatch.setenv("CHAT_PROVIDER", "gemini")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="environment key"):
        create_app()


@pytest.mark.parametrize("provider", ["gemini", "ollama"])
def test_provider(monkeypatch, provider, caplog):
    marker = secrets.token_hex()
    monkeypatch.setenv("CHAT_PROVIDER", provider)
    monkeypatch.setenv("GEMINI_API_KEY", marker)
    for name in ("GEMINI_MODEL", "OLLAMA_MODEL"):
        monkeypatch.delenv(name, raising=False)

    def handle(req):
        payload = json.loads(req.content)
        if provider == "gemini":
            assert req.url.host == "generativelanguage.googleapis.com"
            assert req.url.path == "/v1beta/models/gemini-3.1-flash-lite:generateContent"
            assert req.headers["x-goog-api-key"] == marker
            assert payload["systemInstruction"]["parts"][0]["text"] == BODY["system"]
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "Private reply"}]}}]})
        assert str(req.url) == "http://127.0.0.1:11434/api/chat"
        assert payload["model"] == "qwen2.5:7b"
        assert "x-goog-api-key" not in req.headers
        return httpx.Response(200, json={"message": {"content": "Private reply"}})

    with caplog.at_level("DEBUG"):
        c = client(handle)
        assert c.options("/chat", headers=HEADERS).headers["access-control-allow-origin"] == ORIGIN
        assert c.post("/chat", json=BODY, headers=HEADERS).json() == {"text": "Private reply"}
    for private in (marker, "Private reply", BODY["system"], BODY["messages"][0]["text"]):
        assert private not in caplog.text


@pytest.mark.parametrize("timeout", [True, False])
def test_transport_failure(timeout):
    calls = []
    def fail(req):
        calls.append(req.url)
        if timeout:
            raise httpx.ReadTimeout("private failure")
        return httpx.Response(307, headers={"location": "https://example.org/"})
    response = client(fail).post("/chat", json=BODY, headers=HEADERS)
    assert response.status_code == (504 if timeout else 502)
    assert response.content == b""
    assert len(calls) == 1


def test_size_counts_serialized_characters_and_rejects_malformed_json():
    c = client(lambda req: httpx.Response(200, json={"message": {"content": "Answer"}}))
    headers = {**HEADERS, "content-type": "application/json"}
    body = json.dumps({**BODY, "system": "é"}, ensure_ascii=False).ljust(8000)
    assert c.post("/chat", content=body.encode(), headers=headers).status_code == 200
    for invalid in [body + " ", "{", "[]", '{"system":"one","system":"two"}']:
        assert c.post("/chat", content=invalid.encode(), headers=headers).status_code == 400
