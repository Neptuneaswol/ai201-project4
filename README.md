# Provenance Guard

A backend system for creative-content platforms that classifies submitted
text as AI-generated or human-written, scores confidence in that
classification, surfaces a plain-language transparency label, and lets
creators appeal a decision. Built for AI201 Project 4.

## Architecture Overview

A submission travels: `POST /submit` → **Signal 1** (Groq LLM judgment) →
**Signal 2** (stylometric heuristics) → **Signal 3** (bigram repetition,
added in the Ensemble Detection stretch feature) → **confidence
combiner** → **label generator** → **audit log write** → JSON response
back to the client. An appeal travels: `POST /appeal` → look up the
original submission → flip its status to `under_review` → append an
appeal entry to the audit log next to the original decision →
confirmation response. Base 2-signal diagram in
[`planning.md`](planning.md#6-architecture); the 3rd signal is described
in the Ensemble Detection section below.

## Detection Signals

Two independent signals are combined into one confidence score (see
[`signals.py`](signals.py)):

- **Signal 1 — LLM judgment** (Groq `llama-3.3-70b-versatile`): asks the
  model for a holistic semantic/stylistic read, returning an
  `ai_likelihood` float in `[0, 1]`. Captures meaning-level patterns (generic
  hedging, balanced argument structure, lack of personal voice). **Misses**:
  text that's been lightly "humanized" after an AI draft can still read as
  human to the model.
- **Signal 2 — Stylometric heuristics** (pure Python, no dependencies):
  sentence-length variance + type-token ratio (vocabulary diversity),
  averaged into a `stylometric_score`. Low variance and low vocabulary
  diversity skew toward "AI-like." **Misses**: it has no semantic
  understanding, and both metrics are unreliable on short text (see Known
  Limitations).

They're combined with the LLM signal weighted higher because it's the more
semantically informed and, in testing, the more reliable signal on its
own; stylometrics acts as a structural sanity check. (A third signal,
bigram repetition rate, was added as part of the Ensemble Detection
stretch feature below — see that section for the current 3-way formula
and weights; the two-signal description above is what's required by the
base spec.)

## Confidence Scoring

The combined score maps to three bands, **deliberately asymmetric**:

| Range | Attribution |
|---|---|
| `≥ 0.70` | `likely_ai` |
| `0.30 – 0.70` | `uncertain` |
| `< 0.30` | `likely_human` |

It takes a higher bar to call something `likely_ai` than `likely_human`,
because on a creative-writing platform a false "this is AI" accusation
against a real human creator is more damaging than a missed detection. See
[`scoring.py`](scoring.py) and the full reasoning in
[`planning.md`](planning.md#2-uncertainty-representation).

**Two real examples with noticeably different scores** (captured directly
from a running session, current 3-signal formula — see Ensemble Detection
below):

| Text | `llm_score` | `stylometric_score` | `repetition_score` | `confidence` | `attribution` |
|---|---|---|---|---|---|
| *"ok so i finally tried that new ramen place downtown and honestly? underwhelming..."* | 0.038 | 0.084 | 0.0 | **0.044** | `likely_human` |
| *"It is important to note that AI is changing the world. It is important to note that businesses must adapt..."* | 0.937 | 0.718 | 0.405 | **0.765** | `likely_ai` |

**Validation**: scores were checked against the spec's calibration set
(clearly-AI, clearly-human, two borderline samples) plus a longer formulaic
AI paragraph. A first version of the LLM prompt clustered every result at
almost exactly 0.2 or 0.8 regardless of input — useless for showing
meaningful variation — so the prompt was rewritten to explicitly require
the full 0–1 range (see AI Usage below and `CLAUDE.md`). After that fix,
scores spread from 0.037 to 0.937 across test inputs and the three label
bands were all independently reachable. (Note: a long but non-repetitive
AI paragraph that reached `likely_ai` under the original 2-signal formula
shifted to `uncertain`, 0.584, once the 3rd ensemble signal was added — see
the Ensemble Detection section for why, and what that reveals about the
signal's added discriminating power.)

## Transparency Label

Exact text returned for each of the three variants (see
[`labels.py`](labels.py)):

| Variant | Label text |
|---|---|
| `likely_ai` | `"This content shows strong signs of being AI-generated. We're surfacing this so readers have context — it doesn't mean the content is low quality."` |
| `uncertain` | `"We couldn't confidently tell whether this was written by a person or an AI. Treat this result as inconclusive."` |
| `likely_human` | `"This content shows strong signs of human authorship."` |

## Appeals Workflow

Real transcript from a test session:

```
POST /submit
{"text": "ok so i finally tried that new ramen place downtown...", "creator_id": "maria-k"}
-> {"content_id": "7446cf69-7675-4310-b640-c64333eaf1d1", "attribution": "likely_human",
    "confidence": 0.056, "label": "This content shows strong signs of human authorship."}

POST /appeal
{"content_id": "7446cf69-7675-4310-b640-c64333eaf1d1",
 "creator_reasoning": "I wrote this myself after eating there last night - it's a personal opinion, not AI-generated."}
-> {"content_id": "7446cf69-7675-4310-b640-c64333eaf1d1", "status": "under_review",
    "message": "Appeal received and logged for human review."}
```

`GET /log` then shows this entry with `"status": "under_review"` and the
appeal nested under it (see Audit Log below). No automated
re-classification happens — a human reviewer is expected to read the
appeal queue.

## Rate Limiting

`POST /submit` is limited to **10 requests/minute and 100/day per client**
via Flask-Limiter. Reasoning: a real creator submitting their own work
rarely posts more than a handful of pieces per minute, but a script
flooding the endpoint would hit double digits almost instantly — 10/minute
comfortably covers legitimate use while still capping abuse quickly. The
100/day cap allows a prolific creator a full day's worth of submissions
without enabling sustained flooding.

**Real evidence** — 12 rapid requests against `/submit`:

```
Request 1  -> 200
Request 2  -> 200
Request 3  -> 200
Request 4  -> 200
Request 5  -> 200
Request 6  -> 200
Request 7  -> 200
Request 8  -> 200
Request 9  -> 200
Request 10 -> 200
Request 11 -> 429
Request 12 -> 429
```

## Audit Log

Every submission and appeal is written to a structured SQLite store
(`provenance_guard.db`, see [`storage.py`](storage.py)) and exposed via
`GET /log`. Real captured output (3 submissions + 1 appeal, most recent
first):

```json
[
  {
    "content_id": "92aa1c65-2b49-4020-a40a-5117b05a4dd9",
    "creator_id": "prof-allen",
    "attribution": "uncertain",
    "confidence": 0.5617159159159159,
    "llm_score": 0.743,
    "stylometric_score": 0.28978978978978975,
    "status": "classified",
    "timestamp": "2026-06-27T19:07:11.835579+00:00",
    "appeals": []
  },
  {
    "content_id": "1abfcfc7-5a02-4060-bf66-e489b6d35b5f",
    "creator_id": "content-farm-1",
    "attribution": "likely_ai",
    "confidence": 0.708632474629196,
    "llm_score": 0.937,
    "stylometric_score": 0.3660811865729898,
    "status": "classified",
    "timestamp": "2026-06-27T19:07:11.265382+00:00",
    "appeals": []
  },
  {
    "content_id": "7446cf69-7675-4310-b640-c64333eaf1d1",
    "creator_id": "maria-k",
    "attribution": "likely_human",
    "confidence": 0.055963355757815594,
    "llm_score": 0.037,
    "stylometric_score": 0.08440838939453899,
    "status": "under_review",
    "timestamp": "2026-06-27T19:07:10.747755+00:00",
    "appeals": [
      {
        "appeal_id": "75517246-1ac0-40f9-b161-958a98d47918",
        "content_id": "7446cf69-7675-4310-b640-c64333eaf1d1",
        "creator_reasoning": "I wrote this myself after eating there last night - it's a personal opinion, not AI-generated.",
        "timestamp": "2026-06-27T19:07:11.870920+00:00"
      }
    ]
  }
]
```

*(This sample predates the Ensemble Detection stretch feature below; the
`submissions` table now also stores `repetition_score` per entry.)*

## Stretch: Ensemble Detection

A third signal — **bigram repetition rate** — was added to form a 3-way
ensemble (see [`signals.get_repetition_signal`](signals.py)). It measures
the fraction of repeated 2-word sequences in the text: `1 - (unique
bigrams / total bigrams)`. This is structurally distinct from the existing
stylometric signal — TTR looks at single-word vocabulary diversity, while
this looks specifically at repeated *phrases*, which can be high even when
single-word vocabulary looks varied (e.g. the same transition phrase
recurring across otherwise diverse word choice).

**Weighting/voting strategy**: a weighted average,
`0.5 * llm_score + 0.3 * stylometric_score + 0.2 * repetition_score`. The
LLM signal keeps the largest weight (most reliable alone); stylometric
keeps more weight than repetition because it already blends two
measurements. No signal is dropped or vetoed — conflicts are resolved by
the weighting itself, not a separate override rule.

**Real comparison across 2 inputs, individual scores shown alongside the
ensemble result:**

| Text | `llm_score` | `stylometric_score` | `repetition_score` | `confidence` | `attribution` |
|---|---|---|---|---|---|
| Long AI paragraph, no literal repeated phrases | 0.937 | 0.366 | 0.029 | 0.584 | `uncertain` |
| Deliberately phrase-repetitive AI text ("It is important to note that..." repeated) | 0.937 | 0.718 | 0.405 | 0.765 | `likely_ai` |

Both texts get the same LLM score, but the repetition signal is what pulls
the second one over the `likely_ai` threshold — demonstrating that it
captures real information the other two signals miss on their own.

## Stretch: Provenance Certificate

Creators can earn a one-time "verified human" credential via
`POST /verify-human` (`{creator_id, attestation}`), an honor-system sworn
statement (e.g. *"I attest this work is my own original writing."*),
stored per `creator_id` (not per submission) in a `verified_creators`
table. Once verified, every future submission from that creator includes
a `provenance_certificate` field with badge text distinct from the
standard transparency label:

> `"✓ Verified Human Creator — this creator has attested this account belongs to a real person."`

**Design choice — additional badge, not an override**: the certificate is
shown *alongside* the normal `label` field, never instead of it. The
detection pipeline still runs and still flags content normally, even for
verified creators — verification adds a trust signal for the reader, it
doesn't let a creator's account bypass detection. Verified directly:
submitting a deliberately AI-sounding sample under a verified `creator_id`
still returned `"attribution": "likely_ai"` with the certificate badge
shown next to the (un-suppressed) AI label, confirming the two are
independent.

**Real comparison**, same text submitted under two creator IDs:

| `creator_id` | `provenance_certificate` | `label` |
|---|---|---|
| `maria-k` (verified) | `"✓ Verified Human Creator..."` | `"This content shows strong signs of human authorship."` |
| `random-stranger` (not verified) | `null` | `"This content shows strong signs of human authorship."` |

## Stretch: Analytics Dashboard

`GET /dashboard` returns three computed metrics from the SQLite store,
as JSON (consistent with the rest of this API-only project rather than an
HTML page):

1. **Detection pattern** — count and percentage of submissions per
   attribution bucket.
2. **Appeal rate** — appealed submissions / total submissions.
3. **Average confidence by attribution class** (chosen 3rd metric) — a
   calibration sanity check: if `likely_ai` averages land close to the
   0.70 threshold rather than near 1.0, that signals the band is doing
   more work than strong signal agreement.

**Real output** after 4 submissions (2 human, 1 AI, 1 borderline) and 1
appeal:

```json
{
  "total_submissions": 4,
  "detection_pattern": {
    "likely_ai": {"count": 1, "percentage": 25.0},
    "uncertain": {"count": 1, "percentage": 25.0},
    "likely_human": {"count": 2, "percentage": 50.0}
  },
  "appeal_rate": 0.25,
  "average_confidence_by_attribution": {
    "likely_ai": 0.7395228919153869,
    "uncertain": 0.455875,
    "likely_human": 0.07395647969052224
  }
}
```

## Stretch: Multi-Modal Support

`POST /submit` now accepts a `content_type` field — `"text"` (default,
unchanged behavior) or `"image_metadata"`. For `image_metadata`, the body
includes a `metadata` object with the kind of fields a real camera/phone
embeds (`camera_model`, `gps_coordinates`, `creation_timestamp`) plus an
optional `software_tag`.

**Signal used**: a dedicated `get_metadata_signal` (see
[`signals.py`](signals.py)) — the text signals (LLM judgment,
stylometrics, repetition) don't apply to structured metadata, so this
content type gets its own:
- If `software_tag` names a known generative-image tool (Midjourney,
  DALL-E, Stable Diffusion, Adobe Firefly) → scores 0.9 (strong AI signal
  — the tool's own export tag is direct evidence).
- Otherwise, score is `1 - (present camera fields / 3)` across
  `camera_model`, `gps_coordinates`, `creation_timestamp` — genuine
  photos almost always have all three; generated images typically have
  none.

Everything downstream — confidence bands, label generation, audit log,
provenance certificate — is unchanged; only signal computation branches
on `content_type`.

**Real comparison:**

| Input | `metadata_score` | `attribution` |
|---|---|---|
| `{camera_model: "Canon EOS R5", gps_coordinates: "37.7749,-122.4194", creation_timestamp: "2026-06-20T14:33:00Z"}` | 0.0 | `likely_human` |
| `{software_tag: "Midjourney v6"}` | 0.9 | `likely_ai` |

**Blind spot**: this checks for the *absence* of expected camera
metadata, not whether the metadata is genuine — a motivated bad actor
could fabricate plausible-looking EXIF fields on an AI-generated image
and defeat this signal entirely.

## Known Limitations

**Short-form text breaks the stylometric signal.** Sentence-length
variance and type-token ratio are statistically noisy on passages of only
1-3 sentences — there isn't enough data for either metric to be
meaningful, so the signal effectively defaults to a near-neutral score
that contributes little real information. This was observed directly in
testing: a short, clearly AI-sounding paragraph (2-3 sentences) scored only
0.166 on the stylometric signal — barely different from genuinely human
text — while a longer, more repetitive AI paragraph (7 sentences) scored
0.366-0.384, much more in line with expectations. In practice this means
short submissions lean almost entirely on the LLM signal and are more
likely to land in `uncertain` even when one signal is confident, by design
(see the asymmetric thresholds above).

## Spec Reflection

**One way the spec helped**: requiring `planning.md` to define the
uncertainty thresholds *before* writing the scoring code forced the
false-positive-asymmetry decision (a 0.70 bar for `likely_ai` vs. a 0.30
bar for `likely_human`) to be made deliberately, rather than defaulting to
a naive 0.5 cutoff that wouldn't reflect the actual harm asymmetry on a
creative-writing platform.

**One divergence**: the original plan assumed the Groq LLM signal would
naturally produce well-spread confidence values. In practice the default
prompt clustered almost every response at exactly 0.2 or 0.8, which would
have made the "uncertain" band nearly unreachable and the confidence score
look artificially binary. The prompt was rewritten mid-Milestone-4 to
explicitly instruct the model to use the full range and reserve extreme
values for unambiguous cases — not anticipated in `planning.md`, but
necessary for the confidence score to do its job.

## AI Usage

1. **Directed Claude Code to scaffold the Flask app, SQLite storage layer,
   and signal functions** directly from the `planning.md` spec sections and
   architecture diagram (Milestones 3-5). Reviewed the audit-log schema it
   proposed — separate `submissions` and `appeals` tables joined in
   `get_log()` — before accepting it; the spec only required a "structured"
   log, not a specific schema, and I decided the relational approach was
   right here because the appeals workflow needs to update an *existing*
   submission row in place (status → `under_review`), which a flat
   append-only JSON log wouldn't support as cleanly.
2. **Directed Claude Code to test the LLM signal in isolation against
   several inputs** before wiring it into the endpoint. The first test run
   surfaced that scores were clustering at 0.2/0.8 regardless of input
   content — output that looked plausible per-call but, compared across
   calls, no longer functioned as a real confidence signal. I had Claude
   revise the prompt to explicitly request the full 0-1 range; I verified
   the fix by rerunning the same calibration inputs and confirming scores
   actually spread out (0.037 to 0.937) before accepting it.
