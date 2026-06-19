"""
Import all models here so Alembic's autogenerate (and SQLAlchemy's
metadata) can discover every table. Anything not imported in this file
will silently be missing from migrations.
"""

from app.models.job import Job, JobStatus  # noqa: F401
from app.models.transaction import Transaction  # noqa: F401
from app.models.job_summary import JobSummary  # noqa: F401
