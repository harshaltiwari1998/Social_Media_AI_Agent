"""GTA 6 shorts to YouTube from GitHub Actions, so the laptop can stay closed (owner 2026-11-23: "me office me laptop
open nahi kar sakta hu ... har 2 ghante me youtube me shorts jaye GTA 6 ke").

The shorts live only on the laptop, so:

  push N   laptop: put the next N GTA 6 shorts that have the GTA VI logo, are clean in NudeNet and not on YouTube yet
           on the orphan branch clips/gta6-youtube (shorts/<plan>_shortNN.mp4 + queue.json, in the posting order of
           .cache/gta6_hourly.py). Pushed in ~300 MB steps; shorts already in the queue are skipped.
  post     CI (gta6-youtube.yml, every 2 hours): download queue.json and only the next short from
           raw.githubusercontent.com (the repo is public - no git fetch of the whole branch), upload it to YouTube,
           record it in the posting store. The Google project allows ~10,000 units a day (1,600 an upload) for both
           channels, so ~5-6 shorts a day get through; a quota error just ends the run.

The owner approved every GTA 6 clip of these plans for posting; nudity was checked on the laptop (strict scan of the
recording + NudeNet on the short) before a short is pushed.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import gameplay_clips as gc  # noqa: E402 - official GTA VI logo (owner 2026-11-28)

BRANCH = "clips/gta6-youtube"
RAW = "https://raw.githubusercontent.com/harshaltiwari1998/Social_Media_AI_Agent/" + BRANCH
STEP = 300 * 1024 * 1024
PLANS = ROOT / "scripts" / "specs" / "gameplay"
STORY_FIRST = [("gta6_launch", range(1, 42)), ("gta6_day2", range(1, 21))]
# GTA 6 days 8-21 (owner 2026-12-15: "nudity nahi he to jane do" - every recording sheet, strict-scan hit and clip strip
# was checked), queued after the older plans. NOT in gta6_hourly.SHORTS: gta6_relogo.py reads that list and would
# re-render these from their recordings (most are deleted, and it would drop the blur patches) - they already carry the
# official logo. Clips listed under "hold" or "ask" in gameplay_out/_review_holds.json never go on the queue.
LATER = ["gta6_day8", "gta6_day8b", "gta6_day9", "gta6_day10", "gta6_day11", "gta6_day12", "gta6_day13", "gta6_day14", "gta6_day14b",
         "gta6_day15", "gta6_day16", "gta6_day17", "gta6_day18", "gta6_day19", "gta6_day20", "gta6_day21a",
         "gta6_day21b", "gta6_day22", "gta6_day23a", "gta6_day23b", "gta6_day23c", "gta6_day24", "gta6_day26", "gta6_day27", "gta6_day28",
         "gta6_day30", "gta6_day31"]  # owner 2026-12-30: day 30 after day 28 (day 29 = loot shorts only, no plan); 2027-01-02: day 31 after day 30


def later_shorts() -> list[tuple[str, range]]:
    return [(name, range(1, len(json.loads((PLANS / f"{name}.json").read_text(encoding="utf-8"))["shorts"]) + 1))
            for name in LATER]


def review_blocked(name: str, kind: str, k: int) -> bool:
    """True when a clip (kind "short" / "long", number k) is under "hold" or "ask" in _review_holds.json; keys are
    "short_05", "short_11..16", "long_2" or a bare short number."""
    import re
    f = REPO.parent / "gameplay_out" / "_review_holds.json"
    holds = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    entry = holds.get(name, {})
    for sec in ("hold", "ask"):
        for key in entry.get(sec, {}) if isinstance(entry, dict) else {}:
            m = re.fullmatch(r"(?:(short|long)_)?(\d+)(?:\.\.(\d+))?", key)
            if m and (m[1] or "short") == kind and int(m[2]) <= k <= int(m[3] or m[2]):
                return True
    return False
# owner 2026-11-27: "1 short every 2 hours and 1 long every 5 hours" (was 10 shorts + 1 mission every 4 h, 25-26 Nov)
PER_4H = 1  # shorts per batch
GAP_H = 3  # hours between two short batches (counted from the last short of the batch); owner 2026-12-23: 3 h (was 2)
LONG_GAP_H = 8  # hours between two GTA 6 long videos on YouTube; owner 2026-12-28: 3 a day (was 5 h; missions ~3 views)
IG, FB = "instagram_gaming", "facebook_gaming"
IG_MAX_LONG_S = 15 * 60 - 5  # Instagram Reel limit


def caption(plan: dict, title: str) -> str:
    tags = " ".join(f"#{t.replace(' ', '')}" for t in plan["tags"][:6])
    title = title if "gta 6" in title.lower() else f"{title} | GTA 6"
    return "\n".join([title, plan.get("post_line", "GTA 6 gameplay from my live stream."), tags])


def yt_open(store, tid: str) -> bool:
    """Not on YouTube yet: no row, a failed try or the strike-week hold."""
    c = store._get_conn()
    row = c.execute("select post_id from posted_trends where trend_id=? and platform='youtube'", (tid,)).fetchone()
    c.close()
    return not row or not row[0] or row[0] == store.HOLD


def _git(*args: str, cwd: Path) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def push(n: int, if_low: int | None = None) -> None:
    run = REPO.parent / "run_gta6"
    out = REPO.parent / "gameplay_out"
    os.environ["MEDIA_OUTPUT_DIR"] = str(run)
    from app.media import safety
    from app.pipeline import store

    src = (ROOT / ".cache" / "gta6_hourly.py").read_text(encoding="utf-8")
    shorts = eval(src.split("SHORTS = ", 1)[1].split("\nLONG_PLANS", 1)[0])  # noqa: S307 - our own file, same order
    shorts = STORY_FIRST + shorts + later_shorts()  # YouTube in story order: launch + day 2 first (like YT_ORDER)
    rank = {f"gameplay:{name}:short{k:02d}": i for i, (name, k) in
            enumerate((name, k) for name, nums in shorts for k in nums)}
    held = json.loads((run / "hourly_held.json").read_text()) if (run / "hourly_held.json").exists() else []
    cleared = json.loads((run / "hourly_cleared.json").read_text()) if (run / "hourly_cleared.json").exists() else []

    wt = REPO.parent / "wt_gta6yt"
    if not wt.exists():
        remote = _git("ls-remote", "--heads", "origin", BRANCH, cwd=REPO).strip()
        if remote:
            _git("fetch", "-q", "origin", f"{BRANCH}:{BRANCH}", cwd=REPO)
            _git("worktree", "add", "-q", str(wt), BRANCH, cwd=REPO)
        else:
            _git("worktree", "add", "-q", "--detach", str(wt), cwd=REPO)
            _git("checkout", "-q", "--orphan", BRANCH, cwd=wt)
            _git("rm", "-rq", "--cached", ".", cwd=wt)
            for p in wt.iterdir():
                if p.name != ".git":
                    shutil.rmtree(p) if p.is_dir() else p.unlink()
    queue_file = wt / "queue.json"
    queue = json.loads(queue_file.read_text(encoding="utf-8")) if queue_file.exists() else []
    have = {q["tid"] for q in queue}
    (wt / "shorts").mkdir(exist_ok=True)
    if if_low is not None:
        # laptop hourly top-up (2026-12-08: the queue ran dry - YouTube + Instagram had no GTA 6 short left on GitHub)
        import sqlite3
        _git("fetch", "-q", "origin", "gaming-state", cwd=REPO)
        state = Path(tempfile.mkdtemp()) / "state.sqlite3"
        state.write_bytes(subprocess.run(["git", "show", "origin/gaming-state:pipeline_store.sqlite3"], cwd=REPO,
                                         check=True, capture_output=True).stdout)
        done: dict[str, set] = {"youtube": set(), IG: set()}
        for db in (state, run / "pipeline_store.sqlite3"):
            c = sqlite3.connect(db)
            for tid, pl, pid in c.execute("select trend_id, platform, post_id from posted_trends where platform in "
                                          "('youtube', ?) and trend_id like 'gameplay:gta6_%'", (IG,)):
                if pid and pid != store.HOLD and not pid.startswith("hold:"):
                    done[pl].add(tid)
            c.close()
        left = {p: sum(1 for q in queue if q["tid"] not in done[p]) for p in done}
        need = {p for p in done if left[p] < if_low}  # each platform posts from the same queue at its own pace
        print(f"shorts waiting on {BRANCH}: youtube {left['youtube']}, instagram {left[IG]}", flush=True)
        if not need:
            return

    added, size = 0, 0

    def flush(msg: str) -> None:
        queue_file.write_text(json.dumps(queue, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        _git("add", "-A", cwd=wt)
        _git("-c", "user.name=HarryBeast laptop", "-c", "user.email=laptop@localhost", "commit", "-qm", msg, cwd=wt)
        for k in range(5):
            if subprocess.run(["git", "push", "-q", "origin", f"HEAD:{BRANCH}"], cwd=wt).returncode == 0:
                return
            time.sleep(20 * (k + 1))
        raise SystemExit("push failed")

    for name, nums in shorts:
        plan = json.loads((PLANS / f"{name}.json").read_text(encoding="utf-8"))
        logo = out / name / "relogo_done.txt"
        with_logo = set(logo.read_text().split()) if logo.exists() else set()
        for k in nums:
            if added >= n:
                break
            tid = f"gameplay:{name}:short{k:02d}"
            video = out / name / f"short_{k:02d}.mp4"
            if tid in have or not video.exists():
                continue
            if if_low is None and not yt_open(store, tid):
                continue
            if if_low is not None and not any(tid not in done[p] for p in need):
                continue
            if f"{k:02d}" not in with_logo and not gc.has_official_logo(video):
                continue
            if tid in held and tid not in cleared:
                continue
            if review_blocked(name, "short", k):
                continue
            if tid not in cleared and safety.scan_video(video):
                print(f"{tid}: NudeNet hit - left out", flush=True)
                continue
            rel = f"shorts/{name}_short{k:02d}.mp4"
            shutil.copy(video, wt / rel)
            queue.append({"tid": tid, "file": rel, "caption": caption(plan, plan["shorts"][k - 1]["title"]),
                          "tags": plan["tags"], **({"logo": "official"} if gc.has_official_logo(video) else {})})
            added += 1
            size += video.stat().st_size
            print(f"{added}/{n} {tid}: {plan['shorts'][k - 1]['title']}", flush=True)
            if size >= STEP:
                flush(f"GTA 6 YouTube queue: +{added}")
                size = 0
    queue.sort(key=lambda q: (0 if q.get("front") else 1 if q.get("v2") else 2, q.get("front", 0),
                              rank.get(q["tid"], len(rank))))  # owner-picked "front" shorts, then v2 re-edits
    if size or added or not queue_file.exists():
        flush(f"GTA 6 YouTube queue: +{added}")
    print(f"queued {added}, {len(queue)} in queue.json", flush=True)


def post(n: int) -> None:
    import httpx

    from app.pipeline import store
    from app.pipeline.orchestrator import _POSTERS

    yt = _POSTERS["youtube"]
    queue = httpx.get(f"{RAW}/queue.json", timeout=60, follow_redirects=True).raise_for_status().json()
    todo = [q for q in queue if yt_open(store, q["tid"])]
    print(f"{len(todo)} of {len(queue)} queued shorts not on YouTube yet", flush=True)
    # a batch of PER_4H shorts, then GAP_H full hours with no GTA 6 short (owner 2026-11-27: 1 short every 2 hours)
    c = store._get_conn()
    last = c.execute("select max(posted_at) from posted_trends where platform='youtube' and trend_id like 'gameplay:gta6_%:short%' "
                     "and post_id is not null and post_id not like 'hold:%' and post_id not like 'skip:%'").fetchone()[0]
    c.close()
    if last:
        wait = datetime.fromisoformat(last).replace(tzinfo=timezone.utc) + timedelta(hours=GAP_H) - datetime.now(timezone.utc)
        if wait.total_seconds() > 0:
            print(f"last GTA 6 short went to YouTube at {last[:16]} UTC - next batch in {wait.total_seconds() / 60:.0f} min", flush=True)
            return
    n = min(n, PER_4H)
    done = 0
    for q in todo:
        if done >= n:
            break
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / Path(q["file"]).name
            with httpx.stream("GET", f"{RAW}/{q['file']}", timeout=300, follow_redirects=True) as r:
                r.raise_for_status()
                with open(video, "wb") as f:
                    for chunk in r.iter_bytes():
                        f.write(chunk)
            if q.get("logo") != "official":  # pushed before 2026-11-28: still our own "GTA VI" badge
                swapped = video.with_name("official_" + video.name)
                gc.swap_gta6_logo(video, swapped)
                video = swapped
            r = yt.post_video(str(video), q["caption"], tags=q["tags"])
        if not r.success and "uploadLimitExceeded" in str(r.error):
            # the channel's own limit (~14-15 uploads in a rolling 24 h; the owner's own uploads count too)
            print("YouTube channel upload limit reached - the next run tries again", flush=True)
            return
        if not r.success and "quota" in str(r.error).lower():
            print("YouTube quota used up for today - next run after the reset (~13:30 IST)", flush=True)
            return
        store.record_post(q["tid"], "youtube", r.post_id, r.dry_run)
        print(f"{q['tid']}: {'ok ' + str(r.post_id) if r.success else 'FAILED ' + str(r.error)[:200]}", flush=True)
        if not r.success:
            return
        done += 1
    if not todo:
        print("::warning::the GTA 6 YouTube queue is empty - push more shorts from the laptop", flush=True)


# ---------- long videos (owner 2026-11-26: "2 long a day") ----------
# The 42 GTA 6 long videos are ~39 GB, too much for one branch, so the laptop keeps only the next few on their own
# orphan branch: push-long rebuilds it (force push, old files dropped) with the next N longs not on YouTube yet, but
# only when fewer than --if-low are left on it. post-long uploads one every LONG_GAP_H hours (owner 2026-11-27).
LONG_BRANCH = "clips/gta6-youtube-long"
RAW_LONG = RAW.rsplit("/", 1)[0] + "/" + LONG_BRANCH.split("/", 1)[1]
LONG_ORDER = ["gta6_launch", "gta6_day2", "gta6_day3b", "gta6_day4", "gta6_day5", "gta6_day6", "gta6_day7"]
PART = 45 * 1024 * 1024


def _long_text(plan: dict, n: int, lv: dict, dest: Path) -> tuple[str, str]:
    title, tag = lv["title"], plan.get("title_tag", "")
    if tag and tag.lower() not in title.lower():
        title = f"{title} | {tag}"
    ch = dest / f"long_{n}_chapters.txt"
    chapters = ch.read_text(encoding="utf-8") if ch.exists() else ""
    text = (f"{lv.get('description', '')}\n\nChapters:\n{chapters}\n\n"
            + " ".join(f"#{t.replace(' ', '')}" for t in plan.get("tags", [])[:8]))
    return title, text


def _long_done(dbs: list[Path], platform: str) -> set[str]:
    """GTA 6 long videos that need nothing more on this platform: a real id; on YouTube / Instagram also a skip marker
    (Instagram: over 15 min). On Facebook only a real id - the old volume / paused skips are posted now."""
    import sqlite3
    skip_ok = "" if platform == FB else " or post_id like 'skip:%'"
    done = set()
    for db in dbs:
        if db.exists() and db.stat().st_size:
            c = sqlite3.connect(db)
            done |= {r[0] for r in c.execute(
                "select trend_id from posted_trends where platform=? and (trend_id like 'gameplay:gta6_%:long%' "
                "or trend_id like 'gameplay:gta6_ch_:%') and post_id is not null and post_id != '' and post_id not like 'hold:%' "
                f"and (post_id not like 'skip:%'{skip_ok})", (platform,))}
            c.close()
    return done


# How many of each platform's next long videos the branch keeps (owner 2026-12-08: Instagram + Facebook from GitHub
# too). YouTube gets n (push-long N); Facebook (1 a day) and Instagram (1 every 5 h, <= 15 min) lag behind YouTube, so
# their next ones are other missions - 2 each keeps the branch at ~8 GB at most.
LONG_KEEP = {FB: 2, IG: 2}


def push_long(n: int, if_low: int) -> None:
    import httpx
    run, out = REPO.parent / "run_gta6", REPO.parent / "gameplay_out"
    os.environ["MEDIA_OUTPUT_DIR"] = str(run)
    from app.media import safety
    _git("fetch", "-q", "origin", "gaming-state", cwd=REPO)
    state = Path(tempfile.mkdtemp()) / "state.sqlite3"
    state.write_bytes(subprocess.run(["git", "show", "origin/gaming-state:pipeline_store.sqlite3"], cwd=REPO,
                                     check=True, capture_output=True).stdout)
    dbs = [state, run / "pipeline_store.sqlite3"]
    keep = {"youtube": n, **LONG_KEEP}
    done = {p: _long_done(dbs, p) for p in keep}
    r = httpx.get(f"{RAW_LONG}/queue.json", timeout=60, follow_redirects=True)
    on_branch = r.json() if r.status_code == 200 else []
    left = {p: [q for q in on_branch if q["tid"] not in done[p] and (p != IG or q.get("dur", 0) <= IG_MAX_LONG_S)]
            for p in keep}
    held = json.loads((run / "hourly_held.json").read_text()) if (run / "hourly_held.json").exists() else []
    cleared = json.loads((run / "hourly_cleared.json").read_text()) if (run / "hourly_cleared.json").exists() else []
    # owner 2026-11-26: every Chapter 1 mission as its own video, one in each 4-hour batch - they go first; the plan
    # long videos with the same footage (REPLACES) are left out so nothing is on the channel twice
    mf = out / "gta6_chapter1_full" / "missions" / "missions.json"
    ms = json.loads(mf.read_text(encoding="utf-8")) if mf.exists() else {"replaces": [], "missions": []}
    cands = [(m["tid"], Path(m["file"]), Path(m["thumb"]), m["title"], m["text"], m["tags"], f"ch1_mission{m['n']:02d}")
             for m in ms["missions"]]
    # Chapter 2, 3 ... missions (gameplay_out/gta6_chapters/missions.py, owner 2026-12-16) - only once the owner
    # approved that chapter ("approved": true in its missions.json); they replace the plan long videos they are made of.
    # A mission whose plan long video is already up on a platform ("same_as") counts as done there.
    for mf2 in sorted((out / "gta6_chapters").glob("ch*/missions.json")):
        m2 = json.loads(mf2.read_text(encoding="utf-8"))
        if not m2.get("approved"):
            continue
        ms["replaces"] = ms["replaces"] + m2["replaces"]
        for m in m2["missions"]:
            for p in keep:
                if m.get("same_as") in done[p]:
                    done[p].add(m["tid"])
            cands.append((m["tid"], Path(m["file"]), Path(m["thumb"]), m["title"], m["text"], m["tags"],
                          f"ch{m2['chapter']}_mission{m['n']:02d}"))
    for name in LONG_ORDER + LATER:
        plan = json.loads((PLANS / f"{name}.json").read_text(encoding="utf-8"))
        for k, lv in enumerate(plan.get("longs", []), 1):
            tid = f"gameplay:{name}:long{k:02d}"
            if tid in ms["replaces"] or review_blocked(name, "long", k):
                continue
            title, text = _long_text(plan, k, lv, out / name)
            cands.append((tid, out / name / f"long_{k}.mp4", out / name / f"long_{k}_thumb.jpg", title, text,
                          plan.get("tags", []), f"{name}_long{k}"))
    # each platform's next long videos (YouTube n, Facebook / Instagram LONG_KEEP; Instagram only <= 15 min)
    want: dict[str, list] = {p: [] for p in keep}
    dur: dict[str, float] = {}
    clean: dict[str, bool] = {}
    for c in cands:
        tid, video = c[0], c[1]
        if not video.exists() or all(tid in done[p] or len(want[p]) >= keep[p] for p in keep):
            continue
        if tid in held and tid not in cleared:
            print(f"{tid}: held in hourly_held.json - left out", flush=True)
            continue
        if tid not in clean:
            clean[tid] = tid in cleared or not safety.scan_video(video)
            if not clean[tid]:
                print(f"{tid}: NudeNet hit - left out", flush=True)
        if not clean[tid]:
            continue
        dur[tid] = dur.get(tid) or _duration(video)
        for p in keep:
            if tid not in done[p] and len(want[p]) < keep[p] and (p != IG or dur[tid] <= IG_MAX_LONG_S):
                want[p].append(tid)
    # rebuild when YouTube runs low, or when a platform's NEXT long video (story order) is not on the branch - else
    # Facebook / Instagram would post later missions from YouTube's batch and skip their own next one
    on = {q["tid"] for q in on_branch}
    low = [p for p in keep if (p == "youtube" and len(left[p]) < if_low and set(want[p]) - on)
           or (p != "youtube" and want[p] and want[p][0] not in on)]
    if not low:
        print("long videos waiting on " + LONG_BRANCH + ": "
              + ", ".join(f"{p} {len(left[p])}" for p in keep) + " - nothing to push", flush=True)
        return
    wanted = set().union(*want.values())
    picks = [c for c in cands if c[0] in wanted]
    print(f"rebuilding {LONG_BRANCH} for {', '.join(low)}: " + ", ".join(f"{p} {want[p]}" for p in keep), flush=True)
    wt = REPO.parent / "wt_gta6yt_long"
    if wt.exists():
        subprocess.run(["git", "worktree", "remove", "--force", str(wt)], cwd=REPO)
        shutil.rmtree(wt, ignore_errors=True)
    _git("worktree", "prune", cwd=REPO)
    _git("worktree", "add", "-q", "--detach", str(wt), cwd=REPO)
    subprocess.run(["git", "branch", "-D", "gta6yt-long-tmp"], cwd=REPO, capture_output=True)
    _git("checkout", "-q", "--orphan", "gta6yt-long-tmp", cwd=wt)
    _git("rm", "-rq", "--cached", ".", cwd=wt)
    for p in wt.iterdir():
        if p.name != ".git":
            shutil.rmtree(p) if p.is_dir() else p.unlink()
    (wt / "longs").mkdir()
    first = [True]

    def flush(msg: str) -> None:
        _git("add", "-A", cwd=wt)
        _git("-c", "user.name=HarryBeast laptop", "-c", "user.email=laptop@localhost", "commit", "-qm", msg, cwd=wt)
        for k in range(5):
            cmd = ["git", "push", "-q", *(["--force"] if first[0] else []), "origin", f"HEAD:{LONG_BRANCH}"]
            if subprocess.run(cmd, cwd=wt).returncode == 0:
                first[0] = False
                return
            time.sleep(20 * (k + 1))
        raise SystemExit("push failed")

    queue, size = [], 0
    for tid, video, thumb, title, text, tags, base in picks:
        parts = []
        with open(video, "rb") as fh:
            i = 0
            while chunk := fh.read(PART):
                rel = f"longs/{base}.mp4.part{i:02d}"
                (wt / rel).write_bytes(chunk)
                parts.append(rel)
                i += 1
                size += len(chunk)
                if size >= STEP:
                    flush(f"GTA 6 long videos: {base}")
                    size = 0
        entry = {"tid": tid, "parts": parts, "title": title, "text": text, "tags": tags, "dur": round(dur[tid], 1)}
        if thumb.exists():
            shutil.copy(thumb, wt / f"longs/{base}_thumb.jpg")
            entry["thumb"] = f"longs/{base}_thumb.jpg"
        queue.append(entry)
        print(f"queued {entry['tid']}: {title}", flush=True)
    (wt / "queue.json").write_text(json.dumps(queue, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    flush(f"GTA 6 long videos: queue of {len(queue)}")  # queue.json last - CI never sees a queue without its files
    print(f"{len(queue)} long videos on {LONG_BRANCH}", flush=True)


# Owner 2026-12-19 ("aap dekho ki acche se upload ho and views aaye"): December mission videos averaged 3 views while
# the owner's Hindi streams averaged ~40 and the Hindi race rage video 1,520 - the audience is Hindi, and the old titles
# started with "GTA 6 Chapter 3 Mission 21 - ...". YouTube long videos now lead with what happens, say Hindi, and the
# description opens with a hook and ends with a comment question.
import re as _re


CAPS_TITLES = ROOT / "scripts" / "specs" / "gameplay" / "gta6_yt_caps_titles.json"


def yt_long_meta(title: str, text: str, tags: list[str], tid: str | None = None) -> tuple[str, str, list[str]]:
    m = _re.match(r"^GTA 6 Chapter (\d+) Mission (\d+) - (.+)$", title)
    if m:
        ch, n, name = m.groups()
        name = name.replace(".", "")  # no "." in titles (owner rule)
        # owner 2026-12-24 (yes): first-person CAPS story titles like the big GTA 6 channels
        caps = {}
        if CAPS_TITLES.exists():
            caps = json.loads(CAPS_TITLES.read_text(encoding="utf-8"))
        head_title = (caps.get(tid or "") or name.upper()).replace(".", "").replace("?", "")
        new = f"{head_title} | GTA 6 Chapter {ch} Mission {n} (Hindi)"
        if len(new) > 100:
            new = f"{name} | GTA 6 Ch {ch} Mission {n} (Hindi)"
        extra = [f"GTA 6 Chapter {ch} Mission {n}", f"GTA 6 Chapter {ch} Hindi"]
    elif title.startswith("GTA 6 ") and "|" not in title:
        name = title[6:].replace(".", "")
        new = f"{name} | GTA 6 Hindi Gameplay"
        extra = []
    else:
        return title, text, tags
    if len(new) > 100:
        return title, text, tags
    head = (f"{name} - GTA 6 Hindi gameplay. HarryBeast plays GTA 6 live with Hindi commentary and facecam - "
            "every mission, in story order.\n\n")
    tail = ("\n\nIs mission ka sabse mast moment kaunsa tha? Comment me batao 👇\n"
            "Subscribe for the full GTA 6 story in Hindi, chapter by chapter.")
    hindi = ["GTA 6 Hindi", "GTA 6 Hindi gameplay", "GTA 6 gameplay Hindi", "GTA 6 walkthrough Hindi"]
    return new, head + text + tail, list(dict.fromkeys(hindi + extra + list(tags)))


def post_long() -> None:
    import httpx

    from app.pipeline import store
    from app.pipeline.orchestrator import _POSTERS

    r = httpx.get(f"{RAW_LONG}/queue.json", timeout=60, follow_redirects=True)
    if r.status_code == 404:
        print("no long-video queue on GitHub", flush=True)
        return
    todo = [q for q in r.raise_for_status().json() if yt_open(store, q["tid"])]
    since = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    c = store._get_conn()
    recent = c.execute("select count(*) from posted_trends where platform='youtube' and trend_id like 'gameplay:gta6_%:long%' "
                       "and post_id is not null and post_id not like 'hold:%' and post_id not like 'skip:%' "
                       "and posted_at > ?", (since,)).fetchone()[0]
    last_m = c.execute("select max(posted_at) from posted_trends where platform='youtube' and (trend_id like 'gameplay:gta6_ch_:%' "
                       "or trend_id like 'gameplay:gta6_%:long%') "
                       "and post_id is not null and post_id not like 'hold:%' and post_id not like 'skip:%'").fetchone()[0]
    c.close()
    print(f"long videos: {len(todo)} waiting, {recent} uploaded in the last 24 h", flush=True)
    if not todo:
        return
    q = todo[0]
    # owner 2026-11-27: one long video (Chapter 1 missions first, then the plan longs) every LONG_GAP_H hours
    if last_m and datetime.fromisoformat(last_m).replace(tzinfo=timezone.utc) + timedelta(hours=LONG_GAP_H) > datetime.now(timezone.utc):
        print(f"last GTA 6 long video went up at {last_m[:16]} UTC - next one {LONG_GAP_H} h after it", flush=True)
        return
    with tempfile.TemporaryDirectory() as tmp:
        video = Path(tmp) / "long.mp4"
        with open(video, "wb") as f:
            for part in q["parts"]:
                with httpx.stream("GET", f"{RAW_LONG}/{part}", timeout=300, follow_redirects=True) as resp:
                    resp.raise_for_status()
                    for chunk in resp.iter_bytes():
                        f.write(chunk)
        thumb = None
        if q.get("thumb"):
            thumb = Path(tmp) / "thumb.jpg"
            thumb.write_bytes(httpx.get(f"{RAW_LONG}/{q['thumb']}", timeout=60, follow_redirects=True).content)
        title, text, tags = yt_long_meta(q["title"], q["text"], q["tags"], q["tid"])
        res = _POSTERS["youtube"].post_long_video(str(video), title, text, tags, str(thumb) if thumb else None)
    if not res.success and ("uploadLimitExceeded" in str(res.error) or "quota" in str(res.error).lower()):
        print("YouTube upload limit / quota - the long video goes next run", flush=True)
        return
    store.record_post(q["tid"], "youtube", res.post_id, res.dry_run)
    print(f"{q['tid']}: {'ok ' + str(res.post_id) if res.success else 'FAILED ' + str(res.error)[:200]}", flush=True)


# ---------- Instagram + gaming Facebook from GitHub (owner 2026-12-08: "GTA 6 Instagram + Facebook ... iska workflow
# bana do") ----------
# Same files as YouTube (clips/gta6-youtube shorts, clips/gta6-youtube-long longs), same pace the laptop task kept:
# Instagram 1 short every 2 h + 1 long video (<= 15 min, Reel limit) every 5 h (owner 2026-11-29: "same as youtube");
# gaming Facebook the same since 2026-12-14 (owner: "facebook pe bhi same kar do youtube and instagram jaise"; was 1 short
# every 4 h, max 5 a day + 1 long a day since 2026-11-26). Queue order (re-edited
# best-100 first, then story order; missions first for longs). The laptop no longer posts GTA 6 to Instagram / Facebook.
SHORT_LIKES = ("gameplay:gta6_%:short%",)
LONG_LIKES = ("gameplay:gta6_%:long%", "gameplay:gta6_ch_:%")
IG_SHORT_GAP_H, IG_LONG_GAP_H = 3, 5  # owner 2026-12-23: 1 short every 3 h (was 2)
FB_SHORT_GAP_H, FB_SHORTS_DAY, FB_LONG_GAP_H = 3, None, 5
# Owner 2026-12-18 ("FACEBOOK me kuch bhi views nahi aa rahe"): 157 videos in 3 weeks got 109 views in all (Page status
# clean, Recommendations active). Now: 2 Reels a day at fixed evening slots (IST), only the best clips (owner-picked
# "front" + best-100 re-edits with their hook), a hook + question caption, Reels API, no long videos on Facebook.
# owner 2026-12-18: "7 baje baad kuch bhi nahi ... subha 10 ke pahile kuch bhi upload mat karna" - Facebook only 10:00-19:00 IST
FB_SLOTS_IST = ((13, 0), (18, 0))
FB_LAST_IST = (18, 55)  # a missed slot is not posted after this (a round started 18:55 still ends before 19:00)
FB_LONGS = False


def _fb_due(store) -> bool:
    ist = datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)
    now = (ist.hour, ist.minute)
    due = sum(1 for s in FB_SLOTS_IST if now >= (s[0], max(s[1] - 5, 0)))
    if not due or now > FB_LAST_IST:
        print(f"facebook: next GTA 6 Reel at {FB_SLOTS_IST[0][0]}:{FB_SLOTS_IST[0][1]:02d} IST", flush=True)
        return False
    if _today_ist(store, FB, SHORT_LIKES) >= due:
        print(f"facebook: {due} GTA 6 Reel(s) due today - already posted", flush=True)
        return False
    if _hours_since(store, FB, SHORT_LIKES) < 2 - SLACK_H:
        print("facebook: last GTA 6 Reel under 2 h ago - next slot", flush=True)
        return False
    return True


def _fb_hooks() -> dict[str, str]:
    f = PLANS / "gta6_best100.json"
    return {f"gameplay:{b['plan']}:short{b['n']:02d}": b.get("hook", "") for b in
            (json.loads(f.read_text(encoding="utf-8")) if f.exists() else [])}


FB_ASK = ("Would you have done the same? Tell me in the comments 👇", "What would you do here? Comment below 👇",
          "Rate this moment from 1 to 10 in the comments 👇", "Did you see that coming? Tell me below 👇")


def _fb_caption(q: dict, hooks: dict[str, str]) -> str:
    """Hook first, the clip's title, one question, 4 hashtags - no 'full stream on the channel' line (sends people away)."""
    title = q["caption"].split("\n", 1)[0].split(" | ")[0].strip()
    hook = hooks.get(q["tid"], "").strip().rstrip(".!").capitalize()
    name = title if "GTA 6" in title else f"{title} - GTA 6"
    head = f"{hook}! 😳\n{name}" if hook else f"{name} 😳"
    ask = FB_ASK[sum(map(ord, q["tid"])) % len(FB_ASK)]
    return f"{head}\n\n{ask}\n\n#GTA6 #GTAVI #GTA6Gameplay #Gaming"
