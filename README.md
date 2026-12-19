# Proven

**Works on my machine. Fixed for yours.**

Record a task once. Proven turns the recording into an AI agent skill, then runs it on fresh computers and fixes it until every machine gets the answer you got.

> **Every lab has the same scene.** The teacher hands out a page of instructions that worked on their laptop. Twenty minutes in, half the room is stuck on the wrong Python version, a missing library, or a file that opens differently, and the TAs sprint from desk to desk fixing the same setup problems again and again. The worst failures don't even look like failures: in our test, one laptop ran the steps with no error and produced **11 months of sales instead of 3**. Proven catches that before class, not after the marks come back.

### Impact at a glance
- **5 of 5 live runs today ended PROVEN**, from one screen recording, including a student's file that broke the first proven version and was fixed from his field report.
- **About 2 minutes** from one click to proven, on **13-18 fresh Daytona computers per run**, none of them the author's laptop.
- **Caught what tests miss:** a skill that ran cleanly everywhere but gave the wrong answer, and a skill that had copied the answer into itself. Both failed, both were fixed blind.
- **Who it's for:** teachers get proof before class; students get something that works on their own laptop (the thinking stays theirs); TAs get to teach instead of firefight. The same loop fits any team that hands a task to someone else, and any library of AI agent skills: a 2026 study of **138,133 public skills found 91.8% had at least one defect**.

