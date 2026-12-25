# Từ điển dữ liệu backend

Schema ứng dụng sau migration **0008_monitoring_scope**, gồm **16 bảng**; không truy vấn dữ liệu người thật. PostgreSQL dùng JSONB, SQLite test dùng JSON. Thời gian UTC; quyền kiểm tại backend.

Đã xóa bảng medical_services, appointments, clinical_encounters và prescriptions. Tên lưu trữ `patients`/`patient_access` ánh xạ Wearer/WearerAccess; `patient_id` là ID người đeo, `doctor_id`/`assigned_doctor_id` là ID người vận hành được phép. Giữ storage/transport để bảo toàn provenance gói ECG cũ. Role lưu trữ admin/monitor/wearer/viewer, access_level monitor/viewer; cổng hiện tại dành cho admin/monitor.

## Trường chung

| Trường | PostgreSQL | NULL | Ý nghĩa |
|---|---|---|---|
| id | VARCHAR(36) | Không | UUID, khóa chính |
| created_at | TIMESTAMP WITH TIME ZONE | Không | Thời điểm tạo |
| updated_at | TIMESTAMP WITH TIME ZONE | Không | Thời điểm cập nhật |
| deleted | BOOLEAN | Không | Soft delete, không tự cấp quyền đọc lịch sử |

## Các bảng

### `ai_analysis_jobs`

| Trường | PostgreSQL | NULL | Tham chiếu |
|---|---|---|---|
| `owner_user_id` | VARCHAR(36) | Không | users.id |
| `patient_id` | VARCHAR(36) | Có | patients.id |
| `session_id` | VARCHAR(36) | Có | monitoring_sessions.id |
| `state` | VARCHAR(16) | Không | — |
| `input_json` | JSONB | Không | — |
| `result_json` | JSONB | Có | — |
| `error_code` | VARCHAR(64) | Có | — |
| `started_at` | TIMESTAMP WITH TIME ZONE | Có | — |
| `completed_at` | TIMESTAMP WITH TIME ZONE | Có | — |

- CHECK `ck_ai_analysis_job_state`: `state IN ('queued','running','completed','failed','cancelled')`.
- INDEX `ix_ai_analysis_jobs_created_at`: `created_at`.
- INDEX `ix_ai_analysis_jobs_owner_user_id`: `owner_user_id`.
- INDEX `ix_ai_analysis_jobs_patient_id`: `patient_id`.
- INDEX `ix_ai_analysis_jobs_session_id`: `session_id`.
- INDEX `ix_ai_analysis_jobs_state`: `state`.

### `ai_models`

| Trường | PostgreSQL | NULL | Tham chiếu |
|---|---|---|---|
| `version` | VARCHAR(64) | Không | — |
| `name` | VARCHAR(255) | Không | — |
| `architecture` | VARCHAR(64) | Không | — |
| `precision` | VARCHAR(16) | Không | — |
| `dataset_name` | VARCHAR(128) | Không | — |
| `file_path` | VARCHAR(512) | Có | — |
| `file_size_kb` | FLOAT | Không | — |
| `accuracy` | FLOAT | Không | — |
| `macro_f1` | FLOAT | Không | — |
| `weighted_f1` | FLOAT | Không | — |
| `avg_latency_ms` | FLOAT | Không | — |
| `trained_samples` | INTEGER | Không | — |
| `per_class_metrics_json` | JSONB | Có | — |
| `confusion_matrix_json` | JSONB | Có | — |
| `notes` | TEXT | Có | — |
| `is_active` | BOOLEAN | Không | — |
| `provenance_json` | JSONB | Có | — |

- INDEX `ix_ai_models_created_at`: `created_at`.
- INDEX `ix_ai_models_is_active`: `is_active`.
- UNIQUE INDEX `ix_ai_models_version`: `version`.

### `alert_notifications`

