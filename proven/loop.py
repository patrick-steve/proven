"""The red -> fix -> green loop. Writes live state to out/state.json for the board."""
from __future__ import annotations

import concurrent.futures as cf, difflib, json, shutil, subprocess, threading, time
from pathlib import Path

import core

OUT = core.ROOT / "out"
OUT.mkdir(exist_ok=True)
STATE_FILE = OUT / "state.json"
LOCK = threading.Lock()

STATE: dict = {}


def reset():
    global STATE
    STATE = {
        "phase": "idle", "round": 0, "verdict": None, "computers": 0, "writer": core.writer_label(),
        "nosana": {"id": core.NOSANA_ID, "model": core.NOSANA_MODEL},
        "key": {}, "key_source": None, "key_read": {}, "key_match": None, "frame": None,
        "skill": None, "diff": "", "log": [], "started": None,
        "tiles": {t["id"]: {"label": t["label"], "sub": t["sub"], "status": "idle", "msg": "", "months": {},
                            "ticks": {}, "chart": None, "secs": None} for t in core.TILES},
        "field": {"status": "waiting", "msg": "", "ticks": {}, "months": {}},
    }
    save()


def save():
    with LOCK:
        tmp = STATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(STATE))
        tmp.replace(STATE_FILE)


def log(msg: str):
    STATE["log"].append(f"{time.strftime('%H:%M:%S')}  {msg}")
    STATE["log"] = STATE["log"][-60:]
    save()


def tile(tid: str, **kw):
    STATE["tiles"][tid].update(kw)
    save()


def bump_computers():
    with LOCK:
        STATE["computers"] += 1
    save()


# ------------------------------------------------------------------ one tile
def first_error_line(out: str) -> str:
    lines = [l for l in out.strip().splitlines() if l.strip()]
    for l in reversed(lines):
        if "Error" in l or "error" in l:
            return l.strip()[:220]
    return (lines[-1] if lines else "no output")[:220]


def warnings_of(out: str) -> str:
    w = [l.strip() for l in out.splitlines() if "Warning" in l]
    return w[0][:200] if w else ""


def run_tile(t: dict, skill: dict, csv: bytes, key: dict) -> dict:
    tid = t["id"]
    tile(tid, status="running", msg="fresh Daytona computer…", months={}, ticks={}, chart=None)
    try:
        if tid == "smaller":
            tile(tid, msg=f"Nosana {core.NOSANA_MODEL} reading the instructions…")
            code = core.smaller_model_code(skill["SKILL.md"], "/tmp/run/sales.csv")
            run_skill = {"SKILL.md": skill["SKILL.md"], "scripts/run.py": code}
            tile(tid, msg="running the code it wrote…")
            r = core.run_in_sandbox({"id": "smaller", "snapshot": None}, run_skill, csv, on_created=bump_computers)
        else:
            r = core.run_in_sandbox(t, skill, csv, on_created=bump_computers)
    except Exception as e:  # infrastructure failure: show it, never fake it
        tile(tid, status="error", msg=f"infrastructure: {str(e)[:200]}")
        return {"tid": tid, "ok": False, "infra": True, "error": str(e)[:300], "months": {}}
    months = core.parse_months(r["output"])
    g = core.grade(months, key)
    if g["ok"]:
        status, msg = "green", f"every month matches · {r['secs']}s"
    elif months:
        status = "amber"
        msg = f"ran, wrong months: {g['n']} months, recording has {len(key)}" if g["n"] != len(key) else \
            "ran, wrong totals"
    else:
        status, msg = "red", first_error_line(r["output"])
    tile(tid, status=status, msg=msg, months=months, ticks=g["ticks"], chart=r["chart"], secs=r["secs"],
         warn=warnings_of(r["output"]) if status == "amber" else "")
    return {"tid": tid, "ok": g["ok"], "months": months, "exit": r["exit"], "output": r["output"],
            "shape": core.shape(months, key)}


