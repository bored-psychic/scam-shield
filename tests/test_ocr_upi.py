from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from shield.api.main import app
from shield.ocr.upi import upi_ids_from_screenshot
from shield.transactions.vpa import parse_upi_id


@pytest.mark.parametrize(("text", "want"), [
    ('UPI ID:("Refund.desk@YBL").', ["Refund.desk@YBL"]),
    ("Pay:refund.desk＠ybl, shop.demo@okaxis\nrefund.desk@YBL", ["refund.desk＠ybl", "shop.demo@okaxis"]),
    ("UPI://pay?pn=ignore@ybl&pa=sample%40okaxis&am=100", ["sample@okaxis"]),
    ("upi://pay?pa=aa@ybl&pa=bb@ybl upi://collect?pa=cc@ybl upi://pay?pa=dd%ZZybl", []),
    ("x@ybl ab@p aa@@ybl test@psp.in https://example.test/?pa=aa@ybl", []),
    ("Lookalikes: aa@0kaxis résumé@ybl", ["aa@0kaxis", "résumé@ybl"]),
    ("No payment address shown", []),
])
def test_ocr_upi_candidates(text, want):
    assert upi_ids_from_screenshot(text) == want
    assert all(parse_upi_id(candidate) for candidate in want)


def test_demo_payment_screenshot_uses_local_ocr():
    path = Path(__file__).resolve().parents[1] / "frontend/src/lib/__fixtures__/payment-screenshot-demo.png"
    response = TestClient(app).post("/api/ocr?extract=upi", files={"image": ("screenshot", path.read_bytes(), "image/png")})
    assert response.status_code == 200, response.text
    assert response.json()["upi_ids"] == ["refund.desk@ybl"]


def test_empty_ocr_can_return_an_empty_payment_candidate_list(monkeypatch):
    monkeypatch.setattr("shield.api.main.read_image", lambda _: dict(text="", lines=[], dropped=0, ms=0))
    client = TestClient(app)
    image = {"image": ("screenshot", b"synthetic", "image/png")}
    assert client.post("/api/ocr", files=image).status_code == 422
    response = client.post("/api/ocr?extract=upi", files=image)
    assert response.status_code == 200
    assert response.json()["upi_ids"] == []
