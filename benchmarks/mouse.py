"""Controlled transformations of three public mouse photos. No network access."""

import argparse
import contextlib
import io
import json
import tempfile
from itertools import combinations
from pathlib import Path

from PIL import Image, ImageOps

from samples.build import PHOTOS, reflected_crop

from .evaluate import audit


def cases(tmp):
    originals = sorted(PHOTOS.glob("*.jpg"))
    if len(originals) != 3:
        raise ValueError("Expected the three bundled photographs")
    for i, path in enumerate(originals, 1):
        tag = f"photo-{i}"
        with Image.open(path) as raw:
            ref = raw.convert("RGB")
        ref.thumbnail((960, 960), Image.Resampling.LANCZOS)
        base = tmp / f"{tag}.png"
        ref.save(base)
        w, h = ref.size
        for name, im in [
            ("rotate", ref.transpose(Image.Transpose.ROTATE_90)),
            ("mirrored-crop", reflected_crop(ref)),
            (
                "small-crop",
                ref.crop((w // 2 - 40, h // 2 - 40, w // 2 + 40, h // 2 + 40)),
            ),
            ("resize-jpeg", ref.resize((w // 2, h // 2), Image.Resampling.LANCZOS)),
        ]:
            dest = tmp / f"{tag}-{name}.jpg"
            im.save(dest, quality=75)
            yield {
                "id": dest.stem,
                "task": "pair",
                "positive": True,
                "inputs": [base, dest],
            }
        patch = ref.crop((w // 4, h // 4, w // 2, h // 2))
        for name, section in [
            ("clone", patch),
            ("mirrored-clone", ImageOps.mirror(patch)),
        ]:
            clone = ref.copy()
            clone.paste(section, (w * 5 // 8, h * 5 // 8))
            dest = tmp / f"{tag}-{name}.png"
            clone.save(dest)
            yield {
                "id": dest.stem,
                "task": "within",
                "positive": True,
                "inputs": [dest],
            }
        yield {
            "id": f"{tag}-clean",
            "task": "within",
            "positive": False,
            "inputs": [base],
        }
    for a, b in combinations((1, 2, 3), 2):
        yield {
            "id": f"distinct-{a}-{b}",
            "task": "pair",
            "positive": False,
            "inputs": [tmp / f"photo-{a}.png", tmp / f"photo-{b}.png"],
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument(
        "--mode", choices=["enhanced", "classic", "detailed"], default="classic"
    )
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if args.baseline and args.mode != "classic":
        parser.error("--baseline reproduces the old classic check only")
    args.out.mkdir(parents=True, mode=0o700, exist_ok=False)
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for row in cases(Path(tmp)):
            dest = args.out / row["id"]
            inputs = row.pop("inputs")
            opts = argparse.Namespace(
                inputs=inputs,
                mode=args.mode,
                mouse=True,
                no_within_mirror=args.baseline,
                out=dest,
                max_assets=2,
                extract_only=False,
                blot=False,
            )
            with contextlib.redirect_stdout(io.StringIO()):
                status = audit.run(opts)
            report = json.loads((dest / "report.json").read_text(encoding="utf-8"))
            if status or report["coverage"]["prepared"] != len(inputs):
                raise ValueError(f"Incomplete mouse case {dest}")
            kinds = [
                h["kind"]
                for h in report["findings"]
                if (h["kind"] == "within") == (row["task"] == "within")
            ]
            hints = [
                hit["mouse_hint"]["area"]
                for hit in report["findings"]
                if "mouse_hint" in hit
                and (hit["kind"] == "within") == (row["task"] == "within")
            ]
            row["area"] = hints
            rows.append({**row, "detected": bool(kinds), "hits": kinds})
            print(row["id"], "expected", row["positive"], "found", kinds)
    result = {
        "baseline": args.baseline,
        "mode": args.mode,
        "version": audit.VERSION,
        "environment": report["environment"],
        "cases": rows,
    }
    (args.out / "summary.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
