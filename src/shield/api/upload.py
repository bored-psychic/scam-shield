"""Read one file field of a multipart upload into memory, with a hard size cap, without ever touching the disk.

Why not FastAPI's UploadFile / request.form(): Starlette keeps a file part in a SpooledTemporaryFile(max_size=1 MB) and writes anything
bigger to a temp file on disk. An ordinary phone screenshot is 1-3 MB, so that would store the image (D19: the image is never stored).
Here the python-multipart parser is fed the request stream directly, the one wanted part is collected into a bytearray, and the cap is
enforced as the bytes arrive (an oversize body is refused before it is read in full).
"""
import logging

from python_multipart.multipart import MultipartParser, parse_options_header

OVERHEAD = 64 * 1024   # room in the body for the boundary lines and the part headers around a file of max_bytes


class UploadTooLarge(Exception):
    pass

class BadUpload(Exception):
    """Not multipart/form-data, malformed, or the field is missing / empty."""


async def read_part(request, field, max_bytes, *, strict=False, metadata_field=None):
    """The bytes of the multipart part named `field`. Raises UploadTooLarge (body or part over the cap) or BadUpload."""
    mime, params = parse_options_header(request.headers.get("content-type", ""))
    boundary = params.get(b"boundary")
    if mime != b"multipart/form-data" or not boundary:
        raise BadUpload
    if strict and len(boundary) > 200:
        raise BadUpload
    limit = max_bytes + OVERHEAD
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > limit:
        raise UploadTooLarge   # refused before any of the body is read

    st = {"hf": b"", "hv": b"", "headers": {}, "active": False, "done": False}
    data = bytearray()
    parts = 0
    header_bytes = 0
    ended = False
    metadata = bytearray()
    seen_fields = set()

    def check_header(size):
        nonlocal header_bytes
        header_bytes += size
        if strict and header_bytes > 8192:
            raise BadUpload
    def end():
        nonlocal ended
        ended = True
    def part_begin():
        nonlocal parts
        parts += 1
        if strict and parts > (2 if metadata_field else 1):
            raise BadUpload
        st.update(hf=b"", hv=b"", headers={}, active=False)
    def header_field(b, s, e):
        check_header(e-s)
        st["hf"] += b[s:e]
    def header_value(b, s, e):
        check_header(e-s)
        st["hv"] += b[s:e]
    def header_end():
        if strict and st["hf"].lower() in st["headers"]:
            raise BadUpload
        st["headers"][st["hf"].lower()] = st["hv"]
        st["hf"] = st["hv"] = b""
    def headers_finished():
        _, p = parse_options_header(st["headers"].get(b"content-disposition", b""))
        name = p.get(b"name")
        if metadata_field is not None:
            if name not in (field.encode(), metadata_field.encode()) or name in seen_fields:
                raise BadUpload
            seen_fields.add(name)
            st["active"] = "metadata" if name == metadata_field.encode() else "file"
        else:
            st["active"] = name == field.encode() and not st["done"]
        if strict and not st["active"]:
            raise BadUpload
    def part_data(b, s, e):
        if st["active"]:
            target = metadata if st["active"] == "metadata" else data
            cap = 4096 if st["active"] == "metadata" else max_bytes
            if len(target) + (e - s) > cap:
                if st["active"] == "metadata":
                    raise BadUpload
                raise UploadTooLarge
            target.extend(b[s:e])
    def part_end():
        if st["active"]:
            st["done"], st["active"] = True, False

    parser = MultipartParser(boundary, {"on_part_begin": part_begin, "on_header_field": header_field, "on_header_value": header_value,
                                        "on_header_end": header_end, "on_headers_finished": headers_finished, "on_part_data": part_data,
                                        "on_part_end": part_end, "on_end": end})
    if strict:
        # Parser diagnostics can contain byte values from an untrusted header.
        # Disable only this parser instance, without changing the OCR logger.
        parser.logger = logging.Logger("shield.apk.multipart")
        parser.logger.disabled = True
    seen = 0
    try:
        async for chunk in request.stream():
            seen += len(chunk)
            if seen > limit:
                raise UploadTooLarge
            parser.write(chunk)
        parser.finalize()
    except UploadTooLarge:
        raise
    except Exception:
        raise BadUpload from None   # a malformed body: nothing from it goes into the error
    if not data or (strict and (not ended or not st["done"])):
        raise BadUpload
    return (bytes(data), bytes(metadata)) if metadata_field is not None else bytes(data)
