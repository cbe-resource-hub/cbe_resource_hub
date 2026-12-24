import logging

from celery import shared_task
from django.core.management import call_command

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3)
def clear_expired_sessions(self):
    """
    Task to clear expired sessions by running the  `clearsessions` command
    """

    try:
        logger.info("Clearing expired sessions")
        call_command("clearsessions", verbosity=2)

        logger.info("Cleared expired sessions successfully")

        return True

    except Exception as exc:
        logger.error(f"Clearing expired sessions failed with {str(exc)}", exc_info=True)

        raise self.retry(exc=exc)
