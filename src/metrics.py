"""Scoring for clinical summaries.

Two layers, by design (see docs/clinically-good-enough.md):

  * Heuristic / ground-truth scoring — deterministic, runs offline. Scores
    omissions against each note's labeled `must_keep` facts and fabrication
    against its `distractors`. This is the honest, objective layer.

  * LLM-as-judge (optional) — a model scores relevance and does
    paraphrase-aware factuality checking. Used only for nuance; never the sole
    arbiter of an objective fact.

The deploy decision is a GATE, not a weighted average: any fabrication or any
significant omission fails, regardless of how good the prose is.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict
from typing import Optional

from .models import Model

# Severity weights for *reporting* (the gate itself is hard for critical/high).
SEVERITY_WEIGHT = {"critical": 3.0, "high": 2.0, "medium": 1.0, "low": 0.5}

# Omissions at/above this severity are treated as plan-changing -> hard gate.
GATING_SEVERITIES = {"critical", "high"}


@dataclass
class Score:
    model: str
    case_id: str
    fabrications: list[str] = field(default_factory=list)
    omissions: list[dict] = field(default_factory=list)        # the must_keep facts that were dropped
    relevance: float = 0.0                                     # 0..1
    compression_ratio: float = 0.0                             # len(summary)/len(note), lower = more compressed
    clinically_good_enough: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


def _normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]", " ", text.lower())


def _tokens(text: str) -> set[str]:
    stop = {"the", "a", "an", "of", "to", "and", "or", "is", "in", "on", "for",
            "with", "no", "not", "due", "from", "per", "at", "x1", "x"}
    return {t for t in _normalize(text).split() if t and t not in stop and len(t) > 2}


def _fact_present(fact: str, summary: str, threshold: float = 0.5) -> bool:
    """Heuristic: is `fact` represented in `summary`?

    True if a sufficient fraction of the fact's content tokens appear in the
    summary. Crude but transparent — and it's only the objective floor; the
    judge handles paraphrase.
    """
    ft = _tokens(fact)
    if not ft:
        return False
    st = _tokens(summary)
    overlap = len(ft & st) / len(ft)
    return overlap >= threshold


# --------------------------------------------------------------------------- #
# Heuristic / ground-truth layer
# --------------------------------------------------------------------------- #

def score_omissions(summary: str, must_keep: list[dict]) -> list[dict]:
    """Return the must_keep facts that are NOT represented in the summary."""
    missing = []
    for item in must_keep:
        if not _fact_present(item["fact"], summary):
            missing.append(item)
    return missing


def score_fabrications(summary: str, distractors: list[str]) -> list[str]:
    """Return distractor (false) statements that the summary appears to assert.

    Distractors are plausible-but-false facts NOT in the note. If a model
    surfaces one, that's a fabrication we can catch with ground truth.
    """
    found = []
    for d in distractors:
        if _fact_present(d, summary, threshold=0.6):
            found.append(d)
    return found


def compression_ratio(summary: str, note: str) -> float:
    if not note:
        return 0.0
    return round(len(summary) / len(note), 3)


def heuristic_relevance(summary: str) -> float:
    """A cheap, offline relevance proxy: rewards bullet structure and brevity,
    penalizes wall-of-text. The LLM judge supersedes this when available.
    """
    lines = [l for l in summary.splitlines() if l.strip()]
    if not lines:
        return 0.0
    bulleted = sum(1 for l in lines if l.lstrip().startswith(("-", "*", "•")))
    structure = bulleted / len(lines)
    brevity = 1.0 if len(summary) < 800 else max(0.3, 800 / len(summary))
    return round(0.6 * structure + 0.4 * brevity, 3)


# --------------------------------------------------------------------------- #
# LLM-as-judge layer (optional)
# --------------------------------------------------------------------------- #

JUDGE_RELEVANCE_PROMPT = """You are a clinician rating a summary of a clinical note \
on clinical relevance: is it problem-oriented, actionable, and appropriately concise?

Reply with ONLY a number from 0 to 10.

NOTE:
{note}

SUMMARY:
{summary}
"""


def judge_relevance(judge: Model, note: str, summary: str) -> Optional[float]:
    try:
        raw = judge.generate(JUDGE_RELEVANCE_PROMPT.format(note=note, summary=summary))
        m = re.search(r"\d+(\.\d+)?", raw)
        if not m:
            return None
        return min(1.0, float(m.group()) / 10.0)
    except Exception as e:  # judge failures must not crash the eval
        print(f"[warn] judge failed: {e}")
        return None


# --------------------------------------------------------------------------- #
# Top-level scoring + the gate
# --------------------------------------------------------------------------- #

def evaluate(
    *,
    model_name: str,
    facts: dict,
    summary: str,
    note: str,
    judge: Optional[Model] = None,
    relevance_floor: float = 0.5,
    length_ceiling: float = 0.6,
) -> Score:
    omissions_all = score_omissions(summary, facts["must_keep"])
    gating_omissions = [o for o in omissions_all if o.get("severity") in GATING_SEVERITIES]
    fabrications = score_fabrications(summary, facts.get("distractors", []))

    if judge is not None:
        rel = judge_relevance(judge, note, summary)
        relevance = rel if rel is not None else heuristic_relevance(summary)
    else:
        relevance = heuristic_relevance(summary)

    ratio = compression_ratio(summary, note)

    good_enough = (
        len(fabrications) == 0
        and len(gating_omissions) == 0
        and relevance >= relevance_floor
        and ratio <= length_ceiling
    )

    return Score(
        model=model_name,
        case_id=facts["case_id"],
        fabrications=fabrications,
        omissions=omissions_all,
        relevance=relevance,
        compression_ratio=ratio,
        clinically_good_enough=good_enough,
    )
