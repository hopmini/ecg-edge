"""Session-bound local ECG processing. Redis ACK follows SQLite commit, never HTTP."""
import hashlib
import json
import logging
import math
import os
import re
import tempfile
import threading
import time
from collections import defaultdict, deque
from pathlib import Path

import httpx
import paho.mqtt.client as mqtt
import psutil
from pydantic import Field

from application.config import Config
from application.controllers.api_ecg_ingest import CanonicalPayload, Code, Samples
from application.services.alert_service import evaluate_anomaly
from application.services.ecg_inference_service import get_inference_engine
from application.services.ecg_signal_service import analyze_window, compute_hrv
from jobs.edge_offline_store import EdgeOfflineStore, encoded, iso, timestamp

logger = logging.getLogger("jobs.edge_worker")


class WearablePacket(CanonicalPayload):
    packet_id: Code
    samples: Samples = Field(min_length=1)
    metadata: dict = Field(default_factory=dict)


def validate_packet(body, node_code):
    if len(body) > Config.EDGE_PACKET_MAX_BYTES:
        raise ValueError("packet_too_large")
    value = json.loads(body)
    if not isinstance(value, dict) or "event_id" in value:
        raise ValueError("invalid_packet")
    packet = WearablePacket.model_validate({**value, "event_id": value.get("packet_id")}).model_dump(mode="json")
    packet.pop("event_id")
    if packet["edge_node_code"] != node_code:
        raise ValueError("node_mismatch")
    start = timestamp(packet["sampled_at"])
    if start+len(packet["samples"])/360 > time.time()+300:
        raise ValueError("future_packet")
    allowed = {"source_record", "source_version", "source_epoch", "scenario", "accelerated_replay", "speed_factor", "demo_request_id"}
    if set(packet["metadata"])-allowed or len(encoded(packet["metadata"]))>1024:
        raise ValueError("invalid_source_metadata")
    if any(not isinstance(v, (str, bool, int, float)) for v in packet["metadata"].values()):
        raise ValueError("invalid_source_metadata")
    return packet


