"""Catalog, appointments and immutable device assignment/session history."""

from alembic import context, op
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
import re
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0003_care"
down_revision = "0002_identity"
branch_labels = None
depends_on = None

# Frozen PostgreSQL16 inspector forms. Unknown rewrites fail closed; extend only
# after verifying another server's native reflection, never by stripping grouping/casts.
PG_EXPRESSIONS = {
    "ck_service_category": "category::text = ANY (ARRAY['examination'::character varying, 'monitoring'::character varying, 'rental'::character varying]::text[])",
    "ck_appointment_status": "status::text = ANY (ARRAY['pending'::character varying, 'confirmed'::character varying, 'in_progress'::character varying, 'completed'::character varying, 'cancelled'::character varying]::text[])",
    "ck_monitoring_status": "status::text = ANY (ARRAY['active'::character varying, 'completed'::character varying, 'interrupted'::character varying]::text[])",
    "ck_monitoring_source": "source::text = ANY (ARRAY['synthetic'::character varying, 'mitbih'::character varying]::text[])",
    "ck_device_inventory_status": "inventory_status::text = ANY (ARRAY['available'::character varying, 'assigned'::character varying, 'maintenance'::character varying, 'retired'::character varying]::text[])",
    "uq_appointment_doctor_slot": "((deleted = false) AND ((status)::text <> 'cancelled'::text))",
    "uq_appointment_patient_slot": "((deleted = false) AND ((status)::text <> 'cancelled'::text))",
    "uq_assignment_active_device": "(returned_at IS NULL)",
    "uq_assignment_active_patient": "(returned_at IS NULL)",
    "uq_monitoring_active_device": "((status)::text = 'active'::text)",
}
INVENTORY_CHECK = "inventory_status IN ('available','assigned','maintenance','retired')"


def same_expression(actual, expected, name, dialect):
    # Ignore whitespace between tokens, preserving literals, operators and grouping.
    def tokens(value):
        return re.findall(r"'(?:''|[^'])*'|<>|!=|>=|<=|[A-Za-z_][A-Za-z_0-9]*|[0-9]+|[^\s]", str(value))
    native = PG_EXPRESSIONS.get(name, str(expected)) if dialect == "postgresql" else str(expected)
    return actual is not None and tokens(actual) == tokens(native)


