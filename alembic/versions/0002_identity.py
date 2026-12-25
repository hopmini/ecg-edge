"""Link patient identities and support immediate token/grant revocation."""

from alembic import context, op
import sqlalchemy as sa

revision = "0002_identity"
down_revision = "0001_legacy"
branch_labels = None
depends_on = None


def upgrade():
    if context.is_offline_mode():
        raise RuntimeError("Identity adoption requires an online connection to inspect the existing schema")
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    duplicates = bind.execute(sa.text(
        "SELECT 1 FROM patient_access GROUP BY user_id, patient_id HAVING COUNT(*) > 1 LIMIT 1"
    )).first()
    if duplicates:
        raise RuntimeError("Duplicate patient grants require reconciliation before identity migration")
    user_columns = {column["name"] for column in inspector.get_columns("users")}
    if "token_version" not in user_columns:
        op.add_column("users", sa.Column("token_version", sa.Integer(), nullable=False, server_default="0"))

    patient_columns = {column["name"] for column in inspector.get_columns("patients")}
    foreign_keys = {tuple(item["constrained_columns"]) for item in inspector.get_foreign_keys("patients")}
    unique_columns = {tuple(item["column_names"]) for item in inspector.get_unique_constraints("patients")}
    indexes = {item["name"] for item in inspector.get_indexes("patients")}
    with op.batch_alter_table("patients") as batch:
        for name in ("user_id", "assigned_doctor_id"):
            if name not in patient_columns:
                batch.add_column(sa.Column(name, sa.String(36), nullable=True))
            if (name,) not in foreign_keys:
                batch.create_foreign_key(f"fk_patients_{name}_users", "users", [name], ["id"])
        if ("user_id",) not in unique_columns:
            batch.create_unique_constraint("uq_patients_user_id", ["user_id"])
        if "ix_patients_assigned_doctor_id" not in indexes:
            batch.create_index("ix_patients_assigned_doctor_id", ["assigned_doctor_id"])

    unique_grants = {tuple(item["column_names"]) for item in inspector.get_unique_constraints("patient_access")}
    if ("user_id", "patient_id") not in unique_grants:
        with op.batch_alter_table("patient_access") as batch:
            batch.create_unique_constraint("uq_patient_access_user_patient", ["user_id", "patient_id"])


def downgrade():
    # Removing identity columns destroys account links; restoration uses a DB backup.
    raise RuntimeError("Identity migration is forward-only; restore a verified backup to roll back")