| Trường | PostgreSQL | NULL | Tham chiếu |
|---|---|---|---|
| `alert_id` | VARCHAR(36) | Không | ecg_alerts.id |
| `channel` | VARCHAR(32) | Không | — |
| `recipient` | VARCHAR(255) | Không | — |
| `status` | VARCHAR(32) | Không | — |
| `recipient_user_id` | VARCHAR(36) | Có | users.id |
| `stage` | VARCHAR(32) | Không | — |
| `delivery_key` | VARCHAR(160) | Có | — |
| `attempts` | INTEGER | Không | — |
| `next_retry_at` | TIMESTAMP WITH TIME ZONE | Có | — |
| `last_safe_error` | VARCHAR(64) | Có | — |
| `read_at` | TIMESTAMP WITH TIME ZONE | Có | — |
| `provider_reference` | VARCHAR(128) | Có | — |
| `response_detail` | TEXT | Có | — |
| `sent_at` | TIMESTAMP WITH TIME ZONE | Có | — |

- CHECK `ck_notification_attempts`: `attempts >= 0`.
- INDEX `ix_alert_notifications_alert_id`: `alert_id`.
- INDEX `ix_alert_notifications_channel`: `channel`.
- INDEX `ix_alert_notifications_created_at`: `created_at`.
- INDEX `ix_alert_notifications_next_retry_at`: `next_retry_at`.
- INDEX `ix_alert_notifications_recipient_user_id`: `recipient_user_id`.
- UNIQUE `tự động`: `delivery_key`.


### `audit_logs`

| Trường | PostgreSQL | NULL | Tham chiếu |
|---|---|---|---|
| `actor_username` | VARCHAR(64) | Không | — |
| `actor_role` | VARCHAR(32) | Không | — |
| `action` | VARCHAR(128) | Không | — |
| `resource_type` | VARCHAR(64) | Không | — |
| `resource_id` | VARCHAR(64) | Có | — |
| `detail` | TEXT | Có | — |
| `metadata_json` | JSONB | Có | — |

- INDEX `ix_audit_logs_action`: `action`.
- INDEX `ix_audit_logs_actor_username`: `actor_username`.
- INDEX `ix_audit_logs_created_at`: `created_at`.


### `device_assignments`

| Trường | PostgreSQL | NULL | Tham chiếu |
|---|---|---|---|
| `device_id` | VARCHAR(36) | Không | wearable_devices.id |
| `patient_id` | VARCHAR(36) | Không | patients.id |
| `doctor_id` | VARCHAR(36) | Không | users.id |
| `assigned_at` | TIMESTAMP WITH TIME ZONE | Không | — |
| `returned_at` | TIMESTAMP WITH TIME ZONE | Có | — |
| `notes` | TEXT | Có | — |

- INDEX `ix_device_assignments_created_at`: `created_at`.
- INDEX `ix_device_assignments_device_id`: `device_id`.
- INDEX `ix_device_assignments_patient_id`: `patient_id`.
- UNIQUE INDEX `uq_assignment_active_device`: `device_id`; WHERE `returned_at IS NULL`.
- UNIQUE INDEX `uq_assignment_active_patient`: `patient_id`; WHERE `returned_at IS NULL`.

### `ecg_alerts`

