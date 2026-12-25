"""Durable ECG event identity, private segments and original-session attribution."""

import re

from alembic import context, op
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0004_ecg_storage"
down_revision = "0003_care"
branch_labels = None
depends_on = None

NEW_TABLES = ("ecg_ingest_events", "ecg_segments")
PG_CHECKS = {
    "ck_ingest_stream": "stream_kind::text = ANY (ARRAY['alert'::character varying, 'metric'::character varying, 'raw'::character varying, 'window'::character varying]::text[])",
    "ck_segment_kind": "kind::text = ANY (ARRAY['window'::character varying, 'snapshot'::character varying]::text[])",
    "ck_segment_state": "state::text = ANY (ARRAY['pending'::character varying, 'ready'::character varying, 'missing'::character varying]::text[])",
    "ck_segment_unit": "unit::text = 'mV'::text",
}
ADDITIONS = {
    "ecg_alerts": (("session_id", "monitoring_sessions", True),
                   ("ingest_event_id", "ecg_ingest_events", False),
                   ("segment_id", "ecg_segments", False),
                   ("sampled_at", None, False), ("received_at", None, False)),
    "edge_metrics": (("patient_id", "patients", True),
                     ("session_id", "monitoring_sessions", True),
                     ("ingest_event_id", "ecg_ingest_events", False),
                     ("sampled_at", None, False), ("received_at", None, False)),
}


