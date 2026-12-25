(function () {
  "use strict";

  if (window.ECG_I18N) window.ECG_I18N.extend({
    vi: {
      "shell.guide": "Hướng dẫn chạy demo",
      "shell.research": "Phiên bản nghiên cứu",
      "shell.disclaimer": "ECG Edge Cloud · Công cụ nghiên cứu, không thay thế chẩn đoán hoặc xử trí cấp cứu."
    },
    en: {
      "shell.guide": "Demo guide",
      "shell.research": "Research edition",
      "shell.disclaimer": "ECG Edge Cloud · Research tool, not a substitute for diagnosis or emergency care."
    }
  });

  var DEMO_PASSWORDS = {
    monitor: "monitor123",
    admin: "admin123"
  };

  var shellState = {
    config: null,
    root: null,
    user: null,
    activeTabId: "",
    tabContainer: null,
    feedbackEl: null,
    topbarTitleEl: null,
    pageTitleEl: null,
    pageDescriptionEl: null,
    wsPillEl: null,
    wsLabelEl: null,
    wsDotEl: null,
    notifCountEl: null,
    notifBtnEl: null,
    menuBtnEl: null,
    refreshBtnEl: null,
    closeBtnEl: null,
    roleBadgeEl: null,
    readonlyBadgeEl: null,
    userMetaEl: null,
    lastUnreadCount: 0,
    authGateError: "",
    sidebarEl: null,
    backdropEl: null,
    navButtons: {},
    navBadges: {},
    wsUnsubStatus: null
  };

  function getT() {
    return window.ECG_I18N ? window.ECG_I18N.t : function (k) { return k; };
  }

  function renderAuthGate(root, config, initialError) {
    var UI = window.ECG_UI;
    var API = window.ECG_API;
    var I18N = window.ECG_I18N;
    var t = getT();
    var currentLang = I18N ? I18N.getLang() : "vi";

    var existingUserEl = root.querySelector("#auth-gate-username");
    var preservedUsername = existingUserEl ? existingUserEl.value : "";

    shellState.authGateError = initialError || "";
    UI.clear(root);

    var portalLabel = config.portalTitleKey ? t(config.portalTitleKey) : (config.portalName || "Dashboard");
    var errBox = UI.el("p", {
      className: "form-error" + (initialError ? "" : " hidden"),
      role: "alert",
      textContent: initialError || ""
    });

    var userInput = UI.el("input", {
      id: "auth-gate-username",
      type: "text",
      className: "input",
      autocomplete: "username",
      required: true,
      value: preservedUsername,
      placeholder: "admin"
    });

    var pwInput = UI.el("input", {
      id: "auth-gate-password",
      type: "password",
      className: "input",
      autocomplete: "current-password",
      required: true
    });

    var eyeBtn = UI.el("button", {
      type: "button",
      className: "input-password-toggle",
      "aria-label": t("common.show_password"),
      onClick: function () {
        var showing = pwInput.type === "text";
        pwInput.type = showing ? "password" : "text";
        eyeBtn.setAttribute("aria-label", t(showing ? "common.show_password" : "common.hide_password"));
        UI.clear(eyeBtn);
        eyeBtn.appendChild(UI.icon(showing ? "eye" : "eye-off", 16));
      }
    }, UI.icon("eye", 16));

    var submitBtn = UI.el("button", {
      type: "submit",
      className: "btn btn-accent btn-lg",
      textContent: t("auth_gate.submit")
    });

    function showErr(msg) {
      shellState.authGateError = msg || "";
      errBox.textContent = msg || "";
      errBox.classList.toggle("hidden", !msg);
    }

    async function completeAuth(res) {
      API.setAuth(res.access_token, res.user);
      var expected = config.expectedRoles;
      if (Array.isArray(expected) && expected.length > 0 && expected.indexOf(res.user.role) === -1) {
        window.location.href = API.portalForRole(res.user.role);
        return;
      }
      await bootAuthenticatedShell(root, config, res.user);
    }

    var form = UI.el("form", {
      className: "form-stack",
      onSubmit: async function (e) {
        e.preventDefault();
        showErr("");
        var username = userInput.value.trim();
        var password = pwInput.value;
        if (!username || !password) {
          showErr(t("error.validation"));
          return;
        }
        submitBtn.disabled = true;
        try {
          var res = await API.post("/api/v1/auth/login", { username: username, password: password });
          await completeAuth(res);
        } catch (err) {
          showErr(err && err.message ? err.message : t("error.generic"));
        } finally {
          submitBtn.disabled = false;
        }
      }
    }, [
      UI.el("div", { className: "form-field" }, [
        UI.el("label", { className: "form-label", htmlFor: "auth-gate-username", textContent: t("auth_gate.username") }),
        userInput
      ]),
      UI.el("div", { className: "form-field" }, [
        UI.el("label", { className: "form-label", htmlFor: "auth-gate-password", textContent: t("auth_gate.password") }),
        UI.el("div", { className: "input-password-wrap" }, [pwInput, eyeBtn])
      ]),
      errBox,
      submitBtn
    ]);

    var demoUsers = ["admin"];
    var demoRow = UI.el("div", { className: "demo-pills-row" }, demoUsers.map(function (uname) {
      return UI.el("button", {
        type: "button",
        className: "btn btn-outline btn-sm",
        textContent: uname,
        onClick: async function () {
          showErr("");
          try {
            var res = await API.post("/api/v1/auth/demo-login", { username: uname });
            await completeAuth(res);
          } catch (err) {
            userInput.value = uname;
            pwInput.value = DEMO_PASSWORDS[uname] || "";
            showErr(t("auth_gate.demo_fallback", { reason: err && err.message ? err.message : "403" }));
          }
        }
      });
    }));

    var redirectTarget = encodeURIComponent(window.location.pathname + window.location.search);

    var authGateLangToggle = UI.el("div", {
      className: "lang-toggle",
      role: "group",
      "aria-label": "Language",
      style: { alignSelf: "flex-end" }
    }, [
      UI.el("button", {
        type: "button",
        className: "lang-btn" + (currentLang === "vi" ? " active" : ""),
        "data-lang-btn": "vi",
        "aria-pressed": currentLang === "vi" ? "true" : "false",
        textContent: "VI",
        onClick: function () { if (I18N) I18N.setLang("vi"); }
      }),
      UI.el("button", {
        type: "button",
        className: "lang-btn" + (currentLang === "en" ? " active" : ""),
        "data-lang-btn": "en",
        "aria-pressed": currentLang === "en" ? "true" : "false",
        textContent: "EN",
        onClick: function () { if (I18N) I18N.setLang("en"); }
      })
    ]);

    var card = UI.el("div", { className: "auth-gate-card" }, [
      authGateLangToggle,
      UI.el("div", { className: "auth-gate-header" }, [
        UI.el("div", { className: "auth-gate-icon" }, UI.icon("lock", 20)),
        UI.el("div", null, [
          UI.el("h1", { style: { fontSize: "20px" }, textContent: t("auth_gate.title") }),
          UI.el("p", {
            className: "muted text-sm",
            style: { marginTop: "4px" },
            textContent: t("auth_gate.subtitle", { portal: portalLabel })
          })
        ])
      ]),
      form,
      UI.el("div", { className: "demo-pills-section" }, [
        UI.el("span", { className: "text-xs muted", textContent: t("auth_gate.demo_title") }),
        demoRow
      ]),
      UI.el("div", { className: "btn-group", style: { justifyContent: "space-between" } }, [
        UI.el("a", {
          href: "/login?redirect=" + redirectTarget,
          className: "btn btn-ghost btn-sm",
          textContent: t("auth_gate.full_login_link")
        }),
        UI.el("a", {
          href: "/",
          className: "btn btn-ghost btn-sm",
          textContent: t("common.back_home")
        })
      ])
    ]);

    root.appendChild(UI.el("div", { className: "auth-gate-wrap" }, card));
  }

  function closeMobileSidebar() {
    if (shellState.sidebarEl) shellState.sidebarEl.classList.remove("open");
    if (shellState.backdropEl) shellState.backdropEl.classList.remove("open");
  }

  function openMobileSidebar() {
    if (shellState.sidebarEl) shellState.sidebarEl.classList.add("open");
    if (shellState.backdropEl) shellState.backdropEl.classList.add("open");
  }

  function setFeedback(msg, kind) {
    var fb = shellState.feedbackEl;
    if (!fb) return;
    var UI = window.ECG_UI;
    UI.clear(fb);
    if (!msg) {
      fb.className = "notice-banner shell-feedback";
      return;
    }
    var iconName = kind === "ok" ? "check-circle" : kind === "error" ? "x-circle" : kind === "warn" ? "alert-triangle" : "info";
    fb.className = "notice-banner shell-feedback visible" + (kind === "error" ? " danger" : kind ? " " + kind : "");
    fb.appendChild(UI.icon(iconName, 18));
    fb.appendChild(UI.el("span", { textContent: String(msg) }));
  }

  function setWsStatus(status) {
    var pill = shellState.wsPillEl;
    var label = shellState.wsLabelEl;
    var dot = shellState.wsDotEl;
    if (!pill || !label || !dot) return;
    var t = getT();
    var s = status || "disconnected";
    pill.className = "ws-status-pill" + (s === "connected" ? " connected" : (s === "reconnecting" || s === "connecting") ? " reconnecting" : s === "unauthorized" ? " error" : "");
    dot.className = "status-dot" + (s === "connected" ? " live" : (s === "reconnecting" || s === "connecting") ? " warn" : s === "unauthorized" ? " danger" : "");
    label.textContent = t("ws." + s);
  }

  async function refreshNotificationsCount() {
    if (!window.ECG_API || !window.ECG_API.getToken() || !shellState.notifCountEl) return;
    try {
      var res = await window.ECG_API.get("/api/v1/notifications/count");
      var unread = Number(res && res.unread ? res.unread : 0);
      shellState.lastUnreadCount = unread;
      shellState.notifCountEl.textContent = unread > 99 ? "99+" : String(unread);
      shellState.notifCountEl.classList.toggle("zero", unread === 0);
      if (shellState.notifBtnEl) {
        var t = getT();
        shellState.notifBtnEl.setAttribute("title", unread > 99 ? String(unread) : t("common.notifications"));
      }
    } catch (_) {}
  }

  function setBadge(tabId, count) {
    var badge = shellState.navBadges[tabId];
    if (!badge) return;
    if (count === null || count === undefined || count === "" || count === 0) {
      badge.classList.add("hidden");
      badge.textContent = "";
      return;
    }
    badge.classList.remove("hidden");
    badge.textContent = String(count);
  }

  function getTabTitle(tab) {
    if (!tab) return "";
    if (tab.labelKey && window.ECG_I18N) return window.ECG_I18N.t(tab.labelKey);
    return tab.label || tab.id;
  }

  function setTab(tabId, opts) {
    var config = shellState.config;
    if (!config || !Array.isArray(config.tabs)) return;
    var target = config.tabs.find(function (tb) { return tb.id === tabId; }) || config.tabs[0];
    if (!target) return;

    // Each navigation owns its node; late responses can only update detached content.
    var nextContainer = window.ECG_UI.el("div", { id: "shell-tab-content" });
    shellState.tabContainer.replaceWith(nextContainer);
    shellState.tabContainer = nextContainer;
    shellState.activeTabId = target.id;
    Object.keys(shellState.navButtons).forEach(function (id) {
      var btn = shellState.navButtons[id];
      var active = id === target.id;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-current", active ? "page" : "false");
    });

    if (shellState.topbarTitleEl) {
      shellState.topbarTitleEl.textContent = getTabTitle(target);
    }
    if (shellState.pageTitleEl) shellState.pageTitleEl.textContent = getTabTitle(target);
    if (shellState.pageDescriptionEl) shellState.pageDescriptionEl.textContent = target.descriptionKey ? getT()(target.descriptionKey) : "";
    shellState.root.dataset.activeTab = target.id;

    if (!opts || opts.updateUrl !== false) {
      try {
        var nextUrl = new URL(window.location.href);
        nextUrl.searchParams.set("tab", target.id);
        window.history.replaceState(null, "", nextUrl.pathname + nextUrl.search + nextUrl.hash);
      } catch (_) {}
    }

    closeMobileSidebar();

    if (typeof config.onTabChange === "function" && shellState.tabContainer) {
      config.onTabChange(target.id, shellState.tabContainer, Boolean(opts && opts.forceRefresh));
    }
  }

  async function changePassword(currentPassword, newPassword) {
    var API = window.ECG_API;
    var WS = window.ECG_WS;
    await API.post("/api/v1/auth/change-password", {
      current_password: currentPassword,
      new_password: newPassword
    });
    API.clearAuth();
    if (WS) WS.close();
    window.location.href = "/login?notice=password_changed";
  }

  function renderChangePasswordCard() {
    var UI = window.ECG_UI;
    var API = window.ECG_API;
    var t = getT();

    var curInput = UI.el("input", { type: "password", className: "input", autocomplete: "current-password", required: true });
    var newInput = UI.el("input", { type: "password", className: "input", autocomplete: "new-password", required: true });
    var confirmInput = UI.el("input", { type: "password", className: "input", autocomplete: "new-password", required: true });
    var errEl = UI.el("p", { className: "form-error hidden", role: "alert" });
    var submitBtn = UI.el("button", { type: "submit", className: "btn btn-primary", textContent: t("password.submit") });

    var form = UI.el("form", {
      className: "form-stack",
      onSubmit: async function (e) {
        e.preventDefault();
        errEl.classList.add("hidden");
        var curVal = curInput.value;
        var nextVal = newInput.value;
        var confVal = confirmInput.value;
        var bytes = API.utf8ByteLength(nextVal);
        if (bytes < 8 || bytes > 72) {
          errEl.textContent = t("password.length_err");
          errEl.classList.remove("hidden");
          return;
        }
        if (nextVal !== confVal) {
          errEl.textContent = t("password.mismatch");
          errEl.classList.remove("hidden");
          return;
        }
        submitBtn.disabled = true;
        try {
          await changePassword(curVal, nextVal);
        } catch (err) {
          errEl.textContent = err && err.message ? err.message : t("error.generic");
          errEl.classList.remove("hidden");
          submitBtn.disabled = false;
        }
      }
    }, [
      UI.el("div", { className: "form-grid-3" }, [
        UI.el("div", { className: "form-field" }, [
          UI.el("label", { className: "form-label", textContent: t("password.current") }),
          curInput
        ]),
        UI.el("div", { className: "form-field" }, [
          UI.el("label", { className: "form-label", textContent: t("password.next") }),
          newInput
        ]),
        UI.el("div", { className: "form-field" }, [
          UI.el("label", { className: "form-label", textContent: t("password.confirm") }),
          confirmInput
        ])
      ]),
      errEl,
      UI.el("div", { className: "btn-group" }, submitBtn)
    ]);

    return UI.el("div", { className: "card" }, [
      UI.el("div", { className: "card-header" }, [
        UI.el("h3", { className: "card-title", textContent: t("password.title") })
      ]),
      UI.el("p", { className: "muted text-sm", style: { marginBottom: "16px" }, textContent: t("password.desc") }),
      form
    ]);
  }

  function openChangePasswordModal() {
    var UI = window.ECG_UI;
    var t = getT();
    var card = renderChangePasswordCard();
    // Unwrap card styling inside modal
    UI.openModal({
      title: t("password.title"),
      body: card
    });
  }

  async function logout() {
    var API = window.ECG_API;
    var WS = window.ECG_WS;
    if (API && API.getToken()) {
      try {
        await API.post("/api/v1/auth/logout", {});
      } catch (_) {}
      API.clearAuth();
    }
    if (WS) WS.close();
    window.location.href = "/login";
  }

  function buildSidebar(config, user) {
    var UI = window.ECG_UI;
    var I18N = window.ECG_I18N;
    var t = getT();

    var closeBtn = UI.el("button", {
      type: "button",
      className: "sidebar-close-btn",
      "aria-label": t("nav.menu_close"),
      onClick: closeMobileSidebar
    }, UI.icon("x", 18));
    shellState.closeBtnEl = closeBtn;

    var brandMark = UI.el("span", { className: "brand-mark-box" }, UI.icon("heart-pulse", 18));
    var brandLink = UI.el("a", { href: "/", className: "navbar-brand" }, [
      brandMark,
      UI.el("span", { className: "brand-text" }, [
        UI.el("span", { className: "brand-title", "data-i18n": "nav.brand_title", textContent: t("nav.brand_title") }),
        UI.el("span", { className: "brand-subtitle", "data-i18n": "nav.brand_sub", textContent: t("nav.brand_sub") })
      ])
    ]);

    var roleBadge = UI.el("span", {
      className: "badge badge-primary",
      textContent: I18N ? I18N.fmtStatus(user.role) : user.role
    });
    shellState.roleBadgeEl = roleBadge;

    var roleExtras = [roleBadge];
    if (user.role === "viewer") {
      var readonlyBadge = UI.el("span", {
        className: "badge badge-neutral",
        textContent: I18N && I18N.getLang() === "vi" ? "Chỉ xem" : "Read-only"
      });
      shellState.readonlyBadgeEl = readonlyBadge;
      roleExtras.push(readonlyBadge);
    } else {
      shellState.readonlyBadgeEl = null;
    }

    var navEl = UI.el("nav", { className: "sidebar-nav", "aria-label": config.portalName || "Portal navigation" });
    shellState.navButtons = {};
    shellState.navBadges = {};

    var groupsOrder = [];
    var groupsMap = {};
    (config.tabs || []).forEach(function (tab) {
      var gk = tab.groupKey || tab.group || "__default__";
      if (!groupsMap[gk]) {
        groupsMap[gk] = { key: tab.groupKey, label: tab.group, items: [] };
        groupsOrder.push(gk);
      }
      groupsMap[gk].items.push(tab);
    });

    groupsOrder.forEach(function (gk) {
      var grp = groupsMap[gk];
      if (gk !== "__default__") {
        var grpLabelText = grp.key ? t(grp.key) : grp.label;
        navEl.appendChild(UI.el("div", {
          className: "sidebar-group-label",
          dataset: grp.key ? { i18nGroupKey: grp.key } : {},
          textContent: grpLabelText
        }));
      }
      var listEl = UI.el("div", { className: "sidebar-nav-list" });
      grp.items.forEach(function (tab) {
        var badgeEl = UI.el("span", {
          className: "sidebar-item-badge" + (tab.badge ? "" : " hidden"),
          textContent: tab.badge ? String(tab.badge) : ""
        });
        var labelEl = UI.el("span", {
          className: "sidebar-item-label",
          textContent: getTabTitle(tab)
        });
        var btn = UI.el("button", {
          type: "button",
          className: "sidebar-nav-item",
          dataset: { tabId: tab.id },
          onClick: function () { setTab(tab.id); }
        }, [
          UI.el("span", { className: "sidebar-icon-box" }, UI.icon(tab.icon || "activity", 18)),
          labelEl,
          badgeEl
        ]);
        shellState.navButtons[tab.id] = btn;
        shellState.navBadges[tab.id] = badgeEl;
        listEl.appendChild(btn);
      });
      navEl.appendChild(listEl);
    });

    var userMetaEl = UI.el("div", {
      className: "sidebar-user-meta",
      textContent: "@" + user.username + " · " + (I18N ? I18N.fmtStatus(user.role) : user.role)
    });
    shellState.userMetaEl = userMetaEl;

    var footerEl = UI.el("div", { className: "sidebar-footer" }, [
      UI.el("a", { href: "/guide", className: "sidebar-guide" }, [
        UI.icon("file-text", 16),
        UI.el("span", { "data-i18n": "shell.guide", textContent: t("shell.guide") }),
        UI.icon("external-link", 14)
      ]),
      UI.el("div", { className: "sidebar-user-card" }, [
        UI.el("span", { className: "user-avatar", textContent: UI.getInitials(user.full_name, user.username) }),
        UI.el("div", { className: "sidebar-user-info" }, [
          UI.el("div", { className: "sidebar-user-name", textContent: user.full_name || user.username }),
          userMetaEl
        ])
      ]),
      UI.el("div", { className: "sidebar-footer-actions" }, [
        UI.el("button", {
          type: "button",
          className: "btn btn-outline btn-sm",
          "data-i18n": "common.change_password",
          textContent: t("common.change_password"),
          onClick: openChangePasswordModal
        }),
        UI.el("button", {
          type: "button",
          className: "btn btn-ghost btn-sm",
          "data-i18n": "nav.logout",
          textContent: t("nav.logout"),
          onClick: logout
        })
      ])
    ]);

    return UI.el("aside", { className: "app-sidebar", id: "app-sidebar" }, [
      UI.el("div", { className: "sidebar-header" }, [
        UI.el("div", { className: "sidebar-brand-row" }, [brandLink, closeBtn]),
        UI.el("div", { className: "sidebar-role-row" }, roleExtras)
      ]),
      navEl,
      footerEl
    ]);
  }

  function buildTopbar(config) {
    var UI = window.ECG_UI;
    var I18N = window.ECG_I18N;
    var t = getT();
    var currentLang = I18N ? I18N.getLang() : "vi";

    var menuBtn = UI.el("button", {
      type: "button",
      className: "topbar-menu-btn",
      "aria-label": t("nav.menu_open"),
      onClick: openMobileSidebar
    }, UI.icon("menu", 20));
    shellState.menuBtnEl = menuBtn;

    var titleEl = UI.el("h1", { className: "topbar-title", textContent: "" });
    var subText = config.portalSubtitleKey ? t(config.portalSubtitleKey) : (config.portalSubtitle || "");
    var subtitleEl = subText
      ? UI.el("div", {
          className: "topbar-subtitle",
          "data-i18n": config.portalSubtitleKey || null,
          textContent: subText
        })
      : null;

    shellState.topbarTitleEl = titleEl;

    var wsDot = UI.el("span", { className: "status-dot" });
    var wsLabel = UI.el("span", { className: "ws-status-label", textContent: t("ws.disconnected") });
    var wsPill = UI.el("span", { className: "ws-status-pill" }, [wsDot, wsLabel]);
    shellState.wsPillEl = wsPill;
    shellState.wsDotEl = wsDot;
    shellState.wsLabelEl = wsLabel;

    var notifCount = UI.el("span", { className: "notif-count zero", textContent: "0" });
    shellState.notifCountEl = notifCount;

    var notifBtn = UI.el("button", {
      type: "button",
      className: "notif-btn",
      "aria-label": t("common.notifications"),
      title: t("common.notifications"),
      onClick: function () {
        if (typeof config.onNotificationClick === "function") {
          config.onNotificationClick();
          return;
        }
        var targetTab = config.notificationsTabId || "assistant";
        var hasTarget = (config.tabs || []).some(function (tb) { return tb.id === targetTab; });
        if (hasTarget) setTab(targetTab);
      }
    }, [UI.icon("bell", 16), notifCount]);
    shellState.notifBtnEl = notifBtn;

    var btnVi = UI.el("button", {
      type: "button",
      className: "lang-btn" + (currentLang === "vi" ? " active" : ""),
      "data-lang-btn": "vi",
      textContent: "VI",
      onClick: function () { if (I18N) I18N.setLang("vi"); }
    });
    var btnEn = UI.el("button", {
      type: "button",
      className: "lang-btn" + (currentLang === "en" ? " active" : ""),
      "data-lang-btn": "en",
      textContent: "EN",
      onClick: function () { if (I18N) I18N.setLang("en"); }
    });

    var refreshBtn = UI.el("button", {
      id: "shell-refresh-btn",
      type: "button",
      className: "btn btn-outline btn-sm",
      "aria-label": t("common.refresh"),
      title: t("common.refresh"),
      onClick: async function () {
        refreshBtn.disabled = true;
        try {
          if (typeof config.onRefresh === "function") {
            await config.onRefresh(shellState.activeTabId);
          } else {
            setTab(shellState.activeTabId, { forceRefresh: true, updateUrl: false });
          }
          await refreshNotificationsCount();
        } catch (err) {
          UI.toast(err.message || t("error.generic"), "error");
        } finally {
          refreshBtn.disabled = false;
        }
      }
    }, [
      UI.icon("refresh", 15),
      UI.el("span", {
        className: "refresh-btn-label",
        "data-i18n": "common.refresh",
        textContent: t("common.refresh")
      })
    ]);
    shellState.refreshBtnEl = refreshBtn;

    return UI.el("header", { className: "app-topbar" }, [
      UI.el("div", { className: "topbar-left" }, [
        menuBtn,
        UI.el("div", { className: "topbar-title-group" }, [titleEl, subtitleEl])
      ]),
      UI.el("div", { className: "topbar-right" }, [
        wsPill,
        notifBtn,
        UI.el("div", { className: "lang-toggle", role: "group", "aria-label": "Language" }, [btnVi, btnEn]),
        refreshBtn
      ])
    ]);
  }

  async function bootAuthenticatedShell(root, config, user) {
    var UI = window.ECG_UI;
    var WS = window.ECG_WS;
    shellState.user = user;
    shellState.config = config;
    shellState.root = root;

    UI.clear(root);

    var backdrop = UI.el("div", {
      className: "sidebar-backdrop",
      onClick: closeMobileSidebar
    });
    var sidebar = buildSidebar(config, user);
    var topbar = buildTopbar(config);
    var feedback = UI.el("div", {
      id: "shell-feedback",
      className: "notice-banner shell-feedback",
      role: "status",
      "aria-live": "polite"
    });
    var tabContainer = UI.el("div", { id: "shell-tab-content" });
    var pageTitle = UI.el("h2", { className: "workspace-title" });
    var pageDescription = UI.el("p", { className: "workspace-description" });
    shellState.pageTitleEl = pageTitle;
    shellState.pageDescriptionEl = pageDescription;

    shellState.sidebarEl = sidebar;
    shellState.backdropEl = backdrop;
    shellState.feedbackEl = feedback;
    shellState.tabContainer = tabContainer;

    var mainArea = UI.el("div", { className: "app-main" }, [
      topbar,
      UI.el("div", { className: "app-content" }, [
        UI.el("div", { className: "workspace-heading" }, [
          UI.el("div", null, [pageTitle, pageDescription]),
          UI.el("span", { className: "research-label", "data-i18n": "shell.research", textContent: getT()("shell.research") }, null)
        ]),
        feedback,
        tabContainer,
        UI.el("p", { className: "workspace-disclaimer", "data-i18n": "shell.disclaimer", textContent: getT()("shell.disclaimer") })
      ])
    ]);

    root.appendChild(UI.el("div", { className: "app-shell" }, [backdrop, sidebar, mainArea]));

    if (window.ECG_I18N) {
      window.ECG_I18N.applyI18n(root);
    }

    if (WS) {
      if (shellState.wsUnsubStatus) shellState.wsUnsubStatus();
      shellState.wsUnsubStatus = WS.on("status", function (st) {
        setWsStatus(st && st.status ? st.status : "disconnected");
      });
      setWsStatus(WS.getStatus());
      WS.connect();
    }

    refreshNotificationsCount();

    var urlParams = new URLSearchParams(window.location.search);
    var requestedTab = urlParams.get("tab");
    var validInitial = (config.tabs || []).some(function (tb) { return tb.id === requestedTab; })
      ? requestedTab
      : ((config.tabs && config.tabs[0]) ? config.tabs[0].id : "");

    if (typeof config.onReady === "function") {
      await config.onReady(user, {
        setTab: setTab,
        setBadge: setBadge,
        setFeedback: setFeedback,
        refreshNotificationsCount: refreshNotificationsCount,
        tabContainer: tabContainer
      });
    }

    if (validInitial) {
      setTab(validInitial, { updateUrl: Boolean(requestedTab) });
    }
  }

  async function init(config) {
    var cfg = config || {};
    var root = typeof cfg.container === "string"
      ? document.getElementById(cfg.container)
      : (cfg.container || document.getElementById(cfg.containerId || "dashboard-shell-root"));
    if (!root) return;

    shellState.config = cfg;
    shellState.root = root;

    var API = window.ECG_API;
    var token = API ? API.getToken() : "";
    if (!token) {
      renderAuthGate(root, cfg);
      return;
    }

    try {
      var user = await API.get("/api/v1/auth/me");
      API.setUser(user);
      var expected = cfg.expectedRoles;
      if (Array.isArray(expected) && expected.length > 0 && expected.indexOf(user.role) === -1) {
        window.location.href = API.portalForRole(user.role);
        return;
      }
      await bootAuthenticatedShell(root, cfg, user);
    } catch (err) {
      API.clearAuth();
      renderAuthGate(root, cfg, err && err.message ? err.message : "");
    }
  }

  window.addEventListener("ecg:langchange", function () {
    if (!shellState.config || !shellState.root) return;
    if (!shellState.user) {
      renderAuthGate(shellState.root, shellState.config, shellState.authGateError);
      return;
    }
    var I18N = window.ECG_I18N;
    var t = getT();
    var user = shellState.user;

    // Re-translate [data-i18n] nodes in shell chrome (subtitle, brand, refresh label, sidebar footer)
    if (I18N) {
      I18N.applyI18n(shellState.root);
    }

    // Re-translate sidebar tab labels, group labels, WS pill, and topbar title
    (shellState.config.tabs || []).forEach(function (tab) {
      var btn = shellState.navButtons[tab.id];
      if (!btn) return;
      var labelSpan = btn.querySelector(".sidebar-item-label");
      if (labelSpan) labelSpan.textContent = getTabTitle(tab);
      if (tab.id === shellState.activeTabId && shellState.topbarTitleEl) {
        shellState.topbarTitleEl.textContent = getTabTitle(tab);
        shellState.pageTitleEl.textContent = getTabTitle(tab);
        shellState.pageDescriptionEl.textContent = tab.descriptionKey ? t(tab.descriptionKey) : "";
      }
    });
    if (shellState.sidebarEl) {
      shellState.sidebarEl.querySelectorAll("[data-i18n-group-key]").forEach(function (node) {
        node.textContent = t(node.getAttribute("data-i18n-group-key"));
      });
    }
    if (shellState.roleBadgeEl) {
      shellState.roleBadgeEl.textContent = I18N ? I18N.fmtStatus(user.role) : user.role;
    }
    if (shellState.readonlyBadgeEl) {
      shellState.readonlyBadgeEl.textContent = I18N && I18N.getLang() === "vi" ? "Chỉ xem" : "Read-only";
    }
    if (shellState.userMetaEl) {
      shellState.userMetaEl.textContent = "@" + user.username + " · " + (I18N ? I18N.fmtStatus(user.role) : user.role);
    }
    if (shellState.menuBtnEl) {
      shellState.menuBtnEl.setAttribute("aria-label", t("nav.menu_open"));
    }
    if (shellState.closeBtnEl) {
      shellState.closeBtnEl.setAttribute("aria-label", t("nav.menu_close"));
    }
    if (shellState.notifBtnEl) {
      shellState.notifBtnEl.setAttribute("aria-label", t("common.notifications"));
      shellState.notifBtnEl.setAttribute(
        "title",
        shellState.lastUnreadCount > 99 ? String(shellState.lastUnreadCount) : t("common.notifications")
      );
    }
    if (shellState.refreshBtnEl) {
      shellState.refreshBtnEl.setAttribute("aria-label", t("common.refresh"));
      shellState.refreshBtnEl.setAttribute("title", t("common.refresh"));
    }
    if (window.ECG_WS) {
      setWsStatus(window.ECG_WS.getStatus());
    }
  });

  window.addEventListener("ecg:unauthorized", function () {
    if (window.ECG_WS) window.ECG_WS.close();
    if (shellState.root && shellState.config) {
      var msg = getT()("error.unauthorized");
      renderAuthGate(shellState.root, shellState.config, msg);
    }
  });

  window.ECG_SHELL = {
    init: init,
    setTab: setTab,
    getActiveTab: function () { return shellState.activeTabId; },
    getTabContainer: function () { return shellState.tabContainer; },
    getUser: function () { return shellState.user; },
    setBadge: setBadge,
    setFeedback: setFeedback,
    refreshNotificationsCount: refreshNotificationsCount,
    setWsStatus: setWsStatus,
    changePassword: changePassword,
    openChangePasswordModal: openChangePasswordModal,
    renderChangePasswordCard: renderChangePasswordCard,
    logout: logout
  };
})();
