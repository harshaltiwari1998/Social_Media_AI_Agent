"""Chess shorts for HarryBeast Gaming (owner 2026-12-25: "chess ke best moves or puzzles jisme aap hi banao sab, analytics
bhi aap hi karo ... meri aavaj dalo in english, best moves, brilliant moves, how to open, all the openings" - YouTube +
Instagram, 3 a day after review).

Everything is our own: the puzzles come from Stockfish self-play (no one else's games), the analysis is Stockfish 19
(GPL engine, run locally), opening names + moves from the lichess-org/chess-openings list (CC0), the board and pieces
are drawn here (flat cburnett pieces since 2026-12-28, CC BY-SA 3.0, credited; DejaVu glyph fallback), narration in the owner's voice (edge-tts + Chatterbox VC through
video_gen), sounds synthesised, NCS music bed.

    chess_shorts.py find [--games 20]          self-play -> new puzzles in RUN/puzzles.json
    chess_shorts.py build puzzle <id>          9:16 "find the move" short
    chess_shorts.py build brilliant <id>       a puzzle whose winning move is a sacrifice, "brilliant move" framing
    chess_shorts.py build opening "<name>"     how to play an opening (moves + idea + engine eval)
Output: RUN/<kind>_<id>/short.mp4 + meta.json (title, description, tags)."""
from __future__ import annotations

import asyncio
import csv
import json
import math
import random
import subprocess
import sys
import wave
from pathlib import Path

import chess
import chess.engine
import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SF = r"F:/AI AGENT/tools/stockfish/stockfish/stockfish-windows-x86-64-universal.exe"
OPENINGS = Path(r"F:/AI AGENT/tools/chess_openings")
RUN = Path(r"F:/AI AGENT/run_chess")
GLYPH = r"F:/AI AGENT/tools/fonts/DejaVuSans.ttf"
BOLD = r"F:/AI AGENT/tools/fonts/DejaVuSans-Bold.ttf"
IMPACT = "C:/Windows/Fonts/impact.ttf"
FF = imageio_ffmpeg.get_ffmpeg_exe()
W, H, FPS, SR = 1080, 1920, 30, 44100
BX, BY, SQ = 60, 470, 120                     # board top-left and square size (960 px board)
# owner 2026-12-28 (a chess.com-style reel: "aaise chess ke pieces use karo"): flat green / cream board and flat cburnett
# pieces (Colin M.L. Burnett, CC BY-SA 3.0 - credited in the description), PNGs from Wikimedia Commons in PIECES_DIR.
# The glossy ivory / ebony pieces on maple / walnut of 2026-12-26 stay as the fallback when the PNGs are missing.
PIECES_DIR = Path(r"F:/AI AGENT/tools/chess_pieces/cburnett")
FLAT = (PIECES_DIR / "kl.png").exists()
LIGHT, DARK = ((235, 236, 208), (119, 149, 86)) if FLAT else ((238, 214, 176), (166, 113, 74))
HL = (246, 246, 105) if FLAT else (246, 215, 92)
PIECE_CREDIT = "Chess pieces: Colin M.L. Burnett, CC BY-SA 3.0 (Wikimedia Commons)." if FLAT else ""
GREEN, GOLD = (80, 200, 120), (255, 196, 0)
VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 99}
HOME_MINORS = {chess.B1, chess.G1, chess.C1, chess.F1, chess.B8, chess.G8, chess.C8, chess.F8}
NAMES = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook", chess.QUEEN: "queen",
         chess.KING: "king"}
JOKES = ["My rating goes up every time I watch somebody else play.",
         "The knight is the only piece that never takes the straight road home.",
         "Pawns are like me on Monday morning, one small step at a time.",
         "Chess players don't panic. We just think about panicking for ten minutes.",
         "The king moves one square at a time, just like me on a Sunday."]


# ------------------------------------------------------------------ engine + puzzles
def engine() -> chess.engine.SimpleEngine:
    e = chess.engine.SimpleEngine.popen_uci(SF)
    e.configure({"Threads": 4, "Hash": 256})
    return e


def cp(score: chess.engine.PovScore, turn: bool) -> int:
    return score.pov(turn).score(mate_score=100000)


def material(board: chess.Board, color: bool) -> int:
    return sum(VALUE[p.piece_type] * (1 if p.color == color else -1) for p in board.piece_map().values())


def opening_lines() -> list[tuple[str, str, str]]:
    rows = []
    for f in sorted(OPENINGS.glob("*.tsv")):
        with f.open(encoding="utf-8") as fh:
            rows += [(r["eco"], r["name"], r["pgn"]) for r in csv.DictReader(fh, delimiter="\t")]
    return rows


def pgn_moves(pgn: str) -> list[str]:
    return [t for t in pgn.split() if not t.endswith(".")]


def find(games: int) -> None:
    """Self-play from random named openings; the weaker side sometimes picks its 2nd-4th move, and a position where the
    other side now has ONE clearly winning move (checked at depth 20, the 2nd best is 2+ pawns worse) is a puzzle."""
    RUN.mkdir(parents=True, exist_ok=True)
    store = RUN / "puzzles.json"
    puzzles = json.loads(store.read_text(encoding="utf-8")) if store.exists() else []
    seen = {p["fen"] for p in puzzles}
    lines = [r for r in opening_lines() if len(pgn_moves(r[2])) >= 6]
    rng = random.Random()
    e = engine()
    try:
        for g in range(games):
            eco, name, pgn = rng.choice(lines)
            b = chess.Board()
            for san in pgn_moves(pgn):
                b.push_san(san)
            prev = None
            while not b.is_game_over() and b.ply() < 120:
                quick = e.analyse(b, chess.engine.Limit(nodes=60000), multipv=4)
                best = cp(quick[0]["score"], b.turn)
                if prev is not None and best - prev >= 250 and b.ply() >= 14 and b.fen() not in seen:
                    deep = e.analyse(b, chess.engine.Limit(depth=20), multipv=2)
                    s1 = cp(deep[0]["score"], b.turn)
                    s2 = cp(deep[1]["score"], b.turn) if len(deep) > 1 else -100000
                    pv = deep[0]["pv"][:7]
                    if s1 >= 300 and s1 - s2 >= 200 and len(pv) >= 3:
                        p = describe(b, pv, deep[0]["score"])
                        p.update(id=f"p{len(puzzles) + 1:03d}", opening=f"{eco} {name}", second=s2)
                        puzzles.append(p); seen.add(p["fen"])
                        print(f"puzzle {p['id']}: {p['theme']} {p['san'][0]} ({name})", flush=True)
                        store.write_text(json.dumps(puzzles, indent=1), encoding="utf-8")
                        break                                   # one puzzle a game, then a new game
                # pick a move: mostly the best, sometimes a worse one (that is where tactics come from)
                cands = [i for i in quick if "pv" in i]
                k = 0 if rng.random() > 0.22 or len(cands) == 1 else rng.randrange(1, len(cands))
                mv = cands[k]["pv"][0]
                b.push(mv)
                prev = -best      # the next mover's eval BEFORE this move was played (a jump = this move was a blunder)
            print(f"game {g + 1}/{games} done ({b.ply()} plies)", flush=True)
    finally:
        e.quit()


