from html import escape
from typing import Optional

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from application.database import get_db
from application.models.model_ecg_alert import ECGAlert
from application.models.model_wearer import Wearer
from application.models.model_user import User, WearerAccess
from application.services.auth_service import get_current_user, require_roles
from application.services.access_service import get_patient as require_patient, scoped_patients
from application.services.mutation_service import finish

router = APIRouter(prefix="/api/v1/wearers", tags=["patients"])




class PatientCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    patient_code: Annotated[str, Field(min_length=1, max_length=64)]
    full_name: Annotated[str, Field(min_length=1, max_length=255)]
    age: Annotated[int, Field(strict=True, ge=0, le=130)] | None = None
    gender: Annotated[str, Field(max_length=16)] | None = None
    bpm_low_threshold: Annotated[int, Field(strict=True, ge=1, le=299)] = 50
    bpm_high_threshold: Annotated[int, Field(strict=True, ge=2, le=300)] = 120
    medical_notes: Annotated[str, Field(max_length=10000)] | None = None


class PatientUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    full_name: Annotated[str, Field(min_length=1, max_length=255)] | None = None
    age: Annotated[int, Field(strict=True, ge=0, le=130)] | None = None
    gender: Annotated[str, Field(max_length=16)] | None = None
    bpm_low_threshold: Annotated[int, Field(strict=True, ge=1, le=299)] | None = None
    bpm_high_threshold: Annotated[int, Field(strict=True, ge=2, le=300)] | None = None
    medical_notes: Annotated[str, Field(max_length=10000)] | None = None


def validate_profile(data, patient=None):
    for key in ("full_name", "bpm_low_threshold", "bpm_high_threshold"):
        if key in data and data[key] is None:
            raise HTTPException(422, "Required profile field cannot be null")
    low = data.get("bpm_low_threshold", patient.bpm_low_threshold if patient else 50)
    high = data.get("bpm_high_threshold", patient.bpm_high_threshold if patient else 120)
    if low >= high:
        raise HTTPException(422, "Low BPM threshold must be less than high threshold")


def profile_dict(patient):
    return {k: v for k, v in patient.to_dict().items() if k not in {"emergency_contact", "medical_notes", "extra_data"}}


