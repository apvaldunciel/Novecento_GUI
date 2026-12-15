# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller recipe for the Windows standalone version (no Python needed).

Build with   packaging\\build_exe.bat   (see README, section "Building the .exe").
Result: dist\\NovecentoGUI\\NovecentoGUI.exe  (+ an _internal folder with the libraries).

One-FOLDER build on purpose: a one-file .exe unpacks all libraries to a temp
folder on every start, which antivirus software rescans each time -> slower.
"""
import glob
import os
import sys

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))

# When the build environment comes from Anaconda/Miniconda, some DLLs needed by
# standard-library modules (_ctypes -> libffi, _lzma, _bz2, _hashlib/_ssl) live
# in <conda>\Library\bin, where PyInstaller does not look. Bundle them so the
# .exe also works when built from a conda-based Python (python.org builds do
# not need this).
EXTRA_BINARIES = []
_conda_bin = os.path.join(sys.base_prefix, "Library", "bin")
if os.path.isdir(_conda_bin):
    for pattern in ("ffi*.dll", "liblzma.dll", "libbz2.dll", "libcrypto-*.dll", "libssl-*.dll"):
        EXTRA_BINARIES += [(dll, ".") for dll in glob.glob(os.path.join(_conda_bin, pattern))]
# set NOVECENTO_DEBUG_CONSOLE=1 before building to get a console window that
# shows Python errors (for diagnosing a build that does not start)
DEBUG_CONSOLE = os.environ.get("NOVECENTO_DEBUG_CONSOLE") == "1"

# Big modules the program never uses (keeps the folder smaller)
EXCLUDES = [
    "tkinter", "matplotlib", "IPython", "jupyter", "notebook", "pandas", "PIL",
    "PyQt5.QtWebEngine", "PyQt5.QtWebEngineCore", "PyQt5.QtWebEngineWidgets",
    "PyQt5.QtQml", "PyQt5.QtQuick", "PyQt5.QtMultimedia", "PyQt5.QtBluetooth",
    "PyQt5.QtSql", "PyQt5.QtNetwork", "PyQt5.QtDesigner", "PyQt5.QtTest",
    "pyqtgraph.opengl", "OpenGL", "PySide2", "PySide6", "PyQt6",
]

a = Analysis(
    [os.path.join(ROOT, "main.py")],
    pathex=[ROOT],
    binaries=EXTRA_BINARIES,
    datas=[(os.path.join(ROOT, "LICENSE"), ".")],
    hiddenimports=[],
    hookspath=[],
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="NovecentoGUI",
    console=DEBUG_CONSOLE,  # normally GUI only, no black console window
    upx=False,              # UPX-compressed files trigger more antivirus alarms
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="NovecentoGUI",
)