def describe(b: chess.Board, pv: list[chess.Move], score: chess.engine.PovScore) -> dict:
    side = b.turn
    mate = score.pov(side).mate()
    # solution: the mover's moves and the replies, up to 3 mover moves (all for a mate)
    n = (2 * mate - 1) if mate and mate > 0 else min(len(pv), 5)
    if n % 2 == 0:
        n -= 1
    line = pv[:max(1, n)]
    t = b.copy(); sans = []
    for m in line:
        sans.append(t.san(m)); t.push(m)
    first = line[0]
    mover = b.piece_at(first.from_square)
    t1 = b.copy(); t1.push(first)
    sac = False
    if mover and mover.piece_type != chess.PAWN and len(line) >= 2:
        reply = line[1]
        captured_back = reply.to_square == first.to_square and t1.is_capture(reply)
        gained = VALUE[b.piece_at(first.to_square).piece_type] if b.piece_at(first.to_square) else 0
        sac = captured_back and VALUE[mover.piece_type] - gained >= 2
    if mover and mover.piece_type not in (chess.PAWN, chess.KING) and not sac:
        # left hanging: the opponent can take the moved piece and it is worth 2+ more than what it took
        gained = VALUE[b.piece_at(first.to_square).piece_type] if b.piece_at(first.to_square) else 0
        att = [VALUE[t1.piece_at(s).piece_type] for s in t1.attackers(not side, first.to_square)
               if t1.piece_at(s).piece_type != chess.KING or not t1.is_attacked_by(side, first.to_square)]
        if att and VALUE[mover.piece_type] - gained >= 2:
            defended = t1.is_attacked_by(side, first.to_square)
            sac = (not defended) or min(att) < VALUE[mover.piece_type]
    fork = []
    if mover and not t1.is_checkmate():
        for sq in t1.attacks(first.to_square):
            p = t1.piece_at(sq)
            if p and p.color != side and (p.piece_type == chess.KING or VALUE[p.piece_type] >= 5):
                fork.append(NAMES[p.piece_type])
    if mate and mate > 0 and not sac:
        theme = f"mate in {mate}"
    elif sac:
        theme = "sacrifice"
    elif len(fork) >= 2:
        theme = "fork"
    else:
        theme = "winning move"
    return {"fen": b.fen(), "side": "white" if side else "black", "uci": [m.uci() for m in line], "san": sans,
            "mate": mate if mate and mate > 0 else None, "theme": theme, "fork": fork,
            "eval": cp(score, side), "sac": sac, "piece": NAMES[mover.piece_type] if mover else ""}


# ------------------------------------------------------------------ words
def say_move(san: str) -> str:
    s = san.rstrip("+#")
    if s.startswith("O-O-O"):
        txt = "castles queenside"
    elif s.startswith("O-O"):
        txt = "castles"
    else:
        pc = {"N": "knight", "B": "bishop", "R": "rook", "Q": "queen", "K": "king"}.get(s[0], "pawn")
        body = s[1:] if s[0] in "NBRQK" else s
        promo = ""
        if "=" in body:
            body, pr = body.split("=")
            promo = f", promotes to a {NAMES[chess.Piece.from_symbol(pr).piece_type]}"
        sq = body[-2:]
        txt = f"{pc} {'takes' if 'x' in body else 'to'} {sq}{promo}"
    if san.endswith("#"):
        txt += ", checkmate"
    elif san.endswith("+"):
        txt += ", check"
    return txt[0].upper() + txt[1:]


# ------------------------------------------------------------------ drawing
_FONTS: dict = {}


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    k = (path, size)
    if k not in _FONTS:
        _FONTS[k] = ImageFont.truetype(path, size)
    return _FONTS[k]


_PIECES: dict = {}


def _grad(size, top, bottom) -> Image.Image:
    h = size[1]
    col = np.linspace(0, 1, h)[:, None, None]
    arr = (np.array(top)[None, None, :] * (1 - col) + np.array(bottom)[None, None, :] * col)
    return Image.fromarray(np.repeat(arr, size[0], axis=1).astype(np.uint8), "RGB")


def piece_img(sym: str) -> Image.Image:
    if FLAT:
        if sym not in _PIECES:
            white = sym.isupper()
            im = Image.open(PIECES_DIR / f"{sym.lower()}{'l' if white else 'd'}.png").convert("RGBA")
            n = int(SQ * 0.94)
            im = im.resize((n, n), Image.LANCZOS)
            if not white:   # chess.com-like charcoal instead of pure black; the white inner lines stay
                a = np.asarray(im).copy()
                dark = (a[..., :3].max(axis=2) < 70) & (a[..., 3] > 0)
                a[dark, 0], a[dark, 1], a[dark, 2] = 86, 83, 82
                im = Image.fromarray(a, "RGBA")
            out = Image.new("RGBA", (SQ, SQ), (0, 0, 0, 0))
            sh = Image.new("RGBA", im.size, (0, 0, 0, 255))
            sh.putalpha(im.getchannel("A").filter(ImageFilter.GaussianBlur(3)).point(lambda v: int(v * 0.25)))
            off = (SQ - n) // 2
            out.alpha_composite(sh, (off + 2, off + 4))
            out.alpha_composite(im, (off, off))
            _PIECES[sym] = out
        return _PIECES[sym]
    return _piece_glossy(sym)


