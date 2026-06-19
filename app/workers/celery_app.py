"""
Celery application instance.

This is what `celery -A app.workers.celery_app worker` boots. Task
definitions live in app/workers/tasks.py (added Day 2) and get
auto-discovered via the include= list below.
"""

from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "txn_pipeline",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
)