class EdgeNodeProcessor:
    def __init__(self, mode="edge", offline_db_path=None):
        self.mode = mode
        self.edge_node_code = Config.EDGE_NODE_ID
        self.cloud_url = Config.CLOUD_API_URL.rstrip("/")
        self.engine = get_inference_engine()
        self.offline_store = EdgeOfflineStore(offline_db_path or Config.EDGE_OFFLINE_DB_PATH,
            Config.EDGE_RAW_RETENTION_SECONDS, Config.EDGE_RAW_CAPACITY_BYTES)
        self.offline_store.mark_recovered()
        self.model_dir = Path(offline_db_path or Config.EDGE_OFFLINE_DB_PATH).resolve().parent / "models"
        self.model_dir.mkdir(mode=0o700, exist_ok=True)
        current = self.offline_store.get_state("model_current")
        if current:
            self.engine.reload_model(str(self.model_dir / (current["checksum"] + ".onnx")), current["version"], current["checksum"], current["precision"])
        self.http = httpx.Client(timeout=4, headers={"X-Edge-API-Key": Config.EDGE_API_KEY})
        self.proc = psutil.Process()
        self.network_simulated_down = False
        self.device_thresholds = {}
        self._last_config_sync = 0
        self._last_snapshot_sync = 0
        self._process_lock = threading.Lock()
        self._delivery_lock = threading.Lock()
        self.history_seconds = 300  # Five minutes for short-term HRV; alert inference still uses 3s.
        self.buffers = defaultdict(lambda: deque(maxlen=360*self.history_seconds))
        self.bindings = self.offline_store.get_state("bindings", {})
        cached = self.offline_store.get_state("config")
        if cached:
            self.cache_config(cached)

    def cache_config(self, cfg):
        if cfg.get("node_code") != self.edge_node_code:
            raise ValueError("Config node mismatch")
        additions = {}
        for b in cfg.get("session_bindings", []):
            if not isinstance(b, dict) or not all(k in b for k in ("session_id", "device_code", "source", "sample_rate_hz", "started_at")):
                raise ValueError("Invalid binding")
            if b["source"] not in ("synthetic", "mitbih") or b["sample_rate_hz"] != 360:
                raise ValueError("Invalid source binding")
            timestamp(b["started_at"])
            additions[b["session_id"]] = b
        # Retain verified historical bindings for late packets, never reassign to current owner.
        self.bindings.update(additions)
        self.offline_store.set_state("bindings", self.bindings)
        self.offline_store.set_state("config", cfg)
        if cfg.get("mode") in ("edge", "cloud_only"):
            self.mode = cfg["mode"]
        self.network_simulated_down = bool(cfg.get("network_simulated_down")) and Config.ENVIRONMENT in ("development", "demo", "test")
        self.device_thresholds = cfg.get("device_thresholds", {})

    def sync_runtime_config(self, force=False):
        now = time.monotonic()
        if not force and now-self._last_config_sync < 5:
            return
        self._last_config_sync = now
        try:
            resp = self.http.get(f"{self.cloud_url}/api/v1/edge/config/{self.edge_node_code}")
            if resp.status_code != 200:
                return
            cfg = resp.json()
            self.cache_config(cfg)
            desired_mode = cfg.get("mode_desired")
            if desired_mode and self.mode == desired_mode["mode"] and self.network_simulated_down == desired_mode["network_simulated_down"]:
                self.http.post(f"{self.cloud_url}/api/v1/ops/edge/{self.edge_node_code}/mode-report",
                    json={k: desired_mode[k] for k in ("request_id", "generation", "mode", "network_simulated_down")})
            self._flush_model_report()
            if cfg.get("model_desired"):
                self.apply_model_deployment(cfg["model_desired"])
        except (httpx.HTTPError, ValueError, KeyError, OSError):
            self.offline_store.set_state("control_plane", "unavailable")
            return
        self.offline_store.set_state("control_plane", "reachable")

    def _flush_model_report(self):
        report = self.offline_store.get_state("model_pending_report")
        if not report:
            return
        try:
            response = self.http.post(f"{self.cloud_url}/api/v1/edge/models/{self.edge_node_code}/report", json=report)
            if response.status_code == 200 and response.json().get("accepted"):
                self.offline_store.set_state("model_report_ack", {key: report[key] for key in ("deployment_id", "sequence", "state")})
                self.offline_store.set_state("model_pending_report", None)
            elif response.status_code == 409:
                self.offline_store.set_state("model_pending_report", None)
        except (httpx.HTTPError, ValueError):
            pass

    def _report_model(self, desired, state, error=None):
        previous = self.offline_store.get_state("model_report_sequence", {})
        sequence = previous.get("sequence", 0) + 1 if previous.get("deployment_id") == desired["deployment_id"] else 1
        self.offline_store.set_state("model_report_sequence", {"deployment_id": desired["deployment_id"], "sequence": sequence})
        actual = self.engine.runtime_status()
        report = {key: desired[key] for key in ("deployment_id", "generation", "version", "checksum")}
        report.update(sequence=sequence, state=state, actual_version=actual["model_version"],
            actual_checksum=actual["checksum"], backend=actual["backend"], error_code=error)
        self.offline_store.set_state("model_pending_report", report)
        self._flush_model_report()

    def apply_model_deployment(self, desired):
        """Bounded network OTA, separate from acquisition; durable last good artifact."""
        required = ("deployment_id", "generation", "version", "checksum", "size_bytes", "precision")
        if (any(k not in desired for k in required)
                or not re.fullmatch(r"[a-f0-9-]{36}", str(desired["deployment_id"]))
                or not re.fullmatch(r"[a-f0-9]{64}", str(desired["checksum"]))
                or not isinstance(desired["size_bytes"], int) or not 0 < desired["size_bytes"] <= Config.MODEL_MAX_BYTES
                or not isinstance(desired["generation"], int) or desired["generation"] < 1
                or desired["precision"] not in ("FP32", "INT8") or len(str(desired["version"])) > 64):
            raise ValueError("deployment_contract_invalid")
        attempt = self.offline_store.get_state("model_attempt", {})
        same = attempt.get("deployment_id") == desired["deployment_id"]
        if desired["generation"] < attempt.get("generation", 0):
            return False
        if same and attempt.get("state") in ("applied", "rolled_back"):
            if self.engine.backend != "onnxruntime":
                self._report_model(desired, "failed", "runtime_inference_failed")
                self.offline_store.set_state("model_attempt", {**attempt, "state": "failed"})
            else:
                ack = self.offline_store.get_state("model_report_ack") or {}
                if ack.get("deployment_id") != desired["deployment_id"] or ack.get("state") != attempt["state"]:
                    self._report_model(desired, attempt["state"])
            return False
        if same and (attempt.get("attempts", 0) >= 3 or time.time() < attempt.get("retry_at", 0)):
            return False
        count = attempt.get("attempts", 0) + 1 if same else 1
        attempt = {"deployment_id": desired["deployment_id"], "generation": desired["generation"], "attempts": count, "retry_at": time.time() + min(60, 5 * 2 ** count), "state": "downloading"}
        self.offline_store.set_state("model_attempt", attempt)
        self._report_model(desired, "downloading")
        temporary = None
        before, previous_engine = self.engine.snapshot(), self.engine.previous_model
        old_current = self.offline_store.get_state("model_current")
        committed = False
        error = "download_failed"
        try:
            target = self.model_dir / (desired["checksum"] + ".onnx")
            if desired.get("action") == "rollback":
                previous = self.offline_store.get_state("model_previous") or {}
                if previous.get("checksum") != desired["checksum"] or previous.get("version") != desired["version"]:
                    raise ValueError("rollback_artifact_unavailable")
                source = target
            else:
                fd, name = tempfile.mkstemp(prefix=".candidate-", dir=self.model_dir)
                temporary = Path(name)
                digest, size, deadline = hashlib.sha256(), 0, time.monotonic() + 30
                with os.fdopen(fd, "wb") as output, self.http.stream("GET", f"{self.cloud_url}/api/v1/edge/models/{self.edge_node_code}/artifact/{desired['deployment_id']}", headers={"Accept-Encoding": "identity"}) as response:
                    if response.status_code != 200:
                        raise ValueError("download_failed")
                    for chunk in response.iter_raw():
                        size += len(chunk)
                        if size > desired["size_bytes"] or time.monotonic() > deadline:
                            raise ValueError("download_bound_exceeded")
                        digest.update(chunk)
                        output.write(chunk)
                    output.flush()
                    os.fsync(output.fileno())
                if size != desired["size_bytes"] or digest.hexdigest() != desired["checksum"]:
                    raise ValueError("download_checksum_mismatch")
                source = temporary
            error = "model_validation_failed"
            candidate = self.engine.prepare_model(str(source), desired["version"], desired["checksum"], desired["precision"])
            self._report_model(desired, "validated")
            error = "local_commit_failed"
            if temporary:
                os.replace(temporary, target)
                temporary = None
                directory = os.open(self.model_dir, os.O_RDONLY)
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
            candidate["model_path"] = str(target)
            state = "rolled_back" if desired.get("action") == "rollback" else "applied"
            with self.engine._lock:
                try:
                    with self.offline_store._lock, self.offline_store._connect() as local:
                        self.engine.install_candidate(candidate)
                        current = {key: desired[key] for key in required}
                        if old_current and (old_current["checksum"], old_current["version"]) != (current["checksum"], current["version"]):
                            self.offline_store._state(local, "model_previous", old_current)
                        self.offline_store._state(local, "model_current", current)
                        self.offline_store._state(local, "model_attempt", {**attempt, "state": state})
                except Exception:
                    for key, value in before.items():
                        setattr(self.engine, key, value)
                    self.engine.previous_model = previous_engine
                    raise
            committed = True
            self._report_model(desired, state)
            return True
        except Exception:
            if committed:
                # Retry the applied report on the next control poll; durable selection already won.
                return True
            with self.engine._lock:
                for key, value in before.items():
                    setattr(self.engine, key, value)
                self.engine.previous_model = previous_engine
            self.offline_store.set_state("model_attempt", {**attempt, "state": "failed", "error_code": error})
            self._report_model(desired, "failed", error)
            return False
        finally:
            if temporary:
                temporary.unlink(missing_ok=True)

    def _post_with_offline_fallback(self, path, payload):
        payload = {**payload, "synced_from_offline": bool(payload.get("synced_from_offline") or self.network_simulated_down)}
        self.offline_store.enqueue(path, payload)  # Always before first POST.
        return bool(self.flush_offline_buffer()) if not self.network_simulated_down else False

    def flush_offline_buffer(self):
        if self.network_simulated_down or not self._delivery_lock.acquire(blocking=False):
            return 0
        synced = 0
        try:
            for row_id, endpoint, payload in self.offline_store.peek_batch(limit=25):
                wire = encoded(payload)
                try:
                    self.offline_store.add_bytes(len(wire), session=payload.get("session_id"))
                    response = self.http.post(f"{self.cloud_url}{endpoint}", content=wire, headers={"Content-Type": "application/json"})
                    code = response.status_code
                    if 200 <= code < 300:
                        result = response.json()
                        if endpoint.endswith("/missing"):
                            match = result.get("id") == endpoint.split("/")[-2] and result.get("state") == "missing" and result.get("missing_reason") == payload["reason"]
                        else:
                            match = result.get("event_id") == payload["event_id"]
                        if match:
                            self.offline_store.acknowledge(row_id, result)
                            synced += 1
                            continue
                        self.offline_store.failed(row_id, "ack_mismatch")
                    else:
                        self.offline_store.failed(row_id, f"http_{code}", terminal=code in (400,404,409,413,422))
                except (httpx.HTTPError, ValueError, KeyError):
                    self.offline_store.failed(row_id, "transport_or_ack_error")
            return synced
        finally:
            self._delivery_lock.release()

    def _get_system_usage(self):
        return round(float(psutil.cpu_percent()), 1), round(self.proc.memory_info().rss/(1024*1024), 1)

    def _source_failure(self, body):
        """Only a bound, valid identity with corrupt real samples proves a source gap.

        Unknown identities/clock/metadata and mere silence never become clinical evidence.
        """
        if len(body)>Config.EDGE_PACKET_MAX_BYTES:
            return None
        try:
            value = json.loads(body)
            samples = value.get("samples")
            if not isinstance(samples, list) or not 1<=len(samples)<=10800:
                return None
            if all(isinstance(x, (int, float)) and math.isfinite(x) and abs(x)<=100 for x in samples):
                return None
            common = {k:v for k,v in value.items() if k in CanonicalPayload.model_fields}
            common["event_id"] = value.get("packet_id")
            parsed = CanonicalPayload.model_validate(common).model_dump(mode="json")
            b = self.bindings.get(parsed["session_id"])
            start = timestamp(parsed["sampled_at"])
            end = start+len(samples)/360
            if not b or parsed["edge_node_code"]!=self.edge_node_code or b["device_code"]!=parsed["device_code"] or b["source"]!=parsed["source"] or start<timestamp(b["started_at"]) or end>time.time()+300 or (b.get("ended_at") and end>timestamp(b["ended_at"])):
                return None
            return parsed["session_id"], start, end
        except (ValueError, TypeError, AttributeError, OverflowError):
            return None

    def process_packet(self, raw_payload_bytes):
        try:
            data = validate_packet(raw_payload_bytes, self.edge_node_code)
            if self.offline_store.packet_seen(data, raw_payload_bytes):
                return True
        except (ValueError, TypeError, OverflowError):
            # Persist bounded poison bytes before ACK. Oversize body's digest still identifies it.
            self.offline_store.isolate(raw_payload_bytes[:Config.EDGE_PACKET_MAX_BYTES], "invalid_or_conflicting_packet", self._source_failure(raw_payload_bytes))
            return True
        with self._process_lock:
            mode = self.mode
            b = self.bindings.get(data["session_id"])
            if not b:
                return False  # Broker retains original identity until verified binding arrives.
            start = timestamp(data["sampled_at"])
            end = start+len(data["samples"])/360
            if b["device_code"] != data["device_code"] or b["source"] != data["source"] or start < timestamp(b["started_at"]) or (b.get("ended_at") and end>timestamp(b["ended_at"])):
                self.offline_store.isolate(raw_payload_bytes, "binding_mismatch")
                return True
            history = self.offline_store.history(data["session_id"], start, self.history_seconds, data.get("metadata", {}).get("source_epoch"))
            samples = (history+data["samples"])[-360*self.history_seconds:]
            buf = deque(samples, maxlen=360*self.history_seconds)
            common = {key: data[key] for key in ("schema_version", "session_id", "device_code", "edge_node_code", "sequence", "sampled_at", "sample_rate_hz", "unit", "source", "battery_level")}
            common["processing_mode"] = mode
            common["synced_from_offline"] = self.network_simulated_down
            # Distinct IDs per endpoint, bounded independently of source packet ID length.
            identity = hashlib.sha256(f"{self.edge_node_code}:{data['packet_id']}".encode()).hexdigest()[:40]
            events, alert, preview = [], None, None
            runtime_backend, runtime_version = None, None
            if mode == "cloud_only" and len(data["samples"]) >= 360:
                events.append(("/api/v1/cloud/raw-ecg", {**common, "event_id": f"raw:{identity}", "samples": data["samples"]}))
            elif mode == "edge" and len(samples) >= 720:
                window = samples[-1080:]
                window_start = end-len(window)/360
                analysis = analyze_window(window, fs=360)
                preds, inference_ms = self.engine.predict_beats(analysis["beats"], r_peaks=analysis["valid_peaks"], fs=360)
                if preds:
                    runtime_backend = preds[-1]["backend"]
                    runtime_version = preds[-1]["model_version"] if runtime_backend=="onnxruntime" else "heuristic_v1"
                # Never claim HRV from the short inference window; require 5min contiguous history.
                hrv = analyze_window(samples, fs=360)["hrv"] if len(samples)>=360*self.history_seconds and analysis["sqi_score"]>=.4 else compute_hrv([], fs=360)
                anomaly = evaluate_anomaly(preds, analysis["bpm"], bpm_low=b.get("bpm_low", Config.DEFAULT_BPM_LOW), bpm_high=b.get("bpm_high", Config.DEFAULT_BPM_HIGH), sqi_score=analysis["sqi_score"], sqi_status=analysis["sqi_status"], hrv=hrv)
                latency = min(1e12, max(0, (time.time()-start)*1000))
                cooldown = self.offline_store.get_state(f"cooldown:{data['session_id']}:{anomaly['beat_class']}", 0) if anomaly else 0
                if anomaly and end-2-cooldown>=Config.ALERT_COOLDOWN_SECONDS:
                    # Timestamp and peaks refer to exact uploaded cropped waveform.
                    crop = max(0, len(window)-720)
                    alert = {**common, "sampled_at": iso(window_start+crop/360), "event_id": f"alert:{identity}", **anomaly,
                        "bpm": analysis["bpm"], "sqi_score": analysis["sqi_score"], "hrv_sdnn_ms": hrv["sdnn_ms"], "hrv_rmssd_ms": hrv["rmssd_ms"],
                        "edge_inference_ms": inference_ms, "end_to_end_latency_ms": latency,
                        "waveform": [float(x) for x in window[crop:]], "r_peaks": [r-crop for r in analysis["r_peaks"] if r>=crop],
                        "model_version": runtime_version or "not_run", "model_backend": runtime_backend or "unspecified"}
                    events.append(("/api/v1/edge/alerts", alert))
                cpu, ram = self._get_system_usage()
                events.append(("/api/v1/edge/metrics", {**common, "event_id": f"metric:{identity}", "window_seconds": len(data["samples"])/360,
                    "total_beats": len(preds), "abnormal_beats": sum(p["beat_class"]!="N" for p in preds), "avg_bpm": analysis["bpm"], "sqi_avg": analysis["sqi_score"],
                    "raw_bytes_received": len(raw_payload_bytes), "cloud_bytes_sent": max(0, self.offline_store.get_state(f"session_bytes:{data['session_id']}", 0)-self.offline_store.get_state(f"metric_bytes:{data['session_id']}", 0)),
                    "avg_inference_ms": inference_ms, "avg_end_to_end_ms": latency, "p95_end_to_end_ms": latency,
                    "edge_cpu_pct": cpu, "edge_ram_mb": ram, "offline_queue_size": self.offline_store.count()}))
                preview = {**common, "event_id": f"preview:{identity}", "sampled_at": iso(end-1), "bpm": analysis["bpm"],
                    "beat_class": anomaly["beat_class"] if anomaly else "N", "confidence": anomaly["confidence"] if anomaly else .99,
                    "sqi_score": analysis["sqi_score"], "sqi_status": analysis["sqi_status"], "hrv": hrv,
                    "edge_inference_ms": inference_ms, "edge_cpu_pct": cpu, "edge_ram_mb": ram,
                    "model_version": runtime_version or "not_run",
                    "model_backend": runtime_backend or "unspecified",
                    "waveform_preview": [float(x) for x in window[-360:]], "is_abnormal": anomaly is not None}
            try:
                self.offline_store.persist_packet(data, raw_payload_bytes, events, alert, preview)
            except Exception as exc:
                # Broker keeps entry. Error class only; never dump samples/credentials.
                try:
                    self.offline_store.set_state("storage_error", type(exc).__name__)
                except Exception:
                    pass
                raise
            self.buffers[data["session_id"]] = buf
            analyzed = mode=="edge" and len(samples)>=720
            self.offline_store.set_state("reported_runtime", {"mode": mode,
                "backend": runtime_backend or ("not_run_locally" if mode=="cloud_only" else "not_run"),
                "model_version": runtime_version,
                "used_at": iso(time.time()), "hrv_status": "5min_time_domain" if analyzed and hrv.get("sdnn_ms") is not None else "insufficient_data"})
            return True

    def send_preview(self):
        """Latest only, best effort; clinical durable events always use outbox."""
        if self.network_simulated_down:
            return
        payload = self.offline_store.get_state("latest_preview")
        if not payload or self.offline_store.get_state("preview_attempted") == payload["event_id"]:
            return
        self.offline_store.set_state("preview_attempted", payload["event_id"])
        wire = encoded(payload)
        self.offline_store.add_bytes(len(wire), "preview", payload["session_id"])
        try:
            self.http.post(f"{self.cloud_url}/api/v1/edge/live-preview", content=wire, headers={"Content-Type": "application/json"})
        except httpx.HTTPError:
            pass

    def fulfill_snapshot(self, req):
        prior = self.offline_store.snapshot_state(req["id"])
        if prior:
            return prior
        b = self.bindings.get(req["session_id"])
        if not b:
            return "pending"
        start, end = timestamp(req["requested_start_at"]), timestamp(req["requested_end_at"])
        reason = None
        if start < timestamp(b["started_at"]) or (b.get("ended_at") and end>timestamp(b["ended_at"])):
            reason = "session_boundary"
        elif start < time.time()-self.offline_store.raw_retention_seconds:
            reason = "retention_expired"
        elif self.offline_store.source_failed(req["session_id"], start, end):
            reason = "source_unavailable"
        raw = self.offline_store.read_raw(req["session_id"], req["requested_start_at"], req["requested_end_at"])
        if raw["state"] == "ready":
            payload = {"schema_version": 1, "session_id": req["session_id"], "device_code": b["device_code"], "edge_node_code": self.edge_node_code,
                "sampled_at": raw["sampled_at"], "sample_rate_hz": 360, "unit": "mV", "source": b["source"], "processing_mode": "edge",
                "samples": raw["samples"], "snapshot_request_id": req["id"]}
            payload["synced_from_offline"] = self.network_simulated_down
            self.offline_store.queue_snapshot(req["id"], "/api/v1/edge/ecg-segments", payload)
            return "queued"
        if reason:
            self.offline_store.queue_snapshot(req["id"], f"/api/v1/edge/snapshot-requests/{req['id']}/missing", {"edge_node_code": self.edge_node_code, "reason": reason}, "missing_queued")
            return "missing_queued"
        return "pending"  # Gaps may still arrive out of order; never infer source failure from silence.

    def poll_snapshots(self):
        if self.network_simulated_down:
            return
        try:
            response = self.http.get(f"{self.cloud_url}/api/v1/edge/snapshot-requests/{self.edge_node_code}")
            if response.status_code == 200:
                for req in response.json().get("objects", []):
                    self.fulfill_snapshot(req)
        except (httpx.HTTPError, ValueError, KeyError):
            return

    def delivery_loop(self, stop):
        while not stop.is_set():
            try:
                self.sync_runtime_config()
                self.poll_snapshots()
                self.flush_offline_buffer()
                self.send_preview()
                self.offline_store.prune_raw()
            except Exception as exc:
                logger.error("Edge delivery/storage failure: %s", type(exc).__name__)
            stop.wait(1)

    def local_status(self):
        return {"node_code": self.edge_node_code, "counts": self.offline_store.counts(), "raw": self.offline_store.raw_state(),
            "binding_count": len(self.bindings), "source": self.offline_store.get_state("source"), "reported_runtime": self.offline_store.get_state("reported_runtime"),
            "latest_alert": self.offline_store.get_state("latest_alert"), "storage_error": self.offline_store.get_state("storage_error"),
            "uplink_attempt_bytes": self.offline_store.get_state("uplink_attempt_bytes", 0),
            "measurement_boundary": "serialized HTTP JSON request body attempts; retries included; excludes headers/TLS/control-plane",
            "preview": "latest-only best effort; attempts included in measured bytes", "network_simulated_down": self.network_simulated_down,
            "simulation_control_plane": "polling remains active in demo/test/development"}


