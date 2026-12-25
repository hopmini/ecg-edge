(function () {
  "use strict";

  var socket = null;
  var pingTimer = null;
  var reconnectTimer = null;
  var retryMs = 1500;
  var manuallyClosed = false;
  var currentStatus = "disconnected";
  var listeners = {
    authenticated: [],
    ecg_preview: [],
    alert: [],
    metric: [],
    status: [],
    message: []
  };

  function emit(type, payload) {
    var list = listeners[type];
    if (Array.isArray(list)) {
      list.slice().forEach(function (fn) {
        try { fn(payload); } catch (_) {}
      });
    }
    window.dispatchEvent(new CustomEvent("ecg:ws:" + type, { detail: payload }));
  }

  function setStatus(nextStatus, meta) {
    currentStatus = nextStatus;
    emit("status", Object.assign({ status: nextStatus }, meta || {}));
  }

  function clearTimers() {
    if (pingTimer) {
      clearInterval(pingTimer);
      pingTimer = null;
    }
    if (reconnectTimer) {
      clearTimeout(reconnectTimer);
      reconnectTimer = null;
    }
  }

  function startPing() {
    if (pingTimer) clearInterval(pingTimer);
    pingTimer = setInterval(function () {
      if (socket && socket.readyState === WebSocket.OPEN) {
        try {
          socket.send("ping");
        } catch (_) {}
      }
    }, 25000);
  }

  function connect() {
    var token = window.ECG_API ? window.ECG_API.getToken() : "";
    if (!token) {
      setStatus("disconnected");
      return null;
    }
    if (socket && (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING)) {
      return socket;
    }

    manuallyClosed = false;
    if (reconnectTimer) {
      clearTimeout(reconnectTimer);
      reconnectTimer = null;
    }

    var proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    var url = proto + "//" + window.location.host + "/ws/ecg";
    setStatus("connecting");

    try {
      socket = new WebSocket(url);
    } catch (_) {
      setStatus("disconnected");
      return null;
    }

    var activeSocket = socket;

    activeSocket.onopen = function () {
      if (socket !== activeSocket) return;
      retryMs = 1500;
      var latestToken = window.ECG_API ? window.ECG_API.getToken() : token;
      if (!latestToken) {
        close();
        return;
      }
      try {
        activeSocket.send(JSON.stringify({ type: "auth", token: latestToken }));
      } catch (_) {}
      startPing();
    };

    activeSocket.onmessage = function (event) {
      if (socket !== activeSocket) return;
      var msg = null;
      try {
        msg = JSON.parse(event.data);
      } catch (_) {
        return;
      }
      if (!msg || typeof msg !== "object") return;
      if (msg.type === "authenticated") {
        setStatus("connected");
        emit("authenticated", msg);
      } else if (msg.type === "ecg_preview") {
        emit("ecg_preview", msg.data || msg);
      } else if (msg.type === "alert") {
        emit("alert", msg.data || msg);
      } else if (msg.type === "metric") {
        emit("metric", msg.data || msg);
      }
      emit("message", msg);
    };

    activeSocket.onerror = function () {
      if (socket !== activeSocket) return;
      if (currentStatus === "connecting") {
        setStatus("reconnecting");
      }
    };

    activeSocket.onclose = function (event) {
      if (pingTimer) {
        clearInterval(pingTimer);
        pingTimer = null;
      }
      if (socket === activeSocket) {
        socket = null;
      }

      if (event && event.code === 4401) {
        manuallyClosed = true;
        clearTimers();
        if (window.ECG_API) {
          window.ECG_API.clearAuth();
        }
        setStatus("unauthorized", { code: 4401 });
        window.dispatchEvent(new CustomEvent("ecg:unauthorized", { detail: { code: 4401 } }));
        return;
      }

      var hasToken = Boolean(window.ECG_API && window.ECG_API.getToken());
      if (!manuallyClosed && hasToken) {
        setStatus("reconnecting", { code: event ? event.code : 0 });
        var delay = retryMs;
        retryMs = Math.min(Math.round(retryMs * 1.6), 15000);
        reconnectTimer = setTimeout(function () {
          connect();
        }, delay);
      } else {
        setStatus("disconnected", { code: event ? event.code : 0 });
      }
    };

    return activeSocket;
  }

  function close() {
    manuallyClosed = true;
    clearTimers();
    if (socket) {
      var wsToClose = socket;
      socket = null;
      try {
        wsToClose.close(1000, "client_close");
      } catch (_) {}
    }
    setStatus("disconnected");
  }

  function on(type, fn) {
    if (!listeners[type]) listeners[type] = [];
    if (typeof fn === "function" && listeners[type].indexOf(fn) === -1) {
      listeners[type].push(fn);
    }
    return function unsubscribe() {
      off(type, fn);
    };
  }

  function off(type, fn) {
    var list = listeners[type];
    if (!Array.isArray(list)) return;
    var idx = list.indexOf(fn);
    if (idx >= 0) list.splice(idx, 1);
  }

  function getStatus() {
    return currentStatus;
  }

  window.ECG_WS = {
    connect: connect,
    close: close,
    on: on,
    off: off,
    getStatus: getStatus
  };
})();
