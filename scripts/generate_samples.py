"""Deterministic teaching signals; no patient data or clinical ground truth."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import random

FS = 360
SECONDS = 12
CASES = {"normal": 72, "tachycardia": 150, "bradycardia": 42,
         "pvc_like": 72, "lead_off": 0, "noise": 72}


def samples(case):
    rng = random.Random(42)
    bpm = CASES[case]
    values = []
    for i in range(FS * SECONDS):
        t = i / FS
        if not bpm:
            value = rng.uniform(-0.002, 0.002)
        else:
            period = 60 / bpm
            phase = t % period
            if case == "pvc_like" and int(t / period) % 4 == 2:
                waves = [(-1.35, .22, .045), (.55, .37, .065)]
            else:
                waves = [(.14, .12, .020), (-.12, .19, .007), (1.15, .22, .010),
                         (-.25, .25, .009), (.28, min(.38, period * .80), .035)]
            value = sum(a * math.exp(-.5 * ((phase - center) / width) ** 2)
                        for a, center, width in waves)
            if case == "noise":
                value += rng.uniform(-1.5, 1.5)
        values.append(round(value, 6))
    return values


def artifacts():
    files = {}
    manifest = {"source": "synthetic_teaching_v1", "seed": 42, "sample_rate_hz": FS,
                "duration_seconds": SECONDS, "unit": "mV", "clinical_ground_truth": False, "files": {}}
    for case, bpm in CASES.items():
        name = case + ".csv"
        content = "mV\n" + "".join(f"{value:.6f}\n" for value in samples(case))
        files[name] = content
        manifest["files"][name] = {"sha256": hashlib.sha256(content.encode()).hexdigest(),
                                   "sample_count": FS * SECONDS, "generator_bpm": bpm or None}
    files["manifest.json"] = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify committed samples without writing")
    args = parser.parse_args()
    folder = Path(__file__).resolve().parents[1] / "static" / "samples"
    for name, content in artifacts().items():
        path = folder / name
        if args.check:
            if not path.is_file() or path.read_bytes() != content.encode():
                raise SystemExit("Sample differs: " + name)
        else:
            folder.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content.encode())
    print("6 synthetic cases verified" if args.check else "6 synthetic cases written")


if __name__ == "__main__":
    main()
