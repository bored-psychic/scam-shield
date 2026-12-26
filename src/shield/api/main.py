"""JSON API for the web frontend (D9): POST /api/analyse {text, sender?, live?, expand?} -> Report v6 (message text; a bare link is labelled input "link"),
POST /api/check -> Report v6 for message, link, email, payments, App lookup and
the App questionnaire and bounded multipart APK uploads; qr remains 501.
POST /api/qr -> bounded offline QR image reports, POST /api/ocr -> screenshot text, GET /api/health.

Run (from anywhere; models are found relative to the project root):
    uvicorn shield.api.main:app --no-proxy-headers --host 127.0.0.1 --port 8000

Local-first (docs/ARCHITECTURE.md §1, §5.4): the pasted text and the optional sender (D22) are analysed in memory and never logged, printed or written to disk.
The first, offline analysis makes no outbound network call; the live link checks (live: true, D23) send only a registered domain to the allowlisted
services in shield/core/net.py (CLAUDE.md rule 8), expansion sends only the short link to its shortener, and no link is ever fetched. The page
makes the offline call first and then the live one, so the verdict appears at once. There is no request-body logging, no docs/openapi
page, and CORS admits only the Vite dev server. uvicorn's own access log shows the method, path and status, never the body.
A screenshot (D19) is read the same way: in memory, by a local Tesseract process over a pipe, never stored (shield/ocr/reader.py,
shield/api/upload.py); the text goes back to the page, which lets the user check it before it is sent to /api/analyse.
"""
import asyncio
from hmac import compare_digest
import json
import logging
import os
import time
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, StrictBool, ValidationError
from starlette.concurrency import run_in_threadpool

from shield.api.upload import BadUpload, UploadTooLarge, read_part
from shield.config import model_versions
from shield.contracts import Level, SCHEMA_VERSION
from shield.core import net
from shield.core.advice import advice_for
from shield.core.intake import classify
from shield.core.report import free_hosting_wording, to_report
from shield.core.router import analyse
from shield.email.metadata import EMAIL_FIELDS, INVALID_EMAIL_FIELDS, EmailFields
from shield import transactions
from shield import apps
from shield.apps import apk as apk_analysis
from shield.apps.context import Answers, AppContext, DeliverySource, FileName, LoanAccess, INVALID_APP_FIELDS, INVALID_LOOKUP
from shield.apps.pool import ApkPool, CRASH, EMPTY_STATUS, MEMORY, PoolConfig, failure_report
from shield.links.gambling import load_gambling
from shield.links import piracy, web_reviews
from shield.links.lexical import load_url_model
from shield.links.lists import warm as warm_lists
from shield.links.platforms import SHORTENERS, suffix_match
from textprep import extract_urls, refang
from url_features import parse_url
from shield.messages.text_head import load_text_model
from shield.ocr.reader import MAX_BYTES as MAX_IMAGE_BYTES, ImageRejected, ImageTooLarge, OcrUnavailable, UnsupportedImage, read_image

MAX_TEXT_CHARS = 20000   # same cap as router.MAX_TEXT_CHARS, but here an over-long message is refused, not silently cut
MAX_URLS = 10            # router.MAX_URLS: the links analyse() extracts
ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]   # the Vite dev server
CLIENT_CLOSED_STATUS = 499   # Lv4b OD3, nginx's "client closed request": no body, no Report; uvicorn never writes it to a client that has gone


class AnalyseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str
    # D22: what the user's phone showed as the sender, optional. Treated exactly like the text: in memory only, never logged or stored, nothing
    # looked up. Absent, null, "" and spaces all mean "no sender" and give the same Report as before D22 (plus "sender": null).
    sender: str | None = None
    # D23: live = run the network link checks (domains only, <= 4 s); expand = short links from this text selected for expansion (each must be a link of the text and on the shortener list; at most 3). expand needs live.
    live: bool = False
    expand: list[str] = []


class ReviewStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket: str


