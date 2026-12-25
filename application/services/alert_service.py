"""Đánh giá mức độ nghiêm trọng (kèm SQI & HRV), chống spam cooldown, lưu PostgreSQL và gửi thông báo."""

import time
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from application.config import Config
from application.models.base import new_uuid, utcnow
from application.models.model_device import EdgeNode, WearableDevice
from application.models.model_ecg_alert import ECGAlert
from application.models.model_edge_metric import EdgeMetric
from application.models.model_wearer import Wearer
from application.models.model_notification import AlertNotification
from application.models.model_user import AuditLog

_last_alert_ts: Dict[Tuple[str, str], float] = {}


def evaluate_anomaly(
    predictions: List[Dict[str, Any]],
    bpm: Optional[float],
    bpm_low: int = Config.DEFAULT_BPM_LOW,
    bpm_high: int = Config.DEFAULT_BPM_HIGH,
    sqi_score: float = 1.0,
    sqi_status: str = "good",
    hrv: Optional[Dict[str, Any]] = None,
    *, sqi_gate: bool = True,
) -> Optional[Dict[str, Any]]:
    """Đánh giá bất thường có lọc chất lượng tín hiệu SQI để tránh báo động giả."""
    # 1. Kiểm tra chất lượng tín hiệu (tuột điện cực / nhiễu vận động quá nặng)
    if sqi_gate and (sqi_status == "poor" or sqi_score < 0.4):
        return {
            "beat_class": "POOR_SIGNAL",
            "anomaly_type": f"Tín hiệu kém / Tuột điện cực (SQI={sqi_score:.2f}) — Cần kiểm tra cảm biến",
            "severity": "info",
            "confidence": round(1.0 - sqi_score, 3),
        }

    # Keep morphology/HRV evidence even when an explicit rate threshold wins the label.
    findings = []
    abnormal_preds = [p for p in predictions if p["beat_class"] != "N"]
    priority = {"V": 4, "F": 3, "S": 2, "Q": 1}
    if abnormal_preds:
        top = max(abnormal_preds, key=lambda x: (priority.get(x["beat_class"], 0), x["confidence"]))
        findings.append({
            "beat_class": top["beat_class"], "anomaly_type": top["anomaly_type"],
            "severity": "critical" if top["beat_class"] in ("V", "F") else "warning",
            "confidence": top["confidence"],
        })
    if hrv and hrv.get("afib_suspect"):
        findings.append({
            "beat_class": "AFIB_SUSPECT",
            "anomaly_type": f"Nghi ngờ Rung nhĩ (RMSSD={hrv.get('rmssd_ms')}ms, pNN50={hrv.get('pnn50_pct')}%)",
            "severity": "critical", "confidence": 0.88,
        })
    rate = None
    if bpm is not None and bpm < bpm_low:
        rate = {"beat_class": "BRADY",
                "anomaly_type": f"Nhịp tim chậm bất thường ({bpm} BPM < {bpm_low})",
                "severity": "critical" if bpm < bpm_low - 10 else "warning", "confidence": 0.95}
    elif bpm is not None and bpm > bpm_high:
        rate = {"beat_class": "TACHY",
                "anomaly_type": f"Nhịp tim nhanh bất thường ({bpm} BPM > {bpm_high})",
                "severity": "critical" if bpm > bpm_high + 25 else "warning", "confidence": 0.95}
    if rate:
        # ponytail: one alert per window; retain other findings in bounded text until multi-alert contract is needed.
        if any(finding["severity"] == "critical" for finding in findings):
            rate["severity"] = "critical"
        for finding in findings:
            rate["anomaly_type"] += f"; Nhóm {finding['beat_class']} (nghiên cứu)"
        return rate
    return findings[0] if findings else None


def should_emit_alert(device_code: str, beat_class: str, cooldown_sec: int = Config.ALERT_COOLDOWN_SECONDS) -> bool:
    now = time.time()
    key = (device_code, beat_class)
    last = _last_alert_ts.get(key, 0.0)
    if (now - last) < cooldown_sec:
        return False
    _last_alert_ts[key] = now
    return True


def upsert_device_heartbeat(
    db: Session,
    device_code: str,
    edge_node_code: str,
    processing_mode: str = "edge",
    battery_level: Optional[float] = None,
    sqi_score: Optional[float] = None,
    edge_cpu_pct: Optional[float] = None,
    edge_ram_mb: Optional[float] = None,
    offline_queue_size: Optional[int] = None,
) -> Optional[Wearer]:
    now = utcnow()
    db.flush()  # Preserve caller's pending desired changes before refreshing the locked row.
    edge = db.query(EdgeNode).filter(EdgeNode.node_code == edge_node_code).populate_existing().with_for_update().first()
    if edge:
        edge.status = "online"
        # Desired mode survives delayed replay. Historical ingest is not an applied ACK.
        edge.hardware_info = {**(edge.hardware_info or {}), "last_ingest_mode": processing_mode, "last_ingest_observed_at": now.isoformat()}
        edge.last_heartbeat_at = now
        if edge_cpu_pct is not None:
            edge.cpu_percent = edge_cpu_pct
        if edge_ram_mb is not None:
            edge.memory_mb = edge_ram_mb
        if offline_queue_size is not None:
            edge.offline_queue_size = offline_queue_size

    device = db.query(WearableDevice).filter(WearableDevice.device_code == device_code).first()
    patient = None
    if device:
        device.status = "online"
        device.last_seen_at = now
        if battery_level is not None:
            device.battery_level = battery_level
        if sqi_score is not None:
            device.sqi_score = sqi_score
        if device.patient_id:
            patient = db.query(Wearer).filter(Wearer.id == device.patient_id).first()
    return patient


