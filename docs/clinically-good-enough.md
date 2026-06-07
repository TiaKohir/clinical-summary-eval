# "Clinically Good Enough" — a framework for evaluating clinical summaries

_Working draft. This is the thinking behind [clinical-summary-eval](../README.md)._

## The problem with "good"

When we evaluate a summarization model the usual instinct is to ask "is this a good summary?" In healthcare that question is malformed. A summary is not consumed in a vacuum — it is consumed by a clinician, under time pressure, who will either **act on it** or **fall back to reading the source note**. So the only question that matters operationally is:

> Is this summary good enough that a clinician can safely act on it *without* re-reading the source?

"Good enough" is a **threshold**, not a score. The job of an eval is to locate that threshold and tell you which side of it a model is on — per use case, not in general.

## Three failure modes, in priority order

Not all errors are equal. A summary can fail in three ways, and they are not symmetric in clinical risk:

1. **Fabrication (most dangerous).** The summary asserts something the note does not support — a medication, a finding, a number. This is the cardinal sin because it actively misleads. A single confident hallucination can erode trust in the whole tool. *Tolerance: near-zero.*

2. **Significant omission (dangerous).** The summary drops a fact that changes the clinical plan — an allergy, a critical lab, a pending result, a code status. Less visible than fabrication because nothing looks wrong, which is exactly what makes it insidious. *Tolerance: very low, and weighted by clinical significance.*

3. **Poor relevance / organization (friction, not danger).** The summary is accurate and complete but buries the lede, isn't problem-oriented, or is so long it's not worth reading. This doesn't cause harm directly; it causes *non-adoption* — the clinician stops using the tool. *Tolerance: moderate, but it's the difference between a tool that ships and one that dies in pilot.*

The ordering matters: **a beautifully organized summary with one fabricated medication is worse than a clumsy summary that's accurate and complete.** Any scoring scheme that lets relevance compensate for factuality is measuring the wrong thing.

## How that maps to scoring

This is why the harness scores the axes **separately and asymmetrically**, and combines them with a *gate*, not an average:

```
clinically_good_enough =
      factuality_violations == 0           # hard gate — any fabrication fails
  AND significant_omissions == 0           # hard gate — any plan-changing omission fails
  AND relevance_score >= relevance_floor   # soft threshold — tunable per use case
  AND compression_ratio <= length_ceiling  # must actually save reading time
```

A weighted-average score (the benchmark default) would happily trade a hallucination for great fluency. A gate refuses that trade. The averaged scores are still reported — they're useful for *ranking* models — but the **deploy decision is the gate.**

### Why ground-truth fact lists, not just LLM judges

LLM-as-judge is good at "does this read like a clinician wrote it" and surprisingly decent at claim-checking, but it drifts and it's circular if the judge shares the generator's blind spots. So each synthetic note ships with:

- a **must-keep facts** list (hand-labeled) → omission scoring has ground truth
- a few **known distractors** (plausible-but-false facts *not* in the note) → we can check whether a judge correctly flags them if a model hallucinates one

The judge is used for nuance (relevance, paraphrase-aware factuality); the labeled facts keep it honest on the things that are objective.

## Use-case-dependent thresholds

There is no single "good enough" line. The floor moves with the stakes and the workflow:

| Use case | Factuality tolerance | Omission tolerance | Relevance floor | Notes |
|----------|---------------------|--------------------|-----------------|-------|
| Draft-for-clinician-review (human in loop) | zero | low | moderate | clinician edits before use — friction matters less |
| Handoff / sign-out summary | zero | **near-zero** | high | consumed by someone *without* the full context |
| Patient-facing after-visit summary | zero | low | high | readability + no jargon become first-class axes |
| Coding / billing assist | zero | medium | low | optimized for a different reader entirely |

The harness exposes `relevance_floor` and `length_ceiling` as parameters so the same notes can be re-scored for different use cases without re-running generation.

## What this framework deliberately does *not* do

- It doesn't claim a number is "the" quality of a model. Quality is per-use-case and per-population.
- It doesn't use ROUGE/BLEU as a primary signal. Overlap metrics reward copying and punish good abstraction; both are wrong here.
- It doesn't treat the synthetic eval as evidence of clinical safety. Synthetic notes find *gross* failures cheaply; real validation needs real (governed) data, clinicians in the loop, and a regulatory frame this repo doesn't pretend to provide.

## Open questions I'm chewing on

- **Calibration of the judge.** How much do two judge models agree on factuality violations, and where they disagree, who's right? Disagreement is probably the highest-signal place to look.
- **Significance weighting for omissions.** "Dropped the patient's penicillin allergy" and "dropped that the patient prefers morning appointments" are both omissions. The must-keep list needs a severity tier.
- **Trust ≠ accuracy.** A summary can be accurate and still not be trusted (wrong format, over-hedged, too long). Is "would you act on this without re-reading?" a measurable axis on its own, separate from the three above?

---

_Feedback very welcome — open an issue. This framework is the part of the project I most want to be wrong about._
