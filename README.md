# Clinical Summary Eval

![status: active research](https://img.shields.io/badge/status-active%20research-brightgreen) ![stage: in progress](https://img.shields.io/badge/stage-in%20progress-orange) ![domain: healthcare AI](https://img.shields.io/badge/domain-healthcare%20AI-blue)

> 🔬 **Active research — in progress.** This is a living project; the design and findings evolve as I iterate. Feedback and issues welcome.

**A small, opinionated eval harness for clinical note summarization — built to answer one question: _is this summary clinically good enough to put in front of a clinician?_**

> Part of my [AI Lab](https://github.com/TiaKohir) — homegrown research on healthcare AI deployment, adoption, and impact measurement.

---

## Why this exists

Most summarization benchmarks score fluency and ROUGE overlap. Neither tells a clinician whether they can *trust* the summary enough to act on it. In a real deployment, the bar isn't "is this a good summary?" — it's:

- **Did it invent anything?** (factuality / hallucination)
- **Did it drop anything that changes the plan?** (clinically-significant omissions)
- **Would a clinician actually use it, or re-read the whole note anyway?** (clinical relevance & trust)

This repo is a minimal, runnable harness that compares 2–3 frontier LLMs (Claude, GPT, Gemini) on **synthetic** clinical notes against those axes, and a framework — ["clinically good enough"](docs/clinically-good-enough.md) — for turning those scores into a deploy / don't-deploy decision.

It is deliberately small. The point is the *evaluation design*, not the leaderboard.

## What's in here

```
clinical-summary-eval/
├── README.md
├── docs/
│   └── clinically-good-enough.md      # the framework: what "good enough" means and how we score it
├── data/
│   ├── README.md                      # provenance + safety note (all notes are synthetic)
│   └── synthetic_notes/               # fabricated, de-identified-by-construction clinical notes
├── src/
│   ├── models.py                      # thin LLM client wrappers (Claude / GPT / Gemini) + offline mock
│   ├── summarize.py                   # the summarization prompt + generation
│   ├── metrics.py                     # factuality, omission, relevance scoring (heuristic + LLM-as-judge)
│   └── harness.py                     # runs the eval, writes results/results.json
├── notebooks/
│   └── clinical_summary_eval.ipynb    # walkthrough: load notes → summarize → score → compare
└── results/                           # eval outputs land here (gitignored except .gitkeep)
```

## The evaluation axes

| Axis | Question it answers | How it's scored |
|------|---------------------|-----------------|
| **Factuality** | Did the summary state anything not supported by the note? | LLM-as-judge claim-checking + heuristic entity/number cross-check |
| **Significant omissions** | Did it drop something that would change the clinical plan? | LLM-as-judge against a hand-labeled "must-keep facts" list per note |
| **Clinical relevance** | Is it organized and prioritized the way a clinician reads? | LLM-as-judge rubric (problem-oriented, actionable, appropriately concise) |
| **Length discipline** | Is it short enough to be worth reading? | Compression ratio vs. source |

Each note in `data/synthetic_notes/` ships with a paired `*.facts.json` listing the **must-keep facts** and a few **known distractors**, so factuality and omission can be scored against ground truth rather than vibes.

## Quickstart

```bash
pip install -r requirements.txt

# Offline mode — no API keys needed. Uses a deterministic mock model so you can
# see the full pipeline (summarize → score → compare) run end to end.
python -m src.harness --offline

# Real models — set whichever keys you have; the harness runs only those.
export ANTHROPIC_API_KEY=...      # Claude
export OPENAI_API_KEY=...         # GPT
export GOOGLE_API_KEY=...         # Gemini
python -m src.harness --models claude,gpt,gemini
```

Results are written to `results/results.json` and summarized to stdout as a comparison table.

## Status

**In progress — MVP.** Working end to end in offline mode with a small synthetic note set and the full scoring pipeline. The ["clinically good enough" framework](docs/clinically-good-enough.md) is the part I most want feedback on.

### What's next
- Expand the synthetic note set across specialties (currently weighted to internal medicine / ED)
- Add inter-rater calibration: a second judge model + agreement metric
- A small streamlit view of disagreements (where models and judges diverge — usually the interesting cases)

## A note on data & safety

**Every clinical note in this repo is synthetic** — fabricated by hand or generated to be realistic-but-fictional. No real patient data, no PHI, nothing derived from a real record. See [data/README.md](data/README.md). This repo is research/educational and is **not** a medical device and not validated for clinical use.

---

_Tia Kohir · [AI Lab](https://github.com/TiaKohir)_