| Trường | PostgreSQL | NULL | Tham chiếu |
|---|---|---|---|
| `patient_id` | VARCHAR(36) | Có | patients.id |
| `session_id` | VARCHAR(36) | Có | monitoring_sessions.id |
| `ingest_event_id` | VARCHAR(36) | Có | ecg_ingest_events.id |
| `segment_id` | VARCHAR(36) | Có | ecg_segments.id |
| `sampled_at` | TIMESTAMP WITH TIME ZONE | Có | — |
| `received_at` | TIMESTAMP WITH TIME ZONE | Có | — |
| `device_code` | VARCHAR(64) | Có | — |
| `edge_node_code` | VARCHAR(64) | Có | — |
| `origin` | VARCHAR(16) | Không | — |
| `occurred_at` | TIMESTAMP WITH TIME ZONE | Có | — |
| `source_actor_id` | VARCHAR(36) | Có | users.id |
| `processing_mode` | VARCHAR(32) | Không | — |
| `beat_class` | VARCHAR(24) | Không | — |
| `anomaly_type` | VARCHAR(160) | Không | — |
| `severity` | VARCHAR(32) | Không | — |
| `confidence` | FLOAT | Không | — |
| `bpm` | FLOAT | Có | — |
| `sample_rate_hz` | INTEGER | Không | — |
| `sqi_score` | FLOAT | Không | — |
| `hrv_sdnn_ms` | FLOAT | Có | — |
| `hrv_rmssd_ms` | FLOAT | Có | — |
| `edge_inference_ms` | FLOAT | Không | — |
| `end_to_end_latency_ms` | FLOAT | Không | — |
| `waveform_json` | JSONB | Có | — |
| `r_peaks_json` | JSONB | Có | — |
| `status` | VARCHAR(32) | Không | — |
| `clinical_feedback` | VARCHAR(32) | Không | — |
| `acknowledged_at` | TIMESTAMP WITH TIME ZONE | Có | — |
| `acknowledged_by` | VARCHAR(128) | Có | — |
| `resolved_at` | TIMESTAMP WITH TIME ZONE | Có | — |
| `resolved_by` | VARCHAR(128) | Có | — |
| `resolution_reason` | TEXT | Có | — |
| `escalated` | BOOLEAN | Không | — |
| `synced_from_offline` | BOOLEAN | Không | — |
| `note` | TEXT | Có | — |

- CHECK `ck_alert_origin`: `origin IN ('legacy','ai','rule','symptom','sos','device')`.
- INDEX `ix_ecg_alerts_beat_class`: `beat_class`.
- INDEX `ix_ecg_alerts_created_at`: `created_at`.
- INDEX `ix_ecg_alerts_device_code`: `device_code`.
- INDEX `ix_ecg_alerts_edge_node_code`: `edge_node_code`.
- INDEX `ix_ecg_alerts_escalated`: `escalated`.
- INDEX `ix_ecg_alerts_origin`: `origin`.
- INDEX `ix_ecg_alerts_patient_id`: `patient_id`.
- INDEX `ix_ecg_alerts_processing_mode`: `processing_mode`.
- INDEX `ix_ecg_alerts_session_id`: `session_id`.
- INDEX `ix_ecg_alerts_severity`: `severity`.
- INDEX `ix_ecg_alerts_status`: `status`.
- UNIQUE `tự động`: `ingest_event_id`.

### `ecg_ingest_events`

| Trường | PostgreSQL | NULL | Tham chiếu |
|---|---|---|---|
| `schema_version` | INTEGER | Không | — |
| `event_id` | VARCHAR(128) | Không | — |
| `session_id` | VARCHAR(36) | Không | monitoring_sessions.id |
| `patient_id` | VARCHAR(36) | Không | patients.id |
| `device_id` | VARCHAR(36) | Không | wearable_devices.id |
| `edge_node_id` | VARCHAR(36) | Không | edge_nodes.id |
| `stream_kind` | VARCHAR(16) | Không | — |
| `sequence` | INTEGER | Không | — |
| `sampled_at` | TIMESTAMP WITH TIME ZONE | Không | — |
| `received_at` | TIMESTAMP WITH TIME ZONE | Không | — |
| `fingerprint` | VARCHAR(64) | Không | — |
| `sequence_status` | VARCHAR(16) | Không | — |
| `response_json` | JSONB | Không | — |

- CHECK `ck_ingest_schema`: `schema_version = 1`.
- CHECK `ck_ingest_sequence`: `sequence >= 0`.
- CHECK `ck_ingest_stream`: `stream_kind IN ('alert','metric','raw','window')`.
- INDEX `ix_ecg_ingest_events_created_at`: `created_at`.
- INDEX `ix_ecg_ingest_events_patient_id`: `patient_id`.
- INDEX `ix_ecg_ingest_events_session_id`: `session_id`.
- UNIQUE `uq_ingest_node_event`: `edge_node_id, event_id`.
- UNIQUE `uq_ingest_session_stream_sequence`: `session_id, stream_kind, sequence`.

### `ecg_segments`

