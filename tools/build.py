"""Build a stand-alone executable with PyInstaller.

    pip install -r requirements.txt pyinstaller
    python tools/build.py

Output: dist/DynamicCrosshair.exe (Windows), dist/DynamicCrosshair.app (macOS)
or dist/DynamicCrosshair (Linux).
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "DynamicCrosshair"

# pynput picks its backend at runtime, so PyInstaller cannot see it.
PYNPUT_BACKEND = {"win32": "win32", "darwin": "darwin"}.get(sys.platform, "xorg")


def main() -> None:
    subprocess.check_call([sys.executable, str(ROOT / "tools" / "make_icon.py")])
    args = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--windowed",
        "--name", NAME,
        "--exclude-module", "tkinter",
    ]
    for mod in ("keyboard", "mouse"):
        args += ["--hidden-import", f"pynput.{mod}._{PYNPUT_BACKEND}"]
    args += ["--hidden-import", f"pynput._util.{PYNPUT_BACKEND}"]
    if sys.platform == "darwin":
        # A .app bundle; PyInstaller converts the PNG icon when Pillow is installed.
        args += ["--onedir", "--icon", str(ROOT / "assets" / "icon.png"),
                 "--osx-bundle-identifier", "io.github.dynamic-crosshair-overlay"]
    else:
        args += ["--onefile", "--icon", str(ROOT / "assets" / "icon.ico")]
    args.append(str(ROOT / "run_overlay.py"))
    subprocess.check_call(args, cwd=ROOT)
    print(f"\nDone - see {ROOT / 'dist'}")


if __name__ == "__main__":
    main()
