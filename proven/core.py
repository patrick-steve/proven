"""Proven core: models, Daytona sandboxes, grading, and the red -> fix -> green loop."""
from __future__ import annotations

import base64, concurrent.futures as cf, json, os, re, subprocess, tempfile, time, uuid
from pathlib import Path

from dotenv import dotenv_values
from openai import OpenAI

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
ENV = {**dotenv_values(ROOT.parent / ".env"), **{k: v for k, v in os.environ.items() if k.startswith(("DAYTONA", "NOSANA", "DASHSCOPE", "QWEN"))}}
os.environ.pop("DAYTONA_API_URL", None)
if ENV.get("DAYTONA_API_KEY"):
    os.environ["DAYTONA_API_KEY"] = ENV["DAYTONA_API_KEY"]

MAX_REPAIRS = 5

# ---------------------------------------------------------------- models
def _nosana_base() -> str:
    ep = (ENV.get("NOSANA_ENDPOINT") or "").strip().rstrip("/")
    return ep if ep.endswith("/v1") else ep + "/v1"

NOSANA_MODEL = (ENV.get("NOSANA_MODEL") or "qwen3.8:27b").strip()
NOSANA_ID = (ENV.get("NOSANA_DEPLOYMENT_ID") or re.sub(r"^https?://([^.]+)\..*$", r"\1", _nosana_base())).strip()
nosana = OpenAI(base_url=_nosana_base(), api_key="nosana", timeout=90, max_retries=0)

import qwen_cloud  # Qwen Cloud (DashScope): production path, on automatically when DASHSCOPE_API_KEY is set

qwen = qwen_cloud.client(ENV)
QWEN_VIDEO_MODEL = ENV.get("QWEN_VIDEO_MODEL") or qwen_cloud.VIDEO_MODEL
QWEN_TEXT_MODEL = ENV.get("QWEN_TEXT_MODEL") or qwen_cloud.TEXT_MODEL


def writer_label() -> str:
    """Who writes and repairs the skill. Qwen Cloud if a key exists, else Qwen on Nosana. Never hidden."""
    return f"Qwen Cloud · {QWEN_TEXT_MODEL}" if qwen else f"Qwen on Nosana · {NOSANA_MODEL}"


def chat(messages, *, max_tokens=3000, use_nosana=False, temperature=None) -> str:
    if qwen and not use_nosana:
        return qwen_cloud.chat(qwen, messages, max_tokens=max_tokens, model=QWEN_TEXT_MODEL)
    else:
        extra = {} if temperature is None else {"temperature": temperature}
        r = nosana.chat.completions.create(model=NOSANA_MODEL, messages=messages, max_tokens=max_tokens,
                                           reasoning_effort="none", **extra)
    return r.choices[0].message.content or ""


# ---------------------------------------------------------------- video
def video_frames(video: Path, n: int = 12, width: int = 1280) -> list[bytes]:
    """Evenly spaced frames from the recording, plus the very last frame (appended last)."""
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                               capture_output=True, text=True, check=True).stdout.strip())
    out = []
    with tempfile.TemporaryDirectory() as td:
        times = [dur * i / n for i in range(n)] + [max(dur - 0.15, 0)]
        for i, t in enumerate(times):
            p = Path(td) / f"f{i:02d}.jpg"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1",
                            "-vf", f"scale={width}:-2", "-q:v", "4", str(p)], check=True)
            out.append(p.read_bytes())
    return out


def _img(b: bytes) -> dict:
    return {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(b).decode()}}


PROMPT_WRITE = """You are watching a screen recording of a person doing a task on their computer once{frames_note}. Write an Agent Skill that lets an AI agent do the same task on another computer. Output two files: `SKILL.md` and `scripts/run.py`.
SKILL.md: YAML frontmatter with `name` (lowercase, hyphens, matches the folder) and `description` (what it does, when to use it). Sections: `## Inputs`, `## Steps` (numbered, at most 6, each one concrete action), `## Done when` (checks a script can verify). The steps tell the agent to run `scripts/run.py`.
scripts/run.py: does the whole task with Python, then prints one line per month as `YYYY-MM,total`.
Write down exactly what you see: file names and paths, column names, choices, values typed. Do not invent steps you did not see.
Format your answer exactly as:
=== SKILL.md ===
<contents>
=== scripts/run.py ===
<contents>"""

