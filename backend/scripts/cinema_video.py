"""Full-screen "cinema" look for movie shorts (owner 2026-11-11: the AI Trend Poster videos needed better graphics).

The old card layout showed a small picture inside a dim square with a lot of empty space. Here every scene fills the
phone: blurred backdrop of the picture, the picture itself big with a gold frame that slides in and slowly zooms, a
white flash on every cut, the fact in big type sliding up over a dark band, karaoke subtitles, film grain + vignette
and a big hook line over the first second. Same specs as game_videos.py (scenes with image + label / fact / sub).

    python scripts/cinema_video.py scripts/specs/movies/reel_75_zanjeer-1973-facts.json
"""
from __future__ import annotations

import asyncio
import json
import subprocess
import logging
import sys
import time
import uuid
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.config import settings  # noqa: E402
from app.media import video_gen as vg  # noqa: E402
from app.media.text_render import get_font, render_block, render_runs, wrap  # noqa: E402
from scripts import game_videos as gv, humor  # noqa: E402

logger = logging.getLogger(__name__)
W, H, FPS = 1080, 1920, 30
GOLD, WHITE, ACCENT = (255, 205, 70), (255, 255, 255), (255, 45, 85)
HERO_BOX = (1000, 1000)  # the picture's largest size
HERO_CY = 800  # its vertical centre
TEXT_Y = 1385  # top of the fact text
SUB_Y = 1765
HOOK_SECONDS = 1.7
GLITCH = False  # RGB split + shake on cuts in the action look


def _rounded(img: Image.Image, radius: int, border: int) -> Image.Image:
    """Picture with rounded corners and a gold frame, RGBA."""
    w, h = img.size
    out = Image.new("RGBA", (w + 2 * border, h + 2 * border), (0, 0, 0, 0))
    ImageDraw.Draw(out).rounded_rectangle([0, 0, out.width - 1, out.height - 1], radius=radius + border, fill=GOLD + (255,))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    out.paste(img.convert("RGB"), (border, border), mask)
    return out


