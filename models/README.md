# Bundled ECG research model

`model_int8.onnx` is the unchanged INT8 export of the project's own 1D-CNN,
run `mitbih-seed42-cnn12-atomic`, trained on 60,216 MIT-BIH beats with a
wearer-disjoint locked split. No new training or evaluation is claimed here.
`model_card.json` contains the verified source/run/artifact hashes and saved
held-out evaluation. The full training procedure is in [RESEARCH](../docs/RESEARCH.md).

Runtime pins the artifact SHA-256 in source, validates the ONNX graph, tensor
shape, label order and preprocessing hash, and loads it through ONNX Runtime
on CPU. Failed validation explicitly falls back to morphology rules. No Torch,
network request, dataset download or API key is needed for inference.

**Research only.** Saved INT8 macro-F1 is 0.363821. V recall is 0.746539;
S/F/Q recall is zero (supports 181/4/2). Overall accuracy 0.957782 reflects
class imbalance and does not establish clinical reliability. Softmax scores
are not calibrated probabilities. N does not mean healthy; Q is not SQI.

The model labels beat morphology N/S/V/F/Q. Rate threshold alerts and SQI
checks remain independent rules. Only morphology alerts actually produced
with `onnxruntime` receive origin `ai`; fallback and rate/SQI alerts use `rule`.
Existing historical records are retained.

Training source: MIT-BIH Arrhythmia Database 1.0.0, PhysioNet,
https://physionet.org/content/mitdb/1.0.0/ . Attribution: Moody GB, Mark RG.
The impact of the MIT-BIH Arrhythmia Database. IEEE Eng Med Biol Mag.
2001;20(3):45–50. Source database is under the Open Data Commons Attribution
License v1.0. No source ECG records are bundled in this directory.
