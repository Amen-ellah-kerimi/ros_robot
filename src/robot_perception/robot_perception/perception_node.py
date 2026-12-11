"""ROS 2 image-to-person-tracks pipeline using the packaged ONNX model."""

import copy
import logging
import os
import signal
import threading
import time
from typing import Optional

from ament_index_python.packages import get_package_share_directory
from cv_bridge import CvBridge
import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from robot_interfaces.msg import PersonTarget, TrackedPerson, TrackedPersonArray
from robot_perception.detector import OnnxPersonDetector
from robot_perception.geometry import GeometryConfig, TargetGeometry
from robot_perception.tracker import PersonTracker, TrackedBox
from sensor_msgs.msg import Image
from std_msgs.msg import Header


class PerceptionNode(Node):
    """Detect, track, select, and publish the target person from camera images."""

    def __init__(self) -> None:
        super().__init__('perception')
        package_share = get_package_share_directory('robot_perception')
        default_model = os.path.join(package_share, 'models', 'yolo11n.onnx')

        self._image_topic = self.declare_parameter('image_topic', '/camera/image_raw').value
        tracked_topic = self.declare_parameter(
            'tracked_people_topic', '/tracked_people').value
        target_topic = self.declare_parameter('target_topic', '/person_target').value
        self._target_frame = self.declare_parameter('target_frame', 'base_link').value
        self._image_size = int(self.declare_parameter('yolo.image_size', 320).value)
        confidence = float(self.declare_parameter(
            'yolo.confidence_threshold', 0.7).value)
        nms_iou = float(self.declare_parameter('yolo.iou_threshold', 0.35).value)
        person_class_id = int(self.declare_parameter('yolo.person_class_id', 0).value)
        inference_threads = int(self.declare_parameter('yolo.intra_op_threads', 2).value)

        tracker_rate = float(self.declare_parameter('tracker.frame_rate_hz', 20.0).value)
        tracker_iou = float(self.declare_parameter(
            'tracker.minimum_match_iou', 0.1).value)
        self._fixed_target_id = int(self.declare_parameter('target.track_id', 0).value)
        self._target_loss_timeout_s = float(self.declare_parameter(
            'target.loss_timeout_s', 1.0).value)

        geometry_config = GeometryConfig(
            horizontal_fov_deg=float(self.declare_parameter(
                'camera.horizontal_fov_deg', 60.0).value),
            vertical_fov_deg=float(self.declare_parameter(
                'camera.vertical_fov_deg', 45.0).value),
            person_height_m=float(self.declare_parameter(
                'target.reference_person_height_m', 1.70).value),
            camera_forward_offset_m=float(self.declare_parameter(
                'camera.forward_offset_m', 0.185).value),
            minimum_box_height_px=float(self.declare_parameter(
                'target.minimum_box_height_px', 30.0).value),
            maximum_range_m=float(self.declare_parameter(
                'target.maximum_range_m', 8.0).value),
        )
        model_path = self.declare_parameter('yolo.model_path', default_model).value
        if not os.path.isfile(model_path):
            raise FileNotFoundError(f'ONNX model not found: {model_path}')
        if not self._target_frame:
            raise ValueError('target_frame must not be empty')
        if self._target_loss_timeout_s <= 0.0:
            raise ValueError('target.loss_timeout_s must be positive')

        self._bridge = CvBridge()
        self._detector = OnnxPersonDetector(
            model_path=model_path,
            image_size=self._image_size,
            confidence_threshold=confidence,
            iou_threshold=nms_iou,
            person_class_id=person_class_id,
            intra_op_threads=inference_threads,
        )
        self._tracker = PersonTracker(
            frame_rate_hz=tracker_rate,
            minimum_match_iou=tracker_iou,
        )
        self._geometry = TargetGeometry(geometry_config)

        self._tracked_publisher = self.create_publisher(TrackedPersonArray, tracked_topic, 10)
        self._target_publisher = self.create_publisher(PersonTarget, target_topic, 10)
        self._image_subscription = self.create_subscription(
            Image, self._image_topic, self._on_image, qos_profile_sensor_data)

        self._condition = threading.Condition()
        self._pending_frame: Optional[tuple[np.ndarray, Header]] = None
        self._stopping = False
        self._worker = threading.Thread(
            target=self._inference_loop, name='onnx-inference', daemon=True)
        self._worker.start()
        self._selected_track_id = 0
        self._selection_lost_at: Optional[float] = None
        self.get_logger().info(
            f'ONNX model loaded from {model_path}; listening on {self._image_topic}')

    def _on_image(self, message: Image) -> None:
        try:
            frame = self._bridge.imgmsg_to_cv2(message, desired_encoding='bgr8')
        except Exception as error:  # noqa: BLE001 - handle malformed camera frames
            self.get_logger().warning(f'Image conversion failed: {error}')
            return

        with self._condition:
            # Keep only the newest frame so inference latency cannot accumulate.
            self._pending_frame = (frame.copy(), copy.deepcopy(message.header))
            self._condition.notify()

    def _inference_loop(self) -> None:
        while True:
            with self._condition:
                self._condition.wait_for(
                    lambda: self._stopping or self._pending_frame is not None)
                if self._stopping and self._pending_frame is None:
                    return
                frame, header = self._pending_frame
                self._pending_frame = None

            try:
                detections = self._detector.detect(frame)
                tracks = self._tracker.update(detections)
                with self._condition:
                    if self._stopping:
                        return
                self._publish_tracks(tracks, header, frame.shape[1], frame.shape[0])
                self._publish_target(tracks, header, frame.shape[1], frame.shape[0])
            except Exception as error:  # noqa: BLE001 - keep node alive after a bad frame
                self.get_logger().error(f'Perception frame failed: {error}')

    def _publish_tracks(
        self, tracks: list[TrackedBox], header: Header, image_width: int, image_height: int
    ) -> None:
        message = TrackedPersonArray()
        message.header = header
        message.image_width = image_width
        message.image_height = image_height

        for tracked in tracks:
            person = TrackedPerson()
            person.track_id = tracked.track_id
            person.confidence = tracked.detection.confidence
            person.center_x_px = tracked.detection.center_x
            person.center_y_px = tracked.detection.center_y
            person.width_px = tracked.detection.width
            person.height_px = tracked.detection.height
            message.people.append(person)

        self._tracked_publisher.publish(message)

    def _select_target(self, tracks: list[TrackedBox]) -> Optional[TrackedBox]:
        if self._fixed_target_id > 0:
            return next(
                (track for track in tracks if track.track_id == self._fixed_target_id), None)

        by_id = {track.track_id: track for track in tracks}
        if self._selected_track_id in by_id:
            self._selection_lost_at = None
            return by_id[self._selected_track_id]

        now = time.monotonic()
        if self._selected_track_id:
            if self._selection_lost_at is None:
                self._selection_lost_at = now
            if now - self._selection_lost_at < self._target_loss_timeout_s:
                return None
            self._selected_track_id = 0
            self._selection_lost_at = None

        if not tracks:
            return None

        selected = max(
            tracks,
            key=lambda track: (track.detection.area, track.detection.confidence),
        )
        self._selected_track_id = selected.track_id
        return selected

    def _publish_target(
        self, tracks: list[TrackedBox], header: Header, image_width: int, image_height: int
    ) -> None:
        selected = self._select_target(tracks)
        if selected is None:
            return

        estimate = self._geometry.estimate(
            selected.detection, image_width=image_width, image_height=image_height)
        if estimate is None:
            return

        message = PersonTarget()
        message.header.stamp = header.stamp
        message.header.frame_id = self._target_frame
        message.track_id = selected.track_id
        message.confidence = selected.detection.confidence
        message.range_m = estimate.range_m
        message.bearing_rad = estimate.bearing_rad
        self._target_publisher.publish(message)

    def destroy_node(self):
        with self._condition:
            self._stopping = True
            self._pending_frame = None
            self._condition.notify_all()
        self._worker.join()
        super().destroy_node()


def main(args=None) -> None:
    rclpy.init(args=args)
    node = None
    try:
        node = PerceptionNode()
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    except Exception as error:  # noqa: BLE001 - report setup/runtime failures
        if node is not None:
            node.get_logger().fatal(f'Perception node failed: {error}')
        else:
            logging.getLogger('perception').fatal(
                f'Perception node failed: {error}')
        raise
    finally:
        # Ignore repeated launch/timeout interrupts while joining the worker and
        # releasing ROS resources after the first Ctrl-C.
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
