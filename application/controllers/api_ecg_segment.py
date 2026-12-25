"""Wearer-scoped metadata and actual private waveform reads."""
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query, Response

from application.database import get_db
from application.models import ECGSegment
from application.services.access_service import get_patient, patient_ids
from application.services.auth_service import get_current_user
from application.services.ecg_segment_service import read_waveform, segment_metadata

router = APIRouter(prefix="/api/v1/ecg-segments", tags=["ecg-segments"])


def _segment(db, user, segment_id):
    segment = db.query(ECGSegment).filter_by(id=segment_id, deleted=False).first()
    if segment is None:
        raise HTTPException(404, "ECG segment not found")
    get_patient(db, user, segment.patient_id)
    return segment


@router.get("")
def list_segments(patient_id: str | None = Query(None, max_length=36), session_id: str | None = Query(None, max_length=36),
    start_at: datetime | None = None, end_at: datetime | None = None,
    offset: int = Query(0, ge=0, le=100000), limit: int = Query(50, ge=1, le=100),
    db=Depends(get_db), user=Depends(get_current_user)):
    for value in (start_at, end_at):
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise HTTPException(422, "Timezone-aware time filters required")
    if start_at and end_at and start_at >= end_at:
        raise HTTPException(422, "Invalid time range")
    query = db.query(ECGSegment).filter(ECGSegment.deleted.is_(False), ECGSegment.patient_id.in_(patient_ids(db, user)))
    if patient_id:
        get_patient(db, user, patient_id)
        query = query.filter(ECGSegment.patient_id == patient_id)
    if session_id:
        query = query.filter(ECGSegment.session_id == session_id)
    if start_at:
        query = query.filter(ECGSegment.sampled_at >= start_at)
    if end_at:
        query = query.filter(ECGSegment.sampled_at < end_at)
    count = query.count()
    rows = query.order_by(ECGSegment.sampled_at.desc(), ECGSegment.id).offset(offset).limit(limit).all()
    return {"objects": [segment_metadata(row) for row in rows], "num_results": count, "offset": offset, "limit": limit}


@router.get("/{segment_id}")
def get_segment(segment_id: str, db=Depends(get_db), user=Depends(get_current_user)):
    return segment_metadata(_segment(db, user, segment_id))


@router.get("/{segment_id}/waveform")
def get_segment_waveform(segment_id: str, db=Depends(get_db), user=Depends(get_current_user)):
    segment = _segment(db, user, segment_id)
    samples, _ = read_waveform(segment)
    return {**segment_metadata(segment), "samples": samples, "r_peaks": (segment.analysis_json or {}).get("r_peaks", [])}


@router.get("/{segment_id}/download")
def download_segment(segment_id: str, db=Depends(get_db), user=Depends(get_current_user)):
    segment = _segment(db, user, segment_id)
    _, data = read_waveform(segment)
    return Response(data, media_type="application/octet-stream", headers={
        "Content-Disposition": 'attachment; filename="ecg-segment.f32"',
        "X-ECG-Format": "float32-le", "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})
