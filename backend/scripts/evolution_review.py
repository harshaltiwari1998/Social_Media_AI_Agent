"""Opens the evolution shorts built by tonight's run in one VLC playlist - evolution_job.cmd runs it after the nightly
build. Nothing is posted here. Only videos written in the last 6 hours are opened (owner 2026-12-02: "VLC me kyu dikh
raha he purane" - the 20:15 task built nothing and VLC still played the 6 old lines waiting in review_pending.json).
    evolution_review.py [--all]   (--all = every line still waiting for the owner's OK)"""
import json
import subprocess
import sys
import time
from pathlib import Path

CACHE = Path(__file__).resolve().parents[3] / "run_evo" / "pokemon"
VLC = Path(r"C:\Program Files\VideoLAN\VLC\vlc.exe")
pending = CACHE / "review_pending.json"
ids = json.loads(pending.read_text(encoding="utf-8")) if pending.exists() else []
fresh = time.time() - 6 * 3600
videos = [CACHE / i / "final.mp4" for i in ids if (CACHE / i / "final.mp4").exists()]
if "--all" not in sys.argv:
    videos = [v for v in videos if v.stat().st_mtime > fresh]
print("waiting for the owner's OK:", ", ".join(ids) or "none", "| opening:",
      ", ".join(v.parent.name for v in videos) or "nothing new", flush=True)
if videos and VLC.exists():
    subprocess.Popen([str(VLC), *map(str, videos)])
