"""
Job endpoints: upload a CSV, poll status, fetch results, list all jobs.
"""

import csv
import io
import uuid
from pathlib import Path

from fastapi import APIRouter, UploadFile, File, HTTPException, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.job import Job, JobStatus
from app.models.job_summary import JobSummary
from app.models.transaction import Transaction
from app.schemas.job import (
    JobUploadResponse, JobStatusResponse, JobListItem,
    JobResultsResponse, TransactionOut,
)
from app.services.cleaning import EXPECTED_COLUMNS
from app.workers.tasks import process_job

router = APIRouter(prefix="/jobs", tags=["jobs"])

UPLOAD_DIR = Path("/code/uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


@router.post("/upload", response_model=JobUploadResponse, status_code=202)
async def upload_csv(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(400, "File must be a .csv")

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(400, "Uploaded file is empty")

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(400, "File must be UTF-8 encoded")

    reader = csv.DictReader(io.StringIO(text))
    headers = reader.fieldnames or []
    missing = [c for c in EXPECTED_COLUMNS if c not in headers]
    if missing:
        raise HTTPException(400, f"CSV is missing required columns: {missing}")

    row_count_raw = sum(1 for _ in reader)
    if row_count_raw == 0:
        raise HTTPException(400, "CSV has no data rows")

    job = Job(filename=file.filename, status=JobStatus.PENDING, row_count_raw=row_count_raw)
    db.add(job)
    await db.commit()
    await db.refresh(job)

    file_path = UPLOAD_DIR / f"{job.id}.csv"
    file_path.write_bytes(raw_bytes)

    process_job.delay(str(job.id))

    return JobUploadResponse(job_id=job.id, status=job.status)


@router.get("/{job_id}/status", response_model=JobStatusResponse)
async def get_job_status(job_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    job = await db.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Job not found")

    summary_data = None
    if job.status == JobStatus.COMPLETED:
        result = await db.execute(select(JobSummary).where(JobSummary.job_id == job_id))
        summary = result.scalar_one_or_none()
        if summary:
            summary_data = {
                "total_spend_inr": float(summary.total_spend_inr),
                "total_spend_usd": float(summary.total_spend_usd),
                "anomaly_count": summary.anomaly_count,
                "risk_level": summary.risk_level,
            }

    return JobStatusResponse(
        job_id=job.id,
        filename=job.filename,
        status=job.status,
        row_count_raw=job.row_count_raw,
        row_count_clean=job.row_count_clean,
        created_at=job.created_at,
        completed_at=job.completed_at,
        error_message=job.error_message,
        summary=summary_data,
    )


@router.get("/{job_id}/results", response_model=JobResultsResponse)
async def get_job_results(job_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    job = await db.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    if job.status != JobStatus.COMPLETED:
        raise HTTPException(409, f"Job is not completed yet (status={job.status.value})")

    result = await db.execute(select(Transaction).where(Transaction.job_id == job_id))
    transactions = result.scalars().all()

    result = await db.execute(select(JobSummary).where(JobSummary.job_id == job_id))
    summary = result.scalar_one_or_none()

    category_breakdown: dict[str, float] = {}
    for t in transactions:
        category_breakdown[t.category] = category_breakdown.get(t.category, 0) + float(t.amount)

    txn_out = [TransactionOut.model_validate(t) for t in transactions]
    anomalies_out = [t for t in txn_out if t.is_anomaly]

    narrative_summary = None
    if summary:
        narrative_summary = {
            "total_spend_inr": float(summary.total_spend_inr),
            "total_spend_usd": float(summary.total_spend_usd),
            "top_merchants": summary.top_merchants,
            "anomaly_count": summary.anomaly_count,
            "narrative": summary.narrative,
            "risk_level": summary.risk_level,
        }

    return JobResultsResponse(
        job_id=job.id,
        status=job.status,
        transactions=txn_out,
        anomalies=anomalies_out,
        category_breakdown=category_breakdown,
        narrative_summary=narrative_summary,
    )


@router.get("", response_model=list[JobListItem])
async def list_jobs(
    status: JobStatus | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Job).order_by(Job.created_at.desc())
    if status:
        stmt = stmt.where(Job.status == status)
    result = await db.execute(stmt)
    jobs = result.scalars().all()
    return [
        JobListItem(
            job_id=j.id, filename=j.filename, status=j.status,
            row_count_raw=j.row_count_raw, created_at=j.created_at,
        )
        for j in jobs
    ]
