"""Private, escaped, Unicode research reports; never load client resources."""
import csv
import io
import math
from datetime import timezone
from html import escape
from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import Response
from reportlab.graphics.shapes import Drawing, PolyLine
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate
from sqlalchemy import func

from application.models import ECGAlert, ECGIngestEvent, ECGSegment
from application.models.model_user import AuditLog
from application.services.access_service import get_patient
from application.services.ecg_segment_service import read_waveform

FONT_PATH = Path(__file__).resolve().parents[1] / "assets/fonts/DejaVuSans.ttf"
pdfmetrics.registerFont(TTFont("ECGUnicode", str(FONT_PATH)))
STYLE = ParagraphStyle("ECGUnicode", fontName="ECGUnicode", fontSize=10, leading=15, spaceAfter=7, splitLongWords=True, wordWrap="CJK")


def utc_filter(value):
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        raise HTTPException(422, "Timezone-aware filter required")
    try:
        return value.astimezone(timezone.utc)
    except (ValueError, OverflowError) as exc:
        raise HTTPException(422, "Date outside supported range") from exc


def time_range(since, until):
    since, until = utc_filter(since), utc_filter(until)
    if since and until and since > until:
        raise HTTPException(422, "Invalid time interval")
    return since, until


def ranged(query, column, since, until):
    if since:
        query = query.filter(column >= since)
    if until:
        query = query.filter(column <= until)
    return query


def report_records(db, user, patient_id, since=None, until=None):
    get_patient(db, user, patient_id)
    since, until = time_range(since, until)
    stamp = func.coalesce(ECGAlert.occurred_at, ECGAlert.sampled_at)
    query = db.query(ECGAlert).filter_by(patient_id=patient_id, deleted=False).filter(ECGAlert.origin.notin_(["symptom", "sos"]))
    return ranged(query, stamp, since, until).order_by(stamp.desc().nullslast(), ECGAlert.id).limit(100).all()


def audit_export(db, user, patient_id, action):
    # Recheck current grant immediately before returning any generated document.
    db.expire_all()
    get_patient(db, user, patient_id)
    try:
        db.add(AuditLog(actor_username=user.username, actor_role=user.role, action=action, resource_type="wearer", resource_id=patient_id, metadata_json={"changed_fields": []}))
        db.commit()
    except Exception:
        db.rollback()
        raise


def paragraph(value):
    text = str(value) if value is not None else "Không có dữ liệu"
    text = "".join(c for c in text if c in "\n\t" or ord(c) >= 32)
    return Paragraph(escape(text).replace("\n", "<br/>"), STYLE)


def pdf_bytes(lines):
    buf = io.BytesIO()
    story = [item if isinstance(item, Drawing) else paragraph(item) for item in lines]
    SimpleDocTemplate(buf, title="ECG monitoring research report", author="ECG Edge Alert", pagesize=(595.28, 841.89), leftMargin=40, rightMargin=40, topMargin=40, bottomMargin=40).build(story)
    return buf.getvalue()


def pdf_response(data):
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": 'attachment; filename="ecg_monitoring_report.pdf"', "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})






def alert_measurements(db, row):
    """Original analysis evidence excludes ambiguous Edge defaults and later snapshots."""
    missing = "Chưa có dữ liệu đo"
    values = {}
    if row.origin in ("ai", "rule") and row.ingest_event_id:
        event = db.query(ECGIngestEvent).filter_by(id=row.ingest_event_id, patient_id=row.patient_id, session_id=row.session_id, deleted=False).first()
        if event and event.stream_kind in ("alert", "raw"):
            result = event.response_json or {}
            original = result.get("alert") if event.stream_kind == "raw" else result
            if isinstance(original, dict) and original.get("id") == row.id and original.get("patient_id") == row.patient_id and original.get("session_id") == row.session_id:
                values = dict(original)
                # ponytail: Edge SQI=1 lacks explicit-field provenance; show unavailable until receipts retain it.
                if event.stream_kind == "alert" and values.get("sqi_score") == 1:
                    values.pop("sqi_score")
    return {key: value if type(value := values.get(key)) in (int, float) and math.isfinite(value) else missing for key in ("bpm", "sqi_score", "hrv_rmssd_ms")}


