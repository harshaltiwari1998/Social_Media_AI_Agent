"""Hindi lame-joke shorts for the AI Trend Poster Instagram + Facebook Page (owner 2026-12-25: "Instagram and Facebook AI
channel me aap ye Hindi Lame jokes ke shorts bana sakte ho kya without my voice"; 5 a day after review).

One joke a short (~12-16 s): badge, the setup on a white card (spoken), a short "thinking" beat with ticks, the
punchline on a yellow card with a synthesised rimshot and falling laugh emojis, then a share CTA. Voice = edge-tts
hi-IN-MadhurNeural (NOT the owner's voice). Jokes: backend/scripts/specs/hindi_jokes.json (our own / old public
chutkule, clean). NCS music bed, loudness to -14 LUFS.

    hindi_jokes.py build <joke id> [...]      -> F:/AI AGENT/run_jokes/<id>/short.mp4 + meta.json"""
from __future__ import annotations

import asyncio
import colorsys
import json
import math
import random
import subprocess
import sys
import time
import wave
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.media import text_render as tr  # noqa: E402

JOKES = ROOT / "scripts" / "specs" / "hindi_jokes.json"
RUN = Path(r"F:/AI AGENT/run_jokes")
FF = imageio_ffmpeg.get_ffmpeg_exe()
EMOJI = "C:/Windows/Fonts/seguiemj.ttf"
IMPACT = "C:/Windows/Fonts/impact.ttf"
W, H, FPS, SR = 1080, 1920, 30, 44100
VOICE, RATE = "hi-IN-MadhurNeural", "+4%"
CTA = "हँसी आई तो उस दोस्त को भेजो जो ऐसे ही जोक्स मारता है!"


