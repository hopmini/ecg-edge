"""Tiền xử lý tín hiệu ECG chuẩn y khoa: lọc nhiễu, SQI (chống báo động giả), Pan-Tompkins & HRV."""

from typing import Dict, List, Optional, Tuple

import numpy as np
from scipy.signal import butter, filtfilt, find_peaks, iirnotch, welch

BEAT_WINDOW_SIZE = 187  # Chuẩn MIT-BIH (~0.52s ở 360Hz)


def bandpass_filter(
    signal: np.ndarray,
    fs: int = 360,
    lowcut: float = 0.5,
    highcut: float = 40.0,
    order: int = 3,
) -> np.ndarray:
    """Lọc thông dải loại nhiễu đường cơ sở (<0.5Hz) và nhiễu cơ/cao tần (>40Hz)."""
    if len(signal) < 15:
        return signal.astype(np.float32)
    nyq = 0.5 * fs
    low = max(lowcut / nyq, 1e-4)
    high = min(highcut / nyq, 0.99)
    b, a = butter(order, [low, high], btype="band")
    return filtfilt(b, a, signal).astype(np.float32)


def notch_filter(
    signal: np.ndarray, fs: int = 360, freq: float = 50.0, q: float = 30.0
) -> np.ndarray:
    """Lọc chặn dải loại nhiễu lưới điện 50Hz."""
    if len(signal) < 15 or freq >= 0.5 * fs:
        return signal.astype(np.float32)
    b, a = iirnotch(w0=freq / (0.5 * fs), Q=q)
    return filtfilt(b, a, signal).astype(np.float32)


def preprocess_ecg(raw_signal: List[float], fs: int = 360) -> np.ndarray:
    arr = np.asarray(raw_signal, dtype=np.float32)
    if arr.size == 0:
        return arr
    arr = np.nan_to_num(arr, nan=0.0, posinf=0.0, neginf=0.0)
    arr = arr - np.mean(arr)
    filtered = bandpass_filter(arr, fs=fs)
    filtered = notch_filter(filtered, fs=fs)
    return filtered


def compute_sqi(raw_signal: List[float], filtered_signal: np.ndarray, fs: int = 360) -> Tuple[float, str]:
    """Đánh giá Chỉ số Chất lượng Tín hiệu (Signal Quality Index: 0.0 - 1.0).

    Phát hiện 3 lỗi phổ biến trên thiết bị đeo:
    1. Tuột điện cực (Lead-off / Flatline): phương sai cực nhỏ.
    2. Bão hòa tín hiệu (Clipping / Saturation).
    3. Nhiễu vận động / nhiễu cơ tần số cao (>40Hz so với băng QRS 5-15Hz).
    """
    arr = np.asarray(raw_signal, dtype=np.float32)
    if arr.size < max(30, int(0.5 * fs)):
        return 0.0, "poor"

    std_raw = float(np.std(arr))
    ptp_raw = float(np.ptp(arr))

    # 1. Tuột điện cực / tín hiệu phẳng
    if std_raw < 0.02 or ptp_raw < 0.08:
        return 0.05, "poor"

    # 2. Tỷ lệ mẫu chạm ngưỡng bão hòa biên độ
    max_abs = float(np.max(np.abs(arr)))
    if max_abs > 1e-6:
        sat_ratio = float(np.mean(np.abs(arr) >= 0.995 * max_abs))
        if sat_ratio > 0.25:
            return 0.15, "poor"

    # 3. Tỷ số năng lượng phổ băng QRS (5-15Hz) trên tổng năng lượng (0.5-100Hz)
    nperseg = min(len(arr), max(64, fs))
    freqs, psd = welch(arr - np.mean(arr), fs=fs, nperseg=nperseg)
    total_power = float(np.sum(psd[(freqs >= 0.5) & (freqs <= min(100.0, fs * 0.49))]))
    qrs_power = float(np.sum(psd[(freqs >= 2.0) & (freqs <= 25.0)]))
    hf_noise_power = float(np.sum(psd[(freqs >= 45.0) & (freqs <= min(100.0, fs * 0.49))]))

    if total_power <= 1e-9:
        return 0.1, "poor"

    qrs_ratio = qrs_power / total_power
    hf_ratio = hf_noise_power / total_power

    # Điểm SQI tổng hợp [0, 1]
    score = min(1.0, max(0.0, 0.25 + 0.85 * qrs_ratio - 0.75 * hf_ratio))
    # Kiểm tra thêm tín hiệu sau lọc có biên độ đỉnh hợp lý không
    if float(np.ptp(filtered_signal)) < 0.12:
        score = min(score, 0.25)

    score = round(score, 3)
    if score >= 0.7:
        status = "good"
    elif score >= 0.4:
        status = "fair"
    else:
        status = "poor"
    return score, status


