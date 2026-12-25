"""Isolated measured research runs. No configured clinical database or model activation."""
import csv
import hashlib
import importlib.metadata
import json
import math
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import psutil

ROOT = Path(__file__).resolve().parents[1]
RUN_ROOT = ROOT / "data" / "research" / "benchmark_runs"


def _owned_process(command, **kwargs):
    if sys.platform != "linux":
        raise RuntimeError("linux_parent_death_guard_required")
    # Fresh interpreter avoids unsafe preexec_fn in the API's multithreaded process.
    guard = """import ctypes, os, signal, sys
libc = ctypes.CDLL(None, use_errno=True)
if libc.prctl(1, signal.SIGKILL, 0, 0, 0) != 0:
    sys.exit(125)
if os.getppid() != int(sys.argv[1]):
    sys.exit(125)
os.execvpe(sys.argv[2], sys.argv[2:], os.environ)
"""
    try:
        return subprocess.Popen([sys.executable, "-c", guard, str(os.getpid()), *command], **kwargs)
    except OSError:
        raise RuntimeError("child_spawn_failed") from None


def _failure_code(exc):
    codes = {"source_changed_after_freeze", "private_broker_start_failed", "cloud_start_failed", "edge_start_failed",
             "cloud_http_not_ready", "trial_timeout", "edge_failed", "cloud_failed", "child_spawn_failed",
             "linux_parent_death_guard_required", "model_copy_mismatch", "artifact_io_failed", "experiment_failed"}
    return str(exc) if str(exc) in codes else "trial_timeout" if isinstance(exc, (TimeoutError, subprocess.TimeoutExpired)) else "artifact_io_failed" if isinstance(exc, OSError) else "experiment_failed"


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _write(path, value):
    path = Path(path)
    temporary = path.with_name("." + path.name + ".tmp")
    with temporary.open("w", encoding="utf-8") as output:
        os.chmod(temporary, 0o600)
        json.dump(value, output, indent=2, allow_nan=False)
        output.flush()
        os.fsync(output.fileno())
    os.replace(temporary, path)
    fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _dist(values):
    values = [float(value) for value in values]
    return {"n": len(values), "raw": values, "mean": float(np.mean(values)) if values else None,
        "std": float(np.std(values)) if values else None, "min": min(values) if values else None,
        "max": max(values) if values else None,
        **{f"p{q}": float(np.percentile(values, q)) if values else None for q in (50, 95, 99)}}


def savings(edge, cloud):
    return (1 - edge / cloud) * 100 if cloud else None


def match_episodes(alerts, episodes, tolerance=3):
    """Fixed same-class, same-device, chronological one-to-one interval matching."""
    matched, used = [], set()
    for index, alert in sorted(enumerate(alerts), key=lambda pair: (pair[1]["seconds"], pair[0])):
        for target, episode in enumerate(episodes):
            if (target not in used and alert["beat_class"] == episode["beat_class"]
                    and alert["session_id"] == episode["session_id"]
                    and episode["start"] - tolerance <= alert["seconds"] <= episode["end"] + tolerance):
                matched.append({"alert": index, "episode": target})
                used.add(target)
                break
    matched_alerts = {pair["alert"] for pair in matched}
    return {"matches": matched, "missed_episodes": [i for i in range(len(episodes)) if i not in used],
            "unmatched_alerts": [i for i in range(len(alerts)) if i not in matched_alerts]}


def _isolated_postgres(uri):
    from sqlalchemy.engine import make_url
    url = make_url(uri)
    if (url.drivername not in ("postgresql", "postgresql+psycopg2") or url.host or url.password
            or not re.fullmatch(r"ecg_benchmark_task9_[a-z0-9_]+", url.database or "")
            or not re.fullmatch(r"/tmp/ecg-postgres-test-[A-Za-z0-9_-]+", str(url.query.get("host", "")))
            or set(url.query) - {"host", "port"}):
        raise ValueError("dedicated_local_postgres_required")
    return url


def validate_options(options):
    for key, low, high in (("windows", 1, 120), ("repetitions", 1, 10), ("devices", 1, 10), ("warmup_windows", 1, 5), ("seed", 0, 2**32 - 1), ("start_sample", 0, 600000)):
        if type(options[key]) is not int or not low <= options[key] <= high:
            raise ValueError("benchmark_bounds")
    if not options["smoke"] and options["repetitions"] < 5:
        raise ValueError("minimum_five_repetitions")
    for key, high in (("simulated_wan_rtt_ms", 500), ("outage_seconds", 120), ("outage_after_seconds", 30)):
        if type(options[key]) not in (int, float) or not math.isfinite(options[key]) or not 0 <= options[key] <= high:
            raise ValueError("benchmark_delay_bounds")
    if options["source"] not in ("synthetic", "mitbih") or options["precision"] not in ("INT8", "FP32"):
        raise ValueError("benchmark_source_or_model")
    if options["scenario"] not in ("clean", "noise", "lead_off", "tachycardia") or options["protocol"] not in ("offline_replay_compute_only", "realtime_acquisition"):
        raise ValueError("benchmark_scenario")
    if not re.fullmatch(r"[0-9]{3}", options["record"]):
        raise ValueError("benchmark_record")
    if options["outage_seconds"]:
        if options["protocol"] != "realtime_acquisition":
            raise ValueError("outage_requires_realtime_acquisition")
        if (options["windows"] + options["warmup_windows"]) * 3 < options["outage_after_seconds"] + options["outage_seconds"] + 3:
            raise ValueError("outage_requires_source_through_recovery")
    if options["simulated_wan_rtt_ms"] * options["windows"] * options["devices"] > 180000:
        raise ValueError("benchmark_load_bound")
    if options["windows"] * options["devices"] * options["repetitions"] > 3600:
        raise ValueError("benchmark_storage_bound")
    if any(type(options[key]) is not bool for key in ("preview", "sqi_gate", "smoke")):
        raise ValueError("benchmark_boolean")
    if type(options.get("snapshots", False)) is not bool:
        raise ValueError("benchmark_boolean")
    if options.get("snapshots") and (options["warmup_windows"] < 5 or options["windows"] < 8):
        raise ValueError("snapshot_requires_full_warmup_and_measured_coverage")
    return options


