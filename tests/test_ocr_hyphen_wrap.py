"""Synthetic link wraps only; no URL is visited."""
import io

import pytest
from PIL import Image, ImageDraw
from fastapi.testclient import TestClient

from shield.api.main import app
from shield.ocr.reader import Line, join_wrapped_lines
from textprep import extract_urls
from ocr_render import LATIN_FONTS, font


def boxes(texts, lefts=None, tops=None):
    return [Line(text, (lefts or [40] * len(texts))[i], (tops or [40 + i * 50 for i in range(len(texts))])[i],
                 340, (tops or [40 + i * 50 for i in range(len(texts))])[i] + 30, 100)
            for i, text in enumerate(texts)]


@pytest.mark.parametrize("parts,want", [
    (["Visit sbi-kyc-", "update.top/login"], ["Visit sbi-kyc-update.top/login"]),
    (["https://lender.example.test/loan-", "application/step"], ["https://lender.example.test/loan-application/step"]),
    (["https://lender.example.test/loan-", "application-", "step"], ["https://lender.example.test/loan-application-step"]),
    (["An ordinary hyphen-", "ated word"], ["An ordinary hyphen-", "ated word"]),
    (["- item", "- another item"], ["- item", "- another item"]),
    (["-", "update.top/login"], ["-", "update.top/login"]),
    (["sbi-kyc -", "update.top/login"], ["sbi-kyc -", "update.top/login"]),
    (["sbi-kyc-", "- update.top/login"], ["sbi-kyc-", "- update.top/login"]),
])
def test_link_hyphen_wrap(parts, want):
    assert join_wrapped_lines(1000, boxes(parts)) == (want, 0)


@pytest.mark.parametrize("layout", [dict(lefts=[40, 140]), dict(tops=[40, 160])])
def test_link_wrap_respects_columns_and_blank_lines(layout):
    lines, dropped = join_wrapped_lines(1000, boxes(["sbi-kyc-", "update.top/login"], **layout))
    assert "sbi-kyc-update" not in "\n".join(lines)
    assert dropped == 0


def test_hyphen_wrapped_host_through_ocr_and_check():
    image = Image.new("RGB", (1000, 240), "white")
    draw = ImageDraw.Draw(image)
    face = font(LATIN_FONTS, 36)
    for y, line in zip((30, 90), ("Visit sbi-kyc-", "update.top/login")):
        draw.text((40, y), line, font=face, fill="black")
    png = io.BytesIO()
    image.save(png, format="PNG")
    with TestClient(app) as client:
        result = client.post("/api/ocr", files={"image": ("synthetic.png", png.getvalue(), "image/png")})
        assert result.status_code == 200
        text = result.json()["text"]
        assert "sbi-kyc-update.top/login" in text
        assert extract_urls(text) == ["sbi-kyc-update.top/login"]
        checked = client.post("/api/check", json={"kind": "message", "text": text})
        assert checked.status_code == 200
        children = checked.json()["children"]
        assert len(children) == 1
        assert children[0]["link"]["host"] == "sbi-kyc-update.top"
