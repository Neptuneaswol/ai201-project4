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

## Milestone 4: Second signal + confidence scoring

**Built**: `signals.get_stylometric_signal` (sentence-length variance +
type-token ratio, pure Python, no dependencies) and `scoring.py`
(`combine_scores` — 0.6 LLM / 0.4 stylometric weighting; `attribution_for`
— the asymmetric three-band thresholds from `planning.md`). Wired both
into `/submit`, replacing the Milestone 3 placeholder confidence/label.

**Tested**: ran the 4 spec calibration inputs (clearly AI, clearly human,
2 borderline) plus a longer formulaic-AI paragraph. Results: clearly-human
ramen review → 0.078 (`likely_human`); long formulaic AI paragraph → 0.716
(`likely_ai`); short AI paragraph and both borderline cases → land in
`uncertain` (0.50–0.62) because the two signals disagree on short text.
Confirmed all three label bands are reachable and that confidence varies
meaningfully (not a constant), satisfying the rubric's "noticeably
different confidence scores" requirement using the human (0.078) and
long-AI (0.716) pair.

**Divergence from spec**: the default LLM prompt clustered scores at
almost exactly 0.2 (human) or 0.8 (AI) regardless of input, which masked
real variation. Revised the prompt to explicitly instruct the model to use
the full 0–1 range and reserve >0.9/<0.1 for unambiguous cases — this
produced properly spread-out scores (0.038–0.937 across test inputs) and
is documented here since it wasn't anticipated in `planning.md`.

## Milestone 5: Production layer

**Built**: `labels.py` (the three exact label strings from `planning.md`,
wired into `/submit`). `POST /appeal` in `app.py` — looks up the
submission by `content_id`, flips `status` to `under_review`, inserts an
appeal row, returns a confirmation; 404s if `content_id` doesn't exist.
Rate limiting via Flask-Limiter on `/submit`: `10 per minute; 100 per
day`. Audit log already structured from M3/M4; appeals now show up
alongside their original submission via `storage.get_log`'s join.

**Rate limit reasoning**: 10/minute reflects that a real creator
submitting their own work rarely posts more than a few pieces per
minute; 100/day allows a prolific creator room across a full day while
still blocking a flooding script, which would otherwise blow past both
limits almost immediately.

**Tested**: submitted clearly-human text, appealed it with creator
reasoning, confirmed via `GET /log` that `status` flipped to
`under_review` and the appeal entry (with `creator_reasoning` and
timestamp) appears nested under the original submission. Sent 12 rapid
`/submit` requests: first 10 returned `200`, requests 11-12 returned
`429`.

**Divergence from spec**: none.

## Milestone 6: README + AI usage

**Built**: `README.md` covering architecture overview, both detection
signals (what each measures/misses), confidence scoring with a real
high/low example pair, all 3 verbatim transparency labels, a real appeal
transcript, rate-limit reasoning + real 10×200/2×429 evidence, a real
3-entry audit log (with a nested appeal), known limitations, spec
reflection, and an AI usage section with 2 concrete instances.

**Tested**: ran a fresh end-to-end session (3 submissions spanning all
three attribution bands + 1 appeal) specifically to capture real,
verbatim evidence for the README rather than relying on earlier
disconnected test runs.

**Divergence from spec**: none — the portfolio walkthrough video itself
is a separate deliverable for the student to record; this build log's
"VIDEO GUIDE" section (added once all features are complete) will specify
exactly what to show and say.

## Stretch: Ensemble Detection (+1pt)

**Built**: `signals.get_repetition_signal` (bigram repetition rate, a
phrase-level signal distinct from word-level TTR); `scoring.py` extended
to a 3-way weighted ensemble (LLM 0.5 / stylometric 0.3 / repetition 0.2);
`storage.py` gained a `repetition_score` column; `/submit` now returns a
`signals` object with all three individual scores alongside the combined
result. `planning.md` updated with the design (signal description,
distinctness from existing signals, weighting/conflict-resolution
rationale) before implementation, per spec instructions for stretch work.

