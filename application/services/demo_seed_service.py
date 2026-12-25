"""Idempotent synthetic fixtures only. Existing records and passwords stay authoritative."""
from datetime import timedelta
from uuid import NAMESPACE_URL, uuid5

import numpy as np

from application.models import ECGSegment, MonitoringSession
from application.models.base import utcnow
from application.services.ecg_segment_service import utc, write_waveform


def seed_id(kind, patient_id):
    return str(uuid5(NAMESPACE_URL, "ecg-local-seed-v1:" + kind + ":" + patient_id))


def seed_monitoring_examples(db, users, patients):
    from jobs.wearable_simulator import generate_synthetic_beat
    for index, patient in enumerate(patients.values(), 1):
        session = db.query(MonitoringSession).filter_by(patient_id=patient.id, source="synthetic", deleted=False).order_by(MonitoringSession.started_at).first()
        if session is None:
            continue
        start = utc(session.started_at)
        if session.ended_at:
            start = utc(session.started_at)
        if start + timedelta(seconds=30) > min(utcnow(), utc(session.ended_at) if session.ended_at else utcnow()):
            continue  # Existing newly-started session has no past 30s; rerun later, never invent future data.
        window_id = seed_id("window", patient.id)
        window = db.get(ECGSegment, window_id)
        if window is None:
            samples = np.resize(generate_synthetic_beat(), 10800).tolist()
            window = ECGSegment(id=window_id, patient_id=patient.id, session_id=session.id,
                device_id=session.device_id, edge_node_id=session.edge_node_id, event_id=window_id,
                sampled_at=start, received_at=utcnow(), sample_rate_hz=360, unit="mV",
                sample_count=0, kind="window", state="pending", analysis_json={"source": "seed_synthetic", "version": "seed_synthetic_v1", "r_peaks": [], "measurement_available": False})
            db.add(window)
            write_waveform(db, window, samples)
            db.flush()
