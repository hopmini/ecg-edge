"""Suy luận AI trên nút biên (ONNX Runtime) phân loại 5 nhóm nhịp chuẩn AAMI + hỗ trợ OTA Hot-Reload."""

import logging
import os
import threading
import time
from typing import Dict, List, Optional, Tuple

import numpy as np

from application.config import Config
from application.services.model_registry_service import (
    BUNDLED_MODEL_PATH, BUNDLED_MODEL_SHA256, BUNDLED_MODEL_VERSION,
    PREPROCESSING, RESEARCH_LIMIT, validate_model,
)

logger = logging.getLogger("ecg.inference")

AAMI_LABELS = {
    0: ("N", "Nhóm N theo AAMI; không xác nhận sức khỏe bình thường"),
    1: ("S", "Ngoại tâm thu trên thất (Supraventricular Ectopic)"),
    2: ("V", "Ngoại tâm thu thất (Ventricular Ectopic - PVC)"),
    3: ("F", "Nhịp dung hợp (Fusion Beat)"),
    4: ("Q", "Nhóm Q theo AAMI; không thay thế đánh giá chất lượng SQI"),
}


def _softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits, axis=-1, keepdims=True)
    exps = np.exp(shifted)
    return exps / np.sum(exps, axis=-1, keepdims=True)


