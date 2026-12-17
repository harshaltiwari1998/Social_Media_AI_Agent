"""Which rashifal videos are still due: not yet on BOTH the "Aaj Ka Rashifal" Facebook Page and its Instagram.
Prints one rashifal.py job per line ("--date today", "--week next", "--month this"); nothing = all posted.

Owner 2026-12-13 ("rashifal ka Github workflow bana do to us time pe chal jana chahiye"): the laptop task (04:00 IST,
owner's Hindi voice) often ran hours late - the laptop sleeps at 04:00 (9-11 Dec went up at 22:14, 13:29, 20:32; 12 Dec
not at all). So daily-rashifal.yml makes and posts what is still due from 05:30 IST with the edge-tts voice, and the
gta6-youtube chain (a run every ~30 min) starts it whenever something is due. The laptop keeps its own voice when it
gets there first.

    rashifal_due.py <pipeline_store.sqlite3> [--any-time] [--weekly]
--any-time: no clock gate (the laptop task: it runs at its own time). Without it, CI gates: daily + monthly from
05:30 IST, weekly from Sunday 20:00 IST (the laptop's Sunday 18:30 task goes first) and all Monday.
--weekly: only the weekly job (laptop "Rashifal Weekly" task)."""
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
PLATFORMS = ("facebook", "instagram")


def posted(db: Path, trend: str) -> bool:
    if not db.exists():
        return False  # no record = refuse to say "posted"; the caller decides whether to run without a store
    conn = sqlite3.connect(db)
    try:
        rows = {p for (p,) in conn.execute(
            "SELECT platform FROM posted_trends WHERE trend_id = ? AND dry_run = 0 AND post_id IS NOT NULL", (trend,))}
    finally:
        conn.close()
    return all(p in rows for p in PLATFORMS)


def due(db: Path, now: datetime, any_time: bool = False, weekly_only: bool = False) -> list[str]:
    today = now.date()
    morning = any_time or (now.hour, now.minute) >= (5, 30)
    jobs = []
    if not weekly_only:
        if morning and not posted(db, f"custom:rashifal-{today.isoformat()}-all"):
            jobs.append("--date today")
        if today.day == 1 and morning and not posted(db, f"custom:rashifal-month-{today.strftime('%Y-%m')}"):
            jobs.append("--month this")
    # "--week next" = the coming Monday, or today on a Monday (rashifal.py)
    monday = today + timedelta(days=(7 - today.weekday()) % 7)
    if weekly_only:
        week_ok = True
    elif any_time:
        week_ok = False  # the laptop's daily task does not make the weekly one
    else:
        week_ok = (today.weekday() == 6 and now.hour >= 20) or (today.weekday() == 0 and morning)
    if week_ok and not posted(db, f"custom:rashifal-week-{monday.isoformat()}"):
        jobs.append("--week next")
    return jobs


if __name__ == "__main__":
    # Owner 2026-12-17: "rashifal band kar do" - rashifal stopped: nothing is due, so daily-rashifal.yml and the
    # gta6-youtube chain make and post nothing. Delete scripts/rashifal_off to start it again.
    if Path(__file__).with_name("rashifal_off").exists():
        sys.exit(0)
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        sys.exit(__doc__)
    for job in due(Path(args[0]), datetime.now(IST), "--any-time" in sys.argv, "--weekly" in sys.argv):
        print(job)