CheckKind = Literal["auto", "message", "link", "email", "upi_id", "payment_request", "qr", "payment_proof", "app", "apk"]
PAYMENT_KINDS = ("upi_id", "payment_request", "payment_proof")   # W4: the offline payments engine (W3); qr is W10
APP_KINDS = ("app", "apk")
APP_FIELDS = frozenset(("delivery_source", "context", "file_name", "loan_access", "deposit_to_play", "advance_fee",
                        "hash_lookup", "declared_type", "double_extension"))
BUILT_KINDS = ("auto", "message", "link", "email") + PAYMENT_KINDS + APP_KINDS
NOT_AVAILABLE = "This check is not available yet."
NOT_A_LINK = "Paste a single link to check."
EMAIL_INCOMPLETE = "Add the subject and the body of the email to check."
EMAIL_TOO_LONG = "Paste the part with the request and the links (at most 20,000 characters)."
PAYMENT_NEEDS_TEXT = "Paste a UPI ID or the payment request to check."
PAYMENT_TOO_LONG = "This is too long. Paste only the UPI ID or the payment request (at most 5,000 characters)."
STARTED_NOT_USED = "The question about starting the payment is only for the payment checks."


class CheckRequest(EmailFields):
    """POST /api/check (plan 6.2 / 8.1). Every field except kind is optional because the tabs send different ones; the rules per kind are in check()."""
    model_config = ConfigDict(extra="forbid")
    kind: CheckKind
    text: str | None = None        # auto, message, link
    subject: str | None = None     # email
    body: str | None = None        # email
    sender: str | None = None      # D22, exactly as on /api/analyse (ignored for email: mail uses from_address)
    live: bool = False
    expand: list[str] = []
    review_lookup: StrictBool = False
    started: StrictBool | None = None    # payments (W4): "Did you start this payment?" True = Yes, False = No, null / absent = Not sure
    delivery_source: DeliverySource | None = None
    context: AppContext | None = None
    file_name: FileName | None = None
    loan_access: LoanAccess | None = None
    deposit_to_play: LoanAccess | None = None
    advance_fee: LoanAccess | None = None
    hash_lookup: StrictBool | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.text_model = load_text_model()   # once per process, not per request
    app.state.url_model = load_url_model()
    load_gambling()   # the gambling lookup (362k domains) is read once here, so the first request does not pay for it
    warm_lists()      # D23 link lists (Tranco 1M, blocklists, RDAP bootstrap, the IP -> ASN table), likewise
    net.forbid_updates()   # list downloads belong to src/update_link_lists.py, never to the API process
    model_versions()  # the model-file hashes for Report.meta.models, likewise computed once
    config = PoolConfig.from_env()
    pool = ApkPool(config) if config.workers else None
    app.state.apk_pool = pool
    if web_reviews.CACHE.closed:
        web_reviews.CACHE = web_reviews.ReviewCache()
    review_cache = web_reviews.CACHE
    try:
        yield
    finally:
        review_cache.shutdown()
        if pool is not None:
            await pool.close()
        del app.state.apk_pool


app = FastAPI(title="Scam Shield API", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["GET", "POST"],
                   allow_headers=["Content-Type"])   # a JSON POST is preflighted, and the preflight asks for content-type


@app.exception_handler(RequestValidationError)
async def app_validation_error(request: Request, exc: RequestValidationError):
    # Pydantic's default error payload includes submitted values. App validation
    # returns one fixed sentence; unrelated legacy validation remains unchanged.
    if request.url.path == "/api/review-status":
        return JSONResponse(status_code=422, content={"detail": "Provide a review ticket."})
    if request.url.path == "/api/check" and isinstance(exc.body, dict) and (
            exc.body.get("kind") in APP_KINDS or APP_FIELDS.intersection(exc.body)):
        return JSONResponse(status_code=422, content={"detail": INVALID_APP_FIELDS})
    return await request_validation_exception_handler(request, exc)


@app.get("/api/health")
def health():
    return {"status": "ok", "schema_version": SCHEMA_VERSION}


