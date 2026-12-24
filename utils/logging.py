import json
import logging
import time
from functools import wraps

from django.conf import settings

logger = logging.getLogger(__name__)


class PerformanceMiddleware:
    """Middleware to log slow requests and performance metrics"""

    def __init__(self, get_response):
        self.get_response = get_response
        self.slow_request_threshold = getattr(settings, "SLOW_REQUEST_THRESHOLD", 4.0)

    def __call__(self, request):
        # Never log static or media file requests — they create noise and
        # are served by R2 in production anyway.
        if request.path.startswith(
            (
                "/static/",
                "/media/",
                "/favicon.ico",
                "/__debug__/",
                "/silk/",
                "/.well-known/",
            )
        ) or request.path.__contains__(
            "jsi18n",
        ):
            return self.get_response(request)

        start_time = time.time()

        response = self.get_response(request)

        duration = time.time() - start_time

        # Log slow requests
        if duration > self.slow_request_threshold:
            logger.warning(
                f"Slow request: {request.method} {request.path} "
                f"took {duration:.3f}s (threshold: {self.slow_request_threshold}s)"
            )

        return response

    def get_client_ip(self, request):
        from utils.net import get_client_ip

        return get_client_ip(request)


class SecurityLoggingMiddleware:
    """Middleware to log security-related events"""

    def __init__(self, get_response):
        self.get_response = get_response
        self.suspicious_paths = [
            "/.env",
            "/wp-admin",
            "/.git",
            "/admin.php",
            "/xmlrpc.php",
            "/phpmyadmin",
            "/.htaccess",
            "/.git/config",
            "/server-status",
            "/vendor/phpunit",
            "/.env.local",
            "/.env.dev",
            "/wp-login.php",
            "/actuator/",
            "/debug/",
            "/rails/info/routes",
            "/.svn/",
        ]

    def __call__(self, request):
        # Log suspicious requests
        if any(path in request.path.lower() for path in self.suspicious_paths):
            logger.warning(
                f"Suspicious request from {self.get_client_ip(request)}: "
                f"{request.method} {request.path}"
            )

        response = self.get_response(request)

        # Log 4xx and 5xx responses
        if response.status_code >= 400:
            level = logging.ERROR if response.status_code >= 500 else logging.WARNING
            logger.log(
                level,
                f"{response.status_code} response for {request.method} {request.path} "
                f"from {self.get_client_ip(request)}",
            )

        return response

    def get_client_ip(self, request):
        from utils.net import get_client_ip

        return get_client_ip(request)


def log_performance(func_name=None):
    """Decorator to log function performance"""

    def decorator(func):
        name = func_name or f"{func.__module__}.{func.__name__}"

        @wraps(func)
        def wrapper(*args, **kwargs):
            start_time = time.time()
            try:
                result = func(*args, **kwargs)
                duration = time.time() - start_time
                logger.info(
                    json.dumps(
                        {
                            "function": name,
                            "duration": round(duration, 3),
                            "status": "success",
                        }
                    )
                )
                return result
            except Exception as e:
                duration = time.time() - start_time
                logger.error(
                    json.dumps(
                        {
                            "function": name,
                            "duration": round(duration, 3),
                            "status": "error",
                            "error": str(e),
                        }
                    )
                )
                raise

        return wrapper

    return decorator


def log_user_action(action, user=None, extra_data=None):
    """Log user actions for audit trail"""
    data = {
        "action": action,
        "user": str(user) if user else "anonymous",
        "timestamp": time.time(),
    }
    if extra_data:
        data.update(extra_data)

    logger.info(f"User action: {json.dumps(data)}")


class DatabaseQueryLogger:
    """Context manager to log database queries"""

    def __init__(self, operation_name):
        self.operation_name = operation_name
        self.start_time = None

    def __enter__(self):
        self.start_time = time.time()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        duration = time.time() - self.start_time
        if duration > 1.0:  # Log slow queries
            logger.warning(
                f"Slow database operation '{self.operation_name}' took {duration:.3f}s"
            )


# Custom exception logging
def log_exception(exc, context=None):
    """Log exceptions with context"""
    error_data = {
        "exception_type": type(exc).__name__,
        "exception_message": str(exc),
        "context": context or {},
    }
    logger.error(f"Exception occurred: {json.dumps(error_data)}", exc_info=exc)


# Usage examples:
"""
# In views.py
from utils.logging import log_performance, log_user_action, log_exception

@log_performance('user_profile_view')
def profile_view(request):
    log_user_action('profile_viewed', request.user)
    # ... view logic

# In models.py
from utils.logging import DatabaseQueryLogger

def complex_query():
    with DatabaseQueryLogger('user_analytics_query'):
        # ... database operations
        pass

# In any code
try:
    risky_operation()
except Exception as e:
    log_exception(e, {'user_id': user.id, 'operation': 'risky_operation'})
    raise
"""
