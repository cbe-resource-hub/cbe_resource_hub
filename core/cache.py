import hashlib


def safe_cache_key(key: str, key_prefix: str, version: int | str) -> str:
    full_key = f"{key_prefix}:{version}:{key}"
    if len(full_key.encode("utf-8")) <= 200:
        return full_key

    digest = hashlib.sha256(full_key.encode("utf-8")).hexdigest()
    return f"long-cache-key:{digest}"
