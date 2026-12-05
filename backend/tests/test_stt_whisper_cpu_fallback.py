from __future__ import annotations

from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from services.stt.engines import STTEngine  # noqa: E402


class _BrokenCudaModel:
    def transcribe(self, *_args, **_kwargs):
        raise RuntimeError("Library cublas64_12.dll is not found or cannot be loaded")


class _CpuModel:
    def transcribe(self, *_args, **_kwargs):
        return iter([SimpleNamespace(text="CPU 兜底成功", no_speech_prob=0.0)]), None


def test_whisper_runtime_cuda_error_retries_once_on_cpu(monkeypatch):
    engine = STTEngine(model_size="base", language="zh")
    engine._model = _BrokenCudaModel()
    engine._device = "cuda"
    switched: list[bool] = []

    def switch_to_cpu():
        switched.append(True)
        engine._model = _CpuModel()
        engine._device = "cpu"

    monkeypatch.setattr(engine, "_fallback_to_cpu", switch_to_cpu)

    text = engine.transcribe(np.ones(16000, dtype=np.float32) * 0.1)

    assert text == "CPU 兜底成功"
    assert switched == [True]


def test_non_cuda_runtime_error_is_not_hidden():
    assert STTEngine._is_cuda_runtime_error(RuntimeError("decoder failed")) is False


class _CudaOnlyModel:
    """WhisperModel stand-in: cuda needs a runtime this machine does not have."""

    created: list[str] = []

    def __init__(self, model_size, device="cpu", compute_type="int8", download_root=None):
        self.model_size = model_size
        if device == "cuda":
            raise RuntimeError("Library cublas64_12.dll is not found or cannot be loaded")
        self.device = device
        _CudaOnlyModel.created.append(device)

    def transcribe(self, *_args, **_kwargs):
        return iter([]), None


def test_whisper_cuda_load_failure_falls_back_to_cpu(monkeypatch, tmp_path):
    """No GPU runtime (slim installer / downloaded pack) must not break loading."""
    from services.stt import asr_pack as asr_pack_module

    monkeypatch.setattr(asr_pack_module, "cache_dir", lambda: str(tmp_path))
    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=_CudaOnlyModel))
    monkeypatch.setattr(STTEngine, "_best_device", staticmethod(lambda: ("cuda", "float16")))
    _CudaOnlyModel.created.clear()

    engine = STTEngine(model_size="tiny", language="zh")
    engine.load_model()

    assert engine._device == "cpu"
    assert _CudaOnlyModel.created == ["cpu"]
    assert engine.is_loaded is True


def test_whisper_load_error_is_not_hidden(monkeypatch, tmp_path):
    from services.stt import asr_pack as asr_pack_module

    monkeypatch.setattr(asr_pack_module, "cache_dir", lambda: str(tmp_path))

    class _BrokenModel:
        def __init__(self, *_args, **_kwargs):
            raise RuntimeError("model.bin corrupt")

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=_BrokenModel))
    monkeypatch.setattr(STTEngine, "_best_device", staticmethod(lambda: ("cpu", "int8")))

    engine = STTEngine(model_size="tiny", language="zh")
    try:
        engine.load_model()
    except RuntimeError as exc:
        assert "corrupt" in str(exc)
    else:  # pragma: no cover - a silent failure would hide a real defect
        raise AssertionError("a non-CUDA load failure must not be swallowed")