@app.post("/api/review-status")
def review_status(body: ReviewStatusRequest):
    review, disclosure = web_reviews.CACHE.status(body.ticket)
    headers = {"Cache-Control": "no-store"}
    if review is None:
        return JSONResponse(status_code=404, content={"state": "unknown"}, headers=headers)
    if disclosure:
        headers["X-Shield-Review-Sent"] = disclosure
    content = review.model_dump(mode="json")
    if review.floor:
        content["advice"] = advice_for(Level.SUSPICIOUS, None, input="link")
    return JSONResponse(content=content, headers=headers)


@app.get("/api/dev/apk-pool")
async def apk_pool_status(request: Request):
    if os.environ.get("SHIELD_DEV_ENDPOINTS") != "1":
        raise HTTPException(status_code=404, detail="Not Found")
    pool = getattr(request.app.state, "apk_pool", None)
    return pool.snapshot() if pool is not None else EMPTY_STATUS.copy()


def _validate_text(text, live, expand):
    """The checks /api/analyse has always made on a message text (fixed messages, nothing from the text in them)."""
    if not text.strip():
        raise HTTPException(status_code=422, detail="Paste a message to check.")
    if len(text) > MAX_TEXT_CHARS:
        raise HTTPException(status_code=422, detail="Message is too long (max 20,000 characters).")
    _validate_expand(text, live, expand)


def _validate_expand(text, live, expand):
    if expand:
        links = extract_urls(text, MAX_URLS)
        if not live or len(expand) > 3 or any(u not in links or not suffix_match(parse_url(u)[0], SHORTENERS) for u in expand):
            raise HTTPException(status_code=422, detail="Only a short link from this message can be revealed.")


def _whole_url(text):
    token = text.strip()
    if any(char.isspace() for char in token):
        return False
    url = refang(token)
    return url.count("://") <= 1 and extract_urls(token) == [url]


def _lone_link(text):
    """The whole text is one link and nothing else. Unlike _whole_url, a final dot (x.pages.dev.) is allowed: it does not change the address."""
    token = text.strip()
    url = refang(token)
    return not any(char.isspace() for char in token) and url.count("://") <= 1 and extract_urls(token) == [url.rstrip(".")]


_REVIEW_LOOPBACK = frozenset(("127.0.0.1", "::1", "::ffff:127.0.0.1"))


def _review_access(request: Request) -> bool:
    if os.getenv("SHIELD_REVIEW_ALLOW_REMOTE") == "1":
        return True
    if request.client is None or request.client.host not in _REVIEW_LOOPBACK:
        return False
    if any(name in ("forwarded", "x-real-ip") or name.startswith("x-forwarded-") for name in request.headers):
        return False
    clients = request.headers.getlist("x-shield-client")
    keys = request.headers.getlist("x-shield-proxy-key")
    if clients or keys:
        expected = os.getenv("SHIELD_PROXY_KEY")
        return bool(expected and len(keys) == 1 and len(clients) == 1 and clients[0] in _REVIEW_LOOPBACK
                    and compare_digest(keys[0].encode(), expected.encode()))
    return os.getenv("SHIELD_REVIEW_UNVERIFIED_PROXY") != "1"


def _run(request, text, input_of, sender, live, expand, *, email=None, review_link=False, link_check=False, lone_link=False):
    """Analyse `text` and build the Report. input_of(text) names the Report's input (called inside the try, so a failure there is as silent as one in the
    analysis). Nothing the user sent may reach a log: the exception is dropped with `from None`.
    link_check: the caller is the Link check (/api/check, kind auto or link); only then, and only for one whole URL, are the piracy site names read (D61).
    lone_link: the caller is the Link or Message check; one free-hosted link on its own then gets the D65 wording."""
    t0 = time.perf_counter()
    try:
        rep = to_report(text, analyse(text, request.app.state.text_model, request.app.state.url_model, sender=sender, live=live, expand=tuple(expand), email=email),
                        input=input_of(text))
        if link_check and rep.input == "link" and _lone_link(text):   # a final dot changes nothing here; the paid review lookup below keeps _whole_url
            piracy.apply(rep)
        if review_link and rep.input == "link" and web_reviews.enabled() and _whole_url(text):
            web_reviews.apply(rep, allowed=_review_access(request))
        if lone_link and rep.input == "link" and _lone_link(text):   # last: the piracy rule and the web reviews may raise the level
            free_hosting_wording(rep)
    except Exception:
        # `from None`: an exception raised while reading the text can carry that text in its message (a pydantic error prints its input),
        # and uvicorn would write the chained traceback to the log. Nothing the user pasted may reach a log.
        raise HTTPException(status_code=500, detail="The analysis failed.") from None
    rep.meta.ms = round((time.perf_counter() - t0) * 1000, 1)
    return rep.model_dump(mode="json")