def _piece_glossy(sym: str) -> Image.Image:
    """Glossy 3D-look pieces: the solid glyph's outline filled with an ivory or ebony gradient, a gold rim, a bevel
    lit from the top left, a soft gloss spot and a drop shadow (owner 2026-12-26: "pieces ko thoda badlo kuch mast")."""
    if sym not in _PIECES:
        glyph = {"k": "♚", "q": "♛", "r": "♜", "b": "♝", "n": "♞", "p": "♟"}[sym.lower()]
        white = sym.isupper()
        m = Image.new("L", (SQ, SQ), 0)
        ImageDraw.Draw(m).text((SQ / 2, SQ / 2 + 5), glyph, font=font(GLYPH, 104), anchor="mm", fill=255,
                               stroke_width=2, stroke_fill=255)
        body = _grad(m.size, (255, 251, 238) if white else (92, 92, 108), (206, 186, 150) if white else (14, 14, 20))
        rim_m = m.filter(ImageFilter.MaxFilter(7))
        rim = _grad(m.size, (255, 226, 120), (176, 122, 30))
        out = Image.new("RGBA", m.size, (0, 0, 0, 0))
        sh = Image.new("RGBA", m.size, (0, 0, 0, 255))
        sh.putalpha(rim_m.filter(ImageFilter.GaussianBlur(5)).point(lambda a: int(a * 0.55)))
        out.alpha_composite(sh, (4, 7))
        out.paste(rim, (0, 0), rim_m)
        out.paste(body, (0, 0), m)
        # bevel: lit edge top-left, dark edge bottom-right, inside the body only
        bl = np.asarray(m.filter(ImageFilter.GaussianBlur(3)), np.float32)
        lit = np.clip(bl - np.roll(np.roll(bl, 3, 0), 3, 1), 0, 255)
        dark = np.clip(bl - np.roll(np.roll(bl, -3, 0), -3, 1), 0, 255)
        inside = np.asarray(m, np.float32) / 255
        hl = Image.new("RGBA", m.size, (255, 255, 255, 255))
        hl.putalpha(Image.fromarray((lit * inside * (0.75 if white else 0.55)).astype(np.uint8)))
        dk = Image.new("RGBA", m.size, (60, 40, 10, 255) if white else (0, 0, 0, 255))
        dk.putalpha(Image.fromarray((dark * inside * 0.5).astype(np.uint8)))
        out.alpha_composite(hl); out.alpha_composite(dk)
        gl = Image.new("L", m.size, 0)
        ImageDraw.Draw(gl).ellipse((SQ * 0.22, SQ * 0.12, SQ * 0.55, SQ * 0.42), fill=110 if white else 80)
        gl = Image.fromarray((np.asarray(gl.filter(ImageFilter.GaussianBlur(8)), np.float32) * inside).astype(np.uint8))
        g = Image.new("RGBA", m.size, (255, 255, 255, 255)); g.putalpha(gl)
        out.alpha_composite(g)
        _PIECES[sym] = out
    return _PIECES[sym]


def sq_xy(sq: int, flip: bool) -> tuple[int, int]:
    f, r = chess.square_file(sq), chess.square_rank(sq)
    if flip:
        f, r = 7 - f, 7 - r
    return f * SQ, (7 - r) * SQ


_BASE: dict = {}


