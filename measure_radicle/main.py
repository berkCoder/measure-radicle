import argparse
import csv
import sys
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from skimage.filters import sato
from skimage.graph import route_through_array

MAX_W, MAX_H = 1400, 900
FONT = cv2.FONT_HERSHEY_SIMPLEX
RED = (0, 0, 255)
GREEN = (0, 255, 0)
YELLOW = (0, 255, 255)
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
LIGHT_RED = (90, 90, 255)
ENTER_KEYS = (10, 13, 32)
ESC = 27
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg"}
SCRIPT_DIR = Path(__file__).resolve().parent

BANNER_LINE = 26

WORK_SIZE = 1600
RIDGE_SIGMAS = (1, 1.5, 2, 3)
REGION_PAD = 15
SNAP_RADIUS = 3
COST_FLOOR = 0.03
WEAK_RIDGE = 0.1
WEAK_WARNING_PX = 12


@dataclass
class Measurement:
    length_px: float
    path: np.ndarray
    polarity: str
    weak_px: float
    clicks: int


def parse_args():
    parser = argparse.ArgumentParser(description="Measure radicle length in petri dish photos.")
    parser.add_argument("images", nargs="*", type=Path, default=[Path("radicle.jpg")], help=".png/.jpg/.jpeg files or folders containing them.")
    parser.add_argument("--px-per-mm", type=float, help="Skip calibration and use this scale.")
    parser.add_argument("--scale-mm", type=float, default=10.0, help="Known ruler distance clicked during calibration.")
    parser.add_argument("--dish-mm", type=float, help="Calibrate from the petri dish rim with this diameter instead of a ruler.")
    parser.add_argument("--polarity", choices=["auto", "dark", "light"], default="auto", help="Is the radicle darker or lighter than the background?")
    parser.add_argument("--csv", type=Path, default=Path("radicle_lengths.csv"))
    parser.add_argument("--debug", action="store_true", help="Show the ridge map and traced path for each radicle.")
    return parser.parse_args()


def quit_program():
    cv2.destroyAllWindows()
    sys.exit("Cancelled.")


def display_scale(shape, max_scale=1.0):
    h, w = shape[:2]
    return min(MAX_W / w, MAX_H / h, max_scale)


def resize(image, scale):
    if scale == 1.0:
        return image.copy()
    interpolation = cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
    return cv2.resize(image, None, fx=scale, fy=scale, interpolation=interpolation)


def to_image_box(box, scale, shape):
    bx, by, bw, bh = (int(round(v / scale)) for v in box)
    height, width = shape[:2]
    x0, y0 = max(bx, 0), max(by, 0)
    x1, y1 = min(bx + bw, width), min(by + bh, height)
    return x0, y0, max(x1 - x0, 0), max(y1 - y0, 0)


def banner_height(lines):
    return BANNER_LINE * len(lines) + 12


def fit_for_display(image, lines, max_scale):
    height, width = image.shape[:2]
    scale = min(MAX_W / width, (MAX_H - banner_height(lines)) / height, max_scale)
    return scale, resize(image, scale)


def with_banner(shown, lines):
    banner = banner_height(lines)
    text_width = max(cv2.getTextSize(line, FONT, 0.6, 1)[0][0] for line in lines) + 20
    canvas = np.zeros((banner + shown.shape[0], max(shown.shape[1], text_width), 3), np.uint8)
    canvas[banner:, : shown.shape[1]] = shown
    for i, line in enumerate(lines):
        color = YELLOW if i == 0 else LIGHT_RED if line.startswith("Problem:") else WHITE
        cv2.putText(canvas, line, (10, BANNER_LINE * (i + 1)), FONT, 0.6, color, 1, cv2.LINE_AA)
    return canvas, banner


def wait_for_window(title):
    key = cv2.waitKey(20) & 0xFF
    if key == ESC or cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
        quit_program()
    return key


