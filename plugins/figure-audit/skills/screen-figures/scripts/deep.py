"""Optional local XFeat backbone, with no runtime downloads or model unpickling."""

import hashlib
from functools import lru_cache

import cv2 as cv
import numpy as np
from patches import neighbors, proposals, verify

REVISION = "1296058905af4117b33e252336f4efa6c01b5beb"
FILES = {
    "xfeat_backbone.onnx": "86d7d549b380405f208933efb5202e1584d9762f3a72e06e7ed81ca1436972e0",
    "xfeat_backbone.onnx.data": "d4498528d37bf7c737cce9c135f9b0340d828bab7dc808339e50553ac8c1b7d9",
}


@lru_cache(maxsize=1)
def load(folder):
    for name, value in FILES.items():
        path = folder / name
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 4000000:
            raise ValueError(f"XFeat 缺少有效檔案 {name}")
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != value:
                raise ValueError(f"XFeat SHA-256 不一致 {name}")
    try:
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        return ort.InferenceSession(
            str(folder / "xfeat_backbone.onnx"),
            options,
            providers=["CPUExecutionProvider"],
        )
    except Exception as exc:
        raise ValueError("請檢查本機 onnxruntime 與 XFeat 模型。" + str(exc)) from exc


def match(gray, key, folder):
    """Propose displacements from learned features, then check actual pixel texture."""
    h, w = gray.shape
    if min(h, w) < 32:
        return
    runtime = load(folder)
    padded = cv.copyMakeBorder(gray, 0, (-h) % 32, 0, (-w) % 32, cv.BORDER_REFLECT)
    x = np.repeat(padded[None, None], 3, axis=1).astype("float32") / 255
    d, heat, rel = runtime.run(None, {"image": x})
    heat = heat[0, 0, :h, :w]
    score = heat * rel[0, 0, :h, :w]
    yy, xx = np.nonzero(
        (heat == cv.dilate(heat, np.ones((5, 5), "uint8"))) & (heat > 0.02)
    )
    if len(xx) < 6:
        return
    order = score[yy, xx].argsort()[::-1][:2400]
    pts = np.column_stack((xx[order], yy[order])).astype("int32")
    # Interpolate the 1/8 feature map at the sparse heatmap peaks.
    coords = pts.astype("float32") / 8
    desc = cv.remap(
        d[0].transpose(1, 2, 0),
        coords[:, None, :],
        None,
        cv.INTER_LINEAR,
        borderMode=cv.BORDER_REPLICATE,
    )[:, 0]
    desc /= np.maximum(np.linalg.norm(desc, axis=1, keepdims=True), 1e-6)
    return verify(gray, proposals(neighbors(pts, desc, 0.78)), key, "xfeat")
