# Provenance Guard — Planning

## 1. Detection Signals

Two genuinely independent signals are combined into one confidence score.

### Signal 1: LLM Judgment (Groq, `llama-3.3-70b-versatile`)
- **What it measures**: holistic semantic and stylistic coherence — does the
  text read like the kind of polished, hedge-heavy, structurally predictable
  prose that LLMs tend to produce, versus the irregular, idiosyncratic voice
  of human writing?
- **Output format**: the model is prompted to return a JSON object with an
  `ai_likelihood` float in `[0, 1]` and a one-sentence `rationale`.
- **What it misses**: text that has been deliberately "humanized" (AI draft
  + light human editing) can read as stylistically human to the LLM even
  though it originated from a model. It also has no access to statistical
  regularities in word choice — it's making a holistic judgment call, not a
  measurement.

### Signal 2: Stylometric Heuristics (pure Python)
- **What it measures**: two computable statistical properties that tend to
  differ between AI and human text:
  - **Sentence-length variance**: AI text tends toward more uniform sentence
    lengths; human writing is bursty — short and long sentences mixed.
  - **Type-token ratio (TTR)**: vocabulary diversity (unique words / total
    words). Lower TTR can indicate repetitive, "safe" vocabulary common in
    AI output, especially in longer passages.
  - These two raw metrics are min-max normalized against a reference range
    and averaged into a single `stylometric_score` in `[0, 1]` (higher =
    more AI-like).
