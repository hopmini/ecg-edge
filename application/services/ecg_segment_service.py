"""Private float32 files. Intervals use [start, end), at exactly 360 Hz."""
import hashlib
import math
import os
from pathlib import Path
import tempfile
from datetime import timedelta, timezone

import numpy as np
from fastapi import HTTPException
from sqlalchemy import event
from sqlalchemy.orm import Session

from application.config import BASE_DIR, Config
from application.models import ECGSegment, MonitoringSession, Wearer
from application.models.base import new_uuid, utcnow


def utc(value):
    try:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
    except (OverflowError, ValueError):
        raise HTTPException(422, "Timestamp outside supported time range") from None


def _fsync_directory(path):
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


@event.listens_for(Session, "after_rollback")
def _remove_uncommitted_files(db):
    for path in db.info.pop("ecg_new_files", []):
        path.unlink(missing_ok=True)


@event.listens_for(Session, "after_commit")
def _keep_committed_files(db):
    db.info.pop("ecg_new_files", None)


@event.listens_for(Session, "after_transaction_end")
def _cleanup_closed_transaction(db, transaction):
    if transaction.parent is None:
        _remove_uncommitted_files(db)


def segment_metadata(segment):
    data = segment.to_dict()
    for key in ("file_ref", "checksum", "size_bytes"):
        data.pop(key, None)
    for column in segment.__table__.columns:
        value = getattr(segment, column.name)
        if hasattr(value, "tzinfo"):
            data[column.name] = utc(value).isoformat()
    return data


def write_waveform(db, segment, samples):
    if segment.file_ref is not None:
        raise HTTPException(409, "Stored ECG data is immutable")
    if not 1 <= len(samples) <= 10800 or not all(math.isfinite(x) and abs(x) <= 100 for x in samples):
        raise HTTPException(422, "Invalid waveform")
    root = Path(Config.ECG_STORAGE_PATH).resolve()
    if root.is_relative_to(Path(BASE_DIR, "static").resolve()):
        raise RuntimeError("ECG storage must be outside public static files")
    # Crash-orphan cleanup is explicit maintenance; never delete retained snapshots for rolling retention.
    missing = []
    directory = root
    while not directory.exists():
        missing.append(directory)
        directory = directory.parent
    for directory in reversed(missing):
        directory.mkdir(mode=0o700, exist_ok=True)
    segment.id = segment.id or new_uuid()
    name = f"{segment.id}.f32"
    path = root / name
    data = np.asarray(samples, dtype="<f4").tobytes()
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=root, prefix=".pending-", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        db.info.setdefault("ecg_new_files", []).append(path)
        # Ancestors may exist from an interrupted mkdir attempt; sync their entries too before ACK.
        for directory in (root, *root.parents):
            _fsync_directory(directory)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    segment.file_ref = name
    segment.checksum = hashlib.sha256(data).hexdigest()
    segment.size_bytes = len(data)
    segment.sample_count = len(samples)
    segment.state = "ready"
    segment.actual_start_at = segment.sampled_at
    segment.actual_end_at = utc(segment.sampled_at) + timedelta(seconds=len(samples) / 360)


def read_waveform(segment):
    if segment.state != "ready":
        raise HTTPException(409, "ECG segment is not ready")
    root = Path(Config.ECG_STORAGE_PATH).resolve()
    expected = f"{segment.id}.f32"
    if segment.file_ref != expected:
        raise HTTPException(409, "ECG segment unavailable")
    path = root / expected
    try:
        if path.is_symlink() or path.stat().st_size != segment.size_bytes or segment.size_bytes != segment.sample_count * 4:
            raise ValueError("invalid stored size")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != segment.checksum:
            raise ValueError("invalid stored checksum")
        values = np.frombuffer(data, dtype="<f4")
        if not np.isfinite(values).all():
            raise ValueError("invalid stored samples")
        return values.tolist(), data
    except (OSError, ValueError):
        raise HTTPException(409, "ECG segment unavailable") from None


