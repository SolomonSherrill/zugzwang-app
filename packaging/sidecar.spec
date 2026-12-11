# PyInstaller spec for the Zugzwang sidecar (BETA, packaging).
#   pyinstaller --noconfirm --distpath build/sidecar-dist --workpath build/sidecar-work packaging/sidecar.spec
# One-dir by default; ZUGZWANG_ONEFILE=1 builds the one-file variant (measured in BETA.md).
import os
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parent
ONEFILE = os.environ.get("ZUGZWANG_ONEFILE") == "1"

datas = [(str(ROOT / "zugzwang/assets/openings/eco"), "zugzwang/assets/openings/eco"),
         # MAIA-1B D: Maia-3's licence beside its port (zugzwang/maia/net.py, encode.py; AGPL-3.0)
         (str(ROOT / "zugzwang/maia/LICENSE-AGPL-3.0"), "zugzwang/maia"),
         # the ChessGoals rating table Friends reads (FRIENDS-1 R2); missing until BETA-5 C, when Friends
         # first ran in a packaged build (friends_status failed without it)
         (str(ROOT / "zugzwang/assets/ratings"), "zugzwang/assets/ratings"),
         # ANALYSIS-1: the explorer's manifest (its files are downloaded on first use, like the books)
         (str(ROOT / "zugzwang/assets/explorer"), "zugzwang/assets/explorer"),
         # OPEN-3: the opening descriptions (Wikipedia, CC BY-SA 4.0); only approved entries are shown
         (str(ROOT / "zugzwang/assets/openings/descriptions.json"), "zugzwang/assets/openings"),
         # UPDATE-1 C (UPDATES.md U4): the signed rules file every build ships (zugzwang/core/rules.py SHIPPED_PATH)
         (str(ROOT / "zugzwang/data/rules.signed.json"), "zugzwang/data")]
version_file = ROOT / "build" / "build_info.json"
if version_file.exists():
    datas.append((str(version_file), "zugzwang"))
try:
    import certifi
    datas.append((certifi.where(), "certifi"))
except ImportError:
    pass

# Windows: cryptography's Rust extension (_rust.pyd, an abi3t wheel on Python 3.15) imports
# python3t.dll, which PyInstaller 6.22.3 does not collect; without it the frozen sidecar dies at import
# ("DLL load failed while importing _rust", BETA-5 D, the third beta.5 CI run). The DLL is not always beside
# python.exe (setup-python's install has none at sys.base_prefix: the fourth run), so load the extension
# here and ask Windows which python3t.dll it loaded, and bundle that one.
binaries = []
if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes
    import cryptography.hazmat.bindings._rust  # noqa: F401  (loads python3t.dll)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    k32.GetModuleHandleW.restype = wintypes.HMODULE
    k32.GetModuleFileNameW.argtypes = [wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD]
    k32.GetModuleFileNameW.restype = wintypes.DWORD
    handle = k32.GetModuleHandleW("python3t.dll")
    if not handle:
        raise SystemExit("error: python3t.dll is not loaded after importing cryptography's _rust")
    buf = ctypes.create_unicode_buffer(32768)
    if not k32.GetModuleFileNameW(handle, buf, len(buf)):
        raise SystemExit(f"error: GetModuleFileNameW failed ({ctypes.get_last_error()})")
    print(f"sidecar.spec: bundling {buf.value} (loaded by cryptography's _rust.pyd)")
    binaries.append((buf.value, "."))

# Zstandard for the puzzle download (FIX-B6 B): the standard library's compression.zstd (3.14+, the C
# extension _zstd) when the build Python has it, else the zstandard package. Named here so the freeze
# collects it and the build log says which; a Python with neither stops the build rather than ship a
# sidecar whose puzzle download fails.
try:
    import compression.zstd  # noqa: F401
    zstd_imports = ["compression.zstd", "_zstd"]
except ImportError:
    try:
        import zstandard  # noqa: F401
        zstd_imports = collect_submodules("zstandard")
    except ImportError:
        raise SystemExit("error: no Zstandard decoder (compression.zstd or the zstandard package) in the build Python")
print(f"sidecar.spec: Zstandard from {zstd_imports[0]}")

# CLEAN-1 C: the sidecar's feature modules (sidecar/features/, imported by main.py), named as well as found
features = ["features"] + ["features." + p.stem for p in sorted((ROOT / "sidecar" / "features").glob("*.py"))
                           if p.stem != "__init__"]

a = Analysis(
    [str(ROOT / "sidecar" / "main.py")],
    pathex=[str(ROOT), str(ROOT / "sidecar")],
    binaries=binaries,
    datas=datas,
    # MAIA-1B D: numpy for Maia-3 (zugzwang/maia/), imported only when Maia is used, so named here
    hiddenimports=collect_submodules("zugzwang") + collect_submodules("chess") + zstd_imports + ["numpy"] + features,
    excludes=["tkinter", "test", "unittest", "pydoc_data", "pytest", "mypy"],
    noarchive=False,
)
pyz = PYZ(a.pure)
# UTF-8 mode: on Windows the locale code page is not UTF-8, and stdin carries JSON the
# webview wrote as UTF-8.
opts = [("X utf8_mode=1", None, "OPTION")]
if ONEFILE:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, opts, name="zugzwang-sidecar",
              console=True, upx=False, strip=False)
else:
    exe = EXE(pyz, a.scripts, opts, exclude_binaries=True, name="zugzwang-sidecar",
              console=True, upx=False, strip=False)
    coll = COLLECT(exe, a.binaries, a.datas, name="zugzwang-sidecar", upx=False, strip=False)
