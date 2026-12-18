"""Daily Hindi rashifal shorts - one per rashi (12) for a given date.

The sky part is real: the Moon's sidereal rashi and nakshatra (Lahiri ayanamsa) and the tithi are computed with
skyfield + JPL DE421 (cached in backend/.cache/skyfield). The reading for each rashi follows the traditional Chandra
gochar - which house (bhaav) the Moon transits counted from that rashi - so the 12 shorts differ for a reason and
change every ~2.5 days with the Moon. Lucky colour / number come from the rashi's ruling planet (tradition).
Every short says it is for entertainment, avoids fear, health and money advice, and carries no religious messaging.

    python scripts/rashifal.py --date 2026-11-06 [--festival "धनतेरस"]   # renders 12 shorts into MEDIA_OUTPUT_DIR/videos
    python scripts/rashifal.py --date tomorrow --post                   # daily-rashifal.yml: render + schedule 06:00 IST
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.config import settings  # noqa: E402
from app.media.text_render import get_font, render_block, wrap  # noqa: E402
from app.media.video_gen import generate_video  # noqa: E402
from scripts import humor  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
CARD = 1080
GOLD, WHITE = (255, 210, 90), (255, 255, 255)

# name, glyph, ruling planet, lucky colour, lucky number, theme colour
RASHIS = [
    ("मेष", "♈", "मंगल", "लाल", 9, (200, 50, 40)),
    ("वृषभ", "♉", "शुक्र", "सफेद", 6, (60, 150, 90)),
    ("मिथुन", "♊", "बुध", "हरा", 5, (230, 170, 40)),
    ("कर्क", "♋", "चंद्र", "सफेद", 2, (90, 140, 210)),
    ("सिंह", "♌", "सूर्य", "सुनहरा", 1, (230, 120, 30)),
    ("कन्या", "♍", "बुध", "हरा", 5, (80, 160, 110)),
    ("तुला", "♎", "शुक्र", "आसमानी", 6, (190, 110, 200)),
    ("वृश्चिक", "♏", "मंगल", "लाल", 9, (170, 40, 70)),
    ("धनु", "♐", "गुरु", "पीला", 3, (220, 160, 40)),
    ("मकर", "♑", "शनि", "नीला", 8, (60, 80, 160)),
    ("कुंभ", "♒", "शनि", "नीला", 8, (40, 130, 190)),
    ("मीन", "♓", "गुरु", "पीला", 3, (60, 170, 180)),
]
NAKSHATRAS = ["अश्विनी", "भरणी", "कृत्तिका", "रोहिणी", "मृगशिरा", "आर्द्रा", "पुनर्वसु", "पुष्य", "आश्लेषा", "मघा",
              "पूर्वा फाल्गुनी", "उत्तरा फाल्गुनी", "हस्त", "चित्रा", "स्वाति", "विशाखा", "अनुराधा", "ज्येष्ठा", "मूल",
              "पूर्वाषाढ़ा", "उत्तराषाढ़ा", "श्रवण", "धनिष्ठा", "शतभिषा", "पूर्वा भाद्रपद", "उत्तरा भाद्रपद", "रेवती"]
TITHIS = ["प्रतिपदा", "द्वितीया", "तृतीया", "चतुर्थी", "पंचमी", "षष्ठी", "सप्तमी", "अष्टमी", "नवमी", "दशमी",
          "एकादशी", "द्वादशी", "त्रयोदशी", "चतुर्दशी"]
MONTHS = ["जनवरी", "फरवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"]
# Festival on the card and in the greeting - only dates confirmed by several panchang sources.
FESTIVALS = {"2026-11-06": "धनतेरस", "2026-11-07": "छोटी दिवाली", "2026-11-08": "दिवाली", "2026-11-10": "भाई दूज"}
ORD = ["पहले", "दूसरे", "तीसरे", "चौथे", "पांचवें", "छठे", "सातवें", "आठवें", "नौवें", "दसवें", "ग्यारहवें", "बारहवें"]

# Traditional Chandra gochar by house from the rashi: (headline, sub, reading, tip). Calm wording, no fear, no
# health or money advice.
GOCHAR = {
    1: ("मन रहेगा प्रसन्न", "आत्मविश्वास बढ़ेगा", "आज मन प्रसन्न रहेगा और आत्मविश्वास बढ़ा हुआ महसूस होगा। नए काम की शुरुआत के लिए दिन अच्छा माना जाता है।", "दिन की शुरुआत किसी अच्छे काम से करें"),
    2: ("वाणी पर ध्यान", "परिवार का साथ", "परिवार के साथ समय बीतेगा। बातचीत में मीठी वाणी रखें, इससे बिगड़ते काम भी बन सकते हैं।", "सोच-समझकर बोलें"),
    3: ("साहस और उत्साह", "भाई-बहनों का सहयोग", "आज साहस और उत्साह भरपूर रहेगा। भाई-बहनों और दोस्तों का सहयोग मिलेगा, छोटी यात्रा सुखद रह सकती है।", "किसी पुराने दोस्त से बात करें"),
    4: ("मन थोड़ा बेचैन", "घर पर ध्यान दें", "मन थोड़ा बेचैन रह सकता है। घर-परिवार के कामों पर ध्यान दें और जल्दबाज़ी में कोई बड़ा फैसला न लें।", "थोड़ा समय शांति से बिताएं"),
    5: ("बुद्धि से काम लें", "पढ़ाई और रचनात्मक काम", "पढ़ाई और रचनात्मक कामों में मन लगेगा। भावनाओं में बहकर नहीं, बुद्धि से फैसले लें।", "कुछ नया सीखने की कोशिश करें"),
    6: ("विरोधियों पर भारी", "रुके काम बनेंगे", "आज आप विरोधियों पर भारी रहेंगे। मेहनत का फल मिलेगा और रुके हुए काम आगे बढ़ सकते हैं।", "अपने काम पर पूरा ध्यान रखें"),
    7: ("साझेदारी में शुभ", "जीवनसाथी का साथ", "जीवनसाथी और साझेदारों का साथ मिलेगा। मिलकर किए गए काम में सफलता के योग हैं।", "अपनों के साथ समय बिताएं"),
    8: ("सावधानी रखें", "विवाद से बचें", "आज थोड़ी सावधानी रखने का दिन है। बहस और विवाद से दूर रहें, धैर्य से हर काम पूरा होगा।", "धैर्य बनाए रखें"),
    9: ("भाग्य का साथ", "बड़ों का आशीर्वाद", "बड़ों और गुरुजनों की सलाह काम आएगी। अच्छे कामों में मन लगेगा और भाग्य का साथ मिल सकता है।", "बड़ों से आशीर्वाद लें"),
    10: ("कार्यक्षेत्र में सफलता", "मान-सम्मान बढ़ेगा", "कार्यक्षेत्र में आपके काम की सराहना हो सकती है। मान-सम्मान बढ़ने के योग हैं।", "अपनी जिम्मेदारी समय पर पूरी करें"),
    11: ("इच्छाएं होंगी पूरी", "दोस्तों से लाभ", "आज इच्छाएं पूरी होने का दिन माना जाता है। दोस्तों और बड़े भाई-बहनों से लाभ मिल सकता है।", "दोस्तों का धन्यवाद करें"),
    12: ("खर्च पर नज़र", "आराम ज़रूरी", "आज खर्च थोड़ा ज़्यादा रह सकता है, इसलिए बजट पर नज़र रखें। थकान महसूस हो तो आराम ज़रूर करें।", "समय पर सोएं"),
}


def sky(day: date) -> dict:
    """Moon rashi/nakshatra and tithi at 6:00 IST (around sunrise) - skyfield + DE421, Lahiri ayanamsa."""
    from skyfield.api import Loader
    from skyfield.framelib import ecliptic_frame

    load = Loader(str(ROOT / ".cache" / "skyfield"))
    ts, eph = load.timescale(), load("de421.bsp")
    t = ts.from_datetime(datetime(day.year, day.month, day.day, 6, 0, tzinfo=IST))
    ayanamsa = 23.853 + (day.year + day.timetuple().tm_yday / 365.25 - 2000) * 50.29 / 3600

    def lon(body: str) -> float:
        return (eph["earth"].at(t).observe(eph[body]).apparent().frame_latlon(ecliptic_frame)[1].degrees - ayanamsa) % 360

    moon, sun = lon("moon"), lon("sun")
    tithi = int(((moon - sun) % 360) // 12)  # 0..29
    paksha = "शुक्ल" if tithi < 15 else "कृष्ण"
    name = "पूर्णिमा" if tithi == 14 else "अमावस्या" if tithi == 29 else TITHIS[tithi % 15]
    return {"moon_rashi": int(moon // 30), "nakshatra": NAKSHATRAS[int(moon // (360 / 27))], "tithi": f"{paksha} {name}"}


def _font(size: int, glyph: bool = False):
    if glyph:
        for path in ("C:/Windows/Fonts/seguisym.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
            if Path(path).exists():
                return ImageFont.truetype(path, size)
    return get_font("bold", size)


def _stars(theme: tuple, seed: int) -> Image.Image:
    rnd = random.Random(seed)
    img = Image.new("RGB", (CARD, CARD))
    px = img.load()
    for y in range(CARD):
        k = y / CARD
        row = tuple(int(8 + c * 0.35 * (1 - k)) for c in theme)
        for x in range(CARD):
            px[x, y] = row
    d = ImageDraw.Draw(img)
    for _ in range(260):
        x, y, r = rnd.randrange(CARD), rnd.randrange(CARD), rnd.choice((1, 1, 1, 2, 2, 3))
        a = rnd.randrange(120, 255)
        d.ellipse((x - r, y - r, x + r, y + r), fill=(a, a, min(255, a + 20)))
    glow = Image.new("RGB", (CARD, CARD))
    ImageDraw.Draw(glow).ellipse((240, 160, 840, 760), fill=tuple(int(c * 0.6) for c in theme))
    return Image.blend(img, glow.filter(ImageFilter.GaussianBlur(120)), 0.45)


ART = ROOT / "assets" / "rashi"  # 00.jpg (Mesh) .. 11.jpg (Meen), drawn once by .cache/rashi_art.py


def _art(r: int) -> Image.Image | None:
    path = ART / f"{r:02d}.jpg"
    return Image.open(path).convert("RGB").resize((CARD, CARD), Image.LANCZOS) if path.exists() else None


def _dim(art: Image.Image) -> Image.Image:
    from PIL import ImageEnhance

    return ImageEnhance.Brightness(art.filter(ImageFilter.GaussianBlur(14))).enhance(0.38)


def _text(card: Image.Image, text: str, size: int, y: int, color=WHITE, lines: int = 2) -> int:
    font = _font(size)
    block = render_block(font, wrap(font, text, max_width=900, max_lines=lines), color=color, stroke=6, shadow=8)
    card.paste(block, ((CARD - block.width) // 2, y), block)
    return y + block.height


def cards(r: int, day: date, sk: dict, festival: str | None, out: Path) -> list[str]:
    name, glyph, lord, colour, num, theme = RASHIS[r]
    house = (sk["moon_rashi"] - r) % 12 + 1
    head, sub, _, tip = GOCHAR[house]
    when = f"{day.day} {MONTHS[day.month - 1]} {day.year}" + (f" | {festival}" if festival else "")
    out.mkdir(parents=True, exist_ok=True)
    paths = []

    def save(k: int, card: Image.Image) -> None:
        p = out / f"{r:02d}_{k}.png"
        card.save(p)
        paths.append(str(p.resolve()))

    art = _art(r)
    if art is not None:  # the rashi's own symbol picture (crab for Kark...) - owner 2026-11-11
        c = art.copy()
        shade = Image.new("L", (CARD, CARD), 0)
        sd = ImageDraw.Draw(shade)
        for yy in range(560, CARD):  # text stays inside the area the Ken Burns crop never reaches (~14% a side)
            sd.line([(0, yy), (CARD, yy)], fill=int(min(1.0, (yy - 560) / 160) * 230))
        c.paste((4, 6, 20), (0, 0), shade)
        y = _text(c, f"{name} राशिफल", 104, 690, GOLD)
        _text(c, when, 54, y + 4)
    else:
        c = _stars(theme, r * 31 + 1)
        g = _font(330, glyph=True)
        d = ImageDraw.Draw(c)
        w = d.textlength(glyph, font=g)
        d.text(((CARD - w) / 2, 150), glyph, font=g, fill=GOLD, stroke_width=4, stroke_fill=(60, 40, 0))
        y = _text(c, f"{name} राशिफल", 110, 610, GOLD)
        _text(c, when, 58, y + 20)
    save(1, c)

    c = _dim(art) if art is not None else _stars(theme, r * 31 + 2)
    y = _text(c, "आज चंद्रमा", 70, 230)
    y = _text(c, f"{RASHIS[sk['moon_rashi']][0]} राशि में", 110, y + 10, GOLD)
    y = _text(c, f"{sk['nakshatra']} नक्षत्र | {sk['tithi']}", 54, y + 20)
    _text(c, f"{name} से {ORD[house - 1]} भाव में", 66, y + 60)
    save(2, c)

    c = _dim(art) if art is not None else _stars(theme, r * 31 + 3)
    y = _text(c, head, 120, 300, GOLD)
    _text(c, sub, 70, y + 40)
    save(3, c)

    c = _dim(art) if art is not None else _stars(theme, r * 31 + 4)
    y = _text(c, f"शुभ रंग: {colour}", 96, 260, GOLD)
    y = _text(c, f"शुभ अंक: {num}", 96, y + 30, GOLD)
    y = _text(c, f"स्वामी ग्रह: {lord}", 64, y + 40)
    _text(c, f"सलाह: {tip}", 60, y + 60)
    save(4, c)
    return paths


def script(r: int, day: date, sk: dict, festival: str | None) -> str:
    name, _, lord, colour, num, _ = RASHIS[r]
    house = (sk["moon_rashi"] - r) % 12 + 1
    _, _, reading, tip = GOCHAR[house]
    hello = f"{festival} की शुभकामनाएं! " if festival else ""
    return (f"{hello}{name} राशि वालों, आज का राशिफल। आज चंद्रमा {RASHIS[sk['moon_rashi']][0]} राशि में है, जो आपकी "
            f"राशि से {ORD[house - 1]} भाव में है। {reading} आपका शुभ रंग {colour} और शुभ अंक {num} है। "
            f"सलाह: {tip}। {humor.pick('rashifal_hi', f'{day}-{r}')} यह राशिफल चंद्रमा की चाल और ज्योतिष परंपरा पर आधारित है, सिर्फ मनोरंजन के लिए। "
            f"अपनी राशि कमेंट में लिखें!")


def post_text(r: int, day: date, festival: str | None) -> tuple[str, list[str]]:
    name = RASHIS[r][0]
    when = f"{day.day} {MONTHS[day.month - 1]} {day.year}"
    title = f"{name} राशिफल {when} | Aaj Ka Rashifal" + (f" | {festival}" if festival else "")
    desc = (f"{name} राशि का {when} का राशिफल - चंद्रमा की गोचर स्थिति के अनुसार। शुभ रंग, शुभ अंक और आज की सलाह।\n"
            "यह राशिफल ज्योतिष परंपरा पर आधारित है और सिर्फ मनोरंजन के लिए है।\n\n#Rashifal #AajKaRashifal #Horoscope #Shorts")
    tags = [f"{name} राशिफल", "आज का राशिफल", "Aaj Ka Rashifal", "Rashifal", "Horoscope", "Daily horoscope",
            "Hindi rashifal", f"{name} rashi"]
    return f"{title}\n\n{desc}", tags


def post(made: list[dict], day: date) -> int:
    """Upload to the main Facebook Page (AI Trend Poster), scheduled 06:00 IST on the day and then every 5 minutes
    (published at once when that time is under 15 minutes away). Recorded in the pipeline store, so a rerun skips
    what is already up. Returns how many failed."""
    import httpx

    from app.pipeline import store
    from app.pipeline.orchestrator import _POSTERS
    from app.social.facebook import _GRAPH_API

    if store.FB_MAIN_PAUSED:  # owner 2026-11-20: main Page wiped and paused
        print("main Facebook Page paused - nothing posted")
        return 0
    fb, failed = _POSTERS["facebook"], 0
    start = datetime(day.year, day.month, day.day, 6, 0, tzinfo=IST)
    for k, item in enumerate(made):
        trend = f"custom:rashifal-{day.isoformat()}-{item['rashi']:02d}"
        if not item["video"] or store.already_posted(trend, "facebook"):
            continue
        when = start + timedelta(minutes=5 * k)
        data = {"description": item["text"][0], "access_token": fb.token}
        if when.timestamp() > datetime.now(timezone.utc).timestamp() + 900:  # Facebook wants >= 10 min ahead
            data |= {"published": "false", "scheduled_publish_time": str(int(when.timestamp()))}
        with open(item["video"], "rb") as f:
            r = httpx.post(f"{_GRAPH_API}/{fb.page_id}/videos", data=data, files={"source": f}, timeout=1800.0)
        pid = r.json().get("id") if r.status_code == 200 else None
        store.record_post(trend, "facebook", pid, False)
        failed += pid is None
        print(item["text"][0].splitlines()[0], "->", f"{'scheduled ' + when.strftime('%d %b %H:%M') if 'published' in data else 'posted'}"
              f" {pid}" if pid else f"FAILED {r.text[:200]}", flush=True)
    return failed


def combined(day: date, sk: dict, festival: str | None, out: Path) -> dict:
    """ONE video with all 12 rashis (owner 2026-11-11: the AI Trend Poster Page had 0 followers and 0 views with ~19
    videos a day - 12 separate rashifal shorts looked like spam). Intro card, then two cards + a short reading per
    rashi (~13 s each), a closing card; chapters for the description."""
    from moviepy.editor import VideoFileClip, concatenate_videoclips

    when = f"{day.day} {MONTHS[day.month - 1]} {day.year}"
    hello = f"{festival} की शुभकामनाएं! " if festival else ""

    def card(k: str, lines: list[tuple[str, int, tuple]], seed: int, theme=(120, 90, 200)) -> str:
        c, y = _stars(theme, seed), 260
        for text, size, colour in lines:
            y = _text(c, text, size, y, colour) + 30
        path = out / f"all_{k}.png"
        c.save(path)
        return str(path.resolve())

    out.mkdir(parents=True, exist_ok=True)

    def intro_card() -> str:
        """Title on top, the 12 symbol pictures in a 4 x 3 grid below."""
        c = _stars((120, 90, 200), 7)
        y = _text(c, "आज का राशिफल", 96, 150, GOLD)
        _text(c, when, 52, y)
        for i in range(12):
            art = _art(i)
            if art is None:
                continue
            tile = art.resize((166, 166), Image.LANCZOS)
            mask = Image.new("L", (166, 166), 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, 165, 165], radius=22, fill=255)
            c.paste(tile, (193 + (i % 4) * 176, 400 + (i // 4) * 176), mask)
        path = out / "all_intro.png"
        c.save(path)
        return str(path.resolve())

    segs = [([intro_card() if _art(0) is not None else card("intro", [("आज का राशिफल", 120, GOLD), (when, 70, WHITE), ("सभी 12 राशियां", 84, GOLD)], 7)],
             f"{hello}आज का राशिफल, {when}। आज चंद्रमा {RASHIS[sk['moon_rashi']][0]} राशि में है। सभी बारह राशियों का "
             "हाल, अपनी राशि तक ज़रूर देखें!", "आज का राशिफल")]
    for r in range(12):
        name, _, _, colour, num, _ = RASHIS[r]
        house = (sk["moon_rashi"] - r) % 12 + 1
        _, _, reading, _ = GOCHAR[house]
        pics = cards(r, day, sk, festival, out)
        segs.append(([pics[0], pics[2], pics[3]], f"{name} राशि। {reading} शुभ रंग {colour}, शुभ अंक {num}।",
                     f"{name} राशिफल"))
    segs.append(([card("outro", [("आपकी राशि कौन सी है?", 100, GOLD), ("कमेंट में लिखें", 80, WHITE)], 9)],
                 f"{humor.pick('rashifal_hi', f'{day}-all')} यह राशिफल चंद्रमा की चाल और ज्योतिष परंपरा पर आधारित है, "
                 "सिर्फ मनोरंजन के लिए। अपनी राशि कमेंट में लिखें और कल फिर मिलते हैं!", "आज का राशिफल"))
    clips, chapters, t = [], [], 0.0
    for n, (pics, text, head) in enumerate(segs):
        res = generate_video(pics, head, text, headline=head, badge="आज का राशिफल")
        if not res.get("success"):
            return {"video": None, "error": res.get("error")}
        clip = VideoFileClip(res["data"]["path"])
        if 1 <= n <= 12:
            chapters.append(f"{int(t) // 60}:{int(t) % 60:02d} {RASHIS[n - 1][0]}")
        t += clip.duration
        clips.append(clip)
    path = out / f"rashifal-{day.isoformat()}-all.mp4"
    concatenate_videoclips(clips, method="compose").write_videofile(
        str(path), fps=30, codec="libx264", audio_codec="aac", preset="medium", threads=4, logger=None,
        temp_audiofile=str(out / "tmp_all.m4a"))
    title = f"आज का राशिफल {when} | सभी 12 राशियां | Aaj Ka Rashifal" + (f" | {festival}" if festival else "")
    desc = (f"{when} का राशिफल - मेष से मीन तक सभी 12 राशियां, चंद्रमा की गोचर स्थिति के अनुसार। शुभ रंग और शुभ अंक।\n"
            "यह राशिफल ज्योतिष परंपरा पर आधारित है और सिर्फ मनोरंजन के लिए है।\n\n0:00 आज का राशिफल\n"
            + "\n".join(chapters) + "\n\n#Rashifal #AajKaRashifal #Horoscope")
    return {"video": str(path), "text": f"{title}\n\n{desc}", "seconds": round(t, 1)}


def post_combined(item: dict, day: date) -> bool:
    """The combined video on the AI Trend Poster Page, scheduled for 06:00 IST of the day (at once when that is under
    15 minutes away). True when it is up (or was already)."""
    import httpx

    from app.pipeline import store
    from app.pipeline.orchestrator import _POSTERS
    from app.social.facebook import _GRAPH_VIDEO_API

    # owner 2026-11-20: main Page wiped and paused - but 2026-11-25 the owner chose rashifal for it again ("AI Trend
    # Poster FB Page" + its Instagram), so rashifal is the one thing that still goes there (after the owner's OK)
    fb, trend = _POSTERS["facebook"], f"custom:rashifal-{day.isoformat()}-all"
    ig = _POSTERS["instagram"]
    if not store.already_posted(trend, "instagram"):
        r = ig.post_video(item["video"], item["text"])
        store.record_post(trend, "instagram", r.post_id, r.dry_run)
        print("instagram:", r.post_id if r.success else f"FAILED {str(r.error)[:200]}", flush=True)
    if store.already_posted(trend, "facebook"):
        return True
    when = datetime(day.year, day.month, day.day, 6, 0, tzinfo=IST)
    data = {"description": item["text"], "access_token": fb.token}
    if when.timestamp() > datetime.now(timezone.utc).timestamp() + 900:
        data |= {"published": "false", "scheduled_publish_time": str(int(when.timestamp()))}
    with open(item["video"], "rb") as f:
        r = httpx.post(f"{_GRAPH_VIDEO_API}/{fb.page_id}/videos", data=data, files={"source": f}, timeout=1800.0)
    pid = r.json().get("id") if r.status_code == 200 else None
    store.record_post(trend, "facebook", pid, False)
    print(item["text"].splitlines()[0], "->", f"{'scheduled' if 'published' in data else 'posted'} {pid}" if pid
          else f"FAILED {r.text[:200]}", flush=True)
    return pid is not None


# ------------------------------------------------------------------ weekly + monthly rashifal (owner 2026-12-06: the
# AI Trend Poster Facebook Page becomes "Aaj Ka Rashifal", rashifal / phaladesh only - "Daily + weekly + monthly").
# Same sky as the daily one, plus the slow planets: the traditional gochar table of houses (counted from the rashi) in
# which each planet is favourable - Sun 3 6 10 11, Mars 3 6 11, Mercury 2 4 6 8 10 11, Jupiter 2 5 7 9 11,
# Venus 1 2 3 4 5 8 9 11 12, Saturn 3 6 11. Calm wording, no fear, health or money advice, "for entertainment".
PLANETS = {  # key: (skyfield body, Hindi name, favourable houses, area, good line, careful line)
    "sun": ("sun", "सूर्य", {3, 6, 10, 11}, "मान-सम्मान",
            "कार्यक्षेत्र में पहचान और मान-सम्मान मिल सकता है।", "अहंकार से बचें, बड़ों की बात ध्यान से सुनें।"),
    "mars": ("mars", "मंगल", {3, 6, 11}, "साहस",
             "साहस और ऊर्जा भरपूर रहेगी, रुके काम आगे बढ़ सकते हैं।", "गुस्से और जल्दबाज़ी से बचें।"),
    "mercury": ("mercury", "बुध", {2, 4, 6, 8, 10, 11}, "बुद्धि",
                "पढ़ाई, बातचीत और नए विचारों में मन लगेगा।", "बातचीत में गलतफहमी से बचें, बात साफ रखें।"),
    "venus": ("venus", "शुक्र", {1, 2, 3, 4, 5, 8, 9, 11, 12}, "रिश्ते",
              "परिवार और दोस्तों के साथ अच्छा समय बीतेगा।", "रिश्तों में धैर्य रखें, छोटी बातों को तूल न दें।"),
    "jupiter": ("jupiter barycenter", "गुरु", {2, 5, 7, 9, 11}, "भाग्य",
                "बड़ों और गुरुजनों का साथ मिलेगा, भाग्य साथ दे सकता है।", "सलाह लेकर ही बड़े फैसले करें।"),
    "saturn": ("saturn barycenter", "शनि", {3, 6, 11}, "मेहनत",
               "मेहनत का फल मिलने के योग हैं।", "धैर्य रखें, मेहनत में कमी न आने दें।"),
}
WEEKDAYS = ["सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"]
MOON_GOOD = {1, 3, 6, 7, 10, 11}  # houses in which the Moon's gochar is traditionally favourable


def planets(day: date) -> dict:
    """Sidereal rashi (0-11) of the Sun, Moon and the five planets at 6:00 IST - skyfield + DE421, Lahiri ayanamsa."""
    from skyfield.api import Loader
    from skyfield.framelib import ecliptic_frame

    load = Loader(str(ROOT / ".cache" / "skyfield"))
    ts, eph = load.timescale(), load("de421.bsp")
    t = ts.from_datetime(datetime(day.year, day.month, day.day, 6, 0, tzinfo=IST))
    ayanamsa = 23.853 + (day.year + day.timetuple().tm_yday / 365.25 - 2000) * 50.29 / 3600
    out = {}
    for key, body in [("moon", "moon")] + [(k, v[0]) for k, v in PLANETS.items()]:
        lon = (eph["earth"].at(t).observe(eph[body]).apparent().frame_latlon(ecliptic_frame)[1].degrees - ayanamsa) % 360
        out[key] = int(lon // 30)
    return out


def _house(planet_rashi: int, r: int) -> int:
    return (planet_rashi - r) % 12 + 1


def _tone(score: int, week: bool) -> tuple[str, str]:
    span = "सप्ताह" if week else "महीना"
    if score >= 4:
        return f"शुभ {span}", f"ग्रहों का साथ अच्छा है, यह {span} उत्साह भरा रह सकता है।"
    if score >= 2:
        return f"मिला-जुला {span}", f"यह {span} मिला-जुला रहेगा, संतुलन से हर काम बनेगा।"
    return f"धैर्य का {span}", f"यह {span} धैर्य से चलने का है, सोच-समझकर कदम बढ़ाएं।"


def week_reading(r: int, monday: date) -> dict:
    """Weekly reading for rashi r: overall tone from the five planets + Sun, and the Moon's path through the week."""
    p = planets(monday + timedelta(days=3))
    score = sum(_house(p[k], r) in PLANETS[k][2] for k in PLANETS)
    head, line = _tone(score, week=True)
    moon = [planets(monday + timedelta(days=d))["moon"] for d in range(7)]
    parts = [(0, "सप्ताह की शुरुआत"), (3, "सप्ताह के बीच"), (6, "सप्ताह के अंत में")]
    path = [f"{label}: {GOCHAR[_house(moon[d], r)][0]}।" for d, label in parts]
    best = max(range(7), key=lambda d: (_house(moon[d], r) in MOON_GOOD, -abs(d - 3)))
    jup = PLANETS["jupiter"]
    jline = jup[4] if _house(p["jupiter"], r) in jup[2] else jup[5]
    return {"head": head, "line": line, "path": path, "best_day": WEEKDAYS[best], "jupiter": jline}


