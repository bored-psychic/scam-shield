"""Loopback adapter for the Scam Shield extension."""
import asyncio
import json
import os
import re
from typing import Literal

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    role: Literal["user", "model"]
    text: str = Field(min_length=1)


class Chat(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    system: str = Field(min_length=1)
    messages: list[Message] = Field(min_length=1)
    max_words: Literal[120]


async def generate(client, provider, model, key, chat):
    if provider == "gemini":
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        body = {
            "systemInstruction": {"parts": [{"text": chat.system}]},
            "contents": [{"role": m.role, "parts": [{"text": m.text}]} for m in chat.messages],
        }
        response = await client.post(url, json=body, headers={"x-goog-api-key": key})
        response.raise_for_status()
        parts = response.json()["candidates"][0]["content"]["parts"]
        return "".join(p["text"] for p in parts if not p.get("thought"))
    messages = [{"role": "system", "content": chat.system}]
    messages.extend({"role": "assistant" if m.role == "model" else "user", "content": m.text}
                    for m in chat.messages)
    response = await client.post("http://127.0.0.1:11434/api/chat", json={
        "model": model, "stream": False, "messages": messages, "options": {"num_ctx": 8192},
    })
    response.raise_for_status()
    return response.json()["message"]["content"]


def unique_keys(pairs):
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError("duplicate field")
    return values


def create_app(*, transport=None):
    provider = os.getenv("CHAT_PROVIDER", "gemini")
    if provider not in {"gemini", "ollama"}:
        raise ValueError("Unsupported chat provider")
    key = os.getenv("GEMINI_API_KEY") if provider == "gemini" else None
    if provider == "gemini" and not key:
        raise ValueError("Gemini requires an environment key")
    model = (os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite") if provider == "gemini"
             else os.getenv("OLLAMA_MODEL", "qwen2.5:7b"))
    if not re.fullmatch(r"[A-Za-z0-9._:-]+", model):
        raise ValueError("Invalid model name")
    extension_id = os.getenv("SCAM_SHIELD_EXTENSION_ID", "")
    origin = f"chrome-extension://{extension_id}" if re.fullmatch("[a-p]{32}", extension_id) else None
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
    app.router.redirect_slashes = False

    @app.api_route("/chat", methods=["POST", "OPTIONS"])
    async def chat_route(request: Request):
        if not origin or request.headers.getlist("origin") != [origin]:
            return Response(status_code=403)
        headers = {"Access-Control-Allow-Origin": origin, "Cache-Control": "no-store"}
        if request.method == "OPTIONS":
            return Response(status_code=204, headers={**headers, "Access-Control-Allow-Methods": "POST",
                                                      "Access-Control-Allow-Headers": "content-type"})
        try:
            if request.headers.get("content-type", "").partition(";")[0].lower() != "application/json":
                raise ValueError
            raw = bytearray()
            async for chunk in request.stream():
                if len(raw) + len(chunk) > 32000:
                    raise ValueError
                raw.extend(chunk)
            text = raw.decode("utf-8")
            if len(text) > 8000:
                raise ValueError
            obj = json.loads(text, object_pairs_hook=unique_keys)
            chat = Chat.model_validate(obj)
            if type(obj["max_words"]) is not int:
                raise ValueError
        except (ValueError, RecursionError, ValidationError):
            return Response(status_code=400, headers=headers)
        try:
            async with httpx.AsyncClient(transport=transport, timeout=20, trust_env=False,
                                         follow_redirects=False) as client:
                answer = await asyncio.wait_for(generate(client, provider, model, key, chat), timeout=20)
            if not isinstance(answer, str) or not answer.strip():
                raise ValueError
            return JSONResponse({"text": answer}, headers=headers)
        except (asyncio.TimeoutError, httpx.TimeoutException):
            return Response(status_code=504, headers=headers)
        except (httpx.HTTPError, TypeError, IndexError, KeyError, ValueError):
            return Response(status_code=502, headers=headers)

    return app