| Trường | PostgreSQL | NULL | Tham chiếu |
|---|---|---|---|
| `ingest_event_id` | VARCHAR(36) | Có | ecg_ingest_events.id |
| `patient_id` | VARCHAR(36) | Không | patients.id |
| `session_id` | VARCHAR(36) | Không | monitoring_sessions.id |
| `device_id` | VARCHAR(36) | Không | wearable_devices.id |
| `edge_node_id` | VARCHAR(36) | Không | edge_nodes.id |
| `event_id` | VARCHAR(128) | Không | — |
| `sequence` | INTEGER | Có | — |
| `sampled_at` | TIMESTAMP WITH TIME ZONE | Không | — |
| `received_at` | TIMESTAMP WITH TIME ZONE | Không | — |
| `sample_rate_hz` | INTEGER | Không | — |
| `unit` | VARCHAR(8) | Không | — |
| `sample_count` | INTEGER | Không | — |
| `kind` | VARCHAR(16) | Không | — |
| `state` | VARCHAR(16) | Không | — |
| `requested_start_at` | TIMESTAMP WITH TIME ZONE | Có | — |
| `requested_end_at` | TIMESTAMP WITH TIME ZONE | Có | — |
| `actual_start_at` | TIMESTAMP WITH TIME ZONE | Có | — |
| `actual_end_at` | TIMESTAMP WITH TIME ZONE | Có | — |
| `file_ref` | VARCHAR(160) | Có | — |
| `checksum` | VARCHAR(64) | Có | — |
| `size_bytes` | INTEGER | Có | — |
| `analysis_json` | JSONB | Không | — |
| `missing_reason` | VARCHAR(160) | Có | — |

- CHECK `ck_segment_count`: `sample_count >= 0 AND sample_count <= 10800`.
- CHECK `ck_segment_kind`: `kind IN ('window','snapshot')`.
- CHECK `ck_segment_rate`: `sample_rate_hz = 360`.
- CHECK `ck_segment_state`: `state IN ('pending','ready','missing')`.
- CHECK `ck_segment_unit`: `unit = 'mV'`.
- INDEX `ix_ecg_segments_actual_start_at`: `actual_start_at`.
- INDEX `ix_ecg_segments_created_at`: `created_at`.
- INDEX `ix_ecg_segments_edge_node_id`: `edge_node_id`.
- INDEX `ix_ecg_segments_patient_id`: `patient_id`.
- INDEX `ix_ecg_segments_session_id`: `session_id`.
- UNIQUE `tự động`: `ingest_event_id`.

### `edge_metrics`

| Trường | PostgreSQL | NULL | Tham chiếu |
|---|---|---|---|
| `patient_id` | VARCHAR(36) | Có | patients.id |
| `session_id` | VARCHAR(36) | Có | monitoring_sessions.id |
| `ingest_event_id` | VARCHAR(36) | Có | ecg_ingest_events.id |
| `sampled_at` | TIMESTAMP WITH TIME ZONE | Có | — |
| `received_at` | TIMESTAMP WITH TIME ZONE | Có | — |
| `edge_node_code` | VARCHAR(64) | Không | — |
| `device_code` | VARCHAR(64) | Không | — |
| `processing_mode` | VARCHAR(32) | Không | — |
| `window_seconds` | FLOAT | Không | — |
| `total_beats` | INTEGER | Không | — |
| `abnormal_beats` | INTEGER | Không | — |
| `avg_bpm` | FLOAT | Có | — |
| `sqi_avg` | FLOAT | Không | — |
| `raw_bytes_received` | INTEGER | Không | — |
| `cloud_bytes_sent` | INTEGER | Không | — |
| `bandwidth_saved_pct` | FLOAT | Không | — |
| `avg_inference_ms` | FLOAT | Không | — |
| `avg_end_to_end_ms` | FLOAT | Không | — |
| `p95_end_to_end_ms` | FLOAT | Không | — |
| `edge_cpu_pct` | FLOAT | Không | — |
| `edge_ram_mb` | FLOAT | Không | — |

