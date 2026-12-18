from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "aig_medibridge",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.worker.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_always_eager=settings.CELERY_ALWAYS_EAGER,
    task_eager_propagates=False,
    beat_schedule={
        "re-enqueue-stuck-lab-results": {
            "task": "app.worker.tasks.requeue_stuck_lab_results",
            "schedule": 300.0,
        },
        "send-appointment-reminders": {
            "task": "app.worker.tasks.send_appointment_reminders",
            "schedule": crontab(hour=20, minute=0),
        },
    },
)