PROMPT_KEY = 'This is the last frame of a screen recording. Read the monthly totals shown. Reply with JSON only: {"YYYY-MM": number, ...}. No other text.'

PROMPT_REPAIR = """A skill was run on fresh computers and failed. You get the skill (SKILL.md and scripts/run.py), and for each computer: its setup, the error output, and the shape of the result, e.g. "expected 3 months (Sep, Oct, Nov), got 11". You do not get the correct totals.
Rewrite the skill so it works on every computer listed. Change as little as possible. Keep scripts/run.py short (under 80 lines) and complete. Before changing anything, go through this checklist of common portability bugs (general, not specific to this task):
- Paths: hard-coded home folders or Desktop paths; the input path is the first command-line argument.
- Libraries: imports that a bare computer may not have; prefer the Python standard library.
- Library versions: behaviour that changed between versions (date parsing, deprecated arguments).
- Locale and formats: date order (look at the values: a first number above 12 can only be a day), separators, decimal marks, encodings.
- Silent wrong answers: if a computer got more or fewer groups than expected, the data is being read differently, not just crashing.
Never hard-code a format the data can tell you: detect it from the values, or make it an input that defaults to the recorder's. Never type a result value into the skill. The input file path is passed as the first command-line argument. SKILL.md steps are short imperative sentences (no reasoning, no notes to yourself). SKILL.md's `## Inputs` must state the file's date order (e.g. day/month/year) and separator explicitly, so another agent reading only SKILL.md gets it right. Add one line per change to a `## Repair log` section in SKILL.md: which computer, what failed, what you changed. Output both files and nothing else: no analysis.
Format your answer exactly as:
=== SKILL.md ===
<contents>
=== scripts/run.py ===
<contents>"""

PROMPT_READER = """You are an agent on a fresh Linux computer. Here is a skill's SKILL.md (its script is not included). Write one Python script that does what the skill says with the input file at `{path}`, and prints one line per month as `YYYY-MM,total`. Use only the Python standard library. Output only the script.

You looked at the input file first; its first lines are:
{head}

{skill}"""


def _strip_fence(s: str) -> str:
    s = s.strip()
    m = re.match(r"^```[a-zA-Z]*\n(.*?)\n?```\s*$", s, re.S)
    return m.group(1) if m else s


def parse_skill(text: str) -> dict:
    files = {}
    parts = re.split(r"^[ \t#*=]*(SKILL\.md|scripts/run\.py)[ \t*=]*$", text, flags=re.M)
    if len(parts) >= 5:
        files = {parts[i]: _strip_fence(parts[i + 1]) for i in range(1, len(parts) - 1, 2)}
    if "SKILL.md" not in files or "scripts/run.py" not in files:
        # fallback: first non-python fenced block = SKILL.md, first python block = run.py
        blocks = re.findall(r"```([a-zA-Z]*)\n(.*?)```", text, re.S)
        py = [b for lang, b in blocks if lang.lower() in ("python", "py")]
        md = [b for lang, b in blocks if lang.lower() in ("markdown", "md", "") and "##" in b]
        if py and md:
            files = {"SKILL.md": md[0].strip(), "scripts/run.py": py[0].strip()}
    if "SKILL.md" not in files or "scripts/run.py" not in files:
        raise ValueError("model did not return both files:\n" + text[:500])
    # unwrap a frontmatter that was put in a ```yaml fence
    files["SKILL.md"] = re.sub(r"^```ya?ml\n(.*?)\n```", r"---\n\1\n---", files["SKILL.md"].strip(), count=1, flags=re.S)
    if not files["SKILL.md"].lstrip().startswith("---"):
        md = files["SKILL.md"].strip()
        m = re.match(r"^(name:.*?\ndescription:.*?)(\n(?:---\n)?|\n\n)", md, re.S)
        files["SKILL.md"] = f"---\n{m.group(1).strip()}\n---\n" + md[m.end():] if m else md
    return files


def total_patterns(key: dict) -> list[str]:
    """Every way a total could be written: 1276.87, 1,276.87, 1276.870, 2260.4, 226040 (cents), 1_276.87."""
    pats = []
    for v in key.values():
        whole, cents = f"{v:.2f}".split(".")
        ints = {whole, f"{int(whole):,}", f"{int(whole):_}"}
        frac = cents.rstrip("0") or "0"
        for w in ints:
            pats.append(r"(?<![\d.])" + re.escape(w) + r"\." + re.escape(frac) + r"0*(?!\d)")
        pats.append(r"(?<![\d.])" + str(int(round(v * 100))) + r"(?![\d.])")
    return pats