def board_base(flip: bool) -> Image.Image:
    if flip not in _BASE:
        im = Image.new("RGBA", (8 * SQ, 8 * SQ))
        d = ImageDraw.Draw(im)
        for sq in chess.SQUARES:
            x, y = sq_xy(sq, flip)
            light = (chess.square_file(sq) + chess.square_rank(sq)) % 2 == 1
            d.rectangle((x, y, x + SQ, y + SQ), fill=LIGHT if light else DARK)
            rng = np.random.default_rng(sq)
            yy, xx = np.mgrid[0:SQ, 0:SQ]
            ph, fr = rng.uniform(0, 6.3), rng.uniform(0.16, 0.26)
            grain = (np.sin(yy * fr + 0.9 * np.sin(xx * 0.02 + ph) + ph) * 0.5 + 0.5) * rng.uniform(0.6, 1.0, (SQ, 1)) * 0.8 + 0.2 * (np.sin(yy * fr * 0.31 + ph) * 0.5 + 0.5)
            tone = Image.new("RGBA", (SQ, SQ), (90, 50, 20, 255) if light else (60, 30, 10, 255))
            tone.putalpha(Image.fromarray((grain ** 2 * (26 if light else 34)).astype(np.uint8)))
            if not FLAT:
                im.alpha_composite(tone, (x, y))
            d = ImageDraw.Draw(im)
            if (y // SQ) == 7:
                d.text((x + SQ - 6, y + SQ - 4), chess.FILE_NAMES[chess.square_file(sq)], font=font(BOLD, 22),
                       anchor="rd", fill=DARK if light else LIGHT)
            if (x // SQ) == 0:
                d.text((x + 6, y + 4), str(chess.square_rank(sq) + 1), font=font(BOLD, 22), anchor="lt",
                       fill=DARK if light else LIGHT)
        _BASE[flip] = im
    return _BASE[flip]


def arrow(d: ImageDraw.ImageDraw, a: tuple, b: tuple, color, w=26):
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    head = 46
    bx, by = b[0] - math.cos(ang) * head * 0.8, b[1] - math.sin(ang) * head * 0.8
    d.line((a[0], a[1], bx, by), fill=color, width=w)
    left = (b[0] - head * math.cos(ang - 0.5), b[1] - head * math.sin(ang - 0.5))
    right = (b[0] - head * math.cos(ang + 0.5), b[1] - head * math.sin(ang + 0.5))
    d.polygon([b, left, right], fill=color)


def draw_board(b: chess.Board, flip: bool, last=None, moving=None, arrows=(), badge=None, check=None) -> Image.Image:
    """moving = (move, progress 0..1, board before the move)"""
    im = board_base(flip).copy()
    d = ImageDraw.Draw(im, "RGBA")
    if last:
        for sq in (last.from_square, last.to_square):
            x, y = sq_xy(sq, flip)
            d.rectangle((x, y, x + SQ, y + SQ), fill=HL + (150 if FLAT else 120,))
    if check is not None:
        x, y = sq_xy(check, flip)
        glow = Image.new("RGBA", (SQ, SQ), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse((6, 6, SQ - 6, SQ - 6), fill=(230, 40, 40, 200))
        im.alpha_composite(glow.filter(ImageFilter.GaussianBlur(10)), (x, y))
    src = moving[2] if moving else b
    hide = {moving[0].from_square, moving[0].to_square} if moving else set()
    for sq, p in src.piece_map().items():
        if sq in hide:
            continue
        im.alpha_composite(piece_img(p.symbol()), sq_xy(sq, flip))
    if moving:
        mv, t, before = moving
        cap = before.piece_at(mv.to_square)
        if cap and t < 0.85:
            im.alpha_composite(piece_img(cap.symbol()), sq_xy(mv.to_square, flip))
        e = t * t * (3 - 2 * t)
        (x0, y0), (x1, y1) = sq_xy(mv.from_square, flip), sq_xy(mv.to_square, flip)
        p = before.piece_at(mv.from_square)
        if p:
            im.alpha_composite(piece_img(p.symbol()), (int(x0 + (x1 - x0) * e), int(y0 + (y1 - y0) * e)))
        if before.is_castling(mv):     # move the rook too
            rf, rt = ((chess.H1, chess.F1) if mv.to_square == chess.G1 else (chess.A1, chess.D1) if mv.to_square == chess.C1
                      else (chess.H8, chess.F8) if mv.to_square == chess.G8 else (chess.A8, chess.D8))
            (a0, b0), (a1, b1) = sq_xy(rf, flip), sq_xy(rt, flip)
            im.alpha_composite(piece_img(before.piece_at(rf).symbol()), (int(a0 + (a1 - a0) * e), int(b0 + (b1 - b0) * e)))
    if arrows:
        lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
        ld = ImageDraw.Draw(lay)
        for mv, col in arrows:
            (x0, y0), (x1, y1) = sq_xy(mv.from_square, flip), sq_xy(mv.to_square, flip)
            arrow(ld, (x0 + SQ / 2, y0 + SQ / 2), (x1 + SQ / 2, y1 + SQ / 2), col + (190,))
        im.alpha_composite(lay)
    if badge:
        sq, txt, col = badge
        x, y = sq_xy(sq, flip)
        cx, cy = min(x + SQ - 8, 8 * SQ - 40), max(y + 8, 40)
        d = ImageDraw.Draw(im)
        d.ellipse((cx - 34, cy - 34, cx + 34, cy + 34), fill=col, outline=(255, 255, 255), width=4)
        d.text((cx, cy + 1), txt, font=font(BOLD, 34 if len(txt) < 3 else 26), anchor="mm", fill=(255, 255, 255))
    return im


def background() -> Image.Image:
    y = np.linspace(0, 1, H)[:, None]
    top, bot = np.array([18, 22, 40]), np.array([52, 24, 70])
    g = (top + (bot - top) * y[..., None]).repeat(W, axis=1)
    return Image.fromarray(g.astype(np.uint8)).convert("RGBA")


def text_lines(d, xy, text, size, fill, width=W - 100, path=IMPACT, stroke=6, spacing=8):
    f = font(path, size)
    words, lines, cur = text.split(), [], ""
    for w_ in words:
        t = (cur + " " + w_).strip()
        if d.textlength(t, font=f) > width and cur:
            lines.append(cur); cur = w_
        else:
            cur = t
    lines.append(cur)
    x, y = xy
    for ln in lines:
        d.text((x, y), ln, font=f, fill=fill, anchor="mt", stroke_width=stroke, stroke_fill=(0, 0, 0))
        y += size + spacing
    return y


# ------------------------------------------------------------------ sound
def _tone(f, n, decay):
    t = np.arange(n) / SR
    return np.sin(2 * np.pi * f * t) * np.exp(-t * decay)


def snd(kind: str) -> np.ndarray:
    rng = np.random.default_rng(3)
    if kind in ("move", "capture"):
        n = int(SR * 0.12)
        click = rng.standard_normal(n) * np.exp(-np.arange(n) / SR * 90)
        click = np.convolve(click, np.ones(6) / 6, mode="same")
        out = 0.5 * click + 0.6 * _tone(180, n, 40)
        return out * (0.55 if kind == "move" else 0.9)
    if kind == "check":
        n = int(SR * 0.5)
        return 0.25 * (_tone(988, n, 7) + 0.7 * np.roll(_tone(1319, n, 7), int(0.09 * SR)))
    if kind == "tick":
        return 0.25 * _tone(1500, int(SR * 0.05), 80)
    if kind == "win":
        n = int(SR * 0.9)
        s = np.zeros(n)
        for k, f in enumerate((523, 659, 784, 1047)):
            i = int(k * 0.09 * SR)
            s[i:] += _tone(f, n - i, 4)
        return 0.18 * s
    raise KeyError(kind)


# ------------------------------------------------------------------ voice
def voice(text: str, path: Path):
    """owner's voice (English): edge-tts Indian English + Chatterbox VC via video_gen; word timings kept"""
    from app.config import settings
    from app.media import video_gen as vg
    settings.tts_voice = "en-US-GuyNeural"     # any en- voice -> owner voice path when OWNER_VOICE=true
    cache = path.with_suffix(".words.json")
    if path.exists() and cache.exists():
        return [vg._Word(*w) for w in json.loads(cache.read_text(encoding="utf-8"))]
    for k in range(6):
        try:
            words = asyncio.run(vg._synthesize_narration(text, path))
            break
        except Exception as exc:  # noqa: BLE001 - edge-tts "No audio was received" comes in bursts
            if k == 5:
                raise
            print("tts retry", exc, flush=True)
            import time
            time.sleep(10 * (k + 1))
    cache.write_text(json.dumps([[w.text, w.start, w.end] for w in words]), encoding="utf-8")
    return words


def decode(path: Path) -> np.ndarray:
    raw = subprocess.run([FF, "-v", "error", "-i", str(path), "-ar", str(SR), "-ac", "1", "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


# ------------------------------------------------------------------ timeline + render
class Clip:
    """beats -> timeline. A beat says a line; moves listed in it are played during the line."""

    def __init__(self, work: Path, board: chess.Board, flip: bool):
        self.work, self.start, self.flip = work, board.copy(), flip
        self.t = 0.0
        self.beats = []        # (t0, t1, words, text)
        self.moves = []        # (t, move, board before)
        self.arrows = []       # (t0, t1, [(move, colour)])
        self.badges = []       # (t0, t1, (square, text, colour))
        self.texts = []        # (t0, t1, kind, text)
        self.sfx = []          # (t, kind)
        self.countdowns = []   # (t0, secs)
        self.board = board.copy()
        self.speech = []

    def say(self, key: str, text: str, moves=(), at=0.15, gap=0.35, step=None, tight=False):
        p = self.work / f"vo_{key}.mp3"
        words = voice(text, p)
        a = decode(p)
        dur = len(a) / SR
        if tight and words:  # the voice file ends in ~1 s of silence - the next line starts after the last word
            dur = min(dur, words[-1].end + 0.12)
        self.beats.append((self.t, self.t + dur, words, text, a))
        self.speech.append((self.t, dur))
        step = step or max(0.8, dur / max(1, len(moves) + 0.5))
        for i, mv in enumerate(moves):
            self.play(mv, self.t + at + i * step)
        self.t += dur + gap

    def play(self, mv: chess.Move, t: float):
        before = self.board.copy()
        cap = before.is_capture(mv)
        self.board.push(mv)
        kind = "check" if self.board.is_check() else "capture" if cap else "move"
        self.moves.append((t, mv, before))
        self.sfx.append((t + 0.3, "capture" if cap else "move"))
        if kind == "check":
            self.sfx.append((t + 0.35, "check"))

    def wait(self, secs: float, countdown=False):
        if countdown:
            self.countdowns.append((self.t, secs))
            for k in range(int(secs)):
                self.sfx.append((self.t + k, "tick"))
        self.t += secs

    # state at time t
    def state(self, t: float):
        b, last, moving = self.start.copy(), None, None
        for t0, mv, before in self.moves:
            if t < t0:
                break
            if t < t0 + 0.38:
                moving = (mv, (t - t0) / 0.38, before)
                break
            b.push(mv); last = mv
        return b, last, moving

    def render(self, out: Path, title_fn, music_key: str):
        total = self.t + 0.6
        # audio
        n = int((total + 1) * SR)
        mix = np.zeros((n, 2), np.float32)
        for t0, t1, words, text, a in self.beats:
            i = int(t0 * SR); mix[i:i + len(a)] += a[:n - i, None]
        for t, k in self.sfx:
            s = snd(k).astype(np.float32); i = int(t * SR)
            mix[i:i + len(s)] += s[:n - i, None]
        from scripts import ncs_music
        mix, _ = ncs_music.add_bed(mix, SR, self.speech, music_key)
        mix = mix[:int(total * SR)]
        wav = self.work / "mix.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
            w.writeframes((np.clip(mix, -1, 1) * 32767).astype("<i2").tobytes())
        # video
        bg = background()
        tmp = out.with_suffix(".tmp.mp4")
        p = subprocess.Popen([FF, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                              "-r", str(FPS), "-i", "-", "-i", str(wav), "-c:v", "h264_nvenc", "-preset", "p6",
                              "-cq", "19", "-b:v", "12M", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                              "-shortest", "-movflags", "+faststart", str(tmp)], stdin=subprocess.PIPE)
        cache_key, cache_img = None, None
        for fi in range(int(total * FPS)):
            t = fi / FPS
            b, last, moving = self.state(t)
            arrows = [a for t0, t1, a in self.arrows if t0 <= t < t1]
            badge = next((bd for t0, t1, bd in self.badges if t0 <= t < t1), None)
            check = b.king(b.turn) if (b.is_check() and not moving) else None
            key = (b.fen(), str(last), None if not moving else (moving[0].uci(), round(moving[1], 3)),
                   tuple((m.uci(), c) for al in arrows for m, c in al), badge, check)
            if key != cache_key:
                cache_img = draw_board(b, self.flip, last, moving, [x for al in arrows for x in al], badge, check)
                cache_key = key
            fr = bg.copy()
            d = ImageDraw.Draw(fr)
            # board frame + shadow
            sh = Image.new("RGBA", (8 * SQ + 40, 8 * SQ + 40), (0, 0, 0, 0))
            ImageDraw.Draw(sh).rounded_rectangle((20, 20, 8 * SQ + 20, 8 * SQ + 20), 18, fill=(0, 0, 0, 160))
            fr.alpha_composite(sh.filter(ImageFilter.GaussianBlur(14)), (BX - 20, BY - 6))
            d.rounded_rectangle((BX - 10, BY - 10, BX + 8 * SQ + 10, BY + 8 * SQ + 10), 16, fill=(250, 250, 250))
            fr.alpha_composite(cache_img, (BX, BY))
            title_fn(d, t)
            for t0, secs in self.countdowns:
                if t0 <= t < t0 + secs:
                    left = math.ceil(t0 + secs - t)
                    frac = (t0 + secs - t) / secs
                    cx, cy, r = W // 2, BY + 8 * SQ + 150, 78
                    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(0, 0, 0, 160))
                    d.arc((cx - r, cy - r, cx + r, cy + r), -90, -90 + 360 * frac, fill=GOLD, width=12)
                    d.text((cx, cy + 2), str(left), font=font(IMPACT, 96), anchor="mm", fill=(255, 255, 255))
            # captions
            for t0, t1, words, text, a in self.beats:
                if t0 <= t < t1 + 0.25:
                    lt = t - t0
                    chunk = caption_chunk(words, lt)
                    if chunk:
                        y = BY + 8 * SQ + 95
                        line = " ".join(w_.text for w_ in chunk)
                        f = font(IMPACT, 72)
                        x = (W - d.textlength(line, font=f)) / 2
                        for w_ in chunk:
                            col = GOLD if w_.start <= lt + 0.05 else (255, 255, 255)
                            d.text((x, y), w_.text, font=f, fill=col, stroke_width=6, stroke_fill=(0, 0, 0))
                            x += d.textlength(w_.text + " ", font=f)
            p.stdin.write(fr.convert("RGB").tobytes())
        p.stdin.close(); p.wait()
        # louder (owner 2026-12-25: "sab videos ka aavaj badha do")
        subprocess.run([sys.executable, r"F:/AI AGENT/gameplay_out/best_moments/_tools/loud.py", str(tmp), str(out), "-14"],
                       check=True)
        tmp.unlink(missing_ok=True)
        return total


def caption_chunk(words, lt):
    """4-word chunks, the one holding the current time"""
    if not words:
        return None
    chunks, cur = [], []
    for w_ in words:
        cur.append(w_)
        if len(cur) == 4 or w_.text.endswith((".", ",", "!", "?")):
            chunks.append(cur); cur = []
    if cur:
        chunks.append(cur)
    for c in chunks:
        if lt < c[-1].end + 0.15:
            return c if lt >= c[0].start - 0.2 else None
    return None


def header(d, t, badge_txt, title, sub=None):
    f = font(BOLD, 36)
    bw = d.textlength(badge_txt, font=f) + 50
    d.rounded_rectangle(((W - bw) / 2, 70, (W + bw) / 2, 128), 29, fill=(220, 40, 90))
    d.text((W / 2, 99), badge_txt, font=f, anchor="mm", fill=(255, 255, 255))
    y = text_lines(d, (W / 2, 160), title, 92, (255, 255, 255))
    if sub:
        text_lines(d, (W / 2, y + 6), sub, 50, GOLD, stroke=4)


# ------------------------------------------------------------------ builders
def load_puzzle(pid: str) -> dict:
    return next(p for p in json.loads((RUN / "puzzles.json").read_text(encoding="utf-8")) if p["id"] == pid)


def build_puzzle(pid: str, brilliant=False) -> Path:
    pz = load_puzzle(pid)
    work = RUN / f"{'brilliant' if brilliant else 'puzzle'}_{pid}"
    work.mkdir(parents=True, exist_ok=True)
    b = chess.Board(pz["fen"])
    flip = pz["side"] == "black"
    side = pz["side"].capitalize()
    c = Clip(work, b, flip)
    moves = [chess.Move.from_uci(u) for u in pz["uci"]]
    joke = random.Random(pid).choice(JOKES)
    if brilliant:
        hook = f"{side} to play. There is one brilliant move here. Can you find it?"
    elif pz["mate"]:
        hook = f"{side} to play and mate in {pz['mate']}. Can you see it?"
    else:
        hook = f"{side} to play. Only one move wins here. Can you find it?"
    c.say("hook", hook)
    c.wait(4.0, countdown=True)
    # solution: one beat per mover move, the reply played inside the same beat
    i = 0
    first_t = c.t
    while i < len(moves):
        mv = moves[i]
        reply = moves[i + 1] if i + 1 < len(moves) else None
        sans = pz["san"][i]
        if i == 0:
            c.arrows.append((c.t, c.t + 1.0, [(mv, GREEN)]))
            mark = "!!" if brilliant else "!"
            c.badges.append((c.t + 0.6, c.t + 4.0, (mv.to_square, mark, (0, 170, 160) if brilliant else (40, 160, 70))))
            line = f"{say_move(sans)}!"
            if brilliant:
                line = f"{say_move(sans)}! A {pz['piece']} sacrifice!"
        else:
            line = f"Then {say_move(sans)}."
        if reply is not None:
            line += f" If {say_move(pz['san'][i + 1]).lower()},"
        c.say(f"m{i}", line, moves=[mv] + ([reply] if reply else []), at=0.9 if i == 0 else 0.15)
        i += 2
    c.sfx.append((c.t - 0.2, "win"))
    if pz["mate"]:
        why = "And that's checkmate. The king has nowhere to run."
    elif pz["theme"] == "fork" and pz["fork"]:
        why = f"The {pz['piece']} hits the {' and the '.join(pz['fork'][:2])} at the same time, and {side} wins material."
    elif brilliant:
        won = None                                   # what the sacrifice wins back later in the line
        t = chess.Board(pz["fen"])
        for k, m in enumerate(moves):
            cap = t.piece_at(m.to_square)
            if k % 2 == 0 and k > 0 and cap and VALUE[cap.piece_type] >= 5:
                won = NAMES[cap.piece_type]; break
            t.push(m)
        why = (f"Giving up the {pz['piece']} opens a line, and the {'black' if side == 'White' else 'white'} {won} falls."
               if won else f"Giving up the {pz['piece']} opens the position, and {side} comes out winning.")
    else:
        why = f"Stockfish says {side} is now clearly winning, plus {abs(pz['eval']) / 100:.1f}."
    c.say("why", why)
    c.say("joke", joke)
    cta = ("Share this with a friend who thinks they can find it." if brilliant
           else "Save this puzzle and follow for a new one every day.")
    c.say("cta", cta, gap=0.8)
    badge = "BRILLIANT MOVE" if brilliant else f"CHESS PUZZLE #{int(pid[1:])}"
    title = ("FIND THE BRILLIANT MOVE" if brilliant else f"MATE IN {pz['mate']}" if pz["mate"]
             else "ONLY ONE MOVE WINS")

    def title_fn(d, t):
        header(d, t, badge, title, f"{side.upper()} TO PLAY")
        if t >= first_t:
            ev = f"mate in {pz['mate']}" if pz["mate"] else f"+{abs(pz['eval']) / 100:.1f}"
            d.text((W - 70, BY - 40), f"Stockfish: {ev}", font=font(BOLD, 34), anchor="rm", fill=(200, 220, 255))
    out = work / "short.mp4"
    c.render(out, title_fn, "skyhigh" if brilliant else "energy")
    t_name = ("Find the Brilliant Move | Chess Puzzle | Can You Find It" if brilliant else
              f"{'Mate in ' + str(pz['mate']) if pz['mate'] else 'Only One Move Wins'} | Chess Puzzle #{int(pid[1:])} | Find the Best Move")
    sol = " ".join(pz["san"])
    meta = {"title": t_name,
            "description": (f"{side} to play. Pause and find the move before the answer.\n\nSolution: {sol}\n"
                            f"Position from our own engine games, checked with Stockfish 19.\n\n"
                            "New chess puzzle every day - follow HarryBeast Gaming.\n" + (PIECE_CREDIT + "\n" if PIECE_CREDIT else "")
                            + "\n#chess #chesspuzzle #shorts"),
            "tags": ["chess", "chess puzzle", "chess puzzles", "find the best move", "brilliant move", "chess tactics",
                     "stockfish", "chess shorts", "mate in 2", "chess tricks", "HarryBeast Gaming"]}
    (work / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return out


IDEAS = {  # our own short explanations of well-known opening ideas
    "Italian Game": "The bishop on c4 aims straight at f7, the weakest square near Black's king.",
    "Ruy Lopez": "The bishop pins pressure on the knight that defends e5.",
    "Sicilian Defense": "Black fights for the centre from the side and gets a sharp, unbalanced game.",
    "French Defense": "Black builds a solid pawn chain and hits back at the centre with c5 later.",
    "Caro-Kann Defense": "A rock solid defence, and Black's light bishop can still come out.",
    "Queen's Gambit": "White offers the c-pawn to pull Black's d-pawn away from the centre.",
    "Scandinavian Defense": "Black hits e4 straight away, and the queen comes out early.",
    "Scotch Game": "White opens the centre right away with d4.",
    "Vienna Game": "White develops the knight first and keeps the f-pawn ready to push.",
    "King's Gambit": "White gives up the f-pawn for fast development and an attack on f7.",
    "London System": "The same easy setup almost every game: d4, bishop f4, e3 and c3.",
    "King's Indian Defense": "Black lets White take the centre, then strikes back with e5.",
}


SETUPS = {  # textbook main lines, played until that side's pieces are out and the king is castled (Stockfish depth 14
    # checked every move: no position past +-1.1). The French / KID c8 bishop and the Ruy c1 bishop stay home - that is
    # the real theory.
    "Italian Game": "e4 e5 Nf3 Nc6 Bc4 Bc5 c3 Nf6 d3 d6 O-O O-O Bg5 h6 Bh4 a6 Nbd2 Ba7",
    "Ruy Lopez": "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 d3 b5 Bb3 d6 c3 O-O Nbd2 Na5 Bc2 c5",
    "Sicilian Defense": "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 Be2 e5 Nb3 Be7 O-O O-O Be3 Be6 Qd2 Nbd7",
    "French Defense": "e4 e6 d4 d5 Nc3 Nf6 e5 Nfd7 f4 c5 Nf3 Nc6 Be3 cxd4 Nxd4 Bc5 Qd2 O-O O-O-O a6",
    "Caro-Kann Defense": "e4 c6 d4 d5 Nc3 dxe4 Nxe4 Bf5 Ng3 Bg6 Nf3 Nd7 Bd3 e6 O-O Ngf6 Re1 Be7 c4 O-O",
    "Queen's Gambit": "d4 d5 c4 e6 Nc3 Nf6 Bg5 Be7 e3 O-O Nf3 Nbd7 Rc1 c6 Bd3 dxc4 Bxc4 Nd5 Bxe7 Qxe7 O-O",
    "Scandinavian Defense": "e4 d5 exd5 Qxd5 Nc3 Qa5 d4 Nf6 Nf3 Bf5 Bc4 e6 Bd2 c6 Qe2 Bb4 O-O-O Nbd7 Kb1 O-O",
    "Scotch Game": "e4 e5 Nf3 Nc6 d4 exd4 Nxd4 Bc5 Be3 Qf6 c3 Nge7 Bc4 O-O O-O Bb6 Nd2 d6",
    "Vienna Game": "e4 e5 Nc3 Nf6 Bc4 Nc6 d3 Bb4 Nf3 d6 O-O Bxc3 bxc3 O-O Bg5 h6 Bh4",
    "King's Gambit": "e4 e5 f4 Bc5 Nf3 d6 c3 Nf6 d4 exd4 cxd4 Bb4+ Bd2 Bxd2+ Nbxd2 O-O Bd3 Nc6 O-O",
    "London System": "d4 Nf6 Nf3 g6 Bf4 Bg7 e3 O-O h3 d6 Be2 c5 c3 Nc6 O-O b6 Nbd2",
    "King's Indian Defense": "d4 Nf6 c4 g6 Nc3 Bg7 e4 d6 Nf3 O-O Be2 e5 O-O Nc6 d5 Ne7 Ne1 Nd7 Nd3 f5",
}


def find_opening(name: str) -> tuple[str, str, str]:
    rows = [r for r in opening_lines() if r[1] == name]
    if not rows:
        rows = [r for r in opening_lines() if r[1].startswith(name)]
    if not rows:
        raise SystemExit(f"no opening named {name!r}")
    return min(rows, key=lambda r: len(r[2]))


def short_say(san: str) -> str:
    """spoken move, short: "e4", "c takes d4", "knight f3", "castles" (the full line has to fit in 30 s)"""
    s = san.rstrip("+#")
    if s.startswith("O-O-O"):
        return "castles long"
    if s.startswith("O-O"):
        return "castles"
    pc = {"N": "knight", "B": "bishop", "R": "rook", "Q": "queen", "K": "king"}.get(s[0])
    body = s[1:] if pc else s
    if "x" in body:
        a, sq = body.split("x")
        return f"{pc + ' ' if pc else a + ' '}takes {sq[:2]}"
    return f"{pc} {body[-2:]}" if pc else body[:2]


VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 99}
HOME_MINORS = {chess.B1, chess.G1, chess.C1, chess.F1, chess.B8, chess.G8, chess.C8, chess.F8}
NAMES = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook", chess.QUEEN: "queen"}


def why(b: chess.Board, mv: chess.Move, prev) -> str:
    """one short spoken reason for an opening move, from the position itself (python-chess) - never a made-up plan:
    castling = king safety, a recapture, what the moved piece now attacks, a centre pawn, or a developing move"""
    pc = b.piece_at(mv.from_square)
    if b.is_castling(mv):
        return "king to safety" if chess.square_file(mv.to_square) > 4 else "king goes queenside"
    after = b.copy(); after.push(mv)
    if after.is_check():
        hit = "with check"
    else:
        # pawns only where it means something: the f2 / f7 / h2 / h7 weak spots and the four centre squares
        key_pawns = {chess.F2, chess.F7, chess.H2, chess.H7, chess.D4, chess.D5, chess.E4, chess.E5}
        tgt = [(after.piece_at(q).piece_type, q) for q in after.attacks(mv.to_square)
               if after.piece_at(q) and after.piece_at(q).color != pc.color and after.piece_at(q).piece_type != chess.KING
               and (after.piece_at(q).piece_type != chess.PAWN or q in key_pawns) and q not in HOME_MINORS]
        tgt.sort(key=lambda x: -x[0])
        hit = ""
        if tgt:
            t, q = tgt[0]
            hit = (f"hits the {NAMES[t]} on {chess.square_name(q)}" if t != chess.PAWN
                   else f"aims at {chess.square_name(q)}")
    if b.is_capture(mv):
        took = b.piece_at(mv.to_square)
        if prev is not None and prev.to_square == mv.to_square and b.move_stack and b.copy().pop() is not None \
                and len(b.move_stack) >= 1 and _was_capture(b):
            return "taking back"
        if pc.piece_type == chess.PAWN:
            return "a trade in the centre"
        if took and took.piece_type == pc.piece_type:
            return f"trades the {NAMES[pc.piece_type]}s"
        return f"takes the {NAMES[took.piece_type]}" if took else "takes"
    if pc.piece_type == chess.PAWN:
        if hit and not hit.startswith("aims"):
            return hit.replace("hits", "kicks")
        f = chess.square_file(mv.to_square)
        return ("fights for the centre" if 2 <= f <= 5 else "space on the queenside" if f < 2
                else "space on the kingside")
    if pc.piece_type in (chess.KNIGHT, chess.BISHOP) and mv.from_square in HOME_MINORS:
        return "develops" + (("" if not hit else " " + hit if hit.startswith("with") else " and " + hit))
    if pc.piece_type == chess.QUEEN:
        return "queen joins in" + (("" if not hit else " " + hit if hit.startswith("with") else " and " + hit))
    if pc.piece_type == chess.ROOK:
        return "rook joins in"
    if pc.piece_type == chess.KING:
        return "king tucks in"
    att = [b.piece_at(q).piece_type for q in b.attackers(not pc.color, mv.from_square)]
    if chess.PAWN in att:
        return "escapes the pawn" + (("" if not hit else " " + hit if hit.startswith("with") else " and " + hit))
    if any(VAL[a] <= VAL[pc.piece_type] for a in att):
        return "steps away" + (("" if not hit else " " + hit if hit.startswith("with") else " and " + hit))
    return hit or "reroutes"


def _was_capture(b: chess.Board) -> bool:
    """was the last move played on b a capture"""
    x = b.copy()
    last = x.pop()
    return x.is_capture(last)


def developed(b: chess.Board, color: bool) -> bool:
    """both knights and both bishops off their home squares and the king castled"""
    home = [chess.B1, chess.G1, chess.C1, chess.F1] if color else [chess.B8, chess.G8, chess.C8, chess.F8]
    if any((pc := b.piece_at(sq)) and pc.color == color and pc.piece_type in (chess.KNIGHT, chess.BISHOP) for sq in home):
        return False
    k = b.king(color)
    return k in ((chess.G1, chess.C1, chess.B1, chess.H1) if color else (chess.G8, chess.C8, chess.B8, chess.H8))


def _dev_move(b: chess.Board, mv: chess.Move) -> bool:
    pc = b.piece_at(mv.from_square)
    if b.is_castling(mv):
        return True
    back = 0 if b.turn == chess.WHITE else 7
    return pc.piece_type in (chess.KNIGHT, chess.BISHOP) and chess.square_rank(mv.from_square) == back


def full_setup(e, b: chess.Board, side: bool, max_plies=22) -> list[chess.Move]:
    """continue the named line with Stockfish until `side` has every minor piece out and has castled; among the top
    3 moves within 35 cp of the best, a developing move is preferred (so the line looks like a textbook setup)"""
    out = []
    b = b.copy()
    while len(b.move_stack) < max_plies and not developed(b, side):
        infos = e.analyse(b, chess.engine.Limit(depth=16), multipv=3)
        best = cp(infos[0]["score"], b.turn)
        cands = [i["pv"][0] for i in infos if "pv" in i and best - cp(i["score"], b.turn) <= 35]
        mv = next((m for m in cands if _dev_move(b, m)), cands[0])
        out.append(mv); b.push(mv)
    return out


def build_opening(name: str) -> Path:
    """owner 2026-12-29 (Sicilian sample): "only 30 sec isme batao pura kaise opening karni he sab develop karna he
    itna sa bas" - the whole setup, played move by move until every piece of that side is out and the king castled,
    read out in pairs; no eval / joke lines."""
    eco, full, pgn = find_opening(name)
    key = name.split(":")[0]
    if key not in IDEAS:
        raise SystemExit(f"write an IDEAS line for {key!r} first")
    slug = "".join(ch if ch.isalnum() else "-" for ch in full.lower()).strip("-")
    work = RUN / f"opening_{slug}"
    work.mkdir(parents=True, exist_ok=True)
    sans = pgn_moves(pgn)
    b = chess.Board()
    moves = []
    for s_ in sans:
        mv = b.parse_san(s_); moves.append(mv); b.push(mv)
    black_side = b.turn == chess.WHITE        # the line ends on Black's move = an opening FOR Black
    side = chess.BLACK if black_side else chess.WHITE
    e = engine()
    try:
        if key in SETUPS:  # curated main line (must start with the named line)
            cur = pgn_moves(SETUPS[key])
            if cur[:len(sans)] == sans:
                for s_ in cur[len(sans):]:
                    mv = b.parse_san(s_); moves.append(mv); b.push(mv)
        if len(moves) == len(sans):
            moves += full_setup(e, b, side)
        b = chess.Board()
        for mv in moves:
            b.push(mv)
        info = e.analyse(b, chess.engine.Limit(depth=22))
    finally:
        e.quit()
    ev = info["score"].white().score(mate_score=100000) / 100
    b = chess.Board()
    sans = []
    for mv in moves:
        sans.append(b.san(mv)); b.push(mv)
    # owner 2026-12-29 (Sicilian sample): a Black opening is shown from Black's side, board flipped
    c = Clip(work, chess.Board(), black_side)
    # owner 2026-12-30: "Chess ke 1 min ka videos banao 30 sec nahi" - every move on its own with one reason (~60 s)
    c.say("hook", f"The {full}, every move explained.", gap=0.2, tight=True)
    bb = chess.Board()
    for k, mv in enumerate(moves):
        words = short_say(sans[k]) + ", " + why(bb, mv, moves[k - 1] if k else None) + "."
        c.say(f"w{k:02d}", words[0].upper() + words[1:], moves=[mv], at=0.05, gap=0.12, tight=True)
        bb.push(mv)
    c.arrows.append((c.t, c.t + 3.5, [(moves[-1], GREEN)]))
    done = developed(b, side)
    c.say("idea", IDEAS[key], gap=0.25, tight=True)
    c.say("cta", ("Every piece is out and the king is safe. " if done else "That's the full setup. ")
          + "Save this and play it.", gap=0.6)

    def title_fn(d, t):
        header(d, t, f"CHESS OPENING  {eco}", full.upper(), "FULL SETUP")
    out = work / "short.mp4"
    c.render(out, title_fn, "fearless")
    line = " ".join((f"{i // 2 + 1}. " if i % 2 == 0 else "") + x for i, x in enumerate(sans))
    meta = {"title": f"How to Play the {full} | Every Move Explained",
            "description": (f"{full} ({eco}), every move explained until every piece is out and the king is "
                            f"castled: {line}\n{IDEAS[key]}\nEngine check: Stockfish 19, depth 22, {ev:+.1f}.\n\n"
                            "Save it and try it in your next game. Follow HarryBeast Gaming for a chess short every day.\n"
                            + (PIECE_CREDIT + "\n" if PIECE_CREDIT else "") + "\n#chess #chessopenings #shorts"),
            "tags": ["chess", "chess openings", full, f"how to play {key}", "chess for beginners", "chess tips",
                     "stockfish", "chess shorts", "HarryBeast Gaming"]}
    (work / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "find":
        find(int(a[a.index("--games") + 1]) if "--games" in a else 20)
    elif a[0] == "build":
        kind, arg = a[1], a[2]
        out = (build_opening(arg) if kind == "opening" else build_puzzle(arg, brilliant=kind == "brilliant"))
        print("built", out)
