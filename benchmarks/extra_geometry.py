"""Post-hoc coverage supplement. Keep the main sample intact and exclude its sources."""

import argparse
import io
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from PIL import Image

from .external import BIO, CLS, IDD, checked, digest, entries, prepare
from .geometry import EDD, cases, evaluate, run, transform


def supplement(folder, dev, test):
    # Repeat the fixed selection, without running the detector a second time.
    seen = set()
    used = set()
    for group, _, p, a, b, _ in cases(folder, dev, test):
        if group == "new_unlabeled":
            used.add(p)
        seen.update(digest(io.BytesIO(blob)) for blob in (a, b))
    if len(used) != 200:
        raise ValueError("Incomplete original sample")
    for r in prepare(dev, 1000):
        seen.add(digest(dev / "train" / (r["case_id"] + ".png")))
    for name, sha in (("edd", EDD), ("idd", IDD)):
        used.update(json.loads(checked(folder / (name + "_gt.json"), sha).read_bytes()))
    labels = json.loads(checked(folder / "classification.json", CLS).read_bytes())
    order = ("FACS", "Macroscopy", "Microscopy")
    candidates = []
    for k in order:
        for p in sorted(set(labels) - used):
            filenames = sorted(f for f, c in labels[p].items() if c == k)
            if len(filenames) >= 2:
                candidates.append((k, p, *filenames[:2]))
    wanted = {
        f"biofors_images/{p}/{n}": (p, n) for k, p, x, y in candidates for n in (x, y)
    }
    images = {
        wanted[name]: blob
        for name, blob in entries(
            checked(folder / "biofors_images.tar", BIO), wanted.__contains__
        )
    }
    counts = dict.fromkeys(order, 0)
    for k, p, x, y in candidates:
        if p in used or counts[k] >= 30:
            continue
        a, b = images[p, x], images[p, y]
        hashes = {digest(io.BytesIO(blob)) for blob in (a, b)}
        if (
            len(hashes) != 2
            or hashes & seen
            or any(min(Image.open(io.BytesIO(blob)).size) < 24 for blob in (a, b))
        ):
            continue
        used.add(p)
        seen.update(hashes)
        yield "extra_unlabeled", k, p, a, b, None
        changed, truth = transform(a, counts[k] % 2 == 1)
        counts[k] += 1
        yield "extra_transformed", k, p, a, changed, truth


if __name__ == "__main__":
    import contextlib

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("dev", type=Path)
    parser.add_argument("test_file", type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    with contextlib.redirect_stdout(io.StringIO()):
        inputs = list(supplement(args.folder, args.dev, args.test_file))
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        rows = list(pool.map(run, inputs, chunksize=2))
    print(json.dumps(evaluate(rows), indent=2))
