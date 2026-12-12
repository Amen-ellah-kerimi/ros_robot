"use strict";
const $ = (id) => document.getElementById(id);

async function postJSON(url, body) {
  const r = await fetch(url, {method: "POST", headers: {"Content-Type": "application/json"},
                              body: JSON.stringify(body || {})});
  return r.json().catch(() => ({}));
}

function fmtTarget(t) {
  if (!t) return "none";
  return `conf ${t.confidence?.toFixed(2)} · centre x=${Math.round(t.center_x)}px` +
         (t.height_frac !== undefined ? ` · height ${Math.round(t.height_frac * 100)}% of frame` : "");
}

// Only touch the DOM when a value actually changed (the poll runs every
// 500 ms; rewriting identical text causes needless repaints/flicker).
function setText(id, txt) {
  const el = $(id);
  txt = String(txt);
  if (el.textContent !== txt) { el.title = txt; el.textContent = txt; }
}

function setJson(text) {
  const el = $("st-json");
  if (el.textContent === text) return;
  const st = el.scrollTop, sl = el.scrollLeft;  // keep the user's scroll place
  el.textContent = text;
  el.scrollTop = st; el.scrollLeft = sl;
}

async function refresh() {
  try {
    const s = await (await fetch("/api/status")).json();
    setText("conn", "live");
    if ($("conn").className !== "pill ok") $("conn").className = "pill ok";
    setText("st-camera", s.camera_connected ? "connected" : ("offline: " + (s.camera_error || "?")));
    setText("st-model", s.model_error || (s.model_path || "?"));
    setText("st-people", s.person_count);
    setText("st-target", fmtTarget(s.decision.target));
    setText("st-decision", `${s.decision.action} (${s.decision.reason})`);
    setText("st-mode", `${s.mode}` + (s.mode === "auto" ? (s.autofollow_enabled ? " · following ON" : " · following OFF") : ""));
    const a = s.arduino || {};
    setText("st-arduino", !a.enabled ? "disabled" :
      (!a.connected ? `disconnected (${a.error || "?"})` :
        a.ready ? `ready on ${a.port} @ ${a.baud}` :
        `connected on ${a.port} — waiting for READY (boot/calibration)`));
    const t = a.telemetry || {};
    const dist = t.distance_cm === undefined || t.distance_cm === null ? "?" :
      (t.distance_cm < 0 ? "N/D" : `${t.distance_cm.toFixed(1)} cm`);
    setText("st-sensors", a.fault ? `FAULT: ${a.fault}` :
      (t.distance_cm === undefined && t.angle_z_deg === undefined ? "no telemetry yet" :
        `front ${dist} · heading Z ${t.angle_z_deg === undefined ? "?" : t.angle_z_deg.toFixed(1) + "°"} · ` +
        `${t.obstacle_blocked ? "OBSTACLE (forward blocked)" : "path clear"} · ` +
        `${t.moving ? "moving" : "stopped"}` +
        (a.telemetry_age_s !== null && a.telemetry_age_s !== undefined && a.telemetry_age_s > 2 ? " · telemetry stale!" : "")));
    setText("st-command", `${s.effective_command.action} ${s.effective_command.speed} via ${s.effective_command.source || "?"}`);
    setText("ov-decision", s.decision.action);
    setText("ov-fps", `${s.loop_fps} fps`);
    setText("ov-infer", s.inference_ms === null ? "— ms" : `${s.inference_ms} ms infer`);
    setJson(JSON.stringify({detections: s.detections, arduino: a}, null, 1));
  } catch (e) {
    setText("conn", "offline");
    if ($("conn").className !== "pill bad") $("conn").className = "pill bad";
  }
}

// Hold-to-move buttons: re-send while held (server expires manual after ~1 s).
document.querySelectorAll("button.hold").forEach((btn) => {
  const action = btn.dataset.action;
  let timer = null;
  const start = (ev) => { ev.preventDefault(); postJSON("/api/control", {action});
                          timer = setInterval(() => postJSON("/api/control", {action}), 200); };
  const end = () => { if (timer) { clearInterval(timer); timer = null; } postJSON("/api/stop", {}); };
  btn.addEventListener("pointerdown", start);
  btn.addEventListener("pointerup", end);
  btn.addEventListener("pointerleave", end);
  btn.addEventListener("pointercancel", end);
});

$("btn-stop").addEventListener("click", () => postJSON("/api/stop", {}));
$("btn-auto").addEventListener("click", () =>
  postJSON("/api/mode", {mode: "auto", enabled: true}).then(refresh));
$("btn-manual").addEventListener("click", () =>
  postJSON("/api/mode", {mode: "manual"}).then(refresh));

refresh();
setInterval(refresh, 500);
