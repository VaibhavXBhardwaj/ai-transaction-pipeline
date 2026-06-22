"""
Celery task definitions.

process_job:
  1. Read the uploaded CSV from the shared volume
  2. Clean it
  3. Detect anomalies
  4. Batch-classify any still-Uncategorised rows via Gemini (ONE call)
  5. Generate a narrative summary via Gemini (ONE call)
  6. Persist everything to Postgres, mark the Job completed or failed
"""

from pathlib import Path
from datetime import datetime

import pandas as pd

from app.workers.celery_app import celery_app
from app.db.session_sync import SyncSessionLocal
from app.models.job import Job, JobStatus
from app.models.job_summary import JobSummary
from app.models.transaction import Transaction
from app.services.cleaning import clean_transactions
from app.services.anomaly import detect_anomalies
from app.services.llm import (
    classify_transactions_batch,
    generate_narrative_summary,
    LLMCallError,
)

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

        to_classify = flagged[flagged["category"] == "Uncategorised"]
        llm_categories: dict[str, str] = {}
        classification_failed = False

        if len(to_classify) > 0:
            batch = [
                {
                    "row_ref": str(idx),
                    "merchant": row["merchant"],
                    "amount": row["amount"],
                    "currency": row["currency"],
                    "notes": row["notes"],
                }
                for idx, row in to_classify.iterrows()
            ]
            try:
                llm_categories = classify_transactions_batch(batch)
            except LLMCallError:
                classification_failed = True

        for idx, row in flagged.iterrows():
            row_ref = str(idx)
            llm_category = llm_categories.get(row_ref)
            row_llm_failed = (row_ref in [str(i) for i in to_classify.index]) and (
                classification_failed or llm_category is None
            )

            txn = Transaction(
                job_id=job.id,
                txn_id=row["txn_id"],
                date=row["date"],
                merchant=row["merchant"],
                amount=row["amount"],
                currency=row["currency"],
                status=row["status"],
                category=llm_category if llm_category else row["category"],
                account_id=row["account_id"],
                notes=row["notes"] or None,
                is_anomaly=bool(row["is_anomaly"]),
                anomaly_reason=row["anomaly_reason"],
                llm_category=llm_category,
                llm_failed=row_llm_failed,
            )
            db.add(txn)

        job.row_count_clean = stats["row_count_clean"]

        total_spend_inr = float(flagged[flagged["currency"] == "INR"]["amount"].sum())
        total_spend_usd = float(flagged[flagged["currency"] == "USD"]["amount"].sum())
        top_merchants_series = (
            flagged.groupby("merchant")["amount"].sum().sort_values(ascending=False).head(3)
        )
        top_merchants = list(top_merchants_series.items())
        anomaly_count = int(flagged["is_anomaly"].sum())

        narrative_data = None
        try:
            narrative_data = generate_narrative_summary(
                total_spend_inr=total_spend_inr,
                total_spend_usd=total_spend_usd,
                top_merchants=top_merchants,
                anomaly_count=anomaly_count,
                total_transactions=len(flagged),
            )
        except LLMCallError:
            pass

        summary = JobSummary(
            job_id=job.id,
            total_spend_inr=total_spend_inr,
            total_spend_usd=total_spend_usd,
            top_merchants={name: float(amt) for name, amt in top_merchants},
            anomaly_count=anomaly_count,
            narrative=narrative_data["narrative"] if narrative_data else None,
            risk_level=narrative_data["risk_level"] if narrative_data else None,
        )
        db.add(summary)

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