**Tested**: reran the calibration set plus a deliberately phrase-repetitive
AI sample. Confirmed the new signal adds real discriminating power: a long
AI paragraph with no literal repeated phrases scored 0.584 (`uncertain`),
while a similar-length AI sample with a repeated transition phrase scored
0.765 (`likely_ai`) — same LLM score (0.937) for both, so the repetition
signal alone explains the different outcome.

**Divergence from spec**: none for the feature itself. Side effect worth
noting: re-weighting the combiner for 3 signals changed the classification
of the README's original confidence-scoring example (a long AI paragraph
moved from `likely_ai` under the 2-signal formula to `uncertain` under the
3-signal formula) — README was updated to use current, accurate numbers
throughout rather than leaving stale pre-ensemble values.

## Stretch: Provenance Certificate (+1pt)

**Built**: `POST /verify-human` (`storage.verify_creator`) lets a
`creator_id` earn a persistent `verified_human` status via a one-time
sworn attestation, stored in a new `verified_creators` table.
`/submit` now checks `storage.is_verified(creator_id)` and, if true,
adds a `provenance_certificate` field with badge text distinct from the
3 transparency label variants. `planning.md` updated with the design
(who can verify, the attestation step, storage, and the
"badge-not-override" decision) before implementation.

**Design decision (made with the user)**: the certificate is an
*additional* badge shown alongside the normal label, not a replacement —
chosen over letting verification override detection, because an override
would let a verified account silently bypass the pipeline, defeating the
point of having one.

**Tested**: verified `maria-k`, submitted clearly-human text under that
ID (certificate badge appears, label unaffected), submitted the same text
under an unverified ID (`provenance_certificate: null`, identical label),
then submitted clearly AI-sounding text under the *verified* ID and
confirmed it still returned `attribution: likely_ai` with the badge shown
alongside it — proving the badge doesn't suppress detection.

**Divergence from spec**: none.

## Stretch: Analytics Dashboard (+1pt)

**Built**: `storage.get_dashboard_stats()` computes detection pattern
(count/percentage per attribution bucket), appeal rate, and average
confidence per attribution bucket (chosen 3rd metric, as a calibration
sanity check) from the SQLite store. `GET /dashboard` exposes it as JSON.
`planning.md` updated with the design and metric choice/reasoning before
implementation.

**Tested**: 4 submissions (2 clearly human, 1 clearly AI, 1 borderline)
plus 1 appeal. Confirmed `total_submissions: 4`, correct counts/
percentages per bucket (1/1/2, 25%/25%/50%), `appeal_rate: 0.25`, and
per-bucket average confidence values matching the actual submitted
scores.

**Divergence from spec**: returns JSON rather than an HTML page — the
spec says "a view... showing detection patterns, appeal rates, and one
additional metric," and a structured JSON response satisfies that while
staying consistent with this project's API-only surface (no other
endpoint renders HTML either).

## Stretch: Multi-Modal Support (+1pt)

**Built**: `signals.get_metadata_signal` (dedicated signal for the new
`image_metadata` content type — known generative-tool tag → 0.9, else
`1 - present_camera_fields/3`). `/submit` now branches on a `content_type`
field (default `"text"`, unchanged) and routes `image_metadata`
submissions through this single signal instead of the text ensemble, then
through the same downstream pipeline (bands, label, audit log,
certificate). `storage.py` gained `content_type` and `metadata_score`
columns. `planning.md` updated with the design before implementation.

**Tested**: a regular text submission (unaffected baseline), a metadata
blob with full genuine-looking EXIF fields (`metadata_score: 0.0`,
`likely_human`), and a metadata blob with only a `"Midjourney v6"`
software tag (`metadata_score: 0.9`, `likely_ai`) — confirmed via `GET
/log` that both image_metadata entries recorded `content_type` and
`metadata_score` correctly alongside the text entry.

**Divergence from spec**: none.

## Stretch features: all 4 complete (ensemble detection, provenance certificate, analytics dashboard, multi-modal support)
