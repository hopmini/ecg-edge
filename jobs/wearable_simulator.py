"""Giả lập thiết bị đeo ECG (hỗ trợ đa bệnh nhân, MIT-BIH thật & tiêm sự cố demo từ Dashboard)."""

import json
import logging
import math
import os
import hashlib
import uuid
import threading
import time
from typing import Dict, Iterator, List, Optional

import numpy as np
import httpx
import paho.mqtt.client as mqtt

from application.config import BASE_DIR, Config
from jobs.edge_offline_store import EdgeOfflineStore, encoded, iso, timestamp

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("jobs.wearable_sim")


def generate_synthetic_beat(fs: int = 360, beat_type: str = "N", duration_s: float = 0.82) -> np.ndarray:
    """Sinh 1 nhịp tim P-QRS-T thực tế (hoặc PVC rộng đảo pha khi beat_type='V')."""
    n = max(60, int(fs * duration_s))
    t = np.linspace(0.0, duration_s, n, endpoint=False)
    sig = np.zeros(n, dtype=np.float32)

    if beat_type == "V":
        sig += -1.35 * np.exp(-0.5 * ((t - 0.30) / 0.045) ** 2)
        sig += 0.55 * np.exp(-0.5 * ((t - 0.45) / 0.065) ** 2)
    else:
        sig += 0.14 * np.exp(-0.5 * ((t - 0.16) / 0.025) ** 2)
        sig += -0.12 * np.exp(-0.5 * ((t - 0.27) / 0.009) ** 2)
        sig += 1.15 * np.exp(-0.5 * ((t - 0.30) / 0.011) ** 2)
        sig += -0.25 * np.exp(-0.5 * ((t - 0.33) / 0.010) ** 2)
        sig += 0.28 * np.exp(-0.5 * ((t - 0.50) / 0.045) ** 2)
    return sig


def _generate_injected_chunk(event_type: str, fs: int = 360, sample_offset: int = 0) -> List[float]:
    if event_type == "lead_off":
        return np.random.default_rng(sample_offset).normal(0, .003, fs).round(5).tolist()
    duration = {"tachycardia": .39, "bradycardia": 1.45}.get(event_type, .55)
    beat = generate_synthetic_beat(fs=fs, beat_type="V" if event_type == "pvc" else "N", duration_s=duration)
    # Preserve beat phase across one-second packets, including beats longer than a packet.
    chunk = beat[(np.arange(fs) + sample_offset) % len(beat)]
    return chunk.round(5).tolist()


def synthetic_ecg_stream(fs: int = 360, scenario: str = "mixed") -> Iterator[List[float]]:
    sample_idx = 0
    beat_counter = 0
    buf: List[float] = []

    while True:
        beat_counter += 1
        if scenario == "normal":
            beat_type, dur = "N", 0.83
        elif scenario == "arrhythmia":
            beat_type = "V" if beat_counter % 3 == 0 else "N"
            dur = 0.58 if beat_counter % 3 == 0 else 0.78
        else:
            if beat_counter % 8 == 0:
                beat_type, dur = "V", 0.62
            elif beat_counter % 15 in (12, 13, 14):
                beat_type, dur = "N", 0.43
            else:
                beat_type, dur = "N", 0.82

        beat = generate_synthetic_beat(fs=fs, beat_type=beat_type, duration_s=dur)
        t_arr = (sample_idx + np.arange(len(beat))) / float(fs)
        sample_idx += len(beat)

        baseline = 0.12 * np.sin(2.0 * math.pi * 0.25 * t_arr)
        powerline = 0.06 * np.sin(2.0 * math.pi * 50.0 * t_arr)
        noise = np.random.normal(0.0, 0.02, size=len(beat))
        noisy = (beat + baseline + powerline + noise).astype(np.float32)

        buf.extend(round(float(x), 5) for x in noisy)
        while len(buf) >= fs:
            chunk = buf[:fs]
            buf = buf[fs:]
            yield chunk