class RedisStreamConsumer:
    """Single active consumer per node; recover every pending entry before new work."""
    # ponytail: one active worker/node; add leases and XAUTOCLAIM before parallel workers.
    def __init__(self, redis_client, processor):
        self.redis, self.processor = redis_client, processor
        self.stream = f"{Config.MQTT_TOPIC_PREFIX}:raw:{processor.edge_node_code}"
        self.group = f"edge:{processor.edge_node_code}"
        self.consumer = "local-worker"
        self._pending_cursor = "0"
        self._next_pending_retry = 0
        import redis
        try:
            self.redis.xgroup_create(self.stream, self.group, id="0", mkstream=True)
        except redis.ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    def consume_once(self, block_ms=1000):
        # Bound/page retained retries; unresolved sessions must never starve new acquisition.
        pending = []
        now = time.monotonic()
        if now >= self._next_pending_retry:
            pending = self.redis.xreadgroup(self.group, self.consumer, {self.stream: self._pending_cursor}, count=100)
            entries = pending[0][1] if pending else []
            self._pending_cursor = entries[-1][0] if len(entries)==100 else "0"
            self._next_pending_retry = now+1
        fresh = self.redis.xreadgroup(self.group, self.consumer, {self.stream: ">"}, count=100,
            block=None if pending and pending[0][1] else block_ms)
        done = 0
        for _, entries in pending+fresh:
            for entry_id, fields in entries:
                try:
                    body = fields.get(b"packet", fields.get("packet", b""))
                    body = body.encode() if isinstance(body, str) else body
                    if self.processor.process_packet(body):
                        self.redis.xack(self.stream, self.group, entry_id)
                        done += 1
                except Exception as exc:
                    logger.error("Broker packet retained: %s", type(exc).__name__)
        return done


