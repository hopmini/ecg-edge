"""Temporary stores and isolated broker: Edge durability, never product data."""
import json
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from datetime import datetime, timedelta, timezone

import httpx
import numpy as np
import pytest

from application.config import Config
from jobs.edge_offline_store import EdgeOfflineStore
from jobs.edge_worker import EdgeNodeProcessor
from test_ecg_ingest_storage import ingest


@pytest.fixture
def redis_broker():
    """Own socket/process per fault case; original Redis never touched."""
    import redis
    with tempfile.TemporaryDirectory(prefix="ecg-stream-") as directory:
        socket = str(Path(directory)/"redis.sock")
        command = ["redis-server", "--port", "0", "--unixsocket", socket, "--dir", directory,
            "--appendonly", "yes", "--appendfsync", "always", "--save", ""]
        owned = []
        def launch():
            process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            owned.append(process)
            client = redis.Redis(unix_socket_path=socket)
            for _ in range(100):
                try:
                    if client.ping():
                        return process, client
                except redis.ConnectionError:
                    time.sleep(.02)
            pytest.fail("Temporary Redis failed to start")
        try:
            broker, client = launch()
            yield broker, client, socket, launch
        finally:
            for process in owned:
                if process.poll() is None:
                    process.terminate()
                process.wait(timeout=10)


def packet(sequence=0, session="session-a", start=None, count=360):
    start = start or datetime.now(timezone.utc)-timedelta(minutes=5)
    return {"schema_version": 1, "packet_id": f"{session}-{sequence}", "session_id": session,
        "device_code": "WEAR", "edge_node_code": Config.EDGE_NODE_ID, "sequence": sequence,
        "sampled_at": (start+timedelta(seconds=sequence)).isoformat(), "sample_rate_hz": 360,
        "unit": "mV", "source": "synthetic", "samples": [.1]*count}


def binding(p):
    return {"session_id": p["session_id"], "device_code": p["device_code"],
        "source": p["source"], "sample_rate_hz": 360, "started_at": "2020-01-01T00:00:00+00:00",
        "ended_at": None, "bpm_low": 50, "bpm_high": 120}


def processor(tmp_path, monkeypatch, p=None):
    proc = EdgeNodeProcessor(offline_db_path=str(tmp_path/"edge.db"))
    monkeypatch.setattr(proc, "sync_runtime_config", lambda **kw: None)
    if p:
        proc.cache_config({"node_code": Config.EDGE_NODE_ID, "mode": "edge", "session_bindings": [binding(p)]})
    return proc


def test_packet_atomic_restart_dedup_and_local_alert(tmp_path, monkeypatch):
    p = packet(count=1080)
    proc = processor(tmp_path, monkeypatch, p)
    proc.network_simulated_down = True
    assert proc.process_packet(json.dumps(p).encode()) is True
    assert proc.offline_store.count() == 2  # SQI informational alert + metric
    assert proc.local_status()["latest_alert"]["beat_class"] == "POOR_SIGNAL"
    restored = processor(tmp_path, monkeypatch)
    assert restored.process_packet(json.dumps(p).encode()) is True
    assert restored.offline_store.count() == 2
    assert restored.local_status()["latest_alert"]["session_id"] == p["session_id"]
    assert len(restored.offline_store.read_raw(p["session_id"], p["sampled_at"],
        (datetime.fromisoformat(p["sampled_at"])+timedelta(seconds=3)).isoformat())["samples"]) == 1080


def test_migrate_legacy_rows_quarantines_without_delete(tmp_path):
    path = str(tmp_path/"old.db")
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE pending_events(id INTEGER PRIMARY KEY, endpoint TEXT NOT NULL, payload_json TEXT NOT NULL, created_at REAL NOT NULL)")
        db.execute("INSERT INTO pending_events VALUES(1, '/api/v1/edge/alerts', '{}', 1)")
    store = EdgeOfflineStore(path)
    assert store.count() == 1 and store.counts()["quarantine"] == 1
    assert store.peek_batch() == []


def test_unknown_binding_storage_failure_and_poison(tmp_path, monkeypatch):
    p = packet()
    proc = processor(tmp_path, monkeypatch)
    assert proc.process_packet(json.dumps(p).encode()) is False
    proc.cache_config({"node_code": Config.EDGE_NODE_ID, "session_bindings": [binding(p)]})
    def full(*args, **kwargs):
        raise sqlite3.OperationalError("disk full")
    monkeypatch.setattr(proc.offline_store, "persist_packet", full)
    with pytest.raises(sqlite3.OperationalError):
        proc.process_packet(json.dumps(p).encode())
    assert proc.process_packet(b'{"samples": [NaN]}') is True
    assert proc.offline_store.counts()["poison"] == 1


@pytest.mark.parametrize("change", [{"samples": [float("nan")]}, {"samples": [1e100]}, {"samples": [0]*10801},
    {"sampled_at": "2026-01-01"}, {"sequence": True}, {"source": "unknown"}, {"sample_rate_hz": 250}])
def test_packet_boundary_poison_isolated(tmp_path, monkeypatch, change):
    proc = processor(tmp_path, monkeypatch)
    assert proc.process_packet(json.dumps({**packet(), **change}).encode()) is True
    assert proc.offline_store.counts()["poison"] == 1


