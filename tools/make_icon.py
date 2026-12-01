"""Generate assets/icon.png and assets/icon.ico (multi-size) from code.

Usage: python tools/make_icon.py
"""

import os
import struct
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QBuffer, QByteArray, QIODevice  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

from crosshair_overlay.widgets import app_icon_image  # noqa: E402

SIZES = (16, 24, 32, 48, 64, 128, 256)


def png_bytes(size: int) -> bytes:
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    app_icon_image(size).save(buf, "PNG")
    buf.close()
    return bytes(ba)


def write_ico(path: Path) -> None:
    """ICO file whose entries are PNG images (supported since Windows Vista)."""
    images = [(s, png_bytes(s)) for s in SIZES]
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries, data = b"", b""
    for size, png in images:
        dim = 0 if size >= 256 else size  # 0 means 256 in the ICO format
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset + len(data))
        data += png
    path.write_bytes(header + entries + data)


def main() -> None:
    _app = QGuiApplication.instance() or QGuiApplication([])  # noqa: F841
    out = ROOT / "assets"
    out.mkdir(exist_ok=True)
    (out / "icon.png").write_bytes(png_bytes(256))
    write_ico(out / "icon.ico")
    print(f"wrote {out / 'icon.png'} and {out / 'icon.ico'}")


if __name__ == "__main__":
    main()
