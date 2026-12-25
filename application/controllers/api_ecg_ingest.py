"""Canonical session-bound ECG ingest. Endpoint streams have independent sequences."""
import json
import math
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from application.config import Config
from application.database import get_db, redisdb
from application.extensions import realtime_hub
from application.services.auth_service import require_roles
from application.services.ecg_ingest_service import ingest_event, ingest_key, rate_limit, verified_context
from application.services.ecg_segment_service import mark_snapshot_missing, pending_snapshot_requests, segment_metadata
from application.models import ECGSegment, EdgeNode

router = APIRouter(prefix="/api/v1", tags=["ingest"])
Identifier = Annotated[str, Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$")]
Code = Annotated[str, Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$")]
Nonnegative = Annotated[float, Field(ge=0, le=1e12)]
Percent = Annotated[float, Field(ge=0, le=100)]
Score = Annotated[float, Field(ge=0, le=1)]
Samples = Annotated[list[Annotated[float, Field(ge=-100, le=100)]], Field(max_length=10800)]
Peaks = Annotated[list[Annotated[int, Field(strict=True, ge=0, lt=10800)]], Field(max_length=10800)]
BeatClass = Literal["N", "S", "V", "F", "Q", "BRADY", "TACHY", "AFIB_SUSPECT", "POOR_SIGNAL"]


class CanonicalPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, validate_default=True)
    schema_version: Literal[1]
    event_id: Identifier
    session_id: Annotated[str, Field(min_length=1, max_length=36)]
    device_code: Code
    edge_node_code: Code
    sequence: Annotated[int, Field(strict=True, ge=0, le=2147483647)]
    sampled_at: datetime
    sample_rate_hz: Literal[360]
    unit: Literal["mV"]
    source: Literal["synthetic", "mitbih"]
    processing_mode: Literal["edge", "cloud_only"] = "edge"
    patient_id: Annotated[str, Field(max_length=36)] | None = None
    battery_level: Percent | None = None
    synced_from_offline: bool = False

    @field_validator("schema_version", mode="before")
    @classmethod
    def integer_schema(cls, value):
        if type(value) is not int:
            raise ValueError("Integer schema version required")
        return value

    @field_validator("sampled_at")
    @classmethod
    def aware_utc(cls, value):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Timezone-aware sample time required")
        try:
            return value.astimezone(timezone.utc)
        except (OverflowError, ValueError):
            raise ValueError("Sample timestamp outside supported time range") from None

    @field_validator("sampled_at", mode="before")
    @classmethod
    def explicit_timestamp(cls, value):
        if not isinstance(value, (str, datetime)):
            raise ValueError("Explicit timezone-aware timestamp required")
        return value

    @model_validator(mode="after")
    def finite_values_and_peaks(self):
        def check(value):
            if isinstance(value, float) and not math.isfinite(value):
                raise ValueError("Finite numeric values required")
            if isinstance(value, dict):
                for item in value.values():
                    check(item)
            if isinstance(value, list):
                for item in value:
                    check(item)
        check(self.model_dump())
        waveform = getattr(self, "samples", getattr(self, "waveform", getattr(self, "waveform_preview", [])))
        peaks = getattr(self, "r_peaks", [])
        if peaks != sorted(set(peaks)) or any(index >= len(waveform) for index in peaks):
            raise ValueError("R-peaks must be unique ordered indexes within corresponding waveform")
        return self


class EdgeAlertPayload(CanonicalPayload):
    beat_class: BeatClass
    anomaly_type: Annotated[str, Field(min_length=1, max_length=160)]
    severity: Literal["info", "warning", "critical"] = "warning"
    confidence: Score = 0
    bpm: Annotated[float, Field(ge=0, le=400)] | None = None
    sqi_score: Score = 1
    hrv_sdnn_ms: Nonnegative | None = None
    hrv_rmssd_ms: Nonnegative | None = None
    edge_inference_ms: Nonnegative = 0
    end_to_end_latency_ms: Nonnegative = 0
    waveform: Samples = Field(default_factory=list)
    r_peaks: Peaks = Field(default_factory=list)
    model_version: Annotated[str, Field(max_length=64)] = "unspecified"
    model_backend: Literal["heuristic_fallback", "onnxruntime", "unspecified"] = "unspecified"


class EdgeMetricPayload(CanonicalPayload):
    window_seconds: Annotated[float, Field(gt=0, le=30)] = 5
    total_beats: Annotated[int, Field(strict=True, ge=0, le=10000)] = 0
    abnormal_beats: Annotated[int, Field(strict=True, ge=0, le=10000)] = 0
    avg_bpm: Annotated[float, Field(ge=0, le=400)] | None = None
    sqi_avg: Score = 1
    raw_bytes_received: Annotated[int, Field(strict=True, ge=0, le=2147483647)] = 0
    cloud_bytes_sent: Annotated[int, Field(strict=True, ge=0, le=2147483647)] = 0
    avg_inference_ms: Nonnegative = 0
    avg_end_to_end_ms: Nonnegative = 0
    p95_end_to_end_ms: Nonnegative = 0
    edge_cpu_pct: Percent = 0
    edge_ram_mb: Nonnegative = 0
    offline_queue_size: Annotated[int, Field(strict=True, ge=0, le=2147483647)] = 0

    @model_validator(mode="after")
    def beat_counts(self):
        if self.abnormal_beats > self.total_beats:
            raise ValueError("Abnormal beats exceed total")
        return self


class WindowPayload(CanonicalPayload):
    samples: Samples = Field(min_length=1)
    r_peaks: Peaks = Field(default_factory=list)
    model_version: Annotated[str, Field(max_length=64)] = "unspecified"
    model_backend: Literal["heuristic_fallback", "onnxruntime", "unspecified"] = "unspecified"
    snapshot_request_id: Annotated[str, Field(min_length=1, max_length=36)] | None = None


class CloudRawECGPayload(WindowPayload):
    samples: Samples = Field(min_length=360)
    sent_timestamp_ms: Annotated[float, Field(ge=0, le=1e15)] | None = None


class HRVPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    mean_rr_ms: Nonnegative | None = None
    sdnn_ms: Nonnegative | None = None
    rmssd_ms: Nonnegative | None = None
    pnn50_pct: Percent | None = None
    afib_suspect: bool = False


class LivePreviewPayload(CanonicalPayload):
    bpm: Annotated[float, Field(ge=0, le=400)] | None = None
    beat_class: BeatClass = "N"
    confidence: Score = .99
    sqi_score: Score = 1
    sqi_status: Literal["good", "fair", "poor"] = "good"
    hrv: HRVPayload | None = None
    edge_inference_ms: Nonnegative = 0
    bandwidth_saved_pct: Percent = 0
    edge_cpu_pct: Percent = 0
    edge_ram_mb: Nonnegative = 0
    offline_queue_size: Annotated[int, Field(strict=True, ge=0, le=2147483647)] = 0
    model_version: Annotated[str, Field(max_length=64)] = "unspecified"
    waveform_preview: Samples = Field(default_factory=list)
    model_backend: Literal["heuristic_fallback", "onnxruntime", "unspecified"] = "unspecified"
    is_abnormal: bool = False


async def durable(body, stream, db, key, request_size=None):
    rate_limit(key)
    response, broadcasts = ingest_event(db, body.model_dump(), stream, key, request_size=request_size)
    for payload in broadcasts:
        try:
            await realtime_hub.broadcast(payload)
        except Exception:
            pass  # Commit authoritative; sockets best effort, never retry durable effects.
    return response


@router.post("/edge/alerts", status_code=201)
async def ingest_edge_alert(body: EdgeAlertPayload, db=Depends(get_db), key=Depends(ingest_key)):
    return await durable(body, "alert", db, key)


@router.post("/edge/metrics", status_code=201)
async def ingest_edge_metric(body: EdgeMetricPayload, db=Depends(get_db), key=Depends(ingest_key)):
    return await durable(body, "metric", db, key)


@router.post("/edge/ecg-segments", status_code=201)
async def ingest_ecg_segment(body: WindowPayload, db=Depends(get_db), key=Depends(ingest_key)):
    return await durable(body, "window", db, key)


@router.post("/cloud/raw-ecg")
async def ingest_cloud_raw_ecg(request: Request, body: CloudRawECGPayload, db=Depends(get_db), key=Depends(ingest_key)):
    return await durable(body, "raw", db, key, request_size=len(await request.body()))


@router.post("/edge/live-preview")
async def ingest_live_preview(body: LivePreviewPayload, db=Depends(get_db), key=Depends(ingest_key)):
    rate_limit(key)
    _, patient, _, _ = verified_context(db, body.model_dump(), key, len(body.waveform_preview))
    data = body.model_dump(mode="json")
    data["patient_id"] = patient.id
    try:
        await realtime_hub.broadcast({"type": "ecg_preview", "data": data})
    except Exception:
        pass
    return {"status": "ok"}


@router.get("/edge/snapshot-requests/{node_code}")
def snapshot_requests(node_code: str, db=Depends(get_db), key=Depends(ingest_key)):
    import hmac
    node = db.query(EdgeNode).filter_by(node_code=node_code, deleted=False).first()
    expected = node.api_key or (Config.EDGE_API_KEY if node.node_code == Config.EDGE_NODE_ID else None) if node else None
    if not expected or not hmac.compare_digest(expected.encode(), key.encode()):
        raise HTTPException(403, "Edge node access denied")
    return {"objects": [segment_metadata(row) for row in pending_snapshot_requests(db, node.id)]}


class SnapshotMissingPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    edge_node_code: Code
    reason: Literal["source_unavailable", "retention_expired", "session_boundary"]


@router.post("/edge/snapshot-requests/{snapshot_id}/missing")
def snapshot_missing(snapshot_id: str, body: SnapshotMissingPayload, db=Depends(get_db), key=Depends(ingest_key)):
    import hmac
    rate_limit(key)
    node = db.query(EdgeNode).filter_by(node_code=body.edge_node_code, deleted=False).first()
    expected = node.api_key or (Config.EDGE_API_KEY if node.node_code == Config.EDGE_NODE_ID else None) if node else None
    if not expected or not hmac.compare_digest(expected.encode(), key.encode()):
        raise HTTPException(403, "Edge node access denied")
    segment = db.query(ECGSegment).filter_by(id=snapshot_id, deleted=False).with_for_update().first()
    if segment is None or segment.edge_node_id != node.id:
        raise HTTPException(403, "Snapshot scope denied")
    if segment.kind != "snapshot" or segment.state == "ready":
        raise HTTPException(409, "Snapshot no longer pending")
    if segment.state == "missing":
        if segment.missing_reason != body.reason:
            raise HTTPException(409, "Unavailable-source decision conflicts")
    else:
        mark_snapshot_missing(segment, body.reason)
        db.commit()
    return segment_metadata(segment)


class DemoInjectPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    device_code: Code
    session_id: Annotated[str, Field(min_length=1, max_length=36)] | None = None
    event_type: Literal["normal", "pvc", "tachycardia", "bradycardia", "lead_off", "noise", "battery", "disconnect"] = "pvc"
    duration_seconds: Annotated[int, Field(strict=True, ge=1, le=120)] = 15
    noise_level: Annotated[float, Field(ge=0, le=2)] = 0.5
    battery_level: Annotated[float, Field(ge=0, le=100)] = 10


@router.post("/demo/inject")
def inject_demo_event(body: DemoInjectPayload, db=Depends(get_db), user=Depends(require_roles("admin", "monitor"))):
    from application.services.demo_service import request_command
    return request_command(db, user, body)