def _input(config, model_path):
    count = (config["windows"] + config["warmup_windows"]) * 1080
    if config["source"] == "mitbih":
        import wfdb
        from application.config import Config
        split = json.loads((model_path.parent / "split_manifest.json").read_text())
        if config["record"] not in split["splits"]["test"]["records"]:
            raise ValueError("heldout_test_record_required")
        prefix = str(Path(Config.MODEL_SOURCE_DIR) / config["record"])
        record = wfdb.rdrecord(prefix, sampfrom=config["start_sample"], sampto=config["start_sample"] + count, channels=[0])
        annotation = wfdb.rdann(prefix, "atr", sampfrom=config["start_sample"], sampto=config["start_sample"] + count)
        if record.fs != 360 or record.units != ["mV"]:
            raise ValueError("input_contract_mismatch")
        samples = record.p_signal[:, 0].astype("<f4")
        truth = {"kind": "beat_annotations_not_event_episodes", "lead": record.sig_name[0],
                 "sample": (annotation.sample - config["start_sample"]).tolist(), "symbol": annotation.symbol}
    else:
        from jobs.wearable_simulator import generate_synthetic_beat
        rng = np.random.default_rng(config["seed"])
        period = .39 if config["scenario"] == "tachycardia" else .83
        beat = generate_synthetic_beat(duration_s=period)
        samples = np.tile(beat, math.ceil(count / len(beat)))[:count].astype("<f4")
        samples += rng.normal(0, .003, count).astype("<f4")
        if config["scenario"] == "noise":
            samples += (1.5 * np.sin(2 * np.pi * 70 * np.arange(count) / 360)).astype("<f4")
        elif config["scenario"] == "lead_off":
            samples = rng.normal(0, .003, count).astype("<f4")
        truth = {"kind": "scheduled_synthetic_scenario", "clinical_episode": "TACHY" if config["scenario"] == "tachycardia" else None,
                 "technical_episode": "POOR_SIGNAL" if config["scenario"] in ("noise", "lead_off") else None,
                 "start_seconds": config["warmup_windows"] * 3, "end_seconds": count / 360,
                 "matching": "one-to-one same class within episode plus/minus 3 seconds; repeated unmatched alerts remain extras"}
    if len(samples) != count or not np.isfinite(samples).all() or np.max(np.abs(samples)) > 100:
        raise ValueError("input_samples_invalid")
    return samples.reshape(-1, 1080), truth


def _events(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines()] if Path(path).exists() else []


def _traffic(rows, warmup_windows, snapshot_phases):
    totals = {phase: {"body_bytes": 0, "attempts": 0, "endpoints": {}}
              for phase in ("measured", "warmup", "unattributed")}
    for row in rows:
        snapshot_id = row.get("snapshot_request_id")
        if row["endpoint"].endswith("/missing"):
            snapshot_id = row["endpoint"].split("/")[-2]
        sequence = row.get("sequence")
        phase = (snapshot_phases.get(snapshot_id, "unattributed") if snapshot_id else
                 "unattributed" if sequence is None else "warmup" if sequence < warmup_windows else "measured")
        row["traffic_phase"] = phase
        item = totals[phase]
        item["body_bytes"] += row["body_bytes"]
        item["attempts"] += 1
        item["endpoints"][row["endpoint"]] = item["endpoints"].get(row["endpoint"], 0) + row["body_bytes"]
    return totals