def select_boxes(title, image, lines, single=False):
    scale, shown = fit_for_display(image, lines, 1.0)
    banner = banner_height(lines)
    boxes = []
    drag = {}

    def clamp(mx, my):
        return min(max(mx, 0), shown.shape[1] - 1), min(max(my - banner, 0), shown.shape[0] - 1)

    def redraw():
        canvas, _ = with_banner(shown, lines)
        for number, (x0, y0, x1, y1) in enumerate(boxes, 1):
            cv2.rectangle(canvas, (x0, y0 + banner), (x1, y1 + banner), YELLOW, 2)
            if not single:
                cv2.putText(canvas, str(number), (x0 + 5, y0 + banner + 22), FONT, 0.7, YELLOW, 2, cv2.LINE_AA)
        if "start" in drag:
            (x0, y0), (x1, y1) = drag["start"], drag["end"]
            cv2.rectangle(canvas, (x0, y0 + banner), (x1, y1 + banner), RED, 1)
        cv2.imshow(title, canvas)

    def on_mouse(event, mx, my, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN and my >= banner and mx < shown.shape[1]:
            drag["start"] = drag["end"] = clamp(mx, my)
        elif event == cv2.EVENT_MOUSEMOVE and "start" in drag:
            drag["end"] = clamp(mx, my)
        elif event == cv2.EVENT_LBUTTONUP and "start" in drag:
            (ax, ay), (bx, by) = drag.pop("start"), clamp(mx, my)
            drag.pop("end", None)
            if abs(bx - ax) > 4 and abs(by - ay) > 4:
                if single:
                    boxes.clear()
                boxes.append((min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)))
        else:
            return
        redraw()

    cv2.namedWindow(title, cv2.WINDOW_AUTOSIZE)
    cv2.setMouseCallback(title, on_mouse)
    redraw()
    while True:
        key = wait_for_window(title)
        if key == ord("u") and boxes:
            boxes.pop()
            redraw()
        if key == ord("r"):
            boxes.clear()
            redraw()
        if key in ENTER_KEYS:
            break
    cv2.destroyWindow(title)
    result = [to_image_box((x0, y0, x1 - x0, y1 - y0), scale, image.shape) for x0, y0, x1, y1 in boxes]
    return [box for box in result if box[2] > 2 and box[3] > 2]


def fit_circle(points):
    pts = np.asarray(points, float)
    x, y = pts[:, 0], pts[:, 1]
    a = np.column_stack((x, y, np.ones(len(pts))))
    b = -(x**2 + y**2)
    (d, e, f), *_ = np.linalg.lstsq(a, b, rcond=None)
    cx, cy = -d / 2, -e / 2
    r_squared = cx**2 + cy**2 - f
    if r_squared <= 0:
        return None
    r = float(np.sqrt(r_squared))
    residual = float(np.sqrt(np.mean((np.hypot(x - cx, y - cy) - r) ** 2)))
    return (float(cx), float(cy)), r, residual