@router.get("")
def list_patients(
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    q = scoped_patients(db, current_user)
    rows = q.order_by(Wearer.created_at.desc()).all()
    return {"objects": [profile_dict(r) for r in rows], "num_results": len(rows)}


@router.post("", status_code=201)
def create_patient(
    body: PatientCreate,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    if current_user and current_user.role not in ("admin", "monitor"):
        raise HTTPException(status_code=403, detail="Chỉ monitor hoặc admin mới có quyền thêm người đeo")
    existing = db.query(Wearer).filter(Wearer.patient_code == body.patient_code).first()
    if existing:
        raise HTTPException(status_code=409, detail="patient_code already exists")
    data = body.model_dump()
    validate_profile(data)
    patient = Wearer(**data, assigned_doctor_id=current_user.id if current_user.role == "monitor" else None)
    db.add(patient)
    db.flush()
    if current_user.role == "admin":
        db.add(WearerAccess(user_id=current_user.id, patient_id=patient.id, access_level="monitor"))
    finish(db, current_user, "patient.create", patient, metadata={"changed_fields": sorted(body.model_fields_set)})
    return profile_dict(patient)


@router.patch("/{patient_id}")
def update_patient(
    patient_id: str,
    body: PatientUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    patient = db.query(Wearer).filter(Wearer.id == patient_id, Wearer.deleted.is_(False)).populate_existing().with_for_update().first()
    if not patient:
        raise HTTPException(status_code=404, detail="Wearer not found")
    if current_user.role == "wearer":
        if patient.user_id != current_user.id:
            raise HTTPException(403, "Own profile only")
        if body.model_fields_set & {"medical_notes", "bpm_low_threshold", "bpm_high_threshold"}:
            raise HTTPException(403, "Monitoring fields require scoped monitor")
    else:
        require_patient(db, current_user, patient_id, mutate=True)
    updates = body.model_dump(exclude_unset=True)
    validate_profile(updates, patient)
    for k, v in updates.items():
        setattr(patient, k, v)
    finish(db, current_user, "patient.update", patient, metadata={"changed_fields": sorted(body.model_fields_set)})
    return profile_dict(patient)


@router.delete("/{patient_id}")
def delete_patient(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    patient = db.query(Wearer).filter(Wearer.id == patient_id, Wearer.deleted.is_(False)).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Wearer not found")
    patient.deleted = True
    finish(db, current_user, "patient.delete", patient)
    return {"status": "deleted", "id": patient_id}


@router.get("/{patient_id}")
def get_patient(patient_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    patient = require_patient(db, user, patient_id)
    return profile_dict(patient)


@router.get("/{patient_id}/report", response_class=HTMLResponse)
def get_wearer_monitoring_report(patient_id: str, since: datetime | None = None, until: datetime | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Escaped browser print view; real PDF available from report.pdf."""
    patient = require_patient(db, user, patient_id)

    from application.services.report_service import report_records, audit_export, alert_measurements
    alerts = report_records(db, user, patient_id, since, until)
    rows_html = "".join(
        f"<tr><td>{escape(str(a.occurred_at or a.sampled_at or 'Không rõ thời gian gốc'))}</td>"
        f"<td><strong>{escape(a.beat_class)}</strong> - {escape(a.anomaly_type)}</td>"
        f"<td>{escape(str(measurements['bpm']))}</td><td>{escape(str(measurements['sqi_score']))}</td>"
        f"<td>{escape(str(measurements['hrv_rmssd_ms']))}</td>"
        f"<td>{escape(a.severity.upper())}</td>"
        f"<td>{escape(a.status)} ({escape(a.clinical_feedback)})</td>"
        f"<td>{escape(a.note or '')}</td></tr>"
        for a in alerts
        for measurements in (alert_measurements(db, a),)
    ) or "<tr><td colspan='8'>Chưa ghi nhận cảnh báo bất thường.</td></tr>"

    html = f"""<!DOCTYPE html><html lang="vi"><head><meta charset="UTF-8">
    <title>Báo cáo giám sát ECG - {escape(patient.full_name)}</title>
    <style>
      body {{ font-family: Arial, sans-serif; color: #111; margin: 28px; }}
      h1 {{ font-size: 20px; margin-bottom: 4px; }}
      .meta {{ background: #f3f6fa; padding: 12px; border-radius: 6px; margin: 14px 0; }}
      table {{ width: 100%; border-collapse: collapse; font-size: 13px; margin-top: 12px; }}
      th, td {{ border: 1px solid #cbd5e1; padding: 7px; text-align: left; }}
      th {{ background: #e2e8f0; }}
      .no-print {{ margin-bottom: 14px; }}
      @media print {{ .no-print {{ display: none; }} }}
    </style></head><body>
    <div class="no-print"><button onclick="window.print()">In qua trình duyệt</button></div>
    <h1>BÁO CÁO GIÁM SÁT ĐIỆN TÂM ĐỒ (ECG EDGE ALERT SYSTEM)</h1>
    <div class="meta">
      <strong>Người đeo:</strong> {escape(patient.full_name)} ({escape(patient.patient_code)}) |
      <strong>Tuổi/Giới:</strong> {patient.age or '-'} / {escape(patient.gender or '-')} |
      <strong>Ngưỡng BPM:</strong> {patient.bpm_low_threshold} – {patient.bpm_high_threshold} BPM<br/>
      <strong>Ghi chú y khoa:</strong> {escape(patient.medical_notes or '-')}
    </div>
    <h3>Lịch sử cảnh báo bất thường gần nhất ({len(alerts)} sự cố)</h3>
    <table><thead><tr>
      <th>Thời gian</th><th>Phân loại bất thường</th><th>BPM</th><th>SQI</th><th>HRV RMSSD (ms)</th><th>Mức độ</th><th>Trạng thái</th><th>Ghi chú</th>
    </tr></thead><tbody>{rows_html}</tbody></table>
    <p>Chỉ hỗ trợ nghiên cứu, không phải chẩn đoán được chứng nhận. Tối đa 100 bản ghi mỗi loại.</p>
    </body></html>"""
    audit_export(db, user, patient_id, "report.html")
    return HTMLResponse(content=html, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/{patient_id}/report.pdf")
def patient_report_pdf(patient_id: str, since: datetime | None = None, until: datetime | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from application.services.report_service import health_pdf
    return health_pdf(db, user, patient_id, since, until)


@router.get("/{patient_id}/report.csv")
def patient_report_csv(patient_id: str, since: datetime | None = None, until: datetime | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from application.services.report_service import monitoring_csv
    return monitoring_csv(db, user, patient_id, since, until)


@router.get("/{patient_id}/timeline")
def patient_timeline(patient_id: str, since: datetime | None = None, until: datetime | None = None, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from sqlalchemy import func, literal, select, union_all
    from application.models import DeviceAssignment, MonitoringSession
    from application.services.report_service import time_range
    require_patient(db, user, patient_id)
    since, until = time_range(since, until)
    specs = (
        (DeviceAssignment, "assignment", DeviceAssignment.assigned_at, literal("assigned"), None),
        (MonitoringSession, "session", MonitoringSession.started_at, MonitoringSession.status, None),
        (ECGAlert, "alert", func.coalesce(ECGAlert.occurred_at, ECGAlert.sampled_at), ECGAlert.status, ECGAlert.origin.notin_(["symptom", "sos"])),
    )
    queries = []
    for model, kind, stamp, state, published in specs:
        q = select(model.id.label("id"), literal(kind).label("kind"), stamp.label("occurred_at"), state.label("status")).where(model.patient_id == patient_id, model.deleted.is_(False))
        if published is not None:
            q = q.where(published)
        if since:
            q = q.where(stamp >= since)
        if until:
            q = q.where(stamp <= until)
        queries.append(q)
    merged = union_all(*queries).subquery()
    total = db.query(func.count()).select_from(merged).scalar()
    rows = db.execute(select(merged).order_by(merged.c.occurred_at.desc().nullslast(), merged.c.kind, merged.c.id).offset(offset).limit(limit))
    from application.services.ecg_segment_service import utc as aware
    return {"objects": [{**row._mapping, "occurred_at": aware(row.occurred_at).isoformat() if row.occurred_at else None} for row in rows], "total": total, "offset": offset}
