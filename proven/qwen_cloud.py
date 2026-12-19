"""Qwen Cloud (DashScope, Singapore region): the production path for Proven's writer, reader and fixer.

STATUS ON 19 DEC 2026: wired in, not run. Qwen Cloud's account verification takes 3 business days, so during the
hackathon the same three jobs ran on an open Qwen model (Qwen 3.8 27B, vision) served from a Nosana GPU deployment
(see core.py). This module switches on automatically the moment DASHSCOPE_API_KEY is set in .env; nothing else
changes. It is never shown under the Nosana label, and the board's "writer" line always says which one ran.

What Qwen Cloud adds over the Nosana path:
  1. Native VIDEO input: the whole screen recording goes to the vision model (video_url + fps), instead of
     12 sampled frames. Qwen watches the actual clicks and typing, not snapshots.
  2. A larger model for repairs (qwen3.7-plus / qwen4-max), with thinking off for speed.
  3. Answer-key reading off the recording's last frame with the same model family.

API: OpenAI-compatible endpoint  https://ap-southeast-1.maas.qwencloudapi.com/compatible-mode/v1
Limits we designed around: base64 video under 10 MB and at least 2 s (our shrunk recording is 1.6 MB),
fps 0.1-10, thinking on by default (we turn it off).
"""
from __future__ import annotations

import base64, os
from pathlib import Path

from openai import OpenAI

BASE_URL = "https://ap-southeast-1.maas.qwencloudapi.com/compatible-mode/v1"
VIDEO_MODEL = "qwen3.7-plus"     # video understanding; qwen4-max for best quality
TEXT_MODEL = "qwen3.7-plus"      # repairs
VIDEO_FPS = 2
MAX_VIDEO_BYTES = 10 * 1024 * 1024


def client(env: dict) -> OpenAI | None:
    key = (env.get("DASHSCOPE_API_KEY") or "").strip()
    if not key:
        return None
    return OpenAI(base_url=env.get("QWEN_BASE_URL") or BASE_URL, api_key=key, timeout=90, max_retries=0)


def video_content(video: Path, prompt: str) -> list[dict]:
    """Native video input: the full recording as base64 (must be < 10 MB encoded, >= 2 s)."""
    raw = video.read_bytes()
    b64 = base64.b64encode(raw).decode()
    if len(b64) > MAX_VIDEO_BYTES:
        raise ValueError(f"recording too large for Qwen Cloud video input ({len(b64)/1e6:.1f} MB encoded); shrink it first")
    return [{"type": "video_url", "video_url": {"url": "data:video/mp4;base64," + b64}, "fps": VIDEO_FPS},
            {"type": "text", "text": prompt}]


def write_skill_from_video(c: OpenAI, video: Path, prompt: str, model: str = VIDEO_MODEL) -> str:
    """The recording -> SKILL.md + scripts/run.py (raw text, parsed by core.parse_skill)."""
    r = c.chat.completions.create(model=model, messages=[{"role": "user", "content": video_content(video, prompt)}],
                                  max_tokens=8000, extra_body={"enable_thinking": False})
    return r.choices[0].message.content or ""


def read_answer_key(c: OpenAI, last_frame_jpeg: bytes, prompt: str, model: str = VIDEO_MODEL) -> str:
    """The recording's last frame -> {"YYYY-MM": total} as JSON text."""
    img = {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(last_frame_jpeg).decode()}}
    r = c.chat.completions.create(model=model, messages=[{"role": "user", "content": [{"type": "text", "text": prompt}, img]}],
                                  max_tokens=300, extra_body={"enable_thinking": False})
    return r.choices[0].message.content or ""


def chat(c: OpenAI, messages: list[dict], max_tokens: int = 8000, model: str = TEXT_MODEL) -> str:
    """Repairs: errors + shapes in, both files out. Never receives totals (scrubbed by loop.scrub_totals)."""
    r = c.chat.completions.create(model=model, messages=messages, max_tokens=max_tokens,
                                  extra_body={"enable_thinking": False})
    return r.choices[0].message.content or ""
