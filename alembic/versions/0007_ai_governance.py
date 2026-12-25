"""Verified model provenance and private, persistent ECG analysis jobs."""

import re

from alembic import context, op
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0007_ai_governance"
down_revision = "0006_clinical"
branch_labels = None
depends_on = None

TABLE = "ai_analysis_jobs"
STATE_CHECK = "state IN ('queued','running','completed','failed','cancelled')"
PG_STATE_CHECK = "state::text = ANY (ARRAY['queued'::character varying, 'running'::character varying, 'completed'::character varying, 'failed'::character varying, 'cancelled'::character varying]::text[])"


def governance_metadata():
    metadata = sa.MetaData()
    for name in ("users", "patients", "monitoring_sessions"):
        sa.Table(name, metadata, sa.Column("id", sa.String(36), primary_key=True))
    json_type = sa.JSON().with_variant(JSONB(), "postgresql")
    sa.Table(TABLE, metadata,
        sa.Column("owner_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("patient_id", sa.String(36), sa.ForeignKey("patients.id"), index=True),
        sa.Column("session_id", sa.String(36), sa.ForeignKey("monitoring_sessions.id"), index=True),
        sa.Column("state", sa.String(16), nullable=False, index=True),
        sa.Column("input_json", json_type, nullable=False),
        sa.Column("result_json", json_type),
        sa.Column("error_code", sa.String(64)),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(STATE_CHECK, name="ck_ai_analysis_job_state"),
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted", sa.Boolean(), nullable=False))
    return metadata


def validate_existing(bind, metadata):
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    if TABLE in tables:
        def include_object(obj, name, kind, reflected, compare_to):
            return (name if kind == "table" else obj.table.name) == TABLE
        if compare_metadata(MigrationContext.configure(bind, opts={
            "include_object": include_object, "compare_server_default": True,
        }), metadata):
            raise RuntimeError("Incompatible AI governance job schema")
        checks = inspector.get_check_constraints(TABLE)
        expected = PG_STATE_CHECK if bind.dialect.name == "postgresql" else STATE_CHECK
        tokens = lambda sql: re.findall(r"'(?:''|[^'])*'|<>|!=|>=|<=|[A-Za-z_][A-Za-z_0-9]*|[0-9]+|[^\s]", str(sql))
        if len(checks) != 1 or checks[0]["name"] != "ck_ai_analysis_job_state" or tokens(checks[0]["sqltext"]) != tokens(expected):
            raise RuntimeError("Incompatible AI governance job CHECK")
        for fk in inspector.get_foreign_keys(TABLE):
            if fk.get("referred_schema") is not None or any((fk.get("options", {}).get(key) or "NO ACTION").upper() != "NO ACTION" for key in ("ondelete", "onupdate")):
                raise RuntimeError("Incompatible AI governance job foreign key")
        if any(index.get("dialect_options", {}).get(f"{bind.dialect.name}_where") is not None for index in inspector.get_indexes(TABLE)):
            raise RuntimeError("Incompatible AI governance job index predicate")
    column = next((c for c in inspector.get_columns("ai_models") if c["name"] == "provenance_json"), None) if "ai_models" in tables else None
    if column is not None:
        expected_column = sa.Column("provenance_json", sa.JSON().with_variant(JSONB(), "postgresql"))
        if not column["nullable"] or column.get("default") is not None or MigrationContext.configure(bind).impl.compare_type(sa.Column("provenance_json", column["type"]), expected_column):
            raise RuntimeError("Incompatible AI governance provenance column")
    return column is None


def upgrade():
    if context.is_offline_mode():
        raise RuntimeError("AI governance adoption requires an online connection")
    bind = op.get_bind()
    metadata = governance_metadata()
    needs_column = validate_existing(bind, metadata)
    metadata.create_all(bind, tables=[metadata.tables[TABLE]], checkfirst=True)
    if needs_column:
        op.add_column("ai_models", sa.Column("provenance_json", sa.JSON().with_variant(JSONB(), "postgresql")))


def downgrade():
    raise RuntimeError("AI governance migration is forward-only; restore a verified backup to roll back")