def _run_payment(body):
    """W4: the offline payments engine (shield.transactions). No network, no model, no file read; `live`, `expand`, `sender` and the other fields are ignored.
    payment_proof reads nothing (UP19). Nothing the user sent reaches a log or an error (fixed sentences, `from None`)."""
    t0 = time.perf_counter()
    if body.kind == "payment_proof":
        try:
            rep = transactions.payment_proof()
        except Exception:
            raise HTTPException(status_code=500, detail="The analysis failed.") from None
    else:
        text = body.text or ""
        if not text.strip():
            raise HTTPException(status_code=422, detail=PAYMENT_NEEDS_TEXT)
        if len(text) > MAX_TEXT_CHARS:
            raise HTTPException(status_code=422, detail=PAYMENT_TOO_LONG)
        try:
            rep = transactions.check_text(text, body.started)
        except transactions.PaymentInputError:
            raise HTTPException(status_code=422, detail=PAYMENT_TOO_LONG) from None   # the engine's own cap (5,000); its message is never passed on
        except Exception:
            raise HTTPException(status_code=500, detail="The analysis failed.") from None
    rep.meta.ms = round((time.perf_counter() - t0) * 1000, 1)
    return rep.model_dump(mode="json")


def _message_or_link(text):
    """A bare link is a link; everything else, including a UPI ID or a upi:// string (no payments engine until W3), is checked as a message."""
    return "link" if classify(text) == "link" else "message"


def _run_app(body):
    fields = APP_FIELDS.intersection(body.model_fields_set)
    if body.kind == "app":
        if fields:
            raise HTTPException(status_code=422, detail=INVALID_APP_FIELDS)
        if not body.text or not body.text.strip() or len(body.text) > 512:
            raise HTTPException(status_code=422, detail=INVALID_LOOKUP)
    else:
        if "hash_lookup" in fields:
            raise HTTPException(status_code=422, detail=INVALID_APP_FIELDS)
        if body.delivery_source is None or body.context is None or any(getattr(body, f) is None for f in fields):
            raise HTTPException(status_code=422, detail=INVALID_APP_FIELDS)
        if "text" in body.model_fields_set and (body.text is None or len(body.text) > 255):
            raise HTTPException(status_code=422, detail=INVALID_APP_FIELDS)
        if body.file_name is not None and body.text is not None and body.file_name != body.text:
            raise HTTPException(status_code=422, detail=INVALID_APP_FIELDS)
    t0 = time.perf_counter()
    try:
        rep = apps.lookup(body.text) if body.kind == "app" else apps.questionnaire(
            body.delivery_source, body.context, body.file_name if body.file_name is not None else body.text,
            body.loan_access, body.deposit_to_play, body.advance_fee)
    except apps.AppInputError:
        raise HTTPException(status_code=422, detail=INVALID_APP_FIELDS) from None
    except Exception:
        raise HTTPException(status_code=500, detail="The analysis failed.") from None
    rep.meta.ms = round((time.perf_counter() - t0) * 1000, 1)
    return rep.model_dump(mode="json")


@app.post("/api/analyse")
def analyse_message(body: AnalyseRequest, request: Request):
    _validate_text(body.text, body.live, body.expand)
    return _run(request, body.text, _message_or_link, body.sender, body.live, body.expand)


