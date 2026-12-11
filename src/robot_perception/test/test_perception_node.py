import threading
import time

from cv_bridge import CvBridge
import numpy as np
import rclpy
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from robot_interfaces.msg import TrackedPersonArray
from robot_perception.perception_node import PerceptionNode
from sensor_msgs.msg import Image


def test_image_topic_runs_onnx_pipeline_and_publishes_tracks():
    rclpy.init()
    perception = PerceptionNode()
    probe = Node('perception_probe')
    result = {}
    received = threading.Event()
    image_publisher = probe.create_publisher(Image, '/camera/image_raw', 1)

    def on_tracks(message):
        result['message'] = message
        received.set()

    probe.create_subscription(TrackedPersonArray, '/tracked_people', on_tracks, 10)
    executor = SingleThreadedExecutor()
    executor.add_node(perception)
    executor.add_node(probe)

    try:
        connection_deadline = time.monotonic() + 5.0
        while image_publisher.get_subscription_count() == 0:
            assert time.monotonic() < connection_deadline, 'perception image subscription missing'
            executor.spin_once(timeout_sec=0.1)

        image = CvBridge().cv2_to_imgmsg(
            np.zeros((480, 640, 3), dtype=np.uint8), encoding='bgr8')
        image.header.stamp = perception.get_clock().now().to_msg()
        image.header.frame_id = 'camera_optical_frame'
        image_publisher.publish(image)

        output_deadline = time.monotonic() + 15.0
        while not received.is_set():
            assert time.monotonic() < output_deadline, 'no tracked-person array received'
            executor.spin_once(timeout_sec=0.1)

        output = result['message']
        assert output.image_width == 640
        assert output.image_height == 480
        assert output.header.frame_id == 'camera_optical_frame'
    finally:
        executor.remove_node(perception)
        executor.remove_node(probe)
        perception.destroy_node()
        probe.destroy_node()
        rclpy.shutdown()
