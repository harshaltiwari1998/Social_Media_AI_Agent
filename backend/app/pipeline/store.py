from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.config import settings


def _db_path() -> Path:
    return Path(settings.media_output_dir) / "pipeline_store.sqlite3"


def _get_conn() -> sqlite3.Connection:
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS posted_trends (
            trend_id TEXT NOT NULL,
            platform TEXT NOT NULL,
            post_id TEXT,
            dry_run INTEGER NOT NULL,
            posted_at TEXT NOT NULL,
            PRIMARY KEY (trend_id, platform)
        )
        """
    )
    return conn


def already_posted(trend_id: str, platform: str) -> bool:
    """True only if a real (non-dry-run) post already succeeded for this trend+platform."""
    conn = _get_conn()
    try:
        row = conn.execute(
            # Failed attempts are recorded too (post_id NULL) - they must not block a retry.
            "SELECT 1 FROM posted_trends WHERE trend_id = ? AND platform = ? AND dry_run = 0"
            " AND post_id IS NOT NULL",
            (trend_id, platform),
        ).fetchone()
        return row is not None
    finally:
        conn.close()


# Gaming Facebook Page volume (owner 2026-11-14): Jun-Aug 2026 the owner's own clips got 100-340 views each; since the
# pipeline started (21 Oct) ~1,000 videos at 50-90 a day got 0.2 views each, with no restriction on the Page. So only
# these go to facebook_gaming; every other gaming upload gets a "skip:fb-volume" marker there (YouTube + Instagram as before).
FB_GAMING_ALWAYS = ("custom:motion-poke-", "custom:fusion-", "custom:dbzfusion-", "custom:stone-mewtwo-",
                    "custom:compilation-")
FB_GAMING_DAILY = {"gameplay:gta6_": 6,  # GTA 6 stream shorts, all GTA 6 plans together (owner 2026-11-19 picked 5-6
                   # a day while the launch is fresh); listed BEFORE "gameplay:" - the first prefix with room wins
                   "gameplay:": 2,  # other own-stream clips (RDR2...): at most this many a day (IST)
                   "custom:carmuseum-": 2}  # the owner's own Payana Museum footage (2026-11-16)
FB_SKIP = "skip:fb-volume"
# Owner 2026-11-20: the gaming Page got ~0 views since the automatic uploads started (Oct 2026, ~1,070 videos), even
# for the owner's own GTA 6 clips; every video on the Page was deleted to start fresh. While paused NOTHING goes there
# automatically: uploads get FB_PAUSED_SKIP (so they never flood the Page later) and capped prefixes have 0 left.
# 2026-11-28: the wipe is done (all 1,173 deleted) - the Page takes posts again: approved Pokemon (FB_GAMING_ALWAYS), and
# GTA 6 at low volume through gta6_hourly.py --facebook (5 shorts + 1 long a day).
FB_GAMING_PAUSED = False
FB_PAUSED_SKIP = "skip:fb-paused"
# Owner 2026-11-20: same for the main Page "AI Trend Poster" (0 followers, 341 videos, 38 views in total since Sep 2026):
# every video deleted, nothing posted there automatically until the restart.
FB_MAIN_PAUSED = True
# 2026-11-25 the owner chose the Page again for the daily rashifal (after review) - the only thing that still goes there
# 2026-11-26 the owner added Hindi movie shorts ("Hindi movies and rashifal") - still only after the owner's review
# 2026-12-04 the owner added the Payana Museum shorts (CineAI YouTube + AI Trend Poster Instagram / Facebook)
# 2026-12-06 owner: "Facebook ... AI Trends wala usme mujhe only Rashifal and faladesh ke videos hi upload hona chahiye, ye
# movies and other chize nahi" - the Page becomes a rashifal-only Page (movie / museum shorts get skip:fb-paused there;
# CineAI YouTube and the Instagram account are not changed by this)
# 2026-12-27 owner approved the Hindi lame-joke shorts for the AI Trend Poster Instagram + Facebook (5 a day after review)
FB_MAIN_ALLOWED = ("custom:rashifal-", "custom:hjoke-")


def fb_main_allowed(trend_id: str) -> bool:
    """False while the main Facebook Page is paused; records FB_PAUSED_SKIP so the upload is never retried there."""
    if FB_MAIN_PAUSED and not trend_id.startswith(FB_MAIN_ALLOWED):
        record_post(trend_id, "facebook", FB_PAUSED_SKIP, False)
        return False
    return True
# Single videos the owner asked for on the gaming Page (2026-11-17: "Facebook gaming me bhi dal do" - the 12 Egyptian
# God deck / summon videos, Master Duel/TCG and Duel Links). Exact ids, so other Yu-Gi-Oh videos stay off the Page.
FB_GAMING_IDS = {f"custom:game-yugioh-{p}{g}-{k}" for p in ("", "dl-") for g in ("slifer", "obelisk", "ra")
                 for k in ("deck", "summon")}


def fb_gaming_left_today(trend_id: str) -> int | None:
    """How many more uploads with this id's daily-capped prefix the gaming Page takes today (IST); None = not capped."""
    if FB_GAMING_PAUSED:
        return 0
    left = None
    for prefix, cap in FB_GAMING_DAILY.items():
        if trend_id.startswith(prefix):
            now = datetime.now(timezone.utc)
            ist = now + timedelta(hours=5, minutes=30)
            start = (ist.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(hours=5, minutes=30)).isoformat()
            conn = _get_conn()
            try:
                used = conn.execute(
                    "SELECT COUNT(*) FROM posted_trends WHERE platform = 'facebook_gaming' AND trend_id LIKE ?"
                    " AND posted_at >= ? AND dry_run = 0 AND post_id IS NOT NULL AND post_id NOT LIKE 'skip:%'"
                    " AND post_id NOT LIKE 'hold:%' AND post_id != 'laptop'", (prefix + "%", start)).fetchone()[0]
            finally:
                conn.close()
            left = max(left or 0, cap - used)
    return left


