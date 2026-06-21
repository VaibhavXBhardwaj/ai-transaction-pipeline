"""Pydantic schemas for request/response bodies on job endpoints."""

import uuid
from datetime import datetime, date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.models.job import JobStatus


class JobUploadResponse(BaseModel):
    job_id: uuid.UUID
    status: JobStatus


class JobStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job_id: uuid.UUID
    filename: str
    status: JobStatus
    row_count_raw: int
    row_count_clean: int
    created_at: datetime
    completed_at: datetime | None = None
    error_message: str | None = None
    summary: dict | None = None


class JobListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job_id: uuid.UUID
    filename: str
    status: JobStatus
    row_count_raw: int
    created_at: datetime


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    txn_id: str | None
    date: date
    merchant: str
    amount: Decimal
    currency: str
    status: str
    category: str
    account_id: str
    notes: str | None
    is_anomaly: bool
    anomaly_reason: str | None
    llm_category: str | None
    llm_failed: bool


class JobResultsResponse(BaseModel):
    job_id: uuid.UUID
    status: JobStatus
    transactions: list[TransactionOut]
    anomalies: list[TransactionOut]
    category_breakdown: dict[str, float]
    narrative_summary: dict | None
