"""STT engine implementations: Whisper (local), Doubao, and generic HTTP ASR."""

import io
import gzip
import json
import logging
import struct
import time
import uuid
import wave
import numpy as np
import threading
from typing import Optional, Any

import requests

from core.logger import get_logger
from services.stt import _cuda
from services.stt import asr_pack
from .text_utils import TECH_VOCAB, _postprocess, _build_initial_prompt

_cuda.ensure_cuda_dll_path()

_log = get_logger("stt.engines")

try:
    import websocket
except ImportError:
    websocket = None


# ---------------------------------------------------------------------------
# Shared audio helpers
# ---------------------------------------------------------------------------

def _audio_to_pcm_int16(audio: np.ndarray) -> np.ndarray:
    if audio.dtype == np.float32 or audio.dtype == np.float64:
        if audio.max() <= 1.0 and audio.min() >= -1.0:
            return (audio * 32767).astype(np.int16)
        return np.clip(audio, -32768, 32767).astype(np.int16)
    if audio.dtype != np.int16:
        return audio.astype(np.int16)
    return audio


def _audio_to_wav_bytes(audio: np.ndarray, sample_rate: int = 16000) -> bytes:
    pcm = _audio_to_pcm_int16(audio)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(int(sample_rate or 16000))
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


# ---------------------------------------------------------------------------
# DoubaoSTT – Volcengine streaming ASR
# ---------------------------------------------------------------------------

DOUBAO_ASR_WS_URL = "wss://openspeech.bytedance.com/api/v3/sauc/bigmodel_async"
MSG_FULL_CLIENT_REQUEST = 0x01
MSG_AUDIO_ONLY = 0x02
MSG_FULL_SERVER_RESPONSE = 0x09
MSG_ERROR = 0x0F
FLAG_LAST_AUDIO = 0x02
COMPRESSION_GZIP = 0x01
CHUNK_MS = 200
CHUNK_SAMPLES = 16000 * CHUNK_MS // 1000


def _build_ws_frame_full_request(
    app_key: str,
    boosting_table_id: str,
    language: str = "",
    *,
    enable_nonstream: bool = True,
    result_type: str = "single",
    end_window_size: int = 400,
    force_to_speech_time: int = 1000,
    enable_accelerate_text: bool = True,
    accelerate_score: int = 5,
    enable_ddc: bool = True,
    enable_punc: bool = True,
    enable_itn: bool = True,
    show_utterances: bool = True,
) -> bytes:
    """Build the full client request frame for Doubao streaming ASR.

    - bigmodel_async (双向流式优化版) 推荐参数: enable_nonstream 二遍识别,
      result_type=single 增量返回, end_window_size 提前判停 (min 200ms),
      enable_accelerate_text 首字加速, enable_ddc 语义顺滑。
    - 注意: audio.language 仅 bigmodel_nostream 支持, 双向流式(含 async)不传
      language 时默认支持中英文+方言自动识别, 传了反而可能报错。
    """
    audio: dict[str, Any] = {
        "format": "pcm",
        "rate": 16000,
        "bits": 16,
        "channel": 1,
    }
    lang = (language or "").strip()
    if lang and lang != "auto":
        audio["language"] = lang
    request: dict[str, Any] = {
        "model_name": "bigmodel",
        "enable_itn": bool(enable_itn),
        "enable_punc": bool(enable_punc),
        "enable_ddc": bool(enable_ddc),
        "enable_nonstream": bool(enable_nonstream),
        "result_type": result_type if result_type in ("full", "single") else "single",
        "show_utterances": bool(show_utterances),
    }
    if enable_nonstream:
        request["end_window_size"] = max(200, int(end_window_size or 400))
        if force_to_speech_time and int(force_to_speech_time) > 0:
            request["force_to_speech_time"] = max(1, int(force_to_speech_time))
    if enable_accelerate_text and int(accelerate_score or 0) > 0:
        request["enable_accelerate_text"] = True
        request["accelerate_score"] = max(0, min(20, int(accelerate_score or 0)))
    req: dict[str, Any] = {
        "user": {"uid": app_key},
        "audio": audio,
        "request": request,
    }
    if boosting_table_id and boosting_table_id.strip():
        req["request"]["corpus"] = {"boosting_table_id": boosting_table_id.strip()}
    payload_raw = json.dumps(req, ensure_ascii=False).encode("utf-8")
    payload = gzip.compress(payload_raw)
    header = bytes([0x11, 0x10, 0x11, 0x00])
    return header + struct.pack(">I", len(payload)) + payload


