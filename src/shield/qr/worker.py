"""Standalone decoder. stdin/stdout pipes only; no application/model imports."""
import io
import json
import sys
import warnings


def decode(data):
    from PIL import Image, ImageOps
    import zxingcpp
    warnings.simplefilter('error', Image.DecompressionBombWarning)
    if not data or len(data) > 8 * 1024 * 1024:
        return {'error': 'size'}
    with Image.open(io.BytesIO(data)) as image:
        if image.format not in ('PNG', 'JPEG', 'WEBP'):
            return {'error': 'type'}
        if image.width * image.height > 12_000_000:
            return {'error': 'pixels'}
        if getattr(image, 'n_frames', 1) != 1:
            return {'error': 'animated'}
        image.load()
        image = ImageOps.exif_transpose(image).convert('RGB')
        codes = zxingcpp.read_barcodes(image, formats=zxingcpp.BarcodeFormat.QRCode)
        payloads = []
        for code in codes[:8]:
            raw = bytes(code.bytes)
            try:
                value = raw.decode('utf-8', errors='strict') if len(raw) <= 8192 else None
            except UnicodeError:
                value = None
            payloads.append(value)
        return {'payloads': payloads, 'partial': len(codes) > 8}


if __name__ == '__main__':
    try:
        result = decode(sys.stdin.buffer.read(8 * 1024 * 1024 + 1))
    except ImportError:
        result = {'error': 'unavailable'}
    except BaseException:
        result = {'error': 'unreadable'}
    sys.stdout.write(json.dumps(result))