def check(body: CheckRequest, request: Request):
    """One endpoint for the tabs. auto / message: as /api/analyse. link: the same engine, but the text must be one link (422 otherwise). email: subject and
    body through the message engine as "email". Payments and Apps use independent offline policies; qr answers fixed 501. Same logging rules as
    /api/analyse: no text, subject, body, sender or link is ever logged or put into an error message."""
    if body.kind != "email" and EMAIL_FIELDS.intersection(body.model_fields_set):
        raise HTTPException(status_code=422, detail=INVALID_EMAIL_FIELDS)
    if body.kind not in APP_KINDS and APP_FIELDS.intersection(body.model_fields_set):
        raise HTTPException(status_code=422, detail=INVALID_APP_FIELDS)
    if body.kind not in BUILT_KINDS:
        raise HTTPException(status_code=501, detail=NOT_AVAILABLE)
    if body.started is not None and body.kind not in PAYMENT_KINDS:
        raise HTTPException(status_code=422, detail=STARTED_NOT_USED)
    if body.kind in APP_KINDS:
        return _run_app(body)
    if body.kind in PAYMENT_KINDS:
        return _run_payment(body)
    if body.kind == "email":
        if not (body.subject or "").strip() or not (body.body or "").strip():
            raise HTTPException(status_code=422, detail=EMAIL_INCOMPLETE)
        text = body.subject + "\n\n" + body.body
        if len(text) > MAX_TEXT_CHARS:
            raise HTTPException(status_code=422, detail=EMAIL_TOO_LONG)
        _validate_expand(text, body.live, body.expand)
        try:
            metadata = body.email_metadata()
        except ValueError:
            raise HTTPException(status_code=422, detail=INVALID_EMAIL_FIELDS) from None
        return _run(request, text, lambda _: "email", None, body.live, body.expand, email=metadata)
    text = body.text or ""
    _validate_text(text, body.live, body.expand)
    review_link = body.live and body.review_lookup and body.kind in ("auto", "link")
    if body.kind == "link":
        try:
            is_link = classify(text) == "link"
        except Exception:
            raise HTTPException(status_code=500, detail="The analysis failed.") from None
        if not is_link:
            raise HTTPException(status_code=422, detail=NOT_A_LINK)
        return _run(request, text, lambda _: "link", body.sender, body.live, body.expand, review_link=review_link, link_check=True, lone_link=True)
    return _run(request, text, _message_or_link, body.sender, body.live, body.expand, review_link=review_link, link_check=body.kind == "auto", lone_link=True)


async def _client_gone(receive):
    """Lv4b U2 / U5: returns when the server reports that the client has gone.

    After the last body message, receive() completes only on a disconnect or
    after the response is sent. A watch that fails never reports a disconnect."""
    try:
        while (await receive()).get("type") != "http.disconnect":
            pass
    except Exception:
        await asyncio.Event().wait()


async def _await_report(receive, result):
    """Lv4b U2-U4: the pool's Report, or None when the client went first.

    A Report that exists is returned even if the disconnect was also seen
    (U3). On every exit the watch stops and a result that is not done is
    cancelled, which is the pool's only cancel signal (U4)."""
    if result.done():
        return result.result()
    gone = asyncio.ensure_future(_client_gone(receive))
    try:
        await asyncio.wait((result, gone), return_when=asyncio.FIRST_COMPLETED)
        if result.done() and not result.cancelled():
            return result.result()
        return None
    finally:
        gone.cancel()
        if not result.done():
            result.cancel()