def pick_points(title, image, lines, minimum, maximum, max_scale=4.0, circle=False, preview=None):
    if preview is not None:
        lines = lines + ["Length: click the base and tip to see it."]
    scale, shown = fit_for_display(image, lines, max_scale)
    banner = banner_height(lines)
    height, img_w = image.shape[:2]
    points = []
    traced = []

    def update():
        traced.clear()
        if preview is not None and len(points) >= 2:
            traced.append(preview(points))
        redraw()

    def redraw():
        shown_lines = lines[:-1] + [traced[0][1]] if traced else lines
        canvas, _ = with_banner(shown, shown_lines)
        marks = [(int(px * scale), int(py * scale) + banner) for px, py in points]
        if traced:
            path = np.round(traced[0][0] * scale + [0, banner]).astype(np.int32).reshape(-1, 1, 2)
            cv2.polylines(canvas, [path], False, RED, 1, cv2.LINE_AA)
        elif circle and len(points) >= 3:
            fit = fit_circle(points)
            if fit is not None:
                (cx, cy), r, _ = fit
                cv2.circle(canvas, (int(cx * scale), int(cy * scale) + banner), int(r * scale), YELLOW, 1, cv2.LINE_AA)
        elif preview is None and len(marks) == 2:
            cv2.line(canvas, marks[0], marks[1], YELLOW, 1, cv2.LINE_AA)
        for i, mark in enumerate(marks, 1):
            cv2.circle(canvas, mark, 5, YELLOW, 1, cv2.LINE_AA)
            cv2.putText(canvas, str(i), (mark[0] + 7, mark[1] - 7), FONT, 0.5, YELLOW, 1, cv2.LINE_AA)
        cv2.imshow(title, canvas)

    def on_mouse(event, mx, my, flags, param):
        if event != cv2.EVENT_LBUTTONDOWN or len(points) >= maximum:
            return
        if my < banner or mx >= shown.shape[1]:
            return
        px = min(mx / scale, img_w - 1)
        py = min((my - banner) / scale, height - 1)
        points.append((px, py))
        update()

    cv2.namedWindow(title, cv2.WINDOW_AUTOSIZE)
    cv2.setMouseCallback(title, on_mouse)
    redraw()
    while True:
        key = wait_for_window(title)
        if key == ord("r"):
            points.clear()
            update()
        if key == ord("u") and points:
            points.pop()
            update()
        if key in ENTER_KEYS and len(points) >= minimum:
            break
    cv2.destroyWindow(title)
    return points


def calibrate(image, scale_mm):
    box_lines = [
        "Step 1 of 3: Calibrate with a ruler",
        "Drag a box around the part of the ruler you will click on, to zoom in.",
        "Enter = continue (no box = use the whole photo)   u = undo   r = clear   Esc = quit",
    ]
    boxes = select_boxes("Calibration", image, box_lines, single=True)
    x, y, w, h = boxes[0] if boxes else (0, 0, image.shape[1], image.shape[0])
    crop = image[y : y + h, x : x + w]
    lines = [
        "Step 1 of 3: Calibrate with a ruler",
        f"Click two ruler marks exactly {scale_mm:g} mm apart.",
        "Enter = confirm   u = undo   r = redo   Esc = quit",
    ]
    while True:
        (ax, ay), (bx, by) = pick_points("Calibration", crop, lines, 2, 2)
        distance = float(np.hypot(ax - bx, ay - by))
        if distance >= 1:
            return distance / scale_mm
        lines = [lines[0], "Problem: those two points are on top of each other. Try again."] + lines[-2:]


def calibrate_dish(image, dish_mm):
    instructions = [
        f"Click 5-8 points spread evenly around the dish rim ({dish_mm:g} mm diameter).",
        "The yellow circle should sit on the rim.",
        "Enter = confirm   u = undo   r = redo   Esc = quit",
    ]
    title = "Step 1 of 3: Calibrate with the dish rim"
    lines = [title] + instructions
    while True:
        points = pick_points("Calibration", image, lines, 5, 8, max_scale=1.0, circle=True)
        fit = fit_circle(points)
        problem = None
        if fit is None:
            problem = "Those points do not form a circle. Try again."
        else:
            (cx, cy), radius, residual = fit
            angles = np.sort(np.arctan2([p[1] - cy for p in points], [p[0] - cx for p in points]))
            largest_gap = np.degrees(np.max(np.diff(np.append(angles, angles[0] + 2 * np.pi))))
            if largest_gap > 120:
                problem = f"Points leave a {largest_gap:.0f} degree gap. Spread them all around the rim."
            elif residual > 0.02 * radius:
                problem = f"Points are {residual:.1f} px off a circle. A click probably missed the rim."
        if problem:
            print(problem)
            lines = [title, f"Problem: {problem}"] + instructions
            continue
        if residual > 0.005 * radius:
            print(f"Warning: rim is slightly out of round ({residual:.1f} px). The camera may not be straight above the dish.")
        print(f"Dish diameter in photo: {2 * radius:.0f} px")
        return 2 * radius / dish_mm


