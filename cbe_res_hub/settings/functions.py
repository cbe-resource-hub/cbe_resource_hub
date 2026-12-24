import os

# ── Helpers ───────────────────────────────────────────────────────────────────


def require_env(name: str, default: str | None = None) -> str:
    """Get an env var or raise RuntimeError if missing and no default given."""
    value = os.getenv(name, default)
    if value is None:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def silky_intercept_func(request):
    ignored_prefixes = (
        "/media/",
        "/static/",
        "/favicon.ico",
        "/__debug__/",
        "/silk/",
    )

    return not request.path.startswith(ignored_prefixes)