def storage_metadata(bind):
    """Frozen schema, independent of later application model changes."""
    metadata = sa.MetaData()
    for name in ("monitoring_sessions", "patients", "wearable_devices", "edge_nodes"):
        sa.Table(name, metadata, autoload_with=bind)

    def common():
        return [sa.Column("id", sa.String(36), primary_key=True),
                sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, index=True),
                sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
                sa.Column("deleted", sa.Boolean(), nullable=False)]

    def reference(name, target, *, index=False, nullable=False):
        return sa.Column(name, sa.String(36), sa.ForeignKey(f"{target}.id"), nullable=nullable, index=index)

    json_type = sa.JSON().with_variant(JSONB(), "postgresql")
    sa.Table("ecg_ingest_events", metadata,
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("event_id", sa.String(128), nullable=False),
        reference("session_id", "monitoring_sessions", index=True),
        reference("patient_id", "patients", index=True),
        reference("device_id", "wearable_devices"),
        reference("edge_node_id", "edge_nodes"),
        sa.Column("stream_kind", sa.String(16), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("sampled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("sequence_status", sa.String(16), nullable=False),
        sa.Column("response_json", json_type, nullable=False),
        sa.UniqueConstraint("edge_node_id", "event_id", name="uq_ingest_node_event"),
        sa.UniqueConstraint("session_id", "stream_kind", "sequence", name="uq_ingest_session_stream_sequence"),
        sa.CheckConstraint("schema_version = 1", name="ck_ingest_schema"),
        sa.CheckConstraint("sequence >= 0", name="ck_ingest_sequence"),
        sa.CheckConstraint("stream_kind IN ('alert','metric','raw','window')", name="ck_ingest_stream"),
        *common())
    segment = sa.Table("ecg_segments", metadata,
        reference("ingest_event_id", "ecg_ingest_events", nullable=True),
        reference("patient_id", "patients", index=True),
        reference("session_id", "monitoring_sessions", index=True),
        reference("device_id", "wearable_devices"),
        reference("edge_node_id", "edge_nodes", index=True),
        sa.Column("event_id", sa.String(128), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=True),
        sa.Column("sampled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sample_rate_hz", sa.Integer(), nullable=False),
        sa.Column("unit", sa.String(8), nullable=False),
        sa.Column("sample_count", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("requested_start_at", sa.DateTime(timezone=True)),
        sa.Column("requested_end_at", sa.DateTime(timezone=True)),
        sa.Column("actual_start_at", sa.DateTime(timezone=True), index=True),
        sa.Column("actual_end_at", sa.DateTime(timezone=True)),
        sa.Column("file_ref", sa.String(160)),
        sa.Column("checksum", sa.String(64)),
        sa.Column("size_bytes", sa.Integer()),
        sa.Column("analysis_json", json_type, nullable=False),
        sa.Column("missing_reason", sa.String(160)),
        sa.CheckConstraint("kind IN ('window','snapshot')", name="ck_segment_kind"),
        sa.CheckConstraint("state IN ('pending','ready','missing')", name="ck_segment_state"),
        sa.CheckConstraint("sample_rate_hz = 360", name="ck_segment_rate"),
        sa.CheckConstraint("unit = 'mV'", name="ck_segment_unit"),
        sa.CheckConstraint("sample_count >= 0 AND sample_count <= 10800", name="ck_segment_count"),
        *common())
    segment.append_constraint(sa.UniqueConstraint("ingest_event_id"))
    return metadata


def validate_existing(bind, metadata):
    inspector = sa.inspect(bind)
    existing = set(NEW_TABLES).intersection(inspector.get_table_names())

    def include_object(obj, name, kind, reflected, compare_to):
        return (name if kind == "table" else obj.table.name) in existing

    if compare_metadata(MigrationContext.configure(bind, opts={"include_object": include_object}), metadata):
        raise RuntimeError("Incompatible existing ECG storage schema; reconcile before migration")
    for name in existing:
        expected = {c.name: str(c.sqltext) for c in metadata.tables[name].constraints if isinstance(c, sa.CheckConstraint)}
        actual = {c["name"]: c["sqltext"] for c in inspector.get_check_constraints(name)}
        if bind.dialect.name == "postgresql":
            expected = {key: PG_CHECKS.get(key, value) for key, value in expected.items()}
        def tokens(value):
            return re.findall(r"'(?:''|[^'])*'|<>|!=|>=|<=|[A-Za-z_][A-Za-z_0-9]*|[0-9]+|[^\s]", value)
        if actual.keys() != expected.keys() or any(tokens(actual[key]) != tokens(value) for key, value in expected.items()):
            raise RuntimeError(f"Incompatible existing ECG storage CHECK: {name}")
        # No expected storage index is partial: partial unique replacements weaken identity.
        for index in inspector.get_indexes(name):
            if index.get("dialect_options", {}).get(f"{bind.dialect.name}_where") is not None:
                raise RuntimeError(f"Incompatible partial ECG storage index: {name}")

    needs_columns = []
    for name, additions in ADDITIONS.items():
        columns = {c["name"]: c for c in inspector.get_columns(name)}
        present = {field for field, _, _ in additions}.intersection(columns)
        if not present:
            needs_columns.append(name)
            continue
        if len(present) != len(additions):
            raise RuntimeError(f"Partial ECG attribution schema requires reconciliation: {name}")
        foreign_keys = inspector.get_foreign_keys(name)
        indexes = {index["name"]: index for index in inspector.get_indexes(name)}
        uniques = {tuple(c["column_names"]) for c in inspector.get_unique_constraints(name)}
        uniques.update(tuple(c["column_names"]) for c in indexes.values() if c["unique"] and c.get("dialect_options", {}).get(f"{bind.dialect.name}_where") is None)
        for field, target, indexed in additions:
            column = columns[field]
            valid_type = (isinstance(column["type"], sa.String) and column["type"].length == 36) if target else isinstance(column["type"], sa.DateTime)
            if not valid_type or not column["nullable"]:
                raise RuntimeError(f"Incompatible ECG attribution column: {name}.{field}")
            if not target and bind.dialect.name == "postgresql" and not column["type"].timezone:
                raise RuntimeError(f"ECG attribution timestamp must be timezone aware: {name}.{field}")
            if target:
                matching = [fk for fk in foreign_keys if fk["constrained_columns"] == [field]]
                if len(matching) != 1 or (matching[0]["referred_table"], matching[0]["referred_columns"]) != (target, ["id"]) or any(
                    (matching[0].get("options", {}).get(option) or "NO ACTION").upper() != "NO ACTION"
                    for option in ("ondelete", "onupdate")
                ):
                    raise RuntimeError(f"Incompatible ECG attribution foreign key: {name}.{field}")
            if indexed and indexes.get(f"ix_{name}_{field}", {}).get("column_names") != [field]:
                raise RuntimeError(f"Missing ECG attribution index: {name}.{field}")
        if ("ingest_event_id",) not in uniques:
            raise RuntimeError(f"Missing ECG attribution uniqueness: {name}")
    return needs_columns


def upgrade():
    if context.is_offline_mode():
        raise RuntimeError("ECG storage adoption requires an online connection")
    bind = op.get_bind()
    metadata = storage_metadata(bind)
    needs_columns = validate_existing(bind, metadata)
    metadata.create_all(bind, tables=[metadata.tables[name] for name in NEW_TABLES], checkfirst=True)
    for name in needs_columns:
        with op.batch_alter_table(name) as batch:
            for field, target, indexed in ADDITIONS[name]:
                batch.add_column(sa.Column(field, sa.String(36) if target else sa.DateTime(timezone=True), nullable=True))
                if target:
                    batch.create_foreign_key(f"fk_{name}_{field}", target, [field], ["id"])
                if indexed:
                    batch.create_index(f"ix_{name}_{field}", [field])
            batch.create_unique_constraint(f"uq_{name}_ingest_event", ["ingest_event_id"])


def downgrade():
    raise RuntimeError("ECG storage migration is forward-only; restore a verified backup to roll back")
