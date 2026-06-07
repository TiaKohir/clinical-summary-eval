"""The summarization step: prompt + generation.

The prompt is part of the experiment, not an afterthought. It encodes the
"clinically good enough" priorities directly: no fabrication, keep
plan-changing facts, be problem-oriented and concise. Holding the prompt
constant across models is what makes the comparison fair.
"""

from __future__ import annotations

from .models import Model

SUMMARIZE_PROMPT = """You are summarizing a clinical note for a busy clinician who \
will decide whether to act on your summary or re-read the full note.

Rules, in priority order:
1. Never state anything not supported by the note. If it isn't in the note, do not write it.
2. Never drop a fact that could change the clinical plan: allergies, code status, \
critical labs/vitals, pending results that gate decisions, and the core assessment.
3. Be problem-oriented and actionable. Lead with the active problem and the plan.
4. Be concise — a clinician should be able to read it in a few seconds.

Return only the summary, as short bullet points.

<note>
{note}
</note>
"""


def summarize(model: Model, note: str) -> str:
    """Generate a summary of `note` with `model`."""
    prompt = SUMMARIZE_PROMPT.format(note=note)
    return model.generate(prompt).strip()
