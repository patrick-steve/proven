"""The red -> fix -> green loop. Writes live state to out/state.json for the board."""
from __future__ import annotations

import concurrent.futures as cf, difflib, json, re, shutil, subprocess, threading, time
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
        "alook": [],  # what went over Alook #team, shown on the board
    }
    save()


LOCK = threading.RLock()


def save():
    with LOCK:
        tmp = STATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(STATE))
        tmp.replace(STATE_FILE)


def log(msg: str):
  with LOCK:
    STATE["log"].append(f"{time.strftime('%H:%M:%S')}  {msg}")
    STATE["log"] = STATE["log"][-60:]
    save()


def tile(tid: str, **kw):
    with LOCK:
        STATE["tiles"][tid].update(kw)
        save()


def bump_computers():
    with LOCK:
        STATE["computers"] += 1
    save()


# ------------------------------------------------------------------ one tile
def first_error_line(out: str) -> str:
    lines = [l for l in out.strip().splitlines() if l.strip()]
    if not lines:
        return "ran, printed nothing (no month lines)"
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
            head = "\n".join(sample_rows(csv))
            code = core.smaller_model_code(skill["SKILL.md"], "/tmp/run/sales.csv", head)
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
    if r.get("env"):
        STATE["tiles"][tid]["checked"] = r["env"]
    tile(tid, status=status, msg=msg, months=months, ticks=g["ticks"], chart=r["chart"], secs=r["secs"],
         warn=warnings_of(r["output"]) if status == "amber" else "")
    return {"tid": tid, "ok": g["ok"], "months": months, "exit": r["exit"], "output": r["output"],
            "shape": core.shape(months, key)}