def render_results(root, summary):
    """Regenerate research figure from recorded observations, no expected values."""
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    figure = Figure(figsize=(8, 3.5), constrained_layout=True)
    FigureCanvasAgg(figure)
    axes = figure.subplots(1, 2)
    names = ("edge", "cloud_only")
    colors = ("#26756b", "#a44f32")
    for index, name in enumerate(names):
        values = summary["modes"][name]["http_body_bytes"]["raw"]
        axes[0].scatter([index] * len(values), values, color=colors[index], alpha=.7)
        timings = summary["modes"][name]["stages_pooled"]["source_packet_ready_to_decision_ms"]["raw"]
        axes[1].scatter([index] * len(timings), timings, color=colors[index], alpha=.7)
    for axis in axes:
        axis.set_xticks([0, 1], ["Edge", "Cloud-only"])
        axis.grid(axis="y", alpha=.2)
    axes[0].set_ylabel("HTTP attempted body bytes / trial")
    axes[1].set_ylabel("Packet ready to decision (ms)")
    figure.suptitle(summary["run_id"] + " (same-host research)", fontsize=10)
    figure.savefig(root / "measured-results.svg")
    os.chmod(root / "measured-results.svg", 0o600)
    edge = summary["modes"]["edge"]
    cloud = summary["modes"]["cloud_only"]
    text = f"""# Observed research results: {summary['run_id']}

Status: {summary['status']}. Protocol: {summary['config']['protocol']}. Every mode has {summary['config']['repetitions']} independent process/store trials.

RQ1: Edge attempted body mean {edge['http_body_bytes']['mean']:.3f} bytes; Cloud-only {cloud['http_body_bytes']['mean']:.3f} bytes, equivalent source duration. Observed savings {summary['savings_pct']:.3f}%. This includes warmup bytes, all failed/retried data POSTs, previews and requested snapshots; excludes headers/TLS/control GETs. Preview={summary['config']['preview']}. No universal bandwidth or speed improvement claimed. Packet-ready timing raw observations and pooled percentiles are in summary; acquisition is included only in realtime source-to-decision values. No browser display measurement.

RQ2: Scenario={summary['config']['scenario']}, SQI gate={summary['config']['sqi_gate']}. Original SQI survives ablation. See per-trial scoring for fixed one-to-one synthetic episode matches, unmatched alerts, technical detections and clinical false alarms/hour. A single run does not establish the paired gate effect; compare identical input hashes across gate runs. MIT-BIH annotation-centered classifier evidence remains Task5; no short-window HRV/AF clinical claim.

RQ3: Outage configured {summary['config']['outage_seconds']} seconds. Failed trials Edge={edge['failed_trials']}, Cloud-only={cloud['failed_trials']}. Each trial retains actual outage transitions, local decisions, broker generation, queue peak, restore-to-arrival timing and event reconciliation. No-outage runs provide no outage evidence. Degraded/failed trials are retained in denominators; no missing event is silently dropped.

Limitations: same-host CPU and clock, simulated WAN delay, local research identities, process resource samples rather than host CPU estimates; research CNN has zero S/F/Q recall. Source snapshots and immutable model/input hashes identify this run. No real patient/provider or application registry activation.
"""
    (root / "interpretation.md").write_text(text)
    os.chmod(root / "interpretation.md", 0o600)


def _child_env(root, config):
    # Explicit isolation before any application import, including dotenv defaults.
    env = os.environ.copy()
    env.update(ENVIRONMENT="test", SQLALCHEMY_DATABASE_URI=config["database_uri"],
        REDIS_URI="unix://" + config["redis_socket"], MQTT_TOPIC_PREFIX="research", EDGE_NODE_ID="research-node",
        EDGE_API_KEY=uuid.uuid4().hex, EDGE_OFFLINE_DB_PATH=str(root / "edge.sqlite3"),
        CLOUD_API_URL=f"http://127.0.0.1:{config['cloud_port']}", ECG_MODEL_PATH=config["model_file"],
        ECG_STORAGE_PATH=str(root / "segments"), NOTIFICATION_MODE="sink", NOTIFICATION_ALLOW_EXTERNAL="false",
        INGEST_REQUESTS_PER_MINUTE="100000", TELEGRAM_BOT_TOKEN="", TELEGRAM_CHAT_ID="", SMTP_HOST="", SMTP_USER="",
        SMTP_PASSWORD="", SMTP_FROM="", GEMINI_API_KEY="",
        REDIS_PASSWORD="", EDGE_STATUS_TOKEN="", DEFAULT_BPM_LOW="50", DEFAULT_BPM_HIGH="120",
        ALERT_COOLDOWN_SECONDS="5", EDGE_RAW_RETENTION_SECONDS="86400", EDGE_RAW_CAPACITY_BYTES="536870912",
        OMP_NUM_THREADS="2", OPENBLAS_NUM_THREADS="2", NO_PROXY="127.0.0.1,localhost")
    return env