class ECGInferenceEngine:
    """Chạy ONNX model tại Edge; tự động fallback sang hình thái học nếu chưa có file .onnx."""

    def __init__(self, model_path: Optional[str] = None, model_version: str = "heuristic_v1") -> None:
        self._lock = threading.RLock()
        self.model_path = Config.ECG_MODEL_PATH if model_path is None else model_path
        self.model_version = "heuristic_v1"
        self.session = None
        self.input_name = None
        self.backend = "heuristic_fallback"
        self.checksum = None
        self.metadata = {}
        self.last_error = None
        self.previous_model = None
        if self.model_path and os.path.isfile(self.model_path):
            if os.path.realpath(self.model_path) == str(BUNDLED_MODEL_PATH.resolve()):
                self.reload_model(self.model_path, BUNDLED_MODEL_VERSION, BUNDLED_MODEL_SHA256, "INT8")
            else:
                self.reload_model(self.model_path, model_version if model_version != "heuristic_v1" else os.path.basename(self.model_path))
        elif self.model_path:
            self.last_error = "model_artifact_missing"

    @staticmethod
    def prepare_model(model_path, model_version, checksum=None, precision=None):
        validated = validate_model(model_path, checksum=checksum, precision=precision)
        return {**validated, "model_path": str(model_path), "model_version": model_version, "backend": "onnxruntime"}

    def snapshot(self):
        with self._lock:
            return {key: getattr(self, key) for key in (
                "session", "input_name", "model_path", "model_version", "backend", "checksum", "metadata")}

    def install_candidate(self, candidate):
        with self._lock:
            previous = self.snapshot()
            for key in previous:
                setattr(self, key, candidate[key])
            self.previous_model = previous
            self.last_error = None

    def reload_model(self, model_path: str, model_version: str, checksum=None, precision=None) -> bool:
        """Stage first; failed validation never changes the last loaded model."""
        try:
            candidate = self.prepare_model(model_path, model_version, checksum, precision)
            with self._lock:
                before, previous = self.snapshot(), self.previous_model
                try:
                    self.install_candidate(candidate)
                except Exception:
                    for key, value in before.items():
                        setattr(self, key, value)
                    self.previous_model = previous
                    raise
            return True
        except Exception:
            self.last_error = "model_validation_failed"
            return False

    def runtime_status(self):
        with self._lock:
            return {"backend": self.backend, "model_version": self.model_version,
                "checksum": self.checksum, "preprocessing": PREPROCESSING,
                "research_only": True, "limitations": RESEARCH_LIMIT if self.session else "Unvalidated morphology heuristic; no normal-health assurance.",
                "error_code": self.last_error}

    def predict_beats(
        self,
        beats: List[np.ndarray],
        r_peaks: Optional[List[int]] = None,
        fs: int = 360,
    ) -> Tuple[List[Dict], float]:
        t0 = time.perf_counter()
        if not beats:
            return [], 0.0
        if fs != 360 or any(np.asarray(beat).shape != (187,) or not np.isfinite(beat).all() for beat in beats):
            raise ValueError("inference_input_invalid")

        with self._lock:
            session = self.session
            input_name = self.input_name
            backend = self.backend
            version = self.model_version

        if session is not None and input_name is not None:
            batch = np.stack(beats, axis=0).astype(np.float32)[:, np.newaxis, :]
            try:
                logits = session.run(None, {input_name: batch})[0]
                if np.asarray(logits).dtype != np.float32 or np.asarray(logits).shape != (len(beats), 5) or not np.isfinite(logits).all():
                    raise ValueError("runtime_output_invalid")
                probs = _softmax(np.asarray(logits, dtype=np.float32))
            except Exception:
                with self._lock:
                    if self.session is session:
                        if not self.previous_model or self.previous_model["session"] is None:
                            self.previous_model = self.snapshot()
                        self.session = self.input_name = None
                        self.backend, self.model_version = "heuristic_fallback", "heuristic_v1"
                        self.checksum, self.metadata = None, {}
                        self.last_error = "runtime_inference_failed"
                # Explicit degradation; recursive call can only use fallback or a new validated model.
                return self.predict_beats(beats, r_peaks, fs)
            results = []
            for idx, p in enumerate(probs):
                cls_id = int(np.argmax(p))
                code, desc = AAMI_LABELS[cls_id]
                results.append(
                    {
                        "beat_index": idx,
                        "beat_class": code,
                        "anomaly_type": desc,
                        "confidence": round(float(p[cls_id]), 4),
                        "backend": backend,
                        "model_version": version,
                        "research_only": True,
                        "limitations": RESEARCH_LIMIT,
                    }
                )
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            return results, elapsed_ms

        rr_ratios = self._compute_rr_ratios(r_peaks, fs)
        results = []
        for idx, beat in enumerate(beats):
            rr_ratio = rr_ratios[idx] if idx < len(rr_ratios) else 1.0
            qrs_energy = float(np.mean(np.abs(beat - np.median(beat))))
            center = beat[50:74]
            is_inverted = (float(np.min(center)) < 0.12) and (float(np.max(center)) < 0.65)
            peak_pos = int(np.argmax(beat))

            if is_inverted or qrs_energy > 0.25:
                cls_id, conf = 2, 0.91
            elif rr_ratio < 0.78:
                cls_id, conf = 1, 0.84
            elif abs(peak_pos - 62) > 45:
                cls_id, conf = 4, 0.78
            else:
                cls_id, conf = 0, 0.96

            code, desc = AAMI_LABELS[cls_id]
            results.append(
                {
                    "beat_index": idx,
                    "beat_class": code,
                    "anomaly_type": desc,
                    "confidence": conf,
                    "backend": backend,
                    "model_version": version,
                    "research_only": True,
                    "limitations": "Unvalidated morphology heuristic; no normal-health assurance.",
                }
            )

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        return results, elapsed_ms

    @staticmethod
    def _compute_rr_ratios(r_peaks: Optional[List[int]], fs: int) -> List[float]:
        if not r_peaks or len(r_peaks) < 3:
            return []
        rr = np.diff(r_peaks) / float(fs)
        med = float(np.median(rr))
        if med <= 1e-6:
            return [1.0] * len(r_peaks)
        return [1.0] + [float(x / med) for x in rr]


_default_engine: Optional[ECGInferenceEngine] = None
_engine_lock = threading.RLock()


def get_inference_engine() -> ECGInferenceEngine:
    global _default_engine
    with _engine_lock:
        if _default_engine is None:
            _default_engine = ECGInferenceEngine()
        return _default_engine


def restore_cloud_selection(session_factory):
    """Actual application startup only; imports never read or activate a DB selection."""
    from application.models import AIModel
    from application.controllers.api_model import artifact_path
    engine = get_inference_engine()
    with session_factory() as db:
        model = db.query(AIModel).filter_by(is_active=True, deleted=False).first()
        if model:
            try:
                engine.reload_model(str(artifact_path(model)), model.version, model.provenance_json["artifact_sha256"], model.precision)
            except Exception:
                engine.last_error = "selected_artifact_unavailable"