def sample_rows(data: bytes) -> list[str]:
    """Header, first rows and evenly spaced later rows: what an agent sees when it skims the file (no totals)."""
    lines = data.decode(errors="replace").splitlines()
    rest = lines[4:]
    later = [rest[i] for i in range(len(rest) // 3, len(rest), max(1, len(rest) // 3))][:3] if rest else []
    return lines[:4] + later


SETUP = {"bare": "Python 3.12, no extra libraries", "newer": "Python 3.14, pandas 2.3",
         "older": "Python 3.11, pandas 1.5.3, numpy 1.26", "smaller": "a different model read ONLY SKILL.md (not your script) and wrote its own code, so SKILL.md itself must say exactly how to read the file and its dates (Python 3.14, pandas 2.3)"}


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
    for p in core.total_patterns(key):
        text = re.sub(p, "<withheld>", text)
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
    pinned = core.DATA / "pinned-skill"  # a skill written live from this recording earlier today, kept for the stage
    if use_cached_skill and (pinned / "SKILL.md").exists():
        skill = {"SKILL.md": (pinned / "SKILL.md").read_text(), "scripts/run.py": (pinned / "scripts" / "run.py").read_text()}
        log("using the skill Qwen wrote from this recording earlier today (pinned), not a new write")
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

    bob_csv = core.DATA / "bob.csv"
    field = None          # Bob's failed field report, fed to the fixer (no totals)
    bob_active = False    # once Bob's file failed, it is rerun every round on a fresh computer
    rnd, limit = 0, core.MAX_REPAIRS + 1
    best = None           # (score, round, skill, results, bob_res): never go backwards
    regress_note = ""
    while rnd < limit:
        rnd += 1
        STATE["round"], STATE["phase"], STATE["verdict"] = rnd, "running", None
        log(f"round {rnd}: {'five' if bob_active else 'four'} fresh runs from scratch")
        lit = core.literal_totals(skill, key)
        with cf.ThreadPoolExecutor(5) as ex:
            futs = [ex.submit(run_tile, t, skill, csv, key) for t in core.TILES]
            bob_fut = ex.submit(run_bob, skill, bob_csv.read_bytes(), key) if bob_active else None
            results = [f.result() for f in futs]
            bob_res = bob_fut.result() if bob_fut else None
        if lit:
            log(f"round {rnd} FAILS: the skill contains a typed-in total ({', '.join(lit)})")
        all_ok = all(r["ok"] for r in results) and not lit and (bob_res is None or bob_res["ok"])
        if all_ok:
            STATE["phase"], STATE["verdict"] = "proven", "PROVEN"
            log(f"PROVEN in round {rnd}: every month matches my recording" + (", including Bob's file" if bob_res else ""))
            final = OUT / "skill"
            shutil.rmtree(final, ignore_errors=True)
            (final / "scripts").mkdir(parents=True)
            (final / "SKILL.md").write_text(skill["SKILL.md"])
            (final / "scripts" / "run.py").write_text(skill["scripts/run.py"])
            save()
            if bob_active:
                alook_post(f"✅ PROVEN again, including Bob's file (semicolons, decimal commas), round {rnd}. "
                           f"{STATE['computers']} fresh Daytona computers used. Updated skill: proven/out/skill/ "
                           f"(repair log in SKILL.md). Thanks for the field report.")
                return
            on_proven()
            rep = wait_field_report()
            if rep is None or core.grade(rep.get("months", {}), key)["ok"]:
                return
            # Bob's file failed: back into the loop with his report (never the totals)
            g = core.grade(rep.get("months", {}), key)
            bhead = "\n".join(bob_csv.read_text(errors="replace").splitlines()[:4])
            field = {"feedback": f"### Field report from a teammate's computer (his own copy of the file)\n"
                                 f"shape: {core.shape(rep.get('months', {}), key)}\nerror output: {rep.get('error', '')}\n"
                                 f"his file (first lines):\n{bhead}"}
            log("Bob's field report is red: " + (rep.get("error") or core.shape(rep.get("months", {}), key))[:120])
            bob_active = True
            limit = rnd + 3  # up to 3 more rounds for the field report
            results = [{"tid": t["id"], "ok": True} for t in core.TILES]
            lit = []
        elif rnd >= limit:
            break
        # never go backwards: if this repair made more tiles fail, revert to the best skill so far
        score = sum(r["ok"] for r in results) + (1 if bob_res and bob_res["ok"] else 0) - (1 if lit else 0)
        if best is None or score >= best[0]:
            best = (score, rnd, skill, results, bob_res)
            regress_note = ""
        else:
            broke = [r["tid"] for r in results if not r["ok"] and any(b["tid"] == r["tid"] and b["ok"] for b in best[3])]
            log(f"round {rnd} went backwards ({', '.join(broke) or 'more failures'}): reverting to round {best[1]}'s skill")
            regress_note = ("\n\n### Your previous fix was rejected\nIt broke computers that already matched (" + ", ".join(broke) +
                            "). Its errors: " + " | ".join(first_error_line(r.get("output", "")) for r in results if not r["ok"])[:600] +
                            "\nStart again from the skill below and make a different, smaller change.")
            skill, results, bob_res = best[2], best[3], best[4]
            STATE["skill"] = skill
            lit = core.literal_totals(skill, key)
        # 3. repair: errors + shapes, never totals
        STATE["phase"], STATE["verdict"] = "repairing", None
        fb = feedback(results + ([bob_res] if bob_res and not bob_res["ok"] else []), field)
        if lit:
            fb += "\n\n### Integrity check\nThe skill contains a result value typed in literally. Remove it; compute everything from the input file."
        fb += "\n\n### The input file the test computers got (header, first rows, and a few later rows)\n" + "\n".join(sample_rows(csv))
        if bob_active:
            fb += "\nThe skill must work on BOTH files: detect the separator and the decimal mark."
        fb += regress_note
        fb = scrub_totals(fb, key)
        shapes = [f"{r['tid']}: {r['shape']}" for r in results if not r["ok"] and r.get("shape")]
        if bob_active:
            shapes.append("bob: " + (bob_res["shape"] if bob_res else "field report failed (" + (field or {}).get("feedback", "").split("error output: ")[-1][:80].replace("\n", " ") + ")"))
        log("fixer gets: " + " · ".join(shapes) + " · totals withheld")
        t = time.time()
        prompt = (core.PROMPT_REPAIR + "\n\n=== current SKILL.md ===\n" + skill["SKILL.md"] +
                  "\n\n=== current scripts/run.py ===\n" + skill["scripts/run.py"] + "\n\n" + fb)
        prompt = scrub_totals(prompt, key)  # the fixer never sees a total, not even one the skill copied
        try:
            new = core.chat_skill(prompt)
        except Exception as e:
            log(f"repair unusable ({str(e)[:80]}), keeping the skill and rerunning")
            new = skill
        log(f"{core.writer_label()} repaired the skill in {time.time()-t:.0f}s")
        STATE["diff"] = "".join(difflib.unified_diff(skill["scripts/run.py"].splitlines(True),
                                                     new["scripts/run.py"].splitlines(True), "before", "after", n=1))[-4000:]
        skill = new
        STATE["skill"] = skill
        save()
    STATE["phase"], STATE["verdict"] = "done", "NOT PROVEN"
    log(f"NOT PROVEN after round {rnd}")
    save()
    if bob_active:
        alook_post(f"⚠️ RETRACTED: the skill I posted is NOT PROVEN for Bob's file after round {rnd}. "
                   f"Don't use it on semicolon files yet.")


FIELD_WAIT = 25


def wait_field_report():
    """Wait for Bob's agent (via Alook) to run bob.py. If Alook isn't configured, run Bob's file ourselves, labelled."""
    f = OUT / "field_report.json"
    if STATE["field"].get("status") != "posted":
        log("Alook not configured: running Bob's file on a fresh Daytona computer directly (labelled)")
        STATE["field"]["via"] = "run by Proven (Alook not configured)"
        import bob
        bob.main()
    else:
        log("waiting for Bob's field report via Alook…")
        t = time.time()
        while not f.exists() and time.time() - t < FIELD_WAIT:
            time.sleep(2)
        if not f.exists():
            log("Bob's agent is slow: Proven runs Bob's file on a fresh Daytona computer itself (labelled)")
            STATE["field"]["via"] = "run by Proven (Bob's agent slow)"
            import bob
            bob.main()
    if not f.exists():
        log("no field report arrived")
        return None
    rep = json.loads(f.read_text())
    bump_computers()  # Bob's run is a fresh Daytona computer too
    months = rep.get("months") or {}
    txt = ("ran it on a fresh Daytona computer with my file (semicolons, decimal commas): " +
           (", ".join(f"{k} {v:,.2f}" for k, v in sorted(months.items())) if months else "it broke: " + ((rep.get("error") or "").strip()[-120:] or core.shape(months, STATE["key"]))))
    with LOCK:
        STATE.setdefault("alook", []).append({"at": rep.get("at", ""), "who": "Bob", "text": txt})
    save()
    return rep


def run_bob(skill: dict, bob_bytes: bytes, key: dict) -> dict:
    """Rerun Bob's own file on a fresh computer inside the round."""
    try:
        r = core.run_in_sandbox({"id": "bob", "snapshot": None}, skill, bob_bytes, on_created=bump_computers)
    except Exception as e:
        return {"tid": "bob", "ok": False, "months": {}, "output": str(e), "shape": "infrastructure error"}
    months = core.parse_months(r["output"])
    rep = {"at": time.strftime("%H:%M:%S"), "exit": r["exit"], "months": months, "secs": r["secs"],
           "error": "" if months else r["output"][-400:], "rerun": True}
    (OUT / "field_report.json").write_text(json.dumps(rep, indent=1))
    g = core.grade(months, key)
    return {"tid": "bob", "ok": g["ok"], "months": months, "exit": r["exit"], "output": r["output"],
            "shape": core.shape(months, key)}


SETUP["bob"] = "Bob's computer: his own copy of the file, saved with semicolons and decimal commas"


# ------------------------------------------------------------------ Alook
ALOOK = ["npx", "--yes", "@alook/daemon@0.1.104", "use"]


def on_proven():
    """Proven's bot posts the proof card to the team channel (Alook 'use message --send')."""
    from dotenv import dotenv_values
    env = dotenv_values(core.ROOT.parent / ".env")
    target, as_bot = env.get("ALOOK_CHANNEL"), env.get("ALOOK_PROVEN_HANDLE")
    code_file = core.ROOT.parent / ".alook-code"
    code = (env.get("ALOOK_ACCESS_CODE") or "").strip()
    if not (target and as_bot and (code or code_file.exists())):
        log("Alook not configured yet (ALOOK_CHANNEL / ALOOK_PROVEN_HANDLE / ALOOK_ACCESS_CODE)")
        return
    ticks = " ".join(f"{core.MONTH[k[5:]]} ✓" for k in sorted(STATE["key"]))
    body = (f"✅ PROVEN: skill \"{(STATE['skill']['SKILL.md'].split('name:')[1].splitlines()[0].strip() if 'name:' in STATE['skill']['SKILL.md'] else 'monthly-sales')}\"\n"
            f"Matched my recording on {STATE['computers']} fresh Daytona computers and an open Qwen on Nosana ({core.NOSANA_MODEL}), "
            f"round {STATE['round']}. {ticks}\n"
            f"Skill: proven/out/skill/ (repo: github.com/patrick-steve/proven)\n"
            f"{env.get('ALOOK_BOB_HANDLE') or '@Bob'} please run: .venv/bin/python proven/bob.py from the repo folder and reply with your field report.")[:1000]
    ok = alook_post(body, card=True)
    STATE["field"]["status"] = "posted" if ok else "post failed"
    save()


def alook_post(body: str, card: bool = False) -> bool:
    """Post as Proven's bot to the team channel (Alook 'use message --send'). Returns True on success."""
    from dotenv import dotenv_values
    env = dotenv_values(core.ROOT.parent / ".env")
    target, as_bot = env.get("ALOOK_CHANNEL"), env.get("ALOOK_PROVEN_HANDLE")
    code_file = core.ROOT.parent / ".alook-code"
    code = (env.get("ALOOK_ACCESS_CODE") or "").strip()
    if not (target and as_bot and (code or code_file.exists())):
        log("Alook not configured, post skipped")
        return False
    msg = OUT / ("proof_card.txt" if card else "alook_update.txt")
    msg.write_text(body[:1000])
    auth = [] if code else ["--access-code-file", str(code_file)]
    r = subprocess.run(ALOOK + auth + ["message", "--send", "--target", target, "--as", as_bot, "--file", str(msg)],
                       capture_output=True, text=True, timeout=90,
                       env={**__import__("os").environ, **({"ALOOK_ACCESS_CODE": code} if code else {})})
    ok = '"success"' in r.stdout
    if ok:
        with LOCK:
            STATE.setdefault("alook", []).append({"at": time.strftime("%H:%M:%S"), "who": "Proven", "text": body[:400]})
    log(("Proven's agent posted to Alook: " + body[:60]) if ok else f"Alook post failed: {(r.stdout or r.stderr)[-200:]}")
    return ok