def chat_skill(prompt_content, max_tokens=8000, use_nosana=False) -> dict:
    """Ask for both files. Retry (no sandbox spent) if the answer can't be parsed or the script doesn't compile."""
    msgs = [{"role": "user", "content": prompt_content}]
    last_err = ""
    for attempt in range(3):
        text = chat(msgs, max_tokens=max_tokens, use_nosana=use_nosana)
        try:
            files = parse_skill(text)
            compile(files["scripts/run.py"], "run.py", "exec")
            return files
        except SyntaxError as e:
            last_err = f"scripts/run.py does not compile: {e.msg} at line {e.lineno}. It may have been cut off. Keep it short (under 80 lines), no long docstrings."
        except ValueError:
            last_err = "I could not find both files."
        msgs = [{"role": "user", "content": prompt_content},
                {"role": "user", "content": last_err + " Output ONLY the two complete files now, no analysis, exactly as:\n=== SKILL.md ===\n<contents>\n=== scripts/run.py ===\n<contents>"}]
    raise ValueError(last_err)


def write_skill(video: Path) -> dict:
    if qwen:  # Qwen Cloud: the whole recording as native video input
        return parse_skill(qwen_cloud.write_skill_from_video(qwen, video, PROMPT_WRITE.format(frames_note=""), QWEN_VIDEO_MODEL))
    else:  # Qwen 3.8 vision on Nosana: 12 frames sampled from the recording + the last frame
        frames = video_frames(video)
        note = f" (you get {len(frames)} frames in order, the last one is the final screen)"
        content = [{"type": "text", "text": PROMPT_WRITE.format(frames_note=note)}] + [_img(f) for f in frames]
        return chat_skill(content, use_nosana=True)


def read_answer_key(video: Path) -> dict[str, float]:
    last = video_frames(video, n=0)[-1]
    if qwen:
        text = qwen_cloud.read_answer_key(qwen, last, PROMPT_KEY, QWEN_VIDEO_MODEL)
    else:
        text = chat([{"role": "user", "content": [{"type": "text", "text": PROMPT_KEY}, _img(last)]}], max_tokens=300,
                    use_nosana=True)
    m = re.search(r"\{.*\}", text, re.S)
    raw = json.loads(m.group(0)) if m else {}
    return {k: round(float(str(v).replace(",", "")), 2) for k, v in raw.items()}


def saved_answer_key() -> dict[str, float]:
    out = {}
    for line in (DATA / "expected_monthly_totals.csv").read_text().splitlines():
        cells = [c.strip() for c in line.split(",")]
        if len(cells) >= 2 and re.match(r"^\d{4}-\d{2}$", cells[0]):
            out[cells[0]] = round(float(cells[1]), 2)
    return out


# ---------------------------------------------------------------- grading
MONTH = {f"{i:02d}": n for i, n in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}


def parse_months(stdout: str) -> dict[str, float]:
    out = {}
    for line in stdout.splitlines():
        m = re.match(r"^\s*(\d{4}-\d{2})\s*[,;\t]\s*(-?[\d.,]+)\s*$", line)
        if m:
            try:
                out[m.group(1)] = round(float(m.group(2).replace(",", "")), 2)
            except ValueError:
                pass
    return out


def grade(months: dict[str, float], key: dict[str, float]) -> dict:
    ticks = {k: (k in months and abs(months[k] - v) < 0.005) for k, v in key.items()}
    extra = sorted(set(months) - set(key))
    ok = bool(months) and all(ticks.values()) and not extra
    return {"ok": ok, "ticks": ticks, "extra": extra, "n": len(months)}


def shape(months: dict[str, float], key: dict[str, float]) -> str:
    """What the repairer is allowed to know: counts and month names, never totals."""
    exp = ", ".join(MONTH[k[5:]] for k in sorted(key))
    if not months:
        return f"expected {len(key)} months ({exp}), got no month lines"
    g = grade(months, key)
    got = ", ".join(f"{MONTH.get(k[5:], k[5:])} {k[:4]}" for k in sorted(months))
    bits = [f"expected {len(key)} months ({exp}), got {len(months)}" + (f": {got}" if len(months) != len(key) else "")]
    wrong = [MONTH[k[5:]] for k, ok in g["ticks"].items() if not ok and k in months]
    if wrong and len(months) == len(key):
        bits.append("these months have the wrong total: " + ", ".join(wrong))
    return "; ".join(bits)


