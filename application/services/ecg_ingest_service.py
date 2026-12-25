"""One transaction per canonical event; no provider dispatch during ingest."""
from collections import OrderedDict
from datetime import timedelta
import hashlib
import hmac
import json
import threading
import time

from fastapi import Depends, Header, HTTPException
from pydantic import ValidationError
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from application.config import Config
from application.database import get_db
from application.models import DeviceAssignment, EdgeNode, ECGIngestEvent, ECGSegment, MonitoringSession, Wearer, WearableDevice
from application.models.base import new_uuid, utcnow
from application.services.ecg_segment_service import segment_metadata, utc, write_waveform

_limits = OrderedDict()
_limit_lock = threading.Lock()


def ingest_key(x_edge_api_key: str | None = Header(default=None), db=Depends(get_db)):
    if not x_edge_api_key or len(x_edge_api_key) > 128:
        raise HTTPException(401, "Invalid X-Edge-API-Key")
    candidates = [Config.EDGE_API_KEY] + [row[0] for row in db.query(EdgeNode.api_key).filter(EdgeNode.deleted.is_(False), EdgeNode.api_key.isnot(None)).all()]
    if not any(value and hmac.compare_digest(value.encode(), x_edge_api_key.encode()) for value in candidates):
        raise HTTPException(401, "Invalid X-Edge-API-Key")
    return x_edge_api_key


def rate_limit(key):
    now = time.monotonic()
    key = hashlib.sha256(key.encode()).digest()
    # ponytail: single-process demo ceiling; use shared limiter before multiple workers.
    with _limit_lock:
        for old in list(_limits):
            if _limits[old][1] <= now-60:
                del _limits[old]
        count, started = _limits.get(key, (0, now))
        if count >= Config.INGEST_REQUESTS_PER_MINUTE or (key not in _limits and len(_limits) >= 10000):
            raise HTTPException(429, "Ingest rate limit reached")
        _limits[key] = (count+1, started)


def verified_context(db, payload, key=None, sample_count=0):
    node = db.query(EdgeNode).filter_by(node_code=payload["edge_node_code"], deleted=False).first()
    # Match lifecycle's wearable -> assignment -> session order, refreshing rows after lock waits.
    device = db.query(WearableDevice).filter_by(device_code=payload["device_code"], deleted=False).populate_existing().with_for_update().first()
    assignment_ref = db.query(MonitoringSession.assignment_id).filter_by(id=payload["session_id"], deleted=False).first()
    if not node or not device or not assignment_ref:
        raise HTTPException(403, "Invalid monitoring scope")
    if key is not None:
        expected = node.api_key or (Config.EDGE_API_KEY if node.node_code == Config.EDGE_NODE_ID else None)
        if not expected or not hmac.compare_digest(expected.encode(), key.encode()):
            raise HTTPException(403, "Edge node access denied")
    assignment = db.query(DeviceAssignment).filter_by(id=assignment_ref[0], deleted=False).populate_existing().with_for_update().first()
    session = db.query(MonitoringSession).filter_by(id=payload["session_id"], deleted=False).populate_existing().with_for_update().first()
    if session is None:
        raise HTTPException(403, "Invalid monitoring scope")
    patient = db.query(Wearer).filter_by(id=session.patient_id, deleted=False).first()
    if not assignment or not patient or session.assignment_id != assignment.id or session.device_id != device.id or session.edge_node_id != node.id or assignment.device_id != device.id or assignment.patient_id != session.patient_id:
        raise HTTPException(403, "Invalid monitoring scope")
    if payload.get("patient_id") is not None and payload["patient_id"] != patient.id:
        raise HTTPException(403, "Wearer access denied")
    if session.source != payload["source"] or session.sample_rate_hz != payload["sample_rate_hz"]:
        raise HTTPException(409, "Monitoring source mismatch")
    start = utc(payload["sampled_at"])
    latest = utcnow()+timedelta(minutes=5)
    if start > latest:
        raise HTTPException(422, "Sample time exceeds clock tolerance")
    try:
        end = start + timedelta(seconds=sample_count/360)
    except (OverflowError, ValueError):
        raise HTTPException(422, "Sample interval outside supported time range") from None
    if end > latest:
        raise HTTPException(422, "Sample time exceeds clock tolerance")
    if start < utc(session.started_at) or start < utc(assignment.assigned_at) or (session.ended_at and (start >= utc(session.ended_at) or end > utc(session.ended_at))) or (assignment.returned_at and (start >= utc(assignment.returned_at) or end > utc(assignment.returned_at))):
        raise HTTPException(422, "Sample interval outside original monitoring assignment")
    return session, patient, device, node


