(function () {
  "use strict";

  var LANDING_I18N = {
    vi: {

      "arch.eyebrow": "Kiến trúc phân tán & tính xác thực dữ liệu",
      "arch.title": "Kiến trúc 3 tầng: Wearable, Edge Node và Cloud",
      "arch.lead": "Tách biệt thu thập tín hiệu 360 Hz, tiền xử lý và suy luận ONNX tại nút biên kèm bộ đệm SQLite bền vững, đồng bộ về Cloud API có phân quyền RBAC.",
      "arch.diagram_title": "Sơ đồ luồng dữ liệu 3 tầng",
      "arch.diagram_lead": "Mỗi tầng chịu trách nhiệm rõ ràng để giảm tải đường truyền WAN và giữ nguyên thông tin sự kiện khi kết nối gián đoạn.",
      "arch.t1_title": "Nguồn ECG tổng hợp / MIT-BIH",
      "arch.t1_desc": "Demo nhận mẫu ECG 360 Hz từ simulator hoặc MIT-BIH hồi cứu. Tích hợp AD8232 là hướng phần cứng chưa được kiểm chứng trên người.",
      "arch.t1_s1": "Tốc độ lấy mẫu 360 Hz, đơn vị mV",
      "arch.t1_s2": "Phân biệt nguồn synthetic và mitbih",
      "arch.t1_s3": "Gửi gói qua Redis Streams / MQTT",
      "arch.t2_title": "Xử lý biên Python, ONNX & SQLite Outbox",
      "arch.t2_desc": "Lọc Bandpass 0.5–40 Hz + Notch 50 Hz, tính chỉ số chất lượng SQI, phát hiện đỉnh R, suy luận 1D-CNN ONNX và lưu đệm SQLite khi mất WAN.",
      "arch.t2_s1": "SQI Gate chặn cảnh báo giả do nhiễu chuyển động",
      "arch.t2_s2": "Chuyển chế độ Edge / Cloud-only & OTA model",
      "arch.t2_s3": "Store-and-forward tự đồng bộ khi có mạng",
      "arch.t3_title": "FastAPI, PostgreSQL 16, Redis & WebSocket",
      "arch.t3_desc": "Cloud lưu ECG, cảnh báo và phiên đo; xác thực, phân quyền theo người đeo và cập nhật giám sát qua WebSocket.",
      "arch.t3_s1": "Quyền trên từng người đeo và phiên ECG",
      "arch.t3_s2": "Đoạn sóng lưu chuẩn .f32 kèm báo cáo PDF/CSV",
      "arch.t3_s3": "Audit không tiết lộ tín hiệu hay dữ liệu riêng tư",
      "arch.matrix_title": "Ma trận trạng thái tín hiệu & tính trung thực dữ liệu",
      "arch.matrix_lead": "Hệ thống không hiển thị số liệu giả khi thiếu phiên đo. API triage trả về chính xác 6 trạng thái để người vận hành nhận biết độ tin cậy.",
      "arch.col_state": "Mã trạng thái",
      "arch.col_badge": "Hiển thị",
      "arch.col_meaning": "Ý nghĩa kỹ thuật",
      "arch.col_action": "Hành vi giao diện",
      "arch.m_avail_desc": "Phiên đo đang hoạt động và có mẫu trong cửa sổ tươi 30 giây.",
      "arch.m_avail_act": "Hiển thị BPM, SQI, nhãn nhịp và đồ thị trực tiếp.",
      "arch.m_stale_desc": "Mẫu cuối vượt ngưỡng tươi 30 giây (đứt kết nối hoặc chờ đồng bộ).",
      "arch.m_stale_act": "Đánh dấu cảnh báo độ trễ, giữ timestamp gốc occurred_at.",
      "arch.m_poor_desc": "SQI thấp hoặc tuột điện cực (lead-off), nhiễu vượt ngưỡng phân tích.",
      "arch.m_poor_act": "Cảnh báo kiểm tra điện cực, không suy diễn bệnh lý sai.",
      "arch.m_nosess_desc": "Người bệnh chưa được gắn thiết bị wearable hoặc phiên đã dừng.",
      "arch.m_nosess_act": "Hiển thị trạng thái chờ cấp phát thiết bị từ người giám sát.",
      "arch.m_nodata_desc": "Chưa có bản ghi cảnh báo hoặc metric nào.",
      "arch.m_nodata_act": "Hiển thị \"--\" thay cho số liệu rỗng, không tự điền giá trị mặc định.",
      "arch.m_skew_desc": "Mốc thời gian thiết bị (occurred_at) lệch bất thường so với máy chủ (received_at).",
      "arch.m_skew_act": "Gắn cờ sai lệch thời gian để đối soát đồng bộ NTP ở Edge Node.",
      "arch.guide_title": "Hướng dẫn sử dụng theo 3 bước",
      "arch.guide_lead": "Liên kết người đeo với thiết bị và phiên đo, theo dõi xử lý tại Edge và xác nhận cảnh báo.",
      "arch.g1_title": "Đăng nhập cổng điều khiển",
      "arch.g1_desc": "Đăng nhập admin demo có grant monitor trên hồ sơ synthetic.",
      "arch.g2_title": "Gắn thiết bị & mở phiên đo",
      "arch.g2_desc": "Quản trị cấp quyền monitor cho tài khoản giám sát trên người đeo. Sau đó mở Thiết bị & phiên đo, chọn người đeo và thiết bị còn trống để mở phiên ECG.",
      "arch.g3_title": "Kiểm tra ECG & xác nhận cảnh báo",
      "arch.g3_desc": "Đối chiếu nguồn dữ liệu, SQI, thời điểm lấy mẫu và đoạn ECG; ACK/Resolve cảnh báo, kiểm tra đồng bộ khi mất/kết nối lại mạng.",
      "arch.faq_title": "Câu hỏi thường gặp về kỹ thuật",
      "arch.faq1_q": "Khi mất Internet ở nút biên, cảnh báo ECG có bị mất không?",
      "arch.faq1_a": "Edge tiếp tục xử lý và đệm trong giới hạn lưu trữ khi mất uplink. Khi nối lại, gửi dữ liệu giữ thời gian gốc. Hỏng đĩa hoặc vượt retention vẫn có thể mất dữ liệu.",
      "arch.faq2_q": "Admin có tự đọc mọi ECG không?",
      "arch.faq2_a": "Không. Đọc ECG, xử lý cảnh báo và thay ngưỡng yêu cầu grant monitor trên đúng hồ sơ.",
      "arch.faq3_q": "Mô hình 1D-CNN MIT-BIH trên hệ thống có phải công cụ chẩn đoán y tế?",
      "arch.faq3_a": "Không. Mô hình phục vụ nghiên cứu học thuật (research_only), không phải thiết bị y tế được chứng nhận và luôn yêu cầu bác sĩ đánh giá trực tiếp.",

      "res.eyebrow": "Học thuật & minh bạch mô hình",
      "res.title": "Nghiên cứu MIT-BIH, Benchmark Edge-Cloud & Mô phỏng sóng",
      "res.lead": "Trình bày trung thực phương pháp chia 48 bản ghi / 47 bệnh nhân MIT-BIH, hạn chế mất cân bằng lớp của 1D-CNN (research_only) và số liệu tiết kiệm băng thông có kiểm soát.",
      "res.disclaimer": "Lưu ý minh bạch: Mô hình 1D-CNN ONNX gắn nhãn research_only, không phải thiết bị y tế được chứng nhận. Độ chính xác tổng thể (~95.8%) bị chi phối bởi lớp đa số N trong khi recall các lớp thiểu số S/F/Q bằng 0.",
      "res.kpi_split": "Chia tập dữ liệu",
      "res.kpi_split_sub": "48 bản ghi · 47 bệnh nhân (gộp 201/202)",
      "res.kpi_classes": "Chuẩn lớp AAMI",
      "res.kpi_classes_sub": "5 nhóm nhịp tim chuẩn AAMI EC57",
      "res.kpi_acc": "Accuracy / Macro-F1",
      "res.kpi_acc_sub": "Recall S/F/Q = 0 trên tập kiểm thử",
      "res.kpi_bw": "Giảm HTTP body (Baseline)",
      "res.kpi_bw_sub": "17 cấu hình / 170 lượt chạy có kiểm soát",
      "res.model_table_title": "Đối chiếu 1D-CNN FP32 vs INT8 (research_only)",
      "res.col_variant": "Biến thể ONNX",
      "res.col_status": "Trạng thái sử dụng",
      "res.col_acc": "Accuracy",
      "res.col_macro": "Macro-F1",
      "res.col_minority": "Recall S / F / Q",
      "res.col_mem": "Đặc tính bộ nhớ & suy luận",
      "res.fp32_mem": "session.run < 1 ms (cửa sổ 3 s); mức tham chiếu VmHWM chuẩn",
      "res.int8_mem": "session.run < 1 ms (cửa sổ 3 s); VmHWM tăng nhẹ +0.8–1.1% so với FP32",
      "res.bench_title": "Kết quả benchmark Edge vs Cloud có kiểm soát",
      "res.bench_lead": "Tổng hợp từ 17 cấu hình / 170 lượt chạy mô phỏng độ trễ WAN và gián đoạn mạng, tách biệt với dữ liệu telemetry sản xuất.",
      "res.b1_title": "Baseline Smart Offload",
      "res.b1_desc": "Giảm 97.063% dung lượng HTTP body gửi lên Cloud so với đẩy thô toàn bộ cửa sổ 360 Hz liên tục.",
      "res.b2_title": "Chế độ Preview trực quan",
      "res.b2_desc": "Vẫn tiết kiệm 61.239% băng thông HTTP ngay cả khi bật khung xem trước sóng phục vụ màn hình theo dõi.",
      "res.b3_title": "Snapshot & Retry ngoại tuyến",
      "res.b3_desc": "Khi kèm chụp ảnh sóng cảnh báo và cơ chế thử lại qua SQLite Outbox sau đứt mạng, mức tiết kiệm đạt 58.568%.",
      "res.viz_title": "Trình mô phỏng mẫu sóng ECG (xử lý hoàn toàn tại trình duyệt)",
      "res.viz_lead": "Chọn 1 trong 4 kịch bản mẫu để quan sát hình thái P-QRS-T, vị trí đỉnh R và chỉ số SQI trên lưới 25 mm/s mà không cần gọi API nội bộ.",
      "res.preset_normal": "Nhịp xoang bình thường (Normal)",
      "res.preset_pvc": "Ngoại tâm thu thất (PVC)",
      "res.preset_tachy": "Nhịp nhanh xoang (Tachycardia)",
      "res.preset_leadoff": "Tuột điện cực / nhiễu (Lead-off)",
      "res.read_pattern": "Kịch bản đang chọn",
      "res.read_bpm": "Nhịp tim ước tính",
      "res.read_sqi": "Chỉ số SQI",
      "res.read_gate": "Quyết định SQI Gate",
      "res.gate_pass": "Đạt (Pass)",
      "res.gate_block": "Chặn cảnh báo (Poor SQI)",
      "res.note_normal": "Nhịp xoang đều ~72 BPM, khoảng RR ổn định, sóng P-QRS-T rõ nét và SQI cao.",
      "res.note_pvc": "Xuất hiện nhịp đến sớm với phức bộ QRS giãn rộng và khoảng nghỉ bù đặc trưng của ngoại tâm thu thất (V).",
      "res.note_tachy": "Tần số nhịp nhanh ~138 BPM với khoảng RR rút ngắn liên tục vượt ngưỡng trên mặc định.",
      "res.note_leadoff": "Đường đẳng điện suy giảm kèm nhiễu tần số cao do tuột điện cực; SQI Gate đánh dấu poor_signal để tránh báo giả."
    },
    en: {

      "arch.eyebrow": "Distributed architecture & data truthfulness",
      "arch.title": "3-tier architecture: Wearable, Edge Node and Cloud",
      "arch.lead": "Clean separation between 360 Hz capture, Edge ONNX inference with SQLite store-and-forward, and role-scoped Cloud APIs.",
      "arch.diagram_title": "3-tier dataflow diagram",
      "arch.diagram_lead": "Each tier has bounded responsibilities to cut WAN bandwidth and preserve events across network interruptions.",
      "arch.t1_title": "Synthetic ECG / MIT-BIH source",
      "arch.t1_desc": "Demo receives 360 Hz ECG from simulator or retrospective MIT-BIH. Physical AD8232 integration has not been validated on people.",
      "arch.t1_s1": "360 Hz sampling rate in mV",
      "arch.t1_s2": "Distinguishes synthetic vs mitbih provenance",
      "arch.t1_s3": "Publishes frames over Redis Streams / MQTT",
      "arch.t2_title": "Edge Python pipeline, ONNX & SQLite Outbox",
      "arch.t2_desc": "Applies 0.5–40 Hz bandpass + 50 Hz notch filters, computes SQI, locates R-peaks, runs 1D-CNN ONNX and buffers in SQLite when offline.",
      "arch.t2_s1": "SQI gate blocks motion-artifact false alarms",
      "arch.t2_s2": "Supports Edge / Cloud-only toggle & OTA updates",
      "arch.t2_s3": "Store-and-forward auto-syncs upon reconnect",
      "arch.t3_title": "FastAPI, PostgreSQL 16, Redis & WebSocket",
      "arch.t3_desc": "Cloud stores ECG, alerts and sessions; authenticates users, scopes wearer access and updates monitoring through WebSocket.",
      "arch.t3_s1": "Scope enforced per wearer and ECG session",
      "arch.t3_s2": "Binary .f32 waveform storage + PDF/CSV reports",
      "arch.t3_s3": "Audit without signal or private-data disclosure",
      "arch.matrix_title": "Data freshness & truthfulness matrix",
      "arch.matrix_lead": "The portal never fabricates readings without an active session. Triage returns 6 explicit states indicating signal trustworthiness.",
      "arch.col_state": "State key",
      "arch.col_badge": "Badge",
      "arch.col_meaning": "Technical meaning",
      "arch.col_action": "UI behavior",
      "arch.m_avail_desc": "Active session with telemetry received inside the 30-second freshness window.",
      "arch.m_avail_act": "Displays live BPM, SQI, beat classification and waveform.",
      "arch.m_stale_desc": "Latest sample is older than 30 seconds (disconnect or pending sync).",
      "arch.m_stale_act": "Flags delayed status while preserving original occurred_at timestamp.",
      "arch.m_poor_desc": "Low SQI score or lead-off electrode fault exceeds noise threshold.",
      "arch.m_poor_act": "Prompts electrode check and withholds unreliable clinical claims.",
      "arch.m_nosess_desc": "No wearable is currently assigned or monitoring session is stopped.",
      "arch.m_nosess_act": "Displays awaiting monitor device assignment state.",
      "arch.m_nodata_desc": "No alerts or telemetry metrics recorded yet.",
      "arch.m_nodata_act": "Renders \"--\" placeholders with zero fabricated defaults.",
      "arch.m_skew_desc": "Device occurred_at diverges abnormally from server received_at.",
      "arch.m_skew_act": "Flags clock skew for Edge Node NTP synchronization review.",
      "arch.guide_title": "3-step onboarding guide",
      "arch.guide_lead": "Link wearer, device and session, observe edge processing and acknowledge alerts.",
      "arch.g1_title": "Sign in to ECG console",
      "arch.g1_desc": "Sign in as demo admin with explicit monitor grants on synthetic profiles.",
      "arch.g2_title": "Assign device & start session",
      "arch.g2_desc": "Administrator grants monitor access to the monitor for the wearer. Then open Devices & sessions and select that wearer and an available device to start an ECG session.",
      "arch.g3_title": "Inspect ECG & acknowledge alerts",
      "arch.g3_desc": "Inspect source, SQI, sample time and ECG segments; acknowledge/resolve alerts and inspect synchronization across disconnections.",
      "arch.faq_title": "Technical FAQ",
      "arch.faq1_q": "Are ECG alerts lost if the Edge Node loses Internet connectivity?",
      "arch.faq1_a": "Edge keeps processing and buffering within storage limits during uplink loss. Recovery preserves original times. Disk failure or retention overflow can still lose data.",
      "arch.faq2_q": "Can admin read every ECG automatically?",
      "arch.faq2_a": "No. ECG reads, alert actions and threshold changes require monitor grants on the relevant profile.",
      "arch.faq3_q": "Is the MIT-BIH 1D-CNN model certified for clinical diagnosis?",
      "arch.faq3_a": "No. The model is marked research_only for academic evaluation, is not a certified medical device, and always requires physician review.",

      "res.eyebrow": "Academic research & model transparency",
      "res.title": "MIT-BIH split, Edge-Cloud benchmark & signal presets",
      "res.lead": "Transparent reporting of the 48-record / 47-patient MIT-BIH split, 1D-CNN class-imbalance limits (research_only) and controlled bandwidth savings.",
      "res.disclaimer": "Transparency notice: The 1D-CNN ONNX models are labeled research_only and are not certified medical devices. Overall accuracy (~95.8%) is dominated by majority class N while minority S/F/Q recall is 0.",
      "res.kpi_split": "Dataset split",
      "res.kpi_split_sub": "48 records · 47 patients (201/202 grouped)",
      "res.kpi_classes": "AAMI classes",
      "res.kpi_classes_sub": "5 AAMI EC57 heartbeat classes",
      "res.kpi_acc": "Accuracy / Macro-F1",
      "res.kpi_acc_sub": "S/F/Q recall = 0 on test split",
      "res.kpi_bw": "Baseline HTTP body reduction",
      "res.kpi_bw_sub": "17 configs / 170 controlled trials",
      "res.model_table_title": "1D-CNN FP32 vs INT8 comparison (research_only)",
      "res.col_variant": "ONNX variant",
      "res.col_status": "Status",
      "res.col_acc": "Accuracy",
      "res.col_macro": "Macro-F1",
      "res.col_minority": "S / F / Q recall",
      "res.col_mem": "Memory & inference notes",
      "res.fp32_mem": "session.run < 1 ms (3 s window); baseline VmHWM reference",
      "res.int8_mem": "session.run < 1 ms (3 s window); VmHWM +0.8–1.1% vs FP32",
      "res.bench_title": "Controlled Edge vs Cloud benchmark findings",
      "res.bench_lead": "Aggregated across 17 configurations / 170 trials simulating WAN latency and outages, kept separate from runtime telemetry.",
      "res.b1_title": "Baseline Smart Offload",
      "res.b1_desc": "97.063% HTTP body reduction compared to continuously streaming raw 360 Hz windows to the Cloud.",
      "res.b2_title": "Visual Preview mode",
      "res.b2_desc": "Retains 61.239% HTTP bandwidth reduction even when live waveform previews are enabled.",
      "res.b3_title": "Snapshot & offline retry",
      "res.b3_desc": "Achieves 58.568% HTTP body reduction while including alert waveform snapshots and SQLite retry recovery.",
      "res.viz_title": "Interactive client-side ECG waveform preset visualizer",
      "res.viz_lead": "Inspect 4 waveform scenarios (P-QRS-T morphology, R-peaks and SQI) on a calibrated 25 mm/s grid without calling private APIs.",
      "res.preset_normal": "Normal sinus rhythm (Normal)",
      "res.preset_pvc": "Premature ventricular contraction (PVC)",
      "res.preset_tachy": "Sinus tachycardia (Tachycardia)",
      "res.preset_leadoff": "Electrode disconnect / noise (Lead-off)",
      "res.read_pattern": "Active preset",
      "res.read_bpm": "Estimated heart rate",
      "res.read_sqi": "SQI score",
      "res.read_gate": "SQI gate decision",
      "res.gate_pass": "Pass",
      "res.gate_block": "Suppressed (Poor SQI)",
      "res.note_normal": "Regular sinus rhythm (~72 BPM), steady RR intervals, clear P-QRS-T morphology and high SQI.",
      "res.note_pvc": "Early ectopic beat with wide, distorted QRS complex and compensatory pause characteristic of PVC (V).",
      "res.note_tachy": "Elevated heart rate (~138 BPM) with shortened RR intervals exceeding default high-BPM thresholds.",
      "res.note_leadoff": "Flat baseline mixed with high-frequency electrode artifact; SQI gate marks poor_signal to suppress false alerts."
    }
  };

  if (window.ECG_I18N) {
    window.ECG_I18N.extend(LANDING_I18N);
  }

  function t(key, vars) {
    return window.ECG_I18N ? window.ECG_I18N.t(key, vars) : key;
  }

  function hydrateIcons(root) {
    var UI = window.ECG_UI;
    if (!UI || !UI.icon) return;
    (root || document).querySelectorAll("[data-icon]").forEach(function (slot) {
      if (slot.childNodes.length > 0) return;
      var name = slot.getAttribute("data-icon");
      var size = parseInt(slot.getAttribute("data-icon-size") || "18", 10) || 18;
      slot.appendChild(UI.icon(name, size));
    });
  }

  /* ─────────────────────────────────────────────
     RESEARCH PAGE (/research): CLIENT-SIDE PRESET LAB
  ───────────────────────────────────────────── */
  var activeResearchPreset = "normal";

  function buildPresetSignal(preset) {
    var sr = 360;
    var n = 720; // 2.0 s window for crisp morphology display
    var samples = [];
    var rPeaks = [];

    if (preset === "normal") {
      var periodN = 300; // 72 BPM at 360 Hz
      for (var i = 0; i < n; i++) {
        var ph = (i % periodN) / periodN;
        var v =
          0.13 * Math.exp(-0.5 * Math.pow((ph - 0.16) / 0.025, 2)) -
          0.11 * Math.exp(-0.5 * Math.pow((ph - 0.27) / 0.011, 2)) +
          1.15 * Math.exp(-0.5 * Math.pow((ph - 0.30) / 0.013, 2)) -
          0.24 * Math.exp(-0.5 * Math.pow((ph - 0.33) / 0.012, 2)) +
          0.26 * Math.exp(-0.5 * Math.pow((ph - 0.52) / 0.045, 2));
        samples.push(Number(v.toFixed(4)));
        if (i % periodN === 90) rPeaks.push(i);
      }
      return {
        label: "Normal (N)",
        bpm: 72,
        sqi: 0.96,
        gateKey: "res.gate_pass",
        noteKey: "res.note_normal",
        beatClass: "N",
        strokeColor: "#22D3EE",
        samples: samples,
        rPeaks: rPeaks,
        sampleRateHz: sr
      };
    }

    if (preset === "pvc") {
      // Beat 1 sinus at idx 90, early wide PVC at idx 260, compensatory pause then sinus at 560
      for (var j = 0; j < n; j++) {
        var val = 0;
        var d1 = (j - 90) / 300;
        val += 0.12 * Math.exp(-0.5 * Math.pow((d1 + 0.14) / 0.025, 2))
          + 1.12 * Math.exp(-0.5 * Math.pow(d1 / 0.013, 2))
          - 0.22 * Math.exp(-0.5 * Math.pow((d1 - 0.03) / 0.012, 2))
          + 0.24 * Math.exp(-0.5 * Math.pow((d1 - 0.22) / 0.045, 2));
        // Wide ectopic PVC beat around j=260
        var dPvc = (j - 260) / 300;
        val += 1.32 * Math.exp(-0.5 * Math.pow(dPvc / 0.032, 2))
          - 0.58 * Math.exp(-0.5 * Math.pow((dPvc - 0.075) / 0.035, 2));
        // Compensatory beat around j=560
        var d2 = (j - 560) / 300;
        val += 0.12 * Math.exp(-0.5 * Math.pow((d2 + 0.14) / 0.025, 2))
          + 1.10 * Math.exp(-0.5 * Math.pow(d2 / 0.013, 2))
          - 0.22 * Math.exp(-0.5 * Math.pow((d2 - 0.03) / 0.012, 2))
          + 0.24 * Math.exp(-0.5 * Math.pow((d2 - 0.22) / 0.045, 2));
        samples.push(Number(val.toFixed(4)));
      }
      return {
        label: "PVC (V)",
        bpm: 84,
        sqi: 0.89,
        gateKey: "res.gate_pass",
        noteKey: "res.note_pvc",
        beatClass: "V",
        strokeColor: "#F59E0B",
        samples: samples,
        rPeaks: [90, 260, 560],
        sampleRateHz: sr
      };
    }

    if (preset === "tachycardia") {
      var periodT = 156; // ~138 BPM at 360 Hz
      for (var k = 0; k < n; k++) {
        var pt = (k % periodT) / periodT;
        var vt =
          0.11 * Math.exp(-0.5 * Math.pow((pt - 0.15) / 0.028, 2)) -
          0.10 * Math.exp(-0.5 * Math.pow((pt - 0.28) / 0.014, 2)) +
          1.12 * Math.exp(-0.5 * Math.pow((pt - 0.32) / 0.016, 2)) -
          0.24 * Math.exp(-0.5 * Math.pow((pt - 0.36) / 0.014, 2)) +
          0.22 * Math.exp(-0.5 * Math.pow((pt - 0.56) / 0.05, 2));
        samples.push(Number(vt.toFixed(4)));
        if (k % periodT === 50) rPeaks.push(k);
      }
      return {
        label: "Tachycardia",
        bpm: 138,
        sqi: 0.93,
        gateKey: "res.gate_pass",
        noteKey: "res.note_tachy",
        beatClass: "N (Fast)",
        strokeColor: "#F59E0B",
        samples: samples,
        rPeaks: rPeaks,
        sampleRateHz: sr
      };
    }

    // lead_off
    for (var m = 0; m < n; m++) {
      var noise =
        0.04 * Math.sin(m * 0.63) +
        0.03 * Math.cos(m * 1.47) +
        0.02 * Math.sin(m * 0.19);
      samples.push(Number(noise.toFixed(4)));
    }
    return {
      label: "Lead-off",
      bpm: null,
      sqi: 0.12,
      gateKey: "res.gate_block",
      noteKey: "res.note_leadoff",
      beatClass: "poor_signal",
      strokeColor: "#EF4444",
      samples: samples,
      rPeaks: [],
      sampleRateHz: sr
    };
  }

  function renderResearchPreset(preset) {
    activeResearchPreset = preset || activeResearchPreset || "normal";
    var canvas = document.getElementById("research-preset-canvas");
    var CANVAS = window.ECG_CANVAS;
    if (!canvas || !CANVAS) return;

    var data = buildPresetSignal(activeResearchPreset);
    CANVAS.drawStatic(canvas, {
      samples: data.samples,
      rPeaks: data.rPeaks,
      sampleRateHz: data.sampleRateHz,
      strokeColor: data.strokeColor,
      bpm: data.bpm,
      sqi: data.sqi,
      beatClass: data.beatClass,
      label: "Preset · " + data.label,
      unit: "mV"
    });

    var nameEl = document.getElementById("res-preset-name");
    var bpmEl = document.getElementById("res-preset-bpm");
    var sqiEl = document.getElementById("res-preset-sqi");
    var gateEl = document.getElementById("res-preset-gate");
    var noteEl = document.getElementById("res-preset-note");

    if (nameEl) nameEl.textContent = data.label;
    if (bpmEl) bpmEl.textContent = data.bpm !== null ? data.bpm + " BPM" : "--";
    if (sqiEl) sqiEl.textContent = Math.round(data.sqi * 100) + " %";
    if (gateEl) gateEl.textContent = t(data.gateKey);
    if (noteEl) noteEl.textContent = t(data.noteKey);

    document.querySelectorAll("[data-ecg-preset]").forEach(function (btn) {
      btn.classList.toggle("active", btn.getAttribute("data-ecg-preset") === activeResearchPreset);
    });
  }

  function initResearchPage() {
    var canvas = document.getElementById("research-preset-canvas");
    if (!canvas) return;
    document.querySelectorAll("[data-ecg-preset]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        renderResearchPreset(btn.getAttribute("data-ecg-preset"));
      });
    });
    renderResearchPreset("normal");
  }

  document.addEventListener("DOMContentLoaded", function () {
    if (window.ECG_I18N) {
      window.ECG_I18N.applyI18n(document);
    }
    hydrateIcons(document);

    var page = document.body ? document.body.getAttribute("data-page") : "";
    if (page === "research" || document.getElementById("research-preset-canvas")) {
      initResearchPage();
    }

    window.addEventListener("ecg:langchange", function () {
      if (document.getElementById("research-preset-canvas")) {
        renderResearchPreset(activeResearchPreset);
      }
    });

  });
})();
