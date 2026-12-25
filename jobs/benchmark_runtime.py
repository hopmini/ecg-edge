"""Child-only instrumentation around Task4 worker and actual application ingest."""
import asyncio
import contextvars
import hashlib
import json
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path


def stamp():
    return {"monotonic_ns": time.monotonic_ns(), "utc": datetime.now(timezone.utc).isoformat()}


class Recorder:
    def __init__(self, root, name):
        self.path = Path(root) / (name + ".jsonl")
        self.lock = threading.Lock()
        self.context = contextvars.ContextVar("research_observation", default={})

    def add(self, kind, **values):
        with self.lock, self.path.open("a", encoding="utf-8") as output:
            output.write(json.dumps({"kind": kind, **stamp(), **self.context.get(), **values}, allow_nan=False) + "\n")


def instrument(config, log):
    import numpy as np
    from application.config import Config
    if (Config.NOTIFICATION_MODE != "sink" or Config.NOTIFICATION_ALLOW_EXTERNAL
            or any((Config.TELEGRAM_BOT_TOKEN, Config.TELEGRAM_CHAT_ID, Config.SMTP_HOST,
                    Config.SMTP_USER, Config.SMTP_PASSWORD, Config.SMTP_FROM))):
        raise RuntimeError("research_provider_isolation_required")
    from application.services import ecg_signal_service as signal
    from application.services import alert_service as alerts
    from application.services.ecg_inference_service import get_inference_engine
    engine = get_inference_engine()
    if not engine.reload_model(config["model_file"], config["model_version"], config["model_sha256"], config["precision"]):
        raise RuntimeError("verified_model_load_failed")
    original_analysis, original_prediction, original_anomaly = signal.analyze_window, engine.predict_beats, alerts.evaluate_anomaly

    def analyze(raw, fs=360):
        start = stamp()
        result = original_analysis(raw, fs)
        if not config["sqi_gate"] and result["sqi_status"] == "poor":
            peaks = signal.detect_r_peaks(result["filtered"], fs)
            beats, valid = signal.segment_beats(result["filtered"], peaks)
            result.update(r_peaks=peaks, valid_peaks=valid, beats=beats,
                          bpm=signal.compute_bpm(peaks, fs), hrv=signal.compute_hrv(peaks, fs))
        log.add("preprocess", start=start, samples=len(raw), input_sha256=hashlib.sha256(np.asarray(raw, dtype="<f4").tobytes()).hexdigest(),
                sqi_score=result["sqi_score"], sqi_status=result["sqi_status"], r_peaks=result["r_peaks"], bpm=result["bpm"])
        return result

    def predict(*args, **kwargs):
        start = stamp()
        predictions, duration = original_prediction(*args, **kwargs)
        if engine.backend != "onnxruntime" or engine.checksum != config["model_sha256"]:
            raise RuntimeError("model_fallback_forbidden")
        log.add("inference", start=start, count=len(predictions), predictions=predictions, backend=engine.backend,
                model_sha256=engine.checksum, reported_inference_ms=duration)
        return predictions, duration

    def decision(*args, **kwargs):
        start = stamp()
        result = original_anomaly(*args, **kwargs, sqi_gate=config["sqi_gate"])
        log.add("decision", start=start, alert=result, sqi_score=kwargs.get("sqi_score"), sqi_status=kwargs.get("sqi_status"))
        return result

    signal.analyze_window, engine.predict_beats, alerts.evaluate_anomaly = analyze, predict, decision
    log.add("loaded_model", **engine.runtime_status())
    return engine