SETUP = {"bare": "Python 3.12, no extra libraries", "newer": "Python 3.14, pandas 2.3",
         "older": "Python 3.11, pandas 1.5.3, numpy 1.26", "smaller": "a different model wrote its own code from SKILL.md (Python 3.14, pandas 2.3)"}


def feedback(results: list[dict], field: dict | None) -> str:
    """What the repairer sees: errors and shapes, NEVER totals."""
    parts = []
    for r in results:
        if r["ok"]:
            continue
        err = "" if r["months"] else "\nerror output (last lines):\n" + "\n".join(r.get("output", r.get("error", "")).strip().splitlines()[-12:])
        parts.append(f"### Computer: {r['tid']} ({SETUP.get(r['tid'], '')})\nexit code {r.get('exit')}\nshape: {r.get('shape', '')}{err}")
    if field and field.get("feedback"):
        parts.append(field["feedback"])
    return "\n\n".join(parts)


def scrub_totals(text: str, key: dict) -> str:
    for v in key.values():
        for s in {f"{v:.2f}", f"{v:,.2f}"}:
            text = text.replace(s, "<withheld>")
    return text


# ------------------------------------------------------------------ main loop
def run(video: Path | None, sales_csv: Path, use_cached_skill: bool = False):
    reset()
    STATE["started"] = time.time()
    STATE["phase"] = "writing"
    save()
    csv = sales_csv.read_bytes()

    # 1. answer key: read off the recording's last frame, cross-checked with the saved file (saved wins)
    saved = core.saved_answer_key()
    STATE["key"], STATE["key_source"] = saved, "saved file"
    if video and video.exists():
        try:
            import base64
            STATE["frame"] = base64.b64encode(core.video_frames(video, n=0, width=960)[-1]).decode()
            save()
            log(f"{core.writer_label()}: reading the totals off the last frame")
            read = core.read_answer_key(video)
            STATE["key_read"] = read
            STATE["key_match"] = read == saved
            if read == saved:
                STATE["key_source"] = "read off the recording"
            log(f"answer key read off the recording: {'matches my saved file' if read == saved else 'differs, using saved file'}")
        except Exception as e:
            log(f"answer-key read failed ({str(e)[:80]}), using saved file")
    save()
    key = STATE["key"]

    # 2. skill from the recording
    cache = OUT / "cached-skill"
    if use_cached_skill and (cache / "SKILL.md").exists():
        skill = {"SKILL.md": (cache / "SKILL.md").read_text(), "scripts/run.py": (cache / "scripts" / "run.py").read_text()}
        log("using the skill cached from an earlier live write")
    else:
        log(f"{core.writer_label()}: watching the recording, writing the skill")
        t = time.time()
        skill = core.write_skill(video)
        log(f"skill written in {time.time()-t:.0f}s")
        (cache / "scripts").mkdir(parents=True, exist_ok=True)
        (cache / "SKILL.md").write_text(skill["SKILL.md"])
        (cache / "scripts" / "run.py").write_text(skill["scripts/run.py"])
    STATE["skill"] = skill
    save()

    field = None
    for rnd in range(1, core.MAX_REPAIRS + 2):
        STATE["round"], STATE["phase"] = rnd, "running"
        log(f"round {rnd}: four fresh runs from scratch")
        lit = core.literal_totals(skill, key)
        with cf.ThreadPoolExecutor(4) as ex:
            results = list(ex.map(lambda t: run_tile(t, skill, csv, key), core.TILES))
        if lit:
            log(f"round {rnd} FAILS: the skill contains a typed-in total ({', '.join(lit)})")
        if all(r["ok"] for r in results) and not lit:
            STATE["phase"], STATE["verdict"] = "proven", "PROVEN"
            log(f"PROVEN in round {rnd}: every month matches my recording")
            final = OUT / "skill"
            shutil.rmtree(final, ignore_errors=True)
            (final / "scripts").mkdir(parents=True)
            (final / "SKILL.md").write_text(skill["SKILL.md"])
            (final / "scripts" / "run.py").write_text(skill["scripts/run.py"])
            save()
            on_proven()
            return
        if rnd > core.MAX_REPAIRS:
            break
        # 3. repair: errors + shapes, never totals
        STATE["phase"] = "repairing"
        fb = feedback(results, field)
        if lit:
            fb += "\n\n### Integrity check\nThe skill contains a result value typed in literally. Remove it; compute everything from the input file."
        head = "\n".join(csv.decode(errors="replace").splitlines()[:4])
        fb += f"\n\n### The input file every computer got (first lines)\n{head}"
        fb = scrub_totals(fb, key)
        shapes = [f"{r['tid']}: {r['shape']}" for r in results if not r["ok"]]
        log("fixer gets: " + " · ".join(shapes) + " · totals withheld")
        t = time.time()
        prompt = (core.PROMPT_REPAIR + "\n\n=== current SKILL.md ===\n" + skill["SKILL.md"] +
                  "\n\n=== current scripts/run.py ===\n" + skill["scripts/run.py"] + "\n\n" + fb)
        prompt = scrub_totals(prompt, key)  # the fixer never sees a total, not even one the skill copied
        new = core.chat_skill(prompt)
        log(f"{core.writer_label()} repaired the skill in {time.time()-t:.0f}s")
        STATE["diff"] = "".join(difflib.unified_diff(skill["scripts/run.py"].splitlines(True),
                                                     new["scripts/run.py"].splitlines(True), "before", "after", n=1))[-4000:]
        skill = new
        STATE["skill"] = skill
        save()
    STATE["phase"], STATE["verdict"] = "done", "NOT PROVEN"
    log(f"NOT PROVEN after {core.MAX_REPAIRS} repairs")
    save()