def alert_lines(db, row):
    segment = db.query(ECGSegment).filter_by(id=row.segment_id, patient_id=row.patient_id, session_id=row.session_id, deleted=False).first() if row.segment_id else None
    analysis = (segment.analysis_json or {}) if segment else {}
    model_version = analysis.get("model_version", "Không được lưu")
    measurements = alert_measurements(db, row)
    lines = [f"Cảnh báo {row.id}; thời gian gốc: {row.occurred_at or row.sampled_at or 'Không rõ'}; nhận: {row.received_at or 'Không rõ'}", f"Nguồn sự kiện: {row.origin}; nguồn sóng: {analysis.get('source', 'Không được lưu')}; model: {model_version}; backend mô hình: {analysis.get('model_backend', 'Không được lưu')}; xử lý: {row.processing_mode}", f"{row.anomaly_type}; mức: {row.severity}; BPM: {measurements['bpm']}; SQI: {measurements['sqi_score']}; HRV RMSSD: {measurements['hrv_rmssd_ms']}; session: {row.session_id or 'Không có'}"]
    if any(type(value) in (int, float) for value in measurements.values()):
        lines.append(f"Nguồn chỉ số: kết quả gốc từ ECG collector {row.ingest_event_id}.")
    samples = None
    if segment:
        lines.append(f"ECG snapshot/segment: {segment.state}; số mẫu: {segment.sample_count}; tần số: {segment.sample_rate_hz} Hz; đơn vị: {segment.unit}; thời gian mẫu: {segment.sampled_at}")
        if segment.state == "ready":
            try:
                samples, _ = read_waveform(segment)
            except HTTPException:
                lines.append("Dữ liệu sóng không khả dụng: tệp thiếu hoặc kiểm tra toàn vẹn thất bại.")
        else:
            lines.append(f"Chưa có sóng thực: {segment.missing_reason or segment.state}.")
    elif row.waveform_json:
        samples = row.waveform_json[:10800]
        lines.append(f"Sóng lịch sử có lưu: {len(samples)} mẫu, {row.sample_rate_hz} Hz; không suy diễn snapshot 20 giây.")
    else:
        lines.append("Không có ECG snapshot/segment thực; không vẽ sóng giả.")
    if samples and len(samples) > 1 and all(isinstance(v, (int, float)) and math.isfinite(v) for v in samples):
        step = max(1, math.ceil(len(samples) / 1000))
        values = list(enumerate(samples))[::step]
        low, high = min(samples), max(samples)
        span = high - low or 1
        points = [(i / (len(samples)-1) * 490, 10 + (v-low)/span*90) for i, v in values]
        drawing = Drawing(500, 115)
        drawing.add(PolyLine(points, strokeWidth=.6))
        lines.append(drawing)
        lines.append(f"Biểu diễn mẫu thực, có giảm mẫu hiển thị; min={low:g}, max={high:g} mV.")
    return lines


DISCLAIMER = "Công cụ nghiên cứu, không thay chẩn đoán chuyên môn. Không có cảnh báo không chứng minh sức khỏe bình thường. Thời gian lưu UTC."


def health_pdf(db, user, patient_id, since=None, until=None):
    patient = get_patient(db, user, patient_id)
    alerts = report_records(db, user, patient_id, since, until)
    lines = ["BÁO CÁO GIÁM SÁT ĐIỆN TÂM ĐỒ", DISCLAIMER, f"Người đeo: {patient.full_name} ({patient.patient_code})", f"Khoảng thời gian gốc: {since or 'Không giới hạn'} đến {until or 'Không giới hạn'}. Tối đa 100 cảnh báo mới nhất."]
    if not alerts:
        lines.append("Không có cảnh báo trong phạm vi; điều này không xác nhận sức khỏe bình thường.")
    for row in alerts:
        lines.extend(alert_lines(db, row))
    data = pdf_bytes(lines)
    audit_export(db, user, patient_id, "report.pdf")
    return pdf_response(data)


def monitoring_csv(db, user, patient_id, since=None, until=None):
    from application.controllers.api_alert import csv_cell
    alerts = report_records(db, user, patient_id, since, until)
    buffer = io.StringIO()
    buffer.write("\ufeff")
    writer = csv.writer(buffer)
    writer.writerow(["kind", "id", "original_time", "status", "review_note"])
    for row in alerts:
        writer.writerow([csv_cell(v) for v in ("alert", row.id, row.occurred_at or row.sampled_at or "unknown", row.status, row.note or "")])
    data = buffer.getvalue()
    audit_export(db, user, patient_id, "report.csv")
    return Response(data, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="ecg_monitoring_report.csv"', "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})
