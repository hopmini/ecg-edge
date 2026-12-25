"""On-demand research explanation. Never creates or changes an ECG alert."""
from collections import Counter, OrderedDict
import json
import math
import threading
import time
from typing import Annotated

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from application.config import Config

_lock = threading.Lock()
_recent = OrderedDict()
_slots = threading.BoundedSemaphore(2)
Text = Annotated[str, Field(min_length=1, max_length=1600)]


class ECGExplanation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: Text
    evidence: list[Text] = Field(min_length=1, max_length=6)
    suggested_checks: list[Text] = Field(min_length=1, max_length=5)
    limitations: list[Text] = Field(min_length=1, max_length=5)


_SYSTEM = """Bạn là trợ lý giải thích ECG cho đồ án nghiên cứu, trả lời tiếng Việt.
Chỉ giải thích bằng chứng JSON được cung cấp; không có sóng thô hay bệnh sử.
Không chẩn đoán, khẳng định sức khỏe bình thường, kê thuốc hoặc đề nghị điều trị.
Không tạo, hủy, hạ mức hay thay đổi cảnh báo. Cảnh báo gốc do CNN/luật quyết định.
Phân biệt luật BPM/SQI/HRV với CNN hình thái nhịp N/S/V/F/Q. Điểm softmax không
phải xác suất bệnh. CNN nghiên cứu có recall S/F/Q bằng 0 trên tập test đã lưu;
nhãn N không loại trừ bệnh. Nêu thiếu dữ liệu, chất lượng kém và nguồn synthetic.
Tín hiệu kém chỉ cho phép kiểm tra cảm biến/thu lại, không suy ra bệnh tim.
Không diễn giải HRV ngắn hạn thành rung nhĩ. Nếu cảnh báo nghiêm trọng, khuyến
nghị người có chuyên môn kiểm tra bản ECG; nếu có đau ngực, khó thở hoặc ngất
thì cần hỗ trợ y tế khẩn cấp. Không tự suy ra người đeo có những triệu chứng đó.
Trả JSON đúng 4 khóa: summary (chuỗi), evidence (mảng chuỗi), suggested_checks
(mảng chuỗi), limitations (mảng chuỗi). Ngắn gọn, mỗi mảng 1–5 mục.
Tất cả giá trị chuỗi phải bằng tiếng Việt có dấu; chỉ tên khóa giữ tiếng Anh."""


def groq_status():
    return {"configured": bool(Config.GROQ_API_KEY), "provider": "groq",
            "model": Config.GROQ_MODEL, "advisory_only": True,
            "connection_verified": False}


def _number(value, low=0, high=10000):
    return round(float(value), 3) if isinstance(value, (float, int)) and not isinstance(value, bool) and math.isfinite(value) and low <= value <= high else None


def explanation_evidence(result):
    """Allowlist only numeric metrics/enums; never send IDs, notes or waveforms."""
    diagnosis, hrv = result.get("diagnosis") or {}, result.get("hrv") or {}
    counts = Counter(p.get("beat_class") for p in result.get("beats_predictions", [])[:2000]
                     if p.get("beat_class") in ("N", "S", "V", "F", "Q"))
    beat = diagnosis.get("beat_class")
    severity = diagnosis.get("severity")
    source = (result.get("input") or {}).get("source")
    backend = result.get("backend")
    return {"bpm": _number(result.get("bpm"), high=400),
            "sqi": _number(result.get("sqi_score"), high=1),
            "hrv_sdnn_ms": _number(hrv.get("sdnn_ms")), "hrv_rmssd_ms": _number(hrv.get("rmssd_ms")),
            "sample_count": _number(result.get("sample_count"), high=216000),
            "sample_rate_hz": 360, "beat_counts": dict(counts),
            "alert_class": beat if beat in ("N", "S", "V", "F", "Q", "BRADY", "TACHY", "AFIB_SUSPECT", "POOR_SIGNAL") else None,
            "original_severity": severity if severity in ("info", "warning", "critical") else None,
            "backend": backend if backend in ("onnxruntime", "heuristic_fallback", "not_run") else "unknown",
            "source": source if source in ("synthetic", "synthetic_preset", "uploaded") else "unknown",
            "confidence_calibrated": False, "research_only": True}


def explain_ecg(result, actor_id):
    if not Config.GROQ_API_KEY:
        raise HTTPException(503, "Chưa cấu hình GROQ_API_KEY trên backend.")
    # ponytail: one API process; use shared rate limits before running multiple API workers.
    with _lock:
        now = time.monotonic()
        if now - _recent.get(actor_id, -float("inf")) < 10:
            raise HTTPException(429, "Chờ 10 giây giữa hai lần phân tích Groq.", headers={"Retry-After": "10"})
        if not _slots.acquire(blocking=False):
            raise HTTPException(429, "Groq đang bận, thử lại sau.")
        _recent[actor_id] = now
        _recent.move_to_end(actor_id)
        while len(_recent) > 1024:
            _recent.popitem(last=False)
    try:
        evidence = explanation_evidence(result)
        with httpx.Client(timeout=httpx.Timeout(25, connect=5), follow_redirects=False) as client:
            with client.stream("POST", "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": "Bearer " + Config.GROQ_API_KEY},
                    json={"model": Config.GROQ_MODEL, "temperature": 0.1, "max_tokens": 2048,
                          **({"reasoning_effort": "low"} if Config.GROQ_MODEL.startswith("openai/gpt-oss-") else {}),
                          "response_format": {"type": "json_object"},
                          "messages": [{"role": "system", "content": _SYSTEM},
                                       {"role": "user", "content": "Giải thích bằng tiếng Việt có dấu, trả JSON theo schema. Dữ liệu ECG:\n" + json.dumps(evidence, allow_nan=False)}]}) as response:
                if response.status_code in (401, 403):
                    raise HTTPException(503, "Groq từ chối key hoặc quyền truy cập model. Kiểm tra cấu hình backend.")
                if response.status_code == 429:
                    raise HTTPException(429, "Groq hết hạn mức hoặc giới hạn tốc độ. Thử lại sau.")
                if response.status_code != 200:
                    raise HTTPException(502, "Groq chưa trả kết quả. Kiểm tra model và trạng thái dịch vụ.")
                blob = bytearray()
                for chunk in response.iter_bytes(chunk_size=4096):
                    blob.extend(chunk)
                    if len(blob) > 65536:
                        raise ValueError("oversized_response")
        completion = json.loads(blob)["choices"][0]
        if completion.get("finish_reason") != "stop":
            raise ValueError("incomplete_response")
        parsed = ECGExplanation.model_validate_json(completion["message"]["content"])
        return {"provider": "groq", "model": Config.GROQ_MODEL, "advisory_only": True,
                "alert_decision_changed": False, "evidence_sent": evidence, "explanation": parsed.model_dump(),
                "notice": "Nội dung do Groq tạo, có thể sai. Chỉ hỗ trợ nghiên cứu; không thay chẩn đoán hoặc quyết định cảnh báo gốc."}
    except httpx.TimeoutException:
        raise HTTPException(504, "Groq phản hồi quá chậm. Cảnh báo gốc vẫn được giữ.") from None
    except httpx.HTTPError:
        raise HTTPException(502, "Không kết nối được Groq. Cảnh báo gốc vẫn được giữ.") from None
    except (ValueError, KeyError, IndexError, TypeError, AttributeError, ValidationError):
        raise HTTPException(502, "Kết quả Groq không hợp lệ hoặc chưa đầy đủ. Không dùng làm kết luận.") from None
    finally:
        _slots.release()