def care_metadata(bind):
    """Frozen revision schema; never import evolving application models here."""
    metadata = sa.MetaData()
    for name in ("users", "patients", "wearable_devices", "edge_nodes"):
        sa.Table(name, metadata, autoload_with=bind)

    def common():
        return [sa.Column("id", sa.String(36), primary_key=True),
                sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, index=True),
                sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
                sa.Column("deleted", sa.Boolean(), nullable=False)]

    json_type = sa.JSON().with_variant(JSONB(), "postgresql")
    sa.Table("medical_services", metadata,
        sa.Column("service_code", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("price_vnd", sa.Integer(), nullable=False),
        sa.Column("duration_days", sa.Integer(), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.CheckConstraint("price_vnd >= 0", name="ck_service_price"),
        sa.CheckConstraint("duration_days >= 0", name="ck_service_duration"),
        sa.CheckConstraint("category IN ('examination','monitoring','rental')", name="ck_service_category"),
        *common())
    appointments = sa.Table("appointments", metadata,
        sa.Column("patient_id", sa.String(36), sa.ForeignKey("patients.id"), nullable=False, index=True),
        sa.Column("doctor_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("service_id", sa.String(36), sa.ForeignKey("medical_services.id"), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text()),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("doctor_notes", sa.Text()),
        sa.Column("service_snapshot", json_type, nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True)),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("cancelled_at", sa.DateTime(timezone=True)),
        sa.Column("cancelled_reason", sa.Text()),
        sa.CheckConstraint("duration_minutes = 30", name="ck_appointment_duration"),
        sa.CheckConstraint("status IN ('pending','confirmed','in_progress','completed','cancelled')", name="ck_appointment_status"),
        *common())
    assignments = sa.Table("device_assignments", metadata,
        sa.Column("device_id", sa.String(36), sa.ForeignKey("wearable_devices.id"), nullable=False, index=True),
        sa.Column("patient_id", sa.String(36), sa.ForeignKey("patients.id"), nullable=False, index=True),
        sa.Column("doctor_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("returned_at", sa.DateTime(timezone=True)),
        sa.Column("notes", sa.Text()),
        *common())
    sessions = sa.Table("monitoring_sessions", metadata,
        sa.Column("patient_id", sa.String(36), sa.ForeignKey("patients.id"), nullable=False, index=True),
        sa.Column("device_id", sa.String(36), sa.ForeignKey("wearable_devices.id"), nullable=False, index=True),
        sa.Column("edge_node_id", sa.String(36), sa.ForeignKey("edge_nodes.id"), nullable=False, index=True),
        sa.Column("assignment_id", sa.String(36), sa.ForeignKey("device_assignments.id"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("sample_rate_hz", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("config_json", json_type, nullable=False),
        sa.CheckConstraint("status IN ('active','completed','interrupted')", name="ck_monitoring_status"),
        sa.CheckConstraint("sample_rate_hz = 360", name="ck_monitoring_sample_rate"),
        sa.CheckConstraint("source IN ('synthetic','mitbih')", name="ck_monitoring_source"),
        *common())
    for field in ("doctor_id", "patient_id"):
        predicate = sa.text("deleted = false AND status != 'cancelled'")
        sa.Index(f"uq_appointment_{field.removesuffix('_id')}_slot", appointments.c[field], appointments.c.scheduled_at,
                 unique=True, sqlite_where=predicate, postgresql_where=predicate)
    for field in ("device_id", "patient_id"):
        predicate = sa.text("returned_at IS NULL")
        sa.Index(f"uq_assignment_active_{field.removesuffix('_id')}", assignments.c[field],
                 unique=True, sqlite_where=predicate, postgresql_where=predicate)
    predicate = sa.text("status = 'active'")
    sa.Index("uq_monitoring_active_device", sessions.c.device_id,
             unique=True, sqlite_where=predicate, postgresql_where=predicate)
    return metadata


def upgrade():
    if context.is_offline_mode():
        raise RuntimeError("Care adoption requires an online connection to inspect existing tables")
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    metadata = care_metadata(bind)
    names = {"medical_services", "appointments", "device_assignments", "monitoring_sessions"}
    existing = names.intersection(inspector.get_table_names())
    # Validate the known follow-up extension before omitting it from this older
    # revision's comparison; original care constraints remain authoritative.
    followup = set()
    if "appointments" in existing:
        from pathlib import Path
        from runpy import run_path
        present = {column["name"] for column in inspector.get_columns("appointments")}
        if present.intersection({"origin_encounter_id", "follow_up_operation_id"}):
            clinical = run_path(str(Path(__file__).with_name("0006_clinical.py")))
            clinical["validate_existing"](bind, clinical["clinical_metadata"]())
            followup = {"origin_encounter_id", "follow_up_operation_id"}
    # Existing create_all installations may be adopted only if compatible.
    def include_object(obj, name, kind, reflected, compare_to):
        if kind != "table" and obj.table.name == "appointments" and (
            (kind == "column" and name in followup) or
            (kind in ("index", "unique_constraint", "foreign_key_constraint") and followup.intersection(obj.columns.keys()))
        ):
            return False
        return (name if kind == "table" else obj.table.name) in existing

    differences = compare_metadata(MigrationContext.configure(bind, opts={"include_object": include_object}), metadata)
    if differences:
        raise RuntimeError("Incompatible existing care schema; reconcile before migration")
    for name in existing:
        table = metadata.tables[name]
        expected = {c.name: c.sqltext for c in table.constraints if isinstance(c, sa.CheckConstraint)}
        actual = {c["name"]: c["sqltext"] for c in inspector.get_check_constraints(name)}
        if expected.keys() != actual.keys() or any(not same_expression(actual[key], value, key, bind.dialect.name) for key, value in expected.items()):
            raise RuntimeError(f"Incompatible existing care constraints: {name}")
        actual_indexes = {index["name"]: index for index in inspector.get_indexes(name)}
        for index in table.indexes:
            predicate = index.dialect_options[bind.dialect.name].get("where")
            if predicate is not None:
                reflected = actual_indexes.get(index.name, {}).get("dialect_options", {}).get(f"{bind.dialect.name}_where")
                if not same_expression(reflected, predicate, index.name, bind.dialect.name):
                    raise RuntimeError(f"Incompatible existing care index predicate: {index.name}")

    columns = {c["name"]: c for c in inspector.get_columns("wearable_devices")}
    checks = {c["name"]: c["sqltext"] for c in inspector.get_check_constraints("wearable_devices")}
    if "ck_device_inventory_status" in checks and not same_expression(checks["ck_device_inventory_status"], INVENTORY_CHECK, "ck_device_inventory_status", bind.dialect.name):
        raise RuntimeError("Incompatible wearable inventory_status CHECK expression")
    if "inventory_status" in columns and (columns["inventory_status"]["nullable"] or not isinstance(columns["inventory_status"]["type"], sa.String) or columns["inventory_status"]["type"].length != 32):
        raise RuntimeError("Incompatible wearable inventory_status column")
    if "inventory_status" not in columns:
        op.add_column("wearable_devices", sa.Column("inventory_status", sa.String(32), nullable=False, server_default="available"))
        bind.execute(sa.text("UPDATE wearable_devices SET inventory_status='assigned' WHERE patient_id IS NOT NULL"))
    if "ck_device_inventory_status" not in checks:
        with op.batch_alter_table("wearable_devices") as batch:
            batch.create_check_constraint("ck_device_inventory_status", INVENTORY_CHECK)
    metadata.create_all(bind, tables=[metadata.tables[name] for name in names], checkfirst=True)


def downgrade():
    raise RuntimeError("Care migration is forward-only; restore a verified backup to roll back")