def month_reading(r: int, first: date) -> dict:
    """Monthly reading for rashi r: tone + one line each for the Sun, Venus and Saturn at mid-month."""
    p = planets(first + timedelta(days=14))
    score = sum(_house(p[k], r) in PLANETS[k][2] for k in PLANETS)
    head, line = _tone(score, week=False)
    lines = []
    for k in ("sun", "venus", "saturn"):
        _, hname, good, area, ok, careful = PLANETS[k]
        lines.append((area, ok if _house(p[k], r) in good else careful))
    return {"head": head, "line": line, "areas": lines}


def sun_ingress(first: date) -> tuple[date, int] | None:
    """The day of the month the Sun enters a new sidereal rashi (sankranti) and that rashi - None if not this month."""
    nxt = date(first.year + first.month // 12, first.month % 12 + 1, 1)
    prev = planets(first)["sun"]
    d = first + timedelta(days=1)
    while d < nxt:
        cur = planets(d)["sun"]
        if cur != prev:
            return d, cur
        d += timedelta(days=1)
    return None


def period_video(kind: str, start: date, out: Path) -> dict:
    """ONE video with all 12 rashis for a week (kind 'week', start = Monday) or a month (kind 'month', start = 1st)."""
    from moviepy.editor import VideoFileClip, concatenate_videoclips

    week = kind == "week"
    if week:
        end = start + timedelta(days=6)
        when = f"{start.day} {MONTHS[start.month - 1]} - {end.day} {MONTHS[end.month - 1]} {end.year}"
        label, badge = "साप्ताहिक राशिफल", "साप्ताहिक राशिफल"
    else:
        when = f"{MONTHS[start.month - 1]} {start.year}"
        label, badge = "मासिक राशिफल", "मासिक राशिफल"
    out.mkdir(parents=True, exist_ok=True)

    def card(name: str, lines: list[tuple[str, int, tuple]], seed: int, art: Image.Image | None = None) -> str:
        c = _dim(art) if art is not None else _stars((120, 90, 200), seed)
        y = 240
        for text, size, colour in lines:
            y = _text(c, text, size, y, colour, lines=3) + 28
        path = out / f"{kind}_{name}.png"
        c.save(path)
        return str(path.resolve())

    # intro: title + the 12 symbols, like the daily video
    c = _stars((120, 90, 200), 11 if week else 13)
    y = _text(c, label, 96, 150, GOLD)
    _text(c, when, 52, y)
    for i in range(12):
        art = _art(i)
        if art is not None:
            tile = art.resize((166, 166), Image.LANCZOS)
            mask = Image.new("L", (166, 166), 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, 165, 165], radius=22, fill=255)
            c.paste(tile, (193 + (i % 4) * 176, 400 + (i // 4) * 176), mask)
    intro = out / f"{kind}_intro.png"
    c.save(intro)
    extra = ""
    if not week:
        ing = sun_ingress(start)
        if ing:
            extra = f" इस महीने {ing[0].day} {MONTHS[ing[0].month - 1]} को सूर्य {RASHIS[ing[1]][0]} राशि में प्रवेश करेंगे।"
    segs = [([str(intro.resolve())], f"{label}, {when}।{extra} मेष से मीन तक सभी बारह राशियों का हाल, अपनी राशि तक ज़रूर देखें!", label)]
    for r in range(12):
        name, _, lord, colour, num, _ = RASHIS[r]
        art = _art(r)
        title_card = card(f"{r:02d}_1", [(f"{name} राशि", 110, GOLD), (when, 54, WHITE)], r * 7 + 1, art)
        if week:
            w = week_reading(r, start)
            pics = [title_card,
                    card(f"{r:02d}_2", [(w["head"], 104, GOLD), (w["line"], 58, WHITE)], r * 7 + 2, art),
                    card(f"{r:02d}_3", [(p, 56, WHITE) for p in w["path"]], r * 7 + 3, art),
                    card(f"{r:02d}_4", [(f"शुभ दिन: {w['best_day']}", 84, GOLD), (f"शुभ रंग: {colour}", 70, GOLD),
                                        (f"शुभ अंक: {num}", 70, GOLD)], r * 7 + 4, art)]
            text = (f"{name} राशि। {w['line']} {' '.join(w['path'])} {w['jupiter']} शुभ दिन {w['best_day']}, "
                    f"शुभ रंग {colour}।")
        else:
            m = month_reading(r, start)
            pics = [title_card,
                    card(f"{r:02d}_2", [(m["head"], 104, GOLD), (m["line"], 58, WHITE)], r * 7 + 2, art),
                    card(f"{r:02d}_3", [(f"{a}: {t}", 54, WHITE) for a, t in m["areas"]], r * 7 + 3, art),
                    card(f"{r:02d}_4", [(f"शुभ रंग: {colour}", 84, GOLD), (f"शुभ अंक: {num}", 84, GOLD),
                                        (f"स्वामी ग्रह: {lord}", 60, WHITE)], r * 7 + 4, art)]
            text = f"{name} राशि। {m['line']} " + " ".join(t for _, t in m["areas"]) + f" शुभ रंग {colour}, शुभ अंक {num}।"
        segs.append((pics, text, f"{name} {label}"))
    segs.append(([card("outro", [("आपकी राशि कौन सी है?", 100, GOLD), ("कमेंट में लिखें", 80, WHITE)], 9)],
                 f"{humor.pick('rashifal_hi', f'{kind}-{start}')} यह राशिफल ग्रहों की चाल और ज्योतिष परंपरा पर आधारित है, "
                 "सिर्फ मनोरंजन के लिए। अपनी राशि कमेंट में लिखें!", label))
    clips, chapters, t = [], [], 0.0
    for n, (pics, text, head) in enumerate(segs):
        res = generate_video(pics, head, text, headline=head, badge=badge)
        if not res.get("success"):
            return {"video": None, "error": res.get("error")}
        clip = VideoFileClip(res["data"]["path"])
        if 1 <= n <= 12:
            chapters.append(f"{int(t) // 60}:{int(t) % 60:02d} {RASHIS[n - 1][0]}")
        t += clip.duration
        clips.append(clip)
    path = out / f"rashifal-{kind}-{start.isoformat()}.mp4"
    concatenate_videoclips(clips, method="compose").write_videofile(
        str(path), fps=30, codec="libx264", audio_codec="aac", preset="medium", threads=4, logger=None,
        temp_audiofile=str(out / f"tmp_{kind}.m4a"))
    eng = "Weekly Rashifal" if week else "Monthly Rashifal"
    title = f"{label} {when} | सभी 12 राशियां | {eng}"
    desc = (f"{label} {when} - मेष से मीन तक सभी 12 राशियां, ग्रहों की गोचर स्थिति के अनुसार।{extra}\n"
            "यह राशिफल ज्योतिष परंपरा पर आधारित है और सिर्फ मनोरंजन के लिए है।\n\n0:00 " + label + "\n"
            + "\n".join(chapters) + f"\n\n#Rashifal #{eng.replace(' ', '')} #Horoscope #AajKaRashifal")
    return {"video": str(path), "text": f"{title}\n\n{desc}", "seconds": round(t, 1),
            "trend": f"custom:rashifal-{kind}-{start.isoformat() if week else start.strftime('%Y-%m')}"}


def post_auto(item: dict, trend: str) -> bool:
    """Owner 2026-12-06: rashifal posts without asking - but only after the automatic nudity scan (fails closed).
    Posts at once to the Facebook Page + its Instagram; True when both are up."""
    from app.media import safety
    from app.pipeline import store
    from app.pipeline.orchestrator import _POSTERS

    hits = safety.scan_video(item["video"])
    if hits:
        print(f"NudeNet hits {[round(h['t']) for h in hits][:10]} - not posted, needs a human look", flush=True)
        return False
    from datetime import datetime as _dt, timedelta as _td, timezone as _tz
    ist_h = (_dt.now(_tz.utc) + _td(hours=5, minutes=30)).hour
    ok = True
    for platform in ("facebook", "instagram"):
        if store.already_posted(trend, platform):
            continue
        if platform == "facebook" and not (10 <= ist_h < 19):
            # owner 2026-12-18: nothing on the Facebook Pages before 10:00 or after 19:00 IST - stays due for a later run
            print("facebook: outside 10:00-19:00 IST - waits for a later run", flush=True)
            ok = False
            continue
        r = _POSTERS[platform].post_video(item["video"], item["text"])
        store.record_post(trend, platform, r.post_id, r.dry_run)
        print(f"{platform}:", r.post_id if r.success else f"FAILED {str(r.error)[:200]}", flush=True)
        ok &= bool(r.success)
    return ok


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--date", help="YYYY-MM-DD, 'today' or 'tomorrow' (IST)")
    ap.add_argument("--week", help="weekly rashifal for the week starting this Monday (YYYY-MM-DD) or 'next'")
    ap.add_argument("--month", help="monthly rashifal for YYYY-MM or 'this'")
    ap.add_argument("--auto", action="store_true",
                    help="owner 2026-12-06: post at once to the Facebook Page + Instagram after the NudeNet scan")
    ap.add_argument("--festival")
    ap.add_argument("--post", action="store_true", help="schedule them on the AI Trend Poster Facebook Page")
    ap.add_argument("--separate", action="store_true", help="the old 12 separate shorts instead of ONE combined video")
    ap.add_argument("--post-approved", action="store_true",
                    help="post the video already made for --date (the owner watched it) to the FB Page + Instagram")
    args = ap.parse_args()
    today = datetime.now(IST).date()
    if args.week or args.month:
        settings.tts_voice = "hi-IN-SwaraNeural"
        if args.week:
            # "next" = the coming Monday. On a Monday it is TODAY: the Sunday task runs late when the laptop was off
            # (2026-12-07 it started Monday 19:58 and was making 14-20 Dec instead of 7-13 Dec).
            start = (today + timedelta(days=(7 - today.weekday()) % 7) if args.week == "next"
                     else date.fromisoformat(args.week))
            kind = "week"
        else:
            start = today.replace(day=1) if args.month == "this" else date.fromisoformat(args.month + "-01")
            kind = "month"
        out = Path(settings.media_output_dir) / "rashifal" / f"{kind}-{start.isoformat()}"
        made = out / "made.json"
        item = json.loads(made.read_text(encoding="utf-8")) if made.exists() else None
        if not item or not item.get("video"):
            item = period_video(kind, start, out)
            made.write_text(json.dumps(item, ensure_ascii=False, indent=1), encoding="utf-8")
        print(kind, item.get("video") or item.get("error"), item.get("seconds"), flush=True)
        if not item.get("video") or (args.auto and not post_auto(item, item["trend"])):
            sys.exit(1)
        return
    if not args.date:
        ap.error("--date, --week or --month is needed")
    if args.date == "today":
        args.date = today.isoformat()
    if args.post_approved:  # owner 2026-11-25: rashifal is shown first, then posted exactly as watched
        day = (datetime.now(IST).date() + timedelta(days=1) if args.date == "tomorrow" else date.fromisoformat(args.date))
        made = Path(settings.media_output_dir) / "rashifal" / day.isoformat() / "made_all.json"
        item = json.loads(made.read_text(encoding="utf-8"))
        sys.exit(0 if post_combined(item, day) else 1)
    day = (datetime.now(IST).date() + timedelta(days=1) if args.date == "tomorrow" else date.fromisoformat(args.date))
    args.festival = args.festival or FESTIVALS.get(day.isoformat())
    sk = sky(day)
    print("sky:", json.dumps(sk, ensure_ascii=False))
    settings.tts_voice = "hi-IN-SwaraNeural"
    out = Path(settings.media_output_dir) / "rashifal" / day.isoformat()
    if not args.separate:  # default since 2026-11-11: one video a day
        from app.pipeline import store

        if args.post and any(store.already_posted(f"custom:rashifal-{day.isoformat()}-{k}", "facebook") for k in ("all", "00")):
            print(f"rashifal for {day} is already scheduled - nothing to do")
            return
        made_all = out / "made_all.json"
        item = json.loads(made_all.read_text(encoding="utf-8")) if made_all.exists() else None
        if not item or not item.get("video") or not Path(item["video"]).exists():
            item = combined(day, sk, args.festival, out)
            made_all.write_text(json.dumps(item, ensure_ascii=False, indent=1), encoding="utf-8")
        print("combined:", item.get("video") or item.get("error"), item.get("seconds"))
        if not item["video"] or (args.post and not post_combined(item, day)):
            sys.exit(1)
        if args.auto and not post_auto(item, f"custom:rashifal-{day.isoformat()}-all"):
            sys.exit(1)
        return
    made = []
    for r in range(12):
        name = RASHIS[r][0]
        res = generate_video(cards(r, day, sk, args.festival, out), name, script(r, day, sk, args.festival),
                             headline=f"{name} राशिफल", badge="आज का राशिफल")
        path = res.get("data", {}).get("path") if res.get("success") else None
        print(name, path or res.get("error"))
        made.append({"rashi": r, "video": path, "text": post_text(r, day, args.festival)})
    (out / "made.json").write_text(json.dumps(made, ensure_ascii=False, indent=1), encoding="utf-8")
    if args.post and (post(made, day) == len(made) or not any(m["video"] for m in made)):
        sys.exit(1)  # health check: nothing went up


if __name__ == "__main__":
    main()
