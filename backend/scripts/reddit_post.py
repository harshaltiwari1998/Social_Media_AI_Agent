"""Post owner-approved videos to Reddit (owner 2026-12-13: "Github me videos dal ek reddit me dalna").

Reddit treats an account that only posts its own videos as spam, so this is deliberately slow and hand-picked:
the owner (or a Claude session on his word) lists each post in review/reddit.json on main -

    {"posts": [{"n": 124, "subreddit": "PokemonInfiniteFusion", "title": "Zapdos + Articuno fusion",
                "flair_text": "", "flair_id": ""}]}

`n` = the video's number on the review-queue branch (the same file the owner approved there). The video is uploaded
to Reddit itself (native video, not a YouTube link). Limits: at most MAX_PER_RUN posts a run, the same subreddit at
most once in SUB_GAP_DAYS, nothing that is not in the list. Records go to the posting store as platform "reddit"
(trend id = the queue entry's, post id = "<subreddit>/<reddit id>").
Needs the GitHub secrets REDDIT_CLIENT_ID, REDDIT_CLIENT_SECRET, REDDIT_USERNAME, REDDIT_PASSWORD (a "script" app made
by the channel's own Reddit account); without them it does nothing.
    reddit_post.py [--dry]"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent
sys.path.insert(0, str(ROOT))

LIST = REPO / "review" / "reddit.json"
PLATFORM = "reddit"
MAX_PER_RUN = 1
SUB_GAP_DAYS = 7


def sub_used_recently(store, sub: str) -> bool:
    since = (datetime.now(timezone.utc) - timedelta(days=SUB_GAP_DAYS)).isoformat()
    conn = store._get_conn()
    try:
        return conn.execute("select count(*) from posted_trends where platform=? and dry_run=0 and posted_at>=? "
                            "and lower(post_id) like ?", (PLATFORM, since, sub.lower() + "/%")).fetchone()[0] > 0
    finally:
        conn.close()


def thumbnail(video: Path, out: Path) -> Path:
    from scripts.review_cloud import _ffmpeg
    subprocess.run([_ffmpeg(), "-v", "error", "-y", "-ss", "2", "-i", str(video), "-frames:v", "1", "-q:v", "3",
                    str(out)], check=True)
    return out


def main() -> int:
    dry = "--dry" in sys.argv
    keys = ("REDDIT_CLIENT_ID", "REDDIT_CLIENT_SECRET", "REDDIT_USERNAME", "REDDIT_PASSWORD")
    if not all(os.environ.get(k) for k in keys):
        print("Reddit secrets not set - nothing to do", flush=True)
        return 0
    posts = json.loads(LIST.read_text(encoding="utf-8")).get("posts", []) if LIST.exists() else []
    if not posts:
        print("review/reddit.json lists nothing", flush=True)
        return 0

    import httpx
    import praw

    from app.pipeline import store
    from scripts.review_cloud import RAW, _fetch

    queue = {q["n"]: q for q in httpx.get(f"{RAW}/queue.json", timeout=60, follow_redirects=True).raise_for_status().json()}
    user = os.environ["REDDIT_USERNAME"]
    reddit = praw.Reddit(client_id=os.environ["REDDIT_CLIENT_ID"], client_secret=os.environ["REDDIT_CLIENT_SECRET"],
                         username=user, password=os.environ["REDDIT_PASSWORD"],
                         user_agent=f"script:harrybeast-poster:v1 (by u/{user})")
    done = 0
    for p in posts:
        if done >= MAX_PER_RUN:
            break
        q = queue.get(int(p["n"]))
        sub = p["subreddit"].removeprefix("r/")
        if not q:
            print(f"#{p['n']}: not on the review-queue branch - skipped", flush=True)
            continue
        tid = q["trend_id"]
        if store.already_posted(tid, PLATFORM):
            continue
        if sub_used_recently(store, sub):
            print(f"#{p['n']}: r/{sub} already had a post in the last {SUB_GAP_DAYS} days - later", flush=True)
            continue
        title = p["title"].strip()[:300]
        if dry:
            print(f"#{p['n']}: would post to r/{sub}: {title}", flush=True)
            done += 1
            continue
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / f"{p['n']}.mp4"
            _fetch(q["files"], video)
            thumb = thumbnail(video, Path(tmp) / "thumb.jpg")
            try:
                reddit.subreddit(sub).submit_video(title, str(video), thumbnail_path=str(thumb),
                                                   flair_id=p.get("flair_id") or None,
                                                   flair_text=p.get("flair_text") or None, without_websockets=True)
            except Exception as exc:  # noqa: BLE001 - one bad post (rules, flair, karma) must not stop the run
                print(f"#{p['n']}: r/{sub} FAILED {str(exc)[:300]}", flush=True)
                continue
        # without websockets PRAW returns no Submission - find it in the account's newest posts
        rid = next((s.id for s in reddit.redditor(user).submissions.new(limit=10)
                    if s.subreddit.display_name.lower() == sub.lower() and s.title == title), "unknown")
        store.record_post(tid, PLATFORM, f"{sub}/{rid}", False)
        print(f"#{p['n']}: posted r/{sub} https://redd.it/{rid}", flush=True)
        done += 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