def cloud(config_path):
    import uvicorn
    from fastapi import FastAPI
    from fastapi.responses import JSONResponse
    from application import database
    from application.config import Config
    from application.models import DeviceAssignment, EdgeNode, MonitoringSession, Wearer, User, WearableDevice, ECGIngestEvent, ECGAlert, ECGSegment
    from application.services.ingest_body_limit import IngestBodyLimit
    from application.controllers.api_ecg_ingest import router
    config = json.loads(Path(config_path).read_text())
    root = Path(config_path).parent
    log = Recorder(root, "cloud")
    instrument(config, log)
    database.init_database(database_uri=config["database_uri"])
    database.create_all_tables()
    began = datetime.fromisoformat(config["source_start"])
    with database.SessionLocal() as db:
        doctor = User(username="research-doctor", password_hash="disabled", role="monitor", full_name="Research only")
        node = EdgeNode(node_code=Config.EDGE_NODE_ID, name="Isolated research", mode=config["mode"], api_key=Config.EDGE_API_KEY)
        db.add_all([doctor, node]); db.flush()
        for binding in config["bindings"]:
            patient = Wearer(patient_code=binding["device_code"], full_name="Synthetic research identity", assigned_doctor_id=doctor.id)
            db.add(patient); db.flush()
            device = WearableDevice(device_code=binding["device_code"], name="Research source", patient_id=patient.id, edge_node_id=node.id)
            db.add(device); db.flush()
            assignment = DeviceAssignment(device_id=device.id, patient_id=patient.id, doctor_id=doctor.id, assigned_at=began)
            db.add(assignment); db.flush()
            db.add(MonitoringSession(id=binding["session_id"], patient_id=patient.id, device_id=device.id, edge_node_id=node.id,
                assignment_id=assignment.id, source=config["source"], started_at=began))
        db.commit()
    from contextlib import asynccontextmanager
    @asynccontextmanager
    async def lifespan(_app):
        yield
        with database.SessionLocal() as db:
            receipts = [{"event_id": row.event_id, "stream_kind": row.stream_kind, "sequence": row.sequence,
                         "session_id": row.session_id, "sampled_at": row.sampled_at.isoformat(), "received_at": row.received_at.isoformat()}
                        for row in db.query(ECGIngestEvent).all()]
            alerts = [{"beat_class": alert.beat_class, "sampled_at": alert.sampled_at.isoformat(),
                       "sequence": event.sequence, "session_id": event.session_id, "event_id": event.event_id}
                      for alert, event in db.query(ECGAlert, ECGIngestEvent).join(ECGIngestEvent, ECGIngestEvent.id == ECGAlert.ingest_event_id).all()]
            snapshots = [{"id": row.id, "requested_start_at": row.requested_start_at.isoformat(), "state": row.state,
                          "sample_count": row.sample_count, "checksum": row.checksum,
                          "actual_start_at": row.actual_start_at.isoformat() if row.actual_start_at else None}
                         for row in db.query(ECGSegment).filter_by(kind="snapshot").all()]
        (root / "cloud-receipts.json").write_text(json.dumps(receipts))
        (root / "cloud-alerts.json").write_text(json.dumps(alerts))
        (root / "cloud-snapshots.json").write_text(json.dumps(snapshots))
    app = FastAPI(lifespan=lifespan)
    app.include_router(router)
    app.add_middleware(IngestBodyLimit)
    @app.get("/api/v1/edge/config/{code}")
    def runtime_config(code: str):
        return {"node_code": Config.EDGE_NODE_ID, "mode": config["mode"], "session_bindings": config["bindings"]}
    @app.get("/health")
    def health():
        return {"ready": True}
    @app.middleware("http")
    async def observe(request, call_next):
        if request.method != "POST":
            return await call_next(request)
        body = await request.body()
        value = json.loads(body)
        began_request = stamp()
        start_file = root / "start.json"
        clock = json.loads(start_file.read_text()) if start_file.exists() else {}
        since_start = time.monotonic() - clock.get("monotonic", time.monotonic())
        blocked = config["outage_seconds"] > 0 and config["outage_after_seconds"] <= since_start < config["outage_after_seconds"] + config["outage_seconds"]
        await asyncio.sleep(config["simulated_wan_rtt_ms"] / 2000)
        if blocked:
            response = JSONResponse({"detail": "isolated_uplink_blockade"}, status_code=503)
        else:
            token = log.context.set({"event_id": value.get("event_id"), "session_id": value.get("session_id"), "sequence": value.get("sequence")})
            try:
                response = await call_next(request)
            finally:
                log.context.reset(token)
        await asyncio.sleep(config["simulated_wan_rtt_ms"] / 2000)
        log.add("http_received", start=began_request, endpoint=request.url.path, event_id=value.get("event_id"),
                session_id=value.get("session_id"), sequence=value.get("sequence"), source_time=value.get("sampled_at"), synced_from_offline=value.get("synced_from_offline"),
                snapshot_request_id=value.get("snapshot_request_id"),
                body_bytes=len(body), body_sha256=hashlib.sha256(body).hexdigest(), status=response.status_code, blocked=blocked)
        return response
    from sqlalchemy.orm import Session
    original_commit = Session.commit
    def commit(session):
        started = stamp()
        original_commit(session)
        log.add("database_commit", start=started)
    Session.commit = commit
    def seed_snapshots():
        if not config.get("snapshots"):
            return
        while not (root / "start.json").exists():
            time.sleep(.01)
        from application.services.ecg_segment_service import request_snapshot
        clock = json.loads((root / "start.json").read_text())
        with database.SessionLocal() as db:
            for binding in config["bindings"]:
                session = db.get(MonitoringSession, binding["session_id"])
                for offset in (12, config["warmup_windows"] * 3 + 12):
                    event_time = datetime.fromtimestamp(clock["source_epoch"], timezone.utc) + timedelta(seconds=offset)
                    snapshot = request_snapshot(db, session.patient_id, session.id, event_time, assemble=False)
                    log.add("snapshot_requested", session_id=session.id, snapshot_request_id=snapshot.id,
                            event_time=event_time.isoformat(), requested_start=snapshot.requested_start_at.isoformat(), requested_end=snapshot.requested_end_at.isoformat())
            db.commit()
        (root / "snapshots.ready").touch()
    threading.Thread(target=seed_snapshots, daemon=True).start()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=config["cloud_port"], log_level="error", access_log=False))
    def outage_clock():
        if not config["outage_seconds"]:
            return
        while not (root / "start.json").exists():
            time.sleep(.01)
        clock = json.loads((root / "start.json").read_text())
        for state, delay in (("started", config["outage_after_seconds"]), ("ended", config["outage_after_seconds"] + config["outage_seconds"])):
            deadline = clock["monotonic"] + delay
            while time.monotonic() < deadline:
                time.sleep(max(0, min(.02, deadline - time.monotonic())))
            log.add("outage_" + state, boundary="real HTTP503 blockade; broker and acquisition continue")
    threading.Thread(target=outage_clock, daemon=True).start()
    (root / "cloud.ready").touch()
    try:
        server.run()
    finally:
        with database.SessionLocal() as db:
            receipts = [{"event_id": row.event_id, "stream_kind": row.stream_kind, "sequence": row.sequence,
                         "session_id": row.session_id, "sampled_at": row.sampled_at.isoformat(), "received_at": row.received_at.isoformat()}
                        for row in db.query(ECGIngestEvent).all()]
        (root / "cloud-receipts.json").write_text(json.dumps(receipts))
        database.engine.dispose()


