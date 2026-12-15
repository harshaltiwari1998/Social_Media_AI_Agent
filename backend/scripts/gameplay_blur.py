"""Blurred patches for a gameplay cut plan (owner 2026-12-14 on GTA 6 day 21: "in sabko blurr kar do" - suggestive / gore /
drug parts are blurred instead of cut, so the story stays whole).

A plan's `"blur": [{"start", "end", "mode", "why"}]` lists source ranges. For each range this writes
`gameplay_out/<plan>/_blur/b_<start>_<end>_<mode>.mp4` (1080p60, video only - the audio always comes from the recording):
  mode "full"  - the whole frame blurred (bodies, blood, drug scenes, bed / pool / swimwear scenes)
  mode "region" - only part of the picture (owner 2026-12-15: "pura screen nahi hona chahiye, only that particular section"):
                 OWLv2 (zero-shot boxes, google/owlv2-base-patch16-ensemble on the GPU) looks at the plan's saved 2 fps
                 frames. Suggestive ranges (rear / chest / swimwear / bed words in "why") blur the body of every CLOSE
                 person (box >= 22 % of the frame high): the band from 15 % to 85 % of the box, the whole box when the
                 person lies down; swimwear ranges (pool / bikini / underwear) blur every person whole, however small. Gore ranges (blood / body / carcass) blur dead bodies, blood pools and carcasses.
                 Boxes on the owner's facecam (bottom right) are skipped, and where a blur still reaches the corner (and
                 in "full" mode) the owner's cut-out is pasted back sharp (u2net_human_seg mask per saved frame,
                 `_cam_mask`, cached in <plan>/check/facecam/); each box is held 0.75 s around its frame and
                 padded, so the 60 fps video between the samples stays covered. Detections cached in
                 <plan>/check/owl.json (frame number -> boxes).
  mode "boxes" - only the body parts NudeNet finds (covered or exposed breasts / buttocks / genitalia, score >= 0.2) on the
                 plan's saved 2 fps frames (`<plan>/_frames/fNNNNN.jpg`, t = (N-1)/2); a box is held 0.75 s before and
                 after its frame and padded 35 %, so the 60 fps video between the samples stays covered.
`gameplay_clips.render_short` / `render_segment` splice the patches into any clip that overlaps a range.
Run: gameplay_blur.py <plan.json>   (build() also calls make() itself)."""
import json
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
import numpy as np

FF = imageio_ffmpeg.get_ffmpeg_exe()
OUT = Path("F:/AI AGENT/gameplay_out")
W, H, FPS = 1920, 1080, 60
PARTS = {"FEMALE_BREAST_COVERED", "FEMALE_BREAST_EXPOSED", "BUTTOCKS_COVERED", "BUTTOCKS_EXPOSED",
         "FEMALE_GENITALIA_COVERED", "FEMALE_GENITALIA_EXPOSED", "MALE_GENITALIA_EXPOSED", "ANUS_EXPOSED"}
MIN_SCORE, HOLD, PAD = 0.2, 0.75, 0.35
OWL = "google/owlv2-base-patch16-ensemble"
OWL_Q = ["a person", "a dead body lying on the ground", "a pool of blood", "a dead animal carcass"]
BODY_WORDS = ("rear", "crouch", "bent", "climb", "chest", "bandeau", "low-cut", "tank top", "underwear", "pool", "bikini",
              "camisole", "bed", "lying", "white screen", "swim")
SWIM_WORDS = ("pool", "bikini", "swim", "underwear")
GORE_WORDS = ("blood", "body", "bodies", "carcass")
FACECAM = (0.655, 0.68, 0.865, 1.0)  # x0, y0, x1, y1 as parts of the frame
CAM_CROP = (0.64, 0.64, 0.88, 1.0)  # where the owner's cut-out may reach (head above FACECAM)
_owl = None
_seg = None
VENC = ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "18", "-b:v", "0", "-maxrate", "40M",
        "-pix_fmt", "yuv420p", "-g", "30"]


def patch_path(plan: dict, b: dict) -> Path:
    return OUT / plan["name"] / "_blur" / f"b_{b['start']}_{b['end']}_{b['mode']}.mp4"


