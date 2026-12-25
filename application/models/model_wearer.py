from sqlalchemy import Column, ForeignKey, Integer, String, Text

from application.database import Base
from application.models.base import CommonModelMixin, JSONVariant


class Wearer(CommonModelMixin, Base):
    # ponytail: keep legacy storage identifiers for queued ECG; use a coordinated transport migration before renaming columns.
    __tablename__ = "patients"

    patient_code = Column(String(64), unique=True, nullable=False, index=True)
    full_name = Column(String(255), nullable=False)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=True, unique=True)
    assigned_doctor_id = Column(String(36), ForeignKey("users.id"), nullable=True, index=True)
    age = Column(Integer, nullable=True)
    gender = Column(String(16), nullable=True)
    emergency_contact = Column(String(255), nullable=True)
    bpm_low_threshold = Column(Integer, default=50, nullable=False)
    bpm_high_threshold = Column(Integer, default=120, nullable=False)
    medical_notes = Column(Text, nullable=True)
    extra_data = Column(JSONVariant, default=dict, nullable=True)
