import sqlite3
from contextlib import contextmanager

DB_PATH = "provenance_guard.db"


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS submissions (
                content_id TEXT PRIMARY KEY,
                creator_id TEXT,
                content_type TEXT,
                text TEXT,
                attribution TEXT,
                confidence REAL,
                llm_score REAL,
                stylometric_score REAL,
                repetition_score REAL,
                metadata_score REAL,
                label TEXT,
                status TEXT,
                timestamp TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS appeals (
                appeal_id TEXT PRIMARY KEY,
                content_id TEXT,
                creator_reasoning TEXT,
                timestamp TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS verified_creators (
                creator_id TEXT PRIMARY KEY,
                attestation TEXT,
                verified_at TEXT
            )
            """
        )


def insert_submission(record: dict):
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO submissions (
                content_id, creator_id, content_type, text, attribution, confidence,
                llm_score, stylometric_score, repetition_score, metadata_score, label, status, timestamp
            ) VALUES (
                :content_id, :creator_id, :content_type, :text, :attribution, :confidence,
                :llm_score, :stylometric_score, :repetition_score, :metadata_score, :label, :status, :timestamp
            )
            """,
            record,
        )


def get_submission(content_id: str):
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM submissions WHERE content_id = ?", (content_id,)
        ).fetchone()
        return dict(row) if row else None


def update_submission_status(content_id: str, status: str):
    with get_conn() as conn:
        conn.execute(
            "UPDATE submissions SET status = ? WHERE content_id = ?",
            (status, content_id),
        )


def insert_appeal(record: dict):
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO appeals (appeal_id, content_id, creator_reasoning, timestamp)
            VALUES (:appeal_id, :content_id, :creator_reasoning, :timestamp)
            """,
            record,
        )


def verify_creator(creator_id: str, attestation: str, timestamp: str):
    with get_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO verified_creators (creator_id, attestation, verified_at)
            VALUES (?, ?, ?)
            """,
            (creator_id, attestation, timestamp),
        )


def is_verified(creator_id: str) -> bool:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT 1 FROM verified_creators WHERE creator_id = ?", (creator_id,)
        ).fetchone()
        return row is not None


def get_dashboard_stats():
    with get_conn() as conn:
        submissions = [
            dict(row) for row in conn.execute("SELECT * FROM submissions").fetchall()
        ]
        appealed_content_ids = {
            row["content_id"]
            for row in conn.execute("SELECT DISTINCT content_id FROM appeals").fetchall()
        }

    total = len(submissions)
    buckets = ("likely_ai", "uncertain", "likely_human")

    detection_pattern = {}
    average_confidence_by_attribution = {}
    for bucket in buckets:
        bucket_submissions = [s for s in submissions if s["attribution"] == bucket]
        count = len(bucket_submissions)
        detection_pattern[bucket] = {
            "count": count,
            "percentage": (count / total * 100) if total else 0.0,
        }
        average_confidence_by_attribution[bucket] = (
            sum(s["confidence"] for s in bucket_submissions) / count if count else None
        )

    appealed_count = sum(1 for s in submissions if s["content_id"] in appealed_content_ids)
    appeal_rate = (appealed_count / total) if total else 0.0

    return {
        "total_submissions": total,
        "detection_pattern": detection_pattern,
        "appeal_rate": appeal_rate,
        "average_confidence_by_attribution": average_confidence_by_attribution,
    }


def get_log(limit: int = 50):
    with get_conn() as conn:
        submissions = [
            dict(row)
            for row in conn.execute(
                "SELECT * FROM submissions ORDER BY timestamp DESC LIMIT ?",
                (limit,),
            ).fetchall()
        ]
        appeals = [
            dict(row)
            for row in conn.execute(
                "SELECT * FROM appeals ORDER BY timestamp DESC LIMIT ?",
                (limit,),
            ).fetchall()
        ]
    for s in submissions:
        s["appeals"] = [a for a in appeals if a["content_id"] == s["content_id"]]
    return submissions
