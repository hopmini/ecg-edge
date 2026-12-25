"""Trusted research provenance and bounded CPU-only ONNX validation; no Torch."""
import hashlib
import json
import re
from pathlib import Path

import numpy as np

from application.config import Config

BUNDLED_MODEL_PATH = Path(__file__).resolve().parents[2] / "models" / "model_int8.onnx"
BUNDLED_MODEL_VERSION = "mitbih-seed42-cnn12-atomic-int8"
BUNDLED_MODEL_SHA256 = "e9477f84f9e47347f187fabb0d4986386399283a1c2a42176ad96c6faf919535"

LABELS = ["N", "S", "V", "F", "Q"]
PREPROCESSING = "1080sample360Hz runtime helpers;187sampleminmax"
RESEARCH_LIMIT = "Research only; zero recall S/F/Q (support S=181,F=4,Q=2); inadequate five-class clinical detection. No normal-health assurance."


def sha256_file(path, maximum=128 * 1024 * 1024):
    digest, size = hashlib.sha256(), 0
    with Path(path).open("rb") as source:
        for chunk in iter(lambda: source.read(65536), b""):
            size += len(chunk)
            if size > maximum:
                raise ValueError("artifact_too_large")
            digest.update(chunk)
    return digest.hexdigest(), size


def _tensors(message):
    # Includes tensors nested in subgraphs, attributes, sparse tensors and functions.
    if message.DESCRIPTOR.full_name == "onnx.TensorProto":
        yield message
    for field, value in message.ListFields():
        if field.message_type:
            for child in value if field.is_repeated else [value]:
                yield from _tensors(child)


def validate_model(path, *, checksum=None, precision=None):
    """Read once, validate bytes, then load those same bytes without external data."""
    import onnx
    import onnxruntime as ort

    try:
        with Path(path).open("rb") as source:
            blob = source.read(Config.MODEL_MAX_BYTES + 1)
        if not blob or len(blob) > Config.MODEL_MAX_BYTES:
            raise ValueError("artifact_size_invalid")
        digest = hashlib.sha256(blob).hexdigest()
        if checksum and digest != checksum:
            raise ValueError("artifact_checksum_mismatch")
        model = onnx.load_model_from_string(blob)
        tensors = list(_tensors(model))
        if any(t.external_data or t.data_location == onnx.TensorProto.EXTERNAL for t in tensors):
            raise ValueError("external_data_forbidden")
        if model.functions or any(i.domain not in ("", "ai.onnx") for i in model.opset_import):
            raise ValueError("custom_operators_forbidden")
        onnx.checker.check_model(model)
        metadata = {entry.key: entry.value for entry in model.metadata_props}
        source_hash = sha256_file(Path(__file__).with_name("ecg_signal_service.py"))[0]
        if (json.loads(metadata.get("labels", "null")) != LABELS
                or metadata.get("preprocessing") != PREPROCESSING
                or metadata.get("preprocessing_sha256") != source_hash
                or metadata.get("research_only") != "true"):
            raise ValueError("model_contract_incompatible")
        quantized = any(t.data_type in (onnx.TensorProto.INT8, onnx.TensorProto.UINT8) for t in tensors)
        if any(t.data_type in (onnx.TensorProto.FLOAT16, onnx.TensorProto.DOUBLE, onnx.TensorProto.BFLOAT16) for t in tensors):
            raise ValueError("unsupported_tensor_precision")
        if any(t.data_type == onnx.TensorProto.FLOAT and not np.isfinite(onnx.numpy_helper.to_array(t)).all() for t in tensors):
            raise ValueError("nonfinite_model_tensor")
        actual_precision = "INT8" if quantized else "FP32"
        if precision is not None and precision != actual_precision:
            raise ValueError("precision_mismatch")
        if quantized and not {"QuantizeLinear", "DequantizeLinear"}.issubset({n.op_type for n in model.graph.node}):
            raise ValueError("quantization_contract_invalid")
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 1
        session = ort.InferenceSession(blob, sess_options=opts, providers=["CPUExecutionProvider"])
        inputs, outputs = session.get_inputs(), session.get_outputs()
        if len(inputs) != 1 or len(outputs) != 1:
            raise ValueError("model_io_invalid")
        inp, out = inputs[0], outputs[0]
        if (inp.type != "tensor(float)" or out.type != "tensor(float)"
                or len(inp.shape) != 3 or inp.shape[1:] != [1, 187]
                or len(out.shape) != 2 or out.shape[1] != 5
                or isinstance(inp.shape[0], int) or isinstance(out.shape[0], int)):
            raise ValueError("model_shape_invalid")
        for count in (1, 4):
            sample = np.linspace(0, 1, count * 187, dtype=np.float32).reshape(count, 1, 187)
            prediction = session.run(None, {inp.name: sample})[0]
            if prediction.dtype != np.float32 or prediction.shape != (count, 5) or not np.isfinite(prediction).all():
                raise ValueError("model_smoke_invalid")
        return {"session": session, "input_name": inp.name, "checksum": digest,
                "size_bytes": len(blob), "precision": actual_precision, "metadata": metadata}
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("model_validation_failed") from exc


