"""Offline control: match public PDF image resources against separate PMC main figures.
Usage: python3 -B tests/public_pairs.py PMC.id.json file.pdf /dir/of/jpgs /new/output
The media directory must contain original PMC basenames, not renumbered filenames.
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(
    0,
    str(
        Path(__file__).resolve().parents[1]
        / "plugins/figure-audit/skills/screen-figures/scripts"
    ),
)
import audit


def check(path, obj):
    if (
        hashlib.md5(path.read_bytes(), usedforsecurity=False).hexdigest()
        != parse_qs(urlsplit(obj).query)["md5"][0]
    ):
        raise ValueError("File integrity mismatch " + path.name)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for opt in ("metadata", "pdf", "media", "out"):
        p.add_argument(opt, type=Path)
    args = p.parse_args()
    d = json.loads(args.metadata.read_text(encoding="utf8"))
    check(args.pdf, d["pdf_url"])
    pairs = []
    for x in d["media_urls"]:
        folder = Path(urlsplit(x).path)
        n = re.search(r"\.g(\d+)\.jpg$", folder.name)
        if not n:
            continue
        path = args.media / folder.name
        check(path, x)
        pairs.append((int(n[1]), path))
    if not pairs:
        raise ValueError("This example requires PMC .gNNN.jpg main figures.")
    audit.run(
        argparse.Namespace(
            inputs=[args.pdf, *[f for _, f in pairs]],
            out=args.out,
            extract_only=False,
            target_only=True,
            max_assets=200,
            blot=False,
        )
    )
    data = json.loads((args.out / "report.json").read_text(encoding="utf8"))
    assets = {x["id"]: x for x in data["assets"]}
    regions = {
        x["id"]: x.get("caption", "") for page in data["pages"] for x in page["regions"]
    }
    hits = set()
    extra = []
    for h in data["findings"]:
        a = assets[h["a"]]
        n = pairs[int(assets[h["b"]]["source"][1:]) - 2][0]
        cap = regions.get(a.get("region"), "")
        z = re.match(r"(?i)^fig(?:ure)?\.?\s*(\d+)\b", cap)
        if z and int(z[1]) == n:
            hits.add(n)
        else:
            extra.append([h["a"], h["b"], n, cap[:24]])
    result = {
        "pmcid": d["pmcid"],
        "figures": len(pairs),
        "same_number": sorted(hits),
        "other_number_or_uncertain": extra,
        "expected_not_found": sorted({n for n, _ in pairs} - hits),
    }
    (args.out / "validation.json").write_text(
        json.dumps(result, indent=2), encoding="utf8"
    )
    print(result)


if __name__ == "__main__":
    main()
