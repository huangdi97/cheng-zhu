# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for the Chengzhu backend sidecar (R2 Stage AG).
#
# Build (from repo root):
#   python -m PyInstaller packaging/chengzhu-backend.spec --noconfirm --distpath build/sidecar --workpath build/pyinstaller
#
# Output: build/sidecar/chengzhu-backend/chengzhu-backend.exe (onedir: fast
# start, no temp extraction). Electron ships that folder as resources/backend.
#
# SECURITY / PRIVACY: only code, the example config and static assets are
# bundled. backend/config.json (a developer's real keys), data/, log/ and
# tmp/ are never included.
import os

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

REPO = os.path.abspath(os.path.join(SPECPATH, ".."))
BACKEND = os.path.join(REPO, "backend")
BUILD_PROVENANCE = os.path.join(REPO, "build", "provenance", "build-provenance.json")
if not os.path.isfile(BUILD_PROVENANCE):
    raise FileNotFoundError(
        "missing build/provenance/build-provenance.json; build via scripts/build_sidecar.py "
        "so exact source/runtime provenance is generated before PyInstaller"
    )

hiddenimports = []
for pkg in ("api", "services", "core", "evals"):
    hiddenimports += collect_submodules(pkg, filter=lambda name: ".tests" not in name)
hiddenimports += collect_submodules("uvicorn")
hiddenimports += [
    "websockets.legacy",
    "websockets.legacy.server",
    "multipart",
    "python_multipart",
    "sounddevice",
    "soundcard",
    "mss",
    "opencc",
    "docx",
    "pypdf",
    "pypdfium2",
    "pypdfium2_raw",
    "qrcode",
]

# Local speech recognition is a ~190 MB runtime (ctranslate2 62 MB, onnxruntime
# 44 MB for the VAD, PyAV codecs ~50 MB, tokenizers/HF hub ~17 MB) that only the
# "local whisper" provider needs. Shipping it inside every installer made the
# package ~200 MB, of which most users never touched that provider. It is now an
# opt-in build: `python scripts/build_sidecar.py --with-local-asr`.
# The app still transcribes through any external streaming ASR provider; when the
# local component is absent the engine says so instead of failing obscurely.
WITH_LOCAL_ASR = os.environ.get("CHENGZHU_SIDECAR_LOCAL_ASR", "0").strip() == "1"
LOCAL_ASR_PACKAGES = [
    "faster_whisper",
    "ctranslate2",
    "onnxruntime",
    "tokenizers",
    "huggingface_hub",
    "av",
]
if WITH_LOCAL_ASR:
    hiddenimports += LOCAL_ASR_PACKAGES

datas = [
    (BUILD_PROVENANCE, "."),
    (os.path.join(BACKEND, "config.example.json"), "."),
    (os.path.join(BACKEND, "assets"), "assets"),
    (os.path.join(BACKEND, "services", "capture", "_screen_capture_worker.py"), os.path.join("services", "capture")),
    (os.path.join(REPO, "LICENSE"), "."),
    (os.path.join(REPO, "THIRD_PARTY_NOTICES.md"), "."),
]
for pkg in (("faster_whisper",) if WITH_LOCAL_ASR else ()) + ("opencc", "certifi"):
    try:
        datas += collect_data_files(pkg)
    except Exception:  # noqa: BLE001 - optional runtime data
        pass

a = Analysis(
    [os.path.join(BACKEND, "sidecar.py")],
    pathex=[BACKEND],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    # Heavy ML stacks are never Chengzhu runtime deps; excluding them keeps a
    # polluted build interpreter from ballooning the installer.
    excludes=[
        "tkinter", "pytest", "matplotlib", "IPython", "notebook", "PyInstaller",
        "torch", "torchvision", "torchaudio", "triton", "tensorflow", "keras", "jax",
        "transformers", "sklearn", "scipy", "pandas", "cv2",
    ] + ([] if WITH_LOCAL_ASR else LOCAL_ASR_PACKAGES),
    noarchive=False,
)

# Video encoders ride along with PyAV but nothing in Chengzhu encodes video: the
# only media we touch is microphone audio (decoded via avcodec/swresample). Dropping
# them keeps audio decoding intact.
_VIDEO_ENCODER_HINTS = ("x265", "svtav1", "libaom", "libvpx")
a.binaries = [
    entry
    for entry in a.binaries
    if not any(hint in str(entry[0]).lower() for hint in _VIDEO_ENCODER_HINTS)
]
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="chengzhu-backend",
    debug=False,
    strip=False,
    upx=False,
    console=True,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="chengzhu-backend",
)