def test_retry_quarantine_persist_before_send_and_measured_bytes(tmp_path, monkeypatch):
    p = packet(count=1080)
    proc = processor(tmp_path, monkeypatch, p)
    proc.network_simulated_down = True
    proc.process_packet(json.dumps(p).encode())
    events = proc.offline_store.peek_batch()
    sent = []
    def handler(request):
        assert proc.offline_store.count() == 2
        sent.append(request.content)
        body = json.loads(request.content)
        return httpx.Response(422 if len(sent) == 1 else 201, json={"event_id": body["event_id"]})
    proc.http = httpx.Client(transport=httpx.MockTransport(handler))
    proc.network_simulated_down = False
    assert proc.flush_offline_buffer() == 1
    assert proc.offline_store.counts()["quarantine"] == 1
    assert proc.local_status()["uplink_attempt_bytes"] == sum(map(len, sent))
    assert proc.offline_store.peek_batch() == []


def test_auth_retry_and_mismatched_ack_never_deletes(tmp_path, monkeypatch):
    p = packet(count=1080)
    proc = processor(tmp_path, monkeypatch, p)
    proc.network_simulated_down = True
    proc.process_packet(json.dumps(p).encode())
    proc.network_simulated_down = False
    proc.http = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(401)))
    assert proc.flush_offline_buffer() == 0
    assert proc.offline_store.counts()["pending"] == 2
    with proc.offline_store._connect() as db:
        db.execute("UPDATE pending_events SET next_retry=0")
    proc.http = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(201, json={"event_id": "wrong"})))
    assert proc.flush_offline_buffer() == 0 and proc.offline_store.count() == 2


def test_fractional_real_snapshot_retention_capacity(tmp_path, monkeypatch):
    start = datetime.now(timezone.utc)-timedelta(minutes=5)
    p = packet(start=start, count=7560)
    proc = processor(tmp_path, monkeypatch, p)
    proc.network_simulated_down = True
    proc.process_packet(json.dumps(p).encode())
    req = {"id": "snapshot-1", "session_id": p["session_id"],
        "requested_start_at": (start+timedelta(milliseconds=1)).isoformat(),
        "requested_end_at": (start+timedelta(seconds=20, milliseconds=1)).isoformat()}
    assert proc.fulfill_snapshot(req) == "queued"
    assert proc.fulfill_snapshot(req) == "queued"
    windows = [x for x in proc.offline_store.peek_batch() if x[1].endswith("ecg-segments")]
    assert len(windows) == 1 and len(windows[0][2]["samples"]) == 7201
    assert windows[0][2]["samples"] == np.asarray(p["samples"][:7201], dtype="<f4").tolist()
    proc.offline_store.prune_raw(now=start.timestamp()+86422)
    assert proc.offline_store.raw_state()["bytes"] == 0
    assert proc.offline_store.count() >= 1  # Retention never removes clinical outbox.
    proc.offline_store.raw_capacity_bytes = 4
    with pytest.raises(OSError, match="capacity"):
        proc.process_packet(json.dumps(packet(sequence=30, start=start)).encode())


def test_reassignment_no_buffer_mixing(tmp_path, monkeypatch):
    p = packet(count=360)
    proc = processor(tmp_path, monkeypatch, p)
    proc.network_simulated_down = True
    proc.process_packet(json.dumps(p).encode())
    q = packet(session="session-b")
    proc.cache_config({"node_code": Config.EDGE_NODE_ID, "session_bindings": [binding(q)]})
    proc.process_packet(json.dumps(q).encode())
    assert set(proc.buffers) == {"session-a", "session-b"}
    assert len(proc.buffers["session-b"]) == 360
    proc.process_packet(json.dumps(packet(sequence=1, start=datetime.fromisoformat(p["sampled_at"]))).encode())
    assert len(proc.buffers["session-a"]) == 720


def test_disk_full_rolls_back_raw_outbox_receipt_and_leaves_broker_pending(redis_broker, tmp_path, monkeypatch):
    from jobs.edge_worker import RedisStreamConsumer
    broker, client, _, _ = redis_broker
    p = packet(count=1080)
    proc = processor(tmp_path, monkeypatch, p)
    consumer = RedisStreamConsumer(client, proc)
    client.xadd(consumer.stream, {"packet": json.dumps(p)})
    def full(*args, **kwargs):
        # Inject at actual transaction boundary: raw INSERT ran; first outbox INSERT fails.
        raise sqlite3.OperationalError("database or disk is full")
    with monkeypatch.context() as fault:
        fault.setattr(EdgeOfflineStore, "_enqueue", staticmethod(full))
        assert consumer.consume_once(block_ms=1) == 0
    assert client.ping() and broker.poll() is None
    assert client.xpending(consumer.stream, consumer.group)["pending"] == 1
    with proc.offline_store._connect() as db:
        for table in ("packets", "raw_packets", "pending_events"):
            assert db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0
    assert proc.local_status()["storage_error"] == "OperationalError"
    consumer._next_pending_retry = 0
    assert consumer.consume_once(block_ms=1) == 1
    assert client.xpending(consumer.stream, consumer.group)["pending"] == 0
    assert proc.offline_store.count() == 2


