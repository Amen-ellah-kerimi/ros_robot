"""YOLO11n person detector — reused from the tested Windows reference.

Source of truth (copied verbatim into ``../reference_windows/``):
``webots_demo/yolo_usb_demo.py`` — ``preprocess()``, ``nms_xywh()`` and
``infer()`` below are that file's logic unchanged (320x320 letterbox, pad
114, COCO person class 0, confidence 0.70, NMS IoU 0.35, CPU ONNX Runtime).
Only packaging changed: results are returned as ``Detection`` objects and
the session is created in ``OnnxPersonDetector`` with the reference warm-up.

Verified on the Windows reference venv (``ippr-handtracking``: Python 3.14,
OpenCV 5.1.0, NumPy 2.5.5, ONNX Runtime 1.32.0) and intended for the Pi venv
(Python 3.12, system OpenCV 4.6, NumPy <2, ONNX Runtime). Only long-stable
OpenCV/NumPy APIs are used so both environments work.
"""

from dataclasses import dataclass
from typing import Optional, Sequence

import cv2
import numpy as np

IMAGE_SIZE = 320
CONFIDENCE_THRESHOLD = 0.70
IOU_THRESHOLD = 0.35


@dataclass(frozen=True)
class Detection:
    x1: float
    y1: float
    x2: float
    y2: float
    confidence: float

    @property
    def width(self) -> float:
        return self.x2 - self.x1

    @property
    def height(self) -> float:
        return self.y2 - self.y1

    @property
    def area(self) -> float:
        return self.width * self.height

    @property
    def center_x(self) -> float:
        return (self.x1 + self.x2) / 2.0

    @property
    def center_y(self) -> float:
        return (self.y1 + self.y2) / 2.0

    def to_dict(self) -> dict:
        return {
            "x1": float(self.x1), "y1": float(self.y1),
            "x2": float(self.x2), "y2": float(self.y2),
            "width": float(self.width), "height": float(self.height),
            "center_x": float(self.center_x), "center_y": float(self.center_y),
            "confidence": float(self.confidence),
        }


# --- Verbatim reference logic from yolo_usb_demo.py (Windows) ---

def preprocess(frame, image_size=IMAGE_SIZE):
    h, w = frame.shape[:2]
    scale = image_size / max(h, w)
    new_h, new_w = int(h * scale), int(w * scale)
    resized = cv2.resize(frame, (new_w, new_h))
    top = (image_size - new_h) // 2
    bottom = image_size - new_h - top
    left = (image_size - new_w) // 2
    right = image_size - new_w - left
    padded = cv2.copyMakeBorder(
        resized, top, bottom, left, right,
        cv2.BORDER_CONSTANT, value=(114, 114, 114)
    )
    tensor = padded.transpose(2, 0, 1)[np.newaxis].astype(np.float32) / 255.0
    return tensor, (scale, left, top)


def nms_xywh(boxes, scores, threshold):
    x1 = boxes[:, 0] - boxes[:, 2] / 2
    y1 = boxes[:, 1] - boxes[:, 3] / 2
    x2 = boxes[:, 0] + boxes[:, 2] / 2
    y2 = boxes[:, 1] + boxes[:, 3] / 2
    corners = np.column_stack((x1, y1, x2, y2))

    order = scores.argsort()[::-1]
    keep = []
    while order.size:
        i = order[0]
        keep.append(i)
        rest = order[1:]
        if not rest.size:
            break
        xx1 = np.maximum(corners[i, 0], corners[rest, 0])
        yy1 = np.maximum(corners[i, 1], corners[rest, 1])
        xx2 = np.minimum(corners[i, 2], corners[rest, 2])
        yy2 = np.minimum(corners[i, 3], corners[rest, 3])
        intersection = np.maximum(0.0, xx2 - xx1) * np.maximum(0.0, yy2 - yy1)
        area_i = (corners[i, 2] - corners[i, 0]) * (corners[i, 3] - corners[i, 1])
        area_j = (corners[rest, 2] - corners[rest, 0]) * (corners[rest, 3] - corners[rest, 1])
        iou = intersection / (area_i + area_j - intersection + 1e-7)
        order = rest[np.where(iou <= threshold)[0]]
    return keep