![Proven board after a live run: PROVEN in round 3, including Bob's field report, 13 fresh Daytona computers](docs/board.png)

*A real live run (19 Dec, 16:02): Qwen wrote the skill from the recording and read the answer key off its last frame; round 1 failed (the skill had typed in the totals); one blind repair later it was PROVEN on all four; Proven posted it to Alook; Bob's semicolon file broke it; his field report went to the fixer and round 3 was PROVEN again including Bob's file. 13 fresh Daytona computers, about 100 s from skill to final green. Full log and skills: [`examples/run_2026-12-19_1602_proven`](examples/run_2026-12-19_1602_proven). Earlier the same day, other runs from the same recording failed silently first (all four computers drew 11 months instead of 3); that skill is kept in `proven/data/pinned-skill/` for the stage demo.*

## Why

In an NUS lab, the teacher hands out a page of complex step-by-step instructions. Half the room can't get it to work on their own laptop, and the TAs spend the session running from desk to desk, scratching their heads over setups that aren't the teacher's.

Proven replaces the instruction sheet with a **recording**: the teacher does the task once on screen, and Proven turns it into an **Agent Skill** (`SKILL.md` + a script) that each student's AI agent can run. Before it goes out, Proven proves it on computers that aren't the teacher's, because a skill that works on the author's laptop can fail elsewhere, or worse, **run fine and give the wrong answer**.

- A study this August read 138,133 public agent skills: 91.8% had at least one defect. The study only read them; it never ran one. ([arXiv 2608.08453](https://arxiv.org/abs/2608.08453))
- In 2016, about 1 in 5 genomics papers with Excel gene lists had gene names silently turned into dates and numbers by the software. Nothing crashed. The data was just wrong. ([Ziemann et al., Genome Biology 17:177](https://doi.org/10.1186/s13059-016-1044-7))

**What the skill takes over, and what it doesn't:** the setup and the mechanical steps (library versions, file formats, paths) that keep TAs running between desks. The analysis and the understanding stay with the student, and the teacher gets proof that it works on students' setups before class, not during it.

**The demo task:** a data-analysis lab exercise: take a sales file, total it by month, chart it. The teacher records it once; students get a skill instead of a page of instructions, and a student whose file is saved differently (Bob) sends a field report that feeds the next repair. (Demo data is generated test data.)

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
   - **SECOND READER**: a second agent (open Qwen on Nosana) reads only `SKILL.md` and writes its own code: if the instructions are ambiguous, it gets a different answer
4. **Grade every month** against the recording's answer key, to the cent. A skill that types a total in literally fails the round.
5. **Repair without seeing the answer.** The fixer gets error text, which months came out, and the input file's first lines, **never the totals**, so it can't copy them. Up to 5 repair rounds, never going backwards (a repair that breaks a computer that already matched is reverted), then **PROVEN** or **NOT PROVEN**.
6. **Share it, then listen.** At green, Proven's bot posts the skill and a proof card to the team channel on Alook. Bob's agent (a second agent on the same laptop) runs it on a fresh Daytona computer with his own copy of the file (semicolons, decimal commas) and replies with a field report that the board grades.
7. **Field report back into the loop.** If Bob's run fails, his error and his file's first lines (never totals) go to the fixer, and every following round reruns the four tiles **plus Bob's file** on fresh computers until all five match.

## Sponsor usage (where to look in the code)

| Sponsor | What it does in Proven | Code |
|---|---|---|
| **Daytona** | A fresh sandbox per tile, per round, from 3 images; uploads the skill and input, runs the script exactly as written, downloads the chart, deletes the sandbox. Custom images built as Daytona snapshots. Bob's field report runs on a fresh sandbox too. | `proven/core.py` → `new_sandbox()`, `run_in_sandbox()`, `TILES`; `proven/build_images.py` (snapshots); `proven/bob.py` |
| **Qwen** (Qwen Cloud + open Qwen 3.8) | Qwen does all the thinking: it **watches the recording and writes the skill**, **reads the answer key off the last frame**, and **writes every repair**. Qwen Cloud (DashScope) is the production path with **native video input**: fully wired in `proven/qwen_cloud.py`, on automatically when `DASHSCOPE_API_KEY` is set. Today the same jobs ran on open **Qwen 3.8 27B (vision)** served from Nosana (see below). | `proven/qwen_cloud.py` → `write_skill_from_video()`, `read_answer_key()`, `chat()`; `proven/core.py` → `write_skill()`, `read_answer_key()`, `chat_skill()` |
| **Nosana** | GPU deployment serving open **Qwen 3.8 27B** (`qwen3.8:27b`) behind an OpenAI-compatible endpoint. It is the SECOND READER tile (reads only `SKILL.md`, writes its own code every round) and, in this build, the vision writer and repairer. Deployment ID and model are shown on the tile. | `proven/core.py` → `nosana = OpenAI(...)`, `smaller_model_code()`; `proven/loop.py` → `run_tile()` |
| **Alook** | Proven's bot posts the proven skill + proof card to the team channel with `@alook/daemon use message --send --as @Proven`; Bob's Alook agent runs `proven/bob.py` and replies with a field report that the board grades. | `proven/loop.py` → `on_proven()`; `proven/bob.py`; `proven/server.py` → `grade_field()` |

### Alook: how the two agents talk
- This laptop is paired to Alook as a machine; **Proven** and **Bob** are two Claude Code bots on it, in server `Proven`, channel `#team`.
- At green, Proven's code posts the proof card **as @Proven** (`proven/loop.py` → `alook_post()`, using `@alook/daemon use message --send`).
- Bob's Alook agent receives it, runs `proven/bob.py` (a fresh Daytona computer, his own semicolon file), and **posts his structured field report as @Bob** (`proven/bob.py` → `post_report()`), plus his own reply.
- Proven grades Bob's numbers and, if they fail, feeds them to the fixer; when it's proven again it posts an update, or a **retraction** if it can't be proven.
- Limitation, stated plainly: Alook's automation commands can send but not read channel history, so the board reads Bob's numbers from the report `bob.py` writes on this laptop (`proven/out/field_report.json`). The message traffic itself is real Alook traffic between two agents.

### Nosana: the deployment
- Deployed from deploy.nosana.com with the official **Qwen Models** template, variant **Qwen 3.8 27B** (24 GB GPU), served by Ollama with an OpenAI-compatible API at `https://<deployment-id>.node.k8s.prd.nos.ci/v1`, model id `qwen3.8:27b`.
- Thinking is turned off per request (`reasoning_effort: "none"`): with it on, a 400-token answer took 130 s; with it off, 2-3 s at ~56-64 tokens/s.
- The same deployment reads images (vision), so it watches frames of the recording and reads the answer key off the last frame.
- Code: `proven/core.py` → `nosana = OpenAI(base_url=<NOSANA_ENDPOINT>/v1)`, `chat(..., use_nosana=True)`, `smaller_model_code()`; the deployment ID is shown on the SECOND READER tile.

### Qwen Cloud: what's wired, and what ran instead
Qwen Cloud's account verification takes 3 business days, so it could not be activated during the event. Following the organisers' guidance, the Qwen Cloud integration is built as a ready skeleton and the live demo runs the same jobs on an open Qwen model:

| Job | Qwen Cloud (wired, `proven/qwen_cloud.py`) | What ran today |
|---|---|---|
| Recording → skill | whole screen recording as native video input (`video_url`, fps 2), `qwen3.7-plus` | Qwen 3.8 27B vision on Nosana, 12 frames sampled from the recording + the last frame |
| Answer key | last frame → `{month: total}` | same, Qwen 3.8 27B vision on Nosana; matched the saved file exactly |
| Repairs | `qwen3.7-plus`, thinking off | Qwen 3.8 27B on Nosana, thinking off (~10-60 s per repair) |
| Second reader (SECOND READER tile) | stays on Nosana: an independent agent that sees only SKILL.md | Qwen 3.8 27B on Nosana |

Switching is one line in `.env` (`DASHSCOPE_API_KEY=`); the board's "writer" label always shows which one actually ran, and Nosana runs are never labelled as Qwen Cloud.

## Run it

```bash
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -r requirements.txt
cp .env.example .env            # fill in DAYTONA_API_KEY, NOSANA_ENDPOINT (and DASHSCOPE_API_KEY if you have Qwen Cloud)
python proven/build_images.py   # once: builds the BARE and OLDER Daytona snapshots
python proven/server.py         # board: http://localhost:8787 (Go; shift-click reuses the pinned skill)
                                # pitch deck: http://localhost:8787/deck (F full screen, G starts the live run)
```

Needs `ffmpeg` on the path (frames from the recording). Demo data is in `proven/data/` (generated for the demo: day-first sales file, Bob's semicolon copy, the answer key, and the recording).

## What's next
- **Any answer, not just a table:** grade files, charts and JSON read off the recording's final screen.
- **A "proven on fresh computers" badge** for course materials and shared skill libraries, re-run whenever a library or OS update lands.
- **Every student is a field report:** each failure on a real laptop feeds the next fix, so the skill gets sturdier the more it's used.

## Evidence from real runs
`examples/` holds exported live runs (`proven/export_run.py`): the verdict, rounds, fresh Daytona computers used, the answer key read off the last frame, the full log (including what the fixer was given, with totals withheld), the first skill written from the recording, the final skill with its repair log, the last repair diff, Bob's field report and the Alook proof card.

## Honesty notes

- No product code before the event; everything here was written on the day.
- Bob's agent is a second agent on the same laptop.
- The demo data is generated test data, not real sales.
- If a fallback is used on stage (cached skill, saved answer key), the board's log says so.
- The fixer sees the input file's header, first rows and evenly spaced later rows (as an agent skimming the file would), never totals.
- The repair prompt includes a general checklist of common portability bugs (paths, libraries, versions, locale formats, silent wrong answers); it never includes the totals.

## License

MIT, see [LICENSE](LICENSE).