def ingest_event(db, payload, stream_kind, key=None, request_size=None):
    """Return (safe response, committed broadcast list); retries return no side effects."""
    from application.services.alert_service import _insert_ecg_alert, _insert_edge_metric
    from application.controllers.api_ecg_ingest import CloudRawECGPayload, EdgeAlertPayload, EdgeMetricPayload, WindowPayload
    started = time.perf_counter()
    schema = {"alert": EdgeAlertPayload, "metric": EdgeMetricPayload, "raw": CloudRawECGPayload, "window": WindowPayload}.get(stream_kind)
    if schema is None:
        raise HTTPException(422, "Invalid ingest stream")
    try:
        values = schema.model_validate(payload).model_dump()
    except ValidationError:
        raise HTTPException(422, "Invalid canonical ingest payload") from None
    samples = values.get("samples", values.get("waveform", []))
    count = len(samples)
    if stream_kind == "metric":
        count = values.get("window_seconds", 5) * 360
    session, patient, device, node = verified_context(db, values, key, count)
    canonical = {name: value for name, value in values.items() if name != "synced_from_offline"}
    canonical["patient_id"] = patient.id
    canonical["sampled_at"] = utc(values["sampled_at"]).isoformat()
    fingerprint = hashlib.sha256(json.dumps(canonical, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()

    def previous_result():
        prior = db.query(ECGIngestEvent).filter_by(edge_node_id=node.id, event_id=values["event_id"]).first()
        if prior and prior.stream_kind == stream_kind and prior.fingerprint == fingerprint:
            return prior.response_json, []
        raise HTTPException(409, "Event identity or sequence conflicts")

    if db.query(ECGIngestEvent).filter_by(edge_node_id=node.id, event_id=values["event_id"]).first():
        return previous_result()
    highest = db.query(func.max(ECGIngestEvent.sequence)).filter_by(session_id=session.id, stream_kind=stream_kind).scalar()
    sequence = values["sequence"]
    sequence_status = "first" if highest is None else ("out_of_order" if sequence < highest else ("gap" if sequence > highest+1 else "ordered"))
    event_row = ECGIngestEvent(id=new_uuid(), schema_version=1, event_id=values["event_id"], session_id=session.id,
        patient_id=patient.id, device_id=device.id, edge_node_id=node.id, stream_kind=stream_kind,
        sequence=sequence, sampled_at=values["sampled_at"], received_at=utcnow(), fingerprint=fingerprint,
        sequence_status=sequence_status, response_json={})
    try:
        db.add(event_row)
        db.flush()  # PostgreSQL uniqueness serializes concurrent retries before analysis or file writes.
    except IntegrityError:
        db.rollback()
        return previous_result()
    broadcasts = []
    try:
        segment = None
        analysis_meta = {"version": "edge_v1", "r_peaks": values.get("r_peaks", []), "model_version": values.get("model_version", "unspecified"), "model_backend": values.get("model_backend", "unspecified"), "source": values["source"]}
        analysis = None
        predictions = []
        inference_ms = 0
        if stream_kind == "raw":
            from application.services.alert_service import evaluate_anomaly
            from application.services.ecg_signal_service import analyze_window
            from application.services.ecg_inference_service import get_inference_engine
            analysis = analyze_window(samples, fs=360)
            engine = get_inference_engine()
            predictions, inference_ms = engine.predict_beats(analysis["beats"], r_peaks=analysis["valid_peaks"], fs=360)
            actual = predictions[-1] if predictions else {}
            analysis_meta = {"version": "cloud_v1", "r_peaks": analysis["r_peaks"], "model_version": actual.get("model_version", "not_run"), "model_backend": actual.get("backend", "unspecified"), "source": values["source"], "sqi_score": analysis["sqi_score"]}
        if samples:
            if values.get("snapshot_request_id"):
                if stream_kind != "window":
                    raise HTTPException(422, "Snapshot fulfillment requires stored-window endpoint")
                segment = db.query(ECGSegment).filter_by(id=values["snapshot_request_id"], deleted=False).with_for_update().first()
                if segment is None or segment.session_id != session.id or segment.patient_id != patient.id or segment.edge_node_id != node.id:
                    raise HTTPException(403, "Snapshot scope denied")
                if segment.kind != "snapshot" or segment.state != "pending":
                    raise HTTPException(409, "Snapshot no longer pending")
                actual_start = utc(values["sampled_at"])
                actual_end = actual_start+timedelta(seconds=count/360)
                if count < 7200 or actual_start > utc(segment.requested_start_at) or actual_end < utc(segment.requested_end_at):
                    raise HTTPException(422, "Complete requested snapshot interval required")
                segment.ingest_event_id, segment.sequence = event_row.id, sequence
                segment.event_id = values["event_id"]
                segment.sampled_at = values["sampled_at"]
                segment.received_at, segment.analysis_json = event_row.received_at, analysis_meta
            else:
                segment = ECGSegment(id=new_uuid(), ingest_event_id=event_row.id, patient_id=patient.id, session_id=session.id,
                    device_id=device.id, edge_node_id=node.id, event_id=values["event_id"], sequence=sequence,
                    sampled_at=values["sampled_at"], received_at=event_row.received_at, kind="window", state="ready",
                    sample_rate_hz=360, unit="mV", analysis_json=analysis_meta)
            db.add(segment)
            write_waveform(db, segment, samples)
            db.flush()
        if stream_kind == "alert":
            if values.get("sqi_score", 1) < .4:
                values.update(beat_class="POOR_SIGNAL", severity="info", confidence=round(1-values["sqi_score"], 3), anomaly_type="Poor signal; check sensor")
            alert = _insert_ecg_alert(db, values, event_row, patient, segment)
            db.flush()
            result = alert.to_dict()
            broadcasts.append({"type": "alert", "data": result})
        elif stream_kind == "metric":
            metric = _insert_edge_metric(db, values, event_row)
            db.flush()
            result = metric.to_dict()
            broadcasts.append({"type": "metric", "data": result})
        elif stream_kind == "window":
            result = segment_metadata(segment)
        else:
            anomaly = evaluate_anomaly(predictions, analysis["bpm"], bpm_low=patient.bpm_low_threshold,
                bpm_high=patient.bpm_high_threshold, sqi_score=analysis["sqi_score"], sqi_status=analysis["sqi_status"], hrv=analysis["hrv"])
            latency = max(0, (utcnow()-utc(values["sampled_at"])).total_seconds()*1000)
            alert_data = None
            if anomaly:
                alert_payload = {**values, **anomaly, "processing_mode": "cloud_only", "bpm": analysis["bpm"],
                    "model_backend": analysis_meta["model_backend"], "model_version": analysis_meta["model_version"],
                    "sqi_score": analysis["sqi_score"], "hrv_sdnn_ms": analysis["hrv"].get("sdnn_ms"),
                    "hrv_rmssd_ms": analysis["hrv"].get("rmssd_ms"), "edge_inference_ms": inference_ms,
                    "end_to_end_latency_ms": latency, "r_peaks": analysis["r_peaks"]}
                alert = _insert_ecg_alert(db, alert_payload, event_row, patient, segment)
                db.flush()
                alert_data = alert.to_dict()
                broadcasts.append({"type": "alert", "data": alert_data})
            raw_bytes = request_size if request_size is not None else len(json.dumps(canonical).encode())
            metric_payload = {**values, "processing_mode": "cloud_only", "window_seconds": len(samples)/360,
                "total_beats": len(predictions), "abnormal_beats": sum(p["beat_class"] != "N" for p in predictions),
                "avg_bpm": analysis["bpm"], "sqi_avg": analysis["sqi_score"], "raw_bytes_received": raw_bytes,
                "cloud_bytes_sent": raw_bytes, "avg_inference_ms": inference_ms,
                "avg_end_to_end_ms": latency, "p95_end_to_end_ms": latency}
            _insert_edge_metric(db, metric_payload, event_row)
            result = {"processing_mode": "cloud_only", "bpm": analysis["bpm"], "sqi_score": analysis["sqi_score"],
                "beats_detected": len(predictions), "inference_ms": inference_ms, "end_to_end_latency_ms": latency,
                "raw_bytes": raw_bytes, "alert": alert_data, "segment_id": segment.id, "model_backend": analysis_meta["model_backend"],
                "server_processing_ms": round((time.perf_counter()-started)*1000, 3)}
        # Historical replay never revives the current owner's devices or status.
        if session.status == "active" and not session.ended_at and not db.get(DeviceAssignment, session.assignment_id).returned_at and device.patient_id == patient.id and device.edge_node_id == node.id and utc(values["sampled_at"]) >= utcnow()-timedelta(minutes=5):
            from application.services.alert_service import upsert_device_heartbeat
            upsert_device_heartbeat(db, device.device_code, node.node_code, values.get("processing_mode", "edge"), values.get("battery_level"), values.get("sqi_score", values.get("sqi_avg")), values.get("edge_cpu_pct"), values.get("edge_ram_mb"), values.get("offline_queue_size"))
        result = {**result, "event_id": event_row.event_id, "sequence": sequence, "sequence_status": sequence_status}
        event_row.response_json = result
        db.commit()
        return result, broadcasts
    except Exception:
        db.rollback()
        raise