def _soft(img: np.ndarray) -> np.ndarray:
    """Heavy blur: shrink 40x, grow back, smooth - nothing readable is left."""
    import cv2
    h, w = img.shape[:2]
    small = cv2.resize(img, (max(2, w // 40), max(2, h // 40)), interpolation=cv2.INTER_AREA)
    return cv2.GaussianBlur(cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR), (0, 0), 6)


def _boxes(plan: dict, start: float, end: float) -> list[tuple[float, list]]:
    """(time, [x0, y0, x1, y1] in 1920x1080) for every NudeNet body-part hit on the saved frames of the range."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.media import safety
    from PIL import Image
    det = safety._detector()
    frames = OUT / plan["name"] / "_frames"
    out = []
    for n in range(int((start - HOLD) * 2) + 1, int((end + HOLD) * 2) + 2):
        f = frames / f"f{n:05d}.jpg"
        if not f.exists():
            continue
        sx = W / Image.open(f).width
        for d in det.detect(str(f)):
            if d["class"] in PARTS and d["score"] >= MIN_SCORE:
                x, y, w, h = (v * sx for v in d["box"])
                px, py = w * PAD, h * PAD
                out.append(((n - 1) / 2, [max(0, x - px), max(0, y - py), min(W, x + w + px), min(H, y + h + py)]))
    return out


def _owl_detect(plan: dict, nums: list[int]) -> dict:
    """{frame number: [[label, score, x0, y0, x1, y1 as parts of the frame], ...]} for the saved frames, cached."""
    global _owl
    import os
    cache = OUT / plan["name"] / "check" / "owl.json"
    done = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {}
    todo = [n for n in nums if str(n) not in done and (OUT / plan["name"] / "_frames" / f"f{n:05d}.jpg").exists()]
    if todo:
        os.environ.setdefault("HF_HOME", r"F:\AI AGENT\universal-ai-agent\backend\.cache\huggingface")
        import torch
        from PIL import Image
        from transformers import Owlv2ForObjectDetection, Owlv2Processor
        if _owl is None:
            _owl = (Owlv2Processor.from_pretrained(OWL),
                    Owlv2ForObjectDetection.from_pretrained(OWL, torch_dtype=torch.float16).cuda().eval())
        proc, model = _owl
        import torch.nn.functional as F
        mean = torch.tensor(proc.image_processor.image_mean, device="cuda").view(1, 3, 1, 1)
        std = torch.tensor(proc.image_processor.image_std, device="cuda").view(1, 3, 1, 1)
        side = proc.image_processor.size["height"]
        for i in range(0, len(todo), 2):  # batch 2: 4 GB RTX 3050, batch 8 spilled into shared memory (6x slower)
            chunk = todo[i:i + 2]
            ims = [Image.open(OUT / plan["name"] / "_frames" / f"f{n:05d}.jpg").convert("RGB") for n in chunk]
            # the processor's own resize runs on the CPU (~3 s a frame): pad to a grey square + resize on the GPU instead
            px = torch.stack([torch.from_numpy(np.array(im)).permute(2, 0, 1) for im in ims]).cuda().float() / 255
            _, _, ih, iw = px.shape
            sq = torch.full((len(ims), 3, max(ih, iw), max(ih, iw)), 0.5, device="cuda")
            sq[:, :, :ih, :iw] = px
            sq = F.interpolate(sq, size=(side, side), mode="bilinear", align_corners=False, antialias=True)
            inp = proc(text=[OWL_Q] * len(ims), return_tensors="pt").to("cuda")
            inp["pixel_values"] = ((sq - mean) / std).half()
            with torch.no_grad():
                o = model(**inp)
            sizes = torch.tensor([[max(im.size)] * 2 for im in ims]).cuda()  # OWLv2 pads to a square
            for n, im, r in zip(chunk, ims, proc.post_process_object_detection(o, threshold=0.12, target_sizes=sizes)):
                w, h = im.size
                done[str(n)] = [[int(l), round(float(sc), 3), round(bx[0] / w, 4), round(bx[1] / h, 4),
                                 round(bx[2] / w, 4), round(bx[3] / h, 4)]
                                for bx, sc, l in zip(r["boxes"].tolist(), r["scores"].tolist(), r["labels"].tolist())]
            if i % 200 == 0:
                cache.parent.mkdir(parents=True, exist_ok=True)
                cache.write_text(json.dumps(done), encoding="utf-8")
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(done), encoding="utf-8")
    return done


def _cam_mask(plan: dict, n: int) -> np.ndarray | None:
    """Mask (H x W bool, 1080p) of the owner's facecam cut-out on saved frame n: u2net_human_seg on the corner, only the
    piece that touches the bottom edge (the owner, not a game character), shrunk 8 px so no game pixels come back.
    Cached as <plan>/check/facecam/fNNNNN.png."""
    global _seg
    import cv2
    cache = OUT / plan["name"] / "check" / "facecam" / f"f{n:05d}.png"
    x0, y0, x1, y1 = int(CAM_CROP[0] * W), int(CAM_CROP[1] * H), int(CAM_CROP[2] * W), int(CAM_CROP[3] * H)
    if cache.exists():
        m = cv2.imread(str(cache), cv2.IMREAD_GRAYSCALE)
    else:
        src = OUT / plan["name"] / "_frames" / f"f{n:05d}.jpg"
        if not src.exists():
            return None
        import os
        os.environ.setdefault("U2NET_HOME", str(Path(__file__).resolve().parents[1] / ".cache" / "u2net"))
        from PIL import Image
        from rembg import new_session, remove
        if _seg is None:
            _seg = new_session("u2net_human_seg")
        im = Image.open(src).convert("RGB").resize((W, H), Image.BICUBIC).crop((x0, y0, x1, y1))
        a = (np.array(remove(im, session=_seg, only_mask=True)) >= 128).astype(np.uint8)
        k, lab, st, _ = cv2.connectedComponentsWithStats(a, 8)
        keep = [i for i in range(1, k) if st[i, cv2.CC_STAT_TOP] + st[i, cv2.CC_STAT_HEIGHT] >= a.shape[0] - 2]
        keep = max(keep, key=lambda i: st[i, cv2.CC_STAT_AREA]) if keep else None
        m = ((lab == keep) * 255).astype(np.uint8) if keep is not None else np.zeros_like(a)
        m = cv2.erode(m, np.ones((17, 17), np.uint8))
        cache.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(cache), m)
    full = np.zeros((H, W), bool)
    full[y0:y1, x0:x1] = m[: y1 - y0, : x1 - x0] > 127
    return full


def _hits_cam(box) -> bool:
    x0, y0, x1, y1 = box
    return x1 > CAM_CROP[0] * W and x0 < CAM_CROP[2] * W and y1 > CAM_CROP[1] * H


def touches_cam(plan: dict, b: dict) -> bool:
    """True when a blur range can reach the facecam (then its patch keeps the owner unblurred)."""
    if b["mode"] == "full":
        return True
    boxes = _boxes(plan, b["start"], b["end"]) if b["mode"] == "boxes" else region_boxes(plan, b["start"], b["end"],
                                                                                         b.get("why", ""))
    return any(_hits_cam(bx) for _, bx in boxes)


def _on_facecam(x0, y0, x1, y1) -> bool:
    fx0, fy0, fx1, fy1 = FACECAM
    iw, ih = max(0, min(x1, fx1) - max(x0, fx0)), max(0, min(y1, fy1) - max(y0, fy0))
    return iw * ih >= 0.5 * max(1e-6, (x1 - x0) * (y1 - y0))


def region_boxes(plan: dict, start: float, end: float, why: str) -> list[tuple[float, list]]:
    """(time, [x0, y0, x1, y1] in 1920x1080) to blur in a "region" range."""
    w = why.lower()
    body, gore = any(k in w for k in BODY_WORDS), any(k in w for k in GORE_WORDS)
    swim = any(k in w for k in SWIM_WORDS)
    if not body and not gore:
        body = True
    nums = list(range(max(1, int((start - HOLD) * 2) + 1), int((end + HOLD) * 2) + 2))
    det = _owl_detect(plan, nums)
    out = []
    for n in nums:
        for l, sc, x0, y0, x1, y1 in det.get(str(n), []):
            if _on_facecam(x0, y0, x1, y1):
                continue
            bw, bh = x1 - x0, y1 - y0
            lying = bw * W > 1.3 * bh * H
            if l == 0 and sc >= 0.15 and swim:  # swimwear: every person, however small (aerial pool shots)
                r = [x0 - 0.15 * bw, y0 - 0.1 * bh, x1 + 0.15 * bw, y1 + 0.1 * bh]
            elif l == 0 and sc >= 0.17 and body and bh >= 0.22:
                if lying:
                    r = [x0 - 0.1 * bw, y0 - 0.1 * bh, x1 + 0.1 * bw, y1 + 0.1 * bh]
                else:
                    r = [x0 - 0.12 * bw, y0 + 0.15 * bh, x1 + 0.12 * bw, y0 + 0.85 * bh]
            elif gore and ((l in (1, 2, 3) and sc >= 0.15) or (l == 0 and sc >= 0.17 and lying)):
                r = [x0 - 0.3 * bw, y0 - 0.3 * bh, x1 + 0.3 * bw, y1 + 0.3 * bh]
            else:
                continue
            out.append(((n - 1) / 2, [max(0, r[0] * W), max(0, r[1] * H), min(W, r[2] * W), min(H, r[3] * H)]))
    return out


def _make_one(plan: dict, b: dict, out: Path) -> None:
    start, end, mode = b["start"], b["end"], b["mode"]
    boxes = (_boxes(plan, start, end) if mode == "boxes"
             else region_boxes(plan, start, end, b.get("why", "")) if mode == "region" else [])
    by_half = {}
    for bt, bx in boxes:
        by_half.setdefault(int(round(bt * 2)), []).append((bt, bx))
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.stem + ".part.mp4")
    dec = subprocess.Popen([FF, "-v", "error", "-ss", str(start), "-t", str(end - start), "-i", plan["source"],
                            "-vf", f"fps={FPS},scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                           stdout=subprocess.PIPE)
    enc = subprocess.Popen([FF, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", *VENC, str(tmp)], stdin=subprocess.PIPE)
    size, k, hit, masks = W * H * 3, 0, 0, {}
    while True:
        buf = dec.stdout.read(size)
        if len(buf) < size:
            break
        img = np.frombuffer(buf, np.uint8).reshape(H, W, 3).copy()
        t = start + k / FPS
        orig, cam = None, mode == "full"
        if mode == "full":
            orig = img.copy()
            img = _soft(img)
        else:
            near = [bx for h2 in range(int((t - HOLD) * 2), int((t + HOLD) * 2) + 2) for bt, bx in by_half.get(h2, [])
                    if abs(bt - t) <= HOLD]
            for x0, y0, x1, y1 in near:
                x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
                if x1 - x0 > 4 and y1 - y0 > 4:
                    if orig is None and _hits_cam((x0, y0, x1, y1)):
                        orig, cam = img.copy(), True
                    img[y0:y1, x0:x1] = _soft(img[y0:y1, x0:x1])
                    hit += 1
        if cam:  # the owner's facecam stays sharp (owner 2026-12-15: blur only that part)
            n = int(round(t * 2)) + 1
            if n not in masks:
                masks[n] = _cam_mask(plan, n)
            if masks[n] is not None:
                img[masks[n]] = orig[masks[n]]
        enc.stdin.write(img.tobytes())
        k += 1
    enc.stdin.close()
    enc.wait()
    dec.wait()
    if enc.returncode or dec.returncode or not k:  # fewer frames only at the end of the recording
        raise RuntimeError(f"blur patch {out.name}: {k} frames, encoder exit {enc.returncode}")
    tmp.replace(out)
    print(f"blur {out.name}: {k} frames" + (f", {len(boxes)} boxes, {hit} box draws" if mode != "full" else ""),
          flush=True)


def make(plan: dict) -> list[tuple[float, float, Path]]:
    """Writes the missing patches; returns (start, end, patch) for every blur range of the plan."""
    res = []
    for b in plan.get("blur", []):
        p = patch_path(plan, b)
        if not p.exists():
            _make_one(plan, b, p)
        res.append((b["start"], b["end"], p))
    return res


def pieces(blurs: list, start: float, dur: float) -> list[tuple[str | None, float, float]]:
    """Splits [start, start + dur] into (patch or None for the recording, seek inside that file, length)."""
    out, t, end = [], start, start + dur
    for bs, be, p in sorted(blurs):
        if be <= t or bs >= end:
            continue
        if bs > t:
            out.append((None, t, bs - t))
            t = bs
        e = min(be, end)
        out.append((str(p), t - bs, e - t))
        t = e
    if t < end - 1e-6:
        out.append((None, t, end - t))
    return out


if __name__ == "__main__":
    make(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
