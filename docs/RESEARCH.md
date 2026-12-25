# Reproduce MIT-BIH research

Research writes new directories under `data/research/`. It never initializes an application database, registers/activates a model, calls providers, downloads missing source, or overwrites `data/models/`. Application startup does not need Torch. Import/activation through a governed registry workflow is separate. These artifacts are research-only: the actual CNN has zero recall for S/F/Q and must not be presented as an adequate five-class clinical detector.

## Environment and source

Python 3.12 on CPU. Optional packages used in the actual run: Torch 2.16.0+cpu, ONNX 1.24.0, ONNX Runtime 1.32.0, NumPy 2.5.5, SciPy 1.18.1, scikit-learn 1.10.0, WFDB 6.3.0. Install application requirements and optional research requirements separately:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip install -r requirements-research.txt
```

Provide the official MIT-BIH Arrhythmia Database 1.0.0 cache in `data/mitbih/`, including the reviewed `dataset_manifest.json`, `.dat/.hea/.atr` files and `SOURCE.md`. Source: <https://physionet.org/content/mitdb/1.0.0/>; Open Data Commons Attribution License v1.0. See `data/mitbih/SOURCE.md` for attribution and Moody/Mark 2001 citation (DOI 10.1109/51.932724). The command verifies requested source SHA-256 against that manifest; missing/corrupt files fail. WFDB `read_annotations` is used, without suppressing `rdann` deprecation.

Default requests all 48 cached records, verifies all requested files, then excludes paced 102/104/107/217. Remaining 44 records represent 43 patient groups: 201/202 share `201_202`. Always channel 0, with actual lead recorded in `data_manifest.json`: record 114 is V5; remaining selected records are MLII. This is not a universally MLII experiment.

## Split lock and commands

First preparation locked seed 42 before fitting; no seed/fold search. `StratifiedGroupKFold(n_splits=7, shuffle=True, random_state=42)` uses processed annotation classes and patient groups: fold 0 test, fold 1 validation, remaining folds training. Approximate beat ratios 72.26/14.78/12.96%; exact group ratios 74.42/13.95/11.63%. Stratification cannot guarantee equal group sizes or reliable rare-class support.

```bash
.venv/bin/python manage.py train_model --dataset-dir data/mitbih --output-dir data/research --seed 42 --threads 2 --epochs 12 --run-id mitbih-seed42-prepare --prepare-only
.venv/bin/python manage.py train_model --dataset-dir data/mitbih --output-dir data/research --split-manifest data/research/split_seed42.json --seed 42 --threads 2 --epochs 12 --run-id mitbih-seed42-cnn12
.venv/bin/python manage.py train_model --dataset-dir data/mitbih --output-dir data/research --split-manifest data/research/split_seed42.json --seed 42 --threads 2 --epochs 12 --run-id mitbih-seed42-cnn12-atomic
```

These are actual commands; names must be new. The final `-atomic` run repeats the identical experiment after fixing atomic split-lock publication; model/split/hyperparameters were unchanged. Existing run directories are refused. To reproduce again, change only `--run-id` and supply the same split lock. Optional `--records` requires at least three independent nonpaced groups; use a separate output directory/split lock for a different source selection. `--dataset-dir`, `--output-dir`, `--seed`, `--split-manifest`, `--threads`, `--epochs` and `--prepare-only` have CLI validation. A supplied split must exist and pass input checksum, content checksum, patient separation, record coverage and class-support checks. Changed source/preprocessing output fails the old lock; it is not silently regenerated. `split_seed42.json` is locked across reruns; each run also saves its exact copy.

Split file SHA-256: `7c92c2d67712b878efd8440aa52aec8d0f16ebe54c597712ec1bee5e725a6882`.
Input identity SHA-256: `239b16cb9981a1c223add9041bf0a24ca4cc24982ac9f37bd06b004d89a20e65`.

| Partition | Patient groups | Records | Beats | N | S | V | F | Q |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Train | 32 | 32 | 60216 | 54179 | 1995 | 3693 | 340 | 9 |
| Validation | 6 | 6 | 12312 | 10757 | 107 | 1133 | 313 | 2 |
| Test | 5 | 6 | 10801 | 9675 | 181 | 939 | 4 | 2 |

`201` and `202` are both in test. Test groups are 101,103,116,200,201_202. Five held-out patient groups, F support 4 and Q support 2 are exploratory evidence with very weak rare-class support, not robust evaluation of five clinical classes. No demographic fairness or prospective clinical validation has been performed.

## Preprocessing and selection

The classifier is annotation-centered: source reference R-peaks replace runtime detection. No SQI gate or detected-peak/event benchmark is included. Signal processing calls the same runtime `preprocess_ecg` on deterministic nonoverlapping 1080-sample (3 s at 360 Hz) raw windows, then runtime `segment_beats` with annotation offsets. Mean removal, order 3 bandpass 0.5–40 Hz, notch 50 Hz Q30, `filtfilt` and per-beat minmax normalization are shared. No resampling or fitted global scaler. Beats use 62 samples before R, R itself and 124 samples after R, total 187. Boundary-crossing beats and incomplete final windows are excluded and counted per record.

Raw nonpaced mapped annotations: 100733 (`N=90125/S=2781/V=7009/F=803/Q=15`). Extraction excludes 17254 boundary beats and 150 tail beats; processed total 83329 (`N=74611/S=2283/V=5765/F=657/Q=13`). Raw annotation counts in `docs/figures/mitbih_class_counts.*` are descriptive source counts, not processed split/evaluation denominators. Q mapping stays `/,f,Q`; it is not redefined as noise.

Filtering is noncausal over a complete 3 s window. Post-R 124 samples alone require 344.44 ms; inference latency does not include acquisition/filtering/detection. This is not a causal zero-delay streaming classifier.

Fixed 12 epochs, batch 128, Adam 0.001, 2 Torch intra-op threads, 1 interop thread; Python/NumPy/Torch seeded 42 and deterministic Torch algorithms. Class weights are `sqrt(n_train/(5*train_count))`, computed from training labels only; absent training-class weight 0. Best checkpoint maximizes validation macro-F1 over ground-truth-supported labels, earliest epoch breaks ties. Test data is not used for selection, calibration or thresholds; classification uses argmax. Static QDQ quantization uses UINT8 activations/INT8 per-channel weights and MinMax calibration on 512 seeded training-only samples. INT8 operations/weights are checked and CPUExecutionProvider actually runs it; failures are not replaced with FP32.

FP32 ONNX export uses installed TorchScript exporter (`dynamo=False`, opset 14), dynamic batch, input `[batch,1,187]`, output `[batch,5]`, label order `N,S,V,F,Q`. Two Torch deprecation warnings are visible and documented; migrating exporter is separate work when its dependencies are justified. ONNX Runtime also emits its graph-preprocessing/optimization advisory before/after quantization; it concerns optional ONNX graph preparation, distinct from shared ECG preprocessing. Warnings are not suppressed. Export parity is checked against Torch on validation samples. ONNX metadata carries input/source/preprocessing/split hashes and selected epoch.

## Evidence outputs

Both genuine 12-epoch runs selected epoch 5 by validation macro-F1 0.350883 and reproduced identical FP32/INT8 artifact hashes and predictions. Final run completed in 74.926493 s (59.196370 s summed training/validation epochs).

| Backend | Test accuracy | Macro-F1 (N/S/V/F/Q) | Weighted-F1 | Artifact bytes |
|---|---:|---:|---:|---:|
| FP32 | 0.957597 | 0.363949 | 0.950457 | 39084 |
| INT8 | 0.957782 | 0.363821 | 0.950447 | 19543 |
| heuristic_fallback | 0.894547 | 0.256465 | 0.890412 | n/a |

**Negative result:** both CNN artifacts have S recall 0/181, F recall 0/4 and Q recall 0/2. High overall accuracy reflects class imbalance; these are inadequate five-class clinical detectors. No test-guided retuning or split changes followed this result. FP32/INT8 prediction agreement is 0.999352; validation export maximum absolute logit error is 0.000005722046.

Measured host: 13th Gen Intel Core i5-13500H, x86_64 WSL2, ONNX Runtime CPUExecutionProvider, 2 intra-op threads/1 inter-op thread. Final inference-only p95 milliseconds: FP32 batch 1 = 0.03081815, batch 4 = 0.07134585; INT8 batch 1 = 0.017446, batch 4 = 0.0354906. Each percentile uses 500 calls; full p50/p95/p99 and raw timing arrays remain in the final run. These measurements do not establish end-to-end latency.

Final run: `data/research/mitbih-seed42-cnn12-atomic/`; original run remains immutable at `data/research/mitbih-seed42-cnn12/`. `REPORT.md` provides results, per-class precision/recall/F1/support, 5×5 confusion matrices and measured latency. `evaluation.json` includes all metrics, artifact sizes/hashes, host/package/thread metadata and raw 500-call timings per batch 1 and 4 (5 repetitions, 20 warmups). Timings measure `session.run` only and make no network, persistence, SQI, Raspberry Pi or whole-window latency claim.

`test_predictions.npz` saves aligned labels, FP32/INT8 probabilities/predictions, separate `heuristic_fallback` predictions and original record/group/sample/window offsets. Both artifacts and baseline use identical test beats and a shared test-identity hash. Baseline uses runtime morphology rules with reference annotation RR context within each 3 s window; its confidence is not calibrated probability. Zero-support class metrics are null; supported but unpredicted class metrics are 0. Macro-F1 explicitly lists included supported labels; weighted-F1 weights true support.

`processed_beats.npz`, `data_manifest.json`, `split_manifest.json`, `training_config.json`, `epoch_log.json`, `best_checkpoint.pt`, `export_parity.json`, `quantization_manifest.json` and source snapshots support reproduction. `run_manifest.json` records prepared/training/completed/failed status, input/source hashes and completed artifact checksums; final artifacts/manifests use atomic replacement. Failed runs keep failure status; a successful rerun uses a new directory and the same split.

Focused checks:

```bash
.venv/bin/python -m pytest tests/test_research_training.py tests/test_manage.py -q
```

Tiny fixture tests protect leakage, 201/202 grouping, split/source corruption, unsupported classes, runtime extraction parity/offsets, DB-free CLI/import/export, real small FP32/INT8 export/runtime alignment and failure status. They are not the MIT-BIH training evidence. Export smoke skips only when optional research dependencies are absent; actual run requires all research dependencies.

## Measured Edge/Cloud pipeline experiments (Task9)

`manage.py run_benchmark` now uses independent Edge and actual Cloud ingestion processes, an owned durable Redis broker and Task4 SQLite outbox. It does not write configured clinical storage or activate a model. Default database is private disposable SQLite; thesis evidence should use an explicitly supplied dedicated local PostgreSQL target. All source/model/input hashes, raw observations, actual HTTP-body attempts/receipts, commit records, child CPU/RSS, per-run and pooled distributions, synthetic episode matching, CSV, SVG and interpretation live under a new private `data/research/benchmark_runs/<run_id>/`. Old `/benchmark/summary` remains runtime telemetry, not controlled research.

Five real trials per mode required outside explicitly labeled smoke. Default replay is `offline_replay_compute_only`; `--protocol realtime_acquisition` waits the full3-second source window and exposes source-to-decision timing. No browser paint or real WAN claim. `--wan-rtt` injects a documented per-direction delay around actual loopback HTTP forwarding. The data-uplink blockade returns actual HTTP503 while local acquisition/broker/analysis continue; restore/retry/drain/identity are measured. Source/broker/disk failures remain separate Task4 tests.

The preliminary actual PostgreSQL run `task9-pg-baseline-5` predates final figure generation; its authoritative files are [summary.json](../data/research/benchmark_runs/task9-pg-baseline-5/summary.json) and [manifest.json](../data/research/benchmark_runs/task9-pg-baseline-5/manifest.json). It overlapped functional tests, so latency is contended functional evidence. Five independent trials/mode,15commits/mode, no missing/duplicate/quarantined events; attempted/received bytes matched. Clean synthetic, preview-off, no-outage, compute-only attempted bytes Edge2019–2022 versus Cloud68899 per trial, including one warmup window. This does not establish a universal bandwidth/latency improvement or real outage recovery.

Final controlled matrix, review gate and source-freeze status are documented in `.superpowers/sdd/MASTER_PLAN/task-9-report.md`. Task9 remains open until final raw evidence is reviewed. SQI on/off compares identical input hashes and measured quality, never fabricated SQI. Synthetic episode rates are controlled fault evidence, not MIT-BIH diagnostic accuracy; annotation-centered Task5 results above remain unchanged.

Task9 source frozen after18focused tests plus1legacy telemetry test passed in two commands. Final16-configuration matrix in that report covers clean/noise/lead-off/tachycardia paired SQI, baseline/45ms simulated RTT,1/3/10devices, preview, held-out101 and30/120second outages, five repetitions/mode. Expected healthy runtime45-60minutes; no final matrix result is claimed yet.

Fix round1 adds Linux parent-death guards for exact owned children, preserved failed-trial provenance/denominators and genuine20s snapshot fulfillment/retry with original-sample checksum checks. Covering suite24passed; earlier figures remain preliminary. Matrix gains a dedicated17th snapshot configuration with5warmup+8measured windows and5repetitions/mode; projected healthy total55-70minutes. Full command and final source-freeze marker live in the same Task9 report. No long-matrix result is claimed by these smoke checks.

`http_body_bytes`/`savings_pct` include all windows. Use `measured_http_body_bytes`/`measured_savings_pct` for warmup-excluded comparisons; warmup and unknown-attribution bytes are separately exposed, with sender/receiver breakdown per endpoint and retry. Snapshots use original requested event time for attribution, never their independent stream sequence. Timing excludes warmup and keeps no-alert/missing-window denominators; CPU/RSS and elapsed duration include whole trial. No browser latency claim.
