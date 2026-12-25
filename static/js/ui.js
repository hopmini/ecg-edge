(function () {
  "use strict";

  var ICONS = {
    "activity": "wave-square",
    "heart-pulse": "heart-pulse",
    "shield-check": "shield-halved",
    "users": "users",
    "user": "user",
    "user-plus": "user-plus",
    "stethoscope": "stethoscope",
    "calendar": "calendar",
    "clock": "clock",
    "bell": "bell",
    "bell-ring": "bell",
    "alert-triangle": "triangle-exclamation",
    "siren": "truck-medical",
    "file-text": "file-lines",
    "file-medical": "file-medical",
    "pill": "capsules",
    "cpu": "microchip",
    "server": "server",
    "radio": "tower-broadcast",
    "wifi": "wifi",
    "wifi-off": "plug-circle-xmark",
    "sliders": "sliders",
    "bar-chart": "chart-column",
    "flask": "flask-vial",
    "bot": "robot",
    "lock": "lock",
    "log-out": "right-from-bracket",
    "log-in": "right-to-bracket",
    "menu": "bars",
    "x": "xmark",
    "chevron-down": "chevron-down",
    "chevron-right": "chevron-right",
    "plus": "plus",
    "pencil": "pencil",
    "trash": "trash",
    "eye": "eye",
    "eye-off": "eye-slash",
    "download": "download",
    "refresh": "arrows-rotate",
    "check": "check",
    "check-circle": "circle-check",
    "x-circle": "circle-xmark",
    "info": "circle-info",
    "search": "magnifying-glass",
    "filter": "filter",
    "external-link": "arrow-up-right-from-square",
    "play": "play",
    "square": "square",
    "send": "paper-plane",
    "upload": "upload",
    "layers": "layer-group",
    "settings": "gear",
    "database": "database",
    "clipboard-list": "clipboard-list",
    "home": "house",
    "arrow-right": "arrow-right",
    "phone": "phone"
  };

  function icon(name, size) {
    var node = document.createElement("i");
    node.className = "ecg-icon fa-solid fa-" + (ICONS[name] || ICONS.info);
    node.setAttribute("aria-hidden", "true");
    node.style.fontSize = (size || 18) + "px";
    return node;
  }

  function el(tag, attrs, children) {
    var node = document.createElement(tag);
    if (attrs && typeof attrs === "object") {
      Object.keys(attrs).forEach(function (k) {
        var v = attrs[k];
        if (v === undefined || v === null || v === false) return;
        if (k === "className") {
          node.className = v;
        } else if (k === "textContent") {
          node.textContent = String(v);
        } else if (k === "htmlFor") {
          node.htmlFor = String(v);
        } else if (k === "value") {
          node.value = String(v);
        } else if (k === "checked") {
          node.checked = Boolean(v);
        } else if (k === "selected") {
          node.selected = Boolean(v);
        } else if (k === "disabled") {
          node.disabled = Boolean(v);
        } else if (k === "dataset" && typeof v === "object") {
          Object.keys(v).forEach(function (dk) {
            if (v[dk] !== undefined && v[dk] !== null) {
              node.dataset[dk] = String(v[dk]);
            }
          });
        } else if (k === "style" && typeof v === "object") {
          Object.assign(node.style, v);
        } else if (k.indexOf("on") === 0 && typeof v === "function") {
          node.addEventListener(k.slice(2).toLowerCase(), v);
        } else if (v === true) {
          node.setAttribute(k, "");
        } else {
          node.setAttribute(k, String(v));
        }
      });
    }
    if (children !== undefined && children !== null) {
      var list = Array.isArray(children) ? children : [children];
      list.forEach(function (child) {
        if (child === null || child === undefined || child === false) return;
        if (Array.isArray(child)) {
          child.forEach(function (nested) {
            if (nested !== null && nested !== undefined && nested !== false) {
              node.appendChild(
                typeof nested === "string" || typeof nested === "number"
                  ? document.createTextNode(String(nested))
                  : nested
              );
            }
          });
          return;
        }
        node.appendChild(
          typeof child === "string" || typeof child === "number"
            ? document.createTextNode(String(child))
            : child
        );
      });
    }
    return node;
  }

  function clear(node) {
    if (!node) return;
    while (node.firstChild) {
      node.removeChild(node.firstChild);
    }
  }

  function isSafeInternalPath(url) {
    if (typeof url !== "string" || !url) return false;
    if (/^[\x00-\x1f]/.test(url)) return false;
    if (url.charAt(0) !== "/") return false;
    if (url.indexOf("//") === 0 || url.indexOf("/\\") === 0) return false;
    return true;
  }

  function safeRedirect(url, fallback) {
    var fb = isSafeInternalPath(fallback) ? fallback : "/";
    if (isSafeInternalPath(url)) {
      return url;
    }
    return fb;
  }

  function getToastRegion() {
    var region = document.getElementById("ecg-toast-region");
    if (!region) {
      region = el("div", {
        id: "ecg-toast-region",
        className: "toast-region",
        role: "status",
        "aria-live": "polite"
      });
      document.body.appendChild(region);
    }
    return region;
  }

  function toast(msg, kind, durationMs) {
    var region = getToastRegion();
    var type = kind || "info";
    var iconName = type === "ok" ? "check-circle" : type === "error" ? "x-circle" : type === "warn" ? "alert-triangle" : "info";
    var closeLabel = window.ECG_I18N ? window.ECG_I18N.t("common.close") : "Close";

    var toastNode = el("div", { className: "toast toast-" + type }, [
      el("div", { className: "toast-body" }, [
        icon(iconName, 18),
        el("span", { textContent: String(msg || "") })
      ]),
      el("button", {
        type: "button",
        className: "toast-close",
        "aria-label": closeLabel,
        onClick: function () { toastNode.remove(); }
      }, icon("x", 16))
    ]);

    region.appendChild(toastNode);
    var timeout = typeof durationMs === "number" ? durationMs : 4500;
    if (timeout > 0) {
      setTimeout(function () {
        if (toastNode.parentNode) toastNode.remove();
      }, timeout);
    }
    return toastNode;
  }

  var activeModalState = null;

  function closeModal() {
    if (!activeModalState) return;
    var state = activeModalState;
    activeModalState = null;
    document.removeEventListener("keydown", state.onKeyDown);
    if (state.backdrop && state.backdrop.parentNode) {
      state.backdrop.parentNode.removeChild(state.backdrop);
    }
    if (typeof state.onClose === "function") {
      try { state.onClose(); } catch (_) {}
    }
    if (state.previousFocus && typeof state.previousFocus.focus === "function") {
      try { state.previousFocus.focus(); } catch (_) {}
    }
  }

  function openModal(options) {
    closeModal();
    var opts = options || {};
    var root = document.getElementById("ecg-modal-root");
    if (!root) {
      root = el("div", { id: "ecg-modal-root" });
      document.body.appendChild(root);
    }

    var previousFocus = document.activeElement;
    var titleId = "ecg-modal-title-" + Date.now();
    var closeLabel = window.ECG_I18N ? window.ECG_I18N.t("common.close") : "Close";
    var sizeClass = opts.size === "lg" ? " modal-lg" : opts.size === "sm" ? " modal-sm" : "";

    var bodyEl = el("div", { className: "modal-body" }, opts.body || null);
    var footerEl = opts.footer ? el("div", { className: "modal-footer" }, opts.footer) : null;

    var closeBtn = el("button", {
      type: "button",
      className: "modal-close",
      "aria-label": closeLabel,
      onClick: closeModal
    }, icon("x", 18));

    var dialog = el("div", {
      className: "modal-dialog" + sizeClass,
      role: "dialog",
      "aria-modal": "true",
      "aria-labelledby": titleId
    }, [
      el("div", { className: "modal-header" }, [
        el("h2", { id: titleId, className: "modal-title", textContent: opts.title || "" }),
        closeBtn
      ]),
      bodyEl,
      footerEl
    ]);

    var backdrop = el("div", {
      className: "modal-backdrop",
      onClick: function (e) {
        if (e.target === backdrop) closeModal();
      }
    }, dialog);

    function onKeyDown(e) {
      if (e.key === "Escape") {
        e.preventDefault();
        closeModal();
      }
    }

    document.addEventListener("keydown", onKeyDown);
    root.appendChild(backdrop);

    activeModalState = {
      backdrop: backdrop,
      onKeyDown: onKeyDown,
      onClose: opts.onClose,
      previousFocus: previousFocus
    };

    var focusTarget = dialog.querySelector("input, select, textarea, button.btn-primary, button.btn-accent") || closeBtn;
    setTimeout(function () {
      try { focusTarget.focus(); } catch (_) {}
    }, 10);

    return {
      dialog: dialog,
      body: bodyEl,
      close: closeModal
    };
  }

  function confirmDialog(options) {
    var opts = options || {};
    var t = window.ECG_I18N ? window.ECG_I18N.t : function (k) { return k; };
    var title = opts.title || t("modal.confirm_title");
    var cancelLabel = opts.cancelLabel || t("common.cancel");
    var confirmLabel = opts.confirmLabel || t("modal.confirm_btn");

    return new Promise(function (resolve) {
      var settled = false;
      function finish(val) {
        if (settled) return;
        settled = true;
        closeModal();
        resolve(val);
      }

      openModal({
        title: title,
        size: "sm",
        body: el("p", { textContent: opts.message || "" }),
        footer: [
          el("button", {
            type: "button",
            className: "btn btn-outline",
            textContent: cancelLabel,
            onClick: function () { finish(false); }
          }),
          el("button", {
            type: "button",
            className: opts.danger ? "btn btn-danger" : "btn btn-primary",
            textContent: confirmLabel,
            onClick: function () { finish(true); }
          })
        ],
        onClose: function () {
          if (!settled) {
            settled = true;
            resolve(false);
          }
        }
      });
    });
  }

  function renderEmptyState(options) {
    var opts = options || {};
    var t = window.ECG_I18N ? window.ECG_I18N.t : function (k) { return k; };
    var children = [
      el("div", { className: "empty-state-icon" }, icon(opts.iconName || "info", 20)),
      el("div", { className: "empty-state-title", textContent: opts.title || t("common.empty_title") }),
      el("p", { className: "empty-state-desc", textContent: opts.message || t("common.empty_desc") })
    ];
    if (opts.actionLabel && typeof opts.onAction === "function") {
      children.push(
        el("button", {
          type: "button",
          className: "btn btn-outline btn-sm",
          textContent: opts.actionLabel,
          onClick: opts.onAction
        })
      );
    }
    return el("div", { className: "empty-state" }, children);
  }

  function getInitials(fullName, username) {
    var src = (fullName || username || "U").trim();
    var parts = src.split(/\s+/).filter(Boolean);
    if (parts.length >= 2) {
      return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
    }
    return src.slice(0, 2).toUpperCase();
  }

  function applyNavbarUser(user) {
    var guestEls = document.querySelectorAll("[data-auth-guest]");
    var userEls = document.querySelectorAll("[data-auth-user]");
    var nameEls = document.querySelectorAll("[data-auth-name]");
    var roleEls = document.querySelectorAll("[data-auth-role]");
    var avatarEls = document.querySelectorAll("[data-auth-avatar]");
    var portalLinkEls = document.querySelectorAll("[data-auth-portal-link]");

    var isLoggedIn = Boolean(user && window.ECG_API && window.ECG_API.getToken());
    guestEls.forEach(function (n) { n.classList.toggle("hidden", isLoggedIn); });
    userEls.forEach(function (n) { n.classList.toggle("hidden", !isLoggedIn); });

    if (isLoggedIn) {
      var roleLabel = window.ECG_I18N ? window.ECG_I18N.fmtStatus(user.role) : user.role;
      nameEls.forEach(function (n) { n.textContent = user.full_name || user.username; });
      roleEls.forEach(function (n) { n.textContent = roleLabel; });
      avatarEls.forEach(function (n) { n.textContent = getInitials(user.full_name, user.username); });
      var dest = window.ECG_API ? window.ECG_API.portalForRole(user.role) : "/dashboard";
      portalLinkEls.forEach(function (n) { n.setAttribute("href", dest); });
    }
  }

  async function renderAuthNavbar() {
    if (!window.ECG_API) return;
    var token = window.ECG_API.getToken();
    var cachedUser = window.ECG_API.getUser();
    if (!token) {
      applyNavbarUser(null);
      return;
    }
    if (cachedUser) {
      applyNavbarUser(cachedUser);
    }
    try {
      var me = await window.ECG_API.get("/api/v1/auth/me");
      window.ECG_API.setUser(me);
      applyNavbarUser(me);
    } catch (_) {
      applyNavbarUser(window.ECG_API.getToken() ? cachedUser : null);
    }
  }

  function wireNavbarInteractions() {
    // Active links highlight
    var path = window.location.pathname || "/";
    document.querySelectorAll("[data-nav-path]").forEach(function (link) {
      var target = link.getAttribute("data-nav-path");
      var active = target === "/" ? path === "/" : path.indexOf(target) === 0;
      link.classList.toggle("active", active);
    });

    // Language switcher buttons
    document.querySelectorAll("[data-lang-btn]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var nextLang = btn.getAttribute("data-lang-btn");
        if (window.ECG_I18N) {
          window.ECG_I18N.setLang(nextLang);
        }
      });
    });

    // Portals dropdown
    var dropdown = document.getElementById("navbar-portals-dropdown");
    var dropdownBtn = document.getElementById("navbar-portals-btn");
    if (dropdown && dropdownBtn) {
      dropdownBtn.addEventListener("click", function (e) {
        e.stopPropagation();
        var isOpen = dropdown.classList.toggle("open");
        dropdownBtn.setAttribute("aria-expanded", isOpen ? "true" : "false");
      });
      document.addEventListener("click", function (e) {
        if (!dropdown.contains(e.target)) {
          dropdown.classList.remove("open");
          dropdownBtn.setAttribute("aria-expanded", "false");
        }
      });
      document.addEventListener("keydown", function (e) {
        if (e.key === "Escape" && dropdown.classList.contains("open")) {
          dropdown.classList.remove("open");
          dropdownBtn.setAttribute("aria-expanded", "false");
        }
      });
    }

    // Mobile hamburger drawer
    var hamburger = document.getElementById("navbar-hamburger");
    var mobileDrawer = document.getElementById("navbar-mobile-drawer");
    if (hamburger && mobileDrawer) {
      hamburger.addEventListener("click", function () {
        var isOpen = mobileDrawer.classList.toggle("open");
        hamburger.setAttribute("aria-expanded", isOpen ? "true" : "false");
        if (window.ECG_I18N) {
          hamburger.setAttribute("aria-label", window.ECG_I18N.t(isOpen ? "nav.menu_close" : "nav.menu_open"));
        }
      });
    }

    // Shared logout buttons
    document.querySelectorAll("[data-auth-logout]").forEach(function (btn) {
      btn.addEventListener("click", async function () {
        if (window.ECG_API && window.ECG_API.getToken()) {
          try {
            await window.ECG_API.post("/api/v1/auth/logout", {});
          } catch (_) {}
          window.ECG_API.clearAuth();
        }
        if (window.ECG_WS) window.ECG_WS.close();
        window.location.href = "/login";
      });
    });

    window.addEventListener("ecg:langchange", function () {
      if (window.ECG_API && window.ECG_API.getToken()) {
        applyNavbarUser(window.ECG_API.getUser());
      }
    });
    window.addEventListener("ecg:authchange", function (evt) {
      applyNavbarUser(evt && evt.detail ? evt.detail.user : null);
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    if (window.ECG_I18N) {
      window.ECG_I18N.applyI18n(document);
    }
    wireNavbarInteractions();
    renderAuthNavbar();
  });

  window.ECG_UI = {
    el: el,
    clear: clear,
    icon: icon,
    toast: toast,
    openModal: openModal,
    closeModal: closeModal,
    confirmDialog: confirmDialog,
    safeRedirect: safeRedirect,
    renderEmptyState: renderEmptyState,
    renderAuthNavbar: renderAuthNavbar,
    getInitials: getInitials
  };
})();
