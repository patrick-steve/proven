"""Save the last run as public evidence in examples/<timestamp>/ (log, verdict, skills, diff, tiles; no images).

    .venv/bin/python proven/export_run.py
"""
import json, shutil, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out"
s = json.loads((OUT / "state.json").read_text())
stamp = time.strftime("%Y-%m-%d_%H%M", time.localtime(s.get("started") or time.time()))
dst = ROOT.parent / "examples" / f"run_{stamp}_{(s.get('verdict') or 'unfinished').replace(' ', '-').lower()}"
dst.mkdir(parents=True, exist_ok=True)

summary = {
    "verdict": s.get("verdict"), "rounds": s.get("round"), "fresh_daytona_computers": s.get("computers"),
    "writer": s.get("writer"), "nosana": s.get("nosana"), "answer_key": s.get("key"),
    "answer_key_source": s.get("key_source"), "answer_key_read_off_last_frame": s.get("key_read"),
    "tiles": {k: {kk: v for kk, v in t.items() if kk != "chart"} for k, t in s["tiles"].items()},
    "field_report": s.get("field"),
}
(dst / "summary.json").write_text(json.dumps(summary, indent=1))
(dst / "log.txt").write_text("\n".join(s.get("log", [])) + "\n")
(dst / "last_repair.diff").write_text(s.get("diff", ""))
for name, src in [("first_skill_from_recording", OUT / "cached-skill"), ("final_skill", OUT / "skill")]:
    if (src / "SKILL.md").exists():
        shutil.copytree(src, dst / name, dirs_exist_ok=True)
if (OUT / "field_report.json").exists():
    shutil.copy(OUT / "field_report.json", dst / "field_report.json")
if (OUT / "proof_card.txt").exists():
    shutil.copy(OUT / "proof_card.txt", dst / "alook_proof_card.txt")
print(dst)
