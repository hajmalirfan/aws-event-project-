"""Colour-accuracy benchmark - no camera, no internet, no robot required.

    python accuracy_test.py

Builds synthetic object crops with known ground-truth colours under realistic
conditions (dim light, washed-out saturation, sensor noise, blur, JPEG
artefacts, white logos and cluttered backgrounds) and reports how often the
classifier gets the colour right.

It compares three setups:

    old          raw HSV pixel counts, padded object box   (previous code)
    +weights     saturation/value-weighted vote, padded box
    +centre      weighted vote on the centre of the box     (current code)

Run it after changing ``vision/colors.py`` or the colour crop in the pipeline.
"""

from __future__ import annotations

import cv2
import numpy as np

from vision.colors import HSV_RANGES, color_scores, detect_dominant_color

# Hue (OpenCV 0-179) that represents each colour name.
BASE_HUE = {
    "Red": 0,
    "Orange": 17,
    "Yellow": 29,
    "Green": 60,
    "Blue": 110,
    "Purple": 148,
}

# Flat, unsaturated things must stay Unknown instead of picking up a tint.
NEUTRAL = {
    "white": (235, 235, 235),
    "grey": (128, 130, 132),
    "black": (18, 18, 18),
    "warm white": (232, 236, 240),
    "cool grey": (140, 138, 134),
}

MIN_COVERAGE = 0.12


def classify_old(roi: np.ndarray) -> str:
    """The previous classifier: plain pixel count, highest coverage wins."""
    if roi.size == 0:
        return "Unknown"
    scores = color_scores(roi)
    name = max(scores, key=scores.get)
    return name if scores[name] >= MIN_COVERAGE else "Unknown"


def classify_new(roi: np.ndarray) -> str:
    if roi.size == 0:
        return "Unknown"
    return detect_dominant_color(roi, MIN_COVERAGE)[0]


def hsv_patch(hue: int, saturation: int, value: int, size: int) -> np.ndarray:
    hsv = np.full((size, size, 3), (hue, saturation, value), np.uint8)
    return cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)