def _parse_doubao_result_payload(payload: dict) -> dict:
    """Normalize a full-server response payload into streaming-friendly fields.

    Returns dict with keys:
      - text:     result.text (whole / incremental recognized text)
      - definite: list of definite (sentence-final, nostream 二遍) utterance texts
      - partial:  latest non-definite utterance text (live partial)
    """
    res = payload.get("result") or {}
    if not isinstance(res, dict):
        return {"text": "", "definite": [], "partial": ""}
    text = (res.get("text") or "").strip()
    definite: list[str] = []
    partial = ""
    utterances = res.get("utterances")
    if isinstance(utterances, list):
        for u in utterances:
            if not isinstance(u, dict):
                continue
            ut = (u.get("text") or "").strip()
            if not ut:
                continue
            if u.get("definite"):
                definite.append(ut)
            else:
                partial = ut
    return {"text": text, "definite": definite, "partial": partial}


def _build_ws_frame_audio(pcm_chunk: bytes, is_last: bool = False) -> bytes:
    payload = gzip.compress(pcm_chunk)
    header = bytes([0x11, 0x22 if is_last else 0x20, 0x01, 0x00])
    return header + struct.pack(">I", len(payload)) + payload


def _parse_ws_response(data: bytes) -> tuple[int, Optional[dict]]:
    if len(data) < 4:
        return 0, None
    msg_type = (data[1] >> 4) & 0x0F
    compression = data[2] & 0x0F
    if msg_type == MSG_ERROR:
        return MSG_ERROR, None
    if msg_type == MSG_FULL_SERVER_RESPONSE:
        if len(data) < 12:
            return msg_type, None
        payload_size = struct.unpack(">I", data[8:12])[0]
        if len(data) < 12 + payload_size:
            return msg_type, None
        raw = data[12 : 12 + payload_size]
        if compression == COMPRESSION_GZIP:
            try:
                raw = gzip.decompress(raw)
            except Exception:
                _log.warning("_parse_ws_response gzip decompress failed")
                return msg_type, None
        try:
            payload = json.loads(raw.decode("utf-8"))
            return msg_type, payload
        except Exception:
            _log.warning("_parse_ws_response invalid JSON at offset %d", len(raw))
            return msg_type, None
    return msg_type, None


