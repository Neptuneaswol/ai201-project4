LLM_WEIGHT = 0.5
STYLOMETRIC_WEIGHT = 0.3
REPETITION_WEIGHT = 0.2

LIKELY_AI_THRESHOLD = 0.70
LIKELY_HUMAN_THRESHOLD = 0.30


def combine_scores(llm_score: float, stylometric_score: float, repetition_score: float) -> float:
    return (
        LLM_WEIGHT * llm_score
        + STYLOMETRIC_WEIGHT * stylometric_score
        + REPETITION_WEIGHT * repetition_score
    )


def attribution_for(confidence: float) -> str:
    if confidence >= LIKELY_AI_THRESHOLD:
        return "likely_ai"
    if confidence < LIKELY_HUMAN_THRESHOLD:
        return "likely_human"
    return "uncertain"
