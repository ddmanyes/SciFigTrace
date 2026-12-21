"""Local, opt-in SIFT cache. Only fixed-width numeric rows, never pickle."""

import hashlib
import struct
import tempfile
from pathlib import Path

import cv2 as cv
import numpy as np

ROW = 130  # two coordinates and 128 descriptor elements
LIMIT = 10000


def encode(pair):
    chunks = []
    for obj in pair:
        if obj is None:
            chunks.append(struct.pack("<I", 0))
            continue
        xy, feat = obj
        if len(xy) > LIMIT:
            return
        chunks.extend(
            [struct.pack("<I", len(xy)), np.hstack((xy, feat)).astype("<f4").tobytes()]
        )
    return b"".join(chunks)


def decode(file, key):
    if file.is_symlink() or file.stat().st_size > LIMIT * ROW * 8 + 40:
        raise ValueError("Bad index entry")
    data = file.read_bytes()
    payload = data[32:]
    if data[:32] != hashlib.sha256(key + payload).digest():
        raise ValueError("Invalid feature digest")
    pair = []
    offset = 0
    for _ in range(2):
        if len(payload) < offset + 4:
            raise ValueError("Missing header")
        (n,) = struct.unpack_from("<I", payload, offset)
        offset += 4
        if n > LIMIT:
            raise ValueError("Invalid feature count")
        matrix = np.frombuffer(
            payload, dtype="<f4", count=n * ROW, offset=offset
        ).reshape(n, ROW)
        if not np.isfinite(matrix).all():
            raise ValueError("Nonfinite feature")
        pair.append((matrix[:, :2].copy(), matrix[:, 2:].copy()) if n else None)
        offset += n * ROW * 4
    if len(payload) != offset:
        raise ValueError("Unexpected data")
    return tuple(pair)


def lookup(folder, gray, extractor, coverage, version):
    def compute():
        feat = extractor(gray)
        return feat, extractor(gray[:, ::-1]) if feat else None

    if folder is None:
        return compute()
    # Bind the entry to the actual extractor implementation, runtime, mode and pixels.
    method = Path(__file__).with_name("match.py").read_bytes()
    digest = hashlib.sha256(
        method + repr((version, cv.__version__, np.__version__, gray.shape)).encode()
    )
    digest.update(gray.tobytes())
    file = folder / (digest.hexdigest() + ".features")
    if file.exists():
        try:
            pair = decode(file, digest.digest())
            coverage["index_hits"] += 1
            return pair
        except (OSError, ValueError):
            coverage["index_rebuilt"] += 1
    pair = compute()
    data = encode(pair)
    if data is not None:
        try:
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                part = Path(tmp) / "entry"
                part.write_bytes(hashlib.sha256(digest.digest() + data).digest() + data)
                part.chmod(0o600)
                part.replace(file)
                coverage["index_writes"] += 1
        except OSError:
            coverage["index_write_failed"] += 1
    return pair
