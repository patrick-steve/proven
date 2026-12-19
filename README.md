# Proven

**Works on my machine. Fixed for yours.**

Record a task once. Proven turns the recording into an AI agent skill, then runs it on fresh computers and fixes it until every machine gets the answer you got.

## Why

At NUS, how-to-do-a-task knowledge still travels as text files and step-by-step instructions: how to make the monthly report, how to clean a dataset, how to submit a lab result. Someone writes the steps once, and every student re-does them by hand, on a different laptop, with different software.

Proven replaces the instruction sheet with a **recording**: do the task once on your screen, and Proven turns it into an **Agent Skill** (`SKILL.md` + a script) that a student's AI agent can run. Before it's sent out, Proven proves it on computers that aren't yours, because a skill that works on the author's laptop can fail elsewhere, or worse, **run fine and give the wrong answer**.

- A study this August read 138,000 public skills: skills made by AI were almost 3 times as likely to depend on the author's own computer. The study only read them; it never ran one.
- In 2016, about 1 in 5 genomics papers with Excel gene lists had gene names silently turned into dates by the software. Nothing crashed. The data was just wrong.

Other tools check whether a skill runs on another machine. **Proven checks whether it gets your answer.**

## How it works

1. **Watch the recording.** A Qwen vision model watches frames of the screen recording and writes `SKILL.md` + `scripts/run.py`.
2. **Answer key from the last frame.** The same model reads the totals shown at the end of the recording. It's cross-checked against the saved file (the saved file wins if they differ).
3. **Run on fresh computers.** Every round, every tile is a brand-new Daytona sandbox, created in parallel and deleted afterwards:
   - **BARE**: Python 3.12, no libraries
   - **NEWER**: Python 3.14, pandas 2.3
   - **OLDER**: Python 3.11, pandas 1.5.3, numpy 1.26
   - **SMALLER MODEL**: an open Qwen model on Nosana reads only `SKILL.md` and writes its own code, a second, independent reader
4. **Grade every month** against the recording's answer key, to the cent. A skill that types a total in literally fails the round.
5. **Repair without seeing the answer.** The fixer gets error text, which months came out, and the input file's first lines, **never the totals**, so it can't copy them. Up to 3 repair rounds, then **PROVEN** or **NOT PROVEN**.
6. **Share it.** At green, Proven's bot posts the skill and a proof card to the team channel on Alook. Bob's agent (a second agent on the same laptop) runs it on a fresh Daytona computer with his own copy of the file and replies with a field report that the board grades.

## Sponsor usage (where to look in the code)

| Sponsor | What it does in Proven | Code |
|---|---|---|
| **Daytona** | A fresh sandbox per tile, per round, from 3 images; uploads the skill and input, runs the script exactly as written, downloads the chart, deletes the sandbox. Custom images built as Daytona snapshots. Bob's field report runs on a fresh sandbox too. | `proven/core.py` → `new_sandbox()`, `run_in_sandbox()`, `TILES`; `proven/build_images.py` (snapshots); `proven/bob.py` |
| **Qwen** (models) | Qwen vision model watches the recording and writes the skill (`write_skill`), reads the answer key off the last frame (`read_answer_key`), and writes every repair (`chat_skill` in the loop). Qwen Cloud (DashScope, OpenAI-compatible) is used automatically when `DASHSCOPE_API_KEY` is set, with native video input; otherwise the same Qwen family is served from Nosana. | `proven/core.py` → `chat()`, `write_skill()`, `read_answer_key()`, `chat_skill()`; `proven/loop.py` → repair step in `run()` |
| **Nosana** | GPU deployment serving open **Qwen 3.8 27B** (`qwen3.8:27b`) behind an OpenAI-compatible endpoint. It is the SMALLER MODEL tile (reads only `SKILL.md`, writes its own code every round) and, in this build, the vision writer and repairer. Deployment ID and model are shown on the tile. | `proven/core.py` → `nosana = OpenAI(...)`, `smaller_model_code()`; `proven/loop.py` → `run_tile()` |
| **Alook** | Proven's bot posts the proven skill + proof card to the team channel with `@alook/daemon use message --send --as @Proven`; Bob's Alook agent runs `proven/bob.py` and replies with a field report that the board grades. | `proven/loop.py` → `on_proven()`; `proven/bob.py`; `proven/server.py` → `grade_field()` |

## Run it

```bash
uv venv --python 3.12 && source .venv/bin/activate
uv pip install "daytona[v0-sdk]>=2,<3" openai python-dotenv
cp .env.example .env            # fill in DAYTONA_API_KEY, NOSANA_ENDPOINT (and DASHSCOPE_API_KEY if you have Qwen Cloud)
python proven/build_images.py   # once: builds the BARE and OLDER Daytona snapshots
python proven/server.py         # open http://localhost:8787 and press Go (shift-click reuses the cached skill)
```

Needs `ffmpeg` on the path (frames from the recording). Demo data is in `proven/data/` (generated for the demo: day-first sales file, Bob's semicolon copy, the answer key, and the recording).

## Honesty notes

- No product code before the event; everything here was written on the day.
- Bob's agent is a second agent on the same laptop.
- The demo data is generated test data, not real sales.
- If a fallback is used on stage (cached skill, saved answer key), the board says so.

## License

MIT, see [LICENSE](LICENSE).