def _trial(root, config, samples, repetition, mode):
    resources = []
    try:
        return _run_trial(root, config, samples, repetition, mode, resources)
    except Exception as exc:
        root.mkdir(mode=0o700, exist_ok=True)
        rows, incomplete = {}, []
        for side in ("edge", "cloud"):
            rows[side] = []
            path = root / (side + ".jsonl")
            for line in path.read_text().splitlines() if path.exists() else []:
                try:
                    rows[side].append(json.loads(line))
                except ValueError:
                    incomplete.append(side)
        receipts_path = root / "cloud-receipts.json"
        try:
            receipts = json.loads(receipts_path.read_text()) if receipts_path.exists() else None
        except (OSError, ValueError):
            receipts = None
            incomplete.append("cloud_receipts")
        local_events, persisted, prepared = None, None, None
        local_path = root / "edge.sqlite3"
        if local_path.exists():
            import sqlite3
            try:
                with sqlite3.connect(local_path.as_uri() + "?mode=ro", uri=True) as db:
                    persisted = db.execute("SELECT COUNT(*) FROM packets").fetchone()[0]
                    local_events = [{"event_id": row[0], "state": row[1], "endpoint": row[2]}
                                    for row in db.execute("SELECT event_id,state,endpoint FROM pending_events")]
                    counter = db.execute("SELECT value FROM state WHERE key='uplink_attempt_bytes'").fetchone()
                    prepared = json.loads(counter[0]) if counter else 0
            except sqlite3.Error:
                incomplete.append("local_store")
        expected = {row["event_id"] for row in local_events or [] if not row["endpoint"].endswith("/missing")}
        actual = {row["event_id"] for row in receipts or []}
        decisions = [row for row in rows[mode if mode == "edge" else "cloud"] if row["kind"] == "decision" and row.get("sequence", -1) >= config["warmup_windows"]]
        trial = {"mode": mode, "repetition": repetition, "status": "failed", "error_code": _failure_code(exc),
            "resource_samples": resources, **rows, "incomplete_evidence": sorted(set(incomplete)),
            "receipts": receipts, "local_events": local_events,
            "decision_denominator": {"expected_measured_windows": config["windows"] * config["devices"],
                "observed_decisions": len(decisions), "missing_decisions": config["windows"] * config["devices"] - len(decisions)},
            "reconciliation": {"generated": sum(row["kind"] == "generated" for row in rows["edge"]),
                "planned_source_windows": (config["windows"] + config["warmup_windows"]) * config["devices"],
                "persisted_locally": persisted, "cloud_committed": len(receipts) if receipts is not None else None,
                "prepared_attempt_bytes": prepared,
                "acked": sum(row["state"] == "committed" for row in local_events) if local_events is not None else None,
                "quarantined": sum(row["state"] == "quarantine" for row in local_events) if local_events is not None else None,
                "missing": sorted(expected - actual) if local_events is not None and receipts is not None else None,
                "sender_attempt_bytes": sum(row["body_bytes"] for row in rows["edge"] if row["kind"] == "http_attempt"),
                "server_received_bytes": sum(row["body_bytes"] for row in rows["cloud"] if row["kind"] == "http_received"),
                "complete": False}}
        _write(root / "result.json", trial)
        raise RuntimeError(trial["error_code"]) from None


