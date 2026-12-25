(function () {
  "use strict";

  var API = window.ECG_API;
  var UI = window.ECG_UI;
  var I18N = window.ECG_I18N;
  var SHELL = window.ECG_SHELL;

  if (!API || !UI || !I18N || !SHELL) return;

  I18N.extend({
    vi: {
      "admin.portal_title": "Quản trị kỹ thuật ECG–Edge",
      "admin.portal_subtitle": "Thiết bị, Edge, kết nối, phiên đo, mô hình và thực nghiệm",

      "admin.group_ops": "Vận hành",
      "admin.group_fleet": "Hạ tầng biên & Mô hình",
      "admin.group_research": "Thực nghiệm & Kiểm toán",
      "admin.group_system": "Thông báo & Bảo mật",

      "admin.tab_ops": "Sức khỏe hạ tầng",
      "admin.tab_fleet": "Thiết bị biên & Phiên đo",
      "admin.tab_models": "Mô hình AI & OTA",
      "admin.tab_benchmark": "Benchmark & Nhật ký",

      "admin.ops.core_api": "Core API",
      "admin.ops.ecg_capability": "Năng lực ECG",
      "admin.ops.broker": "Broker & Lưu bền vững",
      "admin.ops.providers": "Kênh gửi ngoài",
      "admin.ops.disk": "Dung lượng lưu trữ",
      "admin.ops.workers": "Trạng thái Worker",
      "admin.ops.services_title": "Trạng thái dịch vụ phụ thuộc",
      "admin.ops.counts_title": "Tổng quan thực thể",
      "admin.ops.nodes_title": "Nút biên: Trạng thái mong muốn và quan sát thực tế",
      "admin.ops.ws_metrics_title": "Luồng metric trực tiếp (/ws/ecg)",
      "admin.ops.ws_metrics_empty": "Chưa nhận bản ghi metric thời gian thực qua WebSocket",
      "admin.ops.node_code": "Mã nút",
      "admin.ops.data_state": "Dữ liệu",
      "admin.ops.desired_mode": "Chế độ mong muốn",
      "admin.ops.reported_mode": "Chế độ báo cáo",
      "admin.ops.model_actual": "Mô hình thực chạy",
      "admin.ops.offline_queue": "Hàng đợi ngoại tuyến",
      "admin.ops.last_age": "Độ trễ quan sát",
      "admin.ops.delivery_note": "Phân phối ngoài",
      "admin.ops.count_users": "Tài khoản",
      "admin.ops.count_patients": "Hồ sơ",
      "admin.ops.count_wearables": "Thiết bị đeo",
      "admin.ops.count_edge_nodes": "Nút biên",
      "admin.ops.count_alerts": "Cảnh báo",
      "admin.ops.count_models": "Mô hình AI",


      "admin.grants.title": "Phân quyền truy cập hồ sơ bệnh nhân",
      "admin.grants.create": "Cấp quyền truy cập",
      "admin.grants.user": "Người dùng được cấp quyền",
      "admin.grants.patient": "Hồ sơ bệnh nhân",
      "admin.grants.level": "Mức truy cập",
      "admin.grants.level_viewer": "Người xem (viewer — dành cho người thân)",
      "admin.grants.level_physician": "Giám sát (monitor)",
      "admin.grants.revoke": "Thu hồi",
      "admin.grants.revoke_confirm": "Thu hồi quyền truy cập hồ sơ này",
      "admin.grants.created_msg": "Đã cấp quyền truy cập hồ sơ",
      "admin.grants.revoked_msg": "Đã thu hồi quyền truy cập",

      "admin.patients.title": "Danh bạ hồ sơ bệnh nhân (phi lâm sàng)",
      "admin.patients.notice": "Quản trị viên chỉ tạo và quản lý thông tin hành chính; ghi chú y khoa và ngưỡng BPM thuộc thẩm quyền bác sĩ",
      "admin.patients.create": "Tạo hồ sơ bệnh nhân",
      "admin.patients.code": "Mã bệnh nhân",
      "admin.patients.full_name": "Họ và tên",
      "admin.patients.age": "Tuổi",
      "admin.patients.gender": "Giới tính",
      "admin.patients.emergency_contact": "Liên hệ khẩn cấp",
      "admin.patients.bpm_range": "Ngưỡng BPM (chỉ đọc)",
      "admin.patients.delete_confirm": "Xác nhận xóa hồ sơ bệnh nhân {code}",
      "admin.patients.created_msg": "Đã tạo hồ sơ bệnh nhân",
      "admin.patients.deleted_msg": "Đã xóa hồ sơ bệnh nhân",
      "admin.patients.age_invalid": "Tuổi phải là số nguyên từ 0 đến 130",

      "admin.fleet.nodes_title": "Nút xử lý biên (Edge Nodes)",
      "admin.fleet.node_create": "Thêm nút biên",
      "admin.fleet.node_edit": "Chỉnh sửa nút biên",
      "admin.fleet.node_mode": "Chế độ & Mô phỏng mất mạng",
      "admin.fleet.node_code": "Mã nút biên",
      "admin.fleet.node_name": "Tên nút biên",
      "admin.fleet.location": "Vị trí đặt",
      "admin.fleet.mode": "Chế độ xử lý",
      "admin.fleet.model_version": "Phiên bản mô hình",
      "admin.fleet.net_sim_down": "Mô phỏng mất kết nối Cloud",
      "admin.fleet.mode_apply": "Gửi yêu cầu chuyển chế độ",
      "admin.fleet.node_delete_confirm": "Xác nhận xóa nút biên {code}",
      "admin.fleet.node_created_msg": "Đã tạo nút biên",
      "admin.fleet.node_updated_msg": "Đã cập nhật nút biên",
      "admin.fleet.node_deleted_msg": "Đã xóa nút biên",
      "admin.fleet.mode_requested_msg": "Đã ghi nhận yêu cầu thay đổi chế độ nút biên",

      "admin.fleet.devices_title": "Thiết bị đeo ECG (Wearables)",
      "admin.fleet.device_create": "Thêm thiết bị đeo",
      "admin.fleet.device_edit": "Chỉnh sửa thiết bị đeo",
      "admin.fleet.device_code": "Mã thiết bị",
      "admin.fleet.device_name": "Tên thiết bị",
      "admin.fleet.sensor_type": "Cảm biến",
      "admin.fleet.sample_rate": "Tần số lấy mẫu (Hz)",
      "admin.fleet.edge_node": "Nút biên gắn kết",
      "admin.fleet.inventory": "Trạng thái kho",
      "admin.fleet.battery": "Pin",
      "admin.fleet.unassigned": "Chưa gán nút biên",
      "admin.fleet.device_delete_confirm": "Xác nhận xóa thiết bị {code}",
      "admin.fleet.device_created_msg": "Đã thêm thiết bị đeo",
      "admin.fleet.device_updated_msg": "Đã cập nhật thiết bị đeo",
      "admin.fleet.device_deleted_msg": "Đã xóa thiết bị đeo",

      "admin.fleet.sessions_title": "Phiên giám sát & Cấp phát thiết bị (chỉ đọc)",
      "admin.fleet.assignments_title": "Lịch sử cấp phát thiết bị",
      "admin.fleet.session_id": "Mã phiên đo",
      "admin.fleet.source": "Nguồn tín hiệu",
      "admin.fleet.started_at": "Bắt đầu",
      "admin.fleet.ended_at": "Kết thúc",
      "admin.fleet.assigned_at": "Cấp phát lúc",
      "admin.fleet.returned_at": "Thu hồi lúc",

      "admin.demo.title": "Điều khiển kịch bản Demo (môi trường demo/dev)",
      "admin.demo.session_pick": "Chọn phiên synthetic đang hoạt động",
      "admin.demo.device_code": "Mã thiết bị đeo",
      "admin.demo.event_type": "Loại sự kiện mô phỏng",
      "admin.demo.duration": "Thời lượng (1–120 giây)",
      "admin.demo.noise": "Mức nhiễu (0–2)",
      "admin.demo.battery": "Mức pin (0–100%)",
      "admin.demo.inject_btn": "Tiêm kịch bản demo",
      "admin.demo.inspect_btn": "Kiểm tra trạng thái lệnh",
      "admin.demo.injected_msg": "Đã gửi lệnh kịch bản demo tới nút biên",
      "admin.demo.no_session": "Chưa có phiên nào được chọn để kiểm tra",

      "admin.models.title": "Kho mô hình Edge AI & OTA",
      "admin.models.register_title": "Đăng ký mô hình nghiên cứu đã xác thực",
      "admin.models.run_id": "Mã run đã phê duyệt (run_id)",
      "admin.models.precision": "Độ chính xác lượng tử hóa",
      "admin.models.register_btn": "Đăng ký mô hình",
      "admin.models.registered_msg": "Đã đăng ký mô hình nghiên cứu",
      "admin.models.version": "Phiên bản",
      "admin.models.provenance": "Nguồn gốc xác thực",
      "admin.models.accuracy": "Độ chính xác",
      "admin.models.macro_f1": "Macro-F1",
      "admin.models.weighted_f1": "Weighted-F1",
      "admin.models.trained_samples": "Số mẫu huấn luyện",
      "admin.models.latency": "Độ trễ triển khai",
      "admin.models.size_kb": "Dung lượng",
      "admin.models.inspect": "Chỉ số & Ma trận",
      "admin.models.activate": "Kích hoạt toàn cục",
      "admin.models.deploy_ota": "Triển khai OTA",
      "admin.models.activate_confirm": "Kích hoạt mô hình {version} cho Cloud runtime và ghi nhận desired tới các nút biên",
      "admin.models.activated_msg": "Đã cập nhật lựa chọn mô hình kích hoạt",
      "admin.models.research_banner": "Chỉ phục vụ nghiên cứu (research_only): mô hình MIT-BIH 1D-CNN có recall lớp S/F/Q bằng 0; không phải chẩn đoán lâm sàng được chứng nhận",
      "admin.models.confusion_title": "Ma trận nhầm lẫn 5 lớp AAMI (N, S, V, F, Q)",
      "admin.models.per_class_title": "Chỉ số từng lớp (Precision / Recall / F1 / Support)",
      "admin.models.ota_modal_title": "Triển khai hoặc hoàn tác OTA theo nút biên",
      "admin.models.ota_action": "Hành động OTA",
      "admin.models.ota_deploy": "Triển khai (deploy)",
      "admin.models.ota_rollback": "Hoàn tác bản trước (rollback)",
      "admin.models.ota_targets": "Chọn nút biên đích",
      "admin.models.ota_no_targets": "Vui lòng chọn ít nhất một nút biên",
      "admin.models.ota_sent_msg": "Đã gửi cấu hình OTA tới các nút đã chọn",
      "admin.models.inspector_title": "Kiểm tra trạng thái triển khai OTA của nút biên",
      "admin.models.inspector_btn": "Tải trạng thái OTA",
      "admin.models.sandbox_title": "Kiểm thử nhanh AI Sandbox (/api/v1/ai/analyze)",
      "admin.models.preset": "Mẫu tín hiệu tổng hợp",
      "admin.models.seed": "Seed",
      "admin.models.analyze_btn": "Chạy phân tích",
      "admin.sandbox_diagnosis": "Phân loại chẩn đoán",
      "admin.sandbox_beats": "Nhịp phát hiện",

      "admin.bench.telemetry_title": "Thống kê vận hành thực tế (không phải thực nghiệm có kiểm soát)",
      "admin.bench.telemetry_notice": "Nhãn evidence_class: runtime_telemetry_not_controlled_experiment. Không dùng số liệu tổng hợp runtime để thay thế thực nghiệm benchmark có kiểm soát",
      "admin.bench.runner_title": "Chạy thực nghiệm Benchmark có kiểm soát",
      "admin.bench.runs_title": "Lịch sử các lần chạy Benchmark",
      "admin.bench.run_btn": "Khởi chạy Benchmark",
      "admin.bench.run_started_msg": "Đã xếp hàng tác vụ benchmark",
      "admin.bench.inspect_result": "Xem kết quả",
      "admin.bench.polling_note": "Tự động cập nhật mỗi 3 giây khi còn tác vụ đang chờ hoặc đang chạy",
      "admin.bench.audit_title": "Nhật ký kiểm toán vận hành (50 bản ghi gần nhất)",
      "admin.bench.audit_notice": "Các trường dữ liệu lâm sàng nhạy cảm được backend ẩn bớt trong nhật ký vận hành",

    },
    en: {
      "admin.portal_title": "ECG–Edge technical administration",
      "admin.portal_subtitle": "Devices, edge nodes, connectivity, sessions, models and experiments",

      "admin.group_ops": "Operations",
      "admin.group_fleet": "Edge Fleet & Models",
      "admin.group_research": "Experiments & Audit",
      "admin.group_system": "Alerts & Security",

      "admin.tab_ops": "Infrastructure health",
      "admin.tab_fleet": "Edge fleet & sessions",
      "admin.tab_models": "AI models & OTA",
      "admin.tab_benchmark": "Benchmarks & audit",

      "admin.ops.core_api": "Core API",
      "admin.ops.ecg_capability": "ECG capability",
      "admin.ops.broker": "Broker & persistence",
      "admin.ops.providers": "External providers",
      "admin.ops.disk": "Storage capacity",
      "admin.ops.workers": "Worker liveness",
      "admin.ops.services_title": "Dependency status",
      "admin.ops.counts_title": "Entity counts",
      "admin.ops.nodes_title": "Edge nodes: desired vs observed state",
      "admin.ops.ws_metrics_title": "Live metric stream (/ws/ecg)",
      "admin.ops.ws_metrics_empty": "No real-time metric frames received over WebSocket yet",
      "admin.ops.node_code": "Node code",
      "admin.ops.data_state": "Data state",
      "admin.ops.desired_mode": "Desired mode",
      "admin.ops.reported_mode": "Reported mode",
      "admin.ops.model_actual": "Actual model",
      "admin.ops.offline_queue": "Offline queue",
      "admin.ops.last_age": "Observation age",
      "admin.ops.delivery_note": "Delivery",
      "admin.ops.count_users": "Users",
      "admin.ops.count_patients": "Patients",
      "admin.ops.count_wearables": "Wearables",
      "admin.ops.count_edge_nodes": "Edge nodes",
      "admin.ops.count_alerts": "Alerts",
      "admin.ops.count_models": "AI models",


      "admin.grants.title": "Wearer access grants (RBAC)",
      "admin.grants.create": "Grant access",
      "admin.grants.user": "User",
      "admin.grants.patient": "Wearer",
      "admin.grants.level": "Access level",
      "admin.grants.level_viewer": "Viewer (viewer role)",
      "admin.grants.level_physician": "Monitoring access (monitor or admin role)",
      "admin.grants.revoke": "Revoke",
      "admin.grants.revoke_confirm": "Revoke this patient access grant",
      "admin.grants.created_msg": "Wearer access granted",
      "admin.grants.revoked_msg": "Wearer access revoked",

      "admin.patients.title": "Patients directory (non-clinical)",
      "admin.patients.notice": "Admin creates administrative metadata only; medical notes and custom BPM thresholds require a scoped monitor",
      "admin.patients.create": "Create patient",
      "admin.patients.code": "Wearer code",
      "admin.patients.full_name": "Full name",
      "admin.patients.age": "Age",
      "admin.patients.gender": "Gender",
      "admin.patients.emergency_contact": "Emergency contact",
      "admin.patients.bpm_range": "BPM thresholds (read-only)",
      "admin.patients.delete_confirm": "Confirm deletion of patient {code}",
      "admin.patients.created_msg": "Wearer created",
      "admin.patients.deleted_msg": "Wearer deleted",
      "admin.patients.age_invalid": "Age must be an integer between 0 and 130",

      "admin.fleet.nodes_title": "Edge nodes",
      "admin.fleet.node_create": "Create edge node",
      "admin.fleet.node_edit": "Edit edge node",
      "admin.fleet.node_mode": "Mode & outage simulation",
      "admin.fleet.node_code": "Node code",
      "admin.fleet.node_name": "Node name",
      "admin.fleet.location": "Location",
      "admin.fleet.mode": "Processing mode",
      "admin.fleet.model_version": "Model version",
      "admin.fleet.net_sim_down": "Simulate cloud network outage",
      "admin.fleet.mode_apply": "Request mode change",
      "admin.fleet.node_delete_confirm": "Confirm deletion of edge node {code}",
      "admin.fleet.node_created_msg": "Edge node created",
      "admin.fleet.node_updated_msg": "Edge node updated",
      "admin.fleet.node_deleted_msg": "Edge node deleted",
      "admin.fleet.mode_requested_msg": "Edge node mode request recorded",

      "admin.fleet.devices_title": "Wearable ECG devices",
      "admin.fleet.device_create": "Create wearable",
      "admin.fleet.device_edit": "Edit wearable",
      "admin.fleet.device_code": "Device code",
      "admin.fleet.device_name": "Device name",
      "admin.fleet.sensor_type": "Sensor type",
      "admin.fleet.sample_rate": "Sample rate (Hz)",
      "admin.fleet.edge_node": "Edge node",
      "admin.fleet.inventory": "Inventory status",
      "admin.fleet.battery": "Battery",
      "admin.fleet.unassigned": "Unassigned",
      "admin.fleet.device_delete_confirm": "Confirm deletion of device {code}",
      "admin.fleet.device_created_msg": "Wearable device created",
      "admin.fleet.device_updated_msg": "Wearable device updated",
      "admin.fleet.device_deleted_msg": "Wearable device deleted",

      "admin.fleet.sessions_title": "Monitoring sessions & device assignments (read-only)",
      "admin.fleet.assignments_title": "Device assignment history",
      "admin.fleet.session_id": "Session ID",
      "admin.fleet.source": "Source",
      "admin.fleet.started_at": "Started at",
      "admin.fleet.ended_at": "Ended at",
      "admin.fleet.assigned_at": "Assigned at",
      "admin.fleet.returned_at": "Returned at",

      "admin.demo.title": "Demo scenario control (demo/dev environment)",
      "admin.demo.session_pick": "Select active synthetic session",
      "admin.demo.device_code": "Wearable device code",
      "admin.demo.event_type": "Event type",
      "admin.demo.duration": "Duration (1–120 s)",
      "admin.demo.noise": "Noise level (0–2)",
      "admin.demo.battery": "Battery level (0–100%)",
      "admin.demo.inject_btn": "Inject demo scenario",
      "admin.demo.inspect_btn": "Inspect demo state",
      "admin.demo.injected_msg": "Demo scenario command submitted",
      "admin.demo.no_session": "Select or enter a session ID first",

      "admin.models.title": "Edge AI model registry & OTA",
      "admin.models.register_title": "Register verified research model",
      "admin.models.run_id": "Approved run ID",
      "admin.models.precision": "Precision",
      "admin.models.register_btn": "Register model",
      "admin.models.registered_msg": "Research model registered",
      "admin.models.version": "Version",
      "admin.models.provenance": "Provenance",
      "admin.models.accuracy": "Accuracy",
      "admin.models.macro_f1": "Macro-F1",
      "admin.models.weighted_f1": "Weighted-F1",
      "admin.models.trained_samples": "Trained samples",
      "admin.models.latency": "Deploy latency",
      "admin.models.size_kb": "Size",
      "admin.models.inspect": "Metrics & matrix",
      "admin.models.activate": "Activate globally",
      "admin.models.deploy_ota": "OTA deploy / rollback",
      "admin.models.activate_confirm": "Activate {version} for Cloud runtime and set global desired OTA target",
      "admin.models.activated_msg": "Model activation updated",
      "admin.models.research_banner": "Research only: MIT-BIH 1D-CNN exhibits zero recall on S/F/Q classes; not a certified clinical diagnostic device",
      "admin.models.confusion_title": "5x5 AAMI Confusion Matrix (N, S, V, F, Q)",
      "admin.models.per_class_title": "Per-class metrics (Precision / Recall / F1 / Support)",
      "admin.models.ota_modal_title": "Targeted OTA deploy or rollback",
      "admin.models.ota_action": "OTA action",
      "admin.models.ota_deploy": "Deploy",
      "admin.models.ota_rollback": "Rollback to previous",
      "admin.models.ota_targets": "Target edge nodes",
      "admin.models.ota_no_targets": "Select at least one target edge node",
      "admin.models.ota_sent_msg": "OTA deployment intent submitted",
      "admin.models.inspector_title": "Node model deployment inspector",
      "admin.models.inspector_btn": "Fetch OTA status",
      "admin.models.sandbox_title": "Admin AI Sandbox preview (/api/v1/ai/analyze)",
      "admin.models.preset": "Synthetic preset",
      "admin.models.seed": "Seed",
      "admin.models.analyze_btn": "Run analysis",
      "admin.sandbox_diagnosis": "Diagnosis",
      "admin.sandbox_beats": "Beat predictions",

      "admin.bench.telemetry_title": "Runtime telemetry summary (not a controlled experiment)",
      "admin.bench.telemetry_notice": "Evidence class: runtime_telemetry_not_controlled_experiment. Do not treat aggregate runtime counters as controlled Edge-vs-Cloud benchmark evidence",
      "admin.bench.runner_title": "Controlled benchmark runner",
      "admin.bench.runs_title": "Controlled benchmark runs",
      "admin.bench.run_btn": "Start benchmark run",
      "admin.bench.run_started_msg": "Benchmark run queued",
      "admin.bench.inspect_result": "Inspect result",
      "admin.bench.polling_note": "Auto-refreshing every 3s while queued or running experiments exist",
      "admin.bench.audit_title": "Operational audit logs (latest 50)",
      "admin.bench.audit_notice": "Sensitive clinical payload fields are redacted by the backend",

    }
  });

  var state = {
    currentUser: null,
    opsHealth: null,
    overview: null,
    edgeNodes: [],
    wsMetrics: [],
    devices: [],
    models: [],
    selectedNodeInspect: "",
    nodeDeployment: null,
    benchmarkSummary: null,
    benchmarkRuns: [],
    auditLogs: [],
    pollTimer: null,
  };

  function t(key, vars) {
    return I18N.t(key, vars);
  }

  function isFiniteNum(v) {
    return v !== null && v !== undefined && v !== "" && Number.isFinite(Number(v));
  }

  function fmtNum(v, digits) {
    if (!isFiniteNum(v)) return t("common.na");
    var n = Number(v);
    if (typeof digits === "number") return n.toFixed(digits);
    return Number.isInteger(n) ? String(n) : n.toFixed(2);
  }

  function fmtPctRatio(v) {
    if (!isFiniteNum(v)) return t("common.na");
    return (Number(v) * 100).toFixed(2) + "%";
  }

  function fmtPct(v) {
    if (!isFiniteNum(v)) return t("common.na");
    return Number(v).toFixed(2) + "%";
  }

  function fmtMs(v) {
    if (!isFiniteNum(v)) return t("common.na");
    return Number(v).toFixed(2) + " ms";
  }

  function fmtBytes(b) {
    if (!isFiniteNum(b)) return t("common.na");
    var n = Number(b);
    if (n >= 1024 * 1024 * 1024) return (n / (1024 * 1024 * 1024)).toFixed(2) + " GB";
    if (n >= 1024 * 1024) return (n / (1024 * 1024)).toFixed(2) + " MB";
    if (n >= 1024) return (n / 1024).toFixed(1) + " KB";
    return Math.round(n) + " B";
  }

  function statusBadge(val, explicitClass) {
    var s = val ? String(val).toLowerCase() : "";
    var cls = explicitClass || ("badge-" + s);
    return UI.el("span", { className: "badge " + cls, textContent: I18N.fmtStatus(val) });
  }

  function stopPollTimer() {
    if (state.pollTimer) {
      clearTimeout(state.pollTimer);
      state.pollTimer = null;
    }
  }

  function renderLoading(container) {
    UI.clear(container);
    container.appendChild(
      UI.el("div", { className: "card" }, [
        UI.el("div", { className: "empty-state" }, [
          UI.icon("refresh", 20),
          UI.el("div", { className: "empty-state-title", textContent: t("common.loading") })
        ])
      ])
    );
  }

  function renderTable(headers, rows, emptyOpts) {
    if (!rows || rows.length === 0) {
      return UI.renderEmptyState(emptyOpts || {});
    }
    var thead = UI.el("thead", null, UI.el("tr", null, headers.map(function (h) {
      return UI.el("th", { textContent: h });
    })));
    var tbody = UI.el("tbody", null, rows.map(function (cells) {
      return UI.el("tr", null, cells.map(function (cell) {
        if (cell instanceof Node) return UI.el("td", null, cell);
        return UI.el("td", { textContent: cell === null || cell === undefined || cell === "" ? t("common.na") : String(cell) });
      }));
    }));
    return UI.el("div", { className: "table-scroll" }, UI.el("table", { className: "data-table" }, [thead, tbody]));
  }

  function makeFormField(labelText, inputNode, hintText, full) {
    var kids = [
      UI.el("label", { className: "form-label", htmlFor: inputNode.id || undefined, textContent: labelText }),
      inputNode
    ];
    if (hintText) kids.push(UI.el("span", { className: "form-hint", textContent: hintText }));
    return UI.el("div", { className: "form-field" + (full ? " full" : "") }, kids);
  }

  function modelActualText(val) {
    if (!val) return t("common.na");
    if (typeof val === "string") return val;
    if (typeof val === "object") {
      var parts = [];
      if (val.version) parts.push(val.version);
      if (val.backend) parts.push(val.backend);
      return parts.length ? parts.join(" · ") : JSON.stringify(val);
    }
    return String(val);
  }

  function formatKvJson(obj) {
    if (!obj || typeof obj !== "object") return t("common.none");
    return JSON.stringify(obj, null, 2);
  }

  /* =========================================================================
   * TAB 1: INFRASTRUCTURE HEALTH & OPS
   * ========================================================================= */
  async function loadOpsTab(container, force) {
    if (force || !state.opsHealth) {
      renderLoading(container);
    }
    var results = await Promise.allSettled([
      API.get("/api/v1/ops/health"),
      API.get("/api/v1/admin/overview"),
      API.get("/api/v1/edge-nodes?limit=200")
    ]);
    if (results[0].status === "fulfilled") state.opsHealth = results[0].value;
    if (results[1].status === "fulfilled") state.overview = results[1].value;
    if (results[2].status === "fulfilled") state.edgeNodes = (results[2].value && results[2].value.objects) || [];

    var errResult = results.find(function (r) { return r.status === "rejected"; });
    if (errResult && !state.opsHealth && !state.overview) {
      SHELL.setFeedback(errResult.reason && errResult.reason.message ? errResult.reason.message : t("error.generic"), "error");
    } else {
      SHELL.setFeedback("");
    }
    renderOpsTab(container);
  }

  function renderOpsTab(container) {
    UI.clear(container);
    var health = state.opsHealth || {};
    var overview = state.overview || {};
    var checks = health.checks || {};
    var broker = health.broker || {};
    var providers = health.providers || {};
    var disk = health.disk || {};
    var workers = health.workers || {};
    var modelRt = health.model || {};
    var counts = overview.counts || {};
    var services = overview.services || {};

    var kpiGrid = UI.el("div", { className: "kpi-grid" }, [
      UI.el("div", { className: "kpi-card" }, [
        UI.el("span", { className: "kpi-label", textContent: t("admin.ops.core_api") }),
        UI.el("span", { className: "kpi-value", textContent: health.core_api || t("common.na") }),
        UI.el("span", {
          className: "kpi-meta mono",
          textContent: "DB: " + (checks.database ? "ok" : "down") + " · Redis: " + (checks.redis ? "ok" : "down")
        })
      ]),
      UI.el("div", { className: "kpi-card" }, [
        UI.el("span", { className: "kpi-label", textContent: t("admin.ops.ecg_capability") }),
        UI.el("span", { className: "kpi-value", textContent: health.ecg_capability || t("common.na") }),
        UI.el("span", {
          className: "kpi-meta mono",
          textContent: (modelRt.backend || "--") + " · " + (modelRt.model_version || "--")
        })
      ]),
      UI.el("div", { className: "kpi-card" }, [
        UI.el("span", { className: "kpi-label", textContent: t("admin.ops.broker") }),
        UI.el("span", { className: "kpi-value", textContent: broker.persistence || t("common.na") }),
        UI.el("span", {
          className: "kpi-meta mono",
          textContent: "queue_entries: " + (isFiniteNum(broker.queue_entries) ? broker.queue_entries : t("common.na"))
        })
      ]),
      UI.el("div", { className: "kpi-card" }, [
        UI.el("span", { className: "kpi-label", textContent: t("admin.ops.providers") }),
        UI.el("span", { className: "kpi-value", textContent: providers.mode || t("common.na") }),
        UI.el("span", {
          className: "kpi-meta",
          textContent: t("admin.ops.delivery_note") + ": " + (providers.delivery || t("status.not_asserted")) +
            " · TG=" + (providers.telegram_configured ? "on" : "off") +
            " · SMTP=" + (providers.smtp_configured ? "on" : "off")
        })
      ])
    ]);

    var secondKpis = UI.el("div", { className: "kpi-grid" }, [
      UI.el("div", { className: "kpi-card" }, [
        UI.el("span", { className: "kpi-label", textContent: t("admin.ops.disk") }),
        UI.el("span", { className: "kpi-value", textContent: isFiniteNum(disk.free_bytes) ? fmtBytes(disk.free_bytes) : (disk.state || t("common.na")) }),
        UI.el("span", {
          className: "kpi-meta mono",
          textContent: "total: " + fmtBytes(disk.total_bytes) + " · cap: " + fmtBytes(disk.raw_capacity_bytes)
        })
      ]),
      UI.el("div", { className: "kpi-card" }, [
        UI.el("span", { className: "kpi-label", textContent: t("admin.ops.workers") + " (edge)" }),
        UI.el("span", { className: "kpi-value", textContent: (workers.edge && workers.edge.state) || t("common.na") }),
        UI.el("span", {
          className: "kpi-meta mono",
          textContent: "age: " + (workers.edge && isFiniteNum(workers.edge.age_seconds) ? workers.edge.age_seconds + "s" : "--")
        })
      ]),
      UI.el("div", { className: "kpi-card" }, [
        UI.el("span", { className: "kpi-label", textContent: t("admin.ops.workers") + " (scanner)" }),
        UI.el("span", { className: "kpi-value", textContent: (workers.scanner && workers.scanner.state) || t("common.na") }),
        UI.el("span", {
          className: "kpi-meta mono",
          textContent: "age: " + (workers.scanner && isFiniteNum(workers.scanner.age_seconds) ? workers.scanner.age_seconds + "s" : "--")
        })
      ]),
      UI.el("div", { className: "kpi-card" }, [
        UI.el("span", { className: "kpi-label", textContent: t("admin.ops.workers") + " (simulator)" }),
        UI.el("span", { className: "kpi-value", textContent: (workers.simulator && workers.simulator.state) || t("common.na") }),
        UI.el("span", {
          className: "kpi-meta mono",
          textContent: "age: " + (workers.simulator && isFiniteNum(workers.simulator.age_seconds) ? workers.simulator.age_seconds + "s" : "--")
        })
      ])
    ]);

    var countCards = UI.el("div", { className: "card" }, [
      UI.el("div", { className: "card-header" }, [
        UI.el("h2", { className: "card-title", textContent: t("admin.ops.counts_title") })
      ]),
      UI.el("div", { className: "kv-list" }, [
        kvBlock(t("admin.ops.count_users"), counts.users),
        kvBlock(t("admin.ops.count_patients"), counts.patients),
        kvBlock(t("admin.ops.count_wearables"), counts.wearables),
        kvBlock(t("admin.ops.count_edge_nodes"), counts.edge_nodes),
        kvBlock(t("admin.ops.count_alerts"), counts.alerts),
        kvBlock(t("admin.ops.count_models"), counts.models)
      ])
    ]);

    var serviceRows = Object.keys(services).map(function (k) {
      var s = services[k] || {};
      var detail = s.uri || s.transport || s.backend || s.active_model || "--";
      return [
        UI.el("span", { className: "mono", textContent: k }),
        statusBadge(s.status || "unknown", s.status === "online" || s.status === "configured" ? "badge-ok" : "badge-warn"),
        String(detail)
      ];
    });

    var servicesCard = UI.el("div", { className: "card" }, [
      UI.el("div", { className: "card-header" }, [
        UI.el("h2", { className: "card-title", textContent: t("admin.ops.services_title") })
      ]),
      renderTable(["Service", t("common.status"), "Detail"], serviceRows)
    ]);

    var splitTop = UI.el("div", { className: "split-workspace" }, [servicesCard, countCards]);

    // Merge /ops/health nodes with /edge-nodes metadata
    var healthNodes = Array.isArray(health.nodes) ? health.nodes : [];
    var nodeMap = {};
    state.edgeNodes.forEach(function (n) { nodeMap[n.node_code] = n; });
    var nodeRows = healthNodes.map(function (hn) {
      var full = nodeMap[hn.node_code] || {};
      return [
        UI.el("span", { className: "mono", textContent: hn.node_code }),
        statusBadge(hn.data_state, hn.data_state === "fresh" ? "badge-ok" : "badge-warn"),
        statusBadge(hn.desired_mode || full.mode || "--"),
        hn.reported_mode ? statusBadge(hn.reported_mode) : t("common.na"),
        UI.el("span", { className: "mono text-xs", textContent: modelActualText(hn.model_actual) }),
        UI.el("span", { className: "mono", textContent: isFiniteNum(hn.offline_queue_size) ? String(hn.offline_queue_size) : t("common.na") }),
        UI.el("span", { className: "mono", textContent: isFiniteNum(hn.last_data_age_seconds) ? Number(hn.last_data_age_seconds).toFixed(1) + "s" : t("common.na") })
      ];
    });

    var nodesCard = UI.el("div", { className: "card" }, [
      UI.el("div", { className: "card-header" }, [
        UI.el("h2", { className: "card-title", textContent: t("admin.ops.nodes_title") })
      ]),
      renderTable(
        [
          t("admin.ops.node_code"),
          t("admin.ops.data_state"),
          t("admin.ops.desired_mode"),
          t("admin.ops.reported_mode"),
          t("admin.ops.model_actual"),
          t("admin.ops.offline_queue"),
          t("admin.ops.last_age")
        ],
        nodeRows
      )
    ]);

    var wsRows = state.wsMetrics.map(function (m) {
      return [
        UI.el("span", { className: "mono", textContent: m.edge_node_code || "--" }),
        UI.el("span", { className: "mono", textContent: m.device_code || "--" }),
        m.processing_mode ? statusBadge(m.processing_mode) : "--",
        isFiniteNum(m.avg_bpm) ? Number(m.avg_bpm).toFixed(1) : "--",
        isFiniteNum(m.sqi_avg) ? (Number(m.sqi_avg) * 100).toFixed(0) + "%" : "--",
        isFiniteNum(m.offline_queue_size) ? String(m.offline_queue_size) : "--",
        m.sampled_at ? I18N.fmtDateTime(m.sampled_at) : "--"
      ];
    });

    var wsCard = UI.el("div", { className: "card" }, [
      UI.el("div", { className: "card-header" }, [
        UI.el("h2", { className: "card-title", textContent: t("admin.ops.ws_metrics_title") })
      ]),
      renderTable(
        ["Edge node", "Device", "Mode", "Avg BPM", "SQI", "Queue", "Sampled at"],
        wsRows,
        { iconName: "radio", title: t("admin.ops.ws_metrics_title"), message: t("admin.ops.ws_metrics_empty") }
      )
    ]);

    container.appendChild(UI.el("div", { className: "form-stack" }, [kpiGrid, secondKpis, splitTop, nodesCard, wsCard]));
  }

  function kvBlock(label, val) {
    return UI.el("div", { className: "kv-item" }, [
      UI.el("span", { className: "kv-label", textContent: label }),
      UI.el("span", { className: "kv-value mono", textContent: val === null || val === undefined ? t("common.na") : String(val) })
    ]);
  }

  /* =========================================================================
   * TAB 2: USERS, PATIENTS & RBAC GRANTS
   * ========================================================================= */





  /* =========================================================================
   * TAB 3: MEDICAL SERVICES CATALOG
   * ========================================================================= */



  /* =========================================================================
   * TAB 4: FLEET — EDGE NODES, WEARABLES & SESSIONS
   * ========================================================================= */
  async function loadFleetTab(container, force) {
    if (force || (state.edgeNodes.length === 0 && state.devices.length === 0)) renderLoading(container);
    var results = await Promise.allSettled([
      API.get("/api/v1/edge-nodes?limit=200"),
      API.get("/api/v1/devices?limit=200")
    ]);
    if (results[0].status === "fulfilled") state.edgeNodes = (results[0].value && results[0].value.objects) || [];
    if (results[1].status === "fulfilled") state.devices = (results[1].value && results[1].value.objects) || [];

    var err = results.find(function (r) { return r.status === "rejected"; });
    if (err) SHELL.setFeedback(err.reason && err.reason.message ? err.reason.message : t("error.generic"), "error");
    else SHELL.setFeedback("");

    renderFleetTab(container);
  }

  function renderFleetTab(container) {
    UI.clear(container);

    var nodeById = {};
    state.edgeNodes.forEach(function (n) { nodeById[n.id] = n; });
    var devById = {};
    state.devices.forEach(function (d) { devById[d.id] = d; });

    // Edge Nodes Card
    var nodeRows = state.edgeNodes.map(function (n) {
      return [
        UI.el("span", { className: "mono", textContent: n.node_code }),
        n.name,
        n.location || t("common.none"),
        statusBadge(n.mode),
        statusBadge(n.status, n.status === "online" ? "badge-ok" : "badge-warn"),
        n.network_simulated_down ? statusBadge("offline", "badge-danger") : statusBadge("online", "badge-ok"),
        UI.el("span", { className: "mono text-xs", textContent: n.model_version || "--" }),
        UI.el("div", { className: "btn-group" }, [
          UI.el("button", {
            type: "button",
            className: "btn btn-outline btn-sm",
            onClick: function () { openEdgeNodeModeModal(n, container); }
          }, [UI.icon("sliders", 14), UI.el("span", { textContent: t("admin.fleet.mode") })]),
          UI.el("button", {
            type: "button",
            className: "btn btn-outline btn-sm",
            onClick: function () { openEdgeNodeModal(n, container); }
          }, [UI.icon("pencil", 14), UI.el("span", { textContent: t("common.edit") })]),
          UI.el("button", {
            type: "button",
            className: "btn btn-danger-outline btn-sm",
            onClick: async function () {
              var ok = await UI.confirmDialog({
                title: t("common.delete"),
                message: t("admin.fleet.node_delete_confirm", { code: n.node_code }),
                danger: true
              });
              if (!ok) return;
              try {
                await API.del("/api/v1/edge-nodes/" + encodeURIComponent(n.id));
                UI.toast(t("admin.fleet.node_deleted_msg"), "ok");
                await loadFleetTab(container, true);
              } catch (err) {
                UI.toast(err.message || t("error.generic"), "error");
              }
            }
          }, [UI.icon("trash", 14), UI.el("span", { textContent: t("common.delete") })])
        ])
      ];
    });

    var nodesCard = UI.el("div", { className: "card" }, [
      UI.el("div", { className: "card-header" }, [
        UI.el("h2", { className: "card-title", textContent: t("admin.fleet.nodes_title") }),
        UI.el("button", {
          type: "button",
          className: "btn btn-primary btn-sm",
          onClick: function () { openEdgeNodeModal(null, container); }
        }, [UI.icon("plus", 15), UI.el("span", { textContent: t("admin.fleet.node_create") })])
      ]),
      renderTable(
        [
          t("admin.fleet.node_code"),
          t("admin.fleet.node_name"),
          t("admin.fleet.location"),
          t("admin.fleet.mode"),
          t("common.status"),
          t("admin.fleet.net_sim_down"),
          t("admin.fleet.model_version"),
          t("common.actions")
        ],
        nodeRows
      )
    ]);

    // Wearables Card
    var devRows = state.devices.map(function (d) {
      var node = d.edge_node_id ? nodeById[d.edge_node_id] : null;
      return [
        UI.el("span", { className: "mono", textContent: d.device_code }),
        d.name,
        d.sensor_type || "AD8232-ECG",
        UI.el("span", { className: "mono", textContent: String(d.sample_rate_hz || 360) + " Hz" }),
        node ? node.node_code : t("admin.fleet.unassigned"),
        statusBadge(d.inventory_status),
        UI.el("span", { className: "mono", textContent: isFiniteNum(d.battery_level) ? Math.round(Number(d.battery_level)) + "%" : t("common.na") }),
        UI.el("div", { className: "btn-group" }, [
          UI.el("button", {
            type: "button",
            className: "btn btn-outline btn-sm",
            onClick: function () { openDeviceModal(d, container); }
          }, [UI.icon("pencil", 14), UI.el("span", { textContent: t("common.edit") })]),
          UI.el("button", {
            type: "button",
            className: "btn btn-danger-outline btn-sm",
            onClick: async function () {
              var ok = await UI.confirmDialog({
                title: t("common.delete"),
                message: t("admin.fleet.device_delete_confirm", { code: d.device_code }),
                danger: true
              });
              if (!ok) return;
              try {
                await API.del("/api/v1/devices/" + encodeURIComponent(d.id));
                UI.toast(t("admin.fleet.device_deleted_msg"), "ok");
                await loadFleetTab(container, true);
              } catch (err) {
                UI.toast(err.message || t("error.generic"), "error");
              }
            }
          }, [UI.icon("trash", 14), UI.el("span", { textContent: t("common.delete") })])
        ])
      ];
    });

    var devicesCard = UI.el("div", { className: "card" }, [
      UI.el("div", { className: "card-header" }, [
        UI.el("h2", { className: "card-title", textContent: t("admin.fleet.devices_title") }),
        UI.el("button", {
          type: "button",
          className: "btn btn-primary btn-sm",
          onClick: function () { openDeviceModal(null, container); }
        }, [UI.icon("plus", 15), UI.el("span", { textContent: t("admin.fleet.device_create") })])
      ]),
      renderTable(
        [
          t("admin.fleet.device_code"),
          t("admin.fleet.device_name"),
          t("admin.fleet.sensor_type"),
          t("admin.fleet.sample_rate"),
          t("admin.fleet.edge_node"),
          t("admin.fleet.inventory"),
          t("admin.fleet.battery"),
          t("common.actions")
        ],
        devRows
      )
    ]);

    container.appendChild(UI.el("div", { className: "form-stack" }, [nodesCard, devicesCard]));
  }


  function openEdgeNodeModal(existing, container) {
    var isEdit = Boolean(existing);
    var codeIn = UI.el("input", { id: "m-node-code", type: "text", className: "input", value: isEdit ? existing.node_code : "", required: !isEdit });
    var nameIn = UI.el("input", { id: "m-node-name", type: "text", className: "input", value: isEdit ? existing.name : "", required: !isEdit });
    var locIn = UI.el("input", { id: "m-node-loc", type: "text", className: "input", value: isEdit ? (existing.location || "") : "" });
    var modeIn = UI.el("select", { id: "m-node-mode", className: "select" }, ["edge", "cloud_only"].map(function (m) {
      return UI.el("option", { value: m, selected: (isEdit ? existing.mode : "edge") === m, textContent: I18N.fmtStatus(m) });
    }));
    var modelIn = UI.el("input", { id: "m-node-model", type: "text", className: "input", value: isEdit ? (existing.model_version || "") : "ecg_cnn_int8_v1" });

    var errEl = UI.el("p", { className: "form-error hidden", role: "alert" });
    var saveBtn = UI.el("button", { type: "submit", className: "btn btn-primary", textContent: isEdit ? t("common.save") : t("common.create") });

    var form = UI.el("form", {
      className: "form-stack",
      onSubmit: async function (e) {
        e.preventDefault();
        errEl.classList.add("hidden");
        if (!isEdit) {
          var code = codeIn.value.trim();
          var name = nameIn.value.trim();
          if (!code || !name) {
            errEl.textContent = t("error.validation");
            errEl.classList.remove("hidden");
            return;
          }
          var payload = {
            node_code: code,
            name: name,
            mode: modeIn.value
          };
          if (locIn.value.trim()) payload.location = locIn.value.trim();
          if (modelIn.value.trim()) payload.model_version = modelIn.value.trim();
          saveBtn.disabled = true;
          try {
            await API.post("/api/v1/edge-nodes", payload);
            UI.closeModal();
            UI.toast(t("admin.fleet.node_created_msg"), "ok");
            await loadFleetTab(container, true);
          } catch (err) {
            errEl.textContent = err.message || t("error.generic");
            errEl.classList.remove("hidden");
            saveBtn.disabled = false;
          }
        } else {
          // Omit blank/unchanged non-nullable fields; only location is nullable
          var patch = {};
          var nc = codeIn.value.trim();
          var nn = nameIn.value.trim();
          var nl = locIn.value.trim();
          var nmv = modelIn.value.trim();
          if (nc && nc !== existing.node_code) patch.node_code = nc;
          if (nn && nn !== existing.name) patch.name = nn;
          if (modeIn.value !== existing.mode) patch.mode = modeIn.value;
          if (nmv && nmv !== (existing.model_version || "")) patch.model_version = nmv;
          if (nl !== (existing.location || "")) patch.location = nl ? nl : null;
          saveBtn.disabled = true;
          try {
            await API.patch("/api/v1/edge-nodes/" + encodeURIComponent(existing.id), patch);
            UI.closeModal();
            UI.toast(t("admin.fleet.node_updated_msg"), "ok");
            await loadFleetTab(container, true);
          } catch (err) {
            errEl.textContent = err.message || t("error.generic");
            errEl.classList.remove("hidden");
            saveBtn.disabled = false;
          }
        }
      }
    }, [
      UI.el("div", { className: "form-grid" }, [
        makeFormField(t("admin.fleet.node_code"), codeIn),
        makeFormField(t("admin.fleet.node_name"), nameIn),
        makeFormField(t("admin.fleet.location"), locIn),
        makeFormField(t("admin.fleet.mode"), modeIn),
        makeFormField(t("admin.fleet.model_version"), modelIn, null, true)
      ]),
      errEl,
      UI.el("div", { className: "btn-group", style: { justifyContent: "flex-end" } }, [
        UI.el("button", { type: "button", className: "btn btn-outline", textContent: t("common.cancel"), onClick: UI.closeModal }),
        saveBtn
      ])
    ]);

    UI.openModal({ title: isEdit ? t("admin.fleet.node_edit") : t("admin.fleet.node_create"), body: form });
  }

  function openEdgeNodeModeModal(node, container) {
    var modeIn = UI.el("select", { id: "m-nmode-mode", className: "select" }, ["edge", "cloud_only"].map(function (m) {
      return UI.el("option", { value: m, selected: node.mode === m, textContent: I18N.fmtStatus(m) });
    }));
    var netDownIn = UI.el("input", { id: "m-nmode-down", type: "checkbox", checked: Boolean(node.network_simulated_down) });
    var errEl = UI.el("p", { className: "form-error hidden", role: "alert" });
    var saveBtn = UI.el("button", { type: "submit", className: "btn btn-primary", textContent: t("admin.fleet.mode_apply") });

    var form = UI.el("form", {
      className: "form-stack",
      onSubmit: async function (e) {
        e.preventDefault();
        errEl.classList.add("hidden");
        var payload = {
          mode: modeIn.value
        };
        var nextNetDown = API.toBool(netDownIn.checked);
        if (nextNetDown !== Boolean(node.network_simulated_down)) {
          payload.network_simulated_down = nextNetDown;
        }
        saveBtn.disabled = true;
        try {
          await API.post("/api/v1/edge-nodes/" + encodeURIComponent(node.node_code) + "/mode", payload);
          UI.closeModal();
          UI.toast(t("admin.fleet.mode_requested_msg"), "ok");
          await loadFleetTab(container, true);
        } catch (err) {
          errEl.textContent = err.message || t("error.generic");
          errEl.classList.remove("hidden");
          saveBtn.disabled = false;
        }
      }
    }, [
      makeFormField(t("admin.fleet.mode"), modeIn),
      UI.el("div", { className: "form-field" }, [
        UI.el("label", { className: "btn-group", htmlFor: "m-nmode-down" }, [
          netDownIn,
          UI.el("span", { className: "form-label", textContent: t("admin.fleet.net_sim_down") })
        ])
      ]),
      errEl,
      UI.el("div", { className: "btn-group", style: { justifyContent: "flex-end" } }, [
        UI.el("button", { type: "button", className: "btn btn-outline", textContent: t("common.cancel"), onClick: UI.closeModal }),
        saveBtn
      ])
    ]);

    UI.openModal({ title: t("admin.fleet.node_mode") + " · " + node.node_code, size: "sm", body: form });
  }

  function openDeviceModal(existing, container) {
    var isEdit = Boolean(existing);
    var codeIn = UI.el("input", { id: "m-dev-code", type: "text", className: "input", value: isEdit ? existing.device_code : "", required: !isEdit });
    var nameIn = UI.el("input", { id: "m-dev-name", type: "text", className: "input", value: isEdit ? existing.name : "", required: !isEdit });
    var sensorIn = UI.el("input", { id: "m-dev-sensor", type: "text", className: "input", value: isEdit ? (existing.sensor_type || "AD8232-ECG") : "AD8232-ECG" });
    var rateIn = UI.el("input", { id: "m-dev-rate", type: "number", className: "input", value: String(isEdit ? (existing.sample_rate_hz || 360) : 360), min: "360", max: "360", step: "1" });
    var nodeSelect = UI.el("select", { id: "m-dev-node", className: "select" }, [
      UI.el("option", { value: "", selected: !isEdit || !existing.edge_node_id, textContent: t("admin.fleet.unassigned") })
    ].concat(state.edgeNodes.map(function (n) {
      return UI.el("option", { value: n.id, selected: isEdit && existing.edge_node_id === n.id, textContent: n.node_code + " (" + n.name + ")" });
    })));
    var invSelect = UI.el("select", { id: "m-dev-inv", className: "select" }, ["available", "maintenance", "retired"].map(function (st) {
      return UI.el("option", { value: st, selected: (isEdit ? existing.inventory_status : "available") === st, textContent: I18N.fmtStatus(st) });
    }));

    var errEl = UI.el("p", { className: "form-error hidden", role: "alert" });
    var saveBtn = UI.el("button", { type: "submit", className: "btn btn-primary", textContent: isEdit ? t("common.save") : t("common.create") });

    var form = UI.el("form", {
      className: "form-stack",
      onSubmit: async function (e) {
        e.preventDefault();
        errEl.classList.add("hidden");
        var rate = API.toInt(rateIn.value);
        if (rate !== 360) {
          errEl.textContent = "sample_rate_hz = 360";
          errEl.classList.remove("hidden");
          return;
        }
        if (!isEdit) {
          var code = codeIn.value.trim();
          var name = nameIn.value.trim();
          if (!code || !name) {
            errEl.textContent = t("error.validation");
            errEl.classList.remove("hidden");
            return;
          }
          var payload = {
            device_code: code,
            name: name,
            sensor_type: sensorIn.value.trim() || "AD8232-ECG",
            sample_rate_hz: rate,
            inventory_status: invSelect.value
          };
          if (nodeSelect.value) payload.edge_node_id = nodeSelect.value;
          saveBtn.disabled = true;
          try {
            await API.post("/api/v1/devices", payload);
            UI.closeModal();
            UI.toast(t("admin.fleet.device_created_msg"), "ok");
            await loadFleetTab(container, true);
          } catch (err) {
            errEl.textContent = err.message || t("error.generic");
            errEl.classList.remove("hidden");
            saveBtn.disabled = false;
          }
        } else {
          // Omit blank/unchanged non-nullable fields; only edge_node_id is nullable
          var patch = {};
          var dc = codeIn.value.trim();
          var dn = nameIn.value.trim();
          var ds = sensorIn.value.trim();
          var nid = nodeSelect.value || null;
          if (dc && dc !== existing.device_code) patch.device_code = dc;
          if (dn && dn !== existing.name) patch.name = dn;
          if (ds && ds !== existing.sensor_type) patch.sensor_type = ds;
          if (rate !== existing.sample_rate_hz) patch.sample_rate_hz = rate;
          if (nid !== (existing.edge_node_id || null)) patch.edge_node_id = nid;
          if (invSelect.value !== existing.inventory_status) patch.inventory_status = invSelect.value;
          saveBtn.disabled = true;
          try {
            await API.patch("/api/v1/devices/" + encodeURIComponent(existing.id), patch);
            UI.closeModal();
            UI.toast(t("admin.fleet.device_updated_msg"), "ok");
            await loadFleetTab(container, true);
          } catch (err) {
            errEl.textContent = err.message || t("error.generic");
            errEl.classList.remove("hidden");
            saveBtn.disabled = false;
          }
        }
      }
    }, [
      UI.el("div", { className: "form-grid" }, [
        makeFormField(t("admin.fleet.device_code"), codeIn),
        makeFormField(t("admin.fleet.device_name"), nameIn),
        makeFormField(t("admin.fleet.sensor_type"), sensorIn),
        makeFormField(t("admin.fleet.sample_rate"), rateIn),
        makeFormField(t("admin.fleet.edge_node"), nodeSelect),
        makeFormField(t("admin.fleet.inventory"), invSelect)
      ]),
      errEl,
      UI.el("div", { className: "btn-group", style: { justifyContent: "flex-end" } }, [
        UI.el("button", { type: "button", className: "btn btn-outline", textContent: t("common.cancel"), onClick: UI.closeModal }),
        saveBtn
      ])
    ]);

    UI.openModal({ title: isEdit ? t("admin.fleet.device_edit") : t("admin.fleet.device_create"), body: form });
  }

  /* =========================================================================
   * TAB 5: AI MODELS & OTA DEPLOYMENT
   * ========================================================================= */
  async function loadModelsTab(container, force) {
    if (force || state.models.length === 0) renderLoading(container);
    var results = await Promise.allSettled([
      API.get("/api/v1/models?limit=100"),
      API.get("/api/v1/edge-nodes?limit=200")
    ]);
    if (results[0].status === "fulfilled") state.models = (results[0].value && results[0].value.objects) || [];
    if (results[1].status === "fulfilled") state.edgeNodes = (results[1].value && results[1].value.objects) || [];

    if (!state.selectedNodeInspect && state.edgeNodes.length > 0) {
      state.selectedNodeInspect = state.edgeNodes[0].node_code;
    }

    var err = results.find(function (r) { return r.status === "rejected"; });
    if (err) SHELL.setFeedback(err.reason && err.reason.message ? err.reason.message : t("error.generic"), "error");
    else SHELL.setFeedback("");

    renderModelsTab(container);
  }

  function renderModelsTab(container) {
    UI.clear(container);

    // Register verified model form
    var runIdIn = UI.el("input", {
      id: "reg-run-id",
      type: "text",
      className: "input",
      "aria-label": t("admin.models.run_id"),
      value: "mitbih-seed42-cnn12-atomic",
      required: true
    });
    var precIn = UI.el("select", { id: "reg-precision", className: "select", "aria-label": t("admin.models.precision") }, [
      UI.el("option", { value: "INT8", textContent: "INT8" }),
      UI.el("option", { value: "FP32", textContent: "FP32" })
    ]);
    var regBtn = UI.el("button", { type: "submit", className: "btn btn-primary btn-sm", textContent: t("admin.models.register_btn") });

    var registerCard = UI.el("div", { className: "card" }, [
      UI.el("div", { className: "card-header" }, [
        UI.el("h2", { className: "card-title", textContent: t("admin.models.register_title") })
      ]),
      UI.el("div", { className: "notice-banner warn", style: { marginBottom: "14px" } }, [
        UI.icon("alert-triangle", 16),
        UI.el("span", { textContent: t("admin.models.research_banner") })
      ]),
      UI.el("form", {
        className: "filter-bar",
        onSubmit: async function (e) {
          e.preventDefault();
          regBtn.disabled = true;
          try {
            await API.post("/api/v1/models/register", {
              run_id: runIdIn.value.trim(),
              precision: precIn.value
            });
            UI.toast(t("admin.models.registered_msg"), "ok");
            await loadModelsTab(container, true);
          } catch (err) {
            UI.toast(err.message || t("error.generic"), "error");
          } finally {
            regBtn.disabled = false;
          }
        }
      }, [runIdIn, precIn, regBtn])
    ]);

    // Models Table (null-safe!)
    var modelRows = state.models.map(function (m) {
      var provStatus = (m.provenance && m.provenance.status) ? m.provenance.status : "unverified";
      return [
        UI.el("span", { className: "mono", textContent: m.version }),
        m.precision || "--",
        statusBadge(provStatus, provStatus === "verified" ? "badge-ok" : "badge-neutral"),
        UI.el("span", { className: "mono", textContent: fmtPctRatio(m.accuracy) }),
        UI.el("span", { className: "mono", textContent: fmtNum(m.macro_f1, 4) }),
        UI.el("span", { className: "mono", textContent: fmtMs(m.avg_latency_ms) }),
        UI.el("span", { className: "mono", textContent: isFiniteNum(m.file_size_kb) ? Number(m.file_size_kb).toFixed(1) + " KB" : t("common.na") }),
        statusBadge(m.is_active ? "active" : "inactive", m.is_active ? "badge-ok" : "badge-neutral"),
        UI.el("div", { className: "btn-group" }, [
          UI.el("button", {
            type: "button",
            className: "btn btn-outline btn-sm",
            onClick: function () { openModelMetricsModal(m.id); }
          }, [UI.icon("eye", 14), UI.el("span", { textContent: t("admin.models.inspect") })]),
          UI.el("button", {
            type: "button",
            className: "btn btn-outline btn-sm",
            onClick: async function () {
              var ok = await UI.confirmDialog({
                title: t("admin.models.activate"),
                message: t("admin.models.activate_confirm", { version: m.version })
              });
              if (!ok) return;
              try {
                await API.post("/api/v1/models/" + encodeURIComponent(m.id) + "/activate", {});
                UI.toast(t("admin.models.activated_msg"), "ok");
                await loadModelsTab(container, true);
              } catch (err) {
                UI.toast(err.message || t("error.generic"), "error");
              }
            }
          }, [UI.icon("check-circle", 14), UI.el("span", { textContent: t("admin.models.activate") })]),
          UI.el("button", {
            type: "button",
            className: "btn btn-primary btn-sm",
            onClick: function () { openOtaDeployModal(m, container); }
          }, [UI.icon("upload", 14), UI.el("span", { textContent: t("admin.models.deploy_ota") })])
        ])
      ];
    });

    var modelsCard = UI.el("div", { className: "card" }, [
      UI.el("div", { className: "card-header" }, [
        UI.el("h2", { className: "card-title", textContent: t("admin.models.title") })
      ]),
      renderTable(
        [
          t("admin.models.version"),
          t("admin.models.precision"),
          t("admin.models.provenance"),
          t("admin.models.accuracy"),
          t("admin.models.macro_f1"),
          t("admin.models.latency"),
          t("admin.models.size_kb"),
          t("common.status"),
          t("common.actions")
        ],
        modelRows
      )
    ]);

    // Node Deployment Inspector Card
    var nodeSelect = UI.el("select", {
      className: "select",
      onChange: function (e) { state.selectedNodeInspect = e.target.value; }
    }, state.edgeNodes.map(function (n) {
      return UI.el("option", { value: n.node_code, selected: state.selectedNodeInspect === n.node_code, textContent: n.node_code + " (" + n.name + ")" });
    }));

    var deployOut = UI.el("div", { style: { marginTop: "12px" } });
    if (state.nodeDeployment) {
      deployOut.appendChild(renderNodeDeploymentSummary(state.nodeDeployment));
    }

    var inspectorCard = UI.el("div", { className: "card" }, [
      UI.el("div", { className: "card-header" }, [
        UI.el("h2", { className: "card-title", textContent: t("admin.models.inspector_title") })
      ]),
      UI.el("div", { className: "filter-bar" }, [
        nodeSelect,
        UI.el("button", {
          type: "button",
          className: "btn btn-outline btn-sm",
          onClick: async function () {
            if (!nodeSelect.value) return;
            try {
              var dep = await API.get("/api/v1/edge-nodes/" + encodeURIComponent(nodeSelect.value) + "/model-deployment");
              state.nodeDeployment = dep;
              UI.clear(deployOut);
              deployOut.appendChild(renderNodeDeploymentSummary(dep));
            } catch (err) {
              UI.toast(err.message || t("error.generic"), "error");
            }
          }
        }, [UI.icon("search", 14), UI.el("span", { textContent: t("admin.models.inspector_btn") })])
      ]),
      deployOut
    ]);

    // Admin AI Sandbox Preview Card


    container.appendChild(UI.el("div", { className: "form-stack" }, [registerCard, modelsCard, inspectorCard]));
  }

  function renderNodeDeploymentSummary(dep) {
    return UI.el("div", { className: "kv-list" }, [
      kvBlock("model_desired", dep.model_desired ? (dep.model_desired.version + " (" + dep.model_desired.state + ", gen " + dep.model_desired.generation + ")") : t("common.none")),
      kvBlock("model_reported", dep.model_reported ? (dep.model_reported.state + " / " + dep.model_reported.actual_version) : t("common.none")),
      kvBlock("model_actual", modelActualText(dep.model_actual)),
      kvBlock("model_previous", modelActualText(dep.model_previous)),
      kvBlock("model_last_observed_at", dep.model_last_observed_at ? I18N.fmtDateTime(dep.model_last_observed_at) : t("common.none"))
    ]);
  }

  async function openModelMetricsModal(modelId) {
    try {
      var m = await API.get("/api/v1/models/" + encodeURIComponent(modelId));
      var aamiLabels = ["N", "S", "V", "F", "Q"];
      var matrix = Array.isArray(m.confusion_matrix_json) ? m.confusion_matrix_json : null;
      var perClass = m.per_class_metrics_json && typeof m.per_class_metrics_json === "object" ? m.per_class_metrics_json : null;

      var parts = [
        UI.el("div", { className: "notice-banner warn" }, [
          UI.icon("alert-triangle", 16),
          UI.el("span", { textContent: t("admin.models.research_banner") })
        ]),
        UI.el("div", { className: "kv-list" }, [
          kvBlock(t("admin.models.version"), m.version),
          kvBlock(t("admin.models.precision"), m.precision),
          kvBlock(t("admin.models.accuracy"), fmtPctRatio(m.accuracy)),
          kvBlock(t("admin.models.macro_f1"), fmtNum(m.macro_f1, 4)),
          kvBlock(t("admin.models.weighted_f1"), fmtNum(m.weighted_f1, 4)),
          kvBlock(t("admin.models.trained_samples"), isFiniteNum(m.trained_samples) ? String(m.trained_samples) : t("common.na")),
          kvBlock(t("admin.models.latency"), fmtMs(m.avg_latency_ms)),
          kvBlock(t("admin.models.provenance"), (m.provenance && m.provenance.status) || t("common.unverified"))
        ])
      ];

      if (matrix && matrix.length === 5) {
        var cmRows = matrix.map(function (row, idx) {
          var cells = [UI.el("strong", { className: "mono", textContent: "True " + aamiLabels[idx] })];
          (Array.isArray(row) ? row : []).forEach(function (val) {
            cells.push(UI.el("span", { className: "mono", textContent: String(val) }));
          });
          return cells;
        });
        parts.push(UI.el("h3", { className: "card-title", style: { marginTop: "8px" }, textContent: t("admin.models.confusion_title") }));
        parts.push(renderTable(["Actual \\ Pred"].concat(aamiLabels.map(function (l) { return "Pred " + l; })), cmRows));
      }

      if (perClass) {
        var pcRows = aamiLabels.map(function (cls) {
          var item = perClass[cls] || {};
          return [
            UI.el("strong", { className: "mono", textContent: cls }),
            UI.el("span", { className: "mono", textContent: fmtNum(item.precision, 4) }),
            UI.el("span", { className: "mono", textContent: fmtNum(item.recall, 4) }),
            UI.el("span", { className: "mono", textContent: fmtNum(item.f1, 4) }),
            UI.el("span", { className: "mono", textContent: isFiniteNum(item.support) ? String(item.support) : t("common.na") })
          ];
        });
        parts.push(UI.el("h3", { className: "card-title", style: { marginTop: "8px" }, textContent: t("admin.models.per_class_title") }));
        parts.push(renderTable(["Class", "Precision", "Recall", "F1", "Support"], pcRows));
      }

      UI.openModal({
        title: m.version,
        size: "lg",
        body: UI.el("div", { className: "form-stack" }, parts)
      });
    } catch (err) {
      UI.toast(err.message || t("error.generic"), "error");
    }
  }

  function openOtaDeployModal(model, container) {
    var actionSelect = UI.el("select", { id: "m-ota-action", className: "select" }, [
      UI.el("option", { value: "deploy", textContent: t("admin.models.ota_deploy") }),
      UI.el("option", { value: "rollback", textContent: t("admin.models.ota_rollback") })
    ]);

    var checkboxes = state.edgeNodes.map(function (n) {
      var cb = UI.el("input", { type: "checkbox", value: n.node_code, checked: true });
      return {
        checkbox: cb,
        node: UI.el("label", { className: "btn-group", style: { padding: "4px 0" } }, [
          cb,
          UI.el("span", { className: "mono", textContent: n.node_code }),
          UI.el("span", { className: "muted text-sm", textContent: "— " + n.name })
        ])
      };
    });

    var errEl = UI.el("p", { className: "form-error hidden", role: "alert" });
    var sendBtn = UI.el("button", { type: "submit", className: "btn btn-primary", textContent: t("admin.models.deploy_ota") });

    var form = UI.el("form", {
      className: "form-stack",
      onSubmit: async function (e) {
        e.preventDefault();
        errEl.classList.add("hidden");
        var targets = checkboxes.filter(function (c) { return c.checkbox.checked; }).map(function (c) { return c.checkbox.value; });
        if (targets.length === 0) {
          errEl.textContent = t("admin.models.ota_no_targets");
          errEl.classList.remove("hidden");
          return;
        }
        sendBtn.disabled = true;
        try {
          await API.post("/api/v1/models/" + encodeURIComponent(model.id) + "/deploy", {
            node_codes: targets,
            action: actionSelect.value
          });
          UI.closeModal();
          UI.toast(t("admin.models.ota_sent_msg"), "ok");
          await loadModelsTab(container, true);
        } catch (err) {
          errEl.textContent = err.message || t("error.generic");
          errEl.classList.remove("hidden");
          sendBtn.disabled = false;
        }
      }
    }, [
      makeFormField(t("admin.models.ota_action"), actionSelect),
      UI.el("div", { className: "form-field" }, [
        UI.el("span", { className: "form-label", textContent: t("admin.models.ota_targets") }),
        UI.el("div", { className: "form-stack", style: { gap: "4px" } }, checkboxes.map(function (c) { return c.node; }))
      ]),
      errEl,
      UI.el("div", { className: "btn-group", style: { justifyContent: "flex-end" } }, [
        UI.el("button", { type: "button", className: "btn btn-outline", textContent: t("common.cancel"), onClick: UI.closeModal }),
        sendBtn
      ])
    ]);

    UI.openModal({ title: t("admin.models.ota_modal_title") + " · " + model.version, body: form });
  }


  /* =========================================================================
   * TAB 6: BENCHMARK EXPERIMENTS & AUDIT LOGS
   * ========================================================================= */
  async function loadBenchmarkTab(container, force) {
    stopPollTimer();
    if (force || (!state.benchmarkSummary && state.benchmarkRuns.length === 0)) renderLoading(container);
    var results = await Promise.allSettled([
      API.get("/api/v1/benchmark/summary"),
      API.get("/api/v1/benchmark/runs?limit=20"),
      API.get("/api/v1/audit-logs?limit=50")
    ]);
    if (results[0].status === "fulfilled") state.benchmarkSummary = results[0].value;
    if (results[1].status === "fulfilled") state.benchmarkRuns = (results[1].value && results[1].value.objects) || [];
    if (results[2].status === "fulfilled") state.auditLogs = (results[2].value && results[2].value.objects) || [];

    var err = results.find(function (r) { return r.status === "rejected"; });
    if (err) SHELL.setFeedback(err.reason && err.reason.message ? err.reason.message : t("error.generic"), "error");
    else SHELL.setFeedback("");

    renderBenchmarkTab(container);
    scheduleBenchmarkPolling(container);
  }

  function scheduleBenchmarkPolling(container) {
    stopPollTimer();
    if (SHELL.getActiveTab() !== "research" || !container.isConnected) return;
    var hasPending = state.benchmarkRuns.some(function (r) {
      return r.status === "queued" || r.status === "running";
    });
    if (!hasPending) return;
    state.pollTimer = setTimeout(async function () {
      if (SHELL.getActiveTab() !== "research" || !container.isConnected) return;
      try {
        var res = await API.get("/api/v1/benchmark/runs?limit=20");
        state.benchmarkRuns = (res && res.objects) || [];
        renderBenchmarkTab(container);
        scheduleBenchmarkPolling(container);
      } catch (_) {}
    }, 3000);
  }

  function renderBenchmarkTab(container) {
    UI.clear(container);

    // 1. Runtime Telemetry Summary Card
    var sum = state.benchmarkSummary || {};
    var sumModes = sum.modes || {};
    var modeRows = Object.keys(sumModes).map(function (m) {
      var row = sumModes[m] || {};
      return [
        statusBadge(m),
        String(row.windows || 0),
        String(row.total_beats || 0),
        String(row.abnormal_beats || 0),
        fmtBytes(row.raw_bytes),
        fmtBytes(row.cloud_bytes),
        fmtPct(row.bandwidth_saved_pct),
        fmtMs(row.avg_inference_ms),
        fmtMs(row.avg_end_to_end_ms),
        fmtMs(row.p95_end_to_end_ms)
      ];
    });

    var telemetryCard = UI.el("div", { className: "card" }, [
      UI.el("div", { className: "card-header" }, [
        UI.el("h2", { className: "card-title", textContent: t("admin.bench.telemetry_title") }),
        UI.el("button", {
          type: "button",
          className: "btn btn-outline btn-sm",
          onClick: async function () {
            try {
              await API.downloadBlob("/api/v1/benchmark/export", "runtime_telemetry.csv", "text/csv");
            } catch (err) {
              UI.toast(err.message || t("error.generic"), "error");
            }
          }
        }, [UI.icon("download", 14), UI.el("span", { textContent: t("common.export_csv") })])
      ]),
      UI.el("div", { className: "notice-banner warn", style: { marginBottom: "12px" } }, [
        UI.icon("alert-triangle", 16),
        UI.el("span", { textContent: (sum.evidence_class || "runtime_telemetry_not_controlled_experiment") + " — " + t("admin.bench.telemetry_notice") })
      ]),
      renderTable(
        ["Mode", "Windows", "Total beats", "Abnormal", "Raw bytes", "Cloud bytes", "Saved %", "Avg inf", "Avg E2E", "P95 E2E"],
        modeRows
      )
    ]);

    // 2. Controlled Benchmark Runner Card
    var runnerCard = buildBenchmarkRunnerCard(container);

    // 3. Benchmark Runs Table
    var hasPending = state.benchmarkRuns.some(function (r) { return r.status === "queued" || r.status === "running"; });
    var runRows = state.benchmarkRuns.map(function (r) {
      var cfg = r.config || {};
      return [
        UI.el("span", { className: "mono text-xs", textContent: r.run_id }),
        statusBadge(r.status),
        UI.el("span", {
          className: "mono text-xs",
          textContent: [cfg.source, cfg.scenario, cfg.precision, "w=" + cfg.windows, "rep=" + cfg.repetitions, "dev=" + cfg.devices].join(" · ")
        }),
        r.error_code || t("common.none"),
        UI.el("div", { className: "btn-group" }, [
          UI.el("button", {
            type: "button",
            className: "btn btn-outline btn-sm",
            onClick: function () { openBenchmarkResultModal(r.run_id); }
          }, [UI.icon("eye", 14), UI.el("span", { textContent: t("admin.bench.inspect_result") })]),
          UI.el("button", {
            type: "button",
            className: "btn btn-outline btn-sm",
            disabled: r.status !== "completed" && r.status !== "failed",
            onClick: async function () {
              try {
                await API.downloadBlob(
                  "/api/v1/benchmark/runs/" + encodeURIComponent(r.run_id) + "/export",
                  "benchmark_" + r.run_id + ".csv",
                  "text/csv"
                );
              } catch (err) {
                UI.toast(err.message || t("error.generic"), "error");
              }
            }
          }, [UI.icon("download", 14), UI.el("span", { textContent: t("common.export_csv") })])
        ])
      ];
    });

    var runsCard = UI.el("div", { className: "card" }, [
      UI.el("div", { className: "card-header" }, [
        UI.el("h2", { className: "card-title", textContent: t("admin.bench.runs_title") }),
        hasPending ? UI.el("span", { className: "badge badge-warn", textContent: t("admin.bench.polling_note") }) : null
      ]),
      renderTable(["Run ID", t("common.status"), "Config", "Error code", t("common.actions")], runRows)
    ]);

    // 4. Audit Logs Card
    var auditRows = state.auditLogs.map(function (a) {
      return [
        I18N.fmtDateTime(a.created_at),
        UI.el("span", { className: "mono", textContent: (a.actor_username || "--") + " (" + (a.actor_role || "--") + ")" }),
        UI.el("span", { className: "mono text-xs", textContent: a.action }),
        UI.el("span", { className: "mono text-xs", textContent: (a.resource_type || "--") + (a.resource_id ? ":" + a.resource_id : "") }),
        a.detail || t("common.none"),
        UI.el("span", { className: "mono text-xs", textContent: a.metadata_json ? JSON.stringify(a.metadata_json) : "--" })
      ];
    });

    var auditCard = UI.el("div", { className: "card" }, [
      UI.el("div", { className: "card-header" }, [
        UI.el("h2", { className: "card-title", textContent: t("admin.bench.audit_title") })
      ]),
      UI.el("div", { className: "notice-banner", style: { marginBottom: "12px" } }, [
        UI.icon("shield-check", 16),
        UI.el("span", { textContent: t("admin.bench.audit_notice") })
      ]),
      renderTable(["Timestamp", "Actor", "Action", "Resource", "Detail", "Metadata"], auditRows)
    ]);

    container.appendChild(UI.el("div", { className: "form-stack" }, [telemetryCard, runnerCard, runsCard, UI.el("details", { className: "card" }, [UI.el("summary", { textContent: t("admin.bench.audit_title") }), auditCard])]));
  }

  function buildBenchmarkRunnerCard(container) {
    var windowsIn = UI.el("input", { id: "b-windows", type: "number", className: "input", value: "5", min: "1", max: "120", step: "1" });
    var repsIn = UI.el("input", { id: "b-reps", type: "number", className: "input", value: "5", min: "1", max: "10", step: "1" });
    var devicesIn = UI.el("input", { id: "b-devices", type: "number", className: "input", value: "1", min: "1", max: "10", step: "1" });
    var warmupIn = UI.el("input", { id: "b-warmup", type: "number", className: "input", value: "1", min: "1", max: "3", step: "1" });
    var seedIn = UI.el("input", { id: "b-seed", type: "number", className: "input", value: "42", min: "0", step: "1" });
    var sourceIn = UI.el("select", { id: "b-source", className: "select" }, [
      UI.el("option", { value: "synthetic", textContent: "synthetic" }),
      UI.el("option", { value: "mitbih", textContent: "mitbih" })
    ]);
    var recordIn = UI.el("input", { id: "b-record", type: "text", className: "input", value: "101" });
    var scenarioIn = UI.el("select", { id: "b-scenario", className: "select" }, [
      "clean", "noise", "lead_off", "tachycardia"
    ].map(function (sc) { return UI.el("option", { value: sc, textContent: sc }); }));
    var precIn = UI.el("select", { id: "b-precision", className: "select" }, [
      UI.el("option", { value: "INT8", textContent: "INT8" }),
      UI.el("option", { value: "FP32", textContent: "FP32" })
    ]);
    var protocolIn = UI.el("select", { id: "b-protocol", className: "select" }, [
      UI.el("option", { value: "offline_replay_compute_only", textContent: "offline_replay_compute_only" }),
      UI.el("option", { value: "realtime_acquisition", textContent: "realtime_acquisition" })
    ]);
    var rttIn = UI.el("input", { id: "b-rtt", type: "number", className: "input", value: "0", min: "0", max: "500", step: "1" });
    var outageIn = UI.el("input", { id: "b-outage", type: "number", className: "input", value: "0", min: "0", max: "120", step: "1" });
    var previewIn = UI.el("input", { id: "b-preview", type: "checkbox", checked: true });
    var sqiGateIn = UI.el("input", { id: "b-sqi", type: "checkbox", checked: true });
    var smokeIn = UI.el("input", { id: "b-smoke", type: "checkbox", checked: false });

    var errEl = UI.el("p", { className: "form-error hidden", role: "alert" });
    var runBtn = UI.el("button", { type: "submit", className: "btn btn-primary", textContent: t("admin.bench.run_btn") });

    var form = UI.el("form", {
      className: "form-stack",
      onSubmit: async function (e) {
        e.preventDefault();
        errEl.classList.add("hidden");
        var windows = API.toInt(windowsIn.value);
        var repetitions = API.toInt(repsIn.value);
        var devices = API.toInt(devicesIn.value);
        var warmupWindows = API.toInt(warmupIn.value);
        var seed = API.toInt(seedIn.value);
        var rtt = API.toFloat(rttIn.value);
        var outage = API.toFloat(outageIn.value);
        if (
          windows === null || repetitions === null || devices === null ||
          warmupWindows === null || seed === null || rtt === null || outage === null
        ) {
          errEl.textContent = t("error.validation");
          errEl.classList.remove("hidden");
          return;
        }
        var payload = {
          windows: windows,
          repetitions: repetitions,
          devices: devices,
          warmup_windows: warmupWindows,
          seed: seed,
          source: sourceIn.value,
          record: recordIn.value.trim() || "101",
          scenario: scenarioIn.value,
          precision: precIn.value,
          protocol: protocolIn.value,
          simulated_wan_rtt_ms: rtt,
          outage_seconds: outage,
          preview: API.toBool(previewIn.checked),
          sqi_gate: API.toBool(sqiGateIn.checked),
          smoke: API.toBool(smokeIn.checked)
        };
        runBtn.disabled = true;
        try {
          await API.post("/api/v1/benchmark/run", payload);
          UI.toast(t("admin.bench.run_started_msg"), "ok");
          await loadBenchmarkTab(container, true);
        } catch (err) {
          errEl.textContent = err.message || t("error.generic");
          errEl.classList.remove("hidden");
        } finally {
          runBtn.disabled = false;
        }
      }
    }, [
      UI.el("div", { className: "form-grid-3" }, [
        makeFormField("windows (1–120)", windowsIn),
        makeFormField("repetitions (1–10)", repsIn),
        makeFormField("devices (1–10)", devicesIn),
        makeFormField("warmup_windows (1–3)", warmupIn),
        makeFormField("seed", seedIn),
        makeFormField("source", sourceIn),
        makeFormField("record (MIT-BIH)", recordIn),
        makeFormField("scenario", scenarioIn),
        makeFormField("precision", precIn),
        makeFormField("protocol", protocolIn),
        makeFormField("simulated_wan_rtt_ms", rttIn),
        makeFormField("outage_seconds", outageIn)
      ]),
      UI.el("div", { className: "btn-group" }, [
        UI.el("label", { className: "btn-group", htmlFor: "b-preview" }, [previewIn, UI.el("span", { className: "text-sm", textContent: "preview" })]),
        UI.el("label", { className: "btn-group", htmlFor: "b-sqi" }, [sqiGateIn, UI.el("span", { className: "text-sm", textContent: "sqi_gate" })]),
        UI.el("label", { className: "btn-group", htmlFor: "b-smoke" }, [smokeIn, UI.el("span", { className: "text-sm", textContent: "smoke" })])
      ]),
      errEl,
      UI.el("div", { className: "btn-group" }, runBtn)
    ]);

    return UI.el("div", { className: "card" }, [
      UI.el("div", { className: "card-header" }, [
        UI.el("h2", { className: "card-title", textContent: t("admin.bench.runner_title") })
      ]),
      form
    ]);
  }

  async function openBenchmarkResultModal(runId) {
    try {
      var data = await API.get("/api/v1/benchmark/runs/" + encodeURIComponent(runId));
      var res = data.result || {};
      var modes = res.modes || {};

      var blocks = [
        UI.el("div", { className: "kv-list" }, [
          kvBlock("run_id", data.run_id),
          kvBlock("status", data.status),
          kvBlock("evidence_class", res.evidence_class || t("common.na")),
          kvBlock("savings_pct", fmtPct(res.savings_pct)),
          kvBlock("measured_savings_pct", fmtPct(res.measured_savings_pct)),
          kvBlock("error_code", data.error_code || t("common.none"))
        ])
      ];

      var modeRows = Object.keys(modes).map(function (m) {
        var mr = modes[m] || {};
        return [
          statusBadge(m),
          String(mr.repetitions || 0),
          mr.http_body_bytes ? fmtBytes(mr.http_body_bytes.mean) : t("common.na"),
          mr.preprocessing_ms ? fmtMs(mr.preprocessing_ms.mean) : t("common.na"),
          mr.elapsed_ms ? fmtMs(mr.elapsed_ms.mean) : t("common.na"),
          String(mr.cloud_committed || 0),
          String(mr.failed_trials || 0)
        ];
      });
      if (modeRows.length > 0) {
        blocks.push(renderTable(["Mode", "Reps", "Mean body bytes", "Mean preproc", "Mean elapsed", "Committed", "Failed"], modeRows));
      }

      if (Array.isArray(res.limits) && res.limits.length > 0) {
        blocks.push(
          UI.el("div", { className: "notice-banner warn" }, [
            UI.icon("info", 16),
            UI.el("ul", { style: { margin: "0", paddingLeft: "18px" } }, res.limits.map(function (lim) {
              return UI.el("li", { textContent: String(lim) });
            }))
          ])
        );
      }

      UI.openModal({
        title: "Benchmark · " + runId,
        size: "lg",
        body: UI.el("div", { className: "form-stack" }, blocks)
      });
    } catch (err) {
      UI.toast(err.message || t("error.generic"), "error");
    }
  }

  /* =========================================================================
   * TAB 7: NOTIFICATIONS, CHATBOT & SECURITY
   * ========================================================================= */


  /* =========================================================================
   * SHELL BOOTSTRAP & EVENT WIRING
   * ========================================================================= */

  window.ECG_TECH = {
    init: function (user) { state.currentUser = user; },
    stop: stopPollTimer,
    fleet: loadFleetTab,
    ops: loadOpsTab,
    models: loadModelsTab,
    benchmark: loadBenchmarkTab
  };
})();
