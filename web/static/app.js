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

async function refresh() {
  try {
    const s = await (await fetch("/api/status")).json();
    $("conn").textContent = "live";
    $("conn").className = "pill ok";
    $("st-camera").textContent = s.camera_connected ? "connected" : ("offline: " + (s.camera_error || "?"));
    $("st-model").textContent = s.model_error || (s.model_path || "?");
    $("st-people").textContent = s.person_count;
    $("st-target").textContent = fmtTarget(s.decision.target);
    $("st-decision").textContent = `${s.decision.action} (${s.decision.reason})`;
    $("st-mode").textContent = `${s.mode}` + (s.mode === "auto" ? (s.autofollow_enabled ? " · following ON" : " · following OFF") : "");
    const a = s.arduino || {};
    $("st-arduino").textContent = !a.enabled ? "disabled" :
      (!a.connected ? `disconnected (${a.error || "?"})` :
        a.ready ? `ready on ${a.port} @ ${a.baud}` :
        `connected on ${a.port} — waiting for READY (boot/calibration)`);
    const t = a.telemetry || {};
    const dist = t.distance_cm === undefined || t.distance_cm === null ? "?" :
      (t.distance_cm < 0 ? "N/D" : `${t.distance_cm.toFixed(1)} cm`);
    $("st-sensors").textContent = a.fault ? `FAULT: ${a.fault}` :
      (t.distance_cm === undefined && t.angle_z_deg === undefined ? "no telemetry yet" :
        `front ${dist} · heading Z ${t.angle_z_deg === undefined ? "?" : t.angle_z_deg.toFixed(1) + "°"} · ` +
        `${t.obstacle_blocked ? "OBSTACLE (forward blocked)" : "path clear"} · ` +
        `${t.moving ? "moving" : "stopped"}` +
        (a.telemetry_age_s !== null && a.telemetry_age_s !== undefined && a.telemetry_age_s > 2 ? " · telemetry stale!" : ""));
    $("st-command").textContent = `${s.effective_command.action} ${s.effective_command.speed} via ${s.effective_command.source || "?"}`;
    $("ov-decision").textContent = s.decision.action;
    $("ov-fps").textContent = `${s.loop_fps} fps`;
    $("ov-infer").textContent = s.inference_ms === null ? "— ms" : `${s.inference_ms} ms infer`;
    $("st-json").textContent = JSON.stringify({detections: s.detections, arduino: a}, null, 1);
  } catch (e) {
    $("conn").textContent = "offline";
    $("conn").className = "pill bad";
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