def root_feature(region, polarity):
    hsv = cv2.cvtColor(region, cv2.COLOR_BGR2HSV).astype(np.float32)
    saturation, value = hsv[:, :, 1], hsv[:, :, 2]
    if polarity == "light":
        return (255 - saturation) * value / 255
    return 255 - value


def ridge_strength(feature):
    smoothed = cv2.GaussianBlur(feature, (0, 0), 0.7)
    ridges = sato(smoothed, sigmas=RIDGE_SIGMAS, black_ridges=False)
    return np.clip(ridges / (np.percentile(ridges, 99.5) + 1e-9), 0, 1)


def snap(ridge, point):
    x, y = int(round(point[0])), int(round(point[1]))
    y0, y1 = max(y - SNAP_RADIUS, 0), min(y + SNAP_RADIUS + 1, ridge.shape[0])
    x0, x1 = max(x - SNAP_RADIUS, 0), min(x + SNAP_RADIUS + 1, ridge.shape[1])
    window = ridge[y0:y1, x0:x1]
    row, col = np.unravel_index(np.argmax(window), window.shape)
    return y0 + int(row), x0 + int(col)


def longest_run(flags):
    best = run = 0
    for flag in flags:
        run = run + 1 if flag else 0
        best = max(best, run)
    return best


class RidgeTracer:
    def __init__(self, image, box, polarity):
        x, y, w, h = box
        height, width = image.shape[:2]
        self.scale = min(1.0, WORK_SIZE / max(height, width))
        pad = int(np.ceil(REGION_PAD / self.scale))
        self.x0, self.y0 = max(x - pad, 0), max(y - pad, 0)
        x1, y1 = min(x + w + pad, width), min(y + h + pad, height)
        self.box_offset = np.array([x - self.x0, y - self.y0], float)
        self.box_origin = np.array([x, y], float)
        self.region = resize(image[self.y0 : y1, self.x0 : x1], self.scale)
        polarities = ["light", "dark"] if polarity == "auto" else [polarity]
        self.ridges = {name: ridge_strength(root_feature(self.region, name)) for name in polarities}
        self.costs = {name: 1.0 / (ridge + COST_FLOOR) for name, ridge in self.ridges.items()}

    def to_work(self, point):
        x, y = (np.asarray(point, float) + self.box_offset) * self.scale
        rows, cols = self.region.shape[:2]
        return min(max(x, 0), cols - 1), min(max(y, 0), rows - 1)

    def route(self, polarity, points):
        ridge, cost = self.ridges[polarity], self.costs[polarity]
        anchors = [snap(ridge, self.to_work(point)) for point in points]
        cells = []
        for start, end in zip(anchors, anchors[1:]):
            segment, _ = route_through_array(cost, start, end, fully_connected=True, geometric=True)
            cells.extend(segment if not cells else segment[1:])
        cells = np.array(cells)
        return cells, float(np.mean(ridge[cells[:, 0], cells[:, 1]]))

    def trace(self, points):
        polarity, cells = None, None
        best_score = -1.0
        for name in self.ridges:
            candidate, score = self.route(name, points)
            if score > best_score:
                polarity, cells, best_score = name, candidate, score
        work_path = cells[:, ::-1].astype(float)
        box_path = work_path / self.scale - self.box_offset
        weak = self.ridges[polarity][cells[:, 0], cells[:, 1]] < WEAK_RIDGE
        return box_path, polarity, longest_run(weak) / self.scale

    def preview(self, points):
        return self.trace(points)[0]

    def measure(self, points):
        box_path, polarity, weak_px = self.trace(points)
        path = smooth(box_path + self.box_origin)
        return Measurement(polyline_length(path), path, polarity, weak_px, len(points))

    def debug_view(self, measurement):
        ridge = (self.ridges[measurement.polarity] * 255).astype(np.uint8)
        heat = cv2.applyColorMap(ridge, cv2.COLORMAP_INFERNO)
        overlay = self.region.copy()
        work = (measurement.path - [self.x0, self.y0]) * self.scale
        cv2.polylines(overlay, [np.round(work).astype(np.int32).reshape(-1, 1, 2)], False, RED, 1, cv2.LINE_AA)
        combined = np.hstack([self.region, heat, overlay])
        return resize(combined, display_scale(combined.shape, 4.0))