- INDEX `ix_edge_metrics_created_at`: `created_at`.
- INDEX `ix_edge_metrics_device_code`: `device_code`.
- INDEX `ix_edge_metrics_edge_node_code`: `edge_node_code`.
- INDEX `ix_edge_metrics_patient_id`: `patient_id`.
- INDEX `ix_edge_metrics_processing_mode`: `processing_mode`.
- INDEX `ix_edge_metrics_session_id`: `session_id`.
- UNIQUE `tự động`: `ingest_event_id`.

### `edge_nodes`

| Trường | PostgreSQL | NULL | Tham chiếu |
|---|---|---|---|
| `node_code` | VARCHAR(64) | Không | — |
| `name` | VARCHAR(255) | Không | — |
| `location` | VARCHAR(255) | Có | — |
| `mode` | VARCHAR(32) | Không | — |
| `model_version` | VARCHAR(64) | Không | — |
| `api_key` | VARCHAR(128) | Có | — |
| `status` | VARCHAR(32) | Không | — |
| `last_heartbeat_at` | TIMESTAMP WITH TIME ZONE | Có | — |
| `cpu_percent` | FLOAT | Không | — |
| `memory_mb` | FLOAT | Không | — |
| `offline_queue_size` | INTEGER | Không | — |
| `network_simulated_down` | BOOLEAN | Không | — |
| `hardware_info` | JSONB | Có | — |

- INDEX `ix_edge_nodes_created_at`: `created_at`.
- INDEX `ix_edge_nodes_status`: `status`.
- UNIQUE INDEX `ix_edge_nodes_node_code`: `node_code`.


### `monitoring_sessions`

| Trường | PostgreSQL | NULL | Tham chiếu |
|---|---|---|---|
| `patient_id` | VARCHAR(36) | Không | patients.id |
| `device_id` | VARCHAR(36) | Không | wearable_devices.id |
| `edge_node_id` | VARCHAR(36) | Không | edge_nodes.id |
| `assignment_id` | VARCHAR(36) | Không | device_assignments.id |
| `started_at` | TIMESTAMP WITH TIME ZONE | Không | — |
| `ended_at` | TIMESTAMP WITH TIME ZONE | Có | — |
| `status` | VARCHAR(32) | Không | — |
| `sample_rate_hz` | INTEGER | Không | — |
| `source` | VARCHAR(32) | Không | — |
| `config_json` | JSONB | Không | — |

- CHECK `ck_monitoring_sample_rate`: `sample_rate_hz = 360`.
- CHECK `ck_monitoring_source`: `source IN ('synthetic','mitbih')`.
- CHECK `ck_monitoring_status`: `status IN ('active','completed','interrupted')`.
- INDEX `ix_monitoring_sessions_created_at`: `created_at`.
- INDEX `ix_monitoring_sessions_device_id`: `device_id`.
- INDEX `ix_monitoring_sessions_edge_node_id`: `edge_node_id`.
- INDEX `ix_monitoring_sessions_patient_id`: `patient_id`.
- UNIQUE INDEX `uq_monitoring_active_device`: `device_id`; WHERE `status = 'active'`.

### `patient_access`

| Trường | PostgreSQL | NULL | Tham chiếu |
|---|---|---|---|
| `user_id` | VARCHAR(36) | Không | users.id |
| `patient_id` | VARCHAR(36) | Không | patients.id |
| `access_level` | VARCHAR(32) | Không | — |

- INDEX `ix_patient_access_created_at`: `created_at`.
- INDEX `ix_patient_access_patient_id`: `patient_id`.
- INDEX `ix_patient_access_user_id`: `user_id`.
- UNIQUE `uq_patient_access_user_patient`: `user_id, patient_id`.

### `patients`

| Trường | PostgreSQL | NULL | Tham chiếu |
|---|---|---|---|
| `patient_code` | VARCHAR(64) | Không | — |
| `full_name` | VARCHAR(255) | Không | — |
| `user_id` | VARCHAR(36) | Có | users.id |
| `assigned_doctor_id` | VARCHAR(36) | Có | users.id |
| `age` | INTEGER | Có | — |
| `gender` | VARCHAR(16) | Có | — |
| `emergency_contact` | VARCHAR(255) | Có | — |
| `bpm_low_threshold` | INTEGER | Không | — |
| `bpm_high_threshold` | INTEGER | Không | — |
| `medical_notes` | TEXT | Có | — |
| `extra_data` | JSONB | Có | — |

