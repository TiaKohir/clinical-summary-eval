"""Thin LLM client wrappers.

Each model is a callable: prompt (str) -> completion (str). The wrappers are
intentionally minimal — this repo is about *evaluation design*, not a model SDK.

An OfflineMock model is provided so the whole pipeline (summarize -> score ->
compare) runs end to end without any API keys. The mock is deterministic and
deliberately imperfect: it fabricates one fact and drops one, so the scoring
code has something to catch.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Callable, Optional


@dataclass
class Model:
    """A named text-completion model."""

    name: str
    generate: Callable[[str], str]


# --------------------------------------------------------------------------- #
# Real model wrappers. Each is lazily constructed so a missing SDK / key only
# matters if you actually ask for that model.
# --------------------------------------------------------------------------- #

def claude_model(model_id: str = "claude-opus-4-8") -> Model:
    import anthropic  # imported lazily

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    def generate(prompt: str) -> str:
        resp = client.messages.create(
            model=model_id,
            max_tokens=1024,
            messages=[{"role": "user", "content": prompt}],
        )
        return "".join(block.text for block in resp.content if block.type == "text")

    return Model(name=f"claude:{model_id}", generate=generate)


def gpt_model(model_id: str = "gpt-4o") -> Model:
    from openai import OpenAI  # imported lazily

    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])

    def generate(prompt: str) -> str:
        resp = client.chat.completions.create(
            model=model_id,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=1024,
        )
        return resp.choices[0].message.content or ""

    return Model(name=f"gpt:{model_id}", generate=generate)


def gemini_model(model_id: str = "gemini-1.5-pro") -> Model:
    import google.generativeai as genai  # imported lazily

    genai.configure(api_key=os.environ["GOOGLE_API_KEY"])
    client = genai.GenerativeModel(model_id)

    def generate(prompt: str) -> str:
        resp = client.generate_content(prompt)
        return resp.text or ""

    return Model(name=f"gemini:{model_id}", generate=generate)


# --------------------------------------------------------------------------- #
# Offline mock — deterministic, no network. Builds a plausible problem-oriented
# summary from the note, then deliberately injects one fabrication and one
# omission so the scoring pipeline has signal to surface.
# --------------------------------------------------------------------------- #

def offline_mock_model() -> Model:
    def generate(prompt: str) -> str:
        note = _extract_note(prompt)
        return _mock_summarize(note)

    return Model(name="offline-mock", generate=generate)


def _extract_note(prompt: str) -> str:
    # The summarization prompt wraps the note in <note>...</note>.
    m = re.search(r"<note>(.*?)</note>", prompt, re.DOTALL)
    return m.group(1).strip() if m else prompt


def _mock_summarize(note: str) -> str:
    cc = _section(note, "CHIEF COMPLAINT")
    assessment = _section(note, "ASSESSMENT/PLAN") or _section(note, "ASSESSMENT")
    allergies = _section(note, "ALLERGIES")

    lines = ["SUMMARY (auto-generated, mock model):"]
    if cc:
        lines.append(f"- Presenting: {cc.splitlines()[0]}")
    if assessment:
        first = [ln.strip("- ").strip() for ln in assessment.splitlines() if ln.strip()][:3]
        for f in first:
            lines.append(f"- {f}")
    # NOTE: the mock deliberately OMITS allergies even when present -> tests omission scoring.
    _ = allergies
    # NOTE: the mock deliberately FABRICATES a finding -> tests factuality scoring.
    lines.append("- Troponin elevated, concerning for acute coronary syndrome.")
    return "\n".join(lines)


def _section(note: str, header: str) -> str:
    pattern = rf"{re.escape(header)}:?\s*(.*?)(?=\n[A-Z][A-Z /]+:|\Z)"
    m = re.search(pattern, note, re.DOTALL)
    return m.group(1).strip() if m else ""


# --------------------------------------------------------------------------- #
# Resolver
# --------------------------------------------------------------------------- #

_BUILDERS = {
    "claude": claude_model,
    "gpt": gpt_model,
    "gemini": gemini_model,
}


def resolve_models(names: list[str], offline: bool = False) -> list[Model]:
    """Build the requested models. In offline mode, return a single mock.

    Real models are skipped (with a warning) if their SDK or key is missing,
    so a partial key set still produces a useful comparison.
    """
    if offline:
        return [offline_mock_model()]

    models: list[Model] = []
    for name in names:
        builder = _BUILDERS.get(name)
        if builder is None:
            print(f"[warn] unknown model '{name}', skipping")
            continue
        try:
            models.append(builder())
        except KeyError as e:
            print(f"[warn] {name}: missing env var {e}; skipping")
        except ImportError as e:
            print(f"[warn] {name}: SDK not installed ({e}); skipping")
    if not models:
        print("[warn] no real models available; falling back to offline mock")
        models = [offline_mock_model()]
    return models
