"""Zelftest zonder scanner: maakt een nep-scan, past de standaardacties toe en maakt de FLAC- en Discogs-JPEG.
Gebruik: "CD-Artwork-Scanner.exe" --selftest uitvoer.json  (gebruikt in de build om de installer te controleren)."""
from __future__ import annotations

import json
import sys
import tempfile
import time
import traceback
from pathlib import Path


def run(out_file: str) -> int:
    result: dict = {"ok": False}
    try:
        import cv2
        import numpy as np
        from PIL import Image, ImageDraw, ImageFont

        from cdartwork import imaging

        t0 = time.time()
        tmp = Path(tempfile.mkdtemp(prefix="cdaw-selftest-"))
        dpi = 300
        W, H = int(260 / 25.4 * dpi), int(160 / 25.4 * dpi)
        aw = ah = int(120 / 25.4 * dpi)
        art = Image.new("RGB", (aw, ah), (240, 200, 120))
        d = ImageDraw.Draw(art)
        d.rectangle((0, ah // 2, aw, ah), fill=(30, 70, 140))
        font = ImageFont.load_default(size=56)
        d.text((40, 60), "1. Havenlicht 3:42", fill=(10, 20, 40), font=font)
        d.text((40, 140), "Studio Kade, café", fill=(10, 20, 40), font=font)
        bed = np.full((H, W, 3), 8, np.uint8)
        x0, y0 = (W - aw) // 2, (H - ah) // 2
        bed[y0:y0 + ah, x0:x0 + aw] = np.asarray(art)
        M = cv2.getRotationMatrix2D((W / 2, H / 2), 2.5, 1.0)
        bed = cv2.warpAffine(bed, M, (W, H), borderValue=(8, 8, 8))
        orig = tmp / "orig.tif"
        Image.fromarray(bed).save(orig, dpi=(dpi, dpi), compression="tiff_lzw")
        arch = tmp / "archief.tif"
        res = imaging.process(orig, arch, border_px=3, expected_mm=(120, 120),
                              enhance_opts={"do_descreen": True, "do_dust": True, "do_color": True})
        jpg = imaging.export_jpeg(arch, tmp / "01 Booklet voorkant.jpg", trim=3, border=3)
        flac = imaging.export_jpeg(arch, tmp / "cover.jpg", long_side=1400, quality=90, max_bytes=1_000_000, trim=3)
        result = {
            "ok": abs(abs(res.angle) - 2.5) < 0.3 and len(res.actions) >= 4 and flac["bytes"] <= 1_000_000,
            "angle": res.angle, "size_mm": res.size_mm, "actions": res.actions, "discogs": jpg, "flac": flac,
            "seconds": round(time.time() - t0, 1),
        }
    except Exception:  # noqa: BLE001
        result["error"] = traceback.format_exc()
    Path(out_file).write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1] if len(sys.argv) > 1 else "selftest.json"))
