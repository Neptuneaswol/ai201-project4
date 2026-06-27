import uuid
from datetime import datetime, timezone

from dotenv import load_dotenv
from flask import Flask, jsonify, request

import storage
from signals import get_llm_signal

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

    # Placeholder confidence/label until Milestone 4 adds the second signal
    # and real confidence-band logic.
    confidence = llm_score
    attribution = "likely_ai" if confidence >= 0.5 else "likely_human"
    label = "Placeholder label - full scoring lands in Milestone 4."

    record = {
        "content_id": content_id,
        "creator_id": creator_id,
        "text": text,
        "attribution": attribution,
        "confidence": confidence,
        "llm_score": llm_score,
        "stylometric_score": None,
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
