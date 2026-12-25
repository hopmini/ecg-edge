"""Wearer-disjoint MIT-BIH research. No database registration or active model changes."""

import hashlib
import json
import os
from pathlib import Path
import platform
import random
import re
import threading
import time
from datetime import datetime, timezone
from importlib.metadata import version

import numpy as np

from application.services.ecg_signal_service import BEAT_WINDOW_SIZE, preprocess_ecg, segment_beats

BASE_DIR = Path(__file__).resolve().parents[1]
CLASS_NAMES = ["N", "S", "V", "F", "Q"]
MITBIH_TO_AAMI = {**dict.fromkeys(["N", "L", "R", "e", "j"], 0),
    **dict.fromkeys(["A", "a", "J", "S"], 1), **dict.fromkeys(["V", "E"], 2),
    "F": 3, "/": 4, "f": 4, "Q": 4}
PACED_RECORDS = {"102", "104", "107", "217"}
WINDOW_SAMPLES = 1080


def sha256_file(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def json_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def write_json(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    temporary.replace(path)


def atomic_npz(path, **arrays):
    path = Path(path)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("wb") as stream:
        np.savez_compressed(stream, **arrays)
    temporary.replace(path)


def support(labels):
    return dict(zip(CLASS_NAMES, np.bincount(labels, minlength=5).astype(int).tolist()))


def verify_sources(dataset_dir, records=None):
    dataset_dir = Path(dataset_dir)
    manifest_path = dataset_dir / "dataset_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    if manifest.get("version") != "1.0.0" or not isinstance(manifest.get("records"), list):
        raise ValueError("Expected MIT-BIH 1.0.0 source manifest")
    rows = manifest["records"]
    names = [row.get("record") for row in rows]
    if any(not isinstance(name, str) or not re.fullmatch(r"\d{3}", name) for name in names) or len(set(names)) != len(names):
        raise ValueError("Invalid or duplicate source record")
    requested = sorted(records if records is not None else names)
    if not requested or len(set(requested)) != len(requested) or any(name not in names for name in requested):
        raise ValueError("Requested record is absent, duplicated or invalid")
    selected = [row for row in rows if row["record"] in requested]
    for row in selected:
        name = row["record"]
        expected_group = "201_202" if name in ("201", "202") else name
        if row.get("patient_group") != expected_group or row.get("paced_record") != (name in PACED_RECORDS):
            raise ValueError(f"Invalid patient/pace policy for {name}")
        for ext in ("hea", "dat", "atr"):
            expected = row.get("sha256", {}).get(ext, "")
            path = dataset_dir / f"{name}.{ext}"
            if not re.fullmatch(r"[0-9a-f]{64}", expected) or sha256_file(path) != expected:
                raise ValueError(f"Source checksum mismatch: {name}.{ext}")
    return selected, sha256_file(manifest_path)


def extract_windows(signal, peaks, symbols):
    """Runtime finite-window filtering/normalization, with reference annotation peaks."""
    signal = np.asarray(signal, dtype=np.float32)
    peaks = np.asarray(peaks, dtype=np.int64)
    if signal.ndim != 1 or not np.isfinite(signal).all() or len(peaks) != len(symbols):
        raise ValueError("Invalid ECG signal/annotation shapes or nonfinite source")
    if np.any(np.diff(peaks) < 0) or np.any(peaks < 0) or np.any(peaks >= len(signal)):
        raise ValueError("Annotations must be ordered and inside signal")
    mapped = np.array([symbol in MITBIH_TO_AAMI for symbol in symbols], dtype=bool)
    complete_end = len(signal) // WINDOW_SAMPLES * WINDOW_SAMPLES
    stats = {"raw_support": support([MITBIH_TO_AAMI[s] for s in symbols if s in MITBIH_TO_AAMI]),
        "unmapped_annotations": int((~mapped).sum()), "boundary_excluded": 0,
        "tail_excluded": int(np.sum(mapped & (peaks >= complete_end))),
        "tail_samples_excluded": int(len(signal) - complete_end), "complete_windows": complete_end // WINDOW_SAMPLES}
    beats, positions, starts = [], [], []
    for start in range(0, complete_end, WINDOW_SAMPLES):
        left, right = np.searchsorted(peaks, [start, start + WINDOW_SAMPLES])
        selected = [int(p) - start for p, symbol in zip(peaks[left:right], symbols[left:right]) if symbol in MITBIH_TO_AAMI]
        filtered = preprocess_ecg(signal[start:start + WINDOW_SAMPLES].tolist(), fs=360)
        segments, valid = segment_beats(filtered, selected)
        beats.extend(segments)
        positions.extend([p + start for p in valid])
        starts.extend([start] * len(valid))
        stats["boundary_excluded"] += len(selected) - len(valid)
    return beats, positions, starts, stats


def lock_split(path, records, groups, labels, *, seed, input_hash):
    """Allocate groups once using labels, before fitting, independent of model performance."""
    from sklearn.model_selection import StratifiedGroupKFold

    records, groups, labels = map(np.asarray, (records, groups, labels))
    if not (len(records) == len(groups) == len(labels)) or not len(labels):
        raise ValueError("Invalid split inputs")
    unique_groups = sorted(set(groups.tolist()))
    if len(unique_groups) < 3:
        raise ValueError("Need at least three independent patient groups")
    for record in set(records.tolist()):
        expected = "201_202" if record in ("201", "202") else record
        if set(groups[records == record].tolist()) != {expected}:
            raise ValueError(f"Wearer grouping mismatch: {record}; 201/202 must share one group")
    path = Path(path)
    if path.exists():
        split = json.loads(path.read_text())
        if split.get("input_sha256") != input_hash or split.get("seed") != seed:
            raise ValueError("Locked split input hash/seed mismatch")
        if split.get("content_sha256") != json_hash({key: value for key, value in split.items() if key != "content_sha256"}):
            raise ValueError("Locked split content checksum mismatch")
    else:
        n_folds = min(7, len(unique_groups))
        folds = list(StratifiedGroupKFold(n_splits=n_folds, shuffle=True, random_state=seed).split(records, labels, groups))
        test, validation = folds[0][1], folds[1][1]
        train = np.flatnonzero(~np.isin(groups, np.r_[groups[test], groups[validation]]))
        split = {"schema_version": 1, "seed": seed, "input_sha256": input_hash,
            "method": f"StratifiedGroupKFold(n_splits={n_folds},shuffle=True,random_state={seed}); fold0=test,fold1=validation,rest=train",
            "labels": CLASS_NAMES, "splits": {}}
        for name, indices in (("train", train), ("validation", validation), ("test", test)):
            split["splits"][name] = {"groups": sorted(set(groups[indices].tolist())),
                "records": sorted(set(records[indices].tolist())), "samples": len(indices),
                "support": support(labels[indices]), "beat_ratio": len(indices) / len(labels),
                "group_ratio": len(set(groups[indices].tolist())) / len(unique_groups)}
        split["content_sha256"] = json_hash(split)
    if split.get("labels") != CLASS_NAMES or set(split.get("splits", {})) != {"train", "validation", "test"}:
        raise ValueError("Invalid split labels/partitions")
    seen_groups, seen_records = set(), set()
    for part in split["splits"].values():
        part_groups, part_records = part.get("groups", []), part.get("records", [])
        indices = np.flatnonzero(np.isin(records, part_records))
        if (not len(indices) or len(set(part_groups)) != len(part_groups)
                or len(set(part_records)) != len(part_records) or seen_groups.intersection(part_groups)
                or seen_records.intersection(part_records) or set(groups[indices].tolist()) != set(part_groups)
                or set(records[indices].tolist()) != set(part_records)
                or part.get("samples") != len(indices) or part.get("support") != support(labels[indices])):
            raise ValueError("Invalid split coverage, overlap, groups or class support")
        seen_groups.update(part_groups)
        seen_records.update(part_records)
    if seen_records != set(records.tolist()) or seen_groups != set(unique_groups):
        raise ValueError("Split must cover all requested records/groups exactly")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
        try:
            with temporary.open("x") as stream:
                json.dump(split, stream, indent=2)
                stream.write("\n")
            os.link(temporary, path)  # Atomic, exclusive publication; never replace a locked split.
        finally:
            temporary.unlink(missing_ok=True)
    return split


def prepare_data(dataset_dir, run_dir, split_path, records, seed):
    import wfdb

    rows, source_hash = verify_sources(dataset_dir, records)
    eligible = [row for row in rows if not row["paced_record"]]
    if len({row["patient_group"] for row in eligible}) < 3:
        raise ValueError("Need at least three independent nonpaced patient groups")
    beats, labels = [], []
    metadata = {key: [] for key in ("record", "group", "sample", "window_start")}
    extraction = {}
    for row in eligible:
        name = row["record"]
        prefix = str(Path(dataset_dir) / name)
        record = wfdb.rdrecord(prefix, channels=[0])
        annotations = wfdb.read_annotations(prefix + ".atr")
        if record.fs != 360 or record.sig_len != row["sample_count"] or record.p_signal.shape != (row["sample_count"], 1):
            raise ValueError(f"Unexpected source signal metadata: {name}")
        segments, positions, starts, stats = extract_windows(record.p_signal[:, 0], annotations.sample, annotations.symbol)
        if not segments:
            raise ValueError(f"No usable beats: {name}")
        by_position = dict(zip(annotations.sample, annotations.symbol))
        record_labels = [MITBIH_TO_AAMI[by_position[p]] for p in positions]
        beats.extend(segments)
        labels.extend(record_labels)
        metadata["record"].extend([name] * len(segments))
        metadata["group"].extend([row["patient_group"]] * len(segments))
        metadata["sample"].extend(positions)
        metadata["window_start"].extend(starts)
        extraction[name] = {**stats, "processed_support": support(record_labels), "lead_index": 0,
            "lead_name": record.sig_name[0], "unit": record.units[0], "patient_group": row["patient_group"]}
    x, y = np.asarray(beats, dtype=np.float32), np.asarray(labels, dtype=np.int64)
    meta = {key: np.asarray(values) for key, values in metadata.items()}
    preprocessing = {"sample_rate_hz": 360, "window_samples": WINDOW_SAMPLES,
        "filter": "runtime preprocess_ecg: mean removal, order3 bandpass0.5-40Hz,notch50Hz Q30,filtfilt",
        "beat_samples": BEAT_WINDOW_SIZE, "pre_r_samples": 62, "post_r_samples": 124,
        "normalization": "runtime segment_beats per-beat minmax; constant span<=1e-6 becomes zeros",
        "peak_source": "MIT-BIH reference annotations; not detected peaks; SQI not applied",
        "window_boundary_policy": "drop beats crossing nonoverlapping1080sample boundaries; discard incomplete tail",
        "look_ahead": "noncausal filtfilt over3s acquisition window; beat needs124samples post-R (344.44ms); not zero-delay streaming",
        "helper_sha256": sha256_file(BASE_DIR / "application/services/ecg_signal_service.py")}
    input_identity = {"source_manifest_sha256": source_hash, "records": rows,
        "preprocessing": preprocessing, "class_mapping": MITBIH_TO_AAMI,
        "processed_support": support(y), "extraction": extraction,
        "x_sha256": hashlib.sha256(x.tobytes()).hexdigest(), "y_sha256": hashlib.sha256(y.tobytes()).hexdigest()}
    input_hash = json_hash(input_identity)
    split = lock_split(split_path, meta["record"], meta["group"], y, seed=seed, input_hash=input_hash)
    write_json(run_dir / "split_manifest.json", split)
    write_json(run_dir / "data_manifest.json", {**input_identity, "input_sha256": input_hash,
        "source": "https://physionet.org/content/mitdb/1.0.0/", "license": "Open Data Commons Attribution License v1.0",
        "exclusions": [{"record": row["record"], "reason": "paced record excluded from main experiment"} for row in rows if row["paced_record"]]})
    atomic_npz(run_dir / "processed_beats.npz", x=x, y=y, **meta)
    indices = {name: np.flatnonzero(np.isin(meta["record"], part["records"])) for name, part in split["splits"].items()}
    return x, y, meta, indices, split


def classification_metrics(y_true, y_pred):
    from sklearn.metrics import confusion_matrix

    matrix = confusion_matrix(y_true, y_pred, labels=np.arange(5))
    per_class, included, scores = {}, [], []
    for index, name in enumerate(CLASS_NAMES):
        count = int(matrix[index].sum())
        if not count:
            per_class[name] = {"support": 0, "precision": None, "recall": None, "f1": None}
            continue
        precision = float(matrix[index, index] / max(1, matrix[:, index].sum()))
        recall = float(matrix[index, index] / count)
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[name] = {"support": count, "precision": precision, "recall": recall, "f1": f1}
        included.append(name)
        scores.append((f1, count))
    return {"samples": int(len(y_true)), "accuracy": float(np.trace(matrix) / len(y_true)),
        "macro_f1": float(np.mean([score for score, _ in scores])), "macro_f1_labels": included,
        "weighted_f1": sum(score * count for score, count in scores) / len(y_true),
        "per_class": per_class, "confusion_matrix": matrix.tolist(), "label_order": CLASS_NAMES}


def make_session(path, threads):
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = threads
    options.inter_op_num_threads = 1
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    return ort.InferenceSession(str(path), sess_options=options, providers=["CPUExecutionProvider"])


def onnx_probabilities(session, x):
    outputs = []
    for start in range(0, len(x), 256):
        batch = x[start:start + 256, None, :].astype(np.float32)
        logits = session.run(None, {session.get_inputs()[0].name: batch})[0]
        if logits.shape != (len(batch), 5) or not np.isfinite(logits).all():
            raise ValueError("ONNX logits must be finite [batch,5]")
        exp = np.exp(logits - np.max(logits, axis=1, keepdims=True))
        outputs.append(exp / exp.sum(axis=1, keepdims=True))
    return np.concatenate(outputs)


def measure_latency(session, x):
    result = {"scope": "inference-only session.run, input preallocated; excludes preprocess/acquisition/network/SQI",
        "warmup_calls": 20, "repetitions": 5, "calls_per_repetition": 100}
    for batch_size in (1, 4):
        batch = x[np.arange(batch_size) % len(x), None, :].astype(np.float32)
        feed = {session.get_inputs()[0].name: batch}
        for _ in range(20):
            session.run(None, feed)
        timings = []
        for _ in range(5):
            repetition = []
            for _ in range(100):
                start = time.perf_counter_ns()
                session.run(None, feed)
                repetition.append((time.perf_counter_ns() - start) / 1e6)
            timings.append(repetition)
        values = np.asarray(timings)
        result[f"batch_{batch_size}"] = {"batch_size": batch_size, "sample_count": int(values.size),
            "p50_ms": float(np.percentile(values, 50)), "p95_ms": float(np.percentile(values, 95)),
            "p99_ms": float(np.percentile(values, 99)), "raw_ms": timings}
    return result


def heuristic_predictions(x, metadata):
    from application.services.ecg_inference_service import ECGInferenceEngine

    # Explicit morphology baseline, without constructor/model loading or active path access.
    engine = ECGInferenceEngine.__new__(ECGInferenceEngine)
    engine._lock, engine.session, engine.input_name = threading.RLock(), None, None
    engine.backend, engine.model_version = "heuristic_fallback", "heuristic_v1"
    predictions = np.empty(len(x), dtype=np.int64)
    first = 0
    keys = list(zip(metadata["record"], metadata["window_start"]))
    while first < len(x):
        last = first + 1
        while last < len(x) and keys[last] == keys[first]:
            last += 1
        peaks = (metadata["sample"][first:last] - metadata["window_start"][first:last]).tolist()
        results, _ = engine.predict_beats(list(x[first:last]), r_peaks=peaks, fs=360)
        predictions[first:last] = [CLASS_NAMES.index(row["beat_class"]) for row in results]
        first = last
    return predictions


def fit_export_evaluate(run_dir, x, y, metadata, indices, *, epochs, seed, threads):
    import torch
    import torch.nn as nn
    import onnx
    from onnxruntime.quantization import CalibrationDataReader, QuantFormat, QuantType, quantize_static
    from torch.utils.data import DataLoader, TensorDataset

    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.set_num_threads(threads)
    if torch.get_num_interop_threads() != 1:
        torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    run_dir = Path(run_dir)
    train, validation = indices["train"], indices["validation"]
    train_counts = np.bincount(y[train], minlength=5)
    weights = np.sqrt(len(train) / (5 * np.maximum(train_counts, 1))).astype(np.float32)
    weights[train_counts == 0] = 0
    model = nn.Sequential(
        nn.Conv1d(1, 16, 7, padding=3), nn.BatchNorm1d(16), nn.ReLU(), nn.MaxPool1d(2),
        nn.Conv1d(16, 32, 5, padding=2), nn.BatchNorm1d(32), nn.ReLU(), nn.MaxPool1d(2),
        nn.Conv1d(32, 64, 3, padding=1), nn.BatchNorm1d(64), nn.ReLU(), nn.AdaptiveAvgPool1d(1),
        nn.Flatten(), nn.Linear(64, 5))
    loader = DataLoader(TensorDataset(torch.from_numpy(x[train, None, :]), torch.from_numpy(y[train])),
        batch_size=128, shuffle=True, generator=torch.Generator().manual_seed(seed), num_workers=0)
    criterion = nn.CrossEntropyLoss(weight=torch.from_numpy(weights))
    optimizer = torch.optim.Adam(model.parameters(), lr=0.001)
    config = {"architecture": str(model), "epochs": epochs, "seed": seed, "torch_threads": threads,
        "onnx_threads": threads, "batch_size": 128, "optimizer": "Adam", "learning_rate": 0.001,
        "class_weights": weights.tolist(), "class_weight_rule": "sqrt(n_train/(5*train_count)); absent=0",
        "selection": "highest validation supported-label macro-F1; earliest epoch breaks ties",
        "test_use": "final evaluation only after checkpoint selection; no threshold fitting",
        "quantization": "static QDQ QUInt8 activations/QInt8 per-channel weights, MinMax; train-only up to512 calibration samples"}
    write_json(run_dir / "training_config.json", config)
    history, best_score, best_epoch = [], -1.0, None
    for epoch in range(1, epochs + 1):
        start = time.perf_counter()
        model.train()
        losses = []
        for batch, target in loader:
            optimizer.zero_grad()
            loss = criterion(model(batch), target)
            loss.backward()
            optimizer.step()
            losses.append(float(loss.item()))
        model.eval()
        with torch.no_grad():
            predicted = np.concatenate([model(torch.from_numpy(x[part, None, :])).argmax(1).numpy()
                for part in np.array_split(validation, max(1, (len(validation) + 255) // 256))])
        metrics = classification_metrics(y[validation], predicted)
        history.append({"epoch": epoch, "train_loss": float(np.mean(losses)), "validation": metrics,
            "elapsed_seconds": time.perf_counter() - start})
        if metrics["macro_f1"] > best_score:
            best_score, best_epoch = metrics["macro_f1"], epoch
            temporary = run_dir / "best_checkpoint.pt.tmp"
            torch.save({"state_dict": model.state_dict(), "epoch": epoch, "validation_macro_f1": best_score,
                "config": config}, temporary)
            temporary.replace(run_dir / "best_checkpoint.pt")
        write_json(run_dir / "epoch_log.json", history)
        print(f"epoch={epoch}/{epochs} loss={history[-1]['train_loss']:.5f} validation_macro_f1={metrics['macro_f1']:.5f}", flush=True)
    checkpoint = torch.load(run_dir / "best_checkpoint.pt", weights_only=True)
    model.load_state_dict(checkpoint["state_dict"])
    model.eval()
    temporary = run_dir / "model_fp32.onnx.tmp"
    torch.onnx.export(model, torch.zeros(1, 1, BEAT_WINDOW_SIZE), str(temporary),
        input_names=["ecg_beat"], output_names=["logits"], dynamic_axes={"ecg_beat": {0: "batch"}, "logits": {0: "batch"}},
        opset_version=14, dynamo=False)
    graph = onnx.load(temporary)
    model_metadata = {"labels": json.dumps(CLASS_NAMES), "preprocessing": "1080sample360Hz runtime helpers;187sampleminmax",
        "checkpoint_epoch": str(best_epoch), "research_only": "true"}
    if (run_dir / "data_manifest.json").is_file():
        provenance = json.loads((run_dir / "data_manifest.json").read_text())
        model_metadata.update({"input_sha256": provenance["input_sha256"],
            "source_manifest_sha256": provenance["source_manifest_sha256"],
            "preprocessing_sha256": provenance["preprocessing"]["helper_sha256"],
            "split_sha256": sha256_file(run_dir / "split_manifest.json")})
    onnx.helper.set_model_props(graph, model_metadata)
    onnx.checker.check_model(graph)
    onnx.save(graph, temporary)
    temporary.replace(run_dir / "model_fp32.onnx")
    parity_x = x[validation[:64], None, :]
    with torch.no_grad():
        expected_logits = model(torch.from_numpy(parity_x)).numpy()
    fp32_session = make_session(run_dir / "model_fp32.onnx", threads)
    exported_logits = fp32_session.run(None, {"ecg_beat": parity_x})[0]
    np.testing.assert_allclose(exported_logits, expected_logits, rtol=1e-4, atol=1e-5)
    write_json(run_dir / "export_parity.json", {"partition": "validation", "samples": len(parity_x),
        "max_absolute_logit_error": float(np.max(np.abs(exported_logits - expected_logits))), "rtol": 1e-4, "atol": 1e-5})
    del fp32_session
    calibration = np.random.default_rng(seed).permutation(train)[:512]

    class TrainingCalibration(CalibrationDataReader):
        def __init__(self):
            self.batches = iter({"ecg_beat": x[calibration[start:start + 64], None, :]} for start in range(0, len(calibration), 64))

        def get_next(self):
            return next(self.batches, None)

    temporary = run_dir / "model_int8.onnx.tmp"
    quantize_static(str(run_dir / "model_fp32.onnx"), str(temporary), TrainingCalibration(),
        quant_format=QuantFormat.QDQ, activation_type=QuantType.QUInt8, weight_type=QuantType.QInt8,
        per_channel=True, extra_options={"ActivationSymmetric": False, "WeightSymmetric": True})
    graph = onnx.load(temporary)
    onnx.checker.check_model(graph)
    ops = sorted({node.op_type for node in graph.graph.node})
    if "QuantizeLinear" not in ops or not any(tensor.data_type == onnx.TensorProto.INT8 for tensor in graph.graph.initializer):
        raise ValueError("INT8 export did not contain quantization operations/INT8 weights")
    temporary.replace(run_dir / "model_int8.onnx")
    write_json(run_dir / "quantization_manifest.json", {"calibration_partition": "train", "sample_indices": calibration.tolist(),
        "samples": len(calibration), "operation_types": ops, "format": "QDQ", "activation_type": "UINT8", "weight_type": "INT8"})
    # Test samples enter inference only after selection and calibration are finished.
    test = indices["test"]
    test_meta = {key: values[test] for key, values in metadata.items()}
    identity = json_hash({"y_true": y[test].tolist(), **{key: value.tolist() for key, value in test_meta.items()}})
    raw = {"y_true": y[test], **test_meta}
    report = {"selected_epoch": best_epoch, "validation_macro_f1": best_score, "backends": {},
        "environment": {"python": platform.python_version(), "platform": platform.platform(), "machine": platform.machine(),
            "processor": platform.processor(), "logical_cpu_count": os.cpu_count(), "threads": threads,
            "torch_intraop_threads": torch.get_num_threads(), "torch_interop_threads": torch.get_num_interop_threads(),
            "packages": {name: version(name) for name in ("torch", "onnx", "onnxruntime", "numpy", "scipy", "wfdb", "scikit-learn")}},
        "evaluation": "annotation-centered beat classification; not detected-pipeline/event/SQI/network/clinical evaluation"}
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():
        report["environment"]["cpu_model"] = next((line.split(":", 1)[1].strip() for line in cpuinfo.read_text().splitlines() if line.startswith("model name")), "unreported")
    for precision in ("fp32", "int8"):
        path = run_dir / f"model_{precision}.onnx"
        session = make_session(path, threads)
        probabilities = onnx_probabilities(session, x[test])
        predicted = probabilities.argmax(1)
        raw[f"{precision}_probabilities"], raw[f"{precision}_y_pred"] = probabilities, predicted
        report["backends"][precision] = {**classification_metrics(y[test], predicted), "test_identity_sha256": identity,
            "artifact": path.name, "sha256": sha256_file(path), "size_bytes": path.stat().st_size,
            "providers": session.get_providers(), "input": {"name": session.get_inputs()[0].name, "shape": session.get_inputs()[0].shape, "dtype": session.get_inputs()[0].type},
            "output": {"name": session.get_outputs()[0].name, "shape": session.get_outputs()[0].shape},
            "latency": measure_latency(session, x[test])}
    heuristic = heuristic_predictions(x[test], test_meta)
    raw["heuristic_y_pred"] = heuristic
    report["backends"]["heuristic_fallback"] = {**classification_metrics(y[test], heuristic), "test_identity_sha256": identity,
        "rr_context": "reference annotation peaks within same3s window; identical normalized beat inputs; confidence not calibrated probability"}
    report["fp32_int8_agreement"] = float(np.mean(raw["fp32_y_pred"] == raw["int8_y_pred"]))
    atomic_npz(run_dir / "test_predictions.npz", **raw)
    write_json(run_dir / "evaluation.json", report)
    return report["backends"]


def write_report(run_dir, manifest, split):
    report = json.loads((run_dir / "evaluation.json").read_text())
    lines = ["# MIT-BIH patient-disjoint research", "", f"Run: `{run_dir.name}`. Seed: {manifest['seed']}. Selected epoch: {report['selected_epoch']}.",
        "", "Reference annotation-centered beats only. No detected-peak, SQI, event, network or clinical-performance claim.",
        "", "## Locked partitions", "", "| Partition | Groups | Records | Beats | N/S/V/F/Q |", "|---|---:|---:|---:|---|"]
    for name, part in split["splits"].items():
        lines.append(f"| {name} | {len(part['groups'])} | {len(part['records'])} | {part['samples']} | {'/'.join(str(part['support'][c]) for c in CLASS_NAMES)} |")
    lines += ["", "## Identical held-out samples", "", "| Backend | Accuracy | Macro-F1 | Weighted-F1 | Bytes |", "|---|---:|---:|---:|---:|"]
    for name, metrics in report["backends"].items():
        lines.append(f"| {name} | {metrics['accuracy']:.6f} | {metrics['macro_f1']:.6f} | {metrics['weighted_f1']:.6f} | {metrics.get('size_bytes', 'n/a')} |")
    for name, metrics in report["backends"].items():
        lines += ["", f"### {name}", "", "| Class | Support | Precision | Recall | F1 |", "|---|---:|---:|---:|---:|"]
        for label, values in metrics["per_class"].items():
            formatted = ["not evaluated" if values[key] is None else f"{values[key]:.6f}" for key in ("precision", "recall", "f1")]
            lines.append(f"| {label} | {values['support']} | {' | '.join(formatted)} |")
        lines += ["", "Confusion matrix (rows=true, columns=predicted; N/S/V/F/Q):", "", "```json", json.dumps(metrics["confusion_matrix"]), "```"]
        if "latency" in metrics:
            lines += ["", "Inference-only CPUExecutionProvider latency (500 calls per batch, 5 repetitions; 20 warmup calls):", "", "| Batch | p50 ms | p95 ms | p99 ms |", "|---|---:|---:|---:|"]
            for batch in (1, 4):
                measured = metrics["latency"][f"batch_{batch}"]
                lines.append(f"| {batch} | {measured['p50_ms']:.6f} | {measured['p95_ms']:.6f} | {measured['p99_ms']:.6f} |")
    lines += ["", "## Limits", "", "Macro-F1 averages only ground-truth-supported labels, listed in evaluation.json. Unsupported metrics are null; supported but unpredicted class metrics are zero. Q keeps original AAMI mapping (/,f,Q); paced exclusion leaves sparse Q. Low support cannot establish Q generalization.",
        "", "Channel0 selected; exact lead names per record in data_manifest.json (not universally MLII). Four paced records excluded. Incomplete tails and boundary-crossing beats dropped/counted. Same runtime preprocessing and187sample normalization, reference annotations replace detector; no SQI gate.",
        "", "Noncausal filtfilt uses full3s acquisition windows; beat includes124post-R samples (~344.44ms). Inference timings exclude acquisition, filtering, detection, SQI, persistence and network. Hardware/environment and raw timings in evaluation.json; this host is not Raspberry Pi evidence.",
        "", f"Fixed{manifest['epochs']}-epoch CPU budget; validation-only checkpoint selection; training-only weights/calibration. No test-guided tuning. No demographic fairness or prospective clinical validation; limited historical cohort.",
        "", f"FP32/INT8 prediction agreement: {report['fp32_int8_agreement']:.6f}. SHA-256/metadata: evaluation.json/run_manifest.json. Aligned raw outputs: test_predictions.npz; processed beats/positions: processed_beats.npz."]
    temporary = run_dir / "REPORT.md.tmp"
    temporary.write_text("\n".join(lines) + "\n")
    temporary.replace(run_dir / "REPORT.md")


def train_and_export_onnx(records=None, epochs=12, *, dataset_dir=None, output_dir=None,
        seed=42, split_manifest=None, threads=2, run_id=None, prepare_only=False):
    if not isinstance(epochs, int) or not 1 <= epochs <= 100 or not isinstance(threads, int) or not 1 <= threads <= 32:
        raise ValueError("epochs must be1..100; threads must be1..32")
    if not isinstance(seed, int) or not 0 <= seed < 2**32:
        raise ValueError("seed must be uint32")
    dataset_dir = Path(dataset_dir or BASE_DIR / "data/mitbih").resolve()
    output_dir = Path(output_dir or BASE_DIR / "data/research").resolve()
    if any(output_dir == path or path in output_dir.parents for path in (BASE_DIR / "data/models", dataset_dir)):
        raise ValueError("Research output must not overwrite source data or active models")
    run_id = run_id or datetime.now(timezone.utc).strftime("mitbih-%Y%m%dT%H%M%S%fZ")
    if not isinstance(run_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", run_id):
        raise ValueError("Invalid research run_id")
    run_dir = output_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    manifest = {"schema_version": 1, "run_id": run_id, "status": "preparing", "seed": seed,
        "epochs": epochs, "threads": threads, "dataset_dir": str(dataset_dir), "output_dir": str(run_dir),
        "started_at_utc": datetime.now(timezone.utc).isoformat(), "source_code_sha256": sha256_file(__file__)}
    write_json(run_dir / "run_manifest.json", manifest)
    try:
        for name, path in {"trainer_source.py": Path(__file__),
                "signal_source.py": BASE_DIR / "application/services/ecg_signal_service.py",
                "inference_source.py": BASE_DIR / "application/services/ecg_inference_service.py"}.items():
            (run_dir / name).write_bytes(path.read_bytes())
        split_path = Path(split_manifest).resolve() if split_manifest else output_dir / f"split_seed{seed}.json"
        if split_manifest and not split_path.is_file():
            raise ValueError("Supplied split manifest must exist")
        x, y, metadata, indices, split = prepare_data(dataset_dir, run_dir, split_path, records, seed)
        manifest.update({"split_lock_path": str(split_path), "split_sha256": sha256_file(run_dir / "split_manifest.json"),
            "input_sha256": split["input_sha256"], "class_order": CLASS_NAMES})
        if prepare_only:
            manifest["status"] = "prepared"
        else:
            manifest["status"] = "training"
            write_json(run_dir / "run_manifest.json", manifest)
            fit_export_evaluate(run_dir, x, y, metadata, indices, epochs=epochs, seed=seed, threads=threads)
            write_report(run_dir, manifest, split)
            manifest["status"] = "completed"
        manifest["artifacts"] = {path.name: {"sha256": sha256_file(path), "size_bytes": path.stat().st_size}
            for path in sorted(run_dir.iterdir()) if path.is_file() and path.name != "run_manifest.json"}
        manifest["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        write_json(run_dir / "run_manifest.json", manifest)
        return manifest
    except Exception as exc:
        manifest.update({"status": "failed", "error_type": type(exc).__name__, "error": str(exc),
            "finished_at_utc": datetime.now(timezone.utc).isoformat()})
        write_json(run_dir / "run_manifest.json", manifest)
        raise
