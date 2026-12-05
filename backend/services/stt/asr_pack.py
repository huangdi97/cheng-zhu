"""Local ASR pack: downloaded on demand, verified, then imported from user data.

The installer ships *without* local speech recognition, because that runtime is
~190 MB of native wheels (ctranslate2 62 MB, onnxruntime 44 MB for the VAD, PyAV
~50 MB, tokenizers/HF hub ~17 MB) and most people transcribe through an external
streaming provider. People who do want local Whisper ask for it once in
Settings, and this module fetches the exact wheels that make up that runtime:

- the download plan is ``asr_pack_manifest`` - pinned versions, PyPI URLs, sizes
  and SHA256 taken from pip's own resolver, so nothing about the content is
  guessed at runtime;
- every wheel is checked against both its size and its SHA256 before it is
  unpacked, so a tampered, stale or truncated file fails loudly;
- wheels are unpacked into a staging directory and renamed into place, so a
  failed download can never leave a half-installed runtime where imports would
  find it;
- the previous runtime stays usable until the new one is complete;
- the Whisper weights are prefetched into the same directory tree (``models/``)
  with byte progress, so the first transcription does not stall on 150 MB.

Nothing here imports ``faster_whisper`` until the pack is installed: a missing
pack is a normal state, not an error.
"""
from __future__ import annotations
import hashlib
import importlib.util
import json
import os
import shutil
import sys
import threading
import time
import urllib.request
import zipfile
from typing import Any, Callable, Optional, Type

from core.logger import get_logger
from services.storage.paths import cache_dir
from services.stt import asr_pack_manifest as manifest

_log = get_logger("stt.asr_pack")

_MARKER = "pack.json"
_SITE = "site-packages"
_MODELS = "models"
_CHUNK = 1 << 20
_TIMEOUT = 60.0
#: A flaky connection should not cost the whole install: each wheel is retried.
_DOWNLOAD_ATTEMPTS = 3
_DOWNLOAD_BACKOFF = 2.0
_IMPORT_NAME = "faster_whisper"

_state_lock = threading.Lock()
_state: dict[str, Any] = {
    "state": "idle",  # idle | downloading | installing | ready | error
    "phase": None,  # wheels | model
    "progress": 0.0,
    "bytes": 0,
    "total": 0,
    "files_done": 0,
    "files_total": len(manifest.FILES),
    "error": None,
    "started_at": None,
    "finished_at": None,
    "model": None,
}
_worker: Optional[threading.Thread] = None
_activated = False
_import_ok: Optional[bool] = None
_bundled_probe: Optional[bool] = None


# ---------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------

def pack_root() -> str:
    """Where the pack lives: ``<cache>/asr-pack/<pack version>``."""
    return os.path.join(cache_dir(), "asr-pack", manifest.PACK_VERSION)


def site_packages_dir() -> str:
    return os.path.join(pack_root(), _SITE)


def models_dir() -> str:
    """Whisper weights cache (also passed to faster-whisper as download_root)."""
    return os.path.join(pack_root(), _MODELS)


def _marker_path() -> str:
    return os.path.join(pack_root(), _MARKER)