IG_CAP = 95  # Instagram allows 100 API posts in 24 h per account; 5 kept for the other gaming posts
IG_TOO_LONG = "skip:ig-too-long"
SLACK_H = 0.2  # a round that comes a few minutes early still counts as on time
REAL = ("dry_run=0 and post_id is not null and post_id != '' and post_id not like 'hold:%' "
        "and post_id not like 'skip:%'")


def _hours_since(store, platform: str, likes: tuple[str, ...]) -> float:
    c = store._get_conn()
    row = c.execute(f"select max(posted_at) from posted_trends where platform=? and {REAL} and ("
                    + " or ".join("trend_id like ?" for _ in likes) + ")", (platform, *likes)).fetchone()
    c.close()
    if not row or not row[0]:
        return float("inf")
    last = datetime.fromisoformat(row[0])
    last = last if last.tzinfo else last.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - last).total_seconds() / 3600


def _today_ist(store, platform: str, likes: tuple[str, ...]) -> int:
    ist = datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)
    start = (ist.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(hours=5, minutes=30)).isoformat()
    c = store._get_conn()
    n = c.execute(f"select count(*) from posted_trends where platform=? and {REAL} and posted_at >= ? and ("
                  + " or ".join("trend_id like ?" for _ in likes) + ")", (platform, start, *likes)).fetchone()[0]
    c.close()
    return n


