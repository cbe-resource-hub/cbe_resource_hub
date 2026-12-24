"""
Middleware to make request available in signals.

This allows signals to access request data (IP, user agent) without
passing it explicitly through every save() call.
"""

import threading

_thread_locals = threading.local()


class RequestMiddleware:
    """
    Store request in thread-local storage for access in signals.

    This should be placed early in MIDDLEWARE list, before any middleware
    that triggers model saves.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Store request in thread-local
        _thread_locals.request = request

        try:
            response = self.get_response(request)
        finally:
            # Clean up to prevent memory leaks
            if hasattr(_thread_locals, "request"):
                del _thread_locals.request

        return response


def get_current_request():
    """
    Helper function to get current request from thread-local storage.

    Returns:
        HttpRequest or None
    """
    return getattr(_thread_locals, "request", None)
