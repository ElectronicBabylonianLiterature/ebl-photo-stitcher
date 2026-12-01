"""PyInstaller runtime hook for Cairo's CFFI dynamic loader."""
import ctypes.util
import sys
from pathlib import Path


if sys.platform == "darwin" and getattr(sys, "frozen", False):
    cairo = Path(sys._MEIPASS) / "libcairo.2.dylib"
    if not cairo.is_file():
        raise FileNotFoundError(f"Bundled Cairo library is missing: {cairo}")

    original_find_library = ctypes.util.find_library

    def find_bundled_cairo(name):
        if name in ("cairo-2", "cairo", "libcairo-2", "libcairo.2.dylib"):
            return str(cairo)
        return original_find_library(name)

    # cairocffi imports find_library and uses it to call ffi.dlopen. Give it
    # the absolute bundle path, not a path on the developer's machine.
    ctypes.util.find_library = find_bundled_cairo
    try:
        import cairocffi
    finally:
        ctypes.util.find_library = original_find_library
