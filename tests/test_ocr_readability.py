"""Unreadable synthetic images are rejected before any message classification."""
import pytest
from shield.ocr import reader
from test_ocr import bubble, light

# Original d16 text from the demo before bb6fd6c.
KANNADA_GARBAGE = "ನಿಮ್ಮ ಬ್ಯಾಂಕ್ ಖಾತೆ ಇಂದು ಬ್ಲಾಕ್ ಆಗುತ್ತದೆ. ತಕ್ಷಣ OTP ಕಳುಹಿಸಿ."


def test_garbage_and_clean_images():
    with pytest.raises(reader.ImageRejected, match='could not be read clearly'):
        reader.read_image(light({"id": "d16", "text": KANNADA_GARBAGE}))
    clean = reader.read_image(bubble('Your OTP is 482913. Do not share it with anyone.'))
    assert '482913' in clean['text']
    assert 'Do not share' in clean['text']


@pytest.mark.parametrize('confidence, rejected', [(79.99, True), (80.0, False), (95.0, False)])
def test_confidence_boundary(confidence, rejected, monkeypatch):
    tsv = 'level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n'
    tsv += f'5\t1\t1\t1\t1\t1\t0\t0\t100\t20\t{confidence}\tHello\n'
    monkeypatch.setattr(reader, '_tesseract', lambda _: tsv)
    png = bubble('Hello')
    if rejected:
        with pytest.raises(reader.ImageRejected, match='Paste the message text instead'):
            reader.read_image(png)
    else:
        assert reader.read_image(png)['text'] == 'Hello'
