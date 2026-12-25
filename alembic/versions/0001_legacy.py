"""Freeze original schema; adopt compatible unversioned installations without reset."""

from alembic import context, op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001_legacy"
down_revision = None
branch_labels = None
depends_on = None


def legacy_metadata():
    # Frozen here: importing live ORM metadata would silently change this revision.
    metadata = sa.MetaData()
    json_type = sa.JSON().with_variant(JSONB(), "postgresql")

    def table(name, *columns):
        return sa.Table(
            name, metadata, *columns,
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, index=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("deleted", sa.Boolean(), nullable=False),
        )

    table("users",
          sa.Column("username", sa.String(64), nullable=False, unique=True, index=True),
          sa.Column("email", sa.String(255), unique=True, index=True),
          sa.Column("full_name", sa.String(255), nullable=False),
          sa.Column("password_hash", sa.String(255), nullable=False),
          sa.Column("role", sa.String(32), nullable=False, index=True),
          sa.Column("is_active", sa.Boolean(), nullable=False))
    table("patients",
          sa.Column("patient_code", sa.String(64), nullable=False, unique=True, index=True),
          sa.Column("full_name", sa.String(255), nullable=False),
          sa.Column("age", sa.Integer()), sa.Column("gender", sa.String(16)),
          sa.Column("emergency_contact", sa.String(255)),
          sa.Column("bpm_low_threshold", sa.Integer(), nullable=False),
          sa.Column("bpm_high_threshold", sa.Integer(), nullable=False),
          sa.Column("medical_notes", sa.Text()), sa.Column("extra_data", json_type))
    table("patient_access",
          sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False, index=True),
          sa.Column("patient_id", sa.String(36), sa.ForeignKey("patients.id"), nullable=False, index=True),
          sa.Column("access_level", sa.String(32), nullable=False))
    table("audit_logs",
          sa.Column("actor_username", sa.String(64), nullable=False, index=True),
          sa.Column("actor_role", sa.String(32), nullable=False),
          sa.Column("action", sa.String(128), nullable=False, index=True),
          sa.Column("resource_type", sa.String(64), nullable=False),
          sa.Column("resource_id", sa.String(64)), sa.Column("detail", sa.Text()),
          sa.Column("metadata_json", json_type))
    table("edge_nodes",
          sa.Column("node_code", sa.String(64), nullable=False, unique=True, index=True),
          sa.Column("name", sa.String(255), nullable=False), sa.Column("location", sa.String(255)),
          sa.Column("mode", sa.String(32), nullable=False),
          sa.Column("model_version", sa.String(64), nullable=False), sa.Column("api_key", sa.String(128)),
          sa.Column("status", sa.String(32), nullable=False, index=True),
          sa.Column("last_heartbeat_at", sa.DateTime(timezone=True)),
          sa.Column("cpu_percent", sa.Float(), nullable=False), sa.Column("memory_mb", sa.Float(), nullable=False),
          sa.Column("offline_queue_size", sa.Integer(), nullable=False),
          sa.Column("network_simulated_down", sa.Boolean(), nullable=False), sa.Column("hardware_info", json_type))
    table("wearable_devices",
          sa.Column("device_code", sa.String(64), nullable=False, unique=True, index=True),
          sa.Column("name", sa.String(255), nullable=False), sa.Column("sensor_type", sa.String(64), nullable=False),
          sa.Column("sample_rate_hz", sa.Integer(), nullable=False),
          sa.Column("patient_id", sa.String(36), sa.ForeignKey("patients.id"), index=True),
          sa.Column("edge_node_id", sa.String(36), sa.ForeignKey("edge_nodes.id"), index=True),
          sa.Column("battery_level", sa.Float(), nullable=False), sa.Column("sqi_score", sa.Float(), nullable=False),
          sa.Column("status", sa.String(32), nullable=False, index=True),
          sa.Column("last_seen_at", sa.DateTime(timezone=True)), sa.Column("extra_data", json_type))
    table("ecg_alerts",
          sa.Column("patient_id", sa.String(36), sa.ForeignKey("patients.id"), index=True),
          sa.Column("device_code", sa.String(64), nullable=False, index=True),
          sa.Column("edge_node_code", sa.String(64), nullable=False, index=True),
          sa.Column("processing_mode", sa.String(32), nullable=False, index=True),
          sa.Column("beat_class", sa.String(24), nullable=False, index=True),
          sa.Column("anomaly_type", sa.String(160), nullable=False),
          sa.Column("severity", sa.String(32), nullable=False, index=True),
          sa.Column("confidence", sa.Float(), nullable=False), sa.Column("bpm", sa.Float()),
          sa.Column("sample_rate_hz", sa.Integer(), nullable=False), sa.Column("sqi_score", sa.Float(), nullable=False),
          sa.Column("hrv_sdnn_ms", sa.Float()), sa.Column("hrv_rmssd_ms", sa.Float()),
          sa.Column("edge_inference_ms", sa.Float(), nullable=False),
          sa.Column("end_to_end_latency_ms", sa.Float(), nullable=False),
          sa.Column("waveform_json", json_type), sa.Column("r_peaks_json", json_type),
          sa.Column("status", sa.String(32), nullable=False, index=True),
          sa.Column("clinical_feedback", sa.String(32), nullable=False),
          sa.Column("acknowledged_at", sa.DateTime(timezone=True)), sa.Column("acknowledged_by", sa.String(128)),
          sa.Column("resolved_at", sa.DateTime(timezone=True)),
          sa.Column("escalated", sa.Boolean(), nullable=False, index=True),
          sa.Column("synced_from_offline", sa.Boolean(), nullable=False), sa.Column("note", sa.Text()))
    table("edge_metrics",
          sa.Column("edge_node_code", sa.String(64), nullable=False, index=True),
          sa.Column("device_code", sa.String(64), nullable=False, index=True),
          sa.Column("processing_mode", sa.String(32), nullable=False, index=True),
          sa.Column("window_seconds", sa.Float(), nullable=False), sa.Column("total_beats", sa.Integer(), nullable=False),
          sa.Column("abnormal_beats", sa.Integer(), nullable=False), sa.Column("avg_bpm", sa.Float()),
          sa.Column("sqi_avg", sa.Float(), nullable=False), sa.Column("raw_bytes_received", sa.Integer(), nullable=False),
          sa.Column("cloud_bytes_sent", sa.Integer(), nullable=False), sa.Column("bandwidth_saved_pct", sa.Float(), nullable=False),
          sa.Column("avg_inference_ms", sa.Float(), nullable=False), sa.Column("avg_end_to_end_ms", sa.Float(), nullable=False),
          sa.Column("p95_end_to_end_ms", sa.Float(), nullable=False), sa.Column("edge_cpu_pct", sa.Float(), nullable=False),
          sa.Column("edge_ram_mb", sa.Float(), nullable=False))
    table("ai_models",
          sa.Column("version", sa.String(64), nullable=False, unique=True, index=True),
          sa.Column("name", sa.String(255), nullable=False), sa.Column("architecture", sa.String(64), nullable=False),
          sa.Column("precision", sa.String(16), nullable=False), sa.Column("dataset_name", sa.String(128), nullable=False),
          sa.Column("file_path", sa.String(512)), sa.Column("file_size_kb", sa.Float(), nullable=False),
          sa.Column("accuracy", sa.Float(), nullable=False), sa.Column("macro_f1", sa.Float(), nullable=False),
          sa.Column("weighted_f1", sa.Float(), nullable=False), sa.Column("avg_latency_ms", sa.Float(), nullable=False),
          sa.Column("trained_samples", sa.Integer(), nullable=False), sa.Column("per_class_metrics_json", json_type),
          sa.Column("confusion_matrix_json", json_type), sa.Column("notes", sa.Text()),
          sa.Column("is_active", sa.Boolean(), nullable=False, index=True))
    table("alert_notifications",
          sa.Column("alert_id", sa.String(36), sa.ForeignKey("ecg_alerts.id"), nullable=False, index=True),
          sa.Column("channel", sa.String(32), nullable=False, index=True), sa.Column("recipient", sa.String(255), nullable=False),
          sa.Column("status", sa.String(32), nullable=False), sa.Column("response_detail", sa.Text()),
          sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False))
    return metadata