class DoubaoSTT:
    """豆包流式语音识别模型，WebSocket 双流式。

    支持两种鉴权方式（自动选择）：
    - 新版控制台：X-Api-Key（api_key 非空时优先使用）
    - 旧版控制台：X-Api-App-Key + X-Api-Access-Key
    """

    def __init__(
        self,
        app_id: str = "",
        access_token: str = "",
        api_key: str = "",
        resource_id: str = "volc.seedasr.sauc.duration",
        boosting_table_id: str = "",
    ):
        self.app_id = app_id or ""
        self.access_token = access_token or ""
        self.api_key = api_key or ""
        self.resource_id = resource_id or "volc.bigasr.sauc.duration"
        self.boosting_table_id = boosting_table_id or ""

    @property
    def model_size(self) -> str:
        return "doubao"

    @property
    def is_loaded(self) -> bool:
        return bool(self.api_key or self.access_token)

    @property
    def is_loading(self) -> bool:
        return False

    def load_model(self) -> None:
        pass

    def change_model(self, _model_size: str) -> None:
        pass

    def _build_headers(self) -> dict:
        if self.api_key:
            return {
                "X-Api-Key": self.api_key,
                "X-Api-Resource-Id": self.resource_id,
                "X-Api-Connect-Id": str(uuid.uuid4()),
            }
        app_key = self.app_id or self.access_token
        return {
            "X-Api-App-Key": app_key,
            "X-Api-Access-Key": self.access_token,
            "X-Api-Resource-Id": self.resource_id,
            "X-Api-Connect-Id": str(uuid.uuid4()),
        }

    def transcribe(self, audio: np.ndarray, sample_rate: int = 16000,
                   position: str = "后端开发", language: str = "Python") -> str:
        if not self.api_key and not self.access_token:
            return ""
        if websocket is None:
            raise RuntimeError("豆包流式识别依赖 websocket-client，当前环境未安装")
        app_key = self.app_id or self.access_token or self.api_key
        pcm = _audio_to_pcm_int16(audio)
        if sample_rate != 16000:
            n_orig = len(pcm)
            n_new = int(round(n_orig * 16000 / sample_rate))
            if n_new < 1:
                n_new = 1
            indices = np.linspace(0, n_orig - 1, n_new).astype(np.int32)
            pcm = pcm[indices]

        first_frame = _build_ws_frame_full_request(
            app_key,
            self.boosting_table_id,
            language="",
            result_type="full",
            end_window_size=600,
        )
        n_samples = len(pcm)
        chunks = []
        offset = 0
        while offset < n_samples:
            take = min(CHUNK_SAMPLES, n_samples - offset)
            chunk_bytes = pcm[offset : offset + take].tobytes()
            is_last = offset + take >= n_samples
            chunks.append(_build_ws_frame_audio(chunk_bytes, is_last=is_last))
            offset += take
        if not chunks:
            pad = np.zeros(CHUNK_SAMPLES, dtype=np.int16)
            chunks = [_build_ws_frame_audio(pad.tobytes(), is_last=True)]

        try:
            ws = websocket.create_connection(
                DOUBAO_ASR_WS_URL,
                header=[f"{k}: {v}" for k, v in self._build_headers().items()],
                timeout=10,
            )
            try:
                ws.send_binary(first_frame)
                time.sleep(0.05)
                for i, frame in enumerate(chunks):
                    ws.send_binary(frame)
                    if i % 10 == 9:
                        time.sleep(0.02)
                final_text = ""
                definite_parts: list[str] = []
                ws.settimeout(5)
                first_packet = True
                while True:
                    try:
                        raw = ws.recv()
                    except Exception:
                        break
                    if first_packet:
                        ws.settimeout(15)
                        first_packet = False
                    if raw is None:
                        break
                    if isinstance(raw, str):
                        raw = raw.encode("utf-8")
                    msg_type, payload = _parse_ws_response(raw)
                    if msg_type == MSG_ERROR:
                        code = struct.unpack(">I", raw[4:8])[0] if len(raw) >= 8 else 0
                        err_size = struct.unpack(">I", raw[8:12])[0] if len(raw) >= 12 else 0
                        err_msg = raw[12:12 + err_size].decode("utf-8", errors="replace") if err_size else ""
                        raise RuntimeError(f"豆包 ASR 错误: {code} {err_msg}")
                    if msg_type == MSG_FULL_SERVER_RESPONSE and payload:
                        info = _parse_doubao_result_payload(payload)
                        if info["text"]:
                            final_text = info["text"]
                        if info["definite"]:
                            definite_parts = info["definite"]
                if definite_parts:
                    final_text = "".join(definite_parts) or final_text
                return _postprocess(final_text) if final_text else ""
            finally:
                ws.close()
        except Exception as e:
            _log.warning("Doubao ASR error: %s", e, exc_info=True)
            if "websocket" in str(type(e).__name__).lower():
                raise RuntimeError(f"豆包 ASR 连接异常: {e}") from e
            raise


# ---------------------------------------------------------------------------
# GenericHTTPSTT – OpenAI-compatible multipart ASR
# ---------------------------------------------------------------------------

