import argparse
import sys
import time

import cv2
import numpy as np
import onnxruntime as ort

TARGET_DEVICE = "USB 2.0 Camera"
IMAGE_SIZE = 320
CONFIDENCE_THRESHOLD = 0.70
IOU_THRESHOLD = 0.35


def preprocess(frame):
    h, w = frame.shape[:2]
    scale = IMAGE_SIZE / max(h, w)
    new_h, new_w = int(h * scale), int(w * scale)
    resized = cv2.resize(frame, (new_w, new_h))
    top = (IMAGE_SIZE - new_h) // 2
    bottom = IMAGE_SIZE - new_h - top
    left = (IMAGE_SIZE - new_w) // 2
    right = IMAGE_SIZE - new_w - left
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


def infer(session, frame, confidence):
    tensor, (scale, pad_left, pad_top) = preprocess(frame)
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
    keep = nms_xywh(selected_boxes, selected_scores, IOU_THRESHOLD)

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
        detections.append((x1, y1, x2, y2, float(selected_scores[idx])))
    return detections, len(valid)


def main():
    parser = argparse.ArgumentParser(description="Mini Pupper YOLO11n live USB-camera inference demo")
    parser.add_argument("--device-name", default=TARGET_DEVICE)
    parser.add_argument("--confidence", type=float, default=CONFIDENCE_THRESHOLD)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    args = parser.parse_args()

    try:
        from pygrabber.dshow_graph import FilterGraph
    except ImportError:
        print("pygrabber is missing from this Python environment.", file=sys.stderr)
        return 2

    devices = FilterGraph().get_input_devices()
    print("DirectShow cameras:")
    for i, name in enumerate(devices):
        print(f"  [{i}] {name}")

    matches = [i for i, name in enumerate(devices)
               if name.strip().casefold() == args.device_name.casefold()]
    if len(matches) != 1:
        print(f"Refusing camera open: expected one {args.device_name!r}, found {len(matches)}.")
        return 3

    camera_index = matches[0]
    model_path = (
        r"C:\Users\DELL\Documents\MATLAB\IPPR\Road_Segmentation"
        r"\mini_pupper_ros\mini_pupper_tracking\models\yolo11n.onnx"
    )

    print(f"Loading model: {model_path}")
    session = ort.InferenceSession(model_path, providers=["CPUExecutionProvider"])
    input_meta = session.get_inputs()[0]
    print(f"ONNX Runtime {ort.__version__} | provider: {session.get_providers()}")
    print(f"Model input: {input_meta.name} {input_meta.shape} {input_meta.type}")
    print(f"Model output: {session.get_outputs()[0].name} {session.get_outputs()[0].shape}")

    # Warm up the exact model before opening the camera.
    warmup = np.zeros((1, 3, IMAGE_SIZE, IMAGE_SIZE), dtype=np.float32)
    t0 = time.perf_counter()
    warmup_output = session.run(None, {"images": warmup})
    print(f"Warm-up inference: {(time.perf_counter() - t0) * 1000:.1f} ms; "
          f"output shape: {warmup_output[0].shape}")

    cap = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
    if not cap.isOpened():
        cap.release()
        print("The selected USB camera was enumerated but could not be opened.")
        return 4

    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, args.width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, args.height)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    print(f"Opened exact camera: {devices[camera_index]} "
          f"({int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))}x"
          f"{int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))})")
    print(f"Person confidence threshold: {args.confidence:.2f}; IoU threshold: {IOU_THRESHOLD:.2f}")
    print("Stand in front of the USB camera. Press Q or ESC to quit.")

    frame_count = 0
    detection_frames = 0
    total_detections = 0
    inference_ms_ema = None
    fps_ema = None
    last_frame_time = time.perf_counter()

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                print("USB camera read failed.")
                break

            now = time.perf_counter()
            instant_fps = 1.0 / max(now - last_frame_time, 1e-6)
            last_frame_time = now
            fps_ema = instant_fps if fps_ema is None else 0.9 * fps_ema + 0.1 * instant_fps

            start = time.perf_counter()
            detections, candidates = infer(session, frame, args.confidence)
            infer_ms = (time.perf_counter() - start) * 1000
            inference_ms_ema = infer_ms if inference_ms_ema is None else 0.9 * inference_ms_ema + 0.1 * infer_ms

            frame_count += 1
            total_detections += len(detections)
            if detections:
                detection_frames += 1

            for x1, y1, x2, y2, score in detections:
                cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                label = f"PERSON {score:.2f}"
                label_y = max(22, y1 - 8)
                cv2.putText(frame, label, (x1, label_y),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 0), 2)

            status = f"YOLO11n | {devices[camera_index]} | CPU"
            metrics = f"Inference {inference_ms_ema:.0f} ms | Loop {fps_ema:.1f} FPS"
            result = f"People: {len(detections)} | Q: quit"
            cv2.putText(frame, status, (12, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 220, 255), 2)
            cv2.putText(frame, metrics, (12, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 220, 255), 2)
            cv2.putText(frame, result, (12, 75), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)
            cv2.imshow("Mini Pupper YOLO11n - USB Camera Demo", frame)

            if frame_count % 30 == 0:
                print(f"{frame_count} frames | inference EMA {inference_ms_ema:.1f} ms | "
                      f"loop {fps_ema:.1f} FPS | detected frames {detection_frames} | "
                      f"people total {total_detections}")

            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27):
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()

    print(f"Demo stopped: {frame_count} frames, {detection_frames} frames with person detections, "
          f"{total_detections} total detections.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
