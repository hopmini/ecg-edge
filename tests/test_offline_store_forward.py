"""Unit tests cho cơ chế Offline Store-and-Forward tại nút biên (SQLite buffer -> auto sync)."""

from jobs.edge_offline_store import EdgeOfflineStore
from jobs.edge_worker import EdgeNodeProcessor
from datetime import datetime, timezone
import json


def canonical(event_id):
    return {"schema_version": 1, "event_id": event_id, "session_id": "original-session", "sequence": 0,
        "device_code": "WEAR-ECG-01", "edge_node_code": "edge-node-01", "sampled_at": datetime.now(timezone.utc).isoformat(),
        "sample_rate_hz": 360, "unit": "mV", "source": "synthetic"}


def test_offline_store_enqueue_and_flush(tmp_path):
    store = EdgeOfflineStore(str(tmp_path / "offline.db"))
    assert store.count() == 0

    store.enqueue("/api/v1/edge/alerts", {**canonical("alert-1"), "beat_class": "V", "anomaly_type": "PVC"})
    store.enqueue("/api/v1/edge/metrics", {**canonical("metric-1"), "total_beats": 5})
    assert store.count() == 2

    batch = store.peek_batch(limit=10)
    assert len(batch) == 2
    assert batch[0][1] == "/api/v1/edge/alerts"

    store.delete_ids([b[0] for b in batch])
    assert store.count() == 0


def test_edge_processor_buffers_when_network_down_and_syncs_back(tmp_path):
    proc = EdgeNodeProcessor(mode="edge", offline_db_path=str(tmp_path / "edge_buf.db"))
    proc.network_simulated_down = True

    ok = proc._post_with_offline_fallback(
        "/api/v1/edge/alerts",
        {**canonical("alert-1"), "beat_class": "V", "anomaly_type": "PVC"},
    )
    assert ok is False
    assert proc.offline_store.count() == 1

    # Mock Cloud phục hồi kết nối
    sent_payloads = []

    class _FakeResp:
        status_code = 201
        def json(self):
            return {"event_id": "alert-1"}

    def _fake_post(url, content=None, headers=None):
        sent_payloads.append((url, json.loads(content)))
        return _FakeResp()

    proc.http.post = _fake_post
    proc.network_simulated_down = False
    synced = proc.flush_offline_buffer()
    assert synced == 1
    assert proc.offline_store.count() == 0
    assert sent_payloads[0][1]["synced_from_offline"] is True
