# Provenance Guard — Build Log

AI201 Project 4. Flask backend that classifies submitted text as AI-generated
or human-written, scores confidence, returns a transparency label, and
supports an appeals workflow. Target: 25/25 required pts + 4/4 stretch pts.

## Milestone 1+2: Architecture & planning.md

**Built**: `planning.md` — two detection signals (Groq LLM judgment +
stylometric heuristics), asymmetric confidence thresholds (likely_ai ≥0.70,
uncertain 0.30–0.70, likely_human <0.30), all three transparency label
variants written out verbatim, appeals workflow, two anticipated edge cases,
ASCII architecture diagram (submission + appeal flows), and an AI Tool Plan
for milestones 3-5.

**Tested**: N/A (no code yet — planning document only).

**Divergence from spec**: none yet.

## Milestone 3: Submission endpoint + Signal 1 + audit log

**Built**: `app.py` (Flask app, `POST /submit`, `GET /log`), `signals.py`
(`get_llm_signal` — Groq `llama-3.3-70b-versatile`, returns
`ai_likelihood` + `rationale`), `storage.py` (SQLite-backed audit log with
`submissions` and `appeals` tables). `/submit` returns `content_id`,
`attribution`, a placeholder `confidence` (currently just the raw LLM
score), and a placeholder `label` string — both get replaced with real
logic in Milestones 4/5 per the spec's incremental build order.

**Tested**: ran the Flask dev server locally and posted 3 submissions via
PowerShell `Invoke-RestMethod` (clearly human travel-diary text → 0.2,
clearly AI-sounding paragraph → 0.8, casual human review text → 0.2),
confirmed `GET /log` returned all 3 as structured JSON entries with
timestamp, attribution, and score.

**Divergence from spec**: none — matches the spec's Milestone 3
checkpoint (Flask app runs, `/submit` returns content_id + attribution +
placeholder confidence, audit log captures structured entries, `/log`
returns them).

## Milestone 4: (not started)

## Milestone 5: (not started)

## Milestone 6: (not started)

## Stretch features: (not started)
