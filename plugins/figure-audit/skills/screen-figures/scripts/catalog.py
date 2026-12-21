# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy>=1.26,<3", "Pillow>=10.3,<13", "opencv-python-headless>=4.10,<6", "PyMuPDF>=1.24.10,<1.29"]
# ///
"""Add verified local reports to a private catalog or search it without modifying it."""

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
from contextlib import closing
from html import escape
from pathlib import Path

import review
from PIL import Image
from reproimage.analysis import compare, fingerprint

MAX = 500
APP_ID = 1397118001


def read(path):
    if path.is_symlink() or path.stat().st_size > 64 * 1024**2:
        raise ValueError("Expected a local, bounded JSON report")
    return json.loads(path.read_text(encoding="utf8"))


def entries(folder, adding):
    root = folder.resolve(strict=True)
    meta = {}
    if (root / "history.json").exists():
        history = read(root / "history.json")
        if (
            history.get("schema") != "figure-audit-history/1"
            or (root / "review").is_symlink()
        ):
            raise ValueError("Invalid history folder")
        meta = {r["source_id"]: r for r in history["records"] if r.get("source_id")}
        meta["D001"] = history["target"]
        root = root / "review"
    data = read(root / "report.json")
    if data.get("schema") != "figure-audit/1" or data["settings"]["extract_only"]:
        raise ValueError("Expected an analyzed report")
    if str(data.get("version","")).startswith("1.") or (root / review.MANIFEST).exists():
        review.verify(root)
    if data.get("warnings"):
        print("Partial report / 來源有涵蓋限制", folder.name, file=sys.stderr)
    pages = {p["id"]: p["page"] for p in data["pages"]}
    sources = {s["id"]: s for s in data["sources"]}
    for a in data["assets"]:
        doc = a["source"]
        if meta and (adding == (doc == "D001")):
            continue
        source = sources[doc]
        item = meta.get(doc, {})
        if item.get("sha256") and item["sha256"] != source["sha256"]:
            raise ValueError("History and source digest differ")
        for field, pattern in [
            ("preview", r"preview/I\d+\.png"),
            ("raw", r"originals/I\d+\.[A-Za-z0-9]{1,8}"),
        ]:
            val = a[field]
            file = root / val
            if not re.fullmatch(pattern, val) or file.resolve(strict=True) != file:
                raise ValueError("Unexpected asset path")
        with (root / a["raw"]).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != a["sha256"]:
                raise ValueError("Original asset changed")
        fp = fingerprint(root / a["preview"])
        if any(fp[key] != a["hashes"][key] for key in ("dhash", "phash")):
            raise ValueError("Preview fingerprint mismatch")
        with Image.open(root / a["preview"]) as preview:
            flat = preview.convert("L").getextrema()
        yield {
            "file": source["file"],
            "document": source["sha256"],
            "asset": a["id"],
            "page": pages.get(a.get("page")),
            "rect_pt": a.get("rect_pt"),
            "doi": item.get("doi"),
            "pmcid": item.get("pmcid"),
            "date": item.get("date"),
            "partial": bool(data.get("warnings"))
            or bool(meta and history.get("notices")),
            "sha256": a["sha256"],
            "pixel_digest": a["pixel_digest"],
            "flat": flat[1] - flat[0] < 6,
            "variants": fp["_variants"],
        }


def hashes(e):
    return dict(
        e["variants"]["identity"],
        file_sha256=e["sha256"],
        pixel_sha256=e["pixel_digest"],
        _variants=e["variants"],
    )


def compact(e):
    return {k: v for k, v in e.items() if k not in ("variants", "flat")}


