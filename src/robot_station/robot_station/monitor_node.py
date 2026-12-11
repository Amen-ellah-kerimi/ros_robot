"""
Web monitor for the robot camera feed and person inference.

Publishes nothing on ROS topics. It subscribes to the camera image,
tracked people, the selected target, and the latest velocity command,
and serves them over HTTP:

- ``/``           small page with the live image and state readouts
- ``/stream``     MJPEG stream with detection boxes drawn on the image
- ``/state.json`` latest tracks, target, and command as JSON
- ``/healthz``    plain ``ok`` liveness response

Detection boxes are drawn from ``robot_interfaces/msg/TrackedPerson``
center/size fields; the selected target (matching ``PersonTarget``)
is drawn green and thicker than the other tracks.
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import time

import cv2
from cv_bridge import CvBridge, CvBridgeError
from geometry_msgs.msg import Twist
import rclpy
from rclpy.node import Node
from robot_interfaces.msg import PersonTarget, TrackedPersonArray
from sensor_msgs.msg import Image

TARGET_COLOR_BGR = (60, 220, 60)
TRACK_COLOR_BGR = (240, 160, 40)


def track_to_dict(track):
    """Convert a TrackedPerson message to a plain dict."""
    return {
        'track_id': int(track.track_id),
        'confidence': float(track.confidence),
        'center_x_px': float(track.center_x_px),
        'center_y_px': float(track.center_y_px),
        'width_px': float(track.width_px),
        'height_px': float(track.height_px),
    }


def target_to_dict(target):
    """Convert a PersonTarget message to a plain dict."""
    return {
        'track_id': int(target.track_id),
        'confidence': float(target.confidence),
        'range_m': float(target.range_m),
        'bearing_rad': float(target.bearing_rad),
        'frame_id': target.header.frame_id,
    }


def box_from_track(track):
    """Return integer (x1, y1, x2, y2) pixel corners for a track dict."""
    half_w = track['width_px'] / 2.0
    half_h = track['height_px'] / 2.0
    x1 = int(round(track['center_x_px'] - half_w))
    y1 = int(round(track['center_y_px'] - half_h))
    x2 = int(round(track['center_x_px'] + half_w))
    y2 = int(round(track['center_y_px'] + half_h))
    return x1, y1, x2, y2


def draw_tracks(frame, tracks, target_track_id=None):
    """Draw track boxes on a BGR frame in place and return the frame."""
    height, width = frame.shape[:2]
    for track in tracks:
        x1, y1, x2, y2 = box_from_track(track)
        x1 = max(0, min(x1, width - 1))
        y1 = max(0, min(y1, height - 1))
        x2 = max(0, min(x2, width - 1))
        y2 = max(0, min(y2, height - 1))
        is_target = track['track_id'] == target_track_id
        color = TARGET_COLOR_BGR if is_target else TRACK_COLOR_BGR
        thickness = 3 if is_target else 2
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, thickness)
        label = f"#{track['track_id']} {track['confidence']:.2f}"
        cv2.putText(
            frame, label, (x1, max(0, y1 - 6)), cv2.FONT_HERSHEY_SIMPLEX,
            0.6, color, 2, cv2.LINE_AA)
    return frame


def cmd_vel_to_dict(msg):
    """Convert a Twist message to a plain dict."""
    lin = msg.linear
    ang = msg.angular
    return {
        'linear': {'x': float(lin.x), 'y': float(lin.y), 'z': float(lin.z)},
        'angular': {'x': float(ang.x), 'y': float(ang.y), 'z': float(ang.z)},
    }


INDEX_HTML = """<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>robot_station monitor</title></head>
<body style="font-family: monospace; background: #111; color: #eee;">
<h1>robot_station monitor</h1>
<img src="/stream" style="max-width: 90vw; border: 1px solid #444;">
<pre id="state">waiting for state...</pre>
<script>
setInterval(async () => {
  try {
    const r = await fetch('/state.json');
    document.getElementById('state').textContent =
      JSON.stringify(await r.json(), null, 2);
  } catch (e) { document.getElementById('state').textContent = 'ERR'; }
}, 500);
</script>
</body>
</html>
"""


class _State:
    """Thread-safe container of the latest monitor data."""

    def __init__(self):
        self.lock = threading.Lock()
        self.jpeg = None
        self.tracks = []
        self.target = None
        self.cmd_vel = None
        self.image_info = None
        self.frames_received = 0
        self.start_time = time.time()

    def snapshot(self):
        """Return a copy of the current state as a JSON-ready dict."""
        with self.lock:
            return {
                'tracks': list(self.tracks),
                'target': self.target,
                'cmd_vel': self.cmd_vel,
                'image': self.image_info,
                'frames_received': self.frames_received,
                'uptime_s': round(time.time() - self.start_time, 1),
            }


def _make_handler(state):
    """Build an HTTP request handler bound to the given state."""

    class Handler(BaseHTTPRequestHandler):
        """Serves the monitor page, MJPEG stream, and JSON state."""

        def log_message(self, format, *args):  # noqa: A002 - stdlib API
            pass

        def _send(self, code, body, content_type):
            self.send_response(code)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == '/':
                self._send(200, INDEX_HTML.encode(), 'text/html')
            elif self.path == '/healthz':
                self._send(200, b'ok', 'text/plain')
            elif self.path == '/state.json':
                body = json.dumps(state.snapshot()).encode()
                self._send(200, body, 'application/json')
            elif self.path == '/stream':
                self._stream()
            else:
                self._send(404, b'not found', 'text/plain')

        def _stream(self):
            self.send_response(200)
            self.send_header(
                'Content-Type',
                'multipart/x-mixed-replace; boundary=frame')
            self.end_headers()
            last = None
            while True:
                with state.lock:
                    jpeg = state.jpeg
                if jpeg is None or jpeg is last:
                    time.sleep(0.05)
                    continue
                last = jpeg
                try:
                    self.wfile.write(b'--frame\r\n')
                    self.wfile.write(b'Content-Type: image/jpeg\r\n\r\n')
                    self.wfile.write(jpeg)
                    self.wfile.write(b'\r\n')
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    return

    return Handler


class MonitorNode(Node):
    """ROS node that serves camera/inference state over HTTP."""

    def __init__(self):
        super().__init__('monitor')
        self.declare_parameter('host', '0.0.0.0')
        self.declare_parameter('port', 8080)
        self.declare_parameter('image_topic', '/camera/image_raw')
        self.declare_parameter('tracked_people_topic', '/tracked_people')
        self.declare_parameter('target_topic', '/person_target')
        self.declare_parameter('cmd_vel_topic', '/cmd_vel')
        self.declare_parameter('jpeg_quality', 80)

        self._bridge = CvBridge()
        self._state = _State()
        self._jpeg_quality = int(self.get_parameter('jpeg_quality').value)

        image_topic = self.get_parameter('image_topic').value
        tracked_topic = self.get_parameter('tracked_people_topic').value
        target_topic = self.get_parameter('target_topic').value
        cmd_vel_topic = self.get_parameter('cmd_vel_topic').value

        self.create_subscription(Image, image_topic, self._on_image, 10)
        self.create_subscription(
            TrackedPersonArray, tracked_topic, self._on_tracks, 10)
        self.create_subscription(
            PersonTarget, target_topic, self._on_target, 10)
        self.create_subscription(Twist, cmd_vel_topic, self._on_cmd_vel, 10)

        host = self.get_parameter('host').value
        port = int(self.get_parameter('port').value)
        handler = _make_handler(self._state)
        self._server = ThreadingHTTPServer((host, port), handler)
        self._thread = threading.Thread(
            target=self._server.serve_forever, daemon=True)
        self._thread.start()
        self.get_logger().info(
            f'monitor serving on http://{host}:{port} '
            f'(image={image_topic}, tracks={tracked_topic}, '
            f'target={target_topic}, cmd_vel={cmd_vel_topic})')

    def shutdown(self):
        """Stop the HTTP server."""
        self._server.shutdown()
        self._server.server_close()

    def _on_image(self, msg):
        try:
            frame = self._bridge.imgmsg_to_cv2(msg, desired_encoding='bgr8')
        except CvBridgeError as exc:
            self.get_logger().error(f'image convert failed: {exc}')
            return
        stamp = msg.header.stamp
        with self._state.lock:
            tracks = list(self._state.tracks)
            target = self._state.target
            self._state.frames_received += 1
            self._state.image_info = {
                'width': int(msg.width),
                'height': int(msg.height),
                'frame_id': msg.header.frame_id,
                'stamp': f'{stamp.sec}.{stamp.nanosec:09d}',
            }
        target_id = target['track_id'] if target else None
        frame = draw_tracks(frame, tracks, target_id)
        ok, encoded = cv2.imencode(
            '.jpg', frame,
            [cv2.IMWRITE_JPEG_QUALITY, self._jpeg_quality])
        if ok:
            with self._state.lock:
                self._state.jpeg = encoded.tobytes()

    def _on_tracks(self, msg):
        tracks = [track_to_dict(t) for t in msg.people]
        with self._state.lock:
            self._state.tracks = tracks

    def _on_target(self, msg):
        with self._state.lock:
            self._state.target = target_to_dict(msg)

    def _on_cmd_vel(self, msg):
        with self._state.lock:
            self._state.cmd_vel = cmd_vel_to_dict(msg)


def main(args=None):
    """Entry point for the monitor executable."""
    rclpy.init(args=args)
    node = MonitorNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.shutdown()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
