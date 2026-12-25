(function () {
  "use strict";

  var LANG_STORAGE_KEY = "ecg_lang";

  var dict = {
    vi: {
      "nav.brand_title": "ECG Edge Cloud",
      "nav.brand_sub": "Wearable · Edge · Cloud",
      "nav.home": "Trang chủ",
      "nav.architecture": "Kiến trúc biên",
      "nav.services": "Dịch vụ",
      "nav.research": "Thực nghiệm & mô hình",
      "nav.portals": "Cổng hệ thống",
      "nav.portal_dashboard": "Điều hướng theo vai trò",
      "nav.portal_patient": "Người đeo thiết bị",
      "nav.portal_doctor": "Giám sát & cảnh báo",
      "nav.portal_admin": "Quản trị kỹ thuật",
      "nav.login": "Đăng nhập",
      "nav.register": "Đăng ký",
      "nav.logout": "Đăng xuất",
      "nav.menu_open": "Mở menu điều hướng",
      "nav.menu_close": "Đóng menu điều hướng",
      "nav.skip": "Chuyển đến nội dung chính",

      "footer.desc": "Nghiên cứu cảnh báo bất thường ECG từ thiết bị đeo, xử lý tại biên và đồng bộ Cloud.",
      "footer.col_platform": "Nền tảng",
      "footer.col_portals": "Cổng truy cập",
      "footer.col_research": "Nghiên cứu & minh bạch",
      "footer.link_home": "Tổng quan hệ thống",
      "footer.link_arch": "Kiến trúc 3 tầng",
      "footer.link_services": "Danh mục dịch vụ",
      "footer.link_research": "Mô hình MIT-BIH & Benchmark",
      "footer.link_patient": "Người đeo thiết bị",
      "footer.link_doctor": "Giám sát & cảnh báo",
      "footer.link_admin": "Quản trị kỹ thuật",
      "footer.link_login": "Đăng nhập tài khoản",
      "footer.link_register": "Đăng ký người đeo",
      "footer.disclaimer": "Công cụ phục vụ nghiên cứu học thuật, không phải thiết bị y tế được chứng nhận và không thay thế chẩn đoán cấp cứu lâm sàng.",

      "common.loading": "Đang tải dữ liệu",
      "common.refresh": "Làm mới",
      "common.save": "Lưu thay đổi",
      "common.cancel": "Hủy",
      "common.close": "Đóng",
      "common.confirm": "Xác nhận",
      "common.delete": "Xóa",
      "common.edit": "Chỉnh sửa",
      "common.view": "Xem chi tiết",
      "common.create": "Tạo mới",
      "common.submit": "Gửi",
      "common.search": "Tìm kiếm",
      "common.filter": "Lọc",
      "common.all": "Tất cả",
      "common.none": "Chưa có",
      "common.na": "--",
      "common.unverified": "Chưa xác thực",
      "common.yes": "Có",
      "common.no": "Không",
      "common.actions": "Thao tác",
      "common.status": "Trạng thái",
      "common.created_at": "Thời gian tạo",
      "common.updated_at": "Cập nhật lúc",
      "common.download": "Tải xuống",
      "common.export_csv": "Xuất CSV",
      "common.export_pdf": "Xuất PDF",
      "common.print": "Bản in",
      "common.notifications": "Thông báo",
      "common.unread": "Chưa đọc",
      "common.mark_read": "Đánh dấu đã đọc",
      "common.change_password": "Đổi mật khẩu",
      "common.show_password": "Hiện mật khẩu",
      "common.hide_password": "Ẩn mật khẩu",
      "common.back_home": "Về trang chủ",
      "common.open_portal": "Mở cổng",
      "common.empty_title": "Chưa có dữ liệu hiển thị",
      "common.empty_desc": "Danh sách hiện đang trống hoặc không khớp điều kiện lọc",

      "status.pending": "Chờ xác nhận",
      "status.confirmed": "Đã xác nhận",
      "status.in_progress": "Đang thực hiện",
      "status.completed": "Hoàn tất",
      "status.cancelled": "Đã hủy",
      "status.new": "Mới",
      "status.acknowledged": "Đã tiếp nhận",
      "status.resolved": "Đã xử lý",
      "status.reviewed": "Đã rà soát",
      "status.closed": "Đã đóng",
      "status.draft": "Bản nháp",
      "status.issued": "Đã ban hành",
      "status.available": "Sẵn sàng",
      "status.assigned": "Đang cấp phát",
      "status.maintenance": "Bảo trì",
      "status.retired": "Ngừng sử dụng",
      "status.edge": "Chế độ Edge",
      "status.cloud_only": "Chỉ Cloud",
      "status.measurement_available": "Có tín hiệu đo",
      "status.stale": "Dữ liệu cũ",
      "status.poor_signal": "Tín hiệu yếu",
      "status.no_active_session": "Chưa có phiên đo",
      "status.no_data": "Chưa có dữ liệu",
      "status.clock_skew": "Lệch đồng hồ",
      "status.true_positive": "Đúng cảnh báo",
      "status.false_positive": "Cảnh báo giả",
      "status.unreviewed": "Chưa đánh giá",
      "status.online": "Trực tuyến",
      "status.offline": "Ngoại tuyến",
      "status.degraded": "Suy giảm",
      "status.queued": "Đang chờ",
      "status.running": "Đang chạy",
      "status.failed": "Thất bại",
      "status.active": "Đang hoạt động",
      "status.inactive": "Tạm ngừng",
      "status.requested": "Đã gửi yêu cầu",
      "status.not_asserted": "Chưa xác nhận gửi ngoài",
      "status.wearer": "Người đeo",
      "status.viewer": "Người thân",
      "status.monitor": "Người giám sát",
      "status.admin": "Quản trị viên",
      "status.examination": "Khám chuyên khoa",
      "status.monitoring": "Theo dõi ECG",
      "status.rental": "Thuê thiết bị đeo",

      "error.generic": "Đã xảy ra lỗi khi xử lý yêu cầu",
      "error.network": "Không thể kết nối máy chủ",
      "error.unauthorized": "Phiên đăng nhập đã hết hạn hoặc bị thu hồi",
      "error.forbidden": "Tài khoản không có quyền thực hiện thao tác này",
      "error.validation": "Dữ liệu nhập chưa hợp lệ",
      "error.conflict": "Dữ liệu đã thay đổi ở phiên khác, vui lòng tải lại",
      "error.invalid_redirect": "Đường dẫn chuyển hướng không hợp lệ",

      "auth_gate.title": "Yêu cầu đăng nhập để truy cập cổng",
      "auth_gate.subtitle": "Cổng {portal} yêu cầu phiên xác thực hợp lệ. Vui lòng đăng nhập bên dưới hoặc chuyển tới trang đăng nhập.",
      "auth_gate.username": "Tên đăng nhập",
      "auth_gate.password": "Mật khẩu",
      "auth_gate.submit": "Đăng nhập",
      "auth_gate.full_login_link": "Mở trang đăng nhập đầy đủ",
      "auth_gate.demo_title": "Tài khoản thử nghiệm nhanh (môi trường demo)",
      "auth_gate.demo_fallback": "Quick-login không khả dụng ({reason}). Đã điền thông tin tài khoản, bấm Đăng nhập để tiếp tục.",
      "auth_gate.role_redirect": "Tài khoản của bạn thuộc vai trò khác, đang chuyển tới cổng phù hợp",

      "ws.connected": "WS trực tiếp",
      "ws.connecting": "Đang nối WS",
      "ws.reconnecting": "Đang nối lại WS",
      "ws.disconnected": "WS ngắt kết nối",
      "ws.unauthorized": "WS hết phiên",

      "modal.confirm_title": "Xác nhận thao tác",
      "modal.confirm_btn": "Đồng ý",

      "password.title": "Đổi mật khẩu tài khoản",
      "password.desc": "Sau khi đổi mật khẩu, phiên JWT hiện tại sẽ bị thu hồi và bạn cần đăng nhập lại.",
      "password.current": "Mật khẩu hiện tại",
      "password.next": "Mật khẩu mới (8–72 byte UTF-8)",
      "password.confirm": "Nhập lại mật khẩu mới",
      "password.submit": "Cập nhật mật khẩu",
      "password.mismatch": "Mật khẩu mới không khớp",
      "password.length_err": "Mật khẩu mới phải dài từ 8 đến 72 byte UTF-8",
      "password.changed_notice": "Đổi mật khẩu thành công. Vui lòng đăng nhập lại bằng mật khẩu mới."
    },
    en: {
      "nav.brand_title": "ECG Edge Cloud",
      "nav.brand_sub": "Wearable · Edge · Cloud",
      "nav.home": "Home",
      "nav.architecture": "Edge-Cloud",
      "nav.services": "Services",
      "nav.research": "Experiments & models",
      "nav.portals": "Portals",
      "nav.portal_dashboard": "Role auto-router",
      "nav.portal_patient": "Wearer workspace",
      "nav.portal_doctor": "Monitoring & alerts",
      "nav.portal_admin": "Technical administration",
      "nav.login": "Sign in",
      "nav.register": "Register",
      "nav.logout": "Sign out",
      "nav.menu_open": "Open navigation menu",
      "nav.menu_close": "Close navigation menu",
      "nav.skip": "Skip to main content",

      "footer.desc": "Research on wearable ECG anomaly alerts, edge processing and cloud synchronization.",
      "footer.col_platform": "Platform",
      "footer.col_portals": "Portals",
      "footer.col_research": "Research & integrity",
      "footer.link_home": "Platform overview",
      "footer.link_arch": "3-tier architecture",
      "footer.link_services": "Medical services",
      "footer.link_research": "MIT-BIH & benchmark",
      "footer.link_patient": "Wearer workspace",
      "footer.link_doctor": "Monitoring & alerts",
      "footer.link_admin": "Technical administration",
      "footer.link_login": "Sign in",
      "footer.link_register": "Register wearer",
      "footer.disclaimer": "Academic research tool only, not a certified medical device and not a substitute for emergency clinical diagnosis.",

      "common.loading": "Loading data",
      "common.refresh": "Refresh",
      "common.save": "Save changes",
      "common.cancel": "Cancel",
      "common.close": "Close",
      "common.confirm": "Confirm",
      "common.delete": "Delete",
      "common.edit": "Edit",
      "common.view": "View details",
      "common.create": "Create",
      "common.submit": "Submit",
      "common.search": "Search",
      "common.filter": "Filter",
      "common.all": "All",
      "common.none": "None",
      "common.na": "--",
      "common.unverified": "Unverified",
      "common.yes": "Yes",
      "common.no": "No",
      "common.actions": "Actions",
      "common.status": "Status",
      "common.created_at": "Created at",
      "common.updated_at": "Updated at",
      "common.download": "Download",
      "common.export_csv": "Export CSV",
      "common.export_pdf": "Export PDF",
      "common.print": "Print view",
      "common.notifications": "Notifications",
      "common.unread": "Unread",
      "common.mark_read": "Mark read",
      "common.change_password": "Change password",
      "common.show_password": "Show password",
      "common.hide_password": "Hide password",
      "common.back_home": "Back to home",
      "common.open_portal": "Open portal",
      "common.empty_title": "No records to display",
      "common.empty_desc": "There are no items yet or none match the current filters",

      "status.pending": "Pending",
      "status.confirmed": "Confirmed",
      "status.in_progress": "In progress",
      "status.completed": "Completed",
      "status.cancelled": "Cancelled",
      "status.new": "New",
      "status.acknowledged": "Acknowledged",
      "status.resolved": "Resolved",
      "status.reviewed": "Reviewed",
      "status.closed": "Closed",
      "status.draft": "Draft",
      "status.issued": "Issued",
      "status.available": "Available",
      "status.assigned": "Assigned",
      "status.maintenance": "Maintenance",
      "status.retired": "Retired",
      "status.edge": "Edge mode",
      "status.cloud_only": "Cloud only",
      "status.measurement_available": "Measurement available",
      "status.stale": "Stale",
      "status.poor_signal": "Poor signal",
      "status.no_active_session": "No active session",
      "status.no_data": "No data",
      "status.clock_skew": "Clock skew",
      "status.true_positive": "True positive",
      "status.false_positive": "False positive",
      "status.unreviewed": "Unreviewed",
      "status.online": "Online",
      "status.offline": "Offline",
      "status.degraded": "Degraded",
      "status.queued": "Queued",
      "status.running": "Running",
      "status.failed": "Failed",
      "status.active": "Active",
      "status.inactive": "Inactive",
      "status.requested": "Requested",
      "status.not_asserted": "Delivery not asserted",
      "status.wearer": "Wearer",
      "status.viewer": "Viewer",
      "status.monitor": "Monitor",
      "status.admin": "Administrator",
      "status.examination": "Examination",
      "status.monitoring": "ECG monitoring",
      "status.rental": "Device rental",

      "error.generic": "An error occurred while processing the request",
      "error.network": "Unable to reach the server",
      "error.unauthorized": "Session expired or revoked",
      "error.forbidden": "You do not have permission for this action",
      "error.validation": "Input validation failed",
      "error.conflict": "Record changed elsewhere, please reload",
      "error.invalid_redirect": "Invalid redirect target",

      "auth_gate.title": "Sign in required to access portal",
      "auth_gate.subtitle": "The {portal} portal requires an authenticated session. Sign in below or open the dedicated login page.",
      "auth_gate.username": "Username",
      "auth_gate.password": "Password",
      "auth_gate.submit": "Sign in",
      "auth_gate.full_login_link": "Open full sign-in page",
      "auth_gate.demo_title": "Quick demo accounts (demo environment)",
      "auth_gate.demo_fallback": "Quick-login unavailable ({reason}). Demo credentials filled in, click Sign in to continue.",
      "auth_gate.role_redirect": "Redirecting to your assigned role portal",

      "ws.connected": "WS live",
      "ws.connecting": "WS connecting",
      "ws.reconnecting": "WS reconnecting",
      "ws.disconnected": "WS offline",
      "ws.unauthorized": "WS unauthorized",

      "modal.confirm_title": "Confirm action",
      "modal.confirm_btn": "Confirm",

      "password.title": "Change account password",
      "password.desc": "Changing your password revokes your active JWT session and requires signing in again.",
      "password.current": "Current password",
      "password.next": "New password (8–72 UTF-8 bytes)",
      "password.confirm": "Confirm new password",
      "password.submit": "Update password",
      "password.mismatch": "New passwords do not match",
      "password.length_err": "New password must be 8–72 UTF-8 bytes",
      "password.changed_notice": "Password changed. Please sign in again with your new password."
    }
  };

  function getLang() {
    var stored = null;
    try {
      stored = localStorage.getItem(LANG_STORAGE_KEY);
    } catch (_) {}
    return stored === "en" ? "en" : "vi";
  }

  function setLang(lang) {
    var next = lang === "en" ? "en" : "vi";
    try {
      localStorage.setItem(LANG_STORAGE_KEY, next);
    } catch (_) {}
    document.documentElement.lang = next;
    applyI18n(document);
    return next;
  }

  function extend(bundle) {
    if (!bundle || typeof bundle !== "object") return;
    if (bundle.vi && typeof bundle.vi === "object") {
      Object.assign(dict.vi, bundle.vi);
    }
    if (bundle.en && typeof bundle.en === "object") {
      Object.assign(dict.en, bundle.en);
    }
  }

  function t(key, vars) {
    var lang = getLang();
    var primary = dict[lang] || dict.vi;
    var fallback = lang === "en" ? dict.vi : dict.en;
    var template = primary[key];
    if (template === undefined) {
      template = fallback[key];
      if (template === undefined) {
        if (window.console && console.warn) {
          console.warn("[ECG_I18N] Missing translation key:", key);
        }
        return key;
      }
    }
    if (!vars || typeof vars !== "object") return template;
    return String(template).replace(/\{([A-Za-z0-9_]+)\}/g, function (match, name) {
      return Object.prototype.hasOwnProperty.call(vars, name) && vars[name] !== undefined && vars[name] !== null
        ? String(vars[name])
        : match;
    });
  }

  function applyI18n(root) {
    var scope = root && root.querySelectorAll ? root : document;
    var lang = getLang();
    document.documentElement.lang = lang;

    scope.querySelectorAll("[data-i18n]").forEach(function (node) {
      var key = node.getAttribute("data-i18n");
      if (key) node.textContent = t(key);
    });
    scope.querySelectorAll("[data-i18n-placeholder]").forEach(function (node) {
      var key = node.getAttribute("data-i18n-placeholder");
      if (key) node.setAttribute("placeholder", t(key));
    });
    scope.querySelectorAll("[data-i18n-aria]").forEach(function (node) {
      var key = node.getAttribute("data-i18n-aria");
      if (key) node.setAttribute("aria-label", t(key));
    });
    scope.querySelectorAll("[data-i18n-title]").forEach(function (node) {
      var key = node.getAttribute("data-i18n-title");
      if (key) node.setAttribute("title", t(key));
    });

    document.querySelectorAll("[data-lang-btn]").forEach(function (btn) {
      var btnLang = btn.getAttribute("data-lang-btn");
      var isActive = btnLang === lang;
      btn.classList.toggle("active", isActive);
      btn.setAttribute("aria-pressed", isActive ? "true" : "false");
    });

    if (scope === document) {
      window.dispatchEvent(new CustomEvent("ecg:langchange", { detail: { lang: lang } }));
    }
  }

  function fmtMoney(vnd) {
    if (vnd === null || vnd === undefined || vnd === "" || Number.isNaN(Number(vnd))) {
      return t("common.na");
    }
    var n = Number(vnd);
    var locale = getLang() === "en" ? "en-US" : "vi-VN";
    return Math.round(n).toLocaleString(locale) + " ₫";
  }

  function fmtDateTime(iso) {
    if (!iso) return t("common.none");
    var d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso);
    var locale = getLang() === "en" ? "en-US" : "vi-VN";
    try {
      return d.toLocaleString(locale, { timeZone: "Asia/Ho_Chi_Minh" });
    } catch (_) {
      return d.toLocaleString(locale);
    }
  }

  function fmtStatus(status) {
    if (!status) return t("common.na");
    var normalized = String(status).trim().toLowerCase();
    var key = "status." + normalized;
    if (dict[getLang()][key] !== undefined || dict.vi[key] !== undefined || dict.en[key] !== undefined) {
      return t(key);
    }
    return String(status);
  }

  function fmtNull(val, unit) {
    if (val === null || val === undefined || val === "") return t("common.na");
    if (typeof val === "number" && !Number.isFinite(val)) return t("common.na");
    return unit ? String(val) + " " + String(unit) : String(val);
  }

  window.ECG_I18N = {
    getLang: getLang,
    setLang: setLang,
    extend: extend,
    t: t,
    applyI18n: applyI18n,
    fmtMoney: fmtMoney,
    fmtDateTime: fmtDateTime,
    fmtStatus: fmtStatus,
    fmtNull: fmtNull
  };
})();