def detect_r_peaks(filtered_signal: np.ndarray, fs: int = 360) -> List[int]:
    """Phát hiện đỉnh R theo Pan-Tompkins cải tiến (kết hợp năng lượng đạo hàm + biên độ cho PVC rộng)."""
    n = len(filtered_signal)
    if n < max(30, int(0.3 * fs)):
        return []

    diff = np.diff(filtered_signal, prepend=filtered_signal[0])
    diff_energy = diff ** 2
    amp_energy = filtered_signal ** 2
    if np.max(diff_energy) > 1e-8:
        diff_energy = diff_energy / np.max(diff_energy)
    if np.max(amp_energy) > 1e-8:
        amp_energy = amp_energy / np.max(amp_energy)
    combined = 0.65 * diff_energy + 0.35 * amp_energy

    win = max(1, int(0.12 * fs))
    integrated = np.convolve(combined, np.ones(win, dtype=np.float32) / win, mode="same")

    min_distance = max(1, int(0.25 * fs))
    threshold = float(np.mean(integrated) + 0.4 * np.std(integrated))
    if threshold <= 0:
        return []

    coarse_peaks, _ = find_peaks(integrated, distance=min_distance, height=threshold)

    search_radius = max(1, int(0.06 * fs))
    refined: List[int] = []
    for p in coarse_peaks:
        start = max(0, int(p) - search_radius)
        end = min(n, int(p) + search_radius + 1)
        local_idx = start + int(np.argmax(np.abs(filtered_signal[start:end])))
        if not refined or (local_idx - refined[-1]) >= min_distance:
            refined.append(local_idx)
    return refined


def compute_bpm(r_peaks: List[int], fs: int = 360) -> Optional[float]:
    if len(r_peaks) < 2:
        return None
    rr_intervals = np.diff(r_peaks) / float(fs)
    valid_rr = rr_intervals[(rr_intervals >= 0.25) & (rr_intervals <= 2.5)]
    if len(valid_rr) == 0:
        return None
    mean_rr = float(np.mean(valid_rr))
    return round(60.0 / mean_rr, 1)


def compute_hrv(r_peaks: List[int], fs: int = 360) -> Dict:
    """Tính các chỉ số Biến thiên Nhịp tim (HRV) miền thời gian: Mean RR, SDNN, RMSSD, pNN50."""
    if len(r_peaks) < 3:
        return {
            "mean_rr_ms": None,
            "sdnn_ms": None,
            "rmssd_ms": None,
            "pnn50_pct": None,
            "afib_suspect": False,
        }

    rr_ms = (np.diff(r_peaks) / float(fs)) * 1000.0
    valid_rr = rr_ms[(rr_ms >= 250.0) & (rr_ms <= 2500.0)]
    if len(valid_rr) < 2:
        return {
            "mean_rr_ms": None,
            "sdnn_ms": None,
            "rmssd_ms": None,
            "pnn50_pct": None,
            "afib_suspect": False,
        }

    diff_rr = np.diff(valid_rr)
    mean_rr = round(float(np.mean(valid_rr)), 1)
    sdnn = round(float(np.std(valid_rr, ddof=1)) if len(valid_rr) > 1 else 0.0, 1)
    rmssd = round(float(np.sqrt(np.mean(diff_rr ** 2))), 1)
    pnn50 = round(float(np.mean(np.abs(diff_rr) > 50.0) * 100.0), 1)

    # Nghi ngờ rung nhĩ (AFib) khi RR biến thiên đột ngột mạnh kèm nhịp nhanh
    afib_suspect = bool(rmssd > 130.0 and pnn50 >= 60.0 and mean_rr < 700.0 and len(valid_rr) >= 4)
    return {
        "mean_rr_ms": mean_rr,
        "sdnn_ms": sdnn,
        "rmssd_ms": rmssd,
        "pnn50_pct": pnn50,
        "afib_suspect": afib_suspect,
    }


def segment_beats(
    filtered_signal: np.ndarray,
    r_peaks: List[int],
    window_size: int = BEAT_WINDOW_SIZE,
) -> Tuple[List[np.ndarray], List[int]]:
    """Cắt cửa sổ cố định 187 mẫu quanh từng đỉnh R và chuẩn hóa [0, 1] cho 1D-CNN."""
    n = len(filtered_signal)
    half_left = window_size // 3
    half_right = window_size - half_left

    beats: List[np.ndarray] = []
    valid_peaks: List[int] = []

    for r in r_peaks:
        start = r - half_left
        end = r + half_right
        if start < 0 or end > n:
            continue
        seg = filtered_signal[start:end].astype(np.float32)
        seg_min = float(np.min(seg))
        seg_max = float(np.max(seg))
        denom = seg_max - seg_min
        if denom > 1e-6:
            seg = (seg - seg_min) / denom
        else:
            seg = np.zeros_like(seg)
        beats.append(seg)
        valid_peaks.append(r)

    return beats, valid_peaks


def analyze_window(raw_signal: List[float], fs: int = 360) -> Dict:
    filtered = preprocess_ecg(raw_signal, fs=fs)
    sqi_score, sqi_status = compute_sqi(raw_signal, filtered, fs=fs)
    r_peaks = detect_r_peaks(filtered, fs=fs) if sqi_status != "poor" else []
    bpm = compute_bpm(r_peaks, fs=fs) if r_peaks else None
    hrv = compute_hrv(r_peaks, fs=fs) if r_peaks else compute_hrv([], fs=fs)
    beats, valid_peaks = segment_beats(filtered, r_peaks) if r_peaks else ([], [])
    return {
        "filtered": filtered,
        "sqi_score": sqi_score,
        "sqi_status": sqi_status,
        "r_peaks": r_peaks,
        "valid_peaks": valid_peaks,
        "bpm": bpm,
        "hrv": hrv,
        "beats": beats,
    }