def run_edge_worker(mode="edge"):
    from jobs.edge_status import start_status_server
    processor = EdgeNodeProcessor(mode=mode)
    processor.sync_runtime_config(force=True)
    stop = threading.Event()
    delivery = threading.Thread(target=processor.delivery_loop, args=(stop,), daemon=True)
    delivery.start()
    status = start_status_server(processor, Config.EDGE_STATUS_PORT)
    try:
        if Config.STREAM_TRANSPORT.lower() == "mqtt":
            # Compatibility only: current clean-session MQTT QoS0 is NOT durable delivery.
            client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"edge-{Config.EDGE_NODE_ID}")
            client.on_connect = lambda c, u, f, r, p: c.subscribe(f"{Config.MQTT_TOPIC_PREFIX}/raw/#")
            def receive(c, u, msg):
                try:
                    processor.process_packet(msg.payload)
                except Exception as exc:
                    logger.error("MQTT non-durable packet failed: %s", type(exc).__name__)
            client.on_message = receive
            client.connect(Config.MQTT_HOST, Config.MQTT_PORT, keepalive=60)
            client.loop_forever()
        else:
            import redis
            consumer = RedisStreamConsumer(redis.Redis.from_url(Config.REDIS_URI), processor)
            while not stop.is_set():
                consumer.consume_once()
                from application.services.ops_service import worker_heartbeat
                worker_heartbeat("edge")
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        delivery.join(timeout=10)
        status.shutdown()
        status.server_close()
        processor.http.close()
