"""Unit tests cho SQI (chống báo động giả khi tuột điện cực) và các chỉ số HRV (SDNN, RMSSD, pNN50)."""

import numpy as np

from application.services.alert_service import evaluate_anomaly
from application.services.ecg_signal_service import analyze_window, compute_hrv
from jobs.wearable_simulator import generate_synthetic_beat


def test_sqi_detects_lead_off_flatline():
    flat = np.random.normal(0.0, 0.002, size=1080).tolist()
    res = analyze_window(flat, fs=360)
    assert res["sqi_score"] < 0.4
    assert res["sqi_status"] == "poor"

    anomaly = evaluate_anomaly(
        [], res["bpm"], sqi_score=res["sqi_score"], sqi_status=res["sqi_status"], hrv=res["hrv"]
    )
    assert anomaly is not None
    assert anomaly["beat_class"] == "POOR_SIGNAL"
    assert anomaly["severity"] == "info"


def test_sqi_and_hrv_on_clean_ecg():
    beats = [generate_synthetic_beat(fs=360, beat_type="N", duration_s=0.80) for _ in range(5)]
    raw = np.concatenate(beats).tolist()
    res = analyze_window(raw, fs=360)
    assert res["sqi_score"] >= 0.6
    assert res["sqi_status"] in ("good", "fair")
    assert res["hrv"]["mean_rr_ms"] is not None
    assert 700.0 <= res["hrv"]["mean_rr_ms"] <= 900.0
    assert res["hrv"]["sdnn_ms"] is not None


def test_hrv_detects_afib_suspect():
    # Khoảng R-R cực kỳ bất đều + nhịp nhanh -> afib_suspect=True
    r_peaks = [100, 260, 520, 670, 930, 1080]
    hrv = compute_hrv(r_peaks, fs=360)
    assert hrv["rmssd_ms"] > 130.0
    assert hrv["afib_suspect"] is True