def _open_on(store, tid: str, platform: str) -> bool:
    """Not on that platform yet: no row, a failed try, the review hold; on Facebook also the old paused / volume skip
    markers (a real id of the wiped Page is left alone - like the laptop's fb_open)."""
    c = store._get_conn()
    row = c.execute("select post_id from posted_trends where trend_id=? and platform=?", (tid, platform)).fetchone()
    c.close()
    pid = row[0] if row else None
    if not pid or pid == store.HOLD:
        return True
    return platform == FB and pid in (store.FB_SKIP, store.FB_PAUSED_SKIP)


def _fetch(urls: list[str], dest: Path) -> Path:
    import httpx
    with open(dest, "wb") as f:
        for url in urls:
            with httpx.stream("GET", url, timeout=300, follow_redirects=True) as r:
                r.raise_for_status()
                for chunk in r.iter_bytes():
                    f.write(chunk)
    return dest


def _duration(video: Path) -> float:
    import re
    err = subprocess.run([gc.FF, "-i", str(video)], capture_output=True, text=True).stderr
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else float("inf")


def _ig_copy(video: Path, long: bool) -> Path:
    """Instagram pulls the file through a tunnel: shorts ~3 Mbps, long videos 720p30 ~2.2 Mbps (as on the laptop)."""
    out = video.with_name(video.stem + (".ig.mp4" if long else ".light.mp4"))
    v = (["-vf", "scale=1280:720,fps=30", "-b:v", "2200k", "-maxrate", "2600k", "-bufsize", "5200k"] if long else
         ["-b:v", "3000k", "-maxrate", "3500k", "-bufsize", "7000k"])
    subprocess.run([gc.FF, "-v", "error", "-y", "-i", str(video), "-c:v", "libx264", "-preset", "veryfast", *v,
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out)], check=True)
    return out