@app.post("/api/check")
async def check_request(request: Request):
    """JSON retains the original dispatch; multipart accepts APK and metadata.

    Questionnaire metadata stays in the body, outside ordinary access logs.
    """
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() == "multipart/form-data":
        if list(request.query_params.multi_items()) != [("kind", "apk")]:
            raise HTTPException(status_code=422, detail=INVALID_APP_FIELDS)
        try:
            data, metadata = await read_part(request, "apk", apk_analysis.MAX_BYTES,
                                             strict=True, metadata_field="metadata")
        except UploadTooLarge:
            return apk_analysis.unreadable(apk_analysis.SIZE_ERROR).model_dump(mode="json")
        except Exception:
            try:
                gone = await request.is_disconnected()
            except Exception:
                gone = False   # as U5: a check that fails never reports a disconnect
            if gone:
                return Response(status_code=CLIENT_CLOSED_STATUS)   # U1: the client left during the upload; no Report, no job
            # Multipart/header failures must not expose submitted bytes or a traceback.
            return apk_analysis.unreadable().model_dump(mode="json")
        answers = None
        try:
            fields = json.loads(metadata) if metadata else {}
            if (not isinstance(fields, dict) or set(fields) - APP_FIELDS
                    or any(value is None for value in fields.values())):
                raise ValueError()
            # These fields are upload-only; CheckRequest rejects them as extra JSON fields.
            declared_type = fields.pop("declared_type", None)
            double_extension = fields.pop("double_extension", False)
            if (declared_type is not None and (not isinstance(declared_type, str)
                                               or declared_type not in apk_analysis.DECLARED_TYPES)
                    or type(double_extension) is not bool):
                raise ValueError()
            if set(fields) & {"delivery_source", "context", "file_name"}:
                answers = Answers.model_validate(fields)
            elif fields:
                Answers(delivery_source="unknown", context="unknown", **fields)
        except (ValueError, RecursionError):
            raise HTTPException(status_code=422, detail=INVALID_APP_FIELDS) from None
        options = dict(loan_access=fields.get("loan_access"), deposit_to_play=fields.get("deposit_to_play"),
                       advance_fee=fields.get("advance_fee"), hash_lookup=fields.get("hash_lookup", False),
                       declared_type=declared_type, double_extension=double_extension)
        pool = getattr(request.app.state, "apk_pool", None)
        in_process = pool is None and (hasattr(request.app.state, "apk_pool") or not PoolConfig.from_env().workers)
        try:
            if pool is not None:
                options["answers"] = answers.model_dump(mode="json") if answers is not None else None
                result = pool.submit(data, options)
                data = None
                rep = await _await_report(request.receive, result)
                if rep is None:
                    return Response(status_code=CLIENT_CLOSED_STATUS)   # the client has gone: the job was cancelled, no Report is built
            elif in_process:
                rep = await run_in_threadpool(apk_analysis.check_apk, data, answers, **options)
            else:
                # Without lifespan there is no safe owner for worker processes.
                rep = failure_report(CRASH)
        except MemoryError:
            # Lv4b M4: in-process, the analysis itself ran out of memory, so it gets the same Report as the pool's memory
            # outcome (a worker's memory exit). In pool mode this is the parent's own failure (pool.submit or the wait): the
            # crash outcome, as for any other parent error (M5).
            rep = failure_report(MEMORY) if in_process else failure_report(CRASH)
        except Exception:
            rep = apk_analysis.unreadable() if in_process else failure_report(CRASH)
        finally:
            del data
        return rep.model_dump(mode="json")
    try:
        raw = await request.json()
    except Exception:
        raise HTTPException(status_code=422, detail="Provide a valid check request.") from None
    try:
        body = CheckRequest.model_validate(raw)
    except ValidationError as exc:
        if isinstance(raw, dict) and (raw.get("kind") == "email" or EMAIL_FIELDS.intersection(raw)):
            raise HTTPException(status_code=422, detail=INVALID_EMAIL_FIELDS) from None
        errors = exc.errors()
        if isinstance(raw, dict) and "review_lookup" in raw:
            if any(error["loc"] == ("review_lookup",) for error in errors):
                raise HTTPException(status_code=422, detail="Set the review lookup flag to true or false.") from None
            for error in errors:
                if error.get("input") is raw:
                    error["input"] = {key: value for key, value in raw.items() if key != "review_lookup"}
        raise RequestValidationError(errors, body=raw) from None
    return await run_in_threadpool(check, body, request)


