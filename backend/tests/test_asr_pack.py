"""Local ASR pack: download, verification, atomic swap, uninstall.

These tests never touch PyPI or Hugging Face: the wheel list is replaced with
tiny wheels served by a local HTTP server, so every integrity rule (size, SHA256,
zip-slip, staging cleanup, previous-pack survival) is exercised for real.
"""
from __future__ import annotations

import hashlib
import http.server
import io
import json
import os
import sys
import threading
import time
import zipfile
from typing import Iterator

import pytest

from services.stt import asr_pack
from services.stt import asr_pack_manifest as pack_manifest


def _wheel(files: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, body in files.items():
            archive.writestr(name, body)
    return buffer.getvalue()


class _Server:
    """Tiny HTTP file server: path -> bytes."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.failures: dict[str, int] = {}
        handler = self._make_handler()
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def _make_handler(self):
        files = self.files
        failures = self.failures

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802 - stdlib name
                remaining = failures.get(self.path, 0)
                if remaining:
                    failures[self.path] = remaining - 1
                    self.send_error(503)
                    return
                body = files.get(self.path)
                if body is None:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_args) -> None:  # silence the test output
                return

        return Handler

    def url(self, path: str) -> str:
        host, port = self.httpd.server_address[:2]
        return f"http://{host}:{port}{path}"

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture()
def server() -> Iterator[_Server]:
    instance = _Server()
    try:
        yield instance
    finally:
        instance.close()


@pytest.fixture()
def pack(tmp_path, monkeypatch) -> Iterator[type]:
    """A clean pack module state writing into ``tmp_path``."""
    # Keep the real probe reachable: a couple of tests check bundled() itself.
    monkeypatch.setattr(asr_pack, "_fixture_original_bundled", asr_pack.bundled, raising=False)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(asr_pack, "cache_dir", lambda: str(home))
    monkeypatch.setattr(asr_pack, "_default_model", lambda: "base")
    monkeypatch.setattr(asr_pack, "download_model", lambda model="": str(home / "model-stub"))
    # The real check imports five native modules; the dedicated test below covers it.
    monkeypatch.setattr(asr_pack, "verify_runtime", lambda: [])
    # The shipped build has no runtime: pretend this dev machine is the same, so
    # the download path is what gets tested (not a pre-installed faster_whisper).
    monkeypatch.setattr(asr_pack, "bundled", lambda: False)
    original_path = list(sys.path)
    asr_pack._state.update(
        state="idle",
        phase=None,
        progress=0.0,
        bytes=0,
        total=0,
        files_done=0,
        error=None,
        started_at=None,
        finished_at=None,
        model=None,
    )
    asr_pack._activated = False
    asr_pack._import_ok = None
    try:
        yield asr_pack
    finally:
        sys.path[:] = original_path
        asr_pack._activated = False
        asr_pack._import_ok = None


def _use_manifest(monkeypatch, server: _Server, wheels: list[tuple[str, bytes]], *, break_sha=False,
                  break_size=False) -> None:
    entries = []
    for filename, body in wheels:
        path = f"/{filename}"
        server.files[path] = body
        digest = hashlib.sha256(body).hexdigest()
        if break_sha:
            digest = "0" * 64
        size = len(body) + (1 if break_size else 0)
        entries.append(("demo", "1.0.0", filename, server.url(path), digest, size))
    monkeypatch.setattr(asr_pack.manifest, "FILES", entries)
    monkeypatch.setattr(asr_pack.manifest, "TOTAL_BYTES", sum(len(body) for _name, body in wheels))


FAKE_MODULE = "packdemo/__init__.py"


def test_status_reports_missing_pack(pack):
    status = pack.status()
    assert status["installed"] is False
    assert status["bundled"] is False
    assert status["state"] == "idle"
    assert status["wheels"] == len(pack.manifest.FILES) > 0


def test_install_downloads_verifies_and_unpacks(pack, server, monkeypatch):
    wheels = [
        ("packdemo-1.0-py3-none-any.whl", _wheel({FAKE_MODULE: "VALUE = 1\n"})),
        ("packdemo_extra-1.0-py3-none-any.whl", _wheel({"packdemo_extra.py": "X = 2\n"})),
    ]
    _use_manifest(monkeypatch, server, wheels)

    status = pack._install_sync("base")

    assert status["installed"] is True
    assert status["state"] == "ready"
    assert status["progress"] == 1.0
    site = pack.site_packages_dir()
    assert os.path.isfile(os.path.join(site, "packdemo", "__init__.py"))
    assert os.path.isfile(os.path.join(site, "packdemo_extra.py"))
    marker = json.loads(open(pack._marker_path(), encoding="utf-8").read())
    assert marker["files"] == 2
    assert marker["bytes"] == sum(len(body) for _name, body in wheels)
    # The staging area and the downloaded archives must be gone.
    leftovers = [name for name in os.listdir(pack.pack_root()) if name.startswith(".")]
    assert leftovers == []


def test_sha256_mismatch_is_refused_and_leaves_nothing(pack, server, monkeypatch):
    wheels = [("packdemo-1.0-py3-none-any.whl", _wheel({FAKE_MODULE: "VALUE = 1\n"}))]
    _use_manifest(monkeypatch, server, wheels, break_sha=True)

    with pytest.raises(ValueError, match="SHA256"):
        pack._install_sync("base")

    status = pack.status()
    assert status["state"] == "error"
    assert "SHA256" in (status["error"] or "")
    assert status["installed"] is False
    assert os.path.isdir(pack.site_packages_dir()) is False
    assert [n for n in os.listdir(pack.pack_root()) if n.startswith(".")] == []


def test_size_mismatch_is_refused(pack, server, monkeypatch):
    wheels = [("packdemo-1.0-py3-none-any.whl", _wheel({FAKE_MODULE: "VALUE = 1\n"}))]
    _use_manifest(monkeypatch, server, wheels, break_size=True)

    with pytest.raises(ValueError, match="大小不符"):
        pack._install_sync("base")
    assert pack.status()["installed"] is False


def test_missing_file_is_reported_without_partial_install(pack, server, monkeypatch):
    wheel = _wheel({FAKE_MODULE: "VALUE = 1\n"})
    entries = [("demo", "1.0.0", "gone.whl", server.url("/gone.whl"),
                hashlib.sha256(wheel).hexdigest(), len(wheel))]
    monkeypatch.setattr(pack.manifest, "FILES", entries)
    monkeypatch.setattr(pack.manifest, "TOTAL_BYTES", len(wheel))

    with pytest.raises(Exception):  # noqa: B017 - HTTP 404 surfaces as an exception
        pack._install_sync("base")
    assert pack.status()["state"] == "error"
    assert pack.installed() is False


def test_zip_slip_is_refused(pack, server, monkeypatch):
    wheels = [("evil-1.0-py3-none-any.whl", _wheel({"../escaped.py": "PWNED = 1\n"}))]
    _use_manifest(monkeypatch, server, wheels)

    with pytest.raises(ValueError, match="unsafe path"):
        pack._install_sync("base")
    assert not os.path.exists(os.path.join(pack.pack_root(), "escaped.py"))


def test_wheel_data_purelib_lands_at_root(pack, server, monkeypatch):
    wheels = [("datawheel-1.0-py3-none-any.whl",
               _wheel({"datawheel-1.0.data/purelib/datamod.py": "D = 3\n"}))]
    _use_manifest(monkeypatch, server, wheels)

    pack._install_sync("base")
    assert os.path.isfile(os.path.join(pack.site_packages_dir(), "datamod.py"))


def test_failed_update_keeps_the_previous_pack(pack, server, monkeypatch):
    wheels = [("packdemo-1.0-py3-none-any.whl", _wheel({FAKE_MODULE: "VALUE = 1\n"}))]
    _use_manifest(monkeypatch, server, wheels)
    pack._install_sync("base")
    assert pack.installed() is True

    _use_manifest(monkeypatch, server, wheels, break_sha=True)
    with pytest.raises(ValueError):
        pack._install_sync("base")

    # The working pack is still there and still importable.
    assert pack.installed() is True
    assert os.path.isfile(os.path.join(pack.site_packages_dir(), "packdemo", "__init__.py"))


def test_activate_puts_pack_on_sys_path_once(pack, server, monkeypatch):
    wheels = [("packdemo-1.0-py3-none-any.whl", _wheel({FAKE_MODULE: "VALUE = 1\n"}))]
    _use_manifest(monkeypatch, server, wheels)
    pack._install_sync("base")

    assert pack.activate() is True
    assert pack.activate() is True
    assert sys.path.count(pack.site_packages_dir()) == 1
    assert sys.path[0] == pack.site_packages_dir()


def test_start_install_is_single_flight(pack, server, monkeypatch):
    wheels = [("packdemo-1.0-py3-none-any.whl", _wheel({FAKE_MODULE: "VALUE = 1\n"}))]
    _use_manifest(monkeypatch, server, wheels)

    first = pack.start_install("base")
    assert first["state"] in {"downloading", "installing", "ready"}
    second = pack.start_install("base")  # must not start a second worker
    assert second["state"] in {"downloading", "installing", "ready"}

    deadline = time.time() + 20
    while time.time() < deadline and pack.status()["state"] not in {"ready", "error"}:
        time.sleep(0.05)
    assert pack.status()["state"] == "ready"


def test_uninstall_removes_pack(pack, server, monkeypatch):
    wheels = [("packdemo-1.0-py3-none-any.whl", _wheel({FAKE_MODULE: "VALUE = 1\n"}))]
    _use_manifest(monkeypatch, server, wheels)
    pack._install_sync("base")
    pack.activate()
    root = pack.pack_root()

    # A fresh app process has not loaded the runtime, so the delete path is allowed.
    for name in ("faster_whisper", "ctranslate2", "onnxruntime", "av"):
        for module in [m for m in sys.modules if m == name or m.startswith(name + ".")]:
            del sys.modules[module]

    status = pack.uninstall()

    assert status["installed"] is False
    assert status["state"] == "idle"
    assert os.path.isdir(root) is False
    assert pack.site_packages_dir() not in sys.path


def test_uninstall_refuses_while_installing(pack, monkeypatch):
    pack._state.update(state="downloading")
    with pytest.raises(RuntimeError, match="正在安装"):
        pack.uninstall()


def test_progress_is_reported_while_downloading(pack, server, monkeypatch):
    body = _wheel({FAKE_MODULE: "VALUE = 1\n"})
    _use_manifest(monkeypatch, server, [("packdemo-1.0-py3-none-any.whl", body)])

    seen: list[float] = []
    original = pack._set_state

    def spy(**changes):
        if "progress" in changes:
            seen.append(float(changes["progress"]))
        original(**changes)

    monkeypatch.setattr(pack, "_set_state", spy)
    pack._install_sync("base")

    assert seen
    assert max(seen) == pytest.approx(1.0)


def test_bundled_build_skips_the_download(pack, monkeypatch):
    monkeypatch.setattr(pack, "bundled", lambda: True)
    status = pack.status()
    assert status["bundled"] is True

    assert pack.start_install("base")["state"] == "idle"


def test_transient_failure_is_retried(pack, server, monkeypatch):
    """A dropped connection (503/TLS EOF) must not abort the whole install."""
    filename = "packdemo-1.0-py3-none-any.whl"
    wheels = [(filename, _wheel({FAKE_MODULE: "VALUE = 1\n"}))]
    _use_manifest(monkeypatch, server, wheels)
    server.failures[f"/{filename}"] = 2  # fails twice, succeeds on the third attempt
    monkeypatch.setattr(pack, "_DOWNLOAD_BACKOFF", 0.01)

    pack._install_sync("base")

    assert pack.installed() is True
    assert pack.status()["state"] == "ready"


def test_persistent_failure_reports_error(pack, server, monkeypatch):
    filename = "packdemo-1.0-py3-none-any.whl"
    wheels = [(filename, _wheel({FAKE_MODULE: "VALUE = 1\n"}))]
    _use_manifest(monkeypatch, server, wheels)
    server.failures[f"/{filename}"] = 99
    monkeypatch.setattr(pack, "_DOWNLOAD_BACKOFF", 0.01)

    with pytest.raises(Exception):  # noqa: B017 - HTTP 503 surfaces as an exception
        pack._install_sync("base")
    status = pack.status()
    assert status["state"] == "error"
    assert status["installed"] is False
    assert [n for n in os.listdir(pack.pack_root()) if n.startswith(".")] == []


def test_installed_pack_is_installable_not_bundled(pack, server, monkeypatch):
    """Once the pack is on sys.path the runtime imports - but it is NOT bundled.

    This decides whether Settings shows 下载 or 卸载: if ``bundled()`` followed
    ``importable()`` the card would vanish and uninstall would answer 400.
    """
    monkeypatch.setattr(pack, "bundled", pack._fixture_original_bundled)
    monkeypatch.setattr(pack, "_bundled_probe", None)
    monkeypatch.setattr(pack, "_import_ok", None)
    monkeypatch.delitem(sys.modules, "faster_whisper", raising=False)

    wheels = [("fasterwhisper_stub-1.0-py3-none-any.whl",
               _wheel({"faster_whisper/__init__.py": "VERSION = 'stub'\n"}))]
    _use_manifest(monkeypatch, server, wheels)

    pack._install_sync("base")

    assert pack.importable() is True
    assert pack.bundled() is False
    status = pack.status()
    assert status["installed"] is True
    assert status["bundled"] is False

    monkeypatch.delitem(sys.modules, "faster_whisper", raising=False)


def test_runtime_verification_failure_is_reported(pack, server, monkeypatch):
    """A pack that cannot import must say so instead of claiming success."""
    wheels = [("packdemo-1.0-py3-none-any.whl", _wheel({FAKE_MODULE: "VALUE = 1\n"}))]
    _use_manifest(monkeypatch, server, wheels)
    monkeypatch.setattr(pack, "verify_runtime", lambda: ["av: ImportError"])

    with pytest.raises(RuntimeError, match="无法加载"):
        pack._install_sync("base")

    status = pack.status()
    assert status["state"] == "error"
    assert "av: ImportError" in (status["error"] or "")
    # The files stay on disk so a retry does not download everything again.
    assert os.path.isdir(pack.site_packages_dir()) is True


def test_manifest_does_not_duplicate_what_the_sidecar_ships():
    """The pack must not carry a second copy of a bundled distribution."""
    bundled = {name.lower() for name in pack_manifest.EXCLUDED_AS_ALREADY_BUNDLED}
    shipped = {entry[0].lower() for entry in pack_manifest.FILES}
    assert bundled, "the exclusion list must not be empty"
    assert bundled & shipped == set()
    assert pack_manifest.TOTAL_BYTES == sum(entry[5] for entry in pack_manifest.FILES)
    assert pack_manifest.TOTAL_BYTES < 85_000_000, "the pack grew back past 85 MB"

def test_uninstall_refuses_when_runtime_is_loaded(pack, server, monkeypatch):
    """A refused uninstall must not delete anything (it used to half-delete)."""
    wheels = [("packdemo-1.0-py3-none-any.whl", _wheel({FAKE_MODULE: "VALUE = 1\\n"}))]
    _use_manifest(monkeypatch, server, wheels)
    pack._install_sync("base")
    root = pack.pack_root()
    assert pack.installed() is True

    monkeypatch.setitem(sys.modules, "faster_whisper", object())
    with pytest.raises(RuntimeError, match="被当前进程使用"):
        pack.uninstall()

    assert os.path.isdir(root) is True
    assert os.path.isfile(pack._marker_path()) is True
    assert pack.status()["installed"] is True
    monkeypatch.delitem(sys.modules, "faster_whisper", raising=False)