def mitbih_ecg_stream(record: str = "100", fs: int = 360, offset: int = 0) -> Iterator[List[float]]:
    import wfdb

    data_dir = os.path.join(BASE_DIR, "data", "mitbih")
    if not record.isdigit() or len(record)>8:
        raise ValueError("Invalid MIT-BIH record")
    local_prefix = os.path.join(data_dir, record)

    if not os.path.exists(local_prefix + ".dat") or not os.path.exists(local_prefix + ".hea"):
        raise FileNotFoundError("Requested MIT-BIH record absent from local cache")

    rec = wfdb.rdrecord(local_prefix)
    if rec.fs != fs:
        raise ValueError("MIT-BIH sample rate differs from session")
    signal = rec.p_signal[:, 0].astype(np.float32)
    total = len(signal)
    idx = (offset*fs) % (total//fs*fs)
    while True:
        end = idx + fs
        if end > total:
            idx = 0
            end = fs
        yield [round(float(x), 5) for x in signal[idx:end]]
        idx = end


def effective_demo(cfg, device_code, session_id, source, now=None):
    if Config.ENVIRONMENT not in ("demo", "test", "development") or source != "synthetic":
        return None
    now = time.time() if now is None else now
    for command in cfg.get("demo_commands", []):
        if command.get("device_code") == device_code and command.get("session_id") == session_id:
            if now < timestamp(command["start_at"]):
                return None
            return {**command, "status": "expired" if now >= timestamp(command["end_at"]) else command["status"]}
    return None


def flush_demo_report(store, http):
    report = store.get_state("demo_pending_report")
    if report:
        try:
            response = http.post(f"{Config.CLOUD_API_URL.rstrip('/')}/api/v1/ops/edge/{Config.EDGE_NODE_ID}/demo-report", json=report)
            if response.status_code == 200 or response.status_code == 409:
                store.set_state("demo_pending_report", None)
        except httpx.HTTPError:
            pass


def record_demo_report(store, command, sequence, state):
    identity = [command["request_id"], command["generation"], state]
    if store.get_state("demo_report_identity") != identity:
        report = {key: command[key] for key in ("request_id", "generation", "session_id", "event_type")}
        store.set_state("demo_pending_report", {**report, "status": state, "source": "synthetic", "sample_sequence": sequence})
        store.set_state("demo_report_identity", identity)


def _run_single_device_loop(
    device_code: str,
    scenario: str,
    mitbih_record: str,
    speed_factor: float,
    stop_event: threading.Event,
    start_battery: float = 96.0,
):
    fs = Config.ECG_SAMPLE_RATE
    if fs != 360:
        raise ValueError("Session-bound simulator requires 360Hz")
    if not math.isfinite(speed_factor) or speed_factor<=0:
        raise ValueError("Replay speed must be finite and positive")
    speed_factor = min(speed_factor, 20.0)
    source = "mitbih" if scenario == "mitbih" else "synthetic"
    run_epoch = uuid.uuid4().hex
    record_chunks = None
    if source == "mitbih":
        if not mitbih_record.isdigit() or len(mitbih_record)>8:
            raise ValueError("Invalid MIT-BIH record")
        import wfdb
        record_chunks = wfdb.rdheader(os.path.join(BASE_DIR, "data", "mitbih", mitbih_record)).sig_len//fs
        if record_chunks<1:
            raise ValueError("MIT-BIH record contains no complete source packet")
    topic = f"{Config.MQTT_TOPIC_PREFIX}/raw/{device_code}"
    transport = Config.STREAM_TRANSPORT.lower()

    mqtt_client = None
    redis_client = None
    if transport == "mqtt":
        mqtt_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"sim-{device_code}")
        mqtt_client.connect(Config.MQTT_HOST, Config.MQTT_PORT, keepalive=60)
        mqtt_client.loop_start()
    else:
        import redis

        redis_client = redis.StrictRedis.from_url(Config.REDIS_URI, decode_responses=True)
        redis_client.ping()

    logger.info("Device %s started [%s] scenario=%s -> %s", device_code, transport, scenario, topic)

    # Separate per-device local producer journal. No ingest key in persisted state.
    suffix = hashlib.sha256(device_code.encode()).hexdigest()[:16]
    store = EdgeOfflineStore(f"{Config.WEARABLE_STATE_DB_PATH}.{suffix}")
    http = httpx.Client(timeout=4, headers={"X-Edge-API-Key": Config.EDGE_API_KEY})
    state = store.get_state("producer", {})
    cfg = store.get_state("config", {})
    last_sync = 0
    current_session, stream, normal_stream = None, None, None
    battery = start_battery
    sleep_sec = 1.0/speed_factor

    try:
        while not stop_event.is_set():
            from application.services.ops_service import worker_heartbeat
            worker_heartbeat("simulator-" + device_code)
            flush_demo_report(store, http)
            if time.monotonic()-last_sync >= 5:
                last_sync = time.monotonic()
                try:
                    response = http.get(f"{Config.CLOUD_API_URL.rstrip('/')}/api/v1/edge/config/{Config.EDGE_NODE_ID}")
                    if response.status_code == 200 and response.json().get("node_code") == Config.EDGE_NODE_ID:
                        cfg = response.json()
                        store.set_state("config", cfg)
                except (httpx.HTTPError, ValueError):
                    pass
            pending = state.get("pending")
            if not pending:
                bound = next((b for b in cfg.get("session_bindings", []) if b.get("device_code") == device_code and b.get("source") == source and b.get("sample_rate_hz") == 360), None)
                if not bound:
                    stop_event.wait(1)
                    continue
                session = bound["session_id"]
                if state.get("session_id") != session:
                    origin = timestamp(bound["started_at"]) if speed_factor>1 else max(time.time(), timestamp(bound["started_at"]))
                    state = {"session_id": session, "sequence": 0, "next_sample_at": iso(origin)}
                if current_session != session:
                    current_session = session
                    stream = mitbih_ecg_stream(record=mitbih_record, fs=fs, offset=state["sequence"]) if source == "mitbih" else synthetic_ecg_stream(fs=fs, scenario=scenario)
                    normal_stream = synthetic_ecg_stream(fs=fs, scenario="normal")
                # Accelerated replay preserves source clock; never relabel samples at receipt time.
                if timestamp(state["next_sample_at"])+1 > time.time()+295:
                    stop_event.wait(1)
                    continue
                chunk = next(stream)  # Missing requested MIT-BIH fails clearly, never synthetic fallback.
                command = effective_demo(cfg, device_code, session, source)
                reported_scenario, packet_battery = scenario, battery
                if command:
                    active = command["status"] not in ("expired", "failed")
                    reported_scenario = command["event_type"] if active else "normal"
                    chunk = next(normal_stream)
                    if active and reported_scenario == "disconnect":
                        record_demo_report(store, command, state["sequence"], "applied")
                        # Advance source clock without emitting; reconnect cannot fill fictitious samples.
                        state["sequence"] += 1
                        state["next_sample_at"] = iso(timestamp(state["next_sample_at"]) + 1)
                        store.set_state("producer", state)
                        stop_event.wait(sleep_sec)
                        continue
                    if active and reported_scenario in ("pvc", "tachycardia", "bradycardia", "lead_off"):
                        chunk = _generate_injected_chunk(reported_scenario, fs, state["sequence"] * fs)
                    elif active and reported_scenario == "noise":
                        chunk = [float(value) for value in np.asarray(chunk) + np.random.default_rng(state["sequence"]).normal(0, command["noise_level"], fs)]
                    elif active and reported_scenario == "battery":
                        packet_battery = command["battery_level"]
                    record_demo_report(store, command, state["sequence"], "applied" if active else "expired")
                sequence = state["sequence"]
                pending = {"schema_version": 1, "packet_id": hashlib.sha256(f"{Config.EDGE_NODE_ID}:{session}:{sequence}".encode()).hexdigest(),
                    "device_code": device_code, "edge_node_code": Config.EDGE_NODE_ID, "session_id": session, "sequence": sequence,
                    "sample_rate_hz": fs, "unit": "mV", "source": source, "sampled_at": state["next_sample_at"],
                    "battery_level": packet_battery, "samples": chunk,
                    "metadata": {"source_record": mitbih_record if source == "mitbih" else "synthetic", "source_version": "local-cache" if source == "mitbih" else "synthetic_v1", "scenario": reported_scenario,
                        **({"demo_request_id": command["request_id"]} if command else {}),
                        "source_epoch": f"{run_epoch}:{sequence//record_chunks if record_chunks else 0}",
                        "accelerated_replay": speed_factor>1, "speed_factor": speed_factor}}
                state["pending"] = pending
                store.set_state("producer", state)  # Stable bytes/clock/identity before broker write.
            wire = encoded(pending)
            try:
                if mqtt_client is not None:
                    mqtt_client.publish(topic, wire, qos=0)  # Compatibility ceiling: clean-session QoS0.
                else:
                    redis_client.xadd(f"{Config.MQTT_TOPIC_PREFIX}:raw:{Config.EDGE_NODE_ID}", {"packet": wire})
            except Exception:
                stop_event.wait(1)
                continue  # Pending journal survives publish timeout/restart; duplicate has same ID.
            state = {"session_id": pending["session_id"], "sequence": pending["sequence"]+1,
                "next_sample_at": iso(timestamp(pending["sampled_at"])+len(pending["samples"])/fs)}
            store.set_state("producer", state)
            battery = max(12.0, round(battery - 0.008, 2))
            stop_event.wait(sleep_sec if speed_factor > 1 else max(0, timestamp(state["next_sample_at"])-time.time()))
    finally:
        http.close()
        if mqtt_client is not None:
            mqtt_client.loop_stop()
            mqtt_client.disconnect()