- INDEX `ix_patients_assigned_doctor_id`: `assigned_doctor_id`.
- INDEX `ix_patients_created_at`: `created_at`.
- UNIQUE INDEX `ix_patients_patient_code`: `patient_code`.
- UNIQUE `tự động`: `user_id`.


### `symptom_logs` (chỉ lưu lịch sử)

Không có producer, API hoặc giao diện triệu chứng/SOS. Giữ bảng để bảo toàn DB cũ; chỉ xóa khi có migration dữ liệu được duyệt.

| Trường | PostgreSQL | NULL | Tham chiếu |
|---|---|---|---|
| `patient_id` | VARCHAR(36) | Không | patients.id |
| `client_event_id` | VARCHAR(128) | Không | — |
| `fingerprint` | VARCHAR(64) | Không | — |
| `source` | VARCHAR(16) | Không | — |
| `symptom_type` | VARCHAR(32) | Không | — |
| `severity` | INTEGER | Không | — |
| `description` | TEXT | Không | — |
| `occurred_at` | TIMESTAMP WITH TIME ZONE | Không | — |
| `reported_at` | TIMESTAMP WITH TIME ZONE | Không | — |
| `reported_by` | VARCHAR(36) | Không | users.id |
| `session_id` | VARCHAR(36) | Có | monitoring_sessions.id |
| `segment_id` | VARCHAR(36) | Có | ecg_segments.id |
| `unavailable_reason` | VARCHAR(64) | Có | — |
| `alert_id` | VARCHAR(36) | Không | ecg_alerts.id |
| `status` | VARCHAR(16) | Không | — |
| `reviewed_at` | TIMESTAMP WITH TIME ZONE | Có | — |
| `reviewed_by` | VARCHAR(36) | Có | users.id |
| `closed_at` | TIMESTAMP WITH TIME ZONE | Có | — |
| `closed_by` | VARCHAR(36) | Có | users.id |
| `clinical_note` | TEXT | Có | — |

- CHECK `ck_symptom_severity`: `severity BETWEEN 1 AND 10`.
- CHECK `ck_symptom_source`: `source IN ('symptom','sos')`.
- CHECK `ck_symptom_status`: `status IN ('new','reviewed','closed')`.
- INDEX `ix_symptom_logs_created_at`: `created_at`.
- INDEX `ix_symptom_logs_patient_id`: `patient_id`.
- INDEX `ix_symptom_logs_session_id`: `session_id`.
- UNIQUE `tự động`: `alert_id`.
- UNIQUE `uq_symptom_patient_event`: `patient_id, client_event_id`.

### `users`

| Trường | PostgreSQL | NULL | Tham chiếu |
|---|---|---|---|
| `username` | VARCHAR(64) | Không | — |
| `email` | VARCHAR(255) | Có | — |
| `full_name` | VARCHAR(255) | Không | — |
| `password_hash` | VARCHAR(255) | Không | — |
| `role` | VARCHAR(32) | Không | — |
| `is_active` | BOOLEAN | Không | — |
| `token_version` | INTEGER | Không | — |

- INDEX `ix_users_created_at`: `created_at`.
- INDEX `ix_users_role`: `role`.
- UNIQUE INDEX `ix_users_email`: `email`.
- UNIQUE INDEX `ix_users_username`: `username`.

### `wearable_devices`

| Trường | PostgreSQL | NULL | Tham chiếu |
|---|---|---|---|
| `device_code` | VARCHAR(64) | Không | — |
| `name` | VARCHAR(255) | Không | — |
| `sensor_type` | VARCHAR(64) | Không | — |
| `sample_rate_hz` | INTEGER | Không | — |
| `patient_id` | VARCHAR(36) | Có | patients.id |
| `edge_node_id` | VARCHAR(36) | Có | edge_nodes.id |
| `battery_level` | FLOAT | Không | — |
| `sqi_score` | FLOAT | Không | — |
| `status` | VARCHAR(32) | Không | — |
| `inventory_status` | VARCHAR(32) | Không | — |
| `last_seen_at` | TIMESTAMP WITH TIME ZONE | Có | — |
| `extra_data` | JSONB | Có | — |