def smooth(path, window=7):
    if len(path) <= window:
        return path
    pad = window // 2
    padded = np.pad(path, ((pad, pad), (0, 0)), mode="edge")
    kernel = np.ones(window) / window
    result = np.column_stack([np.convolve(padded[:, k], kernel, mode="valid") for k in range(2)])
    result[0], result[-1] = path[0], path[-1]
    return result


def polyline_length(path):
    if len(path) < 2:
        return 0.0
    return float(np.sum(np.hypot(*np.diff(path, axis=0).T)))


def outlined_text(image, text, origin, scale, thickness):
    cv2.putText(image, text, origin, FONT, scale, BLACK, thickness + 3, cv2.LINE_AA)
    cv2.putText(image, text, origin, FONT, scale, GREEN, thickness, cv2.LINE_AA)


def annotate(image, results):
    out = image.copy()
    size = max(out.shape[:2])
    thickness = max(1, round(size / 900))
    font_scale = max(0.5, size / 1600)
    text_thickness = max(1, round(size / 600))
    for number, m, _ in results:
        points = np.round(m.path).astype(np.int32).reshape(-1, 1, 2)
        cv2.polylines(out, [points], False, RED, thickness, cv2.LINE_AA)
        cv2.circle(out, tuple(int(v) for v in m.path[0]), thickness + 2, YELLOW, -1, cv2.LINE_AA)
        tip = tuple(int(v) for v in m.path[-1])
        outlined_text(out, str(number), (tip[0] + 4, tip[1] + 4), font_scale, text_thickness)
    line_height = int(32 * font_scale) + 6
    for row, (number, _, length_mm) in enumerate(results, 1):
        outlined_text(out, f"#{number}: {length_mm:.2f} mm", (10, 10 + row * line_height), font_scale, text_thickness)
    return out


def show_and_wait(title, image, lines):
    _, shown = fit_for_display(image, lines, 1.0)
    cv2.imshow(title, with_banner(shown, lines)[0])
    while cv2.waitKey(50) == -1:
        if cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
            return
    cv2.destroyWindow(title)


def resolve(path):
    path = path.expanduser()
    if path.exists() or path.is_absolute():
        return path
    beside_script = SCRIPT_DIR / path
    return beside_script if beside_script.exists() else path


def collect_images(paths):
    found = []
    for path in map(resolve, paths):
        if path.is_dir():
            found.extend(
                p
                for p in sorted(path.iterdir())
                if p.suffix.lower() in IMAGE_EXTENSIONS and not p.stem.endswith("_measured")
            )
        elif path.suffix.lower() in IMAGE_EXTENSIONS:
            found.append(path)
        else:
            print(f"Skipping {path}: only {', '.join(sorted(IMAGE_EXTENSIONS))} files are supported.")
    return found


def load_image(path):
    if not path.exists():
        print(f"Could not find {path.name}. Looked in {Path.cwd()} and {SCRIPT_DIR}.")
        return None
    data = np.fromfile(str(path), dtype=np.uint8)
    if path.suffix.lower() != ".png":
        image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    else:
        image = cv2.imdecode(data, cv2.IMREAD_UNCHANGED)
        if image is not None:
            if image.dtype != np.uint8:
                image = cv2.convertScaleAbs(image, alpha=255.0 / np.iinfo(image.dtype).max)
            if image.ndim == 2:
                image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
            elif image.shape[2] == 4:
                alpha = image[:, :, 3:].astype(np.float32) / 255.0
                image = (image[:, :, :3] * alpha + 255 * (1 - alpha)).astype(np.uint8)
    if image is None:
        print(f"Could not read {path}: the file may be damaged or not really a {path.suffix} image.")
    return image


