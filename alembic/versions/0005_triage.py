"""Patient reports, explicit alert origins and durable notification state."""

import re

from alembic import context, op
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
import sqlalchemy as sa

revision = "0005_triage"
down_revision = "0004_ecg_storage"
branch_labels = None
depends_on = None

CHECKS = {
    "ecg_alerts": {"ck_alert_origin": "origin IN ('legacy','ai','rule','symptom','sos','device')"},
    "alert_notifications": {"ck_notification_attempts": "attempts >= 0"},
    "symptom_logs": {
        "ck_symptom_severity": "severity BETWEEN 1 AND 10",
        "ck_symptom_source": "source IN ('symptom','sos')",
        "ck_symptom_status": "status IN ('new','reviewed','closed')",
    },
}
PG_CHECKS = {
    "ck_alert_origin": "origin::text = ANY (ARRAY['legacy'::character varying, 'ai'::character varying, 'rule'::character varying, 'symptom'::character varying, 'sos'::character varying, 'device'::character varying]::text[])",
    "ck_symptom_severity": "severity >= 1 AND severity <= 10",
    "ck_symptom_source": "source::text = ANY (ARRAY['symptom'::character varying, 'sos'::character varying]::text[])",
    "ck_symptom_status": "status::text = ANY (ARRAY['new'::character varying, 'reviewed'::character varying, 'closed'::character varying]::text[])",
}


def additions():
    # Frozen definitions: later model edits must not change old upgrades.
    return {
        "ecg_alerts": [
            sa.Column("origin", sa.String(16), nullable=False, server_default="legacy", index=True),
            sa.Column("occurred_at", sa.DateTime(timezone=True)),
            sa.Column("source_actor_id", sa.String(36), sa.ForeignKey("users.id")),
            sa.Column("resolved_by", sa.String(128)),
            sa.Column("resolution_reason", sa.Text()),
        ],
        "alert_notifications": [
            sa.Column("recipient_user_id", sa.String(36), sa.ForeignKey("users.id"), index=True),
            sa.Column("stage", sa.String(32), nullable=False, server_default="initial"),
            sa.Column("delivery_key", sa.String(160), unique=True),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("next_retry_at", sa.DateTime(timezone=True), index=True),
            sa.Column("last_safe_error", sa.String(64)),
            sa.Column("read_at", sa.DateTime(timezone=True)),
            sa.Column("provider_reference", sa.String(128)),
        ],
    }