def save_ecg_alert(db: Session, payload: Dict[str, Any]) -> ECGAlert:
    from application.services.ecg_ingest_service import ingest_event
    result, _ = ingest_event(db, payload, "alert")
    return db.get(ECGAlert, result["id"])


def _insert_ecg_alert(db, payload, event, patient, segment):
    alert = ECGAlert(
        id=new_uuid(), patient_id=patient.id, session_id=event.session_id,
        ingest_event_id=event.id, segment_id=segment.id if segment else None,
        sampled_at=event.sampled_at, received_at=event.received_at,
        occurred_at=event.sampled_at,
        origin="ai" if payload["beat_class"] in ("S", "V", "F", "Q") and payload.get("model_backend") == "onnxruntime" else "rule",
        device_code=payload["device_code"],
        edge_node_code=payload["edge_node_code"],
        processing_mode=payload.get("processing_mode", "edge"),
        beat_class=payload["beat_class"],
        anomaly_type=payload["anomaly_type"],
        severity=payload.get("severity", "warning"),
        confidence=float(payload.get("confidence", 0.0)),
        bpm=payload.get("bpm"),
        sample_rate_hz=int(payload.get("sample_rate_hz", Config.ECG_SAMPLE_RATE)),
        sqi_score=float(payload.get("sqi_score", 1.0)),
        hrv_sdnn_ms=payload.get("hrv_sdnn_ms"),
        hrv_rmssd_ms=payload.get("hrv_rmssd_ms"),
        edge_inference_ms=float(payload.get("edge_inference_ms", 0.0)),
        end_to_end_latency_ms=float(payload.get("end_to_end_latency_ms", 0.0)),
        waveform_json=[],  # New waveform lives only in private float32 storage.
        r_peaks_json=payload.get("r_peaks") or [],
        synced_from_offline=bool(payload.get("synced_from_offline", False)),
        status="new",
    )
    db.add(alert)
    db.flush()
    db.add(AlertNotification(alert_id=alert.id, channel="dispatch", recipient="assigned-clinicians", status="pending", response_detail="Awaiting authorized provider dispatch"))
    db.add(AuditLog(actor_username=payload["edge_node_code"], actor_role="edge", action="clinical.update", resource_type="ecg_alert", resource_id=alert.id, metadata_json={"changed_fields": []}))
    return alert


def save_edge_metric(db: Session, payload: Dict[str, Any]) -> EdgeMetric:
    from application.services.ecg_ingest_service import ingest_event
    result, _ = ingest_event(db, payload, "metric")
    return db.get(EdgeMetric, result["id"])


def _insert_edge_metric(db, payload, event):
    raw_bytes = int(payload.get("raw_bytes_received", 0))
    cloud_bytes = int(payload.get("cloud_bytes_sent", 0))
    saved_pct = round(max(0.0, (1.0 - (cloud_bytes / raw_bytes)) * 100.0), 2) if raw_bytes > 0 else 0.0

    metric = EdgeMetric(
        patient_id=event.patient_id, session_id=event.session_id, ingest_event_id=event.id,
        sampled_at=event.sampled_at, received_at=event.received_at,
        edge_node_code=payload["edge_node_code"],
        device_code=payload["device_code"],
        processing_mode=payload.get("processing_mode", "edge"),
        window_seconds=float(payload.get("window_seconds", 5.0)),
        total_beats=int(payload.get("total_beats", 0)),
        abnormal_beats=int(payload.get("abnormal_beats", 0)),
        avg_bpm=payload.get("avg_bpm"),
        sqi_avg=float(payload.get("sqi_avg", 1.0)),
        raw_bytes_received=raw_bytes,
        cloud_bytes_sent=cloud_bytes,
        bandwidth_saved_pct=saved_pct,
        avg_inference_ms=float(payload.get("avg_inference_ms", 0.0)),
        avg_end_to_end_ms=float(payload.get("avg_end_to_end_ms", 0.0)),
        p95_end_to_end_ms=float(payload.get("p95_end_to_end_ms", 0.0)),
        edge_cpu_pct=float(payload.get("edge_cpu_pct", 0.0)),
        edge_ram_mb=float(payload.get("edge_ram_mb", 0.0)),
    )
    db.add(metric)
    return metric
