"""Physician encounters, immutable prescription revisions and follow-up identity."""

import re

from alembic import context, op
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0006_clinical"
down_revision = "0005_triage"
branch_labels = None
depends_on = None

NEW_TABLES = ("clinical_encounters", "prescriptions")
FOLLOWUP_COLUMNS = {"origin_encounter_id", "follow_up_operation_id"}
CHECKS = {
    "clinical_encounters": {"ck_encounter_status": "status IN ('draft','in_progress','completed')", "ck_encounter_version": "version >= 1"},
    "prescriptions": {"ck_prescription_status": "status IN ('draft','issued','cancelled')", "ck_prescription_revision": "revision >= 1"},
}
CURRENT_PREDICATE = "status = 'issued' AND superseded_at IS NULL AND deleted = false"
PG_EXPRESSIONS = {
    "ck_encounter_status": "status::text = ANY (ARRAY['draft'::character varying, 'in_progress'::character varying, 'completed'::character varying]::text[])",
    "ck_prescription_status": "status::text = ANY (ARRAY['draft'::character varying, 'issued'::character varying, 'cancelled'::character varying]::text[])",
    "uq_prescription_current": "(((status)::text = 'issued'::text) AND (superseded_at IS NULL) AND (deleted = false))",
}


def clinical_metadata():
    """Frozen schema; external FK stubs avoid following future reference cycles."""
    metadata = sa.MetaData()
    for name in ("patients", "users", "appointments", "ecg_alerts", "symptom_logs"):
        sa.Table(name, metadata, sa.Column("id", sa.String(36), primary_key=True))

    def common():
        return [sa.Column("id", sa.String(36), primary_key=True),
                sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, index=True),
                sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
                sa.Column("deleted", sa.Boolean(), nullable=False)]

    def ref(name, target, *, nullable=True, index=False):
        return sa.Column(name, sa.String(36), sa.ForeignKey(f"{target}.id"), nullable=nullable, index=index)

    json_type = sa.JSON().with_variant(JSONB(), "postgresql")
    encounter = sa.Table("clinical_encounters", metadata,
        ref("patient_id", "patients", nullable=False, index=True),
        ref("doctor_id", "users", nullable=False, index=True),
        ref("appointment_id", "appointments"), ref("alert_id", "ecg_alerts", index=True),
        ref("symptom_id", "symptom_logs"),
        sa.Column("status", sa.String(16), nullable=False),
        *(sa.Column(name, sa.Text()) for name in ("chief_complaint", "history", "exam", "conclusion", "advice", "monitoring_plan")),
        sa.Column("follow_up_date", sa.Date()),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        ref("completed_by", "users"),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("amendments", json_type, nullable=False),
        sa.UniqueConstraint("appointment_id", name="uq_encounter_appointment"),
        *(sa.CheckConstraint(sql, name=name) for name, sql in CHECKS["clinical_encounters"].items()),
        *common())
    prescriptions = sa.Table("prescriptions", metadata,
        ref("encounter_id", encounter.name, nullable=False, index=True),
        ref("patient_id", "patients", nullable=False, index=True),
        ref("doctor_id", "users", nullable=False, index=True),
        ref("appointment_id", "appointments"), ref("alert_id", "ecg_alerts"),
        ref("root_id", "prescriptions", nullable=False), ref("parent_id", "prescriptions"),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("diagnosis", sa.Text(), nullable=False),
        sa.Column("medications", json_type, nullable=False),
        sa.Column("advice", sa.Text()), sa.Column("follow_up_date", sa.Date()),
        sa.Column("revision_reason", sa.Text()),
        sa.Column("identity_snapshot", json_type, nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True)), ref("issued_by", "users"),
        sa.Column("cancelled_at", sa.DateTime(timezone=True)), ref("cancelled_by", "users"),
        sa.Column("cancellation_reason", sa.Text()),
        sa.Column("superseded_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("parent_id", name="uq_prescription_parent"),
        sa.UniqueConstraint("root_id", "revision", name="uq_prescription_root_revision"),
        *(sa.CheckConstraint(sql, name=name) for name, sql in CHECKS["prescriptions"].items()),
        *common())
    sa.Index("uq_prescription_current", prescriptions.c.root_id, unique=True,
             sqlite_where=sa.text(CURRENT_PREDICATE), postgresql_where=sa.text(CURRENT_PREDICATE))
    return metadata


def same_expression(bind, name, actual, expected):
    def tokens(sql):
        return re.findall(r"'(?:''|[^'])*'|<>|!=|>=|<=|[A-Za-z_][A-Za-z_0-9]*|[0-9]+|[^\s]", str(sql))
    if bind.dialect.name == "postgresql":
        expected = PG_EXPRESSIONS.get(name, expected)
    return actual is not None and tokens(actual) == tokens(expected)