def symptom_metadata(bind):
    metadata = sa.MetaData()
    for name in ("users", "patients", "monitoring_sessions", "ecg_segments", "ecg_alerts"):
        sa.Table(name, metadata, autoload_with=bind)

    def ref(name, target, *, nullable=True, index=False, unique=False):
        return sa.Column(name, sa.String(36), sa.ForeignKey(f"{target}.id"),
                         nullable=nullable, index=index, unique=unique)

    sa.Table("symptom_logs", metadata,
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted", sa.Boolean(), nullable=False),
        ref("patient_id", "patients", nullable=False, index=True),
        sa.Column("client_event_id", sa.String(128), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("symptom_type", sa.String(32), nullable=False),
        sa.Column("severity", sa.Integer(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reported_at", sa.DateTime(timezone=True), nullable=False),
        ref("reported_by", "users", nullable=False),
        ref("session_id", "monitoring_sessions", index=True),
        ref("segment_id", "ecg_segments"),
        sa.Column("unavailable_reason", sa.String(64)),
        ref("alert_id", "ecg_alerts", nullable=False, unique=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        ref("reviewed_by", "users"),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        ref("closed_by", "users"),
        sa.Column("clinical_note", sa.Text()),
        sa.UniqueConstraint("patient_id", "client_event_id", name="uq_symptom_patient_event"),
        *(sa.CheckConstraint(sql, name=name) for name, sql in CHECKS["symptom_logs"].items()))
    return metadata


def check_tokens(sql):
    return re.findall(r"'(?:''|[^'])*'|<>|!=|>=|<=|[A-Za-z_][A-Za-z_0-9]*|[0-9]+|[^\s]", sql)


def checks_match(bind, name, actual):
    # Frozen PostgreSQL16 forms; unknown expressions fail closed.
    return all(key in actual and check_tokens(actual[key]) == check_tokens(
        PG_CHECKS.get(key, sql) if bind.dialect.name == "postgresql" else sql)
        for key, sql in CHECKS[name].items())


def validate_existing(bind, metadata):
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    needs = []
    for name, columns in additions().items():
        actual = {c["name"]: c for c in inspector.get_columns(name)}
        present = set(actual).intersection(c.name for c in columns)
        checks = {c["name"]: c["sqltext"] for c in inspector.get_check_constraints(name)}
        if not present:
            if set(checks).intersection(CHECKS[name]):
                raise RuntimeError(f"Partial triage CHECK schema: {name}")
            needs.append(name)
            continue
        if present != {c.name for c in columns}:
            raise RuntimeError(f"Partial triage columns: {name}")
        indexes = {i["name"]: i for i in inspector.get_indexes(name)}
        unique = {tuple(c["column_names"]) for c in inspector.get_unique_constraints(name)}
        unique.update(tuple(i["column_names"]) for i in indexes.values() if i["unique"] and
                      i.get("dialect_options", {}).get(f"{bind.dialect.name}_where") is None)
        for column in columns:
            found = actual[column.name]
            valid_type = found["type"]._type_affinity is column.type._type_affinity
            if isinstance(column.type, sa.String):
                valid_type = valid_type and found["type"].length == column.type.length
            if isinstance(column.type, sa.DateTime) and bind.dialect.name == "postgresql":
                valid_type = valid_type and found["type"].timezone
            if not valid_type or found["nullable"] != column.nullable:
                raise RuntimeError(f"Incompatible triage column: {name}.{column.name}")
            if column.index:
                index = indexes.get(f"ix_{name}_{column.name}", {})
                if index.get("column_names") != [column.name] or index.get("unique") or index.get("dialect_options", {}).get(f"{bind.dialect.name}_where") is not None:
                    raise RuntimeError(f"Incompatible triage index: {name}.{column.name}")
            if column.unique and (column.name,) not in unique:
                raise RuntimeError(f"Missing triage uniqueness: {name}.{column.name}")
            if column.foreign_keys:
                expected = next(iter(column.foreign_keys)).target_fullname.split(".")
                fks = [fk for fk in inspector.get_foreign_keys(name) if fk["constrained_columns"] == [column.name]]
                if len(fks) != 1 or fks[0].get("referred_schema") is not None or [fks[0]["referred_table"], *fks[0]["referred_columns"]] != expected or any(
                    (fks[0].get("options", {}).get(key) or "NO ACTION").upper() != "NO ACTION" for key in ("ondelete", "onupdate")
                ):
                    raise RuntimeError(f"Incompatible triage foreign key: {name}.{column.name}")
        relaxed = ("device_code", "edge_node_code") if name == "ecg_alerts" else ("sent_at",)
        if any(not actual[field]["nullable"] for field in relaxed):
            raise RuntimeError(f"Incompatible triage nullability: {name}")
        if not checks_match(bind, name, checks):
            raise RuntimeError(f"Incompatible triage CHECK: {name}")

    if "symptom_logs" in tables:
        def include_object(obj, name, kind, reflected, compare_to):
            return (name if kind == "table" else obj.table.name) == "symptom_logs"
        if compare_metadata(MigrationContext.configure(bind, opts={"include_object": include_object}), metadata):
            raise RuntimeError("Incompatible triage symptom schema")
        checks = {c["name"]: c["sqltext"] for c in inspector.get_check_constraints("symptom_logs")}
        if checks.keys() != CHECKS["symptom_logs"].keys() or not checks_match(bind, "symptom_logs", checks):
            raise RuntimeError("Incompatible triage symptom CHECK")
        for index in inspector.get_indexes("symptom_logs"):
            if index.get("dialect_options", {}).get(f"{bind.dialect.name}_where") is not None:
                raise RuntimeError("Incompatible triage symptom partial index")
        for fk in inspector.get_foreign_keys("symptom_logs"):
            if any((fk.get("options", {}).get(key) or "NO ACTION").upper() != "NO ACTION" for key in ("ondelete", "onupdate")):
                raise RuntimeError("Incompatible triage symptom foreign key")
    return needs


def upgrade():
    if context.is_offline_mode():
        raise RuntimeError("Triage adoption requires an online connection")
    bind = op.get_bind()
    metadata = symptom_metadata(bind)
    needs = validate_existing(bind, metadata)
    if bind.dialect.name == "sqlite":
        if bind.exec_driver_sql("PRAGMA foreign_key_check").first():
            raise RuntimeError("Existing SQLite foreign key violation; reconcile before triage migration")
        if needs and bind.exec_driver_sql("PRAGMA foreign_keys").scalar():
            raise RuntimeError("SQLite table rebuild requires foreign_keys=OFF on isolated migration connection")
    for name in needs:
        with op.batch_alter_table(name) as batch:
            for column in additions()[name]:
                # Alembic creates named FK/index/unique constraints separately.
                target = next(iter(column.foreign_keys)).target_fullname if column.foreign_keys else None
                batch.add_column(sa.Column(column.name, column.type, nullable=column.nullable, server_default=column.server_default))
                if target:
                    table, field = target.split(".")
                    batch.create_foreign_key(f"fk_{name}_{column.name}", table, [column.name], [field])
                if column.index:
                    batch.create_index(f"ix_{name}_{column.name}", [column.name])
                if column.unique:
                    batch.create_unique_constraint(f"uq_{name}_{column.name}", [column.name])
            for key, sql in CHECKS[name].items():
                batch.create_check_constraint(key, sql)
            relaxed = ("device_code", "edge_node_code") if name == "ecg_alerts" else ("sent_at",)
            for field in relaxed:
                batch.alter_column(field, nullable=True)
    metadata.create_all(bind, tables=[metadata.tables["symptom_logs"]], checkfirst=True)
    if bind.dialect.name == "sqlite" and bind.exec_driver_sql("PRAGMA foreign_key_check").first():
        raise RuntimeError("SQLite foreign key violation after triage migration")


def downgrade():
    raise RuntimeError("Triage migration is forward-only; restore a verified backup to roll back")
