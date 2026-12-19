# Proven

**Works on my machine. Fixed for yours.**

Record a task once. Proven turns the recording into an AI agent skill, then runs it on fresh computers and fixes it until every machine gets the answer you got.

![Proven board after a live run: PROVEN in round 5, including Bob's field report, 21 fresh Daytona computers](docs/board.png)

*A real live run (19 Dec, 15:56): the skill was written from the recording, failed silently (11 months instead of 3) and with typed-in totals, was repaired blind, went PROVEN in round 4, was posted to Alook, broke on Bob's semicolon file, and was PROVEN again in round 5 including Bob's file. Full log and skills: [`examples/run_2026-12-19_1556_proven`](examples/run_2026-12-19_1556_proven).*

## Why

At NUS, how-to-do-a-task knowledge still travels as text files and step-by-step instructions: how to make the monthly report, how to clean a dataset, how to submit a lab result. Someone writes the steps once, and every student re-does them by hand, on a different laptop, with different software.

Proven replaces the instruction sheet with a **recording**: do the task once on your screen, and Proven turns it into an **Agent Skill** (`SKILL.md` + a script) that a student's AI agent can run. Before it's sent out, Proven proves it on computers that aren't yours, because a skill that works on the author's laptop can fail elsewhere, or worse, **run fine and give the wrong answer**.

- A study this August read 138,000 public skills: skills made by AI were almost 3 times as likely to depend on the author's own computer (12.8% vs 4.6% portability defects). The study only read them; it never ran one. ([Zhang et al., arXiv 2608.08453](https://arxiv.org/abs/2608.08453))
- In 2016, about 1 in 5 genomics papers with Excel gene lists had gene names silently turned into dates and numbers by the software. Nothing crashed. The data was just wrong. ([Ziemann et al., Genome Biology 17:177](https://doi.org/10.1186/s13059-016-1044-7))

**The demo task:** an NUS student club's monthly merch-sales report. The outgoing treasurer records it once (open the sales sheet, total each month, chart it); the next treasurer, and every other club, gets a skill instead of a how-to document. (Demo data is generated, not a real club's sales.)

Other tools check whether a skill runs on another machine. **Proven checks whether it gets your answer.**

### What's new here
Recording-to-skill tools exist (Claude "Record a skill", Microsoft Skill Recorder), and so do skill testers and cross-OS repairers (agent-skill-eval, SkillBridge). Proven adds three things none of them do:
1. **The recording is the grader.** The same video that writes the skill supplies the answer key (read off its last frame), so "works" means "gets the answer you got", not "didn't crash".
2. **The fixer never sees the answer.** Repairs get errors and the *shape* of the result (which months came out), never the totals, and a skill that types a total in fails the round, so it can't pass by copying.
3. **The field feeds the fixer.** After it's proven, a teammate's agent runs it on *their own* file via Alook. If that fails, the field report goes back into the repair loop, and the next round reruns everything plus the teammate's file on fresh computers.

## How it works

1. **Watch the recording.** A Qwen vision model watches frames of the screen recording and writes `SKILL.md` + `scripts/run.py`.
2. **Answer key from the last frame.** The same model reads the totals shown at the end of the recording. It's cross-checked against the saved file (the saved file wins if they differ).
3. **Run on fresh computers.** Every round, every tile is a brand-new Daytona sandbox, created in parallel and deleted afterwards:
   - **BARE**: Python 3.12, no libraries
   - **NEWER**: Python 3.14, pandas 2.3
   - **OLDER**: Python 3.11, pandas 1.5.3, numpy 1.26
   - **SMALLER MODEL**: an open Qwen model on Nosana reads only `SKILL.md` and writes its own code, a second, independent reader
4. **Grade every month** against the recording's answer key, to the cent. A skill that types a total in literally fails the round.
5. **Repair without seeing the answer.** The fixer gets error text, which months came out, and the input file's first lines, **never the totals**, so it can't copy them. Up to 5 repair rounds, never going backwards (a repair that breaks a computer that already matched is reverted), then **PROVEN** or **NOT PROVEN**.
6. **Share it, then listen.** At green, Proven's bot posts the skill and a proof card to the team channel on Alook. Bob's agent (a second agent on the same laptop) runs it on a fresh Daytona computer with his own copy of the file (semicolons, decimal commas) and replies with a field report that the board grades.
7. **Field report back into the loop.** If Bob's run fails, his error and his file's first lines (never totals) go to the fixer, and every following round reruns the four tiles **plus Bob's file** on fresh computers until all five match.

## Sponsor usage (where to look in the code)

| Sponsor | What it does in Proven | Code |
|---|---|---|
| **Daytona** | A fresh sandbox per tile, per round, from 3 images; uploads the skill and input, runs the script exactly as written, downloads the chart, deletes the sandbox. Custom images built as Daytona snapshots. Bob's field report runs on a fresh sandbox too. | `proven/core.py` → `new_sandbox()`, `run_in_sandbox()`, `TILES`; `proven/build_images.py` (snapshots); `proven/bob.py` |
| **Qwen** (Qwen Cloud + open Qwen 3.8) | Qwen does all the thinking: it **watches the recording and writes the skill**, **reads the answer key off the last frame**, and **writes every repair**. Qwen Cloud (DashScope) is the production path with **native video input**: fully wired in `proven/qwen_cloud.py`, on automatically when `DASHSCOPE_API_KEY` is set. Today the same jobs ran on open **Qwen 3.8 27B (vision)** served from Nosana (see below). | `proven/qwen_cloud.py` → `write_skill_from_video()`, `read_answer_key()`, `chat()`; `proven/core.py` → `write_skill()`, `read_answer_key()`, `chat_skill()` |
| **Nosana** | GPU deployment serving open **Qwen 3.8 27B** (`qwen3.8:27b`) behind an OpenAI-compatible endpoint. It is the SMALLER MODEL tile (reads only `SKILL.md`, writes its own code every round) and, in this build, the vision writer and repairer. Deployment ID and model are shown on the tile. | `proven/core.py` → `nosana = OpenAI(...)`, `smaller_model_code()`; `proven/loop.py` → `run_tile()` |
| **Alook** | Proven's bot posts the proven skill + proof card to the team channel with `@alook/daemon use message --send --as @Proven`; Bob's Alook agent runs `proven/bob.py` and replies with a field report that the board grades. | `proven/loop.py` → `on_proven()`; `proven/bob.py`; `proven/server.py` → `grade_field()` |

### Nosana: the deployment
- Deployed from deploy.nosana.com with the official **Qwen Models** template, variant **Qwen 3.8 27B** (24 GB GPU), served by Ollama with an OpenAI-compatible API at `https://<deployment-id>.node.k8s.prd.nos.ci/v1`, model id `qwen3.8:27b`.
- Thinking is turned off per request (`reasoning_effort: "none"`): with it on, a 400-token answer took 130 s; with it off, 2-3 s at ~56-64 tokens/s.
- The same deployment reads images (vision), so it watches frames of the recording and reads the answer key off the last frame.
- Code: `proven/core.py` → `nosana = OpenAI(base_url=<NOSANA_ENDPOINT>/v1)`, `chat(..., use_nosana=True)`, `smaller_model_code()`; the deployment ID is shown on the SMALLER MODEL tile.

### Qwen Cloud: what's wired, and what ran instead
Qwen Cloud's account verification takes 3 business days, so it could not be activated during the event. Following the organisers' guidance, the Qwen Cloud integration is built as a ready skeleton and the live demo runs the same jobs on an open Qwen model:

| Job | Qwen Cloud (wired, `proven/qwen_cloud.py`) | What ran today |
|---|---|---|
| Recording → skill | whole screen recording as native video input (`video_url`, fps 2), `qwen3.7-plus` | Qwen 3.8 27B vision on Nosana, 12 frames sampled from the recording + the last frame |
| Answer key | last frame → `{month: total}` | same, Qwen 3.8 27B vision on Nosana; matched the saved file exactly |
| Repairs | `qwen3.7-plus`, thinking off | Qwen 3.8 27B on Nosana, thinking off (~10-60 s per repair) |
| Second reader (SMALLER MODEL tile) | stays on Nosana by design: a different model from the writer | Qwen 3.8 27B on Nosana |

Switching is one line in `.env` (`DASHSCOPE_API_KEY=`); the board's "writer" label always shows which one actually ran, and Nosana runs are never labelled as Qwen Cloud.

## Run it

```bash
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -r requirements.txt
cp .env.example .env            # fill in DAYTONA_API_KEY, NOSANA_ENDPOINT (and DASHSCOPE_API_KEY if you have Qwen Cloud)
python proven/build_images.py   # once: builds the BARE and OLDER Daytona snapshots
python proven/server.py         # open http://localhost:8787 and press Go (shift-click reuses the cached skill)
```

Needs `ffmpeg` on the path (frames from the recording). Demo data is in `proven/data/` (generated for the demo: day-first sales file, Bob's semicolon copy, the answer key, and the recording).

## Evidence from real runs
`examples/` holds exported live runs (`proven/export_run.py`): the verdict, rounds, fresh Daytona computers used, the answer key read off the last frame, the full log (including what the fixer was given, with totals withheld), the first skill written from the recording, the final skill with its repair log, the last repair diff, Bob's field report and the Alook proof card.

## Honesty notes

- No product code before the event; everything here was written on the day.
- Bob's agent is a second agent on the same laptop.
- The demo data is generated test data, not real sales.
- If a fallback is used on stage (cached skill, saved answer key), the board's log says so.
- The repair prompt includes a general checklist of common portability bugs (paths, libraries, versions, locale formats, silent wrong answers); it never includes the totals.

## License

MIT, see [LICENSE](LICENSE).
