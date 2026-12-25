(function () {
  "use strict";

  var UI = window.ECG_UI;
  var API = window.ECG_API;
  var WS = window.ECG_WS;
  var CANVAS = window.ECG_CANVAS;
  var I18N = window.ECG_I18N;
  var SHELL = window.ECG_SHELL;

  if (!UI || !API || !I18N || !SHELL) return;

  I18N.extend({
    vi: {
      "monitor.portal_title": "Điều khiển hệ thống ECG",
      "monitor.alert_class": "Loại cảnh báo",
      "monitor.previous_page": "Trang trước",
      "monitor.next_page": "Trang sau",
      "monitor.alert_page": "{start}–{end} / {total} cảnh báo",
      "monitor.alerts_scope": "Trong phạm vi được cấp quyền",
      "monitor.offline_page": "Đồng bộ muộn trong trang này",
      "monitor.offline_help": "Lưu tại Edge khi mất kết nối",
      "monitor.ai_file_reading": "Đang đọc file, chờ đọc xong rồi gửi.",
      "monitor.ai_file_error": "Không đọc được file. Chọn lại file ECG hợp lệ.",
      "monitor.export_limit": "CSV theo bộ lọc · tối đa 500 cảnh báo mới nhất",
      "monitor.alert_reason": "Lý do cảnh báo",
      "monitor.signal_time": "Thời gian tín hiệu",
      "monitor.received_time": "Cloud nhận lúc",
      "monitor.delayed_data": "Dữ liệu đến muộn · xem thời gian gốc",
      "monitor.research_result": "Kết quả nghiên cứu, không phải chẩn đoán",
      "monitor.ai_runtime": "Bộ phân tích ECG tại Cloud",
      "monitor.replay_title": "Phát lại bản ghi ECG",
      "monitor.replay_note": "Sóng lấy từ đúng dữ liệu đã gửi · 360 Hz · tốc độ 1× · không phải đo trực tiếp. Tiến độ phát sóng độc lập với tiến độ phân tích AI.",
      "monitor.replay_play": "Phát sóng",
      "monitor.replay_pause": "Tạm dừng",
      "monitor.replay_restart": "Phát lại từ đầu",
      "monitor.replay_seek": "Vị trí phát bản ghi ECG",
      "monitor.replay_ready": "Bấm Phát sóng để xem bản ghi",
      "monitor.replay_loading": "Đang đọc sóng từ file đã lưu…",
      "monitor.groq_title": "Giải thích ECG bằng Groq",
      "monitor.groq_action": "Phân tích bằng Groq",
      "monitor.groq_loading": "Groq đang phân tích…",
      "monitor.groq_privacy": "Khi bấm, chỉ số ECG và nhãn nhịp được gửi tới Groq. Không gửi tên, ID, ghi chú hoặc sóng thô. Kết quả hỗ trợ nghiên cứu, có thể sai; không thay đổi cảnh báo gốc.",
      "monitor.groq_evidence": "Bằng chứng được giải thích",
      "monitor.groq_checks": "Kiểm tra tiếp theo",
      "monitor.groq_limits": "Giới hạn",
      "monitor.groq_configured": "Groq đã cấu hình · kết nối được kiểm tra khi bấm phân tích",
      "monitor.groq_missing": "Groq chưa cấu hình · thêm GROQ_API_KEY tại backend",
      "monitor.edge_ai_wait": "AI tại Edge: chờ gói tín hiệu để xác minh bộ suy luận",
      "monitor.edge_ai": "Bộ suy luận tại Edge",
      "monitor.ai_loaded": "Mô hình ONNX đang hoạt động",
      "monitor.ai_fallback": "Đang dùng heuristic, chưa chạy mô hình AI",
      "monitor.ai_limit": "Model nghiên cứu MIT-BIH: recall S/F/Q bằng 0 trên tập kiểm thử cũ. Không dùng để loại trừ bệnh; điểm mô hình chưa được hiệu chuẩn xác suất.",
      "monitor.ai_rules": "AI phân loại hình thái nhịp. Luật BPM và SQI vẫn phát hiện nhịp nhanh/chậm, tín hiệu kém. Phân tích file không tự tạo cảnh báo cho người đeo.",

      "monitor.portal_subtitle": "Trung tâm điều khiển",
      "monitor.group_clinical": "Giám sát",
      "monitor.group_care": "Hạ tầng",
      "monitor.group_tools": "Dữ liệu & nghiên cứu",

      "monitor.tab_research": "Thực nghiệm",
      "monitor.tab_triage": "Giám sát ECG",
      "monitor.tab_alerts": "Cảnh báo ECG",
      "monitor.tab_schedule": "Thiết bị & người đeo",
      "monitor.tab_patients": "Người đeo & ngưỡng BPM",
      "monitor.tab_ailab": "Dữ liệu & phân tích",
      "monitor.desc_triage": "Theo dõi tín hiệu, kiểm tra chất lượng và ưu tiên sự kiện cần xem xét",
      "monitor.desc_alerts": "Đối chiếu bằng chứng ECG, xác nhận và theo dõi xử lý cảnh báo",
      "monitor.desc_schedule": "Quản lý nguồn thu, phiên đo và kết nối tới nút xử lý biên",
      "monitor.desc_ailab": "Chọn dữ liệu mẫu hoặc tải ECG để kiểm tra kết quả phân tích",
      "monitor.desc_research": "Đánh giá mô hình và so sánh xử lý tại Edge với Cloud",
      "monitor.metric_scope": "Trong phạm vi được cấp quyền",
      "monitor.metric_p0": "Cảnh báo mức nghiêm trọng",
      "monitor.metric_p1": "Sự kiện cần xem xét",
      "monitor.metric_fresh": "Cửa sổ cập nhật 30 giây",
      "monitor.signal_quality": "Chất lượng tín hiệu",
      "monitor.signal_sampled": "Lần đo gần nhất",
      "monitor.signal_source": "Nguồn phiên đo",
      "monitor.choose_wearer": "Chọn người đeo",
      "monitor.synthetic": "Dữ liệu mô phỏng",
      "monitor.queue_hint": "Chọn người đeo để xem tín hiệu và bằng chứng tương ứng",
      "monitor.reason.critical_alert": "Có cảnh báo nghiêm trọng",
      "monitor.reason.warning_alert": "Có cảnh báo cần xem xét",
      "monitor.reason.delayed_critical_alert": "Cảnh báo nghiêm trọng đồng bộ muộn",
      "monitor.reason.delayed_warning_alert": "Cảnh báo đồng bộ muộn",
      "monitor.reason.unknown_no_active_session": "Chưa có phiên đo hoạt động",
      "monitor.reason.unknown_no_data": "Chưa nhận được tín hiệu",
      "monitor.reason.unknown_clock_skew": "Cần kiểm tra đồng hồ thiết bị",
      "monitor.reason.unknown_stale_data": "Tín hiệu đã quá hạn cập nhật",
      "monitor.reason.technical_poor_signal": "Chất lượng tín hiệu thấp",
      "monitor.reason.monitored_no_new_event": "Chưa có sự kiện mới",

      "monitor.kpi_total_patients": "Người đeo trong danh sách",
      "monitor.kpi_p0": "Ưu tiên P0 (Khẩn cấp)",
      "monitor.kpi_p1": "Ưu tiên P1 (Theo dõi)",
      "monitor.kpi_measured": "Có tín hiệu đo (<30s)",
      "monitor.kpi_alerts_new": "Cảnh báo mới",
      "monitor.kpi_alerts_total": "Tổng cảnh báo",

      "monitor.triage_queue": "Hàng đợi phân loại ưu tiên",
      "monitor.triage_priority": "Mức ưu tiên",
      "monitor.triage_patient": "Người đeo",
      "monitor.triage_reason": "Lý do phân loại",
      "monitor.triage_state": "Trạng thái dữ liệu",
      "monitor.triage_occurred": "Thời điểm sự cố",
      "monitor.triage_delayed": "Trễ đồng bộ",
      "monitor.triage_inspector": "Trình xem sóng ECG trực tiếp & lưu trữ",
      "monitor.triage_select_hint": "Chọn người đeo trong danh sách để xem sóng ECG và các đoạn đã lưu.",
      "monitor.triage_honesty_note": "Trạng thái có dữ liệu đo không đồng nghĩa sức khỏe bình thường; cần đối chiếu lâm sàng.",
      "monitor.triage_live_stream": "Sóng ECG · Luồng trực tiếp",
      "monitor.triage_stored_segments": "Đoạn sóng ECG đã lưu",
      "monitor.triage_load_waveform": "Tải sóng",
      "monitor.triage_download_f32": "Tải .f32",
      "monitor.triage_patient_pdf": "Báo cáo PDF",

      "monitor.demo_title": "Kịch bản mô phỏng",
      "monitor.demo_device": "Mã thiết bị",
      "monitor.demo_event": "Loại sự kiện",
      "monitor.demo_duration": "Thời lượng (giây)",
      "monitor.demo_noise": "Mức nhiễu (0–2)",
      "monitor.demo_battery": "Pin (%)",
      "monitor.demo_inject_btn": "Chèn sự kiện",
      "monitor.demo_check_btn": "Kiểm tra lệnh phiên",
      "monitor.demo_injected_ok": "Đã gửi lệnh mô phỏng cho phiên {session}",
      "monitor.demo_no_session": "Chưa có phiên tổng hợp hoạt động để kiểm tra lệnh.",

      "monitor.filter_priority": "Mức ưu tiên",
      "monitor.filter_state": "Trạng thái tín hiệu",
      "monitor.filter_source": "Nguồn sự kiện",
      "monitor.filter_severity": "Mức độ",
      "monitor.filter_status": "Trạng thái",
      "monitor.filter_offline_only": "Chỉ bản ghi đồng bộ ngoại tuyến",
      "monitor.filter_patient": "Lọc người đeo",

      "monitor.alerts_title": "Danh sách cảnh báo ECG",
      "monitor.alerts_detail": "Chi tiết sóng & đánh giá lâm sàng",
      "monitor.alerts_select_hint": "Chọn một cảnh báo để xem đoạn sóng ECG, độ trễ xử lý, nhật ký gửi tin và đánh giá lâm sàng.",
      "monitor.alerts_notifications_log": "Nhật ký chuyển phát thông báo",
      "monitor.alerts_eval_title": "Đánh giá & xử lý cảnh báo",
      "monitor.alerts_resolved_locked": "Cảnh báo đã xử lý xong: trạng thái và lý do kết thúc được khóa bất biến; chỉ có thể cập nhật phản hồi độ chính xác.",
      "monitor.alerts_feedback": "Đánh giá thuật toán",
      "monitor.alerts_note": "Ghi chú người giám sát",
      "monitor.alerts_resolution_reason": "Lý do hoàn tất xử lý",
      "monitor.alerts_resolution_required": "Vui lòng nhập lý do hoàn tất xử lý hoặc ghi chú khi chuyển sang Đã xử lý.",
      "monitor.alerts_save_eval": "Lưu đánh giá",
      "monitor.alerts_update_ack": "Cập nhật xử lý",
      "monitor.alerts_updated": "Đã cập nhật cảnh báo thành công",


      "monitor.devices_title": "Cấp phát thiết bị đeo & phiên theo dõi",
      "monitor.assign_device_btn": "Cấp phát thiết bị",
      "monitor.assign_modal_title": "Gắn thiết bị cho người đeo",
      "monitor.assign_device_label": "Thiết bị khả dụng",
      "monitor.assign_patient_label": "Người đeo",
      "monitor.assign_source_label": "Nguồn tín hiệu phiên đo",
      "monitor.assign_notes_label": "Ghi chú cấp phát",
      "monitor.assign_success": "Đã cấp phát thiết bị và mở phiên theo dõi {session}",
      "monitor.assignments_list": "Lịch sử cấp phát thiết bị",
      "monitor.sessions_list": "Danh sách phiên theo dõi ECG",
      "monitor.return_device": "Thu hồi thiết bị",
      "monitor.stop_session": "Dừng phiên",
      "monitor.device_returned": "Đã thu hồi thiết bị và đóng phiên theo dõi",
      "monitor.session_stopped": "Đã dừng phiên theo dõi",

      "monitor.patients_title": "Quản lý hồ sơ người bệnh & ngưỡng BPM",
      "monitor.patient_create_btn": "Thêm người bệnh",
      "monitor.patient_edit_btn": "Ngưỡng & ghi chú",
      "monitor.patient_timeline_btn": "Dòng thời gian",
      "monitor.patient_code": "Mã BN",
      "monitor.patient_name": "Họ và tên",
      "monitor.patient_age": "Tuổi",
      "monitor.patient_gender": "Giới tính",
      "monitor.patient_thresholds": "Ngưỡng BPM (Thấp – Cao)",
      "monitor.patient_bpm_low": "Ngưỡng nhịp tim thấp (BPM)",
      "monitor.patient_bpm_high": "Ngưỡng nhịp tim cao (BPM)",
      "monitor.patient_bpm_invalid": "Ngưỡng BPM thấp phải nhỏ hơn ngưỡng BPM cao (1–300).",
      "monitor.patient_notes": "Ghi chú bệnh lý",
      "monitor.patient_add_contact": "Thêm liên hệ",
      "monitor.patient_saved": "Đã lưu hồ sơ người bệnh",
      "monitor.patient_created": "Đã tạo hồ sơ người bệnh mới",

      "monitor.ai_sandbox_title": "Kiểm thử nhanh tín hiệu ECG (Research Sandbox)",
      "monitor.ai_preset_normal": "Mẫu Normal",
      "monitor.ai_preset_pvc": "Mẫu PVC",
      "monitor.ai_preset_tachy": "Mẫu Tachycardia",
      "monitor.ai_preset_leadoff": "Mẫu Lead-off",
      "monitor.ai_custom_samples": "Hoặc dán mảng mẫu mV (JSON array hoặc CSV 1 cột, 360–10.800 mẫu)",
      "monitor.ai_run_custom": "Phân tích mẫu tùy chỉnh",
      "monitor.ai_sample_bounds": "Số lượng mẫu phân tích nhanh phải nằm trong khoảng 360 đến 10.800.",
      "monitor.ai_jobs_title": "Tác vụ phân tích tệp ECG bất đồng bộ",
      "monitor.ai_upload_file": "Chọn tệp CSV hoặc JSON (360–216.000 mẫu)",
      "monitor.ai_filename": "Tên tệp hợp lệ",
      "monitor.ai_submit_job": "Gửi tác vụ phân tích",
      "monitor.ai_job_bounds": "Dữ liệu tải lên cần từ 360 đến 216.000 mẫu mV hợp lệ.",
      "monitor.ai_view_waveform": "Xem sóng",
      "monitor.ai_cancel_job": "Hủy tác vụ",
      "monitor.ai_download_json": "Tải JSON",

    },
    en: {
      "monitor.alert_class": "Alert class",
      "monitor.previous_page": "Previous page",
      "monitor.next_page": "Next page",
      "monitor.alert_page": "{start}–{end} / {total} alerts",
      "monitor.alerts_scope": "Within assigned access",
      "monitor.offline_page": "Offline sync on this page",
      "monitor.offline_help": "Stored at Edge while disconnected",
      "monitor.ai_file_reading": "Reading file. Wait before submitting.",
      "monitor.ai_file_error": "Could not read file. Select a valid ECG file again.",
      "monitor.export_limit": "Filtered CSV · at most 500 latest alerts",
      "monitor.alert_reason": "Alert reason",
      "monitor.signal_time": "Signal time",
      "monitor.received_time": "Cloud received at",
      "monitor.delayed_data": "Delayed data · check original time",
      "monitor.research_result": "Research result, not a diagnosis",
      "monitor.ai_runtime": "Cloud ECG analysis engine",
      "monitor.replay_title": "ECG recording playback",
      "monitor.replay_note": "Waveform from the submitted samples · 360 Hz · 1× speed · recorded, not live. Playback progress is separate from AI analysis progress.",
      "monitor.replay_play": "Play waveform",
      "monitor.replay_pause": "Pause",
      "monitor.replay_restart": "Restart playback",
      "monitor.replay_seek": "ECG playback position",
      "monitor.replay_ready": "Press Play waveform to view the recording",
      "monitor.replay_loading": "Reading waveform from the stored file…",
      "monitor.groq_title": "ECG explanation with Groq",
      "monitor.groq_action": "Analyze with Groq",
      "monitor.groq_loading": "Groq is analyzing…",
      "monitor.groq_privacy": "Clicking sends ECG metrics and beat labels to Groq. No names, IDs, notes or raw waveforms. Research explanation may be wrong and never changes the original alert. Generated text is in Vietnamese.",
      "monitor.groq_evidence": "Explained evidence",
      "monitor.groq_checks": "Suggested checks",
      "monitor.groq_limits": "Limitations",
      "monitor.groq_configured": "Groq configured · connection checked when analysis is requested",
      "monitor.groq_missing": "Groq not configured · set GROQ_API_KEY on the backend",
      "monitor.edge_ai_wait": "Edge AI: waiting for a signal packet to verify inference",
      "monitor.edge_ai": "Edge inference engine",
      "monitor.ai_loaded": "ONNX model active",
      "monitor.ai_fallback": "Heuristic active; AI model is not running",
      "monitor.ai_limit": "MIT-BIH research model: S/F/Q recall is zero on the saved test set. Cannot rule out disease; model scores are not calibrated probabilities.",
      "monitor.ai_rules": "AI classifies beat morphology. BPM and SQI rules still detect rate thresholds and poor signal. File analysis does not create wearer alerts.",

      "monitor.portal_title": "ECG monitoring & alerts",
      "monitor.portal_subtitle": "Control center",
      "monitor.group_clinical": "Monitoring & triage",
      "monitor.group_care": "Wearers & devices",
      "monitor.group_tools": "Data & research",

      "monitor.tab_research": "Experiments",
      "monitor.tab_triage": "ECG monitoring",
      "monitor.tab_alerts": "ECG alerts",
      "monitor.tab_schedule": "Devices & sessions",
      "monitor.tab_patients": "Wearers & BPM thresholds",
      "monitor.tab_ailab": "Data & analysis",
      "monitor.desc_triage": "Inspect signals, check quality and prioritize events for review",
      "monitor.desc_alerts": "Review ECG evidence, acknowledge alerts and track resolution",
      "monitor.desc_schedule": "Manage signal sources, measurement sessions and Edge connections",
      "monitor.desc_ailab": "Choose sample data or upload ECG to inspect analysis results",
      "monitor.desc_research": "Evaluate models and compare Edge with Cloud processing",
      "monitor.metric_scope": "Within your authorized scope",
      "monitor.metric_p0": "Critical ECG alerts",
      "monitor.metric_p1": "Events requiring review",
      "monitor.metric_fresh": "30-second freshness window",
      "monitor.signal_quality": "Signal quality",
      "monitor.signal_sampled": "Last measurement",
      "monitor.signal_source": "Session source",
      "monitor.choose_wearer": "Select wearer",
      "monitor.synthetic": "Synthetic data",
      "monitor.queue_hint": "Select a wearer to inspect their signal and evidence",
      "monitor.reason.critical_alert": "Critical alert needs review",
      "monitor.reason.warning_alert": "Warning needs review",
      "monitor.reason.delayed_critical_alert": "Delayed critical alert",
      "monitor.reason.delayed_warning_alert": "Delayed warning",
      "monitor.reason.unknown_no_active_session": "No active session",
      "monitor.reason.unknown_no_data": "No signal received",
      "monitor.reason.unknown_clock_skew": "Check device clock",
      "monitor.reason.unknown_stale_data": "Signal update overdue",
      "monitor.reason.technical_poor_signal": "Poor signal quality",
      "monitor.reason.monitored_no_new_event": "No new event",

      "monitor.kpi_total_patients": "Scoped patients",
      "monitor.kpi_p0": "Priority P0 (Critical)",
      "monitor.kpi_p1": "Priority P1 (Warning)",
      "monitor.kpi_measured": "Fresh telemetry (<30s)",
      "monitor.kpi_alerts_new": "New alerts",
      "monitor.kpi_alerts_total": "Total alerts",

      "monitor.triage_queue": "Triage priority queue",
      "monitor.triage_priority": "Priority",
      "monitor.triage_patient": "Wearer",
      "monitor.triage_reason": "Triage reason",
      "monitor.triage_state": "Data state",
      "monitor.triage_occurred": "Occurred at",
      "monitor.triage_delayed": "Delayed sync",
      "monitor.triage_inspector": "Live & stored waveform inspector",
      "monitor.triage_select_hint": "Select a patient row on the left to inspect live WebSocket ECG and stored segments.",
      "monitor.triage_honesty_note": "Measurement availability never implies normal health; always correlate clinically.",
      "monitor.triage_live_stream": "Live ECG preview stream (WebSocket)",
      "monitor.triage_stored_segments": "Stored ECG segments",
      "monitor.triage_load_waveform": "Load waveform",
      "monitor.triage_download_f32": "Download .f32",
      "monitor.triage_patient_pdf": "Report PDF",

      "monitor.demo_title": "Demo event injection toolbar (Demo/Dev)",
      "monitor.demo_device": "Device code",
      "monitor.demo_event": "Event type",
      "monitor.demo_duration": "Duration (s)",
      "monitor.demo_noise": "Noise level (0–2)",
      "monitor.demo_battery": "Battery (%)",
      "monitor.demo_inject_btn": "Inject event",
      "monitor.demo_check_btn": "Inspect session command",
      "monitor.demo_injected_ok": "Demo command queued for session {session}",
      "monitor.demo_no_session": "No active synthetic session selected for command status.",

      "monitor.filter_priority": "Priority",
      "monitor.filter_state": "Data state",
      "monitor.filter_source": "Origin",
      "monitor.filter_severity": "Severity",
      "monitor.filter_status": "Status",
      "monitor.filter_offline_only": "Offline-synced only",
      "monitor.filter_patient": "Filter wearer",

      "monitor.alerts_title": "ECG alerts feed",
      "monitor.alerts_detail": "Waveform snapshot & clinical evaluation",
      "monitor.alerts_select_hint": "Select an alert to inspect its ECG snapshot, latency metrics, notification log, and evaluation.",
      "monitor.alerts_notifications_log": "Notification dispatch log",
      "monitor.alerts_eval_title": "Alert evaluation & workflow",
      "monitor.alerts_resolved_locked": "Alert is resolved: status and resolution reason are immutable; only clinical accuracy feedback may be updated.",
      "monitor.alerts_feedback": "Clinical feedback",
      "monitor.alerts_note": "Monitor note",
      "monitor.alerts_resolution_reason": "Resolution reason",
      "monitor.alerts_resolution_required": "Enter a resolution reason or note before marking an alert resolved.",
      "monitor.alerts_save_eval": "Save feedback",
      "monitor.alerts_update_ack": "Update alert status",
      "monitor.alerts_updated": "Alert updated",


      "monitor.devices_title": "Wearable assignments & monitoring sessions",
      "monitor.assign_device_btn": "Assign device",
      "monitor.assign_modal_title": "Assign wearable device to wearer",
      "monitor.assign_device_label": "Available wearable",
      "monitor.assign_patient_label": "Wearer",
      "monitor.assign_source_label": "Telemetry source",
      "monitor.assign_notes_label": "Assignment notes",
      "monitor.assign_success": "Device assigned and session {session} started",
      "monitor.assignments_list": "Device assignments",
      "monitor.sessions_list": "Monitoring sessions",
      "monitor.return_device": "Return device",
      "monitor.stop_session": "Stop session",
      "monitor.device_returned": "Wearable returned and session closed",
      "monitor.session_stopped": "Monitoring session stopped",

      "monitor.patients_title": "Patients & clinical BPM thresholds",
      "monitor.patient_create_btn": "Create patient",
      "monitor.patient_edit_btn": "Edit thresholds",
      "monitor.patient_timeline_btn": "Timeline",
      "monitor.patient_code": "Wearer code",
      "monitor.patient_name": "Full name",
      "monitor.patient_age": "Age",
      "monitor.patient_gender": "Gender",
      "monitor.patient_thresholds": "BPM thresholds (Low – High)",
      "monitor.patient_bpm_low": "Low BPM threshold",
      "monitor.patient_bpm_high": "High BPM threshold",
      "monitor.patient_bpm_invalid": "Low BPM threshold must be strictly less than high BPM threshold (1–300).",
      "monitor.patient_notes": "Medical notes",
      "monitor.patient_add_contact": "Add contact",
      "monitor.patient_saved": "Wearer record updated",
      "monitor.patient_created": "Wearer record created",

      "monitor.ai_sandbox_title": "Quick ECG signal sandbox (Research only)",
      "monitor.ai_preset_normal": "Normal preset",
      "monitor.ai_preset_pvc": "PVC preset",
      "monitor.ai_preset_tachy": "Tachycardia preset",
      "monitor.ai_preset_leadoff": "Lead-off preset",
      "monitor.ai_custom_samples": "Or paste custom mV samples (JSON array or single-column CSV, 360–10,800 samples)",
      "monitor.ai_run_custom": "Analyze custom samples",
      "monitor.ai_sample_bounds": "Quick sandbox custom samples must contain between 360 and 10,800 finite values.",
      "monitor.ai_jobs_title": "Async ECG analysis jobs",
      "monitor.ai_upload_file": "Select CSV or JSON file (360–216,000 samples)",
      "monitor.ai_filename": "Sanitized filename",
      "monitor.ai_submit_job": "Submit analysis job",
      "monitor.ai_job_bounds": "Uploaded signal must contain 360 to 216,000 valid mV samples.",
      "monitor.ai_view_waveform": "View waveform",
      "monitor.ai_cancel_job": "Cancel job",
      "monitor.ai_download_json": "Download JSON",

    }
  });

  function t(key, vars) {
    return I18N.t(key, vars);
  }

  function fmtNull(val, unit) {
    if (typeof val === "number" && Number.isFinite(val)) {
      val = val.toLocaleString(I18N.getLang() === "vi" ? "vi-VN" : "en-US", { maximumFractionDigits: unit === "ms" ? 2 : 3 });
    }
    return I18N.fmtNull(val, unit);
  }

  function fmtDate(iso) {
    return I18N.fmtDateTime(iso);
  }

  function fmtStatus(s) {
    return I18N.fmtStatus(s);
  }

  var state = {
    user: null,
    activeTab: "triage",
    patients: [],
    triageRows: [],
    triageFilters: { priority: "", state: "", source: "" },
    selectedTriagePatientId: "",
    triageSegments: [],
    selectedSegmentId: "",
    selectedSegmentWaveform: null,
    liveRenderer: null,
    liveCanvas: null,
    livePatientId: "",
    lastDemoSessionId: "",
    demoStatus: null,

    alerts: [],
    alertCounts: { total: 0, new: 0 },
    alertFilters: { severity: "", status: "", offline_only: false, source: "", beat_class: "" },
    alertOffset: 0,
    alertTotal: 0,
    selectedAlertId: "",
    selectedAlertDetail: null,
    alertDrafts: Object.create(null),
    alertRequest: 0,

    assignments: [],
    sessions: [],
    devices: [],


    aiAnalysis: null,
    aiAnalysisRequest: null,
    aiReplay: null,
    replayPlayers: [],
    aiJobs: [],
    aiJobsPollTimer: null,

  };

  function patientById(pid) {
    if (!pid) return null;
    for (var i = 0; i < state.patients.length; i++) {
      if (state.patients[i].id === pid) return state.patients[i];
    }
    return null;
  }

  function patientLabel(pid) {
    var p = patientById(pid);
    if (!p) return pid ? pid.slice(0, 8) : t("common.na");
    return p.patient_code + " · " + p.full_name;
  }

  function deviceById(did) {
    for (var i = 0; i < state.devices.length; i++) {
      if (state.devices[i].id === did) return state.devices[i];
    }
    return null;
  }

  function makeBadge(text, variant) {
    return UI.el("span", {
      className: "badge " + (variant ? "badge-" + variant : "badge-neutral"),
      textContent: text
    });
  }

  function priorityBadge(p) {
    if (p === 0) return makeBadge("P0", "danger");
    if (p === 1) return makeBadge("P1", "warn");
    return makeBadge("P2", "neutral");
  }

  function severityBadge(sev) {
    var v = sev === "critical" ? "danger" : sev === "warning" ? "warn" : "primary";
    return makeBadge(String(sev || "--").toUpperCase(), v);
  }

  function stopAiJobsPolling() {
    if (state.aiJobsPollTimer) {
      clearInterval(state.aiJobsPollTimer);
      state.aiJobsPollTimer = null;
    }
  }

  function destroyLiveRenderer() {
    if (state.liveRenderer) {
      state.liveRenderer.destroy();
      state.liveRenderer = null;
    }
    state.liveCanvas = null;
    state.livePatientId = "";
  }

  async function refreshAlertBadge() {
    try {
      var counts = await API.get("/api/v1/alerts/count");
      state.alertCounts = counts || { total: 0, new: 0 };
      SHELL.setBadge("alerts", counts && counts.new ? counts.new : 0);
    } catch (_) {}
  }

  async function loadSharedReferenceData() {
    var tasks = [
      API.get("/api/v1/wearers").then(function (r) { state.patients = (r && r.objects) || []; }).catch(function () {}),
      API.get("/api/v1/devices").then(function (r) { state.devices = (r && r.objects) || []; }).catch(function () {}),
      API.get("/api/v1/monitoring-sessions").then(function (r) { state.sessions = (r && r.objects) || []; }).catch(function () {}),
      refreshAlertBadge()
    ];
    await Promise.all(tasks);
  }

  async function downloadFile(path, filename, mime) {
    try {
      await API.downloadBlob(path, filename, mime);
    } catch (err) {
      UI.toast(err.message || t("error.generic"), "error");
    }
  }

  async function openAuthorizedHtmlReport(patientId) {
    var token = API.getToken();
    var headers = token ? { Authorization: "Bearer " + token } : {};
    try {
      var res = await fetch("/api/v1/wearers/" + encodeURIComponent(patientId) + "/report", { headers: headers });
      if (!res.ok) throw new Error("HTTP " + res.status);
      var html = await res.text();
      var blob = new Blob([html], { type: "text/html;charset=utf-8" });
      var url = URL.createObjectURL(blob);
      var win = window.open(url, "_blank", "noopener");
      if (!win) {
        var anchor = document.createElement("a");
        anchor.href = url;
        anchor.download = "patient-report-" + patientId.slice(0, 8) + ".html";
        document.body.appendChild(anchor);
        anchor.click();
        anchor.remove();
      }
      setTimeout(function () { URL.revokeObjectURL(url); }, 10000);
    } catch (err) {
      UI.toast(err && err.message ? err.message : t("error.generic"), "error");
    }
  }

  // =========================================================================
  // TAB 1: TRIAGE QUEUE & LIVE ECG
  // =========================================================================
  async function fetchTriageData() {
    var params = new URLSearchParams();
    if (state.triageFilters.priority !== "") params.set("priority", state.triageFilters.priority);
    if (state.triageFilters.state) params.set("state", state.triageFilters.state);
    if (state.triageFilters.source) params.set("source", state.triageFilters.source);
    var qs = params.toString();
    var res = await API.get("/api/v1/triage" + (qs ? "?" + qs : ""));
    state.triageRows = (res && res.objects) || [];
    if (state.selectedTriagePatientId) {
      var stillExists = state.triageRows.some(function (r) { return r.patient_id === state.selectedTriagePatientId; });
      if (!stillExists) {
        state.selectedTriagePatientId = "";
        state.triageSegments = [];
        state.selectedSegmentId = "";
        state.selectedSegmentWaveform = null;
      }
    }
  }

  async function selectTriagePatient(patientId) {
    destroyLiveRenderer();
    state.selectedTriagePatientId = patientId;
    state.triageSegments = [];
    state.selectedSegmentId = "";
    state.selectedSegmentWaveform = null;
    try {
      var segRes = await API.get("/api/v1/ecg-segments?patient_id=" + encodeURIComponent(patientId) + "&limit=20");
      if (patientId !== state.selectedTriagePatientId) return;
      state.triageSegments = (segRes && segRes.objects) || [];
      if (state.triageSegments.length > 0 && state.triageSegments[0].state === "ready") {
        await loadSegmentWaveform(state.triageSegments[0].id);
        return;
      }
    } catch (err) {
      UI.toast(err.message || t("error.generic"), "error");
    }
    if (state.activeTab === "triage") {
      renderTriageView(SHELL.getTabContainer());
    }
  }

  async function loadSegmentWaveform(segmentId) {
    state.selectedSegmentId = segmentId;
    try {
      var waveform = await API.get("/api/v1/ecg-segments/" + encodeURIComponent(segmentId) + "/waveform");
      if (segmentId !== state.selectedSegmentId) return;
      state.selectedSegmentWaveform = waveform;
    } catch (err) {
      state.selectedSegmentWaveform = null;
      UI.toast(err.message || t("error.generic"), "error");
    }
    if (state.activeTab === "triage") {
      renderTriageView(SHELL.getTabContainer());
    }
  }

  function renderTriageView(container) {
    if (state.activeTab !== "triage" || container !== SHELL.getTabContainer()) return;
    UI.clear(container);

    var rows = state.triageRows;
    var p0Count = rows.filter(function (r) { return r.priority === 0; }).length;
    var p1Count = rows.filter(function (r) { return r.priority === 1; }).length;
    var measuredCount = rows.filter(function (r) { return r.state === "measurement_available"; }).length;

    var kpiGrid = UI.el("div", { className: "kpi-grid" }, [
      UI.el("div", { className: "kpi-card" }, [
        UI.el("span", { className: "kpi-label", textContent: t("monitor.kpi_total_patients") }),
        UI.el("span", { className: "kpi-value", textContent: String(rows.length) }),
        UI.el("span", { className: "kpi-meta", textContent: t("monitor.metric_scope") })
      ]),
      UI.el("div", { className: "kpi-card" }, [
        UI.el("span", { className: "kpi-label", textContent: t("monitor.kpi_p0") }),
        UI.el("span", { className: "kpi-value", style: { color: p0Count > 0 ? "var(--color-danger)" : "var(--color-fg)" }, textContent: String(p0Count) }),
        UI.el("span", { className: "kpi-meta", textContent: t("monitor.metric_p0") })
      ]),
      UI.el("div", { className: "kpi-card" }, [
        UI.el("span", { className: "kpi-label", textContent: t("monitor.kpi_p1") }),
        UI.el("span", { className: "kpi-value", style: { color: p1Count > 0 ? "var(--color-warn)" : "var(--color-fg)" }, textContent: String(p1Count) }),
        UI.el("span", { className: "kpi-meta", textContent: t("monitor.metric_p1") })
      ]),
      UI.el("div", { className: "kpi-card" }, [
        UI.el("span", { className: "kpi-label", textContent: t("monitor.kpi_measured") }),
        UI.el("span", { className: "kpi-value", textContent: String(measuredCount) }),
        UI.el("span", { className: "kpi-meta", textContent: t("monitor.metric_fresh") })
      ])
    ]);

    // Filters
    var priSel = UI.el("select", {
      className: "select",
      "aria-label": t("monitor.filter_priority"),
      onChange: async function () {
        state.triageFilters.priority = priSel.value;
        await fetchTriageData();
        renderTriageView(container);
      }
    }, [
      UI.el("option", { value: "", textContent: t("monitor.filter_priority") + ": " + t("common.all"), selected: state.triageFilters.priority === "" }),
      UI.el("option", { value: "0", textContent: "P0 - Critical", selected: state.triageFilters.priority === "0" }),
      UI.el("option", { value: "1", textContent: "P1 - Warning", selected: state.triageFilters.priority === "1" }),
      UI.el("option", { value: "2", textContent: "P2 - Routine", selected: state.triageFilters.priority === "2" })
    ]);

    var stateSel = UI.el("select", {
      className: "select",
      "aria-label": t("monitor.filter_state"),
      onChange: async function () {
        state.triageFilters.state = stateSel.value;
        await fetchTriageData();
        renderTriageView(container);
      }
    }, ["", "measurement_available", "stale", "poor_signal", "no_active_session", "no_data", "clock_skew"].map(function (st) {
      return UI.el("option", {
        value: st,
        textContent: st ? fmtStatus(st) : t("monitor.filter_state") + ": " + t("common.all"),
        selected: state.triageFilters.state === st
      });
    }));

    var srcSel = UI.el("select", {
      className: "select",
      "aria-label": t("monitor.filter_source"),
      onChange: async function () {
        state.triageFilters.source = srcSel.value;
        await fetchTriageData();
        renderTriageView(container);
      }
    }, ["", "legacy", "ai", "rule", "device"].map(function (src) {
      return UI.el("option", {
        value: src,
        textContent: src ? src.toUpperCase() : t("monitor.filter_source") + ": " + t("common.all"),
        selected: state.triageFilters.source === src
      });
    }));

    var toolbar = UI.el("div", { className: "toolbar" }, [
      UI.el("div", { className: "filter-bar" }, [priSel, stateSel, srcSel])
    ]);

    // Left: Triage table
    var tableCardBody;
    if (rows.length === 0) {
      tableCardBody = UI.renderEmptyState({ iconName: "activity" });
    } else {
      tableCardBody = UI.el("div", { className: "table-scroll" }, UI.el("table", { className: "data-table" }, [
        UI.el("thead", null, UI.el("tr", null, [
          UI.el("th", { textContent: t("monitor.triage_priority") }),
          UI.el("th", { textContent: t("monitor.triage_patient") }),
          UI.el("th", { textContent: t("monitor.triage_reason") }),
          UI.el("th", { textContent: t("monitor.triage_state") }),
          UI.el("th", { textContent: t("monitor.triage_occurred") })
        ])),
        UI.el("tbody", null, rows.map(function (r) {
          var isSelected = r.patient_id === state.selectedTriagePatientId;
          return UI.el("tr", {
            className: isSelected ? "row-selected" : "",
            style: { cursor: "pointer" },
            onClick: function () { selectTriagePatient(r.patient_id); }
          }, [
            UI.el("td", null, [
              priorityBadge(r.priority),
              r.delayed ? UI.el("span", { className: "badge badge-warn", style: { marginLeft: "6px" }, textContent: t("monitor.triage_delayed") }) : null
            ]),
            UI.el("td", null, [
              UI.el("button", {
                type: "button", className: "wearer-row-button", textContent: r.full_name,
                "aria-pressed": isSelected ? "true" : "false",
                onClick: function (event) { event.stopPropagation(); selectTriagePatient(r.patient_id); }
              }),
              UI.el("div", { className: "mono text-xs muted", textContent: r.patient_code })
            ]),
            UI.el("td", null, [
              UI.el("div", { className: "text-sm", textContent: r.reason ? t("monitor.reason." + r.reason) : "--" }),
              r.source ? UI.el("span", { className: "text-xs muted", textContent: r.source }) : null
            ]),
            UI.el("td", null, makeBadge(fmtStatus(r.state), r.state)),
            UI.el("td", { className: "mono text-xs", textContent: r.occurred_at ? fmtDate(r.occurred_at) : t("common.na") })
          ]);
        }))
      ]));
    }

    var triageTableCard = UI.el("div", { className: "card triage-table" }, [
      UI.el("div", { className: "card-header" }, [
        UI.el("h2", { className: "card-title", textContent: t("monitor.triage_queue") }),
        UI.el("span", { className: "badge badge-neutral mono", textContent: String(rows.length) })
      ]),
      UI.el("p", { className: "text-sm muted section-hint", textContent: t("monitor.queue_hint") }),
      toolbar,
      tableCardBody
    ]);

    // Right: Waveform Inspector
    var selectedRow = rows.find(function (r) { return r.patient_id === state.selectedTriagePatientId; }) || null;
    var inspectorContent = [];
    if (!selectedRow) {
      destroyLiveRenderer();
      inspectorContent.push(UI.renderEmptyState({
        iconName: "heart-pulse",
        title: t("monitor.triage_inspector"),
        message: t("monitor.triage_select_hint")
      }));
    } else {
      if (state.livePatientId !== selectedRow.patient_id || !state.liveRenderer) {
        destroyLiveRenderer();
        state.livePatientId = selectedRow.patient_id;
        state.liveCanvas = UI.el("canvas", { className: "ecg-canvas", width: 1120, height: 300, role: "img", "aria-label": t("monitor.triage_live_stream") });
        state.liveRenderer = CANVAS.createLiveRenderer(state.liveCanvas, {
          maxSamples: 1440, sampleRateHz: 360, label: selectedRow.patient_code
        });
      }
      var liveCanvas = state.liveCanvas;

      var segControls = null;
      if (state.triageSegments.length > 0) {
        var segSel = UI.el("select", {
          className: "select",
          onChange: function () {
            if (segSel.value) loadSegmentWaveform(segSel.value);
          }
        }, state.triageSegments.map(function (seg) {
          return UI.el("option", {
            value: seg.id,
            selected: seg.id === state.selectedSegmentId,
            textContent: (seg.sampled_at ? fmtDate(seg.sampled_at) : seg.id.slice(0, 8)) + " (" + seg.state + ")"
          });
        }));

        var activeSeg = state.triageSegments.find(function (s) { return s.id === state.selectedSegmentId; }) || state.triageSegments[0];
        segControls = UI.el("div", { className: "toolbar" }, [
          segSel,
          UI.el("div", { className: "btn-group" }, [
            UI.el("button", {
              type: "button",
              className: "btn btn-outline btn-sm",
              onClick: function () { if (segSel.value) loadSegmentWaveform(segSel.value); }
            }, [UI.icon("activity", 15), t("monitor.triage_load_waveform")]),
            activeSeg && activeSeg.state === "ready" ? UI.el("button", {
              type: "button",
              className: "btn btn-outline btn-sm",
              onClick: function () {
                downloadFile("/api/v1/ecg-segments/" + encodeURIComponent(activeSeg.id) + "/download", "ecg-segment-" + activeSeg.id.slice(0, 8) + ".f32");
              }
            }, [UI.icon("download", 15), t("monitor.triage_download_f32")]) : null
          ])
        ]);
      }

      var storedCanvas = UI.el("canvas", { className: "ecg-canvas", width: 1120, height: 260, role: "img", "aria-label": t("monitor.triage_stored_segments") });
      var wf = state.selectedSegmentWaveform;
      CANVAS.drawStatic(storedCanvas, {
        samples: wf && Array.isArray(wf.samples) ? wf.samples : [],
        rPeaks: wf && Array.isArray(wf.r_peaks) ? wf.r_peaks : [],
        sampleRateHz: (wf && wf.sample_rate_hz) || 360,
        label: wf ? (wf.kind || "Stored") : "Stored"
      });

      var session = state.sessions.find(function (s) { return s.id === selectedRow.active_session_id; });
      var wearerSelect = UI.el("select", {
        className: "select wearer-select",
        "aria-label": t("monitor.choose_wearer"),
        onChange: function () { selectTriagePatient(wearerSelect.value); }
      }, rows.map(function (r) {
        return UI.el("option", { value: r.patient_id, selected: r.patient_id === selectedRow.patient_id, textContent: r.patient_code + " · " + r.full_name });
      }));
      inspectorContent.push(
        UI.el("div", { className: "card-header", style: { marginBottom: 0 } }, [
          UI.el("div", null, [
            UI.el("h3", { className: "card-title", textContent: t("monitor.triage_live_stream") }),
            UI.el("p", { className: "text-xs muted", textContent: selectedRow.patient_code + " · " + selectedRow.full_name })
          ]),
          wearerSelect,
          UI.el("button", {
            type: "button",
            className: "btn btn-outline btn-sm",
            onClick: function () {
              downloadFile(
                "/api/v1/wearers/" + encodeURIComponent(selectedRow.patient_id) + "/report.pdf",
                "ecg-report-" + selectedRow.patient_code + ".pdf",
                "application/pdf"
              );
            }
          }, [UI.icon("download", 15), t("monitor.triage_patient_pdf")])
        ]),
        UI.el("div", { className: "signal-readouts" }, [
          UI.el("div", { className: "kv-item" }, [
            UI.el("span", { className: "kv-label", textContent: t("monitor.triage_state") }),
            UI.el("span", { className: "kv-value" }, makeBadge(fmtStatus(selectedRow.state), selectedRow.state))
          ]),
          UI.el("div", { className: "kv-item" }, [
            UI.el("span", { className: "kv-label", textContent: t("monitor.signal_quality") + " · SQI" }),
            UI.el("span", { className: "kv-value signal-sqi mono", textContent: selectedRow.latest_metric && selectedRow.latest_metric.sqi != null ? Math.round(selectedRow.latest_metric.sqi * 100) + "%" : "--" })
          ]),
          UI.el("div", { className: "kv-item" }, [
            UI.el("span", { className: "kv-label", textContent: t("monitor.signal_source") }),
            UI.el("span", { className: "kv-value", textContent: session ? (session.source === "synthetic" ? t("monitor.synthetic") : session.source) : "--" })
          ]),
          UI.el("div", { className: "kv-item" }, [
            UI.el("span", { className: "kv-label", textContent: t("monitor.signal_sampled") }),
            UI.el("span", { className: "kv-value mono", textContent: selectedRow.latest_metric && selectedRow.latest_metric.sampled_at ? fmtDate(selectedRow.latest_metric.sampled_at) : "--" })
          ])
        ]),
        UI.el("div", { className: "live-waveform" }, [
          UI.el("div", { className: "ecg-canvas-wrap" }, liveCanvas),
          UI.el("p", { className: "signal-footnote", "data-edge-model": "true", textContent: t("monitor.edge_ai_wait") }),
          UI.el("p", { className: "signal-footnote", textContent: t("monitor.triage_honesty_note") })
        ]),
        UI.el("details", { className: "stored-waveforms" }, [
          UI.el("summary", { textContent: t("monitor.triage_stored_segments") + " · " + state.triageSegments.length }),
          segControls || UI.el("p", { className: "text-sm muted", textContent: t("common.none") }),
          UI.el("div", { className: "ecg-canvas-wrap", style: { marginTop: "8px" } }, storedCanvas)
        ])
      );
    }

    var inspectorPanel = UI.el("div", { className: "inspector-panel waveform-inspector" }, inspectorContent);

    // Demo Injection Toolbar
    var activeSyntheticSessions = state.sessions.filter(function (s) { return s.status === "active" && s.source === "synthetic"; });
    var devCodeInput = UI.el("input", {
      type: "text",
      className: "input",
      placeholder: "DEV-001",
      value: (function () {
        if (activeSyntheticSessions.length > 0) {
          var dev = deviceById(activeSyntheticSessions[0].device_id);
          if (dev) return dev.device_code;
        }
        return state.devices[0] ? state.devices[0].device_code : "";
      })()
    });
    var sessionSelect = UI.el("select", { className: "select" }, [
      UI.el("option", { value: "", textContent: "-- Auto active session --" })
    ].concat(activeSyntheticSessions.map(function (s) {
      var dev = deviceById(s.device_id);
      return UI.el("option", {
        value: s.id,
        selected: s.id === state.lastDemoSessionId,
        textContent: (dev ? dev.device_code : s.device_id.slice(0, 8)) + " · " + patientLabel(s.patient_id)
      });
    })));
    var eventSel = UI.el("select", { className: "select" },
      ["pvc", "tachycardia", "bradycardia", "lead_off", "normal", "noise", "battery", "disconnect"].map(function (ev) {
        return UI.el("option", { value: ev, textContent: ev });
      })
    );
    var durInput = UI.el("input", { type: "number", className: "input", min: "1", max: "120", value: "15" });
    var noiseInput = UI.el("input", { type: "number", className: "input", min: "0", max: "2", step: "0.1", value: "0.5" });
    var battInput = UI.el("input", { type: "number", className: "input", min: "0", max: "100", step: "1", value: "10" });
    var demoStatusBox = UI.el("div", { className: "text-xs mono muted" },
      state.demoStatus ? JSON.stringify(state.demoStatus) : ""
    );

    var demoCard = UI.el("div", { className: "card" }, [
      UI.el("div", { className: "card-header" }, [
        UI.el("h3", { className: "card-title", textContent: t("monitor.demo_title") }),
        UI.el("button", {
          type: "button",
          className: "btn btn-outline btn-sm",
          onClick: async function () {
            var sid = sessionSelect.value || state.lastDemoSessionId;
            if (!sid) {
              UI.toast(t("monitor.demo_no_session"), "warn");
              return;
            }
            try {
              state.demoStatus = await API.get("/api/v1/ops/demo/" + encodeURIComponent(sid));
              demoStatusBox.textContent = JSON.stringify(state.demoStatus);
            } catch (err) {
              UI.toast(err.message || t("error.generic"), "error");
            }
          }
        }, [UI.icon("info", 15), t("monitor.demo_check_btn")])
      ]),
      UI.el("div", { className: "form-grid-3" }, [
        UI.el("div", { className: "form-field" }, [
          UI.el("label", { className: "form-label", textContent: t("monitor.demo_device") }),
          devCodeInput
        ]),
        UI.el("div", { className: "form-field" }, [
          UI.el("label", { className: "form-label", textContent: t("monitor.demo_event") }),
          eventSel
        ]),
        UI.el("div", { className: "form-field" }, [
          UI.el("label", { className: "form-label", textContent: "Synthetic session" }),
          sessionSelect
        ]),
        UI.el("div", { className: "form-field" }, [
          UI.el("label", { className: "form-label", textContent: t("monitor.demo_duration") }),
          durInput
        ]),
        UI.el("div", { className: "form-field" }, [
          UI.el("label", { className: "form-label", textContent: t("monitor.demo_noise") }),
          noiseInput
        ]),
        UI.el("div", { className: "form-field" }, [
          UI.el("label", { className: "form-label", textContent: t("monitor.demo_battery") }),
          battInput
        ])
      ]),
      UI.el("div", { className: "btn-group", style: { marginTop: "12px" } }, [
        UI.el("button", {
          type: "button",
          className: "btn btn-primary btn-sm",
          onClick: async function () {
            var code = devCodeInput.value.trim();
            var dur = API.toInt(durInput.value);
            var noise = API.toFloat(noiseInput.value);
            var batt = API.toFloat(battInput.value);
            if (!code || dur === null || dur < 1 || dur > 120 || noise === null || noise < 0 || noise > 2 || batt === null || batt < 0 || batt > 100) {
              UI.toast(t("error.validation"), "error");
              return;
            }
            var payload = {
              device_code: code,
              event_type: eventSel.value,
              duration_seconds: dur,
              noise_level: noise,
              battery_level: batt
            };
            if (sessionSelect.value) payload.session_id = sessionSelect.value;
            try {
              var res = await API.post("/api/v1/demo/inject", payload);
              state.lastDemoSessionId = res.session_id || "";
              state.demoStatus = res;
              demoStatusBox.textContent = JSON.stringify(res);
              UI.toast(t("monitor.demo_injected_ok", { session: (res.session_id || "").slice(0, 8) }), "ok");
            } catch (err) {
              UI.toast(err.message || t("error.generic"), "error");
            }
          }
        }, [UI.icon("play", 15), t("monitor.demo_inject_btn")])
      ]),
      demoStatusBox
    ]);

    container.appendChild(kpiGrid);
    container.appendChild(inspectorPanel);
    container.appendChild(triageTableCard);
    container.appendChild(UI.el("details", { className: "demo-scenarios" }, [
      UI.el("summary", null, [UI.icon("flask", 16), t("monitor.demo_title")]),
      demoCard
    ]));
  }

  // =========================================================================
  // TAB 2: ALERTS & SYMPTOM REVIEW
  // =========================================================================
  function alertQueryParams() {
    var params = new URLSearchParams();
    if (state.alertFilters.severity) params.set("severity", state.alertFilters.severity);
    if (state.alertFilters.status) params.set("status", state.alertFilters.status);
    if (state.alertFilters.offline_only) params.set("offline_only", "true");
    if (state.alertFilters.source) params.set("source", state.alertFilters.source);
    if (state.alertFilters.beat_class) params.set("beat_class", state.alertFilters.beat_class);
    return params;
  }

  async function fetchAlerts() {
    var requestId = ++state.alertRequest;
    var params = alertQueryParams();
    params.set("limit", "50");
    params.set("offset", String(state.alertOffset));
    var results = await Promise.all([
      API.get("/api/v1/alerts?" + params.toString()), refreshAlertBadge()
    ]);
    if (requestId !== state.alertRequest) return;
    state.alerts = results[0].objects || [];
    state.alertTotal = results[0].total || 0;
    if (state.alertOffset > 0 && state.alertOffset >= state.alertTotal) {
      state.alertOffset = Math.max(0, Math.floor((state.alertTotal - 1) / 50) * 50);
      return fetchAlerts();
    }
    if (state.selectedAlertId && !state.alerts.some(function (a) { return a.id === state.selectedAlertId; })) {
      state.selectedAlertId = "";
      state.selectedAlertDetail = null;
    }
    var selectedId = state.selectedAlertId;
    if (selectedId) {
      try {
        var detail = await API.get("/api/v1/alerts/" + encodeURIComponent(selectedId));
        if (requestId === state.alertRequest && selectedId === state.selectedAlertId) {
          var previous = state.selectedAlertDetail;
          if (previous && previous.id === detail.id && previous.segment && detail.segment && previous.segment.id === detail.segment.id) {
            detail.waveform_json = previous.waveform_json;
            detail.r_peaks_json = previous.r_peaks_json;
          }
          state.selectedAlertDetail = detail;
        }
      } catch (err) {
        if (requestId !== state.alertRequest || selectedId !== state.selectedAlertId) return;
        if (err.status === 403 || err.status === 404) {
          state.selectedAlertId = "";
          state.selectedAlertDetail = null;
        }
        throw err;
      }
    }
  }


  function renderAlertsView(container) {
    if (state.activeTab !== "alerts" || container !== SHELL.getTabContainer()) return;
    UI.clear(container);

    var kpiGrid = UI.el("div", { className: "kpi-grid" }, [
      UI.el("div", { className: "kpi-card" }, [
        UI.el("span", { className: "kpi-label", textContent: t("monitor.kpi_alerts_new") }),
        UI.el("span", { className: "kpi-value", style: { color: state.alertCounts.new > 0 ? "var(--color-danger)" : "var(--color-fg)" }, textContent: String(state.alertCounts.new || 0) }),
        UI.el("span", { className: "kpi-meta", textContent: t("monitor.alerts_scope") })
      ]),
      UI.el("div", { className: "kpi-card" }, [
        UI.el("span", { className: "kpi-label", textContent: t("monitor.kpi_alerts_total") }),
        UI.el("span", { className: "kpi-value", textContent: String(state.alertCounts.total || 0) }),
        UI.el("span", { className: "kpi-meta", textContent: t("monitor.alerts_scope") })
      ]),
      UI.el("div", { className: "kpi-card" }, [
        UI.el("span", { className: "kpi-label", textContent: t("monitor.offline_page") }),
        UI.el("span", { className: "kpi-value", textContent: String(state.alerts.filter(function (a) { return a.synced_from_offline; }).length) }),
        UI.el("span", { className: "kpi-meta", textContent: t("monitor.offline_help") })
      ])
    ]);

    // Filter bar
    var sevSel = UI.el("select", {
      className: "select",
      "aria-label": t("monitor.filter_severity"),
      onChange: async function () {
        state.alertFilters.severity = sevSel.value;
        state.alertOffset = 0;
        await fetchAlerts();
        renderAlertsView(container);
      }
    }, ["", "critical", "warning", "info"].map(function (v) {
      return UI.el("option", { value: v, selected: state.alertFilters.severity === v, textContent: v ? v.toUpperCase() : t("monitor.filter_severity") + ": " + t("common.all") });
    }));

    var stSel = UI.el("select", {
      className: "select",
      "aria-label": t("monitor.filter_status"),
      onChange: async function () {
        state.alertFilters.status = stSel.value;
        state.alertOffset = 0;
        await fetchAlerts();
        renderAlertsView(container);
      }
    }, ["", "new", "acknowledged", "resolved"].map(function (v) {
      return UI.el("option", { value: v, selected: state.alertFilters.status === v, textContent: v ? fmtStatus(v) : t("monitor.filter_status") + ": " + t("common.all") });
    }));

    var srcSel = UI.el("select", {
      className: "select",
      onChange: async function () {
        state.alertFilters.source = srcSel.value;
        state.alertOffset = 0;
        await fetchAlerts();
        renderAlertsView(container);
      }
    }, ["", "legacy", "ai", "rule", "device"].map(function (v) {
      return UI.el("option", { value: v, selected: state.alertFilters.source === v, textContent: v ? v.toUpperCase() : t("monitor.filter_source") + ": " + t("common.all") });
    }));

    var offCb = UI.el("input", {
      type: "checkbox",
      checked: state.alertFilters.offline_only,
      onChange: async function () {
        state.alertFilters.offline_only = offCb.checked;
        state.alertOffset = 0;
        await fetchAlerts();
        renderAlertsView(container);
      }
    });

    var classSel = UI.el("select", {
      className: "select", "aria-label": t("monitor.alert_class"),
      onChange: async function () {
        state.alertFilters.beat_class = classSel.value;
        state.alertOffset = 0;
        await fetchAlerts();
        renderAlertsView(container);
      }
    }, ["", "TACHY", "BRADY", "POOR_SIGNAL", "N", "S", "V", "F", "Q", "AFIB_SUSPECT"].map(function (value) {
      return UI.el("option", { value: value, selected: state.alertFilters.beat_class === value,
        textContent: value || t("monitor.alert_class") + ": " + t("common.all") });
    }));

    var toolbar = UI.el("div", { className: "toolbar" }, [
      UI.el("div", { className: "filter-bar" }, [
        sevSel,
        stSel,
        srcSel,
        classSel,
        UI.el("label", { style: { display: "inline-flex", alignItems: "center", gap: "6px", fontSize: "13px", cursor: "pointer" } }, [
          offCb,
          UI.el("span", { textContent: t("monitor.filter_offline_only") })
        ])
      ]),
      UI.el("button", {
        type: "button",
        className: "btn btn-outline btn-sm",
        onClick: function () { downloadFile("/api/v1/alerts/export/csv?" + alertQueryParams().toString(), "ecg_alerts_report.csv"); }
      }, [UI.icon("download", 15), t("common.export_csv")])
    ]);

    var pageNav = UI.el("nav", { className: "toolbar", "aria-label": t("monitor.alerts_title") }, [
      UI.el("button", { type: "button", className: "btn btn-outline btn-sm", disabled: state.alertOffset === 0,
        textContent: t("monitor.previous_page"), onClick: async function () {
          state.alertOffset = Math.max(0, state.alertOffset - 50);
          await fetchAlerts(); renderAlertsView(container);
        } }),
      UI.el("span", { className: "text-sm muted", role: "status", textContent: t("monitor.alert_page", {
        start: state.alerts.length ? state.alertOffset + 1 : 0,
        end: state.alertOffset + state.alerts.length, total: state.alertTotal
      }) }),
      UI.el("button", { type: "button", className: "btn btn-outline btn-sm", disabled: state.alertOffset + 50 >= state.alertTotal,
        textContent: t("monitor.next_page"), onClick: async function () {
          state.alertOffset += 50;
          await fetchAlerts(); renderAlertsView(container);
        } })
    ]);

    // Alerts Table
    var alertsTableBody;
    if (state.alerts.length === 0) {
      alertsTableBody = UI.renderEmptyState({ iconName: "bell" });
    } else {
      alertsTableBody = UI.el("div", { className: "table-scroll" }, UI.el("table", { className: "data-table" }, [
        UI.el("thead", null, UI.el("tr", null, [
          UI.el("th", { textContent: t("monitor.triage_occurred") }),
          UI.el("th", { textContent: t("monitor.triage_patient") }),
          UI.el("th", { textContent: "ECG / Origin" }),
          UI.el("th", { textContent: t("monitor.filter_severity") }),
          UI.el("th", { textContent: "BPM / SQI" }),
          UI.el("th", { textContent: t("common.status") })
        ])),
        UI.el("tbody", null, state.alerts.map(function (a) {
          async function openDetails() {
            state.selectedAlertId = a.id;
            try {
              var detail = await API.get("/api/v1/alerts/" + encodeURIComponent(a.id));
              if (state.selectedAlertId !== a.id) return;
              state.selectedAlertDetail = detail;
            } catch (err) {
              UI.toast(err.message || t("error.generic"), "error");
            }
            renderAlertsView(container);
          }
          return UI.el("tr", {
            className: a.id === state.selectedAlertId ? "row-selected" : ""
          }, [
            UI.el("td", { className: "mono text-xs", textContent: fmtDate(a.occurred_at || a.sampled_at || a.created_at) }),
            UI.el("td", { className: "text-sm", textContent: patientLabel(a.patient_id) }),
            UI.el("td", null, [
              UI.el("button", { type: "button", className: "btn btn-outline btn-sm", style: { minHeight: "44px" },
                textContent: a.beat_class, "aria-label": a.beat_class + " · " + a.anomaly_type, onClick: openDetails }),
              UI.el("div", { className: "text-sm", textContent: a.anomaly_type }),
              UI.el("div", { className: "text-xs muted", textContent: (a.origin || "--") + (a.synced_from_offline ? " · offline-sync" : "") })
            ]),
            UI.el("td", null, severityBadge(a.severity)),
            UI.el("td", { className: "mono text-xs", textContent: fmtNull(a.bpm, "BPM") + " / " + fmtNull(a.sqi_score) }),
            UI.el("td", null, makeBadge(fmtStatus(a.status), a.status))
          ]);
        }))
      ]));
    }

    var alertsCard = UI.el("div", { className: "card" }, [
      UI.el("div", { className: "card-header" }, [
        UI.el("h2", { className: "card-title", textContent: t("monitor.alerts_title") }),
        UI.el("span", { className: "badge badge-neutral mono", textContent: String(state.alertTotal) })
      ]),
      UI.el("p", { className: "text-xs muted", textContent: t("monitor.export_limit") }),
      alertsTableBody,
      pageNav
    ]);

    // Alert Detail & Evaluation Panel
    var d = state.selectedAlertDetail;
    var detailContent = [];
    if (!d) {
      detailContent.push(UI.renderEmptyState({
        iconName: "activity",
        title: t("monitor.alerts_detail"),
        message: t("monitor.alerts_select_hint")
      }));
    } else {
      var snapCanvas = UI.el("canvas", { className: "ecg-canvas", width: 640, height: 180 });
      CANVAS.drawStatic(snapCanvas, {
        samples: Array.isArray(d.waveform_json) ? d.waveform_json : [],
        rPeaks: Array.isArray(d.r_peaks_json) ? d.r_peaks_json : [],
        sampleRateHz: d.sample_rate_hz || 360,
        bpm: d.bpm,
        sqi: d.sqi_score,
        beatClass: d.beat_class,
        label: d.device_code || "Snapshot"
      });

      if (!(d.waveform_json || []).length && d.segment && d.segment.state === "ready") {
        detailContent.push(UI.el("button", {
          type: "button", className: "btn btn-outline", textContent: t("monitor.triage_load_waveform"),
          onClick: async function (event) {
            var button = event.currentTarget;
            button.disabled = true;
            try {
              var waveform = await API.get("/api/v1/ecg-segments/" + encodeURIComponent(d.segment.id) + "/waveform");
              d.waveform_json = waveform.samples || [];
              d.r_peaks_json = waveform.r_peaks || [];
              d.sample_rate_hz = waveform.sample_rate_hz;
              if (state.selectedAlertDetail === d) renderAlertsView(container);
            } catch (err) {
              UI.toast(err.message || t("error.generic"), "error");
            } finally {
              button.disabled = false;
            }
          }
        }));
      }

      var isResolved = d.status === "resolved";
      var draft = state.alertDrafts[d.id];
      var statusInput = UI.el("select", { className: "select", disabled: isResolved },
        (isResolved ? ["resolved"] : ["acknowledged", "resolved"]).map(function (st) {
          var selected = st === (isResolved ? "resolved" : (draft ? draft.status : "acknowledged"));
          return UI.el("option", { value: st, selected: selected, textContent: fmtStatus(st) });
        })
      );
      var fbInput = UI.el("select", { className: "select" },
        ["unreviewed", "true_positive", "false_positive"].map(function (fb) {
          return UI.el("option", { value: fb, selected: (draft ? draft.feedback : d.clinical_feedback) === fb, textContent: fmtStatus(fb) });
        })
      );
      var noteInput = UI.el("textarea", {
        className: "textarea",
        disabled: isResolved,
        value: !isResolved && draft ? draft.note : d.note || ""
      });
      var resReasonInput = UI.el("input", {
        type: "text",
        className: "input",
        disabled: isResolved,
        value: !isResolved && draft ? draft.reason : d.resolution_reason || ""
      });
      function saveDraft() {
        state.alertDrafts[d.id] = { status: statusInput.value, feedback: fbInput.value,
          note: noteInput.value, reason: resReasonInput.value };
      }
      [statusInput, fbInput, noteInput, resReasonInput].forEach(function (input) {
        input.addEventListener("input", saveDraft);
        input.addEventListener("change", saveDraft);
      });
      var evalErrEl = UI.el("p", { className: "form-error hidden" });

      var evalForm = UI.el("form", {
        className: "form-stack",
        onSubmit: async function (e) {
          e.preventDefault();
          evalErrEl.classList.add("hidden");
          try {
            if (isResolved) {
              await API.patch("/api/v1/alerts/" + encodeURIComponent(d.id) + "/evaluation", {
                clinical_feedback: fbInput.value
              });
            } else {
              var nextSt = statusInput.value;
              var reasonVal = resReasonInput.value.trim();
              var noteVal = noteInput.value.trim();
              if (nextSt === "resolved" && !reasonVal && !noteVal) {
                evalErrEl.textContent = t("monitor.alerts_resolution_required");
                evalErrEl.classList.remove("hidden");
                return;
              }
              var ackBody = {
                status: nextSt,
                clinical_feedback: fbInput.value
              };
              ackBody.note = noteVal;
              if (reasonVal) ackBody.resolution_reason = reasonVal;
              await API.patch("/api/v1/alerts/" + encodeURIComponent(d.id) + "/ack", ackBody);
            }
            delete state.alertDrafts[d.id];
            UI.toast(t("monitor.alerts_updated"), "ok");
            await fetchAlerts();
            renderAlertsView(container);
          } catch (err) {
            evalErrEl.textContent = err.message || t("error.generic");
            evalErrEl.classList.remove("hidden");
          }
        }
      }, [
        isResolved ? UI.el("div", { className: "notice-banner warn" }, [UI.icon("lock", 16), UI.el("span", { textContent: t("monitor.alerts_resolved_locked") })]) : null,
        UI.el("div", { className: "form-grid" }, [
          UI.el("div", { className: "form-field" }, [
            UI.el("label", { className: "form-label", textContent: t("common.status") }),
            statusInput
          ]),
          UI.el("div", { className: "form-field" }, [
            UI.el("label", { className: "form-label", textContent: t("monitor.alerts_feedback") }),
            fbInput
          ]),
          UI.el("div", { className: "form-field full" }, [
            UI.el("label", { className: "form-label", textContent: t("monitor.alerts_resolution_reason") }),
            resReasonInput
          ]),
          UI.el("div", { className: "form-field full" }, [
            UI.el("label", { className: "form-label", textContent: t("monitor.alerts_note") }),
            noteInput
          ])
        ]),
        evalErrEl,
        UI.el("button", {
          type: "submit",
          className: "btn btn-primary",
          textContent: isResolved ? t("monitor.alerts_save_eval") : t("monitor.alerts_update_ack")
        })
      ]);

      var notifRows = Array.isArray(d.notifications) ? d.notifications : [];
      var notifSection = notifRows.length === 0
        ? UI.el("p", { className: "text-sm muted", textContent: t("common.none") })
        : UI.el("div", { className: "table-scroll" }, UI.el("table", { className: "data-table" }, [
          UI.el("thead", null, UI.el("tr", null, [
            UI.el("th", { textContent: "Channel" }),
            UI.el("th", { textContent: "Stage" }),
            UI.el("th", { textContent: t("common.status") }),
            UI.el("th", { textContent: "Attempts" }),
            UI.el("th", { textContent: "Last error" })
          ])),
          UI.el("tbody", null, notifRows.map(function (n) {
            return UI.el("tr", null, [
              UI.el("td", { className: "mono text-xs", textContent: fmtNull(n.channel) }),
              UI.el("td", { className: "text-xs", textContent: fmtNull(n.stage) }),
              UI.el("td", null, makeBadge(fmtNull(n.status), n.status === "available" || n.status === "sent" ? "ok" : "neutral")),
              UI.el("td", { className: "mono text-xs", textContent: fmtNull(n.attempts) }),
              UI.el("td", { className: "text-xs muted", textContent: fmtNull(n.last_safe_error) })
            ]);
          }))
        ]));

      detailContent.push(
        UI.el("div", { className: "card-header", style: { marginBottom: 0 } }, [
          UI.el("h3", { className: "card-title", textContent: d.beat_class + " · " + t("monitor.alert_reason") }),
          severityBadge(d.severity)
        ]),
        UI.el("p", { textContent: d.anomaly_type }),
        UI.el("p", { className: "text-xs muted", textContent: t("monitor.research_result") }),
        groqPanel("/api/v1/alerts/" + encodeURIComponent(d.id) + "/explain", {}),
        d.delayed ? UI.el("div", { className: "notice-banner", textContent: t("monitor.delayed_data") }) : null,
        UI.el("div", { className: "ecg-canvas-wrap" }, snapCanvas),
        UI.el("div", { className: "kv-list" }, [
          UI.el("div", { className: "kv-item" }, [
            UI.el("span", { className: "kv-label", textContent: "BPM / SQI" }),
            UI.el("span", { className: "kv-value mono", textContent: fmtNull(d.bpm, "BPM") + " / " + fmtNull(d.sqi_score) })
          ]),
          UI.el("div", { className: "kv-item" }, [
            UI.el("span", { className: "kv-label", textContent: t("monitor.signal_time") }),
            UI.el("span", { className: "kv-value mono", textContent: fmtDate(d.occurred_at || d.sampled_at) })
          ]),
          UI.el("div", { className: "kv-item" }, [
            UI.el("span", { className: "kv-label", textContent: t("monitor.received_time") }),
            UI.el("span", { className: "kv-value mono", textContent: fmtDate(d.received_at) })
          ]),
          UI.el("div", { className: "kv-item" }, [
            UI.el("span", { className: "kv-label", textContent: "Model / backend" }),
            UI.el("span", { className: "kv-value mono", textContent: d.segment && d.segment.analysis_json ?
              fmtNull(d.segment.analysis_json.model_version) + " / " + fmtNull(d.segment.analysis_json.model_backend) : "--" })
          ]),
          UI.el("div", { className: "kv-item" }, [
            UI.el("span", { className: "kv-label", textContent: "Edge inference / E2E" }),
            UI.el("span", { className: "kv-value mono", textContent: fmtNull(d.edge_inference_ms, "ms") + " / " + fmtNull(d.end_to_end_latency_ms, "ms") })
          ]),
          UI.el("div", { className: "kv-item" }, [
            UI.el("span", { className: "kv-label", textContent: "HRV SDNN / RMSSD" }),
            UI.el("span", { className: "kv-value mono", textContent: fmtNull(d.hrv_sdnn_ms, "ms") + " / " + fmtNull(d.hrv_rmssd_ms, "ms") })
          ]),
          UI.el("div", { className: "kv-item" }, [
            UI.el("span", { className: "kv-label", textContent: "Processing mode" }),
            UI.el("span", { className: "kv-value", textContent: fmtNull(d.processing_mode) })
          ]),
          UI.el("div", { className: "kv-item" }, [
            UI.el("span", { className: "kv-label", textContent: "Wearer" }),
            UI.el("span", { className: "kv-value", textContent: patientLabel(d.patient_id) })
          ])
        ]),
        UI.el("div", null, [
          UI.el("h4", { className: "form-label", style: { marginBottom: "8px" }, textContent: t("monitor.alerts_eval_title") }),
          evalForm
        ]),
        UI.el("div", null, [
          UI.el("h4", { className: "form-label", style: { marginBottom: "8px" }, textContent: t("monitor.alerts_notifications_log") }),
          notifSection
        ])
      );
    }

    var detailPanel = UI.el("div", { className: "inspector-panel" }, detailContent);

    container.appendChild(kpiGrid);
    container.appendChild(toolbar);
    container.appendChild(UI.el("div", { className: "split-workspace" }, [alertsCard, detailPanel]));
  }

  // =========================================================================
  // DEVICE ASSIGNMENTS & SESSIONS
  // =========================================================================
  async function fetchScheduleData() {
    await Promise.all([
      API.get("/api/v1/device-assignments").then(function (r) { state.assignments = (r && r.objects) || []; }),
      API.get("/api/v1/monitoring-sessions").then(function (r) { state.sessions = (r && r.objects) || []; }),
      API.get("/api/v1/devices").then(function (r) { state.devices = (r && r.objects) || []; })
    ]);
  }

  async function openAssignDeviceModal() {
    var availDevices = [];
    try {
      var res = await API.get("/api/v1/devices?available=true");
      availDevices = (res && res.objects) || [];
    } catch (err) {
      UI.toast(err.message || t("error.generic"), "error");
      return;
    }

    var devSel = UI.el("select", { id: "assign-device", className: "select" },
      availDevices.length === 0
        ? [UI.el("option", { value: "", textContent: t("common.none") })]
        : availDevices.map(function (d) {
          return UI.el("option", { value: d.id, textContent: d.device_code + " · " + d.name + " (" + d.sample_rate_hz + "Hz)" });
        })
    );
    var patSel = UI.el("select", { id: "assign-patient", className: "select" }, state.patients.map(function (p) {
      return UI.el("option", { value: p.id, textContent: p.patient_code + " · " + p.full_name });
    }));
    var srcSel = UI.el("select", { id: "assign-source", className: "select" }, [
      UI.el("option", { value: "synthetic", textContent: "synthetic" }),
      UI.el("option", { value: "mitbih", textContent: "mitbih" })
    ]);
    var notesInput = UI.el("textarea", { id: "assign-notes", className: "textarea" });
    var errEl = UI.el("p", { className: "form-error hidden" });

    var modal = UI.openModal({
      title: t("monitor.assign_modal_title"),
      body: UI.el("div", { className: "form-stack" }, [
        UI.el("div", { className: "form-field" }, [
          UI.el("label", { htmlFor: "assign-device", className: "form-label", textContent: t("monitor.assign_device_label") }),
          devSel
        ]),
        UI.el("div", { className: "form-field" }, [
          UI.el("label", { htmlFor: "assign-patient", className: "form-label", textContent: t("monitor.assign_patient_label") }),
          patSel
        ]),
        UI.el("div", { className: "form-field" }, [
          UI.el("label", { htmlFor: "assign-source", className: "form-label", textContent: t("monitor.assign_source_label") }),
          srcSel
        ]),
        UI.el("div", { className: "form-field" }, [
          UI.el("label", { htmlFor: "assign-notes", className: "form-label", textContent: t("monitor.assign_notes_label") }),
          notesInput
        ]),
        errEl
      ]),
      footer: [
        UI.el("button", { type: "button", className: "btn btn-outline", textContent: t("common.cancel"), onClick: UI.closeModal }),
        UI.el("button", {
          type: "button",
          className: "btn btn-accent",
          disabled: availDevices.length === 0 || state.patients.length === 0,
          textContent: t("monitor.assign_device_btn"),
          onClick: async function () {
            errEl.classList.add("hidden");
            var body = {
              patient_id: patSel.value,
              source: srcSel.value
            };
            if (notesInput.value.trim()) body.notes = notesInput.value.trim();
            try {
              var res = await API.post("/api/v1/devices/" + encodeURIComponent(devSel.value) + "/assign", body);
              modal.close();
              UI.toast(t("monitor.assign_success", { session: (res.session_id || "").slice(0, 8) }), "ok");
              await Promise.all([fetchScheduleData(), loadSharedReferenceData()]);
              renderScheduleView(SHELL.getTabContainer());
            } catch (err) {
              errEl.textContent = err.message || t("error.generic");
              errEl.classList.remove("hidden");
            }
          }
        })
      ]
    });
  }

  function renderScheduleView(container) {
    if (state.activeTab !== "schedule" || container !== SHELL.getTabContainer()) return;
    UI.clear(container);

    // Assignments + Sessions
    var assignBody = state.assignments.length === 0
      ? UI.renderEmptyState({ iconName: "cpu" })
      : UI.el("div", { className: "table-scroll" }, UI.el("table", { className: "data-table" }, [
        UI.el("thead", null, UI.el("tr", null, [
          UI.el("th", { textContent: "Assigned at" }),
          UI.el("th", { textContent: t("monitor.triage_patient") }),
          UI.el("th", { textContent: "Device" }),
          UI.el("th", { textContent: "Returned at" }),
          UI.el("th", { textContent: t("common.actions") })
        ])),
        UI.el("tbody", null, state.assignments.map(function (asg) {
          var dev = deviceById(asg.device_id);
          return UI.el("tr", null, [
            UI.el("td", { className: "mono text-xs", textContent: fmtDate(asg.assigned_at) }),
            UI.el("td", { className: "text-sm", textContent: patientLabel(asg.patient_id) }),
            UI.el("td", { className: "mono text-xs", textContent: dev ? dev.device_code : asg.device_id.slice(0, 8) }),
            UI.el("td", { className: "mono text-xs", textContent: asg.returned_at ? fmtDate(asg.returned_at) : fmtStatus("assigned") }),
            UI.el("td", null, !asg.returned_at
              ? UI.el("button", {
                type: "button",
                className: "btn btn-danger-outline btn-sm",
                textContent: t("monitor.return_device"),
                onClick: async function () {
                  var ok = await UI.confirmDialog({ message: t("monitor.return_device") + "?", danger: true });
                  if (!ok) return;
                  try {
                    await API.post("/api/v1/devices/" + encodeURIComponent(asg.device_id) + "/return", {});
                    UI.toast(t("monitor.device_returned"), "ok");
                    await Promise.all([fetchScheduleData(), loadSharedReferenceData()]);
                    renderScheduleView(container);
                  } catch (err) { UI.toast(err.message || t("error.generic"), "error"); }
                }
              })
              : UI.el("span", { className: "text-xs muted", textContent: t("common.none") })
            )
          ]);
        }))
      ]));

    var sessBody = state.sessions.length === 0
      ? UI.renderEmptyState({ iconName: "radio" })
      : UI.el("div", { className: "table-scroll" }, UI.el("table", { className: "data-table" }, [
        UI.el("thead", null, UI.el("tr", null, [
          UI.el("th", { textContent: "Started at" }),
          UI.el("th", { textContent: t("monitor.triage_patient") }),
          UI.el("th", { textContent: "Source / Hz" }),
          UI.el("th", { textContent: t("common.status") }),
          UI.el("th", { textContent: t("common.actions") })
        ])),
        UI.el("tbody", null, state.sessions.map(function (sess) {
          return UI.el("tr", null, [
            UI.el("td", { className: "mono text-xs", textContent: fmtDate(sess.started_at) }),
            UI.el("td", { className: "text-sm", textContent: patientLabel(sess.patient_id) }),
            UI.el("td", { className: "mono text-xs", textContent: sess.source + " · " + sess.sample_rate_hz + "Hz" }),
            UI.el("td", null, makeBadge(fmtStatus(sess.status), sess.status === "active" ? "ok" : "neutral")),
            UI.el("td", null, sess.status === "active"
              ? UI.el("button", {
                type: "button",
                className: "btn btn-danger-outline btn-sm",
                textContent: t("monitor.stop_session"),
                onClick: async function () {
                  var ok = await UI.confirmDialog({ message: t("monitor.stop_session") + "?", danger: true });
                  if (!ok) return;
                  try {
                    await API.post("/api/v1/monitoring-sessions/" + encodeURIComponent(sess.id) + "/stop", {});
                    UI.toast(t("monitor.session_stopped"), "ok");
                    await Promise.all([fetchScheduleData(), loadSharedReferenceData()]);
                    renderScheduleView(container);
                  } catch (err) { UI.toast(err.message || t("error.generic"), "error"); }
                }
              })
              : UI.el("span", { className: "mono text-xs muted", textContent: sess.ended_at ? fmtDate(sess.ended_at) : "--" })
            )
          ]);
        }))
      ]));

    var wearablesCard = UI.el("div", { className: "card" }, [
      UI.el("div", { className: "card-header" }, [
        UI.el("h2", { className: "card-title", textContent: t("monitor.devices_title") }),
        UI.el("button", {
          type: "button",
          className: "btn btn-accent btn-sm",
          onClick: openAssignDeviceModal
        }, [UI.icon("plus", 15), t("monitor.assign_device_btn")])
      ]),
      UI.el("h3", { className: "form-label", style: { marginBottom: "8px" }, textContent: t("monitor.assignments_list") }),
      assignBody,
      UI.el("h3", { className: "form-label", style: { margin: "16px 0 8px" }, textContent: t("monitor.sessions_list") }),
      sessBody
    ]);

    container.appendChild(wearablesCard);
  }

  // =========================================================================
  // TAB 4: PATIENTS & CLINICAL THRESHOLDS
  // =========================================================================

  function openPatientModal(existing) {
    var isEdit = Boolean(existing);
    var codeIn = UI.el("input", { type: "text", className: "input", value: isEdit ? existing.patient_code : "", disabled: isEdit, required: true, placeholder: "BN-010" });
    var nameIn = UI.el("input", { type: "text", className: "input", value: isEdit ? existing.full_name : "", required: true });
    var ageIn = UI.el("input", { type: "number", className: "input", min: "0", max: "130", value: isEdit && existing.age !== null && existing.age !== undefined ? String(existing.age) : "" });
    var genderIn = UI.el("input", { type: "text", className: "input", value: isEdit && existing.gender ? existing.gender : "", placeholder: "Nam / Nữ" });
    var lowIn = UI.el("input", { type: "number", className: "input", min: "1", max: "299", required: true, value: String(isEdit ? existing.bpm_low_threshold : 50) });
    var highIn = UI.el("input", { type: "number", className: "input", min: "2", max: "300", required: true, value: String(isEdit ? existing.bpm_high_threshold : 120) });
    var errEl = UI.el("p", { className: "form-error hidden" });

    var modal = UI.openModal({
      title: isEdit ? t("monitor.patient_edit_btn") + " · " + existing.patient_code : t("monitor.patient_create_btn"),
      size: "lg",
      body: UI.el("div", { className: "form-stack" }, [
        UI.el("div", { className: "form-grid" }, [
          UI.el("div", { className: "form-field" }, [UI.el("label", { className: "form-label", textContent: t("monitor.patient_code") }), codeIn]),
          UI.el("div", { className: "form-field" }, [UI.el("label", { className: "form-label", textContent: t("monitor.patient_name") }), nameIn]),
          UI.el("div", { className: "form-field" }, [UI.el("label", { className: "form-label", textContent: t("monitor.patient_age") }), ageIn]),
          UI.el("div", { className: "form-field" }, [UI.el("label", { className: "form-label", textContent: t("monitor.patient_gender") }), genderIn]),
          UI.el("div", { className: "form-field" }, [UI.el("label", { className: "form-label", textContent: t("monitor.patient_bpm_low") }), lowIn]),
          UI.el("div", { className: "form-field" }, [UI.el("label", { className: "form-label", textContent: t("monitor.patient_bpm_high") }), highIn]),
        ]),
        errEl
      ]),
      footer: [
        UI.el("button", { type: "button", className: "btn btn-outline", textContent: t("common.cancel"), onClick: UI.closeModal }),
        UI.el("button", {
          type: "button",
          className: "btn btn-primary",
          textContent: t("common.save"),
          onClick: async function () {
            errEl.classList.add("hidden");
            var fullName = nameIn.value.trim();
            var low = API.toInt(lowIn.value);
            var high = API.toInt(highIn.value);
            if (!fullName || low === null || high === null || low < 1 || high > 300 || low >= high) {
              errEl.textContent = t("monitor.patient_bpm_invalid");
              errEl.classList.remove("hidden");
              return;
            }
            var ageVal = ageIn.value.trim() === "" ? null : API.toInt(ageIn.value);
            if (ageIn.value.trim() !== "" && (ageVal === null || ageVal < 0 || ageVal > 130)) {
              errEl.textContent = t("error.validation");
              errEl.classList.remove("hidden");
              return;
            }
            try {
              if (isEdit) {
                var patchBody = {
                  full_name: fullName,
                  bpm_low_threshold: low,
                  bpm_high_threshold: high,
                };
                if (ageVal !== null) patchBody.age = ageVal;
                if (genderIn.value.trim()) patchBody.gender = genderIn.value.trim();
                await API.patch("/api/v1/wearers/" + encodeURIComponent(existing.id), patchBody);
                UI.toast(t("monitor.patient_saved"), "ok");
              } else {
                var code = codeIn.value.trim();
                if (!code) {
                  errEl.textContent = t("error.validation");
                  errEl.classList.remove("hidden");
                  return;
                }
                var createBody = {
                  patient_code: code,
                  full_name: fullName,
                  bpm_low_threshold: low,
                  bpm_high_threshold: high,
                };
                if (ageVal !== null) createBody.age = ageVal;
                if (genderIn.value.trim()) createBody.gender = genderIn.value.trim();
                await API.post("/api/v1/wearers", createBody);
                UI.toast(t("monitor.patient_created"), "ok");
              }
              modal.close();
              await loadSharedReferenceData();
              await loadAndRenderTab("schedule", SHELL.getTabContainer());
            } catch (err) {
              errEl.textContent = err.message || t("error.generic");
              errEl.classList.remove("hidden");
            }
          }
        })
      ]
    });
  }

  async function openPatientTimelineModal(p) {
    try {
      var res = await API.get("/api/v1/wearers/" + encodeURIComponent(p.id) + "/timeline?limit=50");
      var items = (res && res.objects) || [];
      UI.openModal({
        title: t("monitor.patient_timeline_btn") + " · " + p.patient_code,
        size: "lg",
        body: items.length === 0
          ? UI.renderEmptyState({ iconName: "clock" })
          : UI.el("div", { className: "table-scroll" }, UI.el("table", { className: "data-table" }, [
            UI.el("thead", null, UI.el("tr", null, [
              UI.el("th", { textContent: "Occurred at" }),
              UI.el("th", { textContent: "Kind" }),
              UI.el("th", { textContent: t("common.status") }),
              UI.el("th", { textContent: "Record ID" })
            ])),
            UI.el("tbody", null, items.map(function (it) {
              return UI.el("tr", null, [
                UI.el("td", { className: "mono text-xs", textContent: fmtDate(it.occurred_at) }),
                UI.el("td", { className: "text-sm", textContent: it.kind }),
                UI.el("td", null, makeBadge(fmtStatus(it.status), it.status)),
                UI.el("td", { className: "mono text-xs muted", textContent: String(it.id || "").slice(0, 8) })
              ]);
            }))
          ]))
      });
    } catch (err) {
      UI.toast(err.message || t("error.generic"), "error");
    }
  }

  function renderPatientsView(container) {
    if (state.activeTab !== "schedule" || !container.isConnected) return;
    UI.clear(container);

    var searchInput = UI.el("input", {
      type: "search",
      className: "input",
      placeholder: t("common.search") + " (BN-..., name)"
    });
    var tableHost = UI.el("div");

    function renderTable() {
      UI.clear(tableHost);
      var q = searchInput.value.trim().toLowerCase();
      var list = state.patients.filter(function (p) {
        if (!q) return true;
        return (p.patient_code || "").toLowerCase().indexOf(q) !== -1 || (p.full_name || "").toLowerCase().indexOf(q) !== -1;
      });
      if (list.length === 0) {
        tableHost.appendChild(UI.renderEmptyState({ iconName: "users" }));
        return;
      }
      tableHost.appendChild(UI.el("div", { className: "table-scroll" }, UI.el("table", { className: "data-table" }, [
        UI.el("thead", null, UI.el("tr", null, [
          UI.el("th", { textContent: t("monitor.patient_code") }),
          UI.el("th", { textContent: t("monitor.patient_name") }),
          UI.el("th", { textContent: t("monitor.patient_age") + " / " + t("monitor.patient_gender") }),
          UI.el("th", { textContent: t("monitor.patient_thresholds") }),
          UI.el("th", { textContent: t("common.actions") })
        ])),
        UI.el("tbody", null, list.map(function (p) {
          return UI.el("tr", null, [
            UI.el("td", { className: "mono", style: { fontWeight: "700" }, textContent: p.patient_code }),
            UI.el("td", null, [
              UI.el("div", { style: { fontWeight: "700" }, textContent: p.full_name }),
            ]),
            UI.el("td", { className: "text-sm", textContent: fmtNull(p.age) + " / " + fmtNull(p.gender) }),
            UI.el("td", { className: "mono text-sm", textContent: p.bpm_low_threshold + " – " + p.bpm_high_threshold + " BPM" }),
            UI.el("td", null, UI.el("div", { className: "btn-group" }, [
              UI.el("button", { type: "button", className: "btn btn-outline btn-sm", textContent: t("monitor.patient_edit_btn"), onClick: function () { openPatientModal(p); } }),
              UI.el("button", { type: "button", className: "btn btn-outline btn-sm", textContent: t("monitor.patient_timeline_btn"), onClick: function () { openPatientTimelineModal(p); } }),
              UI.el("button", { type: "button", className: "btn btn-ghost btn-sm", textContent: t("common.print"), onClick: function () { openAuthorizedHtmlReport(p.id); } }),
              UI.el("button", { type: "button", className: "btn btn-ghost btn-sm", textContent: "PDF", onClick: function () { downloadFile("/api/v1/wearers/" + encodeURIComponent(p.id) + "/report.pdf", "report-" + p.patient_code + ".pdf", "application/pdf"); } }),
              UI.el("button", { type: "button", className: "btn btn-ghost btn-sm", textContent: "CSV", onClick: function () { downloadFile("/api/v1/wearers/" + encodeURIComponent(p.id) + "/report.csv", "report-" + p.patient_code + ".csv"); } })
            ]))
          ]);
        }))
      ])));
    }

    searchInput.addEventListener("input", renderTable);
    renderTable();

    container.appendChild(UI.el("div", { className: "card" }, [
      UI.el("div", { className: "card-header" }, [
        UI.el("h2", { className: "card-title", textContent: t("monitor.patients_title") }),
        UI.el("div", { className: "filter-bar" }, [
          searchInput,
          UI.el("button", {
            type: "button",
            className: "btn btn-accent btn-sm",
            onClick: function () { openPatientModal(null); }
          }, [UI.icon("plus", 15), t("monitor.patient_create_btn")])
        ])
      ]),
      tableHost
    ]));
  }

  // =========================================================================
  // =========================================================================

  // =========================================================================
  // TAB 6: AI LAB & JOBS
  // =========================================================================
  function stopPlayback() {
    state.replayPlayers.forEach(function (player) { player.destroy(); });
    state.replayPlayers = [];
  }

  function playbackPanel(samples, label, autoplay) {
    var canvas = UI.el("canvas", { className: "ecg-canvas", width: 900, height: 260,
      role: "img", "aria-label": t("monitor.replay_title") + " · " + label });
    var toggle = UI.el("button", { type: "button", className: "btn btn-primary" });
    var restart = UI.el("button", { type: "button", className: "btn btn-outline", textContent: t("monitor.replay_restart") });
    var seek = UI.el("input", { type: "range", min: 0, max: samples.length, step: 1, value: 0, "aria-label": t("monitor.replay_seek") });
    var time = UI.el("output", { "aria-live": "off" });
    var playing = false;
    var root = UI.el("section", { className: "ecg-playback", "data-ecg-playback": "", "data-recording": label }, [
      UI.el("strong", { textContent: t("monitor.replay_title") + " · " + label }),
      UI.el("p", { className: "text-sm muted", textContent: t("monitor.replay_note") }),
      UI.el("div", { className: "ecg-canvas-wrap" }, canvas),
      UI.el("div", { className: "ecg-playback-controls" }, [toggle, restart, seek, time])
    ]);
    var player = CANVAS.createPlaybackRenderer(canvas, { samples: samples, sampleRateHz: 360,
      label: label, emptyText: t("monitor.replay_ready"), onProgress: function (progress) {
        playing = progress.playing;
        toggle.textContent = t(playing ? "monitor.replay_pause" : "monitor.replay_play");
        seek.value = Math.floor(progress.position);
        var text = (progress.position / 360).toFixed(1) + " / " + (progress.total / 360).toFixed(1) + " s";
        time.textContent = text;
        seek.setAttribute("aria-valuetext", text);
        root.dataset.playing = String(playing);
      } });
    toggle.addEventListener("click", function () { if (playing) player.pause(); else player.play(); });
    restart.addEventListener("click", function () { player.seek(0); player.play(); });
    seek.addEventListener("input", function () { player.seek(Number(seek.value)); });
    if (autoplay && !CANVAS.prefersReducedMotion()) window.requestAnimationFrame(function () { if (root.isConnected) player.play(); });
    return { element: root, player: player };
  }

  async function storedPlayback(job, host) {
    host.textContent = t("monitor.replay_loading");
    var samples = [], total = null;
    // ponytail: uploads are bounded to 216000 samples; load existing 10800-sample pages, no new endpoint.
    try {
      do {
        var page = await API.get("/api/v1/ai/jobs/" + encodeURIComponent(job.id) + "/waveform?offset=" + samples.length + "&limit=10800");
        if (!host.isConnected) return null;
        if (!Array.isArray(page.samples) || page.offset !== samples.length || page.total_samples < 360 || page.total_samples > 216000 ||
            !page.samples.length || (total !== null && total !== page.total_samples)) throw new Error(t("monitor.ai_file_error"));
        total = page.total_samples;
        samples = samples.concat(page.samples);
      } while (samples.length < total);
      if (samples.length !== total) throw new Error(t("monitor.ai_file_error"));
      var playback = playbackPanel(samples, job.id.slice(0, 8), true);
      UI.clear(host); host.appendChild(playback.element);
      return playback.player;
    } catch (err) {
      if (host.isConnected) { host.textContent = err.message || t("monitor.ai_file_error"); host.setAttribute("role", "alert"); }
      return null;
    }
  }

  var groqRequests = new Map();

  function groqPanel(endpoint, payload) {
    var key = endpoint + JSON.stringify(payload);
    if (!groqRequests.has(key)) {
      groqRequests.set(key, { loading: false, result: null, error: "", draw: null });
      if (groqRequests.size > 20) groqRequests.delete(groqRequests.keys().next().value);
    }
    var request = groqRequests.get(key);
    var output = UI.el("div", { className: "form-stack", role: "status", "aria-live": "polite" });
    var button = UI.el("button", {
      type: "button", className: "btn btn-outline", textContent: t("monitor.groq_action"),
      onClick: async function () {
        if (request.loading) return;
        request.loading = true;
        request.error = "";
        request.draw();
        try { request.result = await API.post(endpoint, payload); }
        catch (err) { request.error = err.message || t("error.generic"); }
        finally { request.loading = false; request.draw(); }
      }
    });
    request.draw = function () {
      button.disabled = request.loading;
      button.textContent = t(request.loading ? "monitor.groq_loading" : "monitor.groq_action");
      output.setAttribute("aria-busy", String(request.loading));
      UI.clear(output);
      if (request.error) output.appendChild(UI.el("p", { className: "form-error", role: "alert", textContent: request.error }));
      if (!request.result) return;
      var result = request.result;
      output.appendChild(UI.el("p", { className: "mono text-xs muted", textContent: result.provider + " · " + result.model }));
      output.appendChild(UI.el("p", { textContent: result.explanation.summary }));
      [["evidence", "monitor.groq_evidence"], ["suggested_checks", "monitor.groq_checks"], ["limitations", "monitor.groq_limits"]].forEach(function (item) {
        output.appendChild(UI.el("strong", { textContent: t(item[1]) }));
        output.appendChild(UI.el("ul", null, result.explanation[item[0]].map(function (text) { return UI.el("li", { textContent: text }); })));
      });
      output.appendChild(UI.el("p", { className: "text-sm muted", textContent: result.notice }));
    };
    request.draw();
    return UI.el("section", { className: "form-stack", "data-groq-panel": "" }, [
      UI.el("h4", { className: "form-label", textContent: t("monitor.groq_title") }),
      UI.el("p", { className: "text-sm muted", textContent: t("monitor.groq_privacy") }), button, output
    ]);
  }

  function parseSamplesText(rawText) {
    var trimmed = (rawText || "").trim();
    if (!trimmed) return null;
    if (trimmed.charAt(0) === "[" || trimmed.charAt(0) === "{") {
      try {
        var parsed = JSON.parse(trimmed);
        var arr = Array.isArray(parsed) ? parsed : (parsed && Array.isArray(parsed.samples) ? parsed.samples : null);
        if (!arr) return null;
        var nums = arr.map(function (v) { return API.toFloat(v); });
        if (nums.some(function (n) { return n === null || Math.abs(n) > 100; })) return null;
        return { kind: "samples", samples: nums };
      } catch (_) {
        return null;
      }
    }
    var lines = trimmed.split(/\r?\n/).map(function (l) { return l.trim(); }).filter(Boolean);
    var out = [];
    for (var i = 0; i < lines.length; i++) {
      if (i === 0 && lines[i].toLowerCase() === "mv") continue;
      var num = API.toFloat(lines[i]);
      if (num === null || Math.abs(num) > 100) return null;
      out.push(num);
    }
    return { kind: "csv", csv: trimmed, count: out.length };
  }

  async function fetchAiJobs() {
    var res = await API.get("/api/v1/ai/jobs?limit=20");
    state.aiJobs = (res && res.objects) || [];
    var hasActive = state.aiJobs.some(function (j) { return j.state === "queued" || j.state === "running"; });
    if (hasActive && state.activeTab === "ailab" && !state.aiJobsPollTimer) {
      state.aiJobsPollTimer = setInterval(async function () {
        if (state.activeTab !== "ailab") {
          stopAiJobsPolling();
          return;
        }
        try {
          await fetchAiJobs();
          if (state.activeTab === "ailab") renderAiJobsTable(document.getElementById("monitor-ai-jobs-table"));
        } catch (_) {}
      }, 2500);
    } else if (!hasActive) {
      stopAiJobsPolling();
    }
  }

  function renderAiJobsTable(container) {
    if (!container || !container.isConnected) return;
    UI.clear(container);
    var jobsTable = state.aiJobs.length === 0
      ? UI.renderEmptyState({ iconName: "upload" })
      : UI.el("div", { className: "table-scroll" }, UI.el("table", { className: "data-table" }, [
        UI.el("thead", null, UI.el("tr", null, [
          UI.el("th", { textContent: t("common.created_at") }),
          UI.el("th", { textContent: "Job ID" }),
          UI.el("th", { textContent: "Samples" }),
          UI.el("th", { textContent: t("common.status") }),
          UI.el("th", { textContent: "Error" }),
          UI.el("th", { textContent: t("common.actions") })
        ])),
        UI.el("tbody", null, state.aiJobs.map(function (job) {
          var btns = [];
          btns.push(UI.el("button", {
            type: "button",
            className: "btn btn-outline btn-sm",
            textContent: t("monitor.ai_view_waveform"),
            onClick: async function () {
              var host = UI.el("div"), player = null;
              UI.openModal({ title: t("monitor.replay_title"), size: "lg", body: host,
                onClose: function () { if (player) player.destroy(); } });
              player = await storedPlayback(job, host);
            }
          }));
          if (job.state === "completed") {
            btns.push(UI.el("button", {
              type: "button",
              className: "btn btn-outline btn-sm",
              textContent: t("common.view"),
              onClick: async function () {
                try {
                  var detail = await API.get("/api/v1/ai/jobs/" + encodeURIComponent(job.id));
                  var r = detail.result || {};
                  var host = UI.el("div"), player = null;
                  UI.openModal({
                    title: "Job Result · " + job.id.slice(0, 8),
                    size: "lg",
                    onClose: function () { if (player) player.destroy(); },
                    body: UI.el("div", { className: "form-stack" }, [host, UI.el("div", { className: "kv-list" }, [
                      UI.el("div", { className: "kv-item" }, [UI.el("span", { className: "kv-label", textContent: "BPM / SQI" }), UI.el("span", { className: "kv-value mono", textContent: fmtNull(r.bpm, "BPM") + " · " + fmtNull(r.sqi_score) })]),
                      UI.el("div", { className: "kv-item" }, [UI.el("span", { className: "kv-label", textContent: "Inference ms" }), UI.el("span", { className: "kv-value mono", textContent: fmtNull(r.inference_ms, "ms") })]),
                      UI.el("div", { className: "kv-item" }, [UI.el("span", { className: "kv-label", textContent: t("monitor.research_result") }), UI.el("span", { className: "kv-value", textContent: (r.diagnosis && r.diagnosis.anomaly_type) || "--" })]),
                      UI.el("div", { className: "kv-item" }, [UI.el("span", { className: "kv-label", textContent: "Data state" }), UI.el("span", { className: "kv-value", textContent: fmtNull(r.data_state) })])
                    ]), groqPanel("/api/v1/ai/jobs/" + encodeURIComponent(job.id) + "/explain", {})])
                  });
                  player = await storedPlayback(job, host);
                } catch (err) { UI.toast(err.message || t("error.generic"), "error"); }
              }
            }));
            btns.push(UI.el("button", {
              type: "button",
              className: "btn btn-ghost btn-sm",
              textContent: t("monitor.ai_download_json"),
              onClick: function () { downloadFile("/api/v1/ai/jobs/" + encodeURIComponent(job.id) + "/download", "ecg-analysis-" + job.id.slice(0, 8) + ".json"); }
            }));
          }
          if (job.state === "queued" || job.state === "running") {
            btns.push(UI.el("button", {
              type: "button",
              className: "btn btn-danger-outline btn-sm",
              textContent: t("monitor.ai_cancel_job"),
              onClick: async function () {
                try {
                  await API.post("/api/v1/ai/jobs/" + encodeURIComponent(job.id) + "/cancel", {});
                  await fetchAiJobs();
                  renderAiJobsTable(container);
                } catch (err) { UI.toast(err.message || t("error.generic"), "error"); }
              }
            }));
          }

          return UI.el("tr", null, [
            UI.el("td", { className: "mono text-xs", textContent: fmtDate(job.created_at) }),
            UI.el("td", { className: "mono text-xs", textContent: job.id.slice(0, 8) }),
            UI.el("td", { className: "mono text-xs", textContent: fmtNull(job.input && job.input.sample_count) }),
            UI.el("td", null, makeBadge(fmtStatus(job.state), job.state === "completed" ? "ok" : job.state === "failed" || job.state === "cancelled" ? "danger" : "warn")),
            UI.el("td", { className: "mono text-xs muted", textContent: fmtNull(job.error_code) }),
            UI.el("td", null, UI.el("div", { className: "btn-group" }, btns))
          ]);
        }))
      ]));

    container.appendChild(jobsTable);
  }

  function renderAiLabView(container) {
    if (state.activeTab !== "ailab" || container !== SHELL.getTabContainer()) return;
    stopPlayback();
    UI.clear(container);

    // Quick Sandbox
    var customSamplesIn = UI.el("textarea", { className: "textarea", placeholder: "[0.01, -0.02, 0.15, ...]" });
    var sandboxErr = UI.el("p", { className: "form-error hidden" });

    async function runAnalyzePreset(preset) {
      sandboxErr.classList.add("hidden");
      try {
        state.aiAnalysis = await API.post("/api/v1/ai/analyze", {
          preset: preset,
          sample_rate_hz: 360,
          unit: "mV"
        });
        state.aiAnalysisRequest = { preset: preset, sample_rate_hz: 360, unit: "mV" };
        renderAiLabView(container);
      } catch (err) {
        sandboxErr.textContent = err.message || t("error.generic");
        sandboxErr.classList.remove("hidden");
      }
    }

    async function runAnalyzeCustom() {
      sandboxErr.classList.add("hidden");
      var parsed = parseSamplesText(customSamplesIn.value);
      var samples = null;
      if (parsed && parsed.kind === "samples") {
        samples = parsed.samples;
      } else if (parsed && parsed.kind === "csv") {
        samples = parsed.csv.split(/\r?\n/).map(function (l) { return l.trim(); }).filter(function (l, idx) {
          return l && !(idx === 0 && l.toLowerCase() === "mv");
        }).map(function (l) { return API.toFloat(l); });
      }
      if (!samples || samples.length < 360 || samples.length > 10800) {
        sandboxErr.textContent = t("monitor.ai_sample_bounds");
        sandboxErr.classList.remove("hidden");
        return;
      }
      try {
        state.aiAnalysis = await API.post("/api/v1/ai/analyze", {
          samples: samples,
          sample_rate_hz: 360,
          unit: "mV"
        });
        state.aiAnalysisRequest = { samples: samples, sample_rate_hz: 360, unit: "mV" };
        renderAiLabView(container);
      } catch (err) {
        sandboxErr.textContent = err.message || t("error.generic");
        sandboxErr.classList.remove("hidden");
      }
    }

    var resultBlock = null;
    if (state.aiAnalysis) {
      var a = state.aiAnalysis;
      var playback = playbackPanel(state.aiAnalysisRequest.samples || a.raw_waveform || [], (a.input && a.input.preset) || "Uploaded", true);
      state.replayPlayers.push(playback.player);
      resultBlock = UI.el("div", { className: "form-stack", style: { marginTop: "12px" } }, [
        playback.element,
        UI.el("div", { className: "kv-list" }, [
          UI.el("div", { className: "kv-item" }, [UI.el("span", { className: "kv-label", textContent: "BPM / SQI" }), UI.el("span", { className: "kv-value mono", textContent: fmtNull(a.bpm, "BPM") + " · " + fmtNull(a.sqi_score) + " (" + fmtNull(a.sqi_status) + ")" })]),
          UI.el("div", { className: "kv-item" }, [UI.el("span", { className: "kv-label", textContent: "HRV SDNN / RMSSD" }), UI.el("span", { className: "kv-value mono", textContent: fmtNull(a.hrv && a.hrv.sdnn_ms, "ms") + " / " + fmtNull(a.hrv && a.hrv.rmssd_ms, "ms") + " (" + fmtNull(a.hrv && a.hrv.status) + ")" })]),
          UI.el("div", { className: "kv-item" }, [UI.el("span", { className: "kv-label", textContent: "Backend / Model / Time" }), UI.el("span", { className: "kv-value mono", textContent: fmtNull(a.backend) + " · " + fmtNull(a.model_version) + " · " + fmtNull(a.inference_ms, "ms") })]),
          UI.el("div", { className: "kv-item" }, [UI.el("span", { className: "kv-label", textContent: t("monitor.research_result") }), UI.el("span", { className: "kv-value", textContent: (a.diagnosis && a.diagnosis.anomaly_type) || "--" })])
        ]),
        a.notice ? UI.el("div", { className: "notice-banner", textContent: a.notice }) : null,
        state.aiAnalysisRequest ? groqPanel("/api/v1/ai/explain", state.aiAnalysisRequest) : null
      ]);
    }

    var sandboxCard = UI.el("div", { className: "card" }, [
      UI.el("div", { className: "card-header" }, [
        UI.el("h2", { className: "card-title", textContent: t("monitor.ai_sandbox_title") }),
        UI.el("div", { className: "btn-group" }, [
          UI.el("button", { type: "button", className: "btn btn-outline btn-sm", textContent: t("monitor.ai_preset_normal"), onClick: function () { runAnalyzePreset("normal"); } }),
          UI.el("button", { type: "button", className: "btn btn-outline btn-sm", textContent: t("monitor.ai_preset_pvc"), onClick: function () { runAnalyzePreset("pvc"); } }),
          UI.el("button", { type: "button", className: "btn btn-outline btn-sm", textContent: t("monitor.ai_preset_tachy"), onClick: function () { runAnalyzePreset("tachycardia"); } }),
          UI.el("button", { type: "button", className: "btn btn-outline btn-sm", textContent: t("monitor.ai_preset_leadoff"), onClick: function () { runAnalyzePreset("lead_off"); } })
        ])
      ]),
      UI.el("div", { className: "form-stack" }, [
        UI.el("div", { className: "form-field" }, [
          UI.el("label", { className: "form-label", textContent: t("monitor.ai_custom_samples") }),
          customSamplesIn
        ]),
        sandboxErr,
        UI.el("div", { className: "btn-group" }, [
          UI.el("button", { type: "button", className: "btn btn-primary btn-sm", onClick: runAnalyzeCustom }, [UI.icon("flask", 15), t("monitor.ai_run_custom")])
        ])
      ]),
      resultBlock
    ]);

    // Async Upload Jobs
    var fileIn = UI.el("input", { type: "file", accept: ".csv,.json,.txt", className: "input" });
    var fnameIn = UI.el("input", { type: "text", className: "input", value: "ecg_upload.csv" });
    var jobPatSel = UI.el("select", { className: "select" }, [UI.el("option", { value: "", textContent: t("common.none") })].concat(
      state.patients.map(function (p) { return UI.el("option", { value: p.id, textContent: p.patient_code + " · " + p.full_name }); })
    ));
    var jobErr = UI.el("p", { className: "form-error hidden" });
    var loadedFileText = "";
    var fileReadId = 0;
    var readingFile = false;

    fileIn.addEventListener("change", function () {
      var readId = ++fileReadId;
      loadedFileText = "";
      readingFile = false;
      var f = fileIn.files && fileIn.files[0];
      if (!f) return;
      readingFile = true;
      var cleanName = f.name.replace(/[^A-Za-z0-9_.-]/g, "_");
      if (!/^[A-Za-z0-9]/.test(cleanName)) cleanName = "ecg_" + cleanName;
      fnameIn.value = cleanName.slice(0, 128);
      var reader = new FileReader();
      reader.onload = function () {
        if (readId !== fileReadId) return;
        loadedFileText = String(reader.result || "");
        readingFile = false;
      };
      reader.onerror = function () {
        if (readId !== fileReadId) return;
        readingFile = false;
        jobErr.textContent = t("monitor.ai_file_error");
        jobErr.classList.remove("hidden");
      };
      reader.readAsText(f);
    });

    var jobsTable = UI.el("div", { id: "monitor-ai-jobs-table" });
    var uploadReplay = UI.el("div", { "data-upload-replay": "" });
    var uploadPlayer = null;
    function showUploadReplay(autoplay) {
      if (uploadPlayer) {
        uploadPlayer.destroy();
        state.replayPlayers = state.replayPlayers.filter(function (player) { return player !== uploadPlayer; });
      }
      UI.clear(uploadReplay);
      if (!state.aiReplay) return;
      var playback = playbackPanel(state.aiReplay.samples, state.aiReplay.label, autoplay);
      uploadPlayer = playback.player;
      state.replayPlayers.push(uploadPlayer);
      uploadReplay.appendChild(playback.element);
    }
    var jobsCard = UI.el("div", { className: "card" }, [
      UI.el("div", { className: "card-header" }, [
        UI.el("h2", { className: "card-title", textContent: t("monitor.ai_jobs_title") })
      ]),
      UI.el("div", { className: "form-grid-3", style: { marginBottom: "12px" } }, [
        UI.el("div", { className: "form-field" }, [UI.el("label", { className: "form-label", textContent: t("monitor.ai_upload_file") }), fileIn]),
        UI.el("div", { className: "form-field" }, [UI.el("label", { className: "form-label", textContent: t("monitor.ai_filename") }), fnameIn]),
        UI.el("div", { className: "form-field" }, [UI.el("label", { className: "form-label", textContent: t("monitor.triage_patient") }), jobPatSel])
      ]),
      jobErr,
      UI.el("div", { className: "btn-group", style: { marginBottom: "16px" } }, [
        UI.el("button", {
          type: "button",
          className: "btn btn-accent btn-sm",
          onClick: async function () {
            jobErr.classList.add("hidden");
            if (readingFile || (fileIn.files.length && !loadedFileText)) {
              jobErr.textContent = t(readingFile ? "monitor.ai_file_reading" : "monitor.ai_file_error");
              jobErr.classList.remove("hidden");
              return;
            }
            var parsed = parseSamplesText(fileIn.files.length ? loadedFileText : customSamplesIn.value);
            var count = parsed ? (parsed.kind === "samples" ? parsed.samples.length : parsed.count) : 0;
            var fn = fnameIn.value.trim();
            if (!parsed || count < 360 || count > 216000 || !/^[A-Za-z0-9][A-Za-z0-9_.-]*$/.test(fn)) {
              jobErr.textContent = t("monitor.ai_job_bounds");
              jobErr.classList.remove("hidden");
              return;
            }
            var body = {
              filename: fn,
              sample_rate_hz: 360,
              unit: "mV",
              source: "uploaded"
            };
            if (parsed.kind === "samples") body.samples = parsed.samples;
            else body.csv = parsed.csv;
            if (jobPatSel.value) body.patient_id = jobPatSel.value;
            try {
              var submitButton = jobsCard.querySelector("button.btn-accent");
              submitButton.disabled = true;
              var job = await API.post("/api/v1/ai/jobs", body);
              var samples = parsed.kind === "samples" ? parsed.samples : parsed.csv.split(/\r?\n/).map(function (line) { return line.trim(); }).filter(function (line) { return line && line.toLowerCase() !== "mv"; }).map(Number);
              state.aiReplay = { samples: samples, label: fn, jobId: job.id };
              if (uploadReplay.isConnected) showUploadReplay(true);
              await fetchAiJobs();
              renderAiJobsTable(jobsTable);
            } catch (err) {
              jobErr.textContent = err.message || t("error.generic");
              jobErr.classList.remove("hidden");
            } finally {
              submitButton.disabled = false;
            }
          }
        }, [UI.icon("upload", 15), t("monitor.ai_submit_job")])
      ]),
      uploadReplay,
      jobsTable
    ]);

    var runtimeBox = UI.el("div", { className: "notice-banner", role: "status", "aria-live": "polite", textContent: t("common.loading") });
    container.appendChild(runtimeBox);
    API.get("/api/v1/ai/runtime").then(function (runtime) {
      if (!runtimeBox.isConnected) return;
      UI.clear(runtimeBox);
      runtimeBox.classList.add(runtime.backend === "onnxruntime" ? "ok" : "warn");
      runtimeBox.appendChild(UI.el("div", { className: "form-stack" }, [
        UI.el("strong", { textContent: t("monitor.ai_runtime") + " · " + t(runtime.backend === "onnxruntime" ? "monitor.ai_loaded" : "monitor.ai_fallback") }),
        UI.el("span", { className: "mono text-xs", textContent: runtime.model_version + " · " + (runtime.checksum ? runtime.checksum.slice(0, 16) : "—") }),
        UI.el("p", { className: "text-sm", textContent: t("monitor.ai_rules") }),
        UI.el("p", { className: "text-sm", textContent: t(runtime.groq && runtime.groq.configured ? "monitor.groq_configured" : "monitor.groq_missing") }),
        UI.el("p", { className: "text-sm", textContent: runtime.backend === "onnxruntime" ? t("monitor.ai_limit") : runtime.limitations })
      ]));
    }).catch(function (err) { runtimeBox.textContent = err.message || t("error.generic"); runtimeBox.classList.add("danger"); });
    container.appendChild(sandboxCard);
    container.appendChild(jobsCard);
    showUploadReplay(false);
    renderAiJobsTable(jobsTable);
  }

  // =========================================================================
  // TAB 7: NOTIFICATIONS, CHATBOT & SECURITY
  // =========================================================================


  // =========================================================================
  // TAB ROUTING & LIFECYCLE
  // =========================================================================
  async function technicalSection(container, label, load) {
    var body = UI.el("div");
    var details = UI.el("details", { className: "card" }, [UI.el("summary", { textContent: label }), body]);
    container.appendChild(details);
    var loaded = false;
    details.addEventListener("toggle", async function () {
      if (!details.open || loaded) return;
      loaded = true;
      try { await load(body, true); }
      catch (err) { loaded = false; body.textContent = err.message; }
    });
  }

  async function loadAndRenderTab(tabId, container) {
    stopPlayback();
    state.activeTab = tabId;
    window.ECG_TECH.stop();
    if (tabId !== "ailab") stopAiJobsPolling();
    if (tabId !== "triage") destroyLiveRenderer();

    try {
      if (tabId === "triage") {
        await fetchTriageData();
        if (container !== SHELL.getTabContainer()) return;
        if (!state.selectedTriagePatientId && state.triageRows.length) {
          await selectTriagePatient(state.triageRows[0].patient_id);
          return;
        }
        renderTriageView(container);
      } else if (tabId === "alerts") {
        await fetchAlerts();
        renderAlertsView(container);
      } else if (tabId === "schedule") {
        await fetchScheduleData();
        renderScheduleView(container);
        var wearers = UI.el("div");
        container.appendChild(wearers);
        renderPatientsView(wearers);
        container.appendChild(SHELL.renderChangePasswordCard());
        if (state.user.role === "admin") {
          await technicalSection(container, "Thiết bị đeo & nút Edge", window.ECG_TECH.fleet);
          await technicalSection(container, "Sức khỏe hệ thống", window.ECG_TECH.ops);
        }
      } else if (tabId === "ailab") {
        await fetchAiJobs();
        renderAiLabView(container);
      } else if (tabId === "research") {
        UI.clear(container);
        if (state.user.role === "admin") {
          await technicalSection(container, "Mô hình & triển khai tại Edge", window.ECG_TECH.models);
          var benchmark = UI.el("div");
          container.appendChild(benchmark);
          await window.ECG_TECH.benchmark(benchmark, true);
        } else {
          container.appendChild(UI.el("p", { textContent: "Thực nghiệm hệ thống cần tài khoản admin." }));
        }
      }
    } catch (err) {
      if (container === SHELL.getTabContainer()) SHELL.setFeedback(err && err.message ? err.message : t("error.generic"), "error");
    }
  }

  function wireWebSocketHandlers() {
    if (!WS) return;
    WS.on("ecg_preview", function (frame) {
      if (state.activeTab !== "triage" || !state.liveRenderer || !state.selectedTriagePatientId) return;
      var matchesPatient = frame.patient_id === state.selectedTriagePatientId;
      if (!matchesPatient && frame.device_code) {
        var dev = state.devices.find(function (d) { return d.device_code === frame.device_code; });
        matchesPatient = Boolean(dev && dev.patient_id === state.selectedTriagePatientId);
      }
      if (matchesPatient) {
        state.liveRenderer.pushFrame(frame);
        var modelLabel = SHELL.getTabContainer().querySelector("[data-edge-model]");
        if (modelLabel) modelLabel.textContent = t("monitor.edge_ai") + ": " + (frame.model_backend === "onnxruntime" ? "ONNX Runtime · " + frame.model_version : frame.model_backend === "heuristic_fallback" ? t("monitor.ai_fallback") : t("monitor.edge_ai_wait"));
      }
    });
    WS.on("alert", function () {
      refreshAlertBadge();
      SHELL.refreshNotificationsCount();
      if (state.activeTab === "alerts") {
        if (document.activeElement && document.activeElement.closest("form")) return;
        fetchAlerts().then(function () {
          renderAlertsView(SHELL.getTabContainer());
        }).catch(function () {});
      } else if (state.activeTab === "triage") {
        fetchTriageData().then(function () {
          renderTriageView(SHELL.getTabContainer());
        }).catch(function () {});
      }
    });
  }

  window.addEventListener("ecg:langchange", function () {
    if (state.user && SHELL.getTabContainer()) loadAndRenderTab(SHELL.getActiveTab(), SHELL.getTabContainer());
  });

  document.addEventListener("DOMContentLoaded", function () {
    SHELL.init({
      expectedRoles: ["admin", "monitor"],
      portalName: "ECG",
      portalTitleKey: "monitor.portal_title",
      portalSubtitleKey: "monitor.portal_subtitle",
      notificationsTabId: "alerts",
      tabs: [
        { id: "triage", groupKey: "monitor.group_clinical", labelKey: "monitor.tab_triage", descriptionKey: "monitor.desc_triage", icon: "heart-pulse" },
        { id: "alerts", groupKey: "monitor.group_clinical", labelKey: "monitor.tab_alerts", descriptionKey: "monitor.desc_alerts", icon: "bell-ring" },
        { id: "schedule", groupKey: "monitor.group_care", labelKey: "monitor.tab_schedule", descriptionKey: "monitor.desc_schedule", icon: "server" },
        { id: "ailab", groupKey: "monitor.group_tools", labelKey: "monitor.tab_ailab", descriptionKey: "monitor.desc_ailab", icon: "flask" },
        { id: "research", groupKey: "monitor.group_tools", labelKey: "monitor.tab_research", descriptionKey: "monitor.desc_research", icon: "bar-chart" }
      ],
      onReady: async function (user) {
        state.user = user;
        window.ECG_TECH.init(user);
        wireWebSocketHandlers();
        await loadSharedReferenceData();
      },
      onTabChange: function (tabId, container) {
        SHELL.setFeedback("", "");
        loadAndRenderTab(tabId, container);
      },
      onRefresh: async function (tabId) {
        SHELL.setFeedback("", "");
        var container = SHELL.getTabContainer();
        await loadSharedReferenceData();
        if (container === SHELL.getTabContainer()) await loadAndRenderTab(tabId, container);
      }
    });
  });
})();