def _short_file(q: dict, tmp: Path) -> Path:
    video = _fetch([f"{RAW}/{q['file']}"], tmp / Path(q["file"]).name)
    if q.get("logo") != "official":  # pushed before 2026-11-28: still our own "GTA VI" badge
        swapped = video.with_name("official_" + video.name)
        gc.swap_gta6_logo(video, swapped)
        video = swapped
    return video


def _ig_used(ig) -> int | None:
    import httpx
    try:
        r = httpx.get(f"https://graph.facebook.com/v21.0/{ig.ig_user_id}/content_publishing_limit",
                      params={"fields": "quota_usage", "access_token": ig.token}, timeout=30).json()
        return int(r["data"][0]["quota_usage"])
    except Exception:  # noqa: BLE001
        return None


def social() -> None:
    import httpx

    from app.pipeline import store
    from app.pipeline.orchestrator import _POSTERS

    ig, fb = _POSTERS[IG], _POSTERS[FB]
    orig_wait = ig._wait_until_ready  # long reels need longer processing (as on the laptop)
    ig._wait_until_ready = lambda cid, timeout_s=1800.0: orig_wait(cid, timeout_s)
    shorts = httpx.get(f"{RAW}/queue.json", timeout=60, follow_redirects=True).raise_for_status().json()
    r = httpx.get(f"{RAW_LONG}/queue.json", timeout=60, follow_redirects=True)
    longs = r.json() if r.status_code == 200 else []
    used = _ig_used(ig)
    ig_ok = used is None or used < IG_CAP
    print(f"instagram quota used: {used}", flush=True)

    def post_short(platform: str, gap_h: float, day_cap: int | None) -> None:
        since = _hours_since(store, platform, SHORT_LIKES)
        if since < gap_h - SLACK_H:
            print(f"{platform}: last GTA 6 short {since:.1f} h ago - next after {gap_h} h", flush=True)
            return
        if day_cap is not None and _today_ist(store, platform, SHORT_LIKES) >= day_cap:
            print(f"{platform}: {day_cap} GTA 6 shorts today (IST) - done for the day", flush=True)
            return
        pool = shorts
        if platform == FB:  # the best clips first: owner-picked "front" shorts + best-100 re-edits (hook known)
            hooks = _fb_hooks()
            best = [q for q in shorts if q.get("front") or q.get("v2") or q["tid"] in hooks]
            # owner 2026-12-23 ("2"): once those are all on Facebook, go on with the rest in queue (story) order -
            # the best-only pool ran dry on 19 Dec and no GTA 6 Reel went up 20-22 Dec
            pool = best + [q for q in shorts if q not in best]
        q = next((q for q in pool if _open_on(store, q["tid"], platform)), None)
        if q is None:
            print(f"::warning::{platform}: no GTA 6 short left on {BRANCH} - push more from the laptop", flush=True)
            return
        with tempfile.TemporaryDirectory() as tmp:
            video = _short_file(q, Path(tmp))
            if platform == IG:
                res = ig.post_video(str(_ig_copy(video, False)), q["caption"][:2100], tags=q["tags"])
            else:
                res = fb.post_reel(str(video), _fb_caption(q, hooks))
        store.record_post(q["tid"], platform, res.post_id, res.dry_run)
        print(f"{q['tid']} {platform}: {'ok ' + str(res.post_id) if res.success else 'FAILED ' + str(res.error)[:200]}",
              flush=True)

    def post_long(platform: str) -> None:
        gap = IG_LONG_GAP_H if platform == IG else FB_LONG_GAP_H
        since = _hours_since(store, platform, LONG_LIKES)
        if since < gap - SLACK_H:
            print(f"{platform}: last GTA 6 long video {since:.1f} h ago - next after {gap} h", flush=True)
            return
        for q in longs:
            if not _open_on(store, q["tid"], platform):
                continue
            if platform == IG and q.get("dur", 0) > IG_MAX_LONG_S:
                store.record_post(q["tid"], IG, IG_TOO_LONG, False)  # over Instagram's 15 min - never goes there
                continue
            with tempfile.TemporaryDirectory() as tmp:
                video = _fetch([f"{RAW_LONG}/{p}" for p in q["parts"]], Path(tmp) / "long.mp4")
                if platform == IG and _duration(video) > IG_MAX_LONG_S:
                    store.record_post(q["tid"], IG, IG_TOO_LONG, False)
                    print(f"{q['tid']}: over 15 min - not for Instagram", flush=True)
                    continue
                text = f"{q['title']}\n\n{q['text']}"
                if platform == IG:
                    res = ig.post_video(str(_ig_copy(video, True)),
                                        (text + "\nFull video on YouTube: HarryBeast Gaming")[:2100], tags=q["tags"])
                else:
                    res = fb.post_video(str(video), text)
            store.record_post(q["tid"], platform, res.post_id, res.dry_run)
            print(f"{q['tid']} {platform}: {'ok ' + str(res.post_id) if res.success else 'FAILED ' + str(res.error)[:200]}",
                  flush=True)
            return
        print(f"{platform}: no GTA 6 long video waiting on {LONG_BRANCH}", flush=True)

    for name, step in [("instagram short", lambda: ig_ok and post_short(IG, IG_SHORT_GAP_H, None)),
                       ("instagram long", lambda: ig_ok and post_long(IG)),
                       ("facebook short", lambda: _fb_due(store) and post_short(FB, 0, None)),
                       ("facebook long", lambda: FB_LONGS and post_long(FB))]:
        try:
            step()
        except Exception as e:  # noqa: BLE001 - one platform failing must not stop the others
            print(f"::warning::{name} failed: {str(e)[:300]}", flush=True)
    if not ig_ok:
        print(f"instagram: {used}/100 API posts in 24 h - waits", flush=True)


