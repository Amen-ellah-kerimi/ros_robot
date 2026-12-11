"""Optional USB camera publisher for the robot's V4L2 camera."""

import logging
import signal

import cv2
from cv_bridge import CvBridge
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image


class CameraPublisher(Node):
    """Capture USB camera frames and publish them as ROS images."""

    def __init__(self) -> None:
        super().__init__('camera')
        device = self.declare_parameter('camera.device', '/dev/video0').value
        topic = self.declare_parameter('camera.image_topic', '/camera/image_raw').value
        frame_id = self.declare_parameter('camera.frame_id', 'camera_optical_frame').value
        width = int(self.declare_parameter('camera.width', 640).value)
        height = int(self.declare_parameter('camera.height', 480).value)
        frame_rate = float(self.declare_parameter('camera.frame_rate_hz', 30.0).value)
        use_mjpeg = bool(self.declare_parameter('camera.use_mjpeg', True).value)
        if width <= 0 or height <= 0 or frame_rate <= 0.0:
            raise ValueError('Camera dimensions and frame rate must be positive')

        self._frame_id = frame_id
        self._bridge = CvBridge()
        self._publisher = self.create_publisher(Image, topic, 1)
        self._capture = cv2.VideoCapture(device, cv2.CAP_V4L2)
        if not self._capture.isOpened():
            raise RuntimeError(f'Unable to open USB camera device {device}')

        if use_mjpeg:
            self._capture.set(
                cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))
        self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self._capture.set(cv2.CAP_PROP_FPS, frame_rate)
        self._timer = self.create_timer(1.0 / frame_rate, self._publish_frame)
        self.get_logger().info(f'Publishing USB camera images on {topic}')

    def _publish_frame(self) -> None:
        success, frame = self._capture.read()
        if not success:
            self.get_logger().warning('USB camera frame capture failed')
            return

        try:
            message = self._bridge.cv2_to_imgmsg(frame, encoding='bgr8')
            message.header.stamp = self.get_clock().now().to_msg()
            message.header.frame_id = self._frame_id
            self._publisher.publish(message)
        except Exception as error:  # noqa: BLE001 - malformed frame should not stop the node
            self.get_logger().error(f'Failed to publish camera frame: {error}')

    def destroy_node(self):
        if hasattr(self, '_capture') and self._capture.isOpened():
            self._capture.release()
        super().destroy_node()


def main(args=None) -> None:
    rclpy.init(args=args)
    node = None
    try:
        node = CameraPublisher()
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    except Exception as error:  # noqa: BLE001 - report camera setup failures
        if node is not None:
            node.get_logger().fatal(f'Camera node failed: {error}')
        else:
            logging.getLogger('camera').fatal(f'Camera node failed: {error}')
        raise
    finally:
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
