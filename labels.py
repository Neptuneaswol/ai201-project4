LABELS = {
    "likely_ai": (
        "This content shows strong signs of being AI-generated. We're "
        "surfacing this so readers have context — it doesn't mean the "
        "content is low quality."
    ),
    "uncertain": (
        "We couldn't confidently tell whether this was written by a "
        "person or an AI. Treat this result as inconclusive."
    ),
    "likely_human": (
        "This content shows strong signs of human authorship."
    ),
}


def generate_label(attribution: str) -> str:
    return LABELS[attribution]
