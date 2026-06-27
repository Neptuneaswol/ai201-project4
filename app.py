import json
import uuid
from datetime import datetime, timezone

from dotenv import load_dotenv
from flask import Flask, jsonify, request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

import storage
from labels import generate_label
from scoring import attribution_for, combine_scores
from signals import (
    get_llm_signal,
    get_metadata_signal,
    get_repetition_signal,
    get_stylometric_signal,
)

load_dotenv()

app = Flask(__name__)
storage.init_db()

limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[],
    storage_uri="memory://",
)


@app.route("/submit", methods=["POST"])
@limiter.limit("10 per minute;100 per day")
def submit():
    data = request.get_json(force=True)
    content_type = data.get("content_type", "text")
    creator_id = data.get("creator_id", "anonymous")
    content_id = str(uuid.uuid4())

    llm_score = stylometric_score = repetition_score = metadata_score = None

    if content_type == "image_metadata":
        metadata = data["metadata"]
        stored_text = json.dumps(metadata)
        metadata_result = get_metadata_signal(metadata)
        metadata_score = metadata_result["metadata_score"]
        confidence = metadata_score
    else:
        text = data["text"]
        stored_text = text
        llm_result = get_llm_signal(text)
        llm_score = llm_result["ai_likelihood"]
        stylometric_result = get_stylometric_signal(text)
        stylometric_score = stylometric_result["stylometric_score"]
        repetition_result = get_repetition_signal(text)
        repetition_score = repetition_result["repetition_score"]
        confidence = combine_scores(llm_score, stylometric_score, repetition_score)

    attribution = attribution_for(confidence)
    label = generate_label(attribution)

    provenance_certificate = None
    if storage.is_verified(creator_id):
        provenance_certificate = (
            "✓ Verified Human Creator — this creator has attested "
            "this account belongs to a real person."
        )

    record = {
        "content_id": content_id,
        "creator_id": creator_id,
        "content_type": content_type,
        "text": stored_text,
        "attribution": attribution,
        "confidence": confidence,
        "llm_score": llm_score,
        "stylometric_score": stylometric_score,
        "repetition_score": repetition_score,
        "metadata_score": metadata_score,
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
            "signals": {
                "llm_score": llm_score,
                "stylometric_score": stylometric_score,
                "repetition_score": repetition_score,
                "metadata_score": metadata_score,
            },
            "provenance_certificate": provenance_certificate,
        }
    )


@app.route("/verify-human", methods=["POST"])
def verify_human():
    data = request.get_json(force=True)
    creator_id = data["creator_id"]
    attestation = data["attestation"]

    storage.verify_creator(creator_id, attestation, datetime.now(timezone.utc).isoformat())

    return jsonify(
        {
            "creator_id": creator_id,
            "verified": True,
            "message": "Creator verified. Future submissions will include a provenance certificate badge.",
        }
    )


@app.route("/appeal", methods=["POST"])
def appeal():
    data = request.get_json(force=True)
    content_id = data["content_id"]
    creator_reasoning = data["creator_reasoning"]

    submission = storage.get_submission(content_id)
    if submission is None:
        return jsonify({"error": f"No submission found for content_id {content_id}"}), 404

    storage.update_submission_status(content_id, "under_review")
    storage.insert_appeal(
        {
            "appeal_id": str(uuid.uuid4()),
            "content_id": content_id,
            "creator_reasoning": creator_reasoning,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    )

    return jsonify(
        {
            "content_id": content_id,
            "status": "under_review",
            "message": "Appeal received and logged for human review.",
        }
    )


@app.route("/log", methods=["GET"])
def log():
    return jsonify({"entries": storage.get_log()})


@app.route("/dashboard", methods=["GET"])
def dashboard():
    return jsonify(storage.get_dashboard_stats())


if __name__ == "__main__":
    app.run(debug=True)