def _run_trial(root, config, samples, repetition, mode, resources):
    if any(_sha(ROOT / name) != digest for name, digest in config["source_sha256"].items()):
        raise ValueError("source_changed_after_freeze")
    root.mkdir(mode=0o700)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    # Private broker socket path stays within Unix socket length bounds.
    temporary = tempfile.TemporaryDirectory(prefix="ecg-bench-")
    scratch = Path(temporary.name)
    source_epoch = time.time() - len(samples) * 3 - 60
    bindings = [{"session_id": str(uuid.uuid4()), "device_code": f"research-{device}", "source": config["source"],
                 "sample_rate_hz": 360, "started_at": datetime.fromtimestamp(source_epoch, timezone.utc).isoformat()}
                for device in range(config["devices"])]
    trial_config = {**config, "mode": mode, "repetition": repetition, "cloud_port": port,
        "source_epoch": source_epoch, "source_start": datetime.fromtimestamp(source_epoch, timezone.utc).isoformat(),
        "database_uri": f"sqlite:///{scratch / 'cloud.sqlite3'}", "redis_socket": str(scratch / "redis.sock"),
        "input_file": str((root.parent / "input.npy").resolve()), "bindings": bindings,
        "trial_timeout": len(samples) * 3 + 330 if config["protocol"] == "realtime_acquisition" else 120}
    if config.get("postgres_target"):
        from sqlalchemy import create_engine, text
        target = _isolated_postgres(config["postgres_target"])
        schema = "bench_" + uuid.uuid4().hex
        engine = create_engine(target)
        try:
            with engine.begin() as connection:
                connection.execute(text('CREATE SCHEMA "' + schema + '"'))
        finally:
            engine.dispose()
        trial_config["database_uri"] = target.update_query_dict({"options": "-csearch_path=" + schema}).render_as_string(hide_password=False)
        trial_config["research_schema"] = schema
    path = root / "config.json"
    _write(path, trial_config)
    env = _child_env(scratch, trial_config)
    processes, logs = {}, []
    try:
        log = (root / "children.log").open("wb")
        os.chmod(root / "children.log", 0o600)
        logs.append(log)
        processes["broker"] = _owned_process(["redis-server", "--port", "0", "--unixsocket", trial_config["redis_socket"],
            "--unixsocketperm", "700", "--dir", str(scratch), "--save", "", "--appendonly", "yes", "--auto-aof-rewrite-percentage", "0"], stdout=log, stderr=log)
        _write(root / "children.json", {role: {"pid": child.pid} for role, child in processes.items()})
        deadline = time.monotonic() + 10
        while not Path(trial_config["redis_socket"]).exists():
            if time.monotonic() > deadline or processes["broker"].poll() is not None:
                raise RuntimeError("private_broker_start_failed")
            time.sleep(.02)
        for role in ("cloud", "edge"):
            processes[role] = _owned_process([sys.executable, "-m", "jobs.run_benchmark", role, str(path.resolve())],
                cwd=ROOT, env=env, stdout=log, stderr=log)
            _write(root / "children.json", {name: {"pid": child.pid} for name, child in processes.items()})
            deadline = time.monotonic() + 15
            while not (root / (role + ".ready")).exists():
                if time.monotonic() > deadline or processes[role].poll() is not None:
                    raise RuntimeError(role + "_start_failed")
                time.sleep(.02)
        import httpx
        with httpx.Client(timeout=2) as client:
            for _ in range(100):
                try:
                    if client.get(f"http://127.0.0.1:{port}/health").status_code == 200:
                        break
                except httpx.HTTPError:
                    time.sleep(.02)
            else:
                raise RuntimeError("cloud_http_not_ready")
        clock = {"monotonic": time.monotonic(), "utc": datetime.now(timezone.utc).isoformat(),
                 "source_epoch": time.time() if config["protocol"] == "realtime_acquisition" else source_epoch}
        _write(root / "start.json", clock)
        deadline = time.monotonic() + trial_config["trial_timeout"] + 10
        while processes["edge"].poll() is None:
            if processes["cloud"].poll() is not None:
                raise RuntimeError("cloud_failed")
            for role in ("edge", "cloud"):
                try:
                    p = psutil.Process(processes[role].pid)
                    cpu = p.cpu_times()
                    resources.append({"role": role, "pid": p.pid, "monotonic": time.monotonic(), "rss_bytes": p.memory_info().rss,
                                      "cpu_user_seconds": cpu.user, "cpu_system_seconds": cpu.system})
                except psutil.Error:
                    pass
            if time.monotonic() > deadline:
                raise TimeoutError("trial_timeout")
            time.sleep(.1)
        if processes["edge"].returncode:
            raise RuntimeError("edge_failed")
        processes["cloud"].terminate()
        processes["cloud"].wait(timeout=10)
        edge, cloud = _events(root / "edge.jsonl"), _events(root / "cloud.jsonl")
        final = next(row for row in reversed(edge) if row["kind"] == "final")
        receipts = json.loads((root / "cloud-receipts.json").read_text())
        cloud_alerts = json.loads((root / "cloud-alerts.json").read_text())
        expected = {row["event_id"] for row in final["events"] if not row["endpoint"].endswith("/missing")}
        actual = [row["event_id"] for row in receipts]
        attempts = [row for row in edge if row["kind"] == "http_attempt"]
        received = [row for row in cloud if row["kind"] == "http_received"]
        snapshot_phases = {}
        snapshots = json.loads((root / "cloud-snapshots.json").read_text())
        for row in snapshots:
            start = datetime.fromisoformat(row["requested_start_at"])
            start = start.replace(tzinfo=timezone.utc) if start.tzinfo is None else start
            # Snapshot sequence is its own stream: attribute by original requested event time.
            snapshot_phases[row["id"]] = "warmup" if start.timestamp() + 10 < clock["source_epoch"] + config["warmup_windows"] * 3 else "measured"
        traffic = {"sender": _traffic(attempts, config["warmup_windows"], snapshot_phases),
                   "receiver": _traffic(received, config["warmup_windows"], snapshot_phases)}
        reconciliation = {"missing": sorted(expected - set(actual)), "unexpected": sorted(set(actual) - expected),
            "duplicates": [identity for identity, count in Counter(actual).items() if count > 1],
            "generated": final["generated"], "persisted_locally": final["persisted"], "broker_pending": final["broker_pending"],
            "broker_acked": final["broker_acked"], "poison": final["counts"]["poison"],
            "acked": final["counts"]["committed"], "quarantined": final["counts"]["quarantine"], "cloud_committed": len(actual),
            "sender_attempt_bytes": sum(row["body_bytes"] for row in attempts), "server_received_bytes": sum(row["body_bytes"] for row in received),
            "prepared_attempt_bytes": final["prepared_attempt_bytes"], "failed_http_attempts": sum(row["status"] >= 400 for row in received)}
        valid = not reconciliation["missing"] and not reconciliation["duplicates"] and not reconciliation["unexpected"] and final["counts"]["pending"] == 0 and final["counts"]["quarantine"] == 0 and final["counts"]["poison"] == 0 and final["generated"] == final["persisted"] == final["broker_acked"] and final["broker_pending"] == 0
        if config.get("snapshots"):
            valid = valid and len(snapshots) == 2 * config["devices"] and all(row["state"] == "ready" for row in snapshots)
        for record in final["events"]:
            record["warmup"] = record["payload"].get("sequence", -1) < config["warmup_windows"]
        stages = {}
        for role, rows in (("edge", edge), ("cloud", cloud)):
            for stage in ("preprocess", "inference", "decision", "database_commit", "packet_processing"):
                observed = [row for row in rows if row["kind"] == stage and row.get("sequence", -1) >= config["warmup_windows"]]
                if stage == "preprocess":
                    observed = [row for row in observed if row["samples"] == 1080]
                stages[role + "_" + stage + "_ms"] = _dist([(row["monotonic_ns"] - row["start"]["monotonic_ns"]) / 1e6 for row in observed])
        decisions = [row for row in (edge if mode == "edge" else cloud) if row["kind"] == "decision" and row.get("sequence", -1) >= config["warmup_windows"]]
        source_latencies = []
        ready_latencies = []
        generated = {(row["session_id"], row["sequence"]): row for row in edge if row["kind"] == "generated"}
        for row in decisions:
            key = (row["session_id"], row["sequence"])
            if key in generated:
                ready_latencies.append((row["monotonic_ns"] - generated[key]["monotonic_ns"]) / 1e6)
            if config["protocol"] == "realtime_acquisition":
                source_latencies.append((row["monotonic_ns"] / 1e9 - clock["monotonic"] - row["sequence"] * 3) * 1000)
        stages["source_to_decision_ms"] = _dist(source_latencies)
        stages["source_packet_ready_to_decision_ms"] = _dist(ready_latencies)
        decision_denominator = {"expected_measured_windows": config["windows"] * config["devices"],
            "observed_decisions": len(decisions), "no_alert_decisions": sum(row["alert"] is None for row in decisions),
            "missing_decisions": config["windows"] * config["devices"] - len(decisions)}
        resource_summary = {}
        for role in ("edge", "cloud"):
            observed = [row for row in resources if row["role"] == role]
            if len(observed) > 1:
                wall = observed[-1]["monotonic"] - observed[0]["monotonic"]
                cpu = sum(observed[-1][name] - observed[0][name] for name in ("cpu_user_seconds", "cpu_system_seconds"))
                resource_summary[role] = {"sampled_wall_seconds": wall, "cpu_seconds": cpu, "cpu_percent_one_core": cpu / wall * 100,
                                          "rss_peak_bytes": max(row["rss_bytes"] for row in observed), "samples": len(observed)}
        outage_rows = [row for row in cloud if row["kind"] in ("outage_started", "outage_ended")]
        outage = {"transitions": outage_rows, "pending_peak": max((row["pending"] for row in edge if row["kind"] == "queue"), default=0)}
        if len(outage_rows) == 2:
            begin, end = (row["monotonic_ns"] for row in outage_rows)
            outage.update(actual_seconds=(end-begin)/1e9,
                local_decisions_during_outage=[row for row in edge if row["kind"] == "decision" and begin <= row["monotonic_ns"] <= end],
                generated_during_outage=sum(row["kind"] == "generated" and begin <= row["monotonic_ns"] <= end for row in edge),
                arrival_after_restore_seconds=max(0, max((row["monotonic_ns"] for row in received if row["status"] < 300), default=end)-end)/1e9)
        elif config["outage_seconds"]:
            valid = False
        duration = time.monotonic() - clock["monotonic"]
        scoring = {"available": False, "reason": "MIT-BIH beat annotations are not event episodes"}
        if config["source"] == "synthetic":
            emitted = ([row["payload"] for row in final["events"] if row["endpoint"].endswith("/alerts")] if mode == "edge" else cloud_alerts)
            alerts = []
            for row in emitted:
                if row["sequence"] < config["warmup_windows"]:
                    continue
                timestamp = datetime.fromisoformat(row["sampled_at"].replace("Z", "+00:00"))
                if timestamp.tzinfo is None:
                    timestamp = timestamp.replace(tzinfo=timezone.utc)
                alerts.append({"beat_class": row["beat_class"], "session_id": row["session_id"], "seconds": timestamp.timestamp() - clock["source_epoch"]})
            truth_class = {"tachycardia": "TACHY", "noise": "POOR_SIGNAL", "lead_off": "POOR_SIGNAL"}.get(config["scenario"])
            episodes = [{"beat_class": truth_class, "session_id": binding["session_id"], "start": config["warmup_windows"] * 3,
                         "end": len(samples) * 3} for binding in bindings] if truth_class else []
            matching = match_episodes(alerts, episodes)
            clinical_false = sum(alerts[index]["beat_class"] != "POOR_SIGNAL" for index in matching["unmatched_alerts"])
            monitored_hours = config["windows"] * 3 * config["devices"] / 3600
            scoring = {"available": True, "ground_truth": "synthetic schedule; not clinical diagnostic accuracy",
                "observation_boundary": "local emitted alerts" if mode == "edge" else "Cloud committed alerts",
                "alerts": alerts, "episodes": episodes, **matching, "monitored_hours": monitored_hours,
                "clinical_false_alarms_per_hour": clinical_false / monitored_hours,
                "clean_event_sensitivity": len(matching["matches"]) / len(episodes) if config["scenario"] == "tachycardia" else None,
                "technical_detections": sum(row["beat_class"] == "POOR_SIGNAL" for row in alerts),
                "exclusions": "warmup events excluded; no HRV/AF adequacy claim; fixed +/-3s matching, repeated alerts remain unmatched"}
        trial = {"mode": mode, "repetition": repetition, "status": "completed" if valid else "failed", "reconciliation": reconciliation,
            "edge_pid": processes["edge"].pid, "cloud_pid": processes["cloud"].pid, "duration_seconds": duration,
            "edge": edge, "cloud": cloud, "receipts": receipts, "resource_samples": resources,
            "resource_summary": resource_summary, "stages": stages, "outage": outage, "scoring": scoring,
            "traffic": traffic, "decision_denominator": decision_denominator, "snapshots": snapshots}
        _write(root / "result.json", trial)
        return trial
    finally:
        for process in reversed(list(processes.values())):
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill(); process.wait(timeout=5)
        for log in logs:
            log.close()
        temporary.cleanup()


