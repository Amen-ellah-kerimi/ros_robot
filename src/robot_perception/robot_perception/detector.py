"""ONNX person detector for the bundled YOLO11n export."""

from dataclasses import dataclass
from typing import Sequence

import cv2
import numpy as np


@dataclass(frozen=True)
class Detection:
    """One person box in source-image pixel coordinates."""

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


def letterbox(image: np.ndarray, image_size: int) -> tuple[np.ndarray, float, int, int]:
    """Resize with aspect ratio preserved and return scale and top/left padding."""
    if image.ndim != 3 or image.shape[2] != 3:
        raise ValueError('Expected a three-channel BGR image')
    if image_size <= 0:
        raise ValueError('image_size must be positive')

    height, width = image.shape[:2]
    if height <= 0 or width <= 0:
        raise ValueError('Input image dimensions must be non-zero')

    scale = image_size / max(height, width)
    resized_width = max(1, int(round(width * scale)))
    resized_height = max(1, int(round(height * scale)))
    resized = cv2.resize(image, (resized_width, resized_height), interpolation=cv2.INTER_LINEAR)

    pad_top = (image_size - resized_height) // 2
    pad_bottom = image_size - resized_height - pad_top
    pad_left = (image_size - resized_width) // 2
    pad_right = image_size - resized_width - pad_left
    padded = cv2.copyMakeBorder(
        resized, pad_top, pad_bottom, pad_left, pad_right,
        cv2.BORDER_CONSTANT, value=(114, 114, 114))
    return padded, scale, pad_left, pad_top


def _intersection_over_union(box_a: Sequence[float], box_b: Sequence[float]) -> float:
    left = max(box_a[0], box_b[0])
    top = max(box_a[1], box_b[1])
    right = min(box_a[2], box_b[2])
    bottom = min(box_a[3], box_b[3])
    intersection = max(0.0, right - left) * max(0.0, bottom - top)
    area_a = max(0.0, box_a[2] - box_a[0]) * max(0.0, box_a[3] - box_a[1])
    area_b = max(0.0, box_b[2] - box_b[0]) * max(0.0, box_b[3] - box_b[1])
    union = area_a + area_b - intersection
    return intersection / union if union > 0.0 else 0.0


def _non_max_suppression(
    boxes: Sequence[Sequence[float]], scores: Sequence[float], iou_threshold: float
) -> list[int]:
    order = sorted(range(len(scores)), key=lambda index: scores[index], reverse=True)
    keep: list[int] = []
    while order:
        best = order.pop(0)
        keep.append(best)
        order = [
            index for index in order
            if _intersection_over_union(boxes[best], boxes[index]) <= iou_threshold
        ]
    return keep


def decode_yolo_output(
    output: np.ndarray,
    source_width: int,
    source_height: int,
    scale: float,
    pad_left: int,
    pad_top: int,
    confidence_threshold: float,
    iou_threshold: float,
    person_class_id: int = 0,
) -> list[Detection]:
    """Decode the bundled YOLO export and map boxes to source-image pixels."""
    predictions = np.asarray(output)
    if predictions.ndim == 3:
        if predictions.shape[0] != 1:
            raise ValueError('Only batch size 1 is supported')
        predictions = predictions[0]
    if predictions.ndim != 2:
        raise ValueError(f'Expected a 2-D YOLO output, got shape {predictions.shape}')

    # The bundled export is [channels, candidates] = [84, 2100].
    if predictions.shape[0] < predictions.shape[1]:
        predictions = predictions.T
    if predictions.shape[1] <= 4 + person_class_id:
        raise ValueError(f'Unexpected YOLO output shape {predictions.shape}')

    class_scores = predictions[:, 4:]
    class_ids = np.argmax(class_scores, axis=1)
    scores = class_scores[np.arange(class_scores.shape[0]), class_ids]
    candidate_indices = np.flatnonzero(
        (class_ids == person_class_id) & (scores >= confidence_threshold))
    if candidate_indices.size == 0:
        return []

    boxes: list[tuple[float, float, float, float]] = []
    kept_scores: list[float] = []
    for index in candidate_indices:
        center_x, center_y, box_width, box_height = predictions[index, :4]
        x1 = (float(center_x - box_width / 2.0) - pad_left) / scale
        y1 = (float(center_y - box_height / 2.0) - pad_top) / scale
        x2 = (float(center_x + box_width / 2.0) - pad_left) / scale
        y2 = (float(center_y + box_height / 2.0) - pad_top) / scale

        x1 = min(max(x1, 0.0), float(source_width))
        y1 = min(max(y1, 0.0), float(source_height))
        x2 = min(max(x2, 0.0), float(source_width))
        y2 = min(max(y2, 0.0), float(source_height))
        if x2 <= x1 or y2 <= y1:
            continue

        boxes.append((x1, y1, x2, y2))
        kept_scores.append(float(scores[index]))

    keep_indices = _non_max_suppression(boxes, kept_scores, iou_threshold)
    return [Detection(*boxes[index], confidence=kept_scores[index]) for index in keep_indices]


class OnnxPersonDetector:
    """CPU ONNX Runtime wrapper for the fixed-shape YOLO11n person model."""

    def __init__(
        self,
        model_path: str,
        image_size: int = 320,
        confidence_threshold: float = 0.7,
        iou_threshold: float = 0.35,
        person_class_id: int = 0,
        intra_op_threads: int = 2,
    ) -> None:
        self.image_size = image_size
        self.confidence_threshold = confidence_threshold
        self.iou_threshold = iou_threshold
        self.person_class_id = person_class_id

        try:
            import onnxruntime as ort
        except ImportError as error:
            raise RuntimeError(
                'ONNX Runtime is required to load the person detection model') from error

        options = ort.SessionOptions()
        options.intra_op_num_threads = max(1, intra_op_threads)
        self._session = ort.InferenceSession(
            model_path,
            sess_options=options,
            providers=['CPUExecutionProvider'],
        )
        inputs = self._session.get_inputs()
        if len(inputs) != 1:
            raise ValueError(f'Expected one ONNX input, got {len(inputs)}')
        self._input_name = inputs[0].name
        shape = inputs[0].shape
        if len(shape) != 4 or shape[1] != 3:
            raise ValueError(f'Expected NCHW three-channel model input, got {shape}')
        if isinstance(shape[2], int) and isinstance(shape[3], int):
            if shape[2] != image_size or shape[3] != image_size:
                raise ValueError(
                    f'Configured image_size={image_size} does not match model input '
                    f'{shape[2:]}'
                )

    def detect(self, image: np.ndarray) -> list[Detection]:
        source_height, source_width = image.shape[:2]
        padded, scale, pad_left, pad_top = letterbox(image, self.image_size)
        tensor = padded.transpose(2, 0, 1)[np.newaxis].astype(np.float32) / 255.0
        outputs = self._session.run(None, {self._input_name: tensor})
        if not outputs:
            raise RuntimeError('ONNX Runtime returned no outputs')
        return decode_yolo_output(
            outputs[0], source_width, source_height, scale, pad_left, pad_top,
            self.confidence_threshold, self.iou_threshold, self.person_class_id)
