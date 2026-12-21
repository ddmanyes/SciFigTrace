"""Verify disjoint membership and paired screening before printing the decision."""

import argparse
import json
from pathlib import Path

from .evaluate import summarize


def passes(row):
    return (
        row["positives"] > 0
        and row["negatives"] > 0
        and 100 * row["tp"] >= 60 * row["positives"]
        and 100 * row["fp"] < 3 * row["negatives"]
    )


def check(prior, reference, current):
    for key in ("case_id", "sha256"):
        seen = {c[key] for c in prior + reference}
        if len(seen) != len(prior) + len(reference):
            raise ValueError(f"Repeated {key} within or between evaluation sets")
    fields = ("case_id", "sha256", "positive")
    if len(reference) != len(current) or any(
        a[k] != b[k] for a, b in zip(reference, current) for k in fields
    ):
        raise ValueError("Runs do not have identical ordered cases and labels")


def read(folder):
    return json.loads((folder / "cases.json").read_text(encoding="utf-8"))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--prior", type=Path, action="append", required=True)
    p.add_argument("--classic", type=Path, required=True)
    p.add_argument("--rc1", type=Path, required=True)
    p.add_argument("--enhanced", type=Path, required=True)
    args = p.parse_args()
    prior = [row for folder in args.prior for row in read(folder)]
    classic = read(args.classic)
    result = {"prior": len(prior), "paired": len(classic)}
    for name, folder in [
        ("classic", args.classic),
        ("rc1", args.rc1),
        ("enhanced", args.enhanced),
    ]:
        cases = read(folder)
        check(prior, classic, cases)
        summary = summarize(cases)
        if (summary["positives"], summary["negatives"], len(prior)) != (300, 300, 1000):
            raise ValueError("Not the planned final evaluation")
        if (
            summary
            != json.loads((folder / "summary.json").read_text(encoding="utf-8"))[
                "summary"
            ]
        ):
            raise ValueError("Case rows disagree with summary")
        result[name] = summary
    result["passed"] = passes(result["enhanced"])
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
