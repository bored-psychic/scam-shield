"""Private in-process ASGI adapter. The public app never imports this module."""
import asyncio
from contextlib import asynccontextmanager
import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from shield.api.upload import BadUpload, UploadTooLarge, read_part
from shield.apps.apk import DECLARED_TYPES, MAX_BYTES as MAX_APK_BYTES
from shield.apps.apk_research import MAX_BYTES, WorkerReply, allowed, decode_reply, elapsed_ms, strict_json
from shield.apps.apk_research_store import save
from shield.apps.context import Answers
from shield.apps.pool import ApkPool, PoolConfig

ROUTE = "/api/dev/apk-research"
_CAPABILITY = "apk_research_object"
_ANSWER_CONTEXT = {"delivery_source", "context", "file_name"}
_OPTIONAL_ANSWERS = {"loan_access", "deposit_to_play", "advance_fee"}
_FIELDS = _ANSWER_CONTEXT | _OPTIONAL_ANSWERS | {"declared_type", "double_extension"}


def parse_metadata(raw):
    fields = strict_json(raw, maximum=4096) if raw else {}
    if not isinstance(fields, dict) or fields.keys() - _FIELDS or None in fields.values():
        raise ValueError("Invalid research metadata")
    declared = fields.pop("declared_type", None)
    disguised = fields.pop("double_extension", False)
    if (declared is not None and (type(declared) is not str or declared not in DECLARED_TYPES)
            or type(disguised) is not bool):
        raise ValueError("Invalid research metadata")
    if fields.keys() & _ANSWER_CONTEXT:
        answers = Answers.model_validate(fields).model_dump(mode="json")
    else:
        if fields:
            Answers(delivery_source="unknown", context="unknown", **fields)
        answers = None
    return dict(answers=answers, hash_lookup=False, declared_type=declared, double_extension=disguised,
                loan_access=fields.get("loan_access"), deposit_to_play=fields.get("deposit_to_play"),
                advance_fee=fields.get("advance_fee"))


def _response(status, code=200, *, level=None, analysis_id=None):
    return JSONResponse(dict(status=status, level=level, analysis_id=analysis_id), status_code=code)


async def _disconnect(receive):
    while (await receive()).get("type") != "http.disconnect":
        pass


def create_app(root, capability):
    if capability is None:
        raise ValueError("An invocation capability is required")
    admitted = False

    @asynccontextmanager
    async def lifespan(app):
        app.state.pool = ApkPool(PoolConfig(workers=1, queue=0), "shield.apps.apk_research.analyse_for_research",
                                reply_decoder=decode_reply, reply_max_bytes=MAX_BYTES)
        try:
            yield
        finally:
            await app.state.pool.close()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.post(ROUTE)
    async def research(request: Request):
        nonlocal admitted
        if request.scope.get("state", {}).get(_CAPABILITY) is not capability or not allowed():
            return _response("unavailable", 404)
        if admitted:
            return _response("already_used", 409)
        admitted = True
        try:
            data, metadata = await read_part(request, "apk", MAX_APK_BYTES, strict=True, metadata_field="metadata")
            options = parse_metadata(metadata)
        except UploadTooLarge:
            return _response("input_too_large", 413)
        except (BadUpload, ValueError, RecursionError):
            return _response("invalid_input", 422)
        if not allowed():
            return _response("unavailable", 404)
        start = time.monotonic()
        result = app.state.pool.submit(data, options)
        del data, metadata, options
        gone = asyncio.create_task(_disconnect(request.receive))
        try:
            await asyncio.wait((result, gone), return_when=asyncio.FIRST_COMPLETED)
            if gone.done() or result.cancelled():
                return _response("analysis_unavailable", 503)
            reply = result.result()
        finally:
            gone.cancel()
            if not result.done():
                result.cancel()
            await asyncio.gather(gone, return_exceptions=True)
        if not isinstance(reply, WorkerReply):
            return _response("analysis_unavailable", 503)
        if reply.status == "projection_refused":
            return _response("projection_refused", level=reply.level)
        try:
            duration = elapsed_ms(start, time.monotonic())
            if duration < reply.projection.timings_ms.analysis:
                raise ValueError("Invalid research timing")
        except ValueError:
            return _response("projection_refused", level=reply.level)
        try:
            identifier = save(root, reply.projection, duration)
        except (OSError, ValueError, TypeError, RecursionError):
            return _response("write_failed", level=reply.level)
        return _response("saved", level=reply.level, analysis_id=identifier)

    return app


def in_process(app, capability):
    async def invoke(scope, receive, send):
        if scope["type"] == "http":
            scope = {**scope, "state": {**scope.get("state", {}), _CAPABILITY: capability}}
        await app(scope, receive, send)
    return invoke
