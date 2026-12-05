"""Acceptance check for the on-demand local ASR pack (real downloads).

Two stages, both real:

    python scripts/verify_asr_pack.py --stage install   # PyPI -> install -> import
    python scripts/verify_asr_pack.py --stage imports   # pack-only imports + decode

``--stage install`` downloads all 24 wheels from PyPI into ``--home`` (a scratch
CHENGZHU_HOME), verifies them, prefetches the Whisper weights and proves that
``faster_whisper`` then resolves *inside* the pack.

``--stage imports`` re-runs in a clean ``sys.path``: every ASR module (and a real
decode) must come from the pack directory, at the versions the manifest pins.
Run it in a fresh process, otherwise an already-imported module from the dev
interpreter would be reused and prove nothing.

Neither stage is part of the test suite (the suite never touches the network);
they are the evidence trail behind ``reports/CHENGZHU_V2_RUNTIME_ACCEPTANCE.md``.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"


def _prepare(home: str) -> None:
    os.environ["CHENGZHU_HOME"] = home
    os.makedirs(home, exist_ok=True)
    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))


def _site(home: str) -> str:
    return os.path.join(home, "cache", "asr-pack", "v1", "site-packages")


def _models(home: str) -> str:
    return os.path.join(home, "cache", "asr-pack", "v1", "models")


def stage_install(home: str, model: str, timeout: float) -> int:
    _prepare(home)
    from services.stt import asr_pack

    print(f"pack_root      = {asr_pack.pack_root()}")
    print(f"pack_bytes     = {asr_pack.manifest.TOTAL_BYTES} in {len(asr_pack.manifest.FILES)} wheels")
    print(f"installed before = {asr_pack.installed()}")

    # This dev interpreter has the runtime installed globally; the shipped
    # installer does not. Force the shipped behaviour so the download path runs.
    asr_pack.bundled = lambda: False  # type: ignore[assignment]
    asr_pack._bundled_probe = False  # type: ignore[attr-defined]
    asr_pack._import_ok = None  # type: ignore[attr-defined]
    sys.modules.pop("faster_whisper", None)

    started = time.time()
    status = asr_pack.start_install(model)
    last = ""
    while status["state"] not in {"ready", "error"}:
        line = (
            f"  {status['state']:>11} phase={status['phase']} "
            f"files={status['files_done']}/{status['files_total']} "
            f"{status['bytes']}/{status['total']} ({status['progress']:.1%})"
        )
        if line != last:
            print(line, flush=True)
            last = line
        time.sleep(1.0)
        status = asr_pack.status()
        if time.time() - started > timeout:
            print(f"TIMEOUT after {timeout:.0f}s")
            return 2

    print(f"final state={status['state']} error={status['error']!r} in {time.time() - started:.1f}s")
    if status["state"] != "ready":
        return 1
    print(f"installed={status['installed']} importable={status['importable']}")
    print(f"files={status['installed_files']} bytes={status['installed_bytes']}")

    import faster_whisper

    origin = os.path.abspath(faster_whisper.__file__)
    print(f"faster_whisper -> {origin}")
    inside = origin.startswith(os.path.abspath(asr_pack.site_packages_dir()))
    print("RESULT:", "PASS" if inside else "FAIL: not imported from the pack")
    return 0 if inside else 1


def stage_imports(home: str, model: str) -> int:
    site = _site(home)
    if not os.path.isdir(site):
        print(f"no pack at {site}")
        return 2
    expected = {
        "faster_whisper": "1.2.1",
        "ctranslate2": "4.9.2",
        "onnxruntime": "1.32.0",
        "tokenizers": "0.23.3",
        "av": "19.0.2",
        "numpy": "2.5.5",
    }
    for name in list(sys.modules):
        if name.split(".")[0] in set(expected) | {"huggingface_hub", "hf_xet"}:
            del sys.modules[name]
    # The interpreter's own site-packages must not be able to satisfy the import.
    sys.path[:] = [entry for entry in sys.path if "site-packages" not in entry.lower()]
    sys.path.insert(0, site)
    for root, _dirs, files in os.walk(site):
        if any(name.lower().endswith((".dll", ".pyd")) for name in files):
            os.add_dll_directory(root)

    import av
    import ctranslate2
    import faster_whisper
    import numpy as np
    import onnxruntime
    import tokenizers

    modules = {
        "faster_whisper": faster_whisper,
        "ctranslate2": ctranslate2,
        "onnxruntime": onnxruntime,
        "tokenizers": tokenizers,
        "av": av,
        "numpy": np,
    }
    failures = []
    for name, module in modules.items():
        origin = os.path.abspath(getattr(module, "__file__", "") or "")
        version = getattr(module, "__version__", "?")
        inside = origin.startswith(os.path.abspath(site))
        ok = inside and version == expected[name]
        print(f"{'ok' if ok else 'MISMATCH':>8}  {name} {version}  <- {origin}")
        if not inside:
            failures.append(f"{name} not imported from the pack")
        elif version != expected[name]:
            failures.append(f"{name} version {version} != manifest {expected[name]}")

    print(f"ctranslate2 cuda devices: {ctranslate2.get_cuda_device_count()}")

    from faster_whisper import WhisperModel

    model_instance = WhisperModel(model, device="cpu", compute_type="int8", download_root=_models(home))
    segments, info = model_instance.transcribe(
        np.zeros(16000, dtype=np.float32), language="zh", beam_size=1, vad_filter=True
    )
    print(f"decode ok: lang={info.language} duration={info.duration:.2f}s segments={[s.text for s in segments]}")

    for failure in failures:
        print("FAIL:", failure)
    print("RESULT:", "PASS (all ASR modules loaded from the pack, real decode succeeded)" if not failures else "FAIL")
    return 0 if not failures else 1


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=["install", "imports"], default="install")
    parser.add_argument("--home", default=os.path.join(os.environ.get("TEMP", "."), "cz-asr-home"))
    parser.add_argument("--model", default="tiny")
    parser.add_argument("--timeout", type=float, default=1800.0)
    args = parser.parse_args(argv[1:])
    if args.stage == "install":
        return stage_install(args.home, args.model, args.timeout)
    return stage_imports(args.home, args.model)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
