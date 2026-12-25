(function () {
  "use strict";

  var REDUCED_MOTION_QUERY = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;

  function prefersReducedMotion() {
    return Boolean(REDUCED_MOTION_QUERY && REDUCED_MOTION_QUERY.matches);
  }

  function formatReadout(val, suffix) {
    if (val === null || val === undefined || val === "" || Number.isNaN(Number(val))) {
      return "--";
    }
    var n = Number(val);
    var formatted = Number.isInteger(n) ? String(n) : n.toFixed(1);
    return suffix ? formatted + " " + suffix : formatted;
  }

  function drawCalibratedGrid(ctx, w, h) {
    ctx.fillStyle = "#10252C";
    ctx.fillRect(0, 0, w, h);

    // Minor ECG grid (12px)
    ctx.strokeStyle = "rgba(104, 213, 190, 0.06)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (var x = 0; x < w; x += 12) {
      ctx.moveTo(x + 0.5, 0);
      ctx.lineTo(x + 0.5, h);
    }
    for (var y = 0; y < h; y += 12) {
      ctx.moveTo(0, y + 0.5);
      ctx.lineTo(w, y + 0.5);
    }
    ctx.stroke();

    // Major ECG grid (60px = 5 minor boxes)
    ctx.strokeStyle = "rgba(104, 213, 190, 0.14)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (var mx = 0; mx < w; mx += 60) {
      ctx.moveTo(mx + 0.5, 0);
      ctx.lineTo(mx + 0.5, h);
    }
    for (var my = 0; my < h; my += 60) {
      ctx.moveTo(0, my + 0.5);
      ctx.lineTo(w, my + 0.5);
    }
    ctx.stroke();
  }

  function drawOverlays(ctx, w, h, opts) {
    var sr = opts.sampleRateHz || 360;
    var unit = opts.unit || "mV";
    var samplesLen = Array.isArray(opts.samples) ? opts.samples.length : 0;
    var durationSec = samplesLen > 1 ? (samplesLen / sr).toFixed(1) + "s" : "--";

    ctx.font = '500 11px "Inter", sans-serif';
    ctx.textBaseline = "top";

    // Top-left scale calibration caption
    var scaleText = (opts.label ? opts.label + " · " : "") + "Auto scale · " + unit + " · " + sr + " Hz · " + durationSec;
    ctx.fillStyle = "rgba(148, 163, 184, 0.92)";
    ctx.fillText(scaleText, 12, 10);

    // Top-right null-safe BPM / SQI / Beat Class badge
    var parts = [];
    if (opts.bpm !== undefined) parts.push("BPM " + formatReadout(opts.bpm, ""));
    if (opts.sqi !== undefined) {
      var sqiVal = opts.sqi !== null && opts.sqi !== undefined && Number(opts.sqi) <= 1 && Number(opts.sqi) >= 0
        ? Math.round(Number(opts.sqi) * 100)
        : opts.sqi;
      parts.push("SQI " + formatReadout(sqiVal, "%"));
    }
    if (opts.beatClass) parts.push(String(opts.beatClass));

    if (parts.length > 0) {
      var badgeText = parts.join(" · ");
      var textWidth = ctx.measureText(badgeText).width;
      var bx = Math.max(12, w - textWidth - 24);
      ctx.fillStyle = "rgba(7, 25, 35, 0.82)";
      var by = w < 600 ? 30 : 6;
      ctx.fillRect(bx, by, textWidth + 12, 20);
      ctx.strokeStyle = "rgba(104, 213, 190, 0.28)";
      ctx.strokeRect(bx + 0.5, by + 0.5, textWidth + 11, 19);
      ctx.fillStyle = "#E2E8F0";
      ctx.fillText(badgeText, bx + 6, by + 4);
    }

    // Bottom-left amplitude bounds if valid
    if (opts._minV !== undefined && opts._maxV !== undefined) {
      ctx.fillStyle = "rgba(148, 163, 184, 0.85)";
      ctx.textBaseline = "bottom";
      ctx.fillText(
        "[" + opts._minV.toFixed(2) + ", " + opts._maxV.toFixed(2) + "] " + unit,
        12,
        h - 8
      );
    }
  }

  function drawStatic(canvas, options) {
    if (!canvas || !canvas.getContext) return;
    var opts = options || {};
    var ctx = canvas.getContext("2d");
    var w = canvas.width || 720;
    var h = canvas.height || 200;

    drawCalibratedGrid(ctx, w, h);

    var samples = Array.isArray(opts.samples) ? opts.samples : [];
    var rPeaks = Array.isArray(opts.rPeaks) ? opts.rPeaks : [];

    if (samples.length < 2) {
      drawOverlays(ctx, w, h, opts);
      ctx.fillStyle = "#94A3B8";
      ctx.font = '400 13px "Inter", sans-serif';
      ctx.textBaseline = "middle";
      var emptyMsg = opts.emptyText || (window.ECG_I18N ? window.ECG_I18N.t("status.no_data") : "No ECG signal");
      ctx.fillText(emptyMsg, 16, h / 2);
      return;
    }

    var minV = Number.isFinite(opts.minV) ? opts.minV : Infinity;
    var maxV = Number.isFinite(opts.maxV) ? opts.maxV : -Infinity;
    for (var i = 0; i < samples.length; i++) {
      var val = Number(samples[i]);
      if (!Number.isFinite(val)) continue;
      if (val < minV) minV = val;
      if (val > maxV) maxV = val;
    }
    if (!Number.isFinite(minV) || !Number.isFinite(maxV)) {
      drawOverlays(ctx, w, h, opts);
      return;
    }

    var midV = (maxV + minV) / 2;
    var rawSpan = maxV - minV;
    var span = Math.max(rawSpan, 0.8);
    var padTop = w < 600 ? 60 : 32;
    var padBottom = 26;
    var plotH = Math.max(40, h - padTop - padBottom);

    function mapY(v) {
      var norm = (v - (midV - span / 2)) / span;
      return padTop + plotH - norm * plotH;
    }

    // Baseline 0 mV reference if inside range
    if (0 >= midV - span / 2 && 0 <= midV + span / 2) {
      var zeroY = mapY(0);
      ctx.strokeStyle = "rgba(148, 163, 184, 0.22)";
      ctx.lineWidth = 1;
      ctx.setLineDash([4, 4]);
      ctx.beginPath();
      ctx.moveTo(0, zeroY);
      ctx.lineTo(w, zeroY);
      ctx.stroke();
      ctx.setLineDash([]);
    }

    // Waveform trace
    ctx.strokeStyle = opts.strokeColor || "#68D5BE";
    ctx.lineWidth = 1.75;
    ctx.lineJoin = "round";
    ctx.beginPath();
    var started = false;
    for (var k = 0; k < samples.length; k++) {
      var sv = Number(samples[k]);
      if (!Number.isFinite(sv)) {
        started = false;
        continue;
      }
      var x = (k / ((opts.sampleSpan || samples.length) - 1)) * w;
      var y = mapY(sv);
      if (!started) {
        ctx.moveTo(x, y);
        started = true;
      } else {
        ctx.lineTo(x, y);
      }
    }
    ctx.stroke();

    // R-peak markers
    if (rPeaks.length > 0) {
      ctx.fillStyle = "#F59E0B";
      ctx.strokeStyle = "rgba(245, 158, 11, 0.45)";
      ctx.lineWidth = 1;
      for (var r = 0; r < rPeaks.length; r++) {
        var idx = Number(rPeaks[r]);
        if (!Number.isInteger(idx) || idx < 0 || idx >= samples.length) continue;
        var rv = Number(samples[idx]);
        if (!Number.isFinite(rv)) continue;
        var rx = (idx / ((opts.sampleSpan || samples.length) - 1)) * w;
        var ry = mapY(rv);
        ctx.beginPath();
        ctx.moveTo(rx, padTop - 4);
        ctx.lineTo(rx, ry - 5);
        ctx.stroke();

        ctx.beginPath();
        ctx.arc(rx, ry, 3.5, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    drawOverlays(ctx, w, h, Object.assign({}, opts, { _minV: minV, _maxV: maxV }));
  }

  function createLiveRenderer(canvas, options) {
    var opts = Object.assign({
      maxSamples: 720,
      sampleRateHz: 360,
      strokeColor: "#68D5BE",
      label: "Lead II",
      unit: "mV"
    }, options || {});

    var buffer = [];
    var rPeaks = [];
    var meta = { bpm: null, sqi: null, beatClass: null };
    var rafId = null;
    // Match bitmap to its displayed size so captions stay readable on phones.
    var resizeObserver = typeof ResizeObserver === "function" ? new ResizeObserver(function (entries) {
      var box = entries[0].contentRect;
      if (box.width < 1 || box.height < 1) return;
      var width = Math.round(box.width), height = Math.round(box.height);
      if (canvas.width === width && canvas.height === height) return;
      canvas.width = width;
      canvas.height = height;
      scheduleRender();
    }) : null;
    if (resizeObserver) resizeObserver.observe(canvas);

    function render() {
      rafId = null;
      drawStatic(canvas, {
        samples: buffer,
        rPeaks: rPeaks,
        sampleRateHz: opts.sampleRateHz,
        strokeColor: opts.strokeColor,
        bpm: meta.bpm,
        sqi: meta.sqi,
        beatClass: meta.beatClass,
        label: opts.label,
        unit: opts.unit,
        emptyText: opts.emptyText
      });
    }

    function scheduleRender() {
      if (prefersReducedMotion()) {
        render();
        return;
      }
      if (!rafId) {
        rafId = window.requestAnimationFrame(render);
      }
    }

    function pushFrame(frame) {
      if (!frame || typeof frame !== "object") return;
      var chunk = frame.samples || frame.waveform_preview || frame.waveform || [];
      if (Array.isArray(chunk) && chunk.length) {
        var prevLen = buffer.length;
        buffer = buffer.concat(chunk);
        var overflow = Math.max(0, buffer.length - opts.maxSamples);
        if (overflow > 0) {
          buffer = buffer.slice(overflow);
        }
        // Adjust existing rPeaks if supplied as relative indices in frame
        var nextPeaks = [];
        for (var i = 0; i < rPeaks.length; i++) {
          var shifted = rPeaks[i] - overflow;
          if (shifted >= 0 && shifted < buffer.length) nextPeaks.push(shifted);
        }
        if (Array.isArray(frame.rPeaks || frame.r_peaks)) {
          var incomingPeaks = frame.rPeaks || frame.r_peaks;
          var baseOffset = Math.max(0, prevLen - overflow);
          for (var j = 0; j < incomingPeaks.length; j++) {
            var p = Number(incomingPeaks[j]) + baseOffset;
            if (p >= 0 && p < buffer.length) nextPeaks.push(p);
          }
        }
        rPeaks = nextPeaks;
      }
      if (frame.bpm !== undefined) meta.bpm = frame.bpm;
      if (frame.sqi !== undefined) meta.sqi = frame.sqi;
      if (frame.sqi_score !== undefined) meta.sqi = frame.sqi_score;
      if (frame.beatClass !== undefined) meta.beatClass = frame.beatClass;
      if (frame.beat_class !== undefined) meta.beatClass = frame.beat_class;
      scheduleRender();
    }

    function setSamples(samples, nextMeta) {
      buffer = Array.isArray(samples) ? samples.slice(-opts.maxSamples) : [];
      rPeaks = nextMeta && Array.isArray(nextMeta.rPeaks) ? nextMeta.rPeaks.slice() : [];
      if (nextMeta) {
        if (nextMeta.bpm !== undefined) meta.bpm = nextMeta.bpm;
        if (nextMeta.sqi !== undefined) meta.sqi = nextMeta.sqi;
        if (nextMeta.beatClass !== undefined) meta.beatClass = nextMeta.beatClass;
      }
      render();
    }

    function clear() {
      buffer = [];
      rPeaks = [];
      meta = { bpm: null, sqi: null, beatClass: null };
      render();
    }

    function destroy() {
      if (resizeObserver) resizeObserver.disconnect();
      if (rafId) {
        window.cancelAnimationFrame(rafId);
        rafId = null;
      }
    }

    render();

    return {
      pushFrame: pushFrame,
      setSamples: setSamples,
      render: render,
      clear: clear,
      destroy: destroy,
      prefersReducedMotion: prefersReducedMotion
    };
  }

  function createPlaybackRenderer(canvas, options) {
    var opts = options || {};
    var samples = opts.samples || [], fs = opts.sampleRateHz || 360;
    if (!Array.isArray(samples) || samples.length < 2 || !samples.every(Number.isFinite) || !Number.isFinite(fs) || fs <= 0) {
      throw new Error("Invalid ECG playback samples");
    }
    var position = 0, playing = false, destroyed = false, raf = null, lastTime = null;
    var windowSize = fs * 6, minV = Infinity, maxV = -Infinity;
    samples.forEach(function (v) { minV = Math.min(minV, v); maxV = Math.max(maxV, v); });

    function render() {
      var end = Math.floor(position), start = Math.floor(Math.max(0, end - 1) / windowSize) * windowSize;
      var chunk = samples.slice(start, end);
      drawStatic(canvas, { samples: chunk, sampleRateHz: fs, sampleSpan: windowSize,
        minV: minV, maxV: maxV, label: opts.label, unit: "mV", emptyText: opts.emptyText });
      if (chunk.length > 1) {
        var ctx = canvas.getContext("2d"), x = ((chunk.length - 1) / (windowSize - 1)) * canvas.width;
        ctx.strokeStyle = "rgba(232, 255, 247, 0.75)";
        ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(x, 32); ctx.lineTo(x, canvas.height - 26); ctx.stroke();
      }
      if (opts.onProgress) opts.onProgress({ position: position, total: samples.length, playing: playing });
    }

    function pause() {
      playing = false;
      if (raf !== null) window.cancelAnimationFrame(raf);
      raf = null; lastTime = null;
      if (!destroyed) render();
    }

    function tick(now) {
      raf = null;
      if (destroyed || !playing) return;
      if (!canvas.isConnected) { destroy(); return; }
      if (lastTime !== null) position = Math.min(samples.length, position + Math.max(0, now - lastTime) * fs / 1000);
      lastTime = now;
      if (position >= samples.length) playing = false;
      render();
      if (playing) raf = window.requestAnimationFrame(tick);
    }

    function play() {
      if (destroyed || playing) return;
      if (position >= samples.length) position = 0;
      playing = true; lastTime = null;
      render(); raf = window.requestAnimationFrame(tick);
    }

    function seek(sampleIndex) {
      if (destroyed || !Number.isFinite(sampleIndex)) return;
      position = Math.max(0, Math.min(samples.length, sampleIndex));
      lastTime = null;
      render();
    }

    function visibility() { if (document.hidden) pause(); }
    document.addEventListener("visibilitychange", visibility);
    var observer = typeof ResizeObserver === "function" ? new ResizeObserver(function () {
      if (destroyed) return;
      var box = canvas.getBoundingClientRect();
      if (box.width > 0 && box.height > 0) {
        canvas.width = Math.round(box.width); canvas.height = Math.round(box.height); render();
      }
    }) : null;
    if (observer) observer.observe(canvas);

    function destroy() {
      destroyed = true; pause();
      if (observer) observer.disconnect();
      document.removeEventListener("visibilitychange", visibility);
    }

    render();
    return { play: play, pause: pause, seek: seek, destroy: destroy };
  }

  function generateSyntheticBeat(length) {
    var count = length || 260;
    var samples = [];
    var rPeaks = [];
    var period = 65;
    for (var i = 0; i < count; i++) {
      var pos = i % period;
      var t = pos / period;
      var v =
        0.14 * Math.exp(-0.5 * Math.pow((t - 0.16) / 0.03, 2)) -
        0.12 * Math.exp(-0.5 * Math.pow((t - 0.27) / 0.012, 2)) +
        1.15 * Math.exp(-0.5 * Math.pow((t - 0.30) / 0.014, 2)) -
        0.25 * Math.exp(-0.5 * Math.pow((t - 0.33) / 0.012, 2)) +
        0.26 * Math.exp(-0.5 * Math.pow((t - 0.52) / 0.05, 2));
      samples.push(Number(v.toFixed(4)));
      if (pos === 20) {
        // Peak occurs near t = 0.30 (pos ~ 19.5)
        rPeaks.push(i);
      }
    }
    return { samples: samples, rPeaks: rPeaks };
  }

  window.ECG_CANVAS = {
    drawStatic: drawStatic,
    createLiveRenderer: createLiveRenderer,
    createPlaybackRenderer: createPlaybackRenderer,
    generateSyntheticBeat: generateSyntheticBeat,
    prefersReducedMotion: prefersReducedMotion
  };
})();
