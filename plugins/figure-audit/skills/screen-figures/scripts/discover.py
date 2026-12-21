"""Find published articles and cache identifier-verified OA PDFs for offline use."""

import argparse
import datetime as dt
import hashlib
import json
import os
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from public_records import (
    LookupFailure,
    decide,
    epmc,
    metadata,
    published_pdf,
    resolve,
    scope,
)


def save(out, d):
    tmp = out / "search.tmp"
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf8")
    tmp.replace(out / "search.json")


def local_record(path, seed):
    if not path.is_file() or path.suffix.lower() != ".pdf":
        raise ValueError("請提供一份可讀的本機 PDF")
    rec = metadata(seed or {})
    with path.open("rb") as f:
        rec.update(local=True, sha256=hashlib.file_digest(f, "sha256").hexdigest())
    return rec


def collect(a):
    if a.target and a.doi:
        raise ValueError(
            "請擇一指定 --target 或 --doi，避免把本機稿件和不同 DOI 混為同一篇"
        )
    out = a.out.resolve()
    out.mkdir(parents=True, mode=0o700)
    files = out / "papers"
    files.mkdir()
    d = {
        "schema": "figure-audit-search/1",
        "retrieved_utc": dt.datetime.now(dt.UTC).isoformat(),
        "state": "running",
        "records": [],
        "limit": a.limit,
        "record_limit": a.max_records,
    }
    save(out, d)
    try:
        seed = resolve(a.doi) if a.doi else None
        if not seed and not a.target:
            raise ValueError("請提供 --doi 或 --target")
        d["target"] = local_record(a.target, seed) if a.target else metadata(seed)
        sc = scope(seed, a.institution, a.orcid, a.author, a.before, a.since)
        d["scope"] = sc
        total, rows = epmc(sc["query"], a.max_records)
        d.update(
            total_hits=total,
            fetched_records=len(rows),
            truncated=total > len(rows),
            records=decide(rows, sc, seed),
        )
        if a.target:
            # First-page identifiers are used for exclusion only, never for queries.
            import pymupdf

            with pymupdf.open(str(a.target)) as doc:
                if not doc.is_pdf or doc.needs_pass or not len(doc):
                    raise ValueError("目標 PDF 無法讀取")
                first = doc[0].get_text().casefold()
            import re

            for rec in d["records"]:
                if rec["doi"] and re.search(
                    r"(?<![\w.])" + re.escape(rec["doi"]) + r"(?![a-z0-9_/-])", first
                ):
                    rec["state"] = "possible_self"
        print("Public search", sc["query"], total, len(rows), flush=True)
        save(out, d)
        if a.search_only:
            d["state"] = "search_only"
            return d
        if not a.target:
            published_pdf(d["target"], files)
            save(out, d)
        used = 0
        for r in d["records"]:
            if r["state"] != "eligible":
                continue
            if used >= a.limit:
                r["state"] = "limit_excluded"
                continue
            used += 1
            print("Retrieving", r["pmcid"], flush=True)
            try:
                published_pdf(r, files)
                r["state"] = (
                    "same_pdf" if r["sha256"] == d["target"]["sha256"] else "downloaded"
                )
            except (LookupFailure, ValueError, OSError, ET.ParseError) as exc:
                r.update(state="unavailable", reason=str(exc)[:180])
            save(out, d)
            time.sleep(0.35)
        d["state"] = "complete"
        return d
    except Exception as exc:
        d.update(state="failed", reason=str(exc)[:240])
        raise
    finally:
        save(out, d)


def arguments():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--doi", help="A public DOI to resolve via Europe PMC")
    p.add_argument(
        "--target",
        type=Path,
        help="Local PDF. File name, digest and contents are never sent.",
    )
    p.add_argument(
        "--institution",
        action="append",
        default=[],
        help="Published affiliation phrase. Repeat to add aliases.",
    )
    p.add_argument("--author", help="Europe PMC author form, e.g. Smith AB")
    p.add_argument("--orcid")
    p.add_argument(
        "--before",
        help="Exclusive YYYY-MM-DD cutoff. Never later than the seed's first publication date.",
    )
    p.add_argument("--since", help="Inclusive YYYY-MM-DD")
    p.add_argument("--search-only", action="store_true")
    p.add_argument(
        "--limit", type=int, default=5, choices=range(1, 21), metavar="1..20"
    )
    p.add_argument(
        "--max-records", type=int, default=100, choices=range(1, 501), metavar="1..500"
    )
    p.add_argument("--out", required=True, type=Path)
    return p


if __name__ == "__main__":
    os.umask(0o077)
    args = arguments().parse_args()
    try:
        result = collect(args)
        print(
            result["state"], sum(i["state"] == "downloaded" for i in result["records"])
        )
    except (LookupFailure, ValueError, OSError, ET.ParseError) as err:
        print(err, file=sys.stderr)
        sys.exit(1)