def make_roi(
    name: str, rng: np.random.Generator, *, neutral: bool = False
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (object_box, padded_roi, centre_roi) for one synthetic sample."""
    size = 160
    object_side = 104

    if neutral:
        base = np.zeros((object_side, object_side, 3), np.uint8)
        base[:] = NEUTRAL[name]
    else:
        hue = BASE_HUE[name]
        # Hue wobble stays inside the colour's own band (Red wraps at 180),
        # so the nearest labelled colour is still the ground truth.
        if name == "Red":
            hue = int(rng.choice([0, 179])) + int(rng.integers(-4, 3))
        else:
            hue = BASE_HUE[name] + int(rng.integers(-4, 5))
        hue %= 180
        saturation = int(rng.integers(90, 256))
        value = int(rng.integers(55, 256))
        base = hsv_patch(hue, saturation, value, object_side)

        # Simulate shading across the object (soft gradient).
        gradient = np.linspace(0.55, 1.0, object_side, dtype=np.float32)
        base = np.clip(
            base.astype(np.float32) * gradient[None, :, None], 0, 255
        ).astype(np.uint8)

        # Indoor white balance: warm or cool cast over the whole object.
        gains = rng.uniform(0.78, 1.18, 3).astype(np.float32)
        base = np.clip(
            base.astype(np.float32) * gains[None, None, :], 0, 255
        ).astype(np.uint8)

        # White logo / label stripes.
        if rng.random() < 0.35:
            x = int(rng.integers(10, object_side - 30))
            cv2.rectangle(base, (x, 20), (x + 14, 90), (245, 245, 245), -1)

    # Blur and sensor noise, then JPEG artefacts.
    if rng.random() < 0.6:
        base = cv2.GaussianBlur(base, (5, 5), 0)
    noise = rng.normal(0, 12, base.shape).astype(np.float32)
    base = np.clip(base.astype(np.float32) + noise, 0, 255).astype(np.uint8)

    # Background: grey, wood or a random dull tint behind the object.
    background = np.zeros((size, size, 3), np.uint8)
    kind = rng.random()
    if kind < 0.45:
        background[:] = (110, 110, 110)
    elif kind < 0.75:
        background[:] = (90, 125, 160)  # warm wood-ish
    else:
        background[:] = (int(rng.integers(40, 210)), int(rng.integers(40, 210)),
                         int(rng.integers(40, 210)))

    offset = (size - object_side) // 2
    background[offset : offset + object_side, offset : offset + object_side] = base
    box = (offset, offset, offset + object_side, offset + object_side)

    _, encoded = cv2.imencode(".jpg", background, [cv2.IMWRITE_JPEG_QUALITY, 78])
    background = cv2.imdecode(encoded, cv2.IMREAD_COLOR)

    return box, padded_crop(background, box), centre_crop(background, box)


def padded_crop(frame: np.ndarray, box: tuple[int, int, int, int]) -> np.ndarray:
    """What the old pipeline fed the classifier: box + 8% background."""
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = box
    pad_x, pad_y = int((x2 - x1) * 0.08), int((y2 - y1) * 0.08)
    return frame[max(0, y1 - pad_y) : min(h, y2 + pad_y),
                 max(0, x1 - pad_x) : min(w, x2 + pad_x)]


def centre_crop(frame: np.ndarray, box: tuple[int, int, int, int]) -> np.ndarray:
    """What the current pipeline feeds the classifier: centre 70% of the box."""
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = box
    inset_x, inset_y = int((x2 - x1) * 0.15), int((y2 - y1) * 0.15)
    return frame[max(0, y1 + inset_y) : min(h, y2 - inset_y),
                 max(0, x1 + inset_x) : min(w, x2 - inset_x)]


def run_trials(seed: int = 7, per_class: int = 120) -> None:
    rng = np.random.default_rng(seed)
    trials: list[tuple[str, np.ndarray, np.ndarray]] = []
    neutral_trials: list[tuple[str, np.ndarray, np.ndarray]] = []

    for name in BASE_HUE:
        for _ in range(per_class):
            _, padded, centre = make_roi(name, rng)
            trials.append((name, padded, centre))

    for name in NEUTRAL:
        for _ in range(per_class // 2):
            _, padded, centre = make_roi(name, rng, neutral=True)
            neutral_trials.append(("Unknown", padded, centre))

    total = len(trials)
    print(f"Colour benchmark: {total} coloured samples + "
          f"{len(neutral_trials)} neutral samples\n")

    print(f"{'setup':<10} {'coloured correct':>17} {'neutral Unknown':>17} "
          f"{'wrong colour':>13}")
    print("-" * 62)

    def score(classify, use_centre: bool) -> tuple[int, int, int]:
        correct = neutral_ok = wrong = 0
        for truth, padded, centre in trials:
            got = classify(centre if use_centre else padded)
            correct += got == truth
            wrong += got not in (truth, "Unknown")
        for _, padded, centre in neutral_trials:
            neutral_ok += classify(centre if use_centre else padded) == "Unknown"
        return correct, neutral_ok, wrong

    for label, classify, use_centre in [
        ("old", classify_old, False),
        ("+weights", classify_new, False),
        ("+centre", classify_new, True),
    ]:
        correct, neutral_ok, wrong = score(classify, use_centre)
        print(f"{label:<10} {correct:>10}/{total:<6} {neutral_ok:>10}/"
              f"{len(neutral_trials):<6} {wrong:>13}")

    print("\nNotes")
    print("- 'old' is the original code path; '+centre' is what the app uses now.")
    print("- 'wrong colour' counts confidently wrong answers (not Unknown).")
    print("- Neutral samples must stay Unknown: white/grey/black is not a colour.")


if __name__ == "__main__":
    cv2.setNumThreads(1)
    run_trials()