# ------------------------------------------------------------------ Alook
ALOOK = ["npx", "--yes", "@alook/daemon@0.1.104", "use"]


def on_proven():
    """Proven's bot posts the proof card to the team channel (Alook 'use message --send')."""
    from dotenv import dotenv_values
    env = dotenv_values(core.ROOT.parent / ".env")
    target, as_bot = env.get("ALOOK_CHANNEL"), env.get("ALOOK_PROVEN_HANDLE")
    code_file = core.ROOT.parent / ".alook-code"
    if not (target and as_bot and code_file.exists()):
        log("Alook not configured yet (ALOOK_CHANNEL / ALOOK_PROVEN_HANDLE / .alook-code)")
        return
    ticks = " ".join(f"{core.MONTH[k[5:]]} ✓" for k in sorted(STATE["key"]))
    body = (f"✅ PROVEN: skill \"{(STATE['skill']['SKILL.md'].split('name:')[1].splitlines()[0].strip() if 'name:' in STATE['skill']['SKILL.md'] else 'monthly-sales')}\"\n"
            f"Matched my recording on {STATE['computers']} fresh Daytona computers and an open Qwen on Nosana ({core.NOSANA_MODEL}), "
            f"round {STATE['round']}. {ticks}\n"
            f"Skill: /home/patrick/Documents/Daytona/proven/out/skill/\n"
            f"@Bob please run: cd /home/patrick/Documents/Daytona && .venv/bin/python proven/bob.py and reply with your field report.")[:1000]
    msg = OUT / "proof_card.txt"
    msg.write_text(body)
    r = subprocess.run(ALOOK + ["--access-code-file", str(code_file), "message", "--send", "--target", target,
                                "--as", as_bot, "--file", str(msg)], capture_output=True, text=True, timeout=90)
    ok = '"success"' in r.stdout
    log("Proven's agent posted the proof card to Alook" if ok else f"Alook post failed: {(r.stdout or r.stderr)[-200:]}")
    STATE["field"]["status"] = "posted" if ok else "post failed"
    save()