def run_benchmark(windows=5, simulated_wan_rtt_ms=0.0, save_to_db=False, *, repetitions=5, source="synthetic", record="101",
                  scenario="clean", precision="INT8", outage_seconds=0.0, outage_after=0, outage_after_seconds=3,
                  preview=True, sqi_gate=True, run_id=None, output_dir=None, smoke=False, devices=1,
                  protocol="offline_replay_compute_only", warmup_windows=1, seed=42, start_sample=0, database_uri=None, snapshots=False):
    if save_to_db:
        raise ValueError("configured_clinical_db_forbidden")
    if outage_after:
        raise ValueError("use_outage_after_seconds")
    config = validate_options({key: value for key, value in locals().copy().items()
                              if key not in ("save_to_db", "outage_after", "run_id", "output_dir", "database_uri")})
    if database_uri:
        config["postgres_target"] = _isolated_postgres(database_uri).render_as_string(hide_password=False)
    import matplotlib.figure  # Fail before trials if optional research plotting stack is absent.
    from application.services.model_registry_service import verified_run
    model, provenance, metrics = verified_run("mitbih-seed42-cnn12-atomic", precision)
    samples, truth = _input(config, model)
    run_id = run_id or "bench-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:8]
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", run_id):
        raise ValueError("run_id_invalid")
    parent = Path(output_dir or RUN_ROOT).resolve()
    if parent.is_relative_to(ROOT / "static"):
        raise ValueError("private_run_storage_required")
    parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    os.chmod(parent, 0o700)
    root = parent / run_id
    root.mkdir(mode=0o700)
    started = time.monotonic()
    trials, sources = [], {}
    try:
        model_copy = root / "model.onnx"
        shutil.copyfile(model, model_copy)
        os.chmod(model_copy, 0o600)
        if _sha(model_copy) != provenance["artifact_sha256"]:
            raise ValueError("model_copy_mismatch")
        with (root / "input.npy").open("xb") as output:
            os.chmod(root / "input.npy", 0o600)
            np.save(output, samples, allow_pickle=False)
            output.flush()
            os.fsync(output.fileno())
        config.update(model_file=str(model_copy), model_version="mitbih-seed42-cnn12-atomic-" + precision,
            model_sha256=provenance["artifact_sha256"], input_sha256=_sha(root / "input.npy"), model_provenance=provenance)
        for name in ("jobs/run_benchmark.py", "jobs/benchmark_runtime.py", "jobs/edge_worker.py", "jobs/edge_offline_store.py",
                     "application/services/ecg_signal_service.py", "application/services/alert_service.py", "application/services/ecg_ingest_service.py", "application/services/ecg_segment_service.py",
                     "application/services/ecg_inference_service.py", "application/controllers/api_ecg_ingest.py", "application/controllers/api_benchmark.py"):
            copied = root / (name.replace("/", "_") + ".source")
            shutil.copyfile(ROOT / name, copied)
            os.chmod(copied, 0o600)
            sources[name] = _sha(copied)
        config["source_sha256"] = sources
        _write(root / "config.json", config)
        _write(root / "truth.json", truth)
        _write(root / "manifest.json", {"run_id": run_id, "status": "running", "config_sha256": _sha(root / "config.json"),
               "input_sha256": config["input_sha256"], "source_sha256": sources, "model_sha256": config["model_sha256"]})
        for repetition in range(repetitions):
            for mode in (("edge", "cloud_only") if repetition % 2 == 0 else ("cloud_only", "edge")):
                trials.append(_trial(root / f"trial-{repetition}-{mode}", config, samples, repetition, mode))
        modes = {}
        for mode in ("edge", "cloud_only"):
            selected = [trial for trial in trials if trial["mode"] == mode]
            pipeline = [row for trial in selected for row in trial["edge" if mode == "edge" else "cloud"] if row["kind"] == "preprocess"]
            # One preprocessing observation per source window; remove each trial's warmup windows.
            timings = []
            for trial in selected:
                rows = [row for row in trial["edge" if mode == "edge" else "cloud"] if row["kind"] == "preprocess" and row["samples"] == 1080 and row.get("sequence", -1) >= warmup_windows]
                timings.extend((row["monotonic_ns"] - row["start"]["monotonic_ns"]) / 1e6 for row in rows)
            modes[mode] = {"repetitions": len(selected), "preprocessing_ms": _dist(timings),
                "elapsed_ms": _dist([trial["duration_seconds"] * 1000 for trial in selected]),
                "http_body_bytes": _dist([trial["reconciliation"]["sender_attempt_bytes"] for trial in selected]),
                "measured_http_body_bytes": _dist([trial["traffic"]["sender"]["measured"]["body_bytes"] for trial in selected]),
                "warmup_http_body_bytes": _dist([trial["traffic"]["sender"]["warmup"]["body_bytes"] for trial in selected]),
                "unattributed_http_body_bytes": _dist([trial["traffic"]["sender"]["unattributed"]["body_bytes"] for trial in selected]),
                "cloud_committed": sum(trial["reconciliation"]["cloud_committed"] for trial in selected),
                "generated": sum(trial["reconciliation"]["generated"] for trial in selected),
                "failed_trials": sum(trial["status"] != "completed" for trial in selected),
                "warmup_windows_excluded_from_processing_statistics": warmup_windows * devices * repetitions,
                "total_preprocessed_including_warmup": len(pipeline)}
            modes[mode]["stages_pooled"] = {stage: _dist([value for trial in selected for value in trial["stages"][stage]["raw"]]) for stage in selected[0]["stages"]}
            modes[mode]["per_trial_p95"] = {stage: [trial["stages"][stage]["p95"] for trial in selected] for stage in selected[0]["stages"]}
            modes[mode]["scoring"] = [trial["scoring"] for trial in selected]
            modes[mode]["resources"] = [trial["resource_summary"] for trial in selected]
        status = "completed" if all(trial["status"] == "completed" for trial in trials) else "failed"
        summary = {"run_id": run_id, "status": status, "evidence_class": "smoke" if smoke else "measured_research",
            "trial_denominator": {"planned": repetitions * 2, "attempted": len(trials), "completed": sum(trial["status"] == "completed" for trial in trials), "failed": sum(trial["status"] == "failed" for trial in trials), "not_run": repetitions * 2 - len(trials)},
            "config": {key: value for key, value in config.items() if key not in ("model_file", "postgres_target")}, "modes": modes, "trials": trials,
            "savings_pct": savings(modes["edge"]["http_body_bytes"]["mean"], modes["cloud_only"]["http_body_bytes"]["mean"]),
            "measured_savings_pct": savings(modes["edge"]["measured_http_body_bytes"]["mean"], modes["cloud_only"]["measured_http_body_bytes"]["mean"]),
            "measurement_boundary": {"cloud": "actual_application_ingest", "edge": "Task4 durable SQLite and RedisStreamConsumer",
                "network": "actual compact JSON HTTP request bodies including failed attempts, preview, metrics and snapshots; headers/TLS/control GET excluded",
                "warmup": "http_body_bytes/savings_pct include all windows; measured_http_body_bytes/measured_savings_pct exclude warmup by source sequence, snapshots by requested event time; unknown attribution separate; timings exclude warmup, resources/elapsed include whole trial",
                "clock": "same-host monotonic durations; UTC uses shared host clock, no independently measured clock uncertainty",
                "acquisition": protocol, "database": "explicit dedicated PostgreSQL, unique retained research schema per trial" if database_uri else "disposable private SQLite, not PostgreSQL", "display": "not measured",
                "resource": "child PID cumulative user+system CPU seconds and RSS, sampled every 100ms; one CPU-second per CPU core-second; host CPU not used",
                "WAN": "loopback with explicitly simulated per-direction delay and HTTP503 uplink blockade",
                "prepared_counter_limit": "Task4 prepare-before-send may overcount across process crash; actual request hooks and server receives separate"},
            "hardware": {"platform": platform.platform(), "machine": platform.machine(), "cpu_count": os.cpu_count(),
                         "ram_bytes": psutil.virtual_memory().total, "onnx_threads": {"intra": 2, "inter": 1},
                         "versions": {package: importlib.metadata.version(package) for package in ("numpy", "scipy", "onnxruntime", "fastapi", "httpx", "psutil")}},
            "resource_samples": [row for trial in trials for row in trial["resource_samples"]],
            "limits": ["same-host CPU, not Raspberry Pi or real WAN", "no browser latency", "research model has zero S/F/Q recall", "short windows do not clinically validate HRV or AF"]}
        _write(root / "raw-observations.json", {"trials": trials})
        _write(root / "summary.json", summary)
        render_results(root, summary)
        with (root / "observations.csv").open("w", newline="", encoding="utf-8") as output:
            os.chmod(root / "observations.csv", 0o600)
            writer = csv.writer(output)
            writer.writerow(["mode", "repetition", "status", "duration_seconds", "attempt_bytes", "received_bytes", "committed", "missing", "measured_attempt_bytes", "warmup_attempt_bytes", "unattributed_attempt_bytes"])
            for trial in trials:
                rec = trial["reconciliation"]
                writer.writerow([trial["mode"], trial["repetition"], trial["status"], trial["duration_seconds"], rec["sender_attempt_bytes"], rec["server_received_bytes"], rec["cloud_committed"], len(rec["missing"]),
                                 *[trial["traffic"]["sender"][phase]["body_bytes"] for phase in ("measured", "warmup", "unattributed")]])
        _write(root / "manifest.json", {"run_id": run_id, "status": status, "elapsed_seconds": time.monotonic() - started,
            "config_sha256": _sha(root / "config.json"), "trial_denominator": summary["trial_denominator"],
            "input_sha256": config["input_sha256"], "model_sha256": config["model_sha256"], "source_sha256": sources,
            "files": {str(path.relative_to(root)): _sha(path) for path in root.rglob("*") if path.is_file() and path.name != "manifest.json"}})
        return summary
    except Exception as exc:
        trials = [json.loads(path.read_text()) for path in sorted(root.glob("trial-*/result.json"))]
        denominator = {"planned": repetitions * 2, "attempted": len(trials),
            "completed": sum(trial["status"] == "completed" for trial in trials),
            "failed": sum(trial["status"] == "failed" for trial in trials), "not_run": repetitions * 2 - len(trials)}
        failure = {"run_id": run_id, "status": "failed", "error_code": _failure_code(exc),
            "trial_denominator": denominator, "config": {key: value for key, value in config.items() if key not in ("model_file", "postgres_target")}}
        _write(root / "raw-observations.json", {"trials": trials})
        _write(root / "summary.json", {**failure, "trials": trials})
        _write(root / "manifest.json", {**failure, "elapsed_seconds": time.monotonic() - started,
            "config_sha256": _sha(root / "config.json") if (root / "config.json").exists() else None,
            "input_sha256": config.get("input_sha256"), "model_sha256": config.get("model_sha256"), "source_sha256": sources,
            "files": {str(path.relative_to(root)): _sha(path) for path in root.rglob("*") if path.is_file() and path.name != "manifest.json"}})
        raise RuntimeError(failure["error_code"]) from None


if __name__ == "__main__":
    os.umask(0o077)
    from jobs import benchmark_runtime
    if len(sys.argv) != 3 or sys.argv[1] not in ("cloud", "edge"):
        raise SystemExit("internal child entrypoint: cloud|edge config.json")
    getattr(benchmark_runtime, sys.argv[1])(sys.argv[2])
