from collections import Counter

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from cdartwork import ocr


def _font(size):
    for name in ("arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    pytest.skip("geen TrueType-lettertype beschikbaar")


def test_read_tracklist_and_spine(tmp_path):
    f = _font(34)
    im = Image.new("RGB", (1500, 700), (15, 39, 68))
    d = ImageDraw.Draw(im)
    lines = ["1. Havenlicht 3:42", "2. Noorderstrand 4:15", "Opgenomen in Studio Kade, café Über"]
    for i, t in enumerate(lines):
        d.text((120, 40 + i * 70), t, fill=(244, 239, 230), font=f)
    d.text((120, 450), "© 2003 Zeewind Records", fill=(244, 239, 230), font=f)
    spine = Image.new("RGB", (640, 56), (240, 154, 92))
    ImageDraw.Draw(spine).text((10, 8), "LOTTE VERBEEK HAVENLICHT", fill=(13, 27, 46), font=f)
    im.paste(spine.rotate(90, expand=True), (10, 20))
    p = tmp_path / "a.tif"
    im.save(p, dpi=(300, 300))
    data = ocr.read(p, 0.85)
    t = data["text"]
    assert "Havenlicht 3:42" in t and "Noorderstrand 4:15" in t
    assert "café" in t and "Über" in t and "©" in t
    assert "LOTTE VERBEEK" in t
    # tracklist vóór copyright, rugtekst achteraan
    assert t.index("Havenlicht 3:42") < t.index("Zeewind") < t.index("LOTTE")
    for dbt in data["doubts"]:
        assert t[dbt["start"]:dbt["end"]] == dbt["word"]


def test_suggestions():
    known = Counter({"Noorderstrand": 3, "veerboot": 2, "Unauthorised": 1})
    assert ocr.suggestions("2.11", known)[0] == "2:11"
    assert "veerboot" in ocr.suggestions("veerb0ot", known)
    assert "Unauthorised" in ocr.suggestions("Unauthorlsed", known)
    assert ocr.suggestions("qwxz", known) == []
