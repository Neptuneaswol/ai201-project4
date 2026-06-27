LLM_WEIGHT = 0.6
STYLOMETRIC_WEIGHT = 0.4

LIKELY_AI_THRESHOLD = 0.70
LIKELY_HUMAN_THRESHOLD = 0.30


def combine_scores(llm_score: float, stylometric_score: float) -> float:
    return LLM_WEIGHT * llm_score + STYLOMETRIC_WEIGHT * stylometric_score


def attribution_for(confidence: float) -> str:
    if confidence >= LIKELY_AI_THRESHOLD:
        return "likely_ai"
    if confidence < LIKELY_HUMAN_THRESHOLD:
        return "likely_human"
    return "uncertain"