def run_wearable_simulator(
    device_code: str = "WEAR-ECG-01",
    scenario: str = "mixed",
    mitbih_record: str = "100",
    speed_factor: float = 1.0,
    multi: bool = False,
):
    stop_event = threading.Event()

    if not multi:
        try:
            _run_single_device_loop(device_code, scenario, mitbih_record, speed_factor, stop_event)
        except KeyboardInterrupt:
            stop_event.set()
        return

    # Chạy đồng thời 3 thiết bị đeo cho 3 bệnh nhân demo
    fleet = [
        ("WEAR-ECG-01", "mixed", "100", 95.0),
        ("WEAR-ECG-02", "arrhythmia", "119", 82.0),
        ("WEAR-ECG-03", "normal", "101", 91.0),
    ]
    threads = []
    for dev, sc, rec, bat in fleet:
        t = threading.Thread(
            target=_run_single_device_loop,
            args=(dev, sc, rec, speed_factor, stop_event, bat),
            daemon=True,
        )
        t.start()
        threads.append(t)

    logger.info("Multi-wearable simulator running %d devices concurrently (Ctrl+C to stop).", len(threads))
    try:
        while True:
            if not all(t.is_alive() for t in threads):
                stop_event.set()
                raise RuntimeError("Simulator device thread stopped")
            from application.services.ops_service import worker_heartbeat
            worker_heartbeat("simulator")
            time.sleep(1.0)
    except KeyboardInterrupt:
        stop_event.set()
        for t in threads:
            t.join(timeout=2.0)