def literal_totals(skill: dict, key: dict[str, float]) -> list[str]:
    """A round fails if any answer-key total is typed into the skill, in any common spelling."""
    blob = skill["SKILL.md"] + "\n" + skill["scripts/run.py"]
    return sorted({m.group(0) for p in total_patterns(key) for m in re.finditer(p, blob)})


# ---------------------------------------------------------------- Daytona
TILES = [
    {"id": "bare", "label": "BARE", "sub": "Python only", "snapshot": "proven-bare-py312"},
    {"id": "newer", "label": "NEWER", "sub": "pandas 2", "snapshot": None},
    {"id": "older", "label": "OLDER", "sub": "pandas 1.5", "snapshot": "proven-older-py311-pd153"},
    {"id": "smaller", "label": "SECOND READER", "sub": f"reads only SKILL.md · open Qwen on Nosana · {NOSANA_MODEL}", "snapshot": None},
]

_daytona = None


def daytona():
    global _daytona
    if _daytona is None:
        from daytona import Daytona
        _daytona = Daytona().v0
    return _daytona


def new_sandbox(snapshot: str | None, tag: str):
    from daytona.v0 import CreateSandboxFromSnapshotParams
    p = CreateSandboxFromSnapshotParams(name=f"proven-{tag}-{uuid.uuid4().hex[:8]}", snapshot=snapshot,
                                        auto_stop_interval=15, labels={"app": "proven"})
    return daytona().create(p, timeout=120)


WORK = "/tmp/run"


def run_in_sandbox(tile: dict, skill: dict, input_csv: bytes, on_created=None) -> dict:
    """Fresh sandbox -> upload skill + input -> run script exactly as written -> collect result -> delete."""
    t0 = time.time()
    sb = new_sandbox(tile["snapshot"], tile["id"])
    if on_created:
        on_created()
    try:
        sb.process.exec(f"mkdir -p {WORK}/skill/scripts")
        sb.fs.upload_file(skill["SKILL.md"].encode(), f"{WORK}/skill/SKILL.md")
        sb.fs.upload_file(skill["scripts/run.py"].encode(), f"{WORK}/skill/scripts/run.py")
        sb.fs.upload_file(input_csv, f"{WORK}/sales.csv")
        v = sb.process.exec("python3 -c \"import sys;p='none'\ntry:\n import pandas;p=pandas.__version__\nexcept Exception: pass\nprint('Python',sys.version.split()[0],'· pandas',p)\"")
        env_line = (v.result or "").strip().splitlines()[-1] if (v.result or "").strip() else ""
        r = sb.process.exec(f"cd {WORK} && python3 skill/scripts/run.py {WORK}/sales.csv 2>&1; echo \"__EXIT__$?\"",
                            timeout=120)
        out = r.result or ""
        m = re.search(r"__EXIT__(\d+)\s*$", out)
        code = int(m.group(1)) if m else r.exit_code
        out = re.sub(r"__EXIT__\d+\s*$", "", out).rstrip()
        chart = None
        f = sb.process.exec(f"find {WORK} $HOME -maxdepth 3 -name '*.png' -newer {WORK}/sales.csv 2>/dev/null | head -1")
        if (f.result or "").strip():
            try:
                chart = base64.b64encode(sb.fs.download_file(f.result.strip().splitlines()[0])).decode()
            except Exception:
                chart = None
        return {"exit": code, "output": out, "chart": chart, "secs": round(time.time() - t0, 1), "env": env_line}
    finally:
        try:
            sb.delete()
        except Exception:
            pass


def smaller_model_code(skill_md: str, path: str, head: str = "") -> str:
    text = chat([{"role": "user", "content": PROMPT_READER.format(path=path, skill=skill_md, head=head)}], max_tokens=3000,
                use_nosana=True, temperature=0)
    return _strip_fence(re.sub(r"^.*?(```)", r"\1", text, count=1, flags=re.S) if "```" in text else text)


def cleanup_all():
    """Delete every sandbox Proven made (label app=proven)."""
    d = daytona()
    n = 0
    for sb in d.list(labels={"app": "proven"}).items if hasattr(d.list(labels={"app": "proven"}), "items") else d.list(labels={"app": "proven"}):
        try:
            sb.delete(); n += 1
        except Exception:
            pass
    return n
