"""Remove clinic workflows; retain ECG identity, evidence and session history."""
from alembic import context, op
import sqlalchemy as sa

revision = "0008_monitoring_scope"
down_revision = "0007_ai_governance"
branch_labels = None
depends_on = None

CLINIC_TABLES = ("prescriptions", "clinical_encounters", "appointments", "medical_services")


def upgrade():
    bind = op.get_bind()
    names = set(sa.inspect(bind).get_table_names())
    tables = [name for name in CLINIC_TABLES if name in names]
    populated = [name for name in tables if bind.execute(sa.text(f'SELECT 1 FROM "{name}" LIMIT 1')).first()]
    if populated and context.get_x_argument(as_dictionary=True).get("remove_clinic_data") != "true":
        raise RuntimeError("Clinic tables contain data. Back up first, then explicitly use migrate --remove-clinic-data; ECG data is preserved.")
    if bind.dialect.name == "sqlite":
        # Both ends of the former appointment/encounter cycle are removed in this transaction.
        bind.execute(sa.text("PRAGMA defer_foreign_keys=ON"))
    elif "appointments" in names:
        for fk in sa.inspect(bind).get_foreign_keys("appointments"):
            if fk["referred_table"] == "clinical_encounters":
                op.drop_constraint(fk["name"], "appointments", type_="foreignkey")
    for name in tables:
        op.drop_table(name)
    for old, new in (("doctor", "monitor"), ("patient", "wearer"), ("relative", "viewer")):
        bind.execute(sa.text("UPDATE users SET role=:new, token_version=token_version+1 WHERE role=:old"), {"new": new, "old": old})
    bind.execute(sa.text("UPDATE patient_access SET access_level='monitor' WHERE access_level='physician'"))


def downgrade():
    raise RuntimeError("Removed clinic records cannot be reconstructed. Restore the pre-upgrade backup instead.")