class _Scene:
    def __init__(self, img: Image.Image, big: str | None, small: str | None, index: int, fx: bool = False,
                 video: str | None = None) -> None:
        self.fx = fx
        # "video": a local clip played full screen behind the fact text (owner 2026-12-20: "jab us hero ke bare me
        # batao tab clip ka cut dal do" - our own AI-drawn + Wan-animated scenes, never film footage)
        self.video = None
        if video:
            from moviepy.editor import VideoFileClip
            self.video = VideoFileClip(video, audio=False)  # "fx": "action" in the spec (owner 2026-12-20 on the Avengers short: "koi animation nahi he")
        bw, bh = (int(W * 1.14), int(H * 1.14)) if fx else (W, H)
        bg = ImageOps.fit(img, (bw, bh), Image.LANCZOS).filter(ImageFilter.GaussianBlur(26))
        bg = ImageEnhance.Brightness(ImageEnhance.Color(bg).enhance(1.25)).enhance(0.42)
        band = Image.new("L", (W, H), 0)  # dark band behind the text, fading upward
        d = ImageDraw.Draw(band)
        for y in range(1180, H):
            d.line([(0, y), (W, y)], fill=int(min(1.0, (y - 1180) / 260) * 215))
        if fx:
            band = band.resize((bw, bh), Image.BILINEAR)
        bg.paste((0, 0, 0), (0, 0), band)
        self.bg = bg
        if self.video is not None:
            self.band = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            self.band.putalpha(band.resize((W, H), Image.BILINEAR) if band.size != (W, H) else band)
        blocks = []
        if big:
            f = get_font("bold", 100)
            blocks.append(render_block(f, wrap(f, big, max_width=980, max_lines=2), color=GOLD, stroke=7, shadow=12))
        if small:
            f = get_font("bold", 58)
            blocks.append(render_block(f, wrap(f, small, max_width=960, max_lines=2), color=WHITE, stroke=5, shadow=8))
        text_h = sum(b.height for b in blocks) + 14 * max(len(blocks) - 1, 0)
        # a 2-line fact + a sub ran into the caption line (Beparwah / Ramayana, 2026-11-26): the text moves up to end
        # above the caption and the picture gets smaller to make room
        self.text_y = min(TEXT_Y, SUB_Y - 80 - text_h)
        box_h = min(HERO_BOX[1], 2 * (self.text_y - 40 - HERO_CY))
        scale = min(HERO_BOX[0] / img.width, box_h / img.height)
        pic = img.resize((int(img.width * scale * 1.1), int(img.height * scale * 1.1)), Image.LANCZOS)
        if scale > 1.6:  # a small Wikipedia picture blown up: sharpen it a little
            pic = pic.filter(ImageFilter.UnsharpMask(radius=3, percent=90))
        self.hero = _rounded(pic, 34, 8)  # 10% larger than shown, the zoom ends there
        shadow = Image.new("RGBA", (self.hero.width + 120, self.hero.height + 120), (0, 0, 0, 0))
        ImageDraw.Draw(shadow).rounded_rectangle([60, 80, shadow.width - 60, shadow.height - 40], radius=50, fill=(0, 0, 0, 190))
        self.shadow = shadow.filter(ImageFilter.GaussianBlur(28))
        self.side = -1 if index % 2 else 1  # slides in from the right, then the left, ...
        self.text = None
        if blocks:
            text = Image.new("RGBA", (W, sum(b.height for b in blocks) + 14 * (len(blocks) - 1)), (0, 0, 0, 0))
            y = 0
            for b in blocks:
                text.alpha_composite(b, ((W - b.width) // 2, y))
                y += b.height + 14
            self.text = text

    def frame(self, t: float, seconds: float) -> Image.Image:
        """t = seconds since this scene started."""
        if self.video is not None:
            return self._frame_video(t, seconds)
        if self.fx:
            return self._frame_fx(t, seconds)
        frame = self.bg.copy()
        zoom = (1 / 1.1) * (1 + 0.1 * vg._ease(t / max(seconds, 0.1)))  # 1.0 -> 1.1 of the shown size
        slide = (1 - vg._ease(t / 0.38)) * self.side * 900
        hero = self.hero.resize((int(self.hero.width * zoom), int(self.hero.height * zoom)), Image.BILINEAR)
        x, y = (W - hero.width) // 2 + int(slide), HERO_CY - hero.height // 2
        sh = self.shadow.resize((hero.width + 110, hero.height + 110), Image.BILINEAR)
        frame.paste(sh, (x - 55, y - 40), sh)
        frame.paste(hero, (x, y), hero)
        if self.text is not None:
            p = vg._ease((t - 0.25) / 0.35)
            if p > 0:
                text = self.text
                if p < 1:
                    text = text.copy()
                    text.putalpha(text.getchannel("A").point(lambda v: int(v * p)))
                frame.paste(text, (0, self.text_y + int((1 - p) * 70)), text)
        return frame

    def _frame_video(self, t: float, seconds: float) -> Image.Image:
        """Full-screen clip (forward, then backward if the scene is longer), slow push-in, text over a dark band."""
        d = self.video.duration - 0.05
        k = t % (2 * d)
        vt = k if k < d else 2 * d - k
        img = ImageOps.fit(Image.fromarray(self.video.get_frame(vt)), (W, H), Image.LANCZOS)
        z = 1 + 0.06 * vg._ease(t / max(seconds, 0.1))
        if z > 1.001:
            cw, ch = int(W / z), int(H / z)
            top = int((H - ch) * 0.3)  # keep more of the top (raised hammers, skies)
            img = img.crop(((W - cw) // 2, top, (W - cw) // 2 + cw, top + ch)).resize((W, H), Image.BILINEAR)
        frame = img.convert("RGB")
        frame.paste(self.band, (0, 0), self.band)
        if self.text is not None:
            p = (t - 0.18) / 0.3
            if p > 0:
                text = self.text
                sc = 1 + 0.35 * max(0.0, 1 - p) ** 2 if p < 1 else 1.0
                a = min(1.0, p * 1.6)
                if sc > 1.001 or a < 1:
                    text = text.resize((int(text.width * sc), int(text.height * sc)), Image.BILINEAR)
                    text.putalpha(text.getchannel("A").point(lambda v: int(v * a)))
                frame.paste(text, ((W - text.width) // 2, self.text_y - (text.height - self.text.height) // 2), text)
        return frame

    def _frame_fx(self, t: float, seconds: float) -> Image.Image:
        """Action look: drifting background, the picture punches in with a small overshoot, then floats and tilts;
        the fact text pops in with a bounce."""
        u = vg._ease(t / max(seconds, 0.1))
        ox = int((self.bg.width - W) * (0.5 + 0.5 * self.side * (u - 0.5)))
        oy = int((self.bg.height - H) * (0.35 + 0.3 * u))
        frame = self.bg.crop((ox, oy, ox + W, oy + H))
        punch = 1 + 0.22 * max(0.0, 1 - t / 0.22) ** 2 - 0.05 * np.sin(min(t / 0.5, 1) * np.pi)  # 1.22 -> 0.95 -> 1
        zoom = (1 / 1.1) * (1 + 0.1 * u) * punch
        hero = self.hero.resize((int(self.hero.width * zoom), int(self.hero.height * zoom)), Image.BILINEAR)
        angle = 1.6 * np.sin(2 * np.pi * t / 3.1) * self.side + 7 * max(0.0, 1 - t / 0.25) * self.side
        hero = hero.rotate(angle, resample=Image.BICUBIC, expand=True)
        slide = (1 - vg._ease(t / 0.22)) * self.side * 420
        bob = 12 * np.sin(2 * np.pi * t / 2.3)
        x, y = (W - hero.width) // 2 + int(slide), HERO_CY - hero.height // 2 + int(bob)
        sh = self.shadow.resize((hero.width + 110, hero.height + 110), Image.BILINEAR)
        frame.paste(sh, (x - 55, y - 40), sh)
        frame.paste(hero, (x, y), hero)
        if self.text is not None:
            p = (t - 0.18) / 0.3
            if p > 0:
                text = self.text
                sc = 1 + 0.35 * max(0.0, 1 - p) ** 2 if p < 1 else 1.0  # 1.35 -> 1 bounce
                a = min(1.0, p * 1.6)
                if sc > 1.001 or a < 1:
                    text = text.resize((int(text.width * sc), int(text.height * sc)), Image.BILINEAR)
                    text.putalpha(text.getchannel("A").point(lambda v: int(v * a)))
                frame.paste(text, ((W - text.width) // 2, self.text_y - (text.height - self.text.height) // 2), text)
        return frame


def _norm(text: str) -> str:
    return "".join(ch for ch in text.lower() if ch.isalnum())


def scene_starts(cues: list[str | None], words, duration: float) -> list[float]:
    """Start time of every scene. A scene with a "cue" (the words of the script where it starts) cuts in on the
    spoken word that begins the cue (owner 2026-11-20: the voice talked about a card while the previous card was
    still shown - scenes used to get equal slices). Cues are searched in order, each after the previous match, in
    the TTS word stream with case/punctuation removed; scenes without a found cue are spread evenly between the
    found ones. No cues at all = the old equal split."""
    n = len(cues)
    stream, owner = "", []
    for i, w in enumerate(words):
        t = _norm(w.text)
        stream += t
        owner += [i] * len(t)
    anchors: dict[int, float] = {0: 0.0}
    pos = 0
    for k, cue in enumerate(cues):
        if k == 0 or not cue or not _norm(cue):
            continue
        at, size = -1, 0
        parts = cue.split()
        for n_words in range(len(parts), min(2, len(parts)) - 1, -1):  # full cue, then shorter starts of it
            size = len(_norm(" ".join(parts[:n_words])))  # ("Ash Blossom & Joyous Spring": TTS says "and")
            at = stream.find(_norm(" ".join(parts[:n_words])), pos) if size else -1
            if at >= 0:
                break
        if at < 0:
            logger.warning("scene %d cue not found in the narration: %r", k, cue)
            continue
        pos = at + size
        start = max(0.0, words[owner[at]].start - 0.12)  # cut just before the word
        if start > max(anchors.values()) + 0.6:
            anchors[k] = start
    starts = [0.0] * n
    keys = sorted(anchors) + [n]
    ends = {**anchors, n: duration}
    for a, b in zip(keys, keys[1:]):
        for k in range(a, b):
            starts[k] = ends[a] + (ends[b] - ends[a]) * (k - a) / (b - a)
    # scenes without a found cue cut at the nearest sentence start instead of mid-sentence (owner 2026-12-26 on
    # #239 / #241: "Text and aavaz concurrent nahi lag rahe he to sab ke liye fix karo")
    sent = [0.0] + [max(0.0, words[i + 1].start - 0.12) for i, w in enumerate(words[:-1])
                    if w.text.rstrip()[-1:] in ".!?।|"]
    for k in range(1, n):
        if k in anchors or not sent:
            continue
        lo = starts[k - 1] + 0.6
        hi = min([starts[j] for j in range(k + 1, n) if j in anchors] + [duration]) - 0.6
        best = min((t for t in sent if lo <= t <= hi), key=lambda t: abs(t - starts[k]), default=None)
        if best is not None and abs(best - starts[k]) <= 3.0:
            starts[k] = best
    return starts


class _Renderer:
    def __init__(self, scenes: list[_Scene], badge: str, title: str, hook: str, chunks, duration: float,
                 starts: list[float] | None = None, fx: bool = False) -> None:
        self.fx = fx
        er = np.random.default_rng(11)
        self.embers = (er.uniform(0, W // 2, 70), er.uniform(0, H // 2, 70), er.uniform(25, 90, 70) / 2,
                       er.uniform(-12, 12, 70), er.uniform(2.0, 4.6, 70), er.uniform(0, 6.28, 70))
        self.scenes, self.chunks, self.duration = scenes, chunks, duration
        self.starts = starts or [duration * k / len(scenes) for k in range(len(scenes))]
        self.lengths = [b - a for a, b in zip(self.starts, self.starts[1:] + [duration])]
        pill_text = render_runs(get_font("bold", 40), [(badge, WHITE)])
        pill = Image.new("RGBA", (pill_text.width + 48, pill_text.height + 10), (0, 0, 0, 0))
        ImageDraw.Draw(pill).rounded_rectangle([0, 0, pill.width - 1, pill.height - 1], radius=pill.height // 2, fill=ACCENT)
        pill.alpha_composite(pill_text, (24, 5))
        f = get_font("bold", 50)
        name = render_block(f, wrap(f, title, max_width=980, max_lines=1), color=WHITE, stroke=5, shadow=8)
        self.top = Image.new("RGBA", (W, pill.height + 16 + name.height), (0, 0, 0, 0))
        self.top.alpha_composite(pill, ((W - pill.width) // 2, 0))
        self.top.alpha_composite(name, ((W - name.width) // 2, pill.height + 16))
        f = get_font("bold", 120)
        self.hook = render_block(f, wrap(f, hook, max_width=1000, max_lines=4), color=GOLD, stroke=9, shadow=16)
        self.sub_font = get_font("bold", 76)
        self._subs: dict = {}
        self.spans = [(c[0].start, chunks[i + 1][0].start if i + 1 < len(chunks) else c[-1].end + 0.6)
                      for i, c in enumerate(chunks)]
        rnd = np.random.default_rng(7)
        self.grain = [rnd.integers(-9, 10, (H // 2, W // 2, 1), dtype=np.int16).repeat(2, 0).repeat(2, 1) for _ in range(4)]
        yy, xx = np.mgrid[0:H, 0:W]
        dist = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
        self.vignette = np.clip(1.12 - 0.34 * dist, 0.55, 1.0)[..., None].astype(np.float32)

    def _subtitle(self, frame: Image.Image, t: float) -> None:
        for ci, (start, end) in enumerate(self.spans):
            if start <= t < end:
                words = self.chunks[ci]
                active = max((i for i, w in enumerate(words) if w.start <= t), default=0)
                key = (ci, active)
                if key not in self._subs:
                    self._subs[key] = render_runs(self.sub_font, [(w.text, GOLD if i == active else WHITE)
                                                                  for i, w in enumerate(words)], stroke=7, shadow=12)
                img = self._subs[key]
                pop = 0.82 + 0.18 * vg._ease((t - start) / 0.14)
                if pop < 0.999:
                    img = img.resize((max(1, int(img.width * pop)), max(1, int(img.height * pop))), Image.BILINEAR)
                frame.paste(img, ((W - img.width) // 2, SUB_Y - img.height // 2), img)
                return

    def __call__(self, t: float) -> np.ndarray:
        index = max(k for k, s in enumerate(self.starts) if s <= t or k == 0)
        local = t - self.starts[index]
        frame = self.scenes[index].frame(local, self.lengths[index])
        if t >= HOOK_SECONDS:
            p = vg._ease((t - HOOK_SECONDS) / 0.4)
            frame.paste(self.top, (0, 60 - int((1 - p) * 60)), self.top)
            self._subtitle(frame, t)
        else:  # the hook line over a darkened first scene
            frame = ImageEnhance.Brightness(frame).enhance(0.45)
            pop = 0.7 + 0.3 * vg._ease(t / 0.25)
            hook = self.hook.resize((int(self.hook.width * pop), int(self.hook.height * pop)), Image.BILINEAR)
            frame.paste(hook, ((W - hook.width) // 2, 760 - hook.height // 2), hook)
        draw = ImageDraw.Draw(frame)
        draw.rectangle([0, H - 12, W, H], fill=(40, 40, 40))
        draw.rectangle([0, H - 12, int(W * min(t / self.duration, 1.0)), H], fill=ACCENT)
        a = np.asarray(frame, dtype=np.float32) * self.vignette + self.grain[int(t * FPS) % 4]
        if self.fx:
            a = self._fx(a, t, local, index)
        flash = max(0.0, 1 - local / 0.16) if index else max(0.0, 1 - abs(t - HOOK_SECONDS) / 0.12)
        if flash > 0:  # white flash on every cut and when the hook leaves
            a += (255 - a) * (0.35 if self.fx else 0.75) * flash
        if t < 0.3:
            a *= t / 0.3
        elif t > self.duration - 0.5:
            a *= max(0.0, (self.duration - t) / 0.5)
        return np.clip(a, 0, 255).astype(np.uint8)

    def _fx(self, a: np.ndarray, t: float, local: float, index: int) -> np.ndarray:
        """Rising glowing embers, and on every cut a short RGB-split glitch + camera shake."""
        x0, y0, vy, vx, r, ph = self.embers
        layer = Image.new("L", (W // 2, H // 2), 0)
        d = ImageDraw.Draw(layer)
        ys = (y0 - vy * t) % (H // 2)
        xs = (x0 + vx * t + 8 * np.sin(t * 1.3 + ph)) % (W // 2)
        for x, y, rr, p in zip(xs, ys, r, ph):
            d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=int(150 + 100 * np.sin(t * 3 + p) ** 2))
        glow = np.asarray(layer.filter(ImageFilter.GaussianBlur(2.2)).resize((W, H), Image.BILINEAR), dtype=np.float32)[..., None] / 255
        a = a + glow * np.array([255, 120, 30], dtype=np.float32) * 0.9
        if GLITCH and index and local < 0.2:  # off: owner 2026-12-20 "camera shake aur wo nahi"
            k = 1 - local / 0.2
            s = int(26 * k)
            if s:
                a[..., 0] = np.roll(a[..., 0], s, axis=1)
                a[..., 2] = np.roll(a[..., 2], -s, axis=1)
            rng = np.random.default_rng(int(t * 1000))
            a = np.roll(a, (int(rng.integers(-14, 15) * k), int(rng.integers(-14, 15) * k)), axis=(0, 1))
        return a


def build_video(spec_path: Path) -> dict:
    """Same result shape as game_videos.build_video: {"video": {"success", "data": {"path"}, "error"}}."""
    from moviepy.editor import AudioFileClip, VideoClip

    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    settings.tts_voice = spec.get("tts_voice") or "hi-IN-SwaraNeural"
    settings.tts_rate = spec.get("tts_rate") or "+0%"
    out_dir = Path(settings.media_output_dir) / "videos"
    out_dir.mkdir(parents=True, exist_ok=True)
    work = uuid.uuid4().hex[:8]
    script = humor.insert(spec["video_script"], humor.for_spec(spec))  # one on-topic joke before the CTA
    audio_path = out_dir / f"narration-{work}.mp3"
    for attempt in range(4):
        try:
            words = asyncio.run(vg._synthesize_narration(script, audio_path))
            break
        except Exception as exc:  # noqa: BLE001
            if attempt == 3:
                return {"video": {"success": False, "error": f"narration synthesis failed: {exc}", "data": None}}
            time.sleep(5 * (attempt + 1))
    speed = float(spec.get("voice_speed") or 1.0)
    if speed != 1.0 and words:  # faster narration, same pitch (owner 2026-12-20 on the Avengers short: "thoda slow lag raha he")
        import imageio_ffmpeg
        fast = audio_path.with_suffix(".fast" + audio_path.suffix)
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(audio_path),
                        "-filter:a", f"atempo={speed}", "-b:a", "192k", str(fast)], check=True)
        fast.replace(audio_path)
        words = [type(w)(w.text, w.start / speed, w.end / speed) for w in words]
    try:
        narration = AudioFileClip(str(audio_path)).duration
        duration = narration + vg._TAIL
        if not words:
            words = vg._even_word_timings(script, narration)
        fx = spec.get("fx") == "action"
        scenes = [_Scene(Image.open(s["still"]).convert("RGB") if s.get("still") else gv.fetch_image(s["image"]),
                         s.get("fact") or s.get("label"), s.get("sub"), i, fx, s.get("video"))
                  for i, s in enumerate(spec["scenes"])]
        title = spec["scenes"][0].get("label") or spec["headline"].split(":")[0]
        starts = scene_starts([s.get("cue") for s in spec["scenes"]], words, duration)
        renderer = _Renderer(scenes, gv.badge_for(spec), title, spec["headline"],
                             vg._build_subtitle_chunks(words, get_font("bold", 76)), duration, starts, fx)
        out = out_dir / f"short-{work}.mp4"
        audio = vg._build_audio(audio_path, duration)
        from scripts import ncs_music
        if ncs_music.wants(spec):  # NCS background music (Yu-Gi-Oh, owner 2026-12-18)
            bed = out_dir / f"narration-{work}.music.wav"
            if ncs_music.bed_file(audio_path, bed, duration, ncs_music.key_of(spec)):
                audio = AudioFileClip(str(bed)).set_duration(duration)
        VideoClip(renderer, duration=duration).set_audio(audio).write_videofile(
            str(out), fps=FPS, codec="libx264", audio_codec="aac", audio_bitrate="192k", preset="medium",
            ffmpeg_params=["-crf", "19", "-pix_fmt", "yuv420p", "-movflags", "+faststart"], threads=4, logger=None)
    except Exception as exc:  # noqa: BLE001
        return {"video": {"success": False, "error": f"video assembly failed: {exc}", "data": None}}
    return {"video": {"success": True, "error": None, "data": {"path": str(out.resolve()), "duration_seconds": round(duration, 2)}}}


if __name__ == "__main__":
    print(build_video(Path(sys.argv[1]))["video"])