def fb_gaming_allowed(trend_id: str) -> bool:
    """True when this upload may go to the gaming Facebook Page; otherwise records the skip marker so it is never
    retried."""
    if FB_GAMING_PAUSED:
        record_post(trend_id, "facebook_gaming", FB_PAUSED_SKIP, False)
        return False
    if trend_id.startswith(FB_GAMING_ALWAYS) or trend_id in FB_GAMING_IDS:
        return True
    left = fb_gaming_left_today(trend_id)
    if left is not None and left > 0:
        return True
    record_post(trend_id, "facebook_gaming", FB_SKIP, False)
    return False


# owner 2026-12-08: "abhi se mere youtube harrybeast gaming channel pe GTA 6 pe hi focus karo koi aur video nahi jana
# chahiye" - the HarryBeast Gaming YouTube channel ("youtube") takes only GTA 6 from now on; everything else gets this
# skip marker there (other platforms unchanged). CineAI ("youtube_movies") is not touched.
# 2026-12-25 owner: chess shorts may go there too (3 a day after review, approved 2026-12-27)
# 2026-12-31 owner approved chess LONG videos too (scripts/chess_long.py, chess_mygame.py): ids custom:long-chess-...
YT_GAMING_ONLY = ("gameplay:gta6_", "custom:chess-", "custom:long-chess-")
YT_GTA6_SKIP = "skip:yt-gta6-only"


# owner 2026-12-28: "Abhi Youtube me shorts only GTA 6 the na usme abhi sab dalo jo dal rahe the pahile" - the GTA-6-only
# rule of 2026-12-08 is off: every gaming upload goes to HarryBeast Gaming YouTube again (True = rule back on)
# owner 2026-12-30: "Abhi sab GTA 6 aur Chess hi Jane do youtube pe baki pause" - rule back on (GTA 6 + chess only)
# owner 2027-01-01: "abhi sab chalu kar do uploading youtube me" - rule off again, every gaming upload goes to YouTube
YT_GTA6_ONLY_ON = False


def youtube_gaming_allowed(trend_id: str) -> bool:
    """True for every upload while YT_GTA6_ONLY_ON is False; with it on, only GTA 6 (+ chess) - the rest gets a skip marker."""
    if not YT_GTA6_ONLY_ON or trend_id.startswith(YT_GAMING_ONLY):
        return True
    record_post(trend_id, "youtube", YT_GTA6_SKIP, False)
    return False


def yt_gta6_skipped(trend_id: str) -> bool:
    """True when the gaming YouTube upload of this id was skipped by the GTA-6-only rule (8-27 Dec 2026)."""
    conn = _get_conn()
    try:
        return conn.execute("SELECT 1 FROM posted_trends WHERE trend_id = ? AND platform = 'youtube' AND post_id = ?",
                            (trend_id, YT_GTA6_SKIP)).fetchone() is not None
    finally:
        conn.close()


def clear_yt_gta6_skip(trend_id: str) -> None:
    """Owner 2026-12-28 ("purane 82 videos bhi YouTube pe daal do"): drop the skip so the approved video can go up now."""
    conn = _get_conn()
    try:
        conn.execute("DELETE FROM posted_trends WHERE trend_id = ? AND platform = 'youtube' AND post_id = ?",
                     (trend_id, YT_GTA6_SKIP))
        conn.commit()
    finally:
        conn.close()


HOLD = "hold:review"  # built, waiting for the owner's approval (owner rule 2026-11-16) - counts as "posted" for retries


def clear_hold(trend_id: str) -> None:
    """Approved: drop the hold markers so the real upload can be recorded."""
    conn = _get_conn()
    try:
        conn.execute("DELETE FROM posted_trends WHERE trend_id = ? AND post_id = ?", (trend_id, HOLD))
        conn.commit()
    finally:
        conn.close()


def record_post(trend_id: str, platform: str, post_id: str | None, dry_run: bool) -> None:
    conn = _get_conn()
    try:
        conn.execute(
            """
            INSERT OR REPLACE INTO posted_trends (trend_id, platform, post_id, dry_run, posted_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (trend_id, platform, post_id, int(dry_run), datetime.now(timezone.utc).isoformat()),
        )
        conn.commit()
    finally:
        conn.close()
