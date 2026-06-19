"""
Celery task definitions.

Day 1: placeholder only, so the worker container has something to import
and boots cleanly. Real pipeline tasks (process_job, etc.) get added Day 2.
"""

from app.workers.celery_app import celery_app


@celery_app.task(name="ping")
def ping():
    """Sanity-check task -- confirms the worker can receive and execute tasks."""
    return "pong"
