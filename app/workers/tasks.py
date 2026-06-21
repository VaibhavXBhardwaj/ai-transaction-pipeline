"""
Celery task definitions.

process_job is the heart of the pipeline: reads the uploaded CSV from the
shared volume, runs it through cleaning + anomaly detection, persists
results to Postgres, and marks the Job completed or failed.
"""

from pathlib import Path
from datetime import datetime

import pandas as pd

from app.workers.celery_app import celery_app
from app.db.session_sync import SyncSessionLocal
from app.models.job import Job, JobStatus
from app.models.transaction import Transaction
from app.services.cleaning import clean_transactions
from app.services.anomaly import detect_anomalies

UPLOAD_DIR = Path("/code/uploads")


@celery_app.task(name="ping")
def ping():
    """Sanity-check task -- confirms the worker can receive and execute tasks."""
    return "pong"


@celery_app.task(name="process_job", bind=True)
def process_job(self, job_id: str):
    db = SyncSessionLocal()
    try:
        job = db.get(Job, job_id)
        if job is None:
            return

        job.status = JobStatus.PROCESSING
        db.commit()

        file_path = UPLOAD_DIR / f"{job_id}.csv"
        df = pd.read_csv(file_path, dtype=str)

        cleaned, stats = clean_transactions(df)
        flagged = detect_anomalies(cleaned)

        for _, row in flagged.iterrows():
            txn = Transaction(
                job_id=job.id,
                txn_id=row["txn_id"],
                date=row["date"],
                merchant=row["merchant"],
                amount=row["amount"],
                currency=row["currency"],
                status=row["status"],
                category=row["category"],
                account_id=row["account_id"],
                notes=row["notes"] or None,
                is_anomaly=bool(row["is_anomaly"]),
                anomaly_reason=row["anomaly_reason"],
            )
            db.add(txn)

        job.row_count_clean = stats["row_count_clean"]
        job.status = JobStatus.COMPLETED
        job.completed_at = datetime.utcnow()
        db.commit()

    except Exception as exc:
        db.rollback()
        job = db.get(Job, job_id)
        if job:
            job.status = JobStatus.FAILED
            job.error_message = str(exc)
            db.commit()
        raise
    finally:
        db.close()