def v2_sync() -> None:
    """Owner 2026-11-26 (max views): the best 100 GTA 6 shorts are re-edited (gta6_shorts_v2.py). On the queue branch
    a best-100 short that is not re-edited yet is taken OUT (so CI never posts the old cut), a re-edited one gets its new
    file and goes to the FRONT (v2 entries in best-list order, then the rest in story order)."""
    run, out = REPO.parent / "run_gta6", REPO.parent / "gameplay_out"
    os.environ["MEDIA_OUTPUT_DIR"] = str(run)
    from app.pipeline import store
    best = json.loads((PLANS / "gta6_best100.json").read_text(encoding="utf-8"))
    edits_f = out / "_v2" / "edits.json"
    edits = json.loads(edits_f.read_text(encoding="utf-8")) if edits_f.exists() else {}
    held = json.loads((run / "hourly_held.json").read_text()) if (run / "hourly_held.json").exists() else []
    cleared = json.loads((run / "hourly_cleared.json").read_text()) if (run / "hourly_cleared.json").exists() else []
    _git("fetch", "-q", "origin", "gaming-state", cwd=REPO)
    state = Path(tempfile.mkdtemp()) / "state.sqlite3"
    state.write_bytes(subprocess.run(["git", "show", "origin/gaming-state:pipeline_store.sqlite3"], cwd=REPO,
                                     check=True, capture_output=True).stdout)
    import sqlite3
    c = sqlite3.connect(state)
    on_yt = {r[0] for r in c.execute("select trend_id from posted_trends where platform='youtube' and post_id is not null "
                                     "and post_id != '' and post_id not like 'hold:%' and post_id not like 'skip:%'")}
    c.close()
    wt = REPO.parent / "wt_gta6yt"
    _git("pull", "-q", "--ff-only", "origin", BRANCH, cwd=wt)
    queue_file = wt / "queue.json"
    queue = json.loads(queue_file.read_text(encoding="utf-8"))
    by_tid = {q["tid"]: q for q in queue}
    order = {f"gameplay:{b['plan']}:short{b['n']:02d}": i for i, b in enumerate(best)}
    plans: dict[str, dict] = {}
    size, changed = 0, 0

    def flush(msg: str) -> None:
        queue_file.write_text(json.dumps(queue, indent=1, ensure_ascii=False) + chr(10), encoding="utf-8")
        _git("add", "-A", cwd=wt)
        if not _git("status", "--porcelain", cwd=wt).strip():
            return
        _git("-c", "user.name=HarryBeast laptop", "-c", "user.email=laptop@localhost", "commit", "-qm", msg, cwd=wt)
        for k in range(5):
            if subprocess.run(["git", "push", "-q", "origin", f"HEAD:{BRANCH}"], cwd=wt).returncode == 0:
                return
            time.sleep(20 * (k + 1))
        raise SystemExit("push failed")

    for b in best:
        name, k = b["plan"], b["n"]
        tid = f"gameplay:{name}:short{k:02d}"
        if tid in on_yt or (tid in held and tid not in cleared):
            continue
        done = f"{name}:{k}" in edits
        q = by_tid.get(tid)
        if not done:
            if q is not None:  # old cut must not go up - out until the new one is ready
                queue.remove(q)
                del by_tid[tid]
                changed += 1
            continue
        rev = edits[f"{name}:{k}"].get("file_rev", 1)  # set when the file was re-rendered (2026-11-27: swear mask) -> re-copy
        if q is not None and q.get("v2") and q.get("rev", 1) >= rev:
            continue
        video = out / name / f"short_{k:02d}.mp4"
        if not video.exists():
            continue
        plan = plans.setdefault(name, json.loads((PLANS / f"{name}.json").read_text(encoding="utf-8")))
        rel = f"shorts/{name}_short{k:02d}.mp4"
        (wt / "shorts").mkdir(exist_ok=True)
        shutil.copy(video, wt / rel)
        size += video.stat().st_size
        entry = {"tid": tid, "file": rel, "caption": caption(plan, plan["shorts"][k - 1]["title"]), "tags": plan["tags"],
                 "v2": True, "rev": rev, **({"logo": "official"} if gc.has_official_logo(video) else {})}
        if q is not None:
            queue.remove(q)
        queue.append(entry)
        by_tid[tid] = entry
        changed += 1
        if size >= STEP:
            queue.sort(key=lambda x: (0 if x.get("front") else 1 if x.get("v2") else 2, x.get("front", 0),
                                      order.get(x["tid"], 999)))
            flush("GTA 6 YouTube queue: v2 re-edits")
            size = 0
    front = sorted((x for x in queue if x.get("front")), key=lambda x: x["front"])  # added by `front` (owner picks)
    v2 = [x for x in queue if x.get("v2") and not x.get("front")]
    v2.sort(key=lambda x: order.get(x["tid"], 999))
    queue[:] = front + v2 + [x for x in queue if not x.get("v2") and not x.get("front")]
    flush("GTA 6 YouTube queue: v2 re-edits first")
    print(f"v2 sync: {changed} changes, {len(v2)} re-edited shorts at the front, {len(queue)} in queue.json", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["push", "post", "push-long", "post-long", "v2-sync", "social"])
    ap.add_argument("n", type=int, nargs="?", default=1)
    ap.add_argument("--if-low", type=int, default=None, help="push / push-long: only when fewer than this many wait on GitHub")
    a = ap.parse_args()
    {"push": lambda: push(a.n, a.if_low), "post": lambda: post(a.n),
     "push-long": lambda: push_long(a.n, 2 if a.if_low is None else a.if_low),
     "post-long": post_long, "v2-sync": v2_sync, "social": social}[a.mode]()