def verified_run(run_id, precision):
    if run_id not in Config.MODEL_APPROVED_RUNS or not re.fullmatch(r"[A-Za-z0-9_-]{1,60}", run_id):
        raise ValueError("run_not_approved")
    if precision not in ("FP32", "INT8"):
        raise ValueError("precision_invalid")
    root = Path(Config.MODEL_RESEARCH_DIR).resolve()
    run = (root / run_id).resolve()
    if run.parent != root:
        raise ValueError("run_path_invalid")
    manifest_path = run / "run_manifest.json"
    manifest_hash = sha256_file(manifest_path, 1024 * 1024)[0]
    if manifest_hash != Config.MODEL_APPROVED_RUNS[run_id]:
        raise ValueError("manifest_checksum_mismatch")
    manifest = json.loads(manifest_path.read_text())
    if manifest["status"] != "completed" or manifest["run_id"] != run_id or manifest["class_order"] != LABELS:
        raise ValueError("run_incomplete")
    for name, expected in manifest["artifacts"].items():
        path = (run / name).resolve()
        if path.parent != run or sha256_file(path) != (expected["sha256"], expected["size_bytes"]):
            raise ValueError("run_artifact_mismatch")
    data = json.loads((run / "data_manifest.json").read_text())
    split = json.loads((run / "split_manifest.json").read_text())
    evaluation = json.loads((run / "evaluation.json").read_text())
    if (sha256_file(run / "split_manifest.json")[0] != manifest["split_sha256"]
            or data["input_sha256"] != manifest["input_sha256"]
            or split["input_sha256"] != manifest["input_sha256"]
            or data["preprocessing"]["sample_rate_hz"] != 360
            or data["preprocessing"]["beat_samples"] != 187
            or any(item["unit"] != "mV" for item in data["extraction"].values())
            or data["class_mapping"] != {"N": 0, "L": 0, "R": 0, "e": 0, "j": 0, "A": 1, "a": 1, "J": 1, "S": 1, "V": 2, "E": 2, "F": 3, "/": 4, "f": 4, "Q": 4}):
        raise ValueError("research_contract_invalid")
    source_root = Path(Config.MODEL_SOURCE_DIR).resolve()
    for record in data["records"]:
        if not re.fullmatch(r"[0-9]{3}", record["record"]) or record["sample_rate_hz"] != 360:
            raise ValueError("source_record_invalid")
        for suffix, checksum in record["sha256"].items():
            if suffix not in ("hea", "dat", "atr") or sha256_file(source_root / (record["record"] + "." + suffix))[0] != checksum:
                raise ValueError("source_checksum_mismatch")
    metrics = evaluation["backends"][precision.lower()]
    path = run / ("model_" + precision.lower() + ".onnx")
    validated = validate_model(path, checksum=metrics["sha256"], precision=precision)
    metadata = validated["metadata"]
    if any(metadata.get(key) != expected for key, expected in (
        ("split_sha256", manifest["split_sha256"]), ("input_sha256", manifest["input_sha256"]),
        ("source_manifest_sha256", data["source_manifest_sha256"]),
        ("preprocessing_sha256", manifest["artifacts"]["signal_source.py"]["sha256"]))):
        raise ValueError("artifact_metadata_mismatch")
    return path, {"status": "verified", "run_id": run_id, "manifest_sha256": manifest_hash,
        "artifact_sha256": validated["checksum"], "size_bytes": validated["size_bytes"],
        "sample_rate_hz": 360, "unit": "mV", "beat_samples": 187, "class_order": LABELS,
        "preprocessing": PREPROCESSING, "preprocessing_sha256": metadata["preprocessing_sha256"],
        "source_manifest_sha256": data["source_manifest_sha256"], "source_code_sha256": manifest["source_code_sha256"],
        "split_sha256": manifest["split_sha256"], "input_sha256": manifest["input_sha256"],
        "test_support": split["splits"]["test"]["support"], "train_samples": split["splits"]["train"]["samples"],
        "evaluation_sha256": manifest["artifacts"]["evaluation.json"]["sha256"],
        "test_identity_sha256": metrics["test_identity_sha256"],
        "metric_provenance": "verified_saved_held_out_evaluation_not_recomputed",
        "research_only": True, "limitations": RESEARCH_LIMIT}, metrics