def infer(session, frame, confidence, image_size=IMAGE_SIZE, iou_threshold=IOU_THRESHOLD):
    """Reference ``infer()``: returns ([Detection...], candidate_count)."""
    tensor, (scale, pad_left, pad_top) = preprocess(frame, image_size)
    outputs = session.run(None, {"images": tensor})
    predictions = np.squeeze(outputs[0]).T

    scores = np.max(predictions[:, 4:], axis=1)
    class_ids = np.argmax(predictions[:, 4:], axis=1)
    boxes = predictions[:, :4]

    valid = np.where((class_ids == 0) & (scores > confidence))[0]
    if not len(valid):
        return [], 0

    selected_boxes = boxes[valid]
    selected_scores = scores[valid]
    keep = nms_xywh(selected_boxes, selected_scores, iou_threshold)

    frame_h, frame_w = frame.shape[:2]
    detections = []
    for idx in keep:
        cx, cy, bw, bh = selected_boxes[idx]
        cx = (cx - pad_left) / scale
        cy = (cy - pad_top) / scale
        bw /= scale
        bh /= scale
        x1 = max(0, int(cx - bw / 2))
        y1 = max(0, int(cy - bh / 2))
        x2 = min(frame_w - 1, int(cx + bw / 2))
        y2 = min(frame_h - 1, int(cy + bh / 2))
        if x2 <= x1 or y2 <= y1:
            continue
        detections.append(Detection(x1, y1, x2, y2, float(selected_scores[idx])))
    return detections, len(valid)


# --- Session wrapper used by the app ---

class OnnxPersonDetector:
    def __init__(self, model_path, image_size=IMAGE_SIZE,
                 confidence_threshold=CONFIDENCE_THRESHOLD,
                 iou_threshold=IOU_THRESHOLD, intra_op_threads=2):
        self.image_size = image_size
        self.confidence_threshold = confidence_threshold
        self.iou_threshold = iou_threshold
        try:
            import onnxruntime as ort
        except ImportError as error:
            raise RuntimeError(
                "ONNX Runtime is required (pip install onnxruntime in the existing venv)") from error
        options = ort.SessionOptions()
        options.intra_op_num_threads = max(1, intra_op_threads)
        self._session = ort.InferenceSession(
            model_path, sess_options=options, providers=["CPUExecutionProvider"])
        inputs = self._session.get_inputs()
        if len(inputs) != 1:
            raise ValueError(f"Expected one ONNX input, got {len(inputs)}")
        self.input_name = inputs[0].name
        shape = inputs[0].shape
        if len(shape) != 4 or shape[1] != 3:
            raise ValueError(f"Expected NCHW three-channel model input, got {shape}")
        if isinstance(shape[2], int) and isinstance(shape[3], int):
            if shape[2] != image_size or shape[3] != image_size:
                raise ValueError(
                    f"Configured image_size={image_size} does not match model input {shape[2:]}")
        # Reference warm-up (yolo_usb_demo.py) so first-frame latency is honest.
        self.warmup_ms = None
        import time
        warmup = np.zeros((1, 3, image_size, image_size), dtype=np.float32)
        t0 = time.perf_counter()
        self._session.run(None, {self.input_name: warmup})
        self.warmup_ms = (time.perf_counter() - t0) * 1000.0

    def detect(self, image: np.ndarray) -> list:
        detections, _candidates = infer(
            self._session, image, self.confidence_threshold,
            image_size=self.image_size, iou_threshold=self.iou_threshold)
        return detections


TARGET_COLOR = (60, 220, 60)
OTHER_COLOR = (240, 160, 40)


def annotate_frame(frame: np.ndarray, detections: Sequence[Detection],
                   selected: Optional[Detection] = None,
                   deadzone_frac: float = 0.0, lines=()) -> np.ndarray:
    """Draw boxes like the reference demo (green PERSON labels), plus guides."""
    out = frame.copy()
    height, width = out.shape[:2]
    if deadzone_frac > 0:
        cx = width // 2
        half = int(width * deadzone_frac)
        cv2.line(out, (cx, 0), (cx, height), (255, 255, 255), 1)
        cv2.line(out, (cx - half, 0), (cx - half, height), (120, 120, 120), 1)
        cv2.line(out, (cx + half, 0), (cx + half, height), (120, 120, 120), 1)
    for det in detections:
        is_target = selected is not None and det is selected
        color = TARGET_COLOR if is_target else OTHER_COLOR
        x1, y1, x2, y2 = int(det.x1), int(det.y1), int(det.x2), int(det.y2)
        cv2.rectangle(out, (x1, y1), (x2, y2), color, 3 if is_target else 2)
        label = f"PERSON {det.confidence:.2f}" + (" *TARGET*" if is_target else "")
        cv2.putText(out, label, (x1, max(20, y1 - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
    if selected is not None:
        cv2.circle(out, (int(selected.center_x), int(selected.center_y)), 5, TARGET_COLOR, -1)
    for i, text in enumerate(lines):
        cv2.putText(out, text, (12, 25 + i * 25), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                    (0, 220, 255) if i < 2 else (255, 255, 255), 2)
    return out


def make_placeholder_frame(width: int, height: int, message: str) -> np.ndarray:
    frame = np.zeros((height, width, 3), dtype=np.uint8)
    frame[:] = (30, 30, 30)
    cv2.putText(frame, "standalone robot", (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
    y = 80
    for line in message.splitlines()[:8]:
        cv2.putText(frame, line[:70], (20, y), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                    (0, 220, 255), 2)
        y += 30
    return frame
