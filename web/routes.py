"""Flask dashboard: MJPEG annotated feed, status API, manual controls.

MJPEG generation follows the tested Mini-Pupper ``flask_server.py`` pattern
(JPEG quality 75, paced generator, no-cache/no-buffer headers), extended
with status/control endpoints. Binds are the caller's choice; run with
host 0.0.0.0 to reach it from another device on the same LAN only.
"""

import time

from flask import Flask, Response, jsonify, render_template, request

from navigation.person_follower import ACTIONS

DEFAULT_SPEEDS = {"FORWARD": 140, "BACKWARD": 120, "LEFT": 120, "RIGHT": 120, "STOP": 0}


def create_app(state, arduino, config_summary=None):
    app = Flask(__name__)

    def status_payload():
        return state.status(arduino.status(), config_summary)

    @app.route("/")
    def index():
        return render_template("index.html")

    @app.route("/video_feed")
    def video_feed():
        def generate():
            seq = 0
            interval = 1.0 / 20.0
            while True:
                started = time.monotonic()
                jpeg, seq = state.wait_for_jpeg(seq, timeout=2.0)
                if jpeg is None:
                    # Keep the stream alive with a 1x1-ish heartbeat frame.
                    time.sleep(0.05)
                    continue
                yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n")
                remaining = interval - (time.monotonic() - started)
                if remaining > 0:
                    time.sleep(remaining)

        response = Response(generate(), mimetype="multipart/x-mixed-replace; boundary=frame")
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["X-Accel-Buffering"] = "no"
        return response

    @app.route("/api/status")
    def api_status():
        return jsonify(status_payload())

    @app.route("/api/control", methods=["POST"])
    def api_control():
        body = request.get_json(silent=True) or {}
        action = str(body.get("action", "")).upper()
        if action not in ACTIONS:
            return jsonify({"error": f"action must be one of {list(ACTIONS)}"}), 400
        try:
            speed = int(body.get("speed", DEFAULT_SPEEDS[action]))
        except (TypeError, ValueError):
            return jsonify({"error": "speed must be an integer 0-255"}), 400
        speed = 0 if action == "STOP" else max(0, min(255, speed))
        state.set_manual(action, speed)
        state.set_effective(action, speed, "manual")
        sent = arduino.send(action, speed, force=(action == "STOP"))
        payload = status_payload()
        payload["sent_to_arduino"] = bool(sent)
        return jsonify(payload)

    @app.route("/api/stop", methods=["POST"])
    def api_stop():
        state.stop_manual()
        sent = arduino.stop(force=True)
        payload = status_payload()
        payload["sent_to_arduino"] = bool(sent)
        return jsonify(payload)

    @app.route("/api/mode", methods=["POST"])
    def api_mode():
        body = request.get_json(silent=True) or {}
        mode = str(body.get("mode", "")).lower()
        if mode not in ("auto", "manual"):
            return jsonify({"error": "mode must be 'auto' or 'manual'"}), 400
        state.set_mode(mode, autofollow_enabled=body.get("enabled"))
        if mode == "manual":
            arduino.stop(force=True)
        return jsonify(status_payload())

    @app.route("/healthz")
    def healthz():
        return "ok"

    return app
