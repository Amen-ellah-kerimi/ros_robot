import argparse
import sys
import time

import cv2

TARGET_DEVICE = "USB 2.0 Camera"


def main():
    parser = argparse.ArgumentParser(
        description="Test only the named USB camera; never fall back to another webcam."
    )
    parser.add_argument("--device-name", default=TARGET_DEVICE)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--fps", type=int, default=30)
    args = parser.parse_args()

    # OpenCV itself cannot select a DirectShow camera by friendly name.
    # PyGrabber enumerates DirectShow devices so we can resolve the exact name first.
    try:
        from pygrabber.dshow_graph import FilterGraph
    except ImportError:
        print(
            "Missing dependency: pygrabber. No camera was opened.\n"
            "Install it in this existing venv with:\n"
            '  & "$env:LOCALAPPDATA\\venvs\\ippr-handtracking\\Scripts\\python.exe" -m pip install pygrabber'
        )
        return 2

    devices = FilterGraph().get_input_devices()
    print(f"OpenCV {cv2.__version__} | backend: DirectShow")
    print("DirectShow cameras detected:")
    for i, name in enumerate(devices):
        print(f"  [{i}] {name}")

    matches = [i for i, name in enumerate(devices) if name.strip().casefold() == args.device_name.casefold()]
    if len(matches) != 1:
        print(
            f"Refusing to open a camera: expected exactly one device named "
            f"{args.device_name!r}, found {len(matches)}."
        )
        return 3

    index = matches[0]
    print(f"Selected exact device: {devices[index]!r} (DirectShow index {index})")
    cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
    if not cap.isOpened():
        cap.release()
        print("The named USB camera was enumerated but OpenCV could not open it.")
        return 4

    try:
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, args.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, args.height)
        cap.set(cv2.CAP_PROP_FPS, args.fps)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        print(
            f"Opened {devices[index]}: "
            f"{int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))}x"
            f"{int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))} @ "
            f"{cap.get(cv2.CAP_PROP_FPS):.1f} FPS"
        )
        print("Q/ESC quits. This script will not switch to another camera.")

        count = failed = 0
        max_gap = 0.0
        last = time.perf_counter()
        started = last
        smoothed_fps = 0.0

        while True:
            before = time.perf_counter()
            ok, frame = cap.read()
            now = time.perf_counter()
            read_ms = (now - before) * 1000

            if not ok:
                failed += 1
                key = cv2.waitKey(10) & 0xFF
                if key in (ord("q"), 27):
                    break
                continue

            gap = now - last
            last = now
            max_gap = max(max_gap, gap)
            count += 1
            instant_fps = 1.0 / gap if gap > 0 else 0.0
            smoothed_fps = instant_fps if not smoothed_fps else 0.9 * smoothed_fps + 0.1 * instant_fps

            cv2.putText(frame, f"USB: {devices[index]} | FPS {smoothed_fps:.1f}",
                        (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 0), 2)
            cv2.putText(frame, f"Read {read_ms:.0f} ms | max gap {max_gap:.2f}s",
                        (12, 55), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 1)
            cv2.putText(frame, f"Frames {count} | failed {failed} | Q quit",
                        (12, 82), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
            cv2.imshow("USB 2.0 Camera - raw OpenCV test", frame)

            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27):
                break

            if count % 150 == 0:
                elapsed = now - started
                print(
                    f"{count} frames | avg {count / elapsed:.1f} FPS | "
                    f"max gap {max_gap:.2f}s | failed reads {failed}"
                )

        print(f"Stopped: {count} frames | max gap {max_gap:.2f}s | failed reads {failed}")
    finally:
        cap.release()
        cv2.destroyAllWindows()

    return 0


if __name__ == "__main__":
    sys.exit(main())