def find(db, folder, out):
    if out.exists():
        raise ValueError("Choose a new report folder")
    queries = list(entries(folder, False))
    if not queries:
        raise ValueError("No query images")
    matches = []
    pairs = 0
    limited = any(q["partial"] for q in queries)
    for doc, raw in db.execute(
        "SELECT document,record FROM panels ORDER BY document,asset"
    ):
        prior = json.loads(raw)
        limited = limited or prior.get("partial", False)
        for q in queries:
            if q["document"] == doc:
                continue
            pairs += 1
            hit = compare(hashes(q), hashes(prior))
            if not hit or (
                hit["category"] == "similar" and (q["flat"] or prior["flat"])
            ):
                continue
            matches.append(
                dict(
                    kind=hit.pop("category"),
                    query=compact(q),
                    prior=compact(prior),
                    **hit,
                )
            )
            if len(matches) > MAX * 2:
                matches.sort(key=rank)
                del matches[MAX:]
    matches.sort(key=rank)
    summary = {
        "pairs": pairs,
        "partial": limited,
        "queries": len(queries),
        "returned": min(MAX, len(matches)),
        "truncated": len(matches) > MAX,
    }
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    results = dict(summary, matches=matches[:MAX], schema="scifigtrace-catalog/1")
    (out / "catalog.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False), encoding="utf8"
    )
    lines = [
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>SciFigTrace · Catalog</title>',
        "<style>body{font:16px/1.6 system-ui;color:#173445;max-width:900px;margin:4vh auto;padding:16px}details{padding:14px;border-bottom:1px solid #bed0d5}summary{color:#006c72;font-weight:bold;cursor:pointer}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style>",
        '<h1>SciFigTrace · Local catalog / 本機圖庫</h1><a href="catalog.json">JSON</a>',
        f"<p>{pairs} pairs / 比對組數 · {summary['returned']} candidates / 待核對 · truncated / 截斷 {summary['truncated']}</p>",
        "<p>Whole images only. Verify against the original reports. 僅篩選整圖，請回原報告核對。局部重用仍可能漏判。</p>",
    ]
    if limited:
        lines.append(
            "<p>Partial source coverage. Review source warnings. 部分來源涵蓋不完整，請核對原始報告。</p>"
        )
    for m in matches[:MAX]:
        label = " ↔ ".join(
            f"{x['file']} · p.{x['page'] or '–'} · {x['asset']}"
            for x in (m["query"], m["prior"])
        )
        lines.append(
            "<details><summary>"
            + escape(label)
            + " · "
            + escape(m["kind"])
            + "</summary><pre>"
            + escape(json.dumps(m, indent=2, ensure_ascii=False))
            + "</pre></details>"
        )
    (out / "index.html").write_text("".join(lines) + "</html>", encoding="utf8")
    return summary


def rank(x):
    return (
        ["identical_file", "identical_pixels", "similar"].index(x["kind"]),
        x["dhash_distance"] + x["phash_distance"],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("add").add_argument("folders", nargs="+", type=Path)
    query = actions.add_parser("find")
    query.add_argument("folder", type=Path)
    query.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    if args.db.is_symlink():
        raise ValueError("Expected a regular catalog file")
    path = args.db.resolve()
    adding = args.action == "add"
    new = not path.exists()
    if adding:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    source = path.as_uri() + ("?mode=rwc" if adding else "?mode=ro")
    with closing(sqlite3.connect(source, uri=True)) as db, db:
        db.execute("PRAGMA trusted_schema=OFF")
        if new and adding:
            db.execute(f"PRAGMA application_id={APP_ID}")
            db.execute(
                "CREATE TABLE panels(document TEXT,asset TEXT,record TEXT,PRIMARY KEY(document,asset))"
            )
        if db.execute("PRAGMA application_id").fetchone()[0] != APP_ID:
            raise ValueError("Unrecognized catalog")
        if adding:
            for folder in args.folders:
                rows = list(entries(folder, True))
                if not rows:
                    raise ValueError("No reference assets")
                for sha in {r["document"] for r in rows}:
                    db.execute("DELETE FROM panels WHERE document=?", (sha,))
                db.executemany(
                    "INSERT INTO panels VALUES (?,?,?)",
                    [(r["document"], r["asset"], json.dumps(r)) for r in rows],
                )
            result = {
                "assets": db.execute("SELECT count(*) FROM panels").fetchone()[0],
                "documents": db.execute(
                    "SELECT count(DISTINCT document) FROM panels"
                ).fetchone()[0],
            }
        else:
            result = find(db, args.folder, args.out)
    print(json.dumps(result))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as exc:
        sys.exit(str(exc))
