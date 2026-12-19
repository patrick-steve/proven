"""Bob's field report: run the latest proven skill on a FRESH Daytona computer with Bob's own copy of the file.

Run by Bob's Alook agent:  .venv/bin/python proven/bob.py
Prints a short report (fits Alook's 1 KiB message limit) and saves it to proven/out/field_report.json
so the board can grade it.
"""
import json, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core  # noqa: E402

OUT = core.ROOT / "out"
SKILL_DIR = OUT / "skill"
BOB_CSV = core.DATA / "bob.csv"


def main() -> int:
    if not (SKILL_DIR / "SKILL.md").exists():
        print("Field report: no proven skill yet (proven/out/skill/ is empty). Waiting for Proven to post one.")
        return 1
    if not BOB_CSV.exists():
        print("Field report: Bob's file (proven/data/bob.csv) is missing on this laptop.")
        return 1
    skill = {"SKILL.md": (SKILL_DIR / "SKILL.md").read_text(),
             "scripts/run.py": (SKILL_DIR / "scripts" / "run.py").read_text()}
    tile = {"id": "bob", "snapshot": None}  # Daytona default image, fresh sandbox, deleted after
    t = time.time()
    r = core.run_in_sandbox(tile, skill, BOB_CSV.read_bytes())
    months = core.parse_months(r["output"])
    report = {"at": time.strftime("%H:%M:%S"), "exit": r["exit"], "months": months, "secs": round(time.time() - t, 1),
              "error": "" if months else r["output"][-400:]}
    OUT.mkdir(exist_ok=True)
    (OUT / "field_report.json").write_text(json.dumps(report, indent=1))

    lines = [f"Field report from Bob: ran the skill on a fresh Daytona computer with my copy of the file "
             f"(semicolons, decimal commas). Exit {r['exit']}, {r['secs']}s."]
    if months:
        lines += [f"{k},{v:.2f}" for k, v in sorted(months.items())]
    else:
        lines.append("No month lines. Last output: " + r["output"][-300:].replace("\n", " | "))
    text = "\n".join(lines)[:1000]
    print(text)
    post_report(text)
    return 0


def post_report(text: str):
    """Bob's field report also goes over Alook as data: posted as @Bob to #team (Alook 'use message --send')."""
    import os, subprocess
    from dotenv import dotenv_values
    env = dotenv_values(core.ROOT.parent / ".env")
    target, bob, code = env.get("ALOOK_CHANNEL"), env.get("ALOOK_BOB_HANDLE"), (env.get("ALOOK_ACCESS_CODE") or "").strip()
    if not (target and bob and code):
        return
    f = OUT / "bob_report.txt"
    f.write_text("Field report (structured): " + text)
    r = subprocess.run(["npx", "--yes", "@alook/daemon@0.1.104", "use", "message", "--send", "--target", target, "--as", bob,
                        "--file", str(f)], capture_output=True, text=True, timeout=90,
                       env={**os.environ, "ALOOK_ACCESS_CODE": code})
    rep = OUT / "field_report.json"
    if rep.exists():
        d = json.loads(rep.read_text()); d["alook_posted"] = '"success"' in r.stdout
        rep.write_text(json.dumps(d, indent=1))


if __name__ == "__main__":
    sys.exit(main())