def edge(config_path):
    import redis
    import numpy as np
    from application.config import Config
    config = json.loads(Path(config_path).read_text())
    root = Path(config_path).parent
    log = Recorder(root, "edge")
    instrument(config, log)
    from jobs.edge_worker import EdgeNodeProcessor, RedisStreamConsumer
    from jobs.edge_offline_store import encoded, iso
    proc = EdgeNodeProcessor(mode=config["mode"], offline_db_path=str(root / "edge.sqlite3"))
    proc.cache_config({"node_code": Config.EDGE_NODE_ID, "mode": config["mode"], "session_bindings": config["bindings"]})
    original_process = proc.process_packet
    def process(wire):
        packet = json.loads(wire)
        token = log.context.set({"packet_id": packet["packet_id"], "session_id": packet["session_id"], "sequence": packet["sequence"]})
        started = stamp()
        try:
            committed = original_process(wire)
            log.add("packet_processing", start=started, committed=committed, sample_start=packet["sampled_at"])
            return committed
        finally:
            log.context.reset(token)
    proc.process_packet = process
    def request(req):
        if req.method == "POST":
            value = json.loads(req.content)
            log.add("http_attempt", endpoint=req.url.path, body_bytes=len(req.content), body_sha256=hashlib.sha256(req.content).hexdigest(),
                    session_id=value.get("session_id"), sequence=value.get("sequence"), snapshot_request_id=value.get("snapshot_request_id"),
                    event_id=value.get("event_id"), source_time=value.get("sampled_at"), synced_from_offline=value.get("synced_from_offline"))
    proc.http.event_hooks["request"] = [request]
    broker = redis.Redis(unix_socket_path=config["redis_socket"])
    consumer = RedisStreamConsumer(broker, proc)
    if hashlib.sha256(Path(config["input_file"]).read_bytes()).hexdigest() != config["input_sha256"]:
        raise RuntimeError("frozen_input_changed")
    input_values = np.load(config["input_file"], allow_pickle=False)
    stop = threading.Event()
    (root / "edge.ready").touch()
    while not (root / "start.json").exists():
        time.sleep(.01)
    clock = json.loads((root / "start.json").read_text())
    while config.get("snapshots") and not (root / "snapshots.ready").exists():
        time.sleep(.01)
    def delivery():
        while not stop.is_set():
            proc.flush_offline_buffer()
            proc.poll_snapshots()
            if config["preview"]:
                proc.send_preview()
            log.add("queue", **proc.offline_store.counts())
            stop.wait(.1)
    thread = threading.Thread(target=delivery, daemon=True)
    thread.start()
    def acquire():
        for index, samples in enumerate(input_values):
            if config["protocol"] == "realtime_acquisition":
                deadline = clock["monotonic"] + (index + 1) * 3
                while time.monotonic() < deadline:
                    time.sleep(max(0, min(.05, deadline - time.monotonic())))
            for binding in config["bindings"]:
                packet = {"schema_version": 1, "packet_id": f"{binding['device_code']}-{index}", "session_id": binding["session_id"],
                    "device_code": binding["device_code"], "edge_node_code": Config.EDGE_NODE_ID, "sequence": index,
                    "sampled_at": iso(clock["source_epoch"] + index * 3), "sample_rate_hz": 360, "unit": "mV", "source": config["source"],
                    "metadata": {"source_epoch": "frozen-research", "scenario": config["scenario"], "accelerated_replay": config["protocol"] != "realtime_acquisition"},
                    "samples": samples.tolist()}
                wire = encoded(packet)
                ready = stamp()
                broker.xadd(consumer.stream, {"packet": wire})
                log.add("generated", packet_id=packet["packet_id"], session_id=binding["session_id"], sequence=index,
                    **ready,
                    sample_start=packet["sampled_at"], sample_end=iso(clock["source_epoch"] + (index + 1)*3),
                    warmup=index < config["warmup_windows"], bytes=len(wire))
    producer = threading.Thread(target=acquire, daemon=True)
    producer.start()
    expected = len(input_values) * len(config["bindings"])
    persisted = 0
    deadline = time.monotonic() + config["trial_timeout"]
    try:
        while persisted < expected and time.monotonic() < deadline:
            started = stamp()
            completed = consumer.consume_once(block_ms=20)
            if completed:
                log.add("locally_persisted", start=started, completed=completed, counts=proc.offline_store.counts())
                persisted += completed
        producer.join(2)
        drain_started = time.monotonic()
        while time.monotonic() < deadline:
            if proc.offline_store.count() == 0 and not producer.is_alive():
                proc.poll_snapshots()
                if proc.offline_store.count() == 0:
                    break
            time.sleep(.05)
        stop.set()
        thread.join(10)
        if thread.is_alive():
            raise RuntimeError("delivery_stop_timeout")
        with proc.offline_store._connect() as db:
            local_packet_count = db.execute("SELECT COUNT(*) FROM packets").fetchone()[0]
            rows = [{"event_id": row[0], "state": row[1], "failures": row[2], "endpoint": row[3], "payload": json.loads(row[4])}
                    for row in db.execute("SELECT event_id,state,attempts,endpoint,payload_json FROM pending_events")]
        log.add("final", generated=expected, persisted=local_packet_count, broker_acked=persisted, broker_pending=broker.xpending(consumer.stream, consumer.group)["pending"],
                counts=proc.offline_store.counts(), local_alert=proc.offline_store.get_state("latest_alert"),
                prepared_attempt_bytes=proc.offline_store.get_state("uplink_attempt_bytes", 0),
                drain_wait_seconds=time.monotonic()-drain_started, events=rows)
    finally:
        stop.set(); thread.join(10); proc.http.close()