def tts(text: str, path: Path) -> np.ndarray:
    import edge_tts
    if not path.exists():
        for k in range(8):
            try:
                asyncio.run(edge_tts.Communicate(text, VOICE, rate=RATE).save(str(path)))
                break
            except Exception as exc:  # noqa: BLE001 - "No audio was received" comes in bursts
                if k == 7:
                    raise
                print("tts retry", exc, flush=True)
                time.sleep(8 * (k + 1))
    raw = subprocess.run([FF, "-v", "error", "-i", str(path), "-ar", str(SR), "-ac", "1", "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


# ---------------------------------------------------------------- sounds (own synth)
def _env(n, decay):
    return np.exp(-np.arange(n) / SR * decay)


def rimshot() -> np.ndarray:
    """ba-dum-tss: two tom hits and a cymbal"""
    rng = np.random.default_rng(5)
    out = np.zeros(int(SR * 1.4))
    for at, f in ((0.0, 150), (0.16, 110)):
        n = int(SR * 0.35); t = np.arange(n) / SR
        tom = np.sin(2 * np.pi * np.cumsum(f * (1 + 0.6 * np.exp(-t * 30))) / SR) * _env(n, 9)
        i = int(at * SR); out[i:i + n] += 0.6 * tom
    n = int(SR * 1.0); i = int(0.36 * SR)
    noise = rng.standard_normal(n)
    hp = noise - np.convolve(noise, np.ones(8) / 8, mode="same")
    out[i:i + n] += 0.35 * hp * _env(n, 4.5)
    return out


def tick() -> np.ndarray:
    n = int(SR * 0.06)
    return 0.25 * np.sin(2 * np.pi * 1800 * np.arange(n) / SR) * _env(n, 70)


def pop() -> np.ndarray:
    n = int(SR * 0.18); t = np.arange(n) / SR
    return 0.35 * np.sin(2 * np.pi * np.cumsum(400 + 900 * t / t[-1]) / SR) * _env(n, 18)


# ---------------------------------------------------------------- drawing
_EF: dict = {}


def emoji(ch: str, size: int) -> Image.Image:
    k = (ch, size)
    if k not in _EF:
        f = ImageFont.truetype(EMOJI, 109)
        im = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((80, 80), ch, font=f, embedded_color=True, anchor="mm")
        _EF[k] = im.crop(im.getbbox()).resize((size, size), Image.LANCZOS)
    return _EF[k]


def card(text: str, fg, bg, width=960, size=84) -> Image.Image:
    f = tr.get_font("bold", size)
    lines = tr.wrap(f, text, width - 90)
    while len(lines) > 6 and size > 46:
        size -= 6; f = tr.get_font("bold", size); lines = tr.wrap(f, text, width - 90)
    block = tr.render_block(f, lines, fg, line_spacing=1.12)
    h = block.height + 90
    c = Image.new("RGBA", (width + 30, h + 30), (0, 0, 0, 0))
    sh = Image.new("RGBA", c.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((15, 22, width + 15, h + 22), 40, fill=(0, 0, 0, 120))
    c.alpha_composite(sh.filter(ImageFilter.GaussianBlur(10)))
    ImageDraw.Draw(c).rounded_rectangle((15, 15, width + 15, h + 15), 40, fill=bg)
    c.alpha_composite(block, ((width + 30 - block.width) // 2, 15 + 45))
    return c


def background(hue: float, t: float) -> Image.Image:
    yy, xx = np.mgrid[0:H:8, 0:W:8]
    g = (xx / W * 0.5 + yy / H * 0.5 + 0.08 * math.sin(t * 0.8)) % 1.0
    c1 = np.array(colorsys.hsv_to_rgb(hue, 0.75, 0.95)) * 255
    c2 = np.array(colorsys.hsv_to_rgb((hue + 0.12) % 1, 0.85, 0.75)) * 255
    img = c1 + (c2 - c1) * g[..., None]
    im = Image.fromarray(img.astype(np.uint8)).resize((W, H), Image.BILINEAR)   # RGB: the RGBA draw then blends
    d = ImageDraw.Draw(im, "RGBA")
    for k in range(14):                                   # drifting soft dots
        x = (k * 173 + t * 40 * (1 + k % 3)) % (W + 200) - 100
        y = (k * 311 + t * 25) % (H + 200) - 100
        r = 40 + (k * 17) % 60
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, 34))
    return im.convert("RGBA")


def ease_back(p: float) -> float:
    p = min(max(p, 0), 1)
    s = 1.70158
    return 1 + (s + 1) * (p - 1) ** 3 + s * (p - 1) ** 2


# ---------------------------------------------------------------- build
def build(jid: str, number: int) -> Path:
    data = json.loads(JOKES.read_text(encoding="utf-8"))["jokes"]
    j = next(x for x in data if x["id"] == jid)
    work = RUN / jid
    work.mkdir(parents=True, exist_ok=True)
    rng = random.Random(jid)
    hue = rng.random()
    aq, aa, ac = tts(j["q"], work / "q.mp3"), tts(j["a"], work / "a.mp3"), tts(CTA, work / "cta.mp3")
    t_q = 0.7
    t_think = t_q + len(aq) / SR + 0.15
    t_a = t_think + 1.3
    t_cta = t_a + len(aa) / SR + 1.4
    total = t_cta + len(ac) / SR + 0.8
    # audio
    n = int((total + 1) * SR)
    mix = np.zeros((n, 2), np.float32)
    for t0, a in ((t_q, aq), (t_a + 0.1, aa), (t_cta, ac)):
        i = int(t0 * SR); mix[i:i + len(a)] += a[:, None]
    sfx = [(0.1, pop()), (t_q - 0.1, pop()), (t_a - 0.05, pop()), (t_a + 0.1 + len(aa) / SR + 0.05, rimshot())]
    for k in range(3):
        sfx.append((t_think + 0.1 + k * 0.4, tick()))
    for t0, s in sfx:
        i = int(t0 * SR); mix[i:i + len(s)] += s[:n - i, None].astype(np.float32)
    from scripts import ncs_music
    mix, _ = ncs_music.add_bed(mix, SR, [(t_q, len(aq) / SR), (t_a + 0.1, len(aa) / SR), (t_cta, len(ac) / SR)],
                               rng.choice(["shine", "link", "symbolism", "blank"]))
    mix = mix[:int(total * SR)]
    wav = work / "mix.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(mix, -1, 1) * 32767).astype("<i2").tobytes())
    # pictures
    qc = card(j["q"], (25, 25, 30), (255, 255, 255, 255))
    acd = card(j["a"], (25, 25, 30), (255, 214, 0, 255), size=92)
    ctac = card(CTA, (255, 255, 255), (220, 30, 90, 255), width=900, size=60)
    badge_f = ImageFont.truetype(IMPACT, 84)
    falls = [(rng.uniform(60, W - 60), rng.uniform(-0.6, 0.0), rng.uniform(90, 150), rng.uniform(-1, 1))
             for _ in range(14)]
    tmp = work / "short.tmp.mp4"
    p = subprocess.Popen([FF, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r",
                          str(FPS), "-i", "-", "-i", str(wav), "-c:v", "h264_nvenc", "-preset", "p6", "-cq", "20",
                          "-b:v", "10M", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest",
                          "-movflags", "+faststart", str(tmp)], stdin=subprocess.PIPE)
    for fi in range(int(total * FPS)):
        t = fi / FPS
        fr = background(hue, t)
        d = ImageDraw.Draw(fr)
        # badge
        s = ease_back(t / 0.45)
        if s > 0.02:
            txt = f"LAME JOKE #{number}"
            bw = int(d.textlength(txt, font=badge_f)) + 190
            b = Image.new("RGBA", (bw, 150), (0, 0, 0, 0))
            bd = ImageDraw.Draw(b)
            bd.rounded_rectangle((0, 15, bw, 135), 60, fill=(20, 20, 30, 230))
            bd.text((150, 75), txt, font=badge_f, fill=(255, 214, 0), anchor="lm")
            b.alpha_composite(emoji("😂", 100), (30, 25))
            b = b.resize((max(1, int(bw * s)), max(1, int(150 * s))))
            fr.alpha_composite(b, ((W - b.width) // 2, 150 + (150 - b.height) // 2))
        think_h = 300
        y_q = max(330, (330 + H - 460 - (qc.height + 40 + max(acd.height, think_h))) // 2)
        if t >= t_q - 0.15:
            s = ease_back((t - t_q + 0.15) / 0.4)
            c = qc.resize((max(1, int(qc.width * s)), max(1, int(qc.height * s))))
            fr.alpha_composite(c, ((W - c.width) // 2, y_q + (qc.height - c.height) // 2))
        y_a = y_q + qc.height + 40
        if t_think <= t < t_a:                                  # thinking face wobbles
            e = emoji("🤔", 280)
            e = e.rotate(12 * math.sin((t - t_think) * 9), resample=Image.BICUBIC)
            fr.alpha_composite(e, ((W - e.width) // 2, y_a + 20))
        if t >= t_a - 0.05:
            s = ease_back((t - t_a + 0.05) / 0.4)
            c = acd.resize((max(1, int(acd.width * s)), max(1, int(acd.height * s))))
            fr.alpha_composite(c, ((W - c.width) // 2, y_a + (acd.height - c.height) // 2))
        t_hit = t_a + 0.1 + len(aa) / SR
        if t >= t_hit:                                           # laugh emojis rain after the punchline
            for x0, delay, sz, sway in falls:
                tt = t - t_hit - delay
                if tt < 0:
                    continue
                y = -150 + tt * 700
                if y > H:
                    continue
                e = emoji("😂", int(sz))
                fr.alpha_composite(e, (int(x0 + 40 * math.sin(tt * 3 + sway)), int(y)))
        if t >= t_cta - 0.1:
            s = ease_back((t - t_cta + 0.1) / 0.4)
            c = ctac.resize((max(1, int(ctac.width * s)), max(1, int(ctac.height * s))))
            fr.alpha_composite(c, ((W - c.width) // 2, H - 420 + (ctac.height - c.height) // 2))
        p.stdin.write(fr.convert("RGB").tobytes())
    p.stdin.close(); p.wait()
    out = work / "short.mp4"
    subprocess.run([sys.executable, r"F:/AI AGENT/gameplay_out/best_moments/_tools/loud.py", str(tmp), str(out), "-14"],
                   check=True)
    tmp.unlink(missing_ok=True)
    meta = {"title": f"{j['title']} 😂 | Hindi Lame Joke #{number} | Funny Jokes Shorts",
            "description": (f"{j['q']}\n{j['a']}\n\nहँसी आई तो शेयर करो और रोज़ नए लेम जोक्स के लिए फ़ॉलो करो! 😂\n\n"
                            "#HindiJokes #LameJokes #Chutkule #FunnyShorts #Comedy #Shorts"),
            "tags": ["hindi jokes", "lame jokes", "chutkule", "funny jokes", "hindi comedy", "pj jokes", "shorts"]}
    (work / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


if __name__ == "__main__":
    ids = sys.argv[2:]
    data = [x["id"] for x in json.loads(JOKES.read_text(encoding="utf-8"))["jokes"]]
    for jid in ids:
        print("built", build(jid, data.index(jid) + 1), flush=True)
