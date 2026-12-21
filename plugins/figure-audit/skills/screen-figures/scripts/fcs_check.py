# /// script
# requires-python = ">=3.11"
# dependencies = ["flowio==1.4.0"]
# ///
"""Compare two local single-dataset FCS files without exporting events or labels."""

import argparse
import hashlib
import json
import sys
import warnings
from pathlib import Path


def inspect_file(path, flowio):
    if not path.is_file() or path.suffix.lower() != ".fcs":
        raise ValueError("Expected a regular FCS file")
    size = path.stat().st_size
    if not 58 <= size <= 2**31:
        raise ValueError("File size outside supported range")
    with path.open("rb") as stream:
        header = stream.read(58)
        start, stop = (int(header[i : i + 8]) for i in (10, 18))
        if (
            header[:6] not in (b"FCS3.0", b"FCS3.1")
            or not 58 <= start <= stop < size
            or stop - start >= 4 * 1024**2
        ):
            raise ValueError("Unsupported FCS header")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        parsed = flowio.FlowData(str(path), only_text=True)
    meta = parsed.text
    n = parsed.channel_count
    if (
        meta["mode"] != "L"
        or int(meta["nextdata"])
        or not 1 <= n <= 1024
        or parsed.event_count <= 0
        or meta["byteord"] not in ("1,2,3,4", "4,3,2,1", "1,2", "2,1")
    ):
        raise ValueError("Unsupported list mode")
    bits = [int(meta[f"p{i}b"]) for i in range(1, n + 1)]
    allowed = {"F": (32,), "D": (64,), "I": (8, 16, 32)}.get(meta["datatype"], ())
    if not all(width in allowed for width in bits):
        raise ValueError("Unsupported parameter width")
    first, last = int(meta["begindata"]), int(meta["enddata"])
    length = parsed.event_count * sum(bits) // 8
    if not stop < first <= last < size or last - first + 1 != length:
        raise ValueError("Inconsistent DATA boundaries")
    offsets = (parsed.header["data_start"], parsed.header["data_stop"])
    if offsets != (first, last) and not (offsets == (0, 0) and last > 99_999_999):
        raise ValueError("Inconsistent header")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        stream.seek(first)
        remaining = length
        while remaining:
            chunk = stream.read(min(remaining, 1024 * 1024))
            if not chunk:
                raise ValueError("Truncated segment")
            digest.update(chunk)
            remaining -= len(chunk)
    # Never copy user-supplied channel names, instrument details or free text
    # into the public portion of the comparison.
    layout = (
        meta["datatype"],
        meta["byteord"],
        bits,
        [meta[f"p{i}n"] for i in range(1, n + 1)],
    )
    spill = tuple(meta.get(k) for k in ("spill", "spillover", "comp"))
    return (
        {
            "version": parsed.version,
            "events": parsed.event_count,
            "channels": n,
            "data_bytes": length,
            "data_sha256": digest.hexdigest(),
        },
        layout,
        spill,
    )


def compare(a, b, flowio):
    left, x, u = inspect_file(a, flowio)
    right, y, v = inspect_file(b, flowio)
    return {
        "left": left,
        "right": right,
        "matching_data_bytes": left["data_sha256"] == right["data_sha256"],
        "matching_storage_and_channel_names": x == y,
        "compensation_text": "unavailable"
        if not (any(u) and any(v))
        else ("same" if u == v else "different"),
        "scope": "Stored DATA bytes only. Check acquisition, channel settings, compensation and gating separately.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("left", type=Path)
    parser.add_argument("right", type=Path)
    args = parser.parse_args()
    try:
        import flowio
    except ImportError:
        parser.error("Run with uv run --no-project --script or install flowio==1.4.0")
    try:
        print(json.dumps(compare(args.left, args.right, flowio), indent=2))
    except Exception:  # noqa: BLE001 - suppress parser errors containing private metadata
        print(
            "Unsupported or inconsistent FCS input. No comparison made.",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
