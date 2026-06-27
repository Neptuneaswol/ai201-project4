import uuid
from datetime import datetime, timezone

from dotenv import load_dotenv
from flask import Flask, jsonify, request

import storage
from scoring import attribution_for, combine_scores
from signals import get_llm_signal, get_stylometric_signal

load_dotenv()

app = Flask(__name__)
storage.init_db()


@app.route("/submit", methods=["POST"])
def submit():
    data = request.get_json(force=True)
    text = data["text"]
    creator_id = data.get("creator_id", "anonymous")

    content_id = str(uuid.uuid4())
    llm_result = get_llm_signal(text)
    llm_score = llm_result["ai_likelihood"]
    stylometric_result = get_stylometric_signal(text)
    stylometric_score = stylometric_result["stylometric_score"]

    confidence = combine_scores(llm_score, stylometric_score)
    attribution = attribution_for(confidence)
    # Placeholder label text until Milestone 5 adds the real transparency
    # label variants.
    label = f"Placeholder label - real label text lands in Milestone 5 (attribution: {attribution})."

    record = {
        "content_id": content_id,
        "creator_id": creator_id,
        "text": text,
        "attribution": attribution,
        "confidence": confidence,
        "llm_score": llm_score,
        "stylometric_score": stylometric_score,
        "label": label,
        "status": "classified",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    storage.insert_submission(record)

    return jsonify(
        {
            "content_id": content_id,
            "attribution": attribution,
            "confidence": confidence,
            "label": label,
        }
    )


@app.route("/log", methods=["GET"])
def log():
    return jsonify({"entries": storage.get_log()})


if __name__ == "__main__":
    app.run(debug=True)