def process(path, args, writer):
    image = load_image(path)
    if image is None:
        return
    print(f"\n=== {path.name} ===")

    if args.px_per_mm:
        px_per_mm = args.px_per_mm
    elif args.dish_mm:
        px_per_mm = calibrate_dish(image, args.dish_mm)
    else:
        px_per_mm = calibrate(image, args.scale_mm)
    print(f"Scale: {px_per_mm:.3f} px/mm (reuse with --px-per-mm {px_per_mm:.3f})")

    box_lines = [
        "Step 2 of 3: Select the radicles",
        "Drag a box around each radicle you want to measure. Boxes may overlap.",
        "Enter = done   u = undo last box   r = clear all   Esc = quit",
    ]
    boxes = select_boxes("Select radicles", image, box_lines)
    if not boxes:
        print("No radicles selected.")
        return

    results = []
    for number, box in enumerate(boxes, 1):
        x, y, w, h = box
        lines = [
            f"Step 3 of 3: Trace radicle {number} of {len(boxes)}",
            "Click the radicle BASE (where it leaves the seed), then its TIP.",
            "If the red line jumps to another root, click on the right root in between.",
            "Enter = accept   u = undo   r = restart   Esc = quit",
        ]
        tracer = RidgeTracer(image, box, args.polarity)

        def preview(points):
            path = tracer.preview(points)
            return path, f"Length: {polyline_length(smooth(path)) / px_per_mm:.2f} mm"

        clicks = pick_points("Trace radicle", image[y : y + h, x : x + w], lines, 2, 12, preview=preview)
        m = tracer.measure(clicks)
        length_mm = m.length_px / px_per_mm
        print(f"Radicle {number}: {length_mm:.2f} mm ({m.length_px:.1f} px, {m.polarity} root, {m.clicks} clicks)")
        if m.weak_px > WEAK_WARNING_PX:
            print(f"  Warning: {m.weak_px / px_per_mm:.1f} mm of the trace crosses an area with no visible root. Check it, or add a point there.")
        writer.writerow([path.name, number, f"{length_mm:.3f}", f"{m.length_px:.1f}", f"{px_per_mm:.4f}", f"{m.polarity} trace, {m.clicks} clicks"])
        results.append((number, m, length_mm))
        if args.debug:
            debug_lines = [
                f"Debug: radicle {number}",
                "Left: original   Middle: root strength (bright = root)   Right: traced path",
                "Press any key to continue",
            ]
            show_and_wait("Debug", tracer.debug_view(m), debug_lines)

    annotated = annotate(image, results)
    output = path.with_name(f"{path.stem}_measured.png")
    cv2.imwrite(str(output), annotated)
    print(f"Saved {output}")
    entries = [f"#{number}: {length_mm:.2f} mm" for number, _, length_mm in results]
    summary = ["   ".join(entries[i : i + 5]) for i in range(0, len(entries), 5)]
    result_lines = [
        f"Done: {len(results)} radicle(s) measured in {path.name}",
        *summary,
        f"Saved to {output.name} and {args.csv.name}.   Press any key to continue",
    ]
    show_and_wait("Results", annotated, result_lines)


def main():
    args = parse_args()
    new_file = not args.csv.exists()
    with args.csv.open("a", newline="") as handle:
        writer = csv.writer(handle)
        if new_file:
            writer.writerow(["image", "radicle", "length_mm", "length_px", "px_per_mm", "method"])
        images = collect_images(args.images)
        if not images:
            print("No .png or .jpg images to measure.")
        for path in images:
            process(path, args, writer)
            handle.flush()
    cv2.destroyAllWindows()
    print(f"\nResults appended to {args.csv}")


if __name__ == "__main__":
    main()
