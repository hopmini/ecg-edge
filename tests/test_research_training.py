"""Research contracts use tiny fixtures; MIT-BIH evidence is a separate real run."""
import json

import numpy as np
import pytest
from click.testing import CliRunner

from jobs import train_model as research


def grouped_data():
    records = np.repeat(["100", "101", "103", "105", "106", "201", "202", "208"], 10)
    groups = np.where(np.isin(records, ["201", "202"]), "201_202", records)
    return records, groups, np.tile(np.arange(5), 16)


def test_split_lock_is_patient_disjoint_and_rejects_tampering(tmp_path):
    records, groups, labels = grouped_data()
    path = tmp_path / "split.json"
    split = research.lock_split(path, records, groups, labels, seed=42, input_hash="abc")
    assert split == research.lock_split(path, records, groups, labels, seed=42, input_hash="abc")
    sets = [set(part["groups"]) for part in split["splits"].values()]
    assert all(not sets[i] & sets[j] for i in range(3) for j in range(i))
    assert next(name for name, part in split["splits"].items() if "201" in part["records"]) == next(
        name for name, part in split["splits"].items() if "202" in part["records"])
    with pytest.raises(ValueError, match="input"):
        research.lock_split(path, records, groups, labels, seed=42, input_hash="changed")
    split["splits"]["test"]["groups"].append(split["splits"]["train"]["groups"][0])
    path.write_text(json.dumps(split))
    with pytest.raises(ValueError):
        research.lock_split(path, records, groups, labels, seed=42, input_hash="abc")


def test_split_rejects_wrong_201_202_group_and_too_few_groups(tmp_path):
    records, groups, labels = grouped_data()
    groups[records == "202"] = "202"
    with pytest.raises(ValueError, match="201"):
        research.lock_split(tmp_path / "split.json", records, groups, labels, seed=42, input_hash="x")
    with pytest.raises(ValueError, match="three"):
        research.lock_split(tmp_path / "split.json", records[:20], groups[:20], labels[:20], seed=42, input_hash="x")


def test_unsupported_class_is_not_a_perfect_score():
    report = research.classification_metrics(np.array([0, 0, 2]), np.array([0, 2, 2]))
    assert report["per_class"]["Q"] == {"support": 0, "precision": None, "recall": None, "f1": None}
    assert report["macro_f1_labels"] == ["N", "V"]
    assert np.asarray(report["confusion_matrix"]).shape == (5, 5)


def test_extraction_calls_runtime_window_helpers_and_keeps_offsets():
    from application.services.ecg_signal_service import preprocess_ecg, segment_beats
    signal = np.sin(np.arange(2200) / 12).astype(np.float32)
    peaks = np.array([20, 62, 500, 970, 1100, 1150, 1600, 2170, 2190])
    beats, positions, starts, stats = research.extract_windows(signal, peaks, ["N"] * len(peaks))
    expected, valid = segment_beats(preprocess_ecg(signal[:1080].tolist()), [20, 62, 500, 970])
    np.testing.assert_array_equal(beats[:len(valid)], expected)
    assert positions == [62, 500, 1150, 1600]
    assert starts == [0, 0, 1080, 1080]
    assert stats["boundary_excluded"] == 3 and stats["tail_excluded"] == 2


def test_source_integrity_fails_closed(tmp_path):
    manifest = {"version": "1.0.0", "records": [{"record": "100", "patient_group": "100",
        "paced_record": False, "sha256": {ext: "0" * 64 for ext in ("dat", "hea", "atr")}}]}
    (tmp_path / "dataset_manifest.json").write_text(json.dumps(manifest))
    with pytest.raises((ValueError, FileNotFoundError), match="100"):
        research.verify_sources(tmp_path, ["100"])
    for ext in ("dat", "hea", "atr"):
        (tmp_path / f"100.{ext}").write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="checksum"):
        research.verify_sources(tmp_path, ["100"])
    with pytest.raises(ValueError):
        research.verify_sources(tmp_path, ["../100"])


def test_train_cli_has_no_database_effects(monkeypatch, tmp_path):
    import manage
    def forbidden():
        raise AssertionError("research must not initialize database")
    monkeypatch.setattr(manage, "init_database", forbidden)
    monkeypatch.setattr(manage, "create_all_tables", forbidden)
    calls = []
    monkeypatch.setattr(research, "train_and_export_onnx", lambda **kw: calls.append(kw) or {"status": "prepared"})
    result = CliRunner().invoke(manage.cli, ["train_model", "--output-dir", str(tmp_path), "--prepare-only"])
    assert result.exit_code == 0, result.output
    assert calls[0]["records"] is None and calls[0]["prepare_only"] is True
    assert CliRunner().invoke(manage.cli, ["train_model", "--threads", "0"]).exit_code != 0


def test_actual_export_quantized_runtime_and_same_test_alignment(tmp_path, monkeypatch):
    pytest.importorskip("torch")
    pytest.importorskip("onnx")
    pytest.importorskip("onnxruntime")
    import onnx
    from application import database
    def forbidden(*args, **kwargs):
        raise AssertionError("real research export must not touch database")
    for name in ("init_database", "create_all_tables", "SessionLocal"):
        monkeypatch.setattr(database, name, forbidden)
    x = np.random.default_rng(9).random((40, 187), dtype=np.float32)
    labels = np.tile(np.arange(5), 8)
    metadata = {"record": np.repeat("100", 40), "group": np.repeat("100", 40),
        "sample": np.arange(40) * 200, "window_start": np.arange(40) // 4 * 1080}
    result = research.fit_export_evaluate(tmp_path, x, labels, metadata,
        {"train": np.arange(20), "validation": np.arange(20, 30), "test": np.arange(30, 40)},
        epochs=1, seed=42, threads=1)
    assert result["fp32"]["test_identity_sha256"] == result["int8"]["test_identity_sha256"]
    assert result["fp32"]["samples"] == result["int8"]["samples"] == 10
    assert "QuantizeLinear" in {node.op_type for node in onnx.load(tmp_path / "model_int8.onnx").graph.node}
    raw = np.load(tmp_path / "test_predictions.npz")
    assert raw["fp32_probabilities"].shape == raw["int8_probabilities"].shape == (10, 5)
    assert np.isfinite(raw["int8_probabilities"]).all()
    assert result["fp32"]["latency"]["batch_1"]["sample_count"] >= 100


def test_research_import_does_not_load_torch_or_database():
    import subprocess
    import sys
    result = subprocess.run([sys.executable, "-c", "import sys; import jobs.train_model; "
        "assert 'torch' not in sys.modules; assert 'application.database' not in sys.modules"],
        cwd=research.BASE_DIR, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_failed_run_does_not_claim_completed(tmp_path, monkeypatch):
    monkeypatch.setattr(research, "prepare_data", lambda *args, **kw: (_ for _ in ()).throw(ValueError("bad source")))
    with pytest.raises(ValueError, match="bad source"):
        research.train_and_export_onnx(output_dir=tmp_path, run_id="failed-fixture")
    assert json.loads((tmp_path / "failed-fixture" / "run_manifest.json").read_text())["status"] == "failed"
