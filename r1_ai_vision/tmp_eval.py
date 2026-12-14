import cv2, numpy as np
import accuracy_test as at
rng = np.random.default_rng(7)
conf = {}
for name in at.BASE_HUE:
    for _ in range(120):
        _, padded, centre = at.make_roi(name, rng)
        got = at.classify_new(centre)
        conf[(name, got)] = conf.get((name, got), 0) + 1
for truth in at.BASE_HUE:
    row = {got: n for (t, got), n in conf.items() if t == truth}
    print(f"{truth:<7}", {k: v for k, v in sorted(row.items(), key=lambda kv: -kv[1])})