def test_broker_sigkill_aof_preserves_pending_without_worker_fault(redis_broker, tmp_path, monkeypatch):
    from jobs.edge_worker import RedisStreamConsumer
    broker, client, _, launch = redis_broker
    p = packet(count=1080)
    proc = processor(tmp_path, monkeypatch, p)
    consumer = RedisStreamConsumer(client, proc)
    wire = json.dumps(p).encode()
    client.xadd(consumer.stream, {"packet": wire})
    client.xreadgroup(consumer.group, consumer.consumer, {consumer.stream: ">"}, count=1)
    assert client.xpending(consumer.stream, consumer.group)["pending"] == 1
    assert proc.offline_store.count() == 0
    broker.kill(); broker.wait()
    _, restarted = launch()
    # Same live worker/store, fresh connection only. No disk/worker fault mixed in.
    recovered = RedisStreamConsumer(restarted, proc)
    assert recovered.consume_once(block_ms=1) == 1
    assert restarted.xpending(consumer.stream, consumer.group)["pending"] == 0
    assert proc.offline_store.count() == 2
    restarted.xadd(consumer.stream, {"packet": wire})
    assert recovered.consume_once(block_ms=1) == 1
    assert proc.offline_store.count() == 2
    assert restarted.xlen(consumer.stream) == 2


