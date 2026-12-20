"""Maakt het app-icoon (cd met rode ring) als .ico en .png in assets/."""
from pathlib import Path

from PIL import Image, ImageDraw

out = Path(__file__).resolve().parent.parent / "assets"
out.mkdir(exist_ok=True)
S = 512
im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(im)
d.rounded_rectangle((16, 16, S - 16, S - 16), radius=110, fill=(23, 25, 29, 255))
c = S / 2
d.ellipse((c - 190, c - 190, c + 190, c + 190), fill=(42, 46, 53, 255))
d.ellipse((c - 150, c - 150, c + 150, c + 150), outline=(255, 75, 43, 255), width=34)
d.ellipse((c - 46, c - 46, c + 46, c + 46), fill=(255, 75, 43, 255))
d.ellipse((c - 16, c - 16, c + 16, c + 16), fill=(23, 25, 29, 255))
im.save(out / "cdartwork.png")
im.save(out / "cdartwork.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("icoon gemaakt in", out)
