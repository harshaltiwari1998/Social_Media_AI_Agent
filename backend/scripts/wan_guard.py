"""Does a Wan clip still show the SAME Pokemon? (owner 2026-12-14: "animation hona mujhe per aaisa nahi ki wo pokemon lage
hi na ... evolution me per nahi he per animation me per aa jate he ... exact evolution hona")

Every ~0.25 s the creature is cut out (rembg isnet-general-use) and compared with the clip's first frame (= the official
art) by DINOv2-small image features, plus the cut-out area. Tested on clips judged by eye (2026-12-14):
  good  Flaaffy, Ampharos, Rookidee, Corvisquire, Frigibax   similarity >= 0.86 all the way, area 0.94-1.13
  bad   Mareep (see-through second head)                     area up to 1.7x
        Corviknight (wings gone, blocky body)                 similarity 0.67-0.84, area 3-4x
        Baxcalibur (zooms into a ghost face at the end)       similarity falls to 0.69 in the last third
SIM_MIN 0.85 (tightened after Mareep's faint ghost head). A frame is "off" when similarity < SIM_MIN or the area leaves AREA_RANGE; the clip is good up to the first of two off
frames in a row (one dip = energy effects passing over the body, as on Arctibax).
    python scripts/wan_guard.py clip.mp4 ...      -> prints the good length of each clip
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("HF_HOME", str(ROOT / ".cache" / "huggingface"))
os.environ.setdefault("U2NET_HOME", str(ROOT / ".cache" / "u2net"))

SIM_MIN = 0.85
AREA_RANGE = (0.70, 1.25)
STEP_S = 0.25
MARGIN_S = 0.5  # a change starts faintly before it scores (Mareep's second head shows ~0.7 s early)
GOOD_MIN_S = 2.0  # less than this is not worth keeping - make the clip again
_models: dict = {}


def _load():
    if not _models:
        from rembg import new_session
        from transformers import AutoImageProcessor, AutoModel
        _models["cut"] = new_session("isnet-general-use")
        _models["proc"] = AutoImageProcessor.from_pretrained("facebook/dinov2-small")
        _models["dino"] = AutoModel.from_pretrained("facebook/dinov2-small").eval()
    return _models


def _cut(frame: np.ndarray):
    from PIL import Image
    from rembg import remove
    m = _load()
    a = np.asarray(remove(Image.fromarray(frame), session=m["cut"], only_mask=True), np.float32) / 255
    ys, xs = np.where(a > 0.5)
    if len(xs) == 0:
        return None, 0.0
    rgb = frame.astype(np.float32) * a[..., None] + 128 * (1 - a[..., None])
    crop = Image.fromarray(rgb.astype(np.uint8)).crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    return crop, float((a > 0.5).mean())


def _emb(im):
    import torch
    m = _load()
    with torch.no_grad():
        o = m["dino"](**m["proc"](images=im, return_tensors="pt"))
    v = torch.cat([o.last_hidden_state[:, 0], o.last_hidden_state[:, 1:].mean(1)], 1)[0]
    return v / v.norm()


def check(video: Path) -> dict:
    """{"duration", "good": seconds that still show the same creature, "scores": [[t, sim, area], ...]}"""
    import imageio.v3 as iio
    frames = iio.imread(str(video))
    meta = iio.immeta(str(video))
    fps = float(meta.get("fps") or 16)
    dur = len(frames) / fps
    ref, area0 = _cut(frames[0])
    if ref is None:
        return {"duration": dur, "good": 0.0, "scores": []}
    e0 = _emb(ref)
    scores, off_run, good = [], 0, dur
    step = max(1, int(round(STEP_S * fps)))
    for i in range(step, len(frames), step):
        crop, area = _cut(frames[i])
        sim = float(_emb(crop) @ e0) if crop is not None else 0.0
        ratio = area / max(area0, 1e-6)
        t = i / fps
        scores.append([round(t, 2), round(sim, 3), round(ratio, 2)])
        off = sim < SIM_MIN or not (AREA_RANGE[0] <= ratio <= AREA_RANGE[1])
        off_run = off_run + 1 if off else 0
        if off_run == 2:
            good = max(0.0, scores[-2][0] - step / fps - MARGIN_S)  # before the first off frame, with a margin
            break
    return {"duration": round(dur, 2), "good": round(good, 2), "scores": scores}


def trim(video: Path, seconds: float, out: Path) -> Path:
    import subprocess

    import imageio_ffmpeg
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-i", str(video), "-t", f"{seconds:.2f}",
                    "-an", "-c:v", "libx264", "-crf", "16", "-preset", "medium", str(out)], check=True)
    return out


if __name__ == "__main__":
    for p in sys.argv[1:]:
        r = check(Path(p))
        print(p, json.dumps({k: r[k] for k in ("duration", "good")}), flush=True)
