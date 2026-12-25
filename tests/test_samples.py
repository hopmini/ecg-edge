"""Teaching files match generator and exercise signal quality/rate branches."""
from pathlib import Path
from application.services.ecg_signal_service import analyze_window
from scripts.generate_samples import artifacts, samples


def test_reproducible_samples_and_engineering_properties():
    root = Path(__file__).resolve().parents[1] / "static" / "samples"
    for name, content in artifacts().items():
        assert (root / name).read_bytes() == content.encode()
    for case, low, high in [("normal", 68, 76), ("tachycardia", 140, 160), ("bradycardia", 38, 46)]:
        result = analyze_window(samples(case))
        assert result["sqi_status"] != "poor", (case, result["sqi_score"])
        assert low <= result["bpm"] <= high, (case, result["bpm"])
    flat = analyze_window(samples("lead_off"))
    assert flat["sqi_status"] == "poor" and flat["bpm"] is None


def test_live_injection_preserves_bradycardia_across_packets():
    from jobs.wearable_simulator import _generate_injected_chunk
    for case, low, high in [("bradycardia", 38, 46), ("tachycardia", 145, 160)]:
        signal = [x for i in range(12) for x in _generate_injected_chunk(case, sample_offset=i * 360)]
        result = analyze_window(signal)
        assert low <= result["bpm"] <= high, (case, result["bpm"])


def test_edge_accepts_bounded_demo_provenance():
    from datetime import datetime, timezone
    import json
    import pytest
    from jobs.edge_worker import validate_packet
    packet = {"schema_version": 1, "packet_id": "synthetic-test", "device_code": "test",
              "edge_node_code": "test", "session_id": "test", "sequence": 0,
              "sample_rate_hz": 360, "unit": "mV", "source": "synthetic",
              "sampled_at": datetime.now(timezone.utc).isoformat(), "samples": samples("normal")[:360],
              "metadata": {"source_record": "synthetic", "demo_request_id": "bounded-demo-id"}}
    assert validate_packet(json.dumps(packet).encode(), "test")["metadata"]["demo_request_id"] == "bounded-demo-id"
    packet["metadata"]["demo_request_id"] = None
    with pytest.raises(ValueError, match="invalid_source_metadata"):
        validate_packet(json.dumps(packet).encode(), "test")