- **What it misses**: short, simple, or intentionally repetitive human
  writing (children's writing, poetry, lists) can score artificially high
  on "AI-likeness" because it's also low-variance and low-vocabulary. It has
  no semantic understanding at all — it cannot tell the difference between
  a flat AI paragraph and a flat human paragraph that's flat for stylistic
  reasons.

### Combination
```
combined_score = 0.6 * ai_likelihood + 0.4 * stylometric_score
```
The LLM signal is weighted higher because it captures meaning, not just
surface statistics, and is the more reliable signal on its own in informal
testing. Stylometrics acts as a structural check that can pull the score
down when the LLM is fooled by polished-but-human prose, or up when a
human writer happens to use very "AI-flat" phrasing the LLM let slide.

## 2. Uncertainty Representation

`combined_score` is a float in `[0, 1]`. It is **not** thresholded at a
single 0.5 cutoff — three bands are defined, and the bands are
**intentionally asymmetric**:

| Range | Attribution | Reasoning |
|---|---|---|
| `score >= 0.70` | `likely_ai` | High bar — requires both signals to largely agree something is AI-like |
| `0.30 <= score < 0.70` | `uncertain` | Wide middle band — when signals disagree or both are lukewarm |
| `score < 0.30` | `likely_human` | Lower bar — easier to land here than in `likely_ai` |

**Why asymmetric:** on a creative-writing platform, a false positive
(telling a real human creator their work was flagged as AI) is more
damaging to trust than a false negative (an AI-written piece slipping
through as "uncertain" or "likely human"). Making `likely_ai` require a
score of 0.70+ — rather than just >0.5 — means the system needs strong,
convergent evidence before making the more harmful kind of mistake. This is
reflected directly in the label text below: the `uncertain` label is shown
across a deliberately wide 0.30–0.70 band rather than a narrow one.

## 3. Transparency Label Design

Three variants, written out exactly as they will be returned by the API.
Plain language, no scores or jargon embedded in the text itself (the score
is a separate field in the JSON response).

| Variant | Label text |
|---|---|
| High-confidence AI (`likely_ai`) | `"This content shows strong signs of being AI-generated. We're surfacing this so readers have context — it doesn't mean the content is low quality."` |
| Uncertain (`uncertain`) | `"We couldn't confidently tell whether this was written by a person or an AI. Treat this result as inconclusive."` |
| High-confidence human (`likely_human`) | `"This content shows strong signs of human authorship."` |

## 4. Appeals Workflow

- **Who**: the original creator (identified by `creator_id`), submitting
  against a specific `content_id`.
- **What they provide**: `content_id` and free-text `creator_reasoning`
  explaining why they believe the classification is wrong.
- **What the system does on receipt**:
  1. Look up the submission by `content_id`.
  2. Update its `status` field to `under_review`.
  3. Write a new audit log entry capturing the appeal (`content_id`,
     `creator_reasoning`, `timestamp`) alongside a reference to the original
     classification entry.
  4. Return a confirmation JSON object to the caller.
- **No automated re-classification** — a human reviewer is assumed to look
  at the appeal queue (`GET /log`, filtered to `under_review` entries) and
  make the final call out of band.
- **Reviewer queue view**: `GET /log` entries with `status: under_review`
  show the original attribution, confidence, and signal scores side by side
  with the creator's appeal reasoning, so a reviewer has full context in one
  place without cross-referencing multiple records.

## 5. Anticipated Edge Cases

1. **Short-form poetry with deliberate repetition and simple vocabulary.**
   A human-written poem that repeats a refrain and uses plain words will
   score low on type-token ratio and low on sentence-length variance —
   exactly the pattern the stylometric signal associates with AI text. This
   is a case where signal 2 will likely push the combined score up
   incorrectly, and only the LLM signal's semantic read can pull it back
   down. Expected outcome: this case lands in `uncertain` more often than
   it should, which is the intended fail-safe rather than `likely_ai`.
2. **Lightly-edited AI output.** A human takes an AI first draft and edits
   sentence rhythm and word choice without rewriting the substance. This
   breaks the stylometric signal (now look human-like) while the LLM signal
   may still pick up on residual structural tells (hedging phrases,
   overly-balanced argument structure). The two signals are expected to
   diverge here, landing the combined score in the `uncertain` band by
   design — the system is not expected to confidently catch this case, and
   the README's "known limitations" section will say so explicitly.

## 6. Architecture

```
                         SUBMISSION FLOW
  ┌──────────┐   text,creator_id    ┌────────────────────┐
  │  Client  │ ───────────────────► │   POST /submit      │
  └──────────┘                      └─────────┬───────────┘
                                               │ raw text
                                               ▼
                                     ┌─────────────────────┐
                                     │ Signal 1: Groq LLM   │
                                     │ -> ai_likelihood     │
                                     └─────────┬───────────┘
                                               │ ai_likelihood (0-1)
                                               ▼
                                     ┌─────────────────────┐
                                     │ Signal 2: Stylometric│
                                     │ -> stylometric_score │
                                     └─────────┬───────────┘
                                               │ both scores
                                               ▼
                                     ┌─────────────────────┐
                                     │ Confidence Combiner  │
                                     │ -> combined_score    │
                                     └─────────┬───────────┘
                                               │ combined_score
                                               ▼
                                     ┌─────────────────────┐
                                     │ Label Generator       │
                                     │ -> attribution + text │
                                     └─────────┬───────────┘
                                               │ full result
                                               ▼
                                     ┌─────────────────────┐
                                     │ Audit Log (SQLite)    │
                                     │ write entry            │
                                     └─────────┬───────────┘
                                               │ JSON response
                                               ▼
                                          ┌──────────┐
                                          │  Client  │
                                          └──────────┘

                           APPEAL FLOW
  ┌──────────┐ content_id,reasoning  ┌────────────────────┐
  │  Client  │ ───────────────────► │   POST /appeal       │
  └──────────┘                      └─────────┬───────────┘
                                               │ content_id
                                               ▼
                                     ┌─────────────────────┐
                                     │ Lookup submission     │
                                     │ status -> under_review│
                                     └─────────┬───────────┘
                                               │ appeal record
                                               ▼
                                     ┌─────────────────────┐
                                     │ Audit Log (SQLite)    │
                                     │ append appeal entry   │
                                     └─────────┬───────────┘
                                               │ confirmation
                                               ▼
                                          ┌──────────┐
                                          │  Client  │
                                          └──────────┘
```

**Submission flow narrative**: a client posts raw text; it passes through
both detection signals independently, their scores are combined into one
confidence score, that score is mapped to one of three labels, and the full
result (scores + label + metadata) is written to the audit log before being
returned to the client.

**Appeal flow narrative**: a client posts a `content_id` plus their
reasoning; the system looks up the original submission, flips its status to
`under_review`, appends an appeal entry to the audit log next to the
original classification, and confirms receipt — no re-classification
happens automatically.

## 7. Stretch: Ensemble Detection (+1pt)

Adding a **3rd detection signal — bigram repetition rate** — to form a
documented 3-way ensemble.

- **What it measures**: the fraction of repeated bigrams (2-word sequences)
  in the text. AI-generated text, especially longer passages, tends to
  reuse the same short phrases and transition patterns; human writing is
  generally less repetitive at the phrase level.
- **Why it's genuinely distinct from the existing two signals**: signal 2
  (stylometrics) measures sentence-length uniformity and single-word
  vocabulary diversity — it has no notion of phrase-level repetition.
  Signal 3 looks specifically at repeated multi-word sequences, which can
  be high even when single-word vocabulary (TTR) looks diverse (e.g. the
  same 2-3 word transition phrases recurring across otherwise varied
  vocabulary).
- **What it misses**: short text again limits reliability (few bigrams to
  measure repetition over); and intentionally repetitive human writing
  (refrains, slogans) will also score high here, the same blind spot
  signal 2 has at the word level.
- **Voting/weighting strategy**: weighted average, re-balanced to
  `0.5 * llm_score + 0.3 * stylometric_score + 0.2 * repetition_score`.
  The LLM signal keeps the largest weight (still the most reliable single
  signal). Stylometric keeps more weight than repetition because it
  combines two measurements (variance + TTR) into one score already.
  Repetition is the smallest weight because it's the newest, least-tested
  signal and is highly sensitive to text length. No signal is dropped or
  vetoed — all three always contribute, so a single noisy signal can't
  unilaterally flip the result; conflicts are resolved by the
  weighting itself rather than a separate override rule.
- **Band thresholds**: unchanged from section 2 (≥0.70 likely_ai, <0.30
  likely_human, else uncertain) — only the score that feeds those bands
  now reflects three signals instead of two.

## 8. Stretch: Provenance Certificate (+1pt)

A "verified human" credential a creator can earn once, that travels with
all their future submissions as an **additional badge alongside** the
normal transparency label — it does not override or suppress the
detection pipeline's result. Overriding would let a verified creator's
account silently bypass detection, which defeats the point of having a
pipeline at all; an additional badge keeps both signals visible to the
reader and lets them weigh both.

- **Who can verify**: any `creator_id`, once.
- **Verification step**: `POST /verify-human` with `{creator_id,
  attestation}`, where `attestation` is a required sworn statement (e.g.
  "I attest this work is my own original writing"). This is intentionally
  a manual, honor-system attestation rather than an automated check — the
  spec explicitly scopes this feature as "an additional verification
  step," not a new detection signal.
- **Storage**: a creator-level (not submission-level) `verified_creators`
  table — `creator_id`, `attestation`, `verified_at`. A creator verifies
  once; it applies to every subsequent submission under that `creator_id`.
- **Display**: `/submit` checks whether `creator_id` is verified and, if
  so, includes a `provenance_certificate` field in the response (and
  audit log) with badge text distinct from the three transparency label
  variants — e.g. `"✓ Verified Human Creator — this creator has attested
  this account belongs to a real person."` This is shown *next to*, never
  instead of, the normal `label` field, so a verified creator submitting
  AI-generated content still gets flagged by the pipeline as usual.

## 9. Stretch: Analytics Dashboard (+1pt)

`GET /dashboard` returns three computed metrics over all submissions in
the SQLite store:

1. **Detection pattern** — count and percentage of submissions in each
   attribution bucket (`likely_ai` / `uncertain` / `likely_human`).
2. **Appeal rate** — `(# submissions with at least one appeal) / (total
   submissions)`.
3. **Average confidence by attribution class** (chosen 3rd metric) — the
   mean `confidence` score within each bucket. This is a useful sanity
   check on calibration: if `likely_ai` submissions average close to 0.71
   (just over the threshold) rather than closer to 1.0, that's a signal
   the threshold band is doing more of the classifying than strong signal
   agreement is — worth knowing for anyone tuning the weights later.

Returned as JSON (consistent with the rest of the API) rather than an
HTML page — the spec asks for "a view... showing detection patterns,
appeal rates, and one additional metric," and a structured JSON view
satisfies that while staying consistent with this project's API-only
surface.

## 10. Stretch: Multi-Modal Support (+1pt)

Adds a second content type, `image_metadata`, alongside the existing
`text` type. `POST /submit` gains a `content_type` field (default
`"text"`, preserving current behavior unchanged).

- **What `image_metadata` looks like**: a JSON object with the kind of
  fields a real camera/phone embeds — `camera_model`, `gps_coordinates`,
  `creation_timestamp` — plus an optional `software_tag`.
- **Signal used**: a single new **metadata-completeness heuristic** (pure
  Python). The text-specific signals (LLM judgment, stylometrics,
  repetition) don't apply to structured metadata, so this content type
  uses its own dedicated signal rather than reusing the text ensemble.
  - If `software_tag` names a known generative-image tool (Midjourney,
    DALL-E, Stable Diffusion, Adobe Firefly, etc.) → strong AI-likely
    signal (0.9) — a generative tool's own export tag is direct evidence.
  - Otherwise, score is `1 - (present fields / 3)` across
    `camera_model`, `gps_coordinates`, `creation_timestamp` — genuine
    camera captures almost always have all three; AI image generators
    typically have none of them, so a fully-empty set scores 1.0
    (AI-like) and a fully-populated set scores 0.0 (human-like).
- **What it misses**: this is checking for the *absence* of expected
  camera metadata, not verifying the metadata is genuine — a sufficiently
  motivated bad actor could fabricate plausible-looking EXIF fields on an
  AI-generated image and defeat this signal entirely. This blind spot is
  called out explicitly in the README.
- Same downstream pipeline (confidence bands, label generation, audit
  log, provenance certificate) applies regardless of content type — only
  the signal-computation step branches on `content_type`.

## AI Tool Plan

- **M3 (submission endpoint + first signal)**: provide the AI tool with the
  "Signal 1" subsection above plus the `## Architecture` diagram. Ask it to
  generate (a) the Flask app skeleton with a `POST /submit` route stub, and
  (b) the `get_llm_signal(text)` function that calls Groq and returns
  `{ai_likelihood, rationale}`. Verify by calling `get_llm_signal` directly
  on 2-3 sample strings and confirming the score is in `[0, 1]` and the
  rationale is coherent, before wiring it into the route.
- **M4 (second signal + confidence scoring)**: provide "Signal 2" +
  "Uncertainty Representation" subsections + diagram. Ask for (a) the
  `get_stylometric_signal(text)` function, and (b) the
  `combine_scores(ai_likelihood, stylometric_score)` function implementing
  the 0.6/0.4 weighting and the three-band thresholds. Verify by checking
  the generated thresholds against the table in section 2 line-by-line (AI
  tools sometimes "round" thresholds to 0.5/0.5 splits that don't match the
  asymmetric design), and by running the four spec-provided calibration
  inputs (clearly AI, clearly human, two borderline) and confirming scores
  move in the expected direction.
- **M5 (production layer)**: provide "Transparency Label Design" +
  "Appeals Workflow" subsections + diagram. Ask for (a) a
  `generate_label(attribution)` function returning the exact label strings
  from section 3, and (b) the `POST /appeal` endpoint implementing the
  workflow in section 4. Verify by calling `generate_label` for all three
  attribution values and diffing the output against the table verbatim, and
  by posting a real appeal and confirming via `GET /log` that status flips
  to `under_review` and the appeal entry appears next to the original.