class GenericHTTPSTT:
    """通用 HTTP ASR: POST {base_url}/audio/transcriptions with multipart file."""

    def __init__(self, api_base_url: str, api_key: str, model: str,
                 custom_headers: str = ""):
        self.api_base_url = (api_base_url or "").rstrip("/")
        self.api_key = api_key or ""
        self.model = model or ""
        self.custom_headers = custom_headers or ""

    @property
    def model_size(self) -> str:
        return "generic"

    @property
    def is_loaded(self) -> bool:
        return bool(self.api_base_url and self.api_key and self.model)

    @property
    def is_loading(self) -> bool:
        return False

    def load_model(self) -> None:
        pass

    def change_model(self, _model_size: str) -> None:
        pass

    def _extract_text(self, data: Any) -> str:
        if isinstance(data, str):
            return data.strip()
        if not isinstance(data, dict):
            return ""
        for key in ("text", "transcript", "result", "content"):
            value = data.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        result = data.get("result")
        if isinstance(result, dict):
            for key in ("text", "transcript", "content"):
                value = result.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
        return ""

    def transcribe(self, audio: np.ndarray, sample_rate: int = 16000,
                   position: str = "后端开发", language: str = "Python") -> str:
        if not self.api_base_url:
            raise RuntimeError("通用 ASR Base URL 未配置")
        if not self.api_key:
            raise RuntimeError("通用 ASR API Key 未配置")
        if not self.model:
            raise RuntimeError("通用 ASR Model 未配置")

        url = f"{self.api_base_url}/audio/transcriptions"
        wav_bytes = _audio_to_wav_bytes(audio, sample_rate=sample_rate)
        headers = {"Authorization": f"Bearer {self.api_key}"}
        if self.custom_headers.strip():
            try:
                extra = json.loads(self.custom_headers)
                if isinstance(extra, dict):
                    headers.update({k: str(v) for k, v in extra.items()})
            except (json.JSONDecodeError, ValueError):
                for line in self.custom_headers.strip().splitlines():
                    line = line.strip()
                    if ":" in line:
                        k, v = line.split(":", 1)
                        headers[k.strip()] = v.strip()
        files = {"file": ("audio.wav", wav_bytes, "audio/wav")}
        data = {"model": self.model, "response_format": "json"}
        try:
            resp = requests.post(url, headers=headers, files=files, data=data, timeout=(10, 60))
            if resp.status_code >= 400:
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:300]}")
            ctype = resp.headers.get("content-type", "")
            if "json" in ctype.lower():
                payload = resp.json()
            else:
                try:
                    payload = resp.json()
                except Exception:
                    payload = resp.text
            text = self._extract_text(payload)
            return _postprocess(text) if text else ""
        except requests.exceptions.Timeout as e:
            raise RuntimeError(f"通用 ASR 请求超时: {e}") from e
        except requests.exceptions.RequestException as e:
            raise RuntimeError(f"通用 ASR 请求失败: {e}") from e


# ---------------------------------------------------------------------------
# STTEngine – Whisper (local)
# ---------------------------------------------------------------------------

