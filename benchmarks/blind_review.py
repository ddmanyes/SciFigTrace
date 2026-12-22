"""Prepare local, unmarked review packets. Keep the key and source manifest private."""

import argparse
import csv
import json
import secrets
from hashlib import sha256
from pathlib import Path
from PIL import Image, ImageOps

FIELDS = ("id", "decision", "reason")
DECISIONS = {"overlap", "no_overlap", "uncertain", "unreadable"}


def pixels(path):
    with Image.open(path) as im:
        rgb = ImageOps.exif_transpose(im).convert("RGB")
        return Image.frombytes("RGB", rgb.size, rgb.tobytes())


def prepare(manifest, out):
    """Both sides must declare paper and original image IDs, including derived crops."""
    rows = json.loads(manifest.read_text(encoding="utf8"))
    seen = {}
    queue = []
    for i, row in enumerate(rows):
        split = row["split"]
        if split not in {"development", "heldout"}:
            raise ValueError("Invalid split")
        for side in "ab":
            im = pixels(manifest.parent / row[side])
            digest = sha256(str(im.size).encode() + im.tobytes()).hexdigest()
            for key, value in [
                ("paper", row["paper_" + side]),
                ("source", row["source_" + side]),
                ("pixels", digest),
            ]:
                if not isinstance(value, str) or not value.strip():
                    raise ValueError("Missing group")
                group = (key, value.strip().casefold())
                if seen.setdefault(group, split) != split:
                    raise ValueError(f"Shared {key} across splits at row {i + 1}")
        if split == "heldout":
            queue.append((secrets.token_hex(8), i, row))
    if not queue:
        raise ValueError("No heldout pairs")
    out.mkdir(exist_ok=False)
    key = {}
    for reviewer in ("first", "second"):
        folder = out / reviewer
        folder.mkdir()
        with (folder / "decisions.csv").open("x", newline="", encoding="utf8") as f:
            writer = csv.writer(f)
            writer.writerow(FIELDS)
            secrets.SystemRandom().shuffle(queue)
            for code, i, row in queue:
                key[code] = i + 1
                writer.writerow((code, "", ""))
                for side in "ab":
                    pixels(manifest.parent / row[side]).save(
                        folder / (code + "-" + side + ".png")
                    )
    (out / "private-key.json").write_text(json.dumps(key, indent=2), encoding="utf8")


def decisions(path, key):
    out = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f)
        if tuple(rows.fieldnames or ()) != FIELDS:
            raise ValueError("Unexpected columns")
        for r in rows:
            code = r["id"]
            if (
                code in out
                or r["decision"] not in DECISIONS
                or not (r["reason"] or "").strip()
            ):
                raise ValueError("Missing, invalid or duplicated decision")
            out[code] = r["decision"]
    if out.keys() != key.keys():
        raise ValueError("Incomplete or unknown case IDs")
    return out


def compare(folder):
    key = json.loads((folder / "private-key.json").read_bytes())
    a, b = (
        decisions(folder / name / "decisions.csv", key) for name in ("first", "second")
    )
    pending = [i for i in key if a[i] != b[i] or a[i] not in {"overlap", "no_overlap"}]
    return {"pairs": len(key), "needs_adjudication": pending}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--prepare", type=Path, metavar="MANIFEST")
    args = parser.parse_args()
    if args.prepare:
        prepare(args.prepare, args.out)
    else:
        print(json.dumps(compare(args.out), indent=2))


if __name__ == "__main__":
    main()