def request_snapshot(db, patient_id, session_id, event_time, assemble=True):
    """Caller owns authorization/commit. Never fabricate coverage or shorten 20-second request."""
    if event_time.tzinfo is None or event_time.utcoffset() is None:
        raise HTTPException(422, "Timezone-aware event time required")
    session = db.query(MonitoringSession).filter_by(id=session_id, patient_id=patient_id, deleted=False).first()
    patient = db.query(Wearer).filter_by(id=patient_id, deleted=False).first()
    if session is None or patient is None:
        raise HTTPException(404, "Monitoring session not found")
    event_time = utc(event_time)
    if event_time > utcnow()+timedelta(minutes=5) or event_time < utc(session.started_at) or (session.ended_at and event_time > utc(session.ended_at)):
        raise HTTPException(422, "Event time outside monitoring session")
    try:
        start, end = event_time-timedelta(seconds=10), event_time+timedelta(seconds=10)
    except (OverflowError, ValueError):
        raise HTTPException(422, "Snapshot interval outside supported time range") from None
    segment = ECGSegment(id=new_uuid(), patient_id=patient_id, session_id=session.id, device_id=session.device_id,
        edge_node_id=session.edge_node_id, event_id=new_uuid(), sampled_at=start, received_at=utcnow(),
        kind="snapshot", state="pending", requested_start_at=start, requested_end_at=end,
        sample_rate_hz=360, unit="mV", sample_count=0, analysis_json={"version": "snapshot_v1", "r_peaks": []})
    db.add(segment)
    if not assemble:
        return segment  # SOS persists request immediately; Edge supplies actual waveform later.
    # ponytail: at most 64 covering windows per request; Edge can fulfill remaining pending requests.
    sources = db.query(ECGSegment).filter(ECGSegment.session_id == session_id,
        ECGSegment.patient_id == patient_id, ECGSegment.state == "ready", ECGSegment.deleted.is_(False),
        ECGSegment.actual_start_at < end, ECGSegment.actual_end_at > start).order_by(ECGSegment.actual_start_at).limit(64).all()
    origin = next((utc(source.actual_start_at) for source in sources if utc(source.actual_start_at) <= start), None)
    actual_start = start
    if origin is not None:
        first_index = math.floor((start-origin).total_seconds()*360)
        actual_start = origin+timedelta(seconds=first_index/360)
        if actual_start > start:
            actual_start = origin+timedelta(seconds=(first_index-1)/360)
    count = round((end-actual_start).total_seconds()*360)
    if actual_start+timedelta(seconds=count/360) < end:
        count += 1
    samples = [None] * count
    peaks = set()
    used_sources = []
    for source in sources:
        try:
            values, _ = read_waveform(source)
        except HTTPException:
            continue
        offset_exact = (utc(source.actual_start_at)-actual_start).total_seconds() * 360
        offset = round(offset_exact)
        if abs(offset-offset_exact) > 0.001:
            continue  # Different sample grid cannot truthfully fill this request without resampling.
        used_sources.append(source.id)
        for index in range(max(0, -offset), min(len(values), count-offset)):
            target = offset+index
            if samples[target] is not None and samples[target] != values[index]:
                raise HTTPException(409, "Stored ECG coverage conflicts")
            samples[target] = values[index]
        peaks.update(offset+peak for peak in (source.analysis_json or {}).get("r_peaks", []) if 0 <= offset+peak < count)
    if all(value is not None for value in samples):
        segment.sampled_at = actual_start
        segment.analysis_json = {"version": "snapshot_v1", "r_peaks": sorted(peaks), "source": session.source, "source_segment_ids": used_sources}
        write_waveform(db, segment, samples)
    return segment


def mark_snapshot_missing(segment, reason):
    if segment.kind != "snapshot" or segment.state != "pending" or reason not in ("source_unavailable", "retention_expired", "session_boundary"):
        raise HTTPException(422, "Explicit unavailable-source decision required")
    segment.state, segment.missing_reason = "missing", reason


def pending_snapshot_requests(db, edge_node_id, limit=100):
    """Task4 selector: caller must authenticate matching Edge node before using."""
    return db.query(ECGSegment).filter_by(edge_node_id=edge_node_id, kind="snapshot", state="pending", deleted=False).order_by(ECGSegment.created_at).limit(min(max(limit, 1), 100)).all()
