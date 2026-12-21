"""Resolve a fixed balanced public sample. Downloading is explicitly opt-in."""

import argparse
import csv
import hashlib
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REVISION = "8a247675d5b11ac4547971850c65a1632fb134ee"
ROOT = f"https://huggingface.co/datasets/Emulated-Inc/copymove/resolve/{REVISION}/"
MANIFEST = "dfba2322dc4eb9539b5540f7f12468e235a9bda798da6d8870e080691db274b3"
SIZE = 200


def select(rows, n, offset=0):
    if n < 1 or offset < 0 or len({r["case_id"] for r in rows}) != len(rows):
        raise ValueError("Invalid count or duplicate case")
    groups = [[], []]
    for row in rows:
        if not re.fullmatch(r"[0-9]{6}", row["case_id"]):
            raise ValueError("Invalid case ID")
        groups[int(row["annotation"] != "authentic")].append(row)
    if min(map(len, groups)) < n + offset:
        raise ValueError("Insufficient cases for a balanced sample")

    def rank(r):
        return hashlib.sha256(("figure-audit-v1/" + r["case_id"]).encode()).digest()

    a, b = [sorted(group, key=rank)[offset : offset + n] for group in groups]
    return [x for pair in zip(a, b) for x in pair]


def get(path, key, digest, size, download):
    def check(p):
        if p.is_symlink() or p.stat().st_size != size:
            raise ValueError(f"Unexpected size or link: {p}")
        with p.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError(f"SHA256 mismatch: {p}")

    if not path.exists() and download:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
            part = Path(tmp) / "download"
            subprocess.run(
                [
                    "curl",
                    "--proto",
                    "=https",
                    "-fsSL",
                    "--retry",
                    "3",
                    "--max-time",
                    "150",
                    "--max-filesize",
                    str(size),
                    "-o",
                    str(part),
                    ROOT + key,
                ],
                check=True,
            )
            check(part)
            part.replace(path)
    check(path)


def prepare(cache, n=SIZE, download=False, offset=0):
    manifest = cache / "data.manifest.tsv"
    get(manifest, manifest.name, MANIFEST, 418209, download)
    with manifest.open(encoding="utf-8") as f:
        index = {
            p: (digest, int(size)) for digest, size, p in csv.reader(f, delimiter="\t")
        }

    def fetch(name):
        get(cache / name, "data/" + name, *index[name], download)

    fetch("train.csv")
    with (cache / "train.csv").open(encoding="utf-8", newline="") as f:
        rows = select(list(csv.DictReader(f)), n, offset)
    paths = [f"train/{r['case_id']}.png" for r in rows]
    if len({index[p][0] for p in paths}) != len(paths):
        raise ValueError("Duplicate file in sampled cases")
    with ThreadPoolExecutor(max_workers=5) as pool:
        for i, _ in enumerate(pool.map(fetch, paths), 1):
            if i % 20 == 0 or i == len(paths):
                print(f"Verified {i}/{len(paths)}", flush=True)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--per-class", type=int, default=SIZE)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    prepare(args.cache, args.per_class, args.download, args.offset)
