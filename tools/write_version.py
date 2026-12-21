"""Schrijft version_info.txt (Windows-bestandsversie) uit cdartwork/__init__.py."""
import re
from pathlib import Path

root = Path(__file__).resolve().parent.parent
v = re.search(r'__version__ = "([^"]+)"', (root / "cdartwork" / "__init__.py").read_text()).group(1)
nums = [int(x) for x in re.findall(r"\d+", v)][:3] + [0]
while len(nums) < 4:
    nums.insert(-1, 0)
t = tuple(nums[:4])
(root / "version_info.txt").write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={t}, prodvers={t}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('041304B0', [
      StringStruct('CompanyName', 'CD-Artwork-Scanner'),
      StringStruct('FileDescription', 'CD-Artwork-Scanner - cd-artwork scannen en lezen'),
      StringStruct('FileVersion', '{v}'),
      StringStruct('ProductName', 'CD-Artwork-Scanner'),
      StringStruct('ProductVersion', '{v}')])]),
    VarFileInfo([VarStruct('Translation', [0x0413, 1200])])
  ]
)
""", encoding="utf-8")
print(v)