def validate_existing(bind, metadata):
    inspector = sa.inspect(bind)
    existing = set(NEW_TABLES).intersection(inspector.get_table_names())

    def include_object(obj, name, kind, reflected, compare_to):
        return (name if kind == "table" else obj.table.name) in existing

    if compare_metadata(MigrationContext.configure(bind, opts={"include_object": include_object}), metadata):
        raise RuntimeError("Incompatible clinical schema; reconcile before migration")
    for name in existing:
        checks = {c["name"]: c["sqltext"] for c in inspector.get_check_constraints(name)}
        if checks.keys() != CHECKS[name].keys() or any(not same_expression(bind, key, checks[key], sql) for key, sql in CHECKS[name].items()):
            raise RuntimeError(f"Incompatible clinical CHECK: {name}")
        for fk in inspector.get_foreign_keys(name):
            if fk.get("referred_schema") is not None or any((fk.get("options", {}).get(key) or "NO ACTION").upper() != "NO ACTION" for key in ("ondelete", "onupdate")):
                raise RuntimeError(f"Incompatible clinical foreign key: {name}")
        for index in inspector.get_indexes(name):
            predicate = index.get("dialect_options", {}).get(f"{bind.dialect.name}_where")
            expected = CURRENT_PREDICATE if index["name"] == "uq_prescription_current" else None
            if (expected is None and predicate is not None) or (expected is not None and not same_expression(bind, index["name"], predicate, expected)):
                raise RuntimeError(f"Incompatible clinical index predicate: {index['name']}")

    columns = {c["name"]: c for c in inspector.get_columns("appointments")}
    present = FOLLOWUP_COLUMNS.intersection(columns)
    if not present:
        return True
    if present != FOLLOWUP_COLUMNS:
        raise RuntimeError("Partial clinical follow-up columns")
    for name, length in (("origin_encounter_id", 36), ("follow_up_operation_id", 64)):
        column = columns[name]
        if not column["nullable"] or not isinstance(column["type"], sa.String) or column["type"].length != length:
            raise RuntimeError(f"Incompatible clinical follow-up column: {name}")
    fks = [fk for fk in inspector.get_foreign_keys("appointments") if fk["constrained_columns"] == ["origin_encounter_id"]]
    if len(fks) != 1 or fks[0]["referred_table"] != "clinical_encounters" or fks[0]["referred_columns"] != ["id"] or fks[0].get("referred_schema") is not None or any(
        (fks[0].get("options", {}).get(key) or "NO ACTION").upper() != "NO ACTION" for key in ("ondelete", "onupdate")
    ):
        raise RuntimeError("Incompatible clinical follow-up foreign key")
    indexes = inspector.get_indexes("appointments")
    index = next((i for i in indexes if i["name"] == "ix_appointments_origin_encounter_id"), {})
    if index.get("column_names") != ["origin_encounter_id"] or index.get("unique") or index.get("dialect_options", {}).get(f"{bind.dialect.name}_where") is not None:
        raise RuntimeError("Incompatible clinical follow-up index")
    uniques = {tuple(c["column_names"]) for c in inspector.get_unique_constraints("appointments")}
    uniques.update(tuple(i["column_names"]) for i in indexes if i["unique"] and i.get("dialect_options", {}).get(f"{bind.dialect.name}_where") is None)
    if ("origin_encounter_id", "follow_up_operation_id") not in uniques:
        raise RuntimeError("Missing clinical follow-up uniqueness")
    return False


def upgrade():
    if context.is_offline_mode():
        raise RuntimeError("Clinical adoption requires an online connection")
    bind = op.get_bind()
    metadata = clinical_metadata()
    needs_columns = validate_existing(bind, metadata)
    if bind.dialect.name == "sqlite":
        if bind.exec_driver_sql("PRAGMA foreign_key_check").first():
            raise RuntimeError("Existing SQLite foreign key violation; reconcile before clinical migration")
        if needs_columns and bind.exec_driver_sql("PRAGMA foreign_keys").scalar():
            raise RuntimeError("SQLite table rebuild requires foreign_keys=OFF on isolated migration connection")
    metadata.create_all(bind, tables=[metadata.tables[name] for name in NEW_TABLES], checkfirst=True)
    if needs_columns:
        with op.batch_alter_table("appointments") as batch:
            batch.add_column(sa.Column("origin_encounter_id", sa.String(36)))
            batch.add_column(sa.Column("follow_up_operation_id", sa.String(64)))
            batch.create_foreign_key("fk_appointment_origin_encounter", "clinical_encounters", ["origin_encounter_id"], ["id"])
            batch.create_index("ix_appointments_origin_encounter_id", ["origin_encounter_id"])
            batch.create_unique_constraint("uq_appointment_followup", ["origin_encounter_id", "follow_up_operation_id"])
    if bind.dialect.name == "sqlite" and bind.exec_driver_sql("PRAGMA foreign_key_check").first():
        raise RuntimeError("SQLite foreign key violation after clinical migration")


def downgrade():
    raise RuntimeError("Clinical migration is forward-only; restore a verified backup to roll back")