- CHECK `ck_device_inventory_status`: `inventory_status IN ('available','assigned','maintenance','retired')`.
- INDEX `ix_wearable_devices_created_at`: `created_at`.
- INDEX `ix_wearable_devices_edge_node_id`: `edge_node_id`.
- INDEX `ix_wearable_devices_patient_id`: `patient_id`.
- INDEX `ix_wearable_devices_status`: `status`.
- UNIQUE INDEX `ix_wearable_devices_device_code`: `device_code`.

## Contract ngoài kiểu cột

- `patients.extra_data.emergency_contacts` và `patients.emergency_contact`: lưu trữ lịch sử, đã bỏ contract API và form chỉnh sửa.
- `ai_models.provenance_json`: NULL nghĩa legacy/unverified; safe API phải phân biệt metric cũ với run đã kiểm. Artifact và split nghiên cứu không tự trở thành model active.
- `ai_analysis_jobs.input_json/result_json`: dữ liệu riêng tư và provenance, không trả nguyên file reference qua API công khai. Phạm vi chủ sở hữu/patient được kiểm ở backend.
- `edge_nodes.hardware_info`: desired/reported OTA theo contract Task8, không coi heartbeat ECG cũ là xác nhận deployment mới.
- `ecg_segments.file_ref`: file riêng tư ngoài static, kiểm hash/quyền qua API; metadata không thay dữ liệu waveform thực.
- Các số default legacy như SQI hoặc metric0 không đủ chứng minh có phép đo; báo cáo kiểm provenance và hiển thị thiếu dữ liệu khi mơ hồ.

## Nguồn schema

Hash dưới đây nhận diện source đã dùng tạo bảng này; không chứa giá trị DB. Graph cũ không được dùng thay source mới.

| File | SHA-256 |
|---|---|
| `application/models/__init__.py` | `d7fdb24e8197eb76cfaf9c2d934515acca796435edfcc4cfa0214c5ef9d5ee65` |
| `application/models/base.py` | `d26fc10576149254306c7472e702c93119d5fb8cae0134b04f16d3f559a44f99` |
| `application/models/model_ai_model.py` | `7a33af1c8d312a3523b9e969c23ba6a4165da510ef3043c5b1e52de4c2b2aefc` |
| `application/models/model_device.py` | `37fb4a27223fbcafb0023d019e3454f023a82e50210c04d0be7a104c1fe1751b` |
| `application/models/model_ecg_alert.py` | `d100f4132cb6e8af7b4c54e92ec3987a25f21eb7513f1c1435a3208e05a39743` |
| `application/models/model_ecg_segment.py` | `354c97df3c8b4878a593579a9739ae50ab6baac86a87e75b3008a770c342fca0` |
| `application/models/model_edge_metric.py` | `7418e7a38e58f78c09819b47a6e1a4463bd1fd52fb4f9114db6e6a7abdcaf286` |
| `application/models/model_monitoring.py` | `0ceda7acb4be95a3ab137cba4292844396f9177b6c2f31b74788bc552ebacb30` |
| `application/models/model_notification.py` | `d478ae81f5ae76e6eda49fdfb4cf5e37d911d0f1f30ef9541c4e2741ffb342f3` |
| `application/models/model_symptom.py` | `63ba8b575a15812f6c9ca583e01c1ca0b4d02c619639d6dc1fefda497fde6c5a` |
| `application/models/model_user.py` | `05628c34de5a515173475df827bf38427186b4f342b91c9326a495885d78efd3` |
| `application/models/model_wearer.py` | `cb64b52d4c74ff720d187a8f32d777eecea64acfa0afefb7fe775dcad3a87dfc` |