def _read_marker() -> Optional[dict[str, Any]]:
    try:
        with open(_marker_path(), "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


# ---------------------------------------------------------------------------
# Import state
# ---------------------------------------------------------------------------

def _try_import() -> bool:
    try:
        __import__(_IMPORT_NAME)
        return True
    except Exception:  # noqa: BLE001 - absence is a normal state
        return False


def bundled() -> bool:
    """True when the runtime ships *inside* this build (``--with-local-asr``).

    Not the same question as "is it importable": once a downloaded pack is on
    ``sys.path`` the runtime imports fine while nothing was bundled, and the
    difference decides whether Settings offers download or uninstall. So this
    looks at *where* the module comes from, and answers once per process
    (a build property, not a runtime state).
    """
    global _bundled_probe
    if _bundled_probe is None:
        site = os.path.abspath(site_packages_dir())
        origin = ""
        module = sys.modules.get(_IMPORT_NAME)
        if module is not None:
            origin = os.path.abspath(getattr(module, "__file__", "") or "")
        else:
            try:
                spec = importlib.util.find_spec(_IMPORT_NAME)
            except (ImportError, ValueError):
                spec = None
            origin = os.path.abspath(spec.origin) if spec and spec.origin else ""
        _bundled_probe = bool(origin) and not origin.startswith(site)
    return _bundled_probe


#: Imported for real right after installing. ``numpy`` comes from the frozen
#: bundle (see ``EXCLUDED_AS_ALREADY_BUNDLED``), so this doubles as a check that
#: the sidecar still provides what the pack relies on.
REQUIRED_MODULES = ("numpy", "ctranslate2", "onnxruntime", "av", "faster_whisper")


def verify_runtime() -> list[str]:
    """Import the runtime for real and report what failed (empty list = usable)."""
    failures = []
    for name in REQUIRED_MODULES:
        try:
            importlib.import_module(name)
        except Exception as exc:  # noqa: BLE001 - reported, never raised here
            failures.append(f"{name}: {exc.__class__.__name__}")
    return failures


def installed() -> bool:
    marker = _read_marker()
    return bool(marker) and os.path.isdir(site_packages_dir())


def importable() -> bool:
    """Can the runtime be imported right now? Cached: importing it is not free."""
    global _import_ok
    if _import_ok is None:
        _import_ok = _try_import()
    return _import_ok


#: Only these mean "the pack is actually loaded": numpy ships inside the sidecar,
#: so it is imported at startup whether or not a pack exists.
HOT_MODULES = ("faster_whisper", "ctranslate2", "onnxruntime", "av")


def runtime_loaded() -> bool:
    """Is a downloaded runtime currently loaded in this process?"""
    return any(name in sys.modules for name in HOT_MODULES)



def activate() -> bool:
    """Put an installed pack on ``sys.path`` and its DLL folders on the loader.

    Safe to call repeatedly. Returns True when a pack is on the path.
    """
    global _activated, _import_ok
    site = site_packages_dir()
    if not os.path.isdir(site):
        return False

    if site not in sys.path:
        sys.path.insert(0, site)
    if _activated:
        return True
    added = 0
    for root, _dirs, files in os.walk(site):
        if not any(name.lower().endswith((".dll", ".pyd")) for name in files):
            continue
        try:
            os.add_dll_directory(root)  # type: ignore[attr-defined]
            added += 1
        except (AttributeError, OSError):
            pass
        os.environ["PATH"] = root + os.pathsep + os.environ.get("PATH", "")
    _activated = True
    _import_ok = None
    _log.info("local ASR pack on sys.path: %s (%d dll folders)", site, added)
    return True


# ---------------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------------

def _set_state(**changes: Any) -> None:
    with _state_lock:
        _state.update(changes)


def _snapshot() -> dict[str, Any]:
    with _state_lock:
        return dict(_state)


def model_present(model: str = "") -> bool:
    """Is a usable HF snapshot of ``model`` already under ``models/``?"""
    name = (model or _default_model() or "base").strip() or "base"
    repo = manifest.MODELS.get(name)
    if not repo:
        return False
    folder = os.path.join(models_dir(), "models--" + repo.replace("/", "--"))
    snapshots = os.path.join(folder, "snapshots")
    if not os.path.isdir(snapshots):
        return False
    for revision in os.listdir(snapshots):
        path = os.path.join(snapshots, revision)
        if os.path.isfile(os.path.join(path, "model.bin")):
            return True
    return False


def _default_model() -> str:
    try:
        from core.config import get_config

        return str(getattr(get_config(), "whisper_model", "") or "base")
    except Exception:  # noqa: BLE001 - status must never fail on config
        return "base"


def status() -> dict[str, Any]:
    snapshot = _snapshot()
    marker = _read_marker() or {}
    is_installed = installed()
    has_bundled = bundled()
    model = _default_model()
    return {
        "pack_version": manifest.PACK_VERSION,
        "install_dir": pack_root(),
        "models_dir": models_dir(),
        "bundled": has_bundled,
        "installed": is_installed,
        "importable": importable() if (is_installed or has_bundled) else False,
        "installed_files": marker.get("files"),
        "installed_bytes": marker.get("bytes"),
        "wheels": len(manifest.FILES),
        "pack_bytes": manifest.TOTAL_BYTES,
        "model": model,
        "model_present": model_present(model),
        "state": snapshot["state"],
        "phase": snapshot["phase"],
        "progress": round(float(snapshot["progress"]), 4),
        "bytes": snapshot["bytes"],
        "total": snapshot["total"],
        "files_done": snapshot["files_done"],
        "files_total": snapshot["files_total"],
        "error": snapshot["error"],
    }


# ---------------------------------------------------------------------------
# Download / install
# ---------------------------------------------------------------------------

def _download(url: str, target: str, report: Callable[[int], None]) -> str:
    """Stream ``url`` into ``target``, returning the SHA256 of what was written."""
    request = urllib.request.Request(
        url, headers={"User-Agent": f"chengzhu-asr-pack/{manifest.PACK_VERSION}"}
    )
    digest = hashlib.sha256()
    written = 0
    with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:  # noqa: S310 - https from the manifest
        with open(target, "wb") as handle:
            while True:
                chunk = response.read(_CHUNK)
                if not chunk:
                    break
                handle.write(chunk)
                digest.update(chunk)
                written += len(chunk)
                report(written)
    return digest.hexdigest()


def _extract_wheel(wheel: str, destination: str) -> None:
    """Unpack a wheel into ``destination`` (site-packages layout)."""
    with zipfile.ZipFile(wheel) as archive:
        for info in archive.infolist():
            name = info.filename.replace("\\", "/")
            if not name or name.endswith("/"):
                continue
            parts = name.split("/")
            if name.startswith("/") or ".." in parts:
                raise ValueError(f"unsafe path in wheel: {info.filename}")
            # Wheels may carry data/scripts into <name>.data/{purelib,platlib}/.
            if ".data/" in name:
                prefix, _, rest = name.partition(".data/")
                del prefix
                kind, _, remainder = rest.partition("/")
                if kind not in {"purelib", "platlib"} or not remainder:
                    continue
                parts = remainder.split("/")
            target = os.path.join(destination, *parts)
            if not os.path.abspath(target).startswith(os.path.abspath(destination)):
                raise ValueError(f"unsafe path in wheel: {info.filename}")
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with archive.open(info) as source, open(target, "wb") as handle:
                shutil.copyfileobj(source, handle)


def _install_wheels(staging: str) -> tuple[int, int]:
    """Download, verify and unpack every wheel. Returns (files, bytes)."""
    site = os.path.join(staging, _SITE)
    os.makedirs(site, exist_ok=True)
    buckets = os.path.join(staging, ".wheels")
    os.makedirs(buckets, exist_ok=True)
    done_bytes = 0
    total_bytes = manifest.TOTAL_BYTES
    for index, (name, version, filename, url, sha256, size) in enumerate(manifest.FILES, start=1):
        _set_state(files_done=index - 1, bytes=done_bytes, total=total_bytes)
        target = os.path.join(buckets, filename)

        def report(written: int, base: int = done_bytes) -> None:
            _set_state(
                bytes=base + written,
                progress=((base + written) / total_bytes) if total_bytes else 0.0,
            )

        # A dropped TLS connection should not cost the whole install: retry the
        # same wheel a few times before giving up (progress restarts for the file).
        last_error: Optional[BaseException] = None
        for attempt in range(1, _DOWNLOAD_ATTEMPTS + 1):
            try:
                actual = _download(url, target, report)
                break
            except Exception as exc:  # noqa: BLE001 - retried, then re-raised below
                last_error = exc
                if os.path.isfile(target):
                    os.remove(target)
                _log.warning(
                    "local ASR pack: %s attempt %d/%d failed: %s",
                    name, attempt, _DOWNLOAD_ATTEMPTS, exc,
                )
                if attempt == _DOWNLOAD_ATTEMPTS:
                    raise
                time.sleep(_DOWNLOAD_BACKOFF * attempt)
                report(0)
        else:  # pragma: no cover - the loop either breaks or raises
            raise RuntimeError(f"{name}=={version} 下载失败：{last_error}")
        on_disk = os.path.getsize(target)
        if on_disk != size:
            raise ValueError(f"{name}=={version} 大小不符：期望 {size} 字节，实际 {on_disk} 字节")
        if actual != sha256:
            raise ValueError(f"{name}=={version} SHA256 不符：期望 {sha256}，实际 {actual}")
        _extract_wheel(target, site)
        os.remove(target)
        done_bytes += size
        _set_state(files_done=index, bytes=done_bytes, progress=done_bytes / total_bytes if total_bytes else 0.0)
        _log.info("local ASR pack: %s==%s ok (%.1f MB)", name, version, size / 1e6)
    return len(manifest.FILES), done_bytes

def _progress_tqdm(report: Callable[[str, int, int], None]) -> Type[Any]:
    """A tqdm subclass that forwards byte progress to the pack state."""
    from tqdm.auto import tqdm as _tqdm

    class _PackProgress(_tqdm):  # type: ignore[misc, valid-type]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            kwargs.pop("disable", None)
            self._pack_label = str(kwargs.get("desc") or "file")
            super().__init__(*args, **kwargs)

        def update(self, n: int = 1) -> Any:  # type: ignore[override]
            result = super().update(n)
            report(self._pack_label, int(self.n or 0), int(self.total or 0))
            return result

        def close(self) -> None:
            report(self._pack_label, int(self.n or 0), int(self.total or 0))
            super().close()

    return _PackProgress


def download_model(model: str = "") -> str:
    """Fetch the Whisper weights into ``models/`` and return the snapshot path."""
    name = (model or _default_model() or "base").strip() or "base"
    repo = manifest.MODELS.get(name)
    if not repo:
        raise ValueError(f"未知的 Whisper 模型：{name}")
    activate()
    import huggingface_hub

    per_file: dict[str, tuple[int, int]] = {}

    def report(label: str, done: int, total: int) -> None:
        if total:
            per_file[label] = (done, total)
        position = sum(item[0] for item in per_file.values())
        ceiling = sum(item[1] for item in per_file.values())
        _set_state(
            bytes=position,
            total=ceiling,
            progress=(position / ceiling) if ceiling else 0.0,
        )

    _set_state(phase="model", state="downloading", model=name, bytes=0, total=0, progress=0.0)
    path = huggingface_hub.snapshot_download(
        repo,
        allow_patterns=manifest.MODEL_FILES,
        cache_dir=models_dir(),
        tqdm_class=_progress_tqdm(report),
    )
    return str(path)


def _swap_site_packages(staging: str) -> None:
    """Move the freshly built site-packages into place."""
    new_site = os.path.join(staging, _SITE)
    if not os.path.isdir(new_site):
        raise ValueError("安装包内容不完整：缺少 site-packages 目录")
    root = pack_root()
    os.makedirs(root, exist_ok=True)
    current = site_packages_dir()
    retired = os.path.join(root, ".site-packages-old")
    if os.path.isdir(current):
        shutil.rmtree(retired, ignore_errors=True)
        try:
            os.replace(current, retired)
        except OSError as exc:
            raise RuntimeError(
                "无法替换正在使用的本地语音识别组件：请退出成竹后重试（"
                f"{exc.__class__.__name__}）"
            ) from exc
    os.replace(new_site, current)
    shutil.rmtree(retired, ignore_errors=True)


def _install_sync(model: str = "") -> dict[str, Any]:
    root = pack_root()
    os.makedirs(root, exist_ok=True)
    staging = os.path.join(root, f".staging-{int(time.time())}")
    try:
        _set_state(state="downloading", phase="wheels", progress=0.0, error=None, bytes=0,
                   total=manifest.TOTAL_BYTES, files_done=0, files_total=len(manifest.FILES))
        files, downloaded = _install_wheels(staging)
        _set_state(state="installing", phase="wheels", progress=1.0)

        global _activated, _import_ok
        _activated = False
        _import_ok = None
        _swap_site_packages(staging)
        activate()

        marker = {
            "schema": manifest.SCHEMA,
            "pack_version": manifest.PACK_VERSION,
            "files": files,
            "bytes": downloaded,
            "wheels": [{"name": entry[0], "version": entry[1]} for entry in manifest.FILES],
            "installed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        with open(_marker_path(), "w", encoding="utf-8") as handle:
            json.dump(marker, handle, ensure_ascii=False, indent=2)

        failures = verify_runtime()
        if failures:
            raise RuntimeError("组件已下载，但无法加载：" + "；".join(failures))

        target = (model or _default_model() or "base").strip() or "base"
        if not model_present(target):
            download_model(target)

        _set_state(state="ready", phase=None, progress=1.0, error=None, finished_at=time.time())
        _log.info("local ASR pack installed: %s (%d wheels, %.1f MB)", root, files, downloaded / 1e6)
        return status()
    except Exception as exc:  # noqa: BLE001 - every failure is reported, never swallowed
        _set_state(state="error", error=str(exc), finished_at=time.time())
        _log.warning("local ASR pack install failed: %s", exc)
        raise
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def start_install(model: str = "") -> dict[str, Any]:
    """Start an install in the background and return the current status."""
    global _worker
    if bundled():
        return status()
    target = model or _default_model()
    with _state_lock:
        busy = _state["state"] in {"downloading", "installing"}
        if not busy:
            _state.update(
                state="downloading",
                phase="wheels",
                progress=0.0,
                error=None,
                bytes=0,
                total=manifest.TOTAL_BYTES,
                files_done=0,
                files_total=len(manifest.FILES),
                started_at=time.time(),
                finished_at=None,
                model=target,
            )
    if busy:  # a download is already running: report it, never start a second one
        return status()

    def run() -> None:
        try:
            _install_sync(target)
        except Exception:  # noqa: BLE001 - already recorded in the state
            pass

    _worker = threading.Thread(target=run, name="asr-pack-install", daemon=True)
    _worker.start()
    return status()


def uninstall() -> dict[str, Any]:
    """Delete the pack (runtime and cached weights).

    Refuses *before* touching anything when the runtime is already loaded in this
    process (Windows keeps the DLLs open), so a refused uninstall can never leave
    half a pack behind - that was a real defect: rmtree ran first, the marker was
    deleted, and the pack then reported "not installed" while files remained.
    """
    global _activated, _import_ok
    with _state_lock:
        if _state["state"] in {"downloading", "installing"}:
            raise RuntimeError("正在安装本地语音识别组件，请等待完成后再卸载")
    loaded = [name for name in HOT_MODULES if name in sys.modules]
    if runtime_loaded():
        raise RuntimeError(
            "本地语音识别组件正在被当前进程使用（" + "、".join(loaded) + "），"
            "请退出成竹后重新打开再卸载"
        )
    root = pack_root()
    shutil.rmtree(root, ignore_errors=True)
    site = site_packages_dir()
    if os.path.isdir(site):
        raise RuntimeError("本地语音识别组件仍被其它程序占用，未能删除：" + str(root))
    _activated = False
    _import_ok = None
    while site in sys.path:
        sys.path.remove(site)
    with _state_lock:
        _state.update(
            state="idle",
            phase=None,
            progress=0.0,
            bytes=0,
            total=0,
            files_done=0,
            error=None,
            finished_at=time.time(),
        )
    _log.info("local ASR pack removed: %s", root)
    return status()