class STTEngine:
    """Speech-to-text engine using faster-whisper."""

    TEMPERATURE_FALLBACK = [0.0, 0.2]

    def __init__(self, model_size: str = "base", language: str = "zh"):
        self.model_size = model_size
        self.language = language
        self._model = None
        self._lock = threading.Lock()
        self._loading = False
        self._device = "cpu"
        # Sticky language (auto mode): Whisper's language detection is a
        # second encoder pass (~0.5 s for base on CPU) on every decode. After
        # two consecutive confident detections agree, the language is pinned;
        # every STICKY_RECHECK-th decode detects again and unpins on change.
        self._sticky_lang: Optional[str] = None
        self._lang_votes: list[str] = []
        self._sticky_uses = 0

    STICKY_MIN_PROB = 0.8
    STICKY_RECHECK = 4

    def _decode_language(self) -> tuple[Optional[str], bool]:
        """(language to pass to Whisper, whether this decode auto-detects)."""
        if self.language not in ("auto", "zh-en"):
            return self.language, False
        if self._sticky_lang and self._sticky_uses < self.STICKY_RECHECK - 1:
            self._sticky_uses += 1
            return self._sticky_lang, False
        self._sticky_uses = 0
        return None, True

    def _observe_language(self, info, detected_now: bool) -> None:
        if not detected_now or info is None:
            return
        lang = str(getattr(info, "language", "") or "")
        prob = float(getattr(info, "language_probability", 0.0) or 0.0)
        if not lang or prob < self.STICKY_MIN_PROB:
            self._lang_votes.clear()
            return
        if self._sticky_lang and lang != self._sticky_lang:
            _log.info("Whisper sticky language %s -> re-detecting (heard %s p=%.2f)", self._sticky_lang, lang, prob)
            self._sticky_lang = None
            self._lang_votes = [lang]
            return
        self._lang_votes = (self._lang_votes + [lang])[-2:]
        if len(self._lang_votes) == 2 and self._lang_votes[0] == self._lang_votes[1]:
            self._sticky_lang = lang

    @property
    def sticky_language(self) -> Optional[str]:
        return self._sticky_lang

    STICKY_MIN_AVG_LOGPROB = -0.9
    PROMPT_ECHO_MARKERS = ("请优先", "英文原词", "技术面试语音", "口音不标准")

    def _sticky_mismatch(self, used_sticky: bool, segments, texts: list[str]) -> bool:
        """A decode under the pinned language that heard nothing, or heard it
        badly, is treated as a language switch: unpin and decode again with
        detection (the question must never be lost to a wrong pin)."""
        if not used_sticky:
            return False
        logprobs = [float(getattr(seg, "avg_logprob", 0.0) or 0.0) for seg in segments if (seg.text or "").strip()]
        weak = bool(logprobs) and (sum(logprobs) / len(logprobs)) < self.STICKY_MIN_AVG_LOGPROB
        # Under a wrong pin Whisper can also hallucinate its own initial
        # prompt ("请优先识别技术术语英文原词…") with a good log-probability.
        joined = " ".join(texts)
        echo = any(marker in joined for marker in self.PROMPT_ECHO_MARKERS)
        if texts and not weak and not echo:
            return False
        _log.info("Whisper sticky language %s looks wrong (empty=%s weak=%s echo=%s); re-detecting", self._sticky_lang, not texts, weak, echo)
        self._sticky_lang = None
        self._lang_votes.clear()
        self._sticky_uses = 0
        return True

    @staticmethod
    def _best_device() -> tuple[str, str]:
        try:
            import ctranslate2
            if ctranslate2.get_cuda_device_count() > 0:
                return "cuda", "float16"
        except Exception:
            pass
        return "cpu", "int8"

    def load_model(self):
        with self._lock:
            if self._model is not None:
                return
            self._loading = True
            try:
                # Local ASR is an optional component: put a downloaded pack on
                # sys.path before importing, so the same code works whether the
                # runtime ships inside the installer or is installed from Settings.
                asr_pack.activate()
                try:
                    from faster_whisper import WhisperModel
                except ImportError as exc:
                    raise RuntimeError(
                        "本地语音识别组件尚未安装。请在 设置 → 语音 → 本地语音识别 中"
                        "一键下载安装（约 91 MB），或改用外部流式 ASR 提供方。"
                    ) from exc
                device, compute_type = self._best_device()
                try:
                    self._model = WhisperModel(
                        self.model_size,
                        device=device,
                        compute_type=compute_type,
                        download_root=asr_pack.models_dir(),
                    )
                except Exception as exc:
                    # A GPU may be present while the CUDA runtime is not (the
                    # slim installer no longer ships cuBLAS/cuDNN, and the pack
                    # never did): fall back to CPU instead of failing the load.
                    if device != "cuda" or not self._is_cuda_runtime_error(exc):
                        raise
                    _log.warning("Whisper CUDA load failed; falling back to CPU: %s", exc)
                    device, compute_type = "cpu", "int8"
                    self._model = WhisperModel(
                        self.model_size,
                        device=device,
                        compute_type=compute_type,
                        download_root=asr_pack.models_dir(),
                    )
                self._device = device
                try:
                    # Warm up CUDA/cuDNN kernels so the first real decode is fast
                    warm = np.zeros(1600, dtype=np.float32)
                    warm_segments, _ = self._model.transcribe(
                        warm, language="zh", beam_size=1, vad_filter=False
                    )
                    list(warm_segments)
                except Exception as exc:
                    if device == "cuda" and self._is_cuda_runtime_error(exc):
                        _log.warning("Whisper CUDA warmup failed; falling back to CPU: %s", exc)
                        self._model = WhisperModel(
                            self.model_size,
                            device="cpu",
                            compute_type="int8",
                            download_root=asr_pack.models_dir(),
                        )
                        self._device = "cpu"
            finally:
                self._loading = False

    def change_model(self, model_size: str):
        if model_size == self.model_size and self._model is not None:
            return
        with self._lock:
            self._model = None
            self.model_size = model_size
        self.load_model()

    @staticmethod
    def _is_cuda_runtime_error(exc: BaseException) -> bool:
        message = str(exc).lower()
        return any(token in message for token in ("cuda", "cublas", "cudnn"))

    def _fallback_to_cpu(self) -> None:
        """Replace a CUDA model that failed at first real inference."""
        with self._lock:
            if self._device != "cuda":
                return
            from faster_whisper import WhisperModel

            self._model = WhisperModel(
                self.model_size,
                device="cpu",
                compute_type="int8",
                download_root=asr_pack.models_dir(),
            )
            self._device = "cpu"

    def _transcribe_with_runtime_fallback(self, audio_f, hotwords_str: str, kwargs: dict):
        def _call():
            try:
                segments, info = self._model.transcribe(audio_f, hotwords=hotwords_str, **kwargs)
            except TypeError:
                segments, info = self._model.transcribe(audio_f, **kwargs)
            # faster-whisper defers the actual encoder call until this
            # generator is consumed.  Materialize it inside the fallback
            # boundary so missing CUDA DLLs are caught here, not by the caller.
            return list(segments), info

        try:
            return _call()
        except RuntimeError as exc:
            if self._device != "cuda" or not self._is_cuda_runtime_error(exc):
                raise
            _log.warning("Whisper CUDA inference failed; retrying on CPU: %s", exc)
            self._fallback_to_cpu()
            return _call()

    def transcribe(self, audio: np.ndarray, sample_rate: int = 16000,
                   position: str = "后端开发", language: str = "Python") -> str:
        if self._model is None:
            self.load_model()

        audio_f = audio.astype(np.float32)
        if audio_f.max() > 1.0:
            audio_f = audio_f / 32768.0

        whisper_lang, detected_now = self._decode_language()
        used_sticky = whisper_lang is not None and self.language in ("auto", "zh-en")
        initial_prompt = _build_initial_prompt(position, language)

        hotwords_list = []
        for key in ["通用", language, position]:
            v = TECH_VOCAB.get(key)
            if v:
                for w in v.split():
                    if w and any(c.isascii() and c.isalpha() for c in w):
                        hotwords_list.append(w)
        hotwords_str = " ".join(dict.fromkeys(hotwords_list))[:900]

        kwargs = dict(
            language=whisper_lang,
            beam_size=3,
            temperature=self.TEMPERATURE_FALLBACK,
            initial_prompt=initial_prompt,
            condition_on_previous_text=False,
            vad_filter=True,
            vad_parameters=dict(
                min_silence_duration_ms=300,
                speech_pad_ms=200,
            ),
            word_timestamps=False,
            no_speech_threshold=0.6,
            log_prob_threshold=-1.0,
        )

        segments, info = self._transcribe_with_runtime_fallback(audio_f, hotwords_str, kwargs)
        self._observe_language(info, detected_now and len(audio_f) >= 1.5 * 16000)

        texts = []
        for seg in segments:
            text = seg.text.strip()
            if not text:
                continue
            if hasattr(seg, "no_speech_prob") and seg.no_speech_prob > 0.5:
                continue
            texts.append(text)

        if self._sticky_mismatch(used_sticky, segments, texts):
            return self.transcribe(audio, sample_rate, position=position, language=language)
        return _postprocess(" ".join(texts))

    def transcribe_fast(
        self,
        audio: np.ndarray,
        sample_rate: int = 16000,
        position: str = "后端开发",
        language: str = "Python",
    ) -> str:
        """Fast partial decode for streaming previews: beam_size=1, no VAD filter.

        Uses the same hotword/initial-prompt machinery as :meth:`transcribe`
        but trades a little accuracy for much lower latency, which is what
        live partial output needs. The authoritative batch path still calls
        :meth:`transcribe` (beam_size=3).
        """
        if self._model is None:
            self.load_model()

        audio_f = audio.astype(np.float32)
        if audio_f.max() > 1.0:
            audio_f = audio_f / 32768.0

        whisper_lang, detected_now = self._decode_language()
        used_sticky = whisper_lang is not None and self.language in ("auto", "zh-en")
        initial_prompt = _build_initial_prompt(position, language)

        hotwords_list = []
        for key in ["通用", language, position]:
            v = TECH_VOCAB.get(key)
            if v:
                for w in v.split():
                    if w and any(c.isascii() and c.isalpha() for c in w):
                        hotwords_list.append(w)
        hotwords_str = " ".join(dict.fromkeys(hotwords_list))[:900]

        kwargs = dict(
            language=whisper_lang,
            beam_size=1,
            temperature=0.0,
            initial_prompt=initial_prompt,
            condition_on_previous_text=False,
            vad_filter=False,
            word_timestamps=False,
            no_speech_threshold=0.6,
            log_prob_threshold=-1.0,
        )
        segments, info = self._transcribe_with_runtime_fallback(audio_f, hotwords_str, kwargs)
        self._observe_language(info, detected_now and len(audio_f) >= 1.5 * 16000)

        texts = []
        for seg in segments:
            text = seg.text.strip()
            if not text:
                continue
            texts.append(text)
        if self._sticky_mismatch(used_sticky, segments, texts):
            return self.transcribe_fast(audio, sample_rate, position=position, language=language)
        return _postprocess(" ".join(texts))

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    @property
    def is_loading(self) -> bool:
        return self._loading