def upgrade():
    metadata = legacy_metadata()
    if context.is_offline_mode():
        metadata.create_all(op.get_bind(), checkfirst=False)
        return
    inspector = sa.inspect(op.get_bind())
    existing = set(inspector.get_table_names())
    from alembic.script import ScriptDirectory
    model_columns = {column["name"] for column in inspector.get_columns("ai_models")} if "ai_models" in existing else set()
    if "ai_analysis_jobs" in existing or "provenance_json" in model_columns:
        governance = ScriptDirectory.from_config(context.config).get_revision("0007_ai_governance").module
        governance.validate_existing(op.get_bind(), governance.governance_metadata())
    followup = {column["name"] for column in inspector.get_columns("appointments")} if "appointments" in existing else set()
    if existing.intersection({"clinical_encounters", "prescriptions"}) or followup.intersection({"origin_encounter_id", "follow_up_operation_id"}):
        clinical = ScriptDirectory.from_config(context.config).get_revision("0006_clinical").module
        clinical.validate_existing(op.get_bind(), clinical.clinical_metadata())
    # Accept the explicitly nullable triage variant only after its frozen schema
    # passes preflight; arbitrary relaxed legacy columns remain incompatible.
    triage_nullable = set()
    if "symptom_logs" in existing:
        triage = ScriptDirectory.from_config(context.config).get_revision("0005_triage").module
        if not triage.validate_existing(op.get_bind(), triage.symptom_metadata(op.get_bind())):
            triage_nullable = {("ecg_alerts", "device_code"), ("ecg_alerts", "edge_node_code"),
                              ("alert_notifications", "sent_at")}
    for table in metadata.sorted_tables:
        if table.name in existing:
            columns = {column["name"]: column for column in inspector.get_columns(table.name)}
            missing = set(table.columns.keys()) - columns.keys()
            if missing:
                raise RuntimeError(f"incompatible legacy table {table.name}: missing {', '.join(sorted(missing))}")
            for column in table.columns:
                actual = columns[column.name]
                if (op.get_context().impl.compare_type(sa.Column(column.name, actual["type"]), column)
                        or (isinstance(column.type, sa.String)
                            and getattr(actual["type"], "length", None) != column.type.length)
                        or (actual["nullable"] != column.nullable
                            and (table.name, column.name) not in triage_nullable)):
                    raise RuntimeError(f"incompatible legacy table {table.name}: column {column.name}")
            if inspector.get_pk_constraint(table.name)["constrained_columns"] != list(table.primary_key.columns.keys()):
                raise RuntimeError(f"incompatible legacy table {table.name}: primary key")
            unique = {frozenset(item["column_names"]) for item in inspector.get_unique_constraints(table.name)}
            unique.update(frozenset(item["column_names"]) for item in inspector.get_indexes(table.name)
                          if item["unique"] and item.get("dialect_options", {}).get("sqlite_where") is None
                          and item.get("dialect_options", {}).get("postgresql_where") is None)
            required_unique = {frozenset(item.columns.keys()) for item in table.constraints
                               if isinstance(item, sa.UniqueConstraint)}
            required_unique.update(frozenset(item.columns.keys()) for item in table.indexes if item.unique)
            if not required_unique <= unique:
                raise RuntimeError(f"incompatible legacy table {table.name}: unique columns")
            foreign_keys = {(tuple(item["constrained_columns"]), item["referred_table"],
                             tuple(item["referred_columns"]), item.get("referred_schema"))
                            for item in inspector.get_foreign_keys(table.name)}
            for constraint in table.foreign_key_constraints:
                expected = (tuple(constraint.column_keys), constraint.referred_table.name,
                            tuple(item.column.name for item in constraint.elements), constraint.referred_table.schema)
                if expected not in foreign_keys:
                    raise RuntimeError(f"incompatible legacy table {table.name}: foreign key {', '.join(constraint.column_keys)}")
    metadata.create_all(op.get_bind(), checkfirst=True)


def downgrade():
    legacy_metadata().drop_all(op.get_bind(), checkfirst=not context.is_offline_mode())
