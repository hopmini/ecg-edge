(function () {
  "use strict";

  var DEMO_PASSWORDS = {
    monitor: "monitor123",
    admin: "admin123"
  };

  var AUTH_I18N = {
    vi: {
      "auth.login_title": "Đăng nhập hệ thống",
      "auth.login_sub": "Truy cập tín hiệu ECG, cảnh báo và vận hành Edge theo quyền được cấp.",
      "auth.username": "Tên đăng nhập",
      "auth.username_ph": "Nhập tên đăng nhập...",
      "auth.password": "Mật khẩu",
      "auth.password_ph": "Nhập mật khẩu...",
      "auth.login_submit": "Đăng nhập",
      "auth.logging_in": "Đang đăng nhập...",
      "auth.demo_title": "Đăng nhập nhanh tài khoản thử nghiệm (môi trường demo):",

      "auth.registering": "Đang tạo tài khoản...",

      "auth.err_required": "Vui lòng điền đầy đủ thông tin bắt buộc.",
    },
    en: {
      "auth.login_title": "Sign in to ECG Edge Cloud",
      "auth.login_sub": "Access ECG signals, alerts and edge operations within your assigned scope.",
      "auth.username": "Username",
      "auth.username_ph": "Enter username...",
      "auth.password": "Password",
      "auth.password_ph": "Enter password...",
      "auth.login_submit": "Sign in",
      "auth.logging_in": "Signing in...",
      "auth.demo_title": "Quick demo sign-in (demo environment):",

      "auth.registering": "Creating account...",

      "auth.err_required": "Please complete all required fields.",
    }
  };

  if (window.ECG_I18N) {
    window.ECG_I18N.extend(AUTH_I18N);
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

  function wirePasswordToggles() {
    var UI = window.ECG_UI;
    document.querySelectorAll("[data-toggle-password]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var targetId = btn.getAttribute("data-toggle-password");
        var input = targetId ? document.getElementById(targetId) : null;
        if (!input || !UI) return;
        var showing = input.type === "text";
        input.type = showing ? "password" : "text";
        btn.setAttribute("aria-label", t(showing ? "common.show_password" : "common.hide_password"));
        UI.clear(btn);
        btn.appendChild(UI.icon(showing ? "eye" : "eye-off", 16));
      });
    });
  }

  function setBanner(el, msg, iconName) {
    var UI = window.ECG_UI;
    if (!el || !UI) return;
    UI.clear(el);
    if (!msg) {
      el.classList.add("hidden");
      return;
    }
    el.appendChild(UI.icon(iconName || "info", 18));
    el.appendChild(UI.el("span", { textContent: String(msg) }));
    el.classList.remove("hidden");
  }

  function redirectAfterLogin(user) {
    var API = window.ECG_API;
    var UI = window.ECG_UI;
    var params = new URLSearchParams(window.location.search || "");
    var rawRedirect = params.get("redirect") || "";
    var roleFallback = API && user ? API.portalForRole(user.role) : "/dashboard";
    var dest = UI ? UI.safeRedirect(rawRedirect, roleFallback) : roleFallback;
    window.location.href = dest;
  }

  function initLoginPage() {
    var form = document.getElementById("auth-login-form");
    if (!form) return;

    var API = window.ECG_API;
    var usernameInput = document.getElementById("login-username");
    var passwordInput = document.getElementById("login-password");
    var submitBtn = document.getElementById("auth-login-submit");
    var errBanner = document.getElementById("auth-login-error");
    var noticeBanner = document.getElementById("auth-login-notice");

    var params = new URLSearchParams(window.location.search || "");
    if (params.get("logout") === "true") {
      if (API) API.clearAuth();
    } else if (API && API.getToken() && API.getUser() && ["admin", "monitor"].includes(API.getUser().role)) {
      redirectAfterLogin(API.getUser());
      return;
    }

    var noticeCode = params.get("notice") || "";
    function renderNotice() {
      if (noticeCode === "password_changed") {
        setBanner(noticeBanner, t("password.changed_notice"), "check-circle");
      }
    }
    renderNotice();

    async function completeAuth(res) {
      if (!["admin", "monitor"].includes(res.user.role)) throw new Error("Cổng ECG dành cho tài khoản vận hành admin/monitor.");
      API.setAuth(res.access_token, res.user);
      redirectAfterLogin(res.user);
    }

    form.addEventListener("submit", async function (e) {
      e.preventDefault();
      setBanner(errBanner, "", "alert-triangle");
      var username = (usernameInput.value || "").trim();
      var password = passwordInput.value || "";
      if (!username || !password) {
        setBanner(errBanner, t("auth.err_required"), "alert-triangle");
        return;
      }

      submitBtn.disabled = true;
      submitBtn.textContent = t("auth.logging_in");
      try {
        var res = await API.post("/api/v1/auth/login", { username: username, password: password }, { auth: false });
        await completeAuth(res);
      } catch (err) {
        setBanner(errBanner, err && err.message ? err.message : t("error.generic"), "x-circle");
        submitBtn.disabled = false;
        submitBtn.textContent = t("auth.login_submit");
      }
    });

    document.querySelectorAll("[data-demo-user]").forEach(function (btn) {
      btn.addEventListener("click", async function () {
        var uname = btn.getAttribute("data-demo-user");
        if (!uname || !API) return;
        setBanner(errBanner, "", "alert-triangle");
        btn.disabled = true;
        try {
          var res;
          try {
            res = await API.post("/api/v1/auth/demo-login", { username: uname }, { auth: false });
          } catch (_) {
            var pw = DEMO_PASSWORDS[uname] || "";
            usernameInput.value = uname;
            passwordInput.value = pw;
            res = await API.post("/api/v1/auth/login", { username: uname, password: pw }, { auth: false });
          }
          await completeAuth(res);
        } catch (err) {
          setBanner(errBanner, err && err.message ? err.message : t("error.generic"), "x-circle");
          btn.disabled = false;
        }
      });
    });

    window.addEventListener("ecg:langchange", renderNotice);
  }


  document.addEventListener("DOMContentLoaded", function () {
    if (window.ECG_I18N) {
      window.ECG_I18N.applyI18n(document);
    }
    hydrateIcons(document);
    wirePasswordToggles();
    initLoginPage();

  });
})();
