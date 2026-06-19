"""JobSummary model -- one structured LLM-generated summary per completed job."""

import uuid

from sqlalchemy import Numeric, Integer, Text, String, ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID

from app.db.session import Base


class JobSummary(Base):
    __tablename__ = "job_summaries"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("jobs.id"), nullable=False, unique=True
    )

    total_spend_inr: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    total_spend_usd: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    top_merchants: Mapped[dict] = mapped_column(JSON, default=dict)
    anomaly_count: Mapped[int] = mapped_column(Integer, default=0)
    narrative: Mapped[str | None] = mapped_column(Text, nullable=True)
    risk_level: Mapped[str | None] = mapped_column(String(10), nullable=True)

    job = relationship("Job", back_populates="summary")