@app.post("/api/ocr")
async def ocr_screenshot(request: Request, extract: Literal["upi"] | None = None):
    """multipart field "image" (PNG / JPEG / WEBP, <= 8 MB) -> {"text", "lines", "dropped", "ms"}. The Report contract is not involved:
    the page shows this text for the user to check and then posts it to /api/analyse."""
    too_large = HTTPException(status_code=413, detail="The screenshot is too large (max 8 MB).")
    try:
        data = await read_part(request, "image", MAX_IMAGE_BYTES)
    except UploadTooLarge:
        raise too_large from None
    except BadUpload:
        raise HTTPException(status_code=422, detail="Choose a screenshot to check.") from None
    try:
        res = await run_in_threadpool(read_image, data)   # Tesseract takes about a second and must not block the event loop
    except ImageTooLarge:
        raise too_large from None
    except UnsupportedImage as e:
        raise HTTPException(status_code=415, detail=str(e)) from None
    except ImageRejected as e:
        raise HTTPException(status_code=422, detail=str(e)) from None   # fixed plain-text messages, never anything from the image
    except OcrUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    except Exception:
        # `from None` as in /api/analyse: nothing read from the screenshot may reach a log through a chained traceback.
        raise HTTPException(status_code=500, detail="Reading the screenshot failed.") from None
    if not res["text"] and extract is None:
        raise HTTPException(status_code=422, detail="No text found in the screenshot.")
    result = {"text": res["text"], "lines": res["lines"], "dropped": res["dropped"], "ms": res["ms"]}
    if extract == "upi":
        from shield.ocr.upi import upi_ids_from_screenshot
        result["upi_ids"] = upi_ids_from_screenshot(res["text"])
    return result


@app.post("/api/qr")
async def qr_image(request: Request):
    """One ephemeral image -> up to eight independent, offline Report v6 results."""
    from shield.qr.reader import read_qr, QrError, MAX_BYTES
    from shield.qr.payload import payload_kind, payment, unknown
    try:
        data = await read_part(request, "image", MAX_BYTES, strict=True)
    except UploadTooLarge:
        raise HTTPException(413, "Use an image no larger than 8 MiB.") from None
    except BadUpload:
        raise HTTPException(422, "Choose one QR image to check.") from None
    try:
        decoded = await run_in_threadpool(read_qr, data)
    except QrError as exc:
        status = 503 if exc.code in ("unavailable", "busy") else 422
        raise HTTPException(status, str(exc)) from None
    results = []
    for payload in decoded["payloads"]:
        kind = payload_kind(payload)
        if kind == "upi":
            rep = payment(payload).model_dump(mode="json")
        elif kind == "website":
            try:
                rep = await run_in_threadpool(_run, request, payload, lambda _: "link", None, False, [])
            except HTTPException:
                rep = unknown("The website link could not be assessed offline.").model_dump(mode="json")
        else:
            rep = unknown("This QR payload format is not supported.").model_dump(mode="json")
        results.append({"kind": kind, "report": rep})
    return {"schema_version": SCHEMA_VERSION, "codes": results,
            "coverage": "partial" if decoded["partial"] else "complete",
            "message": ("Only the first eight detected QR codes were assessed." if decoded["partial"] else
                        "No readable QR code was found." if not results else
                        "Decoded content was checked offline. Images are not stored.")}


# run.sh enables Uvicorn's standard access logger. Its request target includes the raw query,
# and its client field includes an IP. Keep only registered route names and the HTTP outcome.
_ACCESS_PATHS = frozenset(route.path for route in app.routes)


def _private_access_record(record):
    if not isinstance(record.args, tuple) or len(record.args) != 5:
        return False
    _, method, target, version, status = record.args
    path = target.partition("?")[0]
    record.args = ("-", method if method in {"GET", "POST", "HEAD", "OPTIONS", "PUT", "PATCH", "DELETE"} else "-",
                   path if path in _ACCESS_PATHS else "-", version, status)
    return True


logging.getLogger("uvicorn.access").addFilter(_private_access_record)
