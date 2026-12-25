(function () {
  "use strict";

  var TOKEN_KEY = "ecg_access_token";
  var USER_KEY = "ecg_user";
  var unauthorizedListeners = [];

  function getToken() {
    var tok = "";
    try {
      tok = sessionStorage.getItem(TOKEN_KEY) || "";
    } catch (_) {}
    if (!tok) {
      try {
        tok = localStorage.getItem(TOKEN_KEY) || "";
        if (tok) {
          sessionStorage.setItem(TOKEN_KEY, tok);
        }
      } catch (_) {}
    }
    return tok;
  }

  function setToken(token) {
    var clean = token ? String(token) : "";
    try {
      if (clean) {
        sessionStorage.setItem(TOKEN_KEY, clean);
        localStorage.setItem(TOKEN_KEY, clean);
      } else {
        sessionStorage.removeItem(TOKEN_KEY);
        localStorage.removeItem(TOKEN_KEY);
      }
    } catch (_) {}
    return clean;
  }

  function getUser() {
    var raw = "";
    try {
      raw = sessionStorage.getItem(USER_KEY) || localStorage.getItem(USER_KEY) || "";
    } catch (_) {}
    if (!raw) return null;
    try {
      return JSON.parse(raw);
    } catch (_) {
      return null;
    }
  }

  function setUser(user) {
    try {
      if (user && typeof user === "object") {
        var json = JSON.stringify(user);
        sessionStorage.setItem(USER_KEY, json);
        localStorage.setItem(USER_KEY, json);
      } else {
        sessionStorage.removeItem(USER_KEY);
        localStorage.removeItem(USER_KEY);
      }
    } catch (_) {}
    return user || null;
  }

  function setAuth(token, user) {
    setToken(token);
    if (user !== undefined) {
      setUser(user);
    }
    window.dispatchEvent(new CustomEvent("ecg:authchange", { detail: { user: user || null } }));
  }

  function clearAuth() {
    setToken("");
    setUser(null);
    window.dispatchEvent(new CustomEvent("ecg:authchange", { detail: { user: null } }));
  }

  function portalForRole(role) {
    return role === "admin" || role === "monitor" ? "/dashboard" : "/login?notice=operator_required";
  }

  function onUnauthorized(fn) {
    if (typeof fn === "function") {
      unauthorizedListeners.push(fn);
    }
    return function unsubscribe() {
      var idx = unauthorizedListeners.indexOf(fn);
      if (idx >= 0) unauthorizedListeners.splice(idx, 1);
    };
  }

  function formatFastApiDetail(detail, status) {
    if (!detail) return "HTTP " + status;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      return detail
        .map(function (item) {
          if (typeof item === "string") return item;
          if (item && typeof item === "object") {
            var loc = Array.isArray(item.loc)
              ? item.loc.filter(function (part) { return part !== "body"; }).join(".")
              : "";
            var msg = item.msg || JSON.stringify(item);
            return loc ? loc + ": " + msg : msg;
          }
          return String(item);
        })
        .join("; ");
    }
    if (typeof detail === "object") {
      return detail.message || JSON.stringify(detail);
    }
    return String(detail);
  }

  async function request(path, opts) {
    var options = Object.assign({ method: "GET" }, opts || {});
    var headers = Object.assign({}, options.headers || {});
    var token = options.auth === false ? "" : getToken();

    if (token) {
      headers["Authorization"] = "Bearer " + token;
    }

    var fetchOpts = {
      method: options.method,
      headers: headers,
      signal: options.signal
    };

    if (options.body !== undefined) {
      if (options.body instanceof FormData || typeof options.body === "string") {
        fetchOpts.body = options.body;
      } else {
        headers["Content-Type"] = headers["Content-Type"] || "application/json";
        fetchOpts.body = JSON.stringify(options.body);
      }
    }

    var res;
    try {
      res = await fetch(path, fetchOpts);
    } catch (networkErr) {
      var netMsg = window.ECG_I18N ? window.ECG_I18N.t("error.network") : "Unable to reach the server";
      var errNet = new Error(netMsg);
      errNet.status = 0;
      errNet.cause = networkErr;
      throw errNet;
    }

    var isLoginPath = path.indexOf("/auth/login") !== -1 || path.indexOf("/auth/demo-login") !== -1;
    if (res.status === 401 && token && !options.skipAuthClear && !isLoginPath) {
      clearAuth();
      unauthorizedListeners.slice().forEach(function (cb) {
        try { cb(); } catch (_) {}
      });
      window.dispatchEvent(new CustomEvent("ecg:unauthorized"));
      var unauthMsg = window.ECG_I18N ? window.ECG_I18N.t("error.unauthorized") : "Session expired or revoked";
      var unauthErr = new Error(unauthMsg);
      unauthErr.status = 401;
      throw unauthErr;
    }

    var ct = res.headers.get("content-type") || "";
    var data = null;
    if (res.status !== 204) {
      if (ct.indexOf("application/json") !== -1) {
        try {
          data = await res.json();
        } catch (_) {
          data = null;
        }
      } else {
        data = await res.text();
      }
    }

    if (!res.ok) {
      var detailMsg = data && typeof data === "object" && data.detail !== undefined
        ? formatFastApiDetail(data.detail, res.status)
        : (typeof data === "string" && data.trim() ? data.trim() : "HTTP " + res.status);
      var err = new Error(detailMsg);
      err.status = res.status;
      err.data = data;
      throw err;
    }

    return data;
  }

  async function downloadBlob(path, filename, expectedMime) {
    var headers = {};
    var token = getToken();
    if (token) {
      headers["Authorization"] = "Bearer " + token;
    }
    var res = await fetch(path, { headers: headers });
    if (res.status === 401 && token) {
      clearAuth();
      window.dispatchEvent(new CustomEvent("ecg:unauthorized"));
    }
    if (!res.ok) {
      var msg = "HTTP " + res.status;
      try {
        var json = await res.json();
        if (json && json.detail) msg = formatFastApiDetail(json.detail, res.status);
      } catch (_) {}
      var err = new Error(msg);
      err.status = res.status;
      throw err;
    }
    var ct = res.headers.get("content-type") || "";
    if (expectedMime && ct.indexOf(expectedMime) === -1) {
      throw new Error("Unexpected content-type: " + ct);
    }
    var blob = await res.blob();
    var url = URL.createObjectURL(blob);
    var anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename || "download";
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    setTimeout(function () {
      URL.revokeObjectURL(url);
    }, 1500);
  }

  function toInt(val) {
    if (val === null || val === undefined || val === "") return null;
    if (typeof val === "number") {
      return Number.isInteger(val) ? val : null;
    }
    var trimmed = String(val).trim();
    if (!trimmed || !/^-?\d+$/.test(trimmed)) return null;
    var parsed = parseInt(trimmed, 10);
    return Number.isInteger(parsed) ? parsed : null;
  }

  function toFloat(val) {
    if (val === null || val === undefined || val === "") return null;
    var num = typeof val === "number" ? val : Number(String(val).trim());
    return Number.isFinite(num) ? num : null;
  }

  function toBool(val) {
    if (typeof val === "boolean") return val;
    if (typeof val === "string") {
      var s = val.trim().toLowerCase();
      if (s === "true" || s === "1") return true;
      if (s === "false" || s === "0" || s === "") return false;
    }
    return Boolean(val);
  }

  function omitEmpty(obj, nullableKeys) {
    var nullableSet = {};
    if (Array.isArray(nullableKeys)) {
      nullableKeys.forEach(function (k) { nullableSet[k] = true; });
    }
    var out = {};
    if (!obj || typeof obj !== "object") return out;
    Object.keys(obj).forEach(function (key) {
      var val = obj[key];
      if (val === undefined) return;
      if (val === null || (typeof val === "string" && val.trim() === "")) {
        if (nullableSet[key]) {
          out[key] = null;
        }
        return;
      }
      out[key] = typeof val === "string" ? val.trim() : val;
    });
    return out;
  }

  function utf8ByteLength(str) {
    if (!str) return 0;
    if (window.TextEncoder) {
      return new TextEncoder().encode(String(str)).length;
    }
    return unescape(encodeURIComponent(String(str))).length;
  }

  function isValidUsername(str) {
    return typeof str === "string" && /^[A-Za-z0-9_.-]+$/.test(str) && str.length >= 1 && str.length <= 64;
  }

  function newOperationId(prefix) {
    var p = prefix || "op";
    if (window.crypto && typeof crypto.randomUUID === "function") {
      return p + "-" + crypto.randomUUID();
    }
    return p + "-" + Date.now() + "-" + Math.random().toString(36).slice(2, 10);
  }

  window.ECG_API = {
    TOKEN_KEY: TOKEN_KEY,
    USER_KEY: USER_KEY,
    getToken: getToken,
    setToken: setToken,
    getUser: getUser,
    setUser: setUser,
    setAuth: setAuth,
    clearAuth: clearAuth,
    portalForRole: portalForRole,
    onUnauthorized: onUnauthorized,
    request: request,
    get: function (path, opts) { return request(path, Object.assign({}, opts, { method: "GET" })); },
    post: function (path, body, opts) { return request(path, Object.assign({}, opts, { method: "POST", body: body })); },
    patch: function (path, body, opts) { return request(path, Object.assign({}, opts, { method: "PATCH", body: body })); },
    put: function (path, body, opts) { return request(path, Object.assign({}, opts, { method: "PUT", body: body })); },
    del: function (path, opts) { return request(path, Object.assign({}, opts, { method: "DELETE" })); },
    downloadBlob: downloadBlob,
    toInt: toInt,
    toFloat: toFloat,
    toBool: toBool,
    omitEmpty: omitEmpty,
    utf8ByteLength: utf8ByteLength,
    isValidUsername: isValidUsername,
    newOperationId: newOperationId
  };
})();