def test_worker_sigkill_after_commit_before_ack_has_one_local_and_cloud_effect(redis_broker, ingest, tmp_path, monkeypatch):
    from jobs.edge_worker import RedisStreamConsumer
    from application import database
    from application.models import ECGAlert, ECGIngestEvent, EdgeMetric, AlertNotification, AuditLog
    broker, client, socket, _ = redis_broker
    p = {**ingest["payload"], "packet_id": "worker-crash-boundary", "samples": [.25]*1080}
    p.pop("event_id")
    proc = processor(tmp_path, monkeypatch, p)
    consumer = RedisStreamConsumer(client, proc)
    client.xadd(consumer.stream, {"packet": json.dumps(p)})
    boundary = tmp_path/"after-local-commit"
    script = """import redis,sys,time
from pathlib import Path
from jobs.edge_worker import EdgeNodeProcessor,RedisStreamConsumer
p=EdgeNodeProcessor(offline_db_path=sys.argv[1])
r=redis.Redis(unix_socket_path=sys.argv[2])
def before_ack(*args,**kwargs):
    Path(sys.argv[3]).write_text('SQLite commit completed; broker ACK not called')
    while True: time.sleep(.05)
r.xack=before_ack
RedisStreamConsumer(r,p).consume_once(block_ms=1)
"""
    child = subprocess.Popen([sys.executable, "-c", script, str(tmp_path/"edge.db"), socket, str(boundary)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic()+15
        while not boundary.exists() and time.monotonic()<deadline and child.poll() is None:
            time.sleep(.02)
        assert boundary.exists() and child.poll() is None
        assert client.ping() and broker.poll() is None
        assert client.xpending(consumer.stream, consumer.group)["pending"] == 1
        with proc.offline_store._connect() as db:
            assert db.execute("SELECT COUNT(*) FROM packets").fetchone()[0] == 1
            assert db.execute("SELECT COUNT(*) FROM raw_packets").fetchone()[0] == 1
            assert db.execute("SELECT COUNT(*) FROM pending_events").fetchone()[0] == 2
        original = proc.offline_store.peek_batch()
        child.kill(); child.wait(timeout=10)
        assert child.returncode < 0
        assert client.ping() and broker.poll() is None  # Broker never restarted/stopped.
        recovered = processor(tmp_path, monkeypatch)
        assert RedisStreamConsumer(client, recovered).consume_once(block_ms=1) == 1
        assert client.xpending(consumer.stream, consumer.group)["pending"] == 0
        for previous, current in zip(original, recovered.offline_store.peek_batch()):
            assert {k:v for k,v in previous[2].items() if k!="synced_from_offline"} == {k:v for k,v in current[2].items() if k!="synced_from_offline"}
        def post(request):
            response = ingest["client"].post(request.url.path, content=request.content, headers={"Content-Type": "application/json"})
            assert response.status_code == 201, response.text
            return httpx.Response(response.status_code, json=response.json())
        recovered.http = httpx.Client(transport=httpx.MockTransport(post))
        assert recovered.flush_offline_buffer() == 2
        assert recovered.flush_offline_buffer() == 0
        with recovered.offline_store._connect() as db:
            assert db.execute("SELECT COUNT(*) FROM packets").fetchone()[0] == db.execute("SELECT COUNT(*) FROM raw_packets").fetchone()[0] == 1
            assert db.execute("SELECT COUNT(*) FROM pending_events").fetchone()[0] == 2
        with database.SessionLocal() as db:
            assert db.query(ECGIngestEvent).count() == 2
            assert db.query(ECGAlert).count() == db.query(EdgeMetric).count() == db.query(AlertNotification).count() == db.query(AuditLog).count() == 1
    finally:
        if child.poll() is None:
            child.kill()
        child.wait(timeout=10)


def test_producer_lost_publish_ack_and_clean_process_restart_preserve_clock(redis_broker, tmp_path):
    _, client, socket, _ = redis_broker
    p = packet()
    producer_script = """import hashlib,sys,threading,redis,httpx
from application.config import Config
from jobs.edge_offline_store import EdgeOfflineStore
from jobs.wearable_simulator import _run_single_device_loop
Config.REDIS_URI='unix://'+sys.argv[1]+'?db=0'
Config.STREAM_TRANSPORT='redis'
Config.WEARABLE_STATE_DB_PATH=sys.argv[2]
cached=EdgeOfflineStore(sys.argv[2]+'.'+hashlib.sha256(b'WEAR').hexdigest()[:16]).get_state('config')
httpx.Client.get=lambda *args,**kwargs: httpx.Response(200,json=cached)
stop=threading.Event()
if sys.argv[3]=='lost':
    real=redis.Redis.from_url(Config.REDIS_URI)
    class Lost:
        def ping(self): return real.ping()
        def xadd(self,*args,**kwargs):
            real.xadd(*args,**kwargs)
            stop.set()
            raise redis.ConnectionError('lost publish acknowledgement')
    redis.StrictRedis.from_url=staticmethod(lambda *args,**kwargs: Lost())
else:
    threading.Timer(.2,stop.set).start()
_run_single_device_loop('WEAR','normal','100',100,stop)
"""
    state_path = str(tmp_path/"producer.db")
    suffix = __import__("hashlib").sha256(b"WEAR").hexdigest()[:16]
    producer_store = EdgeOfflineStore(state_path+"."+suffix)
    producer_store.set_state("config", {"node_code": Config.EDGE_NODE_ID, "session_bindings": [binding(p)]})
    subprocess.run([sys.executable, "-c", producer_script, socket, state_path, "lost"], check=True, timeout=30)
    pending = producer_store.get_state("producer")["pending"]
    assert pending["sequence"] == 0 and pending["metadata"]["accelerated_replay"] is True
    assert pending["metadata"]["speed_factor"] == 20
    from jobs.edge_worker import validate_packet
    from jobs.edge_offline_store import encoded
    assert validate_packet(encoded(pending), Config.EDGE_NODE_ID)["packet_id"] == pending["packet_id"]
    subprocess.run([sys.executable, "-c", producer_script, socket, state_path, "restore"], check=True, timeout=30)
    stream = f"{Config.MQTT_TOPIC_PREFIX}:raw:{Config.EDGE_NODE_ID}"
    produced = [json.loads(fields[b"packet"]) for _, fields in client.xrange(stream)]
    assert len(produced)>=2 and produced[0] == produced[1] == pending
    assert producer_store.get_state("producer")["sequence"] >= 1
    for first, second in zip(produced[1:], produced[2:]):
        assert second["sequence"] == first["sequence"]+1
        assert datetime.fromisoformat(second["sampled_at"])-datetime.fromisoformat(first["sampled_at"]) == timedelta(seconds=1)


def test_config_isolated_node_and_historical_heartbeat_preserves_desired(ingest):
    from application import database
    from application.models import EdgeNode
    from application.services.alert_service import upsert_device_heartbeat
    c = ingest["client"]
    own = c.get(f"/api/v1/edge/config/{Config.EDGE_NODE_ID}")
    assert own.status_code == 200, own.text
    cfg = own.json()
    assert len(cfg["session_bindings"]) == 1
    assert cfg["session_bindings"][0]["session_id"] == ingest["session_id"]
    assert "patient_name" not in json.dumps(cfg) and "full_name" not in json.dumps(cfg)
    assert c.get("/api/v1/edge/config/no-such-node").status_code == 404
    with database.SessionLocal() as db:
        other = EdgeNode(node_code="other", name="Other", api_key="node-own-key")
        db.add(other)
        node = db.get(EdgeNode, ingest["edge_id"])
        node.mode = "cloud_only"
        upsert_device_heartbeat(db, "INGEST-WEAR", Config.EDGE_NODE_ID, "edge")
        assert node.mode == "cloud_only" and node.hardware_info["last_ingest_mode"] == "edge"
        db.commit()
    assert c.get("/api/v1/edge/config/other").status_code == 403
    assert c.get(f"/api/v1/edge/config/{Config.EDGE_NODE_ID}", headers={"X-Edge-API-Key": "node-own-key"}).status_code == 403
    assert c.get("/api/v1/edge/config/other", headers={"X-Edge-API-Key": "node-own-key"}).json()["session_bindings"] == []


@pytest.mark.parametrize("stream", ["alert", "metric", "window", "raw"])
def test_real_ingest_lost_ack_retries_original_result_once(ingest, tmp_path, monkeypatch, stream):
    from application import database
    from application.models import ECGAlert, ECGIngestEvent, EdgeMetric, AlertNotification, AuditLog
    endpoint = {"alert": "/api/v1/edge/alerts", "metric": "/api/v1/edge/metrics", "window": "/api/v1/edge/ecg-segments", "raw": "/api/v1/cloud/raw-ecg"}[stream]
    extra = {"alert": {"beat_class": "V", "anomaly_type": "PVC", "waveform": [.1]*720}, "metric": {}, "window": {"samples": [.1]*1080}, "raw": {"samples": [.1]*1080}}[stream]
    payload = {**ingest["payload"], "event_id": "outbox-"+stream, **extra}
    proc = processor(tmp_path, monkeypatch)
    proc.network_simulated_down = True
    proc._post_with_offline_fallback(endpoint, payload)
    results = []
    def post(request):
        response = ingest["client"].post(request.url.path, content=request.content, headers={"Content-Type": "application/json"})
        assert response.status_code == (200 if stream=="raw" else 201), response.text
        results.append(response.json())
        if len(results) == 1:
            raise httpx.ReadTimeout("lost acknowledgement", request=request)
        return httpx.Response(response.status_code, json=response.json())
    proc.http = httpx.Client(transport=httpx.MockTransport(post))
    proc.network_simulated_down = False
    assert proc.flush_offline_buffer() == 0 and proc.offline_store.count() == 1
    # SQLite restart preserves original payload, event identity and retry state.
    restarted = processor(tmp_path, monkeypatch)
    restarted.http = proc.http
    with restarted.offline_store._connect() as db:
        db.execute("UPDATE pending_events SET next_retry=0")
    assert restarted.flush_offline_buffer() == 1
    assert results[0] == results[1]
    with database.SessionLocal() as db:
        assert db.query(ECGIngestEvent).count() == 1
        expected_alerts = int(stream in ("alert", "raw"))
        assert db.query(ECGAlert).count() == db.query(AlertNotification).count() == db.query(AuditLog).count() == expected_alerts
        assert db.query(EdgeMetric).count() == int(stream in ("metric", "raw"))


def test_local_token_raw_and_independent_delivery_during_real_http_outage(tmp_path, monkeypatch):
    from jobs.edge_status import start_status_server
    from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
    p = packet(count=1080)
    proc = processor(tmp_path, monkeypatch, p)
    # Reserve then close actual loopback port: genuine TCP connect failure, no simulation flag.
    import socket
    with socket.socket() as reserve:
        reserve.bind(("127.0.0.1", 0))
        cloud_port = reserve.getsockname()[1]
    proc.cloud_url = f"http://127.0.0.1:{cloud_port}"
    proc.http = httpx.Client(timeout=.2, trust_env=False)
    assert proc.process_packet(json.dumps(p).encode())
    assert proc.flush_offline_buffer() == 0
    assert proc.local_status()["latest_alert"]["beat_class"] == "POOR_SIGNAL"
    monkeypatch.setattr(Config, "EDGE_STATUS_TOKEN", "diagnostic-only-token")
    status = start_status_server(proc, port=0)
    url = f"http://127.0.0.1:{status.server_port}"
    try:
        with httpx.Client(trust_env=False) as client:
            assert client.get(url+"/health").status_code == 200
            assert "latest_alert" not in client.get(url+"/health").json()
            assert client.get(url+"/status").status_code == 403
            assert client.get(url+"/status", headers={"Authorization": f"Bearer {Config.EDGE_API_KEY}"}).status_code == 403
            auth = {"Authorization": "Bearer diagnostic-only-token"}
            assert client.get(url+"/status", headers=auth).json()["latest_alert"]["session_id"] == p["session_id"]
            query = {"session_id": p["session_id"], "start_at": p["sampled_at"], "end_at": (datetime.fromisoformat(p["sampled_at"])+timedelta(seconds=3)).isoformat()}
            assert len(client.get(url+"/ecg", params=query, headers=auth).json()["samples"]) == 1080
            monkeypatch.setattr(Config, "EDGE_STATUS_TOKEN", "")
            assert client.get(url+"/status", headers=auth).status_code == 403
        class Cloud(BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                result = json.dumps({"event_id": body["event_id"]}).encode()
                self.send_response(201); self.send_header("Content-Length", str(len(result))); self.end_headers(); self.wfile.write(result)
        cloud = ThreadingHTTPServer(("127.0.0.1", cloud_port), Cloud)
        threading.Thread(target=cloud.serve_forever, daemon=True).start()
        with proc.offline_store._connect() as db:
            db.execute("UPDATE pending_events SET next_retry=0")
        stop = threading.Event()
        monkeypatch.setattr(proc, "poll_snapshots", lambda: None)
        # No wearable packets: dedicated loop still drains recovered outbox.
        worker = threading.Thread(target=proc.delivery_loop, args=(stop,))
        worker.start()
        try:
            deadline = time.monotonic()+5
            while proc.offline_store.count() and time.monotonic()<deadline:
                time.sleep(.02)
            assert proc.offline_store.count() == 0
        finally:
            stop.set(); worker.join(timeout=5); cloud.shutdown(); cloud.server_close()
    finally:
        status.shutdown(); status.server_close()


def test_snapshot_pending_until_real_post_samples_and_truthful_missing(tmp_path, monkeypatch):
    start = datetime.now(timezone.utc)-timedelta(minutes=5)
    p = packet(start=start, count=1080)
    proc = processor(tmp_path, monkeypatch, p)
    req = {"id": "pending-post", "session_id": p["session_id"], "requested_start_at": start.isoformat(), "requested_end_at": (start+timedelta(seconds=20)).isoformat()}
    proc.process_packet(json.dumps(p).encode())
    assert proc.fulfill_snapshot(req) == "pending"
    restarted = processor(tmp_path, monkeypatch)
    assert restarted.fulfill_snapshot(req) == "pending"
    for sequence in range(3, 21):
        restarted.process_packet(json.dumps(packet(sequence=sequence, start=start)).encode())
    assert restarted.fulfill_snapshot(req) == "queued"
    window = next(payload for _, endpoint, payload in restarted.offline_store.peek_batch(100) if endpoint.endswith("ecg-segments"))
    assert len(window["samples"]) == 7200
    boundary = {**req, "id": "before-session", "requested_start_at": "2019-12-31T23:59:59+00:00", "requested_end_at": "2020-01-01T00:00:19+00:00"}
    assert restarted.fulfill_snapshot(boundary) == "missing_queued"
    missing = next(payload for _, endpoint, payload in restarted.offline_store.peek_batch(100) if endpoint.endswith("/missing"))
    assert missing["reason"] == "session_boundary"


def test_gap_resets_physiology_hrv_and_crop_indexes(tmp_path, monkeypatch):
    from application.controllers.api_ecg_ingest import EdgeAlertPayload, EdgeMetricPayload, LivePreviewPayload
    start = datetime.now(timezone.utc)-timedelta(minutes=5)
    p = packet(start=start, count=1080)
    proc = processor(tmp_path, monkeypatch, p)
    proc.process_packet(json.dumps(p).encode())
    alert = proc.local_status()["latest_alert"]
    assert alert["hrv_sdnn_ms"] is None
    EdgeAlertPayload.model_validate(alert)
    assert all(0 <= r < len(alert["waveform"]) for r in alert["r_peaks"])
    proc.process_packet(json.dumps(packet(sequence=10, start=start)).encode())
    assert len(proc.buffers[p["session_id"]]) == 360
    for _, endpoint, payload in proc.offline_store.peek_batch(100):
        (EdgeAlertPayload if endpoint.endswith("alerts") else EdgeMetricPayload).model_validate(payload)
    LivePreviewPayload.model_validate(proc.offline_store.get_state("latest_preview"))
    assert proc.local_status()["reported_runtime"]["hrv_status"] == "insufficient_data"


def test_mitbih_missing_record_no_synthetic_substitution():
    from jobs.wearable_simulator import mitbih_ecg_stream
    with pytest.raises(FileNotFoundError, match="MIT-BIH"):
        next(mitbih_ecg_stream("99999999"))


def test_five_minute_hrv_history_and_nonempty_cropped_peak_indexes(tmp_path, monkeypatch):
    from jobs.wearable_simulator import generate_synthetic_beat
    from application.controllers.api_ecg_ingest import EdgeAlertPayload
    import jobs.edge_worker as worker
    start = datetime.now(timezone.utc)-timedelta(minutes=10)
    wave = np.tile(generate_synthetic_beat(duration_s=.8), 40)[:10800].tolist()
    p = packet(start=start, count=10800)
    p["samples"] = wave
    proc = processor(tmp_path, monkeypatch, p)
    monkeypatch.setattr(worker, "evaluate_anomaly", lambda *a, **kw: {"beat_class": "V", "anomaly_type": "test morphology", "severity": "warning", "confidence": .8})
    for sequence in range(0, 300, 30):
        item = {**packet(sequence=sequence, start=start, count=10800), "samples": wave}
        assert proc.process_packet(json.dumps(item).encode())
        if sequence<270:
            assert proc.local_status()["latest_alert"]["hrv_sdnn_ms"] is None
    alert = proc.local_status()["latest_alert"]
    EdgeAlertPayload.model_validate(alert)
    assert alert["r_peaks"] and all(0<=r<720 for r in alert["r_peaks"])
    assert alert["waveform"] == wave[-720:]
    assert alert["hrv_sdnn_ms"] is not None
    assert proc.local_status()["reported_runtime"]["hrv_status"] == "5min_time_domain"


def test_cloud_only_raw_is_durable_and_reports_no_local_model_use(tmp_path, monkeypatch):
    p = packet(count=1080)
    proc = processor(tmp_path, monkeypatch, p)
    proc.cache_config({"node_code": Config.EDGE_NODE_ID, "mode": "cloud_only", "session_bindings": [binding(p)]})
    proc.process_packet(json.dumps(p).encode())
    row = proc.offline_store.peek_batch()[0]
    assert row[1] == "/api/v1/cloud/raw-ecg" and row[2]["event_id"].startswith("raw:")
    assert proc.local_status()["reported_runtime"]["backend"] == "not_run_locally"
    assert proc.local_status()["reported_runtime"]["model_version"] is None


def test_corrupt_bound_source_reports_missing_without_guessing_silence(tmp_path, monkeypatch):
    start = datetime.now(timezone.utc)-timedelta(minutes=5)
    p = packet(start=start, count=1080)
    proc = processor(tmp_path, monkeypatch, p)
    proc.process_packet(json.dumps(p).encode())
    req = {"id": "source-gap", "session_id": p["session_id"], "requested_start_at": start.isoformat(), "requested_end_at": (start+timedelta(seconds=20)).isoformat()}
    assert proc.fulfill_snapshot(req) == "pending"
    corrupt = {**packet(sequence=10, start=start), "samples": [float("nan")]*360}
    assert proc.process_packet(json.dumps(corrupt).encode()) is True
    restarted = processor(tmp_path, monkeypatch)
    assert restarted.fulfill_snapshot(req) == "missing_queued"
    missing = next(v for _, path, v in restarted.offline_store.peek_batch(100) if path.endswith("/missing"))
    assert missing["reason"] == "source_unavailable"


def test_source_restart_epoch_resets_continuity_even_on_contiguous_clock(tmp_path, monkeypatch):
    start = datetime.now(timezone.utc)-timedelta(minutes=5)
    p = {**packet(start=start, count=1080), "metadata": {"source_epoch": "first"}}
    proc = processor(tmp_path, monkeypatch, p)
    proc.process_packet(json.dumps(p).encode())
    proc.process_packet(json.dumps({**packet(sequence=3, start=start), "metadata": {"source_epoch": "second"}}).encode())
    assert len(proc.buffers[p["session_id"]]) == 360
    assert proc.local_status()["reported_runtime"]["hrv_status"] == "insufficient_data"


def test_legacy_duplicate_and_nonobject_payloads_survive_repeated_migration(tmp_path):
    path = str(tmp_path/"legacy.db")
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE pending_events(id INTEGER PRIMARY KEY,endpoint TEXT NOT NULL,payload_json TEXT NOT NULL,created_at REAL NOT NULL)")
        valid = {"event_id": "duplicate", "session_id": "original", "sequence": 0, "sampled_at": "2026-01-01T00:00:00Z"}
        for idx, value in enumerate((valid, valid, [], {**valid, "sampled_at": 123}), start=1):
            db.execute("INSERT INTO pending_events VALUES(?, '/api/v1/edge/metrics', ?, 1)", (idx, json.dumps(value)))
    for _ in range(2):
        store = EdgeOfflineStore(path)
        assert store.count() == store.counts()["quarantine"] == 4


def test_worker_fractional_snapshot_uses_real_cloud_contract_and_retains_receipt(ingest, tmp_path, monkeypatch):
    from application import database
    from application.services.ecg_segment_service import request_snapshot
    from application.models import ECGSegment, ECGIngestEvent
    p = {**ingest["payload"], "packet_id": "real-snapshot-source", "samples": [.25]*7560}
    p.pop("event_id")
    start = datetime.fromisoformat(p["sampled_at"])
    with database.SessionLocal() as db:
        snapshot = request_snapshot(db, ingest["patient_id"], ingest["session_id"], start+timedelta(seconds=10, milliseconds=1))
        db.commit()
        snapshot_id = snapshot.id
    req = next(row for row in ingest["client"].get(f"/api/v1/edge/snapshot-requests/{Config.EDGE_NODE_ID}").json()["objects"] if row["id"]==snapshot_id)
    proc = processor(tmp_path, monkeypatch, p)
    proc.process_packet(json.dumps(p).encode())
    assert proc.fulfill_snapshot(req) == "queued"
    def post(request):
        response = ingest["client"].post(request.url.path, content=request.content, headers={"Content-Type": "application/json"})
        assert response.status_code == 201, response.text
        return httpx.Response(response.status_code, json=response.json())
    proc.http = httpx.Client(transport=httpx.MockTransport(post))
    assert proc.flush_offline_buffer() == 3
    assert proc.offline_store.snapshot_state(snapshot_id) == "ready"
    assert processor(tmp_path, monkeypatch).fulfill_snapshot(req) == "ready"
    with database.SessionLocal() as db:
        stored = db.get(ECGSegment, snapshot_id)
        assert stored.state == "ready" and stored.sample_count == 7201
        assert db.query(ECGIngestEvent).count() == 3


@pytest.mark.parametrize("speed", [0, -1, float("nan"), float("inf")])
def test_invalid_replay_speed_rejected_before_any_transport(speed):
    from jobs.wearable_simulator import _run_single_device_loop
    with pytest.raises(ValueError, match="finite and positive"):
        _run_single_device_loop("WEAR", "normal", "100", speed, threading.Event())


def test_realtime_producer_pacing_excludes_publish_time(tmp_path, monkeypatch):
    import redis
    from jobs import wearable_simulator as simulator
    clock, waits, packets = [1800000000.0], [], []
    config = {"node_code": Config.EDGE_NODE_ID, "session_bindings": [binding(packet())]}
    monkeypatch.setattr(Config, "STREAM_TRANSPORT", "redis")
    monkeypatch.setattr(Config, "WEARABLE_STATE_DB_PATH", str(tmp_path / "pacing.db"))
    monkeypatch.setattr(simulator.time, "time", lambda: clock[0])
    monkeypatch.setattr(simulator.httpx.Client, "get", lambda *_args, **_kwargs: httpx.Response(200, json=config))
    monkeypatch.setattr("application.services.ops_service.worker_heartbeat", lambda *_args: None)

    class Broker:
        def ping(self):
            return True
        def xadd(self, _stream, fields):
            packets.append(json.loads(fields["packet"]))
            clock[0] += .4

    class Stop:
        def is_set(self):
            return len(waits) >= 3
        def wait(self, seconds):
            waits.append(seconds)
            clock[0] += seconds

    monkeypatch.setattr(redis.StrictRedis, "from_url", lambda *_args, **_kwargs: Broker())
    simulator._run_single_device_loop("WEAR", "normal", "100", 1, Stop())
    assert waits == pytest.approx([.6, .6, .6], abs=1e-6)
    assert [row["sequence"] for row in packets] == [0, 1, 2]
    assert [simulator.timestamp(row["sampled_at"]) for row in packets] == [1800000000, 1800000001, 1800000002]


def test_unbound_pending_does_not_starve_new_valid_session(redis_broker, tmp_path, monkeypatch):
    from jobs.edge_worker import RedisStreamConsumer
    _, client, _, _ = redis_broker
    p = packet(count=1080)
    proc = processor(tmp_path, monkeypatch, p)
    consumer = RedisStreamConsumer(client, proc)
    client.xadd(consumer.stream, {"packet": json.dumps(packet(session="unresolved"))})
    assert consumer.consume_once(block_ms=1) == 0
    client.xadd(consumer.stream, {"packet": json.dumps(p)})
    assert consumer.consume_once(block_ms=1) == 1
    assert client.xpending(consumer.stream, consumer.group)["pending"] == 1
    assert proc.offline_store.count() == 2


def test_pending_pagination_beyond100_and_later_binding_recovery(redis_broker, tmp_path, monkeypatch):
    from jobs.edge_worker import RedisStreamConsumer
    _, client, _, _ = redis_broker
    start = datetime.now(timezone.utc)-timedelta(minutes=5)
    p = packet(start=start, count=1080)
    proc = processor(tmp_path, monkeypatch, p)
    consumer = RedisStreamConsumer(client, proc)
    unknown = packet(session="unresolved", start=start)
    for sequence in range(101):
        client.xadd(consumer.stream, {"packet": json.dumps(packet(sequence=sequence, session="unresolved", start=start))})
    client.xadd(consumer.stream, {"packet": json.dumps(p)})
    # Existing PEL, including a valid entry beyond first100.
    client.xreadgroup(consumer.group, consumer.consumer, {consumer.stream: ">"}, count=200)
    assert consumer.consume_once(block_ms=1) == 0
    consumer._next_pending_retry = 0
    assert consumer.consume_once(block_ms=1) == 1
    assert client.xpending(consumer.stream, consumer.group)["pending"] == 101
    proc.cache_config({"node_code": Config.EDGE_NODE_ID, "session_bindings": [binding(unknown)]})
    for _ in range(4):
        consumer._next_pending_retry = 0
        consumer.consume_once(block_ms=1)
    assert client.xpending(consumer.stream, consumer.group)["pending"] == 0
    with proc.offline_store._connect() as db:
        assert db.execute("SELECT COUNT(*) FROM packets").fetchone()[0] == 102


@pytest.mark.parametrize("outage", ["http", "simulated"])
def test_generated_alert_real_outage_restart_persists_offline_marker(ingest, tmp_path, monkeypatch, outage):
    from application import database
    from application.models import ECGAlert
    p = {**ingest["payload"], "packet_id": "real-offline-generated", "samples": [.25]*1080}
    p.pop("event_id")
    proc = processor(tmp_path, monkeypatch, p)
    proc.network_simulated_down = outage=="simulated"
    proc.process_packet(json.dumps(p).encode())
    original = proc.offline_store.peek_batch()
    if outage=="http":
        import socket
        with socket.socket() as reserve:
            reserve.bind(("127.0.0.1", 0))
            port = reserve.getsockname()[1]
        proc.cloud_url = f"http://127.0.0.1:{port}"
        proc.http = httpx.Client(timeout=.2, trust_env=False)
    assert proc.flush_offline_buffer() == 0
    restarted = processor(tmp_path, monkeypatch)
    with restarted.offline_store._connect() as db:
        db.execute("UPDATE pending_events SET next_retry=0")
    for previous, current in zip(original, restarted.offline_store.peek_batch()):
        assert {k:v for k,v in previous[2].items() if k!="synced_from_offline"} == {k:v for k,v in current[2].items() if k!="synced_from_offline"}
    def recover(request):
        body = json.loads(request.content)
        assert body["synced_from_offline"] is True
        response = ingest["client"].post(request.url.path, content=request.content, headers={"Content-Type": "application/json"})
        assert response.status_code == 201, response.text
        return httpx.Response(response.status_code, json=response.json())
    restarted.http = httpx.Client(transport=httpx.MockTransport(recover))
    assert restarted.flush_offline_buffer() == 2
    with database.SessionLocal() as db:
        assert db.query(ECGAlert).one().synced_from_offline is True


@pytest.mark.parametrize("lost_ack", [False, True])
def test_generated_online_alert_stays_online_and_lost_ack_only_changes_delivery_marker(ingest, tmp_path, monkeypatch, lost_ack):
    from application import database
    from application.models import ECGAlert, ECGIngestEvent
    p = {**ingest["payload"], "packet_id": "normal-online-alert", "samples": [.25]*1080}
    p.pop("event_id")
    proc = processor(tmp_path, monkeypatch, p)
    proc.process_packet(json.dumps(p).encode())
    alert_attempts = []
    def post(request):
        body = json.loads(request.content)
        if request.url.path.endswith("alerts"):
            alert_attempts.append(body)
        response = ingest["client"].post(request.url.path, content=request.content, headers={"Content-Type": "application/json"})
        assert response.status_code == 201, response.text
        if lost_ack and request.url.path.endswith("alerts") and len(alert_attempts)==1:
            raise httpx.ReadTimeout("lost committed acknowledgement", request=request)
        return httpx.Response(response.status_code, json=response.json())
    proc.http = httpx.Client(transport=httpx.MockTransport(post))
    assert proc.flush_offline_buffer() == (1 if lost_ack else 2)
    assert alert_attempts[0]["synced_from_offline"] is False
    if lost_ack:
        recovered = processor(tmp_path, monkeypatch)
        recovered.http = proc.http
        with recovered.offline_store._connect() as db:
            db.execute("UPDATE pending_events SET next_retry=0")
        assert recovered.flush_offline_buffer() == 1
        assert alert_attempts[1]["synced_from_offline"] is True
        assert {k:v for k,v in alert_attempts[0].items() if k!="synced_from_offline"} == {k:v for k,v in alert_attempts[1].items() if k!="synced_from_offline"}
    with database.SessionLocal() as db:
        assert db.query(ECGAlert).one().synced_from_offline is False
        assert db.query(ECGIngestEvent).count() == 2
